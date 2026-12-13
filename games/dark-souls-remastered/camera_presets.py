#!/usr/bin/env python3
"""Select a camera distance for Dark Souls Remastered Steam build 10943698."""

import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import zlib

if os.name == "nt":
    import windows_support
else:
    import fcntl


ARCHIVE_PATH = Path("param/GameParam/GameParam.parambnd.dcx")
LOCK_NAME = ".uwf-dsr-camera.lock"
GAME_NAME = "Dark Souls Remastered"
GAME_EXE = "DarkSoulsRemastered.exe"
STOCK_SHA256 = "cc4a81cc87f028534d965c908a8aa7dba2f9e235ac30f5e72ddf6bb45dc7b5ab"
DCX_HEADER_SIZE = 0x4C
DCX_PAYLOAD_SIZES = 0x1C
DCX_COMPRESSED_SIZE = 0x20
BINDER_SIZE = 3_189_209
# Offset of LockCamParam row 0 camDistTarget in the checksum-pinned binder.
DISTANCE_OFFSET = 0x3082E8
DISTANCE_END = DISTANCE_OFFSET + 4
PRESETS = {"stock": 4.0, "+25": 5.0, "+50": 6.0, "+75": 7.0}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def unpack_dcx(archive):
    if archive[:4] != b"DCX\0" or archive[0x24:0x2C] != b"DCP\0DFLT":
        raise ValueError("The GameParam archive does not have the expected DCX wrapper.")
    expanded_size, compressed_size = struct.unpack_from(">2I", archive, DCX_PAYLOAD_SIZES)
    if expanded_size != BINDER_SIZE or len(archive) != DCX_HEADER_SIZE + compressed_size:
        raise ValueError("The GameParam archive has unexpected DCX size fields.")

    inflater = zlib.decompressobj()
    data = inflater.decompress(archive[DCX_HEADER_SIZE:], BINDER_SIZE + 1)
    if len(data) != BINDER_SIZE or not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
        raise ValueError("The GameParam archive has an invalid compressed payload.")
    return data


def identify(archive, stock_archive, stock_data):
    if (archive[:DCX_COMPRESSED_SIZE] != stock_archive[:DCX_COMPRESSED_SIZE]
            or archive[DCX_COMPRESSED_SIZE + 4:DCX_HEADER_SIZE]
            != stock_archive[DCX_COMPRESSED_SIZE + 4:DCX_HEADER_SIZE]):
        raise ValueError("The installed archive has a different DCX header from stock.")

    data = unpack_dcx(archive)
    if data[:DISTANCE_OFFSET] != stock_data[:DISTANCE_OFFSET] or data[DISTANCE_END:] != stock_data[DISTANCE_END:]:
        raise ValueError("The installed archive has changes outside LockCamParam row 0 camDistTarget.")

    (distance,) = struct.unpack_from("<f", data, DISTANCE_OFFSET)
    for preset, meters in PRESETS.items():
        if distance == meters:
            return preset
    raise ValueError(f"The installed archive has an unrecognised camera distance ({distance:g} m).")


def make_preset(stock_archive, stock_data, preset):
    if preset == "stock":
        return stock_archive

    data = bytearray(stock_data)
    struct.pack_into("<f", data, DISTANCE_OFFSET, PRESETS[preset])
    compressed = zlib.compress(data, level=9)
    header = bytearray(stock_archive[:DCX_HEADER_SIZE])
    struct.pack_into(">I", header, DCX_COMPRESSED_SIZE, len(compressed))
    return bytes(header) + compressed


@contextmanager
def archive_lock(directory, *, exclusive):
    if os.name == "nt":
        with windows_support.lock_game(directory, lock_name=LOCK_NAME, exclusive=exclusive):
            yield
    else:
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
            yield
        finally:
            os.close(descriptor)


def check_game_closed():
    if os.name == "nt":
        windows_support.check_game_closed(GAME_EXE, game_name=GAME_NAME)
        return
    # Linux process names from /proc are limited to 15 characters.
    process = subprocess.run(["pgrep", "-ix", GAME_EXE[:15]], stdout=subprocess.DEVNULL, check=False)
    if process.returncode == 0:
        raise ValueError(f"Close {GAME_NAME} before changing presets.")
    if process.returncode != 1:
        raise ValueError(f"Could not check whether {GAME_NAME} is running.")


def read_archive(path):
    if os.name == "nt":
        return windows_support.read_regular(path)
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOATIME)
    except PermissionError:
        # A writable Steam library can still contain files owned by another user.
        descriptor = os.open(path, os.O_RDONLY)
    with os.fdopen(descriptor, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        return stream.read(), metadata


def write_verified(path, data, metadata, *, live, previous=None):
    if os.name == "nt" and path.parent != live.parent:
        windows_support.require_local_ntfs(path.parent)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            if os.name != "nt":
                os.fchmod(handle.fileno(), stat.S_IMODE(metadata.st_mode))
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if read_archive(temporary)[0] != data:
            raise OSError(f"Staged archive verification failed for {path}.")
        times = metadata.st_atime_ns, metadata.st_mtime_ns
        os.utime(temporary, ns=times)

        if previous is not None:
            check_game_closed()
            if read_archive(path)[0] != previous:
                raise OSError(f"The installed archive changed during the operation: {path}")
        if os.name == "nt":
            windows_support.move_staged(temporary, path, live=live, replace=previous is not None)
        elif previous is None:
            # Create the backup only if no file already exists at that path.
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
        if read_archive(path)[0] != data:
            raise OSError(f"Written archive verification failed for {path}.")
        if path.stat().st_atime_ns != times[0]:
            os.utime(path, ns=times)
        if os.name != "nt":
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def select(archive, backup, selection):
    if os.name != "nt" and (archive.is_symlink() or not archive.is_file()):
        raise ValueError(f"Expected a regular GameParam archive at {archive}.")
    if backup.resolve() == archive.resolve():
        raise ValueError("The stock backup must be a separate file from the installed archive.")

    installed, metadata = read_archive(archive)
    try:
        stock, stock_metadata = read_archive(backup)
    except FileNotFoundError:
        backup_exists = False
        stock, stock_metadata = installed, metadata
    else:
        backup_exists = True
    if sha256(stock) != STOCK_SHA256:
        if backup_exists:
            raise ValueError(f"The stock backup failed SHA-256 verification: {backup}")
        raise ValueError("The installed archive is not the supported stock archive. Provide a verified stock file with --backup.")
    stock_data = unpack_dcx(stock)
    current = identify(installed, stock, stock_data)
    if selection == "status" or (selection == current and (current != "stock" or installed == stock)):
        return current, installed

    check_game_closed()

    candidate = make_preset(stock, stock_data, selection)
    if identify(candidate, stock, stock_data) != selection:
        raise ValueError("The repacked archive failed preset verification.")

    if not backup_exists:
        # The stock hash was checked above and write_verified compares every byte.
        write_verified(backup, stock, stock_metadata, live=archive)
    write_verified(archive, candidate, stock_metadata if selection == "stock" else metadata,
                   live=archive, previous=installed)
    return selection, candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_dir", type=Path, help="the Dark Souls Remastered installation directory")
    parser.add_argument("preset", choices=("status", *PRESETS), nargs="?", default="status")
    parser.add_argument("--backup", type=Path, help="existing stock backup or a path for creating one")
    args = parser.parse_args()

    archive = args.game_dir.expanduser() / ARCHIVE_PATH
    backup = args.backup.expanduser() if args.backup else archive.with_suffix(".dcx.camera-stock")
    try:
        with archive_lock(archive.parent, exclusive=args.preset != "status"):
            preset, data = select(archive, backup, args.preset)
    except (OSError, ValueError, struct.error, zlib.error) as error:
        print(f"Camera presets: {error}", file=sys.stderr)
        return 1

    label = "Stock" if preset == "stock" else f"{preset}%"
    print(f"Installed {label} ({PRESETS[preset]:.1f} m)")
    print(f"SHA-256 {sha256(data)}")
    print(f"Stock backup {backup}" if backup.exists() else "Stock archive is still installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
