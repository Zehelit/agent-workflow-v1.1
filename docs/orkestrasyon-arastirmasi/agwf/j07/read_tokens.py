"""Extract scoped native response accounting for completed benchmark arms."""

import argparse
import importlib.util
import json
from pathlib import Path
import sqlite3


REPOSITORY = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location('agwf_usage', REPOSITORY / 'skills/agent-workflow-v1-1/tools/extract-usage.py')
usage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usage)


def scope(path, thread, parent, turn, label):
    starts, ends, ids = {}, {}, set()
    native_names = []
    with path.open('rb') as stream:
        line = 0
        while raw := stream.readline():
            if not raw.endswith(b'\n'):
                break
            line += 1
            row = json.loads(raw)
            p = row['payload']
            if row['type'] == 'event_msg' and p.get('type') == 'task_started':
                starts[p['turn_id']] = line
            if row['type'] == 'event_msg' and p.get('type') in ('task_complete', 'turn_aborted'):
                ends[p['turn_id']] = (line, stream.tell(), p['type'])
            if row['type'] == 'token_usage_record' and p.get('root_turn_id') == turn:
                ids.add(p['turn_id'])
            if row['type'] == 'response_item' and p.get('type') == 'function_call' and p.get('name') == 'spawn_agent':
                q = json.loads(p['arguments'])
                native_names.append({'line': line, 'timestamp': row['timestamp'], 'task': q.get('task_name'),
                                     'fork_turns': q.get('fork_turns', q.get('fork_context'))})
    if not ids:
        return None
    ordered = sorted(ids, key=starts.__getitem__)
    first = starts[ordered[0]]
    end, bound, state = ends[ordered[-1]]
    report = usage.scan({'source_id': label, 'path': str(path), 'thread_id': thread, 'session_id': parent,
                         'task_id': label, 'agent_path': label, 'ranges': [[first, end]], 'prefix_bytes': bound,
                         'requested_model': None, 'requested_effort': None, 'main_client_selected': thread == parent})
    if report['reasons'] or {response['turn_id'] for response in report['responses']} != ids:
        raise ValueError(f'Scoped token validation failed for {label}: {report["reasons"]}')
    return {'agent': label, 'thread_id': thread, 'state': state, 'pin': report['pin'],
            'range': [first, end], 'response_count': report['response_count'], 'tokens': report['totals'],
            'settings': sorted({(row['observed']['model'] or 'unknown', row['observed']['effort'] or 'unknown')
                                for row in report['responses']}),
            'spawns': [call for call in native_names if first <= call['line'] <= end],
            'response_ids': {row['response_id'] for row in report['responses']}}


def measure(arm, home):
    parent = arm['thread_id']
    db = (home / 'state_5.sqlite').as_uri() + '?mode=ro'
    with sqlite3.connect(db, uri=True) as conn:
        children = conn.execute('''SELECT t.id, t.rollout_path, t.agent_path FROM thread_spawn_edges AS e
                                JOIN threads AS t ON t.id=e.child_thread_id WHERE e.parent_thread_id=?''',
                                (parent,)).fetchall()
    sources, seen = [], set()
    root_path = arm.get('rollout_path')
    for thread, path, label in [(parent, root_path, '/root'), *sorted(children)]:
        if not path or not Path(path).is_file():
            raise ValueError(f'Native record unavailable for {label}')
        s = scope(Path(path), thread, parent, arm['turn_id'], label)
        if s is None:
            raise ValueError(f'No scoped native responses for {label}')
        responses = s.pop('response_ids')
        if seen.intersection(responses):
            raise ValueError('Duplicate response id across sources')
        seen.update(responses)
        sources.append(s)
    totals = {field: sum(row['tokens'][field] for row in sources) for field in sources[0]['tokens']}
    arm_output = {k: v for k, v in arm.items() if k not in ('rollout_path', 'acceptance')}
    arm_output.update(acceptance_passed=arm['acceptance']['passed'], output_sha256=arm['acceptance']['output_sha256'],
                      sources=sources, response_count=len(seen), totals=totals)
    return arm_output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipts', type=Path, nargs='+')
    parser.add_argument('--codex-home', type=Path, default=Path.home() / '.codex')
    args = parser.parse_args()
    measurements = [measure(json.loads(path.read_bytes()), args.codex_home) for path in args.receipts]
    print(json.dumps(measurements, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
