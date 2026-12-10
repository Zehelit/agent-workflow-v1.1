"""Exercise a bounded live T3 Code server with an existing Codex CLI login."""

import argparse
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener


FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--t3", type=Path, required=True)
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--mode", choices=("blocking", "background"), action="append")
    parser.add_argument("--yield-background", action="store_true",
                        help="End the first parent turn after enqueueing so delivery can wake a new turn")
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", choices=("low", "medium", "high", "xhigh", "max", "ultra"), required=True)
    args = parser.parse_args()
    root = args.work.resolve()
    root.mkdir()
    state, project, profile = (root / label for label in ("t3", "project", "profile"))
    for path in (state / "userdata", project, profile):
        path.mkdir(parents=True)
    for git in (["init", "-q", "-b", "main"], ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                                              "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "seed"]):
        subprocess.run(["git", *git], cwd=project, check=True)
    write(state / "userdata/settings.json", {"providerInstances": {"codex": {"driver": "codex", "displayName": "Fixture Codex CLI",
          "config": {"setupMode": "existing", "binaryPath": str(args.codex), "homePath": str(Path.home() / ".codex"),
                     "launchArgs": "--disable hooks --disable plugins"}}}})
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CODEX_", "T3CODE_")) and k != "OPENAI_API_KEY"}
    env.update(T3CODE_HOME=str(state), DO_NOT_TRACK="1", T3CODE_TELEMETRY_DISABLED="1")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    exe = str(args.t3)

    def cli(label, *options, timeout=25):
        start = time.monotonic()
        try:
            p = subprocess.run([exe, *options, "--base-dir", str(state)], cwd=project, env=env, capture_output=True,
                               timeout=timeout, encoding="utf-8", errors="replace", creationflags=FLAGS)
            try:
                output = json.loads(p.stdout)
            except ValueError:
                output = {"stdout_tail": p.stdout[-500:], "stderr_tail": p.stderr[-500:]}
            result = {"seconds": round(time.monotonic() - start, 3), "exit": p.returncode, "value": output}
        except subprocess.TimeoutExpired:
            result = {"seconds": round(time.monotonic() - start, 3), "timed_out": True}
        write(root / (label + ".json"), result)
        print(label, result.get("exit"), result.get("timed_out", False), flush=True)
        return result

    goal = ("T3 isolated arithmetic fixture. Call the T3 orchestrator delegate_task tool, not a native child, using "
            "your own Codex provider/model for a single subtask. The child computes the sum of the squares of 4 and 7 "
            "and should return just the integer. Use no shell or other external tools. ")
    with (root / "server.log").open("w", encoding="utf-8") as log, subprocess.Popen(
        [exe, "serve", "--host", "127.0.0.1", "--port", str(port), "--base-dir", str(state), "--no-browser"],
        cwd=project, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=FLAGS,
    ) as server:
        try:
            begin = time.monotonic()
            opener = build_opener(ProxyHandler({}))
            while time.monotonic() - begin < 30:
                assert server.poll() is None
                try:
                    with opener.open(f"http://127.0.0.1:{port}/.well-known/t3/environment", timeout=2) as response:
                        write(root / "environment.json", json.load(response))
                    break
                except (URLError, TimeoutError):
                    time.sleep(0.25)
            assert cli("project", "project", "add", str(project), "--title", "Temporary T3 fixture")["exit"] == 0
            for mode in args.mode or ("blocking", "background"):
                if mode == "blocking":
                    behavior = "Use blocking mode. Wait for the result and report the returned integer."
                elif args.yield_background:
                    behavior = ("Use background mode. After the dispatch operation returns the task identifier, "
                                "end this first turn with exactly QUEUED. Do not call status, wait, or dispatch "
                                "another task. When the application wakes you with the result on a later turn, "
                                "reply with exactly the returned integer.")
                else:
                    behavior = ("Use background mode and follow the tool's instructions for terminal delivery. "
                                "Report the exact returned integer only after the completion notice.")
                prompt = goal + behavior
                model_option = ["--option", f"reasoningEffort={args.effort}"]
                receipt = cli(mode, "thread", "start", "--provider", "codex", "--model", args.model,
                              *model_option, "--json", "--wait", ".", prompt, timeout=105)
                parent = receipt.get("value", {}).get("threadId")
                if mode == "background" and parent:
                    db = state / "userdata/statev2.sqlite"
                    samples = []
                    deadline = time.monotonic() + 85
                    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
                        while time.monotonic() < deadline:
                            workers = conn.execute("SELECT status,completion_delivery_state FROM orchestration_v2_projection_subagents WHERE thread_id=?", (parent,)).fetchall()
                            parent_runs = conn.execute("SELECT status FROM orchestration_v2_projection_runs WHERE thread_id=? ORDER BY ordinal", (parent,)).fetchall()
                            state_view = {"workers": workers, "parent_runs": parent_runs}
                            if not samples or state_view != samples[-1]["state"]:
                                samples.append({"elapsed": round(85 - (deadline - time.monotonic()), 3), "state": state_view})
                            if workers and all(s in {"completed", "failed", "cancelled"} for s, _ in workers) and len(parent_runs) > 1 and parent_runs[-1] == ("completed",):
                                break
                            time.sleep(1)
                    write(root / "background-observation.json", samples)
        finally:
            if server.poll() is None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True, timeout=12)
            server.wait(timeout=10)
            write(root / "cleanup.json", {"pid": server.pid, "exit": server.returncode})


if __name__ == "__main__":
    main()
