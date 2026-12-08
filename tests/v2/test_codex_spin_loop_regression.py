from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from adapters.codex.goal_bridge import CodexGoalBridge, OwnerWebSocket, read_native_goal
from adapters.codex.install_hooks import install_hooks
from agwf_core.process import OwnedProcess
from agwf_core.store import Store
from tooling.probes import phase0_codex_hook_probe as phase0

from test_codex_hooks_and_escalation import HookCase, uuid


class NativeFixture:
    def __init__(self, home, thread):
        self.database = home / "goals_1.sqlite"
        self.thread, self.calls = thread, []
        self.created = int(time.time())
        with sqlite3.connect(self.database) as connection:
            connection.execute("CREATE TABLE thread_goals (thread_id TEXT PRIMARY KEY, goal_id TEXT,"
                               "created_at_ms INTEGER, objective TEXT, status TEXT)")
            connection.execute("INSERT INTO thread_goals VALUES (?, ?, ?, ?, ?)",
                               (self.thread, uuid(), self.created * 1000, "Native fixture", "active"))
        connection.close()

    @contextmanager
    def connect(self):
        yield self

    def call(self, method, params):
        self.calls.append((method, params))
        if params["threadId"] != self.thread:
            raise AssertionError("wrong thread")
        if method == "thread/read":
            return {"thread": {"id": self.thread, "status": {"type": "active"}}}
        if method == "thread/goal/set":
            assert params["status"] == "paused" and params["origin"] == "automatic"
            with sqlite3.connect(self.database) as store:
                store.execute("UPDATE thread_goals SET status='paused' WHERE thread_id=?", (self.thread,))
            store.close()
        elif method != "thread/goal/get":
            raise AssertionError(method)
        current = read_native_goal(self.database.parent, self.thread)
        return {"goal": {"threadId": self.thread, "createdAt": self.created,
                         "objective": current.objective, "status": current.status}}


class SpinRegressionTests(HookCase):
    def test_31_observed_goal_stop_payloads_only_pause_once(self):
        native = NativeFixture(self.home, self.session)
        bridge = CodexGoalBridge(self.home, owner=native.connect, thread_id=self.session)
        self.make_hooks(bridge=bridge)
        self.engine.start("fast", "Wait for human", run_id=self.session)
        transcript = self.rollout()
        stops = []
        for _ in range(31):
            turn = uuid()
            self.append_turn(transcript, turn, "goal")
            stops.append(self.event("Stop", turn_id=turn, transcript_path=str(transcript),
                                    last_assistant_message="Waiting", stop_hook_active=False))
        self.assertEqual(stops, [{}] * 31)
        state = self.engine.status(self.session)
        self.assertTrue(state["spin"]["tripped"])
        self.assertTrue(state["goal_pause_confirmed"])
        self.assertEqual(state["hold_reason"], "user_decision")
        self.assertEqual(state["checkpoint"]["label"], "awaiting_user_decision")
        self.assertEqual([method for method, _ in native.calls],
                         ["thread/read", "thread/goal/get", "thread/goal/set", "thread/goal/get"])
        self.assertFalse(self.engine.resume(self.session, "quota_reset").allowed)
        self.assertEqual(bridge.status(self.session), "paused")


_DRIVER = """
import json, pathlib, sys
root = pathlib.Path(__file__).resolve().parent
try:
    configuration = json.loads((root / "driver.json").read_bytes())
    sys.path.insert(0, configuration["repo"])
    from adapters.codex.goal_bridge import CodexGoalBridge, OwnerWebSocket
    from adapters.codex.hooks import CodexHooks
    from adapters.codex.policy import CodexPolicy
    from adapters.codex.workspace_diff import WorkspaceDiff
    from agwf_core.engine import AgwfEngine
    home = root / "home"
    event = json.load(sys.stdin)
    thread = event["session_id"]
    project = root / "workspace"
    owner = lambda: OwnerWebSocket(configuration["url"], (root / "ws-token").read_text(), timeout=3)
    bridge = CodexGoalBridge(home, owner=owner, thread_id=thread)
    diff = WorkspaceDiff(project, baseline=root / "baseline.json")
    engine = AgwfEngine(project, root / "state", goal_bridge=bridge, workspace_diff=diff,
                        policy=CodexPolicy())
    hooks = CodexHooks(engine, thread, home=home, workspace=diff, bridge=bridge)
    print(json.dumps(hooks.dispatch(event)))
except Exception:
    import traceback
    with (root / "hook-error.txt").open("a", encoding="utf-8") as stream:
        traceback.print_exc(file=stream)
    raise
"""


@contextmanager
def native_owner(exe, root, env, port, token_file, *, client=OwnerWebSocket):
    url = f"ws://127.0.0.1:{port}"
    args = [exe, "app-server", "--listen", url, "--ws-auth", "capability-token",
            "--ws-token-file", str(token_file)]
    with OwnedProcess(args, env=env, cwd=root / "workspace",
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        def ready():
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    return True
            except OSError:
                return False
        process.verify(ready, timeout=7)
        yield lambda: client(url, env["AGWF_TEST_TOKEN"], timeout=5)


@unittest.skipUnless(os.name == "nt" and os.environ.get("CODEX_APP_RUNTIME_CLI_PATH"),
                     "requires Windows Desktop Codex")
class ActualCodexSpinTests(unittest.TestCase):
    def test_synchronous_stop_pauses_the_actual_loopback_owner_before_an_extra_goal_turn(self):
        with tempfile.TemporaryDirectory(prefix="agwf-v2-native-", dir=os.environ["LOCALAPPDATA"]) as temp:
            root = Path(temp)
            env = phase0.isolated_env(root)
            home, work = root / "home", root / "workspace"
            work.mkdir()
            (work / "marker.txt").write_text("Read-only fixture", encoding="utf-8")
            script = root / "hook.py"
            script.write_text(_DRIVER, encoding="utf-8")
            token_file = root / "ws-token"
            secret = secrets.token_urlsafe(32)
            token_file.write_text(secret, encoding="ascii")
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            phase0.save_json(root / "driver.json", {"repo": str(Path(__file__).resolve().parents[2]),
                                                   "url": f"ws://127.0.0.1:{port}"})
            env["AGWF_TEST_TOKEN"] = secret
            exe = phase0.executable()
            class SpinModel(phase0.Fixture):
                def choose(self, body, headers, record):
                    response = super().choose(body, headers, record)
                    if record["role"] == "goal" and record["step"] == 1:
                        target = str(work / "marker.txt").replace("'", "''")
                        return self.shell(body, f"Get-Content -LiteralPath '{target}'")
                    return response
            fixture = SpinModel(work)
            with phase0.loopback(fixture) as endpoint:
                phase0.write_config(home, endpoint)
                install_hooks(home, Path(sys.executable), script)
                with native_owner(exe, root, env, port, token_file) as owner, owner() as rpc:
                    listing = rpc.call("hooks/list", {"cwds": [str(work)]})["data"]
                    trust = [(row["key"], row["currentHash"])
                             for group in listing for row in group.get("hooks", [group])]
                    self.assertEqual(len(trust), 7, listing)
                phase0.write_config(home, endpoint, trust)
                with native_owner(exe, root, env, port, token_file) as owner, owner() as rpc:
                    thread = rpc.call("thread/start", {"cwd": str(work), "sandbox": "workspace-write",
                                                     "approvalPolicy": "never"})["thread"]["id"]
                    rpc.call("turn/start", {"threadId": thread, "input": [
                        {"type": "text", "text": "AGWF_P0_GOAL seed", "text_elements": []},
                    ]})
                    with fixture.condition:
                        self.assertTrue(fixture.condition.wait_for(
                            lambda: any(item["thread_id"] == thread for item in fixture.requests), timeout=12,
                        ))
                        release = fixture.goal_release.setdefault(thread, threading.Event())
                    try:
                        rpc.call("thread/goal/set", {"threadId": thread, "objective": phase0.NATIVE_GOAL,
                                                    "status": "active", "origin": "user", "tokenBudget": 5000})
                    finally:
                        release.set()
                    error_file = root / "hook-error.txt"
                    deadline = time.monotonic() + 25
                    while time.monotonic() < deadline:
                        if error_file.exists():
                            self.fail(error_file.read_text(encoding="utf-8"))
                        current = read_native_goal(home, thread)
                        if current and current.status == "paused":
                            break
                        time.sleep(0.05)
                    current = rpc.call("thread/goal/get", {"threadId": thread})["goal"]
                    if current["status"] != "paused":
                        try:
                            state = Store(root / "state" / "state.sqlite").run(thread)
                        except KeyError:
                            state = {}
                        self.fail(f"Native Goal status={current['status']}; "
                                  f"model requests={len(fixture.requests)}; core mode={state.get('mode')}; "
                                  f"spin={state.get('spin')}; state={state.get('status')}")
                    time.sleep(4.5)
                    self.assertFalse(error_file.exists(), error_file.read_text(encoding="utf-8")
                                     if error_file.exists() else "")
                    snapshot = phase0.rollout_evidence(home)
                    turns = [row for row in snapshot[thread]["turn_boundaries"]
                             if row["payload"]["type"] == "task_started"
                             and row["payload"].get("turn_attribution", {}).get("turn_trigger") == "goal"]
                    self.assertEqual(len(turns), 2)
                    ledger = Store(root / "state" / "state.sqlite").run(thread)
                    self.assertEqual(ledger["hold_reason"], "user_decision")
                    self.assertTrue(ledger["goal_pause_confirmed"])
