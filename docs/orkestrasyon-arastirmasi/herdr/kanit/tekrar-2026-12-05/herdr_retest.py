"""Recheck Herdr's raw terminal input and give bracketed paste time to settle."""
import json
from pathlib import Path
import sys
import time

harness,herdr,work,model,effort,*rest = sys.argv[1:]
sys.path.insert(0,harness)
import live_codex_resume as live

original=live.launch
mode=rest[0] if rest else "raw"
codex=rest[1] if len(rest)>1 else None
activity=[]
def call(args,env,root,**kwargs):
    if len(args)<7 or args[3:5]!=["agent","prompt"]:
        return original(args,env,root,**kwargs)
    prefix=args[:3]
    pane,prompt=args[5:7]
    trace={}
    if mode=="raw":
        pasted=original([*prefix,"pane","send-text",pane,prompt],env,root,**kwargs)
        trace["paste_exit"]=pasted.returncode
        if pasted.returncode:
            activity.append(trace)
            return pasted
        def prompt_visible():
            screen=original([*prefix,"pane","read",pane,"--source","recent","--lines","15"],env,root,**kwargs)
            return prompt.split(" followed by")[0] in screen.stdout
        trace["draft_seen"]=bool(live.wait(prompt_visible,6))
        # Codex's TUI may still group the final input with the paste.
        time.sleep(2.0)
        sent=original([*prefix,"pane","send-keys",pane,"Enter"],env,root,**kwargs)
    else:
        deadline=time.monotonic()+20
        trace["attempts"]=[]
        while True:
            sent=original(args,env,root,**kwargs)
            trace["attempts"].append({"exit":sent.returncode,"not_ready":"agent_not_ready" in sent.stdout+sent.stderr})
            if not sent.returncode or time.monotonic()>deadline or not trace["attempts"][-1]["not_ready"]:
                break
            time.sleep(1)
    trace["submit_exit"]=sent.returncode
    activity.append(trace)
    return sent
live.launch=call
sys.argv=[__file__,"--herdr",herdr,"--work",work,"--model",model,"--effort",effort]
if codex:
    sys.argv += ["--local-codex",codex]
try:
    live.main()
finally:
    p=Path(work)
    if p.exists():
        (p/"input-retry.json").write_text(json.dumps({"mode":mode,"activity":activity},indent=2)+"\n",encoding="utf-8")

