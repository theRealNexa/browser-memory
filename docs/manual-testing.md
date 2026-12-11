# Manual testing (Phase 1)

Load `extension/` unpacked at `chrome://extensions`, then walk through the acceptance criteria. Phase 1 detection works with or without the backend running; for the cross-profile dashboard see `multi-profile-testing.md`.

1. **Loads.** No errors on the extensions page. If something fails, click *Errors* on the card or *Inspect views: service worker*.
2. **Discovers tabs.** Open a ChatGPT tab and a Claude tab, click the extension icon, and both appear.
3. **Multiple windows.** Open ChatGPT/Claude tabs in a second window and keep a different tab active. All of them still appear, grouped by window.
4. **Page types.** Check that these are classified as expected:
   - ChatGPT: `/` is Home, `/c/<uuid>` is Conversation (with ID), `/gpts` is Other.
   - Claude: `/new` is Home, `/chat/<uuid>` is Conversation (with ID), `/settings/...` is Other.
5. **Stays current.**
   - Open a new tab, close one, drag one to another window: badge count and popup update.
   - From a home page, send a first message so the URL changes to `/c/<id>` (or `/chat/<id>`) without a reload: the record updates to Conversation.
6. **Background and loading tabs.** Open a tab in the background and quickly open the popup: it shows Loading, then settles. A discarded (suspended) tab with an unrecognized URL shows Unavailable until it is reactivated.
7. **Popup.** Platform, page type, conversation ID (hover for full ID), window/tab info, and detection status are shown. Closing all ChatGPT/Claude tabs shows the empty state. Clicking a row switches to that tab.
8. **No message handling.** Nothing in `extension/` reads message text or touches cookies or tokens. The only page access is the element-count probe in `adapters/*.js`. The only data sent anywhere is the minimal tab metadata (tab key, provider, URL without query or hash, page type) to the local backend at `127.0.0.1`, and the only thing stored by the extension is its random installation ID.

## When ChatGPT or Claude change

If classification breaks after a site update, the fix should be limited to `extension/adapters/chatgpt.js` or `claude.js` (URL patterns and probe selectors).