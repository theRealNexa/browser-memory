// Shared helpers for platform adapters.
//
// Detection result shape:
//   { pageType: 'conversation' | 'home' | 'other' | 'unknown',
//     conversationId: string | null,
//     status: 'detected' | 'inferred' | 'inconclusive' | 'pending' | 'unavailable' }
//
// 'detected'     reliable (URL matched a known pattern)
// 'inferred'     page structure suggests a conversation, but no reliable ID
// 'inconclusive' we looked and could not tell; never guessed
// 'pending'      tab still loading, try again
// 'unavailable'  page could not be inspected right now, try again

export const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const detected = (pageType, conversationId = null) => ({
  pageType,
  conversationId,
  status: 'detected',
});

export const inconclusive = () => ({
  pageType: 'unknown',
  conversationId: null,
  status: 'inconclusive',
});

export function parseUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === 'https:' ? u : null;
  } catch {
    return null;
  }
}

export function pathSegments(u) {
  return u.pathname.split('/').filter(Boolean);
}

// Used when the URL alone was inconclusive. The probe only counts elements;
// it never reads message text. Zero messages is not proof of anything, so it
// stays inconclusive instead of being guessed as a home page.
export function interpretMessageProbe(probe, fallback) {
  if (probe && typeof probe.messageCount === 'number' && probe.messageCount > 0) {
    return { pageType: 'conversation', conversationId: null, status: 'inferred' };
  }
  return { ...fallback, status: 'inconclusive' };
}