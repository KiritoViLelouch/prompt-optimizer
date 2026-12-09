// Parses src/css/tokens.css → tokens/design-tokens.json (single source of truth = the CSS).
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const css = readFileSync(join(root, 'src/css/tokens.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const out = { $schema: 'Prompt Optimizer 2.4 design tokens', units: 'logical px @ 100% Windows scaling (96 DPI)', source: 'src/css/tokens.css', global: {}, themes: {} };
for (const m of css.matchAll(/(:root|\[data-theme="(\w+)"\])\s*\{([\s\S]*?)\n\}/g)) {
  const target = m[2] ? (out.themes[m[2]] = {}) : out.global;
  for (const d of m[3].matchAll(/--([\w-]+)\s*:\s*([^;]+);/g)) target[d[1]] = d[2].replace(/\s+/g, ' ').trim();
}
writeFileSync(join(root, 'tokens/design-tokens.json'), JSON.stringify(out, null, 2));
console.log('tokens:', Object.keys(out.global).length, 'global;', Object.entries(out.themes).map(([k, v]) => `${k}=${Object.keys(v).length}`).join(' '));
