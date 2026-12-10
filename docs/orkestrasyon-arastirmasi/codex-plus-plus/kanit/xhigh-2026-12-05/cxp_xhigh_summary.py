"""Summarize exact Codex++ status, effort and process milestones for the reruns."""
from datetime import datetime
import json
from pathlib import Path
import sys

root=Path(sys.argv[1])
out={}
for arm in ("normal","no-plugins","two"):
    folder=root/("cxp-xhigh-"+arm)
    rows=json.loads((folder/"audit.json").read_bytes())
    trial=next(iter(rows.values()))
    trace=json.loads((folder/"process-trace.json").read_bytes())
    exe=[e for e in trace if e["event"]=="present" and e["image"].lower()=="codex.exe"]
    git=[r for r in trace if r["event"]=="present" and r["image"].lower()=="git-remote-https.exe"]
    final={}
    for name,j in trial["jobs"].items():
        settings=list(j["native"]["turns"].values())
        assert settings and all(s=={"model":"gpt-6.2-sol","effort":"xhigh"} for s in settings), (arm,name,settings)
        assert j["accepted"]
        end=datetime.fromisoformat(next(e["clock"] for e in j["native"]["events"] if e["event"]=="task_complete")).timestamp()
        final[name]={"native_settings":settings,"accepted":True,"post_native_seconds":round(j["last_product_update_ms"]/1000-end,3)}
    out[arm]={"elapsed_seconds":trial["wall_seconds"],"overlap_seconds":trial["native_turn_overlap_seconds"],"git_https_processes":len(git),"codex_processes":len(exe),"jobs":final}
value=json.dumps(out,indent=2)+"\n"
Path(sys.argv[2]).write_text(value,encoding="utf8")
print(value)

