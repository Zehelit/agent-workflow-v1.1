"""Explicit, pinned candidate entry. No provider calls or native model dispatch."""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

PACKAGE = Path(__file__).resolve().parents[1]
IDENTITY = 'agent-workflow-v1-1'
VERSION = '1.1'

class CandidateError(ValueError):
    pass


class LifecycleBusy(CandidateError):
    pass


class SaveAndStop(CandidateError):
    code = 'SAVE_AND_STOP'


def require(condition, message):
    if not condition:
        raise CandidateError(message)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read(path):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'duplicate JSON key')
            result[key] = value
        return result
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=pairs)

def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')

def unlinked(path):
    # Check every existing component, including ancestor junctions on Windows.
    for item in (path, *path.parents):
        if item.exists() or item.is_symlink():
            require(not item.is_symlink() and not getattr(item, 'is_junction', lambda: False)(), 'linked candidate path')
            if item.is_file():
                require(item.stat().st_nlink == 1, 'hard-linked candidate file')

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class Runtime:
    def __init__(self, args):
        require(args.version == VERSION, 'candidate version mismatch')
        require(re.fullmatch(r'[a-f0-9]{64}', args.manifest_sha256 or ''), 'external manifest SHA-256 required')
        self.manifest = Path(args.manifest).absolute()
        self.pin = args.manifest_sha256
        unlinked(self.manifest)
        require(sha(self.manifest) == self.pin, 'manifest differs from external trust anchor')
        self.document = read(self.manifest)
        require(set(self.document) == {'schema_version', 'identity', 'version', 'files'}, 'invalid manifest fields')
        require(self.document['schema_version'] == 1 and self.document['identity'] == IDENTITY and self.document['version'] == VERSION, 'manifest version mismatch')
        self.files = self.document['files']
        require(type(self.files) is dict and self.files, 'manifest files required')
        self.paths = {}
        for name, digest in self.files.items():
            rel = Path(name)
            require(not rel.is_absolute() and '..' not in rel.parts and ':' not in name and rel.parts and name == rel.as_posix(), 'unsafe manifest file path')
            require(re.fullmatch(r'[a-f0-9]{64}', digest or ''), 'invalid dependency hash')
            target = PACKAGE / rel
            self.paths[name] = target.absolute()
        required = {'candidate-profile.json', 'SKILL.md', 'agents/openai.yaml', 'scripts/candidate.py', 'scripts/workflow.py', 'scripts/coordination.py', 'roles/coordinator.toml', 'private/limit-watcher/role.json', 'private/limit-watcher/limit_watcher.md', 'private/limit-watcher/scripts/monitor.py'}
        require(required <= set(self.paths), 'manifest omits required runtime dependency')
        self.verify_files()
        profile = read(self.paths['candidate-profile.json'])
        require(profile == dict(schema_version=1, version=VERSION, identity=IDENTITY, display_name='agent-workflow-v1.1', allow_implicit_invocation=False, namespace='.agent-workflow-v1-1'), 'candidate profile mismatch')
        watcher_role=read(self.paths['private/limit-watcher/role.json'])['roles']['limit_watcher']
        require(watcher_role['role_file'] == 'limit_watcher.md', 'watcher instruction must be pinned private resource')
        self.core=load_module('workflow', self.paths['scripts/workflow.py'])
        self.catalog=self.core.roles(PACKAGE, self.paths['private/limit-watcher/role.json'])
        require('limit_watcher' in self.catalog, 'private watcher role required')
        self.args = args
        self.base = None
        if args.mode != 'install':
            require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}', args.run_id or ''), 'short candidate run ID required')
            self.project = Path(args.project).absolute()
            unlinked(self.project)
            require(self.project.is_dir(), 'project must exist')
            self.project = self.project.resolve()
            self.base = self.project / profile['namespace'] / 'runs' / args.run_id
            unlinked(self.base)
            self.binding = dict(schema_version=1, identity=IDENTITY, version=VERSION, run_id=args.run_id,
                project=str(self.project), manifest_path=str(self.manifest.resolve()), manifest_sha256=self.pin,
                dependencies={name: dict(path=str(path.resolve()), sha256=self.files[name]) for name, path in sorted(self.paths.items())})
            self.check_binding()

    def verify_files(self):
        actual = set()
        for path in PACKAGE.rglob('*'):
            rel = path.relative_to(PACKAGE)
            if path.is_file() and '__pycache__' not in rel.parts and path.suffix != '.pyc' and rel.parts[0] in {'SKILL.md', 'candidate-profile.json', 'agents', 'roles', 'scripts', 'references', 'private', 'tools'}:
                actual.add(rel.as_posix())
        require(actual == set(self.paths) and len({name.casefold() for name in actual}) == len(actual), 'manifest dependency inventory mismatch')
        unlinked(self.manifest)
        require(sha(self.manifest) == self.pin, 'manifest differs from external trust anchor')
        for name, path in self.paths.items():
            unlinked(path)
            require(path.is_file() and sha(path) == self.files[name], 'dependency missing or changed: ' + name)

    def check_binding(self):
        self.verify_files()
        unlinked(self.base)
        binding = self.base / 'run-binding.json'
        if binding.exists():
            require(read(binding) == self.binding, 'immutable run binding mismatch')
        else:
            require(not self.base.exists() or not any(self.base.iterdir()), 'unbound nonempty run namespace')
        state_path = self.base / 'state.json'
        state = self.core.read_json(state_path) if state_path.exists() else None
        if state is not None:
            require(state.get('run_id', self.args.run_id) == self.args.run_id, 'stored workflow run mismatch')
        watcher = self.base / 'watcher'
        ownership = watcher / 'ownership.json'
        # The worker replaces health.json every second. Ownership is pinned by
        # control/running/ownership; monitor.status validates health separately
        # and holds on read errors without blocking stop or recovery commands.
        for name in ('control.json', 'running.json'):
            path = watcher / name
            unlinked(path)
            if path.exists():
                try:
                    record = self.core.read_json(path)
                except self.core.Error as error:
                    halted_status = (name == 'running.json' and error.code == 'JSON_SYNTAX'
                                     and state is not None and state.get('status') in {'stopping', 'halted'}
                                     and (watcher / 'control.json').is_file() and ownership.is_file()
                                     and getattr(self.args, 'mode', None) == 'workflow'
                                     and getattr(self.args, 'command', None) == 'status'
                                     and not getattr(self.args, 'usage_input', None))
                    if halted_status:
                        # Let watcher status report an unknown owner without using this marker.
                        continue
                    raise
                require(record.get('runId') == self.args.run_id, 'watcher ownership run mismatch')
        if ownership.exists():
            require(self.core.read_json(ownership) == self.binding, 'watcher dependency ownership mismatch')

    def bind(self):
        self.check_binding()
        path = self.base / 'run-binding.json'
        if not path.exists():
            self.base.mkdir(parents=True, exist_ok=True)
            try:
                with path.open('xb') as handle:
                    handle.write(encoded(self.binding))
            except FileExistsError:
                require(read(path) == self.binding, 'concurrent run binding mismatch')

    def workflow(self, *, bind=True):
        if bind:
            self.bind()
        w = self.core
        sys.modules['workflow'] = w
        catalog = self.catalog
        return w, w.Workflow(self.project, PACKAGE, state_base=self.base, role_catalog=catalog,
                            provenance_guard=self.check_binding, run_id=self.args.run_id,
                            usage_policy_provider=lambda: native_decision_policy(self))

    def worker_prefix(self):
        return [sys.executable, '-X', 'utf8', '-B', str(self.paths['scripts/candidate.py']),
            '--manifest', str(self.manifest), '--manifest-sha256', self.pin, '--version', VERSION,
            '--project', str(self.project), '--run-id', self.args.run_id, 'watcher']

def installation_files(root):
    unlinked(root)
    result = {}
    for path in root.rglob('*'):
        unlinked(path)
        if path.is_file() and path.name != '.installation.json':
            # Python may create bytecode beside installed modules even when the
            # package was installed without it. It is disposable runtime data,
            # not a user edit to an owned source file.
            if (path.parent.name == '__pycache__' and path.suffix == '.pyc' and
                    (path.parent.parent / (path.name.split('.', 1)[0] + '.py')).is_file()):
                continue
            result[path.relative_to(root).as_posix()] = sha(path)
    return result

def inherit_install_permissions(temporary_root):
    if os.name != 'nt':
        return
    system_root = os.environ.get('SystemRoot')
    require(system_root, 'Windows system root is unavailable')
    icacls = Path(system_root) / 'System32' / 'icacls.exe'
    result = subprocess.run([str(icacls), str(temporary_root), '/reset'],
                            capture_output=True, text=True, check=False)
    require(result.returncode == 0, 'cannot inherit destination permissions for staged installation')

def stage_install(runtime, destination, update=False):
    dest = Path(destination).absolute()
    unlinked(dest)
    require(dest.name == IDENTITY, 'candidate destination must end in ' + IDENTITY)
    require(not dest.is_relative_to(PACKAGE) and not PACKAGE.is_relative_to(dest), 'installation overlaps executing source')
    expected = {**runtime.files, 'manifest.json': runtime.pin}
    prior = None
    if dest.exists():
        require(dest.is_dir() and (dest / '.installation.json').is_file(), 'unowned existing installation')
        actual = installation_files(dest)
        prior = read(dest / '.installation.json')
        require(prior == dict(identity=IDENTITY, files=actual), 'installed content edited; preserve changes before update')
        if actual == expected:
            return dict(installed=str(dest), changed=False, activated=False)
        require(update, 'owned update requires --update')
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix='candidate-install-', dir=dest.parent))
    cleanup = True
    try:
        inherit_install_permissions(temp)
        staged = temp / 'package'
        staged.mkdir()
        runtime.verify_files()
        for name, path in runtime.paths.items():
            target = staged / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        shutil.copyfile(runtime.manifest, staged / 'manifest.json')
        require(installation_files(staged) == expected, 'staged candidate verification failed')
        (staged / '.installation.json').write_bytes(encoded(dict(identity=IDENTITY, files=expected)))
        if dest.exists():
            old = temp / 'previous'
            dest.rename(old)
            cleanup = False
            try:
                staged.rename(dest)
            except BaseException:
                # If restoration itself fails, retain the only working copy
                # for explicit recovery instead of deleting it in cleanup.
                old.rename(dest)
                cleanup = True
                raise
            cleanup = True
        else:
            staged.rename(dest)
    finally:
        if cleanup:
            unlinked(temp)
            require(temp.resolve().parent == dest.parent.resolve() and temp.name.startswith('candidate-install-'), 'unsafe transaction cleanup')
            shutil.rmtree(temp)
    return dict(installed=str(dest), changed=True, activated=False)


def watcher_command(runtime, command, *options, resource_recovery=False, account_changed=False,
                    process_recovery=False):
    """Call the pinned private sampler without mixing its JSON with workflow output."""
    runtime.bind()
    base = runtime.base / 'watcher'
    base.mkdir(exist_ok=True)
    ownership = base / 'ownership.json'
    if not ownership.exists():
        with ownership.open('xb') as handle:
            handle.write(encoded(runtime.binding))
    require(not any(value.split('=', 1)[0] in {'--state-dir', '--run-id'}
                    for value in options), 'watcher ownership options are provided by candidate entry')
    monitor = load_module('candidate_monitor', runtime.paths['private/limit-watcher/scripts/monitor.py'])
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        flags = dict(resource_recovery=resource_recovery, account_changed=account_changed)
        if process_recovery:
            flags['process_recovery'] = True
        code = monitor.main([command, *options, '--state-dir', str(base)], runtime=runtime, **flags)
    result = json.loads(output.getvalue())
    if code != 0 and result.get('action') == 'SAVE_AND_STOP':
        raise SaveAndStop('integrated watcher requested SAVE_AND_STOP: ' + str(result.get('exitReason')))
    require(code == 0, 'integrated watcher ' + command + ' failed: ' +
            str(result.get('reason') or result.get('errorType') or 'unknown'))
    return result


def watcher_ready(runtime, command, payload, usage_input=None, startup_options=(), *, account_changed=False):
    options = startup_options
    resource = command == 'resume' and payload.get('resource_recovery') is True
    if command == 'resume':
        if payload.get('usage_recovery') is True or resource:
            observation = payload['app_goal_observation']
            options = ('--new-epoch', '--usage-recovery-at', str(observation['observed_at']),
                       '--usage-recovery-receipt', observation['source_id'])
        elif payload.get('native_ui_resume') is True:
            observation = payload['app_goal_observation']
            options = ('--new-epoch', '--native-transition-at', str(observation['updated_at']),
                       '--native-receipt', observation['source_id'])
        else:
            options = ('--new-epoch', '--continuation-quote', payload['authorization']['exact_quote'])
    if usage_input:
        options += ('--usage-input', str(usage_input))
    if resource:
        if account_changed:
            watcher_command(runtime, 'start', *options, resource_recovery=True, account_changed=True)
        else:
            watcher_command(runtime, 'start', *options, resource_recovery=True)
    else:
        watcher_command(runtime, 'start', *options)
    return await_watcher_sample(runtime, usage_input, timeout=45)


def await_watcher_sample(runtime, usage_input, *, timeout):
    receipt = runtime.core.read_json(Path(usage_input)) if usage_input else None
    deadline = time.monotonic() + timeout
    while True:
        sample = watcher_command(runtime, 'status')
        require_work_open(sample)
        if sample.get('health', {}).get('healthy') and (receipt is None or
                (sample.get('at') == receipt['observedAt'] and sample.get('usageSourceId') == receipt['sourceId'])):
            path = runtime.base / 'watcher/startup-process.json'
            if path.is_file():
                original = read(path)
                if original.get('epoch') == sample.get('policy', {}).get('epoch') and original.get('firstMissing') == 'usable_sample':
                    original.update(firstMissing=None, firstSampleAt=sample['at'])
                    runtime.core.write_json(path, original)
            return sample
        require(sample.get('health', {}).get('liveIdentity') is True,
                'integrated watcher exited before a healthy sample')
        require(time.monotonic() < deadline, 'integrated watcher healthy sample timed out')
        time.sleep(0.2)


def watcher_stop_verified(runtime):
    watcher_command(runtime, 'stop')
    deadline = time.monotonic() + 8
    while True:
        sample = watcher_command(runtime, 'status')
        health = sample.get('health', {})
        if health.get('identityState') not in {'matched', 'unknown'} and not health.get('liveIdentity'):
            require(health.get('exitReason') in {None, 'explicit_stop', 'lease_expired', 'usage_threshold',
                                               'early_reserve', 'measurement_failure', 'save_latched', 'worker_error'},
                    'integrated watcher terminal receipt invalid')
            return sample
        require(time.monotonic() < deadline, 'integrated watcher did not exit after stop')
        time.sleep(0.2)


DISPATCH_COMMANDS = {'prepare', 'dispatch-start'}
NEW_WORK_COMMANDS = DISPATCH_COMMANDS | {'task', 'plan', 'capabilities', 'accept-local'}


def require_work_open(sample):
    if sample.get('action') == 'SAVE_AND_STOP':
        raise SaveAndStop('integrated watcher requested SAVE_AND_STOP: ' + str(sample.get('exitReason')))
ACTIVATION_COMMANDS = {'activate', 'bind-active-goal', 'resume'}
TERMINAL_COMMANDS = {'halt', 'complete'}


def preflight_activation(w, engine, command, payload):
    # Validate full authorization and state transition in memory before launching a worker.
    current = read(engine.path) if engine.path.exists() else {'schema_version': w.SCHEMA_VERSION,
                                                                'status': 'inactive', 'tasks': {}}
    w.validate_state(current)
    engine.apply(current, command, payload)


def renew_for_work(runtime, command, usage_input=None):
    if usage_input and command in DISPATCH_COMMANDS:
        await_watcher_sample(runtime, usage_input, timeout=8)
    sample = watcher_command(runtime, 'status')
    require_work_open(sample)
    healthy = sample.get('health', {}).get('healthy') and sample.get('action') != 'SAVE_AND_STOP'
    require(healthy, 'integrated watcher unhealthy; dispatch blocked')
    renewed = watcher_command(runtime, 'renew')
    require_work_open(renewed)
    # The worker may have decided to stop between the precheck and renewal.
    if command in DISPATCH_COMMANDS:
        require(renewed.get('health', {}).get('healthy') and renewed.get('action') != 'SAVE_AND_STOP',
                'integrated watcher unhealthy after renewal; do not dispatch')
        if usage_input:
            receipt = read(Path(usage_input))
            require(renewed.get('at') == receipt['observedAt']
                    and renewed.get('usageSourceId') == receipt['sourceId'],
                    'renewed watcher sample does not match current native receipt')
    return renewed


def watcher_summary(sample):
    at, due, interval = sample.get('at'), sample.get('next_check_at'), sample.get('check_interval_seconds')
    valid = all(type(value) in (int, float) for value in (at, due, interval))
    if valid and sample.get('policy', {}).get('exceptionActive'):
        due = min(due, sample['policy']['exception']['validUntil'])
    lease = sample.get('health', {}).get('leaseExpiresAt')
    refresh = refresh_by(at, max(0, due-at)) if valid else None
    if refresh is not None and type(lease) in (int, float):
        refresh = min(refresh, lease - 15)
    return {'action': sample.get('action'), 'remaining': sample.get('remaining'),
            'healthy': sample.get('health', {}).get('healthy', False),
            'exitReason': sample.get('health', {}).get('exitReason'),
            'errorType': sample.get('health', {}).get('errorType'),
            'diagnosticCode': sample.get('diagnosticCode'),
            'sample_at': at, 'next_check_at': due, 'check_interval_seconds': interval,
            'lease_expires_at': lease, 'refresh_by': refresh}


def refresh_by(observed_at, interval):
    return observed_at + interval - min(15, interval / 4)


def native_decision_policy(runtime):
    """Read the pinned watcher's real bounded exception, never a request override."""
    path = runtime.base / 'watcher/control.json'
    if not path.exists():
        return None
    runtime.check_binding()
    monitor = load_module('candidate_policy', runtime.paths['private/limit-watcher/scripts/monitor.py'])
    control = monitor.load_control(runtime.base / 'watcher')
    require(control['runId'] == runtime.args.run_id, 'usage policy ownership mismatch')
    card = monitor.policy_card(control, time.time())
    if not card['exceptionActive']:
        return None
    exception = card['exception']
    return dict(run_id=control['runId'], epoch=control['epoch'], decision_windows=card['decisionWindows'],
                exact_quote=exception['userQuote'], valid_from=exception['validFrom'], valid_until=exception['validUntil'])


def telemetry_failure(runtime):
    """Capture the actual pinned watcher result; caller input cannot name the stop cause."""
    sample = watcher_command(runtime, 'status')
    if (not sample.get('recoveryBarrier') and sample.get('action') == 'SAVE_AND_STOP'
            and sample.get('exitReason') == 'measurement_failure'
            and sample.get('diagnosticCode') == 'usage_receipt_expired'):
        control = read(runtime.base / 'watcher/control.json')
        require(sample.get('policy', {}).get('epoch') == control['epoch']
                and sample.get('policy', {}).get('runId') == runtime.args.run_id,
                'telemetry failure ownership mismatch')
        return dict(at=sample['at'], run_id=runtime.args.run_id, epoch=control['epoch'],
                    diagnostic_code='usage_receipt_expired', exit_reason='measurement_failure')
    return None


def resource_wait(runtime, sample):
    if sample.get('recoveryBarrier'):
        return None  # The prior epoch's SAVE still gates work but is not this stop's cause.
    monitor = load_module('candidate_resource_wait', runtime.paths['private/limit-watcher/scripts/monitor.py'])
    windows = monitor.resource_wait_windows(sample)
    if not windows:
        return None
    control = read(runtime.base / 'watcher/control.json')
    policy = sample['policy']
    require(policy['epoch'] == control['epoch'] and policy['runId'] == runtime.args.run_id,
            'resource stop ownership mismatch')
    failure = dict(at=sample['at'], run_id=runtime.args.run_id, epoch=control['epoch'],
                   diagnostic_code='rate_limit_wait', exit_reason=sample['exitReason'])
    return dict(failure=failure, check_after=max(windows.values()), blocking_windows=windows)


def renewed_quota_check(runtime, state, wait):
    usage = state.get('usage', {})
    observed = usage.get('at', 0)
    if (usage.get('action') != 'SAVE_AND_STOP' or observed <= state['halted_at']
            or observed < wait['check_after']
            or any((usage['windows'].get(key, {}).get('resetsAt') or 0) <= reset
                   for key, reset in wait['blocking_windows'].items())):
        return {}
    policy = usage.get('decision_policy', {})
    if policy and policy['epoch'] != wait['failure']['epoch']:
        return {}
    monitor = load_module('candidate_renewed_quota', runtime.paths['private/limit-watcher/scripts/monitor.py'])
    reason = 'usage_threshold' if usage['remaining'] <= 20 else 'early_reserve'
    blocking = monitor.resource_wait_windows(dict(usage, exitReason=reason,
        policy={'decisionWindows': policy.get('decision_windows', [300, 10080])}))
    if not blocking:
        return {}
    return dict(not_before=max(blocking.values()), observed_at=observed, blocking_windows=blocking)


def stop_report(w, engine, state, sample, wait=None, *, verify_checkpoint=False):
    failure = state.get('usage_failure', {})
    goal_status = (state.get('app_goal_observation') or {}).get('status')
    watcher = (sample or {}).get('health', {})
    sample_exit = watcher.get('exitReason') if (sample or {}).get('recoveryBarrier') else (sample or {}).get('exitReason')
    exit_reason = failure.get('exit_reason') or sample_exit or watcher.get('exitReason')
    diagnostic = failure.get('diagnostic_code') or (sample or {}).get('diagnosticCode')
    if w.user_stop_pending(state):
        trigger = 'user_stop'
    elif goal_status in {'paused', 'stopped', 'complete'}:
        trigger = 'goal_' + goal_status
    elif exit_reason in {'early_reserve', 'usage_threshold'}:
        trigger = 'quota_wait'
    elif diagnostic == 'usage_receipt_expired':
        trigger = 'usage_receipt_expired'
    elif exit_reason in {'worker_error', 'measurement_failure', 'lease_expired'}:
        trigger = exit_reason
    elif goal_status == 'blocked':
        trigger = 'goal_blocked'
    else:
        trigger = 'workflow_stop'

    pointer = state.get('checkpoint') or {}
    checkpoint = dict(id=pointer.get('id'), status='recorded' if pointer.get('verified') else 'missing',
                      next_action=state.get('next_action'), error=state.get('recovery_error'))
    if checkpoint['error']:
        checkpoint['status'] = 'unverified'
    elif verify_checkpoint:
        try:
            engine.verify_checkpoint(state, current=True)
            checkpoint['status'] = 'verified'
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
            checkpoint.update(status='unverified', error=str(error))

    at = None
    if checkpoint['status'] == 'unverified':
        reason, next_check = 'checkpoint_unverified', 'repair_checkpoint'
    elif watcher.get('identityState') in {'matched', 'unknown'}:
        reason, next_check = 'worker_exit_unverified', 'verify_worker_exit'
    elif state['status'] == 'stopping':
        reason, next_check = trigger, 'finish_checkpoint_and_halt'
    elif trigger == 'quota_wait':
        reason = trigger
        next_check = 'activate_goal_after_reset' if goal_status == 'blocked' else 'refresh_usage_after_reset'
        at = (wait or {}).get('check_after')
    elif trigger == 'usage_receipt_expired':
        reason, next_check = trigger, 'refresh_usage'
    elif trigger == 'goal_complete':
        reason, next_check = trigger, 'none'
    elif trigger == 'user_stop' or trigger in {'goal_paused', 'goal_blocked', 'goal_stopped'}:
        reason, next_check = trigger, 'observe_goal_authorization'
    else:
        reason, next_check = trigger, 'inspect_stop_cause'
    return dict(reason=reason, trigger=trigger, goal_status=goal_status, watcher_exit_reason=exit_reason,
                diagnostic_code=diagnostic,
                stopped_at=state.get('stopped_at'), checkpoint=checkpoint,
                next_check=dict(kind=next_check, not_before=at))


def restore_failed_telemetry_start(runtime, engine, before, *, status='halted'):
    # A malformed receipt/failed startup must not consume the recovery basis.
    # A new SAVE (especially a real quota observation) always takes precedence.
    if before is None or read(engine.path).get('status') != status:
        return
    latch = runtime.base / 'watcher/save-latch.json'
    current_latch = read(latch) if latch.exists() else None
    if current_latch != before['latch']:
        return
    current = read(runtime.base / 'watcher/control.json')
    require(current['runId'] == before['control']['runId'], 'failed recovery run ownership changed')
    runtime.check_binding()
    monitor = load_module('candidate_monitor_rollback', runtime.paths['private/limit-watcher/scripts/monitor.py'])
    require(monitor.marker_state(runtime.base / 'watcher')['identityState'] not in ('matched', 'unknown'),
            'cannot restore recovery control while worker is live or unknown')
    monitor.write(runtime.base / 'watcher/control.json', before['control'])
    if 'usage' in before:
        monitor.write(runtime.base / 'watcher/usage-source.json', before['usage'])


@contextlib.contextmanager
def lifecycle_lock(runtime):
    """One host writer across worker launch, workflow commit and rollback."""
    path = runtime.base / 'lifecycle.lock'
    owner = dict(pid=os.getpid(), run_id=runtime.args.run_id)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise LifecycleBusy('lifecycle operation already owned; inspect owner before recovery') from None
    try:
        os.write(fd, encoded(owner))
        yield
    finally:
        os.close(fd)
        if path.exists() and read(path) == owner:
            path.unlink()


def activation_identity(command, payload):
    basis = payload.get('native_binding', payload.get('authorization'))
    require(type(basis) is dict, 'activation basis required')
    stable = {key:value for key,value in basis.items() if key not in {'observed_at', 'observed_turn_id'}}
    return dict(command=command, objective=payload['objective'], basis=stable)


def state_fingerprint(engine):
    return sha(engine.path) if engine.path.exists() else None


def record_activation_attempt(runtime, record):
    path = runtime.base / 'activation-attempt.json'
    runtime.core.write_json(path, record)
    return sha(path)


def startup_retry_options(runtime, engine, command, payload, pin=None):
    path = runtime.base / 'activation-attempt.json'
    if not path.exists():
        require(pin is None, 'startup pin has no recorded attempt')
        return ()
    require(type(pin) is str and re.fullmatch('[a-f0-9]{64}', pin) and sha(path) == pin,
            'startup retry requires unchanged externally preserved attempt SHA-256')
    prior = read(path)
    fields = {'schema_version', 'command', 'identity', 'pre_state_sha256', 'binding_sha256', 'phase', 'failure', 'updated_at'}
    require(set(prior) == fields and prior['schema_version'] == 1 and prior['phase'] == 'failed',
            'startup attempt is unfinished or already committed; reconcile before retry')
    require(prior['command'] == command and prior['identity'] == activation_identity(command, payload)
            and prior['pre_state_sha256'] == state_fingerprint(engine)
            and prior['binding_sha256'] == hashlib.sha256(encoded(runtime.binding)).hexdigest(),
            'startup retry identity, prior state or package binding changed')
    sample = watcher_command(runtime, 'status')
    if sample.get('action') != 'SAVE_AND_STOP':
        require(prior['failure'] is None, 'recorded SAVE no longer matches startup state')
        return ()
    failure = telemetry_failure(runtime)
    require(failure is not None and failure == prior['failure'],
            'only recorded expired telemetry permits startup retry')
    require(sample.get('health', {}).get('identityState') not in {'matched', 'unknown'},
            'startup retry worker must be confirmed absent')
    observation = payload.get('app_goal_observation')
    if observation is None:
        authorization = payload['authorization']
        require(authorization['observed_at'] > failure['at'], 'fresh post-failure authorization observation required')
        at, receipt_id = authorization['observed_at'], authorization['source_id']
    else:
        require(observation['status'] == 'active' and observation['observed_at'] > failure['at'],
                'fresh post-failure active goal required')
        at, receipt_id = observation['observed_at'], observation['source_id']
    return ('--new-epoch', '--usage-recovery-at', str(at), '--usage-recovery-receipt', receipt_id)


def watcher_control_snapshot(runtime):
    control = runtime.base / 'watcher/control.json'
    latch = runtime.base / 'watcher/save-latch.json'
    return dict(control=read(control), latch=read(latch) if latch.exists() else None) if control.exists() else None


def restore_failed_initial_start(runtime, engine, before, pre_state):
    if before is None or state_fingerprint(engine) != pre_state:
        return
    latch = runtime.base / 'watcher/save-latch.json'
    if (read(latch) if latch.exists() else None) != before['latch']:
        return  # Never roll back a newer SAVE, including a real quota stop.
    current = read(runtime.base / 'watcher/control.json')
    require(current['runId'] == before['control']['runId'], 'startup rollback ownership changed')
    monitor = load_module('candidate_initial_rollback', runtime.paths['private/limit-watcher/scripts/monitor.py'])
    require(monitor.marker_state(runtime.base / 'watcher')['identityState'] not in {'matched', 'unknown'},
            'startup rollback requires verified worker exit')
    runtime.check_binding()
    monitor.write(runtime.base / 'watcher/control.json', before['control'])


def execute_workflow_command(runtime, w, engine, command, payload, usage_input=None, startup_pin=None,
                             *, account_recheck=None):
    guarded = command in ACTIVATION_COMMANDS | TERMINAL_COMMANDS | NEW_WORK_COMMANDS | {
        'stop', 'observe-authorization', 'app-goal', 'recover-watcher', 'usage'}
    with lifecycle_lock(runtime) if guarded else contextlib.nullcontext():
        if command == 'recover-watcher':
            require(not payload and usage_input and startup_pin is None,
                    'watcher process recovery requires fresh native usage and no other input')
            current = read(engine.path)
            engine.authorized(current)
            require(not w.user_stop_pending(current), 'user stop preserves the recovery gate')
            if current['goal_id'] is not None:
                engine.app_goal(current, current.get('authorization', current.get('native_binding')))
            if current.get('checkpoint'):
                engine.verify_checkpoint(current, current=True)
            before = watcher_control_snapshot(runtime)
            if before is not None:
                before['usage'] = read(runtime.base / 'watcher/usage-source.json')
            try:
                watcher_command(runtime, 'start', '--usage-input', usage_input, process_recovery=True)
                sample = await_watcher_sample(runtime, usage_input, timeout=8)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                restore_failed_telemetry_start(runtime, engine, before, status='active')
                raise
            return {'status': current['status'], 'watcher': watcher_summary(sample)}
        if command == 'halt':
            require('usage_failure' not in payload, 'watcher stop cause is supplied by candidate only')
            failure = telemetry_failure(runtime)
            current = read(engine.path)
            if failure is None and 'native_binding' in current:
                wait = resource_wait(runtime, watcher_command(runtime, 'status'))
                failure = wait['failure'] if wait else None
            if failure is not None and failure['at'] <= current.get('stopped_at', -1):
                payload['usage_failure'] = failure
        if command not in ACTIVATION_COMMANDS:
            require(startup_pin is None, 'startup attempt pin only applies to initial activation')
            require(command != 'status' or not usage_input, 'status is read-only; use ingest to publish usage')
            sample = None
            renew_observation = None
            if command == 'usage' and usage_input:
                require(not payload, 'native usage refresh takes --usage-input without a separate payload')
                document = read(Path(usage_input))
                control = read(runtime.base / 'watcher/control.json')
                monitor = load_module('candidate_usage_refresh', runtime.paths['private/limit-watcher/scripts/monitor.py'])
                receipt = monitor.normalize_usage(control, document)
                source = runtime.base / 'watcher/usage-source.json'
                previous = read(source) if source.is_file() else None
                current = read(engine.path)
                if (current['status'] == 'active' and not w.user_stop_pending(current)
                        and (previous is None or previous['epoch'] != control['epoch']
                             or receipt['observedAt'] > previous['observedAt'])):
                    renew_observation = receipt
                watcher_command(runtime, 'ingest', '--usage-input', usage_input)
                sample = await_watcher_sample(runtime, usage_input, timeout=8)
                payload = {'observed_at': receipt['observedAt'], 'rateLimits': {
                    'primary': receipt['windows']['300'], 'secondary': receipt['windows']['10080']}}
            elif usage_input:
                watcher_command(runtime, 'ingest', '--usage-input', usage_input)
            if command in DISPATCH_COMMANDS:
                sample = renew_for_work(runtime, command, usage_input)
            elif command == 'status' and (runtime.base / 'watcher/ownership.json').is_file():
                sample = watcher_command(runtime, 'status')
            elif command in NEW_WORK_COMMANDS and (runtime.base / 'watcher/control.json').is_file():
                require_work_open(watcher_command(runtime, 'status'))
            try:
                result = engine.execute(command, payload)
                if renew_observation is not None and result.get('action') in {'CONTINUE', 'CHECKPOINT_SOON'}:
                    renewed = watcher_command(runtime, 'renew')
                    require_work_open(renewed)
                    require(renewed.get('health', {}).get('healthy') is True
                            and renewed.get('at') == renew_observation['observedAt']
                            and renewed.get('usageSourceId') == renew_observation['sourceId'],
                            'lease renewal requires the same healthy native receipt')
                    sample = renewed
                if command in TERMINAL_COMMANDS and result.get('status') in {'halted', 'complete'}:
                    sample = watcher_stop_verified(runtime)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
                if command == 'halt' and engine.path.exists():
                    current = w.read_json(engine.path)
                    if current.get('status') in {'stopping', 'halted'}:
                        if sample is None and (runtime.base / 'watcher/control.json').is_file():
                            try:
                                sample = watcher_command(runtime, 'status')
                            except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                                sample = {'health': {'identityState': 'unknown'}}
                        error.stop_report = stop_report(w, engine, current, sample, verify_checkpoint=True)
                raise
            if sample is not None and command in {'usage', 'status', 'complete', 'halt'}:
                result['watcher'] = watcher_summary(sample)
            if command == 'status' and result['status'] == 'active' and (sample is None or not result['watcher']['healthy']):
                watcher = result.get('watcher') or {}
                blocker = watcher.get('diagnosticCode') or watcher.get('exitReason') or 'watcher_process_unavailable'
                readiness = result['readiness']
                readiness['blockers'].append(blocker)
                readiness['ready_tasks'] = []
                for waiting in readiness['tasks'].values():
                    waiting.append(blocker)
            if command in {'halt', 'status', 'stop'} and engine.path.exists():
                current = w.read_json(engine.path)
                if current['status'] in {'stopping', 'halted'}:
                    if sample is None and (runtime.base / 'watcher/control.json').is_file():
                        sample = watcher_command(runtime, 'status')
                    wait = resource_wait(runtime, sample) if sample else None
                    report = stop_report(w, engine, current, sample, wait,
                                         verify_checkpoint=current['status'] == 'halted')
                    result['stop_report'] = report
                    if (report['reason'] == 'quota_wait' and wait and current.get('usage_failure') == wait['failure']
                            and w.can_wait_for_resources(current)):
                        result['resource_wait'] = {**wait, 'goal_id': current['goal_id'],
                                                   'thread_id': current['thread_id']}
                        if current['status'] == 'halted':
                            report['next_check'].update(renewed_quota_check(runtime, current, wait))
            return result
        preflight_activation(w, engine, command, payload)
        initial = command in {'activate', 'bind-active-goal'}
        pre_state = state_fingerprint(engine)
        options = startup_retry_options(runtime, engine, command, payload, startup_pin) if initial else ()
        require(initial or startup_pin is None, 'startup pin cannot replace resume authority')
        before = watcher_control_snapshot(runtime)
        record = None
        if initial:
            record = dict(schema_version=1, command=command, identity=activation_identity(command, payload),
                          pre_state_sha256=pre_state, binding_sha256=hashlib.sha256(encoded(runtime.binding)).hexdigest(),
                          phase='prepared', failure=None, updated_at=time.time())
            record_activation_attempt(runtime, record)
        if command == 'resume' and payload.get('usage_recovery') is True:
            current = read(engine.path)
            require(current.get('usage_failure') is not None and current['usage_failure'] == telemetry_failure(runtime),
                    'recorded and current expired telemetry must match')
        if command == 'resume' and payload.get('resource_recovery') is True:
            current = read(engine.path)
            wait = resource_wait(runtime, watcher_command(runtime, 'status'))
            require(usage_input and wait and current.get('usage_failure') == wait['failure'],
                    'recorded and current resource stop must match with a fresh usage receipt')
        account_changed = False
        if account_recheck is not None:
            require(command == 'resume' and payload.get('resource_recovery') is True,
                    'account change only applies to an owned quota wait')
            account_changed = account_recheck(current, wait, read(Path(usage_input)))
            require(type(account_changed) is bool, 'automatic recovery account check must be conclusive')
        try:
            if account_recheck is None:
                sample = watcher_ready(runtime, command, payload, usage_input, startup_options=options)
            else:
                sample = watcher_ready(runtime, command, payload, usage_input, startup_options=options,
                                       account_changed=account_changed)
                require(account_recheck(current, wait, read(Path(usage_input))) == account_changed,
                        'automatic recovery account changed during startup')
            result = engine.execute(command, payload)
            sample = watcher_command(runtime, 'status')
            require(sample.get('health', {}).get('healthy') is True,
                    'integrated watcher lost health at activation commit; reconcile recorded workflow state')
            if record is not None:
                record.update(phase='committed', updated_at=time.time())
                record_activation_attempt(runtime, record)
            result['watcher'] = watcher_summary(sample)
            return result
        except BaseException as error:
            watcher_stop_verified(runtime)
            if initial:
                restore_failed_initial_start(runtime, engine, before, pre_state)
                record.update(phase='failed', failure=telemetry_failure(runtime), updated_at=time.time())
                pin = record_activation_attempt(runtime, record)
                error.startup_retry = dict(attempt_sha256=pin, command=command)
            elif payload.get('usage_recovery') is True or payload.get('resource_recovery') is True:
                restore_failed_telemetry_start(runtime, engine, before)
            raise

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--manifest-sha256', required=True, help='Externally preserved build receipt pin; never recompute after an unexpected change')
    parser.add_argument('--version', required=True)
    parser.add_argument('--project')
    parser.add_argument('--run-id')
    sub = parser.add_subparsers(dest='mode', required=True)
    workflow = sub.add_parser('workflow')
    workflow.add_argument('command')
    workflow.add_argument('--input')
    workflow.add_argument('--startup-attempt-sha256', help='Externally retained failure receipt pin for safe initial activation retry')
    workflow.add_argument('--usage-input', help='Fresh receipt from the existing Codex usage tool')
    coordination = sub.add_parser('coordination')
    coordination.add_argument('--input', required=True)
    coordination.add_argument('--usage-input')
    watcher = sub.add_parser('watcher')
    watcher.add_argument('watcher_args', nargs=argparse.REMAINDER)
    install = sub.add_parser('install')
    install.add_argument('--destination', required=True)
    install.add_argument('--update', action='store_true')
    args = parser.parse_args(argv)
    try:
        runtime = Runtime(args)
        if args.mode == 'install':
            result = stage_install(runtime, args.destination, args.update)
        elif args.mode == 'watcher':
            require(args.watcher_args, 'watcher command required')
            runtime.bind()
            mutation = args.watcher_args[0] in {'start', 'stop', 'renew', 'ingest', 'once'}
            with lifecycle_lock(runtime) if mutation else contextlib.nullcontext():
                result = watcher_command(runtime, args.watcher_args[0], *args.watcher_args[1:])
            watcher_action = args.watcher_args[0]
            terminal = result.get('health', {}).get('exitReason')
            if watcher_action in {'status', 'stop'} and not (runtime.base / 'state.json').exists() and (
                    watcher_action == 'stop' or result.get('action') == 'SAVE_AND_STOP' or terminal):
                sample = result if watcher_action == 'status' else {'health': {'identityState': result.get('worker')}}
                wait = resource_wait(runtime, sample) if result.get('action') == 'SAVE_AND_STOP' else None
                report = stop_report(runtime.core, None, {'status': 'watcher_only', 'stopped_at': result.get('at')},
                                     sample, wait)
                report['checkpoint']['status'] = 'not_managed'
                result['stop_report'] = report
        else:
            w, engine = runtime.workflow(bind=not (args.mode == 'workflow' and args.command == 'status'))
            if args.mode == 'coordination':
                request = w.read_json(Path(args.input))
                w.require(type(request) is dict and set(request) <= {'batch_id', 'steps', 'seen'} and {'batch_id', 'steps'} <= set(request), 'batch_id and steps required')
                if 'seen' in request:
                    w.check_field(request['seen'], 'strings', '$.seen')
                commands = {step.get('command') for step in request['steps'] if type(step) is dict}
                require(not commands & (ACTIVATION_COMMANDS | TERMINAL_COMMANDS),
                        'lifecycle transitions require direct workflow command')
                if commands & NEW_WORK_COMMANDS and (runtime.base / 'watcher/control.json').is_file():
                    require_work_open(watcher_command(runtime, 'status'))
                if args.usage_input:
                    watcher_command(runtime, 'ingest', '--usage-input', args.usage_input)
                adapter = load_module('candidate_coordination', runtime.paths['scripts/coordination.py'])
                def execute_step(command, payload):
                    return execute_workflow_command(runtime, w, engine, command, payload,
                                                    args.usage_input if command in DISPATCH_COMMANDS else None)
                result = adapter.Coordination(engine, execute=execute_step).batch(
                    request['batch_id'], request['steps'], request.get('seen'))
                print(json.dumps(result, ensure_ascii=False))
                return 1 if result['blocker'] else 0
            if args.command == 'validate':
                require(not args.input and not args.usage_input, 'validate takes no input')
                result = dict(identity=IDENTITY, version=VERSION, run_id=args.run_id, state_base=str(engine.base), manifest_sha256=runtime.pin,
                    roles={name: engine.settings(name, None) for name in engine.catalog}, missing_dependencies=[])
            else:
                require(args.command in w.COMMAND_FIELDS or args.command == 'recover-watcher',
                        'unsupported candidate workflow command')
                payload = w.read_json(Path(args.input)) if args.input else w.strict_json(sys.stdin.read() or '{}')
                result = execute_workflow_command(runtime, w, engine, args.command, payload, args.usage_input, args.startup_attempt_sha256)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (CandidateError, OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        failure = dict(error=str(exc), code=getattr(exc, 'code', 'CANDIDATE_REFUSED'), field=getattr(exc, 'field', '$'))
        for key, attr in (('invalidation', 'receipt'), ('startup_retry', 'startup_retry'), ('stop_report', 'stop_report')):
            if hasattr(exc, attr):
                failure[key] = getattr(exc, attr)
        print(json.dumps(failure, ensure_ascii=False), file=sys.stderr)
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
