"""Offline installer tests. Fixtures are synthetic unless a local game is supplied."""

import contextlib
import errno
import fcntl
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install


class InstallerTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.game = self.root / "Game"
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
        self.assertEqual(self.exe.stat().st_mode & 0o777, 0o751)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertEqual(self.backup.stat().st_ino, metadata.st_ino)
        self.assertEqual(self.backup.stat().st_mtime_ns, metadata.st_mtime_ns)
        self.assertEqual(save.read_bytes(), b"fixture save")
        self.assertEqual(settings.read_bytes(), b"fixture settings")
        self.assertEqual(set(self.game.iterdir()), {self.exe, self.backup, settings})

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
        self.backup.symlink_to(original)
        with self.assertRaises(OSError):
            self.change("install", 50)
        self.assertTrue(self.backup.is_symlink())
        self.exe.unlink()
        self.exe.symlink_to(original)
        with self.assertRaises(OSError):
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
        self.assertEqual(set(self.game.iterdir()), {self.exe, self.backup})

    def test_bad_patch_digest_leaves_no_backup_or_replacement(self):
        with patch.dict(install.PRESET_HASHES, {50: "0" * 64}):
            with self.assertRaisesRegex(ValueError, "Patched executable checksum mismatch"):
                self.change("install", 50)
        self.assertEqual(set(self.game.iterdir()), {self.exe})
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
        with patch.object(install.os, "replace", side_effect=OSError("fixture failure")):
            with self.assertRaisesRegex(OSError, "fixture failure"):
                self.change("install", 50)
        self.assertEqual(self.exe.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertEqual(set(self.game.iterdir()), {self.exe, self.backup})

    def test_directory_lock_blocks_second_writer(self):
        descriptor = os.open(self.game, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(ValueError, "Another installer"):
                self.change("install", 50)
            self.assertFalse(self.backup.exists())
        finally:
            os.close(descriptor)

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
            for library in (steam, root / "Other Library", root / "Legacy Library"):
                steamapps = library / "steamapps"
                game = steamapps / "common" / "Scholar of the First Sin" / "Game"
                game.mkdir(parents=True)
                (game / install.EXE).touch()
                (steamapps / "appmanifest_335300.acf").write_text(
                    '"AppState" { "appid" "335300" "installdir" "Scholar of the First Sin" }')
                games.append(game)
            (steam / "steamapps/libraryfolders.vdf").write_text(
                f'"libraryfolders" {{ "1" {{ "path" "{root / "Other Library"}" '
                f'"apps" {{ "335300" "1" }} }} // old style\n "2" "{root / "Legacy Library"}" }}')
            with patch.object(install, "steam_roots", return_value=(steam, steam)):
                self.assertEqual(install.discover_games(), sorted(games))
                with patch("sys.stdin.isatty", return_value=False), contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, "Pass the game directory"):
                        install.game_directory(None)
            self.assertEqual(install.game_directory(games[0].parent), games[0])
            self.assertEqual(install.game_directory(games[1]), games[1])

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


class FrozenReleaseTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("DS2_TEST_STOCK"), "requires a local verified stock EXE")
    def test_frozen_patch_data_and_cli_roundtrip(self):
        original = Path(os.environ["DS2_TEST_STOCK"])
        stock = original.read_bytes()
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
            self.assertEqual(install.main(["status", str(game)]), 0)
        self.assertEqual(original.read_bytes(), stock)


if __name__ == "__main__":
    unittest.main()
