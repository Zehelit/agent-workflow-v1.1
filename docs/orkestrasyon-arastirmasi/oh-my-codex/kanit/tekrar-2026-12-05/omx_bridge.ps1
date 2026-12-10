$ErrorActionPreference = 'Stop'
$passed = @($args)
if ($passed -contains '--version') {
  & $env:FIXTURE_CODEX --version
  exit $LASTEXITCODE
}
$tree = [System.IO.Path]::GetFullPath($env:OMX_TEAM_WORKTREE_PATH)
$repo = [System.IO.Path]::GetFullPath($env:FIXTURE_OMX_REPO)
if (!$tree.StartsWith($repo + '\.omx\team\', [System.StringComparison]::OrdinalIgnoreCase) -or !(Test-Path -LiteralPath (Join-Path $tree '.git'))) { exit 64 }
function Slash($value) { $value.Replace('\','/') }
$gitDir = & git -C $tree rev-parse --absolute-git-dir
$scope = 'permissions.fixture.filesystem={":root"="read","'+(Slash $tree)+'"="write","'+(Slash $gitDir)+'"="write","'+(Slash (Join-Path $repo '.git'))+'"="write","'+(Slash (Join-Path $repo '.omx'))+'"="write" }'
Add-Content -LiteralPath $env:FIXTURE_OMX_LAUNCH -Value ($env:OMX_TEAM_WORKER + ' ' + $tree)
$workerName = Split-Path $tree -Leaf
$teamRoot = Split-Path (Split-Path $tree -Parent) -Parent
$env:OMX_TEAM_WORKER = (Split-Path $teamRoot -Leaf) + '/' + $workerName
$env:OMX_RUNTIME_BRIDGE = '0'
& $env:FIXTURE_CODEX --cd $tree -c 'default_permissions="fixture"' -c $scope -c 'windows.sandbox="unelevated"' -c 'features.prefer_mxc=false' @passed
exit $LASTEXITCODE

