"""Bounded standalone App Server reads and the external watcher process."""

import hashlib
import os
from pathlib import Path
from queue import Empty, Queue
import re
import subprocess
import sys
import threading
import time

from agwf_core.io_atomic import canonical_json, read_json, strict_loads
from agwf_core.manifest import Manifest
from agwf_core.paths import check_ancestry
from agwf_core.process import OwnedProcess
from agwf_core.quota import QuotaPolicy, UsageSnapshot, UsageWindow
from agwf_core.watcher import Watcher, read_usage

from .discovery import ExecutablePin


MAX_MESSAGE = 1024 * 1024
_STRIPPED_ENV = {
    "CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_API_KEY", "OPENAI_API_KEY",
    "CODEX_ACCESS_TOKEN", "CODEX_REMOTE_TOKEN", "CODEX_APP_TOOLS_PIPE_PATH",
}


class AppServerError(RuntimeError):
    pass


class StdioAppServer:
    def __init__(self, argv, *, env, timeout=15, cwd=None):
        self.argv, self.env, self.timeout, self.cwd = argv, env, timeout, cwd
        self.inbox = Queue()
        self.next_id = 0

    def __enter__(self):
        self.deadline = time.monotonic() + self.timeout
        self.owner = OwnedProcess(self.argv, env=self.env, cwd=self.cwd, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        try:
            self.initialized = self.call("initialize", {"clientInfo": {"name": "agwf_usage", "version": "2"},
                                                        "capabilities": {"experimentalApi": True}})
            self._send({"method": "initialized"})
        except BaseException:
            self.__exit__()
            raise
        return self

    def _read(self):
        try:
            while line := self.owner.proc.stdout.readline(MAX_MESSAGE + 1):
                if len(line) > MAX_MESSAGE or not line.endswith(b"\n"):
                    raise AppServerError("App Server RPC exceeded the message limit")
                value = strict_loads(line)
                if not isinstance(value, dict):
                    raise AppServerError("App Server sent an invalid RPC message")
                self.inbox.put(value)
        except (OSError, ValueError, AppServerError):
            pass
        finally:
            self.inbox.put(None)

    def _send(self, value):
        stream = self.owner.proc.stdin
        stream.write(canonical_json(value))
        stream.flush()

    def call(self, method, params):
        self.next_id += 1
        self._send({"id": self.next_id, "method": method, "params": params})
        while True:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("App Server usage read exceeded its total deadline")
            try:
                reply = self.inbox.get(timeout=remaining)
            except Empty:
                raise TimeoutError("App Server usage read exceeded its total deadline") from None
            if reply is None:
                raise AppServerError("App Server closed before replying")
            if "method" in reply and "id" in reply:
                self._send({"id": reply["id"], "error": {"code": -32601, "message": "Unsupported request"}})
            elif reply.get("id") == self.next_id:
                if "error" in reply or not isinstance(reply.get("result"), dict):
                    raise AppServerError(f"App Server refused {method}")
                return reply["result"]

    def __exit__(self, *_):
        proc = self.owner.proc
        try:
            self.owner.close()
        finally:
            self.reader.join(timeout=1)
            proc.stdin.close()
            proc.stdout.close()


def _account(reply):
    identifier = reply.get("userId")
    account = reply.get("account")
    if isinstance(account, dict) and account.get("type") == "chatgpt" and isinstance(identifier, str):
        return identifier.strip() or None
    return None


def usage_snapshot(response, *, account_id=None, observed_at=None) -> UsageSnapshot:
    if not isinstance(response, dict) or response.get("ordinaryUsageAllowed") is False:
        raise ValueError("ordinary Codex usage is unavailable")
    account = response.get("accountId") or account_id
    if not isinstance(account, str) or not account.strip() or len(account) > 1024:
        raise ValueError("Codex usage has no account identity")
    if response.get("accountId") and account_id and response["accountId"] != account_id:
        raise ValueError("account changed during the quota read")
    buckets = response.get("rateLimitsByLimitId")
    rate = buckets.get("codex") if isinstance(buckets, dict) else response.get("rateLimits")
    if (buckets is not None and not isinstance(buckets, dict)
            or not isinstance(rate, dict) or rate.get("limitId") not in {None, "codex"}):
        raise ValueError("Codex usage bucket is missing")
    windows = {}
    for key in ("primary", "secondary"):
        window = rate.get(key)
        if not isinstance(window, dict):
            raise ValueError("both Codex usage windows are required")
        duration = window.get("windowDurationMins")
        if type(duration) is not int or duration not in {300, 10080} or duration in windows:
            raise ValueError("unexpected Codex quota window")
        windows[duration] = UsageWindow(window.get("usedPercent"), window.get("resetsAt"))
    account_key = hashlib.sha256(("codex:" + account).encode("utf-8")).hexdigest()
    return UsageSnapshot(account_key, time.time() if observed_at is None else observed_at, windows)


class CodexUsageProvider:
    def __init__(self, executable: ExecutablePin, home: Path, *, timeout=15, env=None,
                 rpc_factory=StdioAppServer):
        if not 0 < timeout <= 15:
            raise ValueError("usage timeout must be in (0, 15] seconds")
        self.executable = executable
        self.home = check_ancestry(home)
        self.timeout = timeout
        self.env = {name: value for name, value in (os.environ if env is None else env).items()
                    if name.upper() not in _STRIPPED_ENV}
        self.env["CODEX_HOME"] = str(self.home)
        self.rpc_factory = rpc_factory

    def __call__(self):
        started = time.monotonic()
        exe = self.executable.verify(self.executable.epoch)
        argv = [str(exe), "app-server", "--listen", "stdio://", "--disable", "hooks", "--disable", "plugins"]
        remaining = self.timeout - (time.monotonic() - started)
        if remaining <= 0:
            raise TimeoutError("the executable verification exhausted the quota read deadline")
        with self.rpc_factory(argv, env=self.env, timeout=remaining, cwd=self.home) as rpc:
            identity = rpc.initialized
            agent = identity.get("userAgent")
            version = re.match(r"[^ /]+/(\d+)\.(\d+)\.(\d+)", agent or "")
            reported_home = identity.get("codexHome")
            if (not version or tuple(map(int, version.groups())) < (0, 173, 0)
                    or not isinstance(reported_home, str) or Path(reported_home) != self.home):
                raise AppServerError("App Server version or home does not match the pinned runtime")
            reply = rpc.call("account/rateLimits/read", {})
            account = None
            if not reply.get("accountId"):
                account = _account(rpc.call("account/read", {"refreshToken": False}))
            return usage_snapshot(reply, account_id=account)


class ExternalWatcher:
    """A verified, detached process running exactly one portable Watcher."""

    def __init__(self, root, epoch, *, executable: Path, home: Path, policy, manifest=None,
                 weekly_exception_until=None):
        self.root, self.epoch = Path(root), epoch
        self.owner = None
        self.config = {
            "root": str(root), "epoch": epoch, "executable": str(executable), "home": str(home),
            "policy": {key: (list(value) if isinstance(value, tuple) else value)
                       for key, value in vars(policy).items()},
            "manifest": None if manifest is None else [str(manifest.path), manifest.sha256],
            "weekly_exception_until": weekly_exception_until,
        }

    def start(self):
        if self.owner is not None:
            raise RuntimeError("external watcher already started")
        package_root = Path(__file__).resolve().parents[2]
        bootstrap = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
                     "from adapters.codex.usage_provider import run_watcher; run_watcher(sys.argv[1])")
        argv = [sys.executable, "-I", "-X", "utf8", "-B", "-c", bootstrap, str(package_root),
                canonical_json(self.config).decode("utf-8").strip()]
        owner = OwnedProcess(argv, cwd=package_root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            def ready():
                if not (self.root / "health.json").is_file():
                    return False
                try:
                    record = read_json(self.root / "health.json")
                    return (record["refreshEpoch"] == self.epoch and record["owner"]["pid"] == owner.proc.pid
                            and record["owner"]["start"] == owner.identity.start and record["healthy"] is True)
                except (OSError, ValueError, TypeError, KeyError):
                    return False
            owner.verify(ready, timeout=3)
            owner.detach()
        except BaseException:
            owner.close()
            raise
        self.owner = owner
        return self

    def wait_for_sample(self, timeout=15):
        deadline = time.monotonic() + timeout
        while self.owner and self.owner.identity.is_live():
            sample = read_usage(self.root, self.epoch)
            if sample is not None or time.monotonic() >= deadline:
                return sample
            time.sleep(min(0.05, max(0, deadline - time.monotonic())))
        return None

    def stop(self):
        Watcher.request_stop(self.root, self.epoch)
        if self.owner is not None:
            try:
                self.owner.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.owner.proc.kill()
                self.owner.proc.wait(timeout=5)
            finally:
                self.owner.close()


def run_watcher(configuration: str):
    data = strict_loads(configuration)
    manifest = Manifest.load(Path(data["manifest"][0]), data["manifest"][1]) if data["manifest"] else None
    if manifest:
        manifest.verify_tree()
    # The evaluator's readiness precedes the initial expensive executable and quota reads.
    provider = None
    def fetch():
        nonlocal provider
        if provider is None:
            pin = ExecutablePin.create(Path(data["executable"]), data["epoch"])
            provider = CodexUsageProvider(pin, Path(data["home"]))
        return provider()
    policy = QuotaPolicy(**data["policy"])
    with Watcher(Path(data["root"]), data["epoch"], fetch, policy=policy,
                 verify_release=manifest.verify_tree if manifest else None,
                 weekly_exception_until=data["weekly_exception_until"]) as watcher:
        watcher.join()
