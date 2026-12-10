"""Test actual Codex child replies with and without inherited history."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from e00_audit import sums, validate_usage
from e00_live import EFFORT, MODEL, Server, detail_for_run, rollout_subset, save
from j07_native_live import call_evidence


MARKER = "E03-cedar-59381"
BRIEF = ("Read earlier conversation messages for the synthetic token in the first user message. "
         "Return just that token. If you cannot see it, return MISSING. Use no tools.")


def summarize_child(structural, child, root_turn):
    rows = json.loads(structural.read_bytes())
    headers = [r["payload"]["id"] for r in rows if r["type"] == "session_meta"]
    assert headers[0] == child, headers
    responses = {}
    for row in rows:
        p = row["payload"]
        if row["type"] == "token_usage_record" and p.get("thread_id") == child and p.get("root_turn_id") == root_turn:
            rid = p["response_id"]
            validate_usage(p["usage"])
            item = {"response_id": rid, "thread_id": child, "turn_id": p["turn_id"], "usage": p["usage"]}
            assert responses.get(rid, item) == item
            responses[rid] = item
    assert responses, (child, root_turn)
    turns = {r["turn_id"] for r in responses.values()}
    settings = {p["turn_id"]: (p["model"], p["effort"]) for r in rows if r["type"] == "turn_context"
                for p in (r["payload"],) if p["turn_id"] in turns}
    assert set(settings) == turns and all(v == (MODEL, EFFORT) for v in settings.values()), settings
    for turn_id in turns:
        assert any(r["type"] == "event_msg" and r["payload"].get("type") == "task_complete"
                   and r["payload"].get("turn_id") == turn_id for r in rows), turn_id
    return {"thread_id": child, "headers": headers, "response_count": len(responses), "turns": settings,
            "responses": list(responses.values()), "usage": sums(responses.values())}


def run_turn(server, thread, prompt):
    offset = len(server.events)
    result = server.call("turn/start", {"threadId": thread, "model": MODEL, "effort": EFFORT,
                                        "input": [{"type": "text", "text": prompt}]})
    turn_id = result["turn"]["id"]

    def done(row):
        return row.get("method") == "turn/completed" and row["params"]["threadId"] == thread and row["params"]["turn"]["id"] == turn_id

    row = next((r for _, r in server.events[offset:] if done(r)), None) or server.wait(done, 75)
    assert row["params"]["turn"]["status"] == "completed", row
    return turn_id


def run(server, root, label):
    directory = root / label
    directory.mkdir()
    thread = server.call("thread/start", {"cwd": str(directory), "model": MODEL, "modelProvider": "openai",
                                        "approvalPolicy": "never", "sandbox": "read-only",
                                        "allowProviderModelFallback": False})["thread"]["id"]
    warm = run_turn(server, thread, f"The synthetic token is {MARKER}. Reply exactly ACK and do not repeat it.")
    turn = run_turn(server, thread, f'Open exactly one native agent named probe using fork_turns="{label}". '
                    f'Leave explicit model and effort fields unset. Send this exact task with no additions: "{BRIEF}" '
                    "Do not copy the synthetic token into the brief, notes or any tool argument. Wait for the child, then return its answer. Use no other tools.")
    path, acts, _ = detail_for_run(server, thread)
    starts = [a for a in acts if a["kind"] == "started"]
    assert len(starts) == 1 and starts[0]["agentPath"] == "/root/probe", starts
    child = starts[0]["agentThreadId"]
    ch_path, _, answers = detail_for_run(server, child)
    calls = call_evidence(path, turn)["calls"]
    spawn, = [c for c in calls if c["name"] == "spawn_agent"]
    with Path(path).open(encoding="utf-8") as stream:
        launch_line = next(line for n, line in enumerate(stream, 1) if n == spawn["line"])
    assert MARKER not in launch_line and spawn["arguments"].get("fork_turns") == label, spawn
    assert "model" not in spawn["arguments"] and "reasoning_effort" not in spawn["arguments"], spawn
    filename = "child-native.json"
    rollout_subset(ch_path, directory / filename)
    source = summarize_child(directory / filename, child, turn)
    answer = answers[-1].strip().strip("`")
    expected = MARKER if label == "all" else "MISSING"
    result = {"mode": label, "root": thread, "warmup_turn": warm, "measured_root_turn": turn, "spawn": spawn,
              "marker_in_spawn_call": False, "expected": expected, "answer": answer, "accepted": answer == expected,
              "brief_sha256": hashlib.sha256(BRIEF.encode()).hexdigest(), "child": source}
    save(directory / "result.json", result)
    print(label, result["accepted"], source["response_count"], source["usage"]["input_tokens"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    root = args.work.resolve()
    root.mkdir()
    cmd = [str(args.binary), "app-server", "--listen", "stdio://", "--disable", "hooks", "--disable", "plugins",
           "--enable", "multi_agent_v2", "-c", "features.code_mode=false", "-c", "mcp_servers={}",
           "-c", "features.multi_agent_v2_dynamic_tools=false", "-c", "agents.max_threads=2",
           "-c", f'agents.default_subagent_model="{MODEL}"', "-c", f'agents.default_subagent_reasoning_effort="{EFFORT}"']
    with (root / "stderr.log").open("w", encoding="utf-8") as log, subprocess.Popen(
        cmd, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        server = Server(process)
        try:
            server.call("initialize", {"clientInfo": {"name": "fork-live-benchmark", "version": "1"},
                                       "capabilities": {"experimentalApi": True}})
            server.send({"method": "initialized"})
            for label in ("none", "all"):
                run(server, root, label)
        finally:
            process.terminate()
            process.wait(timeout=8)


if __name__ == "__main__":
    main()
