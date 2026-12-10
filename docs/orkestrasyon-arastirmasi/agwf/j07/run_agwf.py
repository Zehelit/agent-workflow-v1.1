"""Run one real, Goal-free, pinned AGWF arm through the native Codex App Server."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time

from fixture import FILES, acceptance, create
from run_reference import AppServer, EFFORT, MODEL, SCHEMA, TASK, returned_modules, usage_snapshot


MODES = ('agwf-single', 'agwf-team')
STEPS = ('start', 'prepare', 'record', 'finish')
SUBTASKS = {
    'validation': 'Implement only validation.py. Return full module source as text, without fences. '
                  'Export exactly normalize(weight, subtotal), returning a pair of Decimal values. '
                  'Accept integer, finite float via str, decimal '
                  'string and Decimal. Reject bool, None, unsupported, malformed, nonfinite, weight <= 0 '
                  'and subtotal < 0 with ValueError. Do not read or write any files.',
    'pricing': 'Implement only pricing.py. Return full module source as text, without fences. Export price(weight, subtotal). '
               'The inputs already are validated Decimals. Subtotal >= 500 ships free. Otherwise '
               'first kg is 50, plus 12 per started kg beyond 1. Return Decimal. Do not read or write files.',
}
TOOL = {'type': 'function', 'name': 'j07_agwf', 'description': 'Run the pinned AGWF workflow step for J07.',
        'inputSchema': {'type': 'object', 'properties': {'step': {'enum': list(STEPS)},
                        'task': {'enum': list(SUBTASKS)}, 'submitted_message': {'type': 'string'}},
                        'required': ['step'], 'additionalProperties': False}}
COMMON = '''J07 benchmark authorization. The user asked to test the remaining AGWF arms. Use the actual
pinned AGWF through the j07_agwf tool. Before doing any task work, call native list_agents then
j07_agwf with step=start. Never create a Goal, use shell or file tools, or open additional roles.
Return source code under the supplied output schema. A separate runner will check the files.'''
TEAM = '''Use exactly two native implementer subagents. For each task (validation, then pricing), call
native list_agents, then j07_agwf step=prepare with task. Invoke native spawn_agent with the returned
arguments exactly, including message, model, reasoning_effort and fork_turns. Then call native
list_agents and j07_agwf step=record for that task. Set submitted_message to the exact plaintext
message you actually passed to spawn_agent, without reformatting. The persisted native call may
hide that plaintext. Do not repeat a changed or failed spawn. Start pricing without waiting for
validation to finish. Wait for the two outputs. Call native list_agents and
j07_agwf step=finish. Return their modules and implement quote.py yourself. Do not invoke ordinary
Codex delegation without completing the corresponding AGWF prepare and record steps.'''


def rows(path):
    with path.open('rb') as stream:
        for line in stream:
            if line.endswith(b'\n'):
                yield json.loads(line)


def seconds(timestamp):
    from datetime import datetime
    return datetime.fromisoformat(timestamp.replace('Z', '+00:00')).timestamp()


def as_object(value):
    if isinstance(value, list):
        value = ''.join(x.get('text', '') for x in value if isinstance(x, dict))
    return json.loads(value) if isinstance(value, str) else value


class Run:
    def __init__(self, root, arm, candidate, pin, receipt, origin):
        self.root, self.arm, self.receipt, self.origin = root, arm, receipt, origin
        self.team = arm == 'agwf-team'
        self.steps = []
        self.run_id = arm.replace('-', '_')
        self.candidate = [sys.executable, '-I', '-X', 'utf8', '-B', str(candidate), '--manifest',
                          str(candidate.parent.parent / 'manifest.json'), '--manifest-sha256', pin,
                          '--version', '1.1', '--project', str(root), '--run-id', self.run_id, 'workflow']
        self.prepared, self.recorded, self.finals, self.dispatch_provenance = {}, {}, {}, {}

    def wf(self, command, payload=None, with_usage=False):
        args = [*self.candidate, command]
        if with_usage:
            args += ['--usage-input', str(self.receipt)]
        process = subprocess.run(args, input=json.dumps(payload or {}, ensure_ascii=False), text=True,
                                 encoding='utf-8', capture_output=True, timeout=55,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            value = json.loads(process.stdout)
        except ValueError as exc:
            raise RuntimeError(f'{command}: missing structured result, exit={process.returncode}, '
                               f'diagnostic={process.stderr[:200]}') from exc
        self.steps.append({'command': command, 'exit': process.returncode,
                           'status': value.get('status'), 'state': value.get('state'),
                           'code': value.get('code'), 'error': value.get('error')})
        if process.returncode:
            raise RuntimeError(f'{command}: {value.get("code")}: {value.get("error")}')
        return value

    def native(self, name, task=None):
        calls, results = {}, []
        target = self.turn
        within = False
        for r in rows(self.path):
            p = r['payload']
            if r['type'] == 'event_msg' and p.get('type') == 'task_started':
                within = p.get('turn_id') == target
            if not within or r['type'] != 'response_item':
                continue
            if p.get('type') == 'function_call' and p.get('name') == name:
                calls[p['call_id']] = json.loads(p['arguments'])
            if p.get('type') == 'function_call_output' and p.get('call_id') in calls:
                args = calls[p['call_id']]
                if task is None or args.get('task_name') == task:
                    results.append((p['call_id'], seconds(r['timestamp']), args, as_object(p['output'])))
        if not results:
            raise RuntimeError(f'Fresh native {name} result is missing')
        return results[-1]

    def inventory(self, *, write=True):
        call, at, _, receipt = self.native('list_agents')
        if not 0 <= time.time() - at <= 60:
            raise RuntimeError('Native inventory receipt expired')
        mapping = {'running': 'running', 'idle': 'idle', 'interrupted': 'stopped'}
        statuses = {row['agent_name']: ('done' if isinstance(row['agent_status'], dict) else mapping[row['agent_status']])
                    for row in receipt['agents']}
        inv = dict(inventory=[dict(id=name, status=value) for name, value in statuses.items()], observed_at=at)
        if write:
            self.wf('inventory', inv | {'observation': dict(source_kind='collaboration.list_agents', source_id=call, receipt=receipt)})
        return inv, statuses, receipt

    def start(self):
        inv, _, _ = self.inventory(write=False)
        # The benchmark driver submits the real task as user-role input on the
        # user's behalf. Read the persisted input and timing from this thread.
        turn = None
        for r in rows(self.path):
            p = r['payload']
            if r['type'] == 'event_msg' and p.get('type') == 'task_started':
                turn = p.get('turn_id')
            if turn == self.turn and r['type'] == 'response_item' and p.get('type') == 'message' and p.get('role') == 'user':
                matches = [x.get('text', '') for x in p['content'] if 'J07 benchmark authorization.' in x.get('text', '')]
                if matches:
                    break
        else:
            raise RuntimeError('Persisted benchmark stimulus was not found')
        quote = matches[0]
        objective = 'J07 shipping fixture ' + self.arm
        source = dict(source_kind='user_message', source_id=self.turn + ':benchmark-stimulus', exact_quote=quote,
                      source_created_at=seconds(r['timestamp']), original_turn_id=self.turn)
        event = dict(source, kind='explicit_task_authorization', event_id=self.turn + ':j07', goal_id=None,
                     project=str(self.root), thread_id=self.thread, run_id=self.run_id, observed_turn_id=self.turn,
                     observed_at=time.time(), scope=dict(kind='objective', id=self.run_id, objective=objective))
        self.wf('activate', dict(objective=objective, authorization=event, source_message=source,
                                 interpretation='Recorded benchmark input supplied by the driver under direct user request ' + self.origin,
                                 models={MODEL: self.catalogue}, slot_limit=3 if self.team else 1, **inv), with_usage=True)
        self.wf('usage', with_usage=True)
        assignments = {task: dict(role='implementer', reason='Independent fixture module', depends_on=[], independent_review=False)
                       for task in SUBTASKS} if self.team else {}
        return self.wf('plan', dict(plan=dict(reason='J07 fixed experimental design', assignments=assignments)))

    def control(self, args):
        step, task = args['step'], args.get('task')
        if step == 'start':
            return self.start()
        if not self.team:
            raise ValueError('single agent does not delegate')
        _, statuses, receipt = self.inventory()
        if step == 'prepare':
            self.wf('task', dict(id=task, role='implementer', objective=SUBTASKS[task],
                                 criteria=['Return a complete implementation satisfying the assigned module specification.']))
            prepared = self.wf('prepare', dict(id=task, effort=EFFORT))
            signed = self.wf('dispatch-start', dict(id=task, intent_id=prepared['intent_id']))
            self.prepared[task] = signed['arguments']
            return signed['arguments']
        if step == 'record':
            call, _, submitted, actual = self.native('spawn_agent', task)
            message_evidence = 'native_persisted_plaintext'
            if isinstance(submitted.get('message'), str) and submitted['message'].startswith('gAAAA'):
                message = args.get('submitted_message')
                if not message:
                    raise RuntimeError('Native message is opaque; submit the actual plaintext sent in the call')
                submitted = dict(submitted, message=message)
                message_evidence = 'main_agent_submitted_plaintext_native_log_opaque'
            if submitted != self.prepared[task] or actual.get('task_name') != '/root/' + task:
                raise RuntimeError('native dispatch differs from the AGWF assignment')
            reconciled = self.wf('reconcile', dict(id=task, session_id=actual['task_name'], submitted_arguments=submitted,
                                                  receipt=actual, evidence='Native call ' + call + ' ' + message_evidence,
                                                  no_owned_work_running=False))
            self.recorded[task] = actual['task_name']
            self.dispatch_provenance[task] = dict(call=call, message=message_evidence,
                                                  message_sha256=hashlib.sha256(submitted['message'].encode('utf-8')).hexdigest())
            return reconciled
        if step == 'finish':
            if set(self.recorded) != set(SUBTASKS) or any(statuses.get(name) != 'done' for name in self.recorded.values()):
                raise RuntimeError('Both AGWF children must be reconciled and visibly completed')
            self.finals = {row['agent_name']: row['agent_status']['completed'] for row in receipt['agents']
                           if row['agent_name'] in self.recorded.values() and isinstance(row['agent_status'], dict)}
            return {'native_execution': 'done', 'accept_after_external_checks': True}
        raise ValueError('unsupported benchmark step')

    def await_turn(self, rpc):
        deadline = time.monotonic() + 155
        while time.monotonic() < deadline:
            item = rpc.event(2)
            if item.get('method') == 'item/tool/call' and 'id' in item:
                p = item['params']
                ok = True
                try:
                    if p['threadId'] != self.thread or p['tool'] != 'j07_agwf':
                        raise ValueError('unexpected dynamic tool')
                    value = self.control(p['arguments'])
                except (RuntimeError, KeyError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    value, ok = {'error': str(exc)}, False
                rpc.send({'id': item['id'], 'result': {'success': ok, 'contentItems': [
                    {'type': 'inputText', 'text': json.dumps(value, ensure_ascii=False)}]}})
            if item.get('method') == 'turn/completed':
                p = item['params']
                if p['threadId'] == self.thread and p['turn']['id'] == self.turn:
                    return p['turn']['status']
        rpc.call('turn/interrupt', {'threadId': self.thread, 'turnId': self.turn})
        return 'interrupted'

    def close(self, delivered):
        if not delivered:
            raise RuntimeError('No passing delivery; no AGWF acceptance recorded')
        if self.team:
            if set(self.finals) != set(self.recorded.values()) or len(self.finals) != 2:
                raise RuntimeError('AGWF native finish evidence is incomplete')
            with tempfile.TemporaryDirectory(prefix='j07-child-module-check-') as folder:
                fixture = Path(folder) / 'fixture'
                create(fixture)
                (fixture / 'quote.py').write_bytes((self.root / 'quote.py').read_bytes())
                for task, name in self.recorded.items():
                    path = fixture / f'{task}.py'
                    code, metadata = self.child_output(name)
                    ast.parse(code)
                    path.write_bytes(code.encode('utf-8'))
                    self.wf('observe-effective', dict(id=task, observation=metadata))
                checked = acceptance(fixture)
                if not checked['passed']:
                    raise RuntimeError('Native child module combination failed external acceptance: ' + checked['test_output'][:400])
            for task in self.recorded:
                self.wf('finish', dict(id=task, accepted=True,
                                       evidence='Both native child modules with the main integration independently passed all seven acceptance tests.'))
        else:
            self.wf('accept-local', dict(evidence='The external seven-test acceptance passed.'))
        self.wf('snapshot', dict(writers_quiescent=True, files=list(FILES), next_action='J07 result is ready for inspection.'))
        return self.wf('complete')

    def child_output(self, name):
        database = (Path.home() / '.codex/state_5.sqlite').as_uri() + '?mode=ro'
        with sqlite3.connect(database, uri=True) as db:
            match = db.execute('''SELECT t.id, t.rollout_path FROM thread_spawn_edges e JOIN threads t
                                ON t.id=e.child_thread_id WHERE e.parent_thread_id=? AND t.agent_path=?''',
                               (self.thread, name)).fetchall()
        if len(match) != 1:
            raise RuntimeError('Expected exactly one indexed child per AGWF task')
        child, path = match[0]
        history = list(rows(Path(path)))
        if history[0]['payload'].get('id') != child or history[0]['payload'].get('agent_path') != name:
            raise RuntimeError('Native child header does not match the AGWF task')
        context = [r['payload'] for r in history if r['type'] == 'turn_context']
        if not context or any((row.get('model'), row.get('effort')) != (MODEL, EFFORT) for row in context):
            raise RuntimeError('Native child model or effort was unavailable or differed')
        completed = [r['payload'] for r in history if r['type'] == 'event_msg' and r['payload'].get('type') == 'task_complete']
        if not completed or not isinstance(completed[-1].get('last_agent_message'), str):
            raise RuntimeError('Native completed child result is missing')
        metadata = dict(source_kind='native_session_metadata', source_id=child + ':' + context[0]['turn_id'],
                        session_id=name, model=MODEL, reasoning_effort=EFFORT)
        return completed[-1]['last_agent_message'], metadata


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--binary', type=Path, required=True)
    cli.add_argument('--candidate', type=Path, required=True)
    cli.add_argument('--pin', required=True)
    cli.add_argument('--receipt', type=Path, required=True)
    cli.add_argument('--origin', required=True, help='Captured direct user request identity in the original chat')
    cli.add_argument('--work', type=Path, required=True)
    cli.add_argument('--arm', choices=MODES, required=True)
    args = cli.parse_args()
    base = args.work.resolve()
    root = base / args.arm
    create(root)
    run = Run(root, args.arm, args.candidate.resolve(), args.pin, args.receipt.resolve(), args.origin)
    command = [str(args.binary.resolve(strict=True)), 'app-server', '--listen', 'stdio://', '--disable', 'hooks',
               '--disable', 'plugins', '--enable', 'multi_agent_v2', '--enable', 'multi_agent_v2_dynamic_tools',
               '-c', f'agents.default_subagent_model="{MODEL}"', '-c', f'agents.default_subagent_reasoning_effort="{EFFORT}"']
    with AppServer(command) as rpc:
        before = usage_snapshot(rpc)
        if len(before) != 2 or any(v['usedPercent'] >= 80 for v in before.values()):
            raise RuntimeError('AGWF usage reserve reached or unavailable')
        catalogue = rpc.call('model/list', {'limit': 100, 'includeHidden': True})['data']
        run.catalogue = [x['reasoningEffort'] for m in catalogue if m.get('model') == MODEL
                         for x in m['supportedReasoningEfforts'] if x['reasoningEffort'] == EFFORT]
        if run.catalogue != [EFFORT]:
            raise RuntimeError('Exact model and effort unavailable')
        entry = rpc.call('thread/start', {'model': MODEL, 'allowProviderModelFallback': False, 'cwd': str(root),
                                         'approvalPolicy': 'never', 'sandbox': 'workspace-write',
                                         'dynamicTools': [TOOL], 'config': {'model_reasoning_effort': EFFORT}})['thread']
        run.thread, run.path = entry['id'], Path(entry['path'])
        if rpc.call('thread/goal/get', {'threadId': run.thread})['goal'] is not None:
            raise RuntimeError('benchmark requires a Goal-free session')
        start = time.monotonic()
        prompt = f'{TASK}\n\n{COMMON}\n\n' + (TEAM if run.team else 'Work as the sole agent. Produce all three modules yourself.')
        run.turn = rpc.call('turn/start', {'threadId': run.thread, 'model': MODEL, 'effort': EFFORT, 'outputSchema': SCHEMA,
                                          'input': [{'type': 'text', 'text': prompt}]})['turn']['id']
        status = run.await_turn(rpc)
        elapsed = round(time.monotonic() - start, 3)
        error, closure = None, None
        try:
            for name, code in returned_modules(run.path, run.turn).items():
                (root / f'{name}.py').write_bytes(code.encode('utf-8'))
            closure = run.close(acceptance(root)['passed'])
        except (RuntimeError, ValueError, OSError, SyntaxError) as exc:
            error = str(exc)
        result = dict(arm=run.arm, thread_id=run.thread, turn_id=run.turn, turn_status=status,
                      delivery_error=error, elapsed_seconds=elapsed, requested_model=MODEL, requested_effort=EFFORT,
                      goal_mode='none', rollout_path=str(run.path), quota_before=before, quota_after=usage_snapshot(rpc),
                      acceptance=acceptance(root), agwf_manifest=args.pin, workflow_steps=run.steps, closure=closure,
                      dispatch_provenance=run.dispatch_provenance,
                      initial_sha256={name: hashlib.sha256(text.encode('utf-8')).hexdigest() for name, text in FILES.items()})
        (base / f'{run.arm}.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({k: result[k] for k in ('arm', 'turn_status', 'elapsed_seconds', 'delivery_error', 'closure')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
