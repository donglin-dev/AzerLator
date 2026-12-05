import ctypes
import errno
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from tempfile import NamedTemporaryFile

from azerlingo.auth import validate_api_key
from azerlingo.diagnostics import register_secret
from azerlingo.error_text import text as errors


class CredentialStore:
    def __init__(self, directory: Path | None = None):
        directory = directory if directory is not None else Path(os.environ["LOCALAPPDATA"]) / "AzerLingo"
        self.path = directory / "api-key.dpapi"

    def saved(self) -> bool:
        return self.path.is_file()

    def load(self) -> str | None:
        if not self.path.parent.exists():
            return None
        with _file_lock(self.path):
            try:
                encrypted = self.path.read_bytes()
            except FileNotFoundError:
                return None
            key = validate_api_key(_dpapi(encrypted, encrypt=False).decode("ascii"))
            register_secret(key)
            return key

    def save(self, api_key: str) -> None:
        api_key = validate_api_key(api_key)
        register_secret(api_key)
        encrypted = _dpapi(api_key.encode("ascii"), encrypt=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _file_lock(self.path), NamedTemporaryFile(dir=self.path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(encrypted)
                handle.flush()
                os.fsync(handle.fileno())
                handle.close()
                temporary.replace(self.path)
            finally:
                handle.close()
                temporary.unlink(missing_ok=True)


@contextmanager
def _file_lock(path: Path) -> Iterator[None]:
    import msvcrt

    deadline = time.monotonic() + 5
    with path.with_suffix(".lock").open("a+b") as handle:
        while True:
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as error:
                if error.errno != errno.EACCES:
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError(errors.KEY_READ_TIMEOUT) from error
                time.sleep(0.05)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def protect(data: bytes) -> bytes:
    return _dpapi(data, encrypt=True)


def unprotect(data: bytes) -> bytes:
    return _dpapi(data, encrypt=False)


class _DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, *, encrypt: bool) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    transform = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    transform.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    transform.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = _DataBlob(len(data), buffer)
    result = _DataBlob()
    ui_forbidden = 0x1
    if not transform(ctypes.byref(source), None, None, None, None, ui_forbidden, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel32.LocalFree(result.data)
