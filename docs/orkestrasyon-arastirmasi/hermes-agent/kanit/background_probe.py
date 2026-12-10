"""Run real background dispatch and completion queue with gated synthetic children."""

import json
import os
import sys
import threading
import time
from pathlib import Path

checkout, root = (Path(arg).resolve() for arg in sys.argv[1:3])
mode = sys.argv[3]
groups = {'all': ['paired', 'paired', 'solo'], 'separate': ['A', 'B', 'C'], 'paired': ['paired', 'paired', 'solo']}
root.mkdir(parents=True, exist_ok=True)
os.environ['HERMES_HOME'] = str(root / 'profile')
os.environ['HERMES_RUNTIME_DIR'] = str(root / 'runtime')
sys.path.insert(0, str(checkout))

import pytest
from agent.subagents import background
from terminal_backends.process_registry import process_registry
from tests.tools.test_async_delegation import _drain_one, _grouped_fanout


def main():
    background._reset_for_tests()
    gates = [threading.Event() for _ in range(3)]
    tasks = [{'goal': f'fixture-{label} complete the inert acceptance task', 'group': group}
             for label, group in zip('ABC', groups[mode])]
    clock = time.monotonic()
    events = []

    def elapsed_ms():
        return round((time.monotonic() - clock) * 1000, 3)

    def drain(timeout):
        event = _drain_one(timeout)
        events.append({'at_ms': elapsed_ms(), 'event': None if event is None else {
            'id': event.get('delegation_id'), 'keys': sorted(event), 'group': event.get('group'),
            'task_indexes': [r['task_index'] for r in event['results']], 'status': event['status'],
        }})
        return None if event is None else events[-1]['event']['task_indexes']

    with pytest.MonkeyPatch.context() as patches:
        patches.setattr('agent.subagents.config._load_config', lambda: {'independent_completions': mode != 'all'})
        handle = _grouped_fanout(patches, tasks, gates)
        receipt_ms = elapsed_ms()
        assert handle['status'] == 'dispatched' and process_registry.completion_queue.empty()
        try:
            gates[0].set()
            assert drain(3.0 if mode == 'separate' else 0.20) == ([0] if mode == 'separate' else None)
            gates[2].set()
            assert drain(3.0 if mode != 'all' else 0.20) == ([2] if mode != 'all' else None)
            gates[1].set()
            assert drain(3.0) == {'all': [0, 1, 2], 'separate': [1], 'paired': [0, 1]}[mode]
            assert drain(0.20) is None
        finally:
            for gate in gates:
                gate.set()
    artifact = {'mode': mode, 'status': handle['status'], 'delegation_id': handle['delegation_id'],
                'units': handle.get('units', []), 'receipt_ms': receipt_ms, 'releases_in_order': [0, 2, 1],
                'events': events, 'model_requests': 0}
    (root / f'{mode}.json').write_text(json.dumps(artifact, indent=2), encoding='utf-8')
    print(mode, [entry['event']['task_indexes'] for entry in events if entry['event']])


if __name__ == '__main__':
    main()
