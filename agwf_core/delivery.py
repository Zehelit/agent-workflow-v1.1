"""Deterministic completion audit and a persistent one-block Stop latch."""

from dataclasses import dataclass
import hashlib
import re

from .debate import DebateMachine
from .io_atomic import canonical_json
from .modes import Mode
from .paths import unique_paths
from .store import Store


PREFIX = "INCOMPLETE_DELIVERY:"


@dataclass(frozen=True)
class DeliveryAudit:
    missing: tuple[str, ...]
    fingerprint: str

    @property
    def complete(self):
        return not self.missing

    @property
    def exit_code(self):
        return 0 if self.complete else 2

    @property
    def report(self):
        return "" if self.complete else f"{PREFIX} " + ", ".join(self.missing)


def audit_delivery(mode: Mode, *, planned=None, debate: DebateMachine | None = None,
                   producer_ids=(), verifier=None, disk_hashes=None, dirty_files=(),
                   checkpoint_verified=False, workspace_observed=True) -> DeliveryAudit:
    mode = Mode.parse(mode)
    planned = planned or {}
    producers = set(producer_ids)
    missing = [f"task {key}" for key, record in planned.items() if record.get("status") != "done"]
    current = disk_hashes if disk_hashes is not None else {}
    dirty = unique_paths(dirty_files)
    if debate is not None:
        missing.extend(debate.missing())
    elif mode == Mode.DEBATE:
        missing.append("debate milestones")
    if mode == Mode.BUILD:
        if not workspace_observed:
            missing.append("observe workspace changes")
        if not checkpoint_verified:
            missing.append("verified checkpoint")
        verifier_id = verifier.get("agent_id") if verifier else None
        if not verifier_id or verifier_id in producers:
            missing.append("independent verifier")
        else:
            expected = verifier["output_hashes"]
            missing.extend(f"output drift {path}" for path in set(expected) | set(current)
                           if path not in expected or path not in current or expected[path] != current[path])
        missing.extend(f"unverified file {path}" for path in dirty)
    ordered = tuple(sorted(set(missing)))
    proof = {
        "mode": mode.value, "missing": ordered, "files": current,
        "tasks": {key: state.get("status") for key, state in planned.items()},
        "rounds": debate.rounds if debate else None, "verifier": verifier,
        "checkpoint_verified": checkpoint_verified,
    }
    return DeliveryAudit(ordered, hashlib.sha256(canonical_json(proof)).hexdigest())


def reports_incomplete(message: str, audit: DeliveryAudit) -> bool:
    if not isinstance(message, str):
        return False
    message = message.lstrip()
    if not message.startswith(PREFIX):
        return False
    sentence = re.split(r"(?<=[.!?])\s|\r?\n", message, maxsplit=1)[0]
    return all(re.search(r"(?<![\w/.-])" + re.escape(item) + r"(?![\w/-])", sentence, re.I)
               for item in audit.missing)


class StopLatch:
    def __init__(self, store: Store):
        self.store = store

    def consume(self, run_id, audit: DeliveryAudit, *, stop_hook_active=False, turn_id=None, tx=None):
        if stop_hook_active is True or audit.complete:
            return False
        if tx is None:
            with self.store.transaction(write=True) as tx:
                return self.consume(run_id, audit, turn_id=turn_id, tx=tx)
        if self.store.get("stop_blocks", run_id, audit.fingerprint, tx):
            return False
        self.store.put("stop_blocks", run_id, audit.fingerprint,
                       {"count": 1, "first_turn_id": turn_id}, tx, immutable=True)
        return True

    def reset(self, run_id, tx=None):
        if tx is None:
            with self.store.transaction(write=True) as tx:
                self.reset(run_id, tx)
            return
        for key in self.store.records("stop_blocks", run_id, tx):
            self.store.delete("stop_blocks", run_id, key, tx)
