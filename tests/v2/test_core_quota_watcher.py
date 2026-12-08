from pathlib import Path
import tempfile
import threading
import time
import unittest

from agwf_core.io_atomic import read_json
from agwf_core.modes import Mode
from agwf_core.quota import (QuotaAction, QuotaPolicy, UsageSnapshot, UsageWindow,
                             adaptive_interval, evaluate_quota, preflight)
from agwf_core.watcher import Watcher, is_dispatch_allowed


def usage(remaining=65, weekly=70, *, at=None, rate=0, account="test-account"):
    observed = time.time() if at is None else at
    return UsageSnapshot(account, observed, {
        300: UsageWindow(100 - remaining, observed + 300, rate),
        10080: UsageWindow(100 - weekly, observed + 3600),
    })


def until(predicate, timeout=6):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.025)
    raise AssertionError("watcher condition did not become true")


class QuotaWatcherTests(unittest.TestCase):
    def test_cutoffs_cost_and_remaining_horizon(self):
        self.assertEqual(evaluate_quota(usage(20)).action, QuotaAction.CHECKPOINT_REQUIRED)
        self.assertEqual(evaluate_quota(usage(10)).action, QuotaAction.SAVE_AND_STOP)
        self.assertEqual(evaluate_quota(usage(14, rate=2)).horizon_seconds, 120)
        self.assertEqual(evaluate_quota(usage(14, rate=2)).action, QuotaAction.SAVE_AND_STOP)
        self.assertEqual(evaluate_quota(usage(14.1, rate=2)).action, QuotaAction.CHECKPOINT_REQUIRED)
        self.assertTrue(preflight(usage(14.9), Mode.FAST).warning)
        self.assertFalse(preflight(usage(15), Mode.FAST).warning)
        self.assertTrue(preflight(usage(16), Mode.DEBATE).warning)
        self.assertFalse(preflight(usage(16.1), Mode.BUILD).warning)
        self.assertTrue(preflight(usage(24, rate=2), Mode.BUILD, estimated_minutes=7).warning)
        self.assertTrue(preflight(usage(21), Mode.DEBATE, high_stakes=True).warning)
        self.assertEqual(evaluate_quota(usage(50, 9)).action, QuotaAction.SAVE_AND_STOP)
        sample = usage(50, 9)
        self.assertEqual(evaluate_quota(sample, weekly_exception_until=sample.observed_at + 15).action,
                         QuotaAction.CONTINUE)
        self.assertEqual([adaptive_interval(n) for n in (36, 35, 21, 20, 16, 15, 11)],
                         [240, 120, 120, 60, 60, 30, 30])

    def test_slow_fetch_does_not_interrupt_real_heartbeat(self):
        entered = threading.Event()
        release = threading.Event()

        def fetch():
            entered.set()
            release.wait(4)
            return usage()

        with tempfile.TemporaryDirectory() as temp, Watcher(Path(temp), "epoch", fetch) as watcher:
            self.assertTrue(entered.wait(2))
            try:
                timestamps = []
                for _ in range(3):
                    time.sleep(1)
                    health = read_json(watcher.health_path)
                    self.assertLess(time.time() - health["heartbeatAt"], 2)
                    timestamps.append(health["heartbeatAt"])
                    self.assertFalse(is_dispatch_allowed(watcher.root, "epoch"))
                self.assertEqual(len(set(timestamps)), 3)
            finally:
                release.set()
            self.assertIsNotNone(watcher.wait_for_sample(3))
            self.assertTrue(is_dispatch_allowed(watcher.root, "epoch"))
            self.assertFalse(is_dispatch_allowed(watcher.root, "other"))
        self.assertFalse(is_dispatch_allowed(Path(temp), "epoch"))

    def test_expired_snapshot_refreshes_and_same_sample_cannot_extend_dispatch(self):
        first = usage()
        failed = threading.Event()
        recovered = threading.Event()
        attempts = []

        def fetch():
            attempts.append(time.time())
            if len(attempts) <= 2:
                return first
            if not recovered.is_set():
                failed.set()
                raise OSError("temporarily unavailable")
            return usage()

        policy = QuotaPolicy(refresh_intervals=(0.25, 0.25, 0.25, 0.25))
        with tempfile.TemporaryDirectory() as temp, Watcher(
            Path(temp), "epoch", fetch, policy=policy, retry_interval=0.1, heartbeat_interval=0.05,
        ) as watcher:
            until(lambda: is_dispatch_allowed(watcher.root, "epoch"))
            self.assertTrue(failed.wait(3))
            until(lambda: not is_dispatch_allowed(watcher.root, "epoch"))
            self.assertGreater(time.time(), first.observed_at + 0.25)
            recovered.set()
            until(lambda: is_dispatch_allowed(watcher.root, "epoch"))
            self.assertGreater(attempts[-1], first.observed_at + 0.25)

    def test_save_latch_survives_new_epoch_and_requires_new_same_account_sample(self):
        first = usage(10)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with Watcher(root, "first", lambda: first, heartbeat_interval=0.05) as watcher:
                self.assertEqual(watcher.wait_for_sample(3), first)
                self.assertFalse(is_dispatch_allowed(root, "first"))
            with Watcher(root, "second", lambda: usage(), heartbeat_interval=0.05):
                self.assertFalse(is_dispatch_allowed(root, "second"))
            with self.assertRaises(ValueError):
                Watcher.authorize_resume(root, usage(account="other"))
            Watcher.authorize_resume(root, usage())
            with Watcher(root, "third", usage, heartbeat_interval=0.05):
                until(lambda: is_dispatch_allowed(root, "third"))
