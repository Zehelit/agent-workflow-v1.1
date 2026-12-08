"""Install hook declarations without moving existing Orca trust keys."""

import base64
import binascii
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
from uuid import uuid4

from agwf_core.io_atomic import atomic_write_bytes, canonical_json, read_bytes, strict_loads
from agwf_core.locks import FileLock
from agwf_core.paths import check_ancestry, safe_path


EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse",
          "SubagentStart", "SubagentStop", "Stop")
ORCA_INDEX = {
    "SessionStart": 0, "UserPromptSubmit": 1, "PreToolUse": 1, "PostToolUse": 0,
    "SubagentStart": 0, "SubagentStop": 0, "Stop": 0, "PermissionRequest": 0, "Interrupt": 0,
}
REPLACE_INDEX = frozenset({"UserPromptSubmit", "PreToolUse"})
PRE_MATCHER = (
    r"^(?:(?:[\w.-]+[._]|collaboration)?(?:update_goal|spawn_agent|followup_task|send_message)|"
    r"apply_patch|edit_file|write_file|create_file|Bash|exec_command|write_stdin|Agent|mcp__.+)$"
)
_BACKUP = re.compile(r"hooks\.json\.agwf-v2-[0-9a-f]{32}\.bak")
_LABEL = "AGWF v2"


@dataclass(frozen=True)
class Installation:
    changed: bool
    backup: Path | None
    indices: dict


def command_windows(python, shim):
    arguments = [str(check_ancestry(python)), "-I", "-X", "utf8", "-B", str(check_ancestry(shim))]
    if all(re.fullmatch(r"[-a-zA-Z0-9_.:\\/]+", word) for word in arguments):
        return " ".join(arguments)
    return "& " + " ".join("'" + word.replace("'", "''") + "'" if index in {0, 5} else word
                           for index, word in enumerate(arguments))


def _declaration(python, shim, event):
    from shlex import join
    raw = [str(python), "-I", "-X", "utf8", "-B", str(shim)]
    group = {"hooks": [{"type": "command", "command": join(raw),
                       "commandWindows": command_windows(python, shim),
                       "timeout": 15 if event == "Stop" else 5, "statusMessage": _LABEL}]}
    if event == "PreToolUse":
        group["matcher"] = PRE_MATCHER
    return group


def _commands(group):
    if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
        raise ValueError("invalid hook group in hooks.json")
    result = []
    for handler in group["hooks"]:
        if not isinstance(handler, dict):
            raise ValueError("invalid handler in hooks.json")
        result.extend(str(handler.get(key, "")).replace("\\", "/").casefold()
                      for key in ("command", "commandWindows"))
    return result


def _orca(group):
    return any(".orca/agent-hooks/codex-hook.cmd" in command for command in _commands(group))


def _legacy_or_ours(group):
    if group.get("hooks") and all(handler.get("statusMessage") == _LABEL for handler in group["hooks"]):
        return True
    commands = _commands(group)
    if any("agent-workflow" in call and any(mark in call for mark in
                                           ("route.py", "goal-block-guard", "goal_block_guard",
                                            "agent-workflow-hook")) for call in commands):
        return True
    for handler in group["hooks"]:
        if handler.get("statusMessage") != "Checking AGWF Goal guard":
            continue
        for key in ("command", "commandWindows"):
            match = re.search(r"-EncodedCommand\s+([A-Za-z0-9+/=]{8,32768})(?![A-Za-z0-9+/=])",
                              handler.get(key, ""), re.I)
            if match:
                try:
                    script = base64.b64decode(match[1], validate=True).decode("utf-16-le").casefold()
                except (binascii.Error, UnicodeError):
                    continue
                if "agent-workflow" in script and "goal-block-guard" in script:
                    return True
    return False


def _orca_groups(hooks):
    groups = {}
    for event, rows in hooks.items():
        if not isinstance(rows, list):
            raise ValueError("hooks.json event groups must be arrays")
        for index, row in enumerate(rows):
            if _orca(row):
                if ORCA_INDEX.get(event) != index or event in groups:
                    raise ValueError(f"unexpected Orca group index for {event}")
                groups[event] = (index, deepcopy(row))
    return groups


def merge_hooks(document, python: Path, shim: Path):
    if not isinstance(document, dict) or not isinstance(document.get("hooks", {}), dict):
        raise ValueError("hooks.json has an invalid top-level hook object")
    result = deepcopy(document)
    hooks = result.setdefault("hooks", {})
    original_orca = _orca_groups(hooks)
    positions = {}
    for event in EVENTS:
        rows = hooks.setdefault(event, [])
        desired = _declaration(python, shim, event)
        existing = [index for index, row in enumerate(rows) if any(
            handler.get("statusMessage") == _LABEL for handler in row["hooks"]
        )]
        if len(existing) > 1:
            raise ValueError(f"multiple AGWF hook groups exist for {event}")
        replace_legacy = event in REPLACE_INDEX and rows and _legacy_or_ours(rows[0]) and not _orca(rows[0])
        if event in REPLACE_INDEX and event in original_orca or replace_legacy:
            if not _legacy_or_ours(rows[0]) or _orca(rows[0]) or existing and existing != [0]:
                raise ValueError(f"{event}[0] is not an owned AGWF slot")
            index = 0
            rows[index] = desired
        elif existing:
            index = existing[0]
            if event in original_orca and index != 1:
                raise ValueError(f"existing {event} AGWF slot is outside its expected position")
            rows[index] = desired
        else:
            index = len(rows)
            if event in original_orca and index != 1:
                raise ValueError(f"appending {event} would violate the AGWF slot contract")
            rows.append(desired)
        positions[event] = index
    if _orca_groups(hooks) != original_orca:
        raise ValueError("Orca trust indices would change")
    return result, positions


def _inventory(owner, project):
    if owner is None:
        return []
    with owner() as app:
        groups = app.call("hooks/list", {"cwds": [str(project)]})["data"]
    for group in groups:
        if group.get("errors"):
            raise RuntimeError("App Server reported a hook configuration error")
    return [row for group in groups for row in group.get("hooks", [group])]


def _orca_trust(rows):
    return {row["key"]: (row["currentHash"], row["trustStatus"]) for row in rows
            if ".orca/agent-hooks/codex-hook.cmd" in row.get("command", "").replace("\\", "/").casefold()}


def install_hooks(home: Path, python: Path, shim: Path, *, owner=None, project=None) -> Installation:
    home = check_ancestry(home)
    python, shim = check_ancestry(python), check_ancestry(shim)
    if not home.is_dir() or not python.is_file() or not shim.is_file():
        raise ValueError("an existing home, Python executable, and stable shim are required")
    if owner is not None and project is None:
        raise ValueError("a project is required for App Server verification")
    target = safe_path(home, "hooks.json")
    with FileLock(safe_path(home, ".agwf-hooks.lock")):
        present = target.exists()
        prior = read_bytes(target) if present else None
        parsed = strict_loads(prior) if present else {"hooks": {}}
        merged, indices = merge_hooks(parsed, python, shim)
        before = _inventory(owner, project)
        if merged == parsed:
            return Installation(False, None, indices)
        backup = None
        if prior is not None:
            backup = safe_path(home, f"hooks.json.agwf-v2-{uuid4().hex}.bak")
            atomic_write_bytes(backup, prior, replace=False)
        atomic_write_bytes(target, canonical_json(merged))
        try:
            if owner is not None:
                entries = _inventory(owner, project)
                current = {row["eventName"] for row in entries if row.get("statusMessage") == _LABEL}
                if (current != {event[0].lower() + event[1:] for event in EVENTS}
                        or _orca_trust(entries) != _orca_trust(before)):
                    raise RuntimeError("App Server did not preserve the expected hook inventory and Orca trust")
                trusted = {row["key"]: row["currentHash"] for row in before if row["trustStatus"] == "trusted"}
                replaced = {row["key"]: {"before": trusted[row["key"]], "after": row["currentHash"]}
                            for row in entries if row.get("statusMessage") == _LABEL
                            and row["key"] in trusted and row["currentHash"] != trusted[row["key"]]}
                if backup and replaced:
                    atomic_write_bytes(backup.with_suffix(".trust.json"), canonical_json({
                        "hooks_sha256": sha256(prior).hexdigest(), "trust": replaced,
                    }), replace=False)
        except BaseException:
            if prior is not None:
                atomic_write_bytes(target, prior)
            else:
                target.unlink()
            raise
        return Installation(True, backup, indices)


def restore_hooks(home: Path, backup: Path):
    home = check_ancestry(home)
    backup = check_ancestry(backup)
    if backup.parent != home or not _BACKUP.fullmatch(backup.name):
        raise ValueError("not a hook backup owned by the supplied home")
    with FileLock(safe_path(home, ".agwf-hooks.lock")):
        data = read_bytes(backup)
        document = strict_loads(data)
        _orca_groups(document.get("hooks", {}))
        atomic_write_bytes(safe_path(home, "hooks.json"), data)
