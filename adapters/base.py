"""Dependencies a host supplies to the portable engine."""

from typing import Mapping, Protocol

from agwf_core.engine import GoalBridge, RolePolicyProvider, WorkspaceDiffProvider
from agwf_core.watcher import UsageFetcher


class HookTranslator(Protocol):
    def dispatch(self, payload: Mapping[str, object]) -> dict: ...


class HostAdapter(Protocol):
    policy: RolePolicyProvider
    usage_provider: UsageFetcher
    goal_bridge: GoalBridge
    workspace_diff: WorkspaceDiffProvider
    hook_translator: HookTranslator
