import { build } from 'esbuild';
import { copyFile, mkdir, readFile, readdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const project = new URL('../', import.meta.url);
const kit = new URL('../../design/po-2.4/', project);
const read = path => readFile(new URL(path, kit), 'utf8');
const write = (path, content) => writeFile(new URL(path, project), content);

await Promise.all(['src/kit', 'storybook/boards', 'storybook/screens', 'dist/css'].map(
  path => mkdir(new URL(path, project), { recursive: true }),
));

const icons = (await read('src/js/icons.js')).replaceAll('window.PO_ICONS', 'export const PO_ICONS');
await write('src/kit/icons.js', icons);

let core = (await read('src/js/kit.js')).replaceAll('\r\n', '\n');
const setup = core.slice(core.indexOf('  const qs'), core.indexOf('  const I'));
const auditOnLoad = core.slice(core.indexOf("  window.addEventListener('load'"), core.indexOf('  PO.propTag'));
core = core.replace('(function () {', 'export function createBase(theme, lang) {')
  .replace(setup, '')
  .replaceAll('window.PO_ICONS', 'PO_ICONS')
  .replace(auditOnLoad, '')
  .replace('  window.PO = PO;\n})();', '  return PO;\n}');
await write('src/kit/kit.js', "import { PO_ICONS, PO_ICONS_FILLED } from './icons.js';\n" + core);

const modules = ['optimize', 'pages', 'pages2', 'pages3'];
for (const name of modules) {
  const source = (await read('src/js/' + name + '.js')).replaceAll('\r\n', '\n');
  let converted = source.replace('(function () {', 'export default function install(PO) {')
    .replace(/\}\)\(\);\s*$/, '}\n');
  if (name === 'pages3') {
    // Expose the existing frame and slots for live data. Storybook uses the original sample calls.
    converted = converted.replace('  PO.resultState =', '  PO.liveResult = { frame, slot, skel, retry, provBtn, errBlock };\n  PO.resultState =');
  }
  await write('src/kit/' + name + '.js', converted);
}
await write('src/kit/index.js', [
  "import { createBase } from './kit.js';",
  ...modules.map(name => `import ${name} from './${name}.js';`),
  'export function createKit(theme, lang) {',
  '  const PO = createBase(theme, lang);',
  ...modules.map(name => `  ${name}(PO);`),
  '  return PO;',
  '}',
].join('\n'));

await write('storybook/init.js', [
  "import { createKit } from '../src/kit/index.js';",
  setup,
  'export const PO = createKit(theme, lang);',
  auditOnLoad,
].join('\n'));

for (const group of ['boards', 'screens']) {
  for (const file of await readdir(new URL('src/' + group + '/', kit))) {
    if (!file.endsWith('.html')) continue;
    const original = await read('src/' + group + '/' + file);
    const page = original
      .replace(/<script src="\.\.\/js\/[^"]+"><\/script>\r?\n/g, '')
      .replace('<script>', '<script type="module">\nimport { PO } from "../init.js";')
      .replace(/\.\.\/css\/(tokens|components)\.css/g, '../../src/css/$1.css')
      .replace('../css/artboard.css', '../artboard.css');
    await write('storybook/' + group + '/' + file, page);
  }
}

await copyFile(new URL('src/css/artboard.css', kit), new URL('storybook/artboard.css', project));
for (const file of ['tokens.css', 'components.css', 'host.css']) {
  await copyFile(new URL('src/css/' + file, project), new URL('dist/css/' + file, project));
}
await copyFile(new URL('src/host.html', project), new URL('dist/index.html', project));
await build({
  absWorkingDir: fileURLToPath(project),
  entryPoints: ['src/host.js'],
  outfile: 'dist/host.js',
  bundle: true,
  format: 'esm',
});
