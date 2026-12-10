# Browser Memory backend

Local FastAPI + SQLite service. It stores the account registry and aggregates open-tab reports from every Chrome profile that has the extension installed. It binds to `127.0.0.1` only.

## Run (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/health
- Data lives in `backend/data/browser_memory.db` (git-ignored).

## Test

```powershell
pip install -r requirements-dev.txt
pytest
```

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `BM_DB_PATH` | `backend/data/browser_memory.db` | SQLite file |
| `BM_STALE_SECONDS` | `90` | Seconds without a check-in before an installation's tabs stop counting |

## Local-only protections

- Host header must be `127.0.0.1` or `localhost` (blocks DNS rebinding).
- No CORS headers, so other sites cannot read responses.
- POST/PUT/PATCH/DELETE from a web page on another origin are rejected with 403.
- No passwords, cookies, or tokens are collected anywhere.