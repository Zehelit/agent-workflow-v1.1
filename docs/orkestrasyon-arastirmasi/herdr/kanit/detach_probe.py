"""Connect two real terminal clients to one isolated Windows Herdr server."""

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

from winpty import PtyProcess

exe, root = (Path(arg).resolve() for arg in sys.argv[1:])
root.mkdir(parents=True)
session = 'hdr-detach-' + uuid.uuid4().hex[:8]
config = root / 'config.toml'
config.write_text('[terminal]\ndefault_shell = "cmd.exe"\n[update]\nmanifest_check = false\n', encoding='utf-8')
env = {key: value for key, value in os.environ.items() if not key.startswith('HERDR_')}
env.update(HERDR_CONFIG_PATH=str(config), XDG_CONFIG_HOME=str(root / 'config'), XDG_STATE_HOME=str(root / 'state'))
cmd = [str(exe), '--session', session]


def cli(*args):
    return subprocess.run([*cmd, *args], env=env, cwd=root, capture_output=True, encoding='utf-8', errors='replace',
                          timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)


def until(check, name):
    limit = time.monotonic() + 9
    while time.monotonic() < limit:
        found = check()
        if found:
            return found
        time.sleep(0.13)
    raise RuntimeError(f'Detach fixture timed out at {name}')


def pane():
    response = cli('pane', 'list')
    if response.returncode == 0:
        panes = json.loads(response.stdout)['result']['panes']
        return panes[0] if panes else None


record = {'session': session}
clients = []
with (root / 'server.log').open('w') as log:
    server = subprocess.Popen([*cmd, 'server'], cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                              creationflags=subprocess.CREATE_NO_WINDOW)
try:
    until(lambda: cli('workspace', 'list').returncode == 0, 'headless server')
    view = cli('workspace', 'create', '--cwd', str(root), '--label', 'fixture')
    assert view.returncode == 0, view.stderr
    before = until(pane, 'workspace')
    marker = root / 'process.json'
    mock = root / 'hold.py'
    mock.write_text('import json, os, sys, time\nfrom pathlib import Path\nPath(sys.argv[1]).write_text(json.dumps({"pid": os.getpid()}))\ntime.sleep(28)\n', encoding='utf-8')
    command = subprocess.list2cmdline([sys.executable, str(mock), str(marker)])
    assert cli('pane', 'run', before['pane_id'], command).returncode == 0
    pid = until(lambda: json.loads(marker.read_text())['pid'] if marker.exists() and marker.stat().st_size else None, 'process marker')
    def attach():
        client = PtyProcess.spawn(subprocess.list2cmdline(cmd), cwd=str(root), env=env, dimensions=(35, 100))
        clients.append(client)
        time.sleep(1.4)
        assert client.isalive(), 'TUI did not stay attached'
        return client
    def detach(client):
        client.write('\x02')
        time.sleep(0.15)
        client.write('q')
        try:
            until(lambda: not client.isalive(), 'detach key sequence')
            return 'key-sequence'
        except RuntimeError:
            # A failed simulated key is separate from testing loss of an attached client.
            client.terminate(force=True)
            until(lambda: not client.isalive(), 'client transport disconnect')
            return 'terminated-fixture-client'
    def alive():
        query = subprocess.run(['powershell.exe', '-NoProfile', '-Command', f'if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) {{ "alive" }}'],
                               capture_output=True, encoding='utf-8', timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
        return query.stdout.strip() == 'alive'
    first_detach = detach(attach())
    assert alive() and server.poll() is None
    second = attach()
    after = pane()
    assert after['pane_id'] == before['pane_id'] and after['terminal_id'] == before['terminal_id'] and alive()
    record.update(pid=pid, alive_after_both_attaches=True, original_terminal_id=before['terminal_id'],
                  reattached_terminal_id=after['terminal_id'], pane_id=after['pane_id'],
                  first_detach=first_detach, second_detach=detach(second))
finally:
    for client in clients:
        if client.isalive():
            client.terminate(force=True)
    if server.poll() is None:
        cli('server', 'stop')
    try:
        server.wait(timeout=8)
    except subprocess.TimeoutExpired:
        server.terminate()
        server.wait(timeout=5)
    (root / 'observations.json').write_text(json.dumps(record, indent=2)+'\n', encoding='utf-8')
print(json.dumps(record))
