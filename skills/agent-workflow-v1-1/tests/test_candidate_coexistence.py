"""Real source/staged subprocess entry and owned-worker coexistence contracts."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
PYTHON = [sys.executable, '-X', 'utf8', '-B']

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}


def stable_state_hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()
            and not p.relative_to(root).as_posix().startswith('watcher/')}

class CandidateCoexistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='candidate-entry-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.project = self.base / 'project'
        self.project.mkdir()
        self.old = self.project / '.agent-workflow'
        self.old.mkdir()
        (self.old / 'state.json').write_text('old-state-untouched')
        (self.old / 'coordinator.lock').write_text('old-lock-untouched')
        self.home = self.base / 'decoy-home'
        for name in ('skills/agent-workflow/scripts/workflow.py', 'skills/limit-watcher/role.json', 'skills/limit-watcher/scripts/monitor.py'):
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('decoy must never load or change')
        self.preserved = (hashes(self.old), hashes(self.home))
        build = subprocess.run([*PYTHON, str(ROOT / 'tooling/build-candidate.py'), '--output', str(self.base / 'build')], capture_output=True, text=True)
        self.assertEqual(build.returncode, 0, build.stderr + build.stdout)
        self.package = self.base / 'build/agent-workflow-v1-1'
        self.manifest = self.package / 'manifest.json'
        self.pin = json.loads(build.stdout)['manifest_sha256']
        self.source = ROOT / 'skills/agent-workflow-v1-1/scripts/candidate.py'
        self.entry = self.package / 'scripts/candidate.py'

    def assert_preserved(self):
        self.assertEqual((hashes(self.old), hashes(self.home)), self.preserved)

    def test_release_promotion_keeps_old_watcher_and_checkpoint_mapping(self):
        router = ROOT / 'skills/agent-workflow-current/scripts/route.py'
        store = self.base / 'release-store'

        def route(*arguments, good=True):
            cmd = [*PYTHON, str(router), '--store', str(store), *arguments]
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', timeout=20)
            if not good:
                self.assertNotEqual(result.returncode, 0, result.stdout)
                return result.stderr
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        def for_run(action, run, *arguments):
            return route(action, '--project', str(self.project), '--run-id', run, *arguments)

        route('register-existing', '--package', str(self.package), '--receipt', str(self.package.parent / 'build-receipt.json'))
        self.activate('old-release')
        old = for_run('resolve', 'old-release')
        binding_path = self.state('old-release') / 'run-binding.json'
        binding = binding_path.read_bytes()
        watcher = for_run('run', 'old-release', 'watcher', 'status')
        self.assertTrue(watcher['health']['healthy'])

        source = self.base / 'second-source'
        new_source = source / 'skills/agent-workflow-v1-1'
        shutil.copytree(self.package, new_source)
        with (new_source / 'SKILL.md').open('a', encoding='utf-8') as stream:
            stream.write('\nUpdated release fixture.\n')
        build = self.base / 'new-build'
        result = subprocess.run([*PYTHON, str(ROOT / 'tooling/build-candidate.py'), '--source', str(source),
                                 '--output', str(build)], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        published = route('publish', '--package', str(build / 'agent-workflow-v1-1'),
                          '--receipt', str(build / 'build-receipt.json'))
        new = for_run('resolve', 'new-release')
        self.assertEqual(new['manifest_sha256'], published['manifest_sha256'])
        self.assertNotEqual(new['manifest_sha256'], old['manifest_sha256'])
        self.assertEqual(new['selection'], 'current')
        self.assertEqual(for_run('run', 'new-release', 'workflow', 'validate')['manifest_sha256'], new['manifest_sha256'])
        self.assertEqual(for_run('resolve', 'new-release')['selection'], 'bound')
        still_old = for_run('run', 'old-release', 'watcher', 'status')
        self.assertEqual(still_old['health']['pid'], watcher['health']['pid'])
        self.assertTrue(still_old['health']['healthy'])
        saved = self.cli('workflow', 'snapshot', run='old-release', payload=dict(
            files=[], writers_quiescent=True, next_action='old checkpoint')).stdout
        self.assertEqual(for_run('run', 'old-release', 'workflow', 'status')['checkpoint'], json.loads(saved)['checkpoint'])
        self.assertEqual(binding_path.read_bytes(), binding)

        old_record = store / 'approved' / (old['release_id'] + '.json')
        record = old_record.read_bytes()
        old_record.unlink()
        try:
            refusal = route('resolve', '--project', str(self.project), '--run-id', 'old-release', good=False)
            self.assertIn('run package is not registered', refusal)
            self.assertEqual(binding_path.read_bytes(), binding)
        finally:
            old_record.write_bytes(record)

    def test_packaged_read_only_tools_use_only_installed_dependencies(self):
        files = json.loads(self.manifest.read_text(encoding='utf-8'))['files']
        for name in ('render-active-run.py', 'extract-usage.py', 'telemetry.schema.json'):
            self.assertIn('tools/' + name, files)
        renderer = load('packaged_renderer', self.package / 'tools/render-active-run.py')
        self.assertEqual(renderer.SOURCE, self.package / 'scripts/workflow.py')
        extractor = load('packaged_extractor', self.package / 'tools/extract-usage.py')
        with self.assertRaises(extractor.Invalid) as failure:
            extractor.schema_validate({})
        self.assertEqual(str(failure.exception), 'schema_required')

    def cli(self, *command, entry=None, run='candidate-run', manifest=None, pin=None, version='1.1', payload=None, raw=None, good=True, env_overrides=None):
        env = dict(os.environ, CODEX_HOME=str(self.home), PYTHONDONTWRITEBYTECODE='1')
        env.update(env_overrides or {})
        argv = [*PYTHON, str(entry or self.entry), '--manifest', str(manifest or self.manifest), '--manifest-sha256', pin or self.pin,
                '--version', version, '--project', str(self.project), '--run-id', run, *command]
        result = subprocess.run(argv, input=raw if raw is not None else json.dumps(payload) if payload is not None else '', capture_output=True, text=True, env=env, timeout=15)
        if good:
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assert_preserved()
        return result

    def state(self, run='candidate-run'):
        return self.project / '.agent-workflow-v1-1/runs' / run

    def test_transient_health_read_does_not_block_binding_or_recovery(self):
        candidate = load('candidate_health_race', self.source)
        runtime = object.__new__(candidate.Runtime)
        runtime.base = self.state('health-race')
        runtime.base.mkdir(parents=True)
        runtime.binding = {'run_id': 'health-race'}
        runtime.args = SimpleNamespace(run_id='health-race')
        runtime.verify_files = lambda: None
        (runtime.base / 'run-binding.json').write_bytes(candidate.encoded(runtime.binding))
        watcher = runtime.base / 'watcher'
        watcher.mkdir()
        (watcher / 'health.json').write_text('{}', encoding='utf-8')
        original_read = candidate.read

        def read_with_health_denied(path):
            if path.name == 'health.json':
                raise PermissionError('transient Windows read denial')
            return original_read(path)

        with patch.object(candidate, 'read', side_effect=read_with_health_denied):
            runtime.check_binding()

    def test_halted_status_reports_malformed_watcher_marker_without_mutation(self):
        self.activate()
        self.cli('workflow', 'stop')
        self.cli('workflow', 'snapshot', payload=dict(files=[], writers_quiescent=True, next_action='test status'))
        self.cli('workflow', 'halt', payload=dict(inventory=[], observed_at=time.time(),
                 owned_processes_stopped=True, stop_evidence='fixture watcher stopped'))
        base = self.state()
        marker = base / 'watcher/running.json'
        self.assertFalse(marker.exists())
        self.addCleanup(marker.unlink, missing_ok=True)
        marker.write_text('{invalid', encoding='utf-8')
        before = hashes(base)
        status = json.loads(self.cli('workflow', 'status').stdout)
        self.assertEqual(status['status'], 'halted')
        self.assertEqual(status['stop_report']['reason'], 'worker_exit_unverified')
        self.assertEqual(status['stop_report']['next_check']['kind'], 'verify_worker_exit')
        self.assertNotIn('resource_wait', status)
        self.cli('workflow', 'resume', good=False)
        self.cli('workflow', 'stop', good=False)
        self.cli('workflow', 'status', '--usage-input', str(self.project / 'unused.json'), good=False)
        self.assertEqual(hashes(base), before)

        marker.write_text(json.dumps({'runId': 'different-run'}), encoding='utf-8')
        before = hashes(base)
        refused = self.cli('workflow', 'status', good=False)
        self.assertIn('watcher ownership run mismatch', refused.stderr)
        self.assertEqual(hashes(base), before)

    def test_native_resume_passes_transition_to_private_watcher_without_quote(self):
        candidate = load('candidate_native_bridge', self.source)
        runtime = object()
        payload = {'native_ui_resume': True,
                   'app_goal_observation': {'updated_at': 1234.5, 'source_id': 'native-receipt'}}
        with (patch.object(candidate, 'watcher_command') as watcher,
              patch.object(candidate, 'await_watcher_sample',
                           return_value={'action': 'CONTINUE', 'health': {'healthy': True}}) as sample):
            result = candidate.watcher_ready(runtime, 'resume', payload)
        self.assertTrue(result['health']['healthy'])
        watcher.assert_called_once_with(runtime, 'start', '--new-epoch', '--native-transition-at', '1234.5',
                                        '--native-receipt', 'native-receipt')
        sample.assert_called_once_with(runtime, None, timeout=45)

    def activate(self, run='candidate-run', entry=None):
        # A current model-free fixture sample keeps this test independent of the
        # machine's Codex login while exercising the real pinned worker lifecycle.
        self.cli('workflow','validate',run=run,entry=entry)
        monitor = load('candidate_fixture_monitor',self.package/'private/limit-watcher/scripts/monitor.py')
        workflow = load('candidate_fixture_workflow',self.package/'scripts/workflow.py')
        base = self.state(run)/'watcher'
        base.mkdir(exist_ok=True)
        control = monitor.default_control(run)
        monitor.write(base/'control.json',control)
        windows = {key:dict(windowDurationMins=key,usedPercent=10,resetsAt=9999999999) for key in (300,10080)}
        monitor.publish_usage(base, control, {'source': monitor.USAGE_SOURCE, 'sourceId': 'fixture-native',
            'observedAt': time.time(), 'result': {'rateLimits': {'primary': windows[300], 'secondary': windows[10080]}}})
        monitor.write(base/'latest.json',monitor.sample(control=control,measurer=lambda:windows,
                                                        schedule=workflow.usage_schedule))
        now = time.time()
        event = dict(event_id='initial', exact_quote='Do this isolated test.', kind='explicit_task_authorization', source_kind='user_message', source_id='test-human',
            goal_id='test-goal', thread_id='test-thread', run_id=run, scope=dict(kind='objective', id='test-scope', objective='test'),
            observed_at=now, source_created_at=now, original_turn_id='test-turn', observed_turn_id='test-turn')
        payload = dict(objective='test', authorization=event, interpretation='test fixture authorization', source_message={key:event[key] for key in ('source_kind','source_id','exact_quote','source_created_at','original_turn_id')},
            app_goal_observation=dict(goal_id='test-goal',thread_id='test-thread',status='active',source_kind='get_goal',source_id='test-receipt',observed_at=now),
            models={'gpt-6.2-sol': ['medium', 'xhigh'], 'gpt-6.2-astra': ['medium'],'gpt-6.1-terra':['medium']},slot_limit=4,inventory=[],observed_at=now)
        self.cli('workflow','activate',run=run,entry=entry,payload=payload)
        def cleanup():
            self.cli('watcher','stop',run=run,entry=entry)
            deadline=time.monotonic()+5
            while time.monotonic()<deadline and monitor.marker_state(base)['liveIdentity']:
                time.sleep(.05)
            self.assertFalse(monitor.marker_state(base)['liveIdentity'])
        self.addCleanup(cleanup)
        self.cli('workflow','usage',run=run,entry=entry,payload=dict(observed_at=time.time(),rateLimits=dict(primary=dict(usedPercent=10,windowDurationMins=300),secondary=dict(usedPercent=10,windowDurationMins=10080))))

    def test_source_and_installed_use_separate_full_run_namespaces(self):
        installed = self.base / 'skills/agent-workflow-v1-1'
        self.cli('install','--destination',str(installed),entry=self.source)
        installed_entry = installed / 'scripts/candidate.py'
        installed_manifest = installed / 'manifest.json'
        self.activate('source-run',self.source)
        self.cli('workflow','status',run='installed-run',entry=installed_entry,manifest=installed_manifest)
        self.cli('workflow','snapshot',run='source-run',entry=self.source,payload=dict(files=[],writers_quiescent=True,next_action='inspect'))
        request = self.project / 'batch.json'
        request.write_text(json.dumps(dict(batch_id='status_batch',steps=[dict(key='status',command='status',payload={})])))
        self.cli('coordination','--input',str(request),run='source-run',entry=self.source)
        self.assertTrue((self.state('source-run') / 'checkpoints').is_dir())
        self.assertTrue((self.state('source-run') / 'coordination/status_batch.json').is_file())
        self.assertFalse(self.state('installed-run').exists())
        before = stable_state_hashes(self.state('source-run'))
        self.cli('workflow','status',run='source-run',entry=installed_entry,manifest=installed_manifest,good=False)
        self.assertEqual(stable_state_hashes(self.state('source-run')),before)
        self.assertFalse(list(self.project.rglob('*.tmp-*')))

    def test_fresh_native_usage_renews_live_lease_but_replay_does_not(self):
        self.activate()
        control = self.state() / 'watcher/control.json'
        original = json.loads(control.read_bytes())
        receipt = self.project / 'renewal-usage.json'
        now = time.time()
        receipt.write_text(json.dumps({'source': 'mcp__codex_app__get_usage_limits',
            'sourceId': 'renewal-fixture-native', 'observedAt': now, 'result': {'rateLimits': {
                'primary': {'windowDurationMins': 300, 'usedPercent': 10, 'resetsAt': 9999999999},
                'secondary': {'windowDurationMins': 10080, 'usedPercent': 10, 'resetsAt': 9999999999}}}}),
            encoding='utf-8')
        args = ('workflow', 'usage', '--usage-input', str(receipt))
        renewed = json.loads(self.cli(*args).stdout)['watcher']
        self.assertTrue(renewed['healthy'])
        self.assertEqual(renewed['sample_at'], now)
        self.assertGreater(renewed['lease_expires_at'], original['expiresAt'])
        self.assertEqual(json.loads(control.read_bytes())['epoch'], original['epoch'])
        self.assertLess(renewed['refresh_by'], renewed['lease_expires_at'])
        replay = json.loads(self.cli(*args).stdout)['watcher']
        self.assertEqual(replay['lease_expires_at'], renewed['lease_expires_at'])
        self.assertFalse((self.state('source-run') / 'coordinator.lock').exists())

    def test_activation_starts_worker_and_completion_stops_it(self):
        self.activate()
        monitor=load('candidate_lifecycle_monitor',self.package/'private/limit-watcher/scripts/monitor.py')
        base=self.state()/'watcher'
        started=monitor.status(base)
        self.assertTrue(started['health']['healthy'])
        initial_expiry=monitor.load_control(base)['expiresAt']
        status=json.loads(self.cli('workflow','status').stdout)
        self.assertTrue(status['watcher']['healthy'])
        self.assertEqual(monitor.load_control(base)['expiresAt'],initial_expiry)
        self.cli('workflow','snapshot',payload=dict(files=[],writers_quiescent=True,next_action='complete'))
        self.cli('workflow','complete')
        self.assertEqual(json.loads((self.state()/'state.json').read_bytes())['status'],'complete')
        self.assertFalse(monitor.marker_state(base)['liveIdentity'])
        self.assertEqual(monitor.read_health(base)['exitReason'],'explicit_stop')

    def expire_owned_test_watcher(self, run, entry):
        """Expire a synthetic receipt in a disposable run; let its real worker stop."""
        self.activate(run, entry)
        monitor = load('candidate_expiry_fixture', self.package / 'private/limit-watcher/scripts/monitor.py')
        base = self.state(run) / 'watcher'
        receipt = json.loads((base / 'usage-source.json').read_bytes())
        receipt['observedAt'] = time.time() - 301
        monitor.write(base / 'usage-source.json', receipt)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            status = monitor.status(base)
            if status['action'] == 'SAVE_AND_STOP' and not status['health']['liveIdentity']:
                break
            time.sleep(.05)
        self.assertEqual(status['action'], 'SAVE_AND_STOP')
        self.assertEqual(status['diagnosticCode'], 'usage_receipt_expired')
        self.assertFalse(status['health']['liveIdentity'])
        self.assertEqual(json.loads((self.state(run) / 'state.json').read_bytes())['status'], 'active')
        return monitor, base

    def check_expired_usage_recovery(self, batched):
        for entry, mapping in ((self.source, 'source'), (self.entry, 'staged')):
            run = mapping + ('-batch-expiry' if batched else '-direct-expiry')
            with self.subTest(mapping=mapping, batched=batched):
                monitor, base = self.expire_owned_test_watcher(run, entry)
                binding = (self.state(run) / 'run-binding.json').read_bytes()
                latch = (base / 'save-latch.json').read_bytes()
                control = (base / 'control.json').read_bytes()
                before = stable_state_hashes(self.state(run))
                task = dict(id='forbidden_work', role='implementer', objective='must not start', criteria=['blocked'])
                denied = self.cli('workflow', 'task', run=run, entry=entry, payload=task, good=False)
                self.assertEqual(json.loads(denied.stderr)['code'], 'SAVE_AND_STOP')
                mixed = self.project / (run + '-mixed.json')
                mixed.write_text(json.dumps(dict(batch_id='mixed', steps=[
                    dict(key='stop', command='stop', payload={}),
                    dict(key='work', command='task', payload=task)])), encoding='utf-8')
                self.cli('coordination', '--input', str(mixed), run=run, entry=entry, good=False)
                self.assertEqual(stable_state_hashes(self.state(run)), before)

                artifact = self.project / (run + '.txt')
                artifact.write_text('recover this exact content', encoding='utf-8')
                snapshot = dict(files=[artifact.name], writers_quiescent=True, next_action='wait for user continuation')
                if batched:
                    request = self.project / (run + '-recovery.json')
                    request.write_text(json.dumps(dict(batch_id='recovery', steps=[
                        dict(key='stop', command='stop', payload={}),
                        dict(key='save', command='snapshot', payload=snapshot)])), encoding='utf-8')
                    recovered = json.loads(self.cli('coordination', '--input', str(request), run=run, entry=entry).stdout)
                    self.assertIsNone(recovered['blocker'])
                else:
                    stopped = json.loads(self.cli('workflow', 'stop', run=run, entry=entry).stdout)
                    self.assertEqual(stopped['action'], 'SAVE_AND_STOP')
                    self.assertEqual(json.loads((self.state(run) / 'state.json').read_bytes())['status'], 'stopping')
                    saved = json.loads(self.cli('workflow', 'snapshot', run=run, entry=entry, payload=snapshot).stdout)
                    self.assertTrue(saved['restore_verified'])

                # Recovery cannot renew the lease, clear SAVE or silently rebind the run.
                self.assertEqual((base / 'control.json').read_bytes(), control)
                self.assertEqual((base / 'save-latch.json').read_bytes(), latch)
                state = json.loads((self.state(run) / 'state.json').read_bytes())
                checkpoint = self.state(run) / 'checkpoints' / state['checkpoint']['id']
                self.assertEqual((checkpoint / 'files' / artifact.name).read_bytes(), artifact.read_bytes())
                halted = json.loads(self.cli('workflow', 'halt', run=run, entry=entry, payload=dict(
                    inventory=[], observed_at=time.time(), owned_processes_stopped=True,
                    stop_evidence='Disposable expired-receipt worker observed exited; no agents dispatched.')).stdout)
                self.assertEqual(halted['status'], 'halted')
                self.assertTrue(halted['recovery_verified'])
                self.assertEqual((self.state(run) / 'run-binding.json').read_bytes(), binding)
                self.assertEqual((base / 'save-latch.json').read_bytes(), latch)
                self.assertFalse(monitor.marker_state(base)['liveIdentity'])
                self.assertFalse(monitor.load_control(base)['active'])
                self.cli('workflow', 'task', run=run, entry=entry, payload=task, good=False)
                self.cli('workflow', 'resume', run=run, entry=entry, payload={}, good=False)
                self.assertEqual(json.loads((self.state(run) / 'state.json').read_bytes())['status'], 'halted')

    def test_expired_usage_allows_direct_stop_snapshot_halt(self):
        self.check_expired_usage_recovery(batched=False)

    def test_expired_usage_allows_batched_stop_snapshot_then_direct_halt(self):
        self.check_expired_usage_recovery(batched=True)

    def test_expired_usage_recovers_same_active_goal_without_another_user_message(self):
        monitor, base = self.expire_owned_test_watcher('recover-expiry', self.entry)
        self.cli('workflow', 'stop', run='recover-expiry')
        self.cli('workflow', 'snapshot', run='recover-expiry', payload=dict(
            files=[], writers_quiescent=True, next_action='continue authorized goal'))
        self.cli('workflow', 'halt', run='recover-expiry', payload=dict(
            inventory=[], observed_at=time.time(), owned_processes_stopped=True,
            stop_evidence='disposable watcher observed stopped'))
        state_path = self.state('recover-expiry') / 'state.json'
        halted = json.loads(state_path.read_bytes())
        self.assertEqual(halted['usage_failure']['diagnostic_code'], 'usage_receipt_expired')
        old_latch = (base / 'save-latch.json').read_bytes()
        old_epoch = monitor.load_control(base)['epoch']
        now = time.time()
        rate = dict(primary=dict(usedPercent=10, windowDurationMins=300, resetsAt=9999999999),
                    secondary=dict(usedPercent=10, windowDurationMins=10080, resetsAt=9999999999))
        self.cli('workflow', 'usage', run='recover-expiry', payload=dict(observed_at=now, rateLimits=rate))
        self.cli('workflow', 'inventory', run='recover-expiry', payload=dict(inventory=[], observed_at=now))
        receipt = self.project / 'recovery-usage.json'
        receipt.write_text(json.dumps(dict(source=monitor.USAGE_SOURCE, sourceId='fresh-real-tool-fixture',
            observedAt=now, result=dict(rateLimits=rate))), encoding='utf-8')
        observation = dict(goal_id='test-goal', thread_id='test-thread', status='active',
                           source_kind='get_goal', source_id='still-active-goal', observed_at=now)
        invalid = self.project / 'invalid-recovery-usage.json'
        invalid.write_text('{invalid', encoding='utf-8')
        old_control = (base / 'control.json').read_bytes()
        self.cli('workflow', 'resume', '--usage-input', str(invalid), run='recover-expiry',
                 payload=dict(usage_recovery=True, app_goal_observation=observation), good=False)
        self.assertEqual((base / 'control.json').read_bytes(), old_control)
        self.assertEqual(json.loads(state_path.read_bytes())['status'], 'halted')
        result = json.loads(self.cli('workflow', 'resume', '--usage-input', str(receipt),
            run='recover-expiry', payload=dict(usage_recovery=True, app_goal_observation=observation)).stdout)
        self.assertEqual(result['basis'], 'usage_recovery')
        self.assertTrue(result['watcher']['healthy'])
        self.assertNotEqual(monitor.load_control(base)['epoch'], old_epoch)
        self.assertEqual((base / 'save-latch.json').read_bytes(), old_latch)
        self.assertEqual(len(json.loads(state_path.read_bytes())['authorization_events']), 1)
        self.cli('workflow', 'task', run='recover-expiry', payload=dict(
            id='continued', role='implementer', objective='authorized work', criteria=['done']))

    def test_expiry_after_stop_cannot_prevent_halt_or_relabel_ordinary_stop(self):
        self.activate()
        self.cli('workflow', 'stop')
        monitor = load('candidate_late_expiry', self.package / 'private/limit-watcher/scripts/monitor.py')
        base = self.state() / 'watcher'
        receipt = json.loads((base / 'usage-source.json').read_bytes())
        receipt['observedAt'] = time.time() - 301
        monitor.write(base / 'usage-source.json', receipt)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            sample = monitor.status(base)
            if sample['action'] == 'SAVE_AND_STOP' and not sample['health']['liveIdentity']:
                break
            time.sleep(.05)
        self.assertEqual(sample['diagnosticCode'], 'usage_receipt_expired')
        self.cli('workflow', 'snapshot', payload=dict(files=[], writers_quiescent=True, next_action='stopped'))
        self.cli('workflow', 'halt', payload=dict(inventory=[], observed_at=time.time(),
            owned_processes_stopped=True, stop_evidence='late-expiry worker exited'))
        state = json.loads((self.state() / 'state.json').read_bytes())
        self.assertEqual(state['status'], 'halted')
        self.assertNotIn('usage_failure', state)

    def test_native_goal_recovers_after_reset_through_pinned_cli(self):
        self.exercise_quota_recovery()

    def test_selected_native_goal_recovers_on_account_change_before_old_reset(self):
        self.exercise_quota_recovery(account_switch=True)

    def test_selected_native_goal_recovers_on_same_account_reset(self):
        self.exercise_quota_recovery(listener_reset=True)

    def test_two_window_quota_wake_waits_for_later_reset_and_dispatches_once(self):
        scripts = self.package / 'scripts'
        sys.path.insert(0, str(scripts))
        try:
            wake = load('candidate_two_window_wake', scripts / 'account_wake.py')
        finally:
            sys.path.remove(str(scripts))
            sys.modules.pop('candidate', None)
        monitor = load('candidate_two_window_monitor', self.package / 'private/limit-watcher/scripts/monitor.py')

        for first, last, pause in ((300, 10080, False), (10080, 300, False), (300, 10080, True)):
            with self.subTest(first=first, pause_during_final_quota_read=pause):
                run = f'two-window-{first}-first' + ('-pause' if pause else '')
                now = time.time()
                resets = {first: int(now) + 300, last: int(now) + 900}
                goal = dict(threadId=f'{run}-thread', objective='Verify both quota windows',
                            createdAt=int(now)-10, updatedAt=int(now), status='active')
                identity = dict(goal_id=f'{run}-goal', thread_id=goal['threadId'],
                                objective=goal['objective'], goal_created_at=goal['createdAt'])
                binding = dict(**identity, binding_id=run, run_id=run, observed_at=now,
                               scope=dict(kind='objective', id=run, objective=goal['objective']))
                account = 'two-window-fixture-account'
                base = self.state(run) / 'watcher'
                receipt = self.project / f'{run}.json'
                windows = {duration: dict(usedPercent=10, windowDurationMins=duration, resetsAt=resets[duration])
                           for duration in (300, 10080)}

                def quota():
                    return dict(rateLimits=dict(primary=windows[300], secondary=windows[10080]),
                                accountId=account, ordinaryUsageAllowed=True)

                def usage(label):
                    receipt.write_text(json.dumps(dict(source=monitor.USAGE_SOURCE, sourceId=f'{run}-{label}',
                        observedAt=time.time(), result=quota())), encoding='utf-8')

                usage('initial')
                self.cli('workflow', 'bind-active-goal', '--usage-input', str(receipt), run=run, payload=dict(
                    objective=goal['objective'], native_binding=binding, interpretation='Two-window fixture',
                    procedural_check='Isolated staged package', models={}, slot_limit=1, inventory=[], observed_at=now,
                    app_goal_observation=dict(**identity, status='active', source_kind='get_goal',
                                              source_id=f'{run}-initial', observed_at=now)))
                pid = monitor.marker_state(base)['marker']['pid']

                def stop_owned_worker(run=run, pid=pid):
                    if monitor.identity(pid)['state'] != 'absent':
                        self.cli('watcher', 'stop', run=run)
                    deadline = time.monotonic() + 6
                    while monitor.identity(pid)['state'] != 'absent' and time.monotonic() < deadline:
                        time.sleep(.05)
                    self.assertEqual(monitor.identity(pid)['state'], 'absent')

                self.addCleanup(stop_owned_worker)
                calls = []
                pause_at_quota_call = None

                def rpc_call(method, _):
                    calls.append(method)
                    if method == 'account/rateLimits/read' and calls.count(method) == pause_at_quota_call:
                        rpc.notifications.append({'method': 'thread/goal/updated', 'params': {
                            'threadId': goal['threadId'], 'goal': {'status': 'paused'}}})
                    return {
                        'thread/goal/get': lambda: {'goal': goal},
                        'thread/read': lambda: {'thread': dict(id=goal['threadId'], status={'type': 'idle'})},
                        'account/read': lambda: {'userId': account, 'account': {'type': 'chatgpt'}},
                        'account/rateLimits/read': quota,
                        'turn/start': lambda: {'turn': {'id': f'{run}-wake'}}
                    }[method]()

                rpc = SimpleNamespace(call=rpc_call, notifications=[])
                runtime = wake.candidate.Runtime(SimpleNamespace(project=str(self.project), run_id=run,
                    mode='workflow', version='1.1', manifest=str(self.manifest), manifest_sha256=self.pin))
                bridge = wake.Recovery(runtime)
                selection = bridge.manage('on', dict(goal=goal, observed_at=time.time()))
                self.assertTrue(selection['enabled'])
                self.assertEqual(bridge.evaluate(rpc, []), 'account_bound')
                for window in windows.values():
                    window['usedPercent'] = 85
                usage('both-blocked')
                self.cli('watcher', 'ingest', '--usage-input', str(receipt), run=run)
                deadline = time.monotonic() + 6
                while monitor.identity(pid)['state'] != 'absent' and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertEqual(monitor.identity(pid)['state'], 'absent')
                self.cli('workflow', 'stop', run=run)
                checkpoint = self.project / f'{run}-A.txt'
                checkpoint.write_bytes(b'Checkpoint before both quotas renew\n')
                self.cli('workflow', 'snapshot', run=run, payload=dict(files=[checkpoint.name],
                         writers_quiescent=True, next_action='Recover after both windows reset'))
                halted = json.loads(self.cli('workflow', 'halt', run=run, payload=dict(inventory=[],
                    observed_at=time.time(), owned_processes_stopped=True, stop_evidence='fixture watcher exited')).stdout)
                self.assertEqual(halted['resource_wait']['blocking_windows'], {str(k): v for k, v in resets.items()})
                self.assertEqual(halted['stop_report']['next_check']['not_before'], resets[last])
                self.assertEqual(bridge.evaluate(rpc, []), 'armed')
                hold = bridge.read('hold')
                latch = (base / 'save-latch.json').read_bytes()
                before_checkpoint = checkpoint.read_bytes()
                windows[first].update(usedPercent=10, resetsAt=resets[first]+first*60)
                calls.clear()
                with patch.object(wake, 'time', SimpleNamespace(time=lambda: resets[first]+1)):
                    for _ in range(3):
                        self.assertEqual(bridge.evaluate(rpc, []), 'same_account')
                self.assertNotIn('account/rateLimits/read', calls)
                self.assertNotIn('turn/start', calls)
                self.assertEqual(bridge.read('hold'), hold)
                with patch.object(wake, 'time', SimpleNamespace(time=lambda: resets[last]+1)):
                    self.assertEqual(bridge.evaluate(rpc, []), 'same_account_reset_unverified')
                    windows[last]['resetsAt'] += last*60
                    self.assertEqual(bridge.evaluate(rpc, []), 'quota_still_blocks')
                    self.assertNotIn('turn/start', calls)
                    windows[last]['usedPercent'] = 10
                    if pause:
                        pause_at_quota_call = calls.count('account/rateLimits/read') + 2
                        self.assertEqual(bridge.evaluate(rpc, []), 'goal_authority_changed')
                        self.assertNotIn('turn/start', calls)
                        self.assertTrue(bridge.read('hold')['revoked'])
                        self.assertNotIn('dispatch', bridge.read('hold'))
                        rpc.notifications.clear()
                    else:
                        self.assertEqual(bridge.evaluate(rpc, []), 'wake_turn_dispatched')
                    for _ in range(3):
                        expected = 'goal_authority_changed' if pause else 'held_or_already_dispatched'
                        self.assertEqual(bridge.evaluate(rpc, []), expected)
                self.assertEqual(calls.count('turn/start'), 0 if pause else 1)
                if not pause:
                    self.assertEqual(bridge.read('hold')['dispatch']['turn_id'], f'{run}-wake')
                self.assertEqual((base / 'save-latch.json').read_bytes(), latch)
                self.assertEqual(checkpoint.read_bytes(), before_checkpoint)

    def exercise_quota_recovery(self, account_switch=False, listener_reset=False):
        event_driven = account_switch or listener_reset
        run = 'recover-quota'
        start = time.time()
        monitor = load('candidate_quota_monitor', self.package / 'private/limit-watcher/scripts/monitor.py')
        base = self.state(run) / 'watcher'
        goal = dict(goal_id='quota-goal', thread_id='quota-thread', objective='finish authorized work',
                    goal_created_at=int(start)-10)
        reset = int(start) + (18000 if account_switch else 40 if listener_reset else 9)
        weekly = int(start) + 604800

        def usage(name, used, five_hour_reset, *, account='fixture-workspace-original'):
            now = time.time()
            rate = dict(primary=dict(usedPercent=used, windowDurationMins=300, resetsAt=five_hour_reset),
                        secondary=dict(usedPercent=10, windowDurationMins=10080, resetsAt=weekly))
            path = self.project / (name + '.json')
            path.write_text(json.dumps(dict(source=monitor.USAGE_SOURCE, sourceId=name, observedAt=now,
                                           result=dict(rateLimits=rate, accountId=account,
                                                       ordinaryUsageAllowed=True))), encoding='utf-8')
            return path, now, rate

        receipt, now, _ = usage('initial', 10, reset)
        binding = dict(**goal, binding_id='quota-binding', run_id=run, observed_at=now,
                       scope=dict(kind='objective', id='quota-scope', objective=goal['objective']))
        self.cli('workflow', 'bind-active-goal', '--usage-input', str(receipt), run=run, payload=dict(
            objective=goal['objective'], native_binding=binding, interpretation='test goal', procedural_check='isolated',
            app_goal_observation=dict(**goal, status='active', source_kind='get_goal',
                                      source_id='initial-goal', observed_at=now),
            models={}, slot_limit=1, inventory=[], observed_at=now))

        def stop_worker():
            health = monitor.read_health(base)
            self.cli('watcher', 'stop', run=run)
            deadline = time.monotonic() + 6
            worker = monitor.identity(health['pid'])
            while worker['state'] != 'absent' and time.monotonic() < deadline:
                time.sleep(.05)
                worker = monitor.identity(health['pid'])
            self.assertEqual(worker['state'], 'absent')

        self.addCleanup(stop_worker)
        if event_driven:
            router = ROOT / 'skills/agent-workflow-current/scripts/route.py'
            store = self.base / 'control-store'
            router_cmd = [*PYTHON, str(router), '--store', str(store)]
            registered = subprocess.run([*router_cmd, 'register-existing', '--package', str(self.package),
                '--receipt', str(self.package.parent / 'build-receipt.json')], capture_output=True,
                text=True, encoding='utf-8', timeout=20)
            self.assertEqual(registered.returncode, 0, registered.stderr)

            def setting(action, *, thread=goal['thread_id'], created=goal['goal_created_at'],
                        status='active', good=True, extra=()):
                observed = time.time()
                native = dict(threadId=thread, createdAt=created, updatedAt=int(observed),
                              status=status, objective=goal['objective'])
                response = subprocess.run([*router_cmd, 'auto-resume', action, '--project',
                    str(self.project), '--run-id', run, *extra], input=json.dumps(dict(goal=native, observed_at=observed)),
                    cwd=self.project, capture_output=True, text=True, encoding='utf-8', timeout=20)
                self.assertEqual(response.returncode, 0 if good else 2, response.stderr)
                return json.loads(response.stdout if good else response.stderr)

            def discovered():
                response = subprocess.run([*router_cmd, 'auto-resume-candidates'], capture_output=True,
                                          text=True, encoding='utf-8', timeout=20)
                self.assertEqual(response.returncode, 0, response.stderr)
                return json.loads(response.stdout)

            def observe_sources(action='auto-resume-observe-all', event=None):
                response = subprocess.run([*router_cmd, action, '--codex', sys.executable],
                                          input=None if event is None else json.dumps(event), capture_output=True,
                                          cwd=self.project, text=True, encoding='utf-8', timeout=30)
                self.assertEqual(response.returncode, 0, response.stderr)
                return response.stdout

            self.assertFalse(setting('status')['enabled'])
            self.assertEqual(discovered(), {'selected': [], 'rejected': []})
            self.assertEqual(json.loads(observe_sources()), {'observations': [], 'rejected': []})
            self.assertIn('current chat', setting('on', thread='other-thread', good=False)['error'])
            self.assertIn('explicit stop', setting('on', status='paused', good=False)['error'])
            self.assertEqual(discovered(), {'selected': [], 'rejected': []})
            offline = setting('on')
            self.assertTrue(offline['enabled'])
            self.assertFalse(offline['account_verified'])
            self.assertEqual(offline['listener'], 'not_running')
            catalog = discovered()
            self.assertEqual(catalog['rejected'], [])
            self.assertEqual(len(catalog['selected']), 1)
            found = catalog['selected'][0]
            self.assertEqual((found['thread_id'], found['goal_id'], found['manifest_sha256']),
                             (goal['thread_id'], goal['goal_id'], self.pin))
            self.assertFalse(found['account_verified'])
            broken_hint = store / 'automatic-resume-selections' / 'invalid.json'
            broken_hint.write_text('{"project":"malformed"}', encoding='utf-8')
            catalog = discovered()
            self.assertEqual(catalog['selected'], [found])
            self.assertEqual(catalog['rejected'][0]['record'], broken_hint.name)
            broken_hint.unlink()
            self.assertEqual(setting('status', created=goal['goal_created_at']+1)['reason'], 'different_goal')
            scripts = str(self.package / 'scripts')
            sys.path.insert(0, scripts)
            try:
                wake = load('candidate_account_wake_test', Path(scripts) / 'account_wake.py')
            finally:
                sys.path.remove(scripts)
                sys.modules.pop('candidate', None)
            runtime = wake.candidate.Runtime(SimpleNamespace(project=str(self.project), run_id=run,
                mode='workflow', version='1.1', manifest=str(self.manifest), manifest_sha256=self.pin))
            bridge = wake.Recovery(runtime)
            selected = bridge.read('selection')
            owner = monitor.identity(os.getpid())
            bridge.write(bridge.listener_key(selected), dict(
                owner=dict(pid=os.getpid(), startIdentity=owner['startIdentity']),
                checked_at=time.time(), state='connected'))
            self.assertEqual(setting('status')['listener'], 'connected')
            bridge.write(bridge.listener_key(selected), dict(
                owner=dict(pid=os.getpid(), startIdentity='stale-process-identity'),
                checked_at=time.time(), state='connected'))
            self.assertEqual(setting('status')['listener'], 'not_running')

            class NativeFixture:
                user = 'original-account'
                workspace = 'fixture-workspace-original'
                stage = 'active'
                thread_status = 'idle'
                turn_count = 0
                tokens_used = 80
                time_used = 5
                windows = None
                updated = int(start)
                paginated_turns = True
                reject_activation = False
                reject_subscription = False
                pause_before_activation = False
                pause_during_activation = False
                turn_reads_before_pause = None
                refuse_goal_access = False
                ordinary_usage_allowed = True
                ordinary_usage_sequence = None
                native_attempts = 0
                instructions = []
                notifications = []

                def call(self, method, params):
                    if method == 'account/read':
                        return {'userId': self.user, 'account': {'type': 'chatgpt'}}
                    if method == 'account/rateLimits/read':
                        allowed = (self.ordinary_usage_sequence.pop(0) if self.ordinary_usage_sequence
                                   else self.ordinary_usage_allowed)
                        return {'rateLimits': self.windows, 'accountId': self.workspace,
                                'ordinaryUsageAllowed': allowed}
                    if method == 'thread/goal/get':
                        if self.refuse_goal_access:
                            raise wake.RpcRefused(method, -32600, 'unavailable fixture thread')
                        if self.stage is None:
                            return {'goal': None}
                        return {'goal': dict(status=self.stage, createdAt=goal['goal_created_at'],
                            objective=goal['objective'], threadId=goal['thread_id'], updatedAt=self.updated,
                            tokensUsed=self.tokens_used, timeUsedSeconds=self.time_used)}
                    if method in {'thread/read', 'thread/resume'}:
                        if method == 'thread/resume' and (params['threadId'] != goal['thread_id'] or self.stage != 'usageLimited'):
                            raise AssertionError('subscribe only to the matching quota-limited fixture')
                        if method == 'thread/resume' and self.reject_subscription:
                            raise wake.RpcRefused(method, -32600, f'thread {goal["thread_id"]} already has an active writer')
                        if method == 'thread/resume' and self.thread_status == 'notLoaded':
                            self.thread_status = 'idle'
                        return {'thread': dict(status={'type': self.thread_status}, id=goal['thread_id'])}
                    if method == 'thread/turns/list':
                        if not self.paginated_turns:
                            raise wake.RpcRefused(method, -32601)
                        if self.turn_reads_before_pause is not None:
                            self.turn_reads_before_pause -= 1
                        if self.pause_before_activation or self.turn_reads_before_pause == 0:
                            self.notifications.append({'method': 'thread/goal/updated', 'params': {
                                'threadId': goal['thread_id'], 'goal': {'status': 'paused'}}})
                        return {'data': [{'id': 'native-wake-turn', 'status': 'inProgress'}] if self.turn_count else []}
                    if method == 'thread/inject_items':
                        if params['threadId'] != goal['thread_id'] or self.stage != 'usageLimited':
                            raise AssertionError('inject only in the matching quota-limited fixture')
                        item = params['items'][0]
                        if item['role'] != 'developer' or len(params['items']) != 1:
                            raise AssertionError('native quota context must not impersonate the user')
                        self.instructions.append(item['content'][0]['text'])
                        return {}
                    if method == 'thread/goal/set':
                        if params != {'threadId': goal['thread_id'], 'status': 'active', 'origin': 'automatic'}:
                            raise AssertionError('change only the existing native Goal status')
                        self.native_attempts += 1
                        if self.reject_activation:
                            raise wake.RpcRefused(method, -32600)
                        self.stage = 'active'
                        self.updated += 1
                        self.turn_count += 1
                        self.notifications.append({'method': 'turn/started', 'params': {
                            'threadId': goal['thread_id'], 'turn': {'id': 'native-wake-turn'}}})
                        if self.pause_during_activation:
                            self.notifications.append({'method': 'thread/goal/updated', 'params': {
                                'threadId': goal['thread_id'], 'goal': {'status': 'paused'}}})
                        return self.call('thread/goal/get', {})
                    if method == 'turn/start':
                        if params['threadId'] != goal['thread_id'] or params['input'] != []:
                            raise AssertionError('synthetic user message or other thread')
                        if params['toolOutput']['name'] != 'agwf_account_quota_recovery':
                            raise AssertionError('wake must be identifiable as tool output')
                        if type(params['toolOutput']['output']) is not str:
                            raise AssertionError('wake output must use the verified native string variant')
                        self.turn_count += 1
                        return {'turn': {'id': 'native-wake-turn'}}
                    raise AssertionError(method)
            rpc = NativeFixture()
            with self.assertRaisesRegex(ValueError, 'exact thread'):
                bridge.select(rpc, 'other-thread')
            self.assertEqual(bridge.observe(rpc), 'desktop_account_receipt_required')
            rpc.workspace = 'fixture-workspace-unrelated'
            self.assertEqual(bridge.observe(rpc, receipt), 'desktop_account_unverified')
            self.assertFalse(setting('status')['account_verified'])
            rpc.workspace = 'fixture-workspace-original'
            fixture_replies = {
                method: rpc.call(method, {}) for method in ('thread/goal/get', 'account/read', 'account/rateLimits/read')
            }
            fixture_replies['initialize'] = {}
            (self.project / 'app-server').write_text(
                'import json, sys\n'
                f'replies = json.loads({json.dumps(fixture_replies)!r})\n'
                'for line in sys.stdin:\n'
                '    request = json.loads(line)\n'
                '    if "id" in request:\n'
                '        result = replies[request["method"]]\n'
                '        print(json.dumps({"id": request["id"], "result": result}), flush=True)\n',
                encoding='utf-8')
            opt_in = setting('on', extra=('--codex', sys.executable, '--usage-input', str(receipt)))
            self.assertEqual(opt_in['observation'], 'account_bound')
            self.assertTrue(opt_in['account_verified'])
            self.assertTrue(setting('status')['account_verified'])
            prior_selection = bridge.read('selection')
            if account_switch:
                unrelated_clear = {'method': 'thread/goal/cleared', 'params': {'threadId': 'other-thread'}}
                self.assertEqual(bridge.evaluate(rpc, [unrelated_clear]), 'no_selected_quota_wait')
                self.assertEqual(bridge.read('selection'), prior_selection)
                clear = {'method': 'thread/goal/cleared', 'params': {'threadId': goal['thread_id']}}
                rpc.notifications.append(clear)
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_authority_changed')
                self.assertIsNone(bridge.read('selection'))
                self.assertFalse(setting('status')['enabled'])
                self.assertEqual(discovered(), {'selected': [], 'rejected': []})
                self.assertEqual(rpc.turn_count, 0)
                rpc.notifications.clear()
                bridge.write('selection', prior_selection)
            startup_args = SimpleNamespace(server_url='ws://127.0.0.1:5480', server_token_env='AGWF_FIXTURE',
                                           codex=None, socket=None, expected_selection='a'*32)
            with patch.object(wake, 'start_selected_listener', return_value={'listener': 'connected'}) as start_listener:
                self.assertEqual(wake.ensure_selected_listener(startup_args, bridge)['listener'], 'selection_unavailable')
                start_listener.assert_not_called()
                startup_args.expected_selection = bridge.read('selection')['selection_id']
                with patch.object(bridge.core, 'user_stop_pending', return_value=True):
                    self.assertEqual(wake.ensure_selected_listener(startup_args, bridge)['listener'], 'selection_unavailable')
                    start_listener.assert_not_called()
                self.assertEqual(wake.ensure_selected_listener(startup_args, bridge)['listener'], 'connected')
                start_listener.assert_called_once()
            expected = {'observations': [dict(thread_id=goal['thread_id'], run_id=run,
                                               observation='no_selected_quota_wait')], 'rejected': []}
            self.assertEqual(json.loads(observe_sources()), expected)
            last_observation = store / 'automatic-resume-last-observation.json'
            hook_event = {'hook_event_name': 'SessionStart', 'source': 'compact'}
            self.assertEqual(observe_sources('auto-resume-observe-hook', hook_event), '')
            self.assertFalse(last_observation.exists())
            self.assertEqual(observe_sources('auto-resume-observe-hook', dict(hook_event, source='startup')), '')
            saved_observation = json.loads(last_observation.read_text(encoding='utf-8'))
            self.assertEqual(saved_observation['source'], 'startup')
            self.assertEqual(saved_observation['observations'], expected['observations'])
        receipt, _, old_rate = usage('limited', 80, reset)
        self.cli('watcher', 'ingest', '--usage-input', str(receipt), run=run)
        deadline = time.monotonic() + 6
        while monitor.marker_state(base)['liveIdentity'] and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertFalse(monitor.marker_state(base)['liveIdentity'])
        self.cli('workflow', 'stop', run=run)
        self.cli('workflow', 'snapshot', run=run, payload=dict(files=[], writers_quiescent=True, next_action='continue'))
        halted = json.loads(self.cli('workflow', 'halt', run=run, payload=dict(inventory=[], observed_at=time.time(),
            owned_processes_stopped=True, stop_evidence='disposable worker exited')).stdout)
        self.assertEqual(halted['resource_wait']['check_after'], reset)
        self.assertEqual(halted['resource_wait']['failure']['exit_reason'], 'usage_threshold')
        self.assertEqual(halted['stop_report']['reason'], 'quota_wait')
        self.assertEqual(halted['stop_report']['checkpoint']['next_action'], 'continue')
        self.assertEqual(halted['stop_report']['checkpoint']['status'], 'verified')
        self.assertEqual(halted['stop_report']['next_check'], dict(kind='refresh_usage_after_reset', not_before=reset))
        save = (base / 'save-latch.json').read_bytes()
        old_epoch = monitor.load_control(base)['epoch']
        if event_driven:
            rpc.windows = old_rate
            rpc.ordinary_usage_allowed = False
            bridge.hook({'hook_event_name': 'Stop', 'session_id': 'other-thread'})
            self.assertIsNone(bridge.read('hook'))
            bridge.hook({'hook_event_name': 'Stop', 'session_id': goal['thread_id']})
            self.assertIsNotNone(bridge.read('hook'))
            rpc.user = 'unverified-original-account'
            self.assertEqual(bridge.evaluate(rpc, []), 'original_blocking_account_unverified')
            rpc.user = 'original-account'
            self.assertEqual(bridge.evaluate(rpc, [], observe_only=True), 'armed')
            self.assertEqual(bridge.evaluate(rpc, []), 'same_account')
            rpc.ordinary_usage_allowed = True
            if account_switch:
                rpc.user = 'switched-account'
                rpc.workspace = 'fixture-workspace-switched'
                self.assertEqual(bridge.evaluate(rpc, []), 'new_account_quota_still_blocks')
                receipt, now, rate = usage('switched', 10, reset-30, account=rpc.workspace)
            else:
                self.assertFalse(setting('off')['enabled'])
                self.assertEqual(bridge.evaluate(rpc, []), 'no_selected_quota_wait')
                self.assertTrue(setting('on')['enabled'])
                bridge.select(rpc, goal['thread_id'])
                self.assertEqual(bridge.evaluate(rpc, []), 'armed')
                time.sleep(max(0, reset-time.time()) + .01)
                self.assertEqual(bridge.evaluate(rpc, []), 'same_account_reset_unverified')
                receipt, now, rate = usage('renewed', 10, reset+18000)
            rpc.windows = rate
            previous_hold = bridge.read('hold')
            if account_switch:
                real_call = rpc.call
                readings = iter([rate, dict(rate, primary=None)])

                def quota_incomplete_at_dispatch(method, params):
                    reply = real_call(method, params)
                    if method == 'account/rateLimits/read':
                        reply['rateLimits'] = next(readings)
                    return reply

                def quota_read_refused(method, params):
                    if method == 'account/rateLimits/read':
                        raise wake.RpcRefused(method, -32603, 'controlled temporary refusal')
                    return real_call(method, params)

                with patch.object(rpc, 'call', side_effect=quota_incomplete_at_dispatch):
                    with self.assertRaisesRegex(wake.QuotaSnapshotUnavailable, 'quota windows missing'):
                        bridge.evaluate(rpc, [])
                with patch.object(rpc, 'call', side_effect=quota_read_refused):
                    with self.assertRaisesRegex(wake.QuotaSnapshotUnavailable, 'rateLimits/read refused'):
                        bridge.evaluate(rpc, [])
                self.assertEqual(bridge.read('hold'), previous_hold)
                self.assertEqual(monitor.load_control(base)['epoch'], old_epoch)
                self.assertEqual((base / 'save-latch.json').read_bytes(), save)
                self.assertEqual(rpc.turn_count, 0)
                self.assertEqual(rpc.native_attempts, 0)
                held_state = (self.state(run) / 'state.json').read_bytes()
                held_receipt = bridge.path('hold').read_bytes()
                rpc.stage = None
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_unavailable_after_account_change')
                self.assertEqual(bridge.evaluate(rpc, [], observe_only=True), 'goal_unavailable_after_account_change')
                limited_update = {'method': 'thread/goal/updated', 'params': {
                    'threadId': goal['thread_id'], 'goal': {'status': 'usageLimited'}}}
                self.assertEqual(bridge.evaluate(rpc, [limited_update]), 'goal_unavailable_after_account_change')
                rpc.refuse_goal_access = True
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_unavailable_after_account_change')
                rpc.refuse_goal_access = False
                rpc.user = None
                self.assertEqual(bridge.evaluate(rpc, []), 'account_identity_unavailable')
                rpc.user = 'original-account'
                rpc.thread_status = 'notLoaded'
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_access_unverified')
                rpc.thread_status = 'idle'
                rpc.user = 'switched-account'
                self.assertEqual(bridge.path('hold').read_bytes(), held_receipt)
                self.assertEqual((self.state(run) / 'state.json').read_bytes(), held_state)
                self.assertEqual(rpc.native_attempts, 0)
                self.assertEqual(rpc.turn_count, 0)
                clear = {'method': 'thread/goal/cleared', 'params': {'threadId': goal['thread_id']}}
                self.assertEqual(bridge.evaluate(rpc, [clear]), 'goal_authority_changed')
                self.assertTrue(bridge.read('hold')['revoked'])
                self.assertIsNone(bridge.read('selection'))
                self.assertEqual(rpc.native_attempts, 0)
                bridge.write('selection', prior_selection)
                bridge.write('hold', previous_hold)
            rpc.stage = 'paused'
            self.assertEqual(bridge.evaluate(rpc, [], observe_only=True), 'native_goal_not_active')
            rpc.stage = 'active'
            self.assertEqual(bridge.evaluate(rpc, [], observe_only=True), 'quota_allows_recovery')
            self.assertEqual(bridge.read('hold'), previous_hold)
            self.assertNotIn('dispatch', previous_hold)
            self.assertEqual(rpc.turn_count, 0)
            for permission, blocker in ((False, 'ordinary_usage_not_allowed'),
                                        (None, 'ordinary_usage_permission_unverified')):
                rpc.ordinary_usage_allowed = permission
                self.assertEqual(bridge.evaluate(rpc, []), blocker)
                self.assertEqual(bridge.read('hold'), previous_hold)
                self.assertEqual(rpc.turn_count, 0)
            rpc.ordinary_usage_allowed = True
            rpc.ordinary_usage_sequence = [True, False]
            self.assertEqual(bridge.evaluate(rpc, []), 'ordinary_usage_not_allowed')
            self.assertEqual(bridge.read('hold'), previous_hold)
            self.assertEqual(rpc.turn_count, 0)
            if account_switch:
                self.assertEqual(previous_hold['goal_usage'], {'tokensUsed': 80, 'timeUsedSeconds': 5})
                rpc.tokens_used, rpc.time_used = 0, 0
                self.assertEqual(bridge.evaluate(rpc, [], observe_only=True), 'goal_authority_changed')
                self.assertTrue(bridge.read('hold')['revoked'])
                self.assertEqual(rpc.native_attempts, 0)
                rpc.tokens_used, rpc.time_used = 81, 6
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_authority_changed')
                bridge.write('hold', previous_hold)
                self.assertEqual(bridge.evaluate(rpc, [], observe_only=True), 'quota_allows_recovery')
            if account_switch:
                rpc.stage = 'usageLimited'
                self.assertEqual(bridge.evaluate(rpc, [], observe_only=True), 'quota_allows_recovery')
                previous_hold = bridge.read('hold')
                self.assertTrue(previous_hold['native_usage_wait_observed'])
                # A different actor can activate the same Goal within the same timestamp second.
                rpc.stage = 'active'
                self.assertEqual(rpc.updated, previous_hold['goal_updated_at'])
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_authority_changed')
                self.assertTrue(bridge.read('hold')['revoked'])
                self.assertEqual(rpc.native_attempts, 0)
                self.assertEqual(rpc.turn_count, 0)
                bridge.write('hold', previous_hold)
                rpc.stage = 'usageLimited'
            for thread_status in ('active', 'notLoaded'):
                rpc.thread_status = thread_status
                self.assertEqual(bridge.evaluate(rpc, []), 'thread_not_idle')
                self.assertEqual(rpc.turn_count, 0)
            rpc.thread_status = 'idle'
            if account_switch:
                runtime.args.server_url = startup_args.server_url
                runtime.args.server_token_env = startup_args.server_token_env
                rpc.thread_status = 'notLoaded'
                rpc.reject_subscription = True
                self.assertEqual(bridge.evaluate(rpc, []), 'thread_writer_busy')
                self.assertEqual(bridge.read('hold'), previous_hold)
                self.assertEqual(rpc.native_attempts, 0)
                rpc.reject_subscription = False
                rpc.reject_activation = True
                with self.assertRaises(wake.RpcRefused):
                    bridge.evaluate(rpc, [])
                self.assertEqual(bridge.evaluate(rpc, []), 'wake_goal_still_usage_limited')
                self.assertEqual(rpc.native_attempts, 1)
                self.assertNotIn('turn_id', bridge.read('hold')['dispatch'])
                self.assertEqual(rpc.turn_count, 0)

                # These branches reuse only the controlled fixture, never a production hold.
                bridge.write('hold', previous_hold)
                rpc.reject_activation = False
                rpc.pause_before_activation = True
                rpc.thread_status = 'notLoaded'
                prior_injection = len(rpc.instructions)
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_authority_changed')
                self.assertTrue(bridge.read('hold')['revoked'])
                self.assertEqual(len(rpc.instructions), prior_injection)
                self.assertEqual(rpc.native_attempts, 1)

                bridge.write('hold', previous_hold)
                rpc.notifications.clear()
                rpc.pause_before_activation = False
                rpc.pause_during_activation = True
                rpc.thread_status = 'notLoaded'
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_authority_changed')
                revoked = bridge.read('hold')
                self.assertTrue(revoked['revoked'])
                self.assertNotIn('turn_id', revoked['dispatch'])
                self.assertEqual(rpc.native_attempts, 2)
                rpc.notifications.clear()
                self.assertEqual(bridge.evaluate(rpc, []), 'goal_authority_changed')
                with self.assertRaisesRegex(ValueError, 'fresh account wake turn claim'):
                    bridge.recover(rpc, revoked['dispatch']['claim'], str(receipt))
                self.assertEqual(monitor.load_control(base)['epoch'], old_epoch)
                self.assertEqual(rpc.native_attempts, 2)

                bridge.write('hold', previous_hold)
                rpc.pause_during_activation = False
                rpc.stage = 'usageLimited'
                rpc.turn_count = 0
                rpc.thread_status = 'notLoaded'
                self.assertEqual(bridge.evaluate(rpc, []), 'native_goal_activated')
                self.assertEqual(rpc.native_attempts, 3)
                self.assertIn('activation_updated_at', bridge.read('hold')['dispatch'])
                self.assertIn('Claim:', rpc.instructions[-1])
                self.assertIn('--server-token-env AGWF_FIXTURE', rpc.instructions[-1])
            else:
                self.assertEqual(bridge.evaluate(rpc, []), 'wake_turn_dispatched')
            self.assertEqual(bridge.evaluate(rpc, []), 'held_or_already_dispatched')
            self.assertEqual(rpc.turn_count, 1)
            self.cli('workflow', 'usage', run=run, payload=dict(observed_at=now, rateLimits=rate))
            self.cli('workflow', 'inventory', run=run, payload=dict(observed_at=now, inventory=[]))
            live_hold = bridge.read('hold')
            claim = live_hold['dispatch']['claim']
            rpc.stage = 'paused'
            with self.assertRaisesRegex(ValueError, 'no longer the same active goal'):
                bridge.recover(rpc, claim, str(receipt))
            self.assertEqual(monitor.load_control(base)['epoch'], old_epoch)
            rpc.stage = 'active'
            self.assertTrue(bridge.read('hold')['revoked'])
            with self.assertRaisesRegex(ValueError, 'fresh account wake turn claim'):
                bridge.recover(rpc, claim, str(receipt))
            # Continue the positive branch from an independent fixture hold.
            bridge.write('hold', live_hold)
            with self.assertRaisesRegex(ValueError, 'fresh account wake turn claim'):
                bridge.recover(rpc, 'wrong-claim', str(receipt))
            rpc.paginated_turns = False
            rpc.thread_status = 'active'
            with self.assertRaisesRegex(ValueError, 'no longer the current running turn'):
                bridge.recover(rpc, claim, str(receipt))
            hook_event = {'hook_event_name': 'PreToolUse', 'session_id': goal['thread_id'],
                          'tool_input': {'command': f'python account_wake.py recover --claim {claim}'}}
            bridge.hook(dict(hook_event, turn_id='other-turn'))
            self.assertIsNone(bridge.read('turn'))
            bridge.hook(dict(hook_event, turn_id='native-wake-turn'))
            denied_receipt = self.project / 'ordinary-usage-denied.json'
            denied = json.loads(receipt.read_bytes())
            denied['result']['ordinaryUsageAllowed'] = False
            denied_receipt.write_text(json.dumps(denied), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'ordinary included Codex usage is not verified'):
                bridge.recover(rpc, claim, str(denied_receipt))
            self.assertEqual(monitor.load_control(base)['epoch'], old_epoch)
            denied['result'].update(ordinaryUsageAllowed=True, accountId='unrelated-workspace')
            denied_receipt.write_text(json.dumps(denied), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'different or unavailable account'):
                bridge.recover(rpc, claim, str(denied_receipt))
            self.assertEqual(monitor.load_control(base)['epoch'], old_epoch)
            rpc.paginated_turns = True
            rpc.turn_reads_before_pause = 2
            with self.assertRaisesRegex(ValueError, 'native Goal stop observed before committing'):
                bridge.recover(rpc, claim, str(receipt))
            self.assertTrue(bridge.read('hold')['revoked'])
            self.assertEqual(bridge.state()['status'], 'halted')
            self.assertEqual(monitor.load_control(base)['epoch'], old_epoch)
            self.assertFalse(monitor.marker_state(base)['liveIdentity'])
            self.assertEqual((base / 'save-latch.json').read_bytes(), save)
            rpc.notifications.clear()
            with self.assertRaisesRegex(ValueError, 'fresh account wake turn claim'):
                bridge.recover(rpc, claim, str(receipt))
            # Keep the positive control independent of the revoked fixture branch.
            bridge.write('hold', live_hold)
            rpc.turn_reads_before_pause = None
            rpc.paginated_turns = False
            fresh_receipt, _, _ = usage('fresh-positive-control', 10, rate['primary']['resetsAt'],
                                       account=rpc.workspace)
            resumed = bridge.recover(rpc, claim, str(fresh_receipt))
            if account_switch:
                self.assertLess(time.time(), reset)
            else:
                self.assertGreaterEqual(time.time(), reset)
            self.assertFalse(setting('off', status='paused')['enabled'])
            self.assertEqual(wake.ensure_selected_listener(startup_args, bridge)['listener'], 'selection_unavailable')
            self.assertEqual(discovered(), {'selected': [], 'rejected': []})
            self.assertEqual(json.loads(observe_sources()), {'observations': [], 'rejected': []})
            finished_start = subprocess.run([*router_cmd, 'auto-resume-owner-hook', '--server-url', startup_args.server_url,
                '--server-token-env', startup_args.server_token_env], input=json.dumps({'hook_event_name': 'SessionStart',
                'source': 'startup'}), capture_output=True, text=True, encoding='utf-8', timeout=20)
            self.assertEqual(finished_start.returncode, 0, finished_start.stderr)
            self.assertEqual(finished_start.stdout, '')
            last_start = json.loads((store / 'automatic-resume-last-listener-start.json').read_text(encoding='utf-8'))
            self.assertEqual(last_start['listeners'], [])
            self.assertFalse(setting('status')['enabled'])
            self.assertEqual(bridge.evaluate(rpc, []), 'no_selected_quota_wait')
        else:
            time.sleep(max(0, reset-time.time()) + .01)
            later_reset = reset + 18000
            _, unverified_at, unverified_rate = usage('unknown-reset', 85, None)
            self.cli('workflow', 'usage', run=run, payload=dict(observed_at=unverified_at, rateLimits=unverified_rate))
            unverified = json.loads(self.cli('workflow', 'status', run=run).stdout)
            self.assertEqual(unverified['stop_report']['next_check'], halted['stop_report']['next_check'])
            low_receipt, low_at, low_rate = usage('renewed-insufficient', 85, later_reset)
            self.cli('workflow', 'usage', run=run, payload=dict(observed_at=low_at, rateLimits=low_rate))
            status = json.loads(self.cli('workflow', 'status', run=run).stdout)
            self.assertEqual(status['resource_wait'], halted['resource_wait'])
            self.assertEqual(status['stop_report']['next_check'], dict(kind='refresh_usage_after_reset',
                not_before=later_reset, observed_at=low_at, blocking_windows={'300': later_reset}))
            refused = self.cli('workflow', 'resume', '--usage-input', str(low_receipt), run=run, good=False,
                payload=dict(resource_recovery=True, app_goal_observation=dict(**goal, status='active',
                    source_kind='get_goal', source_id='renewed-insufficient-goal', observed_at=low_at)))
            self.assertIn('fresh post-halt usage required', refused.stderr)
            self.assertEqual(monitor.load_control(base)['epoch'], old_epoch)
            self.assertEqual((base / 'save-latch.json').read_bytes(), save)
            for label, reset_at, allowed in (('old-window', reset, False), ('new-window', reset+18000, True)):
                receipt, now, rate = usage(label, 10, reset_at)
                self.cli('workflow', 'usage', run=run, payload=dict(observed_at=now, rateLimits=rate))
                self.cli('workflow', 'inventory', run=run, payload=dict(observed_at=now, inventory=[]))
                outcome = self.cli('workflow', 'resume', '--usage-input', str(receipt), run=run, good=allowed,
                    payload=dict(resource_recovery=True, app_goal_observation=dict(**goal, status='active',
                        source_kind='get_goal', source_id=label+'-goal', observed_at=now)))
                if not allowed:
                    self.assertIn('has not reset', outcome.stderr)
                    self.assertEqual(monitor.load_control(base)['epoch'], old_epoch)
            resumed = json.loads(outcome.stdout)
        self.assertEqual(resumed['basis'], 'resource_recovery')
        self.assertTrue(resumed['watcher']['healthy'])
        self.assertNotEqual(monitor.load_control(base)['epoch'], old_epoch)
        self.assertEqual((base / 'save-latch.json').read_bytes(), save)

    def test_stop_reports_checkpoint_failure_separately_from_explicit_stop(self):
        self.activate()
        artifact = self.project / 'important.txt'
        artifact.write_text('saved content', encoding='utf-8')
        now = time.time()
        stop = dict(event_id='explicit-stop', exact_quote='Stop the current test.', kind='explicit_stop',
                    source_kind='user_message', source_id='stop-human', goal_id='test-goal',
                    thread_id='test-thread', run_id='candidate-run', scope=dict(kind='objective', id='test-scope', objective='test'),
                    source_created_at=now, observed_at=now, original_turn_id='stop-turn', observed_turn_id='stop-turn')
        self.cli('workflow', 'observe-authorization', payload=dict(authorization=stop, interpretation='explicit stop',
            source_message={key: stop[key] for key in ('source_kind','source_id','exact_quote','source_created_at','original_turn_id')}))
        self.cli('workflow', 'snapshot', payload=dict(files=[artifact.name], writers_quiescent=True, next_action='check saved evidence'))
        outcome = json.loads(self.cli('workflow', 'halt', payload=dict(inventory=[], observed_at=time.time(),
            owned_processes_stopped=True, stop_evidence='no owned test agents active')).stdout)
        report = outcome['stop_report']
        self.assertEqual(report['reason'], 'user_stop')
        self.assertIsNone(report['next_check']['not_before'])
        self.assertEqual(report['checkpoint']['status'], 'verified')
        artifact.write_text('external edit', encoding='utf-8')
        status = json.loads(self.cli('workflow', 'status').stdout)
        report = status['stop_report']
        self.assertEqual(report['trigger'], 'user_stop')
        self.assertEqual(report['reason'], 'checkpoint_unverified')
        self.assertIn(artifact.name, report['checkpoint']['error'])
        self.assertEqual(report['next_check']['kind'], 'repair_checkpoint')

    def test_missing_usage_refuses_activation_without_active_state(self):
        run='missing-usage'
        now=time.time()
        event=dict(event_id='initial',exact_quote='Authorize this test.',kind='explicit_task_authorization',
                   source_kind='user_message',source_id='test-human',goal_id='test-goal',thread_id='test-thread',
                   run_id=run,scope=dict(kind='objective',id='test-scope',objective='test'),observed_at=now,
                   source_created_at=now,original_turn_id='test-turn',observed_turn_id='test-turn')
        payload=dict(objective='test',authorization=event,interpretation='test fixture authorization',
                     source_message={key:event[key] for key in ('source_kind','source_id','exact_quote','source_created_at','original_turn_id')},
                     app_goal_observation=dict(goal_id='test-goal',thread_id='test-thread',status='active',
                                               source_kind='get_goal',source_id='test-receipt',observed_at=now),
                     models={'gpt-6.2-sol': ['medium', 'xhigh'], 'gpt-6.2-astra': ['medium']},slot_limit=4,inventory=[],observed_at=now)
        result=self.cli('workflow','activate',run=run,payload=payload,good=False,
                        env_overrides={'PATH':''})
        self.assertIn('watcher',result.stderr)
        state=self.state(run)/'state.json'
        self.assertFalse(state.exists() and json.loads(state.read_bytes())['status']=='active')
        monitor=load('candidate_failure_monitor',self.package/'private/limit-watcher/scripts/monitor.py')
        self.assertFalse(monitor.marker_state(self.state(run)/'watcher')['liveIdentity'])

    def test_coordination_cannot_bypass_watcher_lifecycle(self):
        request=self.project/'batch.json'
        request.write_text(json.dumps(dict(batch_id='illegal',steps=[dict(key='start',command='activate',payload={})])))
        result=self.cli('coordination','--input',str(request),good=False)
        self.assertIn('direct workflow command',result.stderr)
        self.assertFalse((self.state()/'watcher/control.json').exists())

    def test_mismatch_missing_corruption_manifest_and_cli_bypass_fail_before_mutation(self):
        self.cli('workflow','validate')
        self.cli('workflow','status')
        before = hashes(self.project)
        self.cli('workflow','status',version='2.0',good=False)
        self.cli('workflow','status',pin='0'*64,good=False)
        for name in ('scripts/workflow.py','scripts/coordination.py','roles/coordinator.toml',
                     'roles/coordinator/SKILL.md','roles/coordinator/MEMORY.md',
                     'private/limit-watcher/scripts/monitor.py','private/limit-watcher/role.json',
                     'private/limit-watcher/limit_watcher.md','private/limit-watcher/SKILL.md',
                     'private/limit-watcher/MEMORY.md','scripts/candidate.py','candidate-profile.json'):
            path = self.package / name
            content = path.read_bytes()
            for missing in (False,True):
                if missing:
                    path.unlink()
                else:
                    path.write_bytes(content+b'changed')
                self.cli('workflow','status',good=False)
                self.assertEqual(hashes(self.project),before)
                path.write_bytes(content)
        raw = self.manifest.read_bytes()
        manifest = json.loads(raw)
        manifest['version'] = '2.0'
        self.manifest.write_text(json.dumps(manifest))
        self.cli('workflow','status',good=False)
        self.cli('workflow','status',pin=hashlib.sha256(self.manifest.read_bytes()).hexdigest(),good=False)
        self.manifest.write_bytes(raw)
        helper=self.package/'scripts/workflow.py'
        helper_raw=helper.read_bytes()
        helper.write_bytes(helper_raw+b'\n# self-repinned mutation\n')
        manifest=json.loads(raw)
        manifest['files']['scripts/workflow.py']=hashlib.sha256(helper.read_bytes()).hexdigest()
        self.manifest.write_text(json.dumps(manifest))
        self.cli('workflow','status',pin=hashlib.sha256(self.manifest.read_bytes()).hexdigest(),good=False)
        self.assertEqual(hashes(self.project),before)
        helper.write_bytes(helper_raw)
        self.manifest.write_bytes(raw)
        for path in (self.source.parent/'workflow.py',self.source.parent/'coordination.py',self.package/'scripts/workflow.py',self.package/'scripts/coordination.py',self.package/'private/limit-watcher/scripts/monitor.py'):
            result = subprocess.run([*PYTHON,str(path),'status','--project',str(self.project),'--codex-home',str(self.home)],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(hashes(self.project),before)
        self.assert_preserved()

    def test_supported_source_and_staged_strict_inputs_leave_state_unchanged(self):
        cases=[('{"typo":1}','FIELD_UNKNOWN','$.typo'),
               ('{"x":1,"x":2}','JSON_DUPLICATE_KEY','$.x'),
               ('{"x":NaN}','JSON_NONFINITE','$.x'),
               ('{"x":1e999}','JSON_NONFINITE','$.x'),
               ('[]','FIELD_TYPE','$')]
        for entry,run in ((self.source,'source-malformed'),(self.entry,'staged-malformed')):
            self.cli('workflow','status',entry=entry,run=run)
            before=hashes(self.state(run))
            for raw,code,field in cases:
                for source in ('stdin','file'):
                    with self.subTest(entry=entry,raw=raw,source=source):
                        command=['workflow','status']
                        if source=='file':
                            fixture=self.project/'malformed-input.json'
                            fixture.write_text(raw,encoding='utf-8-sig')
                            command+=['--input',str(fixture)]
                        result=self.cli(*command,entry=entry,run=run,raw=raw if source=='stdin' else '',good=False)
                        error=json.loads(result.stderr)
                        self.assertEqual((error['code'],error['field']),(code,field))
                        self.assertEqual(hashes(self.state(run)),before)

    def test_run_authorization_stored_binding_and_file_reservation(self):
        self.activate()
        active=json.loads((self.state()/'state.json').read_bytes())
        event=dict(active['authorization'], run_id='wrong-input-run', kind='policy_change')
        before=stable_state_hashes(self.state())
        self.cli('workflow','observe-authorization',payload=dict(authorization=event,interpretation='mismatch fixture',source_message={key:event[key] for key in ('source_kind','source_id','exact_quote','source_created_at','original_turn_id')}),good=False)
        self.assertEqual(stable_state_hashes(self.state()),before)
        for reserved in ('.agent-workflow/state.json','.agent-workflow-v1-1/runs/foreign/state.json'):
            before = stable_state_hashes(self.state())
            self.cli('workflow','task',payload=dict(id='bad',role='implementer',objective='bad',criteria=['bad'],writes=[reserved]),good=False)
            self.assertEqual(stable_state_hashes(self.state()),before)
        binding = self.state()/'run-binding.json'
        raw = binding.read_bytes()
        data = json.loads(raw); data['run_id']='wrong-run';binding.write_text(json.dumps(data))
        before = stable_state_hashes(self.state())
        self.cli('workflow','status',good=False)
        self.assertEqual(stable_state_hashes(self.state()),before)
        binding.write_bytes(raw)
        state = self.state()/'state.json'
        state_raw = state.read_bytes()
        data = json.loads(state_raw);data['run_id']='wrong-run';state.write_text(json.dumps(data))
        before = stable_state_hashes(self.state())
        self.cli('workflow','status',good=False)
        self.assertEqual(stable_state_hashes(self.state()),before)
        state.write_bytes(state_raw)

    def test_spawned_worker_refuses_changed_helper(self):
        self.corrupt_worker=True
        self.test_worker_pins_and_wrong_run_renew_stop_refused()

    def test_source_worker_uses_pinned_source_helper(self):
        self.entry=self.source
        self.test_worker_pins_and_wrong_run_renew_stop_refused()

    def test_candidate_lifecycle_discard_and_archived_invalidations(self):
        self.activate()
        (self.project/'input.txt').write_text('before')
        self.cli('workflow','task',payload=dict(id='work',role='implementer',objective='test',criteria=['safe'],writes=['output.txt'],file_inputs=[dict(path='input.txt',revision='r1')]))
        prepared=json.loads(self.cli('workflow','prepare',payload=dict(id='work')).stdout)
        self.cli('workflow','record',payload=dict(id='work',submitted_arguments=prepared['arguments'],session_id='synthetic-session',receipt={'id':'synthetic-session'}))
        before=stable_state_hashes(self.state())
        self.cli('workflow','finish',payload=dict(id='work',accepted=False,evidence='still running'),good=False)
        self.assertEqual(stable_state_hashes(self.state()),before)
        self.cli('workflow','inventory',payload=dict(inventory=[dict(id='synthetic-session',status='idle')],observed_at=time.time()))
        (self.project/'input.txt').write_text('changed')
        self.cli('workflow','finish',payload=dict(id='work',accepted=True,evidence='stale'),good=False)
        self.cli('workflow','finish',payload=dict(id='work',accepted=False,evidence='discard stale'))
        self.cli('workflow','task',payload=dict(id='replacement',role='implementer',objective='replace',criteria=['safe'],writes=['output.txt']))
        self.cli('workflow','cancel',payload=dict(id='replacement',reason='test compaction'))
        snapshot=json.loads(self.cli('workflow','snapshot',payload=dict(files=['input.txt'],writers_quiescent=True,next_action='inspect')).stdout)
        archive=self.state()/'checkpoints'/snapshot['checkpoint']['id']/'state.json'
        archived=json.loads(archive.read_bytes())
        self.assertEqual(len(archived['invalidations']),1)
        self.assertIn('work',archived['tasks'])
        self.cli('workflow','compact')
        current=json.loads((self.state()/'state.json').read_bytes())
        self.assertEqual(current['tasks'],{})
        self.assertFalse(current.get('invalidations'))
        self.assertEqual(json.loads(archive.read_bytes()),archived)

    def test_stop_before_start_preserves_source_and_staged_run_identity(self):
        for entry, mapping in ((self.source, 'source'), (self.entry, 'staged')):
            for initialized in (False, True):
                run = mapping + ('-initialized-stop' if initialized else '-first-stop')
                with self.subTest(mapping=mapping, initialized=initialized):
                    if initialized:
                        self.cli('workflow', 'status', entry=entry, run=run)
                    control_path = self.state(run) / 'watcher/control.json'
                    self.assertFalse(control_path.exists())
                    self.cli('watcher', 'stop', entry=entry, run=run)
                    control = json.loads(control_path.read_bytes())
                    self.assertEqual(control['runId'], run)
                    self.assertFalse(control['active'])
                    self.cli('watcher', 'stop', entry=entry, run=run)
                    self.assertEqual(json.loads(control_path.read_bytes()), control)
                    self.cli('workflow', 'validate', entry=entry, run=run)
                    self.cli('workflow', 'status', entry=entry, run=run)
                    self.cli('watcher', 'status', entry=entry, run=run)

    def test_worker_pins_and_wrong_run_renew_stop_refused(self):
        self.cli('workflow','validate')
        monitor = load('candidate_monitor_fixture',self.package/'private/limit-watcher/scripts/monitor.py')
        workflow = load('candidate_schedule_fixture',self.package/'scripts/workflow.py')
        base = self.state()/'watcher';base.mkdir()
        control = monitor.default_control('candidate-run')
        monitor.write(base/'control.json',control)
        windows = {key:dict(windowDurationMins=key,usedPercent=10,resetsAt=9999999999) for key in (300,10080)}
        monitor.publish_usage(base, control, {'source': monitor.USAGE_SOURCE, 'sourceId': 'fixture-native',
            'observedAt': time.time(), 'result': {'rateLimits': {'primary': windows[300], 'secondary': windows[10080]}}})
        previous = monitor.sample(control=control,measurer=lambda:windows,schedule=workflow.usage_schedule)
        monitor.write(base/'latest.json',previous)
        # A fresh synthetic sample delays measurement; the real spawned worker never calls codex.
        started = False
        changed_helper=None
        expected_exit='explicit_stop'
        try:
            self.cli('watcher','start');started=True
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                if (base/'running.json').exists() and monitor.marker_state(base)['heartbeatFresh']:
                    break
                time.sleep(.05)
            self.assertTrue(monitor.marker_state(base)['heartbeatFresh'])
            ownership=json.loads((base/'ownership.json').read_bytes())
            self.assertEqual(ownership['run_id'],'candidate-run')
            self.assertEqual(ownership['manifest_sha256'],self.pin)
            self.assertEqual(ownership['dependencies']['scripts/workflow.py']['path'],str((self.entry.parent/'workflow.py').resolve()))
            self.cli('watcher','renew')
            # Wrong-run marker/control cannot be changed even if copied to another run namespace.
            self.cli('workflow','validate',run='other-run')
            other=self.state('other-run')/'watcher';other.mkdir()
            # Copy the ownership contract, not heartbeat transaction files that
            # the live worker can replace/delete while copytree enumerates them.
            for name in ('control.json', 'running.json', 'ownership.json'):
                shutil.copyfile(base/name, other/name)
            before=hashes(other)
            self.cli('watcher','renew',run='other-run',good=False)
            self.cli('watcher','stop',run='other-run',good=False)
            self.assertEqual(hashes(other),before)
            self.assertTrue(monitor.marker_state(base)['liveIdentity'])
            self.cli('watcher','--state-dir='+str(other),good=False)
            if getattr(self,'corrupt_worker',False):
                helper=self.package/'scripts/workflow.py'
                changed_helper=(helper,helper.read_bytes())
                helper.write_bytes(changed_helper[1]+b'\n# corruption after worker spawn\n')
                # Integrity is checked at a measurement boundary, not on each heartbeat.
                monitor.publish_usage(base, control, {'source': monitor.USAGE_SOURCE,
                    'sourceId': 'trigger-integrity-check', 'observedAt': time.time(),
                    'result': {'rateLimits': {'primary': windows[300], 'secondary': windows[10080]}}})
                expected_exit='worker_error'
                deadline=time.monotonic()+5
                terminal_health = None
                while time.monotonic()<deadline:
                    try:
                        worker = monitor.marker_state(base)
                        health = monitor.read_health(base)
                        if worker['identityState'] not in {'matched', 'unknown'} and health['exitReason'] == expected_exit:
                            terminal_health = health
                            break
                    except PermissionError:
                        pass  # A sharing hold is not evidence that the worker exited.
                    time.sleep(.05)
                self.assertFalse(monitor.marker_state(base)['liveIdentity'])
                self.assertIsNotNone(terminal_health, 'verified corruption exit receipt required')
        finally:
            if changed_helper:
                changed_helper[0].write_bytes(changed_helper[1])
            if started:
                self.cli('watcher','stop')
                deadline=time.monotonic()+5
                terminal_health = None
                while time.monotonic()<deadline:
                    try:
                        health = monitor.read_health(base)
                        if not monitor.marker_state(base)['liveIdentity'] and health['exitReason'] == expected_exit:
                            terminal_health = health
                            break
                    except PermissionError:
                        # Windows may briefly deny the final atomic health publication.
                        # Marker removal alone does not mean that publication has finished.
                        pass
                    time.sleep(.05)
                self.assertFalse(monitor.marker_state(base)['liveIdentity'])
                self.assertIsNotNone(terminal_health, 'worker terminal health was not published before the deadline')
                self.assertEqual(terminal_health['exitReason'],expected_exit)

if __name__=='__main__':
    unittest.main(verbosity=2)
