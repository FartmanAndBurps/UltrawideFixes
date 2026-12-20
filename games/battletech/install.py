#!/usr/bin/env python3
"""Select BATTLETECH fixes on Steam Linux and Windows. Each install selects an exact set."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
import tempfile

from engine import build_image, build_stage2, digest, identify
from platform_io import checked_stat, check_game_closed, locked, publish, steam_roots
from profiles import BASES, LINUX, MENU_MODES, OPTIONS, PROFILES, RECOMMENDED, STAGE2_HASH, Profile
from menu_image import EXTRA


APP_ID = "637090"
BUILD = "20387569"
VERSION = "1.9.1-686R"
MANAGED = Path("BattleTech_Data/Managed")
DLL = "Assembly-CSharp.dll"
BACKUP = f"{DLL}.uwf-stock-{BUILD}.bak"
# Keep the original engine keys and Linux API stable. Translate CLI names only at entry.
SIZE = LINUX.size
CODE = 0x39E9E4
TARGETS = dict(LINUX.hashes, uninstall=LINUX.stock)
CLI_ACTIONS = {name: name for name in ("status", *TARGETS)}
CLI_ACTIONS.update({"install": RECOMMENDED, "install-ultrawide": "install"})
(STOCK_HASH, PATCHED_HASH, TERRAIN_HASH, BOTH_HASH, CINEMA_HASH, WIDE_CINEMA_HASH,
 TERRAIN_CINEMA_HASH, ALL_HASH) = (TARGETS[action] for action in BASES)
CINEMA_BASES = {TARGETS[a]: TARGETS[b] for a, b in zip(BASES[4:], BASES)}
MENU_PROFILES = {TARGETS[k]: (TARGETS[BASES[mask]], mode)
                 for k, (mask, mode) in OPTIONS.items() if mode}
MENU_HASHES = {TARGETS[base]: tuple(h for h, (b, _) in MENU_PROFILES.items()
                                   if b == TARGETS[base]) for base in BASES}
SIZES = {p.size + cinema + menu for p in PROFILES
         for cinema in (0, p.cinema_bytes) for menu in (0, EXTRA)}


def description(action):
    if action == "stage2":
        return "Stage 2 (validation only)"
    mask, mode = OPTIONS[action]
    label = ("stock", "Stage 4 (32:9 and desktop enumeration)", "Stage 5 (terrain only)",
             "Stage 5 (Stage 4 ultrawide and terrain recovery)", "Stage 6 (cinematics only)",
             "Stage 6 (ultrawide and cinematics)", "Stage 6 (terrain and cinematics)",
             "Stage 6 (ultrawide, terrain and cinematics)")[mask]
    if mode:
        menu = {"fit": "Fit", "blur": "Feathered Blur", "blur-original": "original Blur"}[mode]
        return f"Stage 7 menu {menu} with {label}"
    return label


STATES = {value: description(key) for key, value in LINUX.hashes.items()}
STATES[STAGE2_HASH] = description("stage2")


class DiscoveryError(ValueError):
    """Steam could not identify a unique game directory."""


class UnsupportedAssembly(ValueError):
    """The selected file is not a supported game assembly."""


def discover_game():
    roots = set(steam_roots())
    libraries = set(roots)
    for root in roots:
        try:
            folders = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8")
        except FileNotFoundError:
            continue
        for path in re.findall(r'(?im)^\s*"path"\s+"([^"]+)"', folders):
            candidate = Path(path.replace("\\\\", "\\"))
            if candidate.is_absolute():
                libraries.add(candidate)

    games = set()
    for library in libraries:
        apps = library / "steamapps"
        game = apps / "common/BATTLETECH"
        if (apps / f"appmanifest_{APP_ID}.acf").is_file() and (game / MANAGED / DLL).is_file():
            games.add(game.resolve(strict=True))
    if len(games) != 1:
        raise DiscoveryError("Could not identify a single Steam installation. Pass the game directory.")
    return games.pop()


def read_file(path):
    info = checked_stat(path)
    if not stat.S_ISREG(info.st_mode) or info.st_size not in SIZES:
        raise UnsupportedAssembly(f"Unexpected file type or size at {path}")
    flags = os.O_RDONLY | (os.O_BINARY if os.name == "nt" else os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(info, opened) or not stat.S_ISREG(opened.st_mode):
            raise ValueError(f"File changed while opening {path}")
        return stream.read(info.st_size + 1), stat.S_IMODE(info.st_mode) & 0o777


def verify(path, expected):
    data, _ = read_file(path)
    if digest(data) != expected:
        raise ValueError(f"Checksum mismatch at {path}")
    return data


@contextmanager
def staged_file(directory, data, mode, expected):
    fd, name = tempfile.mkstemp(dir=directory, prefix=".uwf-bt-")
    path = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            if os.name != "nt":
                os.fchmod(fd, mode)
            os.fsync(fd)
        verify(path, expected)
        yield path
    finally:
        path.unlink(missing_ok=True)


@dataclass(frozen=True)
class Installation:
    directory: Path
    profile: Profile
    state: str
    checksum: str
    backup: str


class BackupError(ValueError):
    def __init__(self, installation):
        self.installation = installation
        if installation.backup == "unreadable":
            message = f"Cannot read {BACKUP}. Check permissions and file access, then retry."
        elif installation.state == "restore":
            message = (f"The game DLL is stock. Preserve the invalid {BACKUP} by moving it "
                       "out of Managed, then recheck the installation.")
        else:
            message = (f"Patched DLL with {installation.backup} {BACKUP}. Recover the matching "
                       "original backup or verify game files in Steam, then recheck.")
        super().__init__(message)


class InstallationChanged(ValueError):
    """The inspected files changed before the user applied the selection."""


def execute(game, action="status", *, previous=None):
    """Perform one locked operation. A GUI write must match its last inspection."""
    directory = game / MANAGED
    for path in (game / "BattleTech_Data", directory):
        checked_stat(path)
    with locked(directory, action == "status") as fd:
        return manage(directory, "restore" if action == "uninstall" else action, fd, previous)


def manage(directory, action, fd, previous):
    live = directory / DLL
    backup = directory / BACKUP
    if action != "status":
        check_game_closed()
    current, mode = read_file(live)
    before = digest(current)
    try:
        profile, state = identify(before)
    except ValueError as error:
        raise UnsupportedAssembly(str(error)) from error

    def snapshot(backup_state):
        return Installation(directory, profile, state, before, backup_state)

    try:
        stock = verify(backup, profile.stock)
    except FileNotFoundError:
        if before != profile.stock:
            raise BackupError(snapshot("missing")) from None
        stock = None
    except OSError as error:
        raise BackupError(snapshot("unreadable")) from error
    except ValueError as error:
        raise BackupError(snapshot("invalid")) from error

    current_state = snapshot("verified" if stock is not None else "absent")
    if previous is not None and current_state != previous:
        raise InstallationChanged("Installation changed. Refresh and review the selection.")
    if action != "status":
        state = action
    expected = before if action == "status" else profile.hashes[action]
    if before != expected:
        original = stock if stock is not None else current
        output = original if expected == profile.stock else build_image(original, expected)
        if stock is None:
            with staged_file(directory, current, mode, profile.stock) as temp:
                publish(temp, backup, fd, replace=False)
        with staged_file(directory, output, mode, expected) as temp:
            verify(temp, expected)
            check_game_closed()
            verify(backup, profile.stock)
            verify(live, before)
            publish(temp, live, fd, replace=True)
        verify(live, expected)
        stock = verify(backup, profile.stock)

    return Installation(directory, profile, state, expected,
                        "verified" if stock is not None else "absent")


def run(game, action):
    result = execute(game, action)
    print(f"Assembly: {result.directory / DLL}")
    print("Platform:", result.profile.name)
    print("Verified:", description(result.state))
    print(f"SHA-256: {result.checksum}")
    print("Stock backup:", "absent" if result.backup == "absent"
          else f"verified at {result.directory / BACKUP}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=CLI_ACTIONS,
                        help=f"install now selects all four fixes with Feathered Blur ({RECOMMENDED}). "
                             "Use install-ultrawide for the previous ultrawide-only behaviour. "
                             "install-both selects ultrawide and "
                             "terrain, install-all includes cinematics. Append -fit, -blur or "
                             "-blur-original (no feathering) for menu correction. "
                             "Restore/uninstall returns to stock.")
    parser.add_argument("game_dir", nargs="?", type=Path, help="override Steam discovery")
    args = parser.parse_args()
    try:
        game = args.game_dir.expanduser().resolve(strict=True) if args.game_dir else discover_game()
        run(game, CLI_ACTIONS[args.action])
    except (FileNotFoundError, NotADirectoryError) as error:
        if args.game_dir and args.game_dir.name.lower() in ("battletech_data", "managed"):
            parser.exit(1, "Error: Select the parent game folder containing BattleTech_Data, "
                           "not BattleTech_Data or Managed itself.\n")
        parser.exit(1, f"Error: Check the game folder containing {MANAGED / DLL}. {error}\n")
    except BackupError as error:
        parser.exit(1, f"Error: {error} Folder: {error.installation.directory}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
