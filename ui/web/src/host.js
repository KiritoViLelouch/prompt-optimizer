import { renderSurface } from './surfaces/index.js';
import { observeAppearancePreview } from './surfaces/appearance-preview.js';

const root = document.querySelector('#surface');
const appearance = document.documentElement;
const webview = globalThis.chrome?.webview;
const forcedColors = matchMedia('(forced-colors: active)');
let surface;
let lang = 'en';
let theme = 'dark';
let preferences = {};
let stopAppearancePreview;

function render() {
  stopAppearancePreview?.();
  root.replaceChildren(...(surface ? [renderSurface(surface.type, surface.model, theme, lang)] : []));
  stopAppearancePreview = surface?.type === 'settings' && surface.model.page === 'appearance'
    ? observeAppearancePreview(root) : undefined;
}

function applyAppearance() {
  const highContrast = preferences.high_contrast || forcedColors.matches;
  appearance.dataset.theme = theme;
  appearance.lang = lang === 'zh' ? 'zh-CN' : 'en';
  appearance.dataset.contrast = highContrast ? 'high' : 'normal';
  appearance.dataset.transparency = !highContrast && preferences.transparency ? 'on' : 'off';
  // The transparent preset overrides follow the solid rule in the frozen stylesheet.
  if (appearance.dataset.transparency === 'on') appearance.dataset.glass = preferences.glass_preset ?? 'frosted';
  else delete appearance.dataset.glass;
  render();
}

forcedColors.addEventListener('change', applyAppearance);
webview?.addEventListener('message', ({ data }) => {
  if (data?.jsonrpc !== '2.0' || data.contract_version !== '1.0.0' || !data.params) {
    surface = undefined;
    render();
    return;
  }
  const p = data.params;
  switch (data.method) {
    case 'surface.show':
      surface = { id: p.id, type: p.type, model: p.view_model };
      render();
      break;
    case 'surface.update':
      if (surface?.id === p.id) {
        surface.model = { ...surface.model, ...p.patch };
        render();
      }
      break;
    case 'surface.hide':
      if (surface?.id === p.id) {
        surface = undefined;
        render();
      }
      break;
    case 'theme.set':
      preferences = p;
      theme = p.theme;
      applyAppearance();
      break;
    case 'locale.set':
      lang = p.lang;
      applyAppearance();
      break;
  }
});

root.addEventListener('pointerdown', event => {
  if (root.querySelector('.float, .capsule, .cap-peek') && event.target.closest('button, [role="button"]')) {
    event.preventDefault();
  }
});
root.addEventListener('click', event => {
  const control = event.target.closest('[data-act]');
  if (!surface || !control || control.closest(':disabled, [aria-disabled="true"]')) return;
  webview?.postMessage({
    jsonrpc: '2.0',
    contract_version: '1.0.0',
    method: 'intent',
    params: { surface_id: surface.id, name: control.dataset.act, args: JSON.parse(control.dataset.args ?? '{}') },
  });
});
