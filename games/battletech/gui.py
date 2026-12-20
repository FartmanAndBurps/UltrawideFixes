#!/usr/bin/env python3
"""Offline Tk front end for the BATTLETECH installer."""
import argparse
from concurrent.futures import Future
import os
from pathlib import Path
from threading import Thread
import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk

import install
from platform_io import GameRunning
from profiles import RECOMMENDED

BG, LINE = "#181b1e", "#353b40"
TEXT, MUTED, DIM = "#eef2f3", "#a9b5bb", "#78858c"
TEAL, INK, ALERT = "#65d6c3", "#102825", "#ffc68c"


def primary_label(state):
    if state == RECOMMENDED:
        return "Installed"
    return "Install" if state in (None, "restore") else "Update"


def explain(error, writing):
    if isinstance(error, GameRunning):
        return "Game running", "Close BATTLETECH, then select Refresh."
    if isinstance(error, install.BackupError):
        return "Backup issue", str(error)
    if isinstance(error, install.InstallationChanged):
        return "Files changed", str(error)
    if isinstance(error, BlockingIOError):
        return "Busy", "Another installer is using this folder. Close it and refresh."
    if isinstance(error, PermissionError):
        return "Access denied", "Check folder permissions and close programs using the game files. Then refresh."
    if isinstance(error, install.DiscoveryError):
        return "Select folder", "Use Browse to select the BATTLETECH folder containing BattleTech_Data."
    if isinstance(error, (FileNotFoundError, NotADirectoryError)) and not writing:
        return "Files missing", "Choose the game folder containing BattleTech_Data/Managed/Assembly-CSharp.dll."
    if isinstance(error, install.UnsupportedAssembly):
        return "Unsupported", (f"Expected the original Steam build {install.BUILD} or a known patch. "
                               "Check the folder and any other assembly modifications.")
    if isinstance(error, OSError):
        return "File error", f"{error.strerror or str(error)}. Check the game folder and refresh."
    return "Check files", f"{error} Review the game files and refresh."


def operate(path, action, previous):
    game = install.discover_game() if path is None else path.expanduser().resolve(strict=True)
    result = None
    try:
        result = install.execute(game, action, previous=previous)
        if action == "status":
            install.check_game_closed()
    except GameRunning as error:
        return game, result or previous, error
    except install.BackupError as error:
        return game, error.installation, error
    except (OSError, ValueError) as error:
        return game, None, error
    return game, result, None


def monitor_icon(root, size):
    """Draw a teal ultrawide display on a transparent square at each native size."""
    image = tk.PhotoImage(master=root, width=size, height=size)

    def rect(left, top, right, bottom, color):
        image.put(color, to=tuple(round(n * size / 64) for n in (left, top, right, bottom)))

    # Stand and bezel. The short corner insets stay crisp at 16 pixels.
    rect(28, 38, 36, 50, "#409e94")
    rect(18, 50, 46, 54, TEAL)
    rect(0, 15, 64, 37, TEAL)
    rect(3, 12, 61, 40, TEAL)
    rect(4, 16, 60, 36, INK)
    if size >= 24:
        # Mirrored, outward-facing chevrons inside the screen.
        for i in range(-4, 5):
            x = round((11 + abs(i)) * size / 64)
            y = round((25 + i) * size / 64)
            stroke = max(1, round(3 * size / 64))
            for left in (x, size - x - stroke):
                image.put(TEAL, to=(left, y, left + stroke, y + stroke))
    return image


def styles(root, unit):
    style = ttk.Style(root)
    # The Linux picker inherits Treeview text and TEntry selection colours.
    # Borrow clam's border and field without changing the interpreter's theme.
    for element in ("border", "field"):
        if f"Uwf.{element}" not in style.element_names():
            style.element_create(f"Uwf.{element}", "from", "clam", element)
    for widget in ("TFrame", "TLabel", "TEntry", "TButton"):
        layout = root.tk.call("ttk::style", "theme", "settings", "clam",
                              f"ttk::style layout {widget}")
        outer, *options = root.tk.splitlist(layout)
        element = "Uwf." + outer.split(".")[-1]
        root.tk.call("ttk::style", "layout", f"Uwf.{widget}", (element, *options))

    families = set(font.families(root))
    family = next((name for name in ("Segoe UI", "Noto Sans", "DejaVu Sans") if name in families),
                  font.nametofont("TkDefaultFont").actual("family"))
    # Xft can use a different DPI from Tk on XWayland. Measure an em so
    # text and widget spacing scale together without applying DPI twice.
    sample = font.Font(root=root, family=family, size=-100)
    em = sample.measure("\u2003") or 100

    def size(pixels):
        return -round(unit(pixels) * 100 / em)

    normal = (family, size(13))
    bold = (*normal, "bold")
    style.configure("Uwf.TFrame", background=BG, borderwidth=0)
    style.configure("Uwf.TLabel", background=BG, foreground=TEXT, font=normal, borderwidth=2)
    style.configure("Title.Uwf.TLabel", font=(family, size(23), "bold"))
    style.configure("Subtitle.Uwf.TLabel", font=(family, size(15)), foreground=MUTED)
    style.configure("Small.Uwf.TLabel", foreground=MUTED, font=(family, size(12)))
    style.configure("Status.Uwf.TLabel", font=bold, padding=(unit(10), unit(4)))
    style.configure("Uwf.TEntry", background=BG, focuscolor=TEAL, padding=(unit(9), unit(7)),
                    bordercolor=LINE, lightcolor=BG, darkcolor=BG, foreground=TEXT)
    style.map("Uwf.TEntry", background=[("readonly", "#dcdad5")],
              fieldbackground=[("readonly", "#141719")],
              bordercolor=[("focus", TEAL)], foreground=[("readonly", TEXT)])
    for name, base, hover, fg, edge in (
            ("Uwf.TButton", "#292f34", "#343c42", TEXT, "#414a50"),
            ("Primary.Uwf.TButton", TEAL, "#88e4d3", INK, TEAL)):
        style.configure(name, padding=(unit(13), unit(7)), font=bold, width=0,
                        relief="flat", borderwidth=1, foreground=fg, anchor="center",
                        background=base, bordercolor=edge, lightcolor=base, darkcolor=base,
                        focuscolor=fg, shiftrelief=0)
        colors = [("disabled", "#22272b"), ("pressed", "#429b90" if fg == INK else BG),
                  ("active", hover)]
        style.map(name, relief=[("pressed", "flat")], foreground=[("disabled", DIM)],
                  background=colors, lightcolor=colors, darkcolor=colors,
                  bordercolor=[("disabled", LINE), ("focus", TEXT), ("active", hover)])
    return normal


class Installer:
    def __init__(self, root, path=None):
        self.root, self.game = root, path
        self.result = self.future = None
        self.blocked = False
        self.path = tk.StringVar(root)
        root.title("BATTLETECH · Ultrawide fixes")
        root.configure(background=BG)
        scale = min(root.winfo_fpixels("1i") / 96, root.winfo_screenheight() / 460,
                    root.winfo_screenwidth() / 660)
        self.px = lambda n: round(n * scale)
        u = self.px
        normal = styles(root, u)
        self.icons = [monitor_icon(root, n) for n in (16, 24, 32, 48, 64, 128)]
        root.iconphoto(True, *self.icons)
        content = ttk.Frame(root, style="Uwf.TFrame", padding=(u(24), u(19), u(24), u(20)))
        content.pack(fill="both", expand=True)
        content.columnconfigure(0, weight=1)
        title = ttk.Frame(content, style="Uwf.TFrame")
        title.grid(row=0, column=0, sticky="ew")
        self.mark = monitor_icon(root, u(36))
        ttk.Label(title, style="Uwf.TLabel", image=self.mark).pack(side="left", padx=(0, u(10)))
        ttk.Label(title, text="BATTLETECH", style="Title.Uwf.TLabel").pack(side="left")
        ttk.Label(title, text="Ultrawide fixes", style="Subtitle.Uwf.TLabel").pack(
            side="left", padx=u(12), pady=(u(5), 0))
        self.badge = ttk.Label(title, style="Status.Uwf.TLabel")
        self.badge.pack(side="right")

        ttk.Label(content, text="Game folder", style="Small.Uwf.TLabel").grid(
            row=1, column=0, sticky="w", pady=(u(16), u(5)))
        folder = ttk.Frame(content, style="Uwf.TFrame")
        folder.grid(row=2, column=0, sticky="ew")
        folder.columnconfigure(0, weight=1)
        self.entry = ttk.Entry(folder, style="Uwf.TEntry", textvariable=self.path, state="readonly",
                               font=normal, width=24, takefocus=True)
        self.entry.grid(row=0, column=0, sticky="nsew")
        self.browse = ttk.Button(folder, style="Uwf.TButton", text="Browse…", command=self.choose)
        self.browse.grid(row=0, column=1, padx=u(8))
        self.refresh = ttk.Button(folder, style="Uwf.TButton", text="Refresh", command=self.scan)
        self.refresh.grid(row=0, column=2)

        # Error details occupy no space while the installation is healthy.
        self.message = ttk.Label(content, style="Small.Uwf.TLabel", foreground=ALERT,
                                 anchor="w", justify="left", wraplength=u(555))
        actions = ttk.Frame(content, style="Uwf.TFrame")
        actions.grid(row=4, column=0, sticky="sew", pady=(u(18), 0))
        content.rowconfigure(4, weight=1)
        self.restore = ttk.Button(actions, style="Uwf.TButton", text="Restore Original",
                                  command=self.restore_original)
        self.restore.pack(side="left")
        self.apply = ttk.Button(actions, text="Install", width=10, style="Primary.Uwf.TButton",
                                command=self.install_all)
        self.apply.pack(side="right")

        root.bind("<Control-o>", lambda _: self.choose())
        root.bind("<F5>", lambda _: self.scan())
        root.bind("<Escape>", lambda _: self.close())
        root.bind("<Return>", self.activate)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.update_idletasks()
        root.minsize(max(u(610), root.winfo_reqwidth()), root.winfo_reqheight())
        self.scan()

    def close(self):
        if not self.future:
            self.root.destroy()

    def activate(self, event):
        if isinstance(event.widget, ttk.Button):
            event.widget.invoke()
            return "break"

    def choose(self):
        if self.future:
            return
        path = filedialog.askdirectory(parent=self.root, title="Select the BATTLETECH game folder",
                                       initialdir=self.game or Path.home(), mustexist=True)
        if path:
            self.game = Path(path)
            self.scan()

    def scan(self):
        if not self.future:
            self.start("status")

    def install_all(self):
        if self.apply.instate(["disabled"]):
            return
        if self.result.state not in ("restore", "stage2"):
            if not messagebox.askokcancel(
                    "Replace custom configuration?",
                    "Update replaces your custom configuration with all four fixes and Feathered Blur. "
                    "Use the CLI to keep individual settings.",
                    parent=self.root, icon="warning", default="cancel"):
                return
        self.start(RECOMMENDED)

    def restore_original(self):
        if self.restore.instate(["!disabled"]):
            self.start("restore")

    def start(self, action):
        inspecting = action == "status"
        self.path.set(str(self.game) if self.game else "Looking for BATTLETECH in Steam…")
        future = self.future = Future()
        self.controls()
        self.status("Checking" if inspecting else "Working")
        # No Tk work off the UI thread. Poll only while a file operation is active.
        args = self.game, action, None if inspecting else self.result

        def worker():
            try:
                future.set_result(operate(*args))
            except Exception as error:
                future.set_exception(error)

        Thread(target=worker, name="BATTLETECH files").start()
        self.root.after(25, self.finish, action)

    def finish(self, action):
        if not self.future.done():
            self.root.after(25, self.finish, action)
            return
        future, self.future = self.future, None
        problem = future.exception()
        if problem is None:
            self.game, self.result, problem = future.result()
        else:
            self.result = None
        self.blocked = problem is not None
        self.path.set(str(self.game) if self.game else "No game folder selected")
        self.entry.xview_moveto(1)
        self.controls()
        if problem:
            label, message = explain(problem, action != "status")
            self.status(label, alert=True)
            self.message.configure(text=message)
            self.message.grid(row=3, column=0, sticky="ew", pady=(self.px(13), 0))
        else:
            self.status("Compatible")
            self.message.grid_remove()
            self.message.configure(text="")

    def controls(self):
        busy = bool(self.future)
        ready = bool(self.result and not self.blocked and not busy)
        state = self.result.state if self.result else None
        self.apply.configure(text=primary_label(state))
        for button in (self.refresh, self.browse):
            enable(button, not busy)
        enable(self.apply, ready and state != RECOMMENDED)
        enable(self.restore, ready and state != "restore")

    def status(self, text, alert=False):
        self.badge.configure(text=text, background="#3b3026" if alert else "#203834",
                             foreground=ALERT if alert else TEAL)


def enable(widget, on):
    widget.state(["!disabled" if on else "disabled"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_dir", nargs="?", type=Path, help="override Steam discovery")
    args = parser.parse_args()
    if os.name == "nt" and tk.TkVersion < 9:
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    Installer(root, args.game_dir)
    root.mainloop()


if __name__ == "__main__":
    main()
