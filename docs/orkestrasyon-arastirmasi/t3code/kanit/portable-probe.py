"""Verify runtime identity for two isolated Windows T3 Code release servers."""

import json
from concurrent.futures import ThreadPoolExecutor
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler

exe, root = (Path(arg).resolve() for arg in sys.argv[1:3])
node, agent = (tuple(Path(arg).resolve() for arg in sys.argv[3:5]) or (None, None))
root.mkdir(parents=True)
opener = build_opener(ProxyHandler({}))


def allocate_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def attempt(label):
    box = root / label
    box.mkdir()
    home, project, storage = (box / value for value in ('home', 'project', 't3'))
    home.mkdir()
    project.mkdir()
    state = storage / 'userdata'
    state.mkdir(parents=True)
    settings = {'linkedEnvironmentsEnabled': True}
    if node and agent:
        adapter = Path(__file__).with_name('acp-observer.mjs')
        settings['providerInstances'] = {'fixtureReplay': {'driver': 'acpRegistry', 'displayName': 'Fixture Replay',
            'config': {'source': 'local', 'commandPath': str(node),
                       'commandArgs': [str(adapter), str(agent), str(box), str(box / 'acp-events.jsonl')]}}}
    (state / 'settings.json').write_text(json.dumps(settings), encoding='utf-8')
    port = allocate_port()
    env = {k: v for k, v in os.environ.items() if k.upper() in {'PATH', 'WINDIR', 'SYSTEMROOT', 'COMSPEC', 'TEMP', 'TMP', 'PATHEXT', 'SYSTEMDRIVE'}}
    env.update(T3CODE_HOME=str(storage), USERPROFILE=str(home), HOME=str(home),
               APPDATA=str(home / 'Roaming'), LOCALAPPDATA=str(home / 'Local'),
               CODEX_HOME=str(home / '.codex'), DO_NOT_TRACK='1', T3CODE_TELEMETRY_DISABLED='1')
    log = (box / 'server.log').open('w', encoding='utf-8')
    proc = subprocess.Popen([str(exe), 'serve', '--host', '127.0.0.1', '--port', str(port), '--base-dir', str(storage),
                             '--no-browser'], cwd=project, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    return proc, log, port, storage, env, project


def observe(proc, port):
    until = time.monotonic() + 20
    while proc.poll() is None and time.monotonic() < until:
        try:
            with opener.open(f'http://127.0.0.1:{port}/.well-known/t3/environment', timeout=2) as response:
                data = json.load(response)
                return {'status': response.status, 'environmentId': data.get('environmentId') or data.get('id'),
                        'version': data.get('serverVersion'), 'protocol_version': data.get('orchestrationProtocolVersion'),
                        'fields': sorted(data)}
        except (URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(0.2)
    return {'terminal_status': proc.poll(), 'status': None}


starts = [attempt(label) for label in ('left', 'right')]
rows = []
link = {}
threads = []
try:
    for proc, log, port, storage, _, _ in starts:
        row = observe(proc, port)
        row.update(pid=proc.pid, port=port, has_isolated_user_data=(storage / 'userdata').is_dir())
        rows.append(row)
    def cli(box, args, input_data=None, timeout=20):
        return subprocess.run([str(exe), *args], cwd=box[5], env=box[4], capture_output=True, input=input_data,
                              encoding='utf-8', errors='replace', timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
    if all(row['status'] == 200 for row in rows):
        left, right = starts
        paired = cli(right, ['pair', '--base-dir', str(right[3]), '--ttl', '60s', '--label', 'fixture-client'])
        token = re.search(r'^Token:\s*(\S+)\s*$', paired.stdout, flags=re.M)
        link['pair_exit'] = paired.returncode
        if token:
            url = f'http://127.0.0.1:{right[2]}'
            result = cli(left, ['environment', 'link', '--base-dir', str(left[3]), '--access', 'read-only', '--from', '-'],
                         input_data=f'{url} {token.group(1)}\n')
            link['link_exit'] = result.returncode
            if result.returncode:
                link['link_diagnostic'] = (result.stderr or result.stdout).replace(token.group(1), '<fixture-code>').splitlines()[0]
            listed = cli(left, ['environment', 'list', '--base-dir', str(left[3]), '--json'])
            link['list_exit'] = listed.returncode
            link['expected_peer_listed'] = rows[1]['environmentId'] in listed.stdout
            link['access_confirmed'] = 'read-only' in listed.stdout
        if node and agent:
            for box in starts:
                project = box[5]
                for command in [['init','-q','-b','main'], ['-c','user.name=Fixture','-c','user.email=fixture@example.test',
                                '-c','commit.gpgsign=false','commit','--allow-empty','-qm','fixture']]:
                    subprocess.run(['git', *command], cwd=project, capture_output=True, check=True, timeout=10)
                (project / 'fixture.txt').write_text('T3-FIXTURE-FILE', encoding='utf-8')
                added = cli(box, ['project', 'add', '--base-dir', str(box[3]), str(project), '--title', 'Fixture'])
                if added.returncode:
                    raise RuntimeError('Failed to add the isolated fixture project')
            def start_thread(box, label, use_worktree):
                began = time.monotonic()
                args = ['thread', 'start', '--base-dir', str(box[3]), '--provider', 'fixtureReplay', '--model', 'showcase',
                        '--json', '--wait']
                if use_worktree:
                    args.extend(['--worktree', 'main', '--branch', 'fixture/t3-checkout'])
                response = cli(box, [*args, '.', f'T3 fixtures {label}'], timeout=45)
                try:
                    obj = json.loads(response.stdout)
                except json.JSONDecodeError:
                    obj = {'stderr_tail': response.stderr.replace(str(root), '<fixture>').splitlines()[-4:]}
                return {'label': label, 'started_s': began, 'ended_s': time.monotonic(), 'exit': response.returncode,
                        'thread': obj, 'git_worktrees': subprocess.check_output(['git','worktree','list','--porcelain'],
                                                   cwd=box[5], encoding='utf-8').replace(str(root).replace('\\','/'), '<fixture>')}
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(start_thread, left, 'project', False), pool.submit(start_thread, right, 'worktree', True)]
                threads = [future.result() for future in futures]
            for box, thread in zip(starts, threads):
                directory = box[5].parent
                journal = directory / 'acp-events.jsonl'
                thread['events'] = ([json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else [])
                thread['proof_files'] = [{'path': str(path.relative_to(directory)), 'content': path.read_text().strip()}
                                         for path in directory.rglob('t3-worker-proof.txt')]
finally:
    for proc, log, _, _, _, _ in starts:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=8)
        log.close()
    (root / 'observations.json').write_text(json.dumps({'servers': rows, 'link': link, 'threads': threads}, indent=2) + '\n', encoding='utf-8')
assert all(row['status'] == 200 and row['has_isolated_user_data'] and row['environmentId'] for row in rows), rows
assert len({row['environmentId'] for row in rows}) == 2, rows
print(json.dumps({'servers': rows, 'link': link, 'thread_exit': [t['exit'] for t in threads]}))
