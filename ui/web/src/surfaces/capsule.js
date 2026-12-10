import { action, fragment } from './shared.js';

export function capsule(kit, model) {
  const root = fragment(kit.capsule(model));
  action(root, '.opt:not(.busy)', 'optimize');
  action(root, '.cbtn:has(.ico):nth-of-type(3)', 'settings');
  action(root, '.cbtn:last-child', 'dismiss');
  return root;
}
