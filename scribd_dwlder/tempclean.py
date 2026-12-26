"""Robust temporary-directory cleanup.

Chromium/Edge browser profiles can contain cache files with AppContainer ACLs
or may still be briefly locked by helper processes after the browser exits.
On Windows this module first clears read-only attributes and tries again,
then rewrites restrictive ACLs on the files it owns.  Elsewhere it is just a
thin wrapper around :func:`shutil.rmtree`.
"""

from __future__ import annotations

import os
import shutil
import stat
import sys


def _is_reparse_point(path: str) -> bool:
    """Return whether *path* itself is a Windows reparse point."""
    try:
        info = os.stat(path, follow_symlinks=False)
    except OSError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    reparse_point = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x00000400)
    return bool(attributes & reparse_point)


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _SE_FILE_OBJECT = 1
    _DACL_SECURITY_INFORMATION = 0x00000004
    _PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000
    _SDDL_REVISION_1 = 1
    _ERROR_SUCCESS = 0

    _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.ULONG),
    ]
    _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL
    _advapi32.GetSecurityDescriptorDacl.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.BOOL),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.BOOL),
    ]
    _advapi32.GetSecurityDescriptorDacl.restype = wintypes.BOOL
    _advapi32.SetNamedSecurityInfoW.argtypes = [
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    _advapi32.SetNamedSecurityInfoW.restype = wintypes.DWORD
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p

    def _reset_dacl(path: str) -> bool:
        """Replace a file's DACL with full control for its owner/current user.

        Only works when the current process owns the object (or has
        WRITE_DAC); failures are reported as ``False`` and ignored.
        Reparse points must be unlinked themselves, never have their targets'
        security descriptors changed.
        """
        if _is_reparse_point(path):
            return False
        sddl = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;;FA;;;OW)"
        new_sd = ctypes.c_void_p()
        ok = _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl, _SDDL_REVISION_1, ctypes.byref(new_sd), None
        )
        if not ok:
            return False
        try:
            present = wintypes.BOOL()
            dacl = ctypes.c_void_p()
            defaulted = wintypes.BOOL()
            if not _advapi32.GetSecurityDescriptorDacl(
                new_sd, ctypes.byref(present), ctypes.byref(dacl), ctypes.byref(defaulted)
            ):
                return False
            err = _advapi32.SetNamedSecurityInfoW(
                path,
                _SE_FILE_OBJECT,
                _DACL_SECURITY_INFORMATION | _PROTECTED_DACL_SECURITY_INFORMATION,
                None,
                None,
                dacl,
                None,
            )
            return err == _ERROR_SUCCESS
        finally:
            _kernel32.LocalFree(new_sd)

    def _make_writable(path: str) -> None:
        try:
            if os.path.lexists(path) and not _is_reparse_point(path):
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        except OSError:
            pass


    def _remove_reparse_point(path: str, directory: bool) -> None:
        """Remove a link/reparse point without changing its target."""
        removals = (os.rmdir, os.unlink) if directory else (os.unlink, os.rmdir)
        for remove in removals:
            try:
                remove(path)
                return
            except OSError:
                pass


    def _rmtree_win(path: str) -> None:
        def real_entries_bottom_up() -> list[tuple[str, list[str], list[str]]]:
            entries: list[tuple[str, list[str], list[str]]] = []
            for dirpath, dirnames, filenames in os.walk(
                path, topdown=True, followlinks=False
            ):
                real_dirs: list[str] = []
                for name in dirnames:
                    full = os.path.join(dirpath, name)
                    if _is_reparse_point(full):
                        _remove_reparse_point(full, directory=True)
                    else:
                        real_dirs.append(name)
                dirnames[:] = real_dirs
                entries.append((dirpath, filenames, real_dirs))
            return entries

        # Do not let shutil's first pass descend into a junction/symlink.
        real_entries_bottom_up()

        def on_error(func, failed_path, _exc_info):
            if _is_reparse_point(failed_path):
                # The shutil operation (unlink/rmdir) removes the link itself.
                # Do not chmod or change the DACL of its target first.
                try:
                    func(failed_path)
                except OSError:
                    pass
                return

            # First retry after clearing the read-only flag (handles files
            # whose handles have just been released).
            _make_writable(failed_path)
            try:
                func(failed_path)
                return
            except OSError:
                pass
            # Then try to fix AppContainer / restrictive ACLs we own.
            if _reset_dacl(failed_path):
                try:
                    func(failed_path)
                    return
                except OSError:
                    pass

        shutil.rmtree(path, onerror=on_error)

        if not os.path.exists(path):
            return

        # Some files may have been skipped because their parent directory
        # was visited first. Prune links before descent, then fix permissions
        # on the remaining real entries bottom-up and retry.
        entries = real_entries_bottom_up()

        for dirpath, filenames, real_dirs in reversed(entries):
            for name in filenames:
                full = os.path.join(dirpath, name)
                if _is_reparse_point(full):
                    _remove_reparse_point(full, directory=False)
                    continue
                _make_writable(full)
                _reset_dacl(full)
                try:
                    os.unlink(full)
                except OSError:
                    pass
            for name in real_dirs:
                full = os.path.join(dirpath, name)
                _make_writable(full)
                _reset_dacl(full)
                try:
                    os.rmdir(full)
                except OSError:
                    pass
        try:
            os.rmdir(path)
        except OSError:
            pass


def rmtree_force(path) -> None:
    """Remove a directory tree as thoroughly as possible without raising."""
    path_str = os.fspath(path)
    windows = sys.platform.startswith("win")
    if os.path.islink(path_str) or (windows and _is_reparse_point(path_str)):
        # os.walk(followlinks=False) does not protect a root that is itself a
        # link. Unlink only that root and never traverse its target.
        try:
            if windows:
                _remove_reparse_point(path_str, directory=os.path.isdir(path_str))
            else:
                os.unlink(path_str)
        except OSError:
            pass
        return
    if windows:
        try:
            _rmtree_win(path_str)
        except Exception:
            shutil.rmtree(path_str, ignore_errors=True)
    else:
        # CPython uses descriptor-based, no-follow traversal where supported.
        shutil.rmtree(path_str, ignore_errors=True)
