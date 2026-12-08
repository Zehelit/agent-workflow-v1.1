import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agwf_core.schemas import SCHEMAS
from test_v2_packaging import PackagedFixture, ROOT


SERVER = ROOT / "agwf_mcp" / "server.py"


def request(number, method, params=None):
    data = {"jsonrpc": "2.0", "method": method}
    if number is not None:
        data["id"] = number
    if params is not None:
        data["params"] = params
    return data


def call(number, name, **arguments):
    return request(number, "tools/call", {"name": "agwf_" + name, "arguments": arguments})


def packets(items):
    return "\n".join(json.dumps(item) for item in items) + "\n"


BEGIN = [request(1, "initialize", {"protocolVersion": "2025-11-25", "capabilities": {}}),
         request(None, "notifications/initialized")]


class McpTests(unittest.TestCase):
    def test_stdio_round_trip_with_exact_core_schemas(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            messages = [*BEGIN, request(2, "tools/list"),
                        call(3, "start", run_id="one", mode="fast", objective="Read"),
                        call(4, "status", run_id="one"),
                        call(5, "checkpoint", run_id="one", label="manual"),
                        call(6, "pause_decision", run_id="one", question="Continue?"),
                        call(7, "resume", run_id="one", trigger="user"),
                        call(8, "complete", run_id="one", summary="Read and verified"),
                        call(9, "status", run_id="one", unintended=True),
                        request(10, "unknown")]
            child = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", str(SERVER),
                                    "--project", str(root), "--state-dir", str(root / "state")],
                                   input=packets(messages), text=True, encoding="utf-8", capture_output=True,
                                   cwd=root, timeout=15, check=True)
            values = {packet["id"]: packet for packet in map(json.loads, child.stdout.splitlines())}
            self.assertEqual(len(values), 10)
            self.assertEqual(values[1]["result"]["protocolVersion"], "2025-11-25")
            self.assertEqual({tool["name"]: tool["inputSchema"] for tool in values[2]["result"]["tools"]}, SCHEMAS)
            for index in range(3, 9):
                self.assertFalse(values[index]["result"]["isError"])
            self.assertTrue(values[5]["result"]["structuredContent"]["verified"])
            self.assertEqual(values[6]["result"]["structuredContent"]["hold_reason"], "user_decision")
            self.assertEqual(values[8]["result"]["structuredContent"]["exit_code"], 0)
            self.assertTrue(values[9]["result"]["isError"])
            self.assertEqual(values[10]["error"]["code"], -32601)
        self.assertLessEqual(len(SERVER.read_text(encoding="utf-8").splitlines()), 150)


class PublishedMcpTests(PackagedFixture):
    def test_published_launcher_mcp_and_cli_share_the_bound_run(self):
        self.stage()
        child = self.python(self.launcher, "--project", self.project, "--thread-id", self.thread, "mcp",
                            input=packets([*BEGIN, call(2, "start", mode="fast", objective="Shared run"),
                                           call(3, "status", run_id="wrong-id")]))
        self.assertEqual(child.returncode, 0, child.stderr)
        responses = {packet["id"]: packet["result"] for packet in map(json.loads, child.stdout.splitlines())}
        self.assertFalse(responses[2]["isError"])
        self.assertTrue(responses[3]["isError"])
        self.assertEqual(self.call("status")["objective"], "Shared run")

    def test_open_mcp_cannot_start_v2_work_after_rollback(self):
        self.stage()
        child = subprocess.Popen(
            [sys.executable, "-I", "-X", "utf8", "-B", str(self.launcher), "--project", str(self.project),
             "--thread-id", self.thread, "mcp"], cwd=self.project, env=self.env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        try:
            child.stdin.write(packets([*BEGIN, request(2, "tools/list")]))
            child.stdin.flush()
            self.assertEqual(json.loads(child.stdout.readline())["id"], 1)
            self.assertEqual(json.loads(child.stdout.readline())["id"], 2)
            self.call("rollback")
            body, error = child.communicate(packets([call(3, "start", mode="fast", objective="Stale client")]),
                                            timeout=15)
            self.assertEqual(child.returncode, 0, error)
            result = json.loads(body)["result"]
            self.assertTrue(result["isError"])
            self.assertIn("inactive", result["content"][0]["text"])
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=5)
