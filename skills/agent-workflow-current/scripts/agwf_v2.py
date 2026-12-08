"""Stable AGWF v2 launcher and release selector."""

from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import time


V1 = "agent-workflow-v1-1"
V2 = "agent-workflow-v2-0"
NS = "." + V2
_STAMP = re.compile(r"[a-f0-9]{64}\Z")
_THREAD = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z", re.I)
_ROOTS = {"agwf_core", "adapters", "agwf_mcp"}
_STABLE = Path(__file__).absolute().parent
_MAX_INPUT = 2 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def leaf(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    require(not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            f"linked AGWF path: {path}")
    require(stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            f"non-regular or hard-linked AGWF file: {path}")
    return info


def local(path):
    path = Path(path).absolute()
    require(".." not in path.parts, "parent traversal in AGWF path")
    for part in (*reversed(path.parents), path):
        leaf(part)
    return path


def _walk(root, parts):
    """Validate the path and return the leaf metadata from the same walk."""
    for relative in parts:
        require(isinstance(relative, str) and relative not in {"", ".", ".."}
                and not any(char in relative for char in ("/", "\\", ":")),
                "invalid AGWF path component")
    info = None
    for index, relative in enumerate(parts):
        root /= relative
        info = leaf(root)
        if info is None:
            return root.joinpath(*parts[index + 1:]), None
    return root, info


def below(root, *parts):
    return _walk(root, parts)[0]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def object_bytes(data):
    def pairs(entries):
        result = dict(entries)
        require(len(result) == len(entries), "duplicate AGWF record key")
        return result

    def invalid(_value):
        raise ValueError("non-finite AGWF record value")

    record = json.loads(data, object_pairs_hook=pairs, parse_constant=invalid)
    require(isinstance(record, dict), "an AGWF JSON object is required")
    return record


def read(path):
    with path.open("rb") as stream:
        data = stream.read(16 * 1024)
        if len(data) < 16 * 1024:
            return data
        data += stream.read(_MAX_INPUT - len(data) + 1)
        require(len(data) <= _MAX_INPUT, "oversized AGWF record")
        return data


def read_object(path):
    return object_bytes(read(path))


def codex_home(value=None):
    path = Path(value or os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    require(path.is_absolute() and path.is_dir(), "an existing absolute CODEX_HOME is required")
    return local(path)


def thread_id(value):
    require(isinstance(value, str) and _THREAD.fullmatch(value), "a native chat UUID is required")
    return value.lower()


def active_line(store):
    pointer, info = _walk(store, ("active-line.json",))
    if info is None:
        return V1
    name = read_object(pointer).get("default_line")
    require(name in {V1, V2}, "unknown AGWF release line")
    return name


class Release:
    """Verify the independent expected hash before resolving any executable code."""

    def __init__(self, root, expected):
        require(isinstance(expected, str) and _STAMP.fullmatch(expected), "external manifest SHA-256 required")
        self.root = root
        self.path = below(root, "manifest.json")
        self.sha256 = expected
        encoded = read(self.path)
        require(digest(encoded) == expected, "manifest differs from the approved SHA-256")
        manifest = object_bytes(encoded)
        require(manifest.get("identity") == V2 and manifest.get("version") == "2.0"
                and manifest.get("schema_version") == 1 and isinstance(manifest.get("files"), dict),
                "invalid AGWF v2 manifest identity")
        self.files = manifest["files"]
        require("scripts/agwf_cli.py" in self.files and "SKILL.md" in self.files,
                "AGWF v2 manifest omits a runtime entry")

    def member(self, name):
        return below(self.root, *name.split("/"))

    def code(self, name):
        path = self.member(name)
        contents = read(path)
        require(digest(contents) == self.files.get(name), f"release code differs from the manifest: {name}")
        return path, contents

    @classmethod
    def current(cls, store):
        base = below(store, V2)
        pointer = read_object(below(base, "current.json"))
        release = pointer.get("release_id")
        expected = pointer.get("manifest_sha256")
        require(isinstance(release, str) and _STAMP.fullmatch(release) and release == expected,
                "invalid approved AGWF v2 release pointer")
        root = below(base, "versions", release)
        # The publisher copies the accepted external receipt's identity and pin
        # into the pointer. Separate receipts remain readable for older layouts.
        receipt = pointer.get("approved_receipt")
        if receipt is None:
            receipt = read_object(below(root, "build-receipt.json"))
        require(isinstance(receipt, dict), "invalid AGWF v2 build receipt")
        require(receipt.get("identity") == V2 and receipt.get("version") == "2.0"
                and receipt.get("manifest_sha256") == expected, "invalid AGWF v2 build receipt")
        return cls(root, expected)

    @classmethod
    def bound(cls, store, project, thread, binding):
        pin = binding.get("manifest_sha256")
        require(isinstance(pin, str) and _STAMP.fullmatch(pin), "invalid original v2 release pin")
        root = below(store, V2, "versions", pin)
        require(binding.get("identity") == V2 and binding.get("version") == "2.0"
                and binding.get("run_id") == thread and Path(binding["project"]) == project
                and Path(binding["manifest_path"]) == root / "manifest.json", "v2 run binding changed")
        return cls(root, pin)


def _legacy_binding(project, thread):
    folder, info = _walk(project, ("." + V1, "runs"))
    if info is None or not stat.S_ISDIR(info.st_mode):
        return None
    selected = None
    for candidate in folder.iterdir():
        base = below(folder, candidate.name)
        if not base.is_dir():
            continue
        path = below(base, "state.json")
        if not path.is_file():
            continue
        state = read_object(path)
        if state.get("thread_id") != thread or state.get("status") not in {"active", "stopping", "halted", "stopped"}:
            continue
        binding = read_object(below(base, "run-binding.json"))
        require(binding.get("identity") == V1 and binding.get("version") == "1.1"
                and binding.get("run_id") == base.name and Path(binding["project"]) == project,
                "legacy run binding changed")
        require(selected is None, "multiple legacy runs own this chat")
        selected = base.name
    return selected


def select(home, project, thread):
    store = below(home, "workflow-releases")
    legacy = _legacy_binding(project, thread)
    if legacy is not None:
        return V1, "bound", None
    binding, binding_info = _walk(project, (NS, "runs", thread, "run-binding.json"))
    if binding_info is None:
        name = digest(thread.encode("utf-8")) + ".json"
        choice, choice_info = _walk(store, (V1, "chat-selections", name))
        if choice_info is not None:
            record = read_object(choice)
            require(record.get("thread_id") == thread and type(record.get("enabled")) is bool,
                    "invalid legacy chat selection")
            if record["enabled"]:
                return V1, "chat-selection", None
    line = active_line(store)
    if line == V1:
        return V1, "default", None
    if binding_info is not None:
        return V2, "bound", Release.bound(store, project, thread, read_object(binding))
    return V2, "default", Release.current(store)


class PinnedImports:
    """Load package Python sources from their verified bytes."""

    def __init__(self, release):
        self.release = release

    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] not in _ROOTS:
            return None
        prefix = fullname.replace(".", "/")
        package = prefix + "/__init__.py"
        is_package = package in self.release.files
        member = package if is_package else prefix + ".py"
        if member not in self.release.files:
            raise ImportError(f"module missing from the pinned release: {fullname}")
        return importlib.util.spec_from_loader(fullname, self, is_package=is_package)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        prefix = module.__name__.replace(".", "/")
        package = prefix + "/__init__.py"
        name = package if package in self.release.files else prefix + ".py"
        path, data = self.release.code(name)
        module.__file__ = str(path)
        exec(compile(data, path, "exec"), module.__dict__)


@contextmanager
def release_imports(release):
    require(not any(name.split(".")[0] in _ROOTS for name in sys.modules),
            "an AGWF package is already loaded in this launcher")
    finder = PinnedImports(release)
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        sys.meta_path.remove(finder)
        for name in tuple(sys.modules):
            if name.split(".")[0] in _ROOTS:
                del sys.modules[name]


def runtime(release, entry, *args, **kwargs):
    with release_imports(release):
        path, contents = release.code("scripts/agwf_cli.py")
        module = {"__file__": str(path), "__name__": "_agwf_release_entry"}
        exec(compile(contents, path, "exec"), module)
        return module[entry](*args, manifest_path=release.path, manifest_sha256=release.sha256, **kwargs)


def command_hint(home, project, thread):
    args = [sys.executable, "-I", "-X", "utf8", "-B", str(_STABLE / "agwf_v2.py"),
            "--home", str(home), "--project", str(project), "--thread-id", thread]
    if os.name == "nt":
        return "& " + " ".join("'" + word.replace("'", "''") + "'" for word in args)
    import shlex

    return shlex.join(args)


def legacy_hook(home, project, payload, *, protected):
    import subprocess

    if payload.get("hook_event_name") not in {"SessionStart", "UserPromptSubmit", "PreToolUse"}:
        return {}
    executable = local(_STABLE / "goal-block-guard" / "hook.py")
    if not executable.is_file():
        name = payload.get("tool_name", "")
        blocked_goal = str(name).endswith("update_goal") and (payload.get("tool_input") or {}).get("status") == "blocked"
        if protected and payload.get("hook_event_name") == "PreToolUse" and (
            blocked_goal or str(name).endswith("spawn_agent") or name == "Agent"
        ):
            return _deny("Bu v1.1 sohbeti için kurulu Goal koruması gerekli.")
        return {}
    store = below(home, "workflow-releases", V1)
    result = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", str(executable), str(store)],
                            input=json.dumps(payload), text=True, encoding="utf-8", cwd=project,
                            env={**os.environ, "CODEX_HOME": str(home)}, capture_output=True,
                            timeout=4, check=False)
    require(result.returncode == 0, "legacy Goal hook failed")
    return object_bytes(result.stdout)


def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


@contextmanager
def kernel_lock(path, timeout=5):
    leaf(path)
    with path.open("a+b") as stream:
        deadline = time.monotonic() + timeout
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"could not acquire {path.name}") from None
                time.sleep(0.025)
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def replace_file(path, data):
    import tempfile

    leaf(path)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".agwf-")
    scratch = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        deadline = time.monotonic() + 0.5
        while True:
            try:
                os.replace(scratch, path)
                return
            except PermissionError:
                if os.name != "nt" or time.monotonic() >= deadline:
                    raise
                time.sleep(0.025)
    finally:
        scratch.unlink(missing_ok=True)


def write_object(path, record):
    replace_file(path, (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode())


def wait_for_exit(owner, timeout=20):
    # An in-flight quota read can hold the process for its 15-second deadline.
    pid, expected = owner.get("pid"), owner.get("start")
    require(type(pid) is int and 0 < pid < 2**32 and isinstance(expected, str), "invalid watcher process identity")
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as wt

        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        api.OpenProcess.restype = wt.HANDLE
        api.CloseHandle.argtypes = [wt.HANDLE]
        api.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(wt.FILETIME)] * 4
        api.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
        api.WaitForSingleObject.restype = wt.DWORD
        require(re.fullmatch(r"windows-filetime:\d+", expected), "invalid Windows watcher process identity")
        handle = api.OpenProcess(0x101000, False, pid)
        if not handle:
            require(ctypes.get_last_error() == 87, "could not verify the watcher process")
            return
        try:
            times = [wt.FILETIME() for _ in range(4)]
            require(api.GetProcessTimes(handle, *(ctypes.byref(value) for value in times)),
                    "could not verify the watcher start time")
            started = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
            if expected == f"windows-filetime:{started}":
                require(api.WaitForSingleObject(handle, int(timeout * 1000)) == 0,
                        "the original watcher has not exited")
        finally:
            api.CloseHandle(handle)
    else:
        require(re.fullmatch(r"linux:[a-f\d-]+:\d+", expected), "invalid Linux watcher process identity")
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        deadline = time.monotonic() + timeout
        while True:
            try:
                fields = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
            except FileNotFoundError:
                return
            if fields[0] in {"Z", "X"} or expected != f"linux:{boot}:{fields[19]}":
                return
            require(time.monotonic() < deadline, "the original watcher has not exited")
            time.sleep(0.05)


def _stop_watchers(base):
    journal = below(base, "watcher-owners")
    stopped = []
    for file in sorted(journal.glob("*.json")) if journal.is_dir() else ():
        record = read_object(below(journal, file.name))
        run = thread_id(record.get("run_id"))
        epoch, pin = record.get("epoch"), record.get("manifest_sha256")
        require(type(epoch) is str and re.fullmatch(r"[a-f0-9]{32}", epoch) and file.stem == epoch
                and type(pin) is str and _STAMP.fullmatch(pin) and record.get("identity") == V2,
                "invalid AGWF watcher ownership")
        project = local(record["project"])
        data = below(project, NS, "runs", run)
        binding_path = below(data, "run-binding.json")
        require(binding_path.is_file(), "watcher journal has no immutable run binding")
        binding = read_object(binding_path)
        require(binding.get("identity") == V2 and binding.get("run_id") == run
                and binding.get("manifest_sha256") == pin and Path(binding["project"]) == project,
                "watcher journal differs from immutable run binding")
        watch = below(data, "watcher")
        control_file = below(watch, "control.json")
        owner = record.get("owner")
        if control_file.is_file():
            with kernel_lock(below(watch, ".state.lock")):
                control = read_object(control_file)
                if control.get("epoch") == epoch:
                    recorded = control.get("owner")
                    require(isinstance(recorded, dict) and (owner is None or owner == recorded),
                            "watcher process no longer matches its ownership record")
                    owner = recorded
                    if control.get("active") is True:
                        write_object(control_file, {**control, "active": False})
        if owner is not None:
            wait_for_exit(owner)
            stopped.append(owner["pid"])
    return sorted(set(stopped))


def _hook_backup(home, selected=None):
    name_pattern = r"hooks\.json\.agwf-v2-[a-f0-9]{32}\.bak"
    if selected is not None:
        path = local(selected if selected.is_absolute() else home / selected)
        require(path.parent == home and re.fullmatch(name_pattern, path.name), "backup must belong to this Codex home")
        candidates = [path]
    else:
        candidates = [below(home, path.name) for path in home.glob("hooks.json.agwf-v2-*.bak")
                      if re.fullmatch(name_pattern, path.name)]
        candidates.sort(key=lambda path: (path.stat().st_mtime_ns, path.name), reverse=True)
    for path in candidates:
        data = read(path)
        hooks = object_bytes(data).get("hooks", {})
        if not any(item.get("statusMessage") == "AGWF v2" for rows in hooks.values()
                   for group in rows for item in group.get("hooks", ())):
            return path, data
    raise ValueError("no original pre-v2 hook backup was found")


def _rollback_trust(home, backup, hooks):
    """Restore only approvals displaced by the installed v2 declarations."""
    import tomllib

    sidecar, info = _walk(home, (backup.with_suffix(".trust.json").name,))
    if info is None:
        return None
    saved = read_object(sidecar)
    changes = saved.get("trust")
    require(saved.get("hooks_sha256") == digest(hooks) and isinstance(changes, dict),
            "hook trust backup does not match its hook declarations")
    config = below(home, "config.toml")
    original = read(config)
    text = original.decode("utf-8")
    expected = tomllib.loads(text)
    state = expected.get("hooks", {}).get("state", {})
    valid = {f"{home / 'hooks.json'}:{event}:0:0" for event in ("pre_tool_use", "user_prompt_submit")}
    restored = []
    for key, hashes in changes.items():
        require(key in valid and isinstance(hashes, dict) and set(hashes) == {"before", "after"}
                and all(isinstance(value, str) and re.fullmatch(r"sha256:[a-f0-9]{64}", value)
                        for value in hashes.values()), "invalid displaced hook approval in backup")
        entry = state.get(key, {})
        if entry.get("trusted_hash") != hashes["after"]:
            continue
        quoted = [json.dumps(key, ensure_ascii=False)]
        if "'" not in key:
            quoted.append("'" + key + "'")
        variants = "|".join(map(re.escape, quoted))
        header = r'^\[hooks\.state\.(?:' + variants + r')\][^\r\n]*\r?\n'
        section = re.search(header + r'(?:(?!^\[)[\s\S])*', text, re.MULTILINE)
        require(section is not None, "cannot locate the displaced approval in config.toml")
        stanza, count = re.subn(r'(?m)^([ \t]*trusted_hash[ \t]*=[ \t]*")' + re.escape(hashes["after"])
                                + r'(")', lambda match: match[1] + hashes["before"] + match[2], section[0])
        require(count == 1, "cannot replace the displaced hook approval in config.toml")
        text = text[:section.start()] + stanza + text[section.end():]
        entry["trusted_hash"] = hashes["before"]
        restored.append(key)
    require(tomllib.loads(text) == expected, "restoring displaced approvals altered other configuration")
    return (config, original, text.encode("utf-8"), restored) if restored else None


def rollback(home, store, argv):
    import argparse

    parser = argparse.ArgumentParser(prog="agwf-v2 rollback")
    parser.add_argument("--restore-hooks", action="store_true")
    parser.add_argument("--hooks-backup", type=Path)
    args = parser.parse_args(argv)
    require(args.restore_hooks or args.hooks_backup is None, "--hooks-backup requires --restore-hooks")
    release_store = below(store, V2)
    require(release_store.is_dir(), "the AGWF v2 release store is missing")
    restored_trust = []
    with kernel_lock(below(release_store, "runtime.lock")):
        if args.restore_hooks:
            with kernel_lock(below(home, ".agwf-hooks.lock")):
                path, backup = _hook_backup(home, args.hooks_backup)
                trust = _rollback_trust(home, path, backup)
                write_object(below(store, "active-line.json"), {"default_line": V1})
                stopped = _stop_watchers(release_store)
                if trust:
                    config, original, updated, restored_trust = trust
                    require(read(config) == original, "config.toml changed during hook rollback")
                    replace_file(config, updated)
                replace_file(below(home, "hooks.json"), backup)
        else:
            write_object(below(store, "active-line.json"), {"default_line": V1})
            stopped = _stop_watchers(release_store)
    print(json.dumps({"default_line": V1, "stopped_watcher_pids": stopped, "hooks_restored": args.restore_hooks,
                      "restored_trust_keys": restored_trust}))
    return 0


def hook(home, payload):
    event = payload.get("hook_event_name")
    if event not in {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse",
                     "SubagentStart", "SubagentStop", "Stop"}:
        return {}
    project = local(payload["cwd"])
    require(project.is_dir(), "hook working directory does not exist")
    thread = thread_id(payload.get("session_id"))
    line, reason, release = select(home, project, thread)
    if line == V1:
        return legacy_hook(home, project, payload, protected=reason != "default")
    return runtime(release, "dispatch_hook", home, project, thread, payload,
                   launcher=command_hint(home, project, thread))


def main(argv=None):
    import argparse
    import subprocess

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home")
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--thread-id", default=os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_SESSION_ID"))
    parser.add_argument("command", choices=("line", "publish", "rollback", "start", "status", "checkpoint",
                                            "complete", "pause-decision", "resume", "debate-wave",
                                            "debate-mid-gate", "verifier-context", "mcp"))
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        home, project = codex_home(args.home), local(args.project)
        store = below(home, "workflow-releases")
        if args.command == "publish":
            publish = argparse.ArgumentParser(prog="agwf-v2 publish")
            publish.add_argument("--package", required=True, type=Path)
            publish.add_argument("--receipt", required=True, type=Path)
            publish.add_argument("--activate", action="store_true")
            options = publish.parse_args(args.arguments)
            receipt_path, package = local(options.receipt), local(options.package)
            require(not receipt_path.is_relative_to(package), "provide the external build receipt")
            receipt = read_object(receipt_path)
            release = Release(package, receipt.get("manifest_sha256"))
            result = runtime(release, "publish_release", home, receipt, activate=options.activate)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.command == "rollback":
            return rollback(home, store, args.arguments)
        thread = thread_id(args.thread_id)
        line, reason, release = select(home, project, thread)
        if args.command == "line":
            require(not args.arguments, "put project and thread options before line")
            result = {"line": line, "selection": reason}
            if release:
                result.update(skill=str(release.member("SKILL.md")), manifest_sha256=release.sha256)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        require(line == V2, "this chat is routed to the legacy AGWF workflow")
        return runtime(release, "command_main", home, project, thread, args.command, args.arguments,
                       launcher=command_hint(home, project, thread))
    except (OSError, ValueError, TypeError, KeyError, ImportError, RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
