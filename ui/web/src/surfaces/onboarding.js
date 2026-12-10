import { action, fragment } from './shared.js';

export function onboarding(kit, { step }) {
  const root = fragment(kit.onboarding(step));
  action(root, '.onb-head button', 'dismiss');
  action(root, '.onb-foot .primary', step === 4 ? 'onboarding_finish' : 'onboarding_next');
  action(root, '.onb-foot .ghost:first-child', 'onboarding_back');
  action(root, '.onb-foot .grow + .ghost', 'onboarding_skip');
  return root;
}
