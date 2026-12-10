"""Run bounded, goal-free E00 arms against the signed-in Codex provider."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import queue
import subprocess
from threading import Thread
import time


MODEL = "gpt-6.2-sol"
EFFORT = "medium"
TASK = ("For values [-2, 0, 4, 7], count the strictly positive values (validation). "
        "For values [4, 7], compute the sum of their squares (pricing). "
        "Return exactly the JSON object with integer keys named validation, pricing and total; "
        "the last value is the sum of the two results. Do not use shell, files, web or MCP. Do not start a Goal.")
ARMS = {
    "solo": TASK + " Compute both parts yourself. Do not spawn agents.",
    "team": TASK + " In this turn start exactly two native agents with fresh context. "
    "Name them validation and pricing, explicitly use gpt-6.2-sol at medium effort for both, "
    "and give each only its assigned subproblem and no tools except the following. "
    "Tell validation to call send_message to /root with E00_MILESTONE exactly once and then finish with its count. "
    "Tell pricing only to calculate and finish with its number. Wait for their first final answers. "
    "Use followup_task on the SAME completed validation agent, asking it to confirm the count, wait for "
    "that final answer too, then return your own combined JSON. Do not open extra agents or send additional messages.",
    "cancel": "Cancellation control. Start exactly two native agents with no history fork, named validation "
    "and pricing, both gpt-6.2-sol at medium effort. Ask validation to return the strictly positive count "
    "of [-2, 0, 4, 7], without tools. Ask pricing to perform a lengthy mental arithmetic check of every squares "
    "subtotal for 1 through 80 and then deliver it, without tools. As soon as both spawn calls return, "
    "immediately call interrupt_agent on pricing before any wait. Wait for validation, then return a JSON "
    "object with its integer count under validation and a string under pricing reporting the actual result "
    "of the interrupt. Do not follow up on pricing, use no shell, files, web or MCP and do not start a Goal.",
}


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def now():
    return datetime.now(timezone.utc).isoformat()


class Server:
    def __init__(self, process):
        self.process = process
        self.incoming = queue.Queue()
        self.sequence = 0
        self.events = []
        Thread(target=self.read, daemon=True).start()

    def read(self):
        try:
            for line in self.process.stdout:
                self.incoming.put(json.loads(line))
        finally:
            self.incoming.put(None)

    def send(self, value):
        assert self.process.stdin is not None
        self.process.stdin.write(json.dumps(value) + "\n")
        self.process.stdin.flush()

    def wait(self, predicate, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                row = self.incoming.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                break
            if row is None:
                raise ConnectionError("Codex App Server closed")
            if row.get("method"):
                self.events.append((now(), row))
                if "id" in row:
                    self.send({"id": row["id"], "error": {"code": -32601, "message": "E00 supports no client tools"}})
            if predicate(row):
                return row
        raise TimeoutError("App Server event did not arrive by the deadline")

    def call(self, method, params):
        self.sequence += 1
        rid = self.sequence
        self.send({"id": rid, "method": method, "params": params})
        row = self.wait(lambda r: r.get("id") == rid and "method" not in r, 25)
        if row.get("error"):
            raise RuntimeError(f"{method}: {row['error']}")
        return row["result"]


def verify(answer, arm):
    try:
        found = json.loads(answer)
    except (ValueError, TypeError):
        return False
    values = [-2, 0, 4, 7]
    count = sum(value > 0 for value in values)
    price = sum(value ** 2 for value in values if value > 0)
    expected = {"validation": count, "pricing": price, "total": count + price}
    if arm == "cancel":
        return isinstance(found, dict) and found.get("validation") == count and isinstance(found.get("pricing"), str)
    return found == expected


def events_for_run(events):
    selected = []
    for stamp, row in events:
        method, p = row["method"], row.get("params", {})
        if not isinstance(p, dict):
            continue
        result = {"received_at": stamp, "method": method, "thread_id": p.get("threadId"), "turn_id": p.get("turnId")}
        if method in {"turn/started", "turn/completed"}:
            turn = p.get("turn", {})
            result.update(turn_id=turn.get("id"), status=turn.get("status"))
        elif method in {"item/started", "item/completed"}:
            item = p.get("item", {})
            result.update({key: item[key] for key in ("id", "type", "kind", "agentThreadId", "agentPath", "status") if key in item})
        elif method.endswith("tokenUsage/updated"):
            result["usage"] = p.get("tokenUsage")
        else:
            continue
        selected.append(result)
    return selected


def detail_for_run(server, thread_id):
    detail = server.call("thread/read", {"threadId": thread_id, "includeTurns": True})["thread"]
    activities, answers = [], []
    for turn in detail["turns"]:
        for item in turn.get("items", []):
            if item["type"] == "subAgentActivity":
                fields = ("id", "kind", "agentThreadId", "agentPath", "status")
                activities.append({k: item[k] for k in fields if k in item})
            if item["type"] == "agentMessage" and item.get("text"):
                answers.append(item["text"])
    return detail["path"], activities, answers


def rollout_subset(source, dest):
    """Keep native accounting and structural events, excluding prompts and response bodies."""
    rows = []
    for line_number, line in enumerate(Path(source).read_bytes().splitlines(), 1):
        row = json.loads(line)
        kind, p = row["type"], row["payload"]
        fields = ()
        if kind == "session_meta":
            fields = ("id", "session_id", "cli_version", "model_provider")
        elif kind == "turn_context":
            fields = ("turn_id", "model", "effort")
        elif kind == "token_usage_record":
            fields = ("response_id", "thread_id", "session_id", "turn_id", "root_turn_id", "usage", "thread_token_usage")
        elif kind == "event_msg" and p.get("type") in {"task_started", "task_complete", "turn_aborted", "token_count"}:
            fields = ("type", "turn_id", "root_turn_id", "reason", "info")
        elif kind == "response_item" and p.get("type") in {"function_call", "function_call_output", "message", "custom_tool_call", "custom_tool_call_output"}:
            fields = ("type", "name", "call_id", "role", "phase")
        if fields:
            rows.append({"line": line_number, "timestamp": row["timestamp"], "type": kind, "payload": {k: p[k] for k in fields if k in p}})
    save(dest, rows)


def run(server, root, arm):
    base = root / arm
    base.mkdir()
    (base / "task.txt").write_text(ARMS[arm], encoding="utf-8")
    start_at = now()
    start_time = time.monotonic()
    first_event = len(server.events)
    start = server.call("thread/start", {
        "cwd": str(base), "model": MODEL, "modelProvider": "openai", "allowProviderModelFallback": False,
        "approvalPolicy": "never", "sandbox": "read-only", "config": {"model_reasoning_effort": EFFORT},
    })
    parent = start["thread"]["id"]
    turn = server.call("turn/start", {"threadId": parent, "model": MODEL, "effort": EFFORT,
                                     "input": [{"type": "text", "text": ARMS[arm]}]})["turn"]["id"]
    print(f"{arm}: started {parent} / {turn}", flush=True)
    terminal = next((r for _, r in server.events[first_event:] if r.get("method") == "turn/completed"
                     and r.get("params", {}).get("threadId") == parent), None)
    try:
        if terminal is None:
            terminal = server.wait(lambda r: r.get("method") == "turn/completed" and r["params"]["threadId"] == parent, 150)
    except TimeoutError:
        server.call("turn/interrupt", {"threadId": parent, "turnId": turn})
        terminal = server.wait(lambda r: r.get("method") == "turn/completed" and r["params"]["threadId"] == parent, 15)
    elapsed = round(time.monotonic() - start_time, 3)
    terminal_state = terminal["params"]["turn"]
    path, activities, answers = detail_for_run(server, parent)
    paths = [("/root", parent, path)]
    known_ids = {parent}
    for event in activities:
        child = event["agentThreadId"]
        if event.get("kind") != "started" or child in known_ids:
            continue
        known_ids.add(child)
        child_path, _, _ = detail_for_run(server, child)
        paths.append((event["agentPath"], child, child_path))
    sources = []
    for index, (agent_path, thread_id, path) in enumerate(paths):
        filename = f"rollout-{index}.json"
        rollout_subset(path, base / filename)
        sources.append({"thread_id": thread_id, "agent_path": agent_path, "file": filename})
    answer = answers[-1] if answers else None
    record = {"arm": arm, "started_at": start_at, "seconds": elapsed, "thread_id": parent, "root_turn_id": turn,
              "model": MODEL, "effort": EFFORT, "provider": start.get("modelProvider"),
              "status": terminal_state["status"], "error": terminal_state.get("error"), "answer": answer,
              "oracle_passed": verify(answer, arm), "sources": sources, "activities": activities}
    save(base / "result.json", record)
    save(base / "app-events.json", events_for_run(server.events[first_event:]))
    print(f"{arm}: {record['status']}, oracle={record['oracle_passed']}, {len(sources)-1} child sources", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--arm", choices=tuple(ARMS), action="append")
    args = parser.parse_args()
    root = args.work.resolve()
    root.mkdir()
    opts = [str(args.binary), "app-server", "--listen", "stdio://", "--disable", "hooks", "--disable", "plugins",
            "--enable", "multi_agent_v2", "-c", 'mcp_servers={}', "-c", 'features.code_mode=false',
            "-c", 'features.multi_agent_v2_dynamic_tools=false', "-c", 'agents.max_threads=2',
            "-c", f'agents.default_subagent_model="{MODEL}"', "-c", f'agents.default_subagent_reasoning_effort="{EFFORT}"']
    version = subprocess.check_output([str(args.binary), "--version"], text=True).strip()
    save(root / "manifest.json", {"version": version, "arms": args.arm or list(ARMS), "model": MODEL, "effort": EFFORT})
    with (root / "stderr.log").open("w", encoding="utf-8") as log, subprocess.Popen(
        opts, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        server = Server(process)
        try:
            server.call("initialize", {"clientInfo": {"name": "e00-measurement", "version": "1"},
                                       "capabilities": {"experimentalApi": True}})
            server.send({"method": "initialized"})
            for arm in args.arm or ARMS:
                run(server, root, arm)
        finally:
            process.terminate()
            process.wait(timeout=8)


if __name__ == "__main__":
    main()
