"""Publish approved AGWF releases and resolve the package owned by a run."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit


IDENTITY = 'agent-workflow-v1-1'
VERSION = '1.1'
NAMESPACE = '.agent-workflow-v1-1'
HEX = re.compile(r'[a-f0-9]{64}')
LISTENER_START_WORKERS = 4


def need(condition, message):
    if not condition:
        raise ValueError(message)


def local_path(path):
    path = Path(path).absolute()
    for item in (path, *path.parents):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        need(not item.is_symlink() and not (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
             'release and run paths must not pass through links')
        need(not stat.S_ISREG(info.st_mode) or info.st_nlink == 1, 'hard-linked release or run file')
    return path.resolve()


def read_object(path):
    def unique(pairs):
        value = dict(pairs)
        need(len(value) == len(pairs), 'duplicate JSON field')
        return value

    path = local_path(path)
    need(path.is_file() and path.stat().st_size <= 2 * 1024 * 1024, 'missing or oversized release record')
    document = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    need(isinstance(document, dict), 'release records must be JSON objects')
    return document


def write_atomic(path, value):
    path = local_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf-8', delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_text(json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        deadline = time.monotonic() + .6
        while True:
            try:
                os.replace(temporary, path)
                break
            except PermissionError as error:
                if os.name != 'nt' or getattr(error, 'winerror', None) not in {5, 32, 33} or time.monotonic() >= deadline:
                    raise
                time.sleep(.02)
    finally:
        temporary.unlink(missing_ok=True)


def sha(path):
    with local_path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def mapping(entry, manifest, receipt):
    entry, manifest = local_path(entry), local_path(manifest)
    need(entry.name == 'candidate.py' and entry.parent.name == 'scripts', 'candidate entry required')
    pin = receipt.get('manifest_sha256')
    need(receipt.get('identity') == IDENTITY and receipt.get('version') == VERSION and
         isinstance(pin, str) and HEX.fullmatch(pin), 'accepted external build receipt required')
    need(sha(manifest) == pin, 'release manifest differs from the accepted receipt')
    document = read_object(manifest)
    need(document.get('identity') == IDENTITY and document.get('version') == VERSION and
         document.get('schema_version') == 1, 'unsupported release identity')
    files = document.get('files')
    need(isinstance(files, dict) and {'SKILL.md', 'scripts/candidate.py'} <= set(files), 'incomplete release manifest')
    package = local_path(entry.parents[1])
    roots = {'SKILL.md', 'candidate-profile.json', 'agents', 'roles', 'scripts', 'references', 'private', 'tools'}
    actual = set()
    for path in package.rglob('*'):
        relative = path.relative_to(package)
        if relative.parts[0] in roots and '__pycache__' not in relative.parts:
            local_path(path)
            if path.is_file() and path.suffix != '.pyc':
                actual.add(relative.as_posix())
    need(actual == set(files) and len({name.casefold() for name in actual}) == len(actual),
         'package file inventory differs from the accepted manifest')
    for name in actual:
        digest = files[name]
        need(isinstance(digest, str) and HEX.fullmatch(digest) and sha(package / name) == digest,
             'package file differs from the accepted manifest: ' + name)
    return {'entry': str(entry), 'manifest': str(manifest), 'receipt': receipt}


def mapping_id(entry, manifest):
    key = [os.path.normcase(str(entry)), os.path.normcase(str(manifest))]
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()


def release_path(store, release_id):
    need(isinstance(release_id, str) and HEX.fullmatch(release_id), 'invalid release mapping ID')
    return local_path(store / 'approved' / (release_id + '.json'))


def register(store, release):
    release_id = mapping_id(release['entry'], release['manifest'])
    path = release_path(store, release_id)
    # Publications are serialized. A former mapping can never be repointed.
    if path.exists():
        need(read_object(path) == release, 'package mapping already owns different bytes')
    else:
        write_atomic(path, release)
    return release_id


def base_args(release):
    return [sys.executable, '-I', '-X', 'utf8', '-B', release['entry'], '--manifest', release['manifest'],
            '--manifest-sha256', release['receipt']['manifest_sha256'], '--version', VERSION]


def publish(store, args):
    store.mkdir(parents=True, exist_ok=True)
    lock = local_path(store / 'publish.lock')
    with lock.open('x', encoding='utf-8') as owner:
        print(os.getpid(), file=owner)
    try:
        receipt_path = local_path(args.receipt)
        package = local_path(args.package)
        need(not receipt_path.is_relative_to(package), 'receipt must be preserved outside the package')
        receipt = read_object(receipt_path)
        manifest = getattr(args, 'manifest', None) or package / 'manifest.json'
        source = mapping(package / 'scripts/candidate.py', manifest, receipt)
        if args.command == 'register-existing':
            release_id = register(store, source)
        else:
            destination = local_path(store / 'packages' / receipt['manifest_sha256'] / IDENTITY)
            proc = subprocess.run([*base_args(source), 'install', '--destination', str(destination)],
                                  capture_output=True, text=True, encoding='utf-8', check=False)
            need(proc.returncode == 0, (proc.stderr or proc.stdout).strip() or 'release install failed')
            release = mapping(destination / 'scripts/candidate.py', destination / 'manifest.json', receipt)
            release_id = register(store, release)
            write_atomic(store / 'current.json', {'release_id': release_id})
        return {'release_id': release_id, 'manifest_sha256': receipt['manifest_sha256'],
                'selected_for_new_runs': args.command == 'publish'}
    finally:
        lock.unlink()


def resolve(store, project, run):
    project = local_path(project)
    need(project.is_dir() and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}', run), 'existing project and short run ID required')
    base = local_path(project / NAMESPACE / 'runs' / run)
    binding = None
    if base.exists():
        need(base.is_dir(), 'invalid run directory')
        if any(base.iterdir()):
            binding = read_object(base / 'run-binding.json')
    if binding is not None:
        need(binding.get('identity') == IDENTITY and binding.get('version') == VERSION and
             binding.get('run_id') == run and local_path(binding['project']) == project,
             'run identity differs from its binding')
        entry = local_path(binding['dependencies']['scripts/candidate.py']['path'])
        manifest = local_path(binding['manifest_path'])
        release_id = mapping_id(entry, manifest)
    else:
        release_id = read_object(store / 'current.json').get('release_id')
    path = release_path(store, release_id)
    need(path.is_file(), 'run package is not registered; recover the original approved package and receipt')
    saved = read_object(path)
    release = mapping(saved['entry'], saved['manifest'], saved['receipt'])
    need(mapping_id(release['entry'], release['manifest']) == release_id, 'registered mapping identity mismatch')
    pin = release['receipt']['manifest_sha256']
    if binding is not None:
        need(pin == binding.get('manifest_sha256') and Path(release['entry']) == entry and
             Path(release['manifest']) == manifest, 'registered package differs from immutable run binding')
    return dict(release_id=release_id, manifest_sha256=pin, selection='bound' if binding is not None else 'current',
                skill=str(Path(release['entry']).parents[1] / 'SKILL.md'),
                argv=[*base_args(release), '--project', str(project), '--run-id', run])


def automatic_selection_path(store, project, run):
    key = os.path.normcase(str(project)) + '\0' + run
    digest = hashlib.sha256(key.encode('utf-8')).hexdigest()
    return local_path(store / 'automatic-resume-selections' / (digest + '.json'))


def remember_automatic_selection(store, project, run, pin):
    project = local_path(project)
    # Write the discovery hint first, so an interrupted opt-in cannot be valid but invisible.
    write_atomic(automatic_selection_path(store, project, run),
                 {'project': str(project), 'run_id': run, 'manifest_sha256': pin})


def read_automatic_selection(store, path):
    hint = read_object(path)
    need(set(hint) == {'project', 'run_id', 'manifest_sha256'}, 'invalid automatic resume discovery record')
    project = local_path(hint['project'])
    run = hint['run_id']
    pin = hint['manifest_sha256']
    need(project.is_dir() and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}', run) and HEX.fullmatch(pin),
         'invalid automatic resume project, run or pin')
    need(automatic_selection_path(store, project, run) == path,
         'automatic resume discovery record does not match its path')
    base = local_path(project / NAMESPACE / 'runs' / run)
    choice_path = local_path(base / 'account-wake-selection.json')
    if not choice_path.exists():
        return None
    choice = read_object(choice_path)
    state = read_object(base / 'state.json')
    if state.get('status') == 'complete' or not state.get('native_binding'):
        return None
    identity = dict(thread=state['thread_id'], goal=state['goal_id'], created=state['native_binding']['goal_created_at'],
                    objective_sha=hashlib.sha256(state['objective'].encode('utf-8')).hexdigest(), run=run, pin=pin)
    if choice.get('identity') != identity:
        return None
    need(re.fullmatch('[a-f0-9]{32}', choice.get('selection_id', '')), 'invalid automatic resume selection ID')
    current = resolve(store, project, run)
    need(current['selection'] == 'bound' and current['manifest_sha256'] == pin,
         'automatic resume discovery differs from the approved run binding')
    return dict(project=str(project), run_id=run, manifest_sha256=pin, thread_id=identity['thread'],
                goal_id=identity['goal'], goal_created_at=identity['created'],
                selection_id=choice['selection_id'], account_verified=bool(choice.get('initial_account')))


def discover_automatic_selections(store):
    directory = local_path(store / 'automatic-resume-selections')
    selected, rejected = [], []
    for path in sorted(directory.glob('*.json')):
        try:
            row = read_automatic_selection(store, path)
            if row is not None:
                selected.append(row)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            rejected.append({'record': path.name, 'reason': str(error)})
    return {'selected': selected, 'rejected': rejected}


def account_wake_command(selected):
    command = selected['argv'][:]
    files = read_object(command[command.index('--manifest', 6) + 1])['files']
    if not {'scripts/account_wake.py', 'references/account-wake-controls.md'} <= files.keys():
        return None
    command[5] = str(Path(command[5]).with_name('account_wake.py'))
    version = command.index('--version', 6)
    del command[version:version + 2]
    return command


def process_automatic_selections(store, options, action, result_field):
    catalogue = discover_automatic_selections(store)

    def process(selection):
        project, run = selection['project'], selection['run_id']
        result = {'thread_id': selection['thread_id'], 'run_id': run}
        try:
            current = resolve(store, project, run)
            need(current['selection'] == 'bound' and current['manifest_sha256'] == selection['manifest_sha256'],
                 'run binding changed after automatic discovery')
            command = account_wake_command(current)
            if command is None:
                result[result_field] = 'unsupported_package'
            else:
                arguments = [*command, *options, action]
                if action == 'ensure-listener':
                    arguments.extend(['--expected-selection', selection['selection_id']])
                child = subprocess.run(arguments, cwd=project,
                                       stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8', timeout=60)
                if child.returncode:
                    result.update({result_field: 'command_failed', 'returncode': child.returncode})
                else:
                    response = json.loads(child.stdout)
                    need(type(response) is dict and type(response.get(result_field)) is str,
                         'invalid automatic continuation response')
                    result[result_field] = response[result_field]
                    if type(response.get('reason')) is str:
                        result['reason'] = response['reason']
        except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as error:
            result.update({result_field: 'command_unavailable', 'reason': type(error).__name__})
        return result

    selected = catalogue['selected']
    if action == 'ensure-listener' and len(selected) > 1:
        with ThreadPoolExecutor(max_workers=LISTENER_START_WORKERS) as executor:
            results = list(executor.map(process, selected))
    else:
        results = [process(selection) for selection in selected]
    return results, catalogue['rejected']


def observe_automatic_selections(store, executable):
    need(Path(executable).is_absolute() and Path(executable).is_file(),
         'automatic observation requires an explicit absolute Codex executable')
    results, rejected = process_automatic_selections(store, ['--codex', executable], 'observe', 'observation')
    return {'observations': results, 'rejected': rejected}


def start_automatic_listeners(store, server_url, token_env):
    options = ['--server-url', server_url, '--server-token-env', token_env]
    results, rejected = process_automatic_selections(store, options, 'ensure-listener', 'listener')
    return {'listeners': results, 'rejected': rejected}


def session_start_source():
    event = json.loads(sys.stdin.read(1024 * 1024 + 1))
    need(type(event) is dict, 'invalid Codex lifecycle event')
    if event.get('hook_event_name') != 'SessionStart' or event.get('source') not in {'startup', 'resume'}:
        return None
    return event['source']


def owner_hook_config(store, server_url, token_env):
    endpoint = urlsplit(server_url)
    local_host = ipaddress.ip_address(endpoint.hostname or '').is_loopback
    need(endpoint.scheme == 'ws' and local_host and endpoint.port and endpoint.path in ('', '/')
         and not any((endpoint.username, endpoint.password, endpoint.query, endpoint.fragment)),
         'shared owner requires an explicit numeric loopback WebSocket URL')
    need(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', token_env),
         'shared owner requires the name of a bearer-token environment variable')
    argv = [sys.executable, '-I', '-X', 'utf8', '-B', str(Path(__file__).resolve()),
            '--store', str(store), 'auto-resume-owner-hook', '--server-url', server_url,
            '--server-token-env', token_env]
    if os.name == 'nt':
        # Preserve literal paths through both cmd.exe and PowerShell.
        script = '& ' + ' '.join("'" + arg.replace("'", "''") + "'" for arg in argv)
        encoded = base64.b64encode((script + '\nexit $LASTEXITCODE').encode('utf-16-le')).decode('ascii')
        command = 'powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand ' + encoded
    else:
        command = shlex.join(argv)
    return {'hooks': {'SessionStart': [{
        'matcher': '^(startup|resume)$',
        'hooks': [{
            'type': 'command',
            'command': command,
            'async': True,
            'timeout': 120,
            'statusMessage': 'Checking AGWF automatic continuation',
        }],
    }]}}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    cli.add_argument('--store', default=home / 'workflow-releases' / IDENTITY)
    commands = cli.add_subparsers(dest='command', required=True)
    commands.add_parser('auto-resume-candidates', help='Discover opted-in run records without opening or resuming chats')
    commands.add_parser('auto-resume-observe-all', help='Observe quota for selected runs without resuming chats').add_argument('--codex', required=True)
    commands.add_parser('auto-resume-observe-hook', help='Observe opted-in runs on a Codex SessionStart').add_argument('--codex', required=True)
    for name in ('auto-resume-start-listeners', 'auto-resume-owner-hook', 'auto-resume-owner-hook-config'):
        command = commands.add_parser(name)
        command.add_argument('--server-url', required=True)
        command.add_argument('--server-token-env', required=True)
    for name in ('publish', 'register-existing'):
        command = commands.add_parser(name)
        command.add_argument('--package', required=True)
        command.add_argument('--receipt', required=True)
        if name == 'register-existing':
            command.add_argument('--manifest', help='Original external manifest path if the run used one')
    for name in ('resolve', 'run', 'auto-resume'):
        command = commands.add_parser(name)
        command.add_argument('--project', required=True)
        command.add_argument('--run-id', required=True)
        if name == 'run':
            command.add_argument('candidate_command', nargs=argparse.REMAINDER)
        if name == 'auto-resume':
            command.add_argument('setting', choices=('on', 'off', 'status', 'observe'))
            command.add_argument('--codex')
            command.add_argument('--socket')
            command.add_argument('--usage-input')
            command.add_argument('--server-url')
            command.add_argument('--server-token-env')
    args = cli.parse_args()
    try:
        store = local_path(args.store)
        if args.command in {'resolve', 'run', 'auto-resume'}:
            selected = resolve(store, args.project, args.run_id)
            if args.command == 'run':
                need(args.candidate_command and args.candidate_command[0] in {'workflow', 'watcher', 'coordination'},
                     'choose a workflow, watcher or coordination command')
                return subprocess.run([*selected['argv'], *args.candidate_command], check=False).returncode
            if args.command == 'auto-resume':
                need(selected['selection'] == 'bound', 'automatic resume requires an existing bound run')
                command = account_wake_command(selected)
                if command is None:
                    need(args.setting == 'status', 'this bound package predates automatic resume controls')
                    print(json.dumps({'enabled': False, 'listener': 'unsupported_package', 'run_id': args.run_id}))
                    return 0
                if args.server_url or args.server_token_env:
                    need(args.setting == 'on' and args.server_url and args.server_token_env
                         and not any((args.codex, args.socket, args.usage_input)),
                         'shared owner opt-in requires both server options without another transport')
                elif args.setting == 'observe' or (args.setting == 'on' and args.usage_input):
                    need(args.codex and Path(args.codex).is_absolute() and not args.socket,
                         'standalone account checks require an absolute Codex executable without a socket')
                else:
                    need(not args.usage_input, '--usage-input is only accepted for a standalone observation')
                    need(bool(args.codex) == bool(args.socket), 'supply both owning App Server options together')
                if args.setting == 'on':
                    remember_automatic_selection(store, args.project, args.run_id, selected['manifest_sha256'])
                if args.codex:
                    command.extend(['--codex', args.codex])
                if args.socket:
                    command.extend(['--socket', args.socket])
                if args.server_url:
                    command.extend(['--server-url', args.server_url, '--server-token-env', args.server_token_env])
                command.append(args.setting)
                if args.usage_input:
                    command.extend(['--usage-input', args.usage_input])
                return subprocess.run(command, check=False).returncode
            result = selected
        elif args.command == 'auto-resume-candidates':
            result = discover_automatic_selections(store)
        elif args.command == 'auto-resume-observe-all':
            result = observe_automatic_selections(store, args.codex)
        elif args.command == 'auto-resume-start-listeners':
            result = start_automatic_listeners(store, args.server_url, args.server_token_env)
        elif args.command == 'auto-resume-owner-hook-config':
            result = owner_hook_config(store, args.server_url, args.server_token_env)
        elif args.command in {'auto-resume-observe-hook', 'auto-resume-owner-hook'}:
            source = session_start_source()
            if source:
                if args.command == 'auto-resume-owner-hook':
                    result = start_automatic_listeners(store, args.server_url, args.server_token_env)
                    name = 'automatic-resume-last-listener-start.json'
                else:
                    result = observe_automatic_selections(store, args.codex)
                    name = 'automatic-resume-last-observation.json'
                write_atomic(store / name, dict(result, source=source, observed_at=time.time()))
            return 0
        else:
            result = publish(store, args)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
