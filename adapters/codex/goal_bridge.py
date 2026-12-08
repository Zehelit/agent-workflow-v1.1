"""Read Goal state locally and pause through the owning App Server."""

import base64
from contextlib import closing, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import socket
import sqlite3
import struct
import time
from urllib.parse import urlsplit

from agwf_core.io_atomic import canonical_json, shared_binary, strict_loads
from agwf_core.paths import check_ancestry, checked_stat


_UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", re.I)
_PAUSE_REASONS = frozenset({"quota_wait", "user_decision", "spin_breaker", "explicit_stop",
                           "telemetry_expired"})
_WS_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_MAX = 1024 * 1024


def native_id(value: str) -> str:
    if not isinstance(value, str) or not _UUID.fullmatch(value):
        raise ValueError("a native thread or turn UUID is required")
    return value.lower()


@dataclass(frozen=True)
class NativeGoal:
    goal_id: str
    created_ms: int
    objective: str
    status: str


def read_native_goal(home: Path, thread: str) -> NativeGoal | None:
    thread = native_id(thread)
    database = check_ancestry(Path(home) / "goals_1.sqlite")
    if not database.is_file():
        return None
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=0.25)) as conn:
            conn.execute("PRAGMA query_only=ON")
            row = conn.execute(
                "SELECT goal_id, created_at_ms, objective, status FROM thread_goals WHERE thread_id=?",
                (thread,),
            ).fetchone()
    except sqlite3.Error as exc:
        raise RuntimeError("native Goal store is unreadable") from exc
    return NativeGoal(*row) if row else None


class Rollouts:
    """Bounded lookup by known transcript path or the native child session ID."""

    def __init__(self, home: Path):
        self.sessions = check_ancestry(Path(home) / "sessions")

    def _checked_path(self, path):
        relative = path.relative_to(self.sessions)
        if ".." in relative.parts:
            raise ValueError("native transcript path is outside its session directory")
        current = self.sessions
        checked_stat(current)
        for part in relative.parts:
            current /= part
            checked_stat(current)
        return path

    def locate(self, session_id, hint=None) -> Path | None:
        session_id = native_id(session_id)
        if hint is not None:
            path = Path(hint)
            if (path.is_absolute() and path.is_relative_to(self.sessions)
                    and path.name.endswith(f"-{session_id}.jsonl") and path.name.startswith("rollout-")):
                path = self._checked_path(path)
                if path.is_file():
                    return path
        now = datetime.now(timezone.utc)
        pattern = f"rollout-*-{session_id}.jsonl"
        days = [self.sessions / (now - timedelta(days=day)).strftime("%Y/%m/%d")
                for day in range(8)]
        for directory in days:
            if not self._checked_path(directory).is_dir():
                continue
            matches = tuple(directory.glob(pattern))
            if len(matches) > 1:
                raise ValueError("multiple transcripts match the native session")
            if matches:
                return self._checked_path(matches[0])
        return None

    def metadata(self, session_id, hint=None) -> dict | None:
        path = self.locate(session_id, hint)
        if path is None:
            return None
        with shared_binary(path) as stream:
            line = stream.readline(_MAX + 1)
        if len(line) > _MAX or not line.endswith(b"\n"):
            return None
        record = strict_loads(line)
        if record.get("type") != "session_meta" or record.get("payload", {}).get("id") != session_id:
            raise ValueError("native transcript identity mismatch")
        return record["payload"]

    def agent_path(self, thread, agent_id, hint=None) -> str | None:
        meta = self.metadata(agent_id, hint)
        source = meta.get("source") if meta else None
        if not isinstance(source, dict):
            return None
        spawned = source.get("subagent", {}).get("thread_spawn", {})
        if spawned.get("parent_thread_id") != thread:
            return None
        value = spawned.get("agent_path")
        if isinstance(value, str) and re.fullmatch(r"/root(?:/[A-Za-z0-9_][A-Za-z0-9_-]{0,63})+", value):
            return value
        return None

    def turn(self, session_id, turn_id, hint=None) -> dict:
        turn_id = native_id(turn_id)
        path = self.locate(session_id, hint)
        if path is None:
            return {}
        if not self.metadata(session_id, path):
            return {}
        with shared_binary(path) as stream:
            size = stream.seek(0, os.SEEK_END)
            begin = max(0, size - 2 * _MAX)
            stream.seek(begin)
            if begin:
                stream.readline(_MAX)
            tail = stream.read(max(0, size - stream.tell()))
        result = {}
        for line in reversed(tail.splitlines(keepends=True)):
            if not line.endswith(b"\n") or len(line) > _MAX or turn_id.encode("ascii") not in line:
                continue
            record = strict_loads(line)
            payload = record.get("payload", {})
            if record.get("type") != "event_msg" or payload.get("turn_id") != turn_id:
                continue
            kind = payload.get("type")
            if kind == "task_complete":
                result.setdefault("last_message", payload.get("last_agent_message"))
            elif kind == "task_started":
                attribution = payload.get("turn_attribution") or {}
                result["trigger"] = attribution.get("turn_trigger") or "unknown"
                result["found"] = True
                break
        return result


class OwnerWebSocket:
    """Minimal text JSON-RPC client for an authenticated numeric loopback endpoint."""

    def __init__(self, url, token, *, timeout=2):
        parsed = urlsplit(url)
        if (parsed.scheme != "ws" or not parsed.hostname or not ipaddress.ip_address(parsed.hostname).is_loopback
                or not parsed.port or parsed.path not in {"", "/"} or parsed.query or parsed.fragment
                or parsed.username or parsed.password):
            raise ValueError("an explicit numeric loopback App Server endpoint is required")
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{32,1024}", token):
            raise ValueError("an App Server bearer token is required")
        self.address = (parsed.hostname, parsed.port)
        self.host_header = parsed.netloc
        self.token = token
        self.timeout = timeout
        self.next_id = 0

    def __enter__(self):
        self.sock = socket.create_connection(self.address, timeout=self.timeout)
        self.incoming = self.sock.makefile("rb")
        try:
            key = base64.b64encode(os.urandom(16))
            request = (f"GET / HTTP/1.1\r\nHost: {self.host_header}\r\nUpgrade: websocket\r\n"
                       "Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                       f"Authorization: Bearer {self.token}\r\n").encode("ascii")
            self.sock.sendall(request + b"Sec-WebSocket-Key: " + key + b"\r\n\r\n")
            status = self.incoming.readline(8193)
            if not status.startswith(b"HTTP/1.1 101 "):
                raise ConnectionError("App Server rejected the WebSocket handshake")
            headers = {}
            for _ in range(40):
                line = self.incoming.readline(8193)
                if line == b"\r\n":
                    break
                if len(line) > 8192 or b":" not in line:
                    raise ConnectionError("invalid App Server handshake header")
                name, value = line.strip().split(b":", 1)
                headers[name.lower()] = value.strip()
            else:
                raise ConnectionError("too many App Server handshake headers")
            expected = base64.b64encode(hashlib.sha1(key + _WS_GUID).digest())
            if headers.get(b"sec-websocket-accept") != expected:
                raise ConnectionError("App Server WebSocket accept hash did not match")
            self.call("initialize", {"clientInfo": {"name": "agwf_goal", "version": "2"},
                                     "capabilities": {"experimentalApi": True}})
            self._send(1, canonical_json({"method": "initialized"}))
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        self.incoming.close()
        self.sock.close()

    def _send(self, opcode, data):
        length = len(data)
        if length < 126:
            size = bytes([0x80 | length])
        elif length <= 65535:
            size = b"\xfe" + struct.pack("!H", length)
        else:
            size = b"\xff" + struct.pack("!Q", length)
        mask = os.urandom(4)
        payload = bytes(value ^ mask[index % 4] for index, value in enumerate(data))
        self.sock.sendall(bytes([0x80 | opcode]) + size + mask + payload)

    def _read(self, size):
        result = self.incoming.read(size)
        if len(result) != size:
            raise ConnectionError("App Server WebSocket closed")
        return result

    def _receive(self):
        combined = bytearray()
        text_started = False
        while True:
            head, size = self._read(2)
            opcode = head & 15
            if size & 0x80 or head & 0x70:
                raise ConnectionError("invalid App Server WebSocket frame flags")
            if size in {126, 127}:
                size = int.from_bytes(self._read(2 if size == 126 else 8), "big")
            if size + len(combined) > _MAX:
                raise ConnectionError("App Server WebSocket message is too large")
            fragment = self._read(size)
            if opcode == 8:
                raise ConnectionError("App Server WebSocket closed")
            if opcode == 9:
                self._send(10, fragment)
                continue
            if opcode == 10:
                continue
            if opcode != (0 if text_started else 1):
                raise ConnectionError("App Server RPC must use text frames")
            text_started = True
            combined.extend(fragment)
            if head & 0x80:
                return strict_loads(bytes(combined))

    def call(self, method, params):
        self.next_id += 1
        self._send(1, canonical_json({"id": self.next_id, "method": method, "params": params}))
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            self.sock.settimeout(max(0.001, deadline - time.monotonic()))
            message = self._receive()
            if not isinstance(message, dict):
                raise ConnectionError("App Server WebSocket sent a non-object RPC message")
            if "method" in message and "id" in message:
                self._send(1, canonical_json({"id": message["id"], "error": {
                    "code": -32601, "message": "Unsupported request",
                }}))
            elif message.get("id") == self.next_id:
                if "error" in message or not isinstance(message.get("result"), dict):
                    raise RuntimeError(f"owning App Server refused {method}")
                return message["result"]
        raise TimeoutError(f"owning App Server timed out on {method}")


class CodexGoalBridge:
    def __init__(self, home: Path, *, owner, thread_id=None, rollouts: Rollouts | None = None):
        self.home = check_ancestry(home)
        self.owner = owner
        self.thread_id = native_id(thread_id) if thread_id is not None else None
        self.rollouts = rollouts or Rollouts(home)
        self._turn = ContextVar("agwf_native_turn", default=None)

    @contextmanager
    def during_turn(self, turn_id, transcript_path=None):
        token = self._turn.set((native_id(turn_id), transcript_path) if turn_id else None)
        try:
            yield
        finally:
            self._turn.reset(token)

    def status(self, run_id):
        goal = read_native_goal(self.home, self.thread_id or run_id)
        return goal.status if goal else "absent"

    def pause(self, run_id, reason):
        if reason not in _PAUSE_REASONS:
            raise ValueError("unsupported native Goal pause reason")
        thread = self.thread_id or native_id(run_id)
        before = read_native_goal(self.home, thread)
        if before is None or before.status not in {"active", "paused"}:
            raise RuntimeError("no eligible native Goal to pause")
        if observed := self._turn.get():
            turn, path = observed
            if not self.rollouts.turn(thread, turn, path).get("found"):
                raise RuntimeError("could not prove the hook belongs to the exact native turn")
        request = {"threadId": thread}
        with self.owner() as rpc:
            loaded = rpc.call("thread/read", {**request, "includeTurns": False}).get("thread", {})
            if loaded.get("id") != thread or (self._turn.get() and loaded.get("status", {}).get("type") != "active"):
                raise RuntimeError("configured App Server is not the loaded thread owner")
            current = rpc.call("thread/goal/get", request).get("goal")
            if not self._matches(current, thread, before) or current.get("status") not in {"active", "paused"}:
                raise RuntimeError("native Goal identity changed before pause")
            if current["status"] == "active":
                rpc.call("thread/goal/set", {**request, "status": "paused", "origin": "automatic"})
            readback = rpc.call("thread/goal/get", request).get("goal")
        after = read_native_goal(self.home, thread)
        if (not self._matches(readback, thread, before) or readback.get("status") != "paused"
                or not after or after.goal_id != before.goal_id or after.status != "paused"):
            raise RuntimeError("same native Goal pause could not be confirmed")

    @staticmethod
    def _matches(goal, thread, expected):
        return (isinstance(goal, dict) and goal.get("threadId") == thread
                and goal.get("objective") == expected.objective and goal.get("createdAt") == expected.created_ms // 1000)
