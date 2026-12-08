"""Advisory locks held by the OS for an open descriptor."""

import errno
import os
from pathlib import Path
import time

from .paths import check_ancestry, checked_stat


class LockTimeout(TimeoutError):
    pass


def _lock(fd):
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fd):
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


class FileLock:
    def __init__(self, path: Path, timeout: float = 5):
        self.path = Path(path)
        self.timeout = timeout
        self.fd = None

    def __enter__(self):
        if self.fd is not None:
            raise RuntimeError("a FileLock instance cannot be entered twice")
        path = check_ancestry(self.path)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
                     | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            held = os.fstat(fd)
            existing = checked_stat(path)
            if existing is None or not os.path.samestat(held, existing):
                raise OSError(f"lock path was replaced: {path}")
            deadline = time.monotonic() + self.timeout
            while True:
                try:
                    _lock(fd)
                    self.fd = fd
                    return self
                except OSError as exc:
                    if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                        raise
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise LockTimeout(f"lock held: {path}") from exc
                    time.sleep(min(0.02, remaining))
        except BaseException:
            os.close(fd)
            raise

    def __exit__(self, *_):
        fd, self.fd = self.fd, None
        try:
            _unlock(fd)
        finally:
            os.close(fd)
