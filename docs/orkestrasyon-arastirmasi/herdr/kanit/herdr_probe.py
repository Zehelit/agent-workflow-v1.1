"""Exercise an isolated Windows Herdr binary, real ConPTY panes, and an inert reporter."""

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def fixture(args):
    artifact, label = (Path(args[0]), args[1])
    payload = {'pid': os.getpid(), 'cwd': os.getcwd(), 'label': label, 'start_ns': time.time_ns(),
               'pane': os.getenv('HERDR_PANE_ID'), 'workspace': os.getenv('HERDR_WORKSPACE_ID')}
    if label != 'reporter':
        time.sleep(2.3)
        payload['end_ns'] = time.time_ns()
        save(artifact, payload)
        print('FIXTURE-COMPLETE-' + label, flush=True)
        return

    seq = time.time_ns() // 1_000_000
    def report(state):
        nonlocal seq
        seq += 1
        proc = subprocess.run([os.environ['HERDR_BIN_PATH'], 'pane', 'report-agent', os.environ['HERDR_PANE_ID'],
            '--source', 'fixture-native', '--agent', 'FixtureReporter', '--state', state, '--seq', str(seq)],
            capture_output=True, encoding='utf-8', errors='replace', timeout=7)
        if proc.returncode:
            print('FIXTURE-REPORT-FAIL ' + proc.stderr.strip(), flush=True)
    report('idle')
    save(artifact, payload)
    print('FIXTURE-REPORTER-READY', flush=True)
    for line in sys.stdin:
        command = line.strip()
        if command == 'HDR-START':
            report('working')
            time.sleep(0.85)
            print('FIXTURE-ANSWER-1648', flush=True)
            report('idle')
        elif command == 'HDR-BACKGROUND':
            report('working')
            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(9)'],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            save(artifact.with_suffix('.background.json'), {'pid': child.pid})
            time.sleep(0.3)
            report('idle')
        elif command == 'HDR-BLOCK':
            report('working')
            time.sleep(0.4)
            report('blocked')
        elif command == 'HDR-EXIT':
            return


def run(executable, base, known_fixture=False):
    base.mkdir(parents=True, exist_ok=False)
    tag = 'hdr-fixture-' + uuid.uuid4().hex[:7]
    target_a, target_b = tag + '-a', tag + '-b'
    config = base / 'config.toml'
    config.write_text('[terminal]\ndefault_shell = "cmd.exe"\n[session]\nresume_agents_on_restore = false\n', encoding='utf-8')
    env = {key: value for key, value in os.environ.items() if not key.startswith('HERDR_')}
    env.update(HERDR_CONFIG_PATH=str(config), XDG_CONFIG_HOME=str(base / 'config'), XDG_STATE_HOME=str(base / 'state'))
    own_servers = {}
    events = {'targets': [target_a, target_b], 'binary': str(executable.name)}
    no_window = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

    def cli(session, *args, must=True, timeout=12):
        command = [str(executable), '--session', session, *args]
        result = subprocess.run(command, cwd=base, env=env, capture_output=True, stdin=subprocess.DEVNULL,
                                encoding='utf-8', errors='replace', timeout=timeout, creationflags=no_window)
        if must and result.returncode != 0:
            raise RuntimeError(f'{args!r}: {result.returncode}: {result.stderr.strip() or result.stdout.strip()}')
        try:
            body = json.loads(result.stdout or result.stderr)
        except json.JSONDecodeError:
            body = (result.stdout or result.stderr).strip()
        return {'returncode': result.returncode, 'body': body}

    def wait(check, label, limit=16):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            value = check()
            if value:
                return value
            time.sleep(0.12)
        raise RuntimeError(f'fixture timed out waiting for {label}')

    def start(session, suffix):
        with (base / f'{session}-{suffix}.log').open('w', encoding='utf-8') as log:
            own_servers[session] = subprocess.Popen([str(executable), '--session', session, 'server'],
                cwd=base, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=no_window)
        wait(lambda: cli(session, 'workspace', 'list', must=False)['returncode'] == 0, session)

    def stop(session):
        outcome = cli(session, 'server', 'stop', must=False)
        process = own_servers.pop(session)
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=5)
        return outcome

    def workspace(session, path, label):
        response = cli(session, 'workspace', 'create', '--cwd', str(path), '--label', label)['body']['result']
        return response['workspace']['workspace_id'], response['root_pane']['pane_id']

    def launch(session, pane, filename, label):
        command = subprocess.list2cmdline([sys.executable, str(Path(__file__).resolve()), 'fixture', str(filename), label])
        return cli(session, 'pane', 'run', pane, command)

    def pid_alive(pid):
        command = f"if (Get-Process -Id {int(pid)} -ErrorAction SilentlyContinue) {{ 'alive' }}"
        result = subprocess.run(['powershell.exe', '-NoProfile', '-Command', command], capture_output=True,
                                encoding='utf-8', timeout=6, creationflags=no_window)
        return result.stdout.strip() == 'alive'

    try:
        start(target_a, 'first')
        start(target_b, 'first')
        root_a, root_b = base / 'fixture-a', base / 'fixture-b'
        root_a.mkdir()
        root_b.mkdir()
        wa, pa = workspace(target_a, root_a, 'same-label')
        wb, pb = workspace(target_b, root_b, 'same-label')
        wc, pc = workspace(target_a, root_b, 'same-label')
        events['identity'] = {'a': [wa, pa], 'b': [wb, pb], 'c': [wc, pc],
                              'session_listing': cli(target_a, 'session', 'list', '--json')}
        paths = [base / 'A.json', base / 'B.json']
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(launch, target_a, pa, paths[0], 'A')
            b = pool.submit(launch, target_b, pb, paths[1], 'B')
            events['submissions'] = [a.result(), b.result()]
        wait(lambda: all(path.exists() for path in paths), 'two independent process artifacts')
        rows = [json.loads(path.read_text(encoding='utf-8')) for path in paths]
        for row, cwd in zip(rows, [root_a, root_b]):
            assert Path(row['cwd']).resolve() == cwd.resolve(), row
        assert len({row['pid'] for row in rows}) == 2
        assert max(row['start_ns'] for row in rows) < min(row['end_ns'] for row in rows)
        events['work'] = rows

        subprocess.run(['git', 'init', '-q', str(root_a)], check=True, capture_output=True)
        subprocess.run(['git', '-C', str(root_a), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                        '-c', 'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'Fixture initial'],
                       check=True, capture_output=True)
        linked = base / 'worktree'
        creates = cli(target_a, 'worktree', 'create', '--workspace', wa, '--path', str(linked),
                      '--branch', 'hdr-fixture-branch', '--no-focus', must=False)
        events['worktree'] = creates
        if creates['returncode'] == 0:
            wp = creates['body']['result'].get('root_pane', {}).get('pane_id')
            if wp:
                wt_artifact = base / 'worktree.json'
                launch(target_a, wp, wt_artifact, 'WORKTREE')
                wait(wt_artifact.exists, 'linked worktree payload')
                events['worktree_process'] = json.loads(wt_artifact.read_text(encoding='utf-8'))
                assert Path(events['worktree_process']['cwd']).resolve() == linked.resolve()
            events['worktree_branch'] = subprocess.check_output(['git', '-C', str(linked), 'branch', '--show-current'],
                                                                encoding='utf-8').strip()

        state_artifact = base / 'reporter.json'
        if known_fixture:
            node = shutil.which('node.exe')
            assert node, 'Node executable required for the mock process-kind fixture'
            mock = base / 'codex.exe'
            shutil.copyfile(node, mock)
            shim = Path(__file__).with_name('lifecycle_fixture.mjs').resolve()
            command = subprocess.list2cmdline([str(mock), str(shim), str(state_artifact)])
            cli(target_a, 'pane', 'run', pc, command)
        else:
            launch(target_a, pc, state_artifact, 'reporter')
        wait(state_artifact.exists, 'custom lifecycle reporter startup')
        events['reporter_state'] = cli(target_a, 'agent', 'get', pc, must=False)
        events['normal'] = cli(target_a, 'agent', 'prompt', pc, 'HDR-START', '--wait', '--timeout', '9500', must=False)
        events['stalled'] = cli(target_a, 'agent', 'prompt', pc, 'HDR-SILENT', '--wait', '--timeout', '7500', must=False)
        events['timeout'] = cli(target_a, 'agent', 'prompt', pc, 'HDR-SILENT', '--wait', '--timeout', '350', must=False)
        events['background'] = cli(target_a, 'agent', 'prompt', pc, 'HDR-BACKGROUND', '--wait', '--timeout', '7000', must=False)
        bg = state_artifact.with_suffix('.background.json')
        if bg.exists():
            bg_proc = json.loads(bg.read_text(encoding='utf-8'))
            events['background_liveness'] = {**bg_proc, 'alive_after_wait': pid_alive(bg_proc['pid'])}
        events['blocked'] = cli(target_a, 'agent', 'prompt', pc, 'HDR-BLOCK', '--wait', '--timeout', '7500', must=False)
        events['blocked_refusal'] = cli(target_a, 'agent', 'prompt', pc, 'HDR-START', '--wait', '--timeout', '1400', must=False)
        events['injected_block'] = cli(target_a, 'pane', 'report-agent', pc, '--source', 'fixture-native',
                                       '--agent', 'codex' if known_fixture else 'FixtureReporter',
                                       '--state', 'blocked', '--seq', str(time.time_ns() // 1000), must=False)
        events['blocked_state'] = cli(target_a, 'agent', 'get', pc, must=False)
        events['blocked_entry_check'] = cli(target_a, 'agent', 'prompt', pc, 'HDR-START', '--wait',
                                            '--timeout', '3000', must=False)
        events['unknown_pane'] = cli(target_b, 'agent', 'get', pb, must=False)
        reporter_pid = json.loads(state_artifact.read_text(encoding='utf-8'))['pid']
        events['server_restart'] = {'before': cli(target_a, 'pane', 'list'), 'reporter_pid': reporter_pid,
                                    'stopped': stop(target_a), 'original_reporter_alive': pid_alive(reporter_pid)}
        start(target_a, 'second')
        events['server_restart']['after'] = cli(target_a, 'pane', 'list')
        events['server_restart']['independent_session'] = cli(target_b, 'pane', 'list')
    finally:
        events['cleanup'] = []
        for session in list(own_servers):
            try:
                events['cleanup'].append(stop(session))
            except Exception as error:
                events['cleanup'].append({'error': str(error)})
        def scrub(value):
            if isinstance(value, dict):
                return {key: scrub(item) for key, item in value.items() if key not in {'terminal_title', 'terminal_title_stripped'}}
            if isinstance(value, list):
                return [scrub(item) for item in value]
            return value
        portable = json.dumps(scrub(events), ensure_ascii=False, indent=2)
        portable = portable.replace(str(base).replace('\\', '\\\\'), '<fixture>')
        (base / 'observations.json').write_text(portable + '\n', encoding='utf-8')


if __name__ == '__main__':
    if sys.argv[1] == 'fixture':
        fixture(sys.argv[2:])
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('binary', type=Path)
        parser.add_argument('output', type=Path)
        parser.add_argument('--known-fixture', action='store_true')
        options = parser.parse_args()
        run(options.binary.resolve(), options.output.resolve(), options.known_fixture)
