"""Exercise real Tk widgets against temporary copies. Requires a graphical session."""
import gc
from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch

import gui
import install
from platform_io import GameRunning
from profiles import LINUX, WINDOWS, OPTIONS
from test_profiles import stock


class StyleTests(unittest.TestCase):
    def test_installer_preserves_dialog_styles(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display required: {error}")
        root.withdraw()
        self.addCleanup(root.destroy)
        style = gui.ttk.Style(root)

        def defaults():
            # Tk's directory list uses Treeview for rows and the focused
            # entry's selection colours. Keep the platform defaults, even
            # when they differ from those on the development desktop.
            return (style.theme_use(), {
                (name, option, state): style.lookup(name, option, state)
                for name in (".", "Treeview", "TEntry", "TButton", "TFrame", "TLabel")
                for option in ("foreground", "background", "fieldbackground",
                               "selectforeground", "selectbackground", "font", "padding")
                for state in ((), ("focus",), ("readonly",), ("selected",))
            })

        original = defaults()
        with patch.object(gui.Installer, "scan"):
            ui = gui.Installer(root)
        self.assertEqual(defaults(), original)
        self.assertEqual(style.lookup(ui.entry["style"], "foreground", ("readonly",)), gui.TEXT)
        self.assertEqual(style.lookup(ui.apply["style"], "background"), gui.TEAL)
        self.assertEqual(style.lookup(ui.browse["style"], "foreground"), gui.TEXT)


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {p.name: stock(p) for p in (LINUX, WINDOWS)}
        try:
            root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"Tk display required: {error}") from error
        root.withdraw()
        root.destroy()

    def setUp(self):
        # Finalise the previous test's Tcl objects on the Tk thread, before
        # any file worker can trigger collection of a discarded interpreter.
        gc.collect()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name).resolve() / "Game folder Ω"
        self.directory = self.game / install.MANAGED
        self.directory.mkdir(parents=True)
        self.live = self.directory / install.DLL
        self.backup = self.directory / install.BACKUP
        self.live.write_bytes(self.sources["Linux"])
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.discovery = self.enter_patch(install, "discover_game", return_value=self.game)
        self.confirm = self.enter_patch(gui.messagebox, "askokcancel", return_value=True)
        self.closed = self.enter_patch(install, "check_game_closed", return_value=None)

    def enter_patch(self, obj, name, **kwargs):
        change = patch.object(obj, name, **kwargs)
        self.addCleanup(change.stop)
        return change.start()

    def open(self):
        self.ui = gui.Installer(self.root)
        self.wait()
        return self.ui

    def wait(self):
        deadline = time.monotonic() + 15
        while self.ui.future:
            self.root.update()
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.005)
        self.root.update_idletasks()

    def click(self, widget):
        self.assertTrue(widget.instate(["!disabled"]))
        widget.invoke()
        self.wait()

    def blocked(self):
        for widget in (self.ui.restore, self.ui.apply):
            self.assertTrue(widget.instate(["disabled"]))

    def test_install_restore_and_reinstall(self):
        ui = self.open()
        self.discovery.assert_called_once()
        self.assertEqual(ui.apply["text"], "Install")
        self.assertFalse(ui.message.winfo_manager())
        self.assertEqual(ui.message["text"], "")
        self.assertTrue(ui.restore.instate(["disabled"]))
        self.assertFalse(self.backup.exists())
        ui.apply.invoke()
        self.blocked()
        self.wait()
        self.assertEqual(install.digest(self.live.read_bytes()), LINUX.hashes["install-all-blur"])
        self.assertEqual(ui.apply["text"], "Installed")
        self.assertTrue(ui.apply.instate(["disabled"]))
        self.assertEqual(ui.result.backup, "verified")
        self.assertFalse(ui.message.winfo_manager())
        first = self.backup.stat()
        unchanged = self.live.stat()
        ui.apply.invoke()
        self.assertIsNone(ui.future)
        self.click(ui.refresh)
        self.assertTrue(ui.apply.instate(["disabled"]))
        self.assertEqual(unchanged.st_mtime_ns, self.live.stat().st_mtime_ns)
        self.click(ui.restore)
        self.assertEqual(ui.apply["text"], "Install")
        self.assertEqual(ui.result.backup, "verified")
        self.assertFalse(ui.message.winfo_manager())
        self.assertTrue(ui.restore.instate(["disabled"]))
        self.assertEqual(self.live.read_bytes(), self.sources["Linux"])
        self.click(ui.apply)
        self.assertEqual(ui.result.state, "install-all-blur")
        self.assertEqual(self.backup.stat().st_ino, first.st_ino)
        self.assertEqual(self.backup.stat().st_mtime_ns, first.st_mtime_ns)
        self.assertEqual(self.backup.read_bytes(), self.sources["Linux"])
        self.confirm.assert_not_called()

    def test_all_recognised_button_states(self):
        ui = self.open()
        for state in (*OPTIONS, "stage2"):
            with self.subTest(state=state):
                # Exercise the presentation of every state without synthesising files.
                ui.result = install.Installation(self.directory, LINUX, state, "", "verified")
                ui.controls()
                self.assertFalse(ui.message.winfo_manager())
                label = {"restore": "Install", "install-all-blur": "Installed"}.get(state, "Update")
                self.assertEqual(ui.apply["text"], label)
                self.assertEqual(ui.apply.instate(["disabled"]), label == "Installed")
                self.assertEqual(ui.restore.instate(["disabled"]), label == "Install")

    def test_cancel_custom_update(self):
        install.execute(self.game, "install-all-fit")
        before = self.live.read_bytes()
        ui = self.open()
        self.assertEqual(ui.apply["text"], "Update")
        self.assertFalse(ui.message.winfo_manager())
        self.confirm.return_value = False
        with patch.object(install, "execute") as execute:
            self.click(ui.apply)
            execute.assert_not_called()
        self.confirm.assert_called_once()
        warning = self.confirm.call_args.args[1]
        self.assertIn("replaces your custom configuration", warning)
        self.assertIn("all four fixes and Feathered Blur", warning)
        self.assertEqual(self.live.read_bytes(), before)
        self.assertEqual(self.backup.read_bytes(), self.sources["Linux"])

    def test_windows_legacy_update(self):
        self.live.write_bytes(self.sources["Windows"])
        install.execute(self.game, "install-terrain-blur-original")
        ui = self.open()
        self.assertEqual(ui.result.profile.name, "Windows")
        self.assertEqual(ui.apply["text"], "Update")
        self.assertFalse(ui.message.winfo_manager())
        self.click(ui.apply)
        self.assertEqual(ui.apply["text"], "Installed")
        self.assertEqual(install.digest(self.live.read_bytes()), WINDOWS.hashes["install-all-blur"])
        self.click(ui.restore)
        self.assertEqual(self.live.read_bytes(), self.sources["Windows"])

    def test_fit_and_partial_updates(self):
        ui = self.open()
        for action in ("install-all-fit", "install", "install-menu-blur", "install-all"):
            with self.subTest(action=action):
                install.execute(self.game, action)
                original = self.backup.stat()
                self.click(ui.refresh)
                self.assertEqual(ui.apply["text"], "Update")
                self.assertEqual(ui.result.state, action)
                self.assertFalse(ui.message.winfo_manager())
                self.click(ui.apply)
                self.assertEqual(ui.result.state, "install-all-blur")
                self.assertEqual(self.backup.stat().st_ino, original.st_ino)
                self.assertEqual(self.backup.read_bytes(), self.sources["Linux"])

    def test_stage2_upgrade(self):
        original = self.sources["Linux"]
        self.backup.write_bytes(original)
        self.live.write_bytes(install.build_stage2(original))
        ui = self.open()
        self.assertEqual(ui.apply["text"], "Update")
        self.assertEqual(ui.result.state, "stage2")
        self.click(ui.apply)
        self.assertEqual(ui.result.state, "install-all-blur")
        self.assertEqual(self.backup.read_bytes(), original)

    def test_manual_browse_and_unsupported(self):
        self.discovery.side_effect = install.DiscoveryError("ambiguous")
        ui = self.open()
        self.blocked()
        self.assertIn("Browse", ui.message["text"])
        dialog = self.enter_patch(gui.filedialog, "askdirectory",
                                  side_effect=[str(self.game.parent), str(self.game), ""])
        self.click(ui.browse)
        self.blocked()
        self.assertIn("Assembly-CSharp.dll", ui.message["text"])
        self.click(ui.browse)
        self.assertEqual(ui.game, self.game)
        self.assertFalse(ui.message.winfo_manager())
        self.click(ui.browse)
        self.assertEqual(dialog.call_count, 3)
        self.assertEqual(ui.game, self.game)
        for damaged in (b"partial", b"x" * LINUX.size):
            self.live.write_bytes(damaged)
            self.click(ui.refresh)
            self.blocked()
            self.assertEqual(ui.badge["text"], "Unsupported")
            self.assertIsNone(ui.result)
            self.assertEqual(self.live.read_bytes(), damaged)
            self.assertFalse(self.backup.exists())

    def test_invalid_or_missing_backup(self):
        install.execute(self.game, "install-all-fit")
        self.backup.unlink()
        ui = self.open()
        self.blocked()
        self.assertIn("missing", ui.message["text"])
        self.assertIn("verify game files in Steam", ui.message["text"])
        self.assertIn(install.BACKUP, ui.message["text"])
        self.assertEqual(ui.message.winfo_manager(), "grid")
        self.backup.write_bytes(self.sources["Windows"])
        self.click(ui.refresh)
        self.blocked()
        self.assertIn("invalid", ui.message["text"])
        self.assertIn("Patched DLL", ui.message["text"])
        self.assertNotIn("moving", ui.message["text"])
        self.assertEqual(install.digest(self.live.read_bytes()), LINUX.hashes["install-all-fit"])
        self.assertEqual(self.backup.read_bytes(), self.sources["Windows"])

    def test_backup_recovery_on_stock(self):
        self.backup.write_bytes(b"damaged")
        ui = self.open()
        self.blocked()
        self.assertEqual(ui.badge["text"], "Backup issue")
        self.assertIn("DLL is stock", ui.message["text"])
        self.assertIn("moving it out", ui.message["text"])
        self.assertEqual(self.backup.read_bytes(), b"damaged")
        self.assertEqual(self.live.read_bytes(), self.sources["Linux"])
        with patch.object(install, "verify", side_effect=PermissionError()):
            self.click(ui.refresh)
            self.blocked()
            self.assertIn("permissions", ui.message["text"])
            self.assertNotIn("moving", ui.message["text"])
        preserved = self.game / "preserved.bak"
        self.backup.rename(preserved)
        self.click(ui.refresh)
        self.assertEqual(ui.badge["text"], "Compatible")
        self.click(ui.apply)
        self.assertEqual(self.backup.read_bytes(), self.sources["Linux"])
        self.click(ui.restore)
        self.assertEqual(self.live.read_bytes(), self.sources["Linux"])
        self.assertEqual(preserved.read_bytes(), b"damaged")

    def test_running_and_late_start(self):
        self.closed.side_effect = GameRunning()
        ui = self.open()
        self.blocked()
        self.assertIn("Close BATTLETECH", ui.message["text"])
        self.closed.side_effect = None
        self.click(ui.refresh)
        self.closed.side_effect = [None, GameRunning()]
        self.click(ui.apply)
        self.blocked()
        self.assertEqual(ui.badge["text"], "Game running")
        self.assertEqual(self.live.read_bytes(), self.sources["Linux"])
        self.assertEqual(self.backup.read_bytes(), self.sources["Linux"])
        self.assertFalse(list(self.directory.glob(".uwf-bt-*")))

    def test_change_after_inspection(self):
        ui = self.open()
        install.execute(self.game, "install-terrain")
        self.click(ui.apply)
        self.blocked()
        self.assertEqual(ui.badge["text"], "Files changed")
        self.assertEqual(install.digest(self.live.read_bytes()), LINUX.hashes["install-terrain"])
        self.click(ui.refresh)
        self.assertEqual(ui.result.state, "install-terrain")
        self.assertEqual(ui.apply["text"], "Update")
        self.assertTrue(ui.apply.instate(["!disabled"]))

    def test_minimal_layout_and_icon(self):
        ui = self.open()

        def descendants(parent):
            for child in parent.winfo_children():
                yield child
                yield from descendants(child)

        widgets = list(descendants(self.root))
        self.assertFalse(any(isinstance(w, (gui.ttk.Checkbutton, gui.ttk.Radiobutton))
                             for w in widgets))
        labels = [str(w["text"]) for w in widgets if isinstance(w, gui.ttk.Label)]
        self.assertEqual([label for label in labels if label],
                         ["BATTLETECH", "Ultrawide fixes", "Compatible", "Game folder"])
        self.assertFalse(ui.message.winfo_manager())
        self.assertEqual(self.root.minsize()[0], ui.px(610))
        self.assertLess(self.root.minsize()[1], ui.px(250))
        self.assertEqual([icon.width() for icon in ui.icons], [16, 24, 32, 48, 64, 128])
        for icon in ui.icons:
            self.assertTrue(icon.transparency_get(0, 0))
            self.assertFalse(icon.transparency_get(icon.width()//2, icon.height()//2))

    def test_keyboard_and_scaled_layout(self):
        self.root.tk.call("tk", "scaling", 2.0)
        ui = self.open()
        self.root.deiconify()
        self.root.update()
        for button in (ui.browse, ui.refresh, ui.apply, ui.restore):
            self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
        ui.browse.focus_force()
        self.root.update()
        ui.browse.event_generate("<Tab>")
        self.root.update()
        self.assertEqual(self.root.focus_get(), ui.refresh)
        ui.refresh.event_generate("<Tab>")
        self.root.update()
        self.assertEqual(self.root.focus_get(), ui.apply)
        self.assertFalse(self.backup.exists())
        ui.apply.event_generate("<Return>")
        self.wait()
        self.assertEqual(ui.apply["text"], "Installed")
        self.assertTrue(ui.restore.instate(["!disabled"]))


if __name__ == "__main__":
    unittest.main()
