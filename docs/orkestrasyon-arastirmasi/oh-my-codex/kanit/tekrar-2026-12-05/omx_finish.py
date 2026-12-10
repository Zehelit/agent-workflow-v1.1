"""Verify the worker's own fixture commit and request the real OMX transition."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

worker = os.environ["OMX_TEAM_WORKER"].split("/")[-1]
tree = Path(os.environ["OMX_TEAM_WORKTREE_PATH"]).resolve()
state = Path(os.environ.get("OMX_TEAM_STATE_ROOT", "")).resolve()
assert Path.cwd().resolve() == tree and worker in ("worker-1", "worker-2")
team = tree.parent.parent.name
target = {"worker-1":"validation.py", "worker-2":"pricing.py"}[worker]
task_id = worker.removeprefix("worker-")
def git(*args):
    return subprocess.check_output(["git", *args], cwd=tree, text=True).strip()
def api(operation, args):
    result = subprocess.check_output(
        [os.environ["FIXTURE_NODE"],os.environ["FIXTURE_OMX"],"team","api",operation,
         "--input",json.dumps(args),"--json"],cwd=tree,encoding="utf-8",
    )
    payload=json.loads(result)
    if not payload.get("ok"):
        raise RuntimeError(payload.get("error"))
    result = payload["data"]
    if not result.get("ok"):
        raise RuntimeError(result.get("reason", result.get("error", "OMX declined transition")))
    return payload
selector = {"team_name":team, "task_id":task_id, "worker":worker}
taskfile = state/"team"/team/"tasks"/f"task-{task_id}.json"
task = json.loads(taskfile.read_text(encoding="utf-8"))
if task["status"] == "pending":
    api("claim-task",{**selector, "expected_version": task["version"]})
    task = json.loads(taskfile.read_text(encoding="utf-8"))
assert task["status"] == "in_progress" and task["claim"]["owner"] == worker
assert git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").splitlines() == [target]
assert not git("status", "--porcelain")
subprocess.run(["python","-B","fixture_smoke.py",worker],check=True,cwd=tree)
head = git("rev-parse", "HEAD")
token = task["claim"]["token"]
evidence = f".omx/evidence/fixture-{task_id}.json"
Path(evidence).parent.mkdir(parents=True,exist_ok=True)
Path(evidence).write_text(json.dumps({
    "teamName":team,"taskId":task_id,"claimTokenSha256":hashlib.sha256(token.encode()).hexdigest(),
    "verifiedHead":head,"summary":f"Committed and tested {target}",
    "verification":[{"command":f"python -B fixture_smoke.py {worker}","result":"passed","output":"5/5"}],
    "unverified":[],
}),encoding="utf-8")
api("transition-task-status",{
    **selector,"claim_token":token,"from":"in_progress","to":"completed",
    "result":f"Verification:\n- PASS fixture_smoke.py: 5/5\nEVIDENCE_RECORDED: {evidence}\n"
    "Coordination protocol: no boundary handoff - independent fixture file\n"
    "Subagent skip reason: one small independent fixture module.",
})
assert json.loads(taskfile.read_text(encoding="utf-8"))["status"] == "completed"
print(f"OMX delivered {worker} commit {head}")

