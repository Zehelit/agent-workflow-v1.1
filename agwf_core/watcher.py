"""One epoch-bound evaluator with a separate, lock-free usage callback."""

from dataclasses import asdict, dataclass
from pathlib import Path
import queue
import threading
import time
from typing import Protocol

from .io_atomic import atomic_write_json, read_json
from .locks import FileLock
from .paths import check_ancestry, checked_stat, identifier
from .process import ProcessIdentity, process_identity
from .quota import DEFAULT_POLICY, QuotaAction, QuotaPolicy, UsageSnapshot, UsageWindow, evaluate_quota, finite


HEARTBEAT_MAX_AGE = 5
LEASE_SECONDS = 30


class UsageFetcher(Protocol):
    def __call__(self) -> UsageSnapshot: ...


def _optional(path: Path):
    path = check_ancestry(path)
    return read_json(path) if path.exists() else None


@dataclass(frozen=True)
class DispatchReading:
    sample: UsageSnapshot | None = None
    allowed: bool = False
    save_latched: bool = False


def _usage_from_health(health, epoch):
    if not health or health["refreshEpoch"] != epoch or not health.get("usageWindows"):
        return None
    return UsageSnapshot(health["accountKey"], health["lastRefreshAt"], {
        int(duration): UsageWindow(**window) for duration, window in health["usageWindows"].items()
    })


def read_dispatch(root: Path, epoch: str, *, now: float | None = None) -> DispatchReading:
    """Read eligibility and quota from the same observed health record."""
    sample, save_latched = None, False
    try:
        root = check_ancestry(root)
        def child(name):
            path = root / name
            return read_json(path) if checked_stat(path) is not None else None

        control = child("control.json")
        health = child("health.json")
        save_latched = checked_stat(root / "save-latch.json") is not None
        sample = _usage_from_health(health, epoch)
        if save_latched or not control or not health or sample is None:
            return DispatchReading(sample, False, save_latched)
        now = time.time() if now is None else now
        heartbeat, refresh = health["heartbeatAt"], health["lastRefreshAt"]
        expires, fresh_until = control["leaseExpiresAt"], health["freshUntil"]
        owner = ProcessIdentity(**health["owner"])
        allowed = (
            control["active"] is True and control["owner"] == health["owner"] and owner.is_live()
            and control["epoch"] == health["refreshEpoch"] == epoch
            and health["healthy"] is True and health["refreshHealthy"] is True
            and health["lastRefreshError"] is None
            and isinstance(health["accountKey"], str) and bool(health["accountKey"].strip())
            and control["accountKey"] == health["accountKey"]
            and all(finite(value) for value in (heartbeat, refresh, expires, fresh_until, now))
            and 0 <= now - heartbeat < HEARTBEAT_MAX_AGE and 0 <= now - refresh
            and now < fresh_until and 0 < expires - now <= LEASE_SECONDS
        )
        return DispatchReading(sample, allowed, save_latched)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return DispatchReading(sample, False, save_latched)


def is_dispatch_allowed(root: Path, epoch: str, *, now: float | None = None) -> bool:
    return read_dispatch(root, epoch, now=now).allowed


def read_usage(root: Path, epoch: str) -> UsageSnapshot | None:
    """Return the last measured sample only for its own epoch."""
    try:
        health = _optional(Path(root) / "health.json")
        return _usage_from_health(health, epoch)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def save_is_latched(root: Path) -> bool:
    """Recognize durable SAVE even if the health publication was interrupted."""
    return _optional(Path(root) / "save-latch.json") is not None


class Watcher:
    def __init__(self, root: Path, epoch: str, fetcher: UsageFetcher, *,
                 account_key: str | None = None, policy: QuotaPolicy = DEFAULT_POLICY,
                 heartbeat_interval: float = 1, retry_interval: float = 1,
                 weekly_exception_until: float | None = None, verify_release=None):
        if not (0 < heartbeat_interval < HEARTBEAT_MAX_AGE and retry_interval > 0):
            raise ValueError("invalid watcher timing")
        self.root = check_ancestry(root)
        self.health_path = self.root / "health.json"
        self.epoch = identifier(epoch)
        self.fetcher = fetcher
        self.policy = policy
        self.account_key = account_key
        self.weekly_exception_until = weekly_exception_until
        self.verify_release = verify_release
        self.heartbeat_interval = heartbeat_interval
        self.retry_interval = retry_interval
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._fetch = threading.Event()
        self._samples = queue.SimpleQueue()
        self._updated = threading.Condition()
        self._sample = None
        self._failure = None
        self._thread = None

    def start(self):
        if self._thread is not None:
            raise RuntimeError("watcher already started")
        self.root.mkdir(parents=True, exist_ok=True)
        self._thread = threading.Thread(target=self._run, name="workflow-watcher", daemon=True)
        self._thread.start()
        if not self._ready.wait(6):
            self.stop()
            raise TimeoutError("watcher did not acquire its epoch")
        if self._failure is not None:
            raise self._failure
        return self

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.stop()

    def stop(self):
        self._stop.set()
        self._fetch.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=6)
            if self._thread.is_alive():
                raise TimeoutError("watcher did not stop")

    def join(self):
        if self._thread is None:
            raise RuntimeError("watcher has not started")
        self._thread.join()
        if self._failure is not None:
            raise self._failure

    def wait_for_sample(self, timeout: float = 15) -> UsageSnapshot | None:
        with self._updated:
            self._updated.wait_for(lambda: self._sample is not None or self._stop.is_set(), timeout)
            return self._sample

    @property
    def sample(self):
        with self._updated:
            return self._sample

    @staticmethod
    def request_stop(root: Path, epoch: str) -> None:
        root = check_ancestry(root)
        if not root.is_dir():
            return
        with FileLock(root / ".state.lock"):
            control = _optional(root / "control.json")
            if control and control["epoch"] == epoch:
                atomic_write_json(root / "control.json", {**control, "active": False})

    @staticmethod
    def authorize_resume(root: Path, sample: UsageSnapshot, policy=DEFAULT_POLICY, *,
                         weekly_exception_until=None) -> None:
        root = check_ancestry(root)
        with FileLock(root / ".state.lock"):
            path = root / "save-latch.json"
            latch = _optional(path)
            if latch is None:
                return
            decision = evaluate_quota(sample, policy, weekly_exception_until=weekly_exception_until)
            age = time.time() - sample.observed_at
            if (sample.account_key != latch["accountKey"] or sample.observed_at <= latch["observedAt"]
                    or not 0 <= age < decision.refresh_interval or decision.action == QuotaAction.SAVE_AND_STOP):
                raise ValueError("SAVE requires a fresh same-account quota recovery")
            path.unlink()

    def _refresh_worker(self):
        while not self._stop.is_set():
            self._fetch.wait()
            self._fetch.clear()
            if self._stop.is_set():
                break
            try:
                sample = self.fetcher()
                if not isinstance(sample, UsageSnapshot):
                    raise TypeError("fetcher must return a UsageSnapshot")
                if self.verify_release:
                    self.verify_release()
                self._samples.put((sample, None))
            except Exception as exc:
                self._samples.put((None, type(exc).__name__))

    def _run(self):
        try:
            with FileLock(self.root / ".owner.lock"):
                self._serve()
        except Exception as exc:
            self._failure = exc
        finally:
            self._stop.set()
            self._fetch.set()
            self._ready.set()
            with self._updated:
                self._updated.notify_all()

    def _serve(self):
        import os

        identity = process_identity(os.getpid())
        if identity is None:
            raise OSError("watcher owner identity unavailable")
        owner = asdict(identity)
        state_lock = self.root / ".state.lock"
        control_path = self.root / "control.json"
        saved_path = self.root / "save-latch.json"
        watermark_path = self.root / "usage-watermark.json"
        health = {"healthy": True, "refreshHealthy": False, "refreshEpoch": self.epoch,
                  "lastRefreshAt": None, "lastRefreshError": None, "accountKey": self.account_key,
                  "owner": owner, "freshUntil": None, "action": None}
        control = {"active": True, "epoch": self.epoch, "owner": owner, "accountKey": self.account_key}
        busy = False
        refresh_at = 0.0
        sample = None
        with FileLock(state_lock):
            watermark = _optional(watermark_path)
            latch = _optional(saved_path)
            if watermark:
                if self.account_key not in (None, watermark["accountKey"]):
                    raise ValueError("watcher account differs from prior measurements")
                control["accountKey"] = health["accountKey"] = watermark["accountKey"]
            self._publish(control_path, control, health, time.time())
        threading.Thread(target=self._refresh_worker, name="workflow-usage", daemon=True).start()
        self._ready.set()
        try:
            while not self._stop.is_set():
                now = time.time()
                with FileLock(state_lock):
                    stored = _optional(control_path)
                    if (not stored or stored["epoch"] != self.epoch or stored["active"] is not True
                            or now >= stored["leaseExpiresAt"]):
                        break
                    latch = _optional(saved_path)
                    try:
                        reading, error = self._samples.get_nowait()
                    except queue.Empty:
                        pass
                    else:
                        busy = False
                        next_sample, error = self._accept(reading, error, watermark, sample, now, control)
                        if next_sample is None:
                            health.update(refreshHealthy=False, lastRefreshError=error)
                            refresh_at = now + self.retry_interval
                        else:
                            sample = next_sample
                            decision = evaluate_quota(sample, self.policy, now=now,
                                                      weekly_exception_until=self.weekly_exception_until)
                            watermark = {"accountKey": sample.account_key, "observedAt": sample.observed_at}
                            atomic_write_json(watermark_path, watermark)
                            control["accountKey"] = sample.account_key
                            if decision.action == QuotaAction.SAVE_AND_STOP:
                                latch = {**watermark, "epoch": self.epoch}
                                atomic_write_json(saved_path, latch)
                            health.update(refreshHealthy=not latch, lastRefreshAt=sample.observed_at,
                                          lastRefreshError=None, accountKey=sample.account_key,
                                          freshUntil=sample.observed_at + decision.refresh_interval,
                                          usageWindows={str(key): asdict(window)
                                                        for key, window in sample.windows.items()},
                                          action=decision.action.value)
                            refresh_at = sample.observed_at + 0.8 * decision.refresh_interval
                    if latch:
                        health.update(refreshHealthy=False, action=QuotaAction.SAVE_AND_STOP.value)
                    elif now >= refresh_at and not busy:
                        busy = True
                        self._fetch.set()
                    if health["freshUntil"] is not None and now >= health["freshUntil"]:
                        health["refreshHealthy"] = False
                    self._publish(control_path, control, health, now)
                if sample is not None:
                    with self._updated:
                        self._sample = sample
                        self._updated.notify_all()
                self._stop.wait(self.heartbeat_interval)
        finally:
            with FileLock(state_lock):
                current = _optional(control_path)
                if current and current["epoch"] == self.epoch and current["owner"] == owner:
                    control["active"] = False
                    health.update(healthy=False, refreshHealthy=False)
                    self._publish(control_path, control, health, time.time())

    def _accept(self, reading, error, watermark, previous, now, control):
        if reading is None:
            return None, error
        if control["accountKey"] not in (None, reading.account_key):
            return None, "account_changed"
        if watermark and reading.observed_at <= watermark["observedAt"]:
            return None, "sample_replay"
        age = now - reading.observed_at
        interval = evaluate_quota(reading, self.policy, now=now,
                                  weekly_exception_until=self.weekly_exception_until).refresh_interval
        if not 0 <= age < interval or any(window.resets_at <= now for window in reading.windows.values()):
            return None, "expired_sample"
        return reading.with_observed_rates(previous), None

    def _publish(self, path, control, health, now):
        control = {**control, "leaseExpiresAt": now + LEASE_SECONDS}
        atomic_write_json(path, control)
        atomic_write_json(self.health_path, {**health, "heartbeatAt": now})
