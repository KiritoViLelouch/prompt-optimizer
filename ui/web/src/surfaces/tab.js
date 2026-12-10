import { action, escape, fragment } from './shared.js';

export function tab(kit, model) {
  const { tooltip, shortcut, ...options } = model;
  const tip = shortcut
    ? kit.t('Optimize selection', '优化选中文本') + ' ' + kit.kbd(shortcut.map(escape))
    : kit.tabTip();
  const root = fragment(tooltip ? kit.tip(tip) : kit.tab(options));
  action(root, '.cap-peek', 'open_capsule');
  return root;
}
