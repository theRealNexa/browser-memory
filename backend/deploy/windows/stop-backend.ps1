# Stops the running Browser Memory backend (the uvicorn process listening on port 8000).
# Leaves the scheduled task in place, so it starts again at next login.
# To restart now:  stop-backend.ps1  then  Start-ScheduledTask -TaskName BrowserMemoryBackend

$ErrorActionPreference = 'Stop'

$task = Get-ScheduledTask -TaskName 'BrowserMemoryBackend' -ErrorAction SilentlyContinue
if ($task) { Stop-ScheduledTask -TaskName 'BrowserMemoryBackend' -ErrorAction SilentlyContinue }

$listeners = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($listener in $listeners) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
    # Only stop it if it really is our server, not some other program using the port.
    if ($proc -and $proc.CommandLine -match 'uvicorn' -and $proc.CommandLine -match 'app\.main:app') {
        Stop-Process -Id $proc.ProcessId -Force
        Write-Host "Stopped backend (PID $($proc.ProcessId))."
    } else {
        Write-Warning "Port 8000 is used by another program (PID $($listener.OwningProcess)); leaving it alone."
    }
}

if (-not $listeners) { Write-Host 'Backend was not running.' }