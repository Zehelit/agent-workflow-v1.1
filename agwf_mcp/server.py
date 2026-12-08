"""Minimal stdio MCP transport for the six AGWF engine commands."""

import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agwf_core.engine import AgwfEngine
from agwf_core.io_atomic import strict_loads
from agwf_core.schemas import SCHEMAS, validate_input


_LIMIT = 1024 * 1024
_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_DESCRIPTIONS = {
    "agwf_start": "Start an AGWF run and apply quota preflight.",
    "agwf_status": "Read the run state, quota, and latest checkpoint.",
    "agwf_checkpoint": "Create a checkpoint and verify restoration when required.",
    "agwf_complete": "Audit delivery and complete the run when all conditions pass.",
    "agwf_pause_decision": "Save the run while a user decision is pending.",
    "agwf_resume": "Resume a run with an applicable trigger.",
}


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Server:
    def __init__(self, engine):
        self.engine = engine
        self.initialized = False
        self.ready = False

    def _result(self, method, params):
        if not isinstance(params, dict):
            raise RpcError(-32602, "Invalid params")
        if method == "initialize":
            version = params.get("protocolVersion")
            if not isinstance(version, str) or self.initialized:
                raise RpcError(-32602, "Invalid initialize")
            self.initialized = True
            return {"protocolVersion": version if version in _VERSIONS else _VERSIONS[0],
                    "serverInfo": {"name": "agwf", "version": "2.0"},
                    "capabilities": {"tools": {}}}
        if method == "ping":
            return {}
        if method not in {"tools/list", "tools/call"}:
            raise RpcError(-32601, "Method not found")
        if not self.ready:
            raise RpcError(-32002, "Server not initialized")
        if method == "tools/list":
            return {"tools": [{"name": name, "description": _DESCRIPTIONS[name], "inputSchema": schema}
                              for name, schema in SCHEMAS.items()]}
        name, arguments = params.get("name"), params.get("arguments", {})
        if not isinstance(name, str) or name not in SCHEMAS:
            raise RpcError(-32602, "Unknown AGWF tool")
        try:
            result = self.engine.invoke(name, validate_input(name, arguments))
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "structuredContent": result,
                "isError": result.get("exit_code", 0) != 0 or result.get("allowed") is False}

    def dispatch(self, request):
        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)
                or "id" in request and type(request["id"]) not in {str, int}):
            return _error(None, -32600, "Invalid Request")
        if "id" not in request:
            if request["method"] == "notifications/initialized" and self.initialized:
                self.ready = True
            return None
        request_id = request["id"]
        try:
            result = self._result(request["method"], request.get("params", {}))
        except RpcError as exc:
            return _error(request_id, exc.code, str(exc))
        return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def serve(engine, incoming, outgoing):
    server = Server(engine)
    while line := incoming.readline(_LIMIT + 1):
        if len(line) > _LIMIT:
            while line and not line.endswith(b"\n"):
                line = incoming.readline(_LIMIT + 1)
            reply = _error(None, -32700, "Message exceeds the size limit")
        else:
            try:
                request = strict_loads(line)
            except ValueError:
                reply = _error(None, -32700, "Parse error")
            else:
                reply = server.dispatch(request)
        if reply is not None:
            outgoing.write((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
            outgoing.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    engine = AgwfEngine(args.project, args.state_dir)
    try:
        serve(engine, sys.stdin.buffer, sys.stdout.buffer)
    finally:
        engine.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
