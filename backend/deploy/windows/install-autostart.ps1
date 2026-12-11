# Registers a Task Scheduler task that starts the backend whenever you log in to
# Windows, restarts it if it crashes, and starts it now. Runs as you (no admin needed).

$ErrorActionPreference = 'Stop'

$taskName = 'BrowserMemoryBackend'
$startScript = Join-Path $PSScriptRoot 'start-backend.ps1'

# Do the slow, interactive part (venv + pip) here so the background task is quick.
& $startScript -SetupOnly

$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$startScript`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero)
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
    -Settings $settings -Principal $principal -Force | Out-Null

Start-ScheduledTask -TaskName $taskName
Write-Host "Installed task '$taskName'. The backend starts at every login."
Write-Host 'Check it with: deploy\windows\status.ps1'