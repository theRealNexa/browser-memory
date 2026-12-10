// Tab discovery. Queries every tab in every window of the current profile
// (not just the active tab or window) and keeps ChatGPT / Claude tabs.
// Page-type classification is added in the adapters PR.

const HOSTS = {
  'chatgpt.com': 'chatgpt',
  'chat.openai.com': 'chatgpt',
  'claude.ai': 'claude',
};

export function platformForUrl(url) {
  try {
    const u = new URL(url);
    if (u.protocol !== 'https:') return null;
    return HOSTS[u.hostname] ?? null;
  } catch {
    return null;
  }
}

export async function scanAllTabs() {
  const tabs = await chrome.tabs.query({}); // no windowId / active filter
  const records = [];
  for (const tab of tabs) {
    // pendingUrl covers tabs that are still navigating.
    const url = tab.url || tab.pendingUrl;
    const platform = url ? platformForUrl(url) : null;
    if (!platform) continue;
    records.push({
      tabId: tab.id,
      windowId: tab.windowId,
      index: tab.index,
      platform,
      url,
      loadStatus: tab.status ?? 'unknown',
      active: !!tab.active,
      discarded: !!tab.discarded,
    });
  }
  return records;
}