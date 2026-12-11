// Popup: rescans this profile, pushes a fresh report to the local backend, then shows
// the machine-wide dashboard plus this profile's tab list. Click a row to jump to a tab.

import { reportSnapshot } from '../background/reporter.js';
import { loadSummary } from './summary.js';

const listEl = document.getElementById('list');
const summaryEl = document.getElementById('summary');
const emptyEl = document.getElementById('empty');
const errorEl = document.getElementById('error');
const refreshBtn = document.getElementById('refresh');

const PLATFORM_LABEL = { chatgpt: 'ChatGPT', claude: 'Claude' };
const PAGE_LABEL = {
  conversation: 'Conversation',
  home: 'Home / new chat',
  other: 'Other page',
  unknown: 'Unknown',
};
const STATUS_LABEL = {
  detected: 'Detected',
  inferred: 'Inferred',
  inconclusive: 'Inconclusive',
  pending: 'Loading',
  unavailable: 'Unavailable',
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function shortId(id) {
  return id.length > 13 ? `${id.slice(0, 8)}\u2026${id.slice(-4)}` : id;
}

async function focusTab(record) {
  try {
    await chrome.windows.update(record.windowId, { focused: true });
    await chrome.tabs.update(record.tabId, { active: true });
    window.close();
  } catch (err) {
    showError(`Could not switch to that tab: ${err.message ?? err}`);
  }
}

function renderCard(record) {
  const card = el('button', 'card');
  card.type = 'button';
  card.title = record.url;
  card.addEventListener('click', () => focusTab(record));

  const top = el('div', 'row');
  const label = `${PLATFORM_LABEL[record.platform] ?? record.platform} \u00b7 ${
    PAGE_LABEL[record.pageType] ?? record.pageType
  }`;
  top.append(el('span', 'platform', label));
  top.append(
    el(
      'span',
      `chip ${record.detectionStatus}`,
      STATUS_LABEL[record.detectionStatus] ?? record.detectionStatus,
    ),
  );
  card.append(top);

  const bottom = el('div', 'row');
  const idText = record.conversationId ? shortId(record.conversationId) : 'no conversation ID';
  const id = el('span', 'meta mono', idText);
  if (record.conversationId) id.title = record.conversationId;
  bottom.append(id);
  const flags = [`tab ${record.tabId}`];
  if (record.active) flags.push('active');
  if (record.discarded) flags.push('suspended');
  else if (record.loadStatus === 'loading') flags.push('loading');
  bottom.append(el('span', 'meta', flags.join(' \u00b7 ')));
  card.append(bottom);

  return card;
}

function render(records) {
  listEl.replaceChildren();
  errorEl.hidden = true;
  emptyEl.hidden = records.length > 0;

  if (records.length === 0) {
    summaryEl.textContent = '';
    return;
  }

  const sorted = [...records].sort(
    (a, b) => a.windowId - b.windowId || a.index - b.index,
  );
  const windowNumbers = new Map();
  for (const r of sorted) {
    if (!windowNumbers.has(r.windowId)) windowNumbers.set(r.windowId, windowNumbers.size + 1);
  }

  summaryEl.textContent = `${records.length} tab${records.length === 1 ? '' : 's'} in ${
    windowNumbers.size
  } window${windowNumbers.size === 1 ? '' : 's'}`;

  let currentWindow = null;
  for (const record of sorted) {
    if (record.windowId !== currentWindow) {
      currentWindow = record.windowId;
      listEl.append(
        el('div', 'window-label', `Window ${windowNumbers.get(currentWindow)} (id ${currentWindow})`),
      );
    }
    listEl.append(renderCard(record));
  }
}

function showError(message) {
  errorEl.textContent = message;
  errorEl.hidden = false;
}

async function load() {
  refreshBtn.disabled = true;
  summaryEl.textContent = 'Scanning\u2026';
  try {
    const response = await chrome.runtime.sendMessage({ type: 'browser-memory:scan' });
    if (!response?.ok) throw new Error(response?.error ?? 'Scan failed');
    render(response.records);
    // Push this profile's fresh state first so the aggregate includes it right away.
    await reportSnapshot(response.records);
  } catch (err) {
    listEl.replaceChildren();
    emptyEl.hidden = true;
    summaryEl.textContent = '';
    showError(`Scan failed: ${err.message ?? err}`);
  }
  await loadSummary(); // shown even if the local scan failed
  refreshBtn.disabled = false;
}

refreshBtn.addEventListener('click', load);
load(); // re-check every time the popup opens