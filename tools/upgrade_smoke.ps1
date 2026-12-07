# Release gate for the packaged exe: fresh install, reopen, and upgrade from the previous tag's data.
$ErrorActionPreference = "Stop"
$exe = (Resolve-Path "exe_build\dist\BudgetTracker.exe").Path

function Test-Exe([string]$folder) {
    $run = Start-Process $exe -ArgumentList "--self-test", "`"$folder`"" -PassThru
    if (-not $run.WaitForExit(180000)) { $run.Kill(); throw "Self-test timed out" }
    if ($run.ExitCode -ne 0) { Get-Content "$folder.selftest.log" -ErrorAction SilentlyContinue; throw "Self-test failed" }
}

$fresh = Join-Path $env:TEMP "bt-fresh"
New-Item -ItemType Directory -Force $fresh | Out-Null
Test-Exe $fresh
Test-Exe $fresh

$previous = git describe --tags --abbrev=0 "HEAD^" 2>$null
if (-not $previous) { Write-Host "No earlier tag: upgrade check skipped"; exit 0 }
$old = Join-Path $env:TEMP "bt-old-src"
$data = Join-Path $env:TEMP "bt-upgrade"
git worktree add --detach $old $previous
New-Item -ItemType Directory -Force $data | Out-Null
Push-Location $old
try {
    python -c "import sys; from budget_data_manager import BudgetDataManager as M; m = M(base_dir=sys.argv[1]); m.skip_onboarding(); m.set_salary(1000); m.add_entry({'description': 'from previous version', 'price': 5})" $data
    if ($LASTEXITCODE -ne 0) { throw "Could not create data with $previous" }
} finally { Pop-Location }
Test-Exe $data
Write-Host "Upgrade from $previous passed"
