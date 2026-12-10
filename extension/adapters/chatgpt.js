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
  'gpts',
  'library',
  'settings',
  'admin',
  'codex',
  'explore',
  'auth',
  'share',
  'pricing',
]);

export const chatgpt = {
  platform: 'chatgpt',
  label: 'ChatGPT',
  hosts: ['chatgpt.com', 'chat.openai.com'],

  // URL patterns:
  //   /                    home / new chat
  //   /c/<uuid>            conversation
  //   /g/<gpt>             new chat with a custom GPT
  //   /g/<gpt>/c/<uuid>    conversation with a custom GPT or in a project
  classifyUrl(url) {
    const u = parseUrl(url);
    if (!u) return inconclusive();
    const seg = pathSegments(u);

    if (seg.length === 0) return detected('home');

    if (seg[0] === 'c') {
      return seg.length === 2 && UUID_RE.test(seg[1])
        ? detected('conversation', seg[1])
        : inconclusive();
    }

    if (seg[0] === 'g' && seg.length >= 2) {
      if (seg[2] === 'c') {
        return seg.length === 4 && UUID_RE.test(seg[3])
          ? detected('conversation', seg[3])
          : inconclusive();
      }
      if (seg.length === 2) return detected('home');
      if (seg[2] === 'project') return detected('other');
      return inconclusive();
    }

    if (OTHER_ROOTS.has(seg[0])) return detected('other');
    return inconclusive();
  },

  // Runs inside the page via chrome.scripting.executeScript, so it must be
  // self-contained. Counts elements only; never reads text.
  // Selectors are best-effort and may need updating when the site changes.
  probe() {
    return {
      messageCount: document.querySelectorAll('[data-message-author-role]').length,
      hasComposer: !!document.querySelector('#prompt-textarea'),
    };
  },

  interpretProbe: interpretMessageProbe,
};