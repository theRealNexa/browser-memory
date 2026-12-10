// Browser Memory - background service worker (Phase 1).
// Tab discovery and detection are added in following PRs.

chrome.runtime.onInstalled.addListener(() => {
  console.log('[browser-memory] installed');
});