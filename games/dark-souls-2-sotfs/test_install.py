"""Offline installer tests. Fixtures are synthetic unless a local game is supplied."""

import contextlib
import errno
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import install

WINDOWS = os.name == "nt"
if WINDOWS:
    import windows_support
else:
    import fcntl


class InstallerTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.game = self.root / "Game café 雪"
        self.game.mkdir()
        self.exe = self.game / install.EXE
        self.backup = self.game / install.BACKUP
        self.stock = b"abc00def"
        self.images = {0: b"aUV00def", 25: b"aUV25def", 50: b"aUV50def", 75: b"aUV75def"}
        self.exe.write_bytes(self.stock)
        self.exe.chmod(0o751)
        data = self.root / "patches.json"
        data.write_text(json.dumps({
            "ultrawide": [[1, "5556"]],
            "camera": {"0": [], **{str(n): [[3, str(n).encode().hex()]] for n in (25, 50, 75)}},
        }))
        stack.enter_context(patch.multiple(install, EXE_SIZE=len(self.stock),
                            STOCK_HASH=install.digest(self.stock), PATCH_DATA=data,
                            PRESET_HASHES={n: install.digest(v) for n, v in self.images.items()}))
        self.game_closed = stack.enter_context(patch.object(install, "check_game_closed"))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def change(self, action, distance=None, stock_backup=None):
        install.change_installation(self.game, action, distance, stock_backup)

    def assert_game_files(self, *files):
        expected = set(files)
        if WINDOWS:
            expected.add(self.game / windows_support.LOCK_NAME)
        self.assertEqual(set(self.game.iterdir()), expected)

    @contextlib.contextmanager
    def waiting_child(self, code, *args):
        marker = self.root / "child ready"
        marker.unlink(missing_ok=True)
        child = subprocess.Popen([sys.executable, "-B", "-c", code, str(marker), str(self.game), *args],
                                 cwd=Path(__file__).parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 15
            while not marker.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            if not marker.exists():
                child.kill()
                _, error = child.communicate()
                self.fail(f"Fixture process did not reach its checkpoint: {error.decode(errors='replace')}")
            yield child
        finally:
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)

    def test_full_workflow_keeps_backup_and_user_files(self):
        save = self.root / "prefix/DarkSoulsII/DS2SOFS0000.sl2"
        save.parent.mkdir(parents=True)
        save.write_bytes(b"fixture save")
        settings = self.game / "userconfig.properties"
        settings.write_bytes(b"fixture settings")
        with patch("sys.stdin.isatty", return_value=False):
            self.change("install")
        self.assertEqual(self.exe.read_bytes(), self.images[50])
        self.assertEqual(install.status(self.game), 0)
        metadata = self.backup.stat()
        for distance in (0, 25, 75, 50):
            self.change("change-camera", distance)
            self.assertEqual(self.exe.read_bytes(), self.images[distance])
        self.change("uninstall")
        self.change("uninstall")
        self.assertEqual(self.exe.read_bytes(), self.stock)
        if not WINDOWS:
            self.assertEqual(self.exe.stat().st_mode & 0o777, 0o751)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertEqual(self.backup.stat().st_ino, metadata.st_ino)
        self.assertEqual(self.backup.stat().st_mtime_ns, metadata.st_mtime_ns)
        self.assertEqual(save.read_bytes(), b"fixture save")
        self.assertEqual(settings.read_bytes(), b"fixture settings")
        self.assert_game_files(self.exe, self.backup, settings)

    def test_synthetic_cli_round_trip_with_explicit_game_directory(self):
        path = str(self.game)
        self.assertEqual(install.main(["status", path]), 0)
        self.assertEqual(install.main(["install", path, "--distance", "25"]), 0)
        self.assertEqual(self.exe.read_bytes(), self.images[25])
        self.assertEqual(install.main(["change-camera", path, "--distance", "75"]), 0)
        self.assertEqual(self.exe.read_bytes(), self.images[75])
        self.assertEqual(install.main(["uninstall", path]), 0)
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_install_adopts_exact_preset_with_verified_backup(self):
        self.exe.write_bytes(self.images[50])
        with self.assertRaisesRegex(ValueError, "Supply the stock"):
            self.change("install", 50)
        imported = self.root / "original.exe"
        imported.write_bytes(self.stock)
        before = self.exe.stat().st_ino
        self.change("install", 50, imported)
        self.assertEqual(self.exe.stat().st_ino, before)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertEqual(imported.read_bytes(), self.stock)

    def test_wrong_import_leaves_existing_preset_untouched(self):
        self.exe.write_bytes(self.images[50])
        imported = self.root / "original.exe"
        imported.write_bytes(self.images[25])
        with self.assertRaisesRegex(ValueError, "Stock executable checksum mismatch"):
            self.change("install", 50, imported)
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.exe.read_bytes(), self.images[50])

    def test_adoption_preserves_current_preset_without_prompt(self):
        self.exe.write_bytes(self.images[75])
        imported = self.root / "original.exe"
        imported.write_bytes(self.stock)
        inode = self.exe.stat().st_ino
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input") as prompt:
            self.change("install", stock_backup=imported)
            prompt.assert_not_called()
        self.assertEqual(self.exe.stat().st_ino, inode)
        self.assertEqual(self.exe.read_bytes(), self.images[75])
        self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_adoption_accepts_explicit_preset(self):
        self.exe.write_bytes(self.images[75])
        imported = self.root / "original.exe"
        imported.write_bytes(self.stock)
        self.change("install", 0, imported)
        self.assertEqual(self.exe.read_bytes(), self.images[0])

    @unittest.skipIf(WINDOWS, "Linux uses a hard link to publish its backup")
    def test_hard_link_error_leaves_live_executable_and_cleans_stage(self):
        with patch.object(install.os, "link",
                          side_effect=OSError(errno.EOPNOTSUPP, "Operation not supported")):
            with self.assertRaisesRegex(ValueError, "filesystem that supports hard links"):
                self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(set(self.game.iterdir()), {self.exe})

    def test_reports_leftovers_without_deleting_them(self):
        leftover = self.game / ".uwf-ds2-abandoned"
        leftover.write_bytes(b"fixture")
        unrelated = self.game / "unrelated.tmp"
        unrelated.write_bytes(b"keep")
        with contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(install.status(self.game), 0)
            self.change("install", 50)
        self.assertEqual(output.getvalue().count(leftover.name), 2)
        self.assertNotIn(unrelated.name, output.getvalue())
        self.assertEqual(leftover.read_bytes(), b"fixture")
        self.assertEqual(unrelated.read_bytes(), b"keep")

    def test_missing_backup_blocks_preset_change_and_uninstall(self):
        self.exe.write_bytes(self.images[25])
        for action in ("uninstall", "change-camera"):
            with self.subTest(action=action):
                with self.assertRaisesRegex(ValueError, "Missing verified stock backup"):
                    self.change(action, 75)
        self.assertEqual(self.exe.read_bytes(), self.images[25])

    def test_bad_existing_backup_is_kept(self):
        for value in (b"tamper!!", self.images[0]):
            with self.subTest(value=value):
                self.backup.write_bytes(value)
                with self.assertRaisesRegex(ValueError, "Stock executable checksum mismatch"):
                    self.change("install", 50)
                self.assertEqual(self.backup.read_bytes(), value)
                self.assertEqual(self.exe.read_bytes(), self.stock)

    def test_backup_appearing_during_installation_is_never_overwritten(self):
        real_commit = install.commit_backup

        def reserve_backup(staged, backup, live, descriptor):
            backup.write_bytes(b"fixture backup created during staging")
            real_commit(staged, backup, live, descriptor)

        with patch.object(install, "commit_backup", side_effect=reserve_backup):
            with self.assertRaises(OSError):
                self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), b"fixture backup created during staging")
        self.assert_game_files(self.exe, self.backup)

    def test_unknown_executable_refused_for_every_mutation(self):
        self.change("install", 50)
        self.exe.write_bytes(b"conflict")
        for action in ("install", "change-camera", "uninstall"):
            with self.subTest(action=action):
                with self.assertRaisesRegex(ValueError, "Unrecognized executable SHA-256"):
                    self.change(action, 50)
                self.assertEqual(self.exe.read_bytes(), b"conflict")
        self.assertEqual(install.status(self.game), 1)
        self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_symlink_refused_for_either_executable(self):
        original = self.root / "original.exe"
        original.write_bytes(self.stock)
        try:
            self.backup.symlink_to(original)
        except OSError as error:
            if WINDOWS and error.winerror == 1314:
                self.skipTest("standard Windows account cannot create file symlinks")
            raise
        with self.assertRaises((OSError, ValueError)):
            self.change("install", 50)
        self.assertTrue(self.backup.is_symlink())
        self.exe.unlink()
        self.exe.symlink_to(original)
        with self.assertRaises((OSError, ValueError)):
            self.change("install", 50)
        self.assertTrue(self.exe.is_symlink())
        self.assertEqual(original.read_bytes(), self.stock)

    def test_refuses_when_running_initially_or_before_replace(self):
        self.game_closed.side_effect = ValueError("Close Dark Souls II")
        with self.assertRaisesRegex(ValueError, "Close Dark Souls II"):
            self.change("install", 50)
        self.assertFalse(self.backup.exists())

        self.game_closed.side_effect = (None, ValueError("Close Dark Souls II"))
        with self.assertRaisesRegex(ValueError, "Close Dark Souls II"):
            self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assert_game_files(self.exe, self.backup)

    def test_bad_patch_digest_leaves_no_backup_or_replacement(self):
        with patch.dict(install.PRESET_HASHES, {50: "0" * 64}):
            with self.assertRaisesRegex(ValueError, "Patched executable checksum mismatch"):
                self.change("install", 50)
        self.assert_game_files(self.exe)
        self.assertEqual(self.exe.read_bytes(), self.stock)

    def test_executable_changed_during_staging_is_kept(self):
        real_stage = install.stage_file

        @contextlib.contextmanager
        def stage_with_conflict(game, data, mode):
            with real_stage(game, data, mode) as staged:
                if data == self.images[50]:
                    self.exe.write_bytes(b"conflict")
                yield staged

        with patch.object(install, "stage_file", stage_with_conflict):
            with self.assertRaisesRegex(ValueError, "changed during staging"):
                self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), b"conflict")
        self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_atomic_replace_failure_preserves_stock(self):
        if WINDOWS:
            real_move = windows_support.move_staged

            def failing_move(staged, destination, *, live, replace):
                if replace:
                    raise OSError("fixture failure")
                real_move(staged, destination, live=live, replace=replace)

            failure = patch.object(windows_support, "move_staged", side_effect=failing_move)
        else:
            failure = patch.object(install.os, "replace", side_effect=OSError("fixture failure"))
        with failure:
            with self.assertRaisesRegex(OSError, "fixture failure"):
                self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assert_game_files(self.exe, self.backup)

    @unittest.skipIf(WINDOWS, "Linux directory flock interoperation")
    def test_directory_lock_blocks_second_writer(self):
        descriptor = os.open(self.game, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(ValueError, "Another installer"):
                self.change("install", 50)
            self.assertFalse(self.backup.exists())
        finally:
            os.close(descriptor)

    def test_cross_process_readers_and_writer_conflicts(self):
        code = """
import sys
import time
from pathlib import Path
from install import installer_lock

with installer_lock(Path(sys.argv[2]), exclusive=sys.argv[3] == "writer"):
    Path(sys.argv[1]).touch()
    time.sleep(60)
"""
        with self.waiting_child(code, "reader"):
            self.assertEqual(install.status(self.game), 0)
            with self.assertRaisesRegex(ValueError, "Another installer"):
                self.change("install", 50)
        with self.waiting_child(code, "writer"):
            with self.assertRaisesRegex(ValueError, "An installer is active"):
                install.status(self.game)
            with self.assertRaisesRegex(ValueError, "Another installer"):
                self.change("install", 50)
        self.assertFalse(self.backup.exists())
        self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), self.images[50])

    def test_process_interruption_after_backup_is_recoverable(self):
        code = f"""
import sys
import time
from pathlib import Path
import install

install.EXE_SIZE = {len(self.stock)!r}
install.STOCK_HASH = {install.STOCK_HASH!r}
install.PATCH_DATA = Path({str(install.PATCH_DATA)!r})
install.PRESET_HASHES = {install.PRESET_HASHES!r}
install.check_game_closed = lambda: None
def pause_before_replace(staged, live, descriptor):
    Path(sys.argv[1]).write_text(staged.name)
    time.sleep(60)
install.commit_executable = pause_before_replace
install.change_installation(Path(sys.argv[2]), "install", 50)
"""
        with self.waiting_child(code):
            self.assertEqual(self.exe.read_bytes(), self.stock)
            self.assertEqual(self.backup.read_bytes(), self.stock)
        leftovers = list(self.game.glob(f"{install.TEMP_PREFIX}*"))
        self.assertEqual(len(leftovers), 1)
        self.assertEqual(leftovers[0].read_bytes(), self.images[50])
        with contextlib.redirect_stderr(io.StringIO()) as output:
            self.assertEqual(install.status(self.game), 0)
            self.change("install", 75)
            self.change("uninstall")
        self.assertIn(leftovers[0].name, output.getvalue())
        self.assertEqual(leftovers[0].read_bytes(), self.images[50])
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)

    @unittest.skipUnless(WINDOWS, "Windows NTFS sharing and file attributes")
    def test_windows_sharing_conflict_and_read_only_executable_preserve_stock(self):
        self.exe.chmod(0o444)
        try:
            with self.assertRaisesRegex(PermissionError, "read-only"):
                self.change("install", 50)
            self.assertFalse(self.backup.exists())
        finally:
            self.exe.chmod(0o666)
        with windows_support._regular_handle(self.exe):
            with self.assertRaises(OSError) as failure:
                self.change("install", 50)
        self.assertIn(failure.exception.winerror, (5, 32))
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assert_game_files(self.exe, self.backup)

    @unittest.skipUnless(WINDOWS, "Windows NTFS access control")
    def test_windows_different_permissions_fail_before_replacement(self):
        command = Path(os.environ["SystemRoot"]) / "System32" / "icacls.exe"
        subprocess.run([str(command), str(self.exe), "/inheritance:d"], check=True, capture_output=True)
        with self.assertRaisesRegex(PermissionError, "different permissions"):
            self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertFalse(self.backup.exists())
        self.assert_game_files(self.exe)

    @unittest.skipUnless(WINDOWS, "Windows volume validation")
    def test_windows_requires_local_ntfs_before_creating_lock_or_backup(self):
        windows_support._require_local_ntfs(self.game)
        kernel = windows_support.kernel

        def non_ntfs(_volume, _label, _label_length, _serial, _limit,
                     _flags, filesystem, _filesystem_length):
            filesystem.value = "exFAT"
            return True

        with patch.object(kernel, "GetDriveTypeW", return_value=4):  # DRIVE_REMOTE
            with self.assertRaisesRegex(ValueError, "local NTFS"):
                install.status(self.game)
            with self.assertRaisesRegex(ValueError, "local NTFS"):
                self.change("install", 50)
        with patch.object(kernel, "GetVolumeInformationW", side_effect=non_ntfs):
            with self.assertRaisesRegex(ValueError, "local NTFS"):
                install.status(self.game)
            with self.assertRaisesRegex(ValueError, "local NTFS"):
                self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(set(self.game.iterdir()), {self.exe})

    @unittest.skipUnless(WINDOWS, "Windows directory reparse points")
    def test_windows_reparse_point_cannot_be_a_backup(self):
        target = self.root / "junction target"
        target.mkdir()
        command = Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe"
        subprocess.run([str(command), "/d", "/c", "mklink", "/J", str(self.backup), str(target)],
                       check=True, capture_output=True)
        with self.assertRaises((OSError, ValueError)):
            self.change("install", 50)
        self.assertTrue(self.backup.is_junction() if hasattr(Path, "is_junction") else self.backup.is_dir())
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.backup.rmdir()

    def test_interactive_defaults(self):
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", return_value=""):
            self.assertEqual(install.choose_distance("install", "vanilla", None), 50)
            self.assertEqual(install.choose_distance("change-camera", 25, None), 25)
        with patch("sys.stdin.isatty", return_value=False):
            with self.assertRaisesRegex(ValueError, "Pass --distance"):
                install.choose_distance("change-camera", 25, None)


class DiscoveryTests(unittest.TestCase):
    def test_steam_libraries_and_manual_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            steam = root / "Steam"
            games = []
            for library in (steam, root / "Other Library 雪", root / "Legacy Library"):
                steamapps = library / "steamapps"
                game = steamapps / "common" / "Scholar of the First Sin" / "Game"
                game.mkdir(parents=True)
                (game / install.EXE).touch()
                (steamapps / "appmanifest_335300.acf").write_text(
                    '"AppState" { "appid" "335300" "installdir" "Scholar of the First Sin" }', encoding="utf-8")
                # Windows can supply TEMP as an 8.3 alias. Compare canonical paths.
                games.append(game.resolve(strict=True))
            modern = str(root / "Other Library 雪").replace("\\", "\\\\")
            legacy = str(root / "Legacy Library").replace("\\", "\\\\")
            (steam / "steamapps/libraryfolders.vdf").write_text(
                f'"libraryfolders" {{ "1" {{ "path" "{modern}" '
                f'"apps" {{ "335300" "1" }} }} // old style\n "2" "{legacy}" }}', encoding="utf-8")
            with patch.object(install, "steam_roots", return_value=(steam, steam)):
                self.assertEqual(install.discover_games(), sorted(games))
                with patch("sys.stdin.isatty", return_value=False), contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, "Pass the game directory"):
                        install.game_directory(None)
            self.assertEqual(install.game_directory(games[0].parent), games[0])
            self.assertEqual(install.game_directory(games[1]), games[1])

    @unittest.skipIf(WINDOWS, "Linux process enumeration")
    def test_running_process_names_from_proc(self):
        with tempfile.TemporaryDirectory() as directory:
            proc = Path(directory)
            pid = proc / "123"
            pid.mkdir()
            (pid / "comm").write_text("DarkSoulsII.exe\n")
            with self.assertRaisesRegex(ValueError, "Close Dark Souls II"):
                install.check_game_closed(proc)
            (pid / "comm").write_text("wine64-preloader\n")
            (pid / "cmdline").write_bytes(b"wine64-preloader\0Z:\\Steam\\DarkSoulsII.exe\0")
            with self.assertRaisesRegex(ValueError, "Close Dark Souls II"):
                install.check_game_closed(proc)
            (pid / "cmdline").write_bytes(b"python3\0install.py\0/path/DarkSoulsII.exe\0")
            install.check_game_closed(proc)

    @unittest.skipUnless(WINDOWS, "Windows process enumeration")
    def test_running_process_name_on_windows(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / install.EXE
            ping = Path(os.environ["SystemRoot"]) / "System32" / "ping.exe"
            shutil.copyfile(ping, exe)
            install.check_game_closed()
            with subprocess.Popen([str(exe), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL) as child:
                try:
                    with self.assertRaisesRegex(ValueError, "Close Dark Souls II"):
                        install.check_game_closed()
                finally:
                    if child.poll() is None:
                        child.terminate()
            install.check_game_closed()
        with patch.object(windows_support.subprocess, "run",
                          return_value=subprocess.CompletedProcess([], 0, stdout="unexpected result")):
            with self.assertRaisesRegex(ValueError, "Could not verify"):
                install.check_game_closed()

    @unittest.skipUnless(WINDOWS, "Windows Steam registry discovery")
    def test_windows_steam_registry_roots_and_fallback(self):
        registry = windows_support.winreg
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            user_steam = str(root / "Steam café")
            machine_steam = str(root / "Machine Steam")
            games = []
            for library in (Path(user_steam), Path(machine_steam), root / "Program Files" / "Steam"):
                game = library / "steamapps/common/SotFS/Game"
                game.mkdir(parents=True)
                (game / install.EXE).touch()
                (library / "steamapps/appmanifest_335300.acf").write_text(
                    '"AppState" { "appid" "335300" "installdir" "SotFS" }', encoding="utf-8")
                games.append(game.resolve(strict=True))
            with patch.object(registry, "OpenKey") as open_key, patch.object(
                registry, "QueryValueEx", side_effect=((user_steam, registry.REG_SZ),
                    (machine_steam, registry.REG_SZ), FileNotFoundError())
            ), patch.dict(os.environ, {"ProgramFiles(x86)": str(root / "Program Files"),
                                       "ProgramFiles": str(root / "Other Program Files")}):
                self.assertEqual(install.discover_games(), sorted(games))
            self.assertEqual([call.args[-1] for call in open_key.call_args_list],
                             [registry.KEY_READ, registry.KEY_READ | registry.KEY_WOW64_32KEY,
                              registry.KEY_READ | registry.KEY_WOW64_64KEY])


class FrozenReleaseTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("DS2_TEST_STOCK"), "requires a local verified stock EXE")
    def test_frozen_patch_data_and_cli_roundtrip(self):
        original = Path(os.environ["DS2_TEST_STOCK"])
        stock = original.read_bytes()
        self.assertEqual(install.digest(stock), install.STOCK_HASH)
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            root = Path(directory)
            game = root / "Game"
            game.mkdir()
            exe = game / install.EXE
            exe.write_bytes(stock)
            for args, expected in (
                (["install", "--distance", "50"], install.PRESET_HASHES[50]),
                (["change-camera", "--distance", "0"], install.PRESET_HASHES[0]),
                (["change-camera", "--distance", "25"], install.PRESET_HASHES[25]),
                (["change-camera", "--distance", "75"], install.PRESET_HASHES[75]),
                (["uninstall"], install.STOCK_HASH),
            ):
                self.assertEqual(install.main([args[0], str(root), *args[1:]]), 0)
                self.assertEqual(install.digest(exe.read_bytes()), expected)
                self.assertEqual((game / install.BACKUP).read_bytes(), stock)
            self.assertEqual(exe.read_bytes(), stock)
            self.assertEqual(install.main(["status", str(game)]), 0)
        self.assertEqual(original.read_bytes(), stock)


if __name__ == "__main__":
    unittest.main()
