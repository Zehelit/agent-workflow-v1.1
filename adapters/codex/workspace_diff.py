"""Read-only command recognition and Git/metadata workspace comparisons."""

import os
from pathlib import Path
import re
import shlex
import stat
import subprocess

from agwf_core.io_atomic import atomic_write_json, read_json
from agwf_core.paths import RESERVED_ROOTS, check_ancestry, normalize_path, unique_paths


_SHELL_CONTROL = re.compile(r"[;|&><`$(){}\r\n\x00-\x08\x0b-\x1f]")
_GIT_LONG = {
    "status": {"--short", "--porcelain", "--porcelain=v1", "--porcelain=v2", "--branch",
               "--untracked-files", "--untracked-files=all", "--untracked-files=no"},
    "diff": {"--stat", "--name-only", "--name-status", "--check", "--cached", "--staged",
             "--no-ext-diff", "--no-textconv", "--numstat", "--summary", "--exit-code"},
    "log": {"--oneline", "--stat", "--name-only", "--name-status", "--decorate", "--graph",
            "--all", "--no-ext-diff", "--no-textconv"},
}
_NONWRITING_LONG = frozenset({
    "--files", "--hidden", "--glob", "--iglob", "--line-number", "--fixed-strings", "--no-heading",
    "--ignore-case", "--smart-case", "--context", "--no-ignore", "--count", "--color=never",
    "--max-count", "--no-messages", "--with-filename",
})
_NONWRITING_PS = frozenset({
    "-literalpath", "-path", "-raw", "-totalcount", "-tail", "-head", "-encoding", "-pattern",
    "-simplematch", "-context", "-casesensitive", "-quiet", "-recurse", "-force", "-name", "-file",
    "-directory", "-include", "-exclude", "-filter", "-allmatches",
})
_PATCH = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", re.M)
_WRITE_PS = re.compile(
    r"""^\s*(?:(?:set|add|clear)-content|remove-item)\s+(?:-literalpath|-path)\s+"""
    r"""(?P<path>'[^']+'|"[^"$]+"|[^\s'"*,?]+)(?=\s|$)""", re.I,
)


def is_read_only_shell(command: str, *, own_command: str | None = None) -> bool:
    if not isinstance(command, str) or not command.strip():
        return False
    command = command.strip()
    if own_command and command.startswith(own_command + " "):
        suffix = command.removeprefix(own_command + " ").lstrip()
        return bool(re.match(r"(?:start|status|checkpoint|complete|pause-decision|resume|debate-wave|"
                             r"debate-mid-gate|verifier-context)(?:\s|$)", suffix)
                    and not _SHELL_CONTROL.search(suffix))
    if _SHELL_CONTROL.search(command):
        return False
    try:
        tokens = shlex.split(command, posix=False)
    except ValueError:
        return False
    if not tokens:
        return False
    name = tokens[0].casefold()
    if name == "git":
        if len(tokens) < 2 or tokens[1] not in _GIT_LONG:
            return False
        verb = tokens[1]
        for option in tokens[2:]:
            if option in {"--", "-z"} or option in _GIT_LONG[verb]:
                continue
            if verb == "log" and re.fullmatch(r"(?:-n|--max-count=|-)[0-9]{1,6}", option):
                continue
            if option.startswith("-") and not re.fullmatch(r"-(?:s|b|uall|uno|n)", option):
                return False
        return True
    if name == "rg":
        return all(not token.startswith("-") or token == "--" or token in _NONWRITING_LONG
                   or re.fullmatch(r"-[nilNFSCABcmgGuv][0-9]*", token) for token in tokens[1:])
    if name == "get-filehash":
        return (len(tokens) in {3, 5} and tokens[1].casefold() == "-literalpath"
                and not tokens[2].startswith("-")
                and (len(tokens) == 3 or [word.casefold() for word in tokens[3:]] == ["-algorithm", "sha256"]))
    if name in {"get-content", "select-string", "get-childitem", "ls", "dir"}:
        return all(not token.startswith("-") or token.casefold() in _NONWRITING_PS or token in {"-a", "-l", "-la"}
                   for token in tokens[1:])
    return False


def _path(root, value, *, cwd=None):
    if not isinstance(value, str) or not value:
        raise ValueError("a tool write path must be text")
    path = Path(value)
    if not path.is_absolute():
        path = (cwd or root) / path
    path = path.relative_to(root)
    return normalize_path(path.as_posix())


def patch_paths(root, patch, *, cwd=None):
    if not isinstance(patch, str) or not patch.lstrip().startswith("*** Begin Patch"):
        return ()
    return unique_paths(_path(root, match.strip(), cwd=cwd) for match in _PATCH.findall(patch))


def shell_write_paths(root, command, *, cwd=None):
    if not isinstance(command, str) or _SHELL_CONTROL.search(command):
        return ()
    match = _WRITE_PS.match(command)
    if not match:
        return ()
    path = match["path"].strip("'\"")
    if any(char in path for char in "*?[]") or ":" in path[2:]:
        return ()
    remainder = command[match.end():].strip()
    operation = command.lstrip().split(maxsplit=1)[0].casefold()
    if operation in {"set-content", "add-content"}:
        if not re.fullmatch(r"""-Value\s+(?:'[^']*'|"[^"$]*"|[^\s,'"\-]+)""", remainder, re.I):
            return ()
    elif remainder.upper() not in {"", "-FORCE"}:
        return ()
    return (_path(root, path, cwd=cwd),)


def _excluded(relative):
    return relative.split("/", 1)[0].casefold() in RESERVED_ROOTS | {".git"}


class WorkspaceDiff:
    def __init__(self, project: Path, *, baseline: Path | None = None, timeout=3):
        self.project = check_ancestry(project)
        self.baseline = check_ancestry(baseline) if baseline else None
        self.timeout = timeout
        self._git = None
        self._git_root = None

    def _git_command(self, *args):
        return subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                               "-C", str(self.project), *args],
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, capture_output=True,
                              check=False, timeout=self.timeout)

    def _is_git(self):
        if self._git is None:
            # A standalone directory has no Git inventory. Avoid starting Git merely to discover that.
            if not any(os.environ.get(name) for name in ("GIT_DIR", "GIT_WORK_TREE")) and not any(
                (folder / ".git").exists() for folder in (self.project, *self.project.parents)
            ):
                self._git = False
                return False
            try:
                probe = self._git_command("rev-parse", "--show-toplevel")
            except FileNotFoundError:
                self._git = False
            else:
                self._git = probe.returncode == 0
                if self._git:
                    self._git_root = check_ancestry(Path(probe.stdout.decode("utf-8").strip()))
        return self._git

    def _state(self, relative, status=None):
        try:
            disk = (self.project / relative).lstat()
            stamp = [disk.st_size, disk.st_mtime_ns, disk.st_mode]
        except FileNotFoundError:
            stamp = None
        return [status, stamp]

    def _relative(self, name):
        project_path = self._git_root / name
        if project_path.is_relative_to(self.project):
            return project_path.relative_to(self.project).as_posix()
        return None

    def _git_state(self):
        response = self._git_command("status", "--porcelain=v1", "-z", "--untracked-files=all",
                                     "--no-renames", "--", ".")
        if response.returncode:
            raise OSError("workspace Git status failed")
        result = {}
        for row in response.stdout.split(b"\0"):
            if not row:
                continue
            status, name = row[:2].decode("ascii"), row[3:].decode("utf-8")
            relative = self._relative(name)
            if relative is not None and not _excluded(relative):
                result[relative] = self._state(relative, status)
        ignored = self._git_command("ls-files", "--full-name", "--others", "--ignored", "--exclude-standard",
                                    "-z", "--", ".")
        if ignored.returncode:
            raise OSError("workspace Git ignored-file inventory failed")
        for name in ignored.stdout.decode("utf-8").split("\0"):
            if name and (relative := self._relative(name)) is not None and not _excluded(relative):
                result[relative] = self._state(relative, "!!")
        return result

    def _tree_state(self):
        result = {}
        for directory, dirs, files in os.walk(self.project, followlinks=False):
            for name in dirs[:]:
                path = Path(directory, name)
                relative = path.relative_to(self.project).as_posix()
                attrs = path.lstat()
                if _excluded(relative):
                    dirs.remove(name)
                elif (stat.S_ISLNK(attrs.st_mode)
                      or getattr(attrs, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                    dirs.remove(name)
                    result[relative] = self._state(relative)
            for name in files:
                relative = Path(directory, name).relative_to(self.project).as_posix()
                if not _excluded(relative):
                    result[relative] = self._state(relative)
        return result

    def snapshot(self):
        return self._git_state() if self._is_git() else self._tree_state()

    def capture_baseline(self):
        if self.baseline is None or self.baseline.exists():
            return
        self.baseline.parent.mkdir(parents=True, exist_ok=True)
        try:
            atomic_write_json(self.baseline, self.snapshot(), replace=False)
        except FileExistsError:
            pass

    def changed_paths(self):
        current = self.snapshot()
        before = read_json(self.baseline) if self.baseline and self.baseline.is_file() else {}
        if not isinstance(before, dict):
            raise ValueError("workspace baseline is malformed")
        return unique_paths(name for name in before.keys() | current.keys()
                            if before.get(name) != current.get(name))
