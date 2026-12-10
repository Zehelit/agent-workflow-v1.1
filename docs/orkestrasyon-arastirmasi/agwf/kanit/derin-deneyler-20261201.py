"""Controlled AGWF source review. No Codex calls, watcher or model requests."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[4]
PACKAGE = ROOT / 'skills/agent-workflow-v1-1'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


w = load('deep_audit_workflow', PACKAGE / 'scripts/workflow.py')
usage = load('deep_audit_usage', PACKAGE / 'tools/extract-usage.py')
build = load('deep_audit_package', ROOT / 'tooling/build-candidate.py')
sys.path.insert(0, str(PACKAGE / 'scripts'))


class Fixture:
    def __init__(self, root, name, slots=2):
        self.root = root / name
        self.root.mkdir()
        self.run = name
        self.now = 1800000000
        self.engine = w.Workflow(self.root, root, lambda: self.now, state_base=self.root / 'audit-state', run_id=name)
        self.call('activate', objective='controlled fixture', models={'gpt-6.2-sol': ['medium', 'xhigh']},
                  slot_limit=slots, inventory=[{'id': '/root', 'status': 'running'}], observed_at=self.now,
                  **self.auth('fixture_start', 'explicit_task_authorization'))
        self.read_use()
        self.inventory()

    def auth(self, label, kind):
        event = dict(event_id=label, kind=kind, exact_quote='Synthetic test authorization only.',
                     source_kind='user_message', source_id=label, source_created_at=self.now,
                     original_turn_id=label, observed_turn_id=label, observed_at=self.now,
                     goal_id=None, thread_id='fixture-thread', project=str(self.root), run_id=self.run,
                     scope=dict(kind='objective', id='fixture_scope', objective='controlled fixture'))
        return dict(authorization=event, interpretation='Job-local fixture only.',
                    source_message={key: event[key] for key in w.SOURCE_FIELDS})

    def call(self, command, **payload):
        return self.engine.execute(command, payload)

    def refuse(self, command, reason, **payload):
        before = self.engine.path.read_bytes()
        try:
            self.call(command, **payload)
        except w.Error as e:
            if reason not in str(e) or self.engine.path.read_bytes() != before:
                raise AssertionError('unexpected refusal or state mutation') from e
            return {'code': e.code, 'message': str(e), 'state_unchanged': True}
        raise AssertionError('expected refusal')

    def read_use(self):
        return self.call('usage', observed_at=self.now, rateLimits={
            'primary': dict(windowDurationMins=300, usedPercent=10),
            'secondary': dict(windowDurationMins=10080, usedPercent=15)})

    def inventory_payload(self, *children):
        receipt = {'agents': [dict(agent_name=name, agent_status='running') for name in ('/root', *children)]}
        return dict(inventory=w.native_inventory(receipt), observed_at=self.now,
                    observation=dict(source_kind='collaboration.list_agents', source_id='fixture_inventory', receipt=receipt))

    def inventory(self, *children):
        return self.call('inventory', **self.inventory_payload(*children))

    def task(self, key, role='implementer'):
        return self.call('task', id=key, objective='Prepare one bounded deliverable.', role=role,
                         criteria=['Check the requested output.'])

    def snap(self, *files):
        return self.call('snapshot', files=list(files), writers_quiescent=True, next_action='Inspect the fixture.')


def run_workflow_cases(root):
    goal_less = Fixture(root, 'goal_less')
    goal_less.task('ready_task')
    goal_less.call('stop')
    goal_less.snap()
    goal_less.call('halt', **goal_less.inventory_payload(), owned_processes_stopped=True,
                   stop_evidence='synthetic process observation', usage_failure=dict(
                       at=goal_less.now, run_id=goal_less.run, epoch='fixture_epoch',
                       diagnostic_code='usage_receipt_expired', exit_reason='measurement_failure'))
    goal_less.now += 1
    goal_less.read_use()
    goal_less.inventory()
    expired = goal_less.refuse('resume', 'separate app goal observation required', usage_recovery=True)
    resume = goal_less.call('resume', **goal_less.auth('fixture_resume', 'explicit_goal_continuation'))
    status = goal_less.call('status')
    assert status['tasks']['ready_task'] == 'ready' and status['app_goal_observation'] is None

    capacity = Fixture(root, 'capacity')
    no_plan = capacity.task('first')
    first = capacity.call('prepare', id='first')
    bad_record = capacity.call('record', id='first', submitted_arguments=first['arguments'],
                               session_id='/root/first', receipt={'agent_id': '/root/other'})
    capacity.inventory()
    capacity.task('second')
    readiness = capacity.call('status')['readiness']
    assert readiness['free_slots'] == 1 and readiness['ready_tasks'] == ['second']
    denied = capacity.refuse('prepare', 'capacity exhausted', id='second')

    journal = Fixture(root, 'journal')
    journal.task('worker')
    pending = journal.call('prepare', id='worker')
    journal.call('dispatch-start', id='worker', intent_id=pending['intent_id'])
    journal.now += 1
    journal.inventory('/root/worker')
    evidence = dict(id='worker', no_owned_work_running=False, session_id='/root/worker',
                    submitted_arguments=pending['arguments'], evidence='controlled native receipt')
    missed = journal.refuse('reconcile', 'actual receipt identity must match observed session',
                            receipt={'agent_id': '/root/other'}, **evidence)
    exact = journal.call('reconcile', receipt={'agent_id': '/root/worker'}, **evidence)

    missing = Fixture(root, 'uncreated_plan')
    missing.call('plan', plan={'reason': 'One declared result', 'assignments': {'never_started': {
        'role': 'implementer', 'reason': 'Synthetic required work', 'depends_on': [], 'independent_review': True}}})
    missing.snap()
    closing = missing.call('complete')
    assert closing['status'] == 'complete' and closing['delivery']['status'] == 'pending'

    solo = Fixture(root, 'main_only', slots=1)
    solo.call('plan', plan={'reason': 'Scoped main-only result', 'assignments': {}})
    (solo.root / 'out.txt').write_bytes(b'fixture output\n')
    accepted = solo.call('accept-local', evidence='Fixture checks passed.')
    solo.snap('out.txt')
    finished = solo.call('complete')
    destination = root / 'restore_main_only'
    solo.call('restore', destination=str(destination))
    restored = (destination / 'files/out.txt').read_bytes()
    assert restored == b'fixture output\n' and accepted['status'] == finished['delivery']['status'] == 'accepted'

    prompts = {}
    for role in ['coordinator', 'architect', 'researcher', 'implementer', 'verifier']:
        one = Fixture(root, f'role_{role}')
        one.task('item', role)
        args = one.call('prepare', id='item')['arguments']
        prompts[role] = dict(message_utf8_bytes=len(args['message'].encode('utf-8')),
                             model=args['model'], effort=args['reasoning_effort'], fork_turns=args['fork_turns'])
    return dict(goal_less_expiry=dict(automatic=expired, direct=resume, preserved_task=status['tasks']['ready_task']),
                missing_plan_registration=no_plan, mismatched_direct_record=bad_record,
                readiness_omitted_owned_child=dict(readiness=readiness, prepare=denied),
                journal_receipt_identity=dict(mismatched=missed, matched=exact),
                missing_planned_delivery=dict(workflow_status=closing['status'], delivery=closing['delivery']),
                main_only_delivery=dict(workflow_status=finished['status'], delivery=finished['delivery'],
                                        restored_sha256=hashlib.sha256(restored).hexdigest()),
                prepared_role_payloads=prompts)


def run_measurement_cases(root):
    start, end = '2026-12-01T12:00:00Z', '2026-12-01T12:00:10Z'
    intervals = [dict(phase='implementation', task_id='one_agent', source_id=source,
                      authority='fixture', start=start, end=end) for source in ('a', 'b')]
    sources = []
    for source in ('a', 'b'):
        file = root / f'measurement-{source}.jsonl'
        tokens = dict(input_tokens=10, cached_input_tokens=0, cache_write_input_tokens=0, output_tokens=1,
                      reasoning_output_tokens=0, total_tokens=11)
        records = [dict(type='session_meta', timestamp=start, payload=dict(id='one_thread', session_id='one_session')),
                   dict(type='token_usage_record', timestamp=end,
                        payload=dict(thread_id='one_thread', session_id='one_session', turn_id='one_turn',
                                     response_id='response_' + source, usage=tokens, thread_token_usage=tokens))]
        file.write_bytes(''.join(json.dumps(record) + '\n' for record in records).encode('utf-8'))
        sources.append(dict(source_id=source, path=str(file), thread_id='one_thread', session_id='one_session',
                            task_id='one_agent', agent_path='/root', ranges=[[1, 2]], requested_model=None,
                            requested_effort=None, main_client_selected=True))
    unknown = dict(check_id='unknown', reason='fixture', passed=True, expected_response_count=None,
                   observed_response_count=None, expected_tool_output_bytes=None, observed_tool_output_bytes=None)
    run = dict(run_id='measurement_fixture', sources=sources, phases=intervals, coverage_gaps=[])
    exported = usage.extract(dict(runs=[run], comparison_pairs=[], checks=[unknown], evidence_pins=[]))
    phases = exported['runs'][0]['phases']
    assert phases['observed_wall_union_seconds'] == 10 and phases['observed_agent_interval_seconds_sum'] == 20
    assert exported['checks'][0]['passed'] is True
    return dict(wall_seconds=phases['observed_wall_union_seconds'],
                reported_agent_interval_seconds=phases['observed_agent_interval_seconds_sum'],
                raw_tokens=exported['runs'][0]['totals']['total_tokens'],
                missing_pair_passed=exported['checks'][0]['passed'])


def quota_account_observation(account_wake_path):
    bridge = load('deep_audit_account_wake', account_wake_path)

    class RpcFixture:
        def call(self, method, params):
            if method == 'account/read':
                return {'userId': 'fixture-user', 'account': {'type': 'chatgpt'}}
            if method == 'account/rateLimits/read':
                return {'ordinaryUsageAllowed': True, 'rateLimits': {
                    'primary': dict(windowDurationMins=300, usedPercent=10, resetsAt=1800001800),
                    'secondary': dict(windowDurationMins=10080, usedPercent=10, resetsAt=1800010800)}}
            raise AssertionError('unexpected RPC: ' + method)

    rpc = RpcFixture()
    try:
        snapshot = bridge.Recovery.current_quota(None, rpc, bridge.account_id(rpc))
    except bridge.QuotaSnapshotUnavailable as exc:
        return {'accepted': False, 'diagnostic': str(exc)}
    return {'accepted': True, 'snapshot_account_id': snapshot['snapshot_account_id']}


def main():
    with tempfile.TemporaryDirectory(prefix='agwf-deep-review-') as directory:
        root = Path(directory)
        result = dict(method='controlled local inputs, no native model calls',
                      workflow=run_workflow_cases(root), measurement=run_measurement_cases(root),
                      package=build.build(ROOT, root / 'rebuilt'),
                      quota_without_snapshot_account=quota_account_observation(PACKAGE / 'scripts/account_wake.py'))
    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
