"""Measure real Windows Codex hooks using scripted Responses API replies on loopback."""

import argparse
import base64
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4


EVENTS = (
    "PreToolUse", "PostToolUse", "SubagentStart", "SubagentStop",
    "Stop", "UserPromptSubmit", "PreModelRequest",
)
CONTEXT = "AGWF_P0_POST_CONTEXT"
STOP_REASON = "AGWF_P0_STOP_CONTINUATION"
CHILD_R1 = "AGWF_P0_CHILD_R1"
CHILD_R2 = "AGWF_P0_CHILD_R2"
NATIVE_GOAL = "AGWF_P0_NATIVE_GOAL"
HOOK = r"""
import json, os, pathlib, sys, time, uuid
start = time.monotonic_ns()
data = json.load(sys.stdin)
event = data["hook_event_name"]
mode, launch, directory = sys.argv[1:]
log = pathlib.Path(directory)
record = {"mode": mode, "launch": launch, "started_ns": start, "payload": data}
path = log / (str(start) + "-" + uuid.uuid4().hex + ".json")
output = {}
if event == "Stop" and not data.get("agent_id"):
    message = data.get("last_assistant_message") or ""
    if "AGWF_P0_BLOCK_FIRST" in message and not data.get("stop_hook_active"):
        output = {"decision": "block", "reason": "AGWF_P0_STOP_CONTINUATION"}
    if mode == "goal-delay" and "AGWF_P0_GOAL_SEED" in message:
        time.sleep(3)
if event == "PostToolUse":
    output = {"hookSpecificOutput": {
        "hookEventName": "PostToolUse", "additionalContext": "AGWF_P0_POST_CONTEXT",
    }}
if mode == "pre-model-control":
    output = {"continue": False, "stopReason": "AGWF_P0_PRE_MODEL_CONTROL"}
record.update(ended_ns=time.monotonic_ns(), stdout=output)
path.write_text(json.dumps(record), encoding="utf-8")
print(json.dumps(output))
"""


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def executable():
    selected = os.environ.get("AGWF_PROBE_CODEX") or os.environ.get("CODEX_APP_RUNTIME_CLI_PATH")
    path = selected or shutil.which("codex")
    if not path:
        raise RuntimeError("A Codex 0.173+ executable is required")
    return str(Path(path).resolve(strict=True))


def isolated_env(root):
    env = {
        key: value for key, value in os.environ.items()
        if key.upper() in {
            "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "PROGRAMFILES",
            "PROGRAMFILES(X86)", "PROGRAMW6432", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
            "OS", "USERNAME", "USERDOMAIN", "PUBLIC", "PROGRAMDATA", "ALLUSERSPROFILE",
        }
    }
    for name in ("profile", "local", "roaming", "temp", "home"):
        (root / name).mkdir(exist_ok=True)
    env.update(
        CODEX_HOME=str(root / "home"), USERPROFILE=str(root / "profile"),
        HOME=str(root / "profile"), LOCALAPPDATA=str(root / "local"),
        APPDATA=str(root / "roaming"), TEMP=str(root / "temp"), TMP=str(root / "temp"),
        PATH=os.pathsep.join((
            str(Path(sys.executable).parent),
            str(Path(os.environ["SystemRoot"]) / "System32"),
            str(Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0"),
        )),
        NO_PROXY="127.0.0.1", AGWF_LOOPBACK_KEY="synthetic-local-only",
        CODEX_INTERNAL_ORIGINATOR_OVERRIDE="codex_exec",
    )
    return env


class RpcError(RuntimeError):
    pass


class AppServer:
    def __init__(self, exe, cwd, env, evidence):
        self.evidence = evidence
        self.incoming = queue.Queue()
        self.replies = {}
        self.events = []
        self.counter = 0
        self.process = subprocess.Popen(
            [exe, "app-server", "--listen", "stdio://"], cwd=cwd, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.readers = [
            threading.Thread(target=self.read_stdout, daemon=True),
            threading.Thread(target=self.read_stderr, daemon=True),
        ]
        for reader in self.readers:
            reader.start()

    def read_stdout(self):
        for line in self.process.stdout:
            try:
                self.incoming.put((time.monotonic_ns(), json.loads(line)))
            except json.JSONDecodeError:
                self.evidence["stderr"].append(line.rstrip())
        self.incoming.put((time.monotonic_ns(), None))

    def read_stderr(self):
        self.evidence["stderr"].extend(line.rstrip() for line in self.process.stderr)

    def send(self, message):
        self.process.stdin.write(json_text(message) + "\n")
        self.process.stdin.flush()

    def request(self, method, params):
        self.counter += 1
        self.send({"id": self.counter, "method": method, "params": params})
        return self.counter

    def wait(self, predicate, timeout=25):
        deadline = time.monotonic() + timeout
        while not predicate():
            try:
                stamp, entry = self.incoming.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError("Timed out waiting for app-server evidence") from None
            if entry is None:
                raise RpcError(f"app-server stopped: {self.evidence['stderr'][-5:]}")
            if "method" in entry:
                self.events.append({"at_ns": stamp, **entry})
                if "id" in entry:
                    self.send({"id": entry["id"], "error": {
                        "code": -32601, "message": "The fixture never authorizes server requests",
                    }})
            else:
                self.replies[entry["id"]] = entry

    def result(self, identifier):
        self.wait(lambda: identifier in self.replies)
        reply = self.replies.pop(identifier)
        if "error" in reply:
            raise RpcError(json_text(reply))
        return reply["result"]

    def call(self, method, params):
        return self.result(self.request(method, params))

    def __enter__(self):
        try:
            self.evidence["initialize"] = self.call("initialize", {
                "clientInfo": {"name": "agwf_phase0_probe", "version": "1"},
                "capabilities": {"experimentalApi": True},
            })
            self.send({"method": "initialized"})
            return self
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *_):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        for reader in self.readers:
            reader.join(timeout=2)
        self.process.stdout.close()
        self.process.stderr.close()
        self.evidence["rpc_events"] = [
            record for record in self.events
            if record["method"].startswith(("hook/", "turn/", "thread/goal", "error", "warning"))
        ]

    def thread(self, workspace):
        result = self.call("thread/start", {
            "cwd": str(workspace), "sandbox": "workspace-write", "approvalPolicy": "never",
        })
        thread = result["thread"]["id"]
        self.evidence.setdefault("threads", []).append({
            key: result[key] for key in ("sandbox", "approvalPolicy", "thread") if key in result
        })
        return thread

    def prompt(self, thread, message):
        return self.call("turn/start", {
            "threadId": thread, "input": [{"type": "text", "text": message, "text_elements": []}],
        })["turn"]["id"]

    def completed(self, thread, turn):
        def matches(entry):
            params = entry.get("params", {})
            return (entry["method"] == "turn/completed" and params.get("threadId") == thread
                    and params.get("turn", {}).get("id") == turn)
        self.wait(lambda: any(map(matches, self.events)), timeout=75)
        return next(entry["params"]["turn"] for entry in self.events if matches(entry))


def tool_item(name, args, namespace=None, custom=False):
    item = {"type": "custom_tool_call" if custom else "function_call",
            "call_id": f"call_{uuid4().hex}", "name": name}
    if namespace:
        item["namespace"] = namespace
    item["input" if custom else "arguments"] = args if custom else json_text(args)
    return item


def message_item(text):
    return {"type": "message", "role": "assistant", "id": f"msg_{uuid4().hex}",
            "content": [{"type": "output_text", "text": text, "annotations": []}]}


def offered_tool(body, *names):
    for spec in body.get("tools", []):
        for tool in spec.get("tools", [spec]):
            if tool.get("name") in names:
                return tool, spec.get("name") if tool is not spec else None
    return None


def output_for(body, call_id):
    for item in reversed(body.get("input", [])):
        if item.get("call_id") == call_id and item.get("type", "").endswith("_output"):
            return item.get("output")
    return None


class Fixture:
    def __init__(self, workspace):
        self.workspace = workspace
        self.requests = []
        self.errors = []
        self.roles = {}
        self.steps = defaultdict(int)
        self.call_ids = {}
        self.followup_target = None
        self.condition = threading.Condition()
        self.goal_release = {}

    def choose(self, body, headers, record):
        source = json_text(body.get("input", []))
        thread = headers.get("thread-id") or headers.get("session_id")
        metadata = body.get("client_metadata", {}).get("x-codex-turn-metadata", "{}")
        if isinstance(metadata, str):
            metadata = json.loads(metadata)
        thread = metadata.get("thread_id") or thread
        role = self.roles.get(thread)
        if role is None:
            role = next((name for marker, name in (
                ("AGWF_P0_TOOLS", "parent"), (CHILD_R1, "child"),
                ("AGWF_P0_STOP", "stop"), ("AGWF_P0_GOAL", "goal"),
            ) if marker in source), "generic")
            self.roles[thread] = role
        step = self.steps[thread]
        self.steps[thread] += 1
        record.update(thread_id=thread, role=role, step=step, metadata=metadata,
                      has_post_context=CONTEXT in source, has_stop_reason=STOP_REASON in source,
                      has_goal_objective=NATIVE_GOAL in source,
                      outputs=[item for item in body.get("input", [])
                               if item.get("type", "").endswith("_output")])
        if step == 0:
            record["tool_specs"] = [
                {"tool": tool, "namespace": spec.get("name") if tool is not spec else None}
                for spec in body.get("tools", []) for tool in spec.get("tools", [spec])
                if tool.get("name") in {"apply_patch", "exec_command", "shell_command",
                                        "write_stdin", "spawn_agent", "followup_task", "wait_agent"}
            ]
        if role == "stop":
            return message_item("AGWF_P0_BLOCK_FIRST" if step == 0 else "AGWF_P0_BLOCK_REMEDIATED")
        if role == "goal":
            return message_item("AGWF_P0_GOAL_SEED" if step == 0 else "AGWF_P0_GOAL_AUTO")
        if role == "child":
            if CHILD_R2 in source:
                return message_item("AGWF_P0_R2_DONE")
            if step == 0:
                target = str(self.workspace / "child.txt").replace("'", "''")
                command = f"Set-Content -LiteralPath '{target}' -Value AGWF_P0_CHILD_WRITE"
                return self.shell(body, command)
            return message_item("AGWF_P0_R1_DONE")
        if role != "parent":
            return message_item("AGWF_P0_GENERIC_DONE")
        if step == 0:
            patch = "*** Begin Patch\n*** Add File: patch.txt\n+AGWF_P0_PATCH\n*** End Patch"
            spec, namespace = offered_tool(body, "apply_patch") or ({}, None)
            if not spec:
                self.errors.append("apply_patch was not offered by the model provider")
            custom = spec.get("type") == "custom"
            return tool_item("apply_patch", patch if custom else {"patch": patch}, namespace, custom)
        if step == 1:
            # Keep the process alive so the next request can exercise write_stdin.
            compute = ("import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('AGWF_P0_EXEC'); "
                       "print('AGWF_P0_READY', flush=True); print(sys.stdin.readline().strip(), flush=True)")
            command = f"& '{sys.executable}' -I -B -c '{compute.replace(chr(39), chr(39) * 2)}'"
            command += " '" + str(self.workspace / "exec.txt").replace("'", "''") + "'"
            item = self.shell(body, command, tty=True, yield_time_ms=1000)
            self.call_ids["exec"] = item["call_id"]
            return item
        if step == 2:
            output = output_for(body, self.call_ids["exec"])
            session = re.search(r"session ID[: ]+(\d+)", json_text(output), re.I)
            if not session:
                self.errors.append(f"No real shell session for write_stdin: {output}")
            else:
                spec, namespace = offered_tool(body, "write_stdin") or ({"name": "write_stdin"}, None)
                return tool_item(spec["name"], {"session_id": int(session[1]), "chars": "AGWF_P0_STDIN\n",
                                        "yield_time_ms": 1000}, namespace)
        if step in {2, 3} and "spawn" not in self.call_ids:
            spec = offered_tool(body, "spawn_agent")
            if spec is None:
                self.errors.append("spawn_agent is absent from the Responses tools")
                return message_item("AGWF_P0_NO_SPAWN")
            tool, namespace = spec
            args = ({"task_name": "phase0_worker", "message": CHILD_R1, "fork_turns": "none"}
                    if namespace == "collaboration" else {"message": CHILD_R1, "fork_context": False})
            item = tool_item(tool["name"], args, namespace)
            self.call_ids["spawn"] = item["call_id"]
            return item
        if "spawn" in self.call_ids and "followup" not in self.call_ids:
            output = output_for(body, self.call_ids["spawn"])
            if self.followup_target is None:
                try:
                    agent = json.loads(output)
                    self.followup_target = agent.get("task_name") or agent.get("agent_id")
                except (TypeError, ValueError, AttributeError):
                    pass
            if not self.followup_target:
                self.errors.append(f"Spawn did not return an agent id: {output}")
                return message_item("AGWF_P0_SPAWN_FAILED")
            if "wait_r1" not in self.call_ids:
                item = self.wait_tool(body)
                self.call_ids["wait_r1"] = item["call_id"]
                return item
            spec = offered_tool(body, "followup_task")
            if spec is None:
                self.errors.append("followup_task is absent from the Responses tools")
                return message_item("AGWF_P0_NO_FOLLOWUP")
            tool, namespace = spec
            item = tool_item(tool["name"], {"target": self.followup_target, "message": CHILD_R2}, namespace)
            self.call_ids["followup"] = item["call_id"]
            return item
        if "followup" in self.call_ids and "wait_r2" not in self.call_ids:
            item = self.wait_tool(body)
            self.call_ids["wait_r2"] = item["call_id"]
            return item
        return message_item("AGWF_P0_PARENT_DONE")

    def shell(self, body, command, **overrides):
        spec, namespace = offered_tool(body, "exec_command", "shell_command") or ({}, None)
        fields = spec.get("parameters", {}).get("properties", {})
        arguments = {"cmd" if "cmd" in fields else "command": command,
                     "workdir": str(self.workspace), "login": False, **overrides}
        return tool_item(spec.get("name", "exec_command"), arguments, namespace)

    def wait_tool(self, body):
        spec, namespace = offered_tool(body, "wait_agent", "wait") or ({"name": "wait_agent"}, "collaboration")
        name = spec["name"]
        fields = spec.get("parameters", {}).get("properties", {})
        if name == "wait":
            args = {"ids": [self.followup_target], "timeout_ms": 10000}
        else:
            args = {"timeout_ms": 10000}
            if "targets" in fields:
                args["targets"] = [self.followup_target]
        return tool_item(name, args, namespace)

    def await_child_completion(self, marker):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            for rollout in rollout_evidence(self.workspace.parent / "home").values():
                if any(row["payload"].get("type") == "task_complete"
                       and row["payload"].get("last_agent_message") == marker
                       for row in rollout["turn_boundaries"]):
                    return
            time.sleep(0.1)
        self.errors.append(f"No completed child turn with marker {marker} before the parent continued")

    def response(self, body, headers):
        record = {"at_ns": time.monotonic_ns()}
        if self.call_ids.get("wait_r1") and output_for(body, self.call_ids["wait_r1"]) is not None:
            if "followup" not in self.call_ids:
                self.await_child_completion("AGWF_P0_R1_DONE")
        if self.call_ids.get("wait_r2") and output_for(body, self.call_ids["wait_r2"]) is not None:
            self.await_child_completion("AGWF_P0_R2_DONE")
        with self.condition:
            item = self.choose(body, headers, record)
            record["reply"] = item
            self.requests.append(record)
            self.condition.notify_all()
        if record["role"] == "goal" and record["step"] == 0:
            if not self.goal_release.setdefault(record["thread_id"], threading.Event()).wait(12):
                self.errors.append("The fixture could not arm the native Goal during its seed turn")
        return item


@contextmanager
def loopback(fixture):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path.rstrip("/") != "/v1/responses":
                self.send_error(404)
                return
            try:
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                item = fixture.response(payload, self.headers)
                response_id = f"resp_{uuid4().hex}"
                events = [
                    {"type": "response.created", "response": {"id": response_id}},
                    {"type": "response.output_item.done", "item": item},
                    {"type": "response.completed", "response": {"id": response_id, "usage": {
                        "input_tokens": 20, "output_tokens": 5, "total_tokens": 25,
                    }}},
                ]
                data = "".join(f"data: {json_text(event)}\n\n" for event in events).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except Exception as error:
                fixture.errors.append(str(error))
                self.send_error(500)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            worker.join()


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_hooks(directory):
    return sorted((json.loads(path.read_bytes()) for path in directory.glob("*.json")),
                  key=lambda item: item["started_ns"])


def events_for(records, event):
    return [record for record in records if record["payload"]["hook_event_name"] == event]


def windows_command(*args):
    if all(re.fullmatch(r"[-a-zA-Z0-9_.:\\\\/]+", arg) for arg in args):
        return " ".join(args)
    return "& " + " ".join("'" + arg.replace("'", "''") + "'" for arg in args)


def hook_handlers(script, log, mode, events):
    args = (sys.executable, "-I", "-X", "utf8", "-B", str(script), mode)
    handlers = {}
    for event in events:
        command = windows_command(*args, "generic-command", str(log))
        windows = windows_command(*args, "commandWindows", str(log))
        if mode == "powershell":
            escaped = ["'" + arg.replace("'", "''") + "'" for arg in args]
            ps = "& " + " ".join([*escaped, "'powershell-encoded'",
                                 "'" + str(log).replace("'", "''") + "'"])
            encoded = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")
            windows = "powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand " + encoded
        handlers[event] = [{"hooks": [{
            "type": "command", "command": command, "commandWindows": windows,
            "timeout": 15, "statusMessage": mode,
        }]}]
    return handlers


def write_config(home, endpoint, trust=()):
    catalog = home / "fixture-models.json"
    save_json(catalog, {"models": [{
        "slug": "gpt-5.4", "display_name": "Loopback fixture",
        "supported_reasoning_levels": [{"effort": "medium", "description": "Fixture default"}],
        "default_reasoning_level": "medium", "shell_type": "unified_exec",
        "visibility": "list", "supported_in_api": True, "priority": 1,
        "base_instructions": "Follow the loopback fixture.",
        "support_verbosity": False, "apply_patch_tool_type": "freeform",
        "truncation_policy": {"mode": "tokens", "limit": 10000},
        "context_window": 272000, "experimental_supported_tools": [],
        "supports_parallel_tool_calls": False,
    }]})
    config = f"""
model = "gpt-5.4"
model_provider = "agwf_loopback"
model_catalog_json = {json_text(str(catalog))}
cli_auth_credentials_store = "file"
check_for_update_on_startup = false
web_search = "disabled"
[windows]
sandbox = "mxc"
[sandbox_workspace_write]
writable_roots = [{json_text(str(home.parent / "workspace"))}]
exclude_tmpdir_env_var = true
exclude_slash_tmp = true
[features]
codex_hooks = true
goals = true
multi_agent_v2 = true
unified_exec = true
plugins = false
[model_providers.agwf_loopback]
name = "AGWF local fixture"
base_url = {json_text(endpoint)}
env_key = "AGWF_LOOPBACK_KEY"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
"""
    for key, digest in trust:
        config += f"\n[hooks.state.{json_text(key)}]\ntrusted_hash = {json_text(digest)}\n"
    (home / "config.toml").write_text(config, encoding="utf-8")


def rollout_evidence(home):
    rollouts = {}
    for path in sorted((home / "sessions").rglob("rollout-*.jsonl")):
        raw = path.read_bytes()
        # A sampling request can arrive while another thread is appending.
        lines = [json.loads(line) for line in raw.splitlines(keepends=True) if line.endswith(b"\n")]
        if not lines or lines[0].get("type") != "session_meta":
            continue
        session = lines[0]["payload"]
        rollouts[session["id"]] = {
            "session_meta": lines[0],
            "turn_context": [line for line in lines if line.get("type") == "turn_context"],
            "turn_boundaries": [line for line in lines if line.get("type") == "event_msg"
                                and line["payload"]["type"] in {"task_started", "task_complete"}],
        }
    return rollouts


def native_goal_measurement(app, fixture, workspace):
    thread = app.thread(workspace)
    turn = app.prompt(thread, "AGWF_P0_GOAL seed")
    with fixture.condition:
        seen = fixture.condition.wait_for(
            lambda: any(item["thread_id"] == thread for item in fixture.requests), timeout=10,
        )
        if not seen:
            raise TimeoutError("No initial loopback sampling request for the Goal fixture")
        release = fixture.goal_release.setdefault(thread, threading.Event())
    try:
        active = app.call("thread/goal/set", {
            "threadId": thread, "objective": NATIVE_GOAL, "status": "active",
            "origin": "user", "tokenBudget": 5000,
        })
    finally:
        release.set()
    app.completed(thread, turn)
    def automatic_turns():
        return [item["params"]["turn"]["id"] for item in app.events if item["method"] == "turn/started"
                and item["params"].get("threadId") == thread and item["params"]["turn"]["id"] != turn]
    app.wait(automatic_turns, timeout=8)
    app.completed(thread, automatic_turns()[0])
    app.call("thread/goal/set", {"threadId": thread, "status": "paused", "origin": "user"})
    return {"thread": thread, "initial_turn": turn, "active": active,
            "readback": app.call("thread/goal/get", {"threadId": thread})}


def launch_case(exe, root, case, mode, hook_events, run, mutate=False):
    root.mkdir()
    env = isolated_env(root)
    home = Path(env["CODEX_HOME"])
    workspace = root / "workspace"
    workspace.mkdir()
    log = root / "hook-events"
    log.mkdir()
    script = root / "hook.py"
    script.write_text(HOOK, encoding="utf-8")
    handlers = hook_handlers(script, log, mode, hook_events)
    hook_path = home / "hooks.json"
    save_json(hook_path, {"hooks": handlers})
    fixture = Fixture(workspace)
    case.update(model_requests=fixture.requests, fixture_errors=fixture.errors, stderr=[])
    with loopback(fixture) as endpoint:
        try:
            write_config(home, endpoint)
            discovery = {"stderr": []}
            with AppServer(exe, workspace, env, discovery) as app:
                case["untrusted"] = app.call("hooks/list", {"cwds": [str(workspace)]})["data"]
                if mutate:
                    thread = app.thread(workspace)
                    app.completed(thread, app.prompt(thread, "AGWF_P0_TRUST_NEGATIVE"))
            case["untrusted_ran"] = bool(read_hooks(log))
            case["stderr"].extend(discovery["stderr"])
            trust = [
                (entry["key"], entry["currentHash"])
                for group in case["untrusted"] for entry in group.get("hooks", [group])
                if entry.get("sourcePath", entry.get("source_path"))
                and Path(entry.get("sourcePath", entry.get("source_path"))) == hook_path
            ]
            if len(trust) != len(hook_events):
                raise RuntimeError(f"Expected {len(hook_events)} isolated hooks, found {len(trust)}")
            write_config(home, endpoint, trust)
            with AppServer(exe, workspace, env, case) as app:
                case["trusted"] = app.call("hooks/list", {"cwds": [str(workspace)]})["data"]
                case["result"] = run(app, fixture, workspace)
            case["trusted_hook_count"] = len(read_hooks(log))
            if mutate:
                previous = hashlib.sha256(script.read_bytes()).hexdigest()
                with script.open("a", encoding="utf-8") as stream:
                    stream.write("\n# same command, different script bytes\n")
                case["script_hashes"] = [previous, hashlib.sha256(script.read_bytes()).hexdigest()]
                for label in ("script_changed", "definition_changed"):
                    if label == "definition_changed":
                        definition = handlers[hook_events[0]][0]["hooks"][0]
                        definition["commandWindows"] += " "
                        save_json(hook_path, {"hooks": handlers})
                    sample = {"stderr": []}
                    case[label] = sample
                    before = len(read_hooks(log))
                    with AppServer(exe, workspace, env, sample) as app:
                        sample["listed"] = app.call("hooks/list", {"cwds": [str(workspace)]})["data"]
                        thread = app.thread(workspace)
                        app.completed(thread, app.prompt(thread, "AGWF_P0_TRUST_" + label))
                    sample["invocations"] = len(read_hooks(log)) - before
        finally:
            case["hooks"] = read_hooks(log)
            case["rollouts"] = rollout_evidence(home)
            case["fixture_files"] = {
                name: (workspace / name).read_text(encoding="utf-8")
                for name in ("patch.txt", "exec.txt", "child.txt") if (workspace / name).is_file()
            }


def turns(count, prompt):
    def run(app, _fixture, workspace):
        thread = app.thread(workspace)
        results = []
        for _ in range(count):
            turn = app.prompt(thread, prompt)
            results.append(app.completed(thread, turn))
        return results
    return run


def protected_fingerprints(home):
    # Active databases and app logs are owned by the live Desktop, which stays running.
    result = {}
    for name in ("config.toml", "hooks.json", "workflow-releases/active-line.json"):
        path = home / name
        result[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return result


def sample_stats(case):
    samples = []
    for entry in case.get("rpc_events", []):
        run = entry.get("params", {}).get("run", {})
        if (entry["method"] == "hook/completed" and run.get("status") == "completed"
                and run.get("eventName") == "userPromptSubmit"):
            samples.append(run["durationMs"])
    samples.sort()
    result = {"samples_ms": samples}
    if samples:
        for label, percentile in (("p50_ms", 0.50), ("p95_ms", 0.95)):
            result[label] = samples[math.ceil(len(samples) * percentile) - 1]
    return result


def goal_result(case):
    result = case.get("result", {})
    thread = result.get("thread")
    initial = result.get("initial_turn")
    hooks = case.get("hooks", [])
    stops = [row for row in events_for(hooks, "Stop") if row["payload"].get("turn_id") == initial]
    timeline = case.get("rollouts", {}).get(thread, {}).get("turn_boundaries", [])
    goal_turns = [
        row["payload"]["turn_id"] for row in timeline
        if row["payload"].get("turn_attribution", {}).get("turn_trigger") == "goal"
    ]
    automatic = [row for row in case.get("rpc_events", []) if row["method"] == "turn/started"
                 and row["params"].get("threadId") == thread
                 and row["params"]["turn"]["id"] in goal_turns]
    outcome = {"automatic_turns": goal_turns, "window_ms": 4500}
    if stops and automatic:
        first_start = automatic[0]["at_ns"]
        stop = stops[0]
        outcome.update(
            stop_duration_ms=(stop["ended_ns"] - stop["started_ns"]) / 1e6,
            automatic_start_ms=(first_start - stop["started_ns"]) / 1e6,
            starts_before_stop_exits=first_start < stop["ended_ns"],
            automatic_user_prompt_submit=any(
                row["payload"].get("turn_id") in goal_turns
                for row in events_for(hooks, "UserPromptSubmit")
            ),
        )
    return outcome


def observations(cases):
    main = cases["tools"]
    hooks = main.get("hooks", [])
    records = main.get("model_requests", [])
    pre = [item["payload"] for item in events_for(hooks, "PreToolUse")]
    post = [item["payload"] for item in events_for(hooks, "PostToolUse")]
    child = [record for record in records if record["role"] == "child"]
    agents = {}
    for event in ("SubagentStart", "SubagentStop"):
        agents[event] = [sorted(row["payload"]) for row in events_for(hooks, event)]
    stop = cases["stop"]
    stop_data = [item["payload"] for item in events_for(stop.get("hooks", []), "Stop")]
    direct = sample_stats(cases["direct"])
    direct["launches"] = sorted({row["launch"] for row in cases["direct"].get("hooks", [])})
    ps = sample_stats(cases["powershell"])
    trusts = cases["direct"]
    tool_outputs = json_text([row["outputs"] for row in records])
    return {
        "P0-1": {
            "root_tool_names": sorted({row.get("tool_name", "") for row in pre if not row.get("agent_id")}),
            "children_with_agent_id": [row for row in pre if row.get("agent_id")],
            "child_tool_requested": any(row["reply"]["type"] == "function_call" for row in child),
            "write_stdin_reached_process": any(
                row["reply"].get("name") == "write_stdin" for row in records
            ) and "AGWF_P0_STDIN" in tool_outputs,
            "fixture_files": main.get("fixture_files", {}),
        },
        "P0-2": {
            "model_received_additionalContext": any(row["has_post_context"] for row in records),
            "tool_output_available": any("tool_output" in row for row in post),
            "observed_keys": sorted(set.union(set(), *(set(row) for row in post))),
        },
        "P0-3": agents,
        "P0-4": {
            "child_requests": [(row["thread_id"], row["reply"]) for row in child],
            "child_start_count": len(agents["SubagentStart"]),
            "child_stop_count": len(agents["SubagentStop"]),
            "r2_finished": any("AGWF_P0_R2_DONE" in json_text(row["reply"]) for row in child),
            "stop_messages": [row["payload"].get("last_assistant_message")
                              for row in events_for(hooks, "SubagentStop")],
        },
        "P0-5": {
            "reason_reached_model": any(row["has_stop_reason"] for row in stop.get("model_requests", [])),
            "fields_by_invocation": [sorted(row) for row in stop_data],
            "stop_hook_active": [row.get("stop_hook_active") for row in stop_data],
        },
        "P0-6": {
            "baseline": goal_result(cases["goal-baseline"]),
            "delayed": goal_result(cases["goal-delay"]),
            "pre_model_control_request_count": len(cases["pre-model-control"].get("model_requests", [])),
            "pre_model_control_hooks": len(cases["pre-model-control"].get("hooks", [])),
        },
        "P0-7": {
            "direct": direct, "encoded_powershell": ps, "untrusted_ran": trusts.get("untrusted_ran"),
            "after_script_change": trusts.get("script_changed", {}).get("invocations"),
            "after_definition_change": trusts.get("definition_changed", {}).get("invocations"),
        },
    }


def verify_observations(cases, obs, samples):
    pre, post, agents, followup, stop, goal, timing = (obs[f"P0-{i}"] for i in range(1, 8))
    files = pre["fixture_files"]
    checks = {
        "P0-1": all(files.get(name, "").strip() == marker for name, marker in (
            ("patch.txt", "AGWF_P0_PATCH"), ("exec.txt", "AGWF_P0_EXEC"),
            ("child.txt", "AGWF_P0_CHILD_WRITE"),
        )) and pre["write_stdin_reached_process"] and pre["child_tool_requested"],
        "P0-2": bool(post["observed_keys"] and cases["tools"]["model_requests"]),
        "P0-3": bool(agents["SubagentStart"] and agents["SubagentStop"]),
        "P0-4": len(followup["child_requests"]) >= 2 and bool(followup["stop_messages"]),
        "P0-5": bool(stop["fields_by_invocation"]),
        "P0-6": all("starts_before_stop_exits" in goal[name] for name in ("baseline", "delayed"))
        and goal["delayed"].get("stop_duration_ms", 0) >= 2950 and goal["pre_model_control_hooks"] >= 1,
        "P0-7": all(len(timing[name]["samples_ms"]) == samples
                    for name in ("direct", "encoded_powershell"))
        and timing["direct"]["launches"] == ["commandWindows"]
        and timing["untrusted_ran"] is False
        and timing["after_definition_change"] == 0 and timing["after_script_change"] in {0, 1},
    }
    return [f"{name} — zorunlu ölçüm kanıtı eksik" for name, passes in checks.items() if not passes]


def summary(version, obs, problems, protected):
    pre, post, agents, followup, stop, goal, timings = (obs[f"P0-{i}"] for i in range(1, 8))
    fast, slow = timings["direct"], timings["encoded_powershell"]
    delayed = goal["delayed"]
    model_control = "istek gönderildi" if goal["pre_model_control_request_count"] else "istek gözlenmedi"
    tool_names = pre["root_tool_names"]
    pre_route = (
        "Yama ve Bash izinlerini PreToolUse üzerinden uygula."
        if {"apply_patch", "Bash"}.issubset(tool_names)
        else "Yama ve Bash için yakalanmayan yazmaları PostToolUse, Stop ve complete sırasında denetle."
    )
    if pre["write_stdin_reached_process"] and "write_stdin" not in tool_names:
        pre_route += " write_stdin için Stop ve complete sırasında çalışma ağacı farkını denetle."
    if pre["children_with_agent_id"]:
        pre_route += " Çocuk Bash olaylarında agent_id üzerinden yazma sahipliğini uygula."
    post_route = (
        "Yükseltme uyarısını additionalContext ile gönder. Çıktıyı tool_response alanından oku."
        if post["model_received_additionalContext"] and "tool_response" in post["observed_keys"]
        else "Görünür bağlam doğrulanmadıysa kalıcı uyarıyı sonraki uygun olayda göster."
    )
    followup_route = (
        "Tamamlanmış ajanı yeniden kullan. İkinci bitişi aynı agent_id ve yeni turn_id ile eşle."
        if followup["stop_messages"] == ["AGWF_P0_R1_DONE", "AGWF_P0_R2_DONE"]
        else "Yeniden kullanım varsa rollout turu ve çıktı farkını doğrula. Aksi halde taze R2 ajanları kullan."
    )
    goal_route = (
        "Goal otomatik turunu rollout turn_trigger ile tanı. Bu çalışma zamanında senkron Stop yolunu kullan."
        if delayed.get("starts_before_stop_exits") is False
        else "Goal otomatik turunu rollout turn_trigger ile tanı. Yarış için kurulu sürümde çalışan bir engelleme yolu doğrula."
    )
    if goal["pre_model_control_request_count"]:
        goal_route += " PreModelRequest continue=false model isteğini engellemedi."
    routes = [
        ("P0-1", f"Üst araç adları {', '.join(pre['root_tool_names']) or '—'}. "
         f"Kimlikli çocuk PreToolUse kaydı {len(pre['children_with_agent_id'])}. "
         f"write_stdin verisi sürece ulaştı={pre['write_stdin_reached_process']}.", pre_route),
        ("P0-2", f"Model isteğinde additionalContext={post['model_received_additionalContext']}. "
         f"tool_output alanı={post['tool_output_available']}.",
         post_route),
        ("P0-3", f"SubagentStart={len(agents['SubagentStart'])}, SubagentStop={len(agents['SubagentStop'])}.",
         "Eksik görev kimliği veya yolu için çocuk rollout dosyasının ilk session_meta satırına bak."),
        ("P0-4", f"R2 yanıtı={followup['r2_finished']}, start={followup['child_start_count']}, "
         f"stop={followup['child_stop_count']}.",
         followup_route),
        ("P0-5", f"Stop gerekçesi modelde={stop['reason_reached_model']}. "
         f"stop_hook_active geçişi={stop['stop_hook_active']}.",
         "Blok destekleniyorsa parmak izi başına bir kez kullan. Son mesaj alanı yoksa rollout'a dön. "
         "Blok çalışmazsa bir sonraki turda bildir ve complete kapısını koru."),
        ("P0-6", f"Gecikmeli otomatik başlangıç {delayed.get('automatic_start_ms', '—')} ms. "
         f"Stop sürerken başladı={delayed.get('starts_before_stop_exits', '—')}. "
         f"Otomatik UserPromptSubmit={delayed.get('automatic_user_prompt_submit', '—')}. "
         f"PreModelRequest continue=false, {model_control}.",
         goal_route),
        ("P0-7", f"Doğrudan p50/p95 {fast.get('p50_ms', '—')}/{fast.get('p95_ms', '—')} ms. "
         f"PowerShell {slow.get('p50_ms', '—')}/{slow.get('p95_ms', '—')} ms. "
         f"Betik düzenleme sonrası {timings['after_script_change']}, tanım düzenleme sonrası "
         f"{timings['after_definition_change']} çağrı.",
         "Doğrudan commandWindows yolunu kullan. Ölçülen p95 ile 50 ms bütçesini karşılaştır. "
         "Bu hooks.json tanımının güveni, sabit komuttaki betik düzenlemesinden sonra devam etti."),
    ]
    lines = [
        "# AGWF v2.0 Faz 0 probu", "",
        f"`{version}`, geçici Windows çalışma alanı ve yerel Responses sunucusuyla sınandı. "
        "Sunucu, belirli araçları ve yanıtları senaryo gereği gönderdi. Hook yürütme, "
        "araç sonuçları, güven ve Goal zamanlaması kurulu çalışma zamanından kaydedildi.", "",
        f"Canlı yapılandırma parmak izleri eşleşti: **{protected}**. "
        "Sunucu ve hook süreçleri ayrı, geçici bir kullanıcı profili ve CODEX_HOME kullandı.", "",
        "| Prob | Gözlem | Faz 2 kararı |", "| --- | --- | --- |",
    ]
    lines.extend(f"| {key} | {finding} | {route} |" for key, finding, route in routes)
    lines.extend([
        "", "Gecikmeler app-server hook durationMs alanından, yüzdelikler sıralı örneklerde "
        "en yakın üst sıra yöntemiyle hesaplandı. Ölçüm hook altyapısını ve sürecin başlatılmasını içerir.",
    ])
    if problems:
        lines.extend(["", "## Tamamlanamayan ölçümler", ""])
        lines.extend(f"- {problem}" for problem in problems)
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--case", action="append", help="Limit cases when diagnosing the fixture")
    args = parser.parse_args()
    if os.name != "nt" or args.samples < 1:
        parser.error("Windows and at least one timing sample are required")
    live_home = Path.home() / ".codex"
    output = args.output_dir.resolve()
    repo = Path(__file__).resolve().parents[2]
    if output not in (repo / "reports" / "agwf-v2-phase0-probe",) and output.is_relative_to(live_home):
        parser.error("The live Codex home is excluded from probe output")
    before = protected_fingerprints(live_home)
    cases = {}
    problems = []
    cases_to_run = (
        ("tools", EVENTS, turns(1, "AGWF_P0_TOOLS"), False),
        ("stop", ("Stop",), turns(1, "AGWF_P0_STOP"), False),
        ("goal-baseline", EVENTS, native_goal_measurement, False),
        ("goal-delay", EVENTS, native_goal_measurement, False),
        ("pre-model-control", ("PreModelRequest",), turns(1, "AGWF_P0_PRE_MODEL"), False),
        ("direct", ("UserPromptSubmit",), turns(args.samples, "AGWF_P0_TIMINGS"), True),
        ("powershell", ("UserPromptSubmit",), turns(args.samples, "AGWF_P0_TIMINGS"), False),
    )
    # The Windows runner can prohibit capability grants under the OS Temp tree.
    with tempfile.TemporaryDirectory(prefix="agwf-v2-phase0-",
                                     dir=os.environ.get("LOCALAPPDATA")) as temp:
        root = Path(temp).resolve()
        if root.is_relative_to(live_home):
            raise RuntimeError("Temporary directory resolved inside the live Codex home")
        env = isolated_env(root)
        exe = executable()
        version = subprocess.check_output([exe, "--version"], env=env, cwd=root,
                                          encoding="utf-8", timeout=10).strip()
        match = re.search(r"(\d+)\.(\d+)\.(\d+)", version)
        if not match or tuple(map(int, match.groups())) < (0, 173, 0):
            raise RuntimeError(f"Codex 0.173+ is required, got {version}")
        for name, hook_events, run, mutate in cases_to_run:
            case = cases[name] = {}
            if args.case and name not in args.case:
                continue
            print(f"Measuring {name}", flush=True)
            try:
                launch_case(exe, root / name, case, name, hook_events, run, mutate)
            except (RuntimeError, TimeoutError, OSError, ValueError, KeyError) as error:
                case["error"] = str(error)
                problems.append(f"{name} — {error}")
            problems.extend(f"{name} — {error}" for error in case.get("fixture_errors", []))
    after = protected_fingerprints(live_home)
    obs = observations(cases)
    if not args.case and not problems:
        problems.extend(verify_observations(cases, obs, args.samples))
    output.mkdir(exist_ok=True, parents=True)
    save_json(output / "probe-results.json", {
        "version": version, "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "live_config_unchanged": before == after, "live_configuration": {"before": before, "after": after},
        "observations": obs, "cases": cases, "errors": problems, "selected_cases": args.case,
    })
    (output / "SUMMARY.md").write_text(summary(version, obs, problems, before == after), encoding="utf-8")
    return 2 if problems or before != after else 0


if __name__ == "__main__":
    raise SystemExit(main())
