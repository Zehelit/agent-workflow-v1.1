---
name: agent-workflow-v2-0
description: Run AGWF v2 in Codex with quota-aware delegation, write ownership, checkpoints, and independently verified delivery. Active per chat unless opted out.
---

# AGWF v2.0

New chats enable AGWF automatically. The user can say “AGWF kapat” or “disable AGWF” to opt out of that chat.
Use the `agwf_*` MCP tools when available. Otherwise use the absolute `AGWF_CMD` launcher supplied by the session hook.
Use the same run ID throughout. Hooks enforce task ownership, quota, and delivery gates.

## Modes

- **Fast** covers read-only questions. Answer directly without opening an active build or debate.
- **Debate** covers architecture, review, and other work requiring independent positions. Start with `start --mode debate --objective "<task>"`.
  1. Use `debate-wave` to obtain available task names. Spawn three independent specialists with `fork_turns: "none"` in the available waves.
     Use one architect (or verifier for code review) at `xhigh` and two researchers at `medium`. Use two `xhigh` specialists only for high-stakes reviews with at least 25% quota.
  2. Ask for English R1 positions of at most 400 words. After all three finish, submit an English summary of at most 600 words using `debate-mid-gate --summary`.
  3. When the gate permits R2, use `debate-wave` and `followup_task` for one English critique of at most 300 words from each original agent.
  4. Deliver a Turkish synthesis of agreement, objections, and trade-offs, then call `complete`.
- **Build** covers any file mutation. Before editing, run `start --mode build --objective "<task>" --files <paths>` or pass the equivalent MCP arguments.
  - Assign a single writer per path. Use `--tasks` or the MCP task list for delegated writes. A Build with no supplied task list includes a `verifier` task.
  - Batch edits, run tests, and call `checkpoint`. Give a separate `verifier` at `xhigh` the diff, changed paths, output hashes, criteria, and test summary. Use `fork_turns: "none"`.
  - Call `complete` after verification. File mutations escalate Fast and Debate to Build. Build stays active through verification.

## Delivery and quota

- A missing agent, missing review, or changed output hash makes delivery incomplete. Begin the first sentence with `INCOMPLETE_DELIVERY:` and name every missing item.
- Dispatch requires healthy quota telemetry. Warn the user and obtain plain-language confirmation before dispatch if the 5-hour window is below 15% or the projected margin is at most 10%.
- At 20% or less, checkpoint before dispatch. At 10% or less, checkpoint and halt. An active Goal waiting for quota confirmation pauses under `user_decision`.
- When a decision is needed and independent work is exhausted, call `pause-decision --question "<question>"`. Confirm the stored hold and native Goal pause. Use the pause command for this gate.

## Role policy

- Coordinator, architect, and verifier use `xhigh`. Implementer and researcher use `medium`. Their allowed models are `gpt-6.2-sol` and `gpt-6.2-astra`.
- Limit watcher uses `gpt-6.1-terra` with `medium`. `none`, `minimal`, `low`, and automatic model fallback are prohibited.
- Use English with peers and Turkish with the user.
