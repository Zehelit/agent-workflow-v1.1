"""Run a bounded native Codex cancellation control before and after observed usage."""
import json
from pathlib import Path
import subprocess
import sys
import time

import e00_live as harness

MODEL = "gpt-6.2-sol"
EFFORT = "xhigh"
PROMPT = """Run a cancellation fixture. Spawn exactly one native worker named pricing, with fresh context and gpt-6.2-sol / xhigh. Give the worker exactly this task: In your first response use the available PowerShell shell tool to run the read-only command Start-Sleep -Seconds 12. When that command returns, compute 4*4 + 7*7 and return only the number. Parent, wait for that worker and then report its terminal status. Do not interrupt the worker yourself or open another worker. The external test driver may interrupt it. Use no files, web, MCP or Goal."""


def event(server, predicate, start, timeout):
    for stamp, row in server.events[start:]:
        if predicate(row):
            return stamp, row
    row = server.wait(predicate, timeout)
    return server.events[-1][0], row


def wait_child(server, parent, initial, timeout):
    def is_start(row):
        params = row.get("params") or {}
        item = params.get("item") or {}
        return (row.get("method") in {"item/started", "item/completed"}
                and params.get("threadId") == parent and item.get("type") == "subAgentActivity"
                and item.get("kind") == "started" and bool(item.get("agentThreadId")))
    _, row = event(server, is_start, initial, timeout)
    return row["params"]["item"]["agentThreadId"]


def run_arm(server, root, arm):
    folder = root / arm
    folder.mkdir()
    initial = len(server.events)
    start = server.call("thread/start", {
        "cwd": str(folder), "model": MODEL, "modelProvider": "openai", "allowProviderModelFallback": False,
        "approvalPolicy": "never", "sandbox": "read-only", "config": {"model_reasoning_effort": EFFORT},
    })
    parent = start["thread"]["id"]
    parent_turn = server.call("turn/start", {
        "threadId": parent, "model": MODEL, "effort": EFFORT,
        "input": [{"type": "text", "text": PROMPT}],
    })["turn"]["id"]
    print(arm, "parent started", parent, flush=True)
    receipt = {"arm": arm, "parent": parent, "parent_turn": parent_turn}
    try:
        child = wait_child(server, parent, initial, 100)
        receipt["child"] = child
        def is_child_event(row, method):
            return row.get("method") == method and (row.get("params") or {}).get("threadId") == child

        _, child_start = event(server, lambda row: is_child_event(row, "turn/started"), initial, 15)
        child_turn = child_start["params"]["turn"]["id"]
        receipt["child_turn"] = child_turn
        if arm == "after-usage":
            at, first = event(server, lambda row: is_child_event(row, "thread/tokenUsage/updated")
                              or is_child_event(row, "turn/completed"), initial, 85)
            receipt["trigger"] = {"method": first["method"], "at": at, "params": first["params"]}
            if first["method"] == "turn/completed":
                raise RuntimeError("Child completed before any observed usage event")
        receipt["interrupt_requested_at"] = harness.now()
        receipt["interrupt_response"] = server.call("turn/interrupt", {
            "threadId": child, "turnId": child_turn,
        })
        _, child_done = event(server, lambda row: is_child_event(row, "turn/completed"), initial, 25)
        receipt["child_terminal"] = child_done["params"]["turn"]["status"]
        print(arm, "child terminal", receipt["child_terminal"], flush=True)
    except (KeyError, RuntimeError, TimeoutError) as error:
        receipt["error"] = str(error)

    try:
        _, done = event(server, lambda row: row.get("method") == "turn/completed"
                        and (row.get("params") or {}).get("threadId") == parent, initial, 85)
        receipt["parent_terminal"] = done["params"]["turn"]["status"]
    except TimeoutError:
        server.call("turn/interrupt", {"threadId": parent, "turnId": parent_turn})
    for name, thread in [("parent", parent), ("child", receipt.get("child"))]:
        if not thread:
            continue
        try:
            rollout, _, _ = harness.detail_for_run(server, thread)
            harness.rollout_subset(rollout, folder / (name + ".json"))
        except (RuntimeError, OSError) as error:
            receipt[name + "_rollout_error"] = str(error)
    harness.save(folder / "app-events.json", harness.events_for_run(server.events[initial:]))
    harness.save(folder / "receipt.json", receipt)
    return receipt


def main():
    binary, out = map(lambda value: Path(value).resolve(), sys.argv[1:])
    out.mkdir()
    opts = [str(binary), "app-server", "--listen", "stdio://", "--disable", "hooks", "--disable", "plugins",
            "--enable", "multi_agent_v2", "-c", "mcp_servers={}", "-c", "features.code_mode=false",
            "-c", "features.multi_agent_v2_dynamic_tools=false", "-c", "agents.max_threads=2",
            "-c", 'agents.default_subagent_model="gpt-6.2-sol"',
            "-c", 'agents.default_subagent_reasoning_effort="xhigh"']
    version = subprocess.check_output([str(binary), "--version"], text=True).strip()
    harness.save(out / "manifest.json", {"version": version, "model": MODEL, "effort": EFFORT})
    with (out / "stderr.log").open("w", encoding="utf-8") as log, subprocess.Popen(
        opts, cwd=out, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
    ) as process:
        server = harness.Server(process)
        try:
            server.call("initialize", {"clientInfo": {"name": "e00-cancel-boundary", "version": "1"},
                                       "capabilities": {"experimentalApi": True}})
            server.send({"method": "initialized"})
            results = [run_arm(server, out, arm) for arm in ("before-usage", "after-usage")]
            harness.save(out / "results.json", results)
        finally:
            process.terminate()
            process.wait(timeout=8)


if __name__ == "__main__":
    main()
