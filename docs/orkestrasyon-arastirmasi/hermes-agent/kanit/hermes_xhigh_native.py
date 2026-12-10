"""Run Hermes' own provider and delegate two arithmetic tasks using an isolated signed-in profile."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from ruamel.yaml import YAML

checkout, profile, output = (Path(arg).resolve() for arg in sys.argv[1:])
output.mkdir()

PROMPT = """HER-AUDIT-PARENT. Use delegate_task exactly once with two tasks in one call. Give each child only its stated goal and no context, use the same inherited model. The first goal is: HER-CHILD-VALIDATION. Count strictly positive values of [-2, 0, 4, 7]. Return only the integer. The second goal is: HER-CHILD-PRICING. Compute the sum of squares of 4 and 7. Return only the integer. Do not compute either yourself or retry. After both answers, return exactly the JSON object with keys validation, pricing, total; total is the sum. No markdown."""

TRACE_HOOK = """
import json
import os
from threading import Lock
import time
from pathlib import Path
import httpx

original_send = httpx.Client.send
guard = Lock()
target = Path(os.environ["HERMES_BENCH_TRACE"])

def emit(data):
    with guard:
        with target.open("a", encoding="utf-8") as log:
            log.write(json.dumps(data) + "\\n")

def checked_send(self, request, *args, **kwargs):
    is_response = request.url.host in ("chatgpt.com", "api.openai.com") and request.url.path.endswith("/responses")
    if not is_response:
        return original_send(self, request, *args, **kwargs)
    body = json.loads(request.content)
    text = json.dumps(body.get("input"))
    before = time.monotonic_ns()
    emit({
        "id": before, "event": "request", "host": request.url.host, "path": request.url.path,
        "model": body.get("model"), "effort": (body.get("reasoning") or {}).get("effort"),
        "parent_fixture": "HER-AUDIT-PARENT" in text,
        "validation_fixture": "HER-CHILD-VALIDATION" in text,
        "pricing_fixture": "HER-CHILD-PRICING" in text,
        "has_tool_output": "function_call_output" in text,
        "delegate_tool": any(t.get("name") == "delegate_task" for t in body.get("tools", [])),
    })
    response = original_send(self, request, *args, **kwargs)
    emit({"id": before, "event": "headers", "at": time.monotonic_ns(), "status": response.status_code})
    return response

httpx.Client.send = checked_send
"""

def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def stored_usage(before):
    db = profile / "state.db"
    if not db.is_file():
        return []
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as con:
        con.row_factory = sqlite3.Row
        table_meta = con.execute("PRAGMA table_info(sessions)").fetchall()
        names = {row["name"] for row in table_meta}
        cols = ["id", "source", "parent_session_id", "model", "started_at", "ended_at", "end_reason",
                "input_tokens", "output_tokens", "cache_read_tokens", "reasoning_tokens", "api_call_count"]
        cols = [col for col in cols if col in names]
        if "started_at" not in cols:
            return []
        return [dict(row) for row in con.execute(
            f"SELECT {', '.join(cols)} FROM sessions WHERE started_at >= ? ORDER BY started_at", (before,)
        )]


def run():
    cfg = profile / "config.yaml"
    before_config = cfg.read_bytes()
    config = YAML(typ="safe").load(before_config.decode("utf-8")) or {}
    config.update({
        "model": {"default": "gpt-6.2-sol", "provider": "openai-codex", "openai_runtime": "codex_responses"},
        "agent": {"reasoning_effort": "xhigh", "auto_recovery_cycles": 0, "api_max_retries": 0, "max_turns": 6},
        "delegation": {"max_concurrent_children": 2, "oneshot_max_children": 0, "max_spawn_depth": 1,
                       "max_iterations": 2, "prefix_stagger_seconds": 0, "inherit_mcp_toolsets": False,
                       "fallback_providers": []},
        "fallback_providers": [],
        "plugins": {"enabled": [], "disabled": ["qqbot", "weixin"]},
        "memory": {"memory_enabled": False, "user_profile_enabled": False},
    })
    env = os.environ.copy()
    for key in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_OAUTH_TOKEN", "OPENROUTER_API_KEY"):
        env.pop(key, None)
    since = datetime.now(timezone.utc).timestamp()
    try:
        cfg.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        with TemporaryDirectory(prefix="hermes-bench-httpx-") as scratch:
            work = Path(scratch)
            (work / "sitecustomize.py").write_text(TRACE_HOOK, encoding="utf-8")
            env.update({
                "HERMES_HOME": str(profile),
                "HERMES_BENCH_TRACE": str(output / "wire-trace.jsonl"),
                "PYTHONPATH": os.pathsep.join((scratch, str(checkout))), "PYTHONUTF8": "1",
                "PYTHONUNBUFFERED": "1", "NO_COLOR": "1", "TERM": "dumb",
            })
            command = [sys.executable, "-B", "-m", "hermes_cli.main", "-z", PROMPT,
                       "--provider", "openai-codex", "-m", "gpt-6.2-sol", "--reasoning", "xhigh",
                       "-t", "delegation", "--usage-file", str(output / "parent-usage.json")]
            print("Hermes native provider probe started", flush=True)
            with (output / "stdout.log").open("wb") as out, (output / "stderr.log").open("wb") as err:
                result = subprocess.run(command, cwd=scratch, env=env, stdin=subprocess.DEVNULL,
                                        stdout=out, stderr=err, timeout=220, check=False)
            dump(output / "result.json", {"returncode": result.returncode, "sessions": stored_usage(since)})
            print("Hermes exit:", result.returncode, flush=True)
    finally:
        cfg.write_bytes(before_config)


if __name__ == "__main__":
    run()
