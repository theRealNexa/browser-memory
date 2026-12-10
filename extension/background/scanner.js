// Tab discovery + classification. Queries every tab in every window of the
// current profile and classifies ChatGPT / Claude tabs via their adapters.

import { findAdapter } from '../adapters/index.js';

// Ask the page itself (element counts only) when the URL was inconclusive.
// A failure here is a temporary inspection failure, not proof the tab is not
// a conversation, so it is reported as 'unavailable' and retried later.
async function probeTab(tabId, adapter, fallback) {
  try {
    const [injection] = await chrome.scripting.executeScript({
      target: { tabId },
      func: adapter.probe,
    });
    return adapter.interpretProbe(injection?.result, fallback);
  } catch {
    return { ...fallback, status: 'unavailable' };
  }
}

export async function scanTab(tab) {
  const url = tab.url || tab.pendingUrl; // pendingUrl: still navigating
  const adapter = url ? findAdapter(url) : null;
  if (!adapter) return null;

  let result = adapter.classifyUrl(url);

  if (result.pageType === 'unknown') {
    if (tab.status === 'loading') {
      result = { ...result, status: 'pending' };
    } else if (tab.discarded) {
      result = { ...result, status: 'unavailable' };
    } else {
      result = await probeTab(tab.id, adapter, result);
    }
  }

  return {
    tabId: tab.id,
    windowId: tab.windowId,
    index: tab.index,
    platform: adapter.platform,
    url,
    loadStatus: tab.status ?? 'unknown',
    active: !!tab.active,
    discarded: !!tab.discarded,
    pageType: result.pageType,
    conversationId: result.conversationId,
    detectionStatus: result.status,
  };
}

export async function scanAllTabs() {
  const tabs = await chrome.tabs.query({}); // all windows, active or not
  const records = await Promise.all(tabs.map(scanTab));
  return records.filter(Boolean);
}

// Records worth re-checking later.
export function needsRetry(record) {
  return ['pending', 'unavailable', 'inconclusive'].includes(record.detectionStatus);
}