---
name: agent-workflow-current
description: Select the AGWF release for this Codex chat or run and use its workflow commands. Preserve the release bound to existing work.
---

# AGWF release selection

## Select the chat's workflow line

Use the absolute `scripts/agwf_v2.py` path from this skill to run `--project PROJECT --thread-id THREAD line`. A bound v1.1 run keeps its original release. A verified v2.0 selection uses its returned skill, the `agwf_*` MCP tools, or the injected `AGWF_CMD` command. Use the v1.1 instructions below for the legacy line and any existing v1.1 management command.

## Manage automatic continuation in this chat

The explicit requests `$agent-workflow-current otomatik-devam on`, `off`, and `status` enter management mode before the startup procedure below. Use the current chat only. Read its Goal with the native `get_goal` tool and match it to the existing native-bound run using thread ID, original Goal creation time, and objective. If no matching run exists, report that this Goal has no automatic-continuation setting.

Call the absolute `scripts/route.py` path with `auto-resume ACTION --project PROJECT --run-id RUN`. Pass one JSON object on stdin with `goal` from the fresh native tool response and `observed_at` as the capture time in Unix seconds. For `on`, pass `--codex EXECUTABLE --socket SOCKET` when the owning App Server endpoint is known. Report opt-in (`enabled`), Goal identity, and listener status property separately. An ordinary tool failure or unavailable listener does not imply the selection is disabled. A command changes only the selection for its existing bound Goal. The startup rules below apply to workflow invocations without a management command.

With a compatible pinned package, `on --codex EXECUTABLE --usage-input RECEIPT` binds the original account without the desktop control socket. Capture `RECEIPT` from the native Codex usage tool in the same chat during this opt-in. The selection can be enabled while account verification is still pending. When the pinned workflow reports a verified `resource_wait`, run `auto-resume observe --project PROJECT --run-id RUN --codex EXECUTABLE` while the original account is still available. This records the quota wait for the next verification and starts no Goal turn.

`scripts/route.py auto-resume-candidates` reads the user’s discovery records without opening Codex chats or contacting a model. An `on` request through the selector adds a run hint. Discovery rechecks the run’s actual selection and approved package binding. An `off` request takes the run out of discovery immediately by removing the authoritative selection. Previously selected runs without a hint can be registered by repeating `on` for the same active Goal. A discovered row still requires a fresh native Goal, valid stop reason, current account and quota, and checkpoint checks before recovery.

For a scheduler or native account event integration, `auto-resume-observe-all --codex EXECUTABLE` reads the selected runs and reports their observations individually. A trusted Codex `SessionStart` command hook may pass its event to `auto-resume-observe-hook --codex EXECUTABLE`. Only `startup` and `resume` are processed. The hook records the result under the release store without adding model context. These commands observe existing authorizations and quota waits. A ready observation must still be handed to an owner connection for the actual continuation.

A compatible pinned package can use `on --server-url ws://127.0.0.1:PORT --server-token-env ENV_NAME` when the target chat is already loaded by that authenticated shared Codex App Server. This explicit experimental option uses the optional Python `websockets` client (15 or newer) in the interpreter that runs the selector. Keep the token in the process environment. The same variable must be inherited by the recovery turn. Merely reading a saved chat from a separate server does not establish ownership.

For this same configured owner, a trusted `SessionStart` hook can call `auto-resume-owner-hook --server-url URL --server-token-env ENV_NAME` with its native event on stdin. Run the hook asynchronously. `auto-resume-start-listeners` is the matching explicit launcher command. They reuse recorded `on` choices and never create new ones, verify the current selection before launching each listener, and start no listener for a recorded explicit stop. Use the process environment for the token. The hook writes the listener results to the release store without adding model context.

Use `auto-resume-owner-hook-config --server-url URL --server-token-env ENV_NAME` to print a reviewable hook definition for the current interpreter and release store. The command does not register or trust the hook. On Windows, the generated PowerShell command encodes literal paths to preserve quoting.

## Select a release

Use only on explicit selection or an already authorized turn of a run that you are resuming. Explicit invocation of this selector counts as selection of the verified release for that run and scope. Use the selected AGWF instructions for startup, authority, usage, dispatch, and recovery.

1. Identify the real project and run ID. Reuse the established ID for an existing goal run. Only select a new run ID for newly authorized work. Refusals and missing evidence do not authorize a second run.
2. Call `python -X utf8 -B scripts/route.py resolve --project PROJECT --run-id RUN` using the absolute path to this skill's script. Read the returned `skill` file. Existing runs select their registered binding and unbound runs select the approved current release.
3. Follow that release's own instructions and use the returned candidate arguments from `argv`, or call `scripts/route.py run --project PROJECT --run-id RUN workflow status` and analogous commands. Preserve the exact project/run mapping. A running watcher already has its launch path and requires no router calls.
4. A missing original mapping is an integrity hold. Preserve the run and locate its original package and independent accepted manifest receipt. There is no fallback to a newer package for that run.

Package publication is a separate maintenance action. See [publishing and rollback](references/releases.md).
