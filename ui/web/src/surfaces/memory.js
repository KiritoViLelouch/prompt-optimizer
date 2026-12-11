import { settings } from './settings.js';
import { action, fragment } from './shared.js';

export function memory(kit, { page, state, preferences }) {
  if (['auth', 'pending', 'failed', 'revoked'].includes(state)) {
    return fragment(`<div class="group">${kit.memoryPermission(state)}</div>`);
  }
  if (state === 'empty') return fragment(kit.emptyMemory());
  if (state === 'revoke-dialog') return fragment(kit.revokeDialog());
  if (state === 'revoke-toast') return fragment(kit.revokeToast());
  const root = settings(kit, { page, state });
  action(root, '.tabs > span:first-child', 'memory_view', { state: 'prefs' });
  action(root, '.tabs > span:nth-child(2)', 'memory_view', { state: 'examples' });
  if (state === 'prefs' && preferences) {
    const list = root.querySelector('.split .list');
    const row = list.firstElementChild;
    list.replaceChildren(...preferences.map((value, index) => {
      const item = row.cloneNode(true);
      item.classList.toggle('on', index === 0);
      item.querySelector('.ttl').textContent = value.title;
      item.querySelector('.sub').textContent = kit.t(`${value.evidence_count} edits`, `${value.evidence_count} 次修改`);
      return item;
    }));
    root.querySelector('.detail').remove();
  }
  return root;
}
