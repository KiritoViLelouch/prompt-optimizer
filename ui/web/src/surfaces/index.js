import { createKit } from '../kit/index.js';
import { capsule } from './capsule.js';
import { gate } from './gate.js';
import { memory } from './memory.js';
import { menu } from './menu.js';
import { onboarding } from './onboarding.js';
import { result } from './result.js';
import { review } from './review.js';
import { settings } from './settings.js';
import { tab } from './tab.js';
import { toast } from './toast.js';

const renderers = { capsule, gate, memory, menu, onboarding, result, review, settings, tab, toast };

export function renderSurface(type, model, theme, lang) {
  if (!Object.hasOwn(renderers, type)) throw new Error('Unknown surface');
  const rendered = renderers[type](createKit(theme, lang), model);
  for (const ornament of rendered.querySelectorAll('.prop-tag, .chip.sim, .legend')) ornament.remove();
  for (const marker of rendered.querySelectorAll('.prop')) marker.classList.remove('prop');
  return rendered;
}
