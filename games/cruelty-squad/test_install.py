"""Exercise the installer CLI on disposable copies of a private stock fixture."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import time

EXE, STOCK = "crueltysquad.exe", "crueltysquad.pck"
PACK, BOOTSTRAP, OVERRIDE = "uwf_presets.pck", "uwf_presets_bootstrap.gd", "override.cfg"
MANIFEST, LOCK = ".uwf-cruelty-squad.json", ".uwf-cruelty-squad.lock"
STOCK_HASHES = {
    EXE: "402486c5f096d311ca77913e4c4bdb188485665f255f900f16efb1b7f1dff0e3",
    STOCK: "3362b4eb6ef7ce767a0a2572d29f526e8816f9d5bf1b80648e252109a2a43d5b",
}
RESOURCES = {
    b"res://Menu_Test.gdc", b"res://Scripts/UI.gdc", b"res://Entities/Game_Manager.tscn",
    b"res://uwf_border.shader",
}
WINDOWS = sys.platform == "win32"


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def compare_bytes(left, right):
    with left.open("rb") as first, right.open("rb") as second:
        for block in iter(lambda: first.read(1024 * 1024), b""):
            assert block == second.read(len(block)), left
        assert not second.read(1), right


def inspect_pack(path):
    data = path.read_bytes()
    assert data[:4] == b"GDPC"
    count, = struct.unpack_from("<I", data, 84)
    assert count == len(RESOURCES)
    cursor = 88
    records = {}
    for _ in range(count):
        length, = struct.unpack_from("<I", data, cursor)
        cursor += 4
        name = data[cursor:cursor + length].rstrip(b"\0")
        cursor += length
        records[name] = struct.unpack_from("<QQ16s", data, cursor)
        cursor += 32
    assert set(records) == RESOURCES, records
    checksums = {}
    for name, (offset, size, expected) in records.items():
        assert offset == cursor and offset + size <= len(data)
        resource = data[offset:offset + size]
        assert hashlib.md5(resource).digest() == expected, name
        checksums[name.decode()] = hashlib.sha256(resource).hexdigest()
        cursor += size
    assert cursor == len(data)
    return checksums


def check_stock(fixture, game, initial, *, restored):
    for name in STOCK_HASHES:
        path = game / name
        info = path.stat()
        assert (info.st_ino, info.st_size, info.st_mtime_ns) == initial[name], name
        compare_bytes(path, fixture / name)
    if restored:
        assert {file.name for file in game.iterdir()} == set(STOCK_HASHES)


def exercise(source, fixture, scratch, *, published=False):
    assert {name: digest(fixture / name) for name in STOCK_HASHES} == STOCK_HASHES
    game = scratch / "steamapps/common/Cruelty Squad - caf\N{LATIN SMALL LETTER E WITH ACUTE} 日本"
    game.mkdir(parents=True)
    initial = {}
    for name in STOCK_HASHES:
        path = game / name
        shutil.copy2(fixture / name, path)
        info = path.stat()
        initial[name] = (info.st_ino, info.st_size, info.st_mtime_ns)
    if WINDOWS:
        expected_path = (game / BOOTSTRAP).resolve().as_posix()
        explicit = []
    else:
        prefix = game.parent.parent / "compatdata/1388770/pfx"
        drives = prefix / "dosdevices"
        drives.mkdir(parents=True)
        (drives / "z:").symlink_to("/", target_is_directory=True)
        (drives / "d:").symlink_to(scratch, target_is_directory=True)
        expected_path = "D:/" + (game / BOOTSTRAP).relative_to(scratch).as_posix()
        explicit = ["--prefix", str(prefix)]

    report = {"platform": platform.platform(), "node": platform.node(), "python": sys.version,
              "fixture_sha256": STOCK_HASHES, "events": {}}

    def cli(case, *arguments, status=0, message=None, encoding="utf-8"):
        command = [sys.executable, "-B", str(source / "install.py"), *map(str, arguments)]
        child = subprocess.run(command, cwd=scratch, capture_output=True, encoding=encoding,
                               env={**os.environ, "PYTHONIOENCODING": encoding}, timeout=45)
        evidence = {"exit": child.returncode, "stdout": child.stdout, "stderr": child.stderr}
        report["events"][case] = evidence
        assert child.returncode == status, (case, evidence)
        if message is not None:
            assert message in child.stdout + child.stderr, (case, evidence)

    cli("help", "--help", message="uninstall")
    if WINDOWS:
        cli("windows_rejects_proton_option", "install", game, "--prefix", scratch, status=2,
            message="only used on Linux")
        (game / LOCK).write_bytes(b"existing lock file")
        cli("windows_lock_never_replaces_existing_file", "install", game, status=1, message="locked")
        assert (game / LOCK).read_bytes() == b"existing lock file"
        (game / LOCK).unlink()
    cli("clean_uninstall", "uninstall", game, status=1, message="No Ultrawide Fix ownership manifest")
    conflict = game / "Override.CFG"
    conflict.write_bytes(b"existing configuration")
    cli("existing_override", "install", game, *explicit, status=1, message="Conflicting files")
    assert conflict.read_bytes() == b"existing configuration"
    conflict.unlink()

    fixture_process = scratch / EXE
    native_process = (Path(os.environ["SystemRoot"]) / "System32/sort.exe" if WINDOWS
                      else Path(shutil.which("sleep")))
    shutil.copy2(native_process, fixture_process)
    process = subprocess.Popen([str(fixture_process), *([] if WINDOWS else ["60"])], stdin=subprocess.PIPE,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(0.15)
        assert process.poll() is None
        cli("running_game_guard", "install", game, *explicit, status=1, message="Close Cruelty Squad")
    finally:
        process.terminate()
        process.communicate(timeout=10)
    fixture_process.unlink()

    if not published:
        lock_command = (
            f"import sys, pathlib; sys.path.insert(0, {str(source)!r}); import install\n"
            "with install.lock_game(pathlib.Path(sys.argv[1])):\n"
            "    print('locked', flush=True)\n"
            "    sys.stdin.readline()\n"
        )
        with subprocess.Popen([sys.executable, "-B", "-c", lock_command, str(game)], text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as lock:
            try:
                assert lock.stdout.readline().strip() == "locked"
                cli("concurrent_installer_refused", "install", game, *explicit, status=1)
            finally:
                lock.terminate()
                lock.wait(timeout=10)
        assert not (game / LOCK).exists()
        report["lock_released_on_process_exit"] = True

    for name, message in ((EXE, "Expected the Windows executable"), (STOCK, "Expected the stock PCK")):
        # Alter one byte while keeping the file size identical.
        path = game / name
        with path.open("r+b") as stream:
            stream.seek(-1, os.SEEK_END)
            original = stream.read(1)
            stream.seek(-1, os.SEEK_END)
            stream.write(bytes([original[0] ^ 1]))
        cli(f"reject_modified_{name}", "install", game, *explicit, status=1, message=message)
        assert {file.name for file in game.iterdir()} == set(STOCK_HASHES)
        with path.open("r+b") as stream:
            stream.seek(-1, os.SEEK_END)
            stream.write(original)
        _, _, mtime = initial[name]
        os.utime(path, ns=(path.stat().st_atime_ns, mtime))

    cli("install", "install", game, *explicit, message="Installed")
    check_stock(fixture, game, initial, restored=False)
    assert set(path.name for path in game.iterdir()) == {*STOCK_HASHES, PACK, BOOTSTRAP, OVERRIDE, MANIFEST}
    ownership = json.loads((game / MANIFEST).read_text(encoding="utf-8"))
    assert ownership == {"package": "cruelty-squad-ultrawide/1.0.0", "files": {
        name: digest(game / name) for name in (PACK, BOOTSTRAP, OVERRIDE)
    }}
    override = (game / OVERRIDE).read_bytes().decode("utf-8")
    assert override == '[autoload]\nMod=' + json.dumps('*' + expected_path, ensure_ascii=False) + '\n', override
    compare_bytes(game / BOOTSTRAP, source / BOOTSTRAP)
    report["installed"] = {**ownership["files"], "resources": inspect_pack(game / PACK), "autoload": expected_path}
    cli("duplicate_install", "install", game, *explicit, status=1, message="Conflicting files")

    with (game / PACK).open("ab") as stream:
        stream.write(b"edited")
    cli("modified_sidecar_kept", "uninstall", game, status=1, message="Installed files have changed")
    assert set(path.name for path in game.iterdir()) == {*STOCK_HASHES, PACK, BOOTSTRAP, OVERRIDE, MANIFEST}
    assert (game / PACK).read_bytes().endswith(b"edited")
    with (game / PACK).open("r+b") as stream:
        stream.truncate(stream.seek(0, os.SEEK_END) - len(b"edited"))
    cli("uninstall", "uninstall", game, message="Uninstalled")
    check_stock(fixture, game, initial, restored=True)

    # Redirected output in a legacy Windows code page must not fail the install.
    cli("reinstall", "install", game, message="Installed", encoding="cp1252" if WINDOWS else "utf-8")
    assert digest(game / PACK) == ownership["files"][PACK]
    ownership["package"] = "cruelty-squad-ultrawide/rc2"
    (game / MANIFEST).write_text(json.dumps(ownership), encoding="utf-8")
    (game / OVERRIDE).unlink()
    cli("legacy_manifest_and_missing_sidecar", "uninstall", game, message="cruelty-squad-ultrawide/rc2")
    check_stock(fixture, game, initial, restored=True)
    assert {name: digest(fixture / name) for name in STOCK_HASHES} == STOCK_HASHES
    report["restored"] = {"byte_equal": True, "same_file_identity_and_mtime": True,
                          "directory_entries": sorted(path.name for path in game.iterdir())}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path, help="private folder containing the genuine stock PCK and executable")
    parser.add_argument("--source", type=Path, default=Path(__file__).parent)
    parser.add_argument("--published", action="store_true", help="compare the published Linux installer")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uwf-cruelty-squad-test-") as temporary:
        result = exercise(args.source.resolve(), args.fixture.resolve(), Path(temporary).resolve(), published=args.published)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
