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
const kit = resolve(repo, 'design/po-2.4');
const out = process.env.PO_WEB_EVIDENCE && resolve(process.env.PO_WEB_EVIDENCE);
const read = path => readFile(path, 'utf8');
const mime = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript' };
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

function normalize(html) {
  const template = document.createElement('template');
  template.innerHTML = html;
  for (const item of template.content.querySelectorAll('.stage-rel .anc, .tip-anc, .stage-rel .result')) {
    const keep = item.getAttribute('style')?.split(';').map(entry => entry.trim())
      .filter(entry => entry && !/^(left|top|right|width|height)\s*:/.test(entry));
    if (keep) item.setAttribute('style', keep.join('; '));
  }
  for (const item of template.content.querySelectorAll('.audit-clip')) {
    item.classList.remove('audit-clip');
    if (!item.className) item.removeAttribute('class');
  }
  return template.innerHTML.replace(/\s+/g, ' ').trim();
}

const evidence = async (name, result) => {
  if (out) await writeFile(resolve(out, name), JSON.stringify(result, null, 2) + '\n');
};
const filesAt = path => readdir(new URL(path, import.meta.url));

test('CSS digests match the frozen kit', async () => {
  const hashes = {};
  for (const file of ['tokens.css', 'components.css']) {
    const sha = bytes => createHash('sha256').update(bytes).digest('hex');
    const expected = sha(await readFile(resolve(kit, 'src/css', file)));
    const actual = sha(await readFile(new URL('../src/css/' + file, import.meta.url)));
    assert.equal(actual, expected, file);
    hashes[file] = actual;
  }
  await evidence('css.json', hashes);
});

test('T1 Storybook parity against every frozen golden HTML', async () => {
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
  const differences = [];
  const sameEngineDifferences = [];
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
    const [actual, expected] = await page.evaluate(({ normalizeCode, golden }) => {
      const normalize = new Function('return (' + normalizeCode + ')')();
      return [normalize(document.querySelector('.artboard').outerHTML), normalize(golden)];
    }, { normalizeCode: normalize.toString(), golden });
    if (actual !== expected) {
      await page.goto(url + '/design/po-2.4/' + job.file + '?' + job.query);
      await page.evaluate(() => document.fonts.ready);
      const original = await page.evaluate(normalizeCode => {
        const normalize = new Function('return (' + normalizeCode + ')')();
        return normalize(document.querySelector('.artboard').outerHTML);
      }, normalize.toString());
      if (actual !== original) sameEngineDifferences.push(job.name);
      let index = 0;
      while (index < actual.length && actual[index] === expected[index]) index++;
      const offset = Math.max(0, index - 80);
      differences.push({ name: job.name, expected: expected.slice(offset, index + 150), actual: actual.slice(offset, index + 150) });
    }
  }
  await page.close();
  await evidence('t1-boards.json', { checked: main.length, sameEngineDifferences, differences });
  await evidence('qa-storybook.json', qa175);
  assert.deepEqual(differences.map(x => x.name), []);
});

test('designed surfaces match the kit builders and pass production overflow checks', async () => {
  const audits = [];
  const differences = [];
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
            await document.fonts.ready;
            const audit = kit.audit(root);
            const overflow = [...root.querySelectorAll('.audit-clip')].map(el => ({
              element: el.className, px: el.scrollWidth - el.clientWidth,
            }));
            return { ...(actual === expected ? {} : { difference: { actual, expected } }), audit, overflow };
          }, { fixture, lang, theme });
          if (result.difference) differences.push({ file, theme, lang, scale, ...result.difference });
          const { clipped, spilled, truncated, expected } = result.audit;
          audits.push({ file, theme, lang, scale, clipped, spilled, truncated, expected, overflow: result.overflow });
          if (out && scale === 1.75 && lang === 'pseudo' && theme === 'glass' && (clipped.length || spilled.length || ['result-multiple.json', 'onboarding-3.json', 'settings-history.json'].includes(file))) {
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
  await evidence('qa-surfaces.json', audits.filter(x => x.clipped.length || x.spilled.length));
  if (differences.length) await evidence('fixture-diffs.json', differences.filter(x => x.scale === 1 && x.lang === 'en'));
  assert.deepEqual([...new Set(differences.map(x => x.file))], []);
  assert.equal(audits.filter(x => x.clipped.length || x.spilled.length).length, 0, 'Production overflow across scale/locale/theme matrix');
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
