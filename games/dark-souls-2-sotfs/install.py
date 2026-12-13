#!/usr/bin/env python3
"""Install or uninstall Dark Souls II SotFS Ultrawide Fix on Linux or Windows."""

import argparse
from contextlib import ExitStack, contextmanager
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

if os.name == "nt":
    import windows_support
else:
    import fcntl

APP_ID = "335300"
BUILD = "9527516"
EXE = "DarkSoulsII.exe"
BACKUP = "DarkSoulsII.exe.uwf-stock-9527516.bak"
PATCH_DATA = Path(__file__).with_name("patches.json")
TEMP_PREFIX = ".uwf-ds2-"
EXE_SIZE = 28_200_992
STOCK_HASH = "0045931b8914504531b7864a9488d396dc50cbaf524964016e1d69c3d1173131"
PRESET_HASHES = {
    0: "7a1157493a059f2dc67e54c7e60544233b12e521680106a8746c45692863f7a1",
    25: "db88c3f9c5cb070a3551528fdfe99d75fb8fcaf91850dff94c3ee1b318da3d17",
    50: "f88c78fe9881af746e07d22958f0730c6d88707ee972811571ba3352503f75f2",
    75: "6109642e7a88b934c2e30de9e8826a99062eeabe8336b23da3167d3ab7a63b61",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_executable(path):
    if os.name == "nt":
        return windows_support.read_executable(path)
    # O_NOFOLLOW also protects the final path component if it changes after lookup.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"Expected a regular executable file at {path}")
        data = stream.read()
    return data, stat.S_IMODE(info.st_mode) & 0o777


def verify_stock(data, path):
    if len(data) != EXE_SIZE or digest(data) != STOCK_HASH:
        raise ValueError(f"Stock executable checksum mismatch: {path}")


def build_image(stock, distance):
    verify_stock(stock, "patch input")
    patch = json.loads(PATCH_DATA.read_text(encoding="utf-8"))
    output = bytearray(stock)
    for records in (patch["ultrawide"], patch["camera"][str(distance)]):
        end = 0
        for offset, encoded in records:
            replacement = bytes.fromhex(encoded)
            stop = offset + len(replacement)
            if not replacement or not end <= offset < stop <= EXE_SIZE:
                raise ValueError("Invalid patch span.")
            output[offset:stop] = replacement
            end = stop
    if digest(output) != PRESET_HASHES[distance]:
        raise ValueError("Patched executable checksum mismatch. Check the release archive.")
    return output


# Steam's libraryfolders.vdf can contain legacy path strings or nested entries.
VDF_TOKEN = re.compile(r'\s+|//[^\n]*|"((?:[^"\\]|\\.)*)"|([{}])|([^\s"{}]+)')


def read_vdf(path):
    content = path.read_text(encoding="utf-8-sig")
    tokens = []
    pos = 0
    while pos < len(content):
        match = VDF_TOKEN.match(content, pos)
        if match is None:
            raise ValueError(f"Invalid Steam metadata: {path}")
        pos = match.end()
        quoted, brace, bare = match.groups()
        if quoted is not None:
            tokens.append((False, re.sub(r'\\(["\\])', r'\1', quoted)))
        elif brace or bare:
            tokens.append((bool(brace), brace or bare))

    root = {}
    stack = [root]
    index = 0
    while index < len(tokens):
        symbol, key = tokens[index]
        index += 1
        if symbol and key == "}" and len(stack) > 1:
            stack.pop()
            continue
        if symbol or index == len(tokens):
            raise ValueError(f"Invalid Steam metadata: {path}")
        symbol, value = tokens[index]
        index += 1
        if symbol:
            if value != "{":
                raise ValueError(f"Invalid Steam metadata: {path}")
            child = {}
            stack[-1][key.casefold()] = child
            stack.append(child)
        else:
            stack[-1][key.casefold()] = value
    if len(stack) != 1:
        raise ValueError(f"Invalid Steam metadata: {path}")
    return root


def steam_roots():
    if os.name == "nt":
        return windows_support.steam_roots()
    home = Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    return (home / ".steam/steam", home / ".steam/root", data / "Steam",
            home / ".var/app/com.valvesoftware.Steam/data/Steam")


def discover_games():
    libraries = set()
    for root in steam_roots():
        libraries.add(root)
        try:
            folders = read_vdf(root / "steamapps/libraryfolders.vdf").get("libraryfolders", {})
            for key, entry in folders.items():
                if not key.isdecimal():
                    continue
                location = entry.get("path") if isinstance(entry, dict) else entry
                if isinstance(location, str) and Path(location).is_absolute():
                    libraries.add(Path(location))
        except (OSError, ValueError, AttributeError):
            continue

    games = set()
    for library in libraries:
        steamapps = library / "steamapps"
        try:
            entry = read_vdf(steamapps / f"appmanifest_{APP_ID}.acf").get("appstate", {})
            directory = entry.get("installdir", "")
            if entry.get("appid") != APP_ID or not isinstance(directory, str) or (
                Path(directory).name != directory or directory in ("", ".", "..")
            ):
                continue
            game = steamapps / "common" / directory / "Game"
            if (game / EXE).is_file():
                games.add(game.resolve(strict=True))
        except (OSError, ValueError, AttributeError):
            continue
    return sorted(games)


def game_directory(given):
    if given is None:
        choices = discover_games()
        if len(choices) == 1:
            return choices[0]
        if len(choices) > 1 and sys.stdin.isatty():
            for index, choice in enumerate(choices, start=1):
                print(f"{index}. {choice}")
            number = input("Select the Steam installation: ").strip()
            if number.isdecimal() and 1 <= int(number) <= len(choices):
                return choices[int(number) - 1]
            raise ValueError("Invalid installation selection.")
        if choices:
            print("Steam installations found:", *choices, sep="\n")
        raise ValueError("Pass the game directory from Steam's Browse local files.")
    directory = given.expanduser().resolve(strict=True)
    for candidate in (directory, directory / "Game"):
        if (candidate / EXE).exists() or (candidate / EXE).is_symlink():
            return candidate
    raise ValueError(f"Could not find {EXE} in {directory} or its Game subdirectory.")


def process_name(raw):
    return raw.replace("\\", "/").rsplit("/", 1)[-1].casefold()


def check_game_closed(proc=Path("/proc")):
    if os.name == "nt":
        windows_support.check_game_closed(EXE)
        return
    # Wine commonly puts the Windows executable in comm or argv[0].
    for pid in proc.iterdir():
        if not pid.name.isdecimal():
            continue
        try:
            comm = process_name((pid / "comm").read_text(errors="replace").strip())
            if comm == EXE.casefold():
                raise ValueError("Close Dark Souls II before changing the executable.")
            args = (pid / "cmdline").read_bytes().decode(errors="replace").split("\0")
            launcher = process_name(args[0])
            game_args = args[1:] if launcher.startswith(("wine", "proton")) else ()
            if any(process_name(arg) == EXE.casefold() for arg in (args[0], *game_args)):
                raise ValueError("Close Dark Souls II before changing the executable.")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue


@contextmanager
def stage_file(game, data, mode):
    with tempfile.NamedTemporaryFile(prefix=TEMP_PREFIX, dir=game, delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            if os.name != "nt":
                os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
            stream.close()
            staged_data, _ = read_executable(staged)
            if digest(staged_data) != digest(data):
                raise ValueError(f"Failed to verify staged file in {game}.")
            yield staged
        finally:
            staged.unlink(missing_ok=True)


def current_state(game):
    exe = game / EXE
    data, mode = read_executable(exe)
    current_hash = digest(data)
    if len(data) != EXE_SIZE:
        return data, mode, current_hash, None
    if current_hash == STOCK_HASH:
        return data, mode, current_hash, "vanilla"
    distance = next((preset for preset, expected in PRESET_HASHES.items()
                     if current_hash == expected), None)
    return data, mode, current_hash, distance


def preset_label(distance):
    if distance == "vanilla":
        return "Unmodified game"
    if distance is None:
        return "Unrecognized executable"
    return "Stock camera" if distance == 0 else f"+{distance}% camera distance"


def report_temporary_files(game):
    for path in sorted(game.glob(f"{TEMP_PREFIX}*")):
        print(f"Possible leftover installer temporary file: {str(path)!r}. Kept in place.",
              file=sys.stderr)


@contextmanager
def installer_lock(game, *, exclusive):
    message = ("Another installer is using this game directory." if exclusive else
               "An installer is active in this game directory. Retry status after it finishes.")
    if os.name == "nt":
        with ExitStack() as stack:
            try:
                stack.enter_context(windows_support.lock_game(game, exclusive=exclusive))
            except BlockingIOError as error:
                raise ValueError(message) from error
            yield None
        return
    descriptor = os.open(game, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            operation = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            fcntl.flock(descriptor, operation | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError(message) from error
        yield descriptor
    finally:
        os.close(descriptor)


def status(game):
    with installer_lock(game, exclusive=False):
        report_temporary_files(game)
        return show_status(game)


def show_status(game):
    _, _, current_hash, state = current_state(game)
    print(f"Game directory: {game}")
    print(f"Executable: {preset_label(state)}")
    print(f"SHA-256: {current_hash}")
    backup = game / BACKUP
    try:
        verify_stock(read_executable(backup)[0], backup)
    except FileNotFoundError:
        print("Stock backup: absent")
    except (OSError, ValueError) as error:
        print(f"Stock backup: invalid ({error})")
        return 1
    else:
        print(f"Stock backup: verified ({backup})")
    if state is None:
        print(f"Expected Steam build {BUILD}. The build is unsupported or the executable has other changes.")
        return 1
    return 0


def choose_distance(action, state, distance):
    if distance is not None:
        return distance
    default = 50 if action == "install" else state
    if not sys.stdin.isatty():
        if action == "install":
            return default
        raise ValueError("Pass --distance 0, 25, 50 or 75 for a non-interactive preset change.")
    print("Camera distance options: 0 (Stock), 25, 50 (recommended), 75.")
    answer = input(f"Camera distance increase [{default}]: ").strip()
    if answer and answer not in {str(preset) for preset in PRESET_HASHES}:
        raise ValueError("Choose 0, 25, 50 or 75.")
    return int(answer) if answer else default


def commit_backup(staged, backup, live, descriptor):
    if os.name == "nt":
        windows_support.move_staged(staged, backup, live=live, replace=False)
        return
    # The link is atomic and refuses an existing path, including a symlink.
    try:
        os.link(staged, backup)
    except OSError as error:
        if error.errno in (errno.EOPNOTSUPP, errno.ENOSYS, errno.EPERM, errno.EXDEV):
            raise ValueError(
                "Could not create the stock backup because this filesystem or mount "
                "does not allow hard links. Use Steam's Storage settings to move the "
                "game to a writable library on a filesystem that supports hard links."
            ) from error
        raise
    os.fsync(descriptor)


def commit_executable(staged, live, descriptor):
    if os.name == "nt":
        windows_support.move_staged(staged, live, live=live, replace=True)
    else:
        os.replace(staged, live)
        os.fsync(descriptor)


def change_installation(game, action, distance=None, stock_backup=None):
    with installer_lock(game, exclusive=True) as descriptor:
        report_temporary_files(game)
        check_game_closed()
        current, mode, current_hash, state = current_state(game)
        if state is None:
            raise ValueError(f"Unrecognized executable SHA-256 {current_hash}. "
                             f"Expected Steam build {BUILD} or a matching Ultrawide Fix preset.")
        if state == "vanilla" and action != "install":
            if action == "uninstall":
                print("The executable is already stock.")
                return
            raise ValueError("Install the fix before changing camera distance.")

        if action != "uninstall":
            if action == "install" and state != "vanilla" and stock_backup is not None and distance is None:
                distance = state
            else:
                distance = choose_distance(action, state, distance)
        backup = game / BACKUP
        try:
            stock, _ = read_executable(backup)
        except FileNotFoundError:
            if action != "install":
                raise ValueError(f"Missing verified stock backup: {backup}") from None
            if state == "vanilla":
                stock = current
            elif stock_backup is not None:
                stock, _ = read_executable(stock_backup.expanduser())
            else:
                raise ValueError("Supply the stock executable with --stock-backup to adopt this preset.") from None
            verify_stock(stock, stock_backup if stock_backup is not None else game / EXE)
            need_backup = True
        else:
            verify_stock(stock, backup)
            need_backup = False

        output = stock if action == "uninstall" else build_image(stock, distance)
        expected = STOCK_HASH if action == "uninstall" else PRESET_HASHES[distance]

        if need_backup:
            with stage_file(game, stock, mode) as staged:
                commit_backup(staged, backup, game / EXE, descriptor)
            verify_stock(read_executable(backup)[0], backup)

        if expected != current_hash:
            with stage_file(game, output, mode) as staged:
                if current_state(game)[2] != current_hash:
                    raise ValueError("The live executable changed during staging.")
                check_game_closed()
                commit_executable(staged, game / EXE, descriptor)
            if current_state(game)[2] != expected:
                raise ValueError(f"Final verification failed. Verified stock backup: {backup}")

        print(f"{preset_label('vanilla' if action == 'uninstall' else distance)} verified in {game}")
        print(f"Stock backup retained at {backup}")


def main(argv=None):
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10 or later is required.")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("install", "change-camera", "status", "uninstall"):
        command = commands.add_parser(action)
        command.add_argument("game_dir", nargs="?", type=Path, help="override Steam discovery")
        if action in ("install", "change-camera"):
            command.add_argument("--distance", type=int, choices=PRESET_HASHES,
                                 help="camera distance increase percent (0 for stock distance)")
        if action == "install":
            command.add_argument("--stock-backup", type=Path, help="verified original EXE for adoption")
    args = parser.parse_args(argv)
    try:
        game = game_directory(args.game_dir)
        if args.action == "status":
            return status(game)
        change_installation(game, args.action, getattr(args, "distance", None),
                            getattr(args, "stock_backup", None))
    except (OSError, ValueError, KeyError, TypeError, EOFError) as error:
        parser.exit(1, f"Error: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
