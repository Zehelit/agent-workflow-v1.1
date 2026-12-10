"""Publish fresh, account-bound App Server receipts to an existing watcher."""

from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
import time
import uuid

import candidate
from account_wake import AppServer


READ_TIMEOUT = 4
RETRY_SECONDS = 2


def native_receipt(codex, home, source):
    env = dict(os.environ, CODEX_HOME=str(home))
    for key in ('CODEX_THREAD_ID', 'CODEX_API_KEY', 'OPENAI_API_KEY', 'CODEX_ACCESS_TOKEN', 'CODEX_REMOTE_TOKEN'):
        env.pop(key, None)
    command = [str(codex), 'app-server', '--listen', 'stdio://', '--disable', 'hooks', '--disable', 'plugins']
    with AppServer(command, env=env, timeout=READ_TIMEOUT) as rpc:
        result = rpc.call('account/rateLimits/read', {})
        return dict(source=source, sourceId='app-server:' + uuid.uuid4().hex,
                    observedAt=time.time(), result=result)


@contextmanager
def claim(runtime, monitor, epoch):
    path = runtime.base / 'watcher/refresh-owner.json'
    actual = monitor.identity(os.getpid())
    candidate.require(actual['state'] == 'live', 'automatic usage publisher identity is unavailable')
    owner = dict(pid=actual['pid'], startIdentity=actual['startIdentity'], epoch=epoch)
    with candidate.lifecycle_lock(runtime):
        if path.exists():
            prior = candidate.read(path)
            process = monitor.identity(prior['pid'])
            candidate.require(process['state'] == 'absent' or
                              (process['state'] == 'live' and process['startIdentity'] != prior['startIdentity']),
                              'automatic usage publisher already owns this run')
        monitor.write(path, owner)
    try:
        yield
    finally:
        # A replacement can claim only after this process has exited.
        if path.exists() and candidate.read(path) == owner:
            path.unlink()


def run(runtime, codex, home):
    codex, home = Path(codex), Path(home)
    for path in (codex, home):
        candidate.require(path.is_absolute(), 'automatic usage paths must be absolute')
        candidate.unlinked(path)
    candidate.require(codex.is_file() and home.is_dir(), 'native Codex executable and home must exist')
    w, engine = runtime.workflow(bind=False)
    state = candidate.read(engine.path)
    candidate.require(state['status'] == 'active' and not w.user_stop_pending(state),
                      'automatic usage refresh requires an active workflow')
    monitor = candidate.load_module('usage_refresh_monitor', runtime.paths['private/limit-watcher/scripts/monitor.py'])
    base = runtime.base / 'watcher'
    control = monitor.load_control(base)
    epoch = control['epoch']
    original = candidate.read(base / 'usage-source.json')
    account = original.get('accountKey')
    candidate.require(original['runId'] == runtime.args.run_id and original['epoch'] == epoch and account,
                      'automatic usage refresh requires an account-bound initial receipt')
    fingerprint = candidate.sha(codex)
    refreshes = 0
    last_error = None
    retry_at = None
    with claim(runtime, monitor, epoch), tempfile.TemporaryDirectory(prefix='native-usage-', dir=base) as temp:
        receipt_path = Path(temp) / 'receipt.json'
        while True:
            runtime.check_binding()
            control = monitor.load_control(base)
            state = candidate.read(engine.path)
            sample = monitor.status(base)
            if (control['epoch'] != epoch or not control['active'] or state['status'] != 'active'
                    or w.user_stop_pending(state) or sample['action'] == 'SAVE_AND_STOP'):
                return dict(epoch=epoch, refreshes=refreshes,
                            action=sample['action'] if sample['action'] == 'SAVE_AND_STOP' else 'STOPPED',
                            diagnostic=sample.get('diagnosticCode'), last_error=last_error)
            health = sample['health']
            candidate.require(health['liveIdentity'] and health['workerEpochMatches'],
                              'automatic usage refresh requires the original live watcher')
            now = time.time()
            # Start before the adaptive expiry, leaving time for two local RPCs and publication.
            deadline = min(sample.get('next_check_at', now), control['expiresAt'])
            exception = sample.get('policy', {}).get('exception') if sample.get('policy', {}).get('exceptionActive') else None
            if exception:
                deadline = min(deadline, exception['validUntil'])
            refresh_at = deadline - min(30, sample.get('check_interval_seconds', 30) / 2)
            if retry_at is not None:
                refresh_at = max(refresh_at, retry_at)
            if now < refresh_at or now >= deadline:
                time.sleep(min(.5, refresh_at - now) if now < refresh_at else .2)
                continue
            try:
                candidate.unlinked(codex)
                candidate.unlinked(home)
                candidate.require(candidate.sha(codex) == fingerprint, 'native Codex executable changed')
                document = native_receipt(codex, home, monitor.APP_SERVER_USAGE_SOURCE)
                receipt = monitor.normalize_usage(control, document)
                candidate.require(receipt.get('accountKey') == account, 'native usage account changed or is unverified')
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
                last_error = getattr(error, 'code', None) or str(error)
                retry_at = time.time() + RETRY_SECONDS
                continue
            monitor.write(receipt_path, document)
            try:
                candidate.execute_workflow_command(runtime, w, engine, 'usage', {}, str(receipt_path), refresh_epoch=epoch)
            except candidate.CandidateError as error:
                last_error = getattr(error, 'code', None) or str(error)
                retry_at = time.time() + RETRY_SECONDS
            else:
                refreshes += 1
                last_error = None
                retry_at = None
            finally:
                receipt_path.unlink(missing_ok=True)
