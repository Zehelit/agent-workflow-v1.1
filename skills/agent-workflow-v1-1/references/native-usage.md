# Native usage receipts

Use only in an explicitly authorized, enabled AGWF run. A current explicit skill invocation requires startup for that scoped run; when native goal creation is forbidden, use manual monitoring as described in [operations](operations.md). Updating this package, discussing the skill or publishing usage data does not by itself re-enable a disabled workflow.

The main agent calls `mcp__codex_app__get_usage_limits` through the existing Codex connection. Python does not open a second app-server, select another CLI, read authentication files, attach to private transports or make model requests. The background worker watches supplied receipts and enforces freshness; the host tool still needs main-agent calls at work boundaries.

Create a private input JSON from an actual tool result:

```json
{
  "source": "mcp__codex_app__get_usage_limits",
  "sourceId": "actual-tool-call-receipt-id",
  "observedAt": 1800000000,
  "result": {
    "rateLimits": {
      "limitId": "codex",
      "primary": {"usedPercent": 25, "windowDurationMins": 300, "resetsAt": 1800010000},
      "secondary": {"usedPercent": 30, "windowDurationMins": 10080, "resetsAt": 1800600000}
    }
  }
}
```

These numbers are examples. Preserve the actual tool observation time, receipt identity and values; do not fabricate them or replace the observation timestamp with file publication time. Prefer `rateLimitsByLimitId.codex` when the actual result supplies multiple buckets. A present multi-bucket map without Codex is refused rather than silently using a different bucket. Both duration windows and reset times are required. Copy only the needed rate fields into this private input; account/profile/credit fields are not needed. The published `watcher/usage-source.json` retains only approved window fields, observation/source identity and its bound run/epoch.

`workflow activate --input AUTH.json --usage-input USAGE.json` and `bind-active-goal` validate authority before any worker launch. `resume` also needs a new receipt supplied with `--usage-input`; an old epoch's receipt cannot be reused. Manual `watcher start --usage-input USAGE.json` follows the same data preflight. A missing or already expired receipt refuses the start before a process is created.

To refresh an active workflow, run `workflow usage --usage-input USAGE.json` without a separate JSON payload. It publishes one native reading, waits for the owned watcher to evaluate that same source ID and timestamp, updates workflow usage and renews the worker lease for a fresh healthy reading. A replay preserves the existing lease deadline. Check `watcher.refresh_by` and `watcher.lease_expires_at` before waiting. A legacy `workflow usage` call with a JSON payload updates the workflow's counters only. It does not refresh the watcher. Manual monitoring can use `watcher ingest --usage-input USAGE.json`; this does not activate a workflow, start a worker, renew authorization or clear a SAVE latch.

Main refreshes the actual tool reading before the adaptive deadline (maximum 300 seconds, shorter near thresholds or rapid drain). Bound any agent wait or tool call so control returns before `watcher.refresh_by`, leaving time to call the native usage tool and publish the receipt. Refresh before dispatch or a wait that cannot fit. The worker never presents a re-read old file as a new measurement. If main cannot obtain fresh data, it retries validation once and latches SAVE_AND_STOP. A recorded `usage_receipt_expired` can recover under the same already authorized, still-active Goal with `workflow resume` and `usage_recovery: true`. If the native Goal was paused, observe its authorized continuation through the native UI path first. Fresh data alone does not clear a latch. Real quota stops and explicit user stops retain their continuation requirements. A long uninterruptible call can still outlast the deadline because the background worker cannot call the host usage tool.

Malformed input, wrong run/epoch, future/expired observations, backwards timestamps and changed replays are refused. Identical receipt publication is an idempotent no-op. When the native result provides an account ID, a private receipt can include it so the sampler can store only a SHA-256 comparison value. A known account change or unverified account is refused within the same epoch and during process-only recovery. Use a freshly authorized continuation or the separately verified native account-switch path for a different account. Timestamp/source claims remain caller-supplied evidence; JSON shape alone is not provider authentication. Store raw evidence privately and discard transient identity fields after intake.

Measurement failures expose an allowlisted `diagnosticCode` and error class in the sample/status and retain at most 20 structured entries in `watcher/diagnostics.json`. Exception text, authentication data and arbitrary tool bodies are excluded. Unexpected Python worker failures still have local `worker-stderr.log`; there is no discarded child-server stderr because the child server no longer exists.

Full package integrity checks run on each candidate command and each worker evaluation, including newly published input. Heartbeats only validate run/epoch control and publish health. They do not duplicate full package traversal/hashing. A changed dependency is refused at the next measurement boundary or command, not promised to be detected by every heartbeat.

Unit tests cover real receipt file publication/reading, strict JSON, expiry/replay/identity handling, thresholds, bounded diagnostics and the absence of process creation on the measurement path. They do not stand in for live Remote product acceptance. Keep the installed workflow disabled until the user explicitly re-enables it; maintenance must not launch live AGWF workers to manufacture that acceptance.
