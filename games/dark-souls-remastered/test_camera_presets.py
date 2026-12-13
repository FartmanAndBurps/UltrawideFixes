"""Selector regressions. Set DSR_TEST_STOCK to a private, genuine stock archive."""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

import camera_presets as selector


WINDOWS = os.name == 'nt'
if WINDOWS:
    import windows_support


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = os.environ.get('DSR_TEST_STOCK')
        if not fixture:
            raise unittest.SkipTest('set DSR_TEST_STOCK to the private stock archive')
        cls.stock = Path(fixture).read_bytes()
        if selector.sha256(cls.stock) != selector.STOCK_SHA256:
            raise ValueError('DSR_TEST_STOCK failed SHA-256 verification')

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.game = Path(directory.name) / 'Steam Library é'
        self.live = self.game / selector.ARCHIVE_PATH
        self.live.parent.mkdir(parents=True)
        self.live.write_bytes(self.stock)
        self.backup = self.live.with_suffix('.dcx.camera-stock')

    def choose(self, preset, backup=None):
        with selector.archive_lock(self.live.parent, exclusive=preset != 'status'):
            return selector.select(self.live, backup if backup is not None else self.backup, preset)

    def test_explicit_backup_is_used_for_future_selections_and_restore(self):
        folder = self.live.parent / 'External copies'
        folder.mkdir()
        backup = folder / 'alternate.dcx'
        self.choose('+50', backup)
        self.assertEqual(backup.read_bytes(), self.stock)
        self.assertFalse(self.backup.exists())
        with self.assertRaisesRegex(ValueError, 'Provide a verified stock file'):
            self.choose('+75')
        self.choose('+75', backup)
        self.choose('stock', backup)
        self.assertEqual(self.live.read_bytes(), self.stock)

    def test_corrupt_backup_is_preserved_and_prevents_writes(self):
        self.backup.write_bytes(b'other data')
        with self.assertRaisesRegex(ValueError, 'stock backup failed SHA-256'):
            self.choose('+25')
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), b'other data')

    def test_restore_replaces_recompressed_stock_with_original_bytes(self):
        self.backup.write_bytes(self.stock)
        alternative = self._repack(selector.unpack_dcx(self.stock))
        self.assertNotEqual(alternative, self.stock)
        self.live.write_bytes(alternative)
        self.assertEqual(self.choose('status'), ('stock', alternative))
        self.choose('stock')
        self.assertEqual(self.live.read_bytes(), self.stock)

    def test_rejects_changes_to_wrapper_sizes_payload_and_camera_fields(self):
        self.backup.write_bytes(self.stock)
        changed_header = bytearray(self.stock)
        changed_header[0] ^= 1
        changed_size = bytearray(self.stock)
        changed_size[selector.DCX_COMPRESSED_SIZE + 3] ^= 1
        invalid_payload = self.stock[:selector.DCX_HEADER_SIZE] + bytes(len(self.stock) - selector.DCX_HEADER_SIZE)
        data = bytearray(selector.unpack_dcx(self.stock))
        data[selector.DISTANCE_OFFSET - 1] ^= 1
        foreign_change = self._repack(data)
        data[selector.DISTANCE_OFFSET - 1] ^= 1
        struct.pack_into('<f', data, selector.DISTANCE_OFFSET, 8.0)
        foreign_distance = self._repack(data)
        for archive, error, message in (
            (changed_header, ValueError, 'different DCX header'),
            (changed_size, ValueError, 'unexpected DCX size'),
            (invalid_payload, zlib.error, ''),
            (foreign_change, ValueError, 'changes outside LockCamParam'),
            (foreign_distance, ValueError, 'unrecognised camera distance'),
        ):
            with self.subTest(message=message):
                self.live.write_bytes(archive)
                with self.assertRaisesRegex(error, message):
                    self.choose('stock')
                self.assertEqual(self.live.read_bytes(), archive)
                self.assertEqual(self.backup.read_bytes(), self.stock)

    def _repack(self, data):
        compressed = zlib.compress(data, level=9)
        header = bytearray(self.stock[:selector.DCX_HEADER_SIZE])
        struct.pack_into('>I', header, selector.DCX_COMPRESSED_SIZE, len(compressed))
        return header + compressed

    def test_backup_cannot_clobber_file_appearing_during_operation(self):
        def create_racing_backup(*args, **kwargs):
            self.backup.write_bytes(b'created by another program')
            return write_verified(*args, **kwargs)

        write_verified = selector.write_verified
        with patch.object(selector, 'write_verified', side_effect=create_racing_backup):
            with self.assertRaisesRegex(OSError, r'(?i)exist'):
                self.choose('+25')
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), b'created by another program')
        self.assertFalse(list(self.live.parent.glob(f'.{self.live.name}.*')))

    def test_archive_changed_during_operation_is_preserved(self):
        def external_write(*args, **kwargs):
            if kwargs.get('previous') is not None:
                self.live.write_bytes(b'changed by another program')
            return write_verified(*args, **kwargs)

        write_verified = selector.write_verified
        with patch.object(selector, 'write_verified', side_effect=external_write):
            with self.assertRaisesRegex(OSError, 'changed during the operation'):
                self.choose('+50')
        self.assertEqual(self.live.read_bytes(), b'changed by another program')
        self.assertEqual(self.backup.read_bytes(), self.stock)

    def test_rechecks_process_before_replacement(self):
        with patch.object(selector, 'check_game_closed', side_effect=[None, ValueError('game has started')]):
            with self.assertRaisesRegex(ValueError, 'game has started'):
                self.choose('+75')
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.choose('+75')

    @unittest.skipUnless(WINDOWS, 'Windows sharing and file attributes')
    def test_windows_read_only_and_sharing_conflicts_preserve_archive(self):
        self.live.chmod(0o444)
        try:
            with self.assertRaisesRegex(PermissionError, 'read-only'):
                self.choose('+25')
            self.assertFalse(self.backup.exists())
        finally:
            self.live.chmod(0o666)
        with windows_support._regular_handle(self.live):
            with self.assertRaises(OSError) as failure:
                self.choose('+25')
        self.assertIn(failure.exception.winerror, (5, 32))
        self.assertEqual(self.live.read_bytes(), self.stock)
        self.assertEqual(self.backup.read_bytes(), self.stock)
        self.assertFalse(list(self.live.parent.glob(f'.{self.live.name}.*')))
        self.choose('+25')

    @unittest.skipUnless(WINDOWS, 'Windows NTFS access control')
    def test_windows_custom_file_acl_blocks_replacement(self):
        icacls = Path(os.environ['SystemRoot']) / 'System32/icacls.exe'
        subprocess.run([icacls, self.live, '/inheritance:d'], check=True, capture_output=True)
        with self.assertRaisesRegex(PermissionError, 'different permissions'):
            self.choose('+50')
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.live.read_bytes(), self.stock)

    @unittest.skipUnless(WINDOWS, 'Windows reparse points')
    def test_windows_refuses_junction_at_backup_path(self):
        target = self.live.parent / 'Other data'
        target.mkdir()
        cmd = Path(os.environ['SystemRoot']) / 'System32/cmd.exe'
        subprocess.run([cmd, '/d', '/c', 'mklink', '/J', self.backup, target],
                       check=True, capture_output=True)
        with self.assertRaises((OSError, ValueError)):
            self.choose('+50')
        self.assertTrue(self.backup.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        self.assertEqual(self.live.read_bytes(), self.stock)


class LinuxSupportTests(unittest.TestCase):
    @unittest.skipIf(WINDOWS, 'Linux process enumeration')
    def test_running_proton_process_uses_truncated_comm(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / selector.GAME_EXE
            shutil.copy2(shutil.which('sleep'), exe)
            selector.check_game_closed()
            with subprocess.Popen([exe, '20']) as child:
                try:
                    with self.assertRaisesRegex(ValueError, 'Close Dark Souls Remastered'):
                        selector.check_game_closed()
                finally:
                    if child.poll() is None:
                        child.terminate()
            selector.check_game_closed()


class WindowsSupportTests(unittest.TestCase):
    @unittest.skipUnless(WINDOWS, 'Windows process enumeration')
    def test_running_game_name_and_malformed_process_list(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / selector.GAME_EXE.lower()
            ping = Path(os.environ['SystemRoot']) / 'System32/ping.exe'
            shutil.copyfile(ping, exe)
            selector.check_game_closed()
            with subprocess.Popen([exe, '-n', '30', '127.0.0.1'], stdout=subprocess.DEVNULL) as child:
                try:
                    with self.assertRaisesRegex(ValueError, 'Close Dark Souls Remastered'):
                        selector.check_game_closed()
                finally:
                    if child.poll() is None:
                        child.terminate()
            selector.check_game_closed()
        with patch.object(windows_support.subprocess, 'run',
                          return_value=subprocess.CompletedProcess([], 0, stdout='unexpected result')):
            with self.assertRaisesRegex(ValueError, 'Could not verify the Windows process list'):
                selector.check_game_closed()

    @unittest.skipUnless(WINDOWS, 'Windows cross-process file sharing locks')
    def test_windows_shared_readers_exclusive_writers_and_release(self):
        script = """
import sys
import time
from pathlib import Path
from camera_presets import archive_lock
with archive_lock(Path(sys.argv[1]), exclusive=sys.argv[2] == 'writer'):
    print('held', flush=True)
    time.sleep(20)
"""
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            for access in ('reader', 'writer'):
                with self._child_lock(script, directory, access):
                    if access == 'reader':
                        with selector.archive_lock(directory, exclusive=False):
                            pass
                    else:
                        with self.assertRaises(BlockingIOError), selector.archive_lock(directory, exclusive=False):
                            self.fail('Reader acquired write lock')
                    with self.assertRaises(BlockingIOError), selector.archive_lock(directory, exclusive=True):
                        self.fail('Writer acquired held lock')
                with selector.archive_lock(directory, exclusive=True):
                    pass

    @contextmanager
    def _child_lock(self, script, directory, access):
        with subprocess.Popen([sys.executable, '-B', '-c', script, str(directory), access],
                              cwd=Path(__file__).parent, stdout=subprocess.PIPE, text=True) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(), 'held')
                yield
            finally:
                child.terminate()


if __name__ == '__main__':
    unittest.main()
