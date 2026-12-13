"""Windows filesystem, process, and Steam discovery support for the SotFS installer."""

from contextlib import contextmanager
import csv
import ctypes
from ctypes import wintypes
import msvcrt
import os
from pathlib import Path
import stat
import subprocess
import winreg


LOCK_NAME = ".uwf-sotfs.lock"
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 1
OPEN_EXISTING = 3
OPEN_ALWAYS = 4
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_ATTRIBUTE_TAG_INFO = 9
FILE_TYPE_DISK = 1
ERROR_SHARING_VIOLATION = 32
ERROR_INSUFFICIENT_BUFFER = 122
DACL_SECURITY_INFORMATION = 4
MOVEFILE_REPLACE_EXISTING = 1
MOVEFILE_WRITE_THROUGH = 8
DRIVE_REMOVABLE = 2
DRIVE_FIXED = 3
INVALID_HANDLE = ctypes.c_void_p(-1).value

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
security = ctypes.WinDLL("advapi32", use_last_error=True)
kernel.CreateFileW.argtypes = (
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
)
kernel.CreateFileW.restype = wintypes.HANDLE
kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel.GetFileType.argtypes = (wintypes.HANDLE,)
kernel.GetFileInformationByHandleEx.argtypes = (
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
)
kernel.MoveFileExW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD)
kernel.GetVolumePathNameW.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
kernel.GetDriveTypeW.argtypes = (wintypes.LPCWSTR,)
kernel.GetVolumeInformationW.argtypes = (
    wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, wintypes.LPDWORD,
    wintypes.LPDWORD, wintypes.LPDWORD, wintypes.LPWSTR, wintypes.DWORD,
)
kernel.GetSystemDirectoryW.argtypes = (wintypes.LPWSTR, wintypes.UINT)
security.GetKernelObjectSecurity.argtypes = (
    wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.LPDWORD,
)


def _file_attributes(handle):
    info = (wintypes.DWORD * 2)()
    if not kernel.GetFileInformationByHandleEx(handle, FILE_ATTRIBUTE_TAG_INFO, info, ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return info[0]


def _open_regular(path, *, access=GENERIC_READ, share=FILE_SHARE_READ, creation=OPEN_EXISTING):
    if any(":" in part for part in path.absolute().parts[1:]):
        raise ValueError(f"Alternate data streams are unsupported: {path}")
    handle = kernel.CreateFileW(str(path), access, share, None, creation, FILE_FLAG_OPEN_REPARSE_POINT, None)
    if handle == INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        forbidden = stat.FILE_ATTRIBUTE_DIRECTORY | stat.FILE_ATTRIBUTE_REPARSE_POINT
        if kernel.GetFileType(handle) != FILE_TYPE_DISK or _file_attributes(handle) & forbidden:
            raise ValueError(f"Expected a regular file without a reparse point at {path}.")
    except BaseException:
        kernel.CloseHandle(handle)
        raise
    return handle


@contextmanager
def _regular_handle(path, **options):
    handle = _open_regular(path, **options)
    try:
        yield handle
    finally:
        kernel.CloseHandle(handle)


def read_executable(path):
    handle = _open_regular(path)
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        kernel.CloseHandle(handle)
        raise
    with os.fdopen(descriptor, "rb") as stream:
        return stream.read(), stat.S_IMODE(os.fstat(stream.fileno()).st_mode)


def _require_local_ntfs(game):
    volume = ctypes.create_unicode_buffer(32768)
    if not kernel.GetVolumePathNameW(str(game.resolve(strict=True)), volume, len(volume)):
        raise ctypes.WinError(ctypes.get_last_error())
    if kernel.GetDriveTypeW(volume.value) not in (DRIVE_FIXED, DRIVE_REMOVABLE):
        raise ValueError("Use a local NTFS Steam library on Windows.")
    filesystem = ctypes.create_unicode_buffer(32)
    if not kernel.GetVolumeInformationW(volume.value, None, 0, None, None, None, filesystem, len(filesystem)):
        raise ctypes.WinError(ctypes.get_last_error())
    if filesystem.value != "NTFS":
        raise ValueError("Use a local NTFS Steam library on Windows.")


@contextmanager
def lock_game(game, *, exclusive):
    _require_local_ntfs(game)
    access = GENERIC_READ | GENERIC_WRITE if exclusive else GENERIC_READ
    share = 0 if exclusive else FILE_SHARE_READ
    try:
        handle = _open_regular(game / LOCK_NAME, access=access, share=share, creation=OPEN_ALWAYS)
    except OSError as error:
        if error.winerror == ERROR_SHARING_VIOLATION:
            raise BlockingIOError("The installer lock is in use.") from error
        raise
    try:
        yield
    finally:
        kernel.CloseHandle(handle)


def _dacl(handle):
    required = wintypes.DWORD()
    security.GetKernelObjectSecurity(handle, DACL_SECURITY_INFORMATION, None, 0, ctypes.byref(required))
    error = ctypes.get_last_error()
    if error != ERROR_INSUFFICIENT_BUFFER:
        raise ctypes.WinError(error)
    descriptor = ctypes.create_string_buffer(required.value)
    if not security.GetKernelObjectSecurity(handle, DACL_SECURITY_INFORMATION, descriptor,
                                            len(descriptor), ctypes.byref(required)):
        raise ctypes.WinError(ctypes.get_last_error())
    return descriptor.raw


def move_staged(staged, destination, *, live, replace):
    # A same-volume rename keeps the staged file's ACL. Reject a mismatch before
    # publishing either the backup or the replacement.
    with _regular_handle(live) as original, _regular_handle(staged) as candidate:
        if _file_attributes(original) & stat.FILE_ATTRIBUTE_READONLY:
            raise PermissionError(f"The live executable is read-only: {live}")
        if _dacl(original) != _dacl(candidate):
            raise PermissionError(f"The staged file has different permissions from {live}.")
    flags = MOVEFILE_WRITE_THROUGH
    if replace:
        flags |= MOVEFILE_REPLACE_EXISTING
    if not kernel.MoveFileExW(str(staged), str(destination), flags):
        raise ctypes.WinError(ctypes.get_last_error())


def steam_roots():
    keys = (
        (winreg.HKEY_CURRENT_USER, "SteamPath", 0),
        (winreg.HKEY_LOCAL_MACHINE, "InstallPath", winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_LOCAL_MACHINE, "InstallPath", winreg.KEY_WOW64_64KEY),
    )
    roots = []
    for hive, name, view in keys:
        try:
            with winreg.OpenKey(hive, r"Software\Valve\Steam", 0, winreg.KEY_READ | view) as key:
                location, kind = winreg.QueryValueEx(key, name)
        except OSError:
            continue
        if kind == winreg.REG_EXPAND_SZ:
            location = winreg.ExpandEnvironmentStrings(location)
        if isinstance(location, str) and Path(location).is_absolute():
            roots.append(Path(location))
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        location = os.environ.get(variable)
        if location and Path(location).is_absolute():
            roots.append(Path(location) / "Steam")
    return tuple(dict.fromkeys(roots))


def check_game_closed(executable):
    system = ctypes.create_unicode_buffer(32768)
    length = kernel.GetSystemDirectoryW(system, len(system))
    if not 0 < length < len(system):
        raise ValueError("Could not locate the Windows system directory.")
    command = [str(Path(system.value) / "tasklist.exe"), "/FO", "CSV", "/NH"]
    try:
        result = subprocess.run(command, check=True, capture_output=True, encoding="oem", errors="replace", timeout=10)
        rows = list(csv.reader(result.stdout.splitlines(), strict=True))
    except (OSError, subprocess.SubprocessError, csv.Error) as error:
        raise ValueError("Could not verify the Windows process list.") from error
    if not rows or any(len(row) != 5 or not row[1].isascii() or not row[1].isdecimal() for row in rows):
        raise ValueError("Could not verify the Windows process list.")
    if any(row[0].casefold() == executable.casefold() for row in rows):
        raise ValueError("Close Dark Souls II before changing the executable.")
