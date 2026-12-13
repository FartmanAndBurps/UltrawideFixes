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
OWNED = (MANIFEST, PACK, BOOTSTRAP, OVERRIDE)
PUBLISHED_PACK_HASH = "db758f6834f5f794d0fd5e03ad75cc649aca5a28983cedee4e1fc29d52ffbe57"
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


def exercise(source, fixture, scratch, *, published=False, legacy=None, acl_principal=None):
    assert {name: digest(fixture / name) for name in STOCK_HASHES} == STOCK_HASHES
    game = scratch / "steamapps/common/Cruelty Squad - caf\N{LATIN SMALL LETTER E WITH ACUTE} 日本"
    game.mkdir(parents=True)
    if acl_principal:
        icacls = Path(os.environ["SystemRoot"]) / "System32/icacls.exe"
        subprocess.run([icacls, game, "/grant", f"{acl_principal}:(OI)(CI)(RX)"], check=True,
                       capture_output=True)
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
        if not published:
            assert "Traceback" not in report["events"][f"reject_modified_{name}"]["stderr"]
        assert {file.name for file in game.iterdir()} == set(STOCK_HASHES)
        with path.open("r+b") as stream:
            stream.seek(-1, os.SEEK_END)
            stream.write(original)
        _, _, mtime = initial[name]
        os.utime(path, ns=(path.stat().st_atime_ns, mtime))

    if legacy is not None:
        for name in OWNED:
            shutil.copyfile(legacy / name, game / name)
        legacy_manifest = json.loads((game / MANIFEST).read_text(encoding="utf-8"))
        assert legacy_manifest["package"] == "cruelty-squad-ultrawide/1.0.0"
        assert legacy_manifest["files"] == {name: digest(game / name) for name in OWNED[1:]}
        cli("refuse_overwrite_v1_0_0", "install", game, *explicit, status=1, message="Conflicting files")
        for name in OWNED:
            compare_bytes(legacy / name, game / name)
        cli("uninstall_published_v1_0_0", "uninstall", game, message="Uninstalled cruelty-squad-ultrawide/1.0.0")
        check_stock(fixture, game, initial, restored=True)
        report["legacy_removed_byte_exact"] = True

    if WINDOWS:
        # Introduce a conflicting override after the other sidecars were published.
        collision = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import install
rename = Path.rename
def conflict(self, target):
    if target.name == install.OVERRIDE:
        with target.open("xb") as stream:
            stream.write(b"late foreign override")
    return rename(self, target)
Path.rename = conflict
sys.argv = ["install.py", "install", sys.argv[2]]
install.main()
"""
        child = subprocess.run([sys.executable, "-B", "-c", collision, source, game],
                               capture_output=True, encoding="utf-8", timeout=45,
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        report["events"]["late_publish_conflict_rolled_back"] = {
            "exit": child.returncode, "stdout": child.stdout, "stderr": child.stderr
        }
        assert child.returncode == 1, child
        assert {file.name for file in game.iterdir()} == {*STOCK_HASHES, OVERRIDE}
        assert (game / OVERRIDE).read_bytes() == b"late foreign override"
        (game / OVERRIDE).unlink()

    version = "1.0.0" if published else "1.1.0"
    cli("install", "install", game, *explicit, message=f"Installed cruelty-squad-ultrawide/{version}")
    check_stock(fixture, game, initial, restored=False)
    assert set(path.name for path in game.iterdir()) == {*STOCK_HASHES, PACK, BOOTSTRAP, OVERRIDE, MANIFEST}
    ownership = json.loads((game / MANIFEST).read_text(encoding="utf-8"))
    assert ownership == {"package": f"cruelty-squad-ultrawide/{version}", "files": {
        name: digest(game / name) for name in (PACK, BOOTSTRAP, OVERRIDE)
    }}
    assert ownership["files"][PACK] == PUBLISHED_PACK_HASH
    if legacy is not None:
        compare_bytes(game / PACK, legacy / PACK)
        report["migration_pack_byte_equal"] = True
    if acl_principal:
        report["icacls"] = {
            name: subprocess.check_output([icacls, game / name], encoding="oem")
            for name in (EXE, *OWNED)
        }
        assert all(f"{acl_principal}:(I)(RX)".casefold() in record.casefold()
                   for record in report["icacls"].values())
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
    parser.add_argument("--legacy-sidecars", type=Path, help="directory installed by the published v1.0.0 installer")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uwf-cruelty-squad-test-") as temporary:
        result = exercise(args.source.resolve(), args.fixture.resolve(), Path(temporary).resolve(),
                          published=args.published, legacy=args.legacy_sidecars)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
