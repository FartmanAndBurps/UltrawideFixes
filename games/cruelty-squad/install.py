"""Install or uninstall Cruelty Squad Ultrawide Fix on Windows or Linux with Proton."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

WINDOWS = sys.platform == "win32"
if WINDOWS:
    import windows_support
else:
    import fcntl

SOURCE = Path(__file__).resolve().parent
EXE = "crueltysquad.exe"
GAME_EXE_HASH = "402486c5f096d311ca77913e4c4bdb188485665f255f900f16efb1b7f1dff0e3"
MANIFEST = ".uwf-cruelty-squad.json"
LOCK = ".uwf-cruelty-squad.lock"
VERSION = "1.1.0"
PACKAGE_ID = f"cruelty-squad-ultrawide/{VERSION}"
SUPPORTED_PACKAGES = {PACKAGE_ID, "cruelty-squad-ultrawide/1.0.0", "cruelty-squad-ultrawide/rc2"}
PACK, BOOTSTRAP, OVERRIDE = "uwf_presets.pck", "uwf_presets_bootstrap.gd", "override.cfg"
MANAGED = (PACK, BOOTSTRAP, OVERRIDE)
CONFLICTS = {MANIFEST, *MANAGED, "modloader.gd", "modloader.gdc", "mods"}
DIAGNOSTICS = ("uwf_m1_", "uwf_display_")


def sha256(path):
    digest = hashlib.sha256()
    with (windows_support.open_regular(path) if WINDOWS else path.open("rb")) as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def check_game_closed():
    if WINDOWS:
        windows_support.check_game_closed(EXE)
        return
    for path in Path("/proc").glob("[0-9]*/comm"):
        try:
            name = path.read_text(errors="replace").strip().casefold()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        # Linux truncates the Windows process name in /proc/<pid>/comm.
        if name.startswith("crueltysquad"):
            raise ValueError("Close Cruelty Squad before changing the installation.")


@contextmanager
def lock_game(game):
    if WINDOWS:
        with windows_support.lock_game(game, LOCK):
            yield
        return
    directory = os.open(game, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(directory)


def proton_path(path, prefix):
    drives = prefix / "dosdevices"
    if not drives.is_dir():
        raise ValueError(f"Proton pfx has no dosdevices directory: {prefix}")
    candidates = []
    for mapping in drives.iterdir():
        if not re.fullmatch(r"[a-zA-Z]:", mapping.name):
            continue
        try:
            root = mapping.resolve(strict=True)
            relative = path.relative_to(root)
        except (FileNotFoundError, ValueError):
            continue
        if root.is_dir():
            candidates.append((len(root.parts), mapping.name.upper(), relative))
    if not candidates:
        raise ValueError(f"No Proton drive mapping in {drives} covers {path}")
    _, drive, relative = max(candidates, key=lambda entry: (entry[0], entry[1]))
    if any(re.search(r'[<>:"\\|?*\x00-\x1f]', part) or part.endswith((" ", "."))
           for part in relative.parts):
        raise ValueError(f"The bootstrap path has a component Wine cannot address: {path}")
    return f"{drive}/{relative.as_posix()}"


def publish_windows(source, destination):
    with source.open("rb") as staged:
        output = tempfile.NamedTemporaryFile(
            dir=destination.parent, prefix="uwf-cruelty-squad-", suffix=".tmp", delete=False
        )
        temporary = Path(output.name)
        try:
            with output:
                shutil.copyfileobj(staged, output)
                output.flush()
                os.fsync(output.fileno())
            # A sibling inherits the game directory ACL. Windows rename keeps
            # that ACL and fails if the destination has appeared in the meantime.
            temporary.rename(destination)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise


def install(game, prefix=None):
    conflicts = sorted(
        path.name for path in game.iterdir()
        if path.name.casefold() in CONFLICTS or path.name.casefold().startswith(DIAGNOSTICS)
    )
    if conflicts:
        raise ValueError("Conflicting files or directories already exist: " + ", ".join(conflicts))

    if sha256(game / EXE) != GAME_EXE_HASH:
        raise ValueError("Expected the Windows executable from Steam build 13357464.")
    bootstrap = game / BOOTSTRAP
    bootstrap_path = bootstrap.as_posix() if WINDOWS else proton_path(bootstrap, prefix)
    override = "[autoload]\nMod=" + json.dumps("*" + bootstrap_path, ensure_ascii=False) + "\n"
    with tempfile.TemporaryDirectory(prefix="uwf-cruelty-squad-") as directory:
        staged = Path(directory)
        subprocess.run(
            [sys.executable, str(SOURCE / "build_presets.py"),
             str(game / "crueltysquad.pck"), str(staged / PACK)],
            check=True,
        )
        shutil.copyfile(SOURCE / BOOTSTRAP, staged / BOOTSTRAP)
        (staged / OVERRIDE).write_text(override, encoding="utf-8", newline="\n")
        manifest = {
            "package": PACKAGE_ID,
            "files": {name: sha256(staged / name) for name in MANAGED},
        }
        (staged / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")

        check_game_closed()
        created = []
        try:
            # Record ownership first. Publish override.cfg last so it only sees a complete pack.
            for name in (MANIFEST, *MANAGED):
                destination = game / name
                source_path = staged / name
                if WINDOWS:
                    publish_windows(source_path, destination)
                    created.append(destination)
                else:
                    with source_path.open("rb") as source, destination.open("xb") as output:
                        created.append(destination)
                        shutil.copyfileobj(source, output)
        except BaseException:
            for path in reversed(created):
                path.unlink(missing_ok=True)
            raise
    print(f"Installed {PACKAGE_ID} in {game}")
    print(f"{'Windows' if WINDOWS else 'Proton'} autoload uses {bootstrap_path}")


def uninstall(game):
    manifest_path = game / MANIFEST
    try:
        if WINDOWS:
            with windows_support.open_regular(manifest_path) as stream:
                manifest = json.loads(stream.read().decode("utf-8"))
        else:
            if manifest_path.is_symlink() or not manifest_path.is_file():
                raise FileNotFoundError(manifest_path)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError("No Ultrawide Fix ownership manifest found. No files were removed.") from None
    package = manifest.get("package") if isinstance(manifest, dict) else None
    if not isinstance(package, str) or package not in SUPPORTED_PACKAGES:
        raise ValueError("Unrecognized ownership manifest. No files were removed.")
    files = manifest.get("files")
    if not isinstance(files, dict) or files.keys() != set(MANAGED) or any(
        not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
        for digest in files.values()
    ):
        raise ValueError("Invalid ownership manifest. No files were removed.")

    changed = []
    for name in MANAGED:
        path = game / name
        if WINDOWS:
            try:
                matches = sha256(path) == files[name]
            except FileNotFoundError:
                continue
        else:
            matches = not path.is_symlink() and (not path.exists() or (path.is_file() and sha256(path) == files[name]))
        if not matches:
            changed.append(name)
    if changed:
        raise ValueError("Installed files have changed and were kept: " + ", ".join(changed))

    for name in reversed(MANAGED):
        (game / name).unlink(missing_ok=True)
    manifest_path.unlink()
    print(f"Uninstalled {package} from {game}")


def main():
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10 or later is required.")
    if WINDOWS:
        # A redirected Windows console stream may use a legacy code page.
        sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    install_parser = commands.add_parser("install")
    install_parser.add_argument("game_dir", type=Path, help="folder containing crueltysquad.exe and .pck")
    install_parser.add_argument("--prefix", type=Path, help="Linux only: override the Steam compatdata/1388770/pfx path")
    commands.add_parser("uninstall").add_argument("game_dir", type=Path)
    args = parser.parse_args()
    if WINDOWS and args.command == "install" and args.prefix is not None:
        install_parser.error("--prefix is only used on Linux with Proton.")
    given = args.game_dir.expanduser().absolute()

    try:
        game = given.resolve(strict=True)
        if not game.is_dir():
            raise ValueError(f"Not a game directory: {game}")
        with lock_game(game):
            check_game_closed()
            if args.command == "install":
                prefix = args.prefix
                if not WINDOWS:
                    if prefix is None:
                        if (given.parent.name, given.parent.parent.name) != ("common", "steamapps"):
                            raise ValueError("Pass --prefix with the initialized Proton pfx directory.")
                        prefix = given.parent.parent / "compatdata" / "1388770" / "pfx"
                    prefix = prefix.expanduser().resolve()
                install(game, prefix)
            else:
                uninstall(game)
    except subprocess.CalledProcessError:
        parser.exit(1, "Error: could not build the supplemental pack. No files were installed.\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
