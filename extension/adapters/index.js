import { chatgpt } from './chatgpt.js';
import { claude } from './claude.js';

export const ADAPTERS = [chatgpt, claude];

export const ALL_HOSTS = ADAPTERS.flatMap((a) => a.hosts);

export function findAdapter(url) {
  try {
    const u = new URL(url);
    if (u.protocol !== 'https:') return null;
    return ADAPTERS.find((a) => a.hosts.includes(u.hostname)) ?? null;
  } catch {
    return null;
  }
}