"""Correlate one T3 Code live fixture with its exact native parent and child turns."""
import argparse
from pathlib import Path
import json
import sqlite3

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("fixture",type=Path)
parser.add_argument("--arm",choices=("blocking","background"),required=True)
parser.add_argument("--day",required=True)
parser.add_argument("--out",type=Path,required=True)
args=parser.parse_args()
root=args.fixture.resolve()
rollouts=Path.home()/".codex/sessions"/args.day
db=root/"t3/userdata/statev2.sqlite"
client=json.loads((root/(args.arm+".json")).read_bytes())
with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as connection:
    def get(table, thread=None):
        sql="select thread_id,payload_json from orchestration_v2_projection_"+table
        items=connection.execute(sql) if thread is None else connection.execute(sql+" where thread_id=?",(thread,))
        return [(tid,json.loads(data)) for tid,data in items]
    parent=client.get("value",{}).get("threadId")
    if not parent:
        parent,=set(tid for tid,child in get("subagents") if child.get("completionWake")==("always" if args.arm=="background" else "settled_only"))
    _,child=get("subagents",parent)[0]
    audit={"client":client,"child_status":child["status"],"completion_wake":child["completionWake"],
           "delivery":child["completionDelivery"],"roles":{}}
    for role,tid in (("parent",parent),("child",child["childThreadId"])):
        _,thread=get("provider_threads",tid)[0]
        native=thread["nativeThreadRef"]["nativeId"]
        source,=rollouts.glob(f"rollout-*-{native}.jsonl")
        model_turns={item["nativeTurnRef"]["nativeId"]:item for _,item in get("provider_turns",tid)
                     if item.get("nativeTurnRef")}
        turns={}; responses={}
        for line in source.read_bytes().splitlines():
            row=json.loads(line);p=row["payload"]; typ=row["type"]; nid=p.get("turn_id")
            if typ=="turn_context" and nid in model_turns:
                turns[nid]={"model":p.get("model"),"effort":p.get("effort")}
            if typ=="event_msg" and p.get("type")=="task_complete" and nid in model_turns:
                turns.setdefault(nid,{})["terminal"]=p.get("type")
                turns[nid]["answer"]=p.get("last_agent_message")
            if typ=="token_usage_record" and nid in model_turns:
                k=p["response_id"]
                record={"turn_id":nid,"usage":p["usage"]}
                assert responses.setdefault(k,record)==record
        runs=sorted((run for _,run in get("runs",tid)),key=lambda x:x["ordinal"])
        record={"native_thread_id":native,"native_turns":turns,"responses":responses,
                "t3_runs":[{k:run.get(k) for k in ("id","ordinal","status","modelSelection")} for run in runs]}
        audit["roles"][role]=record
args.out.write_text(json.dumps(audit,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
for role,r in audit["roles"].items(): print(role,r["native_turns"],[(x["ordinal"],x["status"]) for x in r["t3_runs"]])
print(audit["child_status"],audit["delivery"])

