"""Run Goal-free Codex reference arms in fresh, isolated benchmark workspaces."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

from fixture import FILES, SPEC, acceptance, create

REPOSITORY = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPOSITORY / 'skills/agent-workflow-v1-1/scripts'))
from account_wake import AppServer

MODEL = 'gpt-6.2-sol'
EFFORT = 'medium'
MODULES = ('validation', 'pricing', 'quote')
SCHEMA = {'type': 'object', 'properties': {name: {'type': 'string'} for name in MODULES},
          'required': list(MODULES), 'additionalProperties': False}
TASK = '''Return the full source of the three short Python modules specified below.
An external runner will write the returned source to the three fixture files and
check it. Do not read, write or run anything through shell or file tools. Use only
the given specification and the assigned orchestration mode. Return source code
strings under validation, pricing and quote, without Markdown fences.\n\n''' + SPEC
SHAPE = {
    'codex-single': '''Session mode: single agent. Produce all three modules
yourself in this turn. Do not spawn agents or start a Goal.''',
    'codex-team': '''Session mode: native Codex delegation. In the same parent
turn start exactly two native implementation subagents in parallel, in fresh
contexts (no history fork). Use gpt-6.2-sol at medium effort for both. Name
them validation and pricing. Give each its relevant module requirements from
the specification and ask it to return complete module source as text, with
no shell or file calls. You own quote.py and integration. Wait for both
results, then return all three modules. Do not start a Goal, extra worker or
reviewer.''',
}


def usage_snapshot(rpc):
    raw = rpc.call('account/rateLimits/read', {})
    limits = (raw.get('rateLimitsByLimitId') or {}).get('codex') or raw.get('rateLimits') or {}
    windows = {window['windowDurationMins']: window for window in (limits.get('primary'), limits.get('secondary'))
               if isinstance(window, dict) and 'windowDurationMins' in window}
    return {str(minutes): {key: windows[minutes][key] for key in ('usedPercent', 'resetsAt')}
            for minutes in (300, 10080) if minutes in windows}


def finish_turn(rpc, thread, turn):
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        item = rpc.event(min(deadline - time.monotonic(), 10))
        if item.get('method') == 'item/tool/call' and 'id' in item:
            rpc.send({'id': item['id'], 'result': {'success': False, 'contentItems': []}})
        if item.get('method') == 'turn/completed':
            params = item['params']
            if params.get('threadId') == thread and params['turn']['id'] == turn:
                return params['turn']
    rpc.call('turn/interrupt', {'threadId': thread, 'turnId': turn})
    raise TimeoutError('Codex reference turn exceeded the bounded test duration')


def returned_modules(path, turn):
    on_turn, answer = False, None
    with path.open('rb') as f:
        for line in f:
            if not line.endswith(b'\n'):
                break
            row = json.loads(line)
            p = row['payload']
            if row['type'] == 'event_msg' and p.get('type') == 'task_started':
                on_turn = p.get('turn_id') == turn
            if on_turn and row['type'] == 'response_item' and p.get('type') == 'message' and p.get('role') == 'assistant':
                answer = ''.join(x['text'] for x in p.get('content', ()) if x.get('type') == 'output_text')
            if on_turn and row['type'] == 'event_msg' and p.get('type') == 'task_complete':
                break
    if not answer:
        raise ValueError('No structured assistant answer in the measured turn')
    output = json.loads(answer)
    if set(output) != set(MODULES) or not all(type(output[k]) is str and output[k].strip() for k in MODULES):
        raise ValueError('Incomplete module delivery')
    return output


def run(rpc, base, arm):
    before = usage_snapshot(rpc)
    if '300' not in before or before['300']['usedPercent'] >= 80:
        raise RuntimeError('5-hour quota has reached the benchmark stop threshold or is unavailable')
    work = base / arm
    create(work)
    start = rpc.call('thread/start', {'model': MODEL, 'allowProviderModelFallback': False, 'cwd': str(work),
                                      'approvalPolicy': 'never', 'sandbox': 'workspace-write',
                                      'config': {'model_reasoning_effort': EFFORT}})
    thread = start['thread']['id']
    if rpc.call('thread/goal/get', {'threadId': thread})['goal'] is not None:
        raise RuntimeError('reference thread is not Goal-free')
    began = time.monotonic()
    turn = rpc.call('turn/start', {'threadId': thread, 'model': MODEL, 'effort': EFFORT,
                                  'outputSchema': SCHEMA,
                                  'input': [{'type': 'text', 'text': TASK + '\n\n' + SHAPE[arm]}]})['turn']['id']
    final = finish_turn(rpc, thread, turn)
    elapsed = round(time.monotonic() - began, 3)
    record = rpc.call('thread/read', {'threadId': thread, 'includeTurns': False})['thread']
    delivery_error = None
    try:
        for name, value in returned_modules(Path(record['path']), turn).items():
            (work / f'{name}.py').write_bytes(value.encode('utf-8'))
    except (ValueError, OSError) as exc:
        delivery_error = type(exc).__name__ + ': ' + str(exc)[:180]
    result = {'arm': arm, 'thread_id': thread, 'turn_id': turn, 'turn_status': final.get('status'),
              'turn_error': (final.get('error') or {}).get('message'), 'delivery_error': delivery_error, 'elapsed_seconds': elapsed,
              'requested_model': MODEL, 'requested_effort': EFFORT,
              'goal_mode': 'none', 'rollout_path': record.get('path'), 'quota_before': before,
              'quota_after': usage_snapshot(rpc), 'acceptance': acceptance(work),
              'initial_sha256': {name: hashlib.sha256(body.encode('utf-8')).hexdigest()
                                 for name, body in FILES.items()}}
    (base / f'{arm}.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('arm', 'turn_status', 'delivery_error', 'elapsed_seconds')}
                     | {'accepted': result['acceptance']['passed']}, ensure_ascii=False), flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--binary', type=Path, required=True)
    cli.add_argument('--work', type=Path, required=True)
    cli.add_argument('--arm', choices=tuple(SHAPE), action='append')
    args = cli.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    command = [str(args.binary.resolve(strict=True)), 'app-server', '--listen', 'stdio://',
               '--disable', 'hooks', '--disable', 'plugins', '--enable', 'multi_agent_v2',
               '-c', f'agents.default_subagent_model="{MODEL}"',
               '-c', f'agents.default_subagent_reasoning_effort="{EFFORT}"']
    with AppServer(command) as rpc:
        for arm in args.arm or SHAPE:
            run(rpc, work, arm)


if __name__ == '__main__':
    main()
