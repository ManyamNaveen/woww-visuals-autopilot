# Runs the WOWW VISUALS daily pipeline and logs output. Used by Windows Task Scheduler.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir ("daily_" + (Get-Date -Format "yyyy-MM-dd") + ".log")

$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
$env:COLUMNS = "140"

"==== Run started $(Get-Date -Format o) ====" | Out-File -Append -Encoding utf8 $log
& "$root\.venv\Scripts\python.exe" -m woww_autopilot daily 2>&1 | Out-File -Append -Encoding utf8 $log
$code = $LASTEXITCODE
"==== Run finished $(Get-Date -Format o) exit=$code ====" | Out-File -Append -Encoding utf8 $log
exit $code
