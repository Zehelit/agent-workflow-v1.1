"""Run release-management checks against the selected package in a disposable store."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def call(script, *args):
    result = subprocess.run(
        [sys.executable, '-X', 'utf8', '-B', str(script), *map(str, args)],
        capture_output=True, encoding='utf-8', timeout=25,
    )
    return dict(exit=result.returncode, stdout=result.stdout.strip(), stderr=result.stderr.strip())


def obj(result):
    assert result['exit'] == 0, result
    return json.loads(result['stdout'])


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(selector, workspace):
    router = selector / 'scripts/route.py'
    selected = obj(call(router, 'resolve', '--project', workspace, '--run-id', 'full-audit-readonly'))
    pkg = Path(selected['skill']).parent
    pin = selected['manifest_sha256']
    manifest = json.loads((pkg / 'manifest.json').read_bytes())
    assert sha(pkg / 'manifest.json') == pin
    assert all(sha(pkg / name) == digest for name, digest in manifest['files'].items())
    evidence = {'manifest': pin, 'selector_sha256': sha(router), 'verified_payload': len(manifest['files'])}
    with tempfile.TemporaryDirectory(prefix='agwf-audit-selector-') as tmp:
        base = Path(tmp)
        store, project = base / 'store', base / 'project'
        first, second = base / 'first' / pkg.name, base / 'second' / pkg.name
        project.mkdir()
        shutil.copytree(pkg, first, ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(pkg, second, ignore=shutil.ignore_patterns('__pycache__'))

        def receipt(package, marker=None):
            doc = json.loads((package / 'manifest.json').read_bytes())
            if marker:
                skill = package / 'SKILL.md'
                skill.write_bytes(skill.read_bytes() + b'\nRelease selection control fixture.\n')
                doc['files']['SKILL.md'] = sha(skill)
                (package / 'manifest.json').write_text(json.dumps(doc), encoding='utf-8')
            record = package.parent / 'receipt.json'
            record.write_text(json.dumps({
                'identity': doc['identity'], 'version': doc['version'],
                'manifest_sha256': sha(package / 'manifest.json'),
            }), encoding='utf-8')
            return record

        def route(*args):
            return call(router, '--store', store, *args)

        def select(command, identity, *args):
            return route(command, '--project', project, '--run-id', identity, *args)

        ready = ['publish', '--package', first, '--receipt', receipt(first)]
        initial = obj(route(*ready))
        assert initial['manifest_sha256'] == pin
        assert obj(route(*ready)) == initial
        obj(select('run', 'older', 'workflow', 'validate'))
        binding = project / '.agent-workflow-v1-1/runs/older/run-binding.json'
        old_binding = sha(binding)
        promoted = obj(route('publish', '--package', second, '--receipt', receipt(second, True)))
        assert promoted['manifest_sha256'] != pin
        older, newer = obj(select('resolve', 'older')), obj(select('resolve', 'newer'))
        assert (older['selection'], older['manifest_sha256']) == ('bound', pin)
        assert (newer['selection'], newer['manifest_sha256']) == ('current', promoted['manifest_sha256'])
        assert sha(binding) == old_binding
        obj(route(*ready))
        assert obj(select('resolve', 'another'))['manifest_sha256'] == pin
        evidence['publish'] = 'first publish, repeated publish, promotion, historical binding and rollback passed'

        scratch = project / '.agent-workflow-v1-1/runs/incomplete'
        scratch.mkdir()
        (scratch / 'note.txt').write_text('operational residue', encoding='utf-8')
        incomplete = select('resolve', 'incomplete')
        assert incomplete['exit'] == 2 and 'missing or oversized release record' in incomplete['stderr']
        evidence['incomplete_namespace'] = incomplete['stderr']

        lock = store / 'publish.lock'
        lock.write_text('test interruption marker\n', encoding='utf-8')
        busy = route(*ready)
        assert busy['exit'] == 2 and lock.exists()
        assert obj(select('resolve', 'another'))['manifest_sha256'] == pin
        evidence['publication_lock'] = 'blocked publisher, retained lock, unaffected reads'

        first_install = Path(older['skill']).parent
        self_publish = route('publish', '--package', first_install, '--receipt', receipt(first))
        assert self_publish['exit'] == 2 and 'publish.lock' in self_publish['stderr']
        lock.unlink()
        self_publish = route('publish', '--package', first_install, '--receipt', receipt(first))
        assert self_publish['exit'] == 2 and 'overlap' in self_publish['stderr']
        evidence['republish_from_installed_path'] = self_publish['stderr']

        before = obj(select('resolve', 'status-new'))
        status = obj(select('run', 'status-new', 'workflow', 'status'))
        after = obj(select('resolve', 'status-new'))
        assert before['selection'] == 'current' and after['selection'] == 'bound' and status['status'] == 'inactive'
        evidence['status_binds_new_run'] = dict(before=before['selection'], status=status['status'], after=after['selection'])

        (store / 'approved' / (older['release_id'] + '.json')).unlink()
        no_mapping = select('resolve', 'older')
        assert no_mapping['exit'] == 2 and 'not registered' in no_mapping['stderr']
        assert sha(binding) == old_binding
        evidence['no_mapping'] = no_mapping['stderr']

    links = []
    for document in sorted([*selector.rglob('*.md'), *pkg.rglob('*.md')]):
        for line, excerpt in enumerate(document.read_text(encoding='utf-8-sig').splitlines(), 1):
            for destination in re.findall(r'\]\(([^)\s]+)\)', excerpt):
                if '://' in destination or destination.startswith('#'):
                    continue
                destination = destination.split('#', 1)[0]
                if destination and not (document.parent / destination).exists():
                    root = selector if document.is_relative_to(selector) else pkg
                    links.append({'file': document.relative_to(root).as_posix(), 'line': line, 'target': destination})
    evidence['broken_relative_file_links'] = links
    return evidence


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selector', type=Path, default=Path.home() / '.codex/skills/agent-workflow-current')
    parser.add_argument('--workspace', type=Path, default=Path.cwd())
    args = parser.parse_args()
    print(json.dumps(run(args.selector, args.workspace), ensure_ascii=False, indent=2))

