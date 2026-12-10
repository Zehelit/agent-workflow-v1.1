"""Reconcile Orca test fixture outcomes against exact native worktree sessions."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess


def records(home, worktrees, day="2026/12/03"):
    sources = {p: [] for p in worktrees}
    for file in (home / "sessions" / day).glob("rollout-*.jsonl"):
        with file.open(encoding="utf-8") as stream:
            try:
                meta = json.loads(stream.readline())["payload"]
                cwd = Path(meta.get("cwd", "")).resolve()
            except (ValueError, KeyError):
                continue
            if cwd not in sources:
                continue
            turns, events, responses = {}, [], {}
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                p = row["payload"]
                if row["type"] == "turn_context":
                    turns[p["turn_id"]] = {k: p.get(k) for k in ("model", "effort")}
                elif row["type"] == "event_msg" and p.get("type") in {"task_started", "task_complete", "turn_aborted"}:
                    events.append({"utc": row["timestamp"], "type": p["type"], "turn_id": p.get("turn_id")})
                elif row["type"] == "token_usage_record":
                    value = {"utc": row["timestamp"], "turn_id": p["turn_id"], "usage": p["usage"]}
                    assert responses.get(p["response_id"], value) == value
                    responses[p["response_id"]] = value
            assert all(r["turn_id"] in turns for r in responses.values())
            sources[cwd].append({"thread_id": meta["id"], "version": meta.get("cli_version"),
                                 "model_provider": meta.get("model_provider"), "turns": turns,
                                 "events": events, "responses": responses})
    return sources


def report(root, day="2026/12/03"):
    repo = root / "repo"
    if not (repo / ".git").exists():
        repo = root / ("fixture-" + root.name)
    listing = subprocess.check_output(["git", "-C", str(repo), "worktree", "list", "--porcelain"], text=True)
    trees = [Path(line.removeprefix("worktree ")).resolve() for line in listing.splitlines() if line.startswith("worktree ")]
    trees = [p for p in trees if p != repo.resolve()]
    sources = records(Path.home() / ".codex", trees, day)
    accepted = json.loads((root / "fixture-acceptance.json").read_bytes())
    by_name = {p.name: p for p in trees}
    native = {name: sources[by_name[data["worktree"]]] for name, data in accepted.items()}
    receipts = {}
    for f in sorted(root.glob("*.json")):
        if not f.stem.startswith(("start-", "tasks-", "workers-", "wrong-pane", "accepted-", "coordinator-as-", "followup-", "settle-await-")):
            continue
        raw = json.loads(f.read_bytes())
        obj = raw.get("response", {})
        body = obj.get("result", {}) or {}
        receipt = {"exit": raw.get("exit"), "ok": obj.get("ok"), "seconds": raw.get("seconds"),
                   "error": obj.get("error")}
        for field in ("state", "stage", "dispatchId", "taskId", "turnStart", "mode"):
            if field in body:
                receipt[field] = body[field]
        for field in ("tasks", "workers"):
            if field in body:
                receipt[field] = [{k: row.get(k) for k in ("id", "title", "taskId", "dispatchId", "status", "workerState", "dispatchStatus", "agentTerminalHandle", "terminalState") if k in row} for row in body[field]]
        receipts[f.stem] = receipt
    intervals = []
    for threads in native.values():
        if len(threads) != 1:
            continue
        t = threads[0]
        started = next((e for e in t["events"] if e["type"] == "task_started"), None)
        if not started:
            continue
        finish = next((e["utc"] for e in t["events"] if e["type"] == "task_complete" and e["turn_id"] == started["turn_id"]), None)
        if not finish:
            finish = max((row["utc"] for row in t["responses"].values() if row["turn_id"] == started["turn_id"]), default=None)
        if finish:
            intervals.append(tuple(datetime.fromisoformat(v) for v in (started["utc"], finish)))
    overlap = None
    if len(intervals) == 2:
        overlap = round(max(0, (min(y for _, y in intervals) - max(x for x, _ in intervals)).total_seconds()), 3)
    return {"acceptance": accepted, "native": native, "receipt_evidence": receipts,
            "observed_overlap_seconds_lower_bound": overlap,
            "cleanup": json.loads((root / "cleanup.json").read_bytes())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--day", default="2026/12/03")
    args = parser.parse_args()
    data = {root.name: report(root, args.day) for root in args.fixtures}
    args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, item in data.items():
        print(name, sum(x["passed"] for x in item["acceptance"].values()), item["observed_overlap_seconds_lower_bound"])
