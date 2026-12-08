"""Shell-free executable discovery with an epoch-bound file identity."""

import ctypes
from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import re

from agwf_core.paths import check_ancestry, sha256_file


def codex_home(env=None) -> Path:
    env = os.environ if env is None else env
    selected = Path(env["CODEX_HOME"]) if env.get("CODEX_HOME") else Path.home() / ".codex"
    if not selected.is_absolute():
        raise ValueError("CODEX_HOME must be absolute")
    return check_ancestry(selected)


@lru_cache(maxsize=1)
def _process_queries():
    from ctypes import wintypes as wt

    class BasicInfo(ctypes.Structure):
        _fields_ = [("exit_status", wt.LONG), ("peb", ctypes.c_void_p), ("affinity", ctypes.c_size_t),
                    ("priority", wt.LONG), ("pid", ctypes.c_size_t), ("parent", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    native = ctypes.WinDLL("ntdll")
    kernel.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel.OpenProcess.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    kernel.CloseHandle.restype = wt.BOOL
    kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wt.BOOL
    kernel.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(wt.FILETIME)] * 4
    kernel.GetProcessTimes.restype = wt.BOOL
    query = native.NtQueryInformationProcess
    query.argtypes = [wt.HANDLE, wt.ULONG, ctypes.c_void_p, wt.ULONG, ctypes.POINTER(wt.ULONG)]
    query.restype = wt.LONG
    return kernel, query, BasicInfo


def _windows_ancestors(pid):
    from ctypes import wintypes as wt

    if not pid:
        return
    kernel, query, basic = _process_queries()
    latest_start = None
    for _ in range(32):
        if not pid:
            return
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            break
        try:
            info = basic()
            if query(handle, 0, ctypes.byref(info), ctypes.sizeof(info), None) or info.pid != pid:
                break
            times = [wt.FILETIME() for _ in range(4)]
            if not kernel.GetProcessTimes(handle, *(ctypes.byref(time) for time in times)):
                break
            start = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
            if latest_start is not None and start > latest_start:
                return  # The earlier process's recorded parent PID was reused.
            buffer = ctypes.create_unicode_buffer(32768)
            length = wt.DWORD(len(buffer))
            if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)):
                path = Path(buffer.value)
                if path.name.casefold() == "codex.exe":
                    yield path
            latest_start = start
            if info.parent == pid:
                return
            pid = info.parent
        finally:
            kernel.CloseHandle(handle)
    if pid:
        yield from _windows_snapshot(pid)


def _windows_snapshot(pid):
    from ctypes import wintypes as wt

    class ProcessEntry(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("usage", wt.DWORD), ("pid", wt.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wt.DWORD), ("threads", wt.DWORD),
                    ("parent", wt.DWORD), ("priority", wt.LONG), ("flags", wt.DWORD),
                    ("exe", wt.WCHAR * 260)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wt.HANDLE
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(ProcessEntry)]
    kernel.Process32FirstW.restype = kernel.Process32NextW.restype = wt.BOOL
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    kernel.CloseHandle.restype = wt.BOOL
    kernel.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel.OpenProcess.restype = wt.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wt.BOOL
    handle = kernel.CreateToolhelp32Snapshot(2, 0)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    entries = {}
    try:
        entry = ProcessEntry()
        entry.size = ctypes.sizeof(entry)
        more = kernel.Process32FirstW(handle, ctypes.byref(entry))
        while more:
            entries[entry.pid] = (entry.parent, entry.exe)
            more = kernel.Process32NextW(handle, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(handle)
    for _ in range(32):
        if not pid or pid not in entries:
            break
        parent, name = entries[pid]
        if name.casefold() == "codex.exe":
            process = kernel.OpenProcess(0x1000, False, pid)
            if process:
                try:
                    name_buffer = ctypes.create_unicode_buffer(32768)
                    length = wt.DWORD(len(name_buffer))
                    if kernel.QueryFullProcessImageNameW(process, 0, name_buffer, ctypes.byref(length)):
                        yield Path(name_buffer.value)
                finally:
                    kernel.CloseHandle(process)
        if parent == pid:
            break
        pid = parent


def _linux_ancestors(pid):
    for _ in range(32):
        if not pid:
            break
        try:
            proc = Path("/proc", str(pid))
            executable = (proc / "exe").readlink()
            tail = (proc / "stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()
            if executable.name == "codex":
                yield executable
            pid = int(tail[1])
        except (OSError, ValueError, IndexError):
            break


def discover_executable(env=None, *, pid=None, appx_cache: Path | None = None) -> Path:
    env = os.environ if env is None else env
    pid = os.getpid() if pid is None else pid
    ancestors = _windows_ancestors if os.name == "nt" else _linux_ancestors
    try:
        for candidate in ancestors(pid):
            return _executable(candidate)
    except OSError:
        pass
    for key in ("CODEX_EXECUTABLE", "CODEX_APP_RUNTIME_CLI_PATH"):
        if env.get(key):
            return _executable(Path(env[key]))
    if appx_cache is not None:
        candidate = _executable(Path(check_ancestry(appx_cache).read_text(encoding="utf-8").strip()))
        if os.name == "nt" and not any(re.fullmatch(r"OpenAI\.Codex_[^/\\]+", part, re.I)
                                       for part in candidate.parts):
            raise ValueError("cached executable does not belong to an installed Codex package")
        return candidate
    raise FileNotFoundError("could not locate a Codex process or a configured executable")


def _executable(path: Path) -> Path:
    if not path.is_absolute():
        raise ValueError("Codex executable path must be absolute")
    path = check_ancestry(path)
    if path.name.casefold() != ("codex.exe" if os.name == "nt" else "codex") or not path.is_file():
        raise ValueError("Codex executable is missing or has an unexpected name")
    return path


def _stamp(path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


@dataclass(frozen=True)
class ExecutablePin:
    path: Path
    epoch: str
    sha256: str
    stamp: tuple[int, int, int, int]

    @classmethod
    def create(cls, path: Path, epoch: str):
        if not isinstance(epoch, str) or not epoch:
            raise ValueError("an executable pin requires an epoch")
        path = _executable(path)
        stamp = _stamp(path)
        digest = sha256_file(path)
        if _stamp(path) != stamp:
            raise ValueError("Codex executable changed while pinning")
        return cls(path, epoch, digest, stamp)

    def verify(self, epoch: str, *, hash_content: bool = True) -> Path:
        path = _executable(self.path)
        if (epoch != self.epoch or _stamp(path) != self.stamp
                or hash_content and sha256_file(path) != self.sha256
                or _stamp(path) != self.stamp):
            raise ValueError("Codex executable differs from its epoch pin")
        return path
