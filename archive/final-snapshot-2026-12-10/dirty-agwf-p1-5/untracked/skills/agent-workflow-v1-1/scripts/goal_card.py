"""Read a delayed Continue from Codex's local native Goal history."""

from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3


CARD_ACTIVE = '<codex_internal_context source="user_goal">\nUser set goal status: "active".\n</codex_internal_context>'
CARD_PREFIX = '<codex_internal_context source="user_goal">'
MAX_TAIL = 32 * 1024 * 1024


def read_native_goal(home, thread, *, require, unlinked):
    database = home / 'goals_1.sqlite'
    unlinked(database)
    require(database.is_file(), 'native Goal store is unavailable')
    try:
        with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=1)) as conn:
            conn.execute('PRAGMA query_only=ON')
            return conn.execute(
                'SELECT goal_id, created_at_ms, objective, status FROM thread_goals WHERE thread_id = ?',
                (thread,)).fetchone()
    except sqlite3.Error as error:
        raise ValueError('native Goal store cannot confirm the Goal') from error


def read_card(state, observation, *, require, unlinked):
    binding = state.get('native_binding') or {}
    thread = binding.get('thread_id', '')
    require(state.get('status') == 'halted' and
            re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', thread) and
            os.environ.get('CODEX_THREAD_ID') == thread, 'Goal card recovery requires the halted run in its native chat')
    require(observation.get('status') == 'active' and observation.get('observed_turn_id'),
            'Goal card recovery requires an active native Goal and a current turn')
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').absolute()
    sessions = home / 'sessions'
    matches = list(sessions.glob(f'*/*/*/rollout-*-{thread}.jsonl'))
    require(len(matches) == 1, 'exact native Goal card rollout is unavailable')
    path, = matches
    unlinked(path)
    boundary = max(state['halted_at'], state['stopped_at'])
    before = read_native_goal(home, thread, require=require, unlinked=unlinked)
    require(before and before[0] and before[3] == 'active' and before[2] == binding['objective'] and
            before[1] // 1000 == binding['goal_created_at'] and before[1] / 1000 <= boundary,
            'native Goal changed or was paused before card recovery')
    with path.open('rb') as stream:
        header = json.loads(stream.readline(MAX_TAIL))
        require(header.get('type') == 'session_meta' and header.get('payload', {}).get('id') == thread,
                'native Goal card rollout belongs to another chat')
        size = stream.seek(0, os.SEEK_END)
        offset = max(0, size - MAX_TAIL)
        stream.seek(offset)
        if offset:
            stream.readline(MAX_TAIL)
        raw = stream.read(size - stream.tell())
        require(raw.endswith(b'\n'), 'native Goal card rollout has an incomplete record')

    pending = selected = None
    card_turn = latest_turn = None
    previous_ordinal = -1
    for line in raw.splitlines():
        record = json.loads(line)
        ordinal = record.get('ordinal')
        if type(ordinal) is not int:
            continue
        require(ordinal > previous_ordinal, 'native Goal card rollout order is ambiguous')
        previous_ordinal = ordinal
        payload = record.get('payload') or {}
        kind = payload.get('type')
        if record['type'] == 'response_item' and kind == 'message' and payload.get('role') == 'user':
            content = payload.get('content', [])
            text = content[0].get('text', '') if len(content) == 1 else ''
            if text.startswith(CARD_PREFIX):
                selected = pending = None
                card_turn = None
                if text == CARD_ACTIVE:
                    pending = (ordinal, hashlib.sha256(line).hexdigest())
        elif record['type'] == 'event_msg' and kind in {'thread_goal_updated', 'thread_goal_cleared'}:
            selected = None
            card_turn = None
            goal = payload.get('goal') or {}
            recorded_at = datetime.fromisoformat(record['timestamp']).timestamp()
            if (kind == 'thread_goal_updated' and pending and ordinal == pending[0] + 1 and
                    goal.get('threadId') == thread and goal.get('status') == 'active' and
                    goal.get('createdAt') == binding['goal_created_at'] and goal.get('objective') == binding['objective'] and
                    type(goal.get('updatedAt')) is int and boundary < goal['updatedAt'] <= recorded_at):
                selected = dict(source_kind='user_goal', source_id='rollout:' + pending[1],
                                goal_id=binding['goal_id'], thread_id=thread, goal_created_at=goal['createdAt'],
                                updated_at=goal['updatedAt'], rollout_ordinal=pending[0])
            pending = None
        elif record['type'] == 'event_msg' and kind == 'task_started':
            latest_turn = payload.get('turn_id')
            trigger = (payload.get('turn_attribution') or {}).get('turn_trigger')
            if selected and (trigger != 'goal' or not latest_turn):
                selected = None
            if selected and card_turn is None:
                card_turn = latest_turn
        elif record['type'] == 'event_msg' and kind in {'task_complete', 'turn_aborted', 'task_aborted'}:
            if payload.get('turn_id') == latest_turn:
                latest_turn = None

    require(selected and not pending and card_turn and latest_turn == observation['observed_turn_id'],
            'no uninterrupted Goal card authorization for the current native turn')
    require(before == read_native_goal(home, thread, require=require, unlinked=unlinked),
            'native Goal changed during card recovery')
    return dict(selected, turn_id=card_turn), before[0]
