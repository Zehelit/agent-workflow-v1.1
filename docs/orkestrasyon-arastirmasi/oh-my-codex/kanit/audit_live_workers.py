"""Collect Oh My Codex fixture worktree, task and native response evidence."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess


ASSIGNMENTS = {"worker-1": ("validation.py", "count_positive"),
               "worker-2": ("pricing.py", "sum_positive_squares")}
CASES = [[], [-2, 0, 4, 7], [-5, -1, 0], [3, 3], [1, 0, -1, 2]]


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], encoding="utf-8").strip()


def accept(path, name):
    if not path.is_file():
        return {"cases_passed": 0, "file_exists": False}
    blob = path.read_bytes()
    # Only the tiny, visually reviewed synthetic modules are executed here.
    result = {}
    exec(compile(blob, path.name, "exec"), {"__builtins__": {"sum": sum}}, result)
    mine = result[name]
    expected = [sum(1 if name == "count_positive" else x * x for x in case if x > 0) for case in CASES]
    observed = [mine(case) for case in CASES]
    return {"file_exists": True, "sha256": hashlib.sha256(blob).hexdigest(),
            "observed": observed, "expected": expected,
            "cases_passed": sum(a == b for a, b in zip(observed, expected))}


def native_sources(home, day, accepted_roots):
    sessions = home / "sessions" / day
    for path in sorted(sessions.glob("rollout-*.jsonl")):
        with path.open(encoding="utf-8") as source:
            try:
                first = json.loads(source.readline())["payload"]
                cwd = Path(first.get("cwd", "")).resolve()
            except (ValueError, KeyError):
                continue
            if cwd not in accepted_roots:
                continue
            turns, responses, events = {}, {}, []
            for line in source:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                data = row["payload"]
                if row["type"] == "turn_context":
                    turns[data["turn_id"]] = {k: data.get(k) for k in ("model", "effort")}
                if row["type"] == "event_msg" and data.get("type") in {"task_started", "task_complete", "turn_aborted"}:
                    events.append({"time": row["timestamp"], "event": data["type"], "turn_id": data.get("turn_id")})
                if row["type"] == "token_usage_record":
                    rid = data["response_id"]
                    item = {"time": row["timestamp"], "turn_id": data["turn_id"], "usage": data["usage"]}
                    assert responses.get(rid, item) == item, rid
                    responses[rid] = item
            assert all(item["turn_id"] in turns for item in responses.values()), first["id"]
            yield cwd, {"thread_id": first["id"], "cli_version": first.get("cli_version"),
                        "model_provider": first.get("model_provider"), "turns": turns,
                        "events": events, "responses": responses}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--day", default="2026/12/03")
    args = parser.parse_args()
    repo = args.fixture / "repo"
    state, = (repo / ".omx/state/team").iterdir()
    manifest = load(state / "manifest.v2.json")
    seed = git(repo, "rev-parse", "HEAD")
    roots = {Path(w["worktree_path"]).resolve(): w for w in manifest["workers"]}
    native_by_root = {root: [] for root in roots}
    for root, source in native_sources(Path.home() / ".codex", args.day, roots):
        native_by_root[root].append(source)
    workers = {}
    for root, worker in roots.items():
        name = worker["name"]
        file, function = ASSIGNMENTS[name]
        task = load(state / "tasks" / ("task-" + worker["assigned_tasks"][0] + ".json"))
        status = load(state / "workers" / name / "status.json")
        head = git(root, "rev-parse", "HEAD")
        workers[name] = {"pane": worker["pane_id"], "pid": worker["pid"],
                         "head": head, "committed_files": git(root, "diff", "--name-only", seed, head).splitlines(),
                         "dirty_files": git(root, "status", "--porcelain").splitlines(),
                         "task": {k: task[k] for k in ("id", "status", "owner", "version")},
                         "worker": {k: status[k] for k in ("state", "reason", "updated_at") if k in status},
                         "acceptance": accept(root / file, function), "native": native_by_root[root]}
    output = {"recorded_at": datetime.now(timezone.utc).isoformat(), "team": manifest["name"],
              "worker_count": manifest["worker_count"], "seed": seed, "policy": manifest["policy"], "workers": workers}
    args.out.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, worker in workers.items():
        print(name, worker["task"]["status"], worker["acceptance"]["cases_passed"], worker["committed_files"],
              sum(len(source["responses"]) for source in worker["native"]))


if __name__ == "__main__":
    main()
