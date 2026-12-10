"""Exercise the portable Orca server on loopback in an isolated profile."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import sys

parser = argparse.ArgumentParser()
parser.add_argument("--portable", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
bundle = args.portable.resolve(strict=True)
cli = bundle / "resources/orcad-template/out/cli/index.js"
root = Path(tempfile.mkdtemp(prefix="orca-fixture-", dir=args.output))
repo = root / "fixture-repo"
repo.mkdir()
node = shutil.which("node")
assert node
env = {**os.environ, "ORCA_USER_DATA_PATH": str(root), "ORCA_BACKGROUND_LAUNCH": "1",
       "ORCA_APP_EXECUTABLE": str(bundle / "Orca.exe"), "CODEX_HOME": str(root / "empty-provider-profile")}
env.pop("OPENAI_API_KEY", None)
results = []
started = time.monotonic()

def git(*command):
    return subprocess.run(["git", "-C", str(repo), *command], capture_output=True, check=True)

def call(label, *command):
    row = dict(label=label, command=list(command), elapsed_ms=round((time.monotonic() - started) * 1000),
               utc=datetime.now(timezone.utc).isoformat())
    try:
        p = subprocess.run([node, str(cli), *command, "--json"], cwd=repo, env=env, capture_output=True,
                           timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
        row["exit"] = p.returncode
        try:
            row["response"] = json.loads(p.stdout)
        except ValueError:
            row["response"] = {"stdout_bytes": len(p.stdout), "stderr_bytes": len(p.stderr)}
    except subprocess.TimeoutExpired:
        row["timeout"] = True
    results.append(row)
    print(label, row.get("exit"), flush=True)
    return row.get("response", {})

git("init", "-q")
(repo / "seed.txt").write_text("fixture seed\n", encoding="utf-8")
git("add", "seed.txt")
git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]

with (root / "serve.log").open("wb") as log:
    server = subprocess.Popen([node, str(cli), "serve", "--bind", "127.0.0.1", "--port", str(port),
                               "--no-pairing", "--json"], cwd=root, env=env,
                              stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            assert server.poll() is None, "server exited"
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            raise TimeoutError("loopback listener did not bind")
        status = call("runtime", "status")
        assert status.get("ok") is True, status
        added = call("repo-add", "repo", "add", "--path", str(repo))
        pane = call("fixture-terminal", "terminal", "create", "--worktree", "path:" + str(repo),
                    "--title", "Isolated test coordinator")
        pane = pane.get("result", {})
        pane = pane.get("terminal", pane)
        handle = pane.get("handle") or pane.get("terminalHandle")
        assert handle, pane
        env["ORCA_TERMINAL_HANDLE"] = handle
        run = call("run-create", "orchestration", "run-create", "--objective", "Isolated fixture tasks", "--from", handle)
        assert run.get("ok") is True, run
        item = run["result"].get("run", run["result"])
        run_id = item.get("id") or item.get("runId")
        assert run_id, item
        call("run-use", "orchestration", "run-use", "--id", run_id)
        tasks = {}
        for title in ("A", "B"):
            task = call("task-" + title, "orchestration", "task-create", "--run", run_id, "--task-title", title,
                        "--spec", "Local fixture " + title)
            tasks[title] = task["result"]["taskId"]
        call("task-C", "orchestration", "task-create", "--run", run_id, "--task-title", "C", "--spec", "Verify A and B",
             "--deps", json.dumps([tasks["A"], tasks["B"]]))
        call("task-list", "orchestration", "task-list", "--run", run_id)
        for title in ("A", "B"):
            call("send-" + title, "orchestration", "send", "--run", run_id,
                 "--to", "run:" + run_id, "--subject", "fixture-" + title, "--body", "local-only")
        call("peek-before", "orchestration", "check", "--run", run_id, "--peek")
        call("consume-first", "orchestration", "check", "--run", run_id)
        call("consume-second", "orchestration", "check", "--run", run_id)
        call("peek-after", "orchestration", "check", "--run", run_id, "--peek")
        call("unknown-remote-target", "orchestration", "worker-start", "--run", run_id, "--task", tasks["A"],
             "--on", "nonexistent-fixture-environment", "--worktree", "new-top-level", "--agent", "codex")
        checkouts = {}
        for label, options in (("child", ["--parent-worktree", "path:" + str(repo)]),
                               ("top", ["--no-parent"])):
            receipt = call("worktree-" + label, "worktree", "create", "--name", "fixture-" + label, "--setup", "skip", *options)
            checkouts[label] = Path(receipt["result"]["worktree"]["path"])
        registered = git("worktree", "list", "--porcelain").stdout.decode("utf-8", errors="replace")
        results.append({"label": "git-worktrees", "registered": registered.count("worktree "),
                        "all_same_head": len({line for line in registered.splitlines() if line.startswith("HEAD ")}) == 1})
        worker = root / "marker.py"
        worker.write_text('import json, os, time\nfrom pathlib import Path\nstarted=time.time()\ntime.sleep(4)\nPath("worker-result.json").write_text(json.dumps({"pid":os.getpid(),"started":started,"finished":time.time()}))\n', encoding="utf-8")
        for label, checkout in checkouts.items():
            command = f'& "{sys.executable}" "{worker}"'
            call("terminal-work-" + label, "terminal", "create", "--worktree", "path:" + str(checkout),
                 "--title", "Fixture " + label, "--shell", "powershell.exe", "--command", command)
        markers = [path / "worker-result.json" for path in checkouts.values()]
        until = time.monotonic() + 12
        while time.monotonic() < until and not all(path.exists() for path in markers):
            time.sleep(.1)
        if all(path.exists() for path in markers):
            rows = [json.loads(path.read_bytes()) for path in markers]
            assert len({row["pid"] for row in rows}) == 2 and not (repo / "worker-result.json").exists()
            overlap = min(row["finished"] for row in rows) - max(row["started"] for row in rows)
            results.append({"label": "external-oracle", "passed": True, "processes": rows,
                            "overlap_seconds": max(0, round(overlap, 3)), "surface": "terminal process"})
        else:
            results.append({"label": "external-oracle", "passed": False, "observed_markers": sum(path.exists() for path in markers)})
        call("terminal-close", "terminal", "close", "--terminal", handle)
        call("terminal-list-after", "terminal", "list", "--worktree", "path:" + str(repo))
    finally:
        if server.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True, timeout=10)
        server.wait(timeout=10)
        (args.output / "portable-probe.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
