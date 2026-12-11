// V4 · Production footer regression (DR-2.4.2 Option P).
//
// For every matrix case the same page measures three renders in CSS px:
//   P    production surfaces rendered on /ui/web/src/host.html from the fixtures;
//   K2   the Design Kit 2.4.2 page (?page=…&theme=…[&lang=zh|&pseudo=1]);
//   K1   the Design Kit 2.4.1 page, the "before" reference.
// Names and meanings follow design/po-2.4.2/renders/compare-2.4.2/measurements.json.
// The test asserts; it never skips. The run engine may not change.
import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { after, before, test } from 'node:test';
import { openBrowser, serveDirectory } from './browser-harness.mjs';

const repo = fileURLToPath(new URL('../../../', import.meta.url));
const out = process.env.PO_WEB_EVIDENCE && resolve(process.env.PO_WEB_EVIDENCE);
const TOLERANCE = 0.5;
const BUTTON_HEIGHT = 28;
const SAVE_EDGE = 18;

const fixtures = [
  { id: 'providers', file: 'settings-providers.json', page: 'providers' },
  { id: 'profiles', file: 'settings-profiles.json', page: 'profiles' },
  { id: 'memory', file: 'memory-prefs.json', page: 'memory' },
];
const themes = ['dark', 'light', 'glass'];
const langs = ['en', 'zh', 'pseudo'];
const scales = [1, 1.25, 1.5, 1.75, 2];
const stressWidths = [0.025, 0.05];

const cases = [];
for (const scale of scales) {
  for (const fixture of fixtures) {
    for (const theme of themes) {
      for (const lang of langs) {
        cases.push({
          id: `${fixture.id}/${theme}/${lang}/${scale}`,
          fixture,
          page: fixture.page,
          theme,
          lang,
          scale,
          stress: null,
          synthetic_stress: false,
        });
      }
    }
  }
}
for (const fixture of fixtures) {
  for (const theme of themes) {
    for (const stress of stressWidths) {
      cases.push({
        id: `${fixture.id}/${theme}/pseudo/1+letter-spacing-${stress}em`,
        fixture,
        page: fixture.page,
        theme,
        lang: 'pseudo',
        scale: 1,
        stress,
        synthetic_stress: true,
      });
    }
  }
}

const data = {};
let harness;
let server;
let baseUrl;
let startEngine;

before(async () => {
  if (out) await mkdir(out, { recursive: true });
  for (const fixture of fixtures) {
    data[fixture.file] = JSON.parse(await readFile(new URL('./fixtures/' + fixture.file, import.meta.url)));
  }
  server = await serveDirectory(repo);
  baseUrl = server.url;
  harness = await openBrowser();
  startEngine = harness.version();
});

after(async () => {
  await harness?.close();
  await server?.close();
});

// Runs inside the page. Every missing element or non-finite number is a named Error.
async function measureInPage({ rootSelector, caseId }) {
  const { paddingIntrusions } = await import('/ui/web/test/layout-audit.mjs');
  const missing = what => { throw new Error(caseId + ': missing ' + what); };
  const finite = (name, value) => {
    if (!Number.isFinite(value)) throw new Error(caseId + ': non-finite ' + name);
    return value;
  };
  const round2 = value => Math.round(value * 100) / 100;

  const root = document.querySelector(rootSelector);
  if (!root) missing(rootSelector);
  const card = root.querySelector('.detail');
  if (!card) missing('.detail');
  const foot = card.querySelector('.detail-foot');
  if (!foot) missing('.detail-foot');
  const buttons = [...foot.querySelectorAll('button')];
  if (!buttons.length) missing('footer buttons');
  const buttonRects = buttons.map(button => button.getBoundingClientRect());
  buttonRects.forEach((rect, index) => {
    finite('buttonRect[' + index + '].top', rect.top);
    finite('buttonRect[' + index + '].height', rect.height);
    finite('buttonRect[' + index + '].width', rect.width);
  });

  const cardRect = card.getBoundingClientRect();
  finite('cardRect.right', cardRect.right);

  // Distinct button rows, grouped by rounded top.
  const rows = new Set(buttonRects.map(rect => Math.round(rect.top))).size;
  finite('rows', rows);

  // Status caption line boxes: Range.getClientRects() over its text nodes.
  const caption = foot.querySelector('.t-caption');
  let labelLines = 0;
  const captionCenters = [];
  if (caption) {
    const tops = new Set();
    const walker = document.createTreeWalker(caption, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    let node;
    while ((node = walker.nextNode())) {
      if (!node.nodeValue.trim()) continue;
      range.selectNodeContents(node);
      for (const rect of range.getClientRects()) {
        if (!rect.width || !rect.height) continue;
        tops.add(Math.round(rect.top));
        captionCenters.push((rect.top + rect.bottom) / 2);
      }
    }
    labelLines = tops.size;
  }
  finite('labelLines', labelLines);

  const lastButton = buttonRects[buttonRects.length - 1];
  const lastBtnToCardEdge = cardRect.right - lastButton.right;
  finite('lastBtnToCardEdge', lastBtnToCardEdge);

  // Overflow past the footer content box.
  const footRect = foot.getBoundingClientRect();
  const footStyle = getComputedStyle(foot);
  const paddingLeft = parseFloat(footStyle.paddingLeft);
  const paddingRight = parseFloat(footStyle.paddingRight);
  const paddingBottom = parseFloat(footStyle.paddingBottom);
  finite('paddingLeft', paddingLeft);
  finite('paddingRight', paddingRight);
  finite('paddingBottom', paddingBottom);
  const inner = {
    left: footRect.left + paddingLeft,
    right: footRect.right - paddingRight,
    bottom: footRect.bottom - paddingBottom,
  };
  let footOverflow = 0;
  for (const element of foot.querySelectorAll('*')) {
    const rect = element.getBoundingClientRect();
    footOverflow = Math.max(footOverflow,
      rect.right - inner.right, inner.left - rect.left, rect.bottom - inner.bottom);
  }
  footOverflow = Math.max(0, footOverflow);
  finite('footOverflow', footOverflow);

  // Content-box intrusion of the surrounding scroll container.
  let pageIntrusion = 0;
  for (const finding of paddingIntrusions(root)) {
    if (!finding.container.includes('content-scroll')) continue;
    for (const px of Object.values(finding.edges)) pageIntrusion = Math.max(pageIntrusion, px);
  }
  finite('pageIntrusion', pageIntrusion);

  // Any footer control outside the card horizontally.
  const controls = [...foot.querySelectorAll('button, .btn, [role="button"]')];
  const crossesCardEdge = controls.some(control => {
    const rect = control.getBoundingClientRect();
    return rect.right > cardRect.right + 0.5 || rect.left < cardRect.left - 0.5;
  });

  // The 2.4.2 trailing group.
  const footEndElement = foot.querySelector('.foot-end');
  let footEnd = { present: false };
  if (footEndElement) {
    const centers = [...captionCenters];
    for (const button of footEndElement.querySelectorAll('button')) {
      const rect = button.getBoundingClientRect();
      centers.push((rect.top + rect.bottom) / 2);
    }
    const oneLine = centers.length === 0
      || Math.max(...centers) - Math.min(...centers) <= 2;
    const footEndRect = footEndElement.getBoundingClientRect();
    const ownRow = footEndRect.top - buttonRects[0].top > buttonRects[0].height / 2;
    footEnd = { present: true, oneLine, ownRow };
  }

  return {
    rows,
    labelLines,
    lastBtnToCardEdge,
    footOverflow,
    pageIntrusion,
    crossesCardEdge,
    buttonHeights: buttonRects.map(rect => round2(rect.height)),
    buttonWidths: buttonRects.map(rect => round2(rect.width)),
    footEnd,
  };
}

async function renderedFonts(page) {
  const session = await harness.cdpSession(page);
  try {
    await session.send('DOM.enable');
    await session.send('CSS.enable');
    const { root } = await session.send('DOM.getDocument', { depth: 0 });
    const fontsFor = async selector => {
      const { nodeId } = await session.send('DOM.querySelector', { nodeId: root.nodeId, selector });
      if (!nodeId) return null;
      const { fonts } = await session.send('CSS.getPlatformFontsForNode', { nodeId });
      return fonts.map(font => ({
        family: font.familyName,
        postScriptName: font.postScriptName,
        glyphs: font.glyphCount,
        custom: font.isCustomFont,
      }));
    };
    return {
      caption: await fontsFor('.detail .detail-foot .t-caption'),
      button: await fontsFor('.detail .detail-foot button'),
    };
  } finally {
    await session.detach();
  }
}

async function settle(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(requestAnimationFrame);
  });
}

function cropName(kase, suffix) {
  return `footer-${kase.page}-${kase.theme}-${kase.lang}-${kase.scale}-${suffix}.png`;
}

function wantsCrop(kase) {
  if (!out || kase.synthetic_stress) return false;
  if (kase.scale !== 1.75 && kase.scale !== 2) return false;
  return kase.page === 'profiles' ? true : kase.theme === 'light';
}

const crops = [];

async function renderProduction(page, kase) {
  const fixture = data[kase.fixture.file];
  await page.goto(baseUrl + '/ui/web/src/host.html');
  await page.evaluate(async ({ fixture, theme, lang }) => {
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
    if (lang === 'pseudo') kit.pseudo(root);
  }, { fixture, theme: kase.theme, lang: kase.lang });
  if (kase.stress) await page.addStyleTag({ content: `.detail-foot{letter-spacing:${kase.stress}em}` });
  await settle(page);
  const metrics = await page.evaluate(measureInPage, { rootSelector: '#surface', caseId: kase.id });
  const fonts = await renderedFonts(page);
  if (wantsCrop(kase)) {
    const name = cropName(kase, 'prod');
    await page.locator('#surface .detail .detail-foot').screenshot({ path: resolve(out, name) });
    crops.push(name);
  }
  return { ...metrics, fonts };
}

async function renderKit(page, kase, version) {
  const query = ['page=' + kase.page, 'theme=' + kase.theme];
  if (kase.lang === 'zh') query.push('lang=zh');
  if (kase.lang === 'pseudo') query.push('pseudo=1');
  await page.goto(baseUrl + `/design/${version}/src/screens/screen.html?` + query.join('&'));
  if (kase.stress) await page.addStyleTag({ content: `.detail-foot{letter-spacing:${kase.stress}em}` });
  await settle(page);
  const metrics = await page.evaluate(measureInPage, { rootSelector: '.artboard', caseId: kase.id });
  const fonts = await renderedFonts(page);
  if (version === 'po-2.4.1' && wantsCrop(kase)) {
    const name = cropName(kase, 'kit241');
    await page.locator('.artboard .detail .detail-foot').screenshot({ path: resolve(out, name) });
    crops.push(name);
  }
  return { ...metrics, fonts };
}

const close = (a, b) => Math.abs(a - b) <= TOLERANCE;

test('production detail footers match Kit 2.4.2 and the required results', async () => {
  const failures = [];
  const failedCases = new Set();
  const rows = [];
  const fail = (caseId, message) => {
    failedCases.add(caseId);
    failures.push(caseId + ': ' + message);
  };

  const compare = (caseId, label, left, right, keys) => {
    for (const key of keys) {
      const a = left[key];
      const b = right[key];
      if (Array.isArray(a) || Array.isArray(b)) {
        if (!Array.isArray(a) || !Array.isArray(b)) {
          fail(caseId, `${label}: ${key} is not an array on both renders`);
          continue;
        }
        if (a.length !== b.length) {
          fail(caseId, `${label}: ${key} count ${a.length} vs ${b.length}`);
          continue;
        }
        for (let index = 0; index < a.length; index++) {
          if (!close(a[index], b[index])) {
            fail(caseId, `${label}: ${key}[${index}] ${a[index]} vs ${b[index]}`);
          }
        }
      } else if (typeof a === 'number' && typeof b === 'number') {
        if (!close(a, b)) fail(caseId, `${label}: ${key} ${a} vs ${b}`);
      } else if (a !== b) {
        fail(caseId, `${label}: ${key} ${a} vs ${b}`);
      }
    }
  };

  const measured = ['rows', 'labelLines', 'lastBtnToCardEdge', 'buttonHeights', 'buttonWidths'];
  const everyMetric = [...measured, 'footOverflow', 'pageIntrusion', 'crossesCardEdge'];

  for (const scale of scales) {
    const page = await harness.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: scale });
    for (const kase of cases.filter(entry => entry.scale === scale)) {
      const record = { case: kase.id, fixture: kase.fixture.file, page: kase.page,
        theme: kase.theme, lang: kase.lang, scale: kase.scale,
        stress_letter_spacing_em: kase.stress ?? 0, synthetic_stress: kase.synthetic_stress };
      const renders = {};
      const loaders = [
        ['production', () => renderProduction(page, kase)],
        ['kit_2_4_2', () => renderKit(page, kase, 'po-2.4.2')],
        ['kit_2_4_1', () => renderKit(page, kase, 'po-2.4.1')],
      ];
      for (const [label, load] of loaders) {
        try {
          renders[label] = await load();
        } catch (error) {
          renders[label] = null;
          fail(kase.id, `${label}: ${error.message}`);
        }
        record[label] = renders[label];
      }
      rows.push(record);

      const production = renders.production;
      const kit242 = renders.kit_2_4_2;
      const kit241 = renders.kit_2_4_1;

      // All renders: footer overflow and card-edge crossing. (K1 is the "before"
      // reference only; the 2.4.1 footer overflowed the padding by design defect.)
      for (const [label, render] of [['production', production], ['kit 2.4.2', kit242]]) {
        if (!render) continue;
        if (!(render.footOverflow <= TOLERANCE)) {
          fail(kase.id, `${label}: footOverflow ${render.footOverflow} px`);
        }
        if (render.crossesCardEdge) fail(kase.id, `${label}: a footer control crosses the card edge`);
      }

      if (production) {
        if (!(production.pageIntrusion <= TOLERANCE)) {
          fail(kase.id, `production: pageIntrusion ${production.pageIntrusion} px`);
        }
        for (const [index, height] of production.buttonHeights.entries()) {
          if (Math.abs(height - BUTTON_HEIGHT) > TOLERANCE) {
            fail(kase.id, `production: button ${index} height ${height} px, expected ${BUTTON_HEIGHT}`);
          }
        }
      }

      // Production vs Kit 2.4.2, same engine.
      if (production && kit242) compare(kase.id, 'production vs kit 2.4.2', production, kit242, measured);

      if (kase.page === 'profiles' && production) {
        if (kase.lang === 'en') {
          if (production.rows !== 1) fail(kase.id, `production: rows ${production.rows}, expected 1`);
          if (production.labelLines !== 2) fail(kase.id, `production: labelLines ${production.labelLines}, expected 2`);
          if (Math.abs(production.lastBtnToCardEdge - SAVE_EDGE) > TOLERANCE) {
            fail(kase.id, `production: Save edge ${production.lastBtnToCardEdge} px, expected ${SAVE_EDGE}`);
          }
          if (kit241) compare(kase.id, 'production vs kit 2.4.1', production, kit241, everyMetric);
        }
        if (kase.lang === 'zh') {
          if (production.rows !== 1) fail(kase.id, `production: rows ${production.rows}, expected 1`);
          if (production.labelLines !== 1) fail(kase.id, `production: labelLines ${production.labelLines}, expected 1`);
          if (Math.abs(production.lastBtnToCardEdge - SAVE_EDGE) > TOLERANCE) {
            fail(kase.id, `production: Save edge ${production.lastBtnToCardEdge} px, expected ${SAVE_EDGE}`);
          }
          if (kit241) compare(kase.id, 'production vs kit 2.4.1', production, kit241, everyMetric);
        }
        if (kase.lang === 'pseudo') {
          for (const [label, render] of [['production', production], ['kit 2.4.2', kit242]]) {
            if (!render) continue;
            if (render.rows !== 2) fail(kase.id, `${label}: rows ${render.rows}, expected 2`);
            if (!render.footEnd.present) fail(kase.id, `${label}: missing .foot-end`);
            else {
              if (!render.footEnd.oneLine) fail(kase.id, `${label}: .foot-end is not on one line`);
              if (!render.footEnd.ownRow) fail(kase.id, `${label}: .foot-end is not on its own row`);
            }
            if (Math.abs(render.lastBtnToCardEdge - SAVE_EDGE) > TOLERANCE) {
              fail(kase.id, `${label}: Save edge ${render.lastBtnToCardEdge} px, expected ${SAVE_EDGE}`);
            }
            if (render.crossesCardEdge) fail(kase.id, `${label}: a footer control crosses the card edge`);
          }
        }
      }

      if ((kase.page === 'providers' || kase.page === 'memory') && production) {
        if (production.rows !== 1) fail(kase.id, `production: rows ${production.rows}, expected 1`);
        if (kit241) compare(kase.id, 'production vs kit 2.4.1', production, kit241, everyMetric);
      }
    }
    await harness.closePage(page);
  }

  const endEngine = harness.version();
  if (endEngine !== startEngine) {
    failures.push(`engine: changed during the run from ${startEngine} to ${endEngine}`);
  }
  const passed = cases.length - failedCases.size;

  const summary = {};
  for (const row of rows) {
    const production = row.production;
    if (!production) continue;
    const key = row.page + '/' + row.lang;
    const entry = summary[key] ??= { rows: new Set(), labelLines: new Set(),
      saveEdgePx: { min: Infinity, max: -Infinity } };
    entry.rows.add(production.rows);
    entry.labelLines.add(production.labelLines);
    entry.saveEdgePx.min = Math.min(entry.saveEdgePx.min, production.lastBtnToCardEdge);
    entry.saveEdgePx.max = Math.max(entry.saveEdgePx.max, production.lastBtnToCardEdge);
  }
  const printable = Object.fromEntries(Object.entries(summary).map(([key, entry]) => [key, {
    rows: [...entry.rows].sort(),
    labelLines: [...entry.labelLines].sort(),
    saveEdgePx: entry.saveEdgePx,
  }]));

  if (out) {
    await writeFile(resolve(out, 'footer-regression.json'), JSON.stringify({
      runtime: harness.info,
      engine: startEngine,
      engineAtEnd: endEngine,
      cases: cases.length,
      passed,
      failures,
      rows,
      crops,
    }, null, 2) + '\n');
  }

  console.log('footer regression: ' + passed + '/' + cases.length + ' passed, engine ' + startEngine);
  console.log('footer regression summary (production, per page × lang):');
  console.log(JSON.stringify(printable, null, 2));

  assert.equal(cases.length, 153, 'The footer matrix must have 153 cases');
  assert.equal(rows.length, 153, 'Every footer case must be measured');
  assert.deepEqual(failures, [], 'Footer regression failures');
  assert.equal(endEngine, startEngine, 'The run engine must not change');
});
