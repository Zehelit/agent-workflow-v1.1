---
name: agent-workflow-current
description: Start an explicitly selected AGWF run with the approved current release, or continue a named run with the package already bound to it. Use for version-aware AGWF work.
---

# AGWF release selection

Use only on explicit selection or an already authorized turn of a run that you are resuming. Explicit invocation of this selector counts as selection of the verified release for that run and scope. Use the selected AGWF instructions for startup, authority, usage, dispatch, and recovery.

1. Identify the real project and run ID. Reuse the established ID for an existing goal run. Only select a new run ID for newly authorized work. Refusals and missing evidence do not authorize a second run.
2. Call `python -X utf8 -B scripts/route.py resolve --project PROJECT --run-id RUN` using the absolute path to this skill's script. Read the returned `skill` file. Existing runs select their registered binding and unbound runs select the approved current release.
3. Follow that release's own instructions and use the returned candidate arguments from `argv`, or call `scripts/route.py run --project PROJECT --run-id RUN workflow status` and analogous commands. Preserve the exact project/run mapping. A running watcher already has its launch path and requires no router calls.
4. A missing original mapping is an integrity hold. Preserve the run and locate its original package and independent accepted manifest receipt. There is no fallback to a newer package for that run.

Package publication is a separate maintenance action. See [publishing and rollback](references/releases.md).
