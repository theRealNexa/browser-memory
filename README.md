# Browser Memory

A lightweight Chrome extension (Manifest V3) that discovers and classifies **ChatGPT** and **Claude** tabs across every window of one Chrome profile.

> **Phase 1 only detects browser state.** It does not read, transmit, or store any conversation messages.

## What it does

- Finds ChatGPT and Claude tabs in all windows of the current profile, including background tabs.
- Classifies each tab as an individual conversation, a home/new-chat page, another page (settings, account, etc.), or unknown when detection is inconclusive.
- Records metadata: platform, URL, tab ID, window ID, conversation ID (when reliable), page type, and detection status.
- Shows everything in a popup.

## Out of scope (Phase 1)

Message extraction, storage, backend or database, search/RAG, MCP or AI-to-AI handoff, cloud sync, other Chrome profiles, other browsers.

## Install (unpacked)

1. Clone this repo.
2. Open `chrome://extensions` and enable **Developer mode**.
3. Click **Load unpacked** and select the `extension/` folder.
4. Open some ChatGPT / Claude tabs (in several windows if you like) and click the extension icon.

## Project structure

```text
extension/
  manifest.json
  popup/        popup.html, popup.css, popup.js
  background/   service-worker.js, scanner.js
  adapters/     chatgpt.js, claude.js (+ shared helpers and registry)
```

Platform-specific logic lives only in `adapters/`, so it can be updated when ChatGPT or Claude change their URLs or page structure.

## Privacy

The extension only looks at tab metadata (URL, IDs, load state). For ambiguous pages it counts a few DOM elements to infer the page type; it never reads message text.

## License

[MIT](LICENSE)