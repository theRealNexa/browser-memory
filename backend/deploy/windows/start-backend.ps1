# Starts the Browser Memory backend on 127.0.0.1:8000.
# Creates the virtual environment on first run and reinstalls dependencies when
# requirements.txt changes. Output and any startup errors go to backend\data\backend.log.
#
#   -SetupOnly   prepare the environment, then exit without starting the server

param([switch]$SetupOnly)

$ErrorActionPreference = 'Stop'

$backend = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $backend

$dataDir = Join-Path $backend 'data'
New-Item -ItemType Directory -Force $dataDir | Out-Null
$log = Join-Path $dataDir 'backend.log'

function Write-Log($message) {
    Add-Content -Path $log -Value ('[{0}] {1}' -f (Get-Date -Format s), $message)
}

if (-not $SetupOnly -and (Test-Path $log) -and ((Get-Item $log).Length -gt 5MB)) {
    Move-Item $log "$log.1" -Force
}

try {
    $venv = Join-Path $backend '.venv'
    $python = Join-Path $venv 'Scripts\python.exe'
    $hashFile = Join-Path $venv '.requirements.sha256'

    if (-not (Test-Path $python)) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            & py -3 -m venv $venv
        } else {
            & python -m venv $venv
        }
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the virtual environment. Is Python 3.10+ installed?' }
    }

    $hash = (Get-FileHash (Join-Path $backend 'requirements.txt') -Algorithm SHA256).Hash
    if (-not (Test-Path $hashFile) -or ((Get-Content $hashFile -Raw).Trim() -ne $hash)) {
        & $python -m pip install --upgrade pip
        & $python -m pip install -r (Join-Path $backend 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'pip install failed.' }
        Set-Content -Path $hashFile -Value $hash
    }

    if ($SetupOnly) { Write-Host 'Environment is ready.'; return }

    Write-Log 'Starting backend on 127.0.0.1:8000'

    # uvicorn writes its normal log lines to stderr. Windows PowerShell 5.1 turns native
    # stderr into error records, which would abort the script under 'Stop'. Switch to
    # 'Continue' for this call and flatten each line to plain text.
    $ErrorActionPreference = 'Continue'
    & $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 2>&1 |
        ForEach-Object { "$_" } |
        Add-Content -Path $log
    Write-Log "Backend exited with code $LASTEXITCODE"
}
catch {
    Write-Log "ERROR: $_"
    throw
}