"""Pinned local fixture. Never connects to Codex, an account, or a real Goal.

Run with python -I -B. Emits JSON on stdout. The fixture owns its temporary
project and Windows worker identities. The only network-facing API is mocked.
"""
import contextlib
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch


PIN = '59b2ef20b460992b412ba6c06257feb5624a0ec8db0806ec1d11db47a4bcbc25'
PACKAGE = Path.home() / '.codex/workflow-releases/agent-workflow-v1-1/packages' / PIN / 'agent-workflow-v1-1'


def load(name, relative_path):
    spec = importlib.util.spec_from_file_location(name, PACKAGE / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def receipt(used, reset, name):
    def window(minutes):
        return {'windowDurationMins': minutes, 'usedPercent': used, 'resetsAt': reset}
    return dict(source='mcp__codex_app__get_usage_limits', sourceId='synthetic-' + name,
                observedAt=time.time(), result={'rateLimits': {
                    'limitId': 'codex', 'primary': window(300), 'secondary': window(10080)}})


def activation(run):
    now = time.time()
    objective = 'Isolated runtime fixture'
    event = dict(event_id='synthetic-event', exact_quote='Run the isolated runtime fixture.',
                 kind='explicit_task_authorization', source_kind='user_message', source_id='synthetic-source',
                 goal_id='synthetic-goal', thread_id='synthetic-thread', run_id=run,
                 scope=dict(kind='objective', id='synthetic-scope', objective=objective),
                 observed_at=now, source_created_at=now, original_turn_id='synthetic-turn',
                 observed_turn_id='synthetic-turn')
    return dict(authorization=event, objective=objective, interpretation='Synthetic fixture',
                source_message={key: event[key] for key in (
                    'source_kind', 'source_id', 'exact_quote', 'source_created_at', 'original_turn_id')},
                app_goal_observation=dict(goal_id=event['goal_id'], thread_id=event['thread_id'],
                                          status='active', source_kind='get_goal',
                                          source_id='synthetic-goal-read', observed_at=now),
                models={}, slot_limit=1, inventory=[], observed_at=now)


class Run:
    def __init__(self, project, name, monitor):
        self.project, self.name, self.monitor = project, name, monitor
        self.base = project / '.agent-workflow-v1-1/runs' / name
        self.watcher = self.base / 'watcher'
        self.identities = []
        self.command_count = 0

    def command(self, group, action, payload=None, usage=None, success=True):
        args = [sys.executable, '-I', '-B', '-X', 'utf8', str(PACKAGE / 'scripts/candidate.py'),
                '--manifest', str(PACKAGE / 'manifest.json'), '--manifest-sha256', PIN, '--version', '1.1',
                '--project', str(self.project), '--run-id', self.name, group, action]
        if usage is not None:
            source = self.project / (self.name + '-receipt.json')
            source.write_text(json.dumps(usage), encoding='utf-8')
            args += ['--usage-input', str(source)]
        proc = subprocess.run(args, text=True, encoding='utf-8', input=json.dumps(payload or {}),
                              capture_output=True, timeout=75)
        self.command_count += 1
        if success != (proc.returncode == 0):
            raise RuntimeError((group, action, proc.returncode, proc.stdout, proc.stderr))
        return json.loads(proc.stdout if success else proc.stderr)

    def wait(self, condition):
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            state = self.command('watcher', 'status')
            if condition(state):
                return state
            time.sleep(.1)
        raise RuntimeError(('watcher observation timed out', self.name, state))

    def observe_identity(self):
        marker = read(self.watcher / 'running.json')
        actual = self.monitor.identity(marker['pid'])
        assert actual['state'] == 'live' and actual['startIdentity'] == marker['startIdentity']
        self.identities.append((marker['pid'], marker['startIdentity']))
        return marker

    def stop_and_check(self):
        if self.watcher.is_dir():
            self.command('watcher', 'stop')
            self.wait(lambda r: r['health']['identityState'] not in ('matched', 'unknown'))
        observations = []
        for pid, started in self.identities:
            deadline = time.monotonic() + 8
            while True:
                actual = self.monitor.identity(pid)
                if actual['state'] == 'absent' or (
                        actual['state'] == 'live' and actual['startIdentity'] != started):
                    observations.append(dict(pid=pid, start_identity=started, final=actual['state']))
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError(('worker exit unverified', pid, started, actual))
                time.sleep(.05)
        return observations


def workflow_cycle(run, reset):
    first = receipt(10, reset, 'activation')
    start = run.command('workflow', 'activate', activation(run.name), first)
    assert start['status'] == 'active' and start['watcher']['healthy']
    owner = run.observe_identity()
    result = {'activate': start['status'], 'first_sample_matches': start['watcher']['sample_at'] == first['observedAt'],
              'owned_worker_pid': owner['pid'], 'refreshes': []}
    assert result['first_sample_matches']

    baseline = run.command('workflow', 'usage', dict(observed_at=first['observedAt'], **first['result']))
    assert baseline['action'] == 'CONTINUE'
    previous = first
    for i in range(4):
        fresh = receipt(10, reset, 'refresh-' + str(i))
        status = run.command('workflow', 'status', usage=fresh)['watcher']
        final = run.wait(lambda r: r.get('at') == fresh['observedAt'] and r['health']['healthy'])
        result['refreshes'].append(dict(
            previous_at=previous['observedAt'], supplied_at=fresh['observedAt'], returned_at=status['sample_at'],
            returned_healthy=status['healthy'], verified_current_at=final['at']))
        previous = fresh
    hot = receipt(85, reset, 'threshold')
    run.command('watcher', 'ingest', usage=hot)
    hold = run.wait(lambda r: r['action'] == 'SAVE_AND_STOP' and not r['health']['liveIdentity'])
    assert hold['exitReason'] == 'usage_threshold'
    refused = run.command('workflow', 'task', dict(id='fixture', role='implementer',
                          objective='Fixture', criteria=['Fixture']), success=False)
    assert 'only recovery commands' in refused['error']
    stop = run.command('workflow', 'stop')
    assert stop['action'] == 'SAVE_AND_STOP'
    doc = run.project / 'fixture-data.txt'
    doc.write_text('verified fixture artifact', encoding='utf-8')
    snapshot = run.command('workflow', 'snapshot', dict(writers_quiescent=True, next_action='End fixture.',
                                                        files=[doc.name]))
    assert snapshot['restore_verified']
    checkpoint = run.base / 'checkpoints' / snapshot['checkpoint']['id'] / 'files' / doc.name
    assert checkpoint.read_bytes() == doc.read_bytes()
    halt = run.command('workflow', 'halt', dict(inventory=[], observed_at=time.time(), owned_processes_stopped=True,
                                               stop_evidence='Empty fixture agent inventory and exited quota worker.'))
    after = run.command('workflow', 'status')['stop_report']
    assert halt['status'] == 'halted' and after['checkpoint']['status'] == 'verified'
    assert after['trigger'] == 'quota_wait' and read(run.base / 'state.json')['status'] == 'halted'
    result.update(threshold_action=hold['action'], threshold_exit=hold['exitReason'], work_refusal=refused['error'],
                  stopping_report=stop.get('stop_report'), snapshot_files=snapshot['files'],
                  checkpoint_match=True, halt=halt['status'], final_stop_report=after)
    return result


def manual_cycle(run, reset):
    first = receipt(15, reset, 'manual')
    run.command('watcher', 'start', usage=first)
    run.wait(lambda r: r['health']['healthy'])
    a = run.observe_identity()
    run.stop_and_check()
    previous = read(run.watcher / 'control.json')
    assert previous['active'] is False
    # Independent operator explicitly requests this fixture's second manual start.
    run.command('watcher', 'start')
    run.wait(lambda r: r['health']['healthy'])
    b = run.observe_identity()
    current = read(run.watcher / 'control.json')
    assert previous['epoch'] == current['epoch'] and current['active']
    assert a['workerToken'] != b['workerToken'] and not (run.base / 'state.json').exists()
    return dict(stopped_active=previous['active'], restarted_active=current['active'], same_epoch=True,
                reused_receipt=read(run.watcher / 'usage-source.json')['observedAt'] == first['observedAt'],
                distinct_worker_tokens=True, workflow_state_created=False)


def mocked_cases(candidate, wake):
    state = {'status': 'halted', 'usage_failure': {'diagnostic_code': 'rate_limit_wait'}}
    identity = {'thread': 'fixture', 'run': 'fixture'}
    selected = {'selection_id': 'fixture', 'identity': identity}
    wait, hold = {'check_after': 99}, {'wait': 'W', 'selection_id': 'fixture', 'goal_updated_at': 11}
    records = {'hold': hold}
    recovery = object.__new__(wake.Recovery)
    recovery.runtime = SimpleNamespace(paths={'references/operations.md': 'fixture'})
    recovery.core = SimpleNamespace(can_wait_for_resources=lambda _: True)
    recovery.state, recovery.engine = lambda: state, None
    recovery.selection = lambda _: selected
    recovery.read = lambda k: records.get(k)
    recovery.write = lambda k, v: records.update({k: v})
    recovery.wait_key = lambda s, w: 'W'
    recovery.goal = lambda r, i: {'updatedAt': 11}
    rpc = Mock()
    rpc.notifications = []
    def request(method, params):
        if method == 'thread/read':
            return {'thread': {'id': 'fixture', 'status': {'type': 'idle'}}}
        if method == 'turn/start':
            raise wake.RpcRefused(method, -32602)
        raise AssertionError(method)
    rpc.call.side_effect = request
    with patch.object(candidate, 'lifecycle_lock', lambda _: contextlib.nullcontext()), patch.object(
            candidate, 'execute_workflow_command', return_value={'resource_wait': wait}), patch.object(
            wake, 'account_id', return_value='fixture'):
        try:
            recovery.dispatch(rpc, selected, hold, 'fixture')
        except wake.RpcRefused as error:
            assert error.code == -32602
        else:
            raise AssertionError('expected explicit RPC refusal')
        after = recovery.evaluate(rpc, [])
        assert after == 'held_or_already_dispatched' and 'turn_id' not in records['hold']['dispatch']
    # Connection and owner are stubbed. The listener sees an ordinary contention error.
    listener = Mock()
    listener.selection.return_value = selected
    listener.listener_status.return_value = 'not_running'
    listener.read.side_effect = lambda key: selected if key == 'selection' else {}
    listener.monitor.identity.return_value = {'state': 'live', 'startIdentity': 'fixture'}
    listener.evaluate.side_effect = candidate.CandidateError('lifecycle operation already owned; inspect owner before recovery')
    endpoint = Mock()
    endpoint.event.return_value = {'method': 'account/updated'}
    endpoint.call.return_value = {'thread': {'id': 'fixture'}}
    with patch.object(candidate, 'lifecycle_lock', lambda _: contextlib.nullcontext()), patch.object(
            wake, 'AppServer', lambda _: contextlib.nullcontext(endpoint)):
        try:
            wake.listen(listener, [])
        except candidate.CandidateError as error:
            lock_error = str(error)
        else:
            raise AssertionError('contention did not escape listener')
    old = {'action': 'CONTINUE', 'health': {'healthy': True}}
    new = {'action': 'SAVE_AND_STOP', 'health': {'healthy': False}}
    with patch.object(candidate, 'watcher_command', side_effect=[old, new]):
        returned = candidate.renew_for_work(None, 'prepare')
    assert returned == new
    return {'rpc_error': -32602, 'dispatch_fields': sorted(records['hold']['dispatch']), 'next_evaluation': after,
            'listener_on_contention': type(listener.evaluate.side_effect).__name__, 'listener_error': lock_error,
            'renew_for_work_after_initial_continue': returned['action']}


def main():
    assert hashlib.sha256((PACKAGE / 'manifest.json').read_bytes()).hexdigest() == PIN
    manifest = read(PACKAGE / 'manifest.json')
    for name, sha in manifest['files'].items():
        assert hashlib.sha256((PACKAGE / name).read_bytes()).hexdigest() == sha
    candidate = load('candidate', 'scripts/candidate.py')
    monitor = load('monitor_fixture', 'private/limit-watcher/scripts/monitor.py')
    wake = load('wake_fixture', 'scripts/account_wake.py')
    result = {'manifest': PIN, 'source_files': len(manifest['files']), 'synthetic': True,
              'network_or_model_calls': False, 'recorded_at': time.time(), 'mocked': mocked_cases(candidate, wake)}
    root = Path(tempfile.mkdtemp(prefix='agwf-runtime-review-')).resolve()
    assert root.parent == Path(tempfile.gettempdir()).resolve() and root.name.startswith('agwf-runtime-review-')
    project = root / 'project'
    project.mkdir()
    runs = [Run(project, name, monitor) for name in ('workflow', 'manual')]
    try:
        reset = int(time.time()) + 86400
        result['workflow'] = workflow_cycle(runs[0], reset)
        result['manual'] = manual_cycle(runs[1], reset)
    finally:
        results, errors = {}, []
        for run in runs:
            try:
                results[run.name] = run.stop_and_check()
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            raise RuntimeError(('fixture preserved, exit not verified', str(root), errors))
        result['os_exit_checks'] = results
        result['cli_invocations'] = {r.name: r.command_count for r in runs}
        assert root.parent == Path(tempfile.gettempdir()).resolve() and not root.is_symlink()
        assert not any(p.is_symlink() or getattr(p, 'is_junction', lambda: False)() for p in root.rglob('*'))
        shutil.rmtree(root)
        result['temporary_root_removed'] = not root.exists()
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
