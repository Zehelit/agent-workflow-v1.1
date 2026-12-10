"""Read the exact model option advertised by each Codex binary; no model turn."""
import json, os, subprocess, sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from e00_live import Server
result={}
for label,exe in zip(("standalone","desktop"),sys.argv[3:],strict=True):
    env={k:v for k,v in os.environ.items() if not k.startswith("CODEX_") and k!="OPENAI_API_KEY"}
    cmd=[exe,"app-server","--listen","stdio://","--disable","plugins","--disable","hooks","-c","mcp_servers={}"]
    with subprocess.Popen(cmd,env=env,text=True,encoding="utf8",stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as p:
        try:
            s=Server(p)
            s.call("initialize",{"clientInfo":{"name":"pinned-model-preflight","version":"1"},"capabilities":{"experimentalApi":True}})
            s.send({"method":"initialized"})
            rows=s.call("model/list",{"includeHidden":True,"limit":100})["data"]
            result[label]={"version":subprocess.check_output([exe,"--version"],env=env,text=True).strip(),"target":[{"model":r.get("model") or r.get("id"),"efforts":[e["reasoningEffort"] for e in r.get("supportedReasoningEfforts",[])]} for r in rows if r.get("model")=="gpt-6.2-sol" or r.get("id")=="gpt-6.2-sol"]}
        finally:
            p.terminate()
            p.wait(8)
text=json.dumps(result,indent=2)+"\n"
Path(sys.argv[2]).write_text(text,encoding="utf8")
print(text)

