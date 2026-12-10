from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,sys.argv[1])
from fixture import Mcp, state_dir, task

_, _, binary, cli, root, result = sys.argv
binary, cli, root, result = map(Path,(binary,cli,root,result))
records = []
for mode in ("redirect", "inherit"):
    directory = root/mode
    directory.mkdir()
    (directory/"pipe-mode.txt").write_text(mode,encoding="utf-8")
    state = state_dir(root,mode+"-state",cli,timeout=1)
    with Mcp(binary,state) as mcp:
        mcp.rpc("initialize", {"protocolVersion":"2024-11-05","capabilities":{},
                              "clientInfo":{"name":"pipe-lifetime-control","version":"1"}})
        reply=mcp.tool("delegate_task",cwd=str(directory),prompt="Return 2.",agentId="codex")
        deadline=time.monotonic()+18
        while time.monotonic() < deadline:
            observed=task(mcp,reply["taskId"])
            if observed["status"] in ("completed","failed","interrupted"):
                terminal_observed=datetime.now(timezone.utc)
                break
            time.sleep(.1)
        else:
            raise TimeoutError("Task did not close")
        while not (directory/"holder-finished.txt").is_file() and time.monotonic() < deadline:
            time.sleep(.1)
    def stamp(name):
        return datetime.fromisoformat((directory/(name+".txt")).read_text().strip().replace("Z","+00:00"))
    ended=stamp("cli-finished")
    holder_ended=stamp("holder-finished")
    records.append({
        "mode":mode,"status":observed["status"],"answer":observed["answer"],
        "cli_to_task_seconds":round((terminal_observed-ended).total_seconds(),3),
        "cli_to_holder_seconds":round((holder_ended-ended).total_seconds(),3),
    })
result.write_text(json.dumps(records,indent=2)+"\n",encoding="utf-8")
print(json.dumps(records))
assert all(row["status"]=="completed" and row["answer"]=="2" for row in records)
assert records[0]["cli_to_task_seconds"] < 2
assert records[1]["cli_to_task_seconds"] > 3.7
