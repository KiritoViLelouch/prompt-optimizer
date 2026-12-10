// Exports every icon in src/js/icons.js to assets/icons/<name>.svg (24×24, stroke 1.6, currentColor).
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const ctx = { window: {} }; vm.runInNewContext(readFileSync(join(root, 'src/js/icons.js'), 'utf8'), ctx);
const { PO_ICONS, PO_ICONS_FILLED } = ctx.window;
mkdirSync(join(root, 'assets/icons'), { recursive: true });
for (const [name, body] of Object.entries(PO_ICONS)) {
  const filled = PO_ICONS_FILLED.includes(name);
  const attrs = filled ? 'fill="currentColor"' : 'fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"';
  writeFileSync(join(root, 'assets/icons', name + '.svg'), `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" ${attrs}>${body}</svg>\n`);
}
// brand mark (app tile)
writeFileSync(join(root, 'assets/logo-tile.svg'), `<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#9D8BFF"/><stop offset=".55" stop-color="#6A55F5"/><stop offset="1.2" stop-color="#36C9EE"/></linearGradient></defs><rect width="64" height="64" rx="17" fill="url(#g)"/><rect x=".5" y=".5" width="63" height="63" rx="16.5" fill="none" stroke="#fff" stroke-opacity=".16"/><g transform="translate(12.8 12.8) scale(1.6)" fill="#fff">${PO_ICONS.sparkle}</g></svg>\n`);
console.log('icons:', Object.keys(PO_ICONS).length);
