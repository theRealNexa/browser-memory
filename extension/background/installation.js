// A random ID created once per extension installation (so once per Chrome profile).
// It only tells the backend which profile a report came from. It is not a ChatGPT or
// Claude account ID and is unrelated to the profile's Google account.

const KEY = 'browserInstallationId';

let pending = null;

async function load() {
  const stored = await chrome.storage.local.get(KEY);
  if (stored[KEY]) return stored[KEY];
  const id = crypto.randomUUID();
  await chrome.storage.local.set({ [KEY]: id });
  return id;
}

export function getInstallationId() {
  pending ??= load().catch((err) => {
    pending = null; // allow a retry on the next call
    throw err;
  });
  return pending;
}