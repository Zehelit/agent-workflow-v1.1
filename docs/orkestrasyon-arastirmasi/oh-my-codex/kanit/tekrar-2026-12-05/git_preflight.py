import importlib.util, json, os, subprocess, sys
from pathlib import Path
base=Path(sys.argv[1])
codex=sys.argv[2]
e00=Path('C:/Users/Doruk/Desktop/agent-workflow/docs/orkestrasyon-arastirmasi/openai-codex/kanit/e00_live.py')
spec=importlib.util.spec_from_file_location('e00',e00)
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
base.mkdir()
repo=base/'repo'
tree=base/'worker'
repo.mkdir()
def git(cwd,*args):
    return subprocess.check_output(['git','-C',str(cwd),*args],text=True).strip()
git(repo,'init','-q')
git(repo,'-c','user.email=test@example.invalid','-c','user.name=Fixture','commit','--allow-empty','-qm','seed')
git(repo,'worktree','add','--detach',str(tree))
gitdir=Path(git(tree,'rev-parse','--absolute-git-dir'))
created=tree/'validation.py'
created.write_text('def count_positive(values):\n    return sum(v > 0 for v in values)\n')
q=lambda s: json.dumps(s)
def control(name, conf, extra):
    opts=[codex,'app-server','--listen','stdio://','--disable','hooks','--disable','plugins','-c','mcp_servers={}',*sys.argv[3:],*conf]
    with (base/(name+'.stderr')).open('w',encoding='utf-8') as f:
        proc=subprocess.Popen(opts,cwd=tree,stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=f,text=True,encoding='utf-8')
        try:
            server=mod.Server(proc)
            server.call('initialize', {'clientInfo':{'name':'isolated-git-preflight','version':'1'}, 'capabilities':{'experimentalApi':True}})
            server.send({'method':'initialized'})
            response=server.call('command/exec',{'command':['git','add','--','validation.py'],'cwd':str(tree),'timeoutMs':10000,**extra})
            return response
        except BaseException as exc:
            return {'error':type(exc).__name__+': '+str(exc)[:550]}
        finally:
            proc.terminate()
            proc.wait(timeout=10)
rows={}
rows['workspace_write']=control('workspace',[],{'sandboxPolicy':{'type':'workspaceWrite','writableRoots':[str(gitdir)],'networkAccess':False,'excludeTmpdirEnvVar':True,'excludeSlashTmp':True}})
if git(tree,'diff','--cached','--name-only'):
    git(tree,'reset','--','validation.py')
profile=f'permissions.fixture.filesystem={{":root"="read",{q(tree.as_posix())}="write",{q(gitdir.as_posix())}="write",{q((repo/".git").as_posix())}="write"}}'
rows['named']=control('named',['-c','default_permissions="fixture"','-c',profile],{})
rows['staged']=git(tree,'diff','--cached','--name-only')
print(json.dumps(rows,indent=2))
(base/'preflight.json').write_text(json.dumps(rows,indent=2)+'\n')

