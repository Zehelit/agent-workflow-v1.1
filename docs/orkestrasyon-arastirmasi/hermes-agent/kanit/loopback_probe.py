"""Drive the pinned Hermes CLI against an isolated, scripted loopback provider."""

import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import psutil

checkout, output = (Path(arg).resolve() for arg in sys.argv[1:])
sys.path.insert(0, str(checkout))

from tests.e2e.core.providers._openai_helpers import Home, custom_chat_config, oneshot
from tests.fakes.providers.chat_variants import CText, CTools, FakeChatVariantServer


class WindowsFixtureHome(Home):
    def env(self, extra=None):
        windows_env = {'PATH', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT', 'TEMP', 'TMP', 'SYSTEMDRIVE'}
        env = {key: value for key, value in os.environ.items() if key.upper() in windows_env}
        env.update({
            'HOME': str(self.home), 'USERPROFILE': str(self.home),
            'APPDATA': str(self.home / 'AppData' / 'Roaming'),
            'LOCALAPPDATA': str(self.home / 'AppData' / 'Local'),
            'HERMES_HOME': str(self.hermes_home), 'HERMES_RUNTIME_DIR': str(self.root / 'runtime'),
            'HERMES_STATE_DB_GUARD_BYPASS': '1', 'PYTHONPATH': str(checkout), 'PYTHONUTF8': '1',
            'PYTHONUNBUFFERED': '1', 'NO_COLOR': '1', 'TERM': 'dumb', 'NO_PROXY': '127.0.0.1,localhost',
        })
        env.update(extra or {})
        return env


def parallel_occupancy(rows):
    edges = [(row['start_s'], 1) for row in rows] + [(row['end_s'], -1) for row in rows]
    live = peak = 0
    for _, change in sorted(edges):
        live += change
        peak = max(peak, live)
    return peak


def release_fixture_gateway(home):
    pid_record = home.hermes_home / 'gateway.pid'
    if not pid_record.exists():
        return
    recorded = json.loads(pid_record.read_text(encoding='utf-8'))
    assert Path(recorded['hermes_home']).resolve() == home.hermes_home.resolve()
    try:
        process = psutil.Process(recorded['pid'])
        if process.environ().get('HERMES_HOME') != str(home.hermes_home) or process.cmdline()[-4:] != [
            'gateway', 'run', '--quiet', '--idle-exit',
        ]:
            raise RuntimeError(f"fixture process identity changed for PID {recorded['pid']}")
        process.terminate()
        process.wait(timeout=10)
    except psutil.NoSuchProcess:
        return


def run_case(name, capacity, task_names, explicit_route=False):
    home = WindowsFixtureHome(output / name)
    trace = []
    lock = threading.Lock()
    t0 = time.monotonic()
    tool_results = []
    durations = {'A': 0.50, 'B': 0.85, 'C': 0.65}

    def response(record):
        body = record['body']
        msgs = body.get('messages', [])
        children = [match.group(1) for msg in msgs if msg.get('role') == 'user'
                    if (match := re.search(r'HER-FIXTURE-CHILD-([ABC])', str(msg.get('content', ''))))]
        tool_messages = [m for m in msgs if m.get('role') == 'tool']
        if record['kind'] != 'main' and not children:
            return CText('fixture auxiliary response')
        label = children[0] if children else 'parent-result' if tool_messages else 'parent-dispatch'
        row = {'actor': label, 'start_s': round(time.monotonic() - t0, 6), 'model': body.get('model'),
               'delegate_tool': any(t.get('function', {}).get('name') == 'delegate_task' for t in body.get('tools', [])),
               'parent_canary_visible': any('HER-PRIVATE-PARENT-FIXTURE' in str(m.get('content', '')) for m in msgs)}
        with lock:
            trace.append(row)
        if children:
            time.sleep(durations[label])
            step = CText('PASS-MARKER-' + label, prompt_tokens=103, completion_tokens=7)
        elif tool_messages:
            with lock:
                tool_results.append(str(tool_messages[-1].get('content', '')))
            step = CText('FIXTURE-PARENT-ACCEPTED', prompt_tokens=127, completion_tokens=9)
        else:
            assert row['delegate_tool'], 'parent did not expose delegate_task'
            specs = [{'goal': f'HER-FIXTURE-CHILD-{item}. Reply with the named acceptance marker.'}
                     for item in task_names]
            payload = specs[0] if len(specs) == 1 else {'tasks': specs}
            step = CTools([('delegate_task', payload)])
        row['end_s'] = round(time.monotonic() - t0, 6)
        return step

    with FakeChatVariantServer(response) as server:
        config = custom_chat_config(server.base_url, model='fixture-parent')
        config.update({
            'agent': {'auto_recovery_cycles': 0, 'api_max_retries': 0},
            'delegation': {'max_concurrent_children': capacity, 'oneshot_max_children': 0,
                           'max_spawn_depth': 1, 'max_iterations': 3, 'prefix_stagger_seconds': 0},
        })
        if explicit_route:
            config['delegation'].update({'model': 'fixture-routed-child', 'base_url': server.base_url, 'api_key': 'fixture-key'})
        home.write(config, dotenv={'OPENAI_API_KEY': 'fixture-key'})
        try:
            run = oneshot(home, 'HER-PRIVATE-PARENT-FIXTURE. Start the fixture benchmark.', timeout=100)
        finally:
            release_fixture_gateway(home)

    record = {'case': name, 'exit': run.proc.returncode, 'trace': trace, 'tool_results': tool_results,
              'parent_answer': run.stdout.strip()[-500:], 'usage_file': run.usage}
    child_rows = [row for row in trace if row['actor'] in task_names]
    record['peak_child_requests'] = parallel_occupancy(child_rows)
    portable = json.dumps(record, indent=2).replace(json.dumps(str(output))[1:-1], '<fixture>')
    portable = portable.replace(json.dumps(json.dumps(str(output))[1:-1])[1:-1], '<fixture>')
    (output / (name + '.json')).write_text(portable, encoding='utf-8')
    if run.proc.returncode or 'FIXTURE-PARENT-ACCEPTED' not in run.stdout or not tool_results:
        raise AssertionError(run.describe().replace(str(output), '<fixture>'))
    if capacity < len(task_names):
        assert not child_rows and 'PASS-MARKER-' not in tool_results[-1], record
        assert any('error' in value.lower() for value in tool_results), record
    else:
        expected = 'fixture-routed-child' if explicit_route else 'fixture-parent'
        assert {row['actor'] for row in child_rows} == set(task_names), record
        assert all(row['model'] == expected and not row['parent_canary_visible'] and not row['delegate_tool']
                   for row in child_rows), record
        assert all('PASS-MARKER-' + item in tool_results[-1] for item in task_names), record
        assert record['peak_child_requests'] == len(task_names), record
    return record


if __name__ == '__main__':
    output.mkdir(parents=True, exist_ok=True)
    cases = [
        ('one', 3, 'A', False),
        ('parallel', 3, 'ABC', False),
        ('over-capacity', 2, 'ABC', False),
        ('explicit-route', 3, 'A', True),
    ]
    for case in cases:
        result = run_case(*case)
        print(f"{result['case']}: exit={result['exit']}, overlap={result['peak_child_requests']}", flush=True)
