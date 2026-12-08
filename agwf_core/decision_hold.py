"""Reasons, authorized resume triggers and the two-turn Goal circuit breaker."""

from dataclasses import dataclass
from enum import StrEnum
import re


class HoldReason(StrEnum):
    QUOTA_WAIT = "quota_wait"
    USER_DECISION = "user_decision"
    EXPLICIT_STOP = "explicit_stop"
    TELEMETRY_EXPIRED = "telemetry_expired"


class ResumeTrigger(StrEnum):
    USER = "user"
    QUOTA_RESET = "quota_reset"
    TELEMETRY_RECOVERED = "telemetry_recovered"


class Reply(StrEnum):
    CONFIRM = "confirm"
    CANCEL = "cancel"
    UNRELATED = "unrelated"


_CANCEL = re.compile(r"(?<!\w)(?:iptal|dur|durdur|kapat|stop|cancel|no|hayır|hayir)(?!\w)", re.I)
_CONFIRM = re.compile(r"(?:evet|onay(?:la|lıyorum)?|kabul|devam(?: et)?|yes|confirm|proceed|continue)(?!\w)", re.I)


def classify_reply(message: str) -> Reply:
    text = message.strip().casefold().replace("i\u0307", "i")
    if _CANCEL.search(text):
        return Reply.CANCEL
    if _CONFIRM.match(text):
        return Reply.CONFIRM
    return Reply.UNRELATED


@dataclass(frozen=True)
class DecisionHold:
    status: str
    reason: HoldReason
    question: str | None = None

    @classmethod
    def for_decision(cls, question: str):
        if not isinstance(question, str) or not question.strip():
            raise ValueError("a user decision requires a question")
        return cls("awaiting_user_decision", HoldReason.USER_DECISION, question)

    @classmethod
    def for_quota_confirmation(cls, *, active_goal: bool):
        return cls("awaiting_quota_confirm",
                   HoldReason.USER_DECISION if active_goal else HoldReason.QUOTA_WAIT)

    def can_auto_resume(self, trigger: ResumeTrigger) -> bool:
        trigger = ResumeTrigger(trigger)
        if self.status == "awaiting_quota_confirm":
            return False
        return ((trigger == ResumeTrigger.QUOTA_RESET and self.reason == HoldReason.QUOTA_WAIT)
                or (trigger == ResumeTrigger.TELEMETRY_RECOVERED and
                    self.reason == HoldReason.TELEMETRY_EXPIRED))


@dataclass
class SpinBreaker:
    zero_turns: int = 0
    last_turn_id: str | None = None
    tripped: bool = False

    def observe(self, *, turn_id: str, turn_trigger: str, goal_active: bool,
                active_children: int, progress_tools: int, state_transitions: int) -> bool:
        if not turn_id or turn_id == self.last_turn_id or self.tripped:
            return False
        self.last_turn_id = turn_id
        if (not goal_active or turn_trigger != "goal" or active_children != 0
                or progress_tools != 0 or state_transitions != 0):
            self.zero_turns = 0
            return False
        self.zero_turns += 1
        self.tripped = self.zero_turns >= 2
        return self.tripped
