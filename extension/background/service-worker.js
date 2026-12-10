// Browser Memory - background service worker (Phase 1).
//
// Keeps an in-memory map of detected tabs and refreshes it when tabs are
// created, updated, removed, moved, or navigate (including single-page-app
// navigation). Nothing is persisted. The map is rebuilt whenever the service
// worker wakes, and the popup forces a full rescan every time it opens.

import { scanAllTabs, scanTab, needsRetry } from './scanner.js';
import { ALL_HOSTS } from '../adapters/index.js';

const DEBOUNCE_MS = 250;
const RETRY_DELAYS_MS = [1500, 4000, 10000];

const cache = new Map(); // tabId -> record
const timers = new Map(); // tabId -> pending refresh timeout
const retryCounts = new Map(); // tabId -> retries used

function updateBadge() {
  chrome.action.setBadgeBackgroundColor({ color: '#4b5563' });
  chrome.action.setBadgeText({ text: cache.size ? String(cache.size) : '' });
}

function forget(tabId) {
  clearTimeout(timers.get(tabId));
  timers.delete(tabId);
  retryCounts.delete(tabId);
  cache.delete(tabId);
  updateBadge();
}

function queueRefresh(tabId, delay = DEBOUNCE_MS) {
  clearTimeout(timers.get(tabId));
  timers.set(
    tabId,
    setTimeout(() => {
      timers.delete(tabId);
      refreshTab(tabId);
    }, delay),
  );
}

// A real event happened: reset the retry budget and re-check shortly.
function onTabEvent(tabId) {
  retryCounts.delete(tabId);
  queueRefresh(tabId);
}

// Loading, inaccessible, or not-yet-rendered pages are re-checked a few times
// with backoff. A failed inspection is never treated as "not a conversation".
function scheduleRetry(record) {
  if (!needsRetry(record)) {
    retryCounts.delete(record.tabId);
    return;
  }
  const used = retryCounts.get(record.tabId) ?? 0;
  if (used >= RETRY_DELAYS_MS.length) return;
  retryCounts.set(record.tabId, used + 1);
  queueRefresh(record.tabId, RETRY_DELAYS_MS[used]);
}

async function refreshTab(tabId) {
  await ready;
  let tab;
  try {
    tab = await chrome.tabs.get(tabId);
  } catch {
    forget(tabId); // tab no longer exists
    return;
  }
  const record = await scanTab(tab);
  if (!record) {
    forget(tabId); // navigated away from ChatGPT / Claude
    return;
  }
  cache.set(tabId, record);
  updateBadge();
  scheduleRetry(record);
}

async function fullScan() {
  const records = await scanAllTabs();
  cache.clear();
  retryCounts.clear();
  for (const record of records) {
    cache.set(record.tabId, record);
    scheduleRetry(record);
  }
  updateBadge();
  return records;
}

// Rebuild state every time the service worker starts.
const ready = fullScan().catch((err) => console.error('[browser-memory] scan failed', err));

// --- Tab lifecycle ---------------------------------------------------------
chrome.tabs.onCreated.addListener((tab) => onTabEvent(tab.id));

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.url || changeInfo.status || changeInfo.discarded !== undefined) {
    onTabEvent(tabId);
  }
});

chrome.tabs.onRemoved.addListener((tabId) => forget(tabId));

chrome.tabs.onReplaced.addListener((addedTabId, removedTabId) => {
  forget(removedTabId);
  onTabEvent(addedTabId);
});

// Moving a tab between windows changes its window ID / index.
chrome.tabs.onAttached.addListener((tabId) => onTabEvent(tabId));
chrome.tabs.onMoved.addListener((tabId) => onTabEvent(tabId));

// --- SPA navigation --------------------------------------------------------
// ChatGPT and Claude change the URL with history.pushState, with no reload.
chrome.webNavigation.onHistoryStateUpdated.addListener(
  (details) => {
    if (details.frameId === 0) onTabEvent(details.tabId);
  },
  { url: ALL_HOSTS.map((host) => ({ hostEquals: host, schemes: ['https'] })) },
);

// --- Popup requests --------------------------------------------------------
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type !== 'browser-memory:scan') return false;
  fullScan()
    .then((records) => sendResponse({ ok: true, records }))
    .catch((err) => sendResponse({ ok: false, error: String(err) }));
  return true; // keep the channel open for the async response
});