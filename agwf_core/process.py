"""Process identities and supervised child lifetimes."""

import ctypes
from dataclasses import dataclass
import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Callable


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    start: str

    def is_live(self) -> bool:
        return process_identity(self.pid) == self


def process_identity(pid: int) -> ProcessIdentity | None:
    if type(pid) is not int or not 0 < pid < 2**32:
        raise ValueError("invalid PID")
    if os.name == "nt":
        return _windows_identity(pid)
    try:
        details = Path("/proc", str(pid), "stat").read_text(encoding="utf-8")
        fields = details.rsplit(")", 1)[1].split()
        if fields[0] in {"Z", "X"}:
            return None
        boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        return ProcessIdentity(pid, f"linux:{boot}:{fields[19]}")
    except (OSError, IndexError, UnicodeError):
        return None


def _kernel():
    from ctypes import wintypes
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    api.CloseHandle.restype = wintypes.BOOL
    return api


def _windows_identity(pid):
    from ctypes import wintypes

    api = _kernel()
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenProcess.restype = wintypes.HANDLE
    api.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    api.GetProcessTimes.restype = wintypes.BOOL
    api.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    api.GetExitCodeProcess.restype = wintypes.BOOL
    process = api.OpenProcess(0x1000, False, pid)
    if not process:
        return None
    try:
        code = wintypes.DWORD()
        times = [wintypes.FILETIME() for _ in range(4)]
        if not api.GetExitCodeProcess(process, ctypes.byref(code)) or code.value != 259:
            return None
        if not api.GetProcessTimes(process, *(ctypes.byref(value) for value in times)):
            return None
        if times[1].dwHighDateTime or times[1].dwLowDateTime:
            return None
        start = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        return ProcessIdentity(pid, f"windows-filetime:{start}")
    finally:
        api.CloseHandle(process)


class _Job:
    def __init__(self, proc):
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [("per_process", ctypes.c_int64), ("per_job", ctypes.c_int64),
                        ("flags", wintypes.DWORD), ("minimum", ctypes.c_size_t),
                        ("maximum", ctypes.c_size_t), ("active", wintypes.DWORD),
                        ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                        ("scheduling", wintypes.DWORD)]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [("basic", BasicLimits), ("io", ctypes.c_uint64 * 6),
                        ("memory", ctypes.c_size_t * 4)]

        self.api = _kernel()
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.api.CreateJobObjectW.restype = wintypes.HANDLE
        self.api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.api.AssignProcessToJobObject.restype = wintypes.BOOL
        self.api.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        self.api.SetInformationJobObject.restype = wintypes.BOOL
        self.limits = ExtendedLimits()
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self.set_flags(0x2000)
            if not self.api.AssignProcessToJobObject(self.handle, int(proc._handle)):
                raise ctypes.WinError(ctypes.get_last_error())
            _resume_initial_thread(self.api, proc.pid)
        except BaseException:
            self.close()
            raise

    def set_flags(self, flags):
        self.limits.basic.flags = flags
        if not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(self.limits),
                                                ctypes.sizeof(self.limits)):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def _resume_initial_thread(api, pid):
    from ctypes import wintypes

    class ThreadEntry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("thread", wintypes.DWORD),
                    ("owner", wintypes.DWORD), ("base_priority", wintypes.LONG),
                    ("delta_priority", wintypes.LONG), ("flags", wintypes.DWORD)]

    api.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    api.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    api.Thread32First.argtypes = api.Thread32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(ThreadEntry)]
    api.Thread32First.restype = api.Thread32Next.restype = wintypes.BOOL
    api.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenThread.restype = wintypes.HANDLE
    api.ResumeThread.argtypes = [wintypes.HANDLE]
    api.ResumeThread.restype = wintypes.DWORD
    snapshot = api.CreateToolhelp32Snapshot(4, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = ThreadEntry()
        entry.size = ctypes.sizeof(entry)
        present = api.Thread32First(snapshot, ctypes.byref(entry))
        while present:
            if entry.owner == pid:
                thread = api.OpenThread(2, False, entry.thread)
                if not thread:
                    raise ctypes.WinError(ctypes.get_last_error())
                try:
                    if api.ResumeThread(thread) != 1:
                        raise OSError("could not resume the initial suspended thread")
                    return
                finally:
                    api.CloseHandle(thread)
            present = api.Thread32Next(snapshot, ctypes.byref(entry))
    finally:
        api.CloseHandle(snapshot)
    raise OSError("initial suspended thread was not found")


class OwnedProcess:
    """Kill untransferred workers on close. Detach requires verified readiness."""

    def __init__(self, argv, **kwargs):
        self.job = None
        self.detached = False
        self.verified = False
        self.closed = False
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | 0x4
        else:
            kwargs["start_new_session"] = True
        self.proc = subprocess.Popen(argv, **kwargs)
        try:
            self.identity = process_identity(self.proc.pid)
            if self.identity is None:
                raise OSError("child identity could not be confirmed")
            if os.name == "nt":
                self.job = _Job(self.proc)
        except BaseException:
            self.close()
            raise

    def verify(self, ready: Callable[[], bool], *, timeout: float = 5) -> ProcessIdentity:
        deadline = time.monotonic() + timeout
        while self.identity.is_live():
            if ready() and self.identity.is_live():
                self.verified = True
                return self.identity
            if time.monotonic() >= deadline:
                break
            time.sleep(0.025)
        raise TimeoutError("owned process did not report readiness")

    def detach(self) -> None:
        if not self.verified or self.closed or not self.identity.is_live():
            raise RuntimeError("only a verified live process can be detached")
        if self.job:
            self.job.set_flags(0)
            self.job.close()
        self.detached = True

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self.detached:
            return
        if self.job:
            self.job.close()
        elif os.name != "nt" and self.proc.returncode is None:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=5)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
