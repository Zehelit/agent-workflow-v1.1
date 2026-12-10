"""Run two Codex workers through an isolated Orca loopback runtime."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time


TASKS = {"validation": ("Count strictly positive values in [-2,0,4,7].", "2"),
         "pricing": ("Find the sum of the squares of 4 and 7.", "65")}


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class Probe:
    def __init__(self, bundle, root, model, effort):
        self.root = root
        self.repo = root / ("fixture-" + root.name)
        self.repo.mkdir()
        self.cli = [shutil.which("node"), str(bundle / "resources/orcad-template/out/cli/index.js")]
        self.model, self.effort = model, effort
        self.file_wait_seconds = 90
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CODEX_", "ORCA_"))}
        self.env.update(ORCA_USER_DATA_PATH=str(root / "profile"), ORCA_BACKGROUND_LAUNCH="1",
                        ORCA_APP_EXECUTABLE=str(bundle / "Orca.exe"))

    def git(self, *command):
        return subprocess.check_output(["git", "-C", str(self.repo), *command], text=True).strip()

    def call(self, label, *command, timeout=35):
        started = time.monotonic()
        result = subprocess.run([*self.cli, *command, "--json"], cwd=self.repo, env=self.env,
                                capture_output=True, timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            record = json.loads(result.stdout)
        except ValueError:
            record = {"stdout_bytes": len(result.stdout), "stderr_bytes": len(result.stderr)}
        write(self.root / f"{label}.json", {"seconds": round(time.monotonic() - started, 3),
                                          "exit": result.returncode, "response": record})
        print(label, result.returncode, record.get("ok"), flush=True)
        return record

    def inspect(self, result):
        assert result.get("ok") is True, result
        return result["result"]

    def run(self, settlement_control=None):
        self.git("init", "-q")
        (self.repo / "seed.txt").write_text("Orca isolated arithmetic worker fixture\n", encoding="utf-8")
        self.git("add", "seed.txt")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "seed")
        self.inspect(self.call("runtime", "status"))
        self.inspect(self.call("repository", "repo", "add", "--path", str(self.repo)))
        pane = self.inspect(self.call("coordinator", "terminal", "create", "--worktree", "path:" + str(self.repo),
                                     "--title", "Isolated live fixture coordinator"))
        pane = pane.get("terminal", pane)
        coordinator = pane.get("handle") or pane.get("terminalHandle")
        self.env["ORCA_TERMINAL_HANDLE"] = coordinator
        opened = self.inspect(self.call("run", "orchestration", "run-create", "--objective", "Isolated arithmetic workers",
                                       "--from", coordinator))
        run = opened.get("run", opened)
        run_id = run.get("id") or run["runId"]
        self.inspect(self.call("run-use", "orchestration", "run-use", "--id", run_id))
        tasks = {}
        for name, (question, _) in TASKS.items():
            instructions = (f"{question} In ONLY the assigned temporary worktree, write the integer alone to {name}.txt. "
                            "Do not touch any other files or repos. Do not use the web or start other agents. "
                            "Use the Orca worker protocol to report completion if available.")
            created = self.inspect(self.call("task-" + name, "orchestration", "task-create", "--run", run_id,
                                             "--task-title", name, "--spec", instructions))
            tasks[name] = created["taskId"]
        dependent = self.inspect(self.call("task-dependent", "orchestration", "task-create", "--run", run_id,
                                           "--task-title", "external audit", "--spec", "Check both outputs",
                                           "--deps", json.dumps(list(tasks.values()))))
        def launch(entry):
            name, task = entry
            return name, self.call("start-" + name, "orchestration", "worker-start", "--run", run_id, "--from", coordinator,
                                   "--task", task, "--worktree", "new-child", "--name", name, "--agent", "codex",
                                   "--model", self.model, "--effort", self.effort, "--setup", "skip", "--keep-open",
                                   "--timeout-ms", "35000", "--full", timeout=55)
        with ThreadPoolExecutor(max_workers=2) as executor:
            started = dict(executor.map(launch, tasks.items()))
        write(self.root / "bindings.json", {"run_id": run_id, "tasks": tasks, "dependent": dependent["taskId"],
                                           "coordinator_terminal": coordinator})
        self.call("workers-after-start", "orchestration", "worker-list", "--run", run_id, "--full")
        self.call("tasks-after-start", "orchestration", "task-list", "--run", run_id)
        if any(result.get("ok") is True for result in started.values()):
            listed = self.git("worktree", "list", "--porcelain")
            checkouts = [Path(line.removeprefix("worktree ")) for line in listed.splitlines() if line.startswith("worktree ")]
            deadline = time.monotonic() + self.file_wait_seconds
            accepted = {}
            while time.monotonic() < deadline:
                for name, (_, expected) in TASKS.items():
                    candidate = [(p.name, (p / f"{name}.txt").read_text(encoding="utf-8-sig").strip())
                                 for p in checkouts if p.resolve() != self.repo.resolve() and (p / f"{name}.txt").is_file()]
                    if len(candidate) == 1:
                        target, answer = candidate[0]
                        accepted[name] = {"worktree": target, "passed": answer == expected, "answer": answer}
                if len(accepted) == len(TASKS):
                    break
                time.sleep(1)
            write(self.root / "fixture-acceptance.json", accepted)
            self.call("workers-final", "orchestration", "worker-list", "--run", run_id, "--full")
            self.call("tasks-final", "orchestration", "task-list", "--run", run_id)
            if settlement_control and len(accepted) == len(TASKS) and all(x["passed"] for x in accepted.values()):
                observed = self.inspect(self.call("workers-before-settle", "orchestration", "worker-list", "--run", run_id, "--full"))
                workers = {w["taskId"]: w for w in observed["workers"] if w.get("dispatchStatus") == "dispatched"}
                for name, task in tasks.items():
                    if task not in workers:
                        continue
                    worker = workers[task]
                    arguments = ["orchestration", "send", "--run", run_id, "--to", "run:" + run_id,
                                 "--type", "worker_done", "--task-id", task, "--dispatch-id", worker["dispatchId"],
                                 "--outcome", "succeeded", "--subject", "Fixture acceptance " + name,
                                 "--body", "External fixture acceptance verified the correct result: " + accepted[name]["answer"]]
                    if name == "validation":
                        self.call("wrong-pane", *arguments, "--from", coordinator, "--full")
                        self.call("tasks-after-wrong-pane", "orchestration", "task-list", "--run", run_id)
                    terminal = worker["agentTerminalHandle"]
                    if settlement_control == "coordinator":
                        self.call("coordinator-as-" + name, *arguments, "--from", terminal, "--full")
                    else:
                        invocation = subprocess.list2cmdline([*self.cli, *arguments, "--json"])
                        text = ("Report the already verified synthetic result using your own Orca terminal identity. "
                                "Run this exact command with the shell tool in your assigned temporary worktree. "
                                "Do not add --from or change other files. Stop after reporting: " + invocation)
                        self.call("followup-" + name, "terminal", "send", "--terminal", terminal, "--text", text, "--enter")
                if settlement_control == "worker":
                    until = time.monotonic() + 50
                    index = 0
                    while time.monotonic() < until:
                        observed = self.inspect(self.call(f"tasks-await-{index}", "orchestration", "task-list", "--run", run_id))
                        states = {task["id"]: task["status"] for task in observed["tasks"]}
                        if all(states.get(task) == "completed" for task in tasks.values()):
                            break
                        index += 1
                        time.sleep(3)
                self.call("tasks-after-settle", "orchestration", "task-list", "--run", run_id)
                self.call("workers-after-settle", "orchestration", "worker-list", "--run", run_id, "--full")
        self.call("coordinator-close", "terminal", "close", "--terminal", coordinator)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--portable", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--effort", required=True)
    p.add_argument("--settlement-control", choices=("coordinator", "worker"))
    args = p.parse_args()
    root = args.work.resolve()
    root.mkdir()
    probe = Probe(args.portable.resolve(strict=True), root, args.model, args.effort)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with (root / "serve.log").open("wb") as log:
        server = subprocess.Popen([*probe.cli, "serve", "--bind", "127.0.0.1", "--port", str(port),
                                   "--no-pairing", "--json"], cwd=root, env=probe.env, stdout=log,
                                  stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            until = time.monotonic() + 50
            while time.monotonic() < until:
                assert server.poll() is None, "isolated Orca server exited early"
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                        break
                except OSError:
                    time.sleep(0.25)
            else:
                raise TimeoutError("loopback listener did not bind")
            probe.run(args.settlement_control)
        finally:
            if server.poll() is None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True, timeout=12)
            server.wait(timeout=10)
            write(root / "cleanup.json", {"server_pid": server.pid, "server_exit": server.returncode,
                                          "finished_at": datetime.now(timezone.utc).isoformat()})


if __name__ == "__main__":
    main()
