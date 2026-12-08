"""Fixed role and model policy for Codex."""

from dataclasses import dataclass
from pathlib import Path
import tomllib
from types import MappingProxyType

from agwf_core.paths import check_ancestry, safe_path


_MAIN = frozenset({"gpt-6.2-sol", "gpt-6.2-astra"})
_WATCH = frozenset({"gpt-6.1-terra"})
ROLE_POLICY = MappingProxyType({
    "coordinator": (_MAIN, "xhigh"), "architect": (_MAIN, "xhigh"), "verifier": (_MAIN, "xhigh"),
    "implementer": (_MAIN, "medium"), "researcher": (_MAIN, "medium"),
    "limit_watcher": (_WATCH, "medium"),
})


def catalog_efforts(reply: dict) -> dict[str, frozenset]:
    data = reply.get("data")
    if not isinstance(data, list):
        raise ValueError("model/list data is unavailable")
    result = {}
    for row in data:
        if not isinstance(row, dict) or row.get("hidden") is True:
            continue
        name = row.get("model") or row.get("id")
        values = row.get("supportedReasoningEfforts", [])
        if isinstance(name, str) and isinstance(values, list):
            efforts = frozenset(option["reasoningEffort"] for option in values if isinstance(option, dict)
                                and isinstance(option.get("reasoningEffort"), str))
            if name in result and result[name] != efforts:
                raise ValueError("model/list returned conflicting capabilities")
            result[name] = efforts
    return result


@dataclass(frozen=True)
class RoleInstructions:
    name: str
    description: str
    developer_instructions: str


class CodexPolicy:
    def __init__(self, model_list: dict | None = None):
        self._catalog = None if model_list is None else catalog_efforts(model_list)

    def validate(self, role: str, variant: str | None, effort: str | None) -> bool:
        required = ROLE_POLICY.get(role)
        if not isinstance(variant, str) or not isinstance(effort, str) or required is None:
            return False
        models, role_effort = required
        return variant in models and effort == role_effort and (
            self._catalog is None or effort in self._catalog.get(variant, ())
        )

    @staticmethod
    def instructions(role: str, directory: Path | None = None) -> RoleInstructions:
        if role not in ROLE_POLICY:
            raise ValueError("unknown Codex role")
        root = check_ancestry(directory or Path(__file__).with_name("roles"))
        descriptor = tomllib.loads(safe_path(root, f"{role}.toml").read_text(encoding="utf-8"))
        if (set(descriptor) != {"name", "description", "skill", "memory"}
                or descriptor["name"] != role
                or descriptor["skill"] != f"{role}/SKILL.md" or descriptor["memory"] != f"{role}/MEMORY.md"
                or not isinstance(descriptor["description"], str) or not descriptor["description"].strip()):
            raise ValueError("invalid role descriptor")
        documents = [safe_path(root, descriptor[key]).read_text(encoding="utf-8").strip()
                     for key in ("skill", "memory")]
        if not all(documents):
            raise ValueError("role documents must contain instructions")
        return RoleInstructions(role, descriptor["description"], "\n\n".join(documents))
