import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';
import { chromium } from 'playwright-core';

const dist = fileURLToPath(new URL('../dist/', import.meta.url));

test('the built host renders bridge state and emits intents for its own live surface', async () => {
  const server = createServer(async (request, response) => {
    try {
      const path = request.url === '/' ? '/index.html' : request.url;
      const mime = path.endsWith('.css') ? 'text/css' : path.endsWith('.js') ? 'text/javascript' : 'text/html';
      response.setHeader('Content-Type', mime);
      response.end(await readFile(resolve(dist, '.' + path)));
    } catch {
      response.writeHead(404).end();
    }
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  let browser;
  try {
    browser = await chromium.launch({ executablePath: process.env.PO_CHROMIUM || '/usr/bin/chromium' });
    const page = await browser.newPage();
    await page.addInitScript(() => {
      const listeners = new Map();
      window.intents = [];
      window.chrome.webview = {
        addEventListener: (event, callback) => listeners.set(event, callback),
        postMessage: value => window.intents.push(value),
      };
      window.shell = (method, params) => listeners.get('message')({ data: {
        jsonrpc: '2.0', contract_version: '1.0.0', method, params,
      } });
    });
    await page.goto('http://127.0.0.1:' + server.address().port);
    const model = { original: '<img alt="fixture">', state: 'generating', candidates: [
      { text: '', model: 'fixture', style: 'concise', detail: 'Concise', status: 'waiting' },
    ], can_replace: false, target: 'none', sel: 0 };
    await page.evaluate(model => window.shell('surface.show', { type: 'result', id: 'result-1', view_model: model }), model);
    assert.equal(await page.locator('.original img').count(), 0);
    assert.equal(await page.locator('[data-act="replace"]').isDisabled(), true);
    assert.equal(await page.locator('[data-act="copy"]').isDisabled(), true);
    await page.locator('[data-act="stop"]').click();
    assert.deepEqual(await page.evaluate(() => window.intents.map(x => [x.params.surface_id, x.params.name])),
      [['result-1', 'stop']]);
    await page.evaluate(() => {
      window.shell('theme.set', { theme: 'glass', glass_preset: 'clear', transparency: false, high_contrast: false });
      window.shell('locale.set', { lang: 'zh' });
    });
    assert.equal(await page.locator('html').getAttribute('lang'), 'zh-CN');
    assert.equal(await page.locator('html').getAttribute('data-glass'), null);
    const blur = await page.locator('.result').evaluate(el => getComputedStyle(el).backdropFilter);
    assert.equal(blur, 'none');
    await page.evaluate(() => window.shell('surface.hide', { id: 'result-1' }));
    assert.equal(await page.locator('.result').count(), 0);

    const waitForPreviewAnchor = () => page.waitForFunction(() => {
      const stage = document.querySelector('.preview-stage');
      if (!stage) return false;
      const anchor = stage.getBoundingClientRect();
      const caret = stage.querySelector('.ps-caret').getBoundingClientRect();
      const dot = stage.querySelector('.dot');
      return Math.abs(parseFloat(dot.style.left) - (caret.right - anchor.left + 6)) <= 0.5
        && Math.abs(parseFloat(dot.style.top) - (caret.bottom - anchor.top + 2)) <= 0.5
        && dot.style.zIndex === '4';
    });
    await page.evaluate(() => window.shell('surface.show', {
      type: 'settings', id: 'settings-1', view_model: { page: 'appearance' },
    }));
    await waitForPreviewAnchor();
    await page.evaluate(() => {
      window.shell('theme.set', { theme: 'light', transparency: false, high_contrast: false });
      window.shell('locale.set', { lang: 'en' });
    });
    await waitForPreviewAnchor();
    await page.evaluate(() => {
      document.querySelector('.ps-caret').style.transform = 'translateX(8px)';
      document.fonts.dispatchEvent(new Event('loadingdone'));
    });
    await waitForPreviewAnchor();
    await page.evaluate(() => { document.querySelector('.ps-caret').style.transform = 'translateX(16px)'; });
    await page.setViewportSize({ width: 1300, height: 850 });
    await waitForPreviewAnchor();
  } finally {
    await browser?.close();
    server.close();
  }
});
