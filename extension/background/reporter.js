// Sends this profile's currently open ChatGPT / Claude tabs to the local backend.
// Each report is a full snapshot, so the backend can drop tabs that were closed.
// Only minimum metadata is sent: tab key, provider, URL (no query or hash), page type.

import { BACKEND_URL } from './config.js';
import { getInstallationId } from './installation.js';

const MAX_TABS = 500; // matches the backend limit
const TIMEOUT_MS = 4000;

function sanitizeUrl(raw) {
  try {
    const u = new URL(raw);
    return u.origin + u.pathname;
  } catch {
    return null;
  }
}

export function buildTabs(records) {
  const tabs = [];
  for (const record of records) {
    const url = sanitizeUrl(record.url);
    if (!url) continue;
    tabs.push({
      tab_key: String(record.tabId),
      provider: record.platform,
      url,
      page_type: record.pageType ?? null,
    });
  }
  return tabs.slice(0, MAX_TABS);
}

// Returns true if the backend accepted the snapshot. Never throws: the backend
// being stopped is a normal state, and the next event or heartbeat retries.
export async function reportSnapshot(records) {
  try {
    const id = await getInstallationId();
    const res = await fetch(`${BACKEND_URL}/api/installations/${id}/snapshot`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        extension_version: chrome.runtime.getManifest().version,
        tabs: buildTabs(records),
      }),
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return res.ok;
  } catch {
    return false;
  }
}