"""Verify native Codex discovers the pinned Superpowers skills in a disposable repo."""

from hashlib import sha256
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
from threading import Thread

checkout, binary, root = (Path(x).resolve() for x in sys.argv[1:])
root.mkdir(parents=True)
home, repo = root/'codex-home', root/'repo'
home.mkdir()
repo.mkdir()
subprocess.run(['git','init','-q',str(repo)], check=True, timeout=7)
staging = repo/'.agents'/'skills'
shutil.copytree(checkout/'skills', staging)
env = {k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','COMSPEC','TMP','TEMP','SYSTEMDRIVE','PATHEXT'}}
env.update(CODEX_HOME=str(home), HOME=str(root), USERPROFILE=str(root))
requests = queue.Queue()
selected = ['subagent-driven-development','dispatching-parallel-agents','executing-plans','using-git-worktrees','finishing-a-development-branch']
with (root/'stderr.log').open('w') as stderr:
    proc = subprocess.Popen([str(binary),'--listen','stdio://','-c','features.plugins=false','-c','features.hooks=false'],
        cwd=repo, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr, encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
    def read():
        for line in proc.stdout:
            requests.put(json.loads(line))
    def send(payload):
        proc.stdin.write(json.dumps(payload)+'\n')
        proc.stdin.flush()
    def rpc(i,method,params):
        send({'id':i,'method':method,'params':params})
        while True:
            message=requests.get(timeout=15)
            if message.get('id')==i:
                return message['result']
    Thread(target=read,daemon=True).start()
    try:
        rpc(1,'initialize',{'clientInfo':{'name':'superpowers-research','version':'1.0'},'capabilities':{'experimentalApi':True}})
        send({'method':'initialized'})
        inventory=rpc(2,'skills/list',{'cwds':[str(repo)],'forceReload':True})
        skills=[s for entry in inventory['data'] for s in entry['skills'] if s['name'] in selected]
        assert set(selected)=={s['name'] for s in skills}, skills
        digests=[]
        for skill in skills:
            path=Path(skill['path'])
            name=skill['name']
            assert path.is_relative_to(staging)
            digest=sha256(path.read_bytes()).hexdigest()
            assert digest==sha256((checkout/'skills'/name/'SKILL.md').read_bytes()).hexdigest()
            digests.append({'name':name,'scope':skill.get('scope'),'sha256':digest})
        (root/'skills-observations.json').write_text(json.dumps({'discoveries':digests,'model_requests':0,'version':json.loads((checkout/'package.json').read_text())['version']},indent=2)+'\n',encoding='utf-8')
        print(f'{len(digests)} native skill discoveries with matching bytes')
    finally:
        proc.terminate()
        proc.wait(timeout=6)
