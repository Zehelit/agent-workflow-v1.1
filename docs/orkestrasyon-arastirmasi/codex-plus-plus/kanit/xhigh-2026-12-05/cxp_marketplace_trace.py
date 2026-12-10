"""Trace Git in real Codex startup and plugin inventory without starting a model turn."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
import tomllib

common,binary,out=map(Path,sys.argv[1:4])
sys.path.insert(0,str(common))
from e00_live import Server

def utc():
    return datetime.now(timezone.utc).isoformat()

def trace(path,sources):
    if not path.is_file():
        return []
    events=[]
    for line in path.read_text(encoding="utf-8",errors="replace").splitlines():
        try:
            raw=json.loads(line)
        except ValueError:
            continue
        command=raw.get("argv") or []
        text=" ".join(command).casefold()
        matching=sorted(alias for alias,url in sources.items() if url.casefold() in text)
        category=next((name for name in ("remote-https","ls-remote","fetch","clone","checkout","status","rev-parse")
                       if any(item==name or item.endswith("git-"+name) for item in command)),None)
        if raw.get("event") in {"start","child_start","child_exit","exit"}:
            events.append({k:raw[k] for k in ("time","sid","event","child_id","code","t_rel") if k in raw}
                          | {"operation":category,"git_marketplaces":matching})
    return events

home=Path(os.environ.get("CODEX_HOME") or Path.home()/".codex")
config=tomllib.loads((home/"config.toml").read_text(encoding="utf-8-sig"))
sources={key:value["source"].removesuffix(".git") for key,value in config.get("marketplaces",{}).items()
         if value.get("source_type")=="git" and value.get("source","").startswith("https://github.com/")}
sources["openai-curated-plugins"]="https://github.com/openai/plugins"
records=[]
for mode in sys.argv[4:] or ("plugins-default","plugins-disabled"):
    with TemporaryDirectory(prefix="cxp-plugin-trace-",ignore_cleanup_errors=True) as tmp:
        work=Path(tmp)
        trace_file=work/"trace2.jsonl"
        subprocess.run(["git","init","-q",str(work)],check=True,capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        env=dict(os.environ,GIT_TRACE2_EVENT=str(trace_file),GIT_TERMINAL_PROMPT="0")
        opts=[str(binary),"app-server","--listen","stdio://","--disable","hooks"]
        if mode=="plugins-disabled":
            opts.extend(["--disable","plugins"])
        row={"arm":mode,"started":utc(),"model_turns":0}
        with (work/"server.stderr").open("w",encoding="utf-8") as stderr:
            process=subprocess.Popen(opts,cwd=work,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr,
                                     text=True,encoding="utf-8",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            rpc=Server(process)
            try:
                rpc.call("initialize",{"clientInfo":{"name":"cxp-marketplace-control","version":"1"},"capabilities":{"experimentalApi":True}})
                rpc.send({"method":"initialized"})
                row["thread_start_at"]=utc()
                result=rpc.call("thread/start",{"cwd":str(work),"model":"gpt-6.2-sol","approvalPolicy":"never",
                                                 "sandbox":"read-only","config":{"model_reasoning_effort":"xhigh"}})
                row["thread_opened"]=bool(result["thread"]["id"])
                sleep(6)
                row["plugin_list_at"]=utc()
                data=rpc.call("plugin/list",{"cwds":[str(work)],"marketplaceKinds":["local"],"forceRefetch":False})
                row["marketplace_count"]=len(data.get("marketplaces",[]))
                sleep(8)
            except (RuntimeError,TimeoutError,KeyError) as error:
                row["error_type"]=type(error).__name__
                row["error"]=str(error)[:250]
            finally:
                process.stdin.close()
                try:
                    row["exit"]=process.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    row["exit"]=process.wait(timeout=5)
        row["git_events"]=trace(trace_file,sources)
        records.append(row)
        out.write_text(json.dumps(records,indent=2)+"\n",encoding="utf-8")
        print(mode, row.get("thread_opened"), row.get("marketplace_count"), len(row["git_events"]),
              sorted({key for event in row["git_events"] for key in event["git_marketplaces"]}),flush=True)
