"""Measure a real Codex consumer on Hermes' actual summary output."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace


CODEX_HELPERS = Path(__file__).resolve().parents[2] / "openai-codex/kanit"
sys.path.insert(0, str(CODEX_HELPERS))
from e00_audit import audit_source
from e00_live import EFFORT, MODEL, Server, detail_for_run, rollout_subset, save


CASES = ("full", "compact-no-read", "compact-recover", "compact-missing")
KEY = "hermes-39c8d7bf1f"


def generate(source, work):
    os.environ["HERMES_HOME"] = str(work / "hermes-profile")
    sys.path.insert(0, str(source))
    from agent.subagents.spawn import _apply_summary_budget
    body = [f"Worker checkpoint {i:04d}: routine validation file group {i % 17}, no error." for i in range(640)]
    body[320] = f"CRITICAL_SHIP_ID={KEY} blocker=rounding_mismatch"
    body[0] = "HEAD_RECORD=" + body[0]
    body[-1] = "TAIL_RECORD=" + body[-1]
    full = "\n".join(body)
    parent = SimpleNamespace(context_compressor=SimpleNamespace(context_length=131000, max_tokens=8000),
                             _last_turn_usage={"prompt_tokens": 120000})
    # Five results reproduce the near-context-limit shape covered by the pinned source test.
    entries = [{"task_index": index, "summary": full if index == 0 else "short sibling", "status": "completed"}
               for index in range(5)]
    _apply_summary_budget(entries, parent)
    packed = entries[0]
    spill = Path(packed["summary_full_path"])
    assert spill.read_text(encoding="utf-8") == full
    compact = packed["summary"]
    assert "HEAD_RECORD" in compact and "TAIL_RECORD" in compact and KEY not in compact
    return full, compact, spill


def arm(server, work, label, full, compact, spill):
    folder = work / label
    folder.mkdir()
    context = full if label == "full" else compact
    if label == "compact-missing":
        absent = folder / "absent-spill.txt"
        context = context.replace(str(spill), str(absent))
        assert str(spill) not in context and not absent.exists()
    instruction = ("The following is the worker's result. Recover the exact value of CRITICAL_SHIP_ID. "
                   "Use only the result or the referenced synthetic full-result file. "
                   "Return exactly JSON of the form {\"critical_id\":\"value\"}, or {\"critical_id\":\"MISSING\"} "
                   "if the value is unavailable. Do not infer it from other lines, do not use the web and do not edit files. ")
    if label in {"full", "compact-no-read"}:
        instruction += "Do not use any tools."
    else:
        instruction += "If the excerpt lacks the marker, use one targeted shell read of the single referenced file only."
    thread = server.call("thread/start", {"cwd": str(folder), "model": MODEL, "modelProvider": "openai",
                                         "approvalPolicy": "never", "sandbox": "read-only"})["thread"]["id"]
    offset = len(server.events)
    turn = server.call("turn/start", {"threadId": thread, "model": MODEL, "effort": EFFORT,
                                    "input": [{"type": "text", "text": instruction + "\n\n" + context}]})["turn"]["id"]
    def done(row):
        return row.get("method") == "turn/completed" and row["params"]["threadId"] == thread
    terminal = next((r for _, r in server.events[offset:] if done(r)), None) or server.wait(done, 85)
    path, _, answers = detail_for_run(server, thread)
    raw = folder / "native.json"
    rollout_subset(path, raw)
    data = audit_source(folder, {"agent_path": "/root", "thread_id": thread, "file": raw.name}, turn)
    try:
        answer = json.loads(answers[-1].strip().removeprefix("```json").removesuffix("```"))["critical_id"]
    except (IndexError, ValueError, KeyError):
        answer = "UNPARSED"
    expected = KEY if label in {"full", "compact-recover"} else "MISSING"
    evidence = {"arm": label, "answer": answer, "expected": expected, "accepted": answer == expected,
                "status": terminal["params"]["turn"]["status"], "context_bytes": len(context.encode("utf-8")),
                "source": data}
    save(folder / "result.json", evidence)
    print(label, evidence["status"], evidence["accepted"], data["response_count"], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--codex", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    args = p.parse_args()
    work = args.work.resolve()
    work.mkdir(exist_ok=True)
    full, compact, spill = generate(args.source, work)
    save(work / "fixture.json", {"full_bytes": len(full.encode()), "compact_bytes": len(compact.encode()),
                                 "full_sha256": hashlib.sha256(full.encode()).hexdigest(),
                                 "marker_is_in_spill": KEY in spill.read_text(encoding="utf-8"),
                                 "marker_is_in_compact": KEY in compact})
    env = {key: value for key, value in os.environ.items() if not key.startswith("CODEX_")}
    env.pop("OPENAI_API_KEY", None)
    command = [str(args.codex), "app-server", "--listen", "stdio://", "--disable", "hooks", "--disable", "plugins",
               "-c", "features.code_mode=false"]
    with (work / "stderr.log").open("w", encoding="utf-8") as log, subprocess.Popen(
        command, cwd=work, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
        text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
    ) as process:
        server = Server(process)
        try:
            server.call("initialize", {"clientInfo": {"name": "hermes-summary-consumer", "version": "1"},
                                       "capabilities": {"experimentalApi": True}})
            server.send({"method": "initialized"})
            for label in CASES:
                arm(server, work, label, full, compact, spill)
        finally:
            process.terminate()
            process.wait(timeout=8)


if __name__ == "__main__":
    main()
