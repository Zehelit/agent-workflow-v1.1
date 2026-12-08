"""Portable, project-relative path rules shared by tasks and artifacts."""

import hashlib
from pathlib import Path
import re
import stat

from .io_atomic import shared_binary


RESERVED_ROOTS = frozenset({
    ".agent-workflow", ".agent-workflow-v1-0", ".agent-workflow-v1-1", ".agent-workflow-v2-0",
})
_DEVICE = re.compile(r"con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[1-9¹²³]", re.I)
_INVALID = re.compile(r'[<>:"|?*\x00-\x1f]')
_IDENTIFIER = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\Z")


class UnsafePath(ValueError):
    pass


def normalize_path(value: str) -> str:
    if not isinstance(value, str):
        raise UnsafePath("file path must be a string")
    normalized = value.replace("\\", "/")
    parts = normalized.split("/")
    if parts[0].casefold() in RESERVED_ROOTS:
        raise UnsafePath(f"reserved project root: {value}")
    for part in parts:
        if (not part or part in {".", ".."} or part.endswith((".", " ")) or _INVALID.search(part)
                or _DEVICE.fullmatch(part.split(".", 1)[0].rstrip(" "))):
            raise UnsafePath(f"unsafe project path: {value}")
    return normalized


def identifier(value: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise UnsafePath(f"invalid identifier: {value!r}")
    return normalize_path(value)


def unique_paths(names) -> tuple[str, ...]:
    observed = {}
    paths = set()
    for name in names:
        path = normalize_path(name)
        paths.add(path)
        parts = path.split("/")
        for depth in range(1, len(parts) + 1):
            candidate = "/".join(parts[:depth])
            previous = observed.setdefault(candidate.casefold(), candidate)
            if previous != candidate:
                raise UnsafePath(f"case-fold collision: {previous} and {candidate}")
    return tuple(sorted(paths))


def checked_stat(path: Path):
    try:
        state = path.lstat()
    except FileNotFoundError:
        return None
    if (stat.S_ISLNK(state.st_mode)
            or getattr(state, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise UnsafePath(f"linked path: {path}")
    if not stat.S_ISDIR(state.st_mode) and (not stat.S_ISREG(state.st_mode) or state.st_nlink != 1):
        raise UnsafePath(f"non-regular or multiply linked file: {path}")
    return state


def check_ancestry(path: Path) -> Path:
    absolute = Path(path).absolute()
    if ".." in absolute.parts:
        raise UnsafePath(f"unsafe path: {path}")
    for part in (*reversed(absolute.parents), absolute):
        state = checked_stat(part)
        if part != absolute and state and not stat.S_ISDIR(state.st_mode):
            raise UnsafePath(f"non-directory parent: {part}")
    return absolute


def safe_path(root: Path, name: str, *, check_case: bool = True) -> Path:
    path = check_ancestry(root)
    parts = normalize_path(name).split("/")
    for index, part in enumerate(parts):
        if check_case and path.is_dir():
            aliases = [entry.name for entry in path.iterdir() if entry.name.casefold() == part.casefold()]
            if aliases and aliases != [part]:
                raise UnsafePath(f"case-fold collision for {part} in {path}")
        path /= part
        state = checked_stat(path)
        if state and index < len(parts) - 1 and not stat.S_ISDIR(state.st_mode):
            raise UnsafePath(f"non-directory parent: {path}")
    return path


def sha256_file(path: Path) -> str:
    preliminary = checked_stat(path)
    if preliminary is None:
        raise FileNotFoundError(path)
    if not stat.S_ISREG(preliminary.st_mode):
        raise UnsafePath(f"file required: {path}")
    with shared_binary(path) as stream:
        before = _file_version(stream)
        if before != _stat_version(preliminary):
            raise UnsafePath(f"file was replaced before reading: {path}")
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        after = _file_version(stream)
    latest = checked_stat(path)
    if latest is None or before != after or after != _stat_version(latest):
        raise UnsafePath(f"file changed while reading: {path}")
    return digest


def _stat_version(state):
    return state.st_dev, state.st_ino, state.st_size, state.st_mtime_ns, state.st_nlink


def _file_version(stream):
    import os
    return _stat_version(os.fstat(stream.fileno()))


def project_hashes(root: Path, names) -> dict[str, str | None]:
    hashes = {}
    for name in unique_paths(names):
        target = safe_path(root, name)
        try:
            hashes[name] = sha256_file(target)
        except FileNotFoundError:
            hashes[name] = None
    return hashes
