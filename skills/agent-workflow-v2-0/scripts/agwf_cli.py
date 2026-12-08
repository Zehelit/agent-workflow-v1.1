"""Compose the pinned AGWF engine with Codex for hooks, CLI and stdio MCP."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapters.codex.goal_bridge import OwnerWebSocket, native_id
from adapters.codex.hooks import CodexAdapter, native_task_name
from agwf_core.io_atomic import atomic_write_json, read_json
from agwf_core.locks import FileLock
from agwf_core.manifest import Manifest
from agwf_core.paths import check_ancestry, safe_path


IDENTITY = "agent-workflow-v2-0"
LEGACY = "agent-workflow-v1-1"
NAMESPACE = "." + IDENTITY


def _owner():
    url, token_var = os.environ.get("AGWF_OWNER_URL"), os.environ.get("AGWF_OWNER_TOKEN_ENV")
    if not url or not token_var:
        raise RuntimeError("the authenticated owning App Server endpoint is not configured")
    return OwnerWebSocket(url, os.environ.get(token_var, ""))


def _release_root(home):
    return safe_path(home, "workflow-releases")


def _active(store):
    path = safe_path(store, "active-line.json")
    return read_json(path).get("default_line") if path.is_file() else LEGACY


def _manifest(path, sha):
    result = Manifest.load(path, sha)
    if (result.identity, result.version) != (IDENTITY, "2.0"):
        raise ValueError("the launcher requires an AGWF v2 manifest")
    return result


def _adapter(home, project, thread, launcher, manifest):
    store = _release_root(home)
    release_store = safe_path(store, IDENTITY)
    project_state = check_ancestry(project / NAMESPACE)
    adapter = CodexAdapter(project, project_state, home=home, thread_id=thread, owner=_owner,
                           manifest=manifest, command_hint="AGWF_CMD " + launcher if launcher else None,
                           own_command=launcher)
    adapter.hook_translator.preference = safe_path(release_store, f"chat-selections/{thread}.json")
    factory = adapter.engine.watcher_factory

    class PublishedWatcher:
        def __init__(self, directory, epoch, options):
            self.directory, self.epoch = directory, epoch
            self.handle = factory(directory, epoch, **options)

        def start(self):
            with FileLock(release_store / "runtime.lock"):
                if _active(store) != IDENTITY:
                    raise ValueError("the v2 release line is inactive")
                journal = safe_path(release_store, f"watcher-owners/{self.epoch}.json")
                journal.parent.mkdir(parents=True, exist_ok=True)
                record = {
                    "identity": IDENTITY, "project": str(project), "run_id": thread,
                    "epoch": self.epoch, "manifest_sha256": manifest.sha256,
                }
                atomic_write_json(journal, record, replace=False)
                self.handle.start()
                owner = self.handle.owner.identity
                atomic_write_json(journal, {**record, "owner": {"pid": owner.pid, "start": owner.start}})
                return self

        def wait_for_sample(self, timeout=15):
            return self.handle.wait_for_sample(timeout)

        def stop(self):
            self.handle.stop()

    adapter.engine.watcher_factory = lambda directory, epoch, **options: PublishedWatcher(directory, epoch, options)
    return adapter


def dispatch_hook(home, project, thread, payload, *, launcher, manifest_path, manifest_sha256):
    manifest = _manifest(manifest_path, manifest_sha256)
    adapter = _adapter(home, project, thread, launcher, manifest)
    return adapter.hook_translator.dispatch(payload)


def publish_release(home, receipt, *, activate, manifest_path, manifest_sha256):
    manifest = _manifest(manifest_path, manifest_sha256)
    manifest.verify_tree()
    if receipt.get("identity") != IDENTITY or receipt.get("version") != "2.0":
        raise ValueError("the external build receipt has the wrong release identity")
    store = _release_root(home)
    release_store = safe_path(store, IDENTITY, check_case=False)
    versions = safe_path(release_store, "versions")
    versions.mkdir(parents=True, exist_ok=True)
    target = safe_path(versions, manifest.sha256)
    publication = {key: receipt[key] for key in ("identity", "version", "manifest_sha256")}
    with FileLock(release_store / "runtime.lock"):
        if target.exists():
            _manifest(target / "manifest.json", manifest.sha256).verify_tree()
            existing = read_json(safe_path(target, "build-receipt.json"))
            if (existing.get("manifest_sha256") != manifest.sha256 or existing.get("identity") != IDENTITY
                    or existing.get("version") != "2.0"):
                raise ValueError("the existing immutable release receipt differs")
        else:
            with tempfile.TemporaryDirectory(prefix=".release-", dir=versions) as temp:
                staged = Path(temp) / "package"
                staged.mkdir()
                for name in (*manifest.files, "manifest.json"):
                    destination = safe_path(staged, name)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(safe_path(manifest.path.parent, name), destination)
                atomic_write_json(staged / "build-receipt.json", publication)
                _manifest(staged / "manifest.json", manifest.sha256).verify_tree()
                staged.rename(target)
        atomic_write_json(safe_path(release_store, "current.json"),
                          {"release_id": manifest.sha256, "manifest_sha256": manifest.sha256,
                           "approved_receipt": publication})
        if activate:
            atomic_write_json(safe_path(store, "active-line.json"), {"default_line": IDENTITY})
    return {"release_id": manifest.sha256, "manifest_sha256": manifest.sha256, "activated": activate}


def _arguments(command, argv, thread):
    parser = argparse.ArgumentParser(prog=f"agwf-v2 {command}")
    parser.add_argument("--run-id", default=thread)
    if command == "start":
        parser.add_argument("--mode", required=True, choices=("fast", "debate", "build", "Fast", "Debate", "Build"))
        parser.add_argument("--objective", required=True)
        parser.add_argument("--files", nargs="+")
        parser.add_argument("--tasks", type=Path, help="JSON task array")
        parser.add_argument("--estimated-minutes", type=float)
        parser.add_argument("--weekly-exception-until", type=float)
        parser.add_argument("--slot-limit", type=int)
        parser.add_argument("--high-stakes", action="store_true", default=None)
        parser.add_argument("--fresh-r2", action="store_true", default=None)
    elif command == "checkpoint":
        parser.add_argument("--label", default="checkpoint")
    elif command in {"complete", "debate-mid-gate"}:
        parser.add_argument("--summary", required=True)
    elif command == "pause-decision":
        parser.add_argument("--question", required=True)
    elif command == "resume":
        parser.add_argument("--trigger", default="user", choices=("user", "quota_reset", "telemetry_recovered"))
    elif command == "verifier-context":
        parser.add_argument("--task-id", required=True)
        parser.add_argument("--diff", type=Path, required=True)
        parser.add_argument("--test-summary", required=True)
    options = {key: value for key, value in vars(parser.parse_args(argv)).items() if value is not None}
    if native_id(options["run_id"]) != thread:
        raise ValueError("run id must match the selected Codex chat")
    options["run_id"] = thread
    tasks = options.get("tasks")
    if tasks:
        with check_ancestry(tasks).open("rb") as stream:
            data = stream.read(2 * 1024 * 1024 + 1)
        if len(data) > 2 * 1024 * 1024:
            raise ValueError("task file is oversized")
        from agwf_core.io_atomic import strict_loads
        options["tasks"] = strict_loads(data)
    return options


class ChatEngine:
    def __init__(self, adapter, thread, store):
        self.adapter, self.thread, self.store = adapter, thread, store

    def invoke(self, name, arguments):
        if arguments.get("run_id", self.thread) != self.thread:
            raise ValueError("run id must match the selected Codex chat")
        if _active(self.store) != IDENTITY:
            raise ValueError("the v2 release line is inactive")
        if not self.adapter.hook_translator._enabled():
            raise ValueError("AGWF is disabled for this chat")
        if name == "agwf_start":
            self.adapter.engine.manifest.verify_tree()
            self.adapter.workspace_diff.capture_baseline()
            applies_to_build = str(arguments.get("mode")).casefold() == "build" or bool(arguments.get("files"))
            if applies_to_build and "tasks" not in arguments:
                arguments = {**arguments, "tasks": [{"task_id": "verifier", "role": "verifier"}]}
        return self.adapter.engine.invoke(name, {**arguments, "run_id": self.thread})


def command_main(home, project, thread, command, argv, *, launcher, manifest_path, manifest_sha256):
    manifest = _manifest(manifest_path, manifest_sha256)
    if _active(_release_root(home)) != IDENTITY:
        raise ValueError("the v2 release line is inactive")
    if command in {"start", "resume", "mcp"}:
        manifest.verify_tree()
    adapter = _adapter(home, project, thread, launcher, manifest)
    engine = adapter.engine
    engine.quota_start_timeout = 15
    options = _arguments(command, argv, thread)
    bound = ChatEngine(adapter, thread, _release_root(home))
    if command == "mcp":
        from agwf_mcp.server import serve
        serve(bound, sys.stdin.buffer, sys.stdout.buffer)
        return 0
    if command in {"debate-wave", "debate-mid-gate", "verifier-context"}:
        if not adapter.hook_translator._enabled():
            raise ValueError("AGWF is disabled for this chat")
        if command == "debate-wave":
            slots = engine.debate_wave(thread)
            state = engine.status(thread)
            result = {"slots": [{"task_id": slot, "task_name": native_task_name(slot),
                                 "role": state["debate_roles"][slot]} for slot in slots],
                      "stage": (state.get("debate") or {}).get("stage")}
        elif command == "debate-mid-gate":
            answer = engine.debate_mid_gate(thread, options["summary"])
            result = {"allowed": answer.allowed, "reason": answer.reason}
        else:
            diff_file = check_ancestry(options["diff"])
            with diff_file.open(encoding="utf-8") as stream:
                delta = stream.read(60_001)
            result = engine.tasks.verifier_context(thread, options["task_id"], git_diff=delta,
                                                   test_summary=options["test_summary"])
    else:
        result = bound.invoke("agwf_" + command.replace("-", "_"), options)
    print(json.dumps(result, ensure_ascii=False))
    return result.get("exit_code", 2 if result.get("allowed") is False else 0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--thread-id", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("command")
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        return command_main(check_ancestry(args.home), check_ancestry(args.project), native_id(args.thread_id),
                            args.command, args.arguments, launcher=None,
                            manifest_path=Path(__file__).resolve().parents[1] / "manifest.json",
                            manifest_sha256=args.manifest_sha256)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
