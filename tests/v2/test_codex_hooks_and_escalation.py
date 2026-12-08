from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from uuid import uuid4

from adapters.codex.hooks import CodexHooks
from adapters.codex.policy import CodexPolicy, ROLE_POLICY
from adapters.codex.workspace_diff import WorkspaceDiff, is_read_only_shell
from agwf_core.engine import AgwfEngine
from agwf_core.quota import UsageSnapshot, UsageWindow
from agwf_core.tasks import TaskSpec


def uuid():
    return str(uuid4())


def quota(remaining=80, account="fixture"):
    now = time.time()
    return UsageSnapshot(account, now, {300: UsageWindow(100 - remaining, now + 600),
                                        10080: UsageWindow(10, now + 3600)})


def model_for(role):
    models, effort = ROLE_POLICY[role]
    return {"model": sorted(models)[0], "reasoning_effort": effort}


class HookCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.home, self.project = self.root / "home", self.root / "project"
        self.home.mkdir()
        self.project.mkdir()
        self.session = uuid()
        self.workspace = WorkspaceDiff(self.project, baseline=self.root / "baseline.json")
        self.bridge = None
        self.remaining = 80
        self.make_hooks()

    def make_hooks(self, *, bridge=None, usage=None, **options):
        self.engine = AgwfEngine(self.project, self.root / "state", workspace_diff=self.workspace,
                                 policy=CodexPolicy(), goal_bridge=bridge,
                                 usage_provider=usage or (lambda: quota(self.remaining)), **options)
        self.addCleanup(self.engine.close)
        self.hooks = CodexHooks(self.engine, self.session, home=self.home,
                                workspace=self.workspace, bridge=bridge)

    def event(self, name, **kwargs):
        return self.hooks.dispatch({"hook_event_name": name, "session_id": self.session,
                                    "turn_id": uuid(), "cwd": str(self.project), **kwargs})

    def tool(self, hook, name, data=None, **kwargs):
        return self.event(hook, tool_name=name, tool_input=data or {}, **kwargs)

    @staticmethod
    def denied(result):
        return result.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    def rollout(self, session=None, *, agent_path=None):
        session = session or self.session
        day = datetime.now(timezone.utc).strftime("%Y/%m/%d")
        path = self.home / "sessions" / day / f"rollout-fixture-{session}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        value = {"type": "session_meta", "payload": {"id": session}}
        if agent_path:
            value["payload"]["source"] = {"subagent": {"thread_spawn": {
                "agent_path": agent_path, "parent_thread_id": self.session,
            }}}
        path.write_text(json.dumps(value) + "\n", encoding="utf-8")
        return path

    @staticmethod
    def append_turn(path, turn, trigger):
        row = {"type": "event_msg", "payload": {"type": "task_started", "turn_id": turn,
               "turn_attribution": {"turn_trigger": trigger}}}
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row) + "\n")


class HookEscalationTests(HookCase):
    def test_blank_session_opt_out_user_status_and_strict_allowlist(self):
        self.assertIn("AGWF açık", str(self.event("SessionStart")))
        with self.assertRaises(KeyError):
            self.engine.status(self.session)
        self.event("UserPromptSubmit", prompt="AGWF kapat")
        self.assertEqual(self.event("SessionStart"), {})
        self.assertEqual(self.event("UserPromptSubmit", prompt="What is this?"), {})
        self.event("UserPromptSubmit", prompt="AGWF aç")
        self.event("UserPromptSubmit", prompt="What is this?")
        self.assertEqual(self.engine.status(self.session)["mode"], "Fast")
        for command in ("git status --short", "git diff --name-only", "git log --oneline", "rg -n text src",
                        "Get-Content -LiteralPath file", "Select-String -Pattern text", "ls"):
            self.assertTrue(is_read_only_shell(command), command)
        for command in ("git status >> out", "rg find; echo out", "rg --pre=evil find", "git -c alias.x=x x",
                        "rg text | Set-Content x", "python -c \"open('file','w')\"", "ls && mkdir x"):
            self.assertFalse(is_read_only_shell(command), command)
        configured = "& 'C:/runtime with spaces/python.exe' -I -X utf8 -B 'C:/runtime/entry.py'"
        self.assertTrue(is_read_only_shell(configured + " status", own_command=configured))
        self.assertFalse(is_read_only_shell(configured + " status > changed", own_command=configured))
        metrics = []
        for _ in range(32):
            start = time.perf_counter()
            self.assertEqual(self.tool("PreToolUse", "Bash", {"command": "git status"}), {})
            metrics.append(1000 * (time.perf_counter() - start))
        p95 = sorted(metrics)[30]
        print(f"CODEX_PRETOOL_ADAPTER_WARM_MS p95={p95:.3f}")
        self.assertLess(p95, 50)

    def test_apply_patch_hidden_shell_and_mcp_writes_escalate_using_tool_response(self):
        for name, command in (
            ("apply_patch", {"command": "*** Begin Patch\n*** Add File: changed\n+hello\n*** End Patch"}),
            ("Bash", {"command": "python -c \"open('changed','w').write('hello')\""}),
            ("mcp__files__write_file", {"path": "changed"}),
        ):
            with self.subTest(name=name):
                self.session = uuid()
                self.workspace = WorkspaceDiff(self.project, baseline=self.root / (self.session + ".json"))
                self.make_hooks()
                current = self.project / "changed"
                current.unlink(missing_ok=True)
                self.event("UserPromptSubmit", prompt="Explain the project")
                self.assertEqual(self.tool("PreToolUse", name, command), {})
                current.write_text("hello")
                post = self.tool("PostToolUse", name, command, tool_response="Exit code: 0",
                                 tool_output={"error": "old field must be ignored"})
                self.assertIn("Build", str(post))
                state = self.engine.status(self.session)
                self.assertEqual(state["dirty_unverified_files"], ["changed"])
                self.assertEqual(self.engine.complete(self.session, "done")["exit_code"], 2)

    def test_missing_write_stdin_hook_is_detected_at_stop_and_complete(self):
        self.event("UserPromptSubmit", prompt="Explain the project")
        (self.project / "from-stdin").write_text("shell session wrote this")
        stop = self.event("Stop", last_assistant_message="Done.", stop_hook_active=False)
        self.assertEqual(stop["decision"], "block")
        self.assertIn("from-stdin", stop["reason"])
        self.assertEqual(self.event("Stop", last_assistant_message="Done.", stop_hook_active=True), {})
        (self.project / "after-stop").write_text("additional change")
        complete = self.engine.complete(self.session, "done")
        self.assertEqual(complete["exit_code"], 2)
        self.assertIn("unverified file after-stop", complete["missing"])

    def test_subagent_writes_require_native_rollout_and_task_ownership(self):
        self.engine.start("build", "Change one file", run_id=self.session,
                          tasks=(TaskSpec("writer", claimed_writes=("owned",)),
                                 TaskSpec("reader", role="researcher")))
        tool_data = {"command": "*** Begin Patch\n*** Add File: owned\n+x\n*** End Patch"}
        agent, turn = uuid(), uuid()
        self.assertTrue(self.denied(self.tool("PreToolUse", "apply_patch", tool_data,
                                             agent_id=uuid(), turn_id=uuid())))
        path = self.rollout(agent, agent_path="/root/writer")
        self.event("SubagentStart", agent_id=agent, turn_id=turn, transcript_path=str(path))
        self.assertEqual(self.tool("PreToolUse", "apply_patch", tool_data, agent_id=agent, turn_id=turn), {})
        outside = {"command": tool_data["command"].replace("owned", "outside")}
        self.assertTrue(self.denied(self.tool("PreToolUse", "apply_patch", outside, agent_id=agent, turn_id=turn)))
        reader, second = uuid(), uuid()
        path = self.rollout(reader, agent_path="/root/reader")
        self.event("SubagentStart", agent_id=reader, turn_id=second, transcript_path=str(path))
        self.assertTrue(self.denied(self.tool("PreToolUse", "apply_patch", tool_data,
                                             agent_id=reader, turn_id=second)))
        self.assertTrue(self.denied(self.tool("PreToolUse", "mcp__native__update_goal", {"status": "blocked"})))

    def test_git_detects_ignored_changes_and_deletions(self):
        subprocess.run(["git", "-C", str(self.project), "init", "-q"], check=True)
        (self.project / ".gitignore").write_text("*.local\n")
        first = self.project / "old.local"
        first.write_text("old")
        self.workspace.capture_baseline()
        (self.project / "new.local").write_text("new")
        first.unlink()
        self.assertEqual(self.workspace.changed_paths(), ("new.local", "old.local"))

    def test_warmed_spawn_policy_and_epoch_checks_stay_under_budget(self):
        state = self.engine.start("build", "Change one file", run_id=self.session,
                                  tasks=(TaskSpec("writer", claimed_writes=("owned",)),))
        self.assertTrue(state["dispatch_allowed"])
        arguments = {"task_name": "writer", "fork_turns": "none", **model_for("implementer")}
        packet = {"tool_use_id": "repeat-verified-admission"}
        self.assertEqual(self.tool("PreToolUse", "collaborationspawn_agent", arguments, **packet), {})
        elapsed = []
        for _ in range(24):
            started = time.perf_counter()
            result = self.tool("PreToolUse", "collaborationspawn_agent", arguments, **packet)
            elapsed.append((time.perf_counter() - started) * 1000)
            self.assertEqual(result, {})
        p95 = sorted(elapsed)[22]
        print(f"CODEX_PRETOOL_GUARDED_ADAPTER_MS p95={p95:.3f}")
        self.assertLess(p95, 50)
