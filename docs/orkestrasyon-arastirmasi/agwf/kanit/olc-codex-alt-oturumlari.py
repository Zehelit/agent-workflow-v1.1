"""Extract scoped usage from three recorded turns. Reads local Codex evidence only."""

import argparse
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import sqlite3


REPOSITORY = Path(__file__).resolve().parents[4]
EXTRACTOR = REPOSITORY / 'skills/agent-workflow-v1-1/tools/extract-usage.py'
PARENT = '01a22436-1206-75b3-bd7d-d0a84f2be084'
CHILDREN = {
    '01a22480-476f-7690-bd53-254d89c6e990',
    '01a22480-657b-7b90-ba06-7a1fe9574ecb',
    '01a22480-87c1-7660-a18e-30864de01179',
    '01a22508-d940-7941-8b78-f28c5a4118e3',
    '01a22508-f45d-7413-bb84-2019f976ec2b',
    '01a22509-10a6-7350-be5f-12df95acc238',
}
ROOT_TURNS = {
    'ilk_uc_ajan_kesildi': '01a22480-173c-7b51-8824-d1bd94816630',
    'ayni_ajanlara_devam': '01a2249a-3eb3-7601-b2d5-31a55106caeb',
    'yeni_uc_ajan_tamamlandi': '01a22508-84d9-7170-b953-e015dbf0a568',
}
TERMINAL = {'task_complete', 'turn_aborted'}


def load_extractor():
    spec = importlib.util.spec_from_file_location('agwf_usage', EXTRACTOR)
    usage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(usage)
    return usage


def locate(home):
    db = (home / 'state_5.sqlite').resolve().as_uri() + '?mode=ro'
    with sqlite3.connect(db, uri=True) as conn:
        rows = conn.execute('''
            SELECT id, rollout_path, agent_path FROM threads WHERE id = ?
            UNION ALL
            SELECT t.id, t.rollout_path, t.agent_path FROM thread_spawn_edges e
              JOIN threads t ON t.id = e.child_thread_id WHERE e.parent_thread_id = ?
        ''', (PARENT, PARENT)).fetchall()
    sources = {}
    session_roots = [home / name for name in ('sessions', 'archived_sessions') if (home / name).is_dir()]
    for thread, name, agent in rows:
        if thread != PARENT and thread not in CHILDREN:
            continue
        if thread in sources:
            raise ValueError('duplicate thread mapping')
        path = Path(name).resolve(strict=True)
        if not any(parent.samefile(root) for parent in path.parents for root in session_roots):
            raise ValueError('rollout outside the Codex session directories')
        sources[thread] = (path, agent or '/root')
    if set(sources) != {PARENT} | CHILDREN:
        raise ValueError('expected parent and child sessions missing from local index')
    return sources


def read_index(path, expected_thread):
    starts, ends, response_turns, spawns = {}, {}, {}, []
    with path.open('rb') as file:
        limit = path.stat().st_size
        first = json.loads(file.readline())
        head = first['payload']
        if (first['type'], head['id'], head['session_id']) != ('session_meta', expected_thread, PARENT):
            raise ValueError('session header does not match native ownership')
        if expected_thread != PARENT and head.get('parent_thread_id') != PARENT:
            raise ValueError('child header does not match the parent')
        line = 1
        current_turn = None
        while file.tell() < limit:
            raw = file.readline(limit - file.tell())
            if not raw.endswith(b'\n'):
                break
            line += 1
            row = json.loads(raw)
            payload = row['payload']
            at = row['timestamp']
            kind, event = row['type'], payload.get('type')
            if kind == 'event_msg' and event == 'task_started':
                current_turn = payload['turn_id']
                starts[current_turn] = (line, at)
            elif kind == 'event_msg' and event in TERMINAL:
                turn = payload['turn_id']
                ends[turn] = (line, at, event, file.tell())
                if turn == current_turn:
                    current_turn = None
            elif kind == 'token_usage_record' and payload.get('root_turn_id') in ROOT_TURNS.values():
                response_turns.setdefault(payload['root_turn_id'], set()).add(payload['turn_id'])
            elif (kind == 'response_item' and event == 'function_call'
                  and payload.get('name') == 'spawn_agent' and current_turn in ROOT_TURNS.values()):
                args = json.loads(payload['arguments'])
                spawns.append({'line': line, 'timestamp': at, 'turn': current_turn,
                               'task': args.get('task_name'), 'fork_turns': args.get('fork_turns'),
                               'model_and_effort_in_call': {'model', 'reasoning_effort'} <= args.keys()})
    return starts, ends, response_turns, spawns


def scoped_source(usage, path, agent, thread, index, root_turn):
    starts, ends, groups, _ = index
    turns = groups.get(root_turn, set())
    if not turns:
        return None
    if thread == PARENT and turns != {root_turn}:
        raise ValueError('main response scope differs from native root turn')
    ordered = sorted(turns, key=lambda turn: starts[turn][0])
    selected = [(starts[turn], ends[turn]) for turn in ordered]
    first, last = selected[0][0], selected[-1][1]
    result = usage.scan(dict(source_id=agent, path=str(path), thread_id=thread, session_id=PARENT,
                             task_id=agent, agent_path=agent, ranges=[[first[0], last[0]]],
                             prefix_bytes=last[3], requested_model=None, requested_effort=None,
                             main_client_selected=thread == PARENT))
    if result['reasons'] or {row['turn_id'] for row in result['responses']} != turns:
        raise ValueError(f"invalid scoped response evidence for {agent}: {result['reasons']}")
    response_ids = {row['response_id'] for row in result['responses']}
    result_summary = {
        'agent': agent, 'thread_id': thread, 'range': result['ranges'][0], 'pin': result['pin'],
        'model_and_effort_in_turn_context': sorted({(row['observed']['model'] or 'unknown',
                                                    row['observed']['effort'] or 'unknown')
                                                   for row in result['responses']}),
        'first_response': result['responses'][0]['usage'],
        'turns': [dict(start=a[1], end=b[1], end_state=b[2]) for a, b in selected],
        'response_count': result['response_count'], 'tokens': result['totals'],
        'tool_output_representation_bytes': result['tool_output_utf8_representation_bytes'],
        'tool_measurement_reasons': result['tool_reasons'],
    }
    return result_summary, response_ids


def wave(usage, sources, indexes, root_turn):
    result, prior = [], set()
    for thread, (path, agent) in sorted(sources.items(), key=lambda row: row[1][1]):
        scoped = scoped_source(usage, path, agent, thread, indexes[thread], root_turn)
        if scoped is None:
            continue
        summary, response_ids = scoped
        if prior.intersection(response_ids):
            raise ValueError('same response ID appears in multiple scoped sources')
        prior.update(response_ids)
        result.append(summary)
    if len(result) != 4 or sum(row['thread_id'] == PARENT for row in result) != 1:
        raise ValueError('expected one main thread and three child threads in each observed turn')
    children = [row for row in result if row['thread_id'] != PARENT]
    events = []
    for row in children:
        for interval in row['turns']:
            stamp = lambda key: datetime.fromisoformat(interval[key].replace('Z', '+00:00'))
            events.extend(((stamp('start'), 1), (stamp('end'), -1)))
    live, peak = 0, 0
    for _, delta in sorted(events):
        live += delta
        peak = max(peak, live)
    main = next(row for row in result if row['thread_id'] == PARENT)
    return dict(root_turn_id=root_turn, native_spawns=[row for row in indexes[PARENT][3] if row['turn'] == root_turn],
                peak_overlapping_child_turns=peak,
                child_responses=sum(row['response_count'] for row in children),
                main_responses=main['response_count'],
                child_tokens={key: sum(row['tokens'][key] for row in children) for key in main['tokens']},
                main_tokens=main['tokens'], sources=result)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--codex-home', type=Path, default=Path.home() / '.codex')
    args = cli.parse_args()
    usage = load_extractor()
    sources = locate(args.codex_home)
    indexes = {thread: read_index(path, thread) for thread, (path, _) in sources.items()}
    result = {label: wave(usage, sources, indexes, identity) for label, identity in ROOT_TURNS.items()}
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))


if __name__ == '__main__':
    main()
