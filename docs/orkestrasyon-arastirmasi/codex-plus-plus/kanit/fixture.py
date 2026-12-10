"""Exercise the release's real stdio MCP with isolated state and no model provider."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import queue
import sqlite3
import subprocess
import tempfile
from threading import Thread
import time
from contextlib import ExitStack
from datetime import datetime, timezone

TERMINAL = {"cancelled", "interrupted", "failed", "completed"}


class Mcp:
    def __init__(self, executable, state):
        self.rows = queue.Queue()
        self.count = 0
        self.log = (state / "mcp-stderr.log").open("ab")
        env = {**os.environ, "CODEX_PLUS_STATE_DIR": str(state),
               "CODEX_HOME": str(state / "codex-home"), "CLAUDE_CONFIG_DIR": str(state / "claude-home")}
        self.proc = subprocess.Popen(
            [str(executable), "--codex-plus-agent-mcp", "--state-dir", str(state)],
            env=env, cwd=state, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.log, text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW,
        )
        Thread(target=self.read, daemon=True).start()

    def read(self):
        try:
            for line in self.proc.stdout:
                self.rows.put(json.loads(line))
        finally:
            self.rows.put(None)

    def rpc(self, method, params=None):
        self.count += 1
        row = {"jsonrpc": "2.0", "id": self.count, "method": method, "params": params or {}}
        self.proc.stdin.write(json.dumps(row) + "\n")
        self.proc.stdin.flush()
        reply = self.rows.get(timeout=18)
        assert reply and reply["id"] == self.count, reply
        return reply["result"]

    def tool(self, name, **params):
        reply = self.rpc("tools/call", {"name": name, "arguments": params})
        if reply["isError"]:
            raise ValueError(reply["content"][0]["text"])
        return reply.get("structuredContent") or json.loads(reply["content"][0]["text"])

    def close(self):
        if not self.proc.stdin.closed:
            self.proc.stdin.close()
        try:
            return self.proc.wait(timeout=15)
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait(timeout=5)
            self.log.close()

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        self.close()


def until(supplier, condition, seconds=12):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        got = supplier()
        if condition(got):
            return got
        time.sleep(0.085)
    raise AssertionError(f"expected a state change, final observation {got!r}")


def state_dir(root, key, fake_cli, concurrency=1, timeout=10):
    path = root / key
    path.mkdir()
    db = path / "agent-collaboration.sqlite3"
    config = {
        "enabled": True, "defaultAgentId": "codex", "maxRuntimeMinutes": timeout,
        "agents": [
            {"id": "codex", "name": "Codex fixture", "enabled": True, "executable": str(fake_cli),
             "model": "", "maxConcurrentTasks": concurrency},
            {"id": "claude", "name": "Claude fixture", "enabled": True, "executable": str(fake_cli),
             "model": "fixture-explicit-model", "maxConcurrentTasks": 1},
        ],
    }
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE collaboration_state(id INTEGER PRIMARY KEY CHECK (id=1), payload TEXT NOT NULL)")
        conn.execute("INSERT INTO collaboration_state VALUES(1,?)", (json.dumps({"config": config, "tasks": []}),))
    return path


def records(path):
    with sqlite3.connect(path / "agent-collaboration.sqlite3") as conn:
        return json.loads(conn.execute("SELECT payload FROM collaboration_state WHERE id=1").fetchone()[0])


def start_marker(cwd, label):
    path = cwd / f"start-{label}.json"
    def load():
        try:
            data = json.loads(path.read_text())
            data["cwd_verified"] = Path(data.pop("cwd")).resolve() == cwd.resolve()
            return data
        except (OSError, ValueError):
            return None
    data = until(load, bool)
    assert data["cwd_verified"], data
    return data


def is_alive(pid):
    lib = ctypes.WinDLL("kernel32", use_last_error=True)
    lib.OpenProcess.restype = ctypes.c_void_p
    lib.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    lib.CloseHandle.argtypes = (ctypes.c_void_p,)
    handle = lib.OpenProcess(0x00100000, False, pid)
    if not handle:
        assert ctypes.get_last_error() == 87
        return False
    try:
        return lib.WaitForSingleObject(handle, 0) == 258
    finally:
        lib.CloseHandle(handle)


def release(cwd, label):
    (cwd / f"release-{label}").touch()


def submit(client, cwd, label, mode="hold", profile="codex"):
    reply = client.tool("delegate_task", cwd=str(cwd), prompt=f"fixture:{label}:{mode}", agentId=profile)
    return reply["taskId"], reply


def task(client, task_id):
    return client.tool("get_task", taskId=task_id)


def terminal(client, task_id, expected, seconds=12):
    row = until(lambda: task(client, task_id), lambda row: row["status"] in TERMINAL, seconds)
    assert row["status"] in expected, row
    return row


def separate_worktrees(root):
    repo = root / "git-repo"
    repo.mkdir()
    run = lambda *args: subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    run("init", "-q")
    (repo / "base.txt").write_text("seed\n")
    run("add", ".")
    run("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
    paths = [root / "worktree-A", root / "worktree-B"]
    for path in paths:
        run("worktree", "add", "--detach", str(path), "HEAD")
    return paths, repo


def run(args):
    root = Path(tempfile.mkdtemp(prefix="fixture-", dir=args.output))
    cwd = root / "shared"
    cwd.mkdir()
    events = []
    begin = time.monotonic()
    def emit(case, event, **facts):
        entry = dict(case=case, event=event, utc=datetime.now(timezone.utc).isoformat(),
                     elapsed_ms=round((time.monotonic() - begin) * 1000), **facts)
        events.append(entry)
        with (args.output / "fixture-events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        print(json.dumps({"case": case, "event": event}), flush=True)

    # Fresh state is disabled. Prepared SQLite row uses the upstream Store schema.
    empty = root / "unconfigured"
    empty.mkdir()
    with Mcp(args.executable, empty) as client:
        version = client.rpc("initialize", {"protocolVersion": "2025-06-18"})["serverInfo"]
        tools = [t["name"] for t in client.rpc("tools/list")["tools"]]
        disabled = client.tool("list_agents")
        assert not disabled["enabled"] and len(tools) == 11
        try:
            submit(client, cwd, "disabled")
        except ValueError as error:
            emit("CXP-01", "disabled_delegate_refused", version=version, tools=tools, error=str(error))
        else:
            raise AssertionError("disabled state admitted a task")
    missing = state_dir(root, "missing", root / "missing.exe")
    with Mcp(args.executable, missing) as client:
        check = client.tool("list_agents")
        missing_agents = [agent for agent in check["agents"] if agent["id"] in {"codex", "claude"}]
        assert len(missing_agents) == 2 and all(agent["configuredPathMissing"] and not agent["available"] for agent in missing_agents)
        emit("CXP-01", "configured_but_missing", availability=check)
    for limit in (1, 2):
        db_root = state_dir(root, f"parallel-{limit}", args.fake_cli, limit)
        with Mcp(args.executable, db_root) as client:
            labels = [f"{limit}-{name}" for name in "ABC"]
            jobs = [submit(client, cwd, label)[0] for label in labels]
            workers = [start_marker(cwd, label) for label in labels[:limit]]
            queued = [task(client, job)["status"] for job in jobs[limit:]]
            assert queued == ["queued"] * (3 - limit)
            wait = client.tool("wait_task", taskId=jobs[-1], timeoutMs=50)
            assert wait["pending"] and wait["timedOut"] and wait["task"]["status"] == "queued", wait
            assert len({row["pid"] for row in workers}) == limit
            assert all(is_alive(row["pid"]) for row in workers)
            for job, label in zip(jobs, labels):
                release(cwd, label)
                terminal(client, job, {"completed"})
            actual_starts = [start_marker(cwd, label) for label in labels]
            emit("CXP-02", "parallel_limit", requested=limit, initially_queued=queued, jobs=jobs, workers=actual_starts,
                 queue_wait_timed_out=wait["timedOut"])

    db_root = state_dir(root, "capacity", args.fake_cli)
    with Mcp(args.executable, db_root) as client:
        head, _ = submit(client, cwd, "quota-running")
        start_marker(cwd, "quota-running")
        queued = [submit(client, cwd, f"queue-{i}")[0] for i in range(8)]
        assert all(task(client, identifier)["status"] == "queued" for identifier in queued)
        before = len(records(db_root)["tasks"])
        try:
            submit(client, cwd, "queue-excess")
        except ValueError as error:
            assert len(records(db_root)["tasks"]) == before
            emit("CXP-03", "queue_cap", running=head, queued_ids=queued, new_record_created=False, error=str(error))
        else:
            raise AssertionError("queue admitted more than eight")
        cross, _ = submit(client, cwd, "quota-claude", "quick", "claude")
        second = terminal(client, cross, {"completed"})
        assert task(client, head)["status"] == "running"
        for identifier in queued:
            client.tool("cancel_task", taskId=identifier)
        release(cwd, "quota-running")
        terminal(client, head, {"completed"})
        emit("CXP-03", "independent_profile", completed=second["sessionId"])

    db_root = state_dir(root, "cwd", args.fake_cli, 2)
    worktrees, repo = separate_worktrees(root)
    with Mcp(args.executable, db_root) as client:
        for col, locations in (("same", [cwd, cwd]), ("distinct", worktrees)):
            first, _ = submit(client, locations[0], col + "-A")
            start_marker(locations[0], col + "-A")
            second, response = submit(client, locations[1], col + "-B")
            assert bool(response.get("cwdWarning")) == (col == "same"), response
            identities = [start_marker(location, col + "-" + suffix) for location, suffix in zip(locations, "AB")]
            for location, suffix, rid in zip(locations, "AB", (first, second)):
                release(location, col + "-" + suffix)
                terminal(client, rid, {"completed"})
                assert (location / f"finish-{col}-{suffix}.json").exists()
            if col == "distinct":
                assert not any(repo.glob("finish-*"))
                assert not (worktrees[0] / "finish-distinct-B.json").exists()
            emit("CXP-04", "cwd_overlap", case_name=col, warning=response.get("cwdWarning"), identities=identities)

    db_root = state_dir(root, "cancel", args.fake_cli, timeout=1)
    with Mcp(args.executable, db_root) as client:
        alive, _ = submit(client, cwd, "cancel-active")
        marker = start_marker(cwd, "cancel-active")
        queued, _ = submit(client, cwd, "cancel-queued")
        client.tool("cancel_task", taskId=queued)
        terminal(client, queued, {"cancelled"})
        blocked, _ = submit(client, cwd, "cancel-next", "quick")
        client.tool("cancel_task", taskId=alive)
        terminal(client, alive, {"cancelled"})
        until(lambda: is_alive(marker["pid"]), lambda alive: not alive)
        terminal(client, blocked, {"completed"})
        assert not (cwd / "start-cancel-queued.json").exists() and not (cwd / "finish-cancel-active.json").exists()
        emit("CXP-05", "cancel_releases_slot", process=marker["pid"], cancelled_queued=queued, cancelled_running=alive)
        timeout, _ = submit(client, cwd, "real-timeout")
        marker = start_marker(cwd, "real-timeout")
        start = time.monotonic()
        ended = terminal(client, timeout, {"interrupted"}, 74)
        seconds = round(time.monotonic() - start, 3)
        assert seconds >= 54 and not (cwd / "finish-real-timeout.json").exists()
        until(lambda: is_alive(marker["pid"]), lambda alive: not alive)
        emit("CXP-05", "real_timeout", seconds=seconds, process=marker["pid"], status=ended["status"], reason=ended["error"])

    db_root = state_dir(root, "owners", args.fake_cli)
    with ExitStack() as stack:
        first = stack.enter_context(Mcp(args.executable, db_root))
        second = stack.enter_context(Mcp(args.executable, db_root))
        r1, _ = submit(first, cwd, "owner-A")
        r1_marker = start_marker(cwd, "owner-A")
        q1, _ = submit(first, cwd, "owner-B")
        survivor, _ = submit(second, cwd, "owner-C")
        assert task(second, survivor)["status"] == "queued"
        assert first.close() == 0
        q1_end = terminal(second, q1, {"failed", "cancelled", "interrupted"})
        r1_end = terminal(second, r1, {"failed", "cancelled", "interrupted"})
        r2_marker = start_marker(cwd, "owner-C")
        assert not is_alive(r1_marker["pid"])
        assert not (cwd / "start-owner-B.json").exists()
        release(cwd, "owner-C")
        terminal(second, survivor, {"completed"})
        emit("CXP-06", "owner_eof", first_mcp_pid=first.proc.pid, second_mcp_pid=second.proc.pid,
             first_running=r1_end["status"], first_queued=q1_end["status"], survivor=r2_marker)

    db_root = state_dir(root, "model", args.fake_cli)
    with Mcp(args.executable, db_root) as client:
        for agent, label in (("codex", "default-model"), ("claude", "explicit-model")):
            tid, _ = submit(client, cwd, label, "quick", agent)
            result = terminal(client, tid, {"completed"})
            start = start_marker(cwd, label)
            assert result["sessionId"] == f"fixture-{label}"
            assert ("fixture-explicit-model" in start["argv"]) == (agent == "claude")
            artifact = (cwd / f"finish-{label}.json").read_bytes()
            emit("CXP-07", "provider_cli_args", agent=agent, task_id=tid, session_id=result["sessionId"],
                 argv=start["argv"], artifact_sha256=hashlib.sha256(artifact).hexdigest())
            if agent == "codex":
                assert not any(key in result for key in ("tokens", "usage", "inputTokens", "outputTokens"))
                emit("CXP-08", "direct_usage_boundary", synthetic_usage_sent={"input": 11, "cached": 3, "output": 7},
                     task_usage_fields=[], task_id=tid, gateway_exercised=False)
    return events


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("executable", "fake-cli", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    opts = parser.parse_args()
    opts.executable = opts.executable.resolve(strict=True)
    opts.fake_cli = opts.fake_cli.resolve(strict=True)
    opts.output.mkdir(parents=True, exist_ok=True)
    if (opts.output / "fixture-events.jsonl").exists():
        parser.error("use a new evidence directory")
    print(f"{len(run(opts))} scenario observations.", flush=True)
