"""Run matched direct Codex J07 arms with native usage and external acceptance."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import time

from e00_live import EFFORT, MODEL, Server, detail_for_run, events_for_run, rollout_subset, save


SPEC_PATH = Path(__file__).resolve().parents[2] / "agwf/j07/fixture.py"
fixture_spec = importlib.util.spec_from_file_location("j07_fixture", SPEC_PATH)
fixture = importlib.util.module_from_spec(fixture_spec)
fixture_spec.loader.exec_module(fixture)

MODULES = ("validation", "pricing", "quote")
SCHEMA = {"type": "object", "properties": {name: {"type": "string"} for name in MODULES},
          "required": list(MODULES), "additionalProperties": False}
TASK = ("Return full Python source for all three modules, as strings under their JSON keys. "
        "Use only the supplied specification. Do not use shell, files, web, MCP or Goal. The runner will "
        "write the code and run an independent test.\n\n" + fixture.SPEC)
TEAM = ("In this parent turn, start exactly two native subagents with clean context (fork_turns none), "
        "gpt-6.2-sol, medium effort. Call them validation and pricing. Give each only its module and "
        "complete relevant specification, with locked function signature. Ask each for source as plain text and "
        "no tools. You implement quote.py and integrate. Wait for both finals, then deliver all three modules. "
        "Do not spawn more agents or follow up after they finish. ")
ARMS = {
    "solo": "Implement all three yourself. Do not use delegation.",
    "team-quiet": TEAM + "Tell both to send only their final answer unless a real blocking question arises.",
    "team-mid": TEAM + "Change one rule for validation: explicitly instruct it to call send_message to /root "
                         "once with J07_MILESTONE before delivering its own final. Pricing still sends only "
                         "its final answer unless a real blocking question arises. Do not respond to the milestone.",
}


def call_evidence(source, turn_id):
    """Capture native call metadata without retaining assignment or message bodies."""
    records = []
    with Path(source).open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            row = json.loads(line)
            p = row["payload"]
            if row["type"] == "response_item" and p.get("type") == "function_call":
                detail = json.loads(p.get("arguments", "{}"))
                records.append({"line": line_no, "name": p["name"], "call_id": p["call_id"],
                                "arguments": {k: detail[k] for k in ("task_name", "fork_turns", "model", "reasoning_effort", "target") if k in detail},
                                "has_milestone": "J07_MILESTONE" in str(detail.get("message", ""))})
    return {"root_turn_id": turn_id, "calls": records}


def run(server, root, arm):
    directory = root / arm
    fixture.create(directory)
    before = {name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in fixture.FILES}
    events_from = len(server.events)
    began = time.monotonic()
    root_thread = server.call("thread/start", {"cwd": str(directory), "model": MODEL, "modelProvider": "openai",
                                          "approvalPolicy": "never", "sandbox": "read-only",
                                          "allowProviderModelFallback": False})["thread"]["id"]
    turn = server.call("turn/start", {"threadId": root_thread, "model": MODEL, "effort": EFFORT, "outputSchema": SCHEMA,
                                   "input": [{"type": "text", "text": TASK + "\n\n" + ARMS[arm]}]})["turn"]["id"]
    print(arm, "started", root_thread, flush=True)
    def terminal(row):
        return row.get("method") == "turn/completed" and row["params"]["threadId"] == root_thread

    try:
        finished = next((row for _, row in server.events[events_from:] if terminal(row)), None) or server.wait(terminal, 150)
    except TimeoutError:
        server.call("turn/interrupt", {"threadId": root_thread, "turnId": turn})
        finished = server.wait(terminal, 12)
    elapsed = round(time.monotonic() - began, 3)
    path, activities, answers = detail_for_run(server, root_thread)
    sources = [("/root", root_thread, path)]
    for event in activities:
        if event.get("kind") == "started":
            child = event["agentThreadId"]
            if not any(tid == child for _, tid, _ in sources):
                sources.append((event["agentPath"], child, detail_for_run(server, child)[0]))
    records = []
    for index, (agent, tid, source) in enumerate(sources):
        rollout_name = f"rollout-{index}.json"
        rollout_subset(source, directory / rollout_name)
        records.append({"agent_path": agent, "thread_id": tid, "rollout": rollout_name, **call_evidence(source, turn)})
    assert before == {name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in fixture.FILES}
    delivery = False
    try:
        answer = json.loads(answers[-1])
        if set(answer) != set(MODULES) or not all(isinstance(answer[k], str) for k in MODULES):
            raise ValueError("Invalid module bundle")
        for name in MODULES:
            (directory / f"{name}.py").write_bytes(answer[name].encode("utf-8"))
        delivery = True
    except (IndexError, ValueError, TypeError):
        pass
    result = {"arm": arm, "thread_id": root_thread, "turn_id": turn, "seconds": elapsed,
              "status": finished["params"]["turn"]["status"], "initial_sha256": before, "delivery": delivery,
              "acceptance": fixture.acceptance(directory) if delivery else None, "sources": records, "activities": activities}
    save(directory / "receipt.json", result)
    save(directory / "app-events.json", events_for_run(server.events[events_from:]))
    print(arm, result["status"], "accepted", bool(result["acceptance"] and result["acceptance"]["passed"]), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--arm", choices=tuple(ARMS), action="append")
    args = parser.parse_args()
    root = args.work.resolve()
    root.mkdir()
    command = [str(args.binary), "app-server", "--listen", "stdio://", "--disable", "hooks", "--disable", "plugins",
               "--enable", "multi_agent_v2", "-c", "features.code_mode=false", "-c", "mcp_servers={}",
               "-c", "features.multi_agent_v2_dynamic_tools=false", "-c", "agents.max_threads=2",
               "-c", f'agents.default_subagent_model="{MODEL}"', "-c", f'agents.default_subagent_reasoning_effort="{EFFORT}"']
    save(root / "manifest.json", {"version": subprocess.check_output([str(args.binary), "--version"], text=True).strip(),
                                  "arms": args.arm or list(ARMS), "model": MODEL, "effort": EFFORT})
    with (root / "stderr.log").open("w", encoding="utf-8") as log, subprocess.Popen(
        command, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        server = Server(process)
        try:
            server.call("initialize", {"clientInfo": {"name": "native-j07-benchmark", "version": "1"},
                                       "capabilities": {"experimentalApi": True}})
            server.send({"method": "initialized"})
            for arm in args.arm or ARMS:
                run(server, root, arm)
        finally:
            process.terminate()
            process.wait(timeout=8)


if __name__ == "__main__":
    main()
