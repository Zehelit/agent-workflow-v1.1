"""Watch Orca worker delivery from the first prompt without a follow-up."""
import json
from pathlib import Path
import subprocess
import sys
import time

harness,portable,work,model,effort=sys.argv[1:]
sys.path.insert(0,harness)
import live_worker_probe as live
ORIG=live.Probe.call

class NaturalProbe(live.Probe):
    def call(self,label,*args,**kwargs):
        if label.startswith("start-"):
            wait_index=args.index("--timeout-ms")+1
            args=(*args[:wait_index],"65000",*args[wait_index+1:])
            kwargs["timeout"]=110
        if label in {"task-validation","task-pricing"}:
            spec=args.index("--spec")+1
            run=args[args.index("--run")+1]
            exe=f'& "{self.cli[0]}" "{self.cli[1]}"'
            extra=(f" Before your FINAL assistant reply, deliver the task with worker_done using "
                   f"the task ID and dispatch ID in the Orca dispatch preamble. Use PowerShell "
                   f"{exe} orchestration send --run {run} --to run:{run} --type worker_done "
                   f"--task-id <task from preamble> --dispatch-id <dispatch from preamble> "
                   f"--outcome succeeded --subject 'Fixture accepted' --body 'File written and checked' "
                   f"--json\nDo not provide --from: "
                   f"the terminal already has the correct identity. If the same local worker_done command is blocked by EPERM, ask approval for one retry of that exact command, using the tool permission flow. Do not run any other external command. Return the actual tool result.")
            args=(*args[:spec],args[spec]+extra,*args[spec+1:])
        if label=="coordinator-close":
            time.sleep(12)
        result=ORIG(self,label,*args,**kwargs)
        if label=="tasks-final":
            proof=json.loads((self.root/"fixture-acceptance.json").read_bytes())
            if len(proof)!=2 or not all(p["passed"] for p in proof.values()):
                return result
            deadline=time.monotonic()+155
            latest=result
            while True:
                tasks=self.inspect(latest)["tasks"]
                rows=[{"id":t["id"],"status":t["status"]} for t in tasks]
                if sum(task["status"]=="completed" for task in rows)>=2 or time.monotonic()>=deadline:
                    live.write(self.root/"natural-delivery.json",rows)
                    break
                time.sleep(5)
                latest=ORIG(self,f"settle-await-{int(deadline-time.monotonic())}",*args,**kwargs)
        return result
live.Probe=NaturalProbe
sys.argv=[__file__,"--portable",portable,"--work",work,"--model",model,"--effort",effort]
live.main()

