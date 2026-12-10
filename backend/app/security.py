"""Local-only protections.

- TrustedHostMiddleware (added in main.py) only accepts Host: 127.0.0.1 / localhost,
  which blocks DNS-rebinding attacks.
- No CORS headers are sent, so other websites cannot read API responses.
- Origin guard below blocks state-changing requests (POST/PUT/PATCH/DELETE) sent
  by other websites. Browsers always attach Origin to those, so a request is
  accepted only if its Origin is this server itself or a browser extension.
  Requests with no Origin (curl, tests, scripts on this machine) are allowed.

Limit: any installed Chrome extension can still write. That is acceptable for a
local-only tool with no authentication data; it can be tightened later by
pinning the Browser Memory extension ID.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def origin_allowed(origin: str | None, host: str | None) -> bool:
    if origin is None:
        return True
    if origin.startswith("chrome-extension://"):
        return True
    return host is not None and origin == f"http://{host}"


def register_origin_guard(app: FastAPI) -> None:
    @app.middleware("http")
    async def origin_guard(request: Request, call_next):
        if request.method in UNSAFE_METHODS and not origin_allowed(
            request.headers.get("origin"), request.headers.get("host")
        ):
            return JSONResponse({"detail": "Cross-origin request blocked."}, status_code=403)
        return await call_next(request)