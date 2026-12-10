"""Measure the pinned Superpowers batching rule with real native implementers and reviewers."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "openai-codex/kanit"))
from e00_audit import audit_source, sums
from e00_live import EFFORT, MODEL, Server, detail_for_run, rollout_subset, save
from j07_native_live import call_evidence


FILES = ("alpha", "beta", "gamma")
SPEC = "For each assigned Python module define clamp(value): values below zero return 0, values above 9 return 9, all other integers are unchanged. No imports."
ARMS = {
    "batch": "One fresh implementer for all three files, then one fresh reviewer for the three outputs together.",
    "separate": "For each of alpha, beta and gamma execute one fresh implementer followed by a fresh reviewer for that single output. Complete one file's review before starting the next implementer.",
}


def accept(delivery):
    expected = {n: min(9, max(0, n)) for n in [-15, -1, 0, 2, 8, 9, 10, 50]}
    results = {}
    for name in FILES:
        try:
            body = delivery[name]
            tree = ast.parse(body)
            assert all(isinstance(n, (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Call,
                                     ast.Name, ast.Load, ast.Constant, ast.If, ast.Compare, ast.Lt, ast.Gt, ast.LtE,
                                     ast.GtE, ast.IfExp, ast.UnaryOp, ast.USub, ast.Expr, ast.Store, ast.Assign,
                                     ast.Eq, ast.GtE, ast.LtE)) for n in ast.walk(tree))
            scope = {"__builtins__": {"min": min, "max": max}}
            exec(compile(tree, name + ".py", "exec"), scope)
            actual = {n: scope["clamp"](n) for n in expected}
            results[name] = {"cases_passed": sum(actual[n] == expected[n] for n in expected),
                             "sha256": hashlib.sha256(body.encode()).hexdigest()}
        except (AssertionError, TypeError, KeyError, SyntaxError, ValueError, NameError) as error:
            results[name] = {"cases_passed": 0, "error_type": type(error).__name__}
    return results


def run(server, root, label, batching):
    directory = root / label
    directory.mkdir()
    (directory / "batching.md").write_text(batching, encoding="utf-8")
    thread = server.call("thread/start", {"cwd": str(directory), "model": MODEL, "modelProvider": "openai",
                                         "approvalPolicy": "never", "sandbox": "read-only"})["thread"]["id"]
    prompt = ("Execute the Superpowers subagent-driven-development batching comparison. Here is the pinned batching reference.\n\n"
              + batching + "\n\n" + SPEC + " Target modules are alpha.py, beta.py, gamma.py. " + ARMS[label]
              + " Each implementer returns source without file or shell tools. Each reviewer is independent, gets the exact relevant source and requirements, "
                "returns findings or approval, and uses no shell, web or file tools. Use native spawn_agent with fork_turns none, "
                "gpt-6.2-sol and medium for every child. Name workers with implement_ or review_ prefixes. "
                "After each reviewer, fix a material issue if needed. Do not use a Goal or any other tools. "
                "Return exactly one JSON object with alpha, beta and gamma source strings. Only the task review phase is measured.")
    offset = len(server.events)
    began = time.monotonic()
    schema = {"type": "object", "properties": {n: {"type": "string"} for n in FILES}, "required": list(FILES), "additionalProperties": False}
    turn = server.call("turn/start", {"threadId": thread, "model": MODEL, "effort": EFFORT, "outputSchema": schema,
                                    "input": [{"type": "text", "text": prompt}]})["turn"]["id"]
    print(label, "started", thread, flush=True)

    def done(row):
        return row.get("method") == "turn/completed" and row["params"]["threadId"] == thread

    try:
        terminal = next((v for _, v in server.events[offset:] if done(v)), None) or server.wait(done, 215)
    except TimeoutError:
        server.call("turn/interrupt", {"threadId": thread, "turnId": turn})
        terminal = server.wait(done, 15)
    path, activities, answers = detail_for_run(server, thread)
    seen, sources = set(), []
    sessions = [("/root", thread, path)]
    for item in activities:
        if item["kind"] == "started" and item["agentThreadId"] not in seen:
            child = item["agentThreadId"]
            sessions.append((item["agentPath"], child, detail_for_run(server, child)[0]))
            seen.add(child)
    for index, (agent, tid, source) in enumerate(sessions):
        file = f"rollout-{index}.json"
        rollout_subset(source, directory / file)
        record = audit_source(directory, {"agent_path": agent, "thread_id": tid, "file": file}, turn)
        record["calls"] = call_evidence(source, turn)["calls"]
        sources.append(record)
    try:
        delivery = json.loads(answers[-1])
    except (ValueError, IndexError):
        delivery = {}
    responses = [r for source in sources for r in source["responses"]]
    assert len(responses) == len({r["response_id"] for r in responses})
    evidence = {"label": label, "seconds": round(time.monotonic() - began, 3), "status": terminal["params"]["turn"]["status"],
                "reference_sha256": hashlib.sha256(batching.encode()).hexdigest(), "acceptance": accept(delivery),
                "sources": sources, "activities": activities, "usage": sums(responses), "response_count": len(responses)}
    save(directory / "result.json", evidence)
    print(label, evidence["status"], evidence["response_count"], {n: v["cases_passed"] for n, v in evidence["acceptance"].items()}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    root = args.work.resolve()
    root.mkdir()
    reference = (args.source / "skills/subagent-driven-development/references/batching.md").read_text("utf-8")
    cmd = [str(args.codex), "app-server", "--listen", "stdio://", "--disable", "hooks", "--disable", "plugins",
           "--enable", "multi_agent_v2", "-c", "features.code_mode=false", "-c", "mcp_servers={}",
           "-c", "features.multi_agent_v2_dynamic_tools=false", "-c", "agents.max_threads=8"]
    with (root / "stderr.log").open("w", encoding="utf-8") as log, subprocess.Popen(
        cmd, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        server = Server(process)
        try:
            server.call("initialize", {"clientInfo": {"name": "superpowers-batch-live", "version": "1"},
                                       "capabilities": {"experimentalApi": True}})
            server.send({"method": "initialized"})
            for label in ARMS:
                run(server, root, label, reference)
        finally:
            process.terminate()
            process.wait(timeout=8)


if __name__ == "__main__":
    main()
