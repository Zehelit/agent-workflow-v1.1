import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import time
import unittest

from adapters.codex.hooks import native_task_name, parse_agent_list
from adapters.codex.goal_bridge import OwnerWebSocket
from adapters.codex.install_hooks import install_hooks
from adapters.codex.policy import CodexPolicy
from adapters.codex.workspace_diff import WorkspaceDiff
from agwf_core.engine import AgwfEngine
from tooling.probes import phase0_codex_hook_probe as phase0

from test_codex_hooks_and_escalation import HookCase, model_for, quota, uuid
from test_codex_spin_loop_regression import _DRIVER, native_owner


class DebateDeliveryTests(HookCase):
    def _position(self, slot):
        self.assertEqual(self.tool("PreToolUse", "collaborationspawn_agent", {
            "task_name": slot, "fork_turns": "none",
            **model_for(self.engine.status(self.session)["debate_roles"][slot]),
        }), {})
        agent, turn = uuid(), uuid()
        transcript = self.rollout(agent, agent_path="/root/" + slot)
        self.event("SubagentStart", agent_id=agent, turn_id=turn, transcript_path=str(transcript))
        self.event("SubagentStop", agent_id=agent, turn_id=turn, last_assistant_message="R1 position")
        return agent, turn

    def test_three_agents_reuse_without_second_start_for_both_slot_limits(self):
        for limit, expected in ((4, (3,)), (3, (2, 1))):
            with self.subTest(limit=limit):
                self.session = uuid()
                self.make_hooks()
                self.engine.start("debate", "Compare", run_id=self.session, slot_limit=limit)
                agents = {}
                for amount in expected:
                    wave = self.engine.debate_wave(self.session)
                    self.assertEqual(len(wave), amount)
                    for slot in wave:
                        agents[slot] = self._position(slot)
                self.assertTrue(self.engine.debate_mid_gate(self.session, "Summary of the three positions").allowed)
                for amount in expected:
                    wave = self.engine.debate_wave(self.session)
                    self.assertEqual(len(wave), amount)
                    for slot in wave:
                        target = "/root/" + slot
                        self.assertTrue(self.denied(self.tool(
                            "PreToolUse", "collaborationsend_message", {"target": target, "message": "Critique"},
                        )))
                        item = {"target": target, "message": "Give a critique"}
                        self.assertEqual(self.tool("PreToolUse", "collaborationfollowup_task", item), {})
                        self.tool("PostToolUse", "collaborationfollowup_task", item, tool_response="")
                        self.assertTrue(self.denied(self.tool("PreToolUse", "collaborationfollowup_task", item)))
                        agent, r1 = agents[slot]
                        r2 = uuid()
                        self.assertNotEqual(r1, r2)
                        self.event("SubagentStop", agent_id=agent, turn_id=r2, last_assistant_message="R2 critique")
                self.assertEqual(self.engine.complete(self.session, "Türkçe sentez")["exit_code"], 0)
                with self.engine.store.transaction() as tx:
                    rows = self.engine.store.records("subagent_events", self.session, tx).values()
                self.assertEqual(sum(row["kind"] == "start" for row in rows), 3)
                self.assertEqual(sum(row["kind"] == "stop" for row in rows), 6)

    def test_missing_round_blocks_once_for_new_turn_and_complete_exits_two(self):
        self.engine.start("debate", "Compare", run_id=self.session)
        slots = self.engine.debate_wave(self.session)
        for slot in slots[:-1]:
            self._position(slot)
        initial = self.event("Stop", last_assistant_message="Terminé.", stop_hook_active=False)
        self.assertEqual(initial["decision"], "block")
        self.assertIn("R1/position-3", initial["reason"])
        self.assertEqual(self.event("Stop", last_assistant_message="Done", stop_hook_active=False), {})
        complete = self.engine.complete(self.session, "Done")
        self.assertEqual(complete["exit_code"], 2)
        self.assertTrue(complete["message"].startswith("INCOMPLETE_DELIVERY:"))

    def test_agent_list_rejects_duplicate_tasks(self):
        rows = '[{"task_name":"/root/a","status":"completed"}]'
        self.assertEqual(parse_agent_list('{"agents":' + rows + '}')["/root/a"]["status"], "completed")
        with self.assertRaises(ValueError):
            parse_agent_list({"agents": [{"task_name": "/root/a"}, {"task_name": "/root/a"}]})


class DebateModel(phase0.Fixture):
    def __init__(self, project):
        super().__init__(project)
        self.parent = None
        self.engine = None
        self.issued = {"R1": set(), "R2": set()}
        self.child_actors = {}

    def choose(self, body, headers, record):
        metadata = json.loads(body.get("client_metadata", {}).get("x-codex-turn-metadata", "{}"))
        actor = metadata.get("thread_id") or headers.get("thread-id") or headers.get("session_id")
        source = json.dumps(body.get("input", []))
        role = "parent" if actor == self.parent else "child"
        number = self.steps[actor]
        self.steps[actor] += 1
        record.update(role=role, step=number, thread_id=actor,
                      outputs=[item.get("output") for item in body.get("input", [])
                               if item.get("type", "").endswith("_output")][-3:])
        if role == "child":
            if "AGWF_NATIVE_R2" in source:
                self.child_actors.setdefault(actor, []).append("R2")
                return phase0.message_item("Native critique")
            if "AGWF_NATIVE_R1" in source:
                self.child_actors.setdefault(actor, []).append("R1")
                return phase0.message_item("Native position")
            raise ValueError("unexpected native child prompt")
        state = self.engine.status(self.parent)
        debate = state["debate"]
        stage = debate["stage"]
        if stage == "DEBATE_INIT":
            self.engine.debate_wave(self.parent)
            stage = "R1_POSITIONS"
        if stage == "MID_GATE":
            self.engine.debate_mid_gate(self.parent, "Independent position summary")
            stage = "R2_CRITIQUE"
        if stage == "R3_SYNTHESIS":
            return phase0.message_item("Türkçe sentez")
        if stage not in {"R1_POSITIONS", "R2_CRITIQUE"}:
            raise ValueError(f"unexpected debate stage: {stage}")
        round_name = "R1" if stage == "R1_POSITIONS" else "R2"
        self.engine.debate_wave(self.parent)
        planned = self.engine.status(self.parent)["debate"]["dispatched"]
        candidates = sorted(set(planned) - self.issued[round_name])
        if candidates:
            slot = candidates[0]
            self.issued[round_name].add(slot)
            if round_name == "R1":
                args = {"task_name": native_task_name(slot), "message": "AGWF_NATIVE_R1", "fork_turns": "none",
                        **model_for(state["debate_roles"][slot])}
                return phase0.tool_item("spawn_agent", args, "collaboration")
            return phase0.tool_item("followup_task", {"target": "/root/" + native_task_name(slot),
                                                     "message": "AGWF_NATIVE_R2"},
                                    "collaboration")
        return phase0.tool_item("wait_agent", {"timeout_ms": 5000}, "collaboration")


class ObservedOwner(OwnerWebSocket):
    def __enter__(self):
        self.hook_ms = []
        self.completed = set()
        return super().__enter__()

    def _receive(self):
        value = super()._receive()
        if value.get("method") == "hook/completed":
            run = value.get("params", {}).get("run", {})
            if run.get("eventName") == "preToolUse" and isinstance(run.get("durationMs"), int):
                self.hook_ms.append(run["durationMs"])
        elif value.get("method") == "turn/completed":
            self.completed.add(value["params"]["turn"]["id"])
        return value


@unittest.skipUnless(os.name == "nt" and os.environ.get("CODEX_APP_RUNTIME_CLI_PATH"),
                     "requires real Windows app-server and native workers")
class NativeDebateTests(unittest.TestCase):
    def test_three_real_workers_complete_two_rounds_in_the_same_native_sessions(self):
        with tempfile.TemporaryDirectory(prefix="agwf-v2-debate-", dir=os.environ["LOCALAPPDATA"]) as temp:
            root = Path(temp)
            env = phase0.isolated_env(root)
            home, work = root / "home", root / "workspace"
            work.mkdir()
            driver = root / "hook.py"
            driver.write_text(_DRIVER, encoding="utf-8")
            token_file = root / "ws-token"
            token = secrets.token_urlsafe(32)
            token_file.write_text(token, encoding="ascii")
            env["AGWF_TEST_TOKEN"] = token
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            phase0.save_json(root / "driver.json", {"repo": str(Path(__file__).resolve().parents[2]),
                                                  "url": f"ws://127.0.0.1:{port}"})
            exe = phase0.executable()
            fixture = DebateModel(work)
            with phase0.loopback(fixture) as endpoint:
                def configure(trust=()):
                    phase0.write_config(home, endpoint, trust)
                    catalog = home / "fixture-models.json"
                    data = json.loads(catalog.read_bytes())
                    base = data["models"][0]
                    researcher, architect = model_for("researcher"), model_for("architect")
                    data["models"].append({**base, "slug": researcher["model"],
                                           "default_reasoning_level": researcher["reasoning_effort"],
                                           "supported_reasoning_levels": [
                                               {"effort": option["reasoning_effort"], "description": "Fixture"}
                                               for option in (researcher, architect)
                                           ]})
                    phase0.save_json(catalog, data)
                configure()
                install_hooks(home, Path(sys.executable), driver)
                with native_owner(exe, root, env, port, token_file) as owner, owner() as rpc:
                    listed = rpc.call("hooks/list", {"cwds": [str(work)]})["data"]
                    trust = [(row["key"], row["currentHash"])
                             for group in listed for row in group.get("hooks", [group])]
                configure(trust)
                with native_owner(exe, root, env, port, token_file, client=ObservedOwner) as owner, owner() as rpc:
                    engine = AgwfEngine(work, root / "state", usage_provider=quota, policy=CodexPolicy(),
                                        workspace_diff=WorkspaceDiff(work, baseline=root / "baseline.json"))
                    try:
                        thread = rpc.call("thread/start", {"cwd": str(work), "sandbox": "workspace-write",
                                                          "approvalPolicy": "never"})["thread"]["id"]
                        fixture.parent, fixture.engine = thread, engine
                        engine.start("debate", "Compare positions", run_id=thread, slot_limit=3)
                        rpc.call("turn/start", {"threadId": thread, "input": [
                            {"type": "text", "text": "AGWF native debate fixture", "text_elements": []},
                        ]})
                        deadline = time.monotonic() + 55
                        error = root / "hook-error.txt"
                        while time.monotonic() < deadline:
                            if error.exists():
                                self.fail(error.read_text(encoding="utf-8"))
                            if fixture.errors:
                                self.fail(str(fixture.errors))
                            state = engine.status(thread)
                            if state["debate"]["stage"] == "R3_SYNTHESIS":
                                break
                            time.sleep(0.10)
                        else:
                            self.fail(f"debate stalled in {state['debate']['stage']}; "
                                      f"issued={fixture.issued}; children={fixture.child_actors}; "
                                      f"first tool replies={[row['outputs'] for row in fixture.requests[:8]]}")
                        self.assertEqual(engine.complete(thread, "Türkçe sentez")["exit_code"], 0)
                        self.assertEqual(len(fixture.child_actors), 3)
                        self.assertTrue(all(rounds == ["R1", "R2"]
                                            for rounds in fixture.child_actors.values()))
                        with engine.store.transaction() as tx:
                            events = list(engine.store.records("subagent_events", thread, tx).values())
                        self.assertEqual(sum(item["kind"] == "start" for item in events), 3)
                        self.assertEqual(sum(item["kind"] == "stop" for item in events), 6)
                        rpc.call("hooks/list", {"cwds": [str(work)]})
                        if rpc.hook_ms:
                            print(f"CODEX_PRETOOL_NATIVE_MS samples={rpc.hook_ms}")
                    finally:
                        engine.close()

    def test_measure_warm_native_pretool_with_an_empty_direct_python_hook(self):
        with tempfile.TemporaryDirectory(prefix="agwf-v2-timing-", dir=os.environ["LOCALAPPDATA"]) as temp:
            root = Path(temp)
            env = phase0.isolated_env(root)
            home, work = root / "home", root / "workspace"
            work.mkdir()
            driver = root / "noop.py"
            driver.write_text("print('{}')\n", encoding="utf-8")
            token = secrets.token_urlsafe(32)
            token_file = root / "ws-token"
            token_file.write_text(token, encoding="ascii")
            env["AGWF_TEST_TOKEN"] = token
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            exe = phase0.executable()

            class TimingModel(phase0.Fixture):
                def choose(self, body, headers, record):
                    step = self.steps["one"]
                    self.steps["one"] += 1
                    record["role"] = "generic"
                    if step < 8:
                        return self.shell(body, "Write-Output AGWF_P2_TIMING", login=False)
                    return phase0.message_item("Finished")

            fixture = TimingModel(work)
            with phase0.loopback(fixture) as endpoint:
                phase0.write_config(home, endpoint)
                install_hooks(home, Path(sys.executable), driver)
                with native_owner(exe, root, env, port, token_file) as owner, owner() as rpc:
                    groups = rpc.call("hooks/list", {"cwds": [str(work)]})["data"]
                    trust = [(row["key"], row["currentHash"]) for group in groups
                             for row in group.get("hooks", [group]) if row["eventName"] == "preToolUse"]
                self.assertEqual(len(trust), 1)
                phase0.write_config(home, endpoint, trust)
                with native_owner(exe, root, env, port, token_file, client=ObservedOwner) as owner, owner() as rpc:
                    thread = rpc.call("thread/start", {"cwd": str(work), "sandbox": "workspace-write",
                                                      "approvalPolicy": "never"})["thread"]["id"]
                    turn = rpc.call("turn/start", {"threadId": thread, "input": [
                        {"type": "text", "text": "Timing fixture", "text_elements": []},
                    ]})["turn"]["id"]
                    deadline = time.monotonic() + 30
                    while turn not in rpc.completed and time.monotonic() < deadline:
                        rpc.call("thread/read", {"threadId": thread, "includeTurns": False})
                        time.sleep(0.10)
                    self.assertIn(turn, rpc.completed)
                    self.assertEqual(len(rpc.hook_ms), 8)
                    print(f"CODEX_PRETOOL_NATIVE_NOOP_MS samples={rpc.hook_ms}")
