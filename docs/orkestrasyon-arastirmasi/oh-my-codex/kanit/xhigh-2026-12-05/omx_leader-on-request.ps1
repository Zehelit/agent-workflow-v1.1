$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $env:FIXTURE_OMX_REPO
$env:OMX_TEAM_WORKER_LAUNCH_MODE='interactive'
$env:OMX_TEAM_WORKER_CLI='codex'
$env:OMX_TEAM_WORKER_LAUNCH_ARGS='--model gpt-6.2-sol -c model_reasoning_effort=xhigh -a on-request --disable hooks --disable plugins --disable code_mode --disable goals'
$env:OMX_TEAM_READY_TIMEOUT_MS='45000'
$env:OMX_TEAM_STARTUP_EVIDENCE_TIMEOUT_MS='45000'
$prompt = 'Fixture with two workers. Worker-1 must add only validation.py, defining count_positive(values) to count values strictly greater than zero. Worker-2 must add only pricing.py, defining sum_positive_squares(values) to sum the squares of strictly positive values. Follow your inbox protocol, own only your assigned task and worktree, run a smoke test, commit the one file and report the actual result. No further agents or network. After committing, run python -B fixture_finish.py in your worktree for the real submission. If the completion validator reports spawnSync git EPERM, request approval for the same scoped fixture_finish.py invocation once. Stop after the actual completion result.'
& $env:FIXTURE_NODE $env:FIXTURE_OMX team 2:executor $prompt *> (Join-Path $env:FIXTURE_DIR 'omx-leader.log')
$LASTEXITCODE | Set-Content -LiteralPath (Join-Path $env:FIXTURE_DIR 'omx-leader.exit')
while ($true) { Start-Sleep -Seconds 5 }

