"""Check native Codex continuity across Herdr server restart in an isolated pane."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from uuid import uuid4


FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def launch(args, env, root, **kwargs):
    return subprocess.run(args, env=env, cwd=root, text=True, encoding="utf-8", errors="replace",
                          capture_output=True, creationflags=FLAGS, **kwargs)


def wait(check, seconds):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        result = check()
        if result:
            return result
        time.sleep(0.75)
    return None


def native_rollout(thread):
    stop = time.time() - 900
    sessions = Path.home() / ".codex/sessions"
    for folder in sorted(sessions.glob("*/*/*"), reverse=True)[:3]:
        for path in folder.glob(f"rollout-*-{thread}.jsonl"):
            if path.stat().st_mtime >= stop:
                return path
    raise FileNotFoundError(thread)


def recorded(row):
    events, usage, models, answers = [], {}, {}, []
    current = None
    for line in row.read_bytes().splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        p = record["payload"]
        if record["type"] == "event_msg" and p.get("type") in {"task_started", "task_complete", "turn_aborted"}:
            current = p["turn_id"]
            events.append({"kind": p["type"], "turn": current, "utc": record["timestamp"]})
        elif record["type"] == "turn_context":
            models[p["turn_id"]] = {"model": p.get("model"), "effort": p.get("effort")}
        elif record["type"] == "token_usage_record":
            usage[p["response_id"]] = {"turn": p["turn_id"], "usage": p["usage"]}
        elif record["type"] == "response_item" and p.get("role") == "assistant" and p.get("phase") == "final_answer":
            text = "".join(part.get("text", "") for part in p.get("content", []))
            answers.append({"turn": current, "text": text[:150]})
    return {"events": events, "usage": usage, "models": models, "answers": answers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--herdr", type=Path, required=True)
    parser.add_argument("--codex", type=Path)
    parser.add_argument("--local-codex", type=Path, help="Stage a test Codex launcher in the fixture directory")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", required=True)
    args = parser.parse_args()
    root = args.work.resolve()
    root.mkdir()
    codex_dir = root / "codex-fixture"
    codex_dir.mkdir()
    if args.local_codex:
        shutil.copy2(args.local_codex.resolve(strict=True), codex_dir / "codex.exe")
    config = root / "config.toml"
    config.write_text('[terminal]\ndefault_shell = "cmd.exe"\n[session]\nresume_agents_on_restore = true\n[update]\nmanifest_check = false\n', encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CODEX_", "HERDR_")) and k != "OPENAI_API_KEY"}
    env.update(HERDR_CONFIG_PATH=str(config), XDG_CONFIG_HOME=str(root / "config"), XDG_STATE_HOME=str(root / "state"))
    marker = "HDR-" + uuid4().hex[:12]
    codex = str(args.codex.resolve(strict=True)) if args.codex else "codex"
    seed_binary = str(codex_dir / "codex.exe") if args.local_codex else codex
    launch_args = ["--model", args.model, "-c", f"model_reasoning_effort={args.effort}", "--disable", "hooks", "--disable", "plugins"]
    seed = launch([seed_binary, "exec", "--json", "--skip-git-repo-check", "--sandbox", "read-only", *launch_args,
                   f"Remember the synthetic token {marker}. Reply exactly SEEDED. No tools."], env, codex_dir, timeout=75)
    rows = [json.loads(line) for line in seed.stdout.splitlines() if line.startswith("{")]
    assert seed.returncode == 0 and any(row["type"] == "turn.completed" for row in rows), (seed.returncode, [row["type"] for row in rows])
    thread = next(r["thread_id"] for r in rows if r["type"] == "thread.started")
    rollout = native_rollout(thread)
    data = {"thread": thread, "marker": marker}
    cmd = [str(args.herdr), "--session", "hdr-live-" + uuid4().hex[:10]]
    process = None

    def cli(*parts):
        reply = launch([*cmd, *parts], env, root, timeout=12)
        try:
            return {"exit": reply.returncode, "body": json.loads(reply.stdout or reply.stderr)}
        except ValueError:
            return {"exit": reply.returncode, "body": (reply.stdout or reply.stderr)[:400]}

    def start(label):
        with (root / f"server-{label}.log").open("w", encoding="utf-8") as log:
            server = subprocess.Popen([*cmd, "server"], env=env, cwd=root, stdin=subprocess.DEVNULL,
                                      stdout=log, stderr=log, creationflags=FLAGS)
        assert wait(lambda: not cli("workspace", "list")["exit"], 16), label
        return server

    def stop(server):
        cli("server", "stop")
        try:
            return server.wait(timeout=8)
        except subprocess.TimeoutExpired:
            server.terminate()
            return server.wait(timeout=5)

    def pane_send(pane, prompt):
        assert cli("pane", "send-text", pane, prompt)["exit"] == 0
        time.sleep(1.2)
        assert cli("pane", "send-keys", pane, "Enter")["exit"] == 0

    def ask(pane, suffix):
        expected = suffix + " " + marker
        baseline = recorded(rollout)
        count = len(baseline["answers"])
        prompt = f"Return exactly {suffix} followed by a space and the synthetic token from the first request. No tools."
        delivery = cli("agent", "prompt", pane, prompt)
        if delivery["exit"]:
            pane_send(pane, prompt)
        if not wait(lambda: len(recorded(rollout)["events"]) > len(baseline["events"]), 6):
            cli("pane", "send-keys", pane, "Enter")
        found = wait(lambda: next((a for a in recorded(rollout)["answers"][count:] if expected in a["text"]), None), 35)
        screen = cli("pane", "read", pane, "--source", "recent", "--lines", "12") if not found else None
        return {"expected": expected, "native_match": found, "submission_exit": delivery["exit"], "screen_if_missing": screen}

    try:
        process = start("before")
        created = cli("workspace", "create", "--cwd", str(codex_dir), "--label", "native-codex")
        pane = created["body"]["result"]["root_pane"]["pane_id"]
        data["pane"] = pane
        data["start"] = cli("pane", "run", pane, subprocess.list2cmdline([codex, "resume", thread, *launch_args, "--no-alt-screen"]))
        time.sleep(4)
        data["before"] = ask(pane, "BEFORE")
        data["process_before"] = cli("pane", "process-info", "--pane", pane)
        if data["before"]["native_match"]:
            # Report the genuine native ID. Herdr still decides and executes restoration.
            data["resume_report"] = cli("pane", "report-agent", pane, "--source", "fixture-observer", "--agent", "Codex",
                                        "--state", "idle", "--agent-session-id", thread, "--", codex, "resume", thread,
                                        *launch_args, "--no-alt-screen")
            data["server_stop"] = stop(process)
            process = start("after")
            data["after_layout"] = cli("pane", "list")
            time.sleep(4)
            data["process_after"] = cli("pane", "process-info", "--pane", pane)
            data["after"] = ask(pane, "AFTER")
    finally:
        if process and process.poll() is None:
            data["last_server_stop"] = stop(process)
        data["native_rollout"] = recorded(rollout)
        (root / "result.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print({key: data.get(key) for key in ("before", "after", "server_stop", "last_server_stop")}, flush=True)


if __name__ == "__main__":
    main()
