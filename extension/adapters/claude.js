import {
  UUID_RE,
  detected,
  inconclusive,
  interpretMessageProbe,
  parseUrl,
  pathSegments,
} from './common.js';

// Root paths that are known non-conversation pages.
const OTHER_ROOTS = new Set([
  'project',
  'projects',
  'recents',
  'settings',
  'artifacts',
  'login',
  'logout',
  'onboarding',
  'upgrade',
  'download',
  'code',
  'share',
  'magic-link',
]);

export const claude = {
  platform: 'claude',
  label: 'Claude',
  hosts: ['claude.ai'],

  // URL patterns:
  //   /  or  /new     home / new chat
  //   /chat/<uuid>    conversation (including chats inside projects)
  classifyUrl(url) {
    const u = parseUrl(url);
    if (!u) return inconclusive();
    const seg = pathSegments(u);

    if (seg.length === 0) return detected('home');
    if (seg[0] === 'new' && seg.length === 1) return detected('home');

    if (seg[0] === 'chat') {
      return seg.length === 2 && UUID_RE.test(seg[1])
        ? detected('conversation', seg[1])
        : inconclusive();
    }

    if (OTHER_ROOTS.has(seg[0])) return detected('other');
    return inconclusive();
  },

  // Runs inside the page via chrome.scripting.executeScript, so it must be
  // self-contained. Counts elements only; never reads text.
  // Selectors are best-effort and may need updating when the site changes.
  probe() {
    return {
      messageCount: document.querySelectorAll('[data-testid="user-message"]').length,
      hasComposer: !!document.querySelector('[contenteditable="true"]'),
    };
  },

  interpretProbe: interpretMessageProbe,
};