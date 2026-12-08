from pathlib import Path
import tempfile
import time
import unittest

from agwf_core.decision_hold import DecisionHold, HoldReason, Reply, SpinBreaker, classify_reply
from agwf_core.engine import AgwfEngine, StopEvent, ToolAction, ToolEvent
from agwf_core.modes import Mode
from agwf_core.quota import UsageSnapshot, UsageWindow
from agwf_core.schemas import SCHEMAS, validate_input
from agwf_core.tasks import TaskSpec


class FixtureHost:
    def __init__(self):
        self.remaining = 80
        self.goals = {}
        self.pausals = []
        self.changed = set()

    def usage(self):
        now = time.time()
        return UsageSnapshot("fixture-account", now, {
            300: UsageWindow(100 - self.remaining, now + 600), 10080: UsageWindow(10, now + 3600),
        })

    def status(self, run_id):
        return self.goals.get(run_id, "absent")

    def pause(self, run_id, reason):
        self.pausals.append((run_id, reason))
        self.goals[run_id] = "paused"

    def changed_paths(self):
        return self.changed

    def validate(self, role, variant, effort):
        return role in {"implementer", "verifier", "researcher"} and variant == "supported"


class DecisionHoldEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.project = root / "project"
        self.project.mkdir()
        self.host = FixtureHost()
        self.engine = AgwfEngine(self.project, root / "state", usage_provider=self.host.usage,
                                 goal_bridge=self.host, workspace_diff=self.host, policy=self.host)
        self.addCleanup(self.engine.close)

    def test_quota_wait_and_user_decision_are_distinct(self):
        self.assertTrue(DecisionHold("halted", HoldReason.QUOTA_WAIT).can_auto_resume("quota_reset"))
        self.assertFalse(DecisionHold.for_decision("Continue?").can_auto_resume("quota_reset"))
        self.assertFalse(DecisionHold.for_quota_confirmation(active_goal=True).can_auto_resume("quota_reset"))
        self.assertFalse(DecisionHold("halted", HoldReason.EXPLICIT_STOP).can_auto_resume("quota_reset"))
        self.assertEqual(classify_reply("Evet, devam et."), Reply.CONFIRM)
        self.assertEqual(classify_reply("Evet, ama önce iptal"), Reply.CANCEL)
        self.assertEqual(classify_reply("Kalan kota nedir?"), Reply.UNRELATED)

    def test_quota_confirmation_pauses_and_checks_goal_and_waits_for_real_input(self):
        self.host.remaining = 16
        self.host.goals["debate"] = "active"
        started = self.engine.start("debate", "review an issue", run_id="debate")
        self.assertEqual(started["status"], "awaiting_quota_confirm")
        self.assertEqual(started["hold_reason"], "user_decision")
        self.assertTrue(started["goal_pause_confirmed"])
        self.assertEqual(self.host.status("debate"), "paused")
        self.assertFalse(self.engine.resume("debate", "quota_reset").allowed)
        self.assertFalse(self.engine.on_user_prompt("debate", "yes", real_user=False).allowed)
        self.assertFalse(self.engine.on_user_prompt("debate", "Kalan kota nedir?").allowed)
        self.assertTrue(self.engine.on_user_prompt("debate", "Evet, devam et.").allowed)
        self.assertIsNotNone(self.engine.status("debate")["quota_confirmed_at"])

    def test_decision_checkpoint_and_two_unique_goal_turns(self):
        self.engine.start("fast", "investigate", run_id="run")
        self.host.goals["run"] = "active"
        first = self.engine.evaluate_stop("run", StopEvent("g1", "goal"))
        self.assertFalse(first.breaker_tripped)
        self.assertFalse(self.engine.evaluate_stop("run", StopEvent("g1", "goal")).breaker_tripped)
        second = self.engine.evaluate_stop("run", StopEvent("g2", "goal"))
        self.assertTrue(second.breaker_tripped)
        self.assertTrue(second.allowed)
        paused = self.engine.status("run")
        self.assertEqual(paused["status"], "awaiting_user_decision")
        self.assertEqual(paused["hold_reason"], "user_decision")
        self.assertTrue(paused["goal_pause_confirmed"])
        self.assertEqual(self.host.pausals, [("run", "spin_breaker")])
        self.assertTrue(paused["checkpoint"]["metadata_only"])
        self.assertFalse(self.engine.resume("run", "quota_reset").allowed)
        self.assertTrue(self.engine.resume("run", "user").allowed)
        self.host.goals["run"] = "active"
        explicit = self.engine.pause_decision("run", "Which option?")
        self.assertTrue(explicit["goal_pause_confirmed"])
        self.assertEqual(explicit["question"], "Which option?")

    def test_build_end_to_end_schema_tool_writes_deliver_and_drift(self):
        self.assertEqual(set(SCHEMAS), {"agwf_" + name for name in
                                       ("start", "status", "checkpoint", "complete", "pause_decision", "resume")})
        with self.assertRaises(ValueError):
            validate_input("agwf_start", {"objective": "x", "mode": "build", "files": [42]})
        plans = (TaskSpec("write", claimed_writes=("result.txt",)),
                 TaskSpec("review", role="verifier", depends_on=("write",)))
        created = self.engine.start(Mode.BUILD, "deliver", tasks=plans, run_id="run")
        self.assertTrue(created["dispatch_allowed"])
        self.assertFalse(self.engine.evaluate_pre_tool("run", ToolEvent(
            ToolAction.GOAL_UPDATE, requested_status="blocked",
        )).allowed)
        self.assertFalse(self.engine.evaluate_pre_tool("run", ToolEvent(
            ToolAction.DISPATCH, task_id="write", variant="unknown",
        )).allowed)
        self.assertTrue(self.engine.evaluate_pre_tool("run", ToolEvent(
            ToolAction.DISPATCH, task_id="write", variant="supported",
        )).allowed)
        self.engine.record_subagent_start("run", "producer", "p1", task_id="write")
        self.assertFalse(self.engine.evaluate_pre_tool("run", ToolEvent(
            ToolAction.WRITE, paths=("other.txt",), agent_id="producer",
        )).allowed)
        self.assertTrue(self.engine.evaluate_pre_tool("run", ToolEvent(
            ToolAction.WRITE, paths=("result.txt",), agent_id="producer",
        )).allowed)
        result = self.project / "result.txt"
        result.write_bytes(b"deliver")
        self.host.changed.add("result.txt")
        self.engine.evaluate_post_tool("run", ToolEvent(ToolAction.WRITE, paths=("result.txt",),
                                                       agent_id="producer", turn_id="p1"))
        self.engine.record_subagent_stop("run", "producer", "p1", output="Done")
        checkpoint = self.engine.invoke("agwf_checkpoint", {"run_id": "run", "label": "verify"})
        self.assertTrue(checkpoint["verified"])
        self.assertEqual(self.engine.invoke("agwf_complete", {"run_id": "run", "summary": "pending"})[
            "exit_code"], 2)
        self.engine.record_subagent_start("run", "reviewer", "r1", task_id="review")
        self.engine.record_subagent_stop("run", "reviewer", "r1", output="Checked",
                                         verified_output_hashes=checkpoint["files"])
        result.write_bytes(b"deliveR")
        refused = self.engine.invoke("agwf_complete", {"run_id": "run", "summary": "done"})
        self.assertEqual(refused["exit_code"], 2)
        self.assertTrue(any("output drift result.txt" == item for item in refused["missing"]))
        self.assertNotEqual(self.engine.status("run")["status"], "complete")

    def test_fast_unhooked_write_escalates_at_stop_and_build_can_complete(self):
        self.engine.invoke("agwf_start", {"run_id": "fast", "mode": "fast", "objective": "check"})
        self.assertEqual(self.engine.status("fast")["mode"], "Fast")
        path = self.project / "unhooked"
        path.write_bytes(b"found")
        self.host.changed.add("unhooked")
        stop = self.engine.evaluate_stop("fast", StopEvent("t1", "user"))
        self.assertFalse(stop.allowed)
        self.assertEqual(self.engine.status("fast")["mode"], "Build")
        self.engine.start("build", "verify a file", run_id="ok", files=("unhooked",),
                          tasks=(TaskSpec("review", role="verifier"),))
        cp = self.engine.checkpoint("ok", "before verification")
        self.engine.record_subagent_start("ok", "verifier-agent", "r1", task_id="review")
        self.engine.record_subagent_stop("ok", "verifier-agent", "r1",
                                         verified_output_hashes=cp["files"])
        self.assertEqual(self.engine.complete("ok", "Done")["exit_code"], 0)

    def test_debate_followup_can_finish_on_same_agent_without_a_second_start(self):
        created = self.engine.invoke("agwf_start", {"mode": "debate", "objective": "review",
                                                  "run_id": "debate", "slot_limit": 3})
        self.assertTrue(created["dispatch_allowed"])
        for expected in (("position-1", "position-2"), ("position-3",)):
            self.assertEqual(self.engine.debate_wave("debate"), expected)
            for slot in expected:
                agent = f"worker-{slot}"
                self.engine.record_subagent_start("debate", agent, f"r1-{slot}", task_id=slot)
                self.engine.record_subagent_stop("debate", agent, f"r1-{slot}", output="Position")
        self.assertTrue(self.engine.debate_mid_gate("debate", "Read all three positions").allowed)
        for expected in (("position-1", "position-2"), ("position-3",)):
            self.assertEqual(self.engine.debate_wave("debate"), expected)
            for slot in expected:
                agent = f"worker-{slot}"
                followup = ToolEvent(ToolAction.FOLLOWUP, task_id=slot, target_agent_id=agent)
                self.assertTrue(self.engine.evaluate_pre_tool("debate", followup).allowed)
                self.engine.evaluate_post_tool("debate", followup)
                self.assertFalse(self.engine.evaluate_pre_tool("debate", followup).allowed)
                self.engine.record_subagent_stop("debate", agent, f"r2-{slot}", output="Critique")
        self.assertEqual(self.engine.complete("debate", "Türkçe sentez")["exit_code"], 0)

    def test_resuming_an_active_run_recovers_a_stopped_watcher(self):
        self.engine.invoke("agwf_start", {"mode": "build", "objective": "recover", "run_id": "run",
                                         "tasks": [{"task_id": "review", "role": "verifier"}]})
        prior = self.engine.status("run")["epoch"]
        self.assertTrue(prior)
        self.engine.close()
        self.assertFalse(self.engine.status("run")["dispatch_allowed"])
        self.assertTrue(self.engine.resume("run", "user").allowed)
        latest = self.engine.status("run")
        self.assertNotEqual(latest["epoch"], prior)
        self.assertTrue(latest["dispatch_allowed"])

    def test_run_stop_replay_does_not_manufacture_second_goal_turn(self):
        self.engine.start("fast", "investigate", run_id="run")
        self.host.goals["run"] = "active"
        self.assertFalse(self.engine.evaluate_stop("run", StopEvent("g1", "goal")).breaker_tripped)
        self.assertFalse(self.engine.evaluate_stop("run", StopEvent("user", "user")).breaker_tripped)
        self.assertFalse(self.engine.evaluate_stop("run", StopEvent("g1", "goal")).breaker_tripped)
        self.assertFalse(self.engine.evaluate_stop("run", StopEvent("g2", "goal")).breaker_tripped)
        self.assertTrue(self.engine.evaluate_stop("run", StopEvent("g3", "goal")).breaker_tripped)

    def test_dispatch_reserves_task_until_start_or_reported_failure(self):
        self.engine.start("build", "assign once", run_id="run",
                          tasks=(TaskSpec("writer", claimed_writes=("result.txt",)),))
        first = ToolEvent(ToolAction.DISPATCH, task_id="writer", variant="supported", tool_use_id="call-1")
        second = ToolEvent(ToolAction.DISPATCH, task_id="writer", variant="supported", tool_use_id="call-2")
        self.assertTrue(self.engine.evaluate_pre_tool("run", first).allowed)
        self.assertTrue(self.engine.evaluate_pre_tool("run", first).allowed)
        self.assertFalse(self.engine.evaluate_pre_tool("run", second).allowed)
        self.engine.evaluate_post_tool("run", ToolEvent(
            ToolAction.DISPATCH, task_id="writer", succeeded=False, tool_use_id="call-1",
        ))
        self.assertTrue(self.engine.evaluate_pre_tool("run", second).allowed)
        self.engine.record_subagent_start("run", "worker", "new-turn", task_id="writer")
        self.assertFalse(self.engine.evaluate_pre_tool("run", first).allowed)

    def test_goal_progress_resets_the_breaker(self):
        breaker = SpinBreaker()
        default = {"turn_trigger": "goal", "goal_active": True, "active_children": 0,
                   "progress_tools": 0, "state_transitions": 0}
        self.assertFalse(breaker.observe(turn_id="1", **default))
        self.assertFalse(breaker.observe(turn_id="2", **{**default, "progress_tools": 1}))
        self.assertFalse(breaker.observe(turn_id="3", **default))
        self.assertTrue(breaker.observe(turn_id="4", **default))
