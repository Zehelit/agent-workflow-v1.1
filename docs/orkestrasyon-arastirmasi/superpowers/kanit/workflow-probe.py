"""Drive real Superpowers helpers and native Codex dispatch with scripted decisions."""

import argparse
from hashlib import sha256
import importlib.util
import json
import re
from pathlib import Path
import subprocess
from threading import Lock
import time
from uuid import uuid4


parser = argparse.ArgumentParser()
for name in ('checkout', 'root', 'bash', 'native_fixture', 'binary'):
    parser.add_argument(name, type=Path)
opts = parser.parse_args()
checkout, root, bash, native_fixture, binary = (getattr(opts, name).resolve() for name in
                                                   ('checkout', 'root', 'bash', 'native_fixture', 'binary'))
root.mkdir(parents=True)
loader = importlib.util.spec_from_file_location('isolated_codex_fixture', native_fixture)
native = importlib.util.module_from_spec(loader)
loader.loader.exec_module(native)
scripts = checkout / 'skills/subagent-driven-development/scripts'
inline = checkout / 'skills/executing-plans/scripts'
results = {}


def digest(text):
    return sha256(text.encode()).hexdigest()


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], text=True, encoding='utf-8', errors='replace',
                          capture_output=True, check=True, timeout=12).stdout.strip()


def helper(repo, path, *args, allowed=(0,)):
    run = subprocess.run([str(bash), path.as_posix(), *(arg.as_posix() if isinstance(arg, Path) else str(arg) for arg in args)],
                         cwd=repo, text=True, encoding='utf-8', errors='replace', capture_output=True, timeout=20)
    assert run.returncode in allowed, (run.returncode, run.stdout, run.stderr)
    return run


def commit(repo, message):
    git(repo, 'add', '-A')
    git(repo, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test', '-c', 'commit.gpgsign=false', 'commit', '-qm', message)
    return git(repo, 'rev-parse', 'HEAD')


def read(path):
    return path.read_text(encoding='utf-8')


def make_plan(name, sections):
    repo = root / f'{name}-repo'
    repo.mkdir()
    git(repo, 'init', '-q', '-b', 'main')
    (repo / '.gitignore').write_text('.superpowers/\n', encoding='utf-8')
    plan = repo / (name + '.md')
    plan.write_text('## Plan fixture\n\n' + '\n\n'.join(f'### Task {i}: {title}\n{body}'
          for i, title, body in sections) + '\n', encoding='utf-8')
    base = commit(repo, 'Fixture plan baseline')
    worktree = root / f'{name}-checkout'
    git(repo, 'worktree', 'add', '-b', f'fixture/{name}', str(worktree), 'HEAD')
    return repo, worktree, worktree / plan.name, base


def brief(repo, plan, title):
    out = root / f'{plan.stem}-task-{title}.md'
    helper(repo, scripts / 'task-brief', plan, title, out)
    return read(out)


def review(repo, plan, base, head, name):
    out = root / f'{name}-review.diff'
    helper(repo, scripts / 'review-package', plan, base, head, out)
    return read(out)


class WorkflowBackend(native.Provider):
    def __init__(self, groups):
        super().__init__('fork')
        self.groups = groups
        self.index = 0
        self.active = ()
        self.outcomes = {}
        self.activity = []
        self.extra = Lock()

    @staticmethod
    def output(value):
        return {'type': 'response.output_item.done', 'item': {'type': 'message', 'id': 'msg_' + uuid4().hex,
                'role': 'assistant', 'content': [{'type': 'output_text', 'text': value}]}}

    @staticmethod
    def tool(rid, name, args):
        return {'type': 'response.output_item.done', 'item': {'type': 'function_call', 'call_id': rid + uuid4().hex[:5],
                     'namespace': 'collaboration', 'name': name, 'arguments': json.dumps(args)}}

    def outputs(self, rid, nth, is_parent, child_path):
        if not is_parent:
            target = child_path.rsplit('/', 1)[-1]
            worker = next(worker for worker in self.active if (worker.get('follow') or worker['name']) == target)
            name = worker['name']
            started = time.monotonic_ns()
            time.sleep(0.68 if worker.get('overlap') else 0.06)
            answer = worker['answer']()
            with self.extra:
                self.outcomes[name] = answer
                self.activity.append({'worker': name, 'start_ns': started, 'end_ns': time.monotonic_ns(),
                                      'reply_sha256': digest(answer), 'role': worker['role']})
            return [self.output(answer)]
        if nth == 1:
            return [self.output('parent fixture history retained')]
        if self.active and any(worker['name'] not in self.outcomes for worker in self.active):
            assert nth < 30, 'bounded native watch loop'
            return [self.tool(rid, 'wait_agent', {'timeout_ms': 10000})]
        if self.active and self.index > 0:
            for worker in self.active:
                callback = worker.get('deliver')
                if callback:
                    callback(self.outcomes[worker['name']])
        if self.index >= len(self.groups):
            self.active = ()
            return [self.output('WORKFLOW-SCRIPT-ACCEPTED')]
        self.active = self.groups[self.index]
        self.index += 1
        return [self.tool(rid, 'followup_task', {'target': '/root/' + worker['follow'], 'message': worker['brief']()})
                if worker.get('follow') else self.tool(rid, 'spawn_agent', {'task_name': worker['name'],
                     'message': worker['brief'](), 'fork_turns': 'none', 'model': native.MODEL,
                     'reasoning_effort': worker.get('effort','medium')}) for worker in self.active]


def call(name, role, brief_pay, answer, deliver=None, overlap=False, effort='medium', follow=None):
    return {'name': name, 'role': role, 'brief': brief_pay, 'answer': answer, 'deliver': deliver, 'overlap': overlap,
            'effort': effort, 'follow': follow}


def dispatch(name, groups):
    ws = root / f'{name}-native'
    ws.mkdir()
    with WorkflowBackend(groups) as provider:
        receipt = native.run(binary, ws, provider, 'dynamic')
    assert receipt['status']=='completed' and 'WORKFLOW-SCRIPT-ACCEPTED' in receipt['root']['fixture_answers']
    assert len(receipt['children']) == sum(not worker['follow'] for stage in groups for worker in stage)
    native_requests = [req for req in provider.requests if not req['session_header_is_parent']]
    assert all(not req['history_marker_present'] for req in native_requests)
    return {'receipt': receipt, 'activity': provider.activity, 'child_model_receipts': [
        {k: req[k] for k in ('model', 'reasoning', 'session_id', 'request_id', 'history_marker_present')}
        for req in native_requests], 'root_model_requests': len(provider.requests) - len(native_requests),
        'child_model_requests': len(native_requests)}


def sdd():
    repo, tree, plan, base = make_plan('dependent', [
        ('1', 'Add parser', 'TASK-ALPHA Require normalize(3) == 6. Keep private helper outside the API.'),
        ('2', 'Generate report', 'TASK-BRAVO Use the accepted parser. Write report.txt with the exact line RESULT=6.'),
    ])
    one, two = brief(tree, plan, '1'), brief(tree, plan, '2')
    assert 'TASK-ALPHA' in one and 'TASK-BRAVO' not in one and 'TASK-BRAVO' in two and 'TASK-ALPHA' not in two
    state = {'commits': {}, 'review_hashes': {}, 'acceptance_order': [], 'recoveries': []}
    def write_parser(answer):
        (tree / 'parser.py').write_text(answer, encoding='utf-8')
        state['commits']['bad'] = commit(tree, 'Task one initial candidate')
        (tree / 'README.txt').write_text('Fixture parser\n', encoding='utf-8')
        state['commits']['bad2'] = commit(tree, 'Task one documentation')
    def write_fix(answer):
        (tree / 'parser.py').write_text(answer, encoding='utf-8')
        state['commits']['fixed'] = commit(tree, 'Task one review corrections')
    def package(label, lo, hi):
        content = review(tree, plan, lo, hi, label)
        state['review_hashes'][label] = digest(content)
        return content
    def review_one():
        payload = package('first', base, state['commits']['bad2'])
        assert 'README.txt' in payload and 'parser.py' in payload
        return payload
    def defects():
        code = read(tree / 'parser.py')
        assert 'return value + 1' in code and 'def public_debug' in code
        return 'SPEC: normalize(3) must be 6. QUALITY: remove unused public_debug export.'
    def accept_one(answer):
        assert answer == 'APPROVED-A'
        scope = {}
        exec(compile(read(tree / 'parser.py'), 'parser.py', 'exec'), scope)
        assert scope['normalize'](3) == 6 and 'public_debug' not in scope
        wd = helper(tree, scripts / 'sdd-workspace', plan).stdout.strip()
        ledger = Path(wd) / 'progress.md'
        ledger.write_text(f'# SDD ledger — plan: {plan.name}\nTask 1: complete (commits {base[:7]}..{state["commits"]["fixed"][:7]}, review clean)\n', encoding='utf-8')
        recovery = subprocess.check_output([str(bash), '-c', 'test -f "$1" && cat "$1"', 'reopen', ledger.as_posix()], cwd=tree, encoding='utf-8')
        assert 'Task 1: complete' in recovery and 'Task 2: complete' not in recovery
        state['acceptance_order'].append('A-reviewed')
        state['recoveries'].append({'completed': [1], 'next': 2, 'head': git(tree, 'rev-parse', 'HEAD'), 'ledger': recovery})
    def do_two():
        assert state['acceptance_order']==['A-reviewed']
        scope = {}
        exec(compile(read(tree/'parser.py'), 'parser.py', 'exec'), scope)
        return f'RESULT={scope["normalize"](3)}\n'
    def write_two(reply):
        (tree/'report.txt').write_text(reply, encoding='utf-8')
        state['commits']['two'] = commit(tree, 'Task two report')
    def accept_two(text):
        assert text == 'APPROVED-B' and read(tree / 'report.txt')=='RESULT=6\n'
        state['acceptance_order'].append('B-reviewed')
    def final_result():
        assert state['acceptance_order']==['A-reviewed','B-reviewed']
        assert not git(tree, 'status', '--porcelain')
        return 'FINAL-CLEAN'
    p1 = 'Return one proposed parser.py. No child agents. ' + one
    state['native'] = dispatch('dependent', [
        [call('implement_a','implementer',lambda:p1,lambda:'def normalize(value):\n    return value + 1\n\ndef public_debug():\n    return 99\n',write_parser,effort='low')],
        [call('review_a','reviewer',review_one,defects)],
        [call('fix_a','fixer',lambda:'SPEC and QUALITY correction only. No child agents.',lambda:'def normalize(value):\n    return value * 2\n',write_fix,follow='implement_a')],
        [call('rereview_a','reviewer',lambda:package('followup',state['commits']['bad2'],state['commits']['fixed']),lambda:'APPROVED-A',accept_one)],
        [call('implement_b','implementer',lambda:two,do_two,write_two,effort='low')],
        [call('review_b','reviewer',lambda:package('second',state['commits']['fixed'],state['commits']['two']),lambda:'APPROVED-B',accept_two)],
        [call('final_review','final-reviewer',lambda:package('final',base,state['commits']['two']),final_result,effort='high')],
    ])
    # The product's inline helper proves independently that a failed check does not write a completion line.
    passed = helper(tree, inline/'task-done', plan, '2', state['commits']['fixed'], '--', 'bash', '-c', 'test -s report.txt')
    denied = helper(tree, inline/'task-done', plan, '3', state['commits']['two'], '--', 'bash', '-c', 'exit 17', allowed=(17,))
    ledger_path = Path(helper(tree, scripts/'sdd-workspace', plan).stdout.strip())/'progress.md'
    ledger = read(ledger_path).replace(plan.as_posix(), '<fixture>/dependent.md')
    assert 'Task 1: complete' in ledger and 'Task 2: complete' in ledger and 'Task 3: complete' not in ledger
    state['verification'] = {'pass':passed.returncode,'blocked':denied.returncode,'ledger':ledger,'branch':git(tree,'branch','--show-current'),
                             'main_untouched':not (repo/'report.txt').exists()}
    return state


def parallel():
    repo, tree, plan, base = make_plan('independent', [('1','Left','LEFT-FIX'), ('2','Right','RIGHT-FIX'),
            ('3','Shared','Touches both files and depends on both fixes.')])
    targets = {'left':'one.txt','right':'two.txt','shared':'two.txt'}
    assert targets['shared'] in {targets['left'],targets['right']}
    assignments = []
    def accept(name, reply):
        (tree/targets[name]).write_text(reply, encoding='utf-8')
        assignments.append(name)
    groups = [[call(name,'implementer',lambda ix=ix:brief(tree,plan,ix),lambda name=name:f'FIXTURE-{name}\n',
              lambda value,name=name:accept(name,value),overlap=True) for ix,name in [('1','left'),('2','right')]]]
    result = dispatch('independent', groups)
    head = commit(tree,'Integrate disjoint edits')
    files = [read(tree/targets[name]) for name in ('left','right')]
    events = result['activity']
    overlap_ns = min(row['end_ns'] for row in events)-max(row['start_ns'] for row in events)
    assert overlap_ns>0 and sorted(assignments)==['left','right'] and files==['FIXTURE-left\n','FIXTURE-right\n']
    result.update(overlap_ms=overlap_ns/1e6,integrated_files=git(tree,'diff','--name-only',base,head).splitlines(),
                  conflict_control='shared input deliberately not dispatched by fixture controller')
    return result


def batch(single):
    count = 1 if single else 3
    name = 'same-shape-batch' if single else 'same-shape-separate'
    repo, tree, plan, base = make_plan(name, [(str(i),'Small constant update',f'Update fixture constant {i}.') for i in range(1,4)])
    parts = [tuple(range(1,4))] if single else [(i,) for i in range(1,4)]
    stages = []
    headers = {}
    for i, part in enumerate(parts,1):
        def apply(reply, i=i, part=part):
            for index in part:
                (tree/f'constant{index}.txt').write_text(reply, encoding='utf-8')
            headers[i]=commit(tree,f'Constant fixture pass {i}')
        stages.extend([[call(f'implementation_{i}','implementer',lambda part=part:'\n'.join(brief(tree,plan,str(k)) for k in part),lambda:'CONSTANT=8\n',apply)],
                       [call(f'check_{i}','reviewer',lambda i=i:review(tree,plan,base if i==1 else headers[i-1],headers[i],f'{name}-{i}'),lambda:'BATCH-ACCEPTED')]])
    r = dispatch(name, stages)
    payload = [read(tree/f'constant{i}.txt') for i in range(1,4)]
    assert payload == ['CONSTANT=8\n']*3
    r.update(implementer_count=count,review_count=count,output_sha256=digest(''.join(payload)))
    return r


try:
    for name, go in [('dependent',sdd),('parallel',parallel),('grouped',lambda:batch(True)),('separate',lambda:batch(False))]:
        results[name]=go()
        print(name, 'accepted', flush=True)
finally:
    artifact = json.dumps(results,ensure_ascii=False,indent=2)
    artifact = artifact.replace(str(root).replace('\\','\\\\'),'<fixture>').replace(root.as_posix(),'<fixture>')
    (root/'observations.json').write_text(artifact+'\n',encoding='utf-8')
