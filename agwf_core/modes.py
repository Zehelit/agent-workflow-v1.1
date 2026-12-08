"""Monotonic execution modes and unverified workspace changes."""

from dataclasses import dataclass, field
from enum import StrEnum

from .paths import unique_paths


class Mode(StrEnum):
    FAST = "Fast"
    DEBATE = "Debate"
    BUILD = "Build"

    @classmethod
    def parse(cls, value):
        if isinstance(value, str):
            for mode in cls:
                if mode.value.casefold() == value.casefold():
                    return mode
        raise ValueError(f"unknown mode: {value!r}")


_ORDER = {mode: rank for rank, mode in enumerate(Mode)}


@dataclass
class ModeState:
    mode: Mode = Mode.FAST
    dirty_unverified_files: set[str] = field(default_factory=set)

    def advance(self, requested: Mode) -> bool:
        requested = Mode.parse(requested)
        if _ORDER[requested] <= _ORDER[self.mode]:
            return False
        self.mode = requested
        return True

    def observe(self, paths=(), *, write=False) -> bool:
        files = unique_paths((*self.dirty_unverified_files, *paths))
        self.dirty_unverified_files = set(files)
        return self.advance(Mode.BUILD) if files or write else False
