"""Translate the seven measured Codex hook events into workflow operations."""

from contextlib import nullcontext
from dataclasses import dataclass, replace
import hashlib
from pathlib import Path
import re

from agwf_core.engine import AgwfEngine, StopEvent, ToolAction, ToolEvent
from agwf_core.io_atomic import atomic_write_json, read_json, strict_loads
from agwf_core.locks import FileLock
from agwf_core.modes import Mode
from agwf_core.paths import UnsafePath, check_ancestry, identifier, safe_path, unique_paths
from agwf_core.watcher import Watcher

from .discovery import ExecutablePin, discover_executable
from .goal_bridge import CodexGoalBridge, Rollouts, native_id
from .install_hooks import EVENTS
from .policy import CodexPolicy
from .usage_provider import CodexUsageProvider, ExternalWatcher
from .workspace_diff import WorkspaceDiff, _path, is_read_only_shell, patch_paths, shell_write_paths


_COLLAB = re.compile(r"(?:^|[._-]|collaboration)(spawn_agent|followup_task|send_message|wait_agent|list_agents)$")
_WRITE = re.compile(r"(?:^|[._-])(?:write|edit|create|append|delete|update|replace|move)(?:[._-]|$)")
_READ = re.compile(r"(?:^|[._-])(?:read|list|search|get|stat|find)(?:[._-]|$)")
_OPT_OUT = re.compile(r"\s*(?:agwf\s+kapat|disable\s+agwf)[.!]?\s*\Z", re.I)
_OPT_IN = re.compile(r"\s*(?:agwf\s+aç|enable\s+agwf)[.!]?\s*\Z", re.I)
_STATUS = re.compile(r"\s*(?:agwf\s+durum|agwf\s+status)[.!]?\s*\Z", re.I)
_BUILD = re.compile(r"\b(?:implement|modify|fix|refactor|edit|yaz|düzelt|uygula|değiştir|güncelle)\b", re.I)
_DEBATE = re.compile(r"\b(?:review|research|compare|architecture|debate|incele|araştır|tartış|karşılaştır)\b", re.I)
_BOOT = "AGWF açık. Çalışma türü otomatik seçilir. Yazma yollarını göreve ata ve teslim kanıtını doğrula."


def classify_intent(prompt):
    if _BUILD.search(prompt):
        return Mode.BUILD
    if _DEBATE.search(prompt):
        return Mode.DEBATE
    return Mode.FAST


def _deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def _context(event, message):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": message[:800]}}


def _task_id(value):
    if not isinstance(value, str):
        return None
    try:
        return identifier(value.rsplit("/", 1)[-1])
    except UnsafePath:
        return None


def native_task_name(task_id):
    task_id = identifier(task_id)
    if re.fullmatch(r"[a-z][a-z0-9_]*", task_id):
        return task_id
    if re.fullmatch(r"position-[123]", task_id):
        return task_id.replace("-", "_")
    digest = hashlib.sha256(task_id.encode()).hexdigest()[:12]
    fragment = task_id.casefold().replace("-", "_")[:40]
    return f"agwf_{fragment}_{digest}"


def parse_agent_list(response) -> dict:
    if isinstance(response, str):
        response = strict_loads(response)
    agents = response.get("agents") if isinstance(response, dict) else None
    if not isinstance(agents, list):
        raise ValueError("agent inventory must contain an agents array")
    result = {}
    for row in agents:
        if not isinstance(row, dict):
            raise ValueError("invalid agent inventory row")
        name = row.get("task_name") or row.get("agent_path")
        if _task_id(name) is None or name in result:
            raise ValueError("invalid or duplicated agent task name")
        result[name] = row
    return result


def _success(response):
    if isinstance(response, dict):
        return not (response.get("isError") is True or response.get("success") is False
                    or response.get("error") or response.get("exit_code", 0) != 0)
    if isinstance(response, str):
        if re.search(r"(?:^|\n)(?:Exit code:|Process exited with code)\s*(?!0\b)\d+", response, re.I):
            return False
        if re.match(r"\s*(?:error\b|failed\b|permission denied\b|unsupported\b)", response, re.I):
            return False
        if response.startswith("{"):
            try:
                return _success(strict_loads(response))
            except ValueError:
                return False
    return True


@dataclass(frozen=True)
class TranslatedTool:
    event: ToolEvent
    uncertain_write: bool = False
    target_path: str | None = None


def translate_tool(payload, project, *, post=False, own_command=None):
    raw_name = payload.get("tool_name")
    data = payload.get("tool_input")
    if not isinstance(raw_name, str) or not isinstance(data, dict):
        raise ValueError("tool hook is missing its name or input")
    name = raw_name.casefold()
    response = payload.get("tool_response")
    if post and "tool_response" not in payload:
        raise ValueError("PostToolUse is missing tool_response")
    options = {"agent_id": payload.get("agent_id"), "turn_id": payload.get("turn_id"),
               "tool_use_id": payload.get("tool_use_id"), "succeeded": _success(response) if post else True}
    path = None
    uncertain = False
    cwd = Path(payload.get("cwd") or project)
    if not cwd.is_absolute() or not cwd.is_relative_to(project):
        raise ValueError("tool working directory is outside the project")
    if name == "apply_patch" or name.endswith(".apply_patch"):
        event = ToolEvent(ToolAction.WRITE, paths=patch_paths(project, data.get("patch", data.get("command")), cwd=cwd),
                          **options)
    elif name in {"bash", "exec_command", "shell_command"} or name.endswith(".exec_command"):
        command = data.get("command", data.get("cmd"))
        if is_read_only_shell(command, own_command=own_command):
            event = ToolEvent(ToolAction.READ, **options)
        else:
            paths = shell_write_paths(project, command, cwd=cwd)
            uncertain = not paths
            event = ToolEvent(ToolAction.WRITE if paths else ToolAction.OTHER, paths=paths, **options)
    elif name == "write_stdin" or name.endswith(".write_stdin"):
        event = ToolEvent(ToolAction.OTHER, **options)
        uncertain = True
    elif name == "update_goal" or name.endswith(("__update_goal", ".update_goal")):
        event = ToolEvent(ToolAction.GOAL_UPDATE, requested_status=data.get("status"), **options)
    elif match := _COLLAB.search(name):
        operation = match[1]
        action = {"spawn_agent": ToolAction.DISPATCH, "followup_task": ToolAction.FOLLOWUP,
                  "send_message": ToolAction.MESSAGE, "wait_agent": ToolAction.WAIT,
                  "list_agents": ToolAction.READ}[operation]
        path = data.get("target") if action in {ToolAction.FOLLOWUP, ToolAction.MESSAGE} else None
        event = ToolEvent(action, task_id=_task_id(data.get("task_name", path)),
                          variant=data.get("model"), effort=data.get("reasoning_effort"), **options)
    elif name == "agent":
        event = ToolEvent(ToolAction.DISPATCH, task_id=_task_id(data.get("task_name")),
                          variant=data.get("model"), effort=data.get("reasoning_effort"), **options)
    elif _WRITE.search(name):
        values = [data[key] for key in ("path", "file", "file_path", "filename", "destination", "target_path")
                  if data.get(key) is not None]
        if "paths" in data:
            if not isinstance(data["paths"], list):
                raise ValueError("write paths must be an array")
            values.extend(data["paths"])
        if isinstance(data.get("edits"), list):
            values.extend(row.get("path") for row in data["edits"] if isinstance(row, dict))
        event = ToolEvent(ToolAction.WRITE, paths=unique_paths(_path(project, item, cwd=cwd) for item in values),
                          **options)
    elif name.startswith("mcp__") and _READ.search(name):
        event = ToolEvent(ToolAction.READ, **options)
    else:
        event = ToolEvent(ToolAction.OTHER, **options)
        uncertain = name.startswith("mcp__")
    return TranslatedTool(event, uncertain, path)


class CodexHooks:
    def __init__(self, engine: AgwfEngine, session_id: str, *, home: Path,
                 workspace: WorkspaceDiff, bridge=None, command_hint: str | None = None,
                 own_command: str | None = None, classifier=classify_intent):
        self.engine, self.session = engine, native_id(session_id)
        self.workspace, self.bridge = workspace, bridge
        self.rollouts = Rollouts(home)
        self.command_hint = command_hint
        self.own_command = own_command
        self.classifier = classifier
        self.preference = safe_path(engine.state_dir / "chat-selections", self.session + ".json")

    def _enabled(self):
        if not self.preference.is_file():
            return True
        document = read_json(self.preference)
        return document.get("session_id") == self.session and document.get("enabled") is True

    def _selection(self, enabled):
        self.preference.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(self.preference.with_suffix(".lock")):
            atomic_write_json(self.preference, {"session_id": self.session, "enabled": enabled})

    def _state(self):
        try:
            return self.engine.store.run(self.session)
        except KeyError:
            return None

    def _event_rows(self):
        with self.engine.store.transaction() as tx:
            return self.engine.store.records("subagent_events", self.session, tx).values()

    def _state_and_roles(self):
        with self.engine.store.transaction() as tx:
            try:
                state = self.engine.store.run(self.session, tx)
            except KeyError:
                return None, {}
            tasks = self.engine.tasks.current(self.session, tx, state=state)
        return state, {**state.get("debate_roles", {}),
                       **{key: task["contract"]["role"] for key, task in tasks.items()}}

    def _planned_roles(self):
        return self._state_and_roles()[1]

    def _resolve_task(self, supplied, planned=None):
        if supplied is None:
            return None
        if planned is None:
            planned = self._planned_roles()
        matches = [key for key in planned if supplied in {key, native_task_name(key)}]
        if len(matches) > 1:
            raise ValueError("native task label maps to multiple assignments")
        return matches[0] if matches else supplied

    def _target(self, target):
        if not isinstance(target, str):
            return None, None
        for row in self._event_rows():
            task_id = row["task_id"]
            if target in {row["agent_id"], row.get("agent_path"), task_id, "/root/" + task_id}:
                return row["agent_id"], task_id
        return None, None

    def _tool(self, payload, *, post=False):
        translated = translate_tool(payload, self.workspace.project, post=post, own_command=self.own_command)
        if translated.target_path:
            target, task = self._target(translated.target_path)
            translated = replace(translated, event=replace(translated.event, target_agent_id=target, task_id=task))
        return translated

    def _new_agent(self, payload, agent, turn):
        hint = payload.get("agent_transcript_path") or payload.get("transcript_path")
        path = self.rollouts.agent_path(self.session, agent, hint)
        if path is None:
            return None
        return self.engine.record_subagent_start(self.session, agent, turn,
                                                task_id=self._resolve_task(_task_id(path)), agent_path=path)

    def _pre(self, payload):
        try:
            tool = self._tool(payload)
            event = tool.event
            if event.action == ToolAction.READ:
                return {}
            state, roles = (self._state_and_roles() if event.action == ToolAction.DISPATCH else (self._state(), {}))
            if event.action == ToolAction.GOAL_UPDATE and event.requested_status == "blocked":
                return _deny("Kullanıcı kararı için Goal'u duraklat.")
            if state is None:
                if event.action in {ToolAction.DISPATCH, ToolAction.FOLLOWUP} or event.agent_id:
                    return _deny("Önce aktif ve planlı bir çalışma başlat.")
                return {}
            if tool.uncertain_write and (event.agent_id or state["mode"] == Mode.BUILD.value):
                return _deny("Yazma kapsamı araç çağrısından doğrulanamadı.")
            if event.action == ToolAction.DISPATCH:
                event = replace(event, task_id=self._resolve_task(event.task_id, roles))
                assignment = roles.get(event.task_id)
                data = payload["tool_input"]
                if (assignment in {"architect", "researcher", "verifier"}
                        and data.get("fork_turns") != "none" and data.get("fork_context") is not False):
                    return _deny("Bağımsız ajan için geçmiş devri kapalı olmalı.")
            if event.agent_id and event.action == ToolAction.WRITE:
                agent, turn = native_id(event.agent_id), native_id(event.turn_id)
                if not any(row["kind"] == "start" and row["agent_id"] == agent for row in self._event_rows()):
                    if self._new_agent(payload, agent, turn) is None:
                        return _deny("Alt ajan kimliği ve görevi doğrulanamadı.")
            decision = self.engine.evaluate_pre_tool(self.session, event, apply_hold=False)
            return {} if decision.allowed else _deny(decision.reason)
        except (ValueError, OSError, KeyError, RuntimeError, TypeError):
            return _deny("Araç izin sınırı doğrulanamadı.")

    def _post(self, payload):
        try:
            tool = self._tool(payload, post=True)
            event = tool.event
            if event.action == ToolAction.READ:
                return {}
            state = self._state()
            if state is None:
                return {}
            if event.action == ToolAction.DISPATCH:
                event = replace(event, task_id=self._resolve_task(event.task_id))
            # Publish the mode change here. Stop or an explicit start opens the watcher,
            # and dispatch remains closed until its epoch has fresh quota telemetry.
            decision = self.engine.evaluate_post_tool(self.session, event, start_watcher=False)
        except (ValueError, OSError, KeyError, RuntimeError, TypeError):
            # Stop and complete perform the independent scan even when a payload was incomplete.
            return _context("PostToolUse", "Araç sonucu eksik. Stop ve teslim sırasında çalışma alanı denetlenecek.")
        if decision.reason:
            current = self._state()
            if current["mode"] == Mode.BUILD.value and current["mode"] != state["mode"]:
                return _context("PostToolUse", "Dosya değişikliği saptandı. Build için checkpoint ve bağımsız doğrulama gerekli.")
        return {}

    def _prompt(self, payload):
        prompt = payload.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            return {}
        attribution = self.rollouts.turn(self.session, payload["turn_id"], payload.get("transcript_path"))
        if attribution.get("trigger") in {"goal", "automatic", "stop_hook", "subagent"}:
            return {}
        if _OPT_OUT.fullmatch(prompt):
            self._selection(False)
            state = self._state()
            if state and state.get("epoch"):
                root = self.engine.state_dir / "runs" / self.session / "watcher"
                Watcher.request_stop(root, state["epoch"])
            return _context("UserPromptSubmit", "AGWF bu sohbet için kapalı.")
        if _OPT_IN.fullmatch(prompt):
            self._selection(True)
            state = self._state()
            if state and state["status"] == "active" and state["mode"] != Mode.FAST.value:
                self.engine.resume(self.session, "user")
            return _context("UserPromptSubmit", _BOOT)
        if not self._enabled():
            return {}
        state = self._state()
        if _STATUS.fullmatch(prompt):
            return _context("UserPromptSubmit", self._brief(state))
        mode = self.classifier(prompt)
        self.workspace.capture_baseline()
        if state is None:
            self.engine.start(mode, prompt, run_id=self.session, provisional=True)
        else:
            self.engine.on_user_prompt(self.session, prompt, real_user=True)
            self.engine.promote(self.session, mode)
            self.engine.reconcile_quota(self.session)
        return _context("UserPromptSubmit", self._brief(self._state()))

    @staticmethod
    def _brief(state):
        if not state:
            return _BOOT
        if state["status"] == "awaiting_quota_confirm":
            quote = state.get("quota_preflight") or {}
            remaining, resets = quote.get("remaining_300m"), quote.get("reset_times", {}).get("300")
            return f"Kota onayı bekleniyor. Beş saatlik kalan yüzde {remaining}, sıfırlama {resets}."
        if state["status"] == "awaiting_user_decision":
            return "Kullanıcı kararı bekleniyor. " + (state.get("question") or "")
        if state.get("delivery_status") == "incomplete_delivery":
            return "INCOMPLETE_DELIVERY: Açık teslim koşullarını durum kaydından denetle."
        return f"AGWF çalışma modu {state['mode']}. Durum {state['status']}."

    def _stop(self, payload):
        if payload.get("agent_id"):
            return {}
        observed = self.rollouts.turn(self.session, payload["turn_id"], payload.get("transcript_path"))
        state = self._state()
        if state is None:
            if self.bridge is None or observed.get("trigger") != "goal" or self.bridge.status(self.session) != "active":
                return {}
            self.workspace.capture_baseline()
            self.engine.start(Mode.FAST, "Observe active native Goal", run_id=self.session, provisional=True)
            state = self._state()
        decision = self.engine.evaluate_stop(self.session, StopEvent(
            turn_id=payload["turn_id"], turn_trigger=observed.get("trigger", "unknown"),
            last_assistant_message=payload.get("last_assistant_message") or observed.get("last_message") or "",
            stop_hook_active=payload.get("stop_hook_active") is True,
        ))
        if not decision.breaker_tripped and state["status"] == "active":
            self.engine.reconcile_quota(self.session)
        if self._state()["status"] in {"halted", "awaiting_user_decision", "awaiting_quota_confirm", "complete"}:
            return {}
        return {} if decision.allowed else {"decision": "block", "reason": decision.reason}

    def _agent(self, name, payload):
        if self._state() is None:
            return {}
        agent, turn = native_id(payload.get("agent_id")), native_id(payload.get("turn_id"))
        if name == "SubagentStart":
            self._new_agent(payload, agent, turn)
            return {}
        output = payload.get("last_assistant_message")
        if not isinstance(output, str):
            output = ""
        # A follow-up uses the original native worker; the second Stop is the new turn evidence.
        hashes = None
        if output.startswith("AGWF_VERIFIED "):
            first = output.splitlines()[0].removeprefix("AGWF_VERIFIED ")
            hashes = strict_loads(first)
        self.engine.record_subagent_stop(self.session, agent, turn, output=output,
                                         succeeded=bool(output.strip()), verified_output_hashes=hashes)
        return {}

    def dispatch(self, payload):
        event = payload.get("hook_event_name")
        if event not in EVENTS or native_id(payload.get("session_id")) != self.session:
            return {}
        if event == "PreToolUse":
            return self._pre(payload) if self._enabled() else {}
        if event == "SessionStart":
            if not self._enabled():
                return {}
            message = _BOOT + (" " + self.command_hint if self.command_hint else "")
            state = self._state()
            if state:
                message += " " + self._brief(state)
            return _context(event, message)
        if event != "UserPromptSubmit" and not self._enabled():
            return {}
        scope = (self.bridge.during_turn(payload.get("turn_id"), payload.get("transcript_path"))
                 if self.bridge else nullcontext())
        with scope:
            if event == "UserPromptSubmit":
                return self._prompt(payload)
            if event == "PostToolUse":
                return self._post(payload)
            if event == "Stop":
                return self._stop(payload)
            return self._agent(event, payload)


class CodexAdapter:
    """Compose one thread's host services for a stable launcher or an embedding."""

    def __init__(self, project: Path, state_dir: Path, *, home: Path, thread_id: str, owner,
                 executable: Path | None = None, manifest=None, model_list=None, command_hint=None,
                 own_command: str | None = None):
        project, state_dir, home = map(check_ancestry, (project, state_dir, home))
        thread_id = native_id(thread_id)
        self.policy = CodexPolicy(model_list)
        self.workspace_diff = WorkspaceDiff(project, baseline=state_dir / "baselines" / f"{thread_id}.json")
        self.goal_bridge = CodexGoalBridge(home, owner=owner, thread_id=thread_id)
        worker = None

        def usage():
            nonlocal worker
            if worker is None:
                path = executable or discover_executable()
                worker = CodexUsageProvider(ExecutablePin.create(path, thread_id), home)
            return worker()

        def daemon(root, epoch, **options):
            return ExternalWatcher(root, epoch, executable=executable or discover_executable(), home=home,
                                   manifest=manifest, **options)

        self.usage_provider = usage
        self.engine = AgwfEngine(project, state_dir, usage_provider=usage, goal_bridge=self.goal_bridge,
                                 workspace_diff=self.workspace_diff, policy=self.policy, manifest=manifest,
                                 watcher_factory=daemon, quota_start_timeout=0)
        self.hook_translator = CodexHooks(self.engine, thread_id, home=home, workspace=self.workspace_diff,
                                         bridge=self.goal_bridge, command_hint=command_hint,
                                         own_command=own_command)
