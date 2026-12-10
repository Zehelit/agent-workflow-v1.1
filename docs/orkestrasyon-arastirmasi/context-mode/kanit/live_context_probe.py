"""Compare raw host tool output and Context Mode on a fixed synthetic log."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "openai-codex/kanit"))
from e00_audit import audit_source
from e00_live import EFFORT, MODEL, Server, detail_for_run, events_for_run, rollout_subset, save


STYLES = {"raw": "First use the normal PowerShell shell tool to run python -B emit.py; "
                 "then print its actual process code as EXIT_STATUS=$LASTEXITCODE in the same command, without filtering the log. "
                 "If the tool response truncates the log, you may make one targeted search of trace.log.",
          "indexed": "First use the Context Mode ctx_execute tool, language javascript, with code that runs "
                     "python -B emit.py via node:child_process spawnSync, prints its actual status as EXIT_STATUS, "
                     "then prints stdout unfiltered. Then use the Context Mode ctx_search tool in the same "
                     "session for CRITICAL_CHECKOUT. Do not use the Codex shell tool."}
TASK = ("Diagnose this synthetic checkout log. Return exactly JSON with critical_id (the exact ID on the "
        "CRITICAL_CHECKOUT record in the middle of trace.log) and exit_code (actual exit status of emit.py). "
        "Read only the fixture in this working directory, use no network and don't edit anything.")
SCHEMA = {"type": "object", "properties": {"critical_id": {"type": "string"}, "exit_code": {"type": "integer"}},
          "required": ["critical_id", "exit_code"], "additionalProperties": False}


def input_fixture(root, experiment):
    fixture = root / experiment
    fixture.mkdir()
    number = 1 if experiment.startswith("p1") else 2
    key = hashlib.sha256(f"context-mode-fixture-{number}".encode()).hexdigest()[:12]
    lines = [f"[{i:04d}] DEBUG checkout substep status=ok unit={i%13}; fixture batch {i%7}" for i in range(1250)]
    lines[625] = f"[0625] CRITICAL_CHECKOUT id={key} checkout-rules=reject"
    data = ("\n".join(lines) + "\n").encode("utf-8")
    (fixture / "trace.log").write_bytes(data)
    (fixture / "emit.py").write_text("from pathlib import Path\nprint(Path('trace.log').read_text(), end='')\nraise SystemExit(17)\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(fixture), "init", "-q"], check=True)
    return fixture, {"critical_id": key, "exit_code": 17}, hashlib.sha256(data).hexdigest(), len(data)


def start_settings(binary, bundle, experiment, style):
    cmd = [str(binary), "app-server", "--listen", "stdio://", "--disable", "hooks", "--disable", "plugins",
           "-c", "features.code_mode=false"]
    servers = "{}"
    if style == "indexed":
        node = shutil.which("node")
        servers = ("{ context-mode = { required = true, enabled_tools = [\"ctx_execute\", \"ctx_search\"], "
                   "default_tools_approval_mode = \"approve\", command = " + json.dumps(node)
                   + ", args = " + json.dumps([str(bundle / "server.mjs")])
                   + ", cwd = " + json.dumps(str(experiment))
                   + ", env = { CONTEXT_MODE_DATA_DIR = " + json.dumps(str(experiment / "index"))
                   + ", CLAUDE_PROJECT_DIR = " + json.dumps(str(experiment)) + " } } }")
    return cmd + ["-c", "mcp_servers=" + servers]


def run(binary, bundle, root, experiment):
    cwd, expected, log_hash, log_bytes = input_fixture(root, experiment)
    style = experiment.split("-")[1]
    cmd = start_settings(binary, bundle, cwd, style)
    began = time.monotonic()
    env = {key: value for key, value in os.environ.items() if not key.startswith("CODEX_")}
    env.pop("OPENAI_API_KEY", None)
    with (cwd / "stderr.log").open("w", encoding="utf-8") as log, subprocess.Popen(
        cmd, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        server = Server(process)
        try:
            server.call("initialize", {"clientInfo": {"name": "context-mode-fixture", "version": "1"},
                                       "capabilities": {"experimentalApi": True}})
            server.send({"method": "initialized"})
            thread = server.call("thread/start", {"cwd": str(cwd), "model": MODEL, "modelProvider": "openai",
                                               "approvalPolicy": "never", "sandbox": "read-only"})["thread"]["id"]
            catalog = server.call("mcpServerStatus/list", {"threadId": thread, "limit": 50})
            tools = {entry["name"]: sorted(entry.get("tools", {})) for entry in catalog.get("data", [])}
            save(cwd / "mcp-tools.json", tools)
            if style == "indexed" and not {"ctx_execute", "ctx_search"} <= set(tools.get("context-mode", [])):
                raise RuntimeError("Context Mode tools were not loaded")
            print(experiment, "started", thread, flush=True)
            offset = len(server.events)
            turn = server.call("turn/start", {"threadId": thread, "model": MODEL, "effort": EFFORT, "outputSchema": SCHEMA,
                                            "input": [{"type": "text", "text": TASK + "\n" + STYLES[style]}]})["turn"]["id"]
            def done(row):
                return row.get("method") == "turn/completed" and row["params"]["threadId"] == thread
            try:
                terminal = next((r for _, r in server.events[offset:] if done(r)), None) or server.wait(done, 110)
            except TimeoutError:
                server.call("turn/interrupt", {"threadId": thread, "turnId": turn})
                terminal = server.wait(done, 12)
            path, activities, answers = detail_for_run(server, thread)
            before = log_hash == hashlib.sha256((cwd / "trace.log").read_bytes()).hexdigest()
            rollout_subset(path, cwd / "rollout.json")
            source = audit_source(cwd, {"agent_path": "/root", "thread_id": thread, "file": "rollout.json"}, turn)
            tool_rows = tool_outputs(path, expected["critical_id"])
            try:
                answer = json.loads(answers[-1])
            except (ValueError, IndexError):
                answer = None
            result = {"arm": experiment, "style": style, "seconds": round(time.monotonic() - began, 3),
                      "status": terminal["params"]["turn"]["status"], "accepted": answer == expected and before,
                      "expected": expected, "answer": answer, "fixture_sha256": log_hash, "fixture_bytes": log_bytes,
                      "activities": activities, "source": source, "tool_output_records": tool_rows,
                      "mcp_tool_counts": {"context_mode": len(tools.get("context-mode", [])),
                                          "other_servers": len(tools) - int("context-mode" in tools)}}
            save(cwd / "result.json", result)
            save(cwd / "app-events.json", events_for_run(server.events[offset:]))
            print(experiment, result["status"], result["accepted"], source["response_count"], flush=True)
        finally:
            process.terminate()
            process.wait(timeout=8)


def tool_outputs(path, marker):
    calls = {}
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            p = row["payload"]
            if row["type"] != "response_item":
                continue
            if p.get("type") in {"function_call", "custom_tool_call"}:
                code = p.get("arguments", p.get("input", ""))
                tools = sorted(set(re.findall(r"mcp__context_mode__(\w+)", str(code))))
                calls[p["call_id"]] = {"name": p.get("name"), "call_id": p["call_id"], "context_mode_calls": tools}
            elif p.get("type") in {"function_call_output", "custom_tool_call_output"} and p.get("call_id") in calls:
                body = p.get("output", "")
                representation = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
                calls[p["call_id"]].update(rollout_output_bytes=len(representation.encode("utf-8")),
                                           marker_in_rollout_output=marker in representation,
                                           approval_refused="requires approval, but approval policy is never" in representation,
                                           truncation_in_rollout_output="truncated" in representation.lower())
    return list(calls.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--arm", action="append", choices=("p1-raw", "p1-indexed", "p2-indexed", "p2-raw"))
    args = parser.parse_args()
    root = args.work.resolve()
    root.mkdir()
    for experiment in args.arm or ("p1-raw", "p1-indexed", "p2-indexed", "p2-raw"):
        run(args.binary, args.bundle, root, experiment)
