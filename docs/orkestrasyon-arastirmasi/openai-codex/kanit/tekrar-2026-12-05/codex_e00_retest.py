"""Repeat the native E00 cancellation and inspect a known intermediate message."""
import json
from pathlib import Path
import sys

harness,codex,work = sys.argv[1:]
sys.path.insert(0,harness)
import e00_live as run

CUT = run.rollout_subset
def checked_subset(source, dest):
    CUT(source,dest)
    notes=[]
    for number, line in enumerate(Path(source).read_bytes().splitlines(),1):
        row = json.loads(line)
        p = row["payload"]
        name = p.get("name","")
        if row["type"] != "response_item" or name.split("__")[-1].split(".")[-1] != "send_message":
            continue
        raw=p.get("arguments",p.get("input"))
        try:
            fields = json.loads(raw) if isinstance(raw,str) else raw
        except ValueError:
            fields=None
        actual = {k:v for k,v in fields.items() if k in {"message","text","content","target","recipient","agent_path","to"}} if isinstance(fields,dict) else {}
        notes.append({
            "source_line":number, "type":p["type"], "call_id":p.get("call_id"),
            "argument_fields": sorted(fields) if isinstance(fields,dict) else [],
            "known_marker_in_payload":any(v=="E00_MILESTONE" for v in actual.values()),
            "root_target":any(v=="/root" for v in actual.values()),
        })
    run.save(dest.with_name(dest.stem+"-known-message.json"),notes)

run.rollout_subset=checked_subset
sys.argv=[__file__,"--binary",codex,"--work",work,"--arm","cancel","--arm","team"]
run.main()

