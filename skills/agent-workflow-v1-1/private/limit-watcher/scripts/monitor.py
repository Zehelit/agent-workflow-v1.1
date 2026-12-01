"""Bounded model-free usage sampler. Never starts model sessions or resumes work."""
import argparse
import ctypes
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import traceback
import uuid

LEASE_SECONDS = 600
HEARTBEAT_SECONDS = 1
HEARTBEAT_MAX_AGE = 5
HISTORY_LIMIT = 20
USAGE_MAX_AGE = 300
USAGE_SOURCE = 'mcp__codex_app__get_usage_limits'
DIAGNOSTIC_CODES = {'monitor_validation', 'usage_receipt_expired', 'usage_receipt_invalid',
                    'usage_source_invalid', 'usage_bucket_missing', 'usage_windows_missing',
                    'usage_receipt_replay', 'usage_receipt_missing', 'usage_receipt_identity',
                    'usage_source_read_failed'}
DIAGNOSTIC_ERRORS = {'MonitorError', 'OSError', 'ValueError', 'RuntimeError', 'KeyError',
                     'TimeoutError', 'TypeError', 'FileNotFoundError', 'PermissionError',
                     'UnicodeDecodeError'}
SCHEMA_VERSION = 1
MAX_FINITE_INTEGER = int(sys.float_info.max)
MAX_PID = 0xffffffff if os.name == 'nt' else 0x7fffffff
WRITE_RETRY_SECONDS = 0.5
WRITE_RETRY_INTERVAL = 0.01
HEALTH_STATES = ('running', 'stopped')
HEALTH_REASONS = (None, 'explicit_stop', 'lease_expired', 'measurement_failure',
                  'usage_threshold', 'early_reserve', 'save_latched', 'worker_error')
_write_lock = threading.RLock()
_runtime = None


class MonitorError(RuntimeError):
    def __init__(self, message, code='monitor_validation'):
        super().__init__(message)
        self.code = code


def require(condition, message, code='monitor_validation'):
    if not condition:
        raise MonitorError(message, code)


def number(value):
    # math.isfinite converts integers to float and can itself raise OverflowError.
    if type(value) is int:
        return -MAX_FINITE_INTEGER <= value <= MAX_FINITE_INTEGER
    return type(value) is float and math.isfinite(value)


def write(path, value):
    with _write_lock:
        tmp = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
        backup = path.with_name(path.name + '.bak-' + uuid.uuid4().hex)
        try:
            tmp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding='utf-8')
            deadline = time.monotonic() + WRITE_RETRY_SECONDS
            while True:
                try:
                    if os.name == 'nt' and path.exists():
                        replace_existing_windows(path, tmp, backup)
                    else:
                        os.replace(tmp, path)
                    break
                except PermissionError as error:
                    # Windows readers can briefly deny replacement of the old file.
                    # Keep its complete bytes until replacement succeeds; permanent
                    # permissions and all other failures still surface promptly.
                    remaining = deadline - time.monotonic()
                    if os.name != 'nt' or getattr(error, 'winerror', None) not in (5, 32, 33) or remaining <= 0:
                        raise
                    time.sleep(min(WRITE_RETRY_INTERVAL, remaining))
        finally:
            # Preserve both recovery files after an ambiguous native failure.
            if not backup.exists():
                tmp.unlink(missing_ok=True)


def replace_existing_windows(path, tmp, backup):
    """Replace an existing file with Windows ACL preservation and recovery bytes."""
    from ctypes import wintypes
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.ReplaceFileW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                 wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
    api.ReplaceFileW.restype = wintypes.BOOL
    if api.ReplaceFileW(str(path), str(tmp), str(backup), 0, None, None):
        backup.unlink()
        return
    error = ctypes.WinError(ctypes.get_last_error())
    if backup.exists():
        if not path.exists():
            os.replace(backup, path)
        else:
            raise MonitorError('Windows replacement left a recovery backup') from error
    raise error


def strict_json(text):
    def duplicates(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'duplicate JSON key')
            result[key] = value
        return result
    def finite_float(text):
        value = float(text)
        require(math.isfinite(value), 'nonfinite JSON')
        return value
    def finite_int(text):
        value = int(text)
        require(number(value), 'JSON integer outside finite numeric range')
        return value
    return json.loads(text, object_pairs_hook=duplicates, parse_float=finite_float, parse_int=finite_int,
                      parse_constant=lambda value: (_ for _ in ()).throw(MonitorError('nonfinite JSON')))


def read(path):
    deadline = time.monotonic() + WRITE_RETRY_SECONDS
    while True:
        try:
            with shared_reader(path) as handle:
                return strict_json(handle.read())
        except (PermissionError, FileNotFoundError) as error:
            remaining = deadline - time.monotonic()
            # Windows replacement may briefly expose a missing name (2), as
            # well as sharing/lock violations. Never infer data or identity.
            # Permanent absence still fails within the same bounded deadline.
            if getattr(error, 'winerror', None) not in (2, 32, 33) or remaining <= 0:
                raise
            time.sleep(min(WRITE_RETRY_INTERVAL, remaining))


def shared_reader(path):
    """Open watcher state with FILE_SHARE_DELETE for concurrent publication."""
    if os.name != 'nt':
        return path.open('r', encoding='utf-8')
    import msvcrt
    from ctypes import wintypes
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    api.CreateFileW.restype = wintypes.HANDLE
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    api.CloseHandle.restype = wintypes.BOOL
    handle = api.CreateFileW(str(path), 0x80000000, 0x7, None, 3, 0x80, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    except BaseException:
        api.CloseHandle(handle)
        raise
    return os.fdopen(descriptor, 'r', encoding='utf-8')


def identity(pid):
    """Actual worker identity, not the Popen launcher PID. No process mutation."""
    require(type(pid) is int and 0 < pid <= MAX_PID, 'invalid PID')
    if os.name == 'nt':
        from ctypes import wintypes
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        api.OpenProcess.restype = wintypes.HANDLE
        api.CloseHandle.argtypes = [wintypes.HANDLE]
        api.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        api.GetProcessTimes.restype = wintypes.BOOL
        api.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        api.GetExitCodeProcess.restype = wintypes.BOOL
        handle = api.OpenProcess(0x1000, False, pid)
        if not handle:
            return {'state': 'absent' if ctypes.get_last_error() == 87 else 'unknown'}
        try:
            code = wintypes.DWORD()
            if not api.GetExitCodeProcess(handle, ctypes.byref(code)):
                return {'state': 'unknown'}
            if code.value != 259:
                return {'state': 'absent'}
            times = [wintypes.FILETIME() for _ in range(4)]
            if not api.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
                return {'state': 'unknown'}
            start = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
            return {'state': 'live', 'pid': pid, 'startIdentity': 'windows-filetime:' + str(start)}
        finally:
            api.CloseHandle(handle)
    try:
        stat = Path('/proc', str(pid), 'stat').read_text()
        tail = stat[stat.rfind(')') + 2:].split()
        if tail[0] == 'Z':
            return {'state': 'absent'}
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        return {'state': 'live', 'pid': pid, 'startIdentity': 'linux:' + boot + ':' + tail[19]}
    except FileNotFoundError:
        return {'state': 'absent'}
    except (OSError, IndexError):
        return {'state': 'unknown'}


def validate_windows(windows):
    require(type(windows) is dict, 'missing windows')
    result = {}
    for key in (300, 10080):
        window = windows.get(key, windows.get(str(key)))
        require(type(window) is dict, 'missing window')
        require(window.get('windowDurationMins') == key and type(window.get('windowDurationMins')) is int,
                'invalid window duration')
        require(number(window.get('usedPercent')) and 0 <= window['usedPercent'] <= 100, 'unknown usage')
        require(number(window.get('resetsAt')) and window['resetsAt'] > 0, 'unknown reset')
        # Persist only approved measurement fields, never account IDs or arbitrary server payloads.
        result[key] = {name: window[name] for name in ('windowDurationMins', 'usedPercent', 'resetsAt')}
    return result


class OwnedProcess:
    """Keep an OS ownership boundary for the Python worker and its descendants."""
    def __init__(self, argv, **kwargs):
        self.job = None
        self.api = None
        self.parent_job = None
        kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        if os.name == 'nt':
            # Assign before any user code can spawn a descendant (including a venv launcher).
            kwargs['creationflags'] |= 0x4  # CREATE_SUSPENDED
        if os.name != 'nt':
            kwargs['start_new_session'] = True
        self.proc = subprocess.Popen(argv, **kwargs)
        try:
            if os.name == 'nt':
                from ctypes import wintypes
                class Basic(ctypes.Structure):
                    _fields_ = [('perProcess', ctypes.c_int64), ('perJob', ctypes.c_int64),
                                ('flags', wintypes.DWORD), ('min', ctypes.c_size_t), ('max', ctypes.c_size_t),
                                ('active', wintypes.DWORD), ('affinity', ctypes.c_size_t),
                                ('priority', wintypes.DWORD), ('scheduling', wintypes.DWORD)]
                class IO(ctypes.Structure):
                    _fields_ = [(name, ctypes.c_uint64) for name in ('readOps', 'writeOps', 'otherOps',
                                                                   'readBytes', 'writeBytes', 'otherBytes')]
                class Extended(ctypes.Structure):
                    _fields_ = [('basic', Basic), ('io', IO), ('processMemory', ctypes.c_size_t),
                                ('jobMemory', ctypes.c_size_t), ('peakProcess', ctypes.c_size_t),
                                ('peakJob', ctypes.c_size_t)]
                api = ctypes.WinDLL('kernel32', use_last_error=True)
                api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
                api.CreateJobObjectW.restype = wintypes.HANDLE
                api.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
                api.SetInformationJobObject.restype = wintypes.BOOL
                api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
                api.AssignProcessToJobObject.restype = wintypes.BOOL
                api.CloseHandle.argtypes = [wintypes.HANDLE]
                api.GetCurrentProcess.restype = wintypes.HANDLE
                api.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
                api.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                         wintypes.DWORD, ctypes.c_void_p]
                member, parent_limits = wintypes.BOOL(), Extended()
                if api.IsProcessInJob(api.GetCurrentProcess(), None, ctypes.byref(member)):
                    self.parent_job = {'member': bool(member.value), 'limits': None}
                    if member.value and api.QueryInformationJobObject(None, 9, ctypes.byref(parent_limits),
                                                                     ctypes.sizeof(parent_limits), None):
                        self.parent_job['limits'] = parent_limits.basic.flags
                self.api, self.job, self.limits = api, api.CreateJobObjectW(None, None), Extended()
                require(bool(self.job), 'owned process job unavailable')
                self.limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                require(api.SetInformationJobObject(self.job, 9, ctypes.byref(self.limits), ctypes.sizeof(self.limits)),
                        'owned process job limits unavailable')
                require(api.AssignProcessToJobObject(self.job, wintypes.HANDLE(int(self.proc._handle))),
                        'owned process job assignment unavailable')
                class ThreadEntry(ctypes.Structure):
                    _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('thread', wintypes.DWORD),
                                ('owner', wintypes.DWORD), ('basePriority', wintypes.LONG),
                                ('deltaPriority', wintypes.LONG), ('flags', wintypes.DWORD)]
                api.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
                api.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
                api.Thread32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(ThreadEntry)]
                api.Thread32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(ThreadEntry)]
                api.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                api.OpenThread.restype = wintypes.HANDLE
                api.ResumeThread.argtypes = [wintypes.HANDLE]
                api.ResumeThread.restype = wintypes.DWORD
                snapshot = api.CreateToolhelp32Snapshot(4, 0)
                require(snapshot not in (None, ctypes.c_void_p(-1).value), 'owned process thread snapshot unavailable')
                resumed = False
                try:
                    entry = ThreadEntry()
                    entry.size = ctypes.sizeof(entry)
                    found = api.Thread32First(snapshot, ctypes.byref(entry))
                    while found:
                        if entry.owner == self.proc.pid:
                            thread = api.OpenThread(2, False, entry.thread)
                            require(bool(thread), 'owned process thread unavailable')
                            try:
                                require(api.ResumeThread(thread) == 1, 'owned process resume failed')
                                resumed = True
                            finally:
                                api.CloseHandle(thread)
                            break
                        found = api.Thread32Next(snapshot, ctypes.byref(entry))
                finally:
                    api.CloseHandle(snapshot)
                require(resumed, 'owned process initial thread unavailable')
        except Exception:
            self.close()
            raise

    def detach(self):
        """A verified persistent worker now owns its lease; do not terminate it."""
        if self.job:
            self.limits.basic.flags = 0
            require(self.api.SetInformationJobObject(self.job, 9, ctypes.byref(self.limits), ctypes.sizeof(self.limits)),
                    'worker ownership transfer failed')
            self.api.CloseHandle(self.job)
            self.job = None

    def close(self):
        if self.job:
            self.api.CloseHandle(self.job)
            self.job = None
        elif os.name != 'nt':
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        if self.proc.poll() is None:
            self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)


class UsageReading(dict):
    def __init__(self, windows, observed_at, source_id=None):
        super().__init__(windows)
        self.observed_at = observed_at
        self.source_id = source_id


def validate_usage_time(observed_at, now):
    require(number(observed_at) and 0 <= now - observed_at <= USAGE_MAX_AGE,
            'native usage receipt is missing, future or stale', 'usage_receipt_expired')


def normalize_usage(control, document, now=None):
    """Validate and normalize a coordinator-supplied native tool receipt."""
    now = time.time() if now is None else now
    validate_control(control)
    require(type(document) is dict and set(document) == {'source', 'sourceId', 'observedAt', 'result'},
            'invalid native receipt fields', 'usage_receipt_invalid')
    require(document['source'] == USAGE_SOURCE, 'native Codex usage tool required', 'usage_source_invalid')
    source_id = document['sourceId']
    require(type(source_id) is str and 0 < len(source_id.strip()) <= 200,
            'native tool receipt ID required', 'usage_receipt_invalid')
    validate_usage_time(document['observedAt'], now)
    require(document['observedAt'] > control.get('usageAfter', -1),
            'native usage must follow the stop observation', 'usage_receipt_replay')
    result = document['result']
    require(type(result) is dict, 'native usage result required', 'usage_receipt_invalid')
    buckets = result.get('rateLimitsByLimitId')
    if buckets is not None:
        require(type(buckets) is dict and type(buckets.get('codex')) is dict,
                'Codex usage bucket missing', 'usage_bucket_missing')
        rate = buckets['codex']
    else:
        rate = result.get('rateLimits')
    require(type(rate) is dict and rate.get('limitId', 'codex') == 'codex',
            'Codex usage bucket required', 'usage_bucket_missing')
    windows = {}
    for key in ('primary', 'secondary'):
        window = rate.get(key)
        require(type(window) is dict, 'both usage windows required', 'usage_windows_missing')
        duration = window.get('windowDurationMins')
        require(type(duration) is int and duration not in windows, 'invalid usage duration', 'usage_receipt_invalid')
        windows[duration] = window
    windows = validate_windows(windows)
    require(result.get('ordinaryUsageAllowed') is not False, 'native account forbids ordinary usage',
            'usage_receipt_invalid')
    normalized = {'schemaVersion': SCHEMA_VERSION, 'runId': control['runId'], 'epoch': control['epoch'],
             'source': USAGE_SOURCE, 'sourceId': source_id, 'observedAt': document['observedAt'],
             'windows': {str(key): window for key, window in windows.items()}}
    account_id = result.get('accountId')
    if type(account_id) is str and account_id:
        normalized['accountKey'] = hashlib.sha256(account_id.encode('utf-8')).hexdigest()
    return normalized


def publish_usage(base, control, document, now=None):
    value = normalize_usage(control, document, now)
    path = base / 'usage-source.json'
    if path.exists():
        previous = read(path)
        require(type(previous) is dict and previous.get('runId') == control['runId'],
                'stored usage source belongs to another run or is invalid', 'usage_receipt_identity')
        if previous.get('runId') == control['runId']:
            if previous == value:
                return value
            if previous.get('epoch') == control['epoch'] and previous.get('accountKey'):
                require(previous['accountKey'] == value.get('accountKey'),
                        'native account changed or is unverified; authorize a new epoch', 'usage_receipt_identity')
            require(previous.get('sourceId') != value['sourceId'] and number(previous.get('observedAt')) and
                    value['observedAt'] > previous['observedAt'],
                    'native usage replay or rollback refused', 'usage_receipt_replay')
    write(path, value)
    return value


def ingest_usage_input(base, control, input_path, now=None):
    path = Path(input_path)
    require(path.is_file() and path.stat().st_size <= 1024 * 1024,
            'bounded native usage input required', 'usage_receipt_invalid')
    return publish_usage(base, control, read(path), now)


def measure(base=None, control=None, now=None):
    """Read an existing native receipt. Never launch or connect a Codex process."""
    require(base is not None and control is not None, 'native usage source required', 'usage_receipt_missing')
    now = time.time() if now is None else now
    path = base / 'usage-source.json'
    require(path.is_file(), 'native usage receipt missing', 'usage_receipt_missing')
    value = read(path)
    require(type(value) is dict and set(value) - {'accountKey'} == {'schemaVersion', 'runId', 'epoch', 'source',
            'sourceId', 'observedAt', 'windows'} and type(value['schemaVersion']) is int and
            value['schemaVersion'] == SCHEMA_VERSION and value['source'] == USAGE_SOURCE,
            'invalid stored native receipt', 'usage_receipt_invalid')
    require(value['runId'] == control['runId'] and value['epoch'] == control['epoch'],
            'native usage run or epoch mismatch', 'usage_receipt_identity')
    require(type(value['sourceId']) is str and 0 < len(value['sourceId'].strip()) <= 200,
            'invalid stored receipt ID', 'usage_receipt_invalid')
    validate_usage_time(value['observedAt'], now)
    require(value['observedAt'] > control.get('usageAfter', -1),
            'native usage predates stop observation', 'usage_receipt_replay')
    require(type(value['windows']) is dict and set(value['windows']) == {'300', '10080'},
            'stored usage windows missing', 'usage_windows_missing')
    windows = validate_windows({int(key): window for key, window in value['windows'].items()})
    return UsageReading(windows, value['observedAt'], value['sourceId'])


def policy_card(control, now):
    exception = control.get('policyException')
    active = bool(exception and exception['runId'] == control['runId'] and
                  exception['validFrom'] <= now < exception['validUntil'])
    return {'runId': control['runId'], 'epoch': control['epoch'],
            'actualWindows': [300, 10080], 'decisionWindows': [300] if active else [300, 10080],
            'exception': exception, 'exceptionActive': active,
            'authorizationLifecycleChanged': False}


def validate_control(control):
    require(type(control) is dict and set(control) <= {
        'schemaVersion', 'active', 'expiresAt', 'runId', 'epoch', 'policyException',
        'continuationQuote', 'continuedAt', 'nativeTransition', 'usageRecovery', 'usageAfter'
    }, 'invalid control fields')
    require(control.get('schemaVersion') == SCHEMA_VERSION and type(control.get('schemaVersion')) is int,
            'invalid control schema')
    require(type(control.get('active')) is bool, 'invalid active flag')
    require(number(control.get('expiresAt')) and control['expiresAt'] >= 0, 'invalid lease')
    if 'usageAfter' in control:
        require(number(control['usageAfter']) and control['usageAfter'] >= 0, 'invalid usage freshness floor')
    for key in ('runId', 'epoch'):
        require(type(control.get(key)) is str and 0 < len(control[key]) <= 200, 'invalid run identity')
    exception = control.get('policyException')
    if exception is not None:
        require(type(exception) is dict and set(exception) == {
            'runId', 'userQuote', 'validFrom', 'validUntil', 'decisionWindows'
        }, 'invalid exception fields')
        require(exception['runId'] == control['runId'], 'exception run mismatch')
        require(type(exception['userQuote']) is str and 0 < len(exception['userQuote'].strip()) <= 2000,
                'exact user quote required')
        require(type(exception['decisionWindows']) is list and exception['decisionWindows'] == [300] and
                type(exception['decisionWindows'][0]) is int, 'unsupported decision policy')
        require(number(exception['validFrom']) and number(exception['validUntil']) and
                exception['validFrom'] < exception['validUntil'], 'invalid exception validity')
    if 'continuationQuote' in control:
        require(type(control['continuationQuote']) is str and 0 < len(control['continuationQuote'].strip()) <= 2000,
                'invalid continuation quote')
        require(number(control.get('continuedAt')), 'invalid continuation time')
    require(('continuationQuote' in control) == ('continuedAt' in control), 'incomplete continuation record')
    if 'nativeTransition' in control:
        transition = control['nativeTransition']
        require(type(transition) is dict and set(transition) == {'updatedAt', 'sourceId'} and
                number(transition['updatedAt']) and transition['updatedAt'] >= 0 and
                type(transition['sourceId']) is str and bool(transition['sourceId'].strip()),
                'invalid native transition record')
    if 'usageRecovery' in control:
        recovery = control['usageRecovery']
        require(type(recovery) is dict and set(recovery) in ({'observedAt', 'sourceId'}, {'observedAt', 'sourceId', 'resource'})
                and ('resource' not in recovery or recovery['resource'] is True)
                and number(recovery['observedAt']) and recovery['observedAt'] >= 0
                and type(recovery['sourceId']) is str and bool(recovery['sourceId'].strip()),
                'invalid telemetry recovery record')
    require(sum(key in control for key in ('continuationQuote', 'nativeTransition', 'usageRecovery')) <= 1,
            'mixed continuation records')
    return control


def default_control(run_id=None, now=None):
    now = time.time() if now is None else now
    return {'schemaVersion': SCHEMA_VERSION, 'active': True, 'expiresAt': now + LEASE_SECONDS,
            'runId': run_id or uuid.uuid4().hex, 'epoch': uuid.uuid4().hex, 'policyException': None}


def load_control(base):
    return validate_control(read(base / 'control.json'))


def workflow_schedule(helper=None, helper_sha256=None):
    if _runtime is not None:
        _runtime.check_binding()
        helper = _runtime.paths["scripts/workflow.py"]
        helper_sha256 = _runtime.files["scripts/workflow.py"]
    require(helper is not None and helper_sha256 is not None, 'explicit pinned schedule helper required')
    workflow = Path(helper).resolve()
    if helper_sha256 is not None:
        import hashlib
        require(hashlib.sha256(workflow.read_bytes()).hexdigest() == helper_sha256, 'schedule helper pin mismatch')
    spec = importlib.util.spec_from_file_location('usage_workflow', workflow)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.usage_schedule


def sample(previous=None, control=None, measurer=None, now=None, schedule=None):
    """Retry unknown measurement once; policy never changes actual measurements."""
    if previous and previous.get('action') == 'SAVE_AND_STOP':
        return dict(previous)
    control = validate_control(control or default_control())
    measurer = measurer or measure
    schedule = schedule or workflow_schedule()
    error_type = None
    diagnostic_code = None
    for attempt in range(2):
        try:
            reading = measurer()
            windows = validate_windows(dict(reading) if isinstance(reading, UsageReading) else reading)
            current = time.time() if now is None else now
            at = getattr(reading, 'observed_at', current)
            validate_usage_time(at, current)
            card = policy_card(control, current)
            raw_windows = {str(key): value for key, value in windows.items()}
            repeat_deadline = None
            if previous and previous.get('at') == at:
                require(previous.get('windows') == raw_windows,
                        'same native usage time has different readings', 'usage_receipt_replay')
                repeat_deadline = previous.get('next_check_at')
                require(number(repeat_deadline) and current < repeat_deadline,
                        'native usage receipt passed its adaptive deadline', 'usage_receipt_expired')
                if previous.get('policy', {}).get('decisionWindows') == card['decisionWindows']:
                    return dict(previous, policy=card, measurementAttempts=attempt + 1,
                                usageSourceId=getattr(reading, 'source_id', None))
            chosen = {key: windows[key] for key in card['decisionWindows']}
            prior = previous
            if prior and (not number(prior.get('at')) or not 0 < at - prior['at'] <= 600):
                prior = None
            if prior and prior.get('policy', {}).get('decisionWindows') != card['decisionWindows']:
                prior = None
            result = schedule(chosen, at, prior)
            if repeat_deadline is not None and repeat_deadline < result['next_check_at']:
                result['next_check_at'] = repeat_deadline
                result['check_interval_seconds'] = previous['check_interval_seconds']
            require(result['action'] == 'SAVE_AND_STOP' or current < result['next_check_at'],
                    'native usage receipt passed its adaptive deadline', 'usage_receipt_expired')
            result['windows'] = raw_windows
            result['policy'] = card
            result['measurementAttempts'] = attempt + 1
            result['exitReason'] = ('early_reserve' if result['action'] == 'SAVE_AND_STOP' and
                                    result['remaining'] > 20 else 'usage_threshold' if
                                    result['action'] == 'SAVE_AND_STOP' else None)
            result['errorType'] = None
            result['diagnosticCode'] = None
            result['usageSourceId'] = getattr(reading, 'source_id', None)
            return result
        except (OSError, ValueError, RuntimeError, KeyError, TimeoutError, TypeError) as error:
            name = type(error).__name__
            error_type = name if name in DIAGNOSTIC_ERRORS else 'RuntimeError'
            code = error.code if isinstance(error, MonitorError) else None
            diagnostic_code = code if type(code) is str and code in DIAGNOSTIC_CODES else 'usage_source_read_failed'
    at = time.time() if now is None else now
    return {'at': at, 'action': 'SAVE_AND_STOP', 'reason': 'usage unavailable after retry',
            'exitReason': 'measurement_failure', 'errorType': error_type, 'measurementAttempts': 2,
            'diagnosticCode': diagnostic_code,
            'policy': policy_card(control, at)}


def measurement_cycle(base, control, previous, schedule, now=None):
    """One integrity check and one bounded receipt read, independent of heartbeat."""
    if _runtime is not None:
        _runtime.check_binding()
    result = sample(previous, control, lambda: measure(base, control, now), now, schedule)
    latch(base, result, control)
    write(base / 'latest.json', result)
    if result.get('errorType'):
        path = base / 'diagnostics.json'
        try:
            old = read(path) if path.exists() else {}
            events = old.get('events', []) if type(old) is dict else []
        except (OSError, ValueError, RuntimeError):
            events = []
        events = events if type(events) is list else []
        # Allowlisted codes and classes only: never persist exception text or tool bodies.
        events = [value for value in events if type(value) is dict and set(value) == {
            'at', 'stage', 'code', 'errorType', 'attempts'} and number(value['at']) and
            value['stage'] == 'native_usage_read' and type(value['code']) is str and
            value['code'] in DIAGNOSTIC_CODES and type(value['errorType']) is str and
            value['errorType'] in DIAGNOSTIC_ERRORS and type(value['attempts']) is int and
            value['attempts'] in (1, 2)][-19:]
        events.append({'at': result['at'], 'stage': 'native_usage_read',
                       'code': result['diagnosticCode'], 'errorType': result['errorType'],
                       'attempts': result['measurementAttempts']})
        write(path, {'schemaVersion': SCHEMA_VERSION, 'events': events})
    return result


def heartbeat_once(base, worker):
    current = load_control(base)
    require(current['runId'] == worker['runId'] and current['epoch'] == worker['epoch'],
            'heartbeat ownership changed')
    event(base, worker, 'running', control=current)


def usage_token(base):
    try:
        stat = (base / 'usage-source.json').stat()
        return stat.st_mtime_ns, stat.st_size
    except FileNotFoundError:
        return None


def latch(base, result, control):
    if result.get('action') == 'SAVE_AND_STOP':
        write(base / 'save-latch.json', {'schemaVersion': SCHEMA_VERSION, 'runId': control['runId'],
                                       'epoch': control['epoch'], 'result': result})


def expired_telemetry(result):
    return (result.get('action') == 'SAVE_AND_STOP'
            and result.get('exitReason') == 'measurement_failure'
            and result.get('diagnosticCode') == 'usage_receipt_expired')


def resource_wait_windows(saved):
    """Identify the enforced windows that actually triggered the persisted stop."""
    if saved.get('action') != 'SAVE_AND_STOP' or saved.get('exitReason') not in {'early_reserve', 'usage_threshold'}:
        return {}
    chosen = saved.get('policy', {}).get('decisionWindows')
    if chosen not in ([300], [300, 10080]):
        return {}
    blocked = {}
    for duration in chosen:
        key = str(duration)
        window = saved.get('windows', {}).get(key, {})
        used, reset = window.get('usedPercent'), window.get('resetsAt')
        rate = saved.get('rates', {}).get(key, 0)
        if not (number(used) and 0 <= used <= 100 and number(reset) and reset > saved['at']
                and number(rate) and rate >= 0):
            return {}
        if used >= 80 or (rate > 0 and (80 - used) / rate <= 120):
            blocked[key] = reset
    return blocked


def recovery_time(control, saved):
    if 'usageRecovery' in control:
        if control['usageRecovery'].get('resource'):
            require(resource_wait_windows(saved), 'resource recovery requires an owned quota SAVE')
        else:
            require(expired_telemetry(saved), 'telemetry recovery cannot clear a quota or other SAVE')
        return control['usageRecovery']['observedAt']
    return (control.get('continuedAt') if control.get('continuationQuote') else
            control.get('nativeTransition', {}).get('updatedAt'))


def latched_result(base, control=None, *, allow_stopped_recovery=False):
    path = base / 'save-latch.json'
    if path.exists():
        saved = read(path)
        require(type(saved) is dict and type(saved.get('result')) is dict and
                saved.get('schemaVersion') == SCHEMA_VERSION and type(saved.get('runId')) is str and
                type(saved.get('epoch')) is str and saved['result'].get('action') == 'SAVE_AND_STOP' and
                number(saved['result'].get('at')), 'invalid SAVE latch')
        if control is None or saved.get('epoch') == control['epoch']:
            return saved['result']
        # An epoch change alone is never authorization to bypass a prior latch.
        continued = recovery_time(control, saved['result'])
        if (allow_stopped_recovery and continued is None and not control['active']
                and saved['runId'] == control['runId'] and (base / 'health.json').is_file()):
            health = read_health(base)
            if (health['state'] == 'stopped' and health.get('exitReason') == 'lease_expired'
                    and health['runId'] == control['runId'] and health['epoch'] not in {saved['epoch'], control['epoch']}
                    and marker_state(base)['identityState'] in {'absent', 'pid_reused'}):
                actual = identity(health['pid'])
                if actual['state'] == 'absent' or (
                        actual['state'] == 'live' and actual['startIdentity'] != health['startIdentity']):
                    # A failed process-only restart left an inactive epoch.
                    # Retain the SAVE as a barrier until an explicit continuation.
                    return saved['result']
        require(number(continued) and continued > saved['result'].get('at', 0),
                'SAVE requires a newer continuation transition')
        require(continued <= time.time(), 'continuation cannot be in future')
    latest = base / 'latest.json'
    if latest.exists():
        try:
            result = read(latest)
            require(type(result) is dict, 'invalid latest sample')
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            # The authoritative SAVE file was checked above. An unreadable
            # derived sample cannot be used as a decision in either direction.
            return None
        if result.get('action') == 'SAVE_AND_STOP':
            epoch = result.get('policy', {}).get('epoch')
            if control is None or epoch == control['epoch'] or not (control.get('continuationQuote') or
                                                                      control.get('nativeTransition') or control.get('usageRecovery')):
                return result
            continued = recovery_time(control, result)
            require(continued > result.get('at', 0), 'SAVE requires a newer continuation transition')
    return None


def read_health(base):
    health = read(base / 'health.json')
    require(type(health) is dict, 'invalid health object')
    require(type(health.get('schemaVersion')) is int and health['schemaVersion'] == SCHEMA_VERSION,
            'invalid health schema')
    fields = {'schemaVersion', 'pid', 'startIdentity', 'workerToken', 'runId', 'epoch',
              'state', 'heartbeatAt', 'leaseExpiresAt', 'exitReason', 'errorType'}
    require(fields <= set(health) <= fields | {'history'}, 'invalid health fields')
    require(type(health.get('pid')) is int and 0 < health['pid'] <= MAX_PID, 'invalid health PID')
    for key in ('startIdentity', 'workerToken', 'runId', 'epoch'):
        require(type(health.get(key)) is str and bool(health[key]), 'invalid health identity')
    require(type(health.get('state')) is str and health['state'] in HEALTH_STATES, 'invalid health state')
    for key in ('heartbeatAt', 'leaseExpiresAt'):
        require(number(health.get(key)) and health[key] >= 0, 'invalid health time')
    require(health.get('exitReason') in HEALTH_REASONS, 'invalid health reason')
    require(health.get('errorType') is None or type(health.get('errorType')) is str,
            'invalid health error type')
    if 'history' in health:
        history = health['history']
        require(type(history) is list and len(history) <= HISTORY_LIMIT, 'invalid health history')
        for entry in history:
            require(type(entry) is dict and set(entry) == {'at', 'state', 'exitReason', 'errorType'},
                    'invalid health history entry')
            require(number(entry['at']) and entry['at'] >= 0, 'invalid health history time')
            require(type(entry['state']) is str and entry['state'] in HEALTH_STATES,
                    'invalid health history state')
            require(entry['exitReason'] in HEALTH_REASONS, 'invalid health history reason')
            require(entry['errorType'] is None or type(entry['errorType']) is str,
                    'invalid health history error type')
    return health


def marker_state(base, now=None):
    now = time.time() if now is None else now
    marker_path = base / 'running.json'
    try:
        health = read_health(base) if (base / 'health.json').exists() else {}
        if not marker_path.exists():
            return {'identityState': 'absent', 'liveIdentity': False, 'heartbeatFresh': False}
        marker = read(marker_path)
        require(type(marker) is dict and type(marker.get('pid')) is int and
                type(marker.get('startIdentity')) is str and type(marker.get('workerToken')) is str,
                'invalid worker marker')
        actual = identity(marker['pid'])
        matched = actual['state'] == 'live' and actual['startIdentity'] == marker['startIdentity']
        state = 'matched' if matched else 'pid_reused' if actual['state'] == 'live' else actual['state']
        heartbeat = health.get('heartbeatAt')
        fresh = bool(matched and health.get('workerToken') == marker['workerToken'] and
                     health.get('pid') == marker['pid'] and health.get('startIdentity') == marker['startIdentity'] and
                     health.get('runId') == marker.get('runId') and health.get('epoch') == marker.get('epoch') and
                     health.get('state') == 'running' and number(heartbeat) and 0 <= now - heartbeat <= HEARTBEAT_MAX_AGE)
        return {'identityState': state, 'liveIdentity': matched, 'heartbeatFresh': fresh, 'marker': marker}
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        return {'identityState': 'unknown', 'liveIdentity': False, 'heartbeatFresh': False}


def observe_worker_identity(base, timeout=0.5):
    """Re-observe an unknown handle without launch, renewal or identity inference."""
    deadline = time.monotonic() + timeout
    while True:
        worker = marker_state(base)
        if worker['identityState'] != 'unknown' or time.monotonic() >= deadline:
            return worker
        time.sleep(min(0.01, max(0, deadline - time.monotonic())))


def status(base, now=None):
    now = time.time() if now is None else now
    control = load_control(base) if (base / 'control.json').exists() else None
    worker = marker_state(base, now)
    result = latched_result(base, control, allow_stopped_recovery=True)
    authoritative_save = result is not None
    if result is None:
        try:
            result = read(base / 'latest.json') if (base / 'latest.json').exists() else {'action': 'READ_USAGE'}
            require(type(result) is dict, 'invalid latest sample')
            result = dict(result)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            result = {'action': 'HOLD', 'diagnosticCode': 'latest_sample_invalid'}
    at = result.get('at')
    due = result.get('next_check_at')
    same_epoch = bool(control and result.get('policy', {}).get('epoch') == control['epoch'] and
                      result.get('policy', {}).get('runId') == control['runId'])
    if authoritative_save and control and not same_epoch:
        result['recoveryBarrier'] = True
    same_policy = bool(control and result.get('policy', {}).get('decisionWindows') ==
                       policy_card(control, now)['decisionWindows'])
    sample_fresh = bool(same_epoch and same_policy and number(at) and number(due) and
                        0 <= now - at <= 300 and now < due)
    if sample_fresh and result.get('action') != 'SAVE_AND_STOP':
        try:
            source = read(base / 'usage-source.json')
            sample_fresh = (source['runId'] == control['runId'] and source['epoch'] == control['epoch']
                            and source['observedAt'] == at and source['sourceId'] == result.get('usageSourceId'))
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            sample_fresh = False
    if not authoritative_save and not same_epoch and result.get('action') == 'SAVE_AND_STOP':
        result = {'action': 'READ_USAGE'}
    elif not sample_fresh and result.get('action') not in {'SAVE_AND_STOP', 'HOLD'}:
        result['action'] = 'READ_USAGE'
    if worker['identityState'] == 'unknown' and result.get('action') != 'SAVE_AND_STOP':
        result['action'] = 'HOLD'
    lease_valid = bool(control and control['active'] and now < control['expiresAt'] <= now + LEASE_SECONDS)
    worker_epoch = bool(control and worker.get('marker', {}).get('epoch') == control['epoch'] and
                        worker.get('marker', {}).get('runId') == control['runId'])
    result['health'] = {key: worker[key] for key in ('identityState', 'liveIdentity', 'heartbeatFresh')}
    result['health'].update({'leaseValid': lease_valid, 'sampleFresh': sample_fresh,
                            'leaseExpiresAt': control['expiresAt'] if lease_valid else None,
                            'workerEpochMatches': worker_epoch,
                            'healthy': worker['liveIdentity'] and worker['heartbeatFresh'] and worker_epoch and lease_valid and
                            sample_fresh and result.get('action') != 'SAVE_AND_STOP'})
    if (base / 'health.json').exists():
        try:
            health = read_health(base)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
            result['health'].update(identityState='unknown', liveIdentity=False,
                                   heartbeatFresh=False, healthy=False, errorType=type(error).__name__)
            if result.get('action') != 'SAVE_AND_STOP':
                result['action'] = 'HOLD'
        else:
            for key in ('exitReason', 'errorType', 'pid', 'startIdentity'):
                result['health'][key] = health.get(key)
    return result


def event(base, worker, state, reason=None, error_type=None, control=None):
    with _write_lock:
        old = read(base / 'health.json') if (base / 'health.json').exists() else {}
        require(type(old) is dict, 'invalid health object')
        history = old.get('history', [])
        if type(history) is not list:
            history = []
        history = [{key: item.get(key) for key in ('at', 'state', 'exitReason', 'errorType')}
                   for item in history[-HISTORY_LIMIT:] if type(item) is dict and
                   number(item.get('at')) and item.get('state') in ('running', 'stopped') and
                   item.get('exitReason') in (None, 'explicit_stop', 'lease_expired', 'measurement_failure',
                                              'usage_threshold', 'early_reserve', 'save_latched', 'worker_error') and
                   (item.get('errorType') is None or item.get('errorType') in
                    ('MonitorError', 'OSError', 'ValueError', 'RuntimeError', 'KeyError', 'Empty', 'TimeoutError',
                     'TypeError', 'BrokenPipeError', 'FileNotFoundError', 'PermissionError', 'UnicodeDecodeError'))]
        now = time.time()
        if state != old.get('state') or reason != old.get('exitReason') or error_type != old.get('errorType'):
            history = history[-(HISTORY_LIMIT - 1):] + [{'at': now, 'state': state,
                                                      'exitReason': reason, 'errorType': error_type}]
        value = {'schemaVersion': SCHEMA_VERSION, **worker, 'state': state, 'heartbeatAt': now,
                 'leaseExpiresAt': control.get('expiresAt') if control else None,
                 'exitReason': reason, 'errorType': error_type, 'history': history[-HISTORY_LIMIT:]}
        write(base / 'health.json', value)


def run(base, expected_epoch=None, worker_token=None):
    if _runtime is not None:
        _runtime.check_binding()
    control = load_control(base)
    if expected_epoch is not None:
        require(control['epoch'] == expected_epoch, 'worker epoch changed')
    saved = latched_result(base, control)
    if saved:
        return saved
    actual = identity(os.getpid())
    require(actual['state'] == 'live', 'worker identity unverifiable')
    worker = {'pid': actual['pid'], 'startIdentity': actual['startIdentity'],
              'workerToken': worker_token or uuid.uuid4().hex, 'runId': control['runId'], 'epoch': control['epoch']}
    lock = base / 'running.json'
    try:
        with lock.open('x', encoding='utf-8') as handle:
            json.dump(worker, handle)
    except FileExistsError:
        raise MonitorError('worker marker already claimed')
    terminal = 'worker_error'
    error_type = None
    stopped = threading.Event()
    def heartbeat():
        while not stopped.wait(HEARTBEAT_SECONDS):
            try:
                heartbeat_once(base, worker)
            except (OSError, ValueError, RuntimeError):
                # Main loop owns terminal reporting; a missed heartbeat is unhealthy.
                break
    pulse = threading.Thread(target=heartbeat, daemon=True)
    try:
        schedule = workflow_schedule()
        event(base, worker, 'running', control=control)
        pulse.start()
        try:
            previous = read(base / 'latest.json') if (base / 'latest.json').exists() else None
        except (OSError, ValueError, RuntimeError):
            previous = None
        if type(previous) is not dict or previous.get('policy', {}).get('epoch') != control['epoch']:
            previous = None
        # A new worker must evaluate the receipt it inherited before granting readiness.
        due = 0
        last_source = usage_token(base)
        while True:
            control = load_control(base)
            require(control['epoch'] == worker['epoch'] and control['runId'] == worker['runId'], 'worker ownership changed')
            if not control['active']:
                terminal = 'explicit_stop'
                break
            if time.time() >= control['expiresAt']:
                terminal = 'lease_expired'
                break
            require(control['expiresAt'] <= time.time() + LEASE_SECONDS, 'lease exceeds bounded duration')
            saved = latched_result(base, control)
            if saved:
                terminal, error_type = saved.get('exitReason', 'save_latched'), saved.get('errorType')
                break
            if previous and previous.get('policy', {}).get('decisionWindows') != policy_card(control, time.time())['decisionWindows']:
                due = 0
            source = usage_token(base)
            if time.time() >= due or source != last_source:
                previous = measurement_cycle(base, control, previous, schedule)
                last_source = source
                if previous['action'] == 'SAVE_AND_STOP':
                    terminal, error_type = previous['exitReason'], previous['errorType']
                    break
                due = previous['next_check_at']
            stopped.wait(0.2)
    except Exception as error:
        error_type = type(error).__name__
        terminal = 'worker_error'
        raise
    finally:
        stopped.set()
        if pulse.is_alive():
            pulse.join(timeout=2)
        event(base, worker, 'stopped', terminal, error_type, control)
        # Never remove another worker's marker.
        if lock.exists() and read(lock).get('workerToken') == worker['workerToken']:
            lock.unlink()
    return {'exitReason': terminal, 'errorType': error_type}


def claim_start(base):
    """Serialize launch decisions; unknown or live identity always holds."""
    worker = marker_state(base)
    require(worker['identityState'] not in ('matched', 'unknown'), 'existing worker live or identity unverifiable')
    if (base / 'running.json').exists():
        # Absent/reused identity was read and verified. No process is killed.
        (base / 'running.json').unlink()


def configure(base, args, now):
    existing = load_control(base) if (base / 'control.json').exists() else None
    saved = latched_result(base, existing, allow_stopped_recovery=args.new_epoch)
    resource = getattr(args, 'resource_recovery', False)
    if getattr(args, 'process_recovery', False):
        require(args.command == 'start' and args.usage_input and existing and existing['active']
                and existing['runId'] == args.run_id and not saved,
                'process recovery requires an active same-run watcher without a SAVE latch')
        require(marker_state(base)['identityState'] not in ('matched', 'unknown'),
                'old worker exit must be verified before process recovery')
        previous = read(base / 'usage-source.json')
        control = default_control(args.run_id, now)
        control['policyException'] = existing.get('policyException')
        # The previous epoch already validated this continuation against the
        # retained SAVE latch. Copy the evidence without advancing its time.
        for key in ('continuationQuote', 'continuedAt', 'nativeTransition', 'usageRecovery'):
            if key in existing:
                control[key] = existing[key]
        control['usageAfter'] = previous['observedAt']
        fresh = normalize_usage(control, read(Path(args.usage_input)), now)
        require(fresh['observedAt'] > previous['observedAt'] and fresh['sourceId'] != previous['sourceId'],
                'fresh native receipt after the lost worker is required')
        require(not previous.get('accountKey') or fresh.get('accountKey') == previous['accountKey'],
                'process recovery cannot carry authorization across account change', 'usage_receipt_identity')
    elif args.new_epoch:
        native = args.native_transition_at is not None or args.native_receipt is not None
        recovery_at = getattr(args, 'usage_recovery_at', None)
        recovery_receipt = getattr(args, 'usage_recovery_receipt', None)
        telemetry = recovery_at is not None or recovery_receipt is not None
        require(args.run_id and sum((bool(args.continuation_quote and args.continuation_quote.strip()), native, telemetry)) == 1,
                'new epoch requires exactly one direct quote, native transition or telemetry recovery')
        if native:
            require(number(args.native_transition_at) and args.native_receipt and args.native_receipt.strip()
                    and args.native_transition_at <= now, 'complete, past native transition required')
        if telemetry:
            recoverable = saved is not None and (resource_wait_windows(saved) if resource else expired_telemetry(saved))
            require(recoverable and existing is not None and args.run_id == existing['runId'],
                    'same-run quota stop required' if resource else 'same-run expired telemetry required')
            require(number(recovery_at) and recovery_at <= now and recovery_receipt
                    and recovery_receipt.strip(), 'complete, past telemetry recovery observation required')
        require(marker_state(base)['identityState'] not in ('matched', 'unknown'),
                'stop existing worker before new epoch')
        continued = recovery_at if telemetry else args.native_transition_at if native else now
        require(not saved or continued > saved.get('at', 0), 'continuation must follow SAVE')
        control = default_control(args.run_id, now)
        if saved:
            control['usageAfter'] = saved['at']
        if telemetry:
            control['usageRecovery'] = {'observedAt': recovery_at, 'sourceId': recovery_receipt}
            if resource:
                control['usageRecovery']['resource'] = True
            # A technical refresh must not silently change an authorized window policy.
            control['policyException'] = existing.get('policyException')
        elif native:
            control['nativeTransition'] = {'updatedAt': args.native_transition_at,
                                           'sourceId': args.native_receipt}
            if existing and args.run_id == existing['runId'] and policy_card(existing, now)['exceptionActive']:
                control['policyException'] = existing['policyException']
        else:
            control.update({'continuationQuote': args.continuation_quote, 'continuedAt': now})
    else:
        require(not resource, 'resource recovery requires a new epoch')
        require(not (args.continuation_quote or args.native_transition_at is not None or args.native_receipt
                     or getattr(args, 'usage_recovery_at', None) is not None
                     or getattr(args, 'usage_recovery_receipt', None)),
                'continuation evidence requires explicit new epoch')
        if saved:
            return None, saved
        control = existing or default_control(args.run_id, now)
        require(not args.run_id or args.run_id == control['runId'], 'run ID mismatch; explicit new epoch required')
    require(not (args.clear_exception and args.ignore_weekly_quote), 'conflicting exception options')
    if args.clear_exception:
        control['policyException'] = None
    if args.ignore_weekly_quote is not None:
        require(args.run_id == control['runId'] and args.ignore_weekly_quote.strip() and
                number(args.exception_expires_at) and now < args.exception_expires_at,
                'weekly exception requires matching run ID, exact quote and future expiry')
        control['policyException'] = {'runId': control['runId'], 'userQuote': args.ignore_weekly_quote,
                                      'validFrom': now, 'validUntil': args.exception_expires_at,
                                      'decisionWindows': [300]}
    else:
        require(args.exception_expires_at is None, 'exception expiry requires user quote')
    control['active'], control['expiresAt'] = True, now + LEASE_SECONDS
    validate_control(control)
    if resource:
        require(telemetry and args.usage_input, 'resource recovery requires fresh native usage evidence')
        path = Path(args.usage_input)
        require(path.is_file() and path.stat().st_size <= 1024 * 1024, 'bounded native usage input required')
        fresh = normalize_usage(control, read(path), now)
        require(getattr(args, 'account_changed', False) or
                all(fresh['observedAt'] >= reset and fresh['windows'][key]['resetsAt'] > reset
                    for key, reset in resource_wait_windows(saved).items()),
                'blocking Codex usage window has not reset')
        reading = UsageReading({int(key): window for key, window in fresh['windows'].items()}, fresh['observedAt'])
        decision = sample(control=control, measurer=lambda: reading, now=now, schedule=workflow_schedule())
        require(decision['action'] != 'SAVE_AND_STOP', 'reset observed but usage still requires SAVE_AND_STOP')
    write(base / 'control.json', control)
    return control, None


def main(argv=None, runtime=None, *, resource_recovery=False, account_changed=False, process_recovery=False):
    global _runtime
    _runtime = runtime
    if runtime is None and (Path(__file__).resolve().parents[3] / 'candidate-profile.json').exists():
        print(json.dumps({'action': 'HOLD', 'reason': 'private candidate watcher requires candidate.py'}))
        return 2
    if runtime is not None:
        runtime.check_binding()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['start', 'renew', 'stop', 'status', 'once', 'run', 'ingest'])
    parser.add_argument('--state-dir', required=True)
    parser.add_argument('--run-id')
    parser.add_argument('--new-epoch', action='store_true')
    parser.add_argument('--continuation-quote')
    parser.add_argument('--native-transition-at', type=float)
    parser.add_argument('--native-receipt')
    parser.add_argument('--usage-recovery-at', type=float)
    parser.add_argument('--usage-recovery-receipt')
    parser.add_argument('--ignore-weekly-quote')
    parser.add_argument('--exception-expires-at', type=float)
    parser.add_argument('--clear-exception', action='store_true')
    parser.add_argument('--usage-input', help='Native get_usage_limits receipt; does not invoke Codex')
    parser.add_argument('--worker-epoch', help=argparse.SUPPRESS)
    parser.add_argument('--worker-token', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    args.resource_recovery = resource_recovery
    require(not account_changed or (runtime is not None and resource_recovery and args.command == 'start'),
            'account recovery requires the pinned quota recovery runtime')
    args.account_changed = account_changed
    args.process_recovery = process_recovery
    if runtime is not None and args.command in ('start', 'renew', 'once', 'ingest'):
        require(args.run_id is None, 'candidate owns run ID')
        args.run_id = runtime.args.run_id
    base = Path(args.state_dir).resolve()
    base.mkdir(parents=True, exist_ok=True)
    try:
        require(args.command == 'run' or not (args.worker_epoch or args.worker_token), 'worker flags require run')
        require(args.command not in ('status', 'stop', 'run') or not args.usage_input,
                'usage input unsupported for command')
        if args.command == 'ingest':
            require(args.usage_input and not (args.new_epoch or args.continuation_quote or
                    args.native_transition_at is not None or args.native_receipt or
                    args.usage_recovery_at is not None or args.usage_recovery_receipt or
                    args.ignore_weekly_quote or args.exception_expires_at or args.clear_exception),
                    'ingest requires only a native usage input')
            control = load_control(base) if (base / 'control.json').exists() else default_control(args.run_id)
            require(not args.run_id or args.run_id == control['runId'], 'usage input run mismatch')
            saved = latched_result(base, control)
            require(not saved, 'SAVE remains latched; resume requires fresh authorization')
            value = ingest_usage_input(base, control, args.usage_input)
            if not (base / 'control.json').exists():
                control.update(active=False, expiresAt=0)
                write(base / 'control.json', control)
            print(json.dumps({'published': True, 'source': USAGE_SOURCE, 'observedAt': value['observedAt'],
                              'activated': False, 'runId': control['runId'], 'epoch': control['epoch']}))
            return 0
        if args.command in ('status', 'stop', 'run'):
            require(not (args.run_id or args.new_epoch or args.continuation_quote or args.native_transition_at is not None or
                         args.usage_recovery_at is not None or args.usage_recovery_receipt or
                         args.native_receipt or args.ignore_weekly_quote or
                         args.exception_expires_at or args.clear_exception), 'policy flags unsupported for command')
        if args.command == 'status':
            result = status(base)
        elif args.command == 'stop':
            run_id = runtime.args.run_id if runtime is not None else None
            control = load_control(base) if (base / 'control.json').exists() else default_control(run_id)
            control['active'], control['expiresAt'] = False, 0
            write(base / 'control.json', control)
            result = {'stopRequested': True, 'saveLatched': latched_result(
                base, control, allow_stopped_recovery=True) is not None,
                      'worker': marker_state(base)['identityState']}
        elif args.command == 'run':
            result = run(base, args.worker_epoch, args.worker_token)
        else:
            # Atomic launcher claim prevents concurrent starts before the worker marker exists.
            gate = base / 'launching.lock'
            try:
                with gate.open('x', encoding='utf-8') as handle:
                    json.dump(identity(os.getpid()), handle)
            except FileExistsError:
                raise MonitorError('launch operation already claimed; inspect owner before recovery')
            try:
                if args.command in ('start', 'once'):
                    worker = marker_state(base)
                    if process_recovery:
                        require(worker['identityState'] not in ('matched', 'unknown'),
                                'old worker exit must be verified before process recovery')
                    if worker['identityState'] == 'matched' and args.command == 'start' and not args.new_epoch:
                        # Start is idempotent for a verified worker, but cannot mutate its policy.
                        require(not (args.ignore_weekly_quote or args.clear_exception or (args.run_id and runtime is None)),
                                'use renew for live-worker policy changes')
                        if args.usage_input:
                            ingest_usage_input(base, load_control(base), args.usage_input)
                        result = status(base)
                        print(json.dumps(result, ensure_ascii=False))
                        return 0
                    claim_start(base)
                elif args.command == 'renew':
                    require(observe_worker_identity(base)['identityState'] != 'unknown', 'worker identity unverifiable')
                control, saved = configure(base, args, time.time())
                if args.usage_input and not saved:
                    ingest_usage_input(base, control, args.usage_input)
                if saved:
                    result = saved
                elif args.command == 'once':
                    previous = read(base / 'latest.json') if (base / 'latest.json').exists() else None
                    if previous and previous.get('policy', {}).get('epoch') != control['epoch']:
                        previous = None
                    result = measurement_cycle(base, control, previous, workflow_schedule())
                elif args.command == 'renew':
                    result = {'requested': 'renew', 'leaseSeconds': LEASE_SECONDS, **status(base)}
                else:
                    # Refuse before starting a worker if no current native receipt exists.
                    reading = measure(base, control)
                    preflight = sample(control=control, measurer=lambda: reading, schedule=workflow_schedule())
                    if preflight['action'] == 'SAVE_AND_STOP':
                        latch(base, preflight, control)
                        write(base / 'latest.json', preflight)
                        control.update(active=False, expiresAt=0)
                        write(base / 'control.json', control)
                        print(json.dumps(preflight, ensure_ascii=False))
                        return 2
                    worker_token = uuid.uuid4().hex
                    worker_argv = runtime.worker_prefix() + ['run'] if runtime is not None else [sys.executable, '-B', str(Path(__file__).resolve()), 'run', '--state-dir', str(base)]
                    worker_argv += ['--worker-epoch', control['epoch'], '--worker-token', worker_token]
                    # Keep a local traceback for an unexpected worker exit. The
                    # health receipt intentionally stores only the error class.
                    process_path = base / 'startup-process.json'
                    process = dict(runId=control['runId'], epoch=control['epoch'], launcherPid=os.getpid(),
                                   requestedAt=time.time(), firstMissing='process_launch')
                    write(process_path, process)
                    error_log = (base / 'worker-stderr.log').open('ab', buffering=0)
                    try:
                        owned = OwnedProcess(worker_argv, stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=error_log)
                    except (OSError, ValueError, RuntimeError) as error:
                        process.update(errorType=type(error).__name__, winerror=getattr(error, 'winerror', None))
                        write(process_path, process)
                        raise
                    finally:
                        error_log.close()
                    try:
                        process.update(launchedAt=time.time(), workerLauncherPid=owned.proc.pid,
                                       parentJob=owned.parent_job, firstMissing='worker_identity_or_heartbeat')
                        write(process_path, process)
                        deadline = time.monotonic() + 5
                        while time.monotonic() < deadline:
                            live = marker_state(base)
                            if live['liveIdentity'] and live['heartbeatFresh'] and live['marker']['workerToken'] == worker_token:
                                break
                            if ((base / 'health.json').exists() and read_health(base).get('state') == 'stopped' and
                                    read_health(base).get('workerToken') == worker_token):
                                break
                            time.sleep(0.05)
                        live = marker_state(base)
                        terminal = read_health(base) if (base / 'health.json').exists() else {}
                        require((live['liveIdentity'] and live['heartbeatFresh'] and
                                 live.get('marker', {}).get('epoch') == control['epoch']) or
                                (terminal.get('state') == 'stopped' and terminal.get('epoch') == control['epoch'] and
                                 terminal.get('workerToken') == worker_token),
                                'worker startup identity or terminal receipt unavailable')
                        evidence = live.get('marker') or terminal
                        process.update(observedAt=time.time(), workerPid=evidence.get('pid'),
                                       workerStartIdentity=evidence.get('startIdentity'),
                                       firstMissing=None if terminal.get('state') == 'stopped' else 'usable_sample',
                                       firstHealthState=terminal.get('state'), firstExitReason=terminal.get('exitReason'))
                        owned.detach()
                        process['detachedAt'] = time.time()
                        write(process_path, process)
                    except Exception:
                        control['active'], control['expiresAt'] = False, 0
                        write(base / 'control.json', control)
                        owned.close()
                        raise
                    result = {'requested': 'start', 'leaseSeconds': LEASE_SECONDS, **status(base)}
            finally:
                gate.unlink(missing_ok=True)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        if args.command == 'start' and type(locals().get('control')) is dict:
            try:
                if marker_state(base)['identityState'] == 'absent':
                    current = load_control(base)
                    if (current['runId'], current['epoch']) == (control['runId'], control['epoch']):
                        current.update(active=False, expiresAt=0)
                        write(base / 'control.json', current)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                pass  # Preserve the original failure; never touch an unknown/live owner.
        if args.command == 'run':
            traceback.print_exc(file=sys.stderr)
        # Keep operation diagnostics without recording arbitrary tool/exception bodies.
        code = error.code if isinstance(error, MonitorError) else None
        code = code if type(code) is str and code in DIAGNOSTIC_CODES else 'usage_source_read_failed'
        print(json.dumps({'action': 'HOLD', 'errorType': type(error).__name__, 'diagnosticCode': code, 'reason': str(error)
                          if isinstance(error, MonitorError) else 'monitor operation failed'}))
        return 2


if __name__ == '__main__':
    sys.exit(main())
