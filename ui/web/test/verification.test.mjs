import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { resolve, extname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { runInNewContext } from 'node:vm';
import { after, before, test } from 'node:test';
import { chromium } from 'playwright-core';

const repo = fileURLToPath(new URL('../../../', import.meta.url));
const kitPath = '/design/po-2.4.1';
const kit = resolve(repo, '.' + kitPath);
const out = process.env.PO_WEB_EVIDENCE && resolve(process.env.PO_WEB_EVIDENCE);
const read = path => readFile(path, 'utf8');
const mime = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.mjs': 'text/javascript' };
const server = createServer(async (req, res) => {
  const file = resolve(repo, '.' + new URL(req.url, 'http://localhost').pathname);
  try {
    assert(file.startsWith(repo));
    res.end(await readFile(file).then(buffer => {
      res.setHeader('Content-Type', (mime[extname(file)] ?? 'application/octet-stream') + '; charset=utf-8');
      return buffer;
    }));
  } catch {
    res.writeHead(404).end();
  }
});
let browser;
let url;

before(async () => {
  if (out) await mkdir(out, { recursive: true });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  url = 'http://127.0.0.1:' + server.address().port;
  browser = await chromium.launch({ executablePath: process.env.PO_CHROMIUM || '/usr/bin/chromium' });
});

after(async () => {
  await browser?.close();
  server.close();
});

function difference(name, actual, expected) {
  let offset = 0;
  while (offset < actual.length && actual[offset] === expected[offset]) offset++;
  const start = Math.max(0, offset - 80);
  return { name, offset, expected: expected.slice(start, offset + 150), actual: actual.slice(start, offset + 150) };
}

const evidence = async (name, result) => {
  if (out) await writeFile(resolve(out, name), JSON.stringify(result, null, 2) + '\n');
};
const filesAt = path => readdir(new URL(path, import.meta.url));

async function captureMeasuredCaption(page, name) {
  if (!out) return;
  const clip = await page.evaluate(() => {
    const caption = [...document.querySelectorAll('.anno')].find(el => /px \(logical\)/.test(el.textContent));
    const capsule = document.querySelector('#anat .capsule');
    if (!caption || !capsule) return;
    const label = caption.getBoundingClientRect();
    const sample = capsule.getBoundingClientRect();
    return { x: Math.floor(sample.left) - 16, y: Math.floor(sample.top) - 16,
      width: Math.ceil(sample.width) + 32, height: Math.ceil(label.bottom - sample.top) + 32, scale: 2 };
  });
  if (!clip) return;
  const cdp = await page.context().newCDPSession(page);
  try {
    const { data } = await cdp.send('Page.captureScreenshot', { format: 'png', clip, captureBeyondViewport: true });
    const file = 'linux-' + name + '-caption.png';
    await writeFile(resolve(out, file), Buffer.from(data, 'base64'));
    return file;
  } finally {
    await cdp.detach();
  }
}

test('CSS digests match the frozen kit', async () => {
  const hashes = {};
  const approved = {
    'tokens.css': '87eeb0953f1e3c8100a48d511413477b1dcf29f8cc0bdd90d48341563971d9dc',
    'components.css': 'f3e55ae830cca65e15dddf763adbdab40985e04ec7161d8b80ac73d3e9309309',
  };
  for (const [file, digest] of Object.entries(approved)) {
    const sha = bytes => createHash('sha256').update(bytes).digest('hex');
    const expected = sha(await readFile(resolve(kit, 'src/css', file)));
    const actual = sha(await readFile(new URL('../src/css/' + file, import.meta.url)));
    assert.equal(actual, expected, file);
    assert.equal(actual, digest, file + ' approved digest');
    hashes[file] = actual;
  }
  await evidence('css.json', hashes);
});

test('T1 Gate A same-engine and Gate B immutable golden parity', async () => {
  const code = await read(resolve(kit, 'scripts/render.mjs'));
  const start = code.indexOf('// ---- batch 1');
  const stop = code.indexOf('const selected =');
  const jobs = [];
  runInNewContext(code.slice(start, stop), {
    T: ['dark', 'light', 'glass'],
    add: (batch, file, query, name, width, dsf = 1) => jobs.push({ batch, file, query, name, width, dsf }),
  });
  const main = jobs.filter(job => job.batch !== 'qa');
  const goldens = await readdir(resolve(kit, 'renders/golden-html'));
  assert.deepEqual([...main.map(job => job.name + '.html')].sort(), goldens.sort());
  const page = await browser.newPage();
  const qa175 = [];
  const gateA = [];
  const gateB = [];
  const negativeControl = [];
  const previousGoldens = resolve(repo, 'design', 'po-2.4', 'renders/golden-html');
  for (const job of jobs) {
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: job.width, height: 900, deviceScaleFactor: job.dsf, mobile: false,
    });
    await cdp.detach();
    await page.goto(url + '/ui/web/storybook/' + job.file.slice(4) + '?' + job.query);
    await page.evaluate(() => document.fonts.ready);
    if (job.batch === 'qa') {
      const audit = await page.evaluate(() => window.__audit);
      assert.ok(audit, job.name);
      if (job.query.includes('view=system')) assert.ok(audit.expected.length, job.name);
      qa175.push({ name: job.name, ...audit });
      continue;
    }
    const golden = await read(resolve(kit, 'renders/golden-html', job.name + '.html'));
    const oldGolden = await read(resolve(previousGoldens, job.name + '.html'));
    const storybook = await page.evaluate(async ({ golden, oldGolden }) => {
      const { normalizeT1 } = await import('/docs/ui-2.4/tools/t1-normalize.js');
      const html = document.querySelector('.artboard').outerHTML;
      return {
        exact: normalizeT1(html, { measured: false }),
        measured: normalizeT1(html),
        golden: normalizeT1(golden),
        oldGolden: oldGolden === golden ? null : normalizeT1(oldGolden),
      };
    }, { golden, oldGolden });
    if (storybook.measured !== storybook.golden) {
      const screenshot = await captureMeasuredCaption(page, job.name);
      gateB.push({
        ...difference(job.name, storybook.measured, storybook.golden),
        ...(screenshot ? { screenshot } : {}),
      });
    }
    await page.goto(url + kitPath + '/' + job.file + '?' + job.query);
    await page.evaluate(() => document.fonts.ready);
    const original = await page.evaluate(async () => {
      const { normalizeT1 } = await import('/docs/ui-2.4/tools/t1-normalize.js');
      return normalizeT1(document.querySelector('.artboard').outerHTML, { measured: false });
    });
    if (storybook.exact !== original) gateA.push(difference(job.name, storybook.exact, original));
    if (storybook.oldGolden !== null) {
      negativeControl.push({ name: job.name, mismatch: storybook.measured !== storybook.oldGolden });
    }
  }
  const engine = browser.version();
  await page.close();
  await evidence('t1-boards.json', {
    engine,
    gateA: { checked: main.length, passed: main.length - gateA.length, differences: gateA },
    gateB: { checked: main.length, passed: main.length - gateB.length, differences: gateB },
    negativeControl,
  });
  await evidence('qa-storybook.json', qa175);
  assert.equal(main.length, 90);
  assert.equal(negativeControl.length, 7);
  assert.ok(negativeControl.every(row => row.mismatch), 'The older golden HTML must fail on all revised boards');
  assert.deepEqual({ gateA, gateB }, { gateA: [], gateB: [] });
});

test('padding intrusion detects the frozen 2.4 Providers pseudo-locale defect', async () => {
  const page = await browser.newPage({ viewport: { width: 1200, height: 1000 } });
  await page.goto(url + '/design/po-2.4/src/screens/screen.html?page=providers&pseudo=1');
  const intrusions = await page.evaluate(async () => {
    const { paddingIntrusions } = await import('/ui/web/test/layout-audit.mjs');
    await document.fonts.ready;
    return paddingIntrusions(document);
  });
  await page.close();
  await evidence('padding-self-test.json', {
    engine: browser.version(), fixture: 'Kit 2.4 Providers', theme: 'dark', lang: 'pseudo', scale: 1, intrusions,
  });
  assert.ok(intrusions.some(finding => finding.element === 'div.detail' && finding.edges.right > 0.5),
    'The old Providers detail must intrude into the settings content padding');
});

test('designed surfaces match the kit builders and pass production overflow checks', async () => {
  const audits = [];
  const differences = [];
  const appearances = [];
  const padding = [];
  const fixtures = await filesAt('./fixtures/');
  assert.ok(fixtures.length > 0);
  for (const scale of [1, 1.25, 1.5, 1.75, 2]) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: scale });
    await page.goto(url + '/ui/web/src/host.html');
    for (const file of fixtures) {
      const fixture = JSON.parse(await readFile(new URL('./fixtures/' + file, import.meta.url)));
      for (const theme of fixture.appearance?.theme ? [fixture.appearance.theme] : ['dark', 'light', 'glass']) {
        for (const lang of ['en', 'zh', 'pseudo']) {
          const result = await page.evaluate(async ({ fixture, lang, theme }) => {
            const { renderSurface } = await import('/ui/web/src/surfaces/index.js');
            const { createKit } = await import('/ui/web/src/kit/index.js');
            const { observeAppearancePreview } = await import('/ui/web/src/surfaces/appearance-preview.js');
            const { appearanceGeometry, paddingIntrusions } = await import('/ui/web/test/layout-audit.mjs');
            const { type, view_model: model } = fixture;
            const locale = lang === 'zh' ? 'zh' : 'en';
            const kit = createKit(theme, locale);
            const appearance = document.documentElement;
            for (const key of ['contrast', 'hc', 'glass', 'transparency']) delete appearance.dataset[key];
            Object.assign(appearance.dataset, { theme, ...fixture.appearance });
            appearance.lang = locale === 'zh' ? 'zh-CN' : 'en';
            const root = document.querySelector('#surface');
            root.replaceChildren(renderSurface(type, model, theme, locale));
            const reference = {
              tab: () => model.tooltip ? kit.tip(kit.tabTip()) : kit.tab(model),
              capsule: () => kit.capsule(model),
              gate: () => kit.clipGate({ ...model, marks: false }),
              toast: () => kit.outcome(model.kind, model.app, false, model.copied),
              result: () => model.state ? kit.resultState(model.state, model)
                : kit.result({ ...model, marks: false }) + (model.style_menu ? kit.styleMenu(model.styleF) : ''),
              review: () => model.footer_only ? `<div class="rwin" style="display:block; width:980px">${kit.reviewFoot(model.target, false)}</div>`
                : kit.review(model.mode, { target: model.target, marks: false }),
              settings: () => kit.window({ active: model.page, body: kit.pages[model.page](model.state) }),
              memory: () => {
                if (model.state === 'empty') return kit.emptyMemory();
                if (model.state === 'revoke-dialog') return kit.revokeDialog();
                if (model.state === 'revoke-toast') return kit.revokeToast();
                if (['auth', 'pending', 'failed', 'revoked'].includes(model.state)) {
                  return `<div class="group">${kit.memoryPermission(model.state)}</div>`;
                }
                return kit.window({ active: model.page, body: kit.pages[model.page](model.state) });
              },
              onboarding: () => kit.onboarding(model.step),
              menu: () => `<div class="float menu glass-fx">
        <div class="mi on">${kit.I('history')}<span class="grow">${kit.t('Reopen last result', '重新打开上次结果')}</span><span class="k">${kit.t('2 min ago', '2 分钟前')}</span></div>
        <div class="mi">${kit.I('general')}<span class="grow">${kit.t('Settings', '设置')}</span></div></div>`,
            }[type]();
            const clean = html => {
              const container = document.createElement('template');
              container.innerHTML = html;
              for (const element of container.content.querySelectorAll('.prop-tag, .chip.sim')) element.remove();
              for (const element of container.content.querySelectorAll('[data-act], [data-args]')) {
                element.removeAttribute('data-act');
                element.removeAttribute('data-args');
              }
              return container.innerHTML.replace(/\s+</g, '<').trim();
            };
            const actual = clean(root.innerHTML);
            const approvedReference = document.createElement('template');
            approvedReference.innerHTML = reference;
            if (type === 'toast' && model.kind === 'unconfirmed' && !model.copied) {
              const kitActions = document.createElement('template');
              kitActions.innerHTML = kit.outcome('copyonly', model.app, false, false);
              approvedReference.content.querySelector('.acts').replaceWith(kitActions.content.querySelector('.acts'));
              const firstAction = root.querySelector('.acts button');
              if (firstAction?.dataset.act !== 'copy') throw new Error('Unconfirmed toast must offer Copy result first');
            }
            const expected = clean(approvedReference.innerHTML);
            if (lang === 'pseudo') kit.pseudo(root);
            const stage = root.querySelector('.preview-stage');
            const stopPreview = stage ? observeAppearancePreview(root) : undefined;
            await document.fonts.ready;
            if (stage) await new Promise(requestAnimationFrame);
            const preview = stage ? appearanceGeometry(stage) : undefined;
            stopPreview?.();
            const intrusions = paddingIntrusions(root);
            const audit = kit.audit(root);
            const overflow = [...root.querySelectorAll('.audit-clip')].map(el => ({
              element: el.className, px: el.scrollWidth - el.clientWidth,
            }));
            return { ...(actual === expected ? {} : { difference: { actual, expected } }), audit, overflow, preview, intrusions };
          }, { fixture, lang, theme });
          if (result.difference) differences.push({ file, theme, lang, scale, ...result.difference });
          const { clipped, spilled, truncated, expected } = result.audit;
          audits.push({ file, theme, lang, scale, clipped, spilled, truncated, expected, overflow: result.overflow });
          if (result.intrusions.length) padding.push({ file, theme, lang, scale, intrusions: result.intrusions });
          if (result.preview) appearances.push({ file, theme, lang, scale, ...result.preview });
          if (out && scale === 1.75 && lang === 'pseudo' && theme === 'glass' && (clipped.length || spilled.length || result.preview || result.intrusions.length
            || ['result-multiple.json', 'onboarding-3.json', 'settings-history.json'].includes(file))) {
            const path = resolve(out, file.replace('.json', '-linux.png'));
            const first = await page.locator('#surface').screenshot({ path, animations: 'disabled' });
            const second = await page.locator('#surface').screenshot({ animations: 'disabled' });
            assert.ok(first.equals(second), 'Linux recapture differs for ' + file);
          }
        }
      }
    }
    await page.close();
  }
  await evidence('t1-fixtures.json', { fixtures: fixtures.length, checks: audits.length, differences: differences.map(({file, theme, lang, scale}) => ({file, theme, lang, scale})) });
  const overflowFailures = audits.filter(x => x.clipped.length || x.spilled.length);
  await evidence('qa-surfaces.json', {
    engine: browser.version(),
    checks: audits.length,
    settingsChecks: audits.filter(x => x.file.startsWith('settings-')).length,
    appearanceProvidersChecks: audits.filter(x => ['settings-appearance.json', 'settings-providers.json'].includes(x.file)).length,
    overflowFailures,
    paddingFailures: padding,
  });
  const platform = process.platform;
  const marginFailures = appearances.filter(row => row.capsule.rightMargin < 16);
  const linuxPseudoMargins = marginFailures.filter(row => platform === 'linux' && row.lang === 'pseudo');
  const previewFailures = appearances.filter(row => !row.passed || row.outside.length || row.unexpectedOverlaps.length);
  await evidence('appearance-preview.json', {
    engine: browser.version(), platform, checks: appearances.length, rows: appearances,
    previewFailures: previewFailures.length, linuxPseudoMargins: linuxPseudoMargins.length,
  });
  if (differences.length) await evidence('fixture-diffs.json', differences.filter(x => x.scale === 1 && x.lang === 'en'));
  assert.deepEqual([...new Set(differences.map(x => x.file))], []);
  assert.equal(appearances.length, 45);
  assert.deepEqual(previewFailures, [], 'Appearance dot anchors, stage containment and designed overlap');
  assert.equal(marginFailures.length, linuxPseudoMargins.length, 'Capsule right margin must retain 16 CSS px');
  assert.deepEqual(overflowFailures, [], 'Production overflow across scale/locale/theme matrix');
  assert.deepEqual(padding, [], 'Content-box containment across scale/locale/theme matrix');
});

test('body text meets 4.5:1 on plates over black and white', async () => {
  const page = await browser.newPage();
  await page.goto(url + '/ui/web/src/host.html');
  const rows = await page.evaluate(() => {
    const root = document.documentElement;
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    function pixel(color, backdrop) {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = backdrop;
      ctx.fillRect(0, 0, 1, 1);
      ctx.fillStyle = color;
      ctx.fillRect(0, 0, 1, 1);
      return [...ctx.getImageData(0, 0, 1, 1).data].slice(0, 3);
    }
    function y(rgb) {
      return rgb.map(x => x / 255).map(x => x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4)
        .reduce((sum, x, i) => sum + x * [0.2126, 0.7152, 0.0722][i], 0);
    }
    const rows = [];
    for (const [theme, glass, transparency] of [
      ['dark', 'frosted', 'on'], ['light', 'frosted', 'on'], ['glass', 'frosted', 'on'],
      ['glass', 'liquid', 'on'], ['glass', 'clear', 'on'], ['glass', 'frosted', 'off'],
    ]) {
      Object.assign(root.dataset, { theme, glass, transparency });
      const cs = getComputedStyle(root);
      for (const backdrop of ['black', 'white']) {
        const fg = y(pixel(cs.getPropertyValue('--text-1').trim(), backdrop));
        const bg = y(pixel(cs.getPropertyValue('--plate-bg').trim(), backdrop));
        rows.push({ theme, glass, transparency, backdrop, ratio: (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05) });
      }
    }
    return rows;
  });
  await page.close();
  await evidence('contrast.json', rows);
  assert.ok(rows.every(row => row.ratio >= 4.5));
});
