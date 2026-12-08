"""Strict JSON and durable, same-directory publication."""

from contextlib import contextmanager
from dataclasses import dataclass
import ctypes
import errno
import json
import math
import os
from pathlib import Path
import tempfile
import time


@dataclass(frozen=True)
class FaultControl:
    """Raise at a named publication boundary; production callers omit it."""

    fail_at: str

    def check(self, step: str) -> None:
        if step == self.fail_at:
            raise OSError(f"injected failure at {step}")


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError(f"non-finite JSON number: {value}")


def _float(value):
    number = float(value)
    return number if math.isfinite(number) else _nonfinite(value)


def strict_loads(data: str | bytes):
    if isinstance(data, bytes):
        data = data.decode("utf-8")
    return json.loads(data, object_pairs_hook=_pairs, parse_constant=_nonfinite, parse_float=_float)


def canonical_json(value) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                       allow_nan=False) + "\n").encode("utf-8")


@contextmanager
def shared_binary(path: Path):
    if os.name != "nt":
        with path.open("rb") as stream:
            yield stream
        return

    import msvcrt
    from ctypes import wintypes

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    api.CreateFileW.restype = wintypes.HANDLE
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    api.CloseHandle.restype = wintypes.BOOL
    handle = api.CreateFileW(str(path), 0x80000000, 0x7, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        api.CloseHandle(handle)
        raise
    with os.fdopen(fd, "rb") as stream:
        yield stream


def _retry(operation, timeout=0.5):
    deadline = time.monotonic() + timeout
    while True:
        try:
            return operation()
        except OSError as exc:
            if getattr(exc, "winerror", None) not in {2, 5, 32, 33} or time.monotonic() >= deadline:
                raise
            time.sleep(0.01)


def read_bytes(path: Path) -> bytes:
    def read():
        with shared_binary(path) as stream:
            return stream.read()
    return _retry(read)


def read_json(path: Path):
    return strict_loads(read_bytes(path))


def _replace_windows(source: Path, target: Path):
    from ctypes import wintypes

    if not target.exists():
        os.replace(source, target)
        return
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    replace = api.ReplaceFileW
    replace.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                        ctypes.c_void_p, ctypes.c_void_p]
    replace.restype = wintypes.BOOL
    if not replace(str(target), str(source), None, 0, None, None):
        raise ctypes.WinError(ctypes.get_last_error())


def sync_directory(path: Path) -> None:
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            try:
                os.fsync(fd)
            except OSError as exc:
                if exc.errno not in {errno.EINVAL, errno.ENOTSUP}:
                    raise
        finally:
            os.close(fd)


def atomic_write_bytes(path: Path, data: bytes, *, fault: FaultControl | None = None,
                       replace: bool = True) -> None:
    path = Path(path)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if fault:
            fault.check("atomic.before_publish")
        if replace:
            if os.name == "nt":
                _retry(lambda: _replace_windows(temp, path))
            else:
                os.replace(temp, path)
        elif os.name == "nt":
            os.rename(temp, path)
        else:
            os.link(temp, path)
            temp.unlink()
        sync_directory(path.parent)
    finally:
        temp.unlink(missing_ok=True)


def atomic_write_json(path: Path, value, *, fault: FaultControl | None = None,
                      replace: bool = True) -> None:
    atomic_write_bytes(path, canonical_json(value), fault=fault, replace=replace)
