"""Host operations. The host OS and the assembly's target platform are independent."""
from contextlib import contextmanager
import os
from pathlib import Path
import stat


def steam_roots():
    if os.name == 'nt':
        import winreg
        for hive, key, value in (
            (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath'),
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Valve\Steam', 'InstallPath'),
        ):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    yield Path(winreg.QueryValueEx(handle, value)[0])
            except FileNotFoundError:
                continue
    else:
        home = Path.home()
        data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
        yield from (home / ".steam/steam", home / ".steam/root", data / "Steam",
                    home / ".var/app/com.valvesoftware.Steam/data/Steam")


def checked_stat(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise ValueError(f"Refusing a symbolic link or reparse point at {path}")
    return info


class GameRunning(ValueError):
    """The game must exit before publishing a replacement."""


def check_game_closed():
    if os.name == 'nt':
        names = windows_process_names()
    else:
        names = linux_process_names()
    if any(n.lower() in ('battletech', 'battletech.exe') for n in names):
        raise GameRunning("Close BATTLETECH before changing the installation.")


def linux_process_names():
    for pid in Path("/proc").iterdir():
        if pid.name.isdecimal():
            try:
                yield (pid / "comm").read_text(errors="replace").strip()
                yield Path(os.readlink(pid / "exe")).name
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue


if os.name == 'nt':
    import ctypes as c
    from ctypes import wintypes as wt

    kernel = c.WinDLL("kernel32", use_last_error=True)

    def api(name, result, *args):
        f = getattr(kernel, name)
        f.argtypes, f.restype = args, result
        return f

    class ProcessEntry(c.Structure):
        _fields_ = [('size', wt.DWORD), ('usage', wt.DWORD), ('pid', wt.DWORD),
                    ('heap', c.c_size_t), ('module', wt.DWORD), ('threads', wt.DWORD),
                    ('parent', wt.DWORD), ('priority', wt.LONG), ('flags', wt.DWORD),
                    ('name', wt.WCHAR * 260)]

    snapshot = api("CreateToolhelp32Snapshot", wt.HANDLE, wt.DWORD, wt.DWORD)
    first = api("Process32FirstW", wt.BOOL, wt.HANDLE, c.POINTER(ProcessEntry))
    next_entry = api("Process32NextW", wt.BOOL, wt.HANDLE, c.POINTER(ProcessEntry))
    close = api("CloseHandle", wt.BOOL, wt.HANDLE)
    mutex = api("CreateMutexW", wt.HANDLE, wt.LPVOID, wt.BOOL, wt.LPCWSTR)
    move = api("MoveFileExW", wt.BOOL, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD)

    def windows_process_names():
        handle = snapshot(2, 0)  # TH32CS_SNAPPROCESS
        if handle == wt.HANDLE(-1).value:
            raise c.WinError(c.get_last_error())
        try:
            item = ProcessEntry()
            item.size = c.sizeof(item)
            if not first(handle, c.byref(item)):
                raise c.WinError(c.get_last_error())
            while True:
                yield item.name
                if not next_entry(handle, c.byref(item)):
                    if c.get_last_error() != 18:  # ERROR_NO_MORE_FILES
                        raise c.WinError(c.get_last_error())
                    return
        finally:
            close(handle)

    @contextmanager
    def locked(directory, readonly):
        # A named object's lifetime is the lock. No persistent lock file and
        # no handle on the DLL itself, which would prevent its replacement.
        info = checked_stat(directory)
        name = f"Global\\UWF-BATTLETECH-{info.st_dev:x}-{info.st_ino:x}"
        c.set_last_error(0)
        handle = mutex(None, False, name)
        error = c.get_last_error()
        if not handle:
            raise c.WinError(error)
        try:
            if error == 183:  # ERROR_ALREADY_EXISTS
                raise BlockingIOError("Another BATTLETECH installer is running.")
            yield None
        finally:
            close(handle)

    def publish(source, destination, directory_fd, *, replace):
        # WRITE_THROUGH plus REPLACE_EXISTING only for the live assembly.
        if not move(str(source), str(destination), 8 | int(replace)):
            raise c.WinError(c.get_last_error())
else:
    import ctypes
    import errno
    import fcntl

    def publish_backup(source, destination, directory_fd):
        try:
            os.link(source, destination)
            return
        except OSError as error:
            # Some Linux drivers reject hard links with EPERM. Never retry
            # EEXIST or unrelated I/O errors with a different operation.
            if error.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK):
                raise

        # Publish the already synced and verified file in one operation. An
        # O_EXCL copy to the final name could leave a truncated backup on exit.
        rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
        if rename is not None:
            rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                               ctypes.c_char_p, ctypes.c_uint)
            if rename(directory_fd, os.fsencode(source.name),
                      directory_fd, os.fsencode(destination.name), 1) == 0:  # RENAME_NOREPLACE
                return
            code = ctypes.get_errno()
            if code not in (errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP):
                raise OSError(code, os.strerror(code), destination)
        raise OSError(errno.EOPNOTSUPP, "Cannot safely create the original backup. "
                      "Use a filesystem supporting hard links or atomic no-replace rename")

    @contextmanager
    def locked(directory, readonly):
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            lock = fcntl.LOCK_SH if readonly else fcntl.LOCK_EX
            fcntl.flock(fd, lock | fcntl.LOCK_NB)
            yield fd
        finally:
            os.close(fd)

    def publish(source, destination, directory_fd, *, replace):
        if replace:
            os.replace(source, destination)
        else:
            publish_backup(source, destination, directory_fd)
        os.fsync(directory_fd)
