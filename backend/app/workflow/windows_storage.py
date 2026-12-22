"""Open pinned UNC objects without following Windows reparse points."""

import os
import re
from contextlib import ExitStack
from pathlib import PureWindowsPath

from fastapi import HTTPException


def unc_root(value):
    if not value or not re.fullmatch(r"\\\\[\w.-]+\\[\w. -]+(?:\\[\w. -]+)*", value):
        raise ValueError("A dedicated ordinary UNC directory is required")
    components = value[2:].split("\\")
    if any(
        part.endswith((".", " "))
        or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]", part.split(".")[0], re.I)
        for part in components
    ):
        raise ValueError("Invalid UNC component")
    root = PureWindowsPath(value)
    if len(root.parts) < 2:
        raise ValueError("Configure a dedicated directory below the share")
    return root


def windows_handle(path, *, directory=False, write=False):
    import ctypes
    import msvcrt
    from ctypes import wintypes as w

    class Information(ctypes.Structure):
        _fields_ = [
            ("attributes", w.DWORD),
            ("created", w.FILETIME),
            ("accessed", w.FILETIME),
            ("written", w.FILETIME),
            ("volume", w.DWORD),
            ("size_high", w.DWORD),
            ("size_low", w.DWORD),
            ("links", w.DWORD),
            ("index_high", w.DWORD),
            ("index_low", w.DWORD),
        ]

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE)
    api.CreateFileW.restype = w.HANDLE
    api.CloseHandle.argtypes = (w.HANDLE,)
    api.GetFileInformationByHandle.argtypes = (w.HANDLE, ctypes.POINTER(Information))
    access = 0x80 if directory else 0x40000000 if write else 0x80000000
    share = 3 if directory else 0 if write else 1
    flags = 0x00200000
    if directory:
        flags |= 0x02000000
    handle = api.CreateFileW(str(path), access, share, None, 1 if write else 3, flags, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        info = Information()
        if not api.GetFileInformationByHandle(handle, ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        if (
            info.attributes & 0x400
            or bool(info.attributes & 0x10) != directory
            or (not directory and info.links != 1)
        ):
            raise OSError("Unexpected storage object")
        if directory:
            return lambda: api.CloseHandle(handle)
        fd = msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_WRONLY if write else os.O_RDONLY))
    except BaseException:
        api.CloseHandle(handle)
        raise

    try:
        return os.fdopen(fd, "wb" if write else "rb")
    except BaseException:
        os.close(fd)
        raise


def open_smb(settings, file_id, *, write=False):
    from uuid import UUID

    if os.name != "nt":
        raise HTTPException(503, "Windows SMB storage is unavailable on this host")
    root = unc_root(settings.windows_smb_root)
    with ExitStack() as pins:
        for parent in (*reversed(root.parents), root):
            pins.callback(windows_handle(parent, directory=True))
        return windows_handle(root / str(UUID(str(file_id))), write=write)
