"""Verify Codex++ product status and map matching native Codex turns and usage."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3


EXPECTED = {"validation": str(sum(value > 0 for value in [-2, 0, 4, 7])),
            "pricing": str(sum(value ** 2 for value in [4, 7]))}


def read_native(home, root, day="2026/12/03"):
    discovered = {}
    for path in (home / "sessions" / day).glob("rollout-*.jsonl"):
        with path.open(encoding="utf-8") as stream:
            try:
                meta = json.loads(stream.readline())["payload"]
                cwd = Path(meta.get("cwd", "")).resolve().relative_to(root)
            except (ValueError, KeyError):
                continue
            if len(cwd.parts) != 2 or cwd.parts[1] not in EXPECTED:
                continue
            turns, records, events = {}, {}, []
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                p = row["payload"]
                if row["type"] == "turn_context":
                    turns[p["turn_id"]] = {k: p.get(k) for k in ("model", "effort")}
                elif row["type"] == "token_usage_record":
                    value = {"turn_id": p["turn_id"], "usage": p["usage"]}
                    assert records.get(p["response_id"], value) == value
                    records[p["response_id"]] = value
                elif row["type"] == "event_msg" and p.get("type") in {"task_started", "task_complete", "turn_aborted"}:
                    events.append({"event": p["type"], "clock": row["timestamp"], "turn_id": p.get("turn_id")})
            assert all(r["turn_id"] in turns for r in records.values())
            assert cwd not in discovered, cwd
            discovered[cwd] = {"thread_id": meta["id"], "cli_version": meta.get("cli_version"),
                               "model_provider": meta.get("model_provider"), "turns": turns,
                               "events": events, "responses": records}
    return discovered


def overlap(jobs):
    intervals = []
    for job in jobs.values():
        events = job.get("native", {}).get("events", [])
        times = {e["event"]: datetime.fromisoformat(e["clock"]) for e in events}
        if "task_started" not in times or "task_complete" not in times:
            return None
        intervals.append((times["task_started"], times["task_complete"]))
    seconds = (min(end for _, end in intervals) - max(start for start, _ in intervals)).total_seconds()
    return max(0, round(seconds, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--day", default="2026/12/03")
    args = parser.parse_args()
    root = args.work.resolve()
    native = read_native(Path.home() / ".codex", root, args.day)
    arms = {}
    for receipt in sorted(root.glob("result-*.json")):
        run = json.loads(receipt.read_bytes())
        arm = f"slots-{run['profile_slots']}"
        db = root / arm / "agent-collaboration.sqlite3"
        with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
            state = json.loads(conn.execute("SELECT payload FROM collaboration_state WHERE id=1").fetchone()[0])
        row_by_id = {job["id"]: job for job in state["tasks"]}
        jobs = {}
        for name, task_id in run["started"].items():
            job = row_by_id[task_id]
            evidence = native.get(Path(arm) / name, {})
            if job["status"] == "completed":
                assert job["sessionId"] == evidence["thread_id"], (name, task_id)
            jobs[name] = {"task_id": task_id, "task_status": job["status"], "session_id": job["sessionId"],
                          "answer": job["answer"], "error": job["error"], "expected": EXPECTED[name],
                          "created_at_ms": job["createdAtMs"], "last_product_update_ms": job["updatedAtMs"],
                          "accepted": job["status"] == "completed" and job["answer"].strip() == EXPECTED[name],
                          "native": evidence}
        arms[arm] = {"profile_slots": run["profile_slots"], "wall_seconds": run["wall_seconds"], "jobs": jobs,
                     "milestones": run["milestones"], "native_turn_overlap_seconds": overlap(jobs)}
        print(arm, "accepted", sum(job["accepted"] for job in jobs.values()), "overlap", overlap(jobs))
    args.out.write_text(json.dumps(arms, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
