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
        """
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
            if os.path.lexists(path):
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        except OSError:
            pass



    def _rmtree_win(path: str) -> None:
        def on_error(func, failed_path, _exc_info):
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
        # was visited first.  Fix permissions bottom-up and retry.
        for dirpath, dirnames, filenames in os.walk(path, topdown=False):
            for name in filenames:
                full = os.path.join(dirpath, name)
                _make_writable(full)
                _reset_dacl(full)
                try:
                    os.unlink(full)
                except OSError:
                    pass
            for name in dirnames:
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
    if os.name == "nt":
        try:
            _rmtree_win(path_str)
        except Exception:
            shutil.rmtree(path_str, ignore_errors=True)
    else:
        shutil.rmtree(path_str, ignore_errors=True)
