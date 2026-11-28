# Registers a Windows scheduled task that runs the daily pipeline.
# Usage (normal PowerShell, no admin needed):  .\scripts\install_task.ps1 -Time "05:30"
param(
    [string]$Time = "05:30",
    [string]$TaskName = "WOWW Visuals Daily Shorts"
)

$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $root "scripts\run_daily.ps1"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" `
    -WorkingDirectory $root

$trigger = New-ScheduledTaskTrigger -Daily -At $Time

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -WakeToRun `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -RunOnlyIfNetworkAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 3) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 20) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "Generates 5 WOWW VISUALS Shorts and schedules them on YouTube." -Force | Out-Null

Write-Host "Registered '$TaskName' daily at $Time (local PC time)."
Write-Host "Run it now with:  Start-ScheduledTask -TaskName '$TaskName'"
