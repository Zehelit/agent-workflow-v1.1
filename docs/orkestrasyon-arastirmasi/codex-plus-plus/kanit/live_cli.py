"""Run Codex++'s real collaboration MCP with two isolated Codex jobs."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import queue
import sqlite3
import subprocess
from threading import Thread
import time

from fixture import Mcp, state_dir, task, TERMINAL


TASKS = {
    "validation": ("Count the strictly positive values in [-2, 0, 4, 7].", "2"),
    "pricing": ("Calculate the sum of the squares of 4 and 7.", "65"),
}


class SignedInMcp(Mcp):
    """Isolate product state while using the CLI's existing sign-in."""

    def __init__(self, executable, state):
        self.rows = queue.Queue()
        self.count = 0
        self.log = (state / "mcp-stderr.log").open("ab")
        env = {key: value for key, value in os.environ.items() if not key.startswith("CODEX_")}
        env["CODEX_PLUS_STATE_DIR"] = str(state)
        self.proc = subprocess.Popen(
            [str(executable), "--codex-plus-agent-mcp", "--state-dir", str(state)], env=env,
            cwd=state, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
            text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
        )
        Thread(target=self.read, daemon=True).start()


def run_arm(executable, cli, root, concurrency, timeout, model):
    arm = root / f"slots-{concurrency}"
    state = state_dir(root, arm.name, cli, concurrency=concurrency, timeout=2)
    with sqlite3.connect(state / "agent-collaboration.sqlite3") as conn:
        payload = json.loads(conn.execute("SELECT payload FROM collaboration_state WHERE id=1").fetchone()[0])
        payload["config"]["agents"][0]["model"] = model
        conn.execute("UPDATE collaboration_state SET payload=? WHERE id=1", (json.dumps(payload),))
    start = time.monotonic()
    submitted, status_changes, final, cancelled_at_deadline = {}, [], {}, []
    with SignedInMcp(executable, state) as client:
        client.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                  "clientInfo": {"name": "orchestration-live-pilot", "version": "1"}})
        for name, (question, _) in TASKS.items():
            cwd = arm / name
            cwd.mkdir()
            subprocess.run(["git", "-C", str(cwd), "init", "-q"], check=True)
            prompt = f"{question} Return just the integer, with no Markdown. Use no tools and do not modify files."
            reply = client.tool("delegate_task", cwd=str(cwd), prompt=prompt, agentId="codex")
            submitted[name] = reply["taskId"]
        status = {}
        deadline = time.monotonic() + timeout
        try:
            while len(final) < len(TASKS) and time.monotonic() < deadline:
                for name, task_id in submitted.items():
                    if name in final:
                        continue
                    result = task(client, task_id)
                    phase = result["status"]
                    if status.get(name) != phase:
                        status_changes.append({"name": name, "state": phase, "seconds": round(time.monotonic() - start, 3)})
                        status[name] = phase
                    if phase in TERMINAL:
                        final[name] = result
                time.sleep(0.2)
        finally:
            for name, task_id in submitted.items():
                if name not in final:
                    cancelled_at_deadline.append(name)
                    client.tool("cancel_task", taskId=task_id)
        for name in cancelled_at_deadline:
            final[name] = task(client, submitted[name])
    return {"profile_slots": concurrency, "started": submitted, "milestones": status_changes,
            "wall_seconds": round(time.monotonic() - start, 3), "final": final, "deadline_seconds": timeout,
            "cancelled_at_deadline": cancelled_at_deadline,
            "finished_utc": datetime.now(timezone.utc).isoformat()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--slots", type=int, choices=(1, 2), action="append")
    parser.add_argument("--timeout", type=int, default=155)
    args = parser.parse_args()
    root = args.work.resolve()
    root.mkdir()
    for slots in args.slots or (1, 2):
        result = run_arm(args.executable, args.codex, root, slots, args.timeout, args.model)
        (root / f"result-{slots}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(slots, {name: record["status"] for name, record in result["final"].items()}, flush=True)


if __name__ == "__main__":
    main()
