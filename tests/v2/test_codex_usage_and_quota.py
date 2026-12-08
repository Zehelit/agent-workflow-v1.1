import os
from pathlib import Path
import subprocess
import sys
import time

from adapters.codex.discovery import ExecutablePin
from adapters.codex.goal_bridge import CodexGoalBridge
from adapters.codex.usage_provider import AppServerError, CodexUsageProvider, StdioAppServer, usage_snapshot
from agwf_core.io_atomic import atomic_write_json, read_json
from agwf_core.process import process_identity
from agwf_core.watcher import Watcher, is_dispatch_allowed

from test_codex_hooks_and_escalation import HookCase, model_for, uuid
from test_codex_spin_loop_regression import NativeFixture


_SERVER = """
import json, os, pathlib, sys, time
folder = pathlib.Path(os.environ['AGWF_RPC_TEMP'])
(folder / 'pid').write_text(str(os.getpid()))
for line in sys.stdin:
    rpc = json.loads(line)
    if 'id' not in rpc:
        continue
    method = rpc['method']
    if method == 'initialize':
        result = {'codexHome': os.environ['CODEX_HOME'], 'userAgent': 'codex_exec/0.174.0-fixture'}
    elif method == 'account/rateLimits/read':
        if (folder / 'crash').is_file():
            os._exit(7)
        if (folder / 'hang').is_file():
            time.sleep(60)
        now = int(time.time())
        result = {'ordinaryUsageAllowed': True, 'rateLimitsByLimitId': {'codex': {
            'limitId': 'codex',
            'primary': {'usedPercent': 15, 'windowDurationMins': 300, 'resetsAt': now + 3600},
            'secondary': {'usedPercent': 21, 'windowDurationMins': 10080, 'resetsAt': now + 7200},
        }}}
    elif method == 'account/read':
        assert rpc['params']['refreshToken'] is False
        result = {'account': {'type': 'chatgpt'}, 'userId': 'fixture-id'}
    else:
        raise AssertionError(method)
    print(json.dumps({'id': rpc['id'], 'result': result}), flush=True)
"""


class UsageQuotaTests(HookCase):
    def _provider(self, timeout=3):
        api = self.root / "api.py"
        api.write_text(_SERVER, encoding="utf-8")
        exe = self.root / ("codex.exe" if os.name == "nt" else "codex")
        exe.write_bytes(b"pinned launch fixture")

        def rpc(argv, **kwargs):
            self.assertEqual(argv[1:], ["app-server", "--listen", "stdio://", "--disable", "hooks",
                                       "--disable", "plugins"])
            self.assertEqual(kwargs["env"]["CODEX_HOME"], str(self.home))
            self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
            return StdioAppServer([sys.executable, "-I", "-X", "utf8", "-B", str(api)], **kwargs)

        return CodexUsageProvider(ExecutablePin.create(exe, "epoch"), self.home, timeout=timeout,
                                  env={**os.environ, "AGWF_RPC_TEMP": str(self.root),
                                       "OPENAI_API_KEY": "strip-this"}, rpc_factory=rpc)

    def test_real_stdio_usage_read_and_killed_or_hung_server_leaves_no_process(self):
        provider = self._provider(timeout=1.5)
        sample = provider()
        self.assertEqual(sample.windows[300].remaining, 85)
        self.assertEqual(sample.windows[10080].remaining, 79)
        self.assertEqual(len(sample.account_key), 64)
        for mode, failure in (("crash", AppServerError), ("hang", TimeoutError)):
            with self.subTest(mode=mode):
                flag = self.root / mode
                flag.touch()
                with self.assertRaises(failure):
                    provider()
                self.assertIsNone(process_identity(int((self.root / "pid").read_text())))
                flag.unlink()

    def test_crashed_fetch_and_wrong_epoch_deny_native_spawn(self):
        provider = self._provider()
        self.make_hooks(usage=provider)
        state = self.engine.start("debate", "Compare", run_id=self.session)
        self.assertTrue(state["dispatch_allowed"])
        slot = self.engine.debate_wave(self.session)[0]
        path = self.engine._watch_dir(self.session) / "control.json"
        reading = read_json(path)
        atomic_write_json(path, {**reading, "epoch": "different"})
        result = self.tool("PreToolUse", "collaborationspawn_agent",
                           {"task_name": slot, **model_for("researcher")})
        self.assertTrue(self.denied(result))
        self.engine.close()
        (self.root / "crash").touch()
        self.session = uuid()
        self.make_hooks(usage=provider, quota_start_timeout=0)
        self.engine.start("debate", "Compare again", run_id=self.session)
        deadline = time.monotonic() + 5
        health_path = self.engine._watch_dir(self.session) / "health.json"
        while time.monotonic() < deadline and not read_json(health_path)["lastRefreshError"]:
            time.sleep(0.05)
        self.assertEqual(read_json(health_path)["lastRefreshError"], "AppServerError")
        self.assertTrue(self.denied(self.tool("PreToolUse", "collaborationspawn_agent",
                                             {"task_name": "position-1", **model_for("researcher")})))
        self.assertIsNone(process_identity(int((self.root / "pid").read_text())))

    def test_active_goal_quota_margin_hold_confirmation_and_low_stop(self):
        for remaining in (14, 16, 10):
            with self.subTest(remaining=remaining):
                self.engine.close()
                self.session = uuid()
                if (self.home / "goals_1.sqlite").exists():
                    (self.home / "goals_1.sqlite").unlink()
                native = NativeFixture(self.home, self.session)
                bridge = CodexGoalBridge(self.home, owner=native.connect, thread_id=self.session)
                self.remaining = remaining
                self.make_hooks(bridge=bridge)
                transcript = self.rollout()
                turn = uuid()
                self.append_turn(transcript, turn, "user")
                self.event("UserPromptSubmit", turn_id=turn, transcript_path=str(transcript),
                           prompt="Compare the designs")
                state = self.engine.status(self.session)
                self.assertTrue(state["goal_pause_confirmed"])
                self.assertTrue(self.denied(self.tool("PreToolUse", "collaborationspawn_agent",
                                                     {"task_name": "position-1", **model_for("researcher")})))
                if remaining == 10:
                    self.assertEqual(state["hold_reason"], "quota_wait")
                    self.assertEqual(self.event("Stop", turn_id=turn, transcript_path=str(transcript)), {})
                else:
                    self.assertEqual(state["status"], "awaiting_quota_confirm")
                    self.assertEqual(state["hold_reason"], "user_decision")
                    self.assertFalse(self.engine.resume(self.session, "quota_reset").allowed)
                    real_reply = uuid()
                    self.append_turn(transcript, real_reply, "user")
                    self.event("UserPromptSubmit", turn_id=real_reply, transcript_path=str(transcript),
                               prompt="Devam et")
                    self.assertIsNotNone(self.engine.status(self.session)["quota_confirmed_at"])

    def test_strict_quota_shapes_reject_disallowed_usage(self):
        with self.assertRaises(ValueError):
            usage_snapshot({"ordinaryUsageAllowed": False})
        with self.assertRaises(ValueError):
            usage_snapshot({"accountId": "id", "rateLimitsByLimitId": {"unrelated": {}}})

    def test_external_watcher_outlives_launcher_and_stops_by_its_epoch(self):
        directory = self.root / "external-watcher"
        directory.mkdir()
        atomic_write_json(directory / "save-latch.json", {"accountKey": "fixture",
                                                          "observedAt": time.time(), "epoch": "prior"})
        # SAVE inhibits native sampling in this lifetime test.
        exe = self.root / ("codex.exe" if os.name == "nt" else "codex")
        exe.write_bytes(b"Never launched during SAVE")
        start = (
            "from pathlib import Path; import sys; "
            "from adapters.codex.usage_provider import ExternalWatcher; "
            "from agwf_core.quota import QuotaPolicy; "
            "ExternalWatcher(Path(sys.argv[1]), 'current', executable=Path(sys.argv[2]), "
            "home=Path(sys.argv[3]), policy=QuotaPolicy()).start()"
        )
        def stop():
            Watcher.request_stop(directory, "current")
        self.addCleanup(stop)
        subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", start, str(directory), str(exe), str(self.home)],
                       capture_output=True, check=True, timeout=10)
        health = read_json(directory / "health.json")
        pid = health["owner"]["pid"]
        observed = process_identity(pid)
        self.assertIsNotNone(observed)
        self.assertEqual(observed.start, health["owner"]["start"])
        self.assertFalse(is_dispatch_allowed(directory, "current"))
        Watcher.request_stop(directory, "older")
        self.assertTrue(observed.is_live())
        stop()
        deadline = time.monotonic() + 7
        while observed.is_live() and time.monotonic() < deadline:
            time.sleep(0.025)
        self.assertFalse(observed.is_live())
