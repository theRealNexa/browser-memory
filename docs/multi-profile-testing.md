# Multi-profile testing

The backend tests in `backend/tests/test_multi_profile.py` cover these scenarios with simulated profiles. This guide runs them for real in Chrome.

## Setup

1. Start the backend (see `backend/README.md`). Check http://127.0.0.1:8000/api/health.
2. In Chrome, create a second profile (profile picture menu, then **Add**). Each profile is a separate browser environment.
3. In **each** profile, open `chrome://extensions`, enable Developer mode, and **Load unpacked** the same `extension/` folder. Each profile gets its own installation ID.
4. Open http://127.0.0.1:8000/api/installations in any tab. After a few seconds both installations should be listed with `reporting: true`.

Timing: each profile reports on every tab change (about 1s debounce) and every 30s. A profile that stops reporting is ignored after 90s (`BM_STALE_SECONDS`).

To check the numbers at any time, open the popup in either profile, or http://127.0.0.1:8000/api/tabs/summary.

## Scenarios

| # | Do this | Expect |
|---|---|---|
| 1 | Profile A: open one ChatGPT tab. Profile B: nothing. | total 1, ChatGPT 1, Claude 0, reporting profiles 2 (both are running; B just has no tabs) |
| 2 | Profile B: open two Claude tabs. | total 3, ChatGPT 1, Claude 2 |
| 3 | Add ChatGPT and Claude tabs to both profiles, in more than one window each. | Popup in A and in B show identical totals that equal the number of open tabs across all windows |
| 4 | Close one tab. | Total drops by one within a few seconds |
| 5 | Close a whole Chrome window that has chatbot tabs. | All of that window's tabs disappear from the count |
| 6 | Close profile B's Chrome window(s) entirely (or disable the extension there). | After about 90s, B's tabs stop counting and reporting profiles drops to 1 |
| 7 | Open the same Claude conversation in three tabs, across both profiles if you like. | Counts as three tabs, not one account |
| 8 | Stop the backend. | Popup shows "Backend not reachable" with dashes for counts, and the local tab list still works. Restart it and the next report restores the counts |

## Also check

- Registering or deleting accounts on http://127.0.0.1:8000/accounts never changes the tab counts (tabs are deliberately not linked to accounts yet).
- The Chrome profile's own Google email appears nowhere in the account registry.
- Reports contain no message text, cookies, or tokens. You can inspect what a profile sent at `/api/installations` and in the `tab_presence` table of `backend/data/browser_memory.db`.