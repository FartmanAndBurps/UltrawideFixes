#!/usr/bin/env python3
"""Select a camera distance for Dark Souls Remastered Steam build 10943698."""

import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import zlib


ARCHIVE_PATH = Path("param/GameParam/GameParam.parambnd.dcx")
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


def write_verified(path, data, metadata, *, previous=None, preserve_times=False):
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            os.fchmod(handle.fileno(), stat.S_IMODE(metadata.st_mode))
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if preserve_times:
            os.utime(temporary, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
        if temporary.read_bytes() != data:
            raise OSError(f"Staged archive verification failed for {path}.")

        if previous is None:
            # Create the backup only if no file already exists at that path.
            os.link(temporary, path)
        else:
            if path.read_bytes() != previous:
                raise OSError(f"The installed archive changed during the operation: {path}")
            os.replace(temporary, path)
        if path.read_bytes() != data:
            raise OSError(f"Written archive verification failed for {path}.")
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def select(archive, backup, selection):
    if archive.is_symlink() or not archive.is_file():
        raise ValueError(f"Expected a regular GameParam archive at {archive}.")
    if backup.resolve() == archive.resolve():
        raise ValueError("The stock backup must be a separate file from the installed archive.")

    installed = archive.read_bytes()
    backup_exists = backup.exists()
    stock = backup.read_bytes() if backup_exists else installed
    if sha256(stock) != STOCK_SHA256:
        if backup_exists:
            raise ValueError(f"The stock backup failed SHA-256 verification: {backup}")
        raise ValueError("The installed archive is not the supported stock archive. Provide a verified stock file with --backup.")
    stock_data = unpack_dcx(stock)
    current = identify(installed, stock, stock_data)
    if selection == "status" or (selection == current and (current != "stock" or installed == stock)):
        return current, installed

    process = subprocess.run(["pgrep", "-ix", "DarkSoulsRemast"], stdout=subprocess.DEVNULL, check=False)
    if process.returncode == 0:
        raise ValueError("Close Dark Souls Remastered before changing presets.")
    if process.returncode != 1:
        raise ValueError("Could not check whether Dark Souls Remastered is running.")

    candidate = make_preset(stock, stock_data, selection)
    if identify(candidate, stock, stock_data) != selection:
        raise ValueError("The repacked archive failed preset verification.")

    metadata = archive.stat()
    if not backup_exists:
        write_verified(backup, stock, metadata, preserve_times=True)
        if sha256(backup.read_bytes()) != STOCK_SHA256:
            raise OSError(f"The new stock backup failed SHA-256 verification: {backup}")
    restore_stock = selection == "stock"
    write_verified(archive, candidate, backup.stat() if restore_stock else metadata,
                   previous=installed, preserve_times=restore_stock)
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
        directory = os.open(archive.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(directory, fcntl.LOCK_SH if args.preset == "status" else fcntl.LOCK_EX)
            preset, data = select(archive, backup, args.preset)
        finally:
            os.close(directory)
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
