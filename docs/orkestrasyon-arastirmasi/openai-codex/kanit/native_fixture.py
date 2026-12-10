"""Run isolated native Codex App Server cases against a loopback Responses fixture."""
import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import tempfile
from threading import Lock, Thread
import time
from uuid import uuid4


MODEL = "gpt-6.2-sol"
HISTORY = "CDX_HISTORY_SENTINEL_48QD"
MODULES = {"validation": "def validate(value):\n    return value > 0\n", "pricing": "def price(value):\n    return value * 3\n"}


def utc():
    return datetime.now(timezone.utc).isoformat()


def run(binary, workspace, backend, mode, catalog=None):
    home = workspace / "profile"
    home.mkdir()
    provider = backend.port
    root_options = [
        f'model = "{MODEL}"', 'model_provider = "fixture"', 'approval_policy = "never"',
    ]
    if catalog:
        root_options.append('model_catalog_json = ' + json.dumps(str(catalog)))
    (home / "config.toml").write_text("\n".join(root_options) + f"""
[features.multi_agent_v2]
enabled = true
[agents]
default_subagent_model = "{MODEL}"
default_subagent_reasoning_effort = "medium"
max_threads = {1 if backend.scenario == 'capacity' else 5}
max_depth = 1
[model_providers.fixture]
name = "Loopback fixture"
base_url = "http://127.0.0.1:{provider}/v1"
wire_api = "responses"
env_key = "CDX_FIXTURE_TOKEN"
supports_websockets = false
request_max_retries = 0
stream_max_retries = 0
""", encoding="utf-8")
    env = {**os.environ, "CODEX_HOME": str(home), "CDX_FIXTURE_TOKEN": "local-fixture"}
    argv = [str(binary)]
    if "app-server" not in binary.stem:
        argv.append("app-server")
    argv += ["--listen", "stdio://", "-c", "features.plugins=false", "-c", "features.hooks=false"]
    if mode in {"plain", "legacy"}:
        argv += ["-c", "features.code_mode=false", "-c", "features.multi_agent_v2_dynamic_tools=false"]
    else:
        argv += ["-c", "features.multi_agent_v2_dynamic_tools=true"]
    if mode == "legacy":
        argv += ["-c", "features.multi_agent_v2.enabled=false", "-c", "features.multi_agent=true"]
    with (workspace / "stderr.log").open("w", encoding="utf-8") as log:
        with subprocess.Popen(argv, cwd=workspace, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                              encoding="utf-8", text=True, creationflags=subprocess.CREATE_NO_WINDOW) as p:
            rows = queue.Queue()
            def reader():
                try:
                    for line in p.stdout:
                        rows.put(json.loads(line))
                finally:
                    rows.put(None)
            Thread(target=reader, daemon=True).start()
            events = []
            def send(message):
                p.stdin.write(json.dumps(message) + "\n")
                p.stdin.flush()
            def get(predicate):
                while True:
                    row = rows.get(timeout=18)
                    assert row is not None, "App Server closed"
                    if row.get("method"):
                        events.append(row)
                    if predicate(row):
                        return row
            def call(rid, method, params):
                send({"id": rid, "method": method, "params": params})
                row = get(lambda row: row.get("id") == rid and "method" not in row)
                if row.get("error"):
                    raise RuntimeError(row["error"])
                return row["result"]
            try:
                call(1, "initialize", {"clientInfo": {"name": "cdx-research", "version": "0.0.1"},
                                       "capabilities": {"experimentalApi": True}})
                send({"method": "initialized"})
                parent = call(2, "thread/start", {"model": MODEL, "modelProvider": "fixture", "cwd": str(workspace),
                                                 "approvalPolicy": "never", "sandbox": "read-only"})["thread"]
                backend.parent = parent["id"]
                if backend.scenario == "fork":
                    call(20, "turn/start", {"threadId": parent["id"], "input": [{"type": "text", "text": HISTORY}]})
                    get(lambda x: x.get("method") == "turn/completed" and x["params"]["threadId"] == parent["id"])
                turn = call(3, "turn/start", {"threadId": parent["id"], "model": MODEL, "effort": "medium",
                                             "input": [{"type": "text", "text": "Fixture root. Use only the test instructions."}]})["turn"]
                final = get(lambda x: x.get("method") == "turn/completed" and x["params"]["threadId"] == parent["id"])
                detail = call(4, "thread/read", {"threadId": parent["id"], "includeTurns": True})["thread"]
                activities = [i for t in detail["turns"] for i in t["items"] if i["type"] == "subAgentActivity"]
                children = {}
                for index, activity in enumerate(activities):
                    tid = activity["agentThreadId"]
                    if tid in children or tid == parent["id"] or activity["kind"] != "started":
                        continue
                    mine = call(100 + index, "thread/read", {"threadId": tid, "includeTurns": True})["thread"]
                    children[tid] = summarize_thread(mine, activity["agentPath"], turn["id"])
                root = summarize_thread(detail, "/root", turn["id"])
                if backend.scenario in {"solo", "team", "mail-active", "mail-wait"}:
                    if backend.scenario == "solo":
                        oracle = json.loads(root["fixture_answers"][-1])
                    else:
                        by_path = {c["agent_path"].rsplit("/", 1)[-1]: c["fixture_answers"][-1] for c in children.values()}
                        oracle = {name: by_path[name] for name in MODULES}
                    assert oracle == MODULES, oracle
                    for name, code in oracle.items():
                        module = {}
                        exec(compile(code, name + ".py", "exec"), module)
                        assert (module["validate"](3) and not module["validate"](0)) if name == "validation" else module["price"](3) == 9
                    root["fixture_oracle_passed"] = True
                if backend.scenario == "standalone":
                    repo = workspace / "git-seed"
                    repo.mkdir()
                    other = workspace / "independent-worktree"
                    def git(*git_args):
                        return subprocess.check_output(["git", "-C", str(repo), *git_args], text=True, stderr=subprocess.DEVNULL).strip()
                    git("init", "-q")
                    (repo / "seed.txt").write_text("fixture\n", encoding="utf-8")
                    git("add", "seed.txt")
                    git("-c", "user.email=fixture@example.invalid", "-c", "user.name=Fixture", "commit", "-qm", "fixture")
                    git("worktree", "add", "--detach", str(other), "HEAD")
                    independent = call(30, "thread/start", {"model": MODEL, "cwd": str(other), "approvalPolicy": "never", "sandbox": "read-only"})["thread"]
                    assert independent["id"] != parent["id"]
                    root["standalone"] = {"thread_id": independent["id"], "distinct_cwd": Path(independent["cwd"]).resolve() == other.resolve(),
                                          "source": independent.get("source"), "git_worktree_registered": other.as_posix() in git("worktree", "list", "--porcelain")}
                if backend.scenario == "team":
                    call(40, "thread/archive", {"threadId": parent["id"]})
                    archived = call(41, "thread/read", {"threadId": parent["id"], "includeTurns": True})["thread"]
                    replay = summarize_thread(archived, "/root", turn["id"])
                    assert replay["token_records"] == root["token_records"]
                    root["archive_replay_identical"] = True
                return {"parent_thread": parent["id"], "parent_turn": turn["id"], "status": final["params"]["turn"]["status"],
                        "root_items": [i["type"] for t in detail["turns"] for i in t["items"]],
                        "activities": activities, "provider_error": final["params"]["turn"].get("error"),
                        "root": root, "children": children,
                        "event_methods": sorted({row.get("method") for row in events})}
            finally:
                p.terminate()
                p.wait(timeout=6)


def summarize_thread(thread, agent_path, root_turn):
    metrics = {"agent_path": agent_path, "fixture_answers": [], "token_records": [], "task_events": [], "turn_contexts": []}
    for turn in thread["turns"]:
        for item in turn["items"]:
            if item["type"] == "agentMessage" and item.get("text"):
                metrics["fixture_answers"].append(item["text"])
    path = thread.get("path")
    if not path:
        return metrics
    with Path(path).open("rb") as stream:
        for line in stream:
            row = json.loads(line)
            p = row["payload"]
            if row["type"] == "event_msg" and p.get("root_turn_id") == root_turn and p.get("type") in ("task_started", "task_complete", "turn_aborted"):
                metrics["task_events"].append({"event": p["type"], "turn_id": p.get("turn_id"), "utc": row["timestamp"]})
            if row["type"] == "token_usage_record" and p.get("root_turn_id") == root_turn:
                metrics["token_records"].append({"turn_id": p.get("turn_id"), "response_id": p.get("response_id"), "usage": p["usage"]})
            if row["type"] == "turn_context":
                metrics["turn_contexts"].append({key: p.get(key) for key in ("turn_id", "model", "effort")})
    return metrics


class Provider:
    def __init__(self, scenario):
        self.requests = []
        self.parent = None
        self.scenario = scenario
        self.count_by_thread = {}
        self.lock = Lock()
        service = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                events = service.respond(data, self.headers)
                body = "".join("data: " + json.dumps(e) + "\n\n" for e in events).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port

    def __enter__(self):
        Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *unused):
        self.server.shutdown()
        self.server.server_close()

    def respond(self, request, headers):
        rid = "resp_" + uuid4().hex
        tools = [{"type": t["type"], "name": t.get("name"),
                  "members": [m.get("name") for m in t.get("tools", [])]} for t in request.get("tools", [])]
        deferred = [i for i in request.get("input", []) if i.get("type") == "additional_tools"]
        tool_names = sorted({node.get("name") for group in deferred for node in group.get("tools", []) if node.get("name")})
        collaboration = [node for group in deferred for node in group.get("tools", []) if node.get("name") in {"collaboration", "multi_agent", "multi_agent_v1"}]
        mail = [{key: row.get(key) for key in ("author", "recipient")}
                for row in request.get("input", []) if row.get("type") == "agent_message"]
        child_path = next((m["recipient"] for m in mail
                           if isinstance(m["recipient"], str) and m["recipient"].startswith("/root/")), None)
        is_parent = not child_path
        thread_id = self.parent if is_parent else child_path
        with self.lock:
            nth = self.count_by_thread.get(thread_id, 0) + 1
            self.count_by_thread[thread_id] = nth
        incoming = json.dumps(request.get("input", []))
        paths = sorted(set(re.findall(r"/root/(?:validation|pricing)", incoming)))
        outputs = self.outputs(rid, nth, is_parent, child_path)
        self.requests.append({"utc": utc(), "request_id": rid, "model": request["model"],
                              "reasoning": request.get("reasoning"), "tools": tools,
                              "additional_tool_names": tool_names, "additional_tool_fields": [list(group) for group in deferred],
                              "collaboration_tools": [{"name": item.get("name"), "parameters": item.get("parameters")}
                                                      for block in collaboration for item in block.get("tools", [])],
                              "session_header_is_parent": is_parent, "session_id": thread_id,
                              "mail": mail, "parent_header_seen": self.parent in headers.values(),
                              "history_marker_present": HISTORY in incoming,
                              "tool_result_summaries": [str(i.get("output", ""))[:220] for i in request.get("input", [])
                                                        if i.get("type") == "function_call_output"],
                              "observed_paths": paths, "response_tools": [i["item"].get("name") for i in outputs],
                              "structured_input_types": [i.get("type") for i in request.get("input", [])]})
        return [
            {"type": "response.created", "response": {"id": rid}},
            *outputs,
            {"type": "response.completed", "response": {"id": rid, "usage": {"input_tokens": 11, "output_tokens": 7,
                "total_tokens": 18, "input_tokens_details": {"cached_tokens": 3},
                "output_tokens_details": {"reasoning_tokens": 2}}}},
        ]

    def outputs(self, rid, nth, is_parent, child_path):
        def act(name, arguments):
            return {"type": "response.output_item.done", "item": {"type": "function_call", "call_id": rid + name + uuid4().hex[:6],
                    "namespace": "collaboration", "name": name, "arguments": json.dumps(arguments)}}
        def final(text):
            return {"type": "response.output_item.done", "item": {"type": "message", "id": "msg_" + uuid4().hex,
                    "role": "assistant", "content": [{"type": "output_text", "text": text}]}}
        if self.scenario in {"schema", "standalone"}:
            return [final("fixture answer")]
        if self.scenario == "solo":
            return [final(json.dumps(MODULES))]
        def spawn(child, fork="none"):
            return act("spawn_agent", {"task_name": child, "message": f"Produce fixture {child} module source.",
                                       "fork_turns": fork, "model": MODEL, "reasoning_effort": "medium"})
        offset = int(self.scenario == "fork")
        if is_parent and self.scenario == "fork" and nth == 1:
            return [final("fixture history acknowledged")]
        if is_parent and nth == 1 + offset:
            return [spawn("validation"), spawn("pricing", "all" if self.scenario == "fork" else "none")]
        if is_parent:
            if nth == 2 and self.scenario == "interrupt":
                time.sleep(0.15)
                return [act("interrupt_agent", {"target": "/root/pricing"})]
            if nth == 4 and self.scenario == "interrupt":
                return [act("followup_task", {"target": "/root/validation", "message": "Return fixture output again."})]
            if nth == 4 and self.scenario == "capacity":
                return [spawn("pricing")]
            if nth == 2 and self.scenario == "mail-active":
                time.sleep(0.55)
            if nth < 7 + offset and (nth < 4 + offset or self.scenario in {"interrupt", "capacity"}):
                return [act("wait_agent", {"timeout_ms": 850})]
            return [final("fixture parent done")]
        child = child_path.rsplit("/", 1)[-1]
        if nth == 1 and child == "validation" and self.scenario.startswith("mail-"):
            return [act("send_message", {"target": "/root", "message": "SYNTHETIC_MILESTONE"})]
        if nth == 1 and child == "validation" and self.scenario == "depth":
            return [spawn("nested")]
        if self.scenario == "interrupt" and child == "pricing":
            time.sleep(0.95)
        time.sleep(0.25)
        return [final(MODULES.get(child, "fixture nested done"))]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--mode", choices=("plain", "dynamic", "legacy"), default="plain")
    parser.add_argument("--scenario", choices=("schema", "team", "solo", "fork", "capacity", "depth", "mail-wait", "mail-active", "interrupt", "standalone"), default="schema")
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix="fixture-", dir=args.work))
    with Provider(args.scenario) as backend:
        result = run(args.binary.resolve(strict=True), dest, backend, args.mode, args.catalog)
        combined = {"result": result, "requests": backend.requests}
        (dest / "observation.json").write_text(json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(combined, ensure_ascii=False), flush=True)
        assert result["status"] == "completed"
