"""Publish approved AGWF releases and resolve the package owned by a run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time


IDENTITY = 'agent-workflow-v1-1'
VERSION = '1.1'
NAMESPACE = '.agent-workflow-v1-1'
HEX = re.compile(r'[a-f0-9]{64}')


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


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    cli.add_argument('--store', default=home / 'workflow-releases' / IDENTITY)
    commands = cli.add_subparsers(dest='command', required=True)
    for name in ('publish', 'register-existing'):
        command = commands.add_parser(name)
        command.add_argument('--package', required=True)
        command.add_argument('--receipt', required=True)
        if name == 'register-existing':
            command.add_argument('--manifest', help='Original external manifest path if the run used one')
    for name in ('resolve', 'run'):
        command = commands.add_parser(name)
        command.add_argument('--project', required=True)
        command.add_argument('--run-id', required=True)
        if name == 'run':
            command.add_argument('candidate_command', nargs=argparse.REMAINDER)
    args = cli.parse_args()
    try:
        store = local_path(args.store)
        if args.command in {'resolve', 'run'}:
            selected = resolve(store, args.project, args.run_id)
            if args.command == 'run':
                need(args.candidate_command and args.candidate_command[0] in {'workflow', 'watcher', 'coordination'},
                     'choose a workflow, watcher or coordination command')
                return subprocess.run([*selected['argv'], *args.candidate_command], check=False).returncode
            result = selected
        else:
            result = publish(store, args)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
