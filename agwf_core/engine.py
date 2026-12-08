"""Facade for run commands and normalized lifecycle events."""

from dataclasses import asdict, dataclass
from enum import StrEnum
import hashlib
from pathlib import Path
import time
from typing import Iterable, Protocol
from uuid import uuid4

from .checkpoint import CheckpointManager
from .debate import DebateMachine, DebateStage, RoundEvidence
from .decision_hold import DecisionHold, HoldReason, Reply, ResumeTrigger, SpinBreaker, classify_reply
from .delivery import DeliveryAudit, StopLatch, audit_delivery, reports_incomplete
from .io_atomic import canonical_json, read_json
from .locks import FileLock
from .manifest import Manifest, pin_binding
from .modes import Mode, ModeState
from .paths import UnsafePath, check_ancestry, identifier, project_hashes, safe_path, unique_paths
from .quota import DEFAULT_POLICY, QuotaAction, QuotaPolicy, UsageSnapshot, evaluate_quota, finite, preflight
from .schemas import validate_input
from .store import Store
from .tasks import TaskGraph, TaskSpec
from .watcher import UsageFetcher, Watcher, is_dispatch_allowed, read_dispatch, read_usage, save_is_latched


class RolePolicyProvider(Protocol):
    def validate(self, role: str, variant: str | None, effort: str | None) -> bool: ...


class GoalBridge(Protocol):
    def status(self, run_id: str) -> str: ...
    def pause(self, run_id: str, reason: str) -> None: ...


class WorkspaceDiffProvider(Protocol):
    def changed_paths(self) -> Iterable[str]: ...


class ToolAction(StrEnum):
    READ = "read"
    WRITE = "write"
    DISPATCH = "dispatch"
    FOLLOWUP = "followup"
    MESSAGE = "message"
    WAIT = "wait"
    GOAL_UPDATE = "goal_update"
    OTHER = "other"


@dataclass(frozen=True)
class ToolEvent:
    action: ToolAction
    paths: tuple[str, ...] = ()
    agent_id: str | None = None
    task_id: str | None = None
    turn_id: str | None = None
    variant: str | None = None
    effort: str | None = None
    requested_status: str | None = None
    succeeded: bool = True
    target_agent_id: str | None = None
    tool_use_id: str | None = None


@dataclass(frozen=True)
class StopEvent:
    turn_id: str
    turn_trigger: str
    last_assistant_message: str = ""
    stop_hook_active: bool = False
    agent_id: str | None = None
    user_stop_pending: bool = False


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str = ""
    breaker_tripped: bool = False


_QUIESCENT = {"complete", "halted", "awaiting_user_decision", "awaiting_quota_confirm"}


def _event_key(kind, agent_id, turn_id):
    return hashlib.sha256(canonical_json([kind, agent_id, turn_id])).hexdigest()


def _debate(state):
    return DebateMachine.from_record(state["debate"]) if state.get("debate") else None


def _debate_roles():
    return {"position-1": "architect", "position-2": "researcher", "position-3": "researcher"}


class AgwfEngine:
    def __init__(self, project: Path, state_dir: Path, *,
                 usage_provider: UsageFetcher | None = None, goal_bridge: GoalBridge | None = None,
                 workspace_diff: WorkspaceDiffProvider | None = None,
                 policy: RolePolicyProvider | None = None, quota_policy: QuotaPolicy = DEFAULT_POLICY,
                 manifest: Manifest | None = None, watcher_factory=None, quota_start_timeout: float = 15):
        self.project = check_ancestry(project)
        if not self.project.is_dir():
            raise ValueError("project must exist")
        self.state_dir = check_ancestry(state_dir)
        self.store = Store(self.state_dir / "state.sqlite")
        self.tasks = TaskGraph(self.store, self.project)
        self.checkpoints = CheckpointManager(self.store, self.project, self.state_dir / "checkpoints")
        self.stop_latch = StopLatch(self.store)
        self.usage_provider = usage_provider
        self.goal_bridge = goal_bridge
        self.workspace_diff = workspace_diff
        self.policy = policy
        self.quota_policy = quota_policy
        self.manifest = manifest
        self.watcher_factory = watcher_factory
        self.quota_start_timeout = quota_start_timeout
        self._watchers: dict[str, Watcher] = {}

    def invoke(self, command: str, arguments: dict):
        parsed = validate_input(command, arguments)
        if command == "agwf_start" and "tasks" in parsed:
            parsed["tasks"] = tuple(TaskSpec(**task) for task in parsed["tasks"])
        handler = getattr(self, command.removeprefix("agwf_"))
        result = handler(**parsed)
        return asdict(result) if isinstance(result, Decision) else result

    def _run_dir(self, run_id):
        return safe_path(self.state_dir / "runs", identifier(run_id))

    def _lock(self, run_id, *, create=False):
        directory = self._run_dir(run_id)
        if create:
            directory.mkdir(parents=True, exist_ok=True)
        return FileLock(directory / "run.lock")

    def _watch_dir(self, run_id):
        return self._run_dir(run_id) / "watcher"

    def close(self):
        for watcher in tuple(self._watchers.values()):
            watcher.stop()
        self._watchers.clear()

    def _save(self, run_id, state):
        with self.store.transaction(write=True) as tx:
            self.store.save_run(run_id, state, tx)

    def _verify_release(self):
        if self.manifest is not None:
            self.manifest.verify_tree()

    def _start_watch(self, run_id, state):
        if self.usage_provider is None:
            return None
        if state["epoch"]:
            return self._watchers.get(run_id)
        epoch = uuid4().hex
        options = {"policy": self.quota_policy,
                   "weekly_exception_until": state.get("weekly_exception_until")}
        root = self._watch_dir(run_id)
        if self.watcher_factory is None:
            watcher = Watcher(root, epoch, self.usage_provider, verify_release=self._verify_release, **options)
        else:
            watcher = self.watcher_factory(root, epoch, **options)
        watcher.start()
        self._watchers[run_id] = watcher
        state["epoch"] = epoch
        self._save(run_id, state)
        return watcher

    def _stop_watch(self, run_id, state):
        epoch = state.get("epoch")
        if epoch:
            Watcher.request_stop(self._watch_dir(run_id), epoch)
        if watcher := self._watchers.pop(run_id, None):
            watcher.stop()
        state["epoch"] = None
        self._save(run_id, state)

    def _sample(self, run_id, state):
        if state["epoch"]:
            return read_usage(self._watch_dir(run_id), state["epoch"])
        return None

    def _healthy(self, run_id, state):
        return bool(state["epoch"] and is_dispatch_allowed(self._watch_dir(run_id), state["epoch"]))

    def _goal_active(self, run_id):
        return self.goal_bridge is not None and self.goal_bridge.status(run_id) == "active"

    def _evaluate_quota(self, state, sample):
        return evaluate_quota(sample, self.quota_policy, now=time.time(),
                              weekly_exception_until=state.get("weekly_exception_until"))

    def start(self, mode: Mode, objective: str, files=(), *, run_id: str | None = None,
              tasks: Iterable[TaskSpec] = (), estimated_minutes: float = 0,
              high_stakes: bool = False, slot_limit: int = 4, fresh_r2: bool = False,
              weekly_exception_until: float | None = None, provisional: bool = False) -> dict:
        mode = Mode.parse(mode)
        if not isinstance(objective, str) or not objective.strip():
            raise ValueError("an objective is required")
        if not finite(estimated_minutes) or estimated_minutes < 0:
            raise ValueError("estimated runtime must be nonnegative")
        if weekly_exception_until is not None and (not finite(weekly_exception_until)
                                                    or weekly_exception_until <= 0):
            raise ValueError("weekly exception must have a timestamp")
        run_id = uuid4().hex if run_id is None else identifier(run_id)
        files, tasks = unique_paths(files), tuple(tasks)
        if files or any(task.claimed_writes for task in tasks):
            mode = Mode.BUILD
        assigned = {path for task in tasks for path in task.claimed_writes}
        unique_paths((*files, *assigned))
        direct = tuple(path for path in files if path not in assigned)
        if any(path.startswith(claim + "/") or claim.startswith(path + "/")
               for path in direct for claim in assigned):
            raise ValueError("coordinator and worker write claims overlap")
        debate = None
        if mode == Mode.DEBATE:
            debate = DebateMachine(("position-1", "position-2", "position-3"), slot_limit, fresh_r2=fresh_r2)
        request_hash = hashlib.sha256(canonical_json({
            "mode": mode.value, "objective": objective, "files": files,
            "tasks": [asdict(task) for task in tasks], "estimated_minutes": estimated_minutes,
            "high_stakes": high_stakes, "slot_limit": slot_limit, "fresh_r2": fresh_r2,
            "weekly_exception_until": weekly_exception_until,
        })).hexdigest()
        # Fast provisional state runs no workers. The hook launcher already verifies each
        # source it executes. Explicit starts and watcher startup audit the full release.
        if not provisional or mode != Mode.FAST:
            self._verify_release()
        with self._lock(run_id, create=True):
            if self.manifest is not None:
                binding = self.manifest.binding(run_id, self.project)
                pin_binding(self._run_dir(run_id) / "run-binding.json", binding)
            try:
                existing = self.store.run(run_id)
            except KeyError:
                existing = None
            if existing is not None:
                if existing.get("provisional") is True and not provisional:
                    automatic_debate = existing.get("debate")
                    if (existing["plan_version"] or existing.get("dispatch_admissions")
                            or automatic_debate and automatic_debate["stage"] != DebateStage.DEBATE_INIT.value
                            or existing["status"] == "complete"):
                        raise ValueError("the automatic run already has a fixed plan or completed work")
                    effective = ModeState(Mode.parse(existing["mode"]))
                    effective.advance(mode)
                    if effective.mode == Mode.BUILD:
                        debate = None
                    elif effective.mode == Mode.DEBATE and debate is None:
                        debate = DebateMachine(("position-1", "position-2", "position-3"), slot_limit,
                                               fresh_r2=fresh_r2)
                    existing.update(mode=effective.mode.value, objective=objective, request_hash=request_hash,
                                    files=list(files), direct_writes=list(direct), provisional=False,
                                    estimated_minutes=estimated_minutes, high_stakes=high_stakes,
                                    weekly_exception_until=weekly_exception_until,
                                    debate=debate.to_record() if debate else None,
                                    debate_roles=_debate_roles() if debate else {})
                    with self.store.transaction(write=True) as tx:
                        self.store.save_run(run_id, existing, tx)
                        if tasks:
                            self.tasks.install(run_id, tasks, tx=tx)
                    existing = self.store.run(run_id)
                    if existing["status"] == "active" and effective.mode != Mode.FAST:
                        self._initial_quota(run_id, existing)
                    return self.status(run_id)
                if existing["request_hash"] != request_hash:
                    raise ValueError("run id is already assigned to a different objective or plan")
                if existing["status"] == "active" and existing["mode"] != Mode.FAST.value and not existing["epoch"]:
                    self._initial_quota(run_id, existing)
                return self.status(run_id)
            state = {
                "mode": mode.value, "objective": objective, "request_hash": request_hash,
                "provisional": provisional,
                "status": "active", "hold_reason": None, "question": None, "hold_id": None,
                "goal_pause_confirmed": None, "epoch": None,
                "files": list(files), "direct_writes": list(direct), "changed_files": [],
                "observed_files": {},
                "dirty_unverified_files": [], "plan_version": 0, "verifier": None, "summary": None,
                "quota_confirmed_at": None, "quota_preflight": None, "quota_checkpoint_at": None,
                "estimated_minutes": estimated_minutes, "high_stakes": high_stakes,
                "weekly_exception_until": weekly_exception_until,
                "debate": debate.to_record() if debate else None,
                "debate_roles": _debate_roles() if debate else {}, "spin": asdict(SpinBreaker()),
                "progress": {}, "dispatch_admissions": {},
            }
            with self.store.transaction(write=True) as tx:
                self.store.create_run(run_id, state, tx)
                if tasks:
                    self.tasks.install(run_id, tasks, tx=tx)
            state = self.store.run(run_id)
            if mode != Mode.FAST:
                self._initial_quota(run_id, state)
            return self.status(run_id)

    def _initial_quota(self, run_id, state):
        if save_is_latched(self._watch_dir(run_id)):
            self._hold(run_id, DecisionHold("halted", HoldReason.QUOTA_WAIT), state=state, goal_reason="quota_wait")
            return
        watcher = self._start_watch(run_id, state)
        if watcher is not None:
            sample = watcher.wait_for_sample(self.quota_start_timeout)
        else:
            sample = self._sample(run_id, state)
            deadline = time.monotonic() + self.quota_start_timeout
            while sample is None and state["epoch"] and time.monotonic() < deadline:
                time.sleep(min(0.05, max(0, deadline - time.monotonic())))
                sample = self._sample(run_id, state)
        if sample is None and state["epoch"] and self.quota_start_timeout == 0:
            return
        if sample is None:
            self._hold(run_id, DecisionHold("halted", HoldReason.TELEMETRY_EXPIRED), state=state)
            return
        self._quota_decision(run_id, state)

    def reconcile_quota(self, run_id):
        """Apply deferred quota decisions at a boundary that permits host mutations."""
        with self._lock(run_id):
            state = self.store.run(run_id)
            if state["status"] != "active" or state["mode"] == Mode.FAST.value:
                return Decision(state["status"] == "active")
            if self.usage_provider is not None and not state["epoch"]:
                self._initial_quota(run_id, state)
                state = self.store.run(run_id)
                if state["status"] != "active":
                    return Decision(False, "run is held by quota policy")
            return self._quota_decision(run_id, state)

    def _quota_decision(self, run_id, state, *, apply_hold=True, reading=None):
        if reading is None:
            reading = read_dispatch(self._watch_dir(run_id), state["epoch"])
        sample = reading.sample
        if sample is None:
            if reading.save_latched:
                if apply_hold:
                    self._hold(run_id, DecisionHold("halted", HoldReason.QUOTA_WAIT), state=state,
                               goal_reason="quota_wait")
                return Decision(False, "quota floor reached")
            return Decision(False, "fresh quota telemetry is required")
        decision = self._evaluate_quota(state, sample)
        if decision.action == QuotaAction.SAVE_AND_STOP:
            if apply_hold:
                self._hold(run_id, DecisionHold("halted", HoldReason.QUOTA_WAIT), state=state,
                           goal_reason="quota_wait")
            return Decision(False, "quota floor reached")
        if not reading.allowed:
            return Decision(False, "watcher telemetry is unhealthy or expired")
        warning = preflight(sample, state["mode"], self.quota_policy, now=time.time(),
                            high_stakes=state["high_stakes"], estimated_minutes=state["estimated_minutes"],
                            weekly_exception_until=state.get("weekly_exception_until"))
        # Window durations are strings in persistent JSON.
        report = {**asdict(warning), "reset_times": {str(key): item for key, item in warning.reset_times.items()}}
        if report != state["quota_preflight"]:
            state["quota_preflight"] = report
            self._save(run_id, state)
        if warning.warning and state["quota_confirmed_at"] is None:
            if apply_hold:
                active = self._goal_active(run_id)
                self._hold(run_id, DecisionHold.for_quota_confirmation(active_goal=active),
                           state=state, checkpoint=True)
            return Decision(False, "user quota confirmation is required")
        return Decision(True)

    def status(self, run_id: str) -> dict:
        identifier(run_id)
        with self.store.transaction() as tx:
            state = self.store.run(run_id, tx)
            tasks = self.tasks.current(run_id, tx)
            checkpoint = self.checkpoints.latest(run_id, tx)
        sample = self._sample(run_id, state)
        quota = self._evaluate_quota(state, sample) if sample else None
        return {"run_id": run_id, **state, "tasks": tasks, "checkpoint": checkpoint,
                "dispatch_allowed": state["status"] == "active" and self._healthy(run_id, state),
                "quota": ({"action": quota.action.value, "remaining": quota.remaining,
                           "horizon_seconds": quota.horizon_seconds if finite(quota.horizon_seconds) else None}
                          if quota else None)}

    def _target_paths(self, run_id, state):
        with self.store.transaction() as tx:
            tasks = self.tasks.current(run_id, tx)
        return unique_paths((
            *state["files"], *state["changed_files"],
            *(path for task in tasks.values() for path in task["contract"]["claimed_writes"]),
        ))

    def _checkpoint(self, run_id, label, state):
        mode = Mode.parse(state["mode"])
        paths = self._target_paths(run_id, state) if mode == Mode.BUILD else ()
        return self.checkpoints.create(run_id, mode, label, paths)

    def checkpoint(self, run_id: str, label: str) -> dict:
        with self._lock(run_id):
            state = self.store.run(run_id)
            self._observe(run_id, state)
            return self._checkpoint(run_id, label, state)

    def _hold(self, run_id, hold, *, state, checkpoint=True, goal_reason=None):
        if state["status"] == "complete":
            raise ValueError("a completed run cannot be paused")
        hold_id = uuid4().hex
        active_goal = self._goal_active(run_id)
        state.update(status=hold.status, hold_reason=hold.reason.value, question=hold.question,
                     hold_id=hold_id, goal_pause_confirmed=None)
        with self.store.transaction(write=True) as tx:
            self.store.save_run(run_id, state, tx)
            self.store.put("decision_holds", run_id, hold_id, {
                **asdict(hold), "observed_at": time.time(), "goal_active": active_goal,
            }, tx, immutable=True)
        try:
            if checkpoint:
                self._checkpoint(run_id, hold.status, state)
        finally:
            try:
                self._stop_watch(run_id, state)
            finally:
                if active_goal:
                    state["goal_pause_confirmed"] = False
                    try:
                        self.goal_bridge.pause(run_id, goal_reason or hold.reason.value)
                        state["goal_pause_confirmed"] = self.goal_bridge.status(run_id) == "paused"
                    finally:
                        self._save(run_id, state)
                    if not state["goal_pause_confirmed"]:
                        raise RuntimeError("Goal pause could not be confirmed")

    def pause_decision(self, run_id: str, question: str) -> dict:
        hold = DecisionHold.for_decision(question)
        with self._lock(run_id):
            state = self.store.run(run_id)
            self._observe(run_id, state)
            self._hold(run_id, hold, state=state)
            return self.status(run_id)

    def _resume(self, run_id, state, *, confirmed=False):
        self._verify_release()
        binding_path = self._run_dir(run_id) / "run-binding.json"
        if binding_path.exists():
            if self.manifest is None or read_json(binding_path) != self.manifest.binding(run_id, self.project):
                return Decision(False, "the run's pinned release is unavailable")
        if state["mode"] != Mode.FAST.value:
            if self.usage_provider is None:
                return Decision(False, "quota telemetry is unavailable")
            try:
                sample = self.usage_provider()
                now = time.time()
                quota = self._evaluate_quota(state, sample)
                if not 0 <= now - sample.observed_at < quota.refresh_interval:
                    return Decision(False, "fresh quota telemetry is required for resume")
                if quota.action == QuotaAction.SAVE_AND_STOP:
                    return Decision(False, "quota floor reached")
                directory = self._watch_dir(run_id)
                if directory.exists():
                    Watcher.authorize_resume(directory, sample, self.quota_policy,
                                             weekly_exception_until=state.get("weekly_exception_until"))
            except (OSError, ValueError, TypeError, AttributeError):
                return Decision(False, "fresh same-account quota recovery is required")
        at = time.time() if confirmed else state["quota_confirmed_at"]
        state.update(status="active", hold_reason=None, question=None, hold_id=None,
                     quota_confirmed_at=at, spin=asdict(SpinBreaker()), progress={})
        self._save(run_id, state)
        if state["mode"] != Mode.FAST.value:
            self._initial_quota(run_id, state)
        return Decision(state["status"] == "active", state["hold_reason"] or "")

    def resume(self, run_id: str, trigger: ResumeTrigger) -> Decision:
        trigger = ResumeTrigger(trigger)
        with self._lock(run_id):
            state = self.store.run(run_id)
            if state["status"] == "active":
                if state["mode"] == Mode.FAST.value or self._healthy(run_id, state):
                    return Decision(True)
                if trigger == ResumeTrigger.QUOTA_RESET:
                    return Decision(False, "an active run is not waiting on a quota reset")
                self._stop_watch(run_id, state)
                return self._resume(run_id, state)
            if state["hold_reason"] is None or state["status"] == "awaiting_quota_confirm":
                return Decision(False, "this run requires a different resume action")
            hold = DecisionHold(state["status"], HoldReason(state["hold_reason"]), state["question"])
            if trigger != ResumeTrigger.USER and not hold.can_auto_resume(trigger):
                return Decision(False, "resume trigger does not match the hold reason")
            return self._resume(run_id, state)

    def confirm_quota(self, run_id: str, message: str) -> Decision:
        with self._lock(run_id):
            state = self.store.run(run_id)
            return self._confirm(run_id, state, message)

    def _confirm(self, run_id, state, message):
        if state["status"] != "awaiting_quota_confirm":
            return Decision(False, "no quota confirmation is pending")
        reply = classify_reply(message)
        if reply == Reply.CANCEL:
            self._hold(run_id, DecisionHold("halted", HoldReason.EXPLICIT_STOP), state=state)
            return Decision(False, "run stopped by user")
        if reply != Reply.CONFIRM:
            return Decision(False, "quota confirmation is still pending")
        return self._resume(run_id, state, confirmed=True)

    def on_session_start(self, run_id):
        return self.status(run_id)

    def promote(self, run_id: str, mode: Mode, *, slot_limit=4) -> bool:
        with self._lock(run_id):
            state = self.store.run(run_id)
            target = ModeState(Mode.parse(state["mode"]))
            if state["status"] != "active" or not target.advance(mode):
                return False
            state["mode"] = target.mode.value
            if target.mode == Mode.DEBATE:
                state["debate"] = DebateMachine(
                    ("position-1", "position-2", "position-3"), slot_limit,
                ).to_record()
                state["debate_roles"] = _debate_roles()
            self._save(run_id, state)
            self._initial_quota(run_id, state)
            return True

    def on_user_prompt(self, run_id: str, message: str, *, real_user: bool = True) -> Decision:
        if not real_user:
            return Decision(False, "automatic input cannot clear a decision hold")
        with self._lock(run_id):
            state = self.store.run(run_id)
            self.stop_latch.reset(run_id)
            state.update(spin=asdict(SpinBreaker()), progress={})
            self._save(run_id, state)
            if state["status"] == "awaiting_quota_confirm":
                return self._confirm(run_id, state, message)
            if state["status"] == "awaiting_user_decision" and message.strip():
                if classify_reply(message) == Reply.CANCEL:
                    self._hold(run_id, DecisionHold("halted", HoldReason.EXPLICIT_STOP), state=state)
                    return Decision(False, "run stopped by user")
                return self._resume(run_id, state)
            return Decision(state["status"] == "active")

    def _observe(self, run_id, state, *, paths=(), write=False, start_watcher=True):
        changes = tuple(self.workspace_diff.changed_paths()) if self.workspace_diff else ()
        found = set(unique_paths((*changes, *paths, *state["changed_files"])))
        live = project_hashes(self.project, found)
        prior = state.get("observed_files", {})
        progress = live != prior
        newly_found = {name for name in live if name not in prior or live[name] != prior[name]}
        mode = ModeState(Mode.parse(state["mode"]), set(state["dirty_unverified_files"]))
        verifier = state.get("verifier")
        if verifier and found:
            previous = verifier["output_hashes"]
            newly_found = {name for name in found if name not in previous or live[name] != previous[name]}
        advanced = mode.observe(newly_found, write=write)
        state.update(mode=mode.mode.value, changed_files=sorted(found),
                     dirty_unverified_files=sorted(mode.dirty_unverified_files), observed_files=live)
        if progress or advanced:
            self._save(run_id, state)
        if advanced and start_watcher and state["status"] == "active":
            self._start_watch(run_id, state)
        return progress or advanced

    def _admit_dispatch(self, run_id, state, *, apply_hold=True):
        if state["status"] != "active" or state["mode"] == Mode.FAST.value:
            return Decision(False, "dispatch requires an active supervised run")
        root = self._watch_dir(run_id)
        reading = read_dispatch(root, state["epoch"])
        admission = self._quota_decision(run_id, state, apply_hold=apply_hold, reading=reading)
        if not admission.allowed:
            return admission
        sample = reading.sample
        quota = self._evaluate_quota(state, sample)
        if quota.action == QuotaAction.CHECKPOINT_REQUIRED:
            files = project_hashes(self.project, self._target_paths(run_id, state))
            previous = self.checkpoints.latest(run_id)
            if (state["quota_checkpoint_at"] != sample.observed_at or previous is None
                    or state["mode"] == Mode.BUILD.value and previous["files"] != files
                    or not self.checkpoints.verify_record(run_id, previous)):
                self._checkpoint(run_id, "quota threshold", state)
                state["quota_checkpoint_at"] = sample.observed_at
                self._save(run_id, state)
            latest = read_dispatch(root, state["epoch"])
            if not latest.allowed or latest.sample != sample:
                return Decision(False, "watcher telemetry changed during checkpoint validation")
        return Decision(True, "watcher dispatch check")

    def evaluate_pre_tool(self, run_id: str, event: ToolEvent, *, apply_hold=True) -> Decision:
        action = ToolAction(event.action)
        if action == ToolAction.GOAL_UPDATE and event.requested_status == "blocked":
            return Decision(False, "pause for a user decision")
        if action not in {ToolAction.WRITE, ToolAction.DISPATCH, ToolAction.FOLLOWUP, ToolAction.MESSAGE}:
            return Decision(True)
        with self._lock(run_id):
            with self.store.transaction() as tx:
                state = self.store.run(run_id, tx)
                tasks = self.tasks.current(run_id, tx, state=state)
                events = (self.store.records("subagent_events", run_id, tx)
                          if action in {ToolAction.FOLLOWUP, ToolAction.MESSAGE} or state.get("debate") else {})
            if action == ToolAction.WRITE:
                return self._admit_write(state, event, tasks)
            if event.agent_id is not None or state["status"] != "active":
                return Decision(False, "the coordinator must dispatch an active run")
            debate = _debate(state)
            if action == ToolAction.MESSAGE:
                done = any(row["kind"] == "stop" and row["agent_id"] == event.target_agent_id
                           for row in events.values())
                if debate and done and not self._agent_active(events, event.target_agent_id):
                    return Decision(False, "use a follow-up turn for a stopped debate agent")
                return Decision(True)
            if action == ToolAction.FOLLOWUP:
                if (not debate or debate.stage != DebateStage.R2_CRITIQUE or debate.fresh_r2
                        or event.task_id not in debate.dispatched
                        or event.task_id in debate.rounds["R2"]
                        or event.task_id in state.get("followup_intents", [])
                        or debate.rounds["R1"][event.task_id]["agent_id"] != event.target_agent_id
                        or self._agent_active(events, event.target_agent_id)):
                    return Decision(False, "follow-up requires a completed R1 and one planned R2 slot")
                decision = self._admit_dispatch(run_id, state, apply_hold=apply_hold)
                if decision.allowed:
                    state["followup_intents"] = sorted(set((*state.get("followup_intents", []), event.task_id)))
                    self._save(run_id, state)
                return decision
            task = tasks.get(event.task_id)
            if task:
                if (task["status"] != "pending" or any(tasks[key]["status"] != "done"
                                                      for key in task["contract"]["depends_on"])):
                    return Decision(False, "task is not ready for dispatch")
                if event.task_id in self.tasks.invalidate_drift(run_id):
                    return Decision(False, "task dependencies or pinned files drifted")
                role = task["contract"]["role"]
            elif debate and event.task_id in debate.dispatched and (
                debate.stage == DebateStage.R1_POSITIONS and event.task_id not in debate.rounds["R1"]
                or debate.stage == DebateStage.R2_CRITIQUE and debate.fresh_r2
                and event.task_id not in debate.rounds["R2"]
            ):
                role = state.get("debate_roles", {}).get(event.task_id, "researcher")
                if any(row["kind"] == "start" and row.get("task_id") == event.task_id
                       and row.get("round") == ("R1" if debate.stage == DebateStage.R1_POSITIONS else "R2")
                       for row in events.values()):
                    return Decision(False, "debate slot already started")
            else:
                return Decision(False, "agent dispatch requires a planned task")
            if self.policy is None or self.policy.validate(role, event.variant, event.effort) is not True:
                return Decision(False, "role policy refused the dispatch")
            if role == "verifier" and state["mode"] == Mode.BUILD.value:
                checkpoint = self.checkpoints.latest(run_id)
                if (not checkpoint or checkpoint["metadata_only"]
                        or not self.checkpoints.verify_record(run_id, checkpoint)
                        or checkpoint["files"] != project_hashes(self.project, self._target_paths(run_id, state))):
                    return Decision(False, "verification requires a current rehearsed checkpoint")
            decision = self._admit_dispatch(run_id, state, apply_hold=apply_hold)
            if decision.allowed:
                return self._reserve_dispatch(run_id, state, event)
            return decision

    def _reserve_dispatch(self, run_id, state, event):
        admissions = state.setdefault("dispatch_admissions", {})
        prior = admissions.get(event.task_id)
        if prior and prior["plan_version"] == state["plan_version"]:
            if event.tool_use_id and prior["tool_use_id"] == event.tool_use_id:
                return Decision(True)
            return Decision(False, "dispatch is already awaiting a native outcome")
        admissions[event.task_id] = {"plan_version": state["plan_version"], "tool_use_id": event.tool_use_id}
        self._save(run_id, state)
        return Decision(True)

    @staticmethod
    def _admit_write(state, event, tasks):
        if state["status"] != "active":
            return Decision(False, "run is on hold")
        try:
            paths = set(unique_paths(event.paths))
        except UnsafePath as error:
            return Decision(False, str(error))
        if not paths:
            return Decision(False, "write targets must be known before execution")
        if event.agent_id is None:
            if state["mode"] != Mode.BUILD.value:
                return Decision(True)
            allowed = set(state["direct_writes"])
        else:
            allowed = {path for task in tasks.values()
                       if task["agent_id"] == event.agent_id and task["status"] == "running"
                       and task["contract"]["role"] not in {"verifier", "researcher", "architect", "coordinator"}
                       for path in task["contract"]["claimed_writes"]}
        return Decision(paths <= allowed, "" if paths <= allowed else "write is outside the agent's claims")

    @staticmethod
    def _agent_active(events, agent_id):
        related = [row for row in events.values() if row["agent_id"] == agent_id]
        return bool(related and max(related, key=lambda row: row["at_ns"])["kind"] == "start")

    def _progress(self, run_id, state, turn_id, *, tool=False, transition=False):
        if turn_id and (tool or transition):
            progress = state["progress"]
            entry = progress.setdefault(turn_id, {"tools": 0, "transitions": 0})
            entry["tools"] += int(tool)
            entry["transitions"] += int(transition)
            if len(progress) > 32:
                oldest = next(key for key in progress if key != turn_id)
                del progress[oldest]
        if tool or transition:
            self.stop_latch.reset(run_id)
            self._save(run_id, state)

    def evaluate_post_tool(self, run_id: str, event: ToolEvent, *, start_watcher=True) -> Decision:
        action = ToolAction(event.action)
        with self._lock(run_id):
            state = self.store.run(run_id)
            if state["status"] == "complete":
                return Decision(True)
            if action == ToolAction.DISPATCH and event.agent_id is None and not event.succeeded:
                admissions = state.setdefault("dispatch_admissions", {})
                pending = admissions.get(event.task_id)
                if pending and pending["tool_use_id"] == event.tool_use_id:
                    del admissions[event.task_id]
                    self._save(run_id, state)
            writes = action == ToolAction.WRITE and event.succeeded is True
            if action != ToolAction.READ or writes:
                changed = self._observe(run_id, state, paths=event.paths if writes else (), write=writes,
                                        start_watcher=start_watcher)
            else:
                changed = False
            if event.agent_id is None and event.succeeded is True:
                if action == ToolAction.FOLLOWUP and event.task_id:
                    state["followups"] = sorted(set((*state.get("followups", []), event.task_id)))
                self._progress(run_id, state, event.turn_id,
                               tool=action in {ToolAction.WRITE, ToolAction.DISPATCH, ToolAction.FOLLOWUP},
                               transition=changed)
            elif action == ToolAction.FOLLOWUP and event.agent_id is None and event.task_id:
                state["followup_intents"] = [slot for slot in state.get("followup_intents", [])
                                             if slot != event.task_id]
                self._save(run_id, state)
            return Decision(True, "workspace changes recorded" if changed else "")

    def record_subagent_start(self, run_id: str, agent_id: str, turn_id: str, *, task_id: str,
                              agent_path: str | None = None) -> dict:
        if not isinstance(agent_id, str) or not agent_id.strip() or agent_id == "primary" or not turn_id:
            raise ValueError("a native worker identity and turn id are required")
        with self._lock(run_id):
            state = self.store.run(run_id)
            key = _event_key("start", agent_id, turn_id)
            with self.store.transaction() as tx:
                existing = self.store.get("subagent_events", run_id, key, tx)
                planned = self.tasks.current(run_id, tx)
                events = self.store.records("subagent_events", run_id, tx)
            if existing:
                if existing["task_id"] != task_id or existing.get("agent_path") != agent_path:
                    raise ValueError("agent start already belongs to another task")
                return existing
            if state["status"] != "active" or self._agent_active(events, agent_id):
                raise ValueError("agent start is outside an active assignment")
            debate = _debate(state)
            round_name = None
            if debate and task_id in debate.slots:
                if task_id not in debate.dispatched or debate.stage not in {DebateStage.R1_POSITIONS,
                                                                          DebateStage.R2_CRITIQUE}:
                    raise ValueError("unplanned debate start")
                round_name = "R1" if debate.stage == DebateStage.R1_POSITIONS else "R2"
                if task_id in debate.rounds[round_name] or any(
                    row["kind"] == "start" and row["task_id"] == task_id and row["round"] == round_name
                    for row in events.values()
                ):
                    raise ValueError("debate slot already started")
            elif task_id in planned:
                task = planned[task_id]
                if task["status"] == "pending":
                    self.tasks.begin(run_id, task_id, agent_id)
                elif task["status"] != "running" or task["agent_id"] != agent_id:
                    raise ValueError("task already belongs to another assignment")
            else:
                raise ValueError("agent task is outside the plan")
            state = self.store.run(run_id)
            result = {"kind": "start", "agent_id": agent_id, "turn_id": turn_id, "task_id": task_id,
                      "round": round_name, "at_ns": time.time_ns(), "plan_version": state["plan_version"],
                      "agent_path": agent_path,
                      "role": (planned[task_id]["contract"]["role"] if task_id in planned
                               else state.get("debate_roles", {}).get(task_id, "researcher"))}
            with self.store.transaction(write=True) as tx:
                self.store.put("subagent_events", run_id, key, result, tx, immutable=True)
                if state.get("dispatch_admissions", {}).pop(task_id, None):
                    self.store.save_run(run_id, state, tx)
            return result

    def record_subagent_stop(self, run_id: str, agent_id: str, turn_id: str, *, output: str = "",
                             succeeded: bool = True, evidence: RoundEvidence | None = None,
                             verified_output_hashes: dict[str, str | None] | None = None) -> dict:
        if not isinstance(output, str) or not turn_id:
            raise ValueError("worker completion requires a turn id and text output")
        with self._lock(run_id):
            state = self.store.run(run_id)
            key = _event_key("stop", agent_id, turn_id)
            with self.store.transaction() as tx:
                existing = self.store.get("subagent_events", run_id, key, tx)
                events = self.store.records("subagent_events", run_id, tx)
                tasks = self.tasks.current(run_id, tx)
                start = events.get(_event_key("start", agent_id, turn_id))
            digest = hashlib.sha256(output.encode("utf-8")).hexdigest()
            if existing:
                if (existing["output_hash"] != digest or existing["succeeded"] != succeeded
                        or existing["verified_output_hashes"] != verified_output_hashes):
                    raise ValueError("worker completion evidence is already sealed")
                return existing
            debate = _debate(state)
            if start is None or start["round"] is not None:
                if not debate:
                    raise ValueError("worker completion has no matching start")
                if start is None:
                    r1 = debate.rounds["R1"]
                    matches = [slot for slot, row in r1.items()
                               if row["agent_id"] == agent_id and slot in debate.dispatched
                               and slot in state.get("followup_intents", [])]
                    if debate.stage != DebateStage.R2_CRITIQUE or debate.fresh_r2 or len(matches) != 1:
                        raise ValueError("follow-up completion has no matching R1 assignment")
                    task_id = matches[0]
                    round_name = "R2"
                else:
                    task_id, round_name = start["task_id"], start["round"]
                result = self._record_round(run_id, state, debate, task_id, round_name, agent_id, turn_id,
                                            output, succeeded, evidence, key, digest)
            else:
                task_id = start["task_id"]
                if start["plan_version"] != state["plan_version"]:
                    raise ValueError("worker completion belongs to an older plan")
                if succeeded:
                    self.tasks.finish(run_id, task_id, agent_id)
                else:
                    self.tasks.fail(run_id, task_id, agent_id, "worker failed")
                self._observe(run_id, state)
                if verified_output_hashes is not None:
                    self._accept_verifier(run_id, state, tasks, task_id, agent_id,
                                          succeeded, verified_output_hashes)
                result = {"kind": "stop", "agent_id": agent_id, "turn_id": turn_id, "task_id": task_id,
                          "succeeded": succeeded, "output_hash": digest, "at_ns": time.time_ns(),
                          "round": None, "verified_output_hashes": verified_output_hashes,
                          "plan_version": state["plan_version"]}
                with self.store.transaction(write=True) as tx:
                    self.store.put("subagent_events", run_id, key, result, tx, immutable=True)
                    self.store.save_run(run_id, state, tx)
            self._progress(run_id, state, None, transition=succeeded)
            return result

    def _record_round(self, run_id, state, debate, slot, round_name, agent_id, turn_id, output,
                      succeeded, evidence, key, digest):
        result = {"kind": "stop", "agent_id": agent_id, "turn_id": turn_id, "task_id": slot,
                  "succeeded": succeeded, "output_hash": digest, "at_ns": time.time_ns(), "round": round_name,
                  "verified_output_hashes": None, "plan_version": state["plan_version"]}
        row = None
        if not succeeded:
            debate.reject("agent_failure")
        else:
            expected = {"R1": DebateStage.R1_POSITIONS, "R2": DebateStage.R2_CRITIQUE}[round_name]
            if debate.stage != expected:
                raise ValueError("completion is outside its active debate round")
            proof = RoundEvidence(turn_id=turn_id) if evidence is None else evidence
            if proof.turn_id != turn_id:
                raise ValueError("round evidence belongs to a different turn")
            try:
                row = debate.record(slot, agent_id, output, time.time(), proof)
            except ValueError:
                if debate.failure == "agent_timeout":
                    state["debate"] = debate.to_record()
                    self._save(run_id, state)
                raise
        state["debate"] = debate.to_record()
        with self.store.transaction(write=True) as tx:
            self.store.put("subagent_events", run_id, key, result, tx, immutable=True)
            if row:
                self.store.put("debate_rounds", run_id, f"{round_name}:{slot}", row, tx, immutable=True)
            self.store.save_run(run_id, state, tx)
        return result

    def _accept_verifier(self, run_id, state, tasks, task_id, agent_id, succeeded, hashes):
        producers = {task["agent_id"] for task in tasks.values() if task["contract"]["claimed_writes"]}
        checkpoint = self.checkpoints.latest(run_id)
        if (not succeeded or state["mode"] != Mode.BUILD.value
                or tasks[task_id]["contract"]["role"] != "verifier" or agent_id in producers
                or agent_id == "primary" or not isinstance(hashes, dict)):
            raise ValueError("verification requires an independent completed worker")
        actual = project_hashes(self.project, self._target_paths(run_id, state))
        if (hashes != actual or not checkpoint or checkpoint["metadata_only"] or checkpoint["files"] != actual
                or not self.checkpoints.verify_record(run_id, checkpoint)):
            raise ValueError("verification does not match the current rehearsed checkpoint and files")
        state["verifier"] = {"agent_id": agent_id, "output_hashes": actual, "checkpoint_id": checkpoint["id"]}
        state["dirty_unverified_files"] = []

    def debate_wave(self, run_id: str) -> tuple[str, ...]:
        with self._lock(run_id):
            state = self.store.run(run_id)
            debate = _debate(state)
            if debate is None or not self._admit_dispatch(run_id, state).allowed:
                return ()
            if debate.stage == DebateStage.DEBATE_INIT:
                sample = self._sample(run_id, state)
                if state["high_stakes"] and sample and self._evaluate_quota(state, sample).remaining >= 25:
                    state["debate_roles"]["position-2"] = "verifier"
                debate.start(time.time())
            wave = () if debate.check_timeout(time.time()) else debate.dispatch_wave()
            state["debate"] = debate.to_record()
            self._save(run_id, state)
            return wave

    def debate_mid_gate(self, run_id: str, summary: str) -> Decision:
        with self._lock(run_id):
            state = self.store.run(run_id)
            debate = _debate(state)
            if debate is None or debate.stage != DebateStage.MID_GATE:
                raise ValueError("no mid-debate gate is pending")
            sample = self._sample(run_id, state)
            if sample is None:
                return Decision(False, "fresh quota telemetry is required")
            decision = self._evaluate_quota(state, sample)
            if not self._healthy(run_id, state) and decision.action != QuotaAction.SAVE_AND_STOP:
                return Decision(False, "fresh quota telemetry is required")
            allowed = debate.mid_gate(decision.remaining, decision.horizon_seconds, summary,
                                      time.time(), self.quota_policy)
            state["debate"] = debate.to_record()
            self._save(run_id, state)
            if not allowed:
                self._hold(run_id, DecisionHold("halted", HoldReason.QUOTA_WAIT), state=state,
                           goal_reason="quota_wait")
            return Decision(allowed, debate.failure or "")

    def _audit(self, run_id, state):
        self.tasks.invalidate_drift(run_id)
        with self.store.transaction() as tx:
            planned = self.tasks.current(run_id, tx)
            checkpoint = self.checkpoints.latest(run_id, tx)
            events = self.store.records("subagent_events", run_id, tx)
        completions = {(row["task_id"], row["agent_id"]) for row in events.values()
                       if row["kind"] == "stop" and row["succeeded"]
                       and row["plan_version"] == state["plan_version"]}
        for task_id, task in planned.items():
            if task["status"] == "done" and (task_id, task["agent_id"]) not in completions:
                task["status"] = "unconfirmed"
        mode = Mode.parse(state["mode"])
        files = project_hashes(self.project, self._target_paths(run_id, state)) if mode == Mode.BUILD else {}
        verified = bool(checkpoint and not checkpoint["metadata_only"] and checkpoint["files"] == files
                        and self.checkpoints.verify_record(run_id, checkpoint))
        return audit_delivery(mode, planned=planned, debate=_debate(state), disk_hashes=files,
                              producer_ids={row["agent_id"] for row in planned.values()
                                            if row["contract"]["claimed_writes"]},
                              verifier=state["verifier"], dirty_files=state["dirty_unverified_files"],
                              checkpoint_verified=verified, workspace_observed=self.workspace_diff is not None)

    def _delivery_audit(self, run_id, state, *, observe=True):
        try:
            if observe:
                self._observe(run_id, state)
            return self._audit(run_id, state)
        except (OSError, UnsafePath):
            missing = ("inspect unsafe or unavailable workspace paths",)
            return DeliveryAudit(missing, hashlib.sha256(canonical_json(missing)).hexdigest())

    def complete(self, run_id: str, summary: str) -> dict:
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("completion summary is required")
        with self._lock(run_id):
            state = self.store.run(run_id)
            if state["status"] == "complete":
                return {"exit_code": 0, "missing": [], "summary": state["summary"]}
            debate = _debate(state)
            if debate and debate.stage == DebateStage.R3_SYNTHESIS and state["status"] == "active":
                debate.finish(summary)
                state["debate"] = debate.to_record()
            audit = self._delivery_audit(run_id, state)
            if audit.complete and state["status"] != "active":
                audit = DeliveryAudit(("resolve active hold",), audit.fingerprint)
            if audit.complete:
                audit = self._delivery_audit(run_id, state)
            result = {"exit_code": audit.exit_code, "missing": list(audit.missing),
                      "delivery_audit_fingerprint": audit.fingerprint, "message": audit.report}
            state["delivery_status"] = "complete" if audit.complete else "incomplete_delivery"
            with self.store.transaction(write=True) as tx:
                if audit.complete:
                    state.update(status="complete", summary=summary)
                    result["summary"] = summary
                self.store.save_run(run_id, state, tx)
                self.store.put("audit_log", run_id, uuid4().hex, result, tx, immutable=True)
            if audit.complete:
                self._stop_watch(run_id, state)
            return result

    def evaluate_stop(self, run_id: str, event: StopEvent) -> Decision:
        if event.agent_id is not None:
            return Decision(True)
        with self._lock(run_id):
            state = self.store.run(run_id)
            if event.user_stop_pending or state["status"] in _QUIESCENT:
                return Decision(True)
            unsafe = False
            try:
                workspace_progress = self._observe(run_id, state)
            except (OSError, UnsafePath):
                workspace_progress = False
                unsafe = True
            with self.store.transaction() as tx:
                events = self.store.records("subagent_events", run_id, tx)
            debate = _debate(state)
            if debate and debate.check_timeout(time.time()):
                state["debate"] = debate.to_record()
            active = {row["agent_id"] for row in events.values() if self._agent_active(events, row["agent_id"])}
            if debate and debate.stage == DebateStage.R2_CRITIQUE:
                active.update(debate.rounds["R1"][slot]["agent_id"] for slot in state.get("followups", [])
                              if slot not in debate.rounds["R2"])
            progress = state["progress"].get(event.turn_id, {})
            spin = SpinBreaker(**state["spin"])
            goal_active = self._goal_active(run_id)
            observed_turn = "spin:" + _event_key("turn", None, event.turn_id)
            with self.store.transaction(write=True) as tx:
                replayed = self.store.get("audit_log", run_id, observed_turn, tx)
                tripped = not replayed and spin.observe(
                    turn_id=event.turn_id, turn_trigger=event.turn_trigger, goal_active=goal_active,
                    active_children=len(active), progress_tools=progress.get("tools", 0),
                    state_transitions=progress.get("transitions", 0) + int(workspace_progress),
                )
                if not replayed:
                    self.store.put("audit_log", run_id, observed_turn, {"turn_id": event.turn_id,
                                   "turn_trigger": event.turn_trigger}, tx, immutable=True)
                if workspace_progress:
                    self.stop_latch.reset(run_id, tx)
                state["spin"] = asdict(spin)
                self.store.save_run(run_id, state, tx)
            if tripped:
                self._hold(run_id, DecisionHold.for_decision("User decision required after two idle Goal turns."),
                           state=state, goal_reason="spin_breaker")
                return Decision(True, "Goal paused for a user decision", breaker_tripped=True)
            sample = self._sample(run_id, state)
            if (sample and self._evaluate_quota(state, sample).action == QuotaAction.SAVE_AND_STOP
                    or sample is None and save_is_latched(self._watch_dir(run_id))):
                self._hold(run_id, DecisionHold("halted", HoldReason.QUOTA_WAIT), state=state,
                           goal_reason="quota_wait")
                return Decision(True, "quota floor reached")
            audit = self._delivery_audit(run_id, state, observe=unsafe)
            if audit.complete:
                return Decision(True)
            if reports_incomplete(event.last_assistant_message, audit):
                state["delivery_status"] = "incomplete_delivery"
                self._save(run_id, state)
                return Decision(True)
            block = self.stop_latch.consume(run_id, audit, stop_hook_active=event.stop_hook_active,
                                           turn_id=event.turn_id)
            return Decision(not block, audit.report if block else "")

    on_pre_tool = evaluate_pre_tool
    on_post_tool = evaluate_post_tool
    on_subagent_start = record_subagent_start
    on_subagent_stop = record_subagent_stop
    on_stop = evaluate_stop
