// Browser Memory - background service worker (Phase 1).

import { scanAllTabs } from './scanner.js';

// Popup asks for a fresh scan every time it opens.
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type !== 'browser-memory:scan') return false;
  scanAllTabs()
    .then((records) => sendResponse({ ok: true, records }))
    .catch((err) => sendResponse({ ok: false, error: String(err) }));
  return true; // keep the channel open for the async response
});

// Debug aid for the discovery checkpoint: open the service worker console
// (chrome://extensions > Inspect views) to see what was found.
scanAllTabs().then((records) => console.table(records));