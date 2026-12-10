import { escape, fragment } from './shared.js';

export function toast(kit, { kind, app, copied, undo_token }) {
  const root = fragment(kit.outcome(kind, escape(app), false, copied));
  if (kind === 'verified' && !undo_token) {
    root.querySelector('[data-act="undo"]')?.remove();
    root.querySelector('[data-undo-t]')?.remove();
  }
  return root;
}
