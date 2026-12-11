# Removes the auto-start task and stops the backend. Your data in backend\data is kept.

$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'stop-backend.ps1')

$task = Get-ScheduledTask -TaskName 'BrowserMemoryBackend' -ErrorAction SilentlyContinue
if ($task) {
    Unregister-ScheduledTask -TaskName 'BrowserMemoryBackend' -Confirm:$false
    Write-Host "Removed task 'BrowserMemoryBackend'."
} else {
    Write-Host 'Auto-start task was not installed.'
}