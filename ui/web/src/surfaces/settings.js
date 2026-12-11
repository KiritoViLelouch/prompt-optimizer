import { action, fragment } from './shared.js';

export function settings(kit, { page, state }) {
  const [active, sub] = page.split('-');
  const builder = kit.pages[page] ?? kit.pages[active];
  if (!builder) throw new Error('Unknown settings page');
  const root = fragment(kit.window({ active, body: builder(state ?? sub) }));
  for (const item of root.querySelectorAll('[data-nav]:not([data-nav="voice"])')) {
    item.dataset.act = 'settings';
    item.dataset.args = JSON.stringify({ page: item.dataset.nav });
  }
  action(root, '.winctl .close', 'dismiss');
  return root;
}
