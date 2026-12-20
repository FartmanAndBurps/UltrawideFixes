"""Build one Windows GUI bundle from a clean, source-only staging directory."""
import argparse
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile


NAME = "BATTLETECH-Ultrawide"
SOURCES = ("gui", "install", "platform_io", "profiles", "engine",
           "cinematics", "menu", "menu_image")
# Declare awareness before Tk creates any windows. PyInstaller supplies the
# asInvoker execution level and the Common Controls dependency.
MANIFEST = """<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1">
    <application>
      <supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/>
    </application>
  </compatibility>
  <application xmlns="urn:schemas-microsoft-com:asm.v3">
    <windowsSettings>
      <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true/pm</dpiAware>
      <dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2, PerMonitor</dpiAwareness>
      <longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware>
    </windowsSettings>
  </application>
</assembly>"""


def write_icon(path):
    """Use the same transparent monitor at each size as the Tk window."""
    import tkinter as tk
    from gui import monitor_icon

    root = tk.Tk()
    root.withdraw()
    sizes = (16, 24, 32, 48, 64, 128, 256)
    images = []
    try:
        for size in sizes:
            png = path.with_suffix(".png")
            monitor_icon(root, size).write(str(png), format="png")
            images.append(png.read_bytes())
    finally:
        root.destroy()
    offset = 6 + 16 * len(sizes)
    with path.open("xb") as icon:
        icon.write(struct.pack("<HHH", 0, 1, len(sizes)))
        for size, data in zip(sizes, images):
            # A zero width or height denotes 256 pixels in the ICO directory.
            icon.write(struct.pack("<BBBBHHII", size % 256, size % 256,
                                   0, 0, 1, 32, len(data), offset))
            offset += len(data)
        icon.writelines(images)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("onedir", "onefile"))
    parser.add_argument("output", type=Path, help="new directory outside the source tree")
    args = parser.parse_args()
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        parser.error("Build with 64-bit Python on Windows.")
    source = Path(__file__).resolve().parent
    output = args.output.resolve()
    if output == source or source in output.parents or output.exists():
        parser.error("Choose a new output directory outside the source tree.")
    with tempfile.TemporaryDirectory(prefix="uwf-build-") as temp:
        stage = Path(temp)
        for module in SOURCES:
            shutil.copyfile(source / (module + ".py"), stage / (module + ".py"))
        write_icon(stage / "monitor.ico")
        (stage / "app.manifest").write_text(MANIFEST, encoding="utf-8")
        output.mkdir(parents=True)
        subprocess.run([
            sys.executable, "-I", "-m", "PyInstaller", "--" + args.mode,
            "--windowed", "--noupx", "--name", NAME, "--icon", "monitor.ico",
            "--manifest", "app.manifest", "--distpath", str(output), "gui.py",
        ], cwd=stage, check=True)


if __name__ == "__main__":
    main()
