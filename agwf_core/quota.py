"""Quota decisions with percentage-point rates per minute and times in seconds."""

from dataclasses import dataclass, replace
from enum import StrEnum
import math
from types import MappingProxyType
from typing import Mapping

from .modes import Mode


WINDOWS = (300, 10080)


def finite(value) -> bool:
    return (type(value) is int and abs(value) <= 2**53
            or type(value) is float and math.isfinite(value))


@dataclass(frozen=True)
class UsageWindow:
    used: float
    resets_at: float
    rate: float = 0.0

    def __post_init__(self):
        if (not finite(self.used) or not 0 <= self.used <= 100 or not finite(self.resets_at)
                or self.resets_at <= 0 or not finite(self.rate) or self.rate < 0):
            raise ValueError("invalid usage window")

    @property
    def remaining(self) -> float:
        return 100.0 - self.used


@dataclass(frozen=True)
class UsageSnapshot:
    account_key: str
    observed_at: float
    windows: Mapping[int, UsageWindow]

    def __post_init__(self):
        if (not isinstance(self.account_key, str) or not self.account_key.strip()
                or not finite(self.observed_at) or self.observed_at <= 0
                or set(self.windows) != set(WINDOWS)
                or any(not isinstance(window, UsageWindow) or window.resets_at <= self.observed_at
                       for window in self.windows.values())):
            raise ValueError("invalid account, sample time, or quota windows")
        object.__setattr__(self, "windows", MappingProxyType(dict(self.windows)))

    def with_observed_rates(self, previous: "UsageSnapshot | None") -> "UsageSnapshot":
        if previous is None or previous.account_key != self.account_key or self.observed_at <= previous.observed_at:
            return self
        minutes = (self.observed_at - previous.observed_at) / 60
        rates = {}
        for duration, window in self.windows.items():
            old = previous.windows[duration]
            rate = (window.used - old.used) / minutes if window.resets_at == old.resets_at else 0
            rates[duration] = replace(window, rate=max(window.rate, rate))
        return replace(self, windows=rates)


@dataclass(frozen=True)
class QuotaPolicy:
    checkpoint_pct: float = 20
    stop_pct: float = 10
    preflight_warn_pct: float = 15
    early_reserve_sec: float = 120
    build_cost: float = 6
    debate_cost: float = 8
    high_stakes_cost: float = 12
    refresh_intervals: tuple[float, float, float, float] = (240, 120, 60, 30)

    def __post_init__(self):
        numbers = (self.stop_pct, self.preflight_warn_pct, self.checkpoint_pct, self.early_reserve_sec,
                   self.build_cost, self.debate_cost, self.high_stakes_cost, *self.refresh_intervals)
        if (not all(finite(n) and n > 0 for n in numbers) or len(self.refresh_intervals) != 4
                or not self.stop_pct < self.preflight_warn_pct <= self.checkpoint_pct < 100):
            raise ValueError("invalid quota policy")


DEFAULT_POLICY = QuotaPolicy()


class QuotaAction(StrEnum):
    CONTINUE = "CONTINUE"
    CHECKPOINT_REQUIRED = "CHECKPOINT_REQUIRED"
    SAVE_AND_STOP = "SAVE_AND_STOP"


@dataclass(frozen=True)
class QuotaDecision:
    action: QuotaAction
    remaining: float
    horizon_seconds: float
    refresh_interval: float
    decision_windows: tuple[int, ...]


@dataclass(frozen=True)
class Preflight:
    warning: bool
    estimated_cost: float
    remaining_after_cost: float
    remaining_300m: float
    remaining: float
    reset_times: dict[int, float]


def adaptive_interval(remaining: float, policy: QuotaPolicy = DEFAULT_POLICY) -> float:
    for boundary, interval in zip((35, policy.checkpoint_pct, policy.preflight_warn_pct),
                                  policy.refresh_intervals):
        if remaining > boundary:
            return interval
    return policy.refresh_intervals[-1]


def _decision_windows(snapshot, weekly_exception_until, now):
    observed = snapshot.observed_at if now is None else now
    if (finite(weekly_exception_until) and observed < weekly_exception_until
            <= snapshot.windows[10080].resets_at):
        return (300,)
    return WINDOWS


def evaluate_quota(snapshot: UsageSnapshot, policy: QuotaPolicy = DEFAULT_POLICY, *,
                   weekly_exception_until: float | None = None, now: float | None = None) -> QuotaDecision:
    durations = _decision_windows(snapshot, weekly_exception_until, now)
    windows = [snapshot.windows[duration] for duration in durations]
    remaining = min(window.remaining for window in windows)
    horizon = min(max(0.0, (100 - policy.stop_pct - window.used) / window.rate) * 60
                  if window.rate > 0 else math.inf for window in windows)
    if remaining <= policy.stop_pct or horizon <= policy.early_reserve_sec:
        action = QuotaAction.SAVE_AND_STOP
    elif remaining <= policy.checkpoint_pct:
        action = QuotaAction.CHECKPOINT_REQUIRED
    else:
        action = QuotaAction.CONTINUE
    return QuotaDecision(action, remaining, horizon, adaptive_interval(remaining, policy), durations)


def preflight(snapshot: UsageSnapshot, mode: Mode, policy: QuotaPolicy = DEFAULT_POLICY, *,
              estimated_minutes: float = 0, high_stakes: bool = False,
              weekly_exception_until: float | None = None, now: float | None = None) -> Preflight:
    if not finite(estimated_minutes) or estimated_minutes < 0:
        raise ValueError("estimated runtime must be nonnegative")
    mode = Mode.parse(mode)
    decision = evaluate_quota(snapshot, policy, weekly_exception_until=weekly_exception_until, now=now)
    base = {Mode.BUILD: policy.build_cost, Mode.DEBATE: policy.high_stakes_cost if high_stakes
            else policy.debate_cost, Mode.FAST: 0}[mode]
    rate = max(snapshot.windows[duration].rate for duration in decision.decision_windows)
    estimated = max(base, rate * estimated_minutes)
    remaining_300m = snapshot.windows[300].remaining
    margin = decision.remaining - estimated
    return Preflight(remaining_300m < policy.preflight_warn_pct or margin <= policy.stop_pct,
                     estimated, margin, remaining_300m, decision.remaining,
                     {duration: snapshot.windows[duration].resets_at for duration in decision.decision_windows})
