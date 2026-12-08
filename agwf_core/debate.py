"""Three independent positions, a quota gate, then three critiques."""

from dataclasses import asdict, dataclass
from enum import StrEnum
import hashlib
import re

from .paths import identifier
from .quota import DEFAULT_POLICY, QuotaPolicy, finite


class DebateStage(StrEnum):
    DEBATE_INIT = "DEBATE_INIT"
    R1_POSITIONS = "R1_POSITIONS"
    MID_GATE = "MID_GATE"
    R2_CRITIQUE = "R2_CRITIQUE"
    R3_SYNTHESIS = "R3_SYNTHESIS"
    COMPLETE = "COMPLETE"
    INCOMPLETE_DELIVERY = "INCOMPLETE_DELIVERY"


@dataclass(frozen=True)
class RoundEvidence:
    source: str = "subagent_stop"
    turn_index: int | None = None
    task_complete: bool = True
    output_hash: str | None = None
    turn_id: str | None = None


_ROUND_STAGE = {DebateStage.R1_POSITIONS: "R1", DebateStage.R2_CRITIQUE: "R2"}


def _word_count(text, limit):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("round output is required")
    count = len(re.findall(r"\S+", text))
    if count > limit:
        raise ValueError(f"round output exceeds the {limit}-word budget")
    return count


class DebateMachine:
    def __init__(self, slots, slot_limit: int, *, fresh_r2: bool = False):
        self.slots = tuple(map(identifier, slots))
        if len(self.slots) != 3 or len(set(self.slots)) != 3 or type(slot_limit) is not int or slot_limit < 2:
            raise ValueError("debate requires three distinct tasks and at least one worker slot")
        self.slot_limit = slot_limit
        self.fresh_r2 = fresh_r2
        self.stage = DebateStage.DEBATE_INIT
        self.deadline = None
        self.dispatched = set()
        self.rounds = {"R1": {}, "R2": {}}
        self.summary = None
        self.synthesis = None
        self.failure = None

    def to_record(self):
        return {"slots": list(self.slots), "slot_limit": self.slot_limit, "fresh_r2": self.fresh_r2,
                "stage": self.stage.value, "deadline": self.deadline, "dispatched": sorted(self.dispatched),
                "rounds": self.rounds, "summary": self.summary, "synthesis": self.synthesis,
                "failure": self.failure}

    @classmethod
    def from_record(cls, record):
        machine = cls(record["slots"], record["slot_limit"], fresh_r2=record["fresh_r2"])
        machine.stage = DebateStage(record["stage"])
        machine.deadline = record["deadline"]
        machine.dispatched = set(record["dispatched"])
        machine.rounds = {key: dict(value) for key, value in record["rounds"].items()}
        machine.summary = record["summary"]
        machine.synthesis = record["synthesis"]
        machine.failure = record["failure"]
        return machine

    def start(self, now: float) -> None:
        if self.stage != DebateStage.DEBATE_INIT or not finite(now):
            raise ValueError("debate cannot enter its first round")
        self.stage = DebateStage.R1_POSITIONS
        self.deadline = now + 180

    def dispatch_wave(self) -> tuple[str, ...]:
        round_name = _ROUND_STAGE.get(self.stage)
        if not round_name:
            return ()
        active = len(self.dispatched - self.rounds[round_name].keys())
        capacity = min(3, self.slot_limit - 1) - active
        wave = tuple(slot for slot in self.slots if slot not in self.dispatched)[:capacity]
        self.dispatched.update(wave)
        return wave

    def check_timeout(self, now: float) -> bool:
        if self.deadline is not None and now >= self.deadline:
            self.reject("agent_timeout")
            return True
        return False

    def reject(self, reason):
        self.stage = DebateStage.INCOMPLETE_DELIVERY
        self.failure = reason
        self.deadline = None

    def mid_gate(self, remaining: float, horizon_seconds: float, summary: str, now: float,
                 policy: QuotaPolicy = DEFAULT_POLICY) -> bool:
        if self.stage != DebateStage.MID_GATE:
            raise ValueError("R1 must finish before the mid-debate gate")
        _word_count(summary, 600)
        self.summary = summary
        if remaining <= policy.stop_pct or horizon_seconds <= policy.early_reserve_sec:
            self.reject("debate R2 halted at quota floor")
            return False
        self.stage = DebateStage.R2_CRITIQUE
        self.dispatched.clear()
        self.deadline = now + 120
        return True

    def record(self, slot: str, agent_id: str, output: str, now: float,
               evidence: RoundEvidence = RoundEvidence()) -> dict:
        if self.check_timeout(now):
            raise ValueError("agent_timeout")
        round_name = _ROUND_STAGE.get(self.stage)
        if round_name is None or slot not in self.dispatched:
            raise ValueError(f"slot is not dispatched in the active round: {slot}")
        if not isinstance(agent_id, str) or not agent_id.strip():
            raise ValueError("agent id is required")
        digest = hashlib.sha256(output.encode("utf-8")).hexdigest() if isinstance(output, str) else None
        count = _word_count(output, 400 if round_name == "R1" else 300)
        if evidence.task_complete is not True:
            raise ValueError("completion evidence is required")
        position = self.rounds["R1"].get(slot)
        if round_name == "R2":
            prior_ids = {row["agent_id"] for row in self.rounds["R1"].values()}
            if (self.fresh_r2 and agent_id in prior_ids
                    or not self.fresh_r2 and agent_id != position["agent_id"]):
                raise ValueError("unexpected R2 agent identity")
            previous_turn = position["evidence"]["turn_id"]
            if previous_turn is not None and previous_turn == evidence.turn_id:
                raise ValueError("a separate agent turn is required for R2")
        if evidence.source == "rollout":
            if (round_name != "R2" or self.fresh_r2 or type(evidence.turn_index) is not int
                    or evidence.turn_index < 2 or evidence.output_hash != digest
                    or position["output_hash"] == digest):
                raise ValueError("R2 rollout evidence requires a distinct completed output")
        elif evidence.source != "subagent_stop":
            raise ValueError("unknown round evidence")
        row = {"slot": slot, "agent_id": agent_id, "word_count": count, "output_hash": digest,
               "evidence": asdict(evidence)}
        existing = self.rounds[round_name]
        if any(record["agent_id"] == agent_id for name, record in existing.items() if name != slot):
            raise ValueError("each round requires three distinct agents")
        if slot in existing and existing[slot] != row:
            raise ValueError("round slot is already sealed")
        existing[slot] = row
        if len(existing) == 3:
            self.deadline = None
            self.stage = DebateStage.MID_GATE if round_name == "R1" else DebateStage.R3_SYNTHESIS
        return row

    def finish(self, synthesis: str) -> None:
        if self.stage != DebateStage.R3_SYNTHESIS or not isinstance(synthesis, str) or not synthesis.strip():
            raise ValueError("synthesis requires all six milestones")
        self.synthesis = synthesis
        self.stage = DebateStage.COMPLETE

    def missing(self) -> tuple[str, ...]:
        missing = [f"{round_name}/{slot}" for round_name, results in self.rounds.items()
                   for slot in self.slots if slot not in results]
        if self.failure:
            missing.append(self.failure)
        elif self.stage != DebateStage.COMPLETE:
            missing.append("R3 synthesis")
        return tuple(missing)
