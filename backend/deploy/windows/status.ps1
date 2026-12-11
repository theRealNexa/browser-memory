# Shows whether the auto-start task exists and whether the backend answers.

$task = Get-ScheduledTask -TaskName 'BrowserMemoryBackend' -ErrorAction SilentlyContinue
if ($task) {
    Write-Host "Auto-start task: installed ($($task.State))"
} else {
    Write-Host 'Auto-start task: not installed'
}

try {
    $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 3
    Write-Host "Backend: running (version $($health.version))"
    $summary = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/tabs/summary' -TimeoutSec 3
    Write-Host "Open tabs: $($summary.total) (ChatGPT $($summary.chatgpt), Claude $($summary.claude)); reporting profiles: $($summary.reporting_installations)"
} catch {
    Write-Host 'Backend: not reachable on 127.0.0.1:8000'
}

$log = Join-Path $PSScriptRoot '..\..\data\backend.log'
if (Test-Path $log) {
    Write-Host "`nLast log lines ($((Resolve-Path $log).Path)):"
    Get-Content $log -Tail 8
}