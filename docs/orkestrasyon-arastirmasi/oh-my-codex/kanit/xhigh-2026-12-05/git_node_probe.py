"""Use the same named filesystem profile and observe Git execution in Node."""
import json, os, shutil, subprocess, sys
from pathlib import Path
harness,exe,repo,tree,output = sys.argv[1:]
sys.path.insert(0,harness)
from e00_live import Server
repo,tree = map(Path, (repo,tree))
gitdir = Path(subprocess.check_output(["git","-C",str(tree),"rev-parse","--absolute-git-dir"],text=True).strip())
q=json.dumps
paths = [tree,gitdir,repo/".git",repo/".omx"]
files = "permissions.fixture.filesystem={"+",".join(['":root"="read"',*[q(p.as_posix())+'="write"' for p in paths]])+"}"
env={k:v for k,v in os.environ.items() if not k.startswith("CODEX_") and k!="OPENAI_API_KEY"}
args=[exe,"app-server","--listen","stdio://","--disable","plugins","--disable","hooks","-c","default_permissions='fixture'","-c",files,"-c","windows.sandbox='unelevated'","-c","features.prefer_mxc=false"]
node=shutil.which("node.exe")
tests={
 "direct": ["git","rev-parse","HEAD"],
 "node_bare": [node,"-e","console.log(require('node:child_process').execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}))"],
 "node_absolute": [node,"-e","console.log(require('node:child_process').execFileSync(process.argv[1],['rev-parse','HEAD'],{encoding:'utf8'}))",r"C:\Program Files\Git\ucrt64\bin\git.exe"],
}
with subprocess.Popen(args,env=env,cwd=tree,text=True,encoding="utf-8",stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as p:
    results={}
    try:
        s=Server(p)
        s.call("initialize",{"clientInfo":{"name":"omx-node-git","version":"1"},"capabilities":{"experimentalApi":True}})
        s.send({"method":"initialized"})
        for name,argv in tests.items():
            results[name]=s.call("command/exec",{"command":argv,"cwd":str(tree),"timeoutMs":8000})
    finally:
        p.terminate()
        p.wait(8)
Path(output).write_text(json.dumps(results,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
print({k: (v["exitCode"], [line[:150] for line in v["stderr"].splitlines() if "Error:" in line][:2]) for k,v in results.items()})

