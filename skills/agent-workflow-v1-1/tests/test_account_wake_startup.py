"""Startup waits are bounded and cannot recreate or replace an opt-in."""

from contextlib import nullcontext, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def load_bridge():
    scripts = str(Path(__file__).resolve().parents[1] / 'scripts')
    spec = importlib.util.spec_from_file_location('startup_account_wake', Path(scripts) / 'account_wake.py')
    module = importlib.util.module_from_spec(spec)
    old_candidate = sys.modules.pop('candidate', None)
    try:
        sys.path.insert(0, scripts)
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(scripts)
        sys.modules.pop('candidate', None)
        if old_candidate is not None:
            sys.modules['candidate'] = old_candidate
    return module


class PersistedGoalTurnTests(unittest.TestCase):
    def setUp(self):
        self.bridge = load_bridge()
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict('os.environ', {'CODEX_HOME': str(home)}))
        self.sessions = home / 'sessions'
        self.sessions.mkdir()
        self.rollout = self.sessions / 'rollout.jsonl'
        self.thread = {'id': 'thread', 'path': str(self.rollout)}
        self.rollout.write_text(json.dumps({'type': 'session_meta', 'payload': {'id': 'thread'}}) + '\n',
                                encoding='utf-8')

    def log(self, kind, turn='current', started_at=10):
        with self.rollout.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps({'type': 'event_msg', 'payload': {
                'type': kind, 'turn_id': turn, 'started_at': started_at}}) + '\n')

    def test_reads_exact_latest_open_turn_at_save(self):
        self.log('task_started')
        self.assertEqual(self.bridge.persisted_live_turn(self.thread, None, 20), 'current')
        self.assertEqual(self.bridge.persisted_live_turn(self.thread, 'current', 20), 'current')
        for turn, signal in (('wrong', 20), ('current', 9)):
            with self.subTest(turn=turn, signal=signal), self.assertRaisesRegex(
                    self.bridge.candidate.CandidateError, 'in-flight turn'):
                self.bridge.persisted_live_turn(self.thread, turn, signal)

    def test_ignores_closed_turn_and_rejects_another_thread(self):
        self.log('task_started')
        self.log('turn_aborted')
        with self.assertRaisesRegex(self.bridge.candidate.CandidateError, 'in-flight turn'):
            self.bridge.persisted_live_turn(self.thread, 'current', 20)
        with self.assertRaisesRegex(self.bridge.candidate.CandidateError, 'rollout thread mismatch'):
            self.bridge.persisted_live_turn(dict(self.thread, id='another'), None, 20)

    def test_new_turn_after_save_cannot_reuse_the_previous_halt(self):
        self.log('task_started')
        self.log('task_complete')
        self.log('task_started', 'later', started_at=21)
        with self.assertRaisesRegex(self.bridge.candidate.CandidateError, 'in-flight turn'):
            self.bridge.persisted_live_turn(self.thread, None, 20)

    def test_already_paused_or_usage_limited_goal_is_not_rewritten(self):
        self.log('task_started')
        observed_goal = {'threadId': 'thread', 'createdAt': 1, 'objective': 'Fixture'}
        state = {'status': 'halted', 'halted_at': time.time(), 'thread_id': 'thread', 'goal_id': 'goal',
                 'checkpoint': {'id': 'checkpoint'}, 'native_binding': {'goal_created_at': 1, 'objective': 'Fixture'}}
        control = {'epoch': 'epoch'}
        sample = {'action': 'SAVE_AND_STOP', 'policy': {'epoch': 'epoch', 'runId': 'run'}, 'at': 20,
                  'health': {'identityState': 'absent', 'liveIdentity': False}}
        root = self.sessions.parent
        core = SimpleNamespace(read_json=lambda path: control if path.name == 'control.json' else state,
                               validate_state=lambda _state: None, user_stop_pending=lambda _state: False)
        for status in ('paused', 'usageLimited'):
            with self.subTest(status=status):
                engine = SimpleNamespace(path=root / 'state.json', internal=lambda name: root / (status + name),
                                         verify_checkpoint=lambda _state, **_kwargs: None)
                runtime = SimpleNamespace(workflow=lambda **_kwargs: (core, engine), base=root,
                                          args=SimpleNamespace(run_id='run'))
                replies = {'thread/read': {'thread': self.thread},
                           'thread/goal/get': {'goal': dict(observed_goal, status=status)}}
                rpc = SimpleNamespace(call=lambda method, _params: replies[method])
                with (patch.object(self.bridge.candidate, 'lifecycle_lock', return_value=nullcontext()),
                      patch.object(self.bridge.candidate, 'watcher_command', return_value=sample)):
                    result = self.bridge.stop_main_turn(runtime, rpc, None, persisted=True)
                self.assertEqual(result['native_goal_status'], status)
                self.assertFalse(result['interrupt_requested'])


class AccountWakeStartupTests(unittest.TestCase):
    def setUp(self):
        self.bridge = load_bridge()
        self.choice = {'selection_id': 'a' * 32, 'identity': {'thread': 'startup-fixture'}}
        self.records = []
        self.moment = 0
        self.checks = 0
        self.disabled = False
        self.args = SimpleNamespace(expected_selection=self.choice['selection_id'], server_url='ws://127.0.0.1:5480')
        self.recovery = SimpleNamespace(
            runtime=None, state=lambda: {}, selection=lambda _state: self.read('selection'),
            listener_status=lambda _choice: 'not_running', listener_key=lambda _choice: 'fixture',
            core=SimpleNamespace(user_stop_pending=lambda _state: False),
            monitor=SimpleNamespace(identity=lambda _pid: {'state': 'live', 'startIdentity': 'fixture-start'}),
            read=self.read, write=lambda _key, marker: self.records.append(marker), evaluate=self.evaluate,
        )
        self.rpc = SimpleNamespace(event=self.event, call=lambda _method, _params: {
            'thread': {'id': 'startup-fixture', 'status': {'type': 'idle'}},
        })

    def test_detached_start_reports_missing_transport_before_attempting_launch(self):
        args = SimpleNamespace(codex=None, socket=None, server_url='ws://127.0.0.1:5480',
                               server_token_env='AGWF_STARTUP_FIXTURE_TOKEN')
        with (patch.dict('os.environ', {args.server_token_env: 'a' * 32}),
              patch.object(self.bridge.subprocess, 'run', return_value=SimpleNamespace(returncode=1)) as probe,
              patch.object(self.bridge.subprocess, 'Popen') as launch):
            result = self.bridge.start_selected_listener(args, None, {'listener': 'not_running'})
        self.assertEqual(result['listener'], 'transport_unavailable')
        self.assertIn('websockets 15+', result['reason'])
        self.assertIn('-I', probe.call_args.args[0])
        launch.assert_not_called()

    def test_detached_start_reports_missing_token_without_probing_or_launching(self):
        args = SimpleNamespace(codex=None, socket=None, server_url='ws://127.0.0.1:5480',
                               server_token_env='AGWF_STARTUP_FIXTURE_TOKEN')
        with (patch.dict('os.environ', {args.server_token_env: ''}),
              patch.object(self.bridge.subprocess, 'run') as probe,
              patch.object(self.bridge.subprocess, 'Popen') as launch):
            result = self.bridge.start_selected_listener(args, None, {'listener': 'not_running'})
        self.assertEqual(result['listener'], 'owner_token_unavailable')
        probe.assert_not_called()
        launch.assert_not_called()

    @property
    def states(self):
        return [record['state'] for record in self.records]

    def event(self, _wait):
        if self.checks:
            self.disabled = True
        return {}

    def read(self, name):
        return self.choice if name == 'selection' and not self.disabled else None

    def sleep(self, seconds):
        self.moment += seconds

    def evaluate(self, _rpc, _events):
        self.checks += 1
        return 'fixture_checked'

    def listen_with(self, responses, locks=None):
        clock = SimpleNamespace(time=lambda: self.moment, monotonic=lambda: self.moment, sleep=self.sleep)
        with (patch.object(self.bridge, 'time', clock),
              patch.object(self.bridge.candidate, 'lifecycle_lock', return_value=nullcontext(), side_effect=locks),
              patch.object(self.bridge, 'owner_connection', side_effect=responses) as attempts,
              redirect_stdout(io.StringIO())):
            result = self.bridge.listen(self.recovery, self.args)
        return result, attempts.call_count

    def test_startup_waits_for_the_current_lifecycle_lock_owner(self):
        busy = self.bridge.candidate.LifecycleBusy('fixture lock owned')
        result, attempts = self.listen_with([nullcontext(self.rpc)], locks=[busy, busy, nullcontext(), nullcontext()])
        self.assertEqual(attempts, 1)
        self.assertEqual(self.moment, 2)
        self.assertEqual(self.states, ['starting', 'connected'])
        self.assertEqual(self.records[-1]['last_check']['observed_at'], 2)
        self.assertEqual(result['listener'], 'stopped')

    def test_startup_lock_wait_does_not_restore_disabled_selection(self):
        def disable_during_sleep(seconds):
            self.moment += seconds
            self.disabled = True
        self.sleep = disable_during_sleep
        busy = self.bridge.candidate.LifecycleBusy('fixture lock owned')
        result, attempts = self.listen_with([], locks=[busy])
        self.assertEqual(attempts, 0)
        self.assertEqual(self.records, [])
        self.assertEqual(result['listener'], 'stopped')

    def test_startup_lock_wait_stops_at_the_readiness_deadline(self):
        busy = self.bridge.candidate.LifecycleBusy('fixture lock owned')
        with self.assertRaises(self.bridge.candidate.LifecycleBusy):
            self.listen_with([], locks=[busy] * (self.bridge.SHARED_STARTUP_READY_SECONDS + 1))
        self.assertEqual(self.moment, self.bridge.SHARED_STARTUP_READY_SECONDS)
        self.assertEqual(self.records, [])

    def test_late_owner_is_checked_then_listener_can_exit(self):
        result, attempts = self.listen_with([ConnectionError(), ConnectionError(), nullcontext(self.rpc)])
        self.assertEqual(attempts, 3)
        self.assertEqual(self.states, ['starting', 'waiting_for_owner', 'waiting_for_owner', 'connected'])
        self.assertEqual(self.checks, 1)
        self.assertEqual(self.records[-1]['last_check'], {'result': 'fixture_checked', 'observed_at': 3})
        self.assertEqual(result, {'selected': False, 'listener': 'stopped'})

    def test_unavailable_owner_expires_without_dispatch_check(self):
        with self.assertRaises(ConnectionError):
            self.listen_with(ConnectionError())
        self.assertEqual(self.moment, self.bridge.SHARED_STARTUP_READY_SECONDS)
        self.assertEqual(self.states[-1], 'startup_unavailable')
        self.assertFalse(self.checks)

    def test_off_during_readiness_wait_prevents_another_connection(self):
        def disable_during_sleep(seconds):
            self.moment += seconds
            self.disabled = True
        self.sleep = disable_during_sleep
        result, attempts = self.listen_with([ConnectionError()])
        self.assertEqual(attempts, 1)
        self.assertEqual(self.states, ['starting', 'waiting_for_owner'])
        self.assertEqual(result['listener'], 'stopped')

    def test_off_during_check_does_not_recreate_listener_record(self):
        def disable_during_check(_rpc, _events):
            self.disabled = True
            return 'thread_writer_busy'
        self.recovery.evaluate = disable_during_check
        result, _ = self.listen_with([nullcontext(self.rpc)])
        self.assertEqual(self.states, ['starting'])
        self.assertEqual(result['listener'], 'stopped')

    def test_unavailable_selected_thread_keeps_listener_and_records_reason(self):
        read_thread = self.rpc.call

        def thread_access(method, params):
            if not self.checks:
                raise self.bridge.RpcRefused(method, -32600, 'unavailable fixture thread')
            return read_thread(method, params)

        def evaluate(_rpc, _events):
            self.checks += 1
            return 'goal_unavailable_after_account_change' if self.checks == 1 else 'fixture_checked'

        def event(wait):
            if self.checks == 1:
                self.moment += 16
                return {'method': 'account/updated'}
            return self.event(wait)

        self.rpc.call = thread_access
        self.rpc.event = event
        self.recovery.evaluate = evaluate
        result, attempts = self.listen_with([nullcontext(self.rpc)])
        self.assertEqual(attempts, 1)
        self.assertEqual(self.states, ['starting', 'thread_access_unverified', 'connected'])
        self.assertEqual(self.records[1]['last_check']['result'], 'goal_unavailable_after_account_change')
        self.assertEqual(self.records[2]['last_check']['result'], 'fixture_checked')
        self.assertEqual(result['listener'], 'stopped')

    def test_busy_workflow_does_not_end_listener_or_retry_in_the_same_cycle(self):
        cleared = {'method': 'thread/goal/cleared', 'params': {'threadId': 'startup-fixture'}}

        def evaluate(_rpc, events):
            self.assertEqual(events, [cleared])
            self.checks += 1
            if self.checks == 1:
                raise self.bridge.candidate.LifecycleBusy('fixture lock owned')
            return 'goal_authority_changed'

        def event(wait):
            if not self.checks:
                return cleared
            if self.checks == 1:
                self.moment += 16
                return {}
            return self.event(wait)

        self.recovery.evaluate = evaluate
        self.rpc.event = event
        result, attempts = self.listen_with([nullcontext(self.rpc)])
        self.assertEqual(attempts, 1)
        self.assertEqual(self.checks, 2)
        self.assertEqual([row['last_check']['result'] for row in self.records[1:]],
                         ['lifecycle_busy', 'goal_authority_changed'])
        self.assertEqual(self.records[-1]['last_check']['observed_at'], 16)
        self.assertEqual(result['listener'], 'stopped')

    def test_repeated_quota_notification_rechecks_only_on_change_or_poll_deadline(self):
        def update(used):
            return {'method': 'account/rateLimits/updated', 'params': {'rateLimits': {
                'primary': {'usedPercent': used, 'windowDurationMins': 300, 'resetsAt': 1200}}}}

        first, newer = update(80), update(10)
        account = {'method': 'account/updated', 'params': {'authMode': 'chatgpt'}}
        events = iter([first, first, first, newer, newer, account, newer, newer])
        evaluations = []

        def event(_wait):
            next_event = next(events, None)
            if next_event is not None:
                return next_event
            if not self.moment:
                self.moment = 16
                return newer
            self.disabled = True
            return {}

        def evaluate(_rpc, actual):
            evaluations.append(actual)
            return 'fixture_checked'

        self.rpc.event = event
        self.recovery.evaluate = evaluate
        result, _ = self.listen_with([nullcontext(self.rpc)])
        self.assertEqual(evaluations, [[first], [newer], [account], [newer], []])
        self.assertEqual(result['listener'], 'stopped')

    def test_missing_quota_window_keeps_listener_until_next_check(self):
        evaluated_at = []

        def evaluate(_rpc, _events):
            evaluated_at.append(self.moment)
            if len(evaluated_at) == 1:
                self.bridge.usage_windows({'rateLimits': {'primary': None}})
            return 'fixture_checked'

        def event(_wait):
            if not evaluated_at:
                return {}
            if len(evaluated_at) == 1:
                self.moment += 4
                return {}
            self.disabled = True
            return {}

        self.recovery.evaluate = evaluate
        self.rpc.event = event
        result, attempts = self.listen_with([nullcontext(self.rpc)])
        self.assertEqual(attempts, 1)
        self.assertEqual(evaluated_at, [0, 16])
        self.assertEqual(self.records[1]['last_check'], {'result': 'quota_snapshot_unavailable',
            'observed_at': 0, 'reason': 'native quota windows missing', 'next_periodic_check_at': 15})
        self.assertEqual(self.records[2]['last_check']['result'], 'fixture_checked')
        self.assertEqual(result['listener'], 'stopped')


if __name__ == '__main__':
    unittest.main()
