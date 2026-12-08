import hashlib
from pathlib import Path
import tempfile
import unittest

from agwf_core.debate import DebateMachine, DebateStage, RoundEvidence
from agwf_core.delivery import DeliveryAudit, StopLatch, audit_delivery, reports_incomplete
from agwf_core.modes import Mode
from agwf_core.store import Store


class DebateDeliveryTests(unittest.TestCase):
    def debate(self, slot_limit=3):
        machine = DebateMachine(("one", "two", "three"), slot_limit)
        machine.start(10)
        self.assertEqual(machine.dispatch_wave(), ("one", "two") if slot_limit == 3 else ("one",))
        machine.record("one", "agent-1", "First position", 11)
        if slot_limit == 3:
            machine.record("two", "agent-2", "Second position", 12)
            self.assertEqual(machine.dispatch_wave(), ("three",))
        else:
            self.assertEqual(machine.dispatch_wave(), ("two",))
            machine.record("two", "agent-2", "Second position", 12)
            self.assertEqual(machine.dispatch_wave(), ("three",))
        machine.record("three", "agent-3", "Third position", 13)
        self.assertEqual(machine.stage, DebateStage.MID_GATE)
        return machine

    def test_three_agent_two_plus_one_debate_roundtrip_with_fallback_evidence(self):
        machine = self.debate()
        self.assertTrue(machine.mid_gate(21, 400, "Summary for the three reviewers", 14))
        self.assertEqual(machine.dispatch_wave(), ("one", "two"))
        with self.assertRaises(ValueError):
            machine.record("one", "other-agent", "Unplanned reviewer", 15)
        machine.record("one", "agent-1", "First critique", 16)
        with self.assertRaises(ValueError):
            machine.record("two", "agent-2", "Second position", 17,
                           RoundEvidence("rollout", turn_index=2, task_complete=True,
                                         output_hash=hashlib.sha256(b"Second position").hexdigest()))
        machine.record("two", "agent-2", "Second critique", 17,
                       RoundEvidence("rollout", turn_index=2, task_complete=True,
                                     output_hash=hashlib.sha256(b"Second critique").hexdigest()))
        self.assertEqual(machine.dispatch_wave(), ("three",))
        self.assertEqual(machine.stage, DebateStage.R2_CRITIQUE)
        missing = audit_delivery(Mode.DEBATE, debate=machine)
        self.assertEqual(missing.exit_code, 2)
        self.assertIn("R2/three", missing.missing)
        machine.record("three", "agent-3", "Third critique", 18)
        self.assertEqual(machine.stage, DebateStage.R3_SYNTHESIS)
        machine.finish("Türkçe sentez")
        self.assertEqual(machine.stage, DebateStage.COMPLETE)
        restored = DebateMachine.from_record(machine.to_record())
        self.assertTrue(audit_delivery(Mode.DEBATE, debate=restored).complete)

    def test_quota_and_timeout_interrupt_debate(self):
        for remaining, seconds in ((10, 600), (20, 120)):
            with self.subTest(remaining=remaining, seconds=seconds):
                machine = self.debate(slot_limit=2)
                self.assertFalse(machine.mid_gate(remaining, seconds, "Summary", 15))
                self.assertEqual(machine.stage, DebateStage.INCOMPLETE_DELIVERY)
                self.assertEqual(machine.dispatch_wave(), ())
        machine = self.debate()
        machine.mid_gate(50, 360, "Summary", 20)
        machine.dispatch_wave()
        self.assertTrue(machine.check_timeout(140))
        self.assertEqual(machine.failure, "agent_timeout")

    def test_build_audit_hash_drift_and_independent_verifier(self):
        expected = {"result.txt": hashlib.sha256(b"result").hexdigest()}
        actual = {"result.txt": hashlib.sha256(b"resulT").hexdigest()}
        options = dict(planned={"task": {"status": "done"}}, producer_ids={"producer"},
                       checkpoint_verified=True)
        own = audit_delivery(Mode.BUILD, disk_hashes=expected,
                             verifier={"agent_id": "producer", "output_hashes": expected}, **options)
        self.assertIn("independent verifier", own.missing)
        self.assertEqual(own.exit_code, 2)
        approved = {"agent_id": "reviewer", "output_hashes": expected}
        self.assertTrue(audit_delivery(Mode.BUILD, disk_hashes=expected, verifier=approved, **options).complete)
        drift = audit_delivery(Mode.BUILD, disk_hashes=actual, verifier=approved, **options)
        self.assertIn("output drift result.txt", drift.missing)
        self.assertEqual(drift.fingerprint, audit_delivery(
            Mode.BUILD, disk_hashes=actual, verifier=approved, **options,
        ).fingerprint)

    def test_stop_cap_is_persistent_across_turn_ids_and_skips_recursive_hook(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(Path(temp) / "run.sqlite")
            store.create_run("run", {})
            audit = audit_delivery(Mode.BUILD, dirty_files={"result.txt"})
            latch = StopLatch(store)
            self.assertFalse(latch.consume("run", audit, stop_hook_active=True))
            self.assertTrue(latch.consume("run", audit, turn_id="first"))
            self.assertFalse(StopLatch(store).consume("run", audit, turn_id="new"))
            latch.reset("run")
            self.assertTrue(latch.consume("run", audit, turn_id="user-continued"))
            report = "INCOMPLETE_DELIVERY: " + ", ".join(audit.missing) + ". Further repair is pending."
            self.assertTrue(reports_incomplete(report, audit))
            self.assertFalse(reports_incomplete("Finished. " + report, audit))
            self.assertFalse(reports_incomplete("INCOMPLETE_DELIVERY: only some details.", audit))
            self.assertFalse(reports_incomplete("INCOMPLETE_DELIVERY: task ab.", DeliveryAudit(("task a",), "x")))
