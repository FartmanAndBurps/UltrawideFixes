"""Windows filesystem and process support adapted from the Dark Souls installers."""

from contextlib import contextmanager
import csv
import ctypes
from ctypes import wintypes
import msvcrt
import os
from pathlib import Path
import stat
import subprocess


GENERIC_READ = 0x80000000
DELETE = 0x00010000
FILE_WRITE_ATTRIBUTES = 0x100
FILE_SHARE_READ = 1
OPEN_EXISTING = 3
CREATE_NEW = 1
FILE_FLAG_DELETE_ON_CLOSE = 0x04000000
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
FILE_ATTRIBUTE_TAG_INFO = 9
FILE_TYPE_DISK = 1
ERROR_SHARING_VIOLATION = 32
ERROR_FILE_EXISTS = 80
ERROR_ALREADY_EXISTS = 183
DRIVE_REMOVABLE = 2
DRIVE_FIXED = 3
INVALID_HANDLE = ctypes.c_void_p(-1).value

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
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
kernel.SetFileTime.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME),
                               ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME))
kernel.GetSystemDirectoryW.argtypes = (wintypes.LPWSTR, wintypes.UINT)
kernel.GetVolumePathNameW.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
kernel.GetDriveTypeW.argtypes = (wintypes.LPCWSTR,)
kernel.GetVolumeInformationW.argtypes = (
    wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, wintypes.LPDWORD,
    wintypes.LPDWORD, wintypes.LPDWORD, wintypes.LPWSTR, wintypes.DWORD,
)


def _file_attributes(handle):
    info = (wintypes.DWORD * 2)()
    if not kernel.GetFileInformationByHandleEx(handle, FILE_ATTRIBUTE_TAG_INFO, info, ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return info[0]


def _open_regular(path, *, access=GENERIC_READ, share=FILE_SHARE_READ,
                  creation=OPEN_EXISTING, flags=0):
    if any(":" in part for part in path.absolute().parts[1:]):
        raise ValueError(f"Alternate data streams are unsupported: {path}")
    handle = kernel.CreateFileW(str(path), access, share, None, creation,
                                flags | FILE_FLAG_OPEN_REPARSE_POINT, None)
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
def open_regular(path):
    try:
        handle = _open_regular(path, access=GENERIC_READ | FILE_WRITE_ATTRIBUTES)
    except PermissionError:
        # A stock file may be readable with no permission to set attributes.
        handle = _open_regular(path)
    else:
        # Suppress NTFS access-time updates on this handle, including deferred updates.
        unchanged = wintypes.FILETIME(0xFFFFFFFF, 0xFFFFFFFF)
        if not kernel.SetFileTime(handle, None, ctypes.byref(unchanged), None):
            error = ctypes.WinError(ctypes.get_last_error())
            kernel.CloseHandle(handle)
            raise error
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        kernel.CloseHandle(handle)
        raise
    with os.fdopen(descriptor, "rb") as stream:
        yield stream


def require_local_ntfs(directory):
    volume = ctypes.create_unicode_buffer(32768)
    if not kernel.GetVolumePathNameW(str(directory), volume, len(volume)):
        raise ctypes.WinError(ctypes.get_last_error())
    if kernel.GetDriveTypeW(volume.value) not in (DRIVE_FIXED, DRIVE_REMOVABLE):
        raise ValueError(f"Use a local NTFS directory on Windows: {directory}")
    filesystem = ctypes.create_unicode_buffer(32)
    if not kernel.GetVolumeInformationW(volume.value, None, 0, None, None, None, filesystem, len(filesystem)):
        raise ctypes.WinError(ctypes.get_last_error())
    if filesystem.value != "NTFS":
        raise ValueError(f"Use a local NTFS directory on Windows: {directory}")


@contextmanager
def lock_game(directory, lock_name):
    require_local_ntfs(directory)
    # CREATE_NEW prevents deleting an existing file or following a link. Windows
    # removes this lock when its handle closes, including on process termination.
    try:
        handle = _open_regular(directory / lock_name, access=GENERIC_READ | DELETE, share=0,
                               creation=CREATE_NEW, flags=FILE_FLAG_DELETE_ON_CLOSE)
    except OSError as error:
        if error.winerror in (ERROR_FILE_EXISTS, ERROR_ALREADY_EXISTS, ERROR_SHARING_VIOLATION):
            raise BlockingIOError("The game directory is locked by another installer.") from error
        raise
    try:
        yield
    finally:
        kernel.CloseHandle(handle)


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
        raise ValueError("Close Cruelty Squad before changing the installation.")
