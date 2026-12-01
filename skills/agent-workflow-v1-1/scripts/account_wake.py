"""Opt-in recovery of a checkpointed AGWF quota wait on the owning App Server."""

import argparse
from collections import deque
import hashlib
import ipaddress
from itertools import chain
import json
import os
from pathlib import Path
import queue
import re
import shlex
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import urlsplit

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import candidate


ACCOUNT_EVENTS = {'account/updated', 'account/login/completed', 'account/rateLimits/updated'}
THREAD_EVENTS = {'thread/goal/updated', 'thread/goal/cleared', 'thread/status/changed', 'turn/started', 'turn/completed'}
MAX_INPUT = 1024 * 1024
SHARED_STARTUP_READY_SECONDS = 30


class RpcRefused(RuntimeError):
    def __init__(self, method, code, message=None):
        self.code = code
        self.writer_busy = (method == 'thread/resume' and code == -32600
                            and isinstance(message, str)
                            and message.endswith(' already has an active writer'))
        super().__init__(f'{method} refused by App Server: {code}')


class QuotaSnapshotUnavailable(candidate.CandidateError):
    pass


class AppServer:
    def __init__(self, command):
        self.command = command
        self.sequence = 0
        self.messages = queue.Queue(maxsize=1024)
        self.notifications = deque()

    def __enter__(self):
        self.process = subprocess.Popen(
            self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        threading.Thread(target=self.read_messages, daemon=True).start()
        try:
            self.initialize()
            return self
        except BaseException:
            self.close()
            raise

    def initialize(self):
        self.call('initialize', {
            'clientInfo': {'name': 'agwf_account_wake', 'version': candidate.VERSION},
            'capabilities': {'experimentalApi': True}})
        self.send({'method': 'initialized'})

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()

    def __exit__(self, *exc):
        self.close()

    def read_messages(self):
        try:
            while line := self.process.stdout.readline(MAX_INPUT + 1):
                candidate.require(len(line) <= MAX_INPUT, 'oversized App Server message')
                self.messages.put(json.loads(line), timeout=1)
        except (OSError, ValueError, RuntimeError, queue.Full):
            pass
        finally:
            try:
                self.messages.put(None, timeout=1)
            except queue.Full:
                pass

    def send(self, value):
        self.process.stdin.write(json.dumps(value, ensure_ascii=True) + '\n')
        self.process.stdin.flush()

    def receive(self, timeout):
        try:
            value = self.messages.get(timeout=timeout)
        except queue.Empty:
            return {}
        if type(value) is not dict:
            raise ConnectionError('owning App Server disconnected or returned invalid JSON')
        return value

    def call(self, method, params):
        self.sequence += 1
        request_id = self.sequence
        self.send({'id': request_id, 'method': method, 'params': params})
        end = time.monotonic() + 10
        while time.monotonic() < end:
            response = self.receive(max(0, end - time.monotonic()))
            if response.get('id') == request_id and 'method' not in response:
                if 'error' in response:
                    error = response['error']
                    raise RpcRefused(method, error.get('code', 'unknown'), error.get('message'))
                candidate.require(type(response.get('result')) is dict, f'{method} returned invalid result')
                return response['result']
            if response.get('method') in ACCOUNT_EVENTS | THREAD_EVENTS and 'id' not in response:
                candidate.require(len(self.notifications) < 1024, 'App Server notification backlog exceeded')
                self.notifications.append(response)
        raise TimeoutError(f'{method} timed out on the owning App Server')

    def event(self, timeout):
        if self.notifications:
            return self.notifications.popleft()
        return self.receive(timeout)


class SharedAppServer(AppServer):
    """Connect to an explicitly configured, authenticated loopback owner."""

    def __init__(self, url, token_env):
        super().__init__(None)
        parsed = urlsplit(url or '')
        try:
            local = ipaddress.ip_address(parsed.hostname or '').is_loopback
        except ValueError:
            local = False
        candidate.require(parsed.scheme == 'ws' and local and parsed.port and parsed.path in ('', '/')
                          and not any((parsed.username, parsed.password, parsed.query, parsed.fragment)),
                          'shared owner requires an explicit numeric loopback WebSocket URL')
        candidate.require(type(token_env) is str and re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', token_env),
                          'shared owner requires the name of a bearer-token environment variable')
        self.url, self.token_env = url, token_env

    def bearer_token(self):
        token = os.environ.get(self.token_env, '')
        candidate.require(re.fullmatch(r'[A-Za-z0-9._~+/=-]{32,1024}', token),
                          'shared owner bearer token is unavailable or invalid')
        return token

    def __enter__(self):
        try:
            from websockets.exceptions import WebSocketException
            from websockets.sync.client import connect
        except ImportError:
            raise ValueError('shared owner mode requires the optional websockets 15+ client') from None
        self.connection_errors = (OSError, WebSocketException)
        token = self.bearer_token()
        try:
            self.connection = connect(self.url, additional_headers={'Authorization': 'Bearer ' + token},
                                      proxy=None, open_timeout=5, close_timeout=2, max_size=MAX_INPUT)
        except self.connection_errors:
            raise ConnectionError('could not authenticate the configured shared Codex owner') from None
        try:
            self.initialize()
        except BaseException:
            self.close()
            raise
        return self

    def close(self):
        try:
            self.connection.close()
        except self.connection_errors:
            pass

    def send(self, value):
        try:
            self.connection.send(json.dumps(value, ensure_ascii=True))
        except self.connection_errors:
            raise ConnectionError('shared Codex owner connection closed while sending') from None

    def receive(self, timeout):
        try:
            raw = self.connection.recv(timeout=timeout)
        except TimeoutError:
            return {}
        except self.connection_errors:
            raise ConnectionError('shared Codex owner connection closed while receiving') from None
        if type(raw) is not str:
            raise ConnectionError('shared Codex owner sent a non-text message')
        value = json.loads(raw)
        if type(value) is not dict:
            raise ConnectionError('shared Codex owner returned an invalid RPC message')
        return value


def account_id(rpc):
    reply = rpc.call('account/read', {'refreshToken': False})
    user = reply.get('userId')
    account = reply.get('account')
    if type(account) is not dict or account.get('type') != 'chatgpt' or type(user) is not str or not user.strip():
        return None
    return hashlib.sha256(('chatgpt:' + user).encode('utf-8')).hexdigest()


def usage_windows(reply):
    buckets = reply.get('rateLimitsByLimitId')
    rate = buckets.get('codex') if type(buckets) is dict else reply.get('rateLimits')
    if type(rate) is not dict or rate.get('limitId', 'codex') not in (None, 'codex'):
        raise QuotaSnapshotUnavailable('native Codex quota bucket required')
    windows = {}
    for name in ('primary', 'secondary'):
        window = rate.get(name)
        if type(window) is not dict:
            raise QuotaSnapshotUnavailable('native quota windows missing')
        duration, used, reset = (window.get(k) for k in ('windowDurationMins', 'usedPercent', 'resetsAt'))
        if not (type(duration) is int and duration in {300, 10080} and str(duration) not in windows
                and type(used) in (int, float) and 0 <= used <= 100
                and type(reset) is int and reset > 0):
            raise QuotaSnapshotUnavailable('invalid native quota window')
        windows[str(duration)] = window
    return windows


def ordinary_usage_blocker(quota):
    permission = quota['ordinary_usage_allowed']
    if permission is True:
        return None
    return 'ordinary_usage_not_allowed' if permission is False else 'ordinary_usage_permission_unverified'


def goal_stopped(events, thread, *, allow_usage_limited=False):
    accepted = {'active', 'usageLimited'} if allow_usage_limited else {'active'}
    for event in events:
        params = event.get('params', {})
        if params.get('threadId') != thread:
            continue
        method = event.get('method')
        if (method == 'thread/goal/cleared'
                or (method == 'thread/goal/updated' and params.get('goal', {}).get('status') not in accepted)
                or (method == 'turn/completed' and params.get('turn', {}).get('status') == 'interrupted')):
            return True
    return False


def goal_usage_counters(goal):
    counts = {key: goal.get(key) for key in ('tokensUsed', 'timeUsedSeconds')}
    return counts if all(type(value) is int and value >= 0 for value in counts.values()) else None


class Recovery:
    def __init__(self, runtime):
        self.runtime = runtime
        self.core, self.engine = runtime.workflow()
        self.monitor = candidate.load_module(
            'account_wake_monitor', runtime.paths['private/limit-watcher/scripts/monitor.py'])

    def path(self, name):
        path = self.runtime.base / ('account-wake-' + name + '.json')
        candidate.unlinked(path)
        return path

    def read(self, name):
        path = self.path(name)
        return candidate.read(path) if path.is_file() else None

    def write(self, name, value):
        self.core.write_json(self.path(name), value)

    def revoke_hold(self, hold):
        self.write('hold', dict(hold, revoked=True))
        return 'goal_authority_changed'

    def revoke_selection(self, selected):
        with candidate.lifecycle_lock(self.runtime):
            if self.selection(self.state()) == selected:
                hold = self.read('hold')
                if hold and hold.get('selection_id') == selected['selection_id']:
                    self.revoke_hold(hold)
                self.path('selection').unlink(missing_ok=True)
                self.path(self.listener_key(selected)).unlink(missing_ok=True)

    def revoke_cleared_selection(self, selected, events):
        thread = selected['identity']['thread']
        if not any(event.get('method') == 'thread/goal/cleared'
                   and event.get('params', {}).get('threadId') == thread for event in events):
            return False
        self.revoke_selection(selected)
        return True

    def state(self):
        return self.core.read_json(self.engine.path)

    def identity(self, state):
        binding = state.get('native_binding', {})
        if not binding:
            return None
        return dict(thread=state['thread_id'], goal=state['goal_id'], created=binding['goal_created_at'],
                    objective_sha=hashlib.sha256(state['objective'].encode('utf-8')).hexdigest(),
                    run=self.runtime.args.run_id, pin=self.runtime.pin)

    def matches_goal(self, goal, identity, *, usage_floor=None):
        if (type(goal) is not dict or goal.get('threadId') != identity['thread']
                or goal.get('createdAt') != identity['created'] or type(goal.get('updatedAt')) is not int
                or type(goal.get('objective')) is not str
                or hashlib.sha256(goal['objective'].encode('utf-8')).hexdigest() != identity['objective_sha']):
            return False
        if usage_floor is None:
            return True
        counts = goal_usage_counters(goal)
        return counts is not None and all(counts[key] >= usage_floor[key] for key in counts)

    def goal(self, rpc, identity, *, allow_usage_limited=False, usage_floor=None):
        goal = rpc.call('thread/goal/get', {'threadId': identity['thread']}).get('goal')
        accepted = {'active', 'usageLimited'} if allow_usage_limited else {'active'}
        return goal if self.matches_goal(goal, identity, usage_floor=usage_floor) and goal.get('status') in accepted else None

    def selection(self, state):
        identity = self.identity(state)
        selected = self.read('selection')
        return selected if identity and selected and selected.get('identity') == identity else None

    def select(self, rpc, thread):
        with candidate.lifecycle_lock(self.runtime):
            state = self.state()
            identity = self.identity(state)
            candidate.require(identity and identity['thread'] == thread and self.goal(rpc, identity)
                              and not self.core.user_stop_pending(state),
                              'select the exact thread of a current, active native goal')
            current = rpc.call('thread/read', {'threadId': thread, 'includeTurns': False})['thread']
            candidate.require(current.get('id') == thread and current.get('status', {}).get('type') in {'active', 'idle'},
                              'the configured App Server has not loaded the selected thread')
            selected = self.selection(state)
            if not selected or not selected.get('initial_account'):
                account = account_id(rpc)
                candidate.require(account, 'signed-in ChatGPT account identity required for selection')
                self.write('selection', dict(selected or {'identity': identity, 'selection_id': uuid.uuid4().hex},
                                             initial_account=account))
            return {'selected': thread, 'run_id': self.runtime.args.run_id}

    def listener_status(self, selected):
        if not selected:
            return 'disabled'
        marker = self.read(self.listener_key(selected))
        if not marker:
            return 'not_running'
        owner = marker['owner']
        process = self.monitor.identity(owner['pid'])
        if process.get('state') == 'unknown':
            return 'unverified'
        if process.get('startIdentity') != owner['startIdentity']:
            return 'not_running'
        age = time.time() - marker['checked_at']
        return marker['state'] if 0 <= age <= 30 else 'unverified'

    def listener_key(self, selected):
        selection_id = selected['selection_id']
        candidate.require(re.fullmatch('[a-f0-9]{32}', selection_id), 'invalid automatic resume selection ID')
        return 'listener-' + selection_id

    def manage(self, action, observation):
        candidate.require(type(observation) is dict, 'current-chat Goal observation must be an object')
        observed = observation.get('observed_at')
        goal = observation.get('goal')
        candidate.require(type(observed) in (int, float) and 0 <= time.time() - observed <= 60
                          and type(goal) is dict, 'fresh current-chat get_goal observation required')
        with candidate.lifecycle_lock(self.runtime):
            state = self.state()
            identity = self.identity(state)
            candidate.require(identity and goal.get('threadId') == identity['thread'],
                              'the run does not belong to the current chat')
            result = {'thread_id': goal['threadId'], 'run_id': identity['run'],
                      'goal_created_at': goal.get('createdAt'), 'goal_status': goal.get('status')}
            if not self.matches_goal(goal, identity):
                candidate.require(action == 'status', 'the run belongs to a previous Goal')
                return dict(result, enabled=False, listener='disabled', reason='different_goal')
            selected = self.selection(state)
            if action == 'on':
                candidate.require(goal['status'] == 'active' and not self.core.user_stop_pending(state)
                                  and state['status'] in {'active', 'halted'},
                                  'on requires a current active Goal without an explicit stop')
                if not selected:
                    selected = {'identity': identity, 'selection_id': uuid.uuid4().hex, 'initial_account': None}
                    self.write('selection', selected)
            elif action == 'off':
                self.path('selection').unlink(missing_ok=True)
                if selected:
                    self.path(self.listener_key(selected)).unlink(missing_ok=True)
                selected = None
            result = dict(result, enabled=bool(selected), listener=self.listener_status(selected),
                          account_verified=bool(selected and selected.get('initial_account')))
            if action == 'status' and selected:
                marker = self.read(self.listener_key(selected)) or {}
                if 'last_check' in marker:
                    result['last_check'] = marker['last_check']
            return result

    def disable(self):
        with candidate.lifecycle_lock(self.runtime):
            self.path('selection').unlink(missing_ok=True)
        return {'selected': False}

    def hook(self, event):
        selected = self.read('selection')
        if not selected or event.get('session_id') != selected['identity']['thread']:
            return {}
        name = event.get('hook_event_name')
        if name in {'SessionStart', 'Stop'}:
            self.write('hook', {'selection_id': selected['selection_id'], 'at': time.time()})
        elif name == 'PreToolUse':
            # Use only the native turn ID from the shell hook for this specific command.
            tool_input = event.get('tool_input')
            command = tool_input.get('command', tool_input.get('cmd', '')) if type(tool_input) is dict else ''
            if (type(command) is not str or not re.search(
                    r'\baccount_wake\.py\b.*\brecover\b', command, re.DOTALL)):
                return {}
            hold = self.read('hold') or {}
            dispatch = hold.get('dispatch', {})
            turn, claim = event.get('turn_id'), dispatch.get('claim')
            if (type(claim) is str and turn and turn == dispatch.get('turn_id')
                    and re.search(r'--claim\s+["\']?' + re.escape(claim) + r'\b', command)):
                self.write('turn', {'selection_id': selected['selection_id'], 'claim': claim,
                                    'turn_id': turn, 'at': time.time()})
        return {}

    def wait_key(self, state, wait):
        return {'failure': wait['failure'], 'windows': wait['blocking_windows'],
                'halted_at': state['halted_at'],
                'checkpoint_sha': hashlib.sha256(candidate.encoded(state['checkpoint'])).hexdigest()}

    def current_quota(self, rpc, account):
        try:
            reply = rpc.call('account/rateLimits/read', {})
        except RpcRefused as error:
            raise QuotaSnapshotUnavailable(str(error)) from error
        windows = usage_windows(reply)
        if account_id(rpc) != account:
            return None
        return {'windows': windows, 'ordinary_usage_allowed': reply.get('ordinaryUsageAllowed'),
                'snapshot_account_id': reply.get('accountId')}

    def verify_original_limited_wait(self, quota, wait, saved):
        """Prove a native wait that was first seen after Codex applied its limit."""
        path = self.runtime.base / 'watcher/usage-source.json'
        if not path.is_file() or time.time() >= wait['check_after']:
            return False
        candidate.unlinked(path)
        receipt = candidate.read(path)
        account = quota['snapshot_account_id']
        failure = wait['failure']
        return bool(type(account) is str and account
                    and receipt.get('accountKey') == hashlib.sha256(account.encode('utf-8')).hexdigest()
                    and receipt.get('epoch') == failure['epoch'] and receipt.get('runId') == failure['run_id']
                    and receipt.get('observedAt') == failure['at'] == saved.get('at')
                    and receipt.get('sourceId') == saved.get('usageSourceId'))

    def policy_allows(self, windows, state):
        now = time.time()
        control = self.monitor.load_control(self.runtime.base / 'watcher')
        candidate.require(control['epoch'] == state['usage_failure']['epoch'],
                          'account wake requires original watcher epoch')
        reading = self.monitor.UsageReading({int(k): v for k, v in windows.items()}, now)
        result = self.monitor.sample(control=control, measurer=lambda: reading, now=now,
                                     schedule=self.monitor.workflow_schedule(
                                         self.runtime.paths['scripts/workflow.py'],
                                         self.runtime.files['scripts/workflow.py']))
        return result['action'] != 'SAVE_AND_STOP'

    def observe(self, rpc, usage_input=None):
        state = self.state()
        selected = self.selection(state)
        verified_account = None
        if selected and state['status'] == 'active' and not selected.get('initial_account') and usage_input:
            path = Path(usage_input).absolute()
            candidate.unlinked(path)
            candidate.require(path.is_file() and path.stat().st_size <= MAX_INPUT,
                              'bounded native usage input required to verify the original account')
            receipt = self.monitor.read(path)
            control = self.monitor.load_control(self.runtime.base / 'watcher')
            self.monitor.normalize_usage(control, receipt)
            expected = receipt['result'].get('accountId')
            verified_account = account_id(rpc)
            actual = rpc.call('account/rateLimits/read', {}).get('accountId')
            if not verified_account or type(expected) is not str or not expected.strip() or actual != expected:
                return 'desktop_account_unverified'
        return self.evaluate(rpc, [], observe_only=True, verified_account=verified_account)

    def evaluate(self, rpc, events, *, observe_only=False, verified_account=None):
        state = self.state()
        selected = self.selection(state)
        pending = getattr(rpc, 'notifications', ())
        if selected and self.revoke_cleared_selection(selected, chain(events, pending)):
            return 'goal_authority_changed'
        if selected and not selected.get('initial_account') and state['status'] == 'active':
            if not self.goal(rpc, selected['identity']) or self.core.user_stop_pending(state):
                return 'goal_authority_changed'
            if observe_only and not verified_account:
                return 'desktop_account_receipt_required'
            if not observe_only:
                current = rpc.call('thread/read', {'threadId': selected['identity']['thread'], 'includeTurns': False})['thread']
                if current.get('id') != selected['identity']['thread'] or current.get('status', {}).get('type') not in {'active', 'idle'}:
                    return 'owner_thread_not_loaded'
            account = account_id(rpc)
            if observe_only and account != verified_account:
                return 'desktop_account_unverified'
            if account:
                with candidate.lifecycle_lock(self.runtime):
                    current = self.state()
                    if (self.selection(current) != selected or current['status'] != 'active'
                            or self.core.user_stop_pending(current)):
                        return 'goal_authority_changed'
                    self.write('selection', dict(selected, initial_account=account))
            return 'account_bound' if account else 'account_identity_unavailable'
        if (not selected or state['status'] != 'halted' or not self.core.can_wait_for_resources(state)
                or state.get('usage_failure', {}).get('diagnostic_code') != 'rate_limit_wait'):
            return 'no_selected_quota_wait'
        wait = candidate.execute_workflow_command(self.runtime, self.core, self.engine, 'status', {}).get('resource_wait')
        if not wait:
            return 'unverified_quota_wait'
        key = self.wait_key(state, wait)
        identity = selected['identity']
        previous_hold = self.read('hold')
        hold = previous_hold
        if hold and (hold.get('wait') != key or hold.get('selection_id') != selected['selection_id']):
            hold = None
        if hold and hold.get('revoked'):
            return 'goal_authority_changed'
        thread_id = identity['thread']
        try:
            result = rpc.call('thread/goal/get', {'threadId': thread_id})
        except RpcRefused as error:
            if error.code != -32600:
                raise
            result = {}
        if self.revoke_cleared_selection(selected, pending):
            return 'goal_authority_changed'
        native = result.get('goal')
        if (type(native) is dict and native.get('threadId') == thread_id
                and type(native.get('createdAt')) is int and type(native.get('updatedAt')) is int
                and identity['created'] < native['createdAt'] <= native['updatedAt']):
            self.revoke_selection(selected)
            return 'goal_authority_changed'
        goal = native if self.matches_goal(native, identity) and native.get('status') in {'active', 'usageLimited'} else None
        limited = bool(goal and goal['status'] == 'usageLimited')
        native_dispatch = (hold or {}).get('dispatch', {}).get('native_activation', False)
        allow_limited_event = not goal or limited or native_dispatch
        stopped = goal_stopped(events, thread_id, allow_usage_limited=allow_limited_event) or goal_stopped(
            getattr(rpc, 'notifications', ()), thread_id, allow_usage_limited=allow_limited_event)
        if not stopped and ('goal' not in result or (hold and native is None)):
            if hold:
                accessed_account = account_id(rpc)
                if not accessed_account:
                    return 'account_identity_unavailable'
                if accessed_account != hold['account']:
                    return 'goal_unavailable_after_account_change'
            if 'goal' not in result:
                return 'goal_access_unverified'
            thread = rpc.call('thread/read', {'threadId': thread_id, 'includeTurns': False})['thread']
            if thread.get('id') != thread_id or thread.get('status', {}).get('type') not in {'active', 'idle'}:
                return 'goal_access_unverified'
        if observe_only and not goal and not stopped:
            # A separate read-only client cannot attribute an inactive Goal to this quota wait.
            return 'native_goal_not_active'
        if (not goal or stopped
                or (hold and not self.matches_goal(goal, identity, usage_floor=hold.get('goal_usage')))
                or (hold and hold.get('native_usage_wait_observed') and not hold.get('dispatch') and not limited)
                or (hold and (goal['updatedAt'] < hold['goal_updated_at'] if limited or native_dispatch
                              else goal['updatedAt'] != hold['goal_updated_at']))):
            with candidate.lifecycle_lock(self.runtime):
                if self.selection(self.state()) == selected and self.read('hold') == previous_hold:
                    self.revoke_hold(hold or {'wait': key, 'selection_id': selected['selection_id']})
            return 'goal_authority_changed'
        if hold and hold.get('dispatch'):
            dispatch = hold['dispatch']
            if dispatch.get('turn_id'):
                return 'held_or_already_dispatched'
            return self.inspect_unconfirmed_wake(rpc, identity, goal, dispatch)
        if limited and not hold and observe_only:
            return 'original_quota_wait_unverified'
        if limited and hold and not hold.get('native_usage_wait_observed'):
            with candidate.lifecycle_lock(self.runtime):
                current = self.state()
                if (self.selection(current) != selected or not self.core.can_wait_for_resources(current)
                        or self.read('hold') != hold):
                    return 'hold_changed'
                hold = dict(hold, native_usage_wait_observed=True)
                self.write('hold', hold)
        account = account_id(rpc)
        if not account:
            return 'account_identity_unavailable'
        same_account = hold and hold['account'] == account
        if same_account and time.time() < wait['check_after']:
            return 'same_account'
        quota = self.current_quota(rpc, account)
        if quota is None:
            return 'account_changed_during_read'
        windows = quota['windows']
        if not hold:
            old = key['windows']
            saved = candidate.watcher_command(self.runtime, 'status')
            if (account != selected['initial_account'] or not old
                    or not all(windows[k]['resetsAt'] == reset and
                               windows[k]['usedPercent'] >= saved['windows'][k]['usedPercent']
                               for k, reset in old.items())):
                return 'original_blocking_account_unverified'
            thread = rpc.call('thread/read', {'threadId': identity['thread'], 'includeTurns': False})['thread']
            statuses = {'idle'} if limited else {'idle', 'notLoaded'}
            if thread.get('id') != identity['thread'] or thread.get('status', {}).get('type') not in statuses:
                return 'quota_stop_turn_still_running'
            if limited and not self.verify_original_limited_wait(quota, wait, saved):
                return 'original_quota_wait_unverified'
            with candidate.lifecycle_lock(self.runtime):
                current = self.state()
                if (self.selection(current) != selected or not self.core.can_wait_for_resources(current)
                        or current['status'] != 'halted' or self.wait_key(current, wait) != key):
                    return 'selection_or_checkpoint_changed'
                if self.read('hold') != previous_hold:
                    return 'hold_changed'
                armed = {'wait': key, 'selection_id': selected['selection_id'], 'account': account,
                         'goal_updated_at': goal['updatedAt'], 'goal_usage': goal_usage_counters(goal)}
                if limited:
                    if (self.goal(rpc, identity, allow_usage_limited=True) != goal or account_id(rpc) != account
                            or goal_stopped(getattr(rpc, 'notifications', ()), thread_id, allow_usage_limited=True)):
                        return 'goal_authority_changed'
                    self.engine.verify_checkpoint(current, current=True)
                    armed['native_usage_wait_observed'] = True
                self.write('hold', armed)
            return 'armed'
        if same_account and any(windows[duration]['resetsAt'] <= reset
                                for duration, reset in wait['blocking_windows'].items()):
            return 'same_account_reset_unverified'
        if blocker := ordinary_usage_blocker(quota):
            return blocker
        if not self.policy_allows(windows, state):
            return 'quota_still_blocks' if same_account else 'new_account_quota_still_blocks'
        if observe_only:
            return 'quota_allows_recovery'
        return self.dispatch(rpc, selected, hold, account, limited_goal=goal if limited else None)

    def inspect_unconfirmed_wake(self, rpc, identity, goal, dispatch):
        # History can distinguish waiting from active, but cannot attribute a turn to a lost reply.
        if account_id(rpc) != dispatch['account']:
            return 'wake_unconfirmed_account_changed'
        if goal['status'] == 'usageLimited':
            return 'wake_goal_still_usage_limited'
        turns = rpc.call('thread/turns/list', {'threadId': identity['thread'], 'limit': 1}).get('data')
        if not (type(turns) is list and len(turns) <= 1
                and all(type(turn) is dict and type(turn.get('id')) is str for turn in turns)):
            return 'wake_turn_history_unavailable'
        if turns and turns[0]['id'] != dispatch.get('previous_turn_id'):
            return 'wake_active_turn_unverified'
        return 'wake_active_no_new_turn_observed'

    def dispatch(self, rpc, selected, hold, account, *, limited_goal=None):
        identity = selected['identity']
        with candidate.lifecycle_lock(self.runtime):
            state = self.state()
            if (self.selection(state) != selected or not self.core.can_wait_for_resources(state)
                    or state['status'] != 'halted'
                    or self.read('hold') != hold):
                return 'selection_or_checkpoint_changed'
            wait = candidate.execute_workflow_command(self.runtime, self.core, self.engine, 'status', {}).get('resource_wait')
            if not wait or self.wait_key(state, wait) != hold['wait']:
                return 'selection_or_checkpoint_changed'
            thread = rpc.call('thread/read', {'threadId': identity['thread'], 'includeTurns': False})['thread']
            status = thread.get('status', {}).get('type')
            released_limited = (limited_goal is not None and status == 'notLoaded'
                                and bool(getattr(self.runtime.args, 'server_url', None)))
            if thread.get('id') != identity['thread'] or (status != 'idle' and not released_limited):
                return 'thread_not_idle'
            if account_id(rpc) != account:
                return 'account_changed_during_dispatch'
            goal = self.goal(rpc, identity, allow_usage_limited=limited_goal is not None,
                             usage_floor=hold.get('goal_usage'))
            if (not goal or (goal != limited_goal if limited_goal else goal['updatedAt'] != hold['goal_updated_at'])
                    or goal_stopped(getattr(rpc, 'notifications', ()), identity['thread'],
                                    allow_usage_limited=limited_goal is not None)):
                return self.revoke_hold(hold)
            quota = self.current_quota(rpc, account)
            if goal_stopped(getattr(rpc, 'notifications', ()), identity['thread'],
                            allow_usage_limited=limited_goal is not None):
                return self.revoke_hold(hold)
            if quota is None:
                return 'account_changed_during_dispatch'
            if blocker := ordinary_usage_blocker(quota):
                return blocker
            windows = quota['windows']
            if not self.policy_allows(windows, state):
                return 'quota_changed_during_dispatch'
            if account == hold['account'] and any(windows[duration]['resetsAt'] <= reset
                                                   for duration, reset in wait['blocking_windows'].items()):
                return 'same_account_reset_unverified'
            if limited_goal:
                # Joining a quota-limited thread doesn't activate its Goal. If Codex refuses
                # the writer, there has been no wake request and the hold can wait for release.
                try:
                    subscription = rpc.call('thread/resume', {
                        'threadId': identity['thread'], 'excludeTurns': True})['thread']
                except RpcRefused as error:
                    if error.writer_busy:
                        return 'thread_writer_busy'
                    raise
                if (subscription.get('id') != identity['thread']
                        or subscription.get('status', {}).get('type') != 'idle'):
                    return 'goal_authority_changed'
                if self.goal(rpc, identity, allow_usage_limited=True, usage_floor=hold.get('goal_usage')) != goal:
                    return self.revoke_hold(hold)
                turns_before = rpc.call('thread/turns/list', {'threadId': identity['thread'], 'limit': 1})['data']
                candidate.require(type(turns_before) is list and len(turns_before) <= 1
                                  and all(type(turn) is dict and type(turn.get('id')) is str
                                          and turn.get('status') != 'inProgress' for turn in turns_before),
                                  'need prior native turn identity before activation')
                if goal_stopped(getattr(rpc, 'notifications', ()), identity['thread'], allow_usage_limited=True):
                    return self.revoke_hold(hold)
            claim = uuid.uuid4().hex
            hold = dict(hold, dispatch={'claim': claim, 'account': account, 'claimed_at': time.time()})
            if limited_goal:
                hold['dispatch']['native_activation'] = True
                hold['dispatch']['previous_turn_id'] = turns_before[0]['id'] if turns_before else None
            self.write('hold', hold)
            instruction = (
                'AGWF quota recovery check. This is application tool output. In this same turn, '
                'follow the AGWF account-wake recovery instructions. Confirm the goal is still active, '
                'obtain fresh native usage and owned-agent inventory, and recover only this pinned run '
                f'after all checks pass. Run ID: {identity["run"]}. Claim: {claim}. '
                f'Pinned procedure: {self.runtime.paths["references/operations.md"]} '
                '(Account-switch recovery).')
            args = self.runtime.args
            if getattr(args, 'server_url', None):
                instruction += (f' For the pinned recover command use --server-url {args.server_url} '
                                f'--server-token-env {args.server_token_env} before recover. '
                                'Use the inherited environment variable without printing its value.')
            if limited_goal:
                return self.activate_limited_goal(rpc, identity, goal, hold, instruction, turns_before)
            result = rpc.call('turn/start', {
                'threadId': identity['thread'], 'input': [],
                'toolOutput': {'name': 'agwf_account_quota_recovery', 'retain': False,
                               'output': instruction},
            })
            turn = result.get('turn', {}).get('id')
            candidate.require(type(turn) is str and bool(turn), 'App Server did not identify the wake turn')
            if goal_stopped(getattr(rpc, 'notifications', ()), identity['thread']):
                return self.revoke_hold(hold)
            hold['dispatch']['turn_id'] = turn
            self.write('hold', hold)
            return 'wake_turn_dispatched'

    def activate_limited_goal(self, rpc, identity, goal, hold, instruction, turns_before):
        thread = identity['thread']
        rpc.call('thread/inject_items', {'threadId': thread, 'items': [
            {'type': 'message', 'role': 'developer', 'content': [{'type': 'input_text', 'text': instruction}]}
        ]})
        current = rpc.call('thread/read', {'threadId': thread, 'includeTurns': False})['thread']
        observed = self.goal(rpc, identity, allow_usage_limited=True, usage_floor=hold.get('goal_usage'))
        account = account_id(rpc)
        if (observed != goal
                or goal_stopped(getattr(rpc, 'notifications', ()), thread, allow_usage_limited=True)):
            return self.revoke_hold(hold)
        if (current.get('id') != thread or current.get('status', {}).get('type') != 'idle'
                or account != hold['dispatch']['account']):
            return 'goal_authority_changed'
        active = rpc.call('thread/goal/set', {'threadId': thread, 'status': 'active', 'origin': 'automatic'}).get('goal')
        candidate.require(self.matches_goal(active, identity, usage_floor=hold.get('goal_usage'))
                          and active['status'] == 'active'
                          and active['updatedAt'] >= goal['updatedAt'], 'native Goal activation was not confirmed')
        dispatch = hold['dispatch']
        dispatch['activation_updated_at'] = active['updatedAt']
        if goal_stopped(getattr(rpc, 'notifications', ()), thread, allow_usage_limited=True):
            return self.revoke_hold(hold)
        self.write('hold', hold)
        previous = turns_before[0]['id'] if turns_before else None
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            turns = rpc.call('thread/turns/list', {'threadId': thread, 'limit': 1}).get('data')
            events = getattr(rpc, 'notifications', ())
            if goal_stopped(events, thread, allow_usage_limited=True):
                return self.revoke_hold(hold)
            if type(turns) is list and len(turns) == 1 and type(turns[0]) is dict:
                turn_id = turns[0].get('id')
                if type(turn_id) is str and turn_id and turn_id != previous and any(
                       event.get('method') == 'turn/started' and event.get('params', {}).get('threadId') == thread
                       and event['params'].get('turn', {}).get('id') == turn_id for event in events):
                    dispatch['turn_id'] = turn_id
                    self.write('hold', hold)
                    return 'native_goal_activated'
            time.sleep(.1)
        return 'native_goal_activation_turn_unverified'

    def recover(self, rpc, claim, usage_path):
        state = self.state()
        selected = self.selection(state)
        hold = self.read('hold')
        dispatch = (hold or {}).get('dispatch', {})
        candidate.require(selected and hold and hold['selection_id'] == selected['selection_id']
                          and not hold.get('revoked') and dispatch.get('claim') == claim
                          and dispatch.get('turn_id') and 0 <= time.time() - dispatch['claimed_at'] <= 300,
                          'fresh account wake turn claim required')
        identity = selected['identity']

        def check_turn():
            try:
                turns = rpc.call('thread/turns/list', {'threadId': identity['thread'], 'limit': 1}).get('data')
            except RpcRefused as error:
                if error.code != -32601:
                    raise
                # Hosts without paginated turn reads can still attest via the exact shell call.
                receipt = self.read('turn') or {}
                thread = rpc.call('thread/read', {'threadId': identity['thread'], 'includeTurns': False})['thread']
                verified = (receipt.get('selection_id') == selected['selection_id']
                            and receipt.get('claim') == claim and receipt.get('turn_id') == dispatch['turn_id']
                            and dispatch['claimed_at'] <= receipt.get('at', 0) <= time.time()
                            and thread.get('id') == identity['thread'] and thread.get('status', {}).get('type') == 'active')
            else:
                verified = (type(turns) is list and len(turns) == 1 and turns[0].get('id') == dispatch['turn_id']
                            and turns[0].get('status') == 'inProgress')
            if goal_stopped(getattr(rpc, 'notifications', ()), identity['thread']):
                self.revoke_hold(hold)
                raise ValueError('native Goal stop observed before committing account wake recovery')
            candidate.require(verified, 'the dispatched recovery turn is no longer the current running turn')

        def check_identity(current, wait, receipt):
            candidate.require(self.selection(current) == selected and self.read('hold') == hold
                              and self.core.can_wait_for_resources(current)
                              and self.wait_key(current, wait) == hold['wait'],
                              'quota wait, checkpoint or selection changed')
            account = account_id(rpc)
            candidate.require(account and account == dispatch['account'],
                              'the account observed for automatic recovery changed')
            quota = self.current_quota(rpc, account)
            candidate.require(quota is not None and not ordinary_usage_blocker(quota)
                              and receipt['result'].get('ordinaryUsageAllowed') is True,
                              'ordinary included Codex usage is not verified for automatic recovery')
            snapshot_account = quota['snapshot_account_id']
            candidate.require(type(snapshot_account) is str and bool(snapshot_account.strip())
                              and receipt['result'].get('accountId') == snapshot_account,
                              'recovery usage receipt belongs to a different or unavailable account')
            windows = quota['windows']
            agent_windows = usage_windows(receipt['result'])
            candidate.require(windows and all(
                windows[k]['resetsAt'] == agent_windows[k]['resetsAt']
                and windows[k]['usedPercent'] <= agent_windows[k]['usedPercent']
                for k in windows), 'new native quota observation differs; refresh the usage receipt')
            goal = self.goal(rpc, identity, usage_floor=hold.get('goal_usage'))
            activation_at = dispatch.get('activation_updated_at')
            if not goal or not (goal['updatedAt'] >= activation_at if activation_at is not None
                                else goal['updatedAt'] == hold['goal_updated_at']):
                self.revoke_hold(hold)
                raise ValueError('native Goal paused, replaced, updated or cleared during account wake')
            check_turn()
            return account != hold['account']

        goal = self.goal(rpc, identity, usage_floor=hold.get('goal_usage'))
        if not goal:
            with candidate.lifecycle_lock(self.runtime):
                if self.read('hold') == hold:
                    self.revoke_hold(hold)
        candidate.require(goal, 'native Goal is no longer the same active goal')
        observation = dict(state['app_goal_observation'], status='active', source_kind='get_goal',
                           source_id='app-server:thread/goal/get:' + uuid.uuid4().hex,
                           observed_at=time.time(), updated_at=goal['updatedAt'])
        result = candidate.execute_workflow_command(
            self.runtime, self.core, self.engine, 'resume',
            {'resource_recovery': True, 'app_goal_observation': observation}, usage_path,
            account_recheck=check_identity)
        with candidate.lifecycle_lock(self.runtime):
            if self.selection(self.state()) == selected and self.read('hold') == hold:
                self.write('selection', dict(selected, initial_account=dispatch['account']))
        return result


def listen(recovery, args):
    ready_deadline = time.monotonic() + SHARED_STARTUP_READY_SECONDS if args.expected_selection and args.server_url else None

    def selection_by_id(selection_id):
        selected = recovery.read('selection')
        return selected if selected and selected['selection_id'] == selection_id else None

    while True:
        if ready_deadline is not None and not selection_by_id(args.expected_selection):
            return {'selected': False, 'listener': 'stopped'}
        try:
            with candidate.lifecycle_lock(recovery.runtime):
                state = recovery.state()
                chosen = recovery.selection(state)
                candidate.require(chosen and recovery.listener_status(chosen) == 'not_running',
                                  'selection missing or its listener already exists')
                candidate.require(not args.expected_selection or chosen['selection_id'] == args.expected_selection,
                                  'the startup selection changed before listener launch')
                candidate.require(not recovery.core.user_stop_pending(state), 'the selected run has an explicit stop')
                process = recovery.monitor.identity(os.getpid())
                candidate.require(process.get('state') == 'live', 'cannot identify the listener process')
                listener_key = recovery.listener_key(chosen)
                marker = {'owner': {'pid': os.getpid(), 'startIdentity': process['startIdentity']}}
                recovery.write(listener_key, dict(marker, state='starting', checked_at=time.time()))
            break
        except candidate.LifecycleBusy:
            remaining = ready_deadline - time.monotonic() if ready_deadline is not None else 0
            if remaining <= 0:
                raise
            time.sleep(min(1, remaining))

    def current_selection():
        return selection_by_id(chosen['selection_id'])

    previous, connected = None, False
    pending_stop = None
    startup_delay = 1
    while current_selection():
        try:
            with owner_connection(args) as rpc:
                hook_marker, due, health_due = None, 0, 0
                connection_state = 'starting'
                last_rate_limits = None
                while selected := current_selection():
                    thread_id = selected['identity']['thread']
                    event = rpc.event(2)
                    inspected = False
                    if time.monotonic() >= health_due:
                        try:
                            reply = rpc.call('thread/read', {'threadId': thread_id, 'includeTurns': False})
                        except RpcRefused as error:
                            if error.code != -32600:
                                raise
                            connection_state = 'thread_access_unverified'
                        else:
                            candidate.require(reply.get('thread', {}).get('id') == thread_id,
                                              'listener App Server does not own this chat')
                            connected = True
                            runtime_status = reply['thread'].get('status', {}).get('type')
                            connection_state = 'connected' if runtime_status in {'idle', 'active'} else 'thread_not_loaded'
                        if not current_selection():
                            break
                        health_due = time.monotonic() + 15
                        inspected = True
                    method = event.get('method')
                    relevant = (method in ACCOUNT_EVENTS or (
                        method in THREAD_EVENTS and event.get('params', {}).get('threadId') == thread_id))
                    if method == 'account/rateLimits/updated':
                        rate_limits = event.get('params')
                        relevant = rate_limits != last_rate_limits
                        last_rate_limits = rate_limits
                    elif method in ACCOUNT_EVENTS:
                        last_rate_limits = None
                    if goal_stopped([event], thread_id, allow_usage_limited=True):
                        if pending_stop is None or method == 'thread/goal/cleared':
                            pending_stop = event
                    current_marker = recovery.read('hook')
                    if relevant or current_marker != hook_marker or time.monotonic() >= due:
                        events = [pending_stop] if pending_stop else ([event] if relevant else [])
                        quota_error = None
                        try:
                            result = recovery.evaluate(rpc, events)
                        except candidate.LifecycleBusy:
                            result = 'lifecycle_busy'
                        except QuotaSnapshotUnavailable as error:
                            result = 'quota_snapshot_unavailable'
                            quota_error = str(error)
                        except RpcRefused as error:
                            result = str(error)
                        else:
                            pending_stop = None
                        if result != previous:
                            print(json.dumps({'accountWake': result}), flush=True)
                        previous, hook_marker, due = result, current_marker, time.monotonic() + 15
                        observed_at = time.time()
                        marker['last_check'] = {'result': result, 'observed_at': observed_at}
                        if quota_error is not None:
                            marker['last_check'].update(reason=quota_error, next_periodic_check_at=observed_at + 15)
                        inspected = True
                    if inspected:
                        try:
                            with candidate.lifecycle_lock(recovery.runtime):
                                if current_selection():
                                    recovery.write(listener_key, dict(marker, state=connection_state,
                                                                      checked_at=time.time()))
                        except candidate.LifecycleBusy:
                            pass  # The current owner keeps exclusive write access until the next check.
        except (ConnectionError, TimeoutError):
            if not current_selection():
                break
            if not connected:
                remaining = ready_deadline - time.monotonic() if ready_deadline is not None else 0
                if remaining > 0:
                    recovery.write(listener_key, dict(marker, state='waiting_for_owner', checked_at=time.time()))
                    time.sleep(min(startup_delay, remaining))
                    if not current_selection():
                        break
                    startup_delay = min(startup_delay * 2, 4)
                    if time.monotonic() < ready_deadline:
                        continue
                recovery.write(listener_key, dict(marker, state='startup_unavailable', checked_at=time.time()))
                raise
            recovery.write(listener_key, dict(marker, state='disconnected', checked_at=time.time()))
            if previous != 'owning_app_server_disconnected':
                previous = 'owning_app_server_disconnected'
                print(json.dumps({'accountWake': previous}), flush=True)
            # Reconnect to the same owner endpoint. An outstanding
            # dispatch stays claimed because the prior response may have been lost.
            time.sleep(10)
    return {'selected': False, 'listener': 'stopped'}


def listener_command(args):
    candidate.require(args.codex and Path(args.codex).is_absolute() and args.socket
                      and Path(args.socket).is_absolute(), 'explicit owning Codex executable and socket required')
    return [args.codex, 'app-server', 'proxy', '--sock', args.socket]


def owner_connection(args):
    if args.server_url or args.server_token_env:
        candidate.require(not args.codex and not args.socket, 'choose exactly one owning App Server transport')
        return SharedAppServer(args.server_url, args.server_token_env)
    return AppServer(listener_command(args))


def persisted_live_turn(thread, turn_id, signal_at):
    # A second App Server can manage the stored Goal. Its history view represents
    # a still-open turn as interrupted, so use the owner's append-only log here.
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    sessions = (home / 'sessions').resolve()
    raw_path = thread.get('path')
    candidate.require(type(raw_path) is str and Path(raw_path).is_absolute(), 'native rollout path unavailable')
    path = Path(raw_path).resolve(strict=True)
    candidate.require(path.is_relative_to(sessions) and path.suffix == '.jsonl', 'unexpected native rollout path')
    with path.open('rb') as handle:
        header = json.loads(handle.readline(MAX_INPUT))
        candidate.require(header.get('type') == 'session_meta' and header.get('payload', {}).get('id') == thread['id'],
                          'native rollout thread mismatch')
        size = handle.seek(0, os.SEEK_END)
        start = max(0, size - 8 * MAX_INPUT)
        handle.seek(start)
        if start:
            handle.readline(8 * MAX_INPUT)
        records = handle.read(max(0, size - handle.tell())).splitlines(keepends=True)
    terminal = {'task_complete', 'turn_aborted', 'task_aborted'}
    event_names = tuple(json.dumps(kind).encode() for kind in terminal | {'task_started'})
    for line in reversed(records):
        if not line.endswith(b'\n') or not any(name in line for name in event_names):
            continue
        event = json.loads(line)
        if event.get('type') != 'event_msg':
            continue
        payload = event.get('payload', {})
        kind = payload.get('type')
        if kind in terminal:
            break
        if kind == 'task_started':
            started = payload.get('started_at')
            observed = payload.get('turn_id')
            if (type(observed) is str and observed and turn_id in (None, observed)
                    and type(started) in (int, float) and 0 < started <= signal_at):
                return observed
            break
    raise candidate.CandidateError('exact in-flight turn that preceded SAVE required in the owner rollout')


def stop_main_turn(runtime, rpc, turn_id, *, interrupt=False, persisted=False):
    """Hold the bound native Goal while the exact saved turn finishes."""
    candidate.require(not (interrupt and persisted), 'native interruption requires the owning connection')
    w, engine = runtime.workflow(bind=False)
    with candidate.lifecycle_lock(runtime):
        state = w.read_json(engine.path)
        w.validate_state(state)
        candidate.require(state['status'] == 'halted' and not w.user_stop_pending(state),
                          'verified quota halt required; explicit user stop remains authoritative')
        engine.verify_checkpoint(state, current=True)
        sample = candidate.watcher_command(runtime, 'status')
        health = sample['health']
        candidate.require(sample.get('action') == 'SAVE_AND_STOP' and
                          sample.get('policy', {}).get('runId') == runtime.args.run_id and
                          health['identityState'] not in {'matched', 'unknown'} and not health['liveIdentity'],
                          'current SAVE latch and verified watcher exit required')
        control = w.read_json(runtime.base / 'watcher/control.json')
        candidate.require(sample['policy']['epoch'] == control['epoch'] and sample['at'] <= state['halted_at'],
                          'SAVE latch must match the halted watcher epoch')
        thread = {'threadId': state['thread_id']}
        current = rpc.call('thread/read', {**thread, 'includeTurns': False})['thread']
        candidate.require(current.get('id') == state['thread_id'], 'native thread identity mismatch')
        if persisted:
            candidate.require(0 <= time.time() - state['halted_at'] <= 60, 'persisted Goal hold requires a fresh halt')
            turn_id = persisted_live_turn(current, turn_id, sample['at'])
        else:
            candidate.require(current.get('status', {}).get('type') == 'active',
                              'configured App Server does not host the in-flight thread')
            turns = rpc.call('thread/turns/list', {**thread, 'limit': 1}).get('data', [])
            candidate.require(len(turns) == 1 and turns[0].get('id') == turn_id and
                              turns[0].get('status') == 'inProgress' and
                              type(turns[0].get('startedAt')) in (int, float) and
                              turns[0]['startedAt'] <= sample['at'],
                              'exact in-flight turn that preceded SAVE required')
        goal = rpc.call('thread/goal/get', thread).get('goal')
        known = state.get('app_goal_observation')
        binding = state.get('native_binding')
        if state['goal_id'] is None:
            candidate.require(goal is None, 'native Goal appeared on the Goal-less run')
        else:
            identity = binding or known

            def same_goal(value):
                return (value and identity and value.get('threadId') == state['thread_id']
                        and value.get('createdAt') == identity.get('goal_created_at')
                        and value.get('objective') == identity.get('objective'))

            candidate.require(same_goal(goal) and goal.get('status') in {'active', 'paused', 'usageLimited'},
                              'native Goal identity or authority changed before the hold')
        stop_key = hashlib.sha256(candidate.encoded([control['epoch'], turn_id])).hexdigest()
        marker = engine.internal('main-turn-stop-' + stop_key + '.json')
        intent = {**thread, 'turnId': turn_id, 'run_id': runtime.args.run_id,
                  'epoch': control['epoch'], 'checkpoint': state['checkpoint']['id'],
                  'signal_at': sample['at'], 'intent_at': time.time(),
                  'goal_status_before': goal and goal['status'], 'interrupt_intended': interrupt,
                  'transport': 'persisted_goal' if persisted else 'owner'}
        try:
            with marker.open('xb') as handle:
                handle.write(candidate.encoded(intent))
                handle.flush()
                os.fsync(handle.fileno())
        except FileExistsError:
            raise candidate.CandidateError('native stop already attempted; inspect native Goal and turn state') from None
        if goal and goal['status'] == 'active':
            # Hold scheduling before the current turn returns its final response.
            latest = rpc.call('thread/goal/get', thread).get('goal')
            candidate.require(same_goal(latest) and latest.get('status') in {'active', 'paused', 'usageLimited'},
                              'native Goal changed while preparing to stop')
            if latest['status'] == 'active':
                if persisted:
                    persisted_live_turn(current, turn_id, sample['at'])
                latest = rpc.call('thread/goal/set', {**thread, 'status': 'paused', 'origin': 'automatic'}).get('goal')
                candidate.require(same_goal(latest) and latest.get('status') == 'paused',
                                  'owning App Server did not confirm the same Goal paused')
            goal = latest
        if interrupt:
            # The caller may be part of the turn being interrupted.
            rpc.call('turn/interrupt', {**thread, 'turnId': turn_id})
        return {'interrupt_requested': interrupt, 'turn_id': turn_id, 'receipt': str(marker),
                'native_goal_status': goal and goal['status']}


def observation_command(args):
    candidate.require(args.codex and Path(args.codex).is_absolute() and not args.socket
                      and not args.server_url and not args.server_token_env,
                      'observe requires an explicit absolute Codex executable without a socket')
    return [args.codex, 'app-server', '--listen', 'stdio://']


def start_selected_listener(args, recovery, result):
    if result['listener'] != 'not_running' or not (args.codex or args.socket or args.server_url):
        return result
    connection = owner_connection(args)
    if args.server_url:
        try:
            connection.bearer_token()
        except candidate.CandidateError as error:
            return dict(result, listener='owner_token_unavailable', reason=str(error))
        # The child is isolated. A successful import via the parent's PYTHONPATH
        # is insufficient for the detached listener.
        probe = ('from inspect import signature\n'
                 'from websockets.sync.client import connect\n'
                 'assert "proxy" in signature(connect).parameters')
        try:
            check = subprocess.run([sys.executable, '-I', '-B', '-c', probe], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.TimeoutExpired):
            return dict(result, listener='transport_unavailable', reason='isolated Python transport probe could not run')
        if check.returncode:
            return dict(result, listener='transport_unavailable',
                        reason='the isolated listener requires the optional websockets 15+ client')
    if args.socket and not Path(args.socket).exists():
        return dict(result, listener='endpoint_unavailable')
    endpoint_args = (['--server-url', args.server_url, '--server-token-env', args.server_token_env]
                     if args.server_url else ['--codex', args.codex, '--socket', args.socket])
    command = [sys.executable, '-I', '-X', 'utf8', '-B', str(Path(__file__).resolve()),
               '--manifest', str(args.manifest), '--manifest-sha256', args.manifest_sha256,
               '--project', args.project, '--run-id', args.run_id, *endpoint_args, 'listen']
    if getattr(args, 'expected_selection', None):
        command.extend(['--expected-selection', args.expected_selection])
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                                   start_new_session=os.name != 'nt')
    except OSError as error:
        return dict(result, listener='launch_failed', listener_error=str(error))
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and process.poll() is None:
        status = recovery.listener_status(recovery.selection(recovery.state()))
        if status == 'connected':
            return dict(result, listener=status)
        time.sleep(.1)
    selected = recovery.selection(recovery.state())
    status = recovery.listener_status(selected)
    if selected and status == 'not_running' and process.poll() is None:
        status = 'starting'
    return dict(result, listener=status)


def ensure_selected_listener(args, recovery):
    candidate.require(args.server_url and args.server_token_env and not args.codex and not args.socket,
                      'startup requires the explicitly configured shared App Server owner')
    candidate.require(re.fullmatch('[a-f0-9]{32}', args.expected_selection), 'invalid expected selection')
    state = recovery.state()
    selected = recovery.selection(state)
    if (not selected or selected['selection_id'] != args.expected_selection
            or state['status'] not in {'active', 'halted'} or recovery.core.user_stop_pending(state)):
        return {'listener': 'selection_unavailable'}
    return start_selected_listener(args, recovery, {'listener': recovery.listener_status(selected)})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--project', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--codex', help='absolute path to the owning Codex executable')
    parser.add_argument('--socket', help='absolute socket path for the existing, owning App Server')
    parser.add_argument('--server-url', help='authenticated numeric loopback endpoint of the owning App Server')
    parser.add_argument('--server-token-env', help='name of the environment variable containing the owner bearer token')
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('select').add_argument('--thread', required=True)
    commands.add_parser('disable')
    commands.add_parser('on').add_argument('--usage-input')
    commands.add_parser('off')
    commands.add_parser('status')
    commands.add_parser('hook')
    commands.add_parser('listen').add_argument('--expected-selection')
    commands.add_parser('ensure-listener').add_argument('--expected-selection', required=True)
    commands.add_parser('observe').add_argument('--usage-input')
    commands.add_parser('hook-config')
    stop = commands.add_parser('stop-main-turn')
    stop.add_argument('--turn-id', help='exact active native turn; inferred from the rollout with --codex alone')
    stop.add_argument('--interrupt', action='store_true', help='add native interruption after holding the Goal')
    recover = commands.add_parser('recover')
    recover.add_argument('--claim', required=True)
    recover.add_argument('--usage-input', required=True)
    args = parser.parse_args(argv)
    args.version, args.mode = candidate.VERSION, 'workflow'
    try:
        observe_command = None
        if args.action == 'on':
            if args.usage_input:
                observe_command = observation_command(args)
            elif args.codex or args.socket or args.server_url or args.server_token_env:
                owner_connection(args)
        runtime = candidate.Runtime(args)
        candidate.require((runtime.base / 'state.json').is_file(), 'existing pinned workflow run required')
        if args.action == 'stop-main-turn':
            persisted = bool(args.codex and not (args.socket or args.server_url or args.server_token_env))
            candidate.require(not (persisted and args.interrupt), 'native interruption requires the owning connection')
            candidate.require(persisted or args.turn_id, 'the owning connection requires the exact --turn-id')
            connection = AppServer(observation_command(args)) if persisted else owner_connection(args)
            with connection as rpc:
                result = stop_main_turn(runtime, rpc, args.turn_id, interrupt=args.interrupt, persisted=persisted)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        recovery = Recovery(runtime)
        if args.action in {'on', 'off', 'status'}:
            observation = runtime.core.strict_json(sys.stdin.read(MAX_INPUT + 1))
            result = recovery.manage(args.action, observation)
            if observe_command:
                try:
                    with AppServer(observe_command) as rpc:
                        result['observation'] = recovery.observe(rpc, args.usage_input)
                except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
                    result.update(observation='unavailable', observation_error=str(error))
                selected = recovery.selection(recovery.state())
                result.update(enabled=bool(selected), account_verified=bool(selected and selected.get('initial_account')))
            elif args.action == 'on':
                result = start_selected_listener(args, recovery, result)
        elif args.action == 'disable':
            result = recovery.disable()
        elif args.action == 'ensure-listener':
            result = ensure_selected_listener(args, recovery)
        elif args.action == 'hook':
            result = recovery.hook(json.loads(sys.stdin.read(MAX_INPUT + 1)))
        elif args.action == 'observe':
            with AppServer(observation_command(args)) as rpc:
                result = {'observation': recovery.observe(rpc, args.usage_input)}
        elif args.action == 'hook-config':
            command = [sys.executable, str(Path(__file__).resolve()), '--manifest', str(runtime.manifest),
                       '--manifest-sha256', runtime.pin, '--project', str(runtime.project),
                       '--run-id', args.run_id, 'hook']
            if sys.platform == 'win32':
                shell = '& ' + ' '.join("'" + arg.replace("'", "''") + "'" for arg in command)
            else:
                shell = shlex.join(command)
            result = {'hooks': {event: [{'hooks': [{'type': 'command', 'command': shell, 'timeout': 5}]}]
                                for event in ('SessionStart', 'Stop')}}
            result['hooks']['PreToolUse'] = [{'matcher': '^(Bash|exec_command)$',
                'hooks': [{'type': 'command', 'command': shell, 'timeout': 5}]}]
        else:
            if args.action == 'listen':
                result = listen(recovery, args)
            else:
                with owner_connection(args) as rpc:
                    result = (recovery.select(rpc, args.thread) if args.action == 'select'
                              else recovery.recover(rpc, args.claim, args.usage_input))
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        failure = {'error': str(exc), 'action': args.action}
        if isinstance(exc, RpcRefused):
            failure['code'] = exc.code
        print(json.dumps(failure, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
