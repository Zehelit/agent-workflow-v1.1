param([string]$Root, [string]$RunName='omx-run')
$ErrorActionPreference = 'Stop'
$base = Join-Path $env:TEMP 'orchestrators-2026-12-02-src/oh-my-codex'
$tools = Join-Path $env:TEMP 'omx-research-2026-12-03'
$fixture = Join-Path $Root $RunName
$repo = Join-Path $fixture 'repo'
$bin = Join-Path $fixture 'bin'
New-Item -ItemType Directory -Path $repo, $bin | Out-Null
$env:FIXTURE_DIR = $fixture
$env:FIXTURE_OMX_REPO = $repo
$env:FIXTURE_NODE = (Get-Command node).Source
$env:FIXTURE_CODEX = 'C:/Users/Doruk/AppData/Local/Temp/or-ret-9458cc/official-cli/package/vendor/x86_64-pc-windows-msvc/bin/codex.exe'
$env:FIXTURE_OMX = Join-Path $base 'dist/cli/omx.js'
$env:FIXTURE_OMX_LAUNCH = Join-Path $fixture 'worker-launch.txt'
$env:FIXTURE_PWSH = (Get-Command pwsh).Source
$env:FIXTURE_BRIDGE = Join-Path $Root 'omx_bridge.ps1'
$tmuxPath = Join-Path $tools 'psmux-v3.4.0/bin'
$env:OMX_RUNTIME_BINARY = Join-Path $tools 'native-v0.22.35/bin/omx-runtime.exe'
$env:OMX_AUTO_UPDATE = '0'
Remove-Item Env:CODEX_WINDOWS_REGISTERED_CORE, Env:CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY, Env:CODEX_THREAD_ID, Env:CODEX_SESSION_ID, Env:CODEX_APP_TOOLS_PIPE_PATH, Env:TMUX, Env:TMUX_PANE -ErrorAction SilentlyContinue
Set-Content -LiteralPath (Join-Path $bin 'codex.cmd') -Value '@"%FIXTURE_PWSH%" -NoLogo -NoProfile -File "%FIXTURE_BRIDGE%" %*' -Encoding ascii
Set-Content -LiteralPath (Join-Path $bin 'omx.cmd') -Value '@"%FIXTURE_NODE%" "%FIXTURE_OMX%" %*' -Encoding ascii
$env:PATH = "$bin;$tmuxPath;C:\Program Files\Git\bin;$env:PATH"
Copy-Item -LiteralPath (Join-Path $Root 'omx_finish.py') -Destination (Join-Path $repo 'fixture_finish.py')
Copy-Item -LiteralPath (Join-Path $Root 'omx_smoke.py') -Destination (Join-Path $repo 'fixture_smoke.py')
Set-Content -LiteralPath (Join-Path $repo 'README.md') -Value 'Independent two-file fixture. Claim your normal assigned task. Worker-1 owns only validation.py, worker-2 only pricing.py. Git add only your module and commit. Run python -B fixture_finish.py from your worktree to test and deliver the actual OMX completion receipt. No further agents or network.' -Encoding ascii
Set-Content -LiteralPath (Join-Path $repo '.gitignore') -Value @('.omx/','__pycache__/','AGENTS.md') -Encoding ascii
git -C $repo init -q
git -C $repo config user.name 'Fixture'
git -C $repo config user.email 'fixture@example.invalid'
git -C $repo add -- .gitignore fixture_finish.py fixture_smoke.py README.md
git -C $repo commit -qm 'Fixture seed'
$session = 'orch-retest-' + (Split-Path $Root -Leaf) + '-' + $RunName
& (Join-Path $tmuxPath 'tmux.exe') new-session -d -s $session -c $repo -- pwsh -NoLogo -NoProfile -File (Join-Path $Root 'omx_leader.ps1')
if ($LASTEXITCODE -ne 0) { throw "psmux new-session failed: $LASTEXITCODE" }
$session | Set-Content -LiteralPath (Join-Path $fixture 'session.txt')
Write-Output $session

