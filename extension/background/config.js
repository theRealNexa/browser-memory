// The shared local backend. It must match the host permission in manifest.json.
export const BACKEND_URL = 'http://127.0.0.1:8000';

// How often each installation refreshes its snapshot (alarm period, in minutes).
// Must stay well under the backend's stale timeout (BM_STALE_SECONDS, default 90s).
export const HEARTBEAT_PERIOD_MINUTES = 0.5;