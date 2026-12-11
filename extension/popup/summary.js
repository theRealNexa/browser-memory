// Machine-wide dashboard: tab counts aggregated by the local backend across every
// Chrome profile that has Browser Memory installed. These are tab counts, not
// unique accounts: one account open in three tabs counts as three.

import { BACKEND_URL } from '../background/config.js';

const TIMEOUT_MS = 3000;

const $ = (id) => document.getElementById(id);
const els = {
  total: $('count-total'),
  chatgpt: $('count-chatgpt'),
  claude: $('count-claude'),
  profiles: $('count-profiles'),
  status: $('backend-status'),
  fresh: $('backend-fresh'),
  hint: $('backend-hint'),
};

function formatAgo(seconds) {
  if (seconds < 5) return 'just now';
  if (seconds < 60) return `${Math.round(seconds)}s ago`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m ago`;
  return `${Math.round(seconds / 3600)}h ago`;
}

function setStatus(text, state) {
  els.status.textContent = text;
  els.status.dataset.state = state;
}

function renderConnected(s) {
  els.total.textContent = s.total;
  els.chatgpt.textContent = s.chatgpt;
  els.claude.textContent = s.claude;
  els.profiles.textContent = s.reporting_installations;
  els.hint.hidden = true;
  setStatus('Connected', 'ok');

  // Both timestamps come from the backend clock, so skew on this machine doesn't matter.
  if (!s.last_report_at) {
    els.fresh.textContent = 'No browser profile has reported yet.';
    return;
  }
  const ago = (Date.parse(s.generated_at) - Date.parse(s.last_report_at)) / 1000;
  els.fresh.textContent =
    s.reporting_installations === 0
      ? `No profiles reporting (last report ${formatAgo(ago)}).`
      : `Last report ${formatAgo(ago)}. Profiles silent for ${s.stale_after_seconds}s are ignored.`;
}

function renderUnavailable() {
  for (const key of ['total', 'chatgpt', 'claude', 'profiles']) els[key].textContent = '\u2013';
  setStatus('Backend not reachable', 'down');
  els.fresh.textContent = 'Counts for other profiles are unavailable.';
  els.hint.hidden = false;
}

export async function loadSummary() {
  setStatus('Checking\u2026', 'pending');
  try {
    const res = await fetch(`${BACKEND_URL}/api/tabs/summary`, {
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    renderConnected(await res.json());
  } catch {
    renderUnavailable();
  }
}

$('open-accounts').addEventListener('click', () => {
  chrome.tabs.create({ url: `${BACKEND_URL}/accounts` });
  window.close();
});