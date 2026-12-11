# Running the backend always-on (Windows)

The backend stays local: it listens on `127.0.0.1:8000` only and is never exposed to the network. "Always-on" here means it starts by itself when you log in to Windows, so the extension always has something to report to. Everything is free and uses only built-in Windows Task Scheduler.

Requires Python 3.10 or newer on PATH (or the `py` launcher).

## Install

Open PowerShell in the repo and run:

```powershell
cd backend
powershell -ExecutionPolicy Bypass -File deploy\windows\install-autostart.ps1
```

This creates the virtual environment, installs dependencies, registers a Task Scheduler task named `BrowserMemoryBackend` that runs at every login (and restarts on crashes), and starts it immediately. No administrator rights are needed.

Then check it:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\windows\status.ps1
```

and open http://127.0.0.1:8000/accounts.

## Everyday use

| Task | Command (from `backend`) |
|---|---|
| Status, plus last log lines | `deploy\windows\status.ps1` |
| Stop now | `deploy\windows\stop-backend.ps1` |
| Start again now | `Start-ScheduledTask -TaskName BrowserMemoryBackend` |
| Remove auto-start (keeps your data) | `deploy\windows\uninstall-autostart.ps1` |

Logs: `backend\data\backend.log` (rotated at 5 MB, one previous file kept).

## Updating

After pulling new code:

```powershell
deploy\windows\stop-backend.ps1
Start-ScheduledTask -TaskName BrowserMemoryBackend
```

Dependencies are reinstalled automatically if `requirements.txt` changed.

## Your data

The account registry and tab reports live in `backend\data\browser_memory.db`. Back it up by copying that file while the backend is stopped. It contains the account emails you entered, so keep it private.

## Troubleshooting

- **Port 8000 already in use:** `stop-backend.ps1` only stops its own server and warns if another program holds the port. Free the port or change it in both `start-backend.ps1` and `extension/background/config.js` (and the host permission in `extension/manifest.json`).
- **Popup says "Backend not reachable":** run `status.ps1`; if the task is installed but nothing answers, read the last log lines it prints.
- **Task does not start at login:** run `Get-ScheduledTaskInfo -TaskName BrowserMemoryBackend` and check `LastTaskResult`.

## Not covered

Exposing the backend to the internet or other devices. It has no login system, so doing that would let anyone read your account emails and write to the database. If you ever want that, it needs authentication and HTTPS first.