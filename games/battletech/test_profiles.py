"""Cross-platform tests. Only write below freshly created temporary directories."""
from contextlib import redirect_stdout
import errno
import io
from itertools import product
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import install
import platform_io
from platform_io import locked
from profiles import LINUX, WINDOWS, PROFILES, OPTIONS, RECOMMENDED
from test_install import HERE, MONO, run_probes


def fixture(platform):
    key = "BT_WINDOWS_DIR" if platform is WINDOWS else "BT_GAME_DIR"
    if key not in os.environ:
        raise unittest.SkipTest(f"Set {key} to run the cross-platform tests")
    return Path(os.environ[key]) / install.MANAGED


def stock(platform):
    directory = fixture(platform)
    path = directory / install.DLL
    if install.digest(path.read_bytes()) != platform.stock:
        path = directory / install.BACKUP
    return install.verify(path, platform.stock)


class CrossPlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {p.name: stock(p) for p in PROFILES}

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name) / "BATTLETECH test Ω"
        self.directory = self.game / install.MANAGED
        self.directory.mkdir(parents=True)
        self.live = self.directory / install.DLL
        self.backup = self.directory / install.BACKUP

    def command(self, action):
        with redirect_stdout(io.StringIO()) as output:
            install.run(self.game, action)
        self.assertFalse(list(self.directory.glob(".uwf-bt-*")))
        return output.getvalue()

    def test_cli_selections(self):
        for profile in PROFILES:
            data = self.sources[profile.name]
            self.live.write_bytes(data)
            for action, target in (("install", RECOMMENDED), ("install", RECOMMENDED),
                                   ("install-ultrawide", "install"), ("install-fit", "install-fit"),
                                   ("install", RECOMMENDED), ("install-all-blur", RECOMMENDED),
                                   ("restore", "restore")):
                before = self.live.stat()
                expected = profile.hashes[target]
                unchanged = install.digest(self.live.read_bytes()) == expected
                result = subprocess.run([sys.executable, "-B", HERE / "install.py", action, self.game],
                                        capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, result.stdout)
                self.assertEqual(install.digest(self.live.read_bytes()), expected)
                if unchanged:
                    self.assertTrue(os.path.samestat(before, self.live.stat()))
                self.assertEqual(self.backup.read_bytes(), data)
            self.backup.unlink()

    def test_cli_nested_folder(self):
        self.live.write_bytes(self.sources[LINUX.name])
        for wrong in (self.directory.parent, self.directory):
            result = subprocess.run([sys.executable, "-B", HERE / "install.py", "install", wrong],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 1)
            self.assertIn("game folder containing BattleTech_Data", result.stderr)
            self.assertNotIn("[Errno", result.stderr)
            self.assertFalse(self.backup.exists())
            self.assertEqual(self.live.read_bytes(), self.sources[LINUX.name])

    @unittest.skipUnless(sys.platform == "linux", "Linux backup publication")
    def test_no_hard_links(self):
        for profile, code in product(PROFILES, (errno.EPERM, errno.EOPNOTSUPP)):
            data = self.sources[profile.name]
            self.live.write_bytes(data)
            with patch("os.link", side_effect=OSError(code, os.strerror(code))) as link:
                self.command(RECOMMENDED)
                original = self.backup.stat()
                self.assertEqual(self.backup.read_bytes(), data)
                self.assertEqual(install.digest(self.live.read_bytes()), profile.hashes[RECOMMENDED])
                self.command(RECOMMENDED)
                self.command("restore")
                link.assert_called_once()
            self.assertEqual(self.live.read_bytes(), data)
            self.assertTrue(os.path.samestat(original, self.backup.stat()))
            self.assertEqual(self.backup.read_bytes(), data)
            self.backup.unlink()

    @unittest.skipUnless(sys.platform == "linux", "Linux backup publication")
    def test_backup_io_errors_do_not_retry(self):
        data = self.sources[LINUX.name]
        self.live.write_bytes(data)
        for code in (errno.EACCES, errno.EEXIST, errno.EIO, errno.ENOSPC):
            with patch("os.link", side_effect=OSError(code, os.strerror(code))), \
                    patch("ctypes.CDLL") as libc, self.assertRaises(OSError) as caught:
                self.command(RECOMMENDED)
            self.assertEqual(caught.exception.errno, code)
            libc.assert_not_called()
            self.assertFalse(self.backup.exists())
            self.assertFalse(list(self.directory.glob(".uwf-bt-*")))
            self.assertEqual(self.live.read_bytes(), data)

    @unittest.skipUnless(sys.platform == "linux", "Linux backup publication")
    def test_no_link_refuses_race_and_unsafe_fallback(self):
        data = self.sources[LINUX.name]
        self.live.write_bytes(data)
        unsupported = OSError(errno.EOPNOTSUPP, "no links")
        with patch("os.link", side_effect=unsupported), patch("ctypes.CDLL", return_value=object()):
            with self.assertRaisesRegex(OSError, "Cannot safely create"):
                self.command(RECOMMENDED)
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.live.read_bytes(), data)

        def race(source, destination):
            destination.write_bytes(b"other backup")
            raise unsupported

        with patch("os.link", side_effect=race), self.assertRaises(FileExistsError):
            self.command(RECOMMENDED)
        self.assertEqual(self.backup.read_bytes(), b"other backup")
        self.assertEqual(self.live.read_bytes(), data)
        self.assertFalse(list(self.directory.glob(".uwf-bt-*")))

    @unittest.skipUnless(sys.platform == "linux", "Linux backup publication")
    def test_no_link_detects_damage_before_replacement(self):
        data = self.sources[LINUX.name]
        self.live.write_bytes(data)
        publish = platform_io.publish_backup

        def damage(*args):
            publish(*args)
            self.backup.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))

        with patch("os.link", side_effect=OSError(errno.EPERM, "no links")), \
                patch.object(platform_io, "publish_backup", damage), \
                self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            self.command(RECOMMENDED)
        self.assertEqual(self.live.read_bytes(), data)
        self.assertNotEqual(self.backup.read_bytes(), data)
        self.assertFalse(list(self.directory.glob(".uwf-bt-*")))

    def test_all_states(self):
        # Walk every combination, including all 8 historical Blur variants.
        for platform in PROFILES:
            data = self.sources[platform.name]
            self.live.write_bytes(data)
            self.command("install")
            identity = self.backup.stat()
            for action, expected in platform.hashes.items():
                with self.subTest(platform=platform.name, action=action):
                    self.assertIn(expected, self.command(action))
                    first = self.live.stat()
                    self.assertIn(expected, self.command("status"))
                    self.command(action)
                    self.assertEqual(self.live.stat().st_ino, first.st_ino)
                    self.assertEqual(self.live.stat().st_mtime_ns, first.st_mtime_ns)
                    self.assertEqual(self.backup.stat().st_ino, identity.st_ino)
                    self.assertEqual(self.backup.stat().st_mtime_ns, identity.st_mtime_ns)
                    self.assertEqual(self.backup.read_bytes(), data)
                    self.assertEqual(install.digest(self.live.read_bytes()), expected)
            self.command("install-all-blur-original")
            self.command(RECOMMENDED)
            self.command("uninstall")
            self.assertEqual(self.live.read_bytes(), data)
            self.assertEqual(self.backup.read_bytes(), data)
            self.backup.unlink()

    def test_reject_unknown_mixed_and_locked(self):
        for p, other in ((LINUX, WINDOWS), (WINDOWS, LINUX)):
            data = self.sources[p.name]
            self.live.write_bytes(data)
            with locked(self.directory, False):
                with self.assertRaises(BlockingIOError):
                    self.command("install")
            self.assertFalse(self.backup.exists())
            with self.assertRaises(ValueError):
                install.build_image(data, other.hashes[RECOMMENDED])
            self.backup.write_bytes(self.sources[other.name])
            for action in ("status", RECOMMENDED, "restore"):
                with self.assertRaises(ValueError):
                    self.command(action)
            self.assertEqual(self.live.read_bytes(), data)
            self.backup.unlink()
            self.command(RECOMMENDED)
            patched = self.live.read_bytes()
            self.backup.unlink()
            with self.assertRaises(ValueError):
                self.command("restore")
            self.backup.write_bytes(data)
            for original in (data, patched):
                damaged = bytearray(original)
                damaged[len(damaged) // 2] ^= 1
                self.live.write_bytes(damaged)
                for action in ("status", RECOMMENDED, "restore"):
                    with self.assertRaises(ValueError):
                        self.command(action)
                    self.assertEqual(self.live.read_bytes(), damaged)
                    self.assertEqual(self.backup.read_bytes(), data)
            self.backup.unlink()

    def test_interruption(self):
        # Fail before backup publication, between publications and after
        # replacement. Each restart must see either the old or the new file.
        publish = install.publish
        for p in PROFILES:
            data = self.sources[p.name]
            for stop in range(3):
                self.live.write_bytes(data)

                def interrupt(*args, replace):
                    if stop == int(replace):
                        raise InterruptedError()
                    publish(*args, replace=replace)
                    if replace:
                        raise InterruptedError()

                with patch.object(install, "publish", interrupt), self.assertRaises(InterruptedError):
                    self.command(RECOMMENDED)
                self.assertFalse(list(self.directory.glob(".uwf-bt-*")))
                self.assertEqual(self.backup.exists(), stop > 0)
                if stop:
                    self.assertEqual(self.backup.read_bytes(), data)
                self.assertEqual(install.digest(self.live.read_bytes()),
                                 p.stock if stop < 2 else p.hashes[RECOMMENDED])
                self.command(RECOMMENDED)
                self.command("restore")
                self.assertEqual(self.live.read_bytes(), data)
                self.backup.unlink()

    def test_process_exit_after_backup(self):
        # Hard exit leaves the staged output behind. Never trust that file on retry.
        script = """
import errno, install, os, sys
from pathlib import Path
def unsupported(*args):
    raise OSError(errno.EOPNOTSUPP, "no links")
if sys.argv[2] == "no-links":
    os.link = unsupported
real = install.publish
def stop(*args, replace):
    if replace:
        os._exit(73)
    real(*args, replace=False)
install.publish = stop
install.run(Path(sys.argv[1]), "install-all-blur")
"""
        for p, strategy in product(PROFILES, ("normal", "no-links")):
            data = self.sources[p.name]
            self.live.write_bytes(data)
            result = subprocess.run([sys.executable, "-B", "-c", script, self.game, strategy],
                                    cwd=HERE, timeout=30)
            self.assertEqual(result.returncode, 73)
            self.assertEqual(self.backup.read_bytes(), data)
            self.assertEqual(self.live.read_bytes(), data)
            leftovers = list(self.directory.glob(".uwf-bt-*"))
            self.assertEqual(len(leftovers), 1)
            leftovers[0].write_bytes(b"partial output")
            with redirect_stdout(io.StringIO()):
                install.run(self.game, RECOMMENDED)
                install.run(self.game, "restore")
            self.assertEqual(leftovers[0].read_bytes(), b"partial output")
            self.assertEqual(self.live.read_bytes(), data)
            self.assertEqual(self.backup.read_bytes(), data)
            leftovers[0].unlink()
            self.backup.unlink()

    def test_verifier_rejects_damage(self):
        from image_checks import Reader, inspect
        for p in PROFILES:
            data = self.sources[p.name]
            output = install.build_image(data, p.hashes[RECOMMENDED])
            reader = Reader(output)
            # Relocation page, resource leaf, IAT, FieldRVA data and an
            # untouched method's instruction must all be covered.
            first = next(i for i, (rva, _) in enumerate(reader.methods) if rva)
            for pos in (len(output)-512, reader.resource+72, 0x200, reader.fields,
                        reader.body(first)[1]-1):
                damaged = bytearray(output)
                damaged[pos] ^= 1
                with self.assertRaises(AssertionError):
                    inspect(data, damaged, 7, "blur")

    def test_discovery_and_busy_game(self):
        root = self.game / "Steam"
        apps = self.game / "second library" / "steamapps"
        (root / "steamapps").mkdir(parents=True)
        (root / "steamapps/libraryfolders.vdf").write_text(
            '"path"  "' + str(apps.parent).replace(chr(92), chr(92)*2) + '"', encoding="utf-8")
        game = apps / "common/BATTLETECH"
        (game / install.MANAGED).mkdir(parents=True)
        (apps / "appmanifest_637090.acf").touch()
        (game / install.MANAGED / install.DLL).touch()
        with patch.object(install, "steam_roots", return_value=[root]):
            self.assertEqual(install.discover_game(), game.resolve())
        self.live.write_bytes(self.sources[WINDOWS.name])
        query = "windows_process_names" if os.name == "nt" else "linux_process_names"
        with patch("platform_io." + query, return_value=["BattleTech.exe"]):
            with self.assertRaisesRegex(ValueError, "Close BATTLETECH"):
                self.command(RECOMMENDED)
        self.assertFalse(self.backup.exists())

    def test_windows_mono(self):
        # Windows game code and the four available Windows Unity modules,
        # with Linux Mono and verified Linux copies of remaining dependencies.
        linux = fixture(LINUX)
        windows = fixture(WINDOWS)
        shutil.copyfile(linux.parent / "MonoBleedingEdge/x86_64" / MONO.name, self.game / MONO.name)
        for line in (HERE / "MANAGED.SHA256SUMS").read_text().splitlines():
            checksum, name = line.split("  ", 1)
            if name == install.DLL:
                continue
            if name in WINDOWS_MODULES:
                source, checksum = windows / name, WINDOWS_MODULES[name]
            else:
                source = linux / name
            target = self.directory / name
            shutil.copyfile(source, target)
            self.assertEqual(install.digest(target.read_bytes()), checksum)
        self.live.write_bytes(self.sources[WINDOWS.name])
        states = ("stock", "patched", "terrain", "both", "cinema", "wide-cinema",
                  "terrain-cinema", "all")
        for action, (mask, mode) in OPTIONS.items():
            state = states[mask] + ("/" + mode if mode else "")
            self.command(action)
            run_probes(self, self.game, state, windows=True)

    def test_pe_and_method_scope(self):
        from image_checks import inspect_pair
        for action, (mask, mode) in OPTIONS.items():
            with self.subTest(action=action):
                inspect_pair([(self.sources[p.name], install.build_image(
                    self.sources[p.name], p.hashes[action])) for p in PROFILES], mask, mode)


WINDOWS_MODULES = {
    "UnityEngine.CoreModule.dll": "df324a1e94f548fbd3bf8a9ec12b48b229d830d1828ba1912d95f7b00d45e914",
    "UnityEngine.UI.dll": "cc3abd96d01604a4d45506bfc0ea0a4c2ea433259e284cbd5c4d80a90a1a4941",
    "UnityEngine.UIModule.dll": "6df312607305eb2de38f109de0053fef6cf334ecfaef90c240285d8c54e7f840",
    "UnityEngine.VideoModule.dll": "aa7de5d0c37aa48e4cfa25e4601a5641b9c244a45a8baa80cb1418958190809f",
}

if __name__ == "__main__":
    unittest.main()
