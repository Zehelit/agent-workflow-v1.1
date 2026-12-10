"""Retry the Orca fixture while preserving proof of a stalled terminal submission."""
import json
from pathlib import Path
import sys

harness, approved_driver, portable, work=sys.argv[1:]
sys.path.insert(0,harness)
driver=Path(approved_driver).read_text(encoding="utf-8")
before_entry, _ = driver.split("live.Probe=NaturalProbe",1)
sys.argv=[__file__,harness,portable,work,"gpt-6.2-sol","xhigh"]
scope={}
exec(compile(before_entry,approved_driver,"exec"),scope)
live=scope["live"]
Base=scope["NaturalProbe"]
original=scope["ORIG"]

class Retest(Base):
    def __init__(self,*args):
        super().__init__(*args)
        self.file_wait_seconds=175
    def call(self,label,*args,**kwargs):
        receipt=super().call(label,*args,**kwargs)
        result=receipt.get("result",{})
        if label.startswith("start-") and result.get("stage")=="turn_start_unobserved":
            agent=next((x for x in result.get("residualResources",[]) if x.get("kind")=="terminal" and x.get("role")=="agent"),None)
            if not agent:
                return receipt
            terminal=agent["id"]
            screen=original(self,"draft-"+label,"terminal","read","--terminal",terminal,"--screen","--limit","7")
            draft=(screen.get("result",{}).get("terminal",{}).get("draft") or "")
            if "You are a dispatched worker" in draft and "Pasted Content" in draft:
                original(self,"submit-"+label,"terminal","send","--terminal",terminal,"--text","\r")
        return receipt

live.Probe=Retest
sys.argv=[__file__,"--portable",portable,"--work",work,"--model","gpt-6.2-sol","--effort","xhigh"]
live.main()

