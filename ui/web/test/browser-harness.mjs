// Shared browser harness for the web test suites.
//
// PO_CDP_ENDPOINT set: attach to a WebView2 host over CDP (acceptance). WebView2
// creates no new targets, so one page is reused and reset between tests.
// PO_CDP_ENDPOINT unset: launch Chromium for debugging only (not acceptance).
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { release } from 'node:os';
import { extname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const require = createRequire(import.meta.url);
const repo = fileURLToPath(new URL('../../../', import.meta.url));
const kit = resolve(repo, 'design/po-2.4.2');
const playwright = '1.61.1';

const approved = {
  'tokens.css': '87eeb0953f1e3c8100a48d511413477b1dcf29f8cc0bdd90d48341563971d9dc',
  'components.css': 'd2554380b735af0bcbb528352cc440e22e8561f6208c7bd537f17286e17af0d1',
};

const sha = bytes => createHash('sha256').update(bytes).digest('hex');

export async function verifyCssDigests() {
  const hashes = {};
  for (const [file, digest] of Object.entries(approved)) {
    const expected = sha(await readFile(resolve(kit, 'src/css', file)));
    const actual = sha(await readFile(new URL('../src/css/' + file, import.meta.url)));
    if (actual !== expected) {
      throw Error(`CSS digest mismatch for ${file}: expected ${expected} actual ${actual}. The browser must not start.`);
    }
    if (actual !== digest) {
      throw Error(`CSS digest mismatch for ${file}: expected ${digest} actual ${actual}. The browser must not start.`);
    }
    hashes[file] = actual;
  }
  return hashes;
}

const mime = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.mjs': 'text/javascript' };

export async function serveDirectory(root, { index } = {}) {
  const base = resolve(root);
  const server = createServer(async (request, response) => {
    let file;
    try {
      let pathname = decodeURIComponent(new URL(request.url, 'http://127.0.0.1').pathname);
      if (pathname === '/' && index) pathname = '/' + index;
      file = resolve(base, '.' + pathname);
    } catch {
      response.writeHead(404).end();
      return;
    }
    if (file !== base && !file.startsWith(base + sep)) {
      response.writeHead(404).end();
      return;
    }
    try {
      const body = await readFile(file);
      response.setHeader('Content-Type', (mime[extname(file)] ?? 'application/octet-stream') + '; charset=utf-8');
      response.end(body);
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise((listening, failed) => {
    server.once('error', failed);
    server.listen(0, '127.0.0.1', listening);
  });
  return {
    url: 'http://127.0.0.1:' + server.address().port,
    close: () => new Promise(closed => server.close(closed)),
  };
}

// playwright-core 1.61.1, Chromium only. Install on the actual in-process Page.
const preparedCaptures = new WeakSet();

export function prepareCapture(page) {
  if (require('playwright-core/package.json').version !== playwright) {
    throw Error('Revalidate the capture hook for this Playwright version');
  }
  const impl = page._connection.toImpl(page);
  const screenshotter = impl.screenshotter;
  if (process.env.PO_CAPTURE_CONTAINMENT === '0' || preparedCaptures.has(screenshotter)) return page;
  const original = screenshotter._screenshot;
  const client = impl.delegate._mainFrameSession._client;
  if (typeof original !== 'function' || original.length !== 6 || typeof client.send !== 'function') {
    throw Error('Unexpected playwright-core 1.61.1 Chromium screenshot path');
  }
  // Screenshotter.screenshotElement rejects a floated element clip that does
  // not fit, then captures its integer clip with captureBeyondViewport: true.
  // WebView2 reports 1440.0001220703125 CSS px at 1.75, which triggers that
  // path even though the surface fits: the host resizes its visual viewport and
  // re-rasterises, so the two recapture PNGs differ. Recheck the integer clip
  // against the CSS visual viewport and keep it contained when it fits.
  screenshotter._screenshot = async function (progress, format, rect, viewportRect, fits, options) {
    if (!fits && rect && !viewportRect && !options.fullPage) {
      const { cssVisualViewport: v } = await progress.race(client.send('Page.getLayoutMetrics'));
      fits = rect.x >= v.pageX && rect.y >= v.pageY &&
        rect.x + rect.width <= v.pageX + v.clientWidth &&
        rect.y + rect.height <= v.pageY + v.clientHeight;
    }
    return original.call(this, progress, format, rect, viewportRect, fits, options);
  };
  preparedCaptures.add(screenshotter);
  return page;
}

const containment = () => process.env.PO_CAPTURE_CONTAINMENT === '0' ? 'disabled' : 'on';

export async function openBrowser() {
  await verifyCssDigests();
  const endpoint = process.env.PO_CDP_ENDPOINT;
  return endpoint ? attach(endpoint) : launch();
}

async function launch() {
  const browser = await chromium.launch({ executablePath: process.env.PO_CHROMIUM || '/usr/bin/chromium' });
  const info = {
    mode: 'launch',
    browser: browser.version(),
    platform: process.platform,
    osRelease: release(),
    rasterization: null,
    gpuCompositing: null,
    renderer: null,
    captureContainment: containment(),
    playwright,
  };
  return {
    mode: 'launch',
    info,
    version: () => browser.version(),
    async newPage(options) {
      return prepareCapture(await browser.newPage(options));
    },
    cdpSession: page => page.context().newCDPSession(page),
    addInitScript: async (page, fn) => page.addInitScript(fn),
    closePage: page => page.close(),
    close: () => browser.close(),
  };
}

function httpOrigin(url) {
  return /^https?:\/\//i.test(url) ? new URL(url).origin : null;
}

const optionNames = new Set(['viewport', 'deviceScaleFactor', 'colorScheme', 'locale']);

function optionsFor(input = {}) {
  for (const key of Object.keys(input)) {
    if (!optionNames.has(key)) throw Error('Unsupported WebView2 page option: ' + key);
  }
  const options = { viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1, colorScheme: 'light', locale: 'en-US' };
  for (const [key, value] of Object.entries(input)) if (value !== undefined) options[key] = value;
  if (options.viewport !== null) {
    const { width, height } = options.viewport;
    if (![width, height].every(n => Number.isInteger(n) && n > 0)) throw Error('Expected a positive integer viewport');
  }
  if (!Number.isFinite(options.deviceScaleFactor) || options.deviceScaleFactor <= 0) {
    throw Error('Expected a positive deviceScaleFactor');
  }
  return options;
}

async function attach(endpoint) {
  if (!/^http:\/\/127\.0\.0\.1:\d{1,5}\/?$/.test(endpoint)) {
    throw Error('PO_CDP_ENDPOINT must be http://127.0.0.1:<port>, got ' + endpoint);
  }
  if (require('playwright-core/package.json').version !== playwright) {
    throw Error('Attach mode requires playwright-core ' + playwright);
  }
  const browser = await chromium.connectOverCDP(endpoint);
  try {
    // WebView2 creates no new targets: exactly one context and one page, reused.
    if (browser.contexts().length !== 1) {
      throw Error('WebView2 must expose exactly one context, found ' + browser.contexts().length);
    }
    const context = browser.contexts()[0];
    if (context.pages().length !== 1) {
      throw Error('WebView2 must expose exactly one page, found ' + context.pages().length);
    }
    const page = context.pages()[0];
    prepareCapture(page);

    const system = await browser.newBrowserCDPSession();
    let gpu;
    try {
      ({ gpu } = await system.send('SystemInfo.getInfo'));
    } finally {
      await system.detach();
    }
    const rasterization = gpu?.featureStatus?.rasterization ?? null;
    const gpuCompositing = gpu?.featureStatus?.gpu_compositing ?? null;
    const renderer = gpu?.auxAttributes?.glRenderer ?? gpu?.devices?.[0]?.deviceString ?? null;
    if (!rasterization || !rasterization.startsWith('enabled')) {
      throw Error('GPU rasterization is required for WebView2 acceptance (rasterization: ' + rasterization + ')');
    }
    if (process.env.PO_EXPECT_ENGINE && browser.version() !== process.env.PO_EXPECT_ENGINE) {
      throw Error('Expected engine ' + process.env.PO_EXPECT_ENGINE + ', CDP reported ' + browser.version());
    }

    const cdp = await context.newCDPSession(page);
    // Device metrics must go through Playwright's own main-frame session. A
    // separate public CDPSession changes DOM metrics but Page.captureScreenshot
    // keeps using the host's physical raster scale.
    const main = page._connection.toImpl(page).delegate._mainFrameSession._client;
    if (typeof main.send !== 'function') throw Error('Pinned Playwright main-frame CDP session is unavailable');

    const scripts = new Set();
    const sessions = new Set();
    const origins = new Set();
    let closed = false;
    const navigate = frame => {
      const origin = httpOrigin(frame.url());
      if (origin) origins.add(origin);
    };
    page.on('framenavigated', navigate);

    const reset = async () => {
      for (const script of [...scripts]) await script.dispose();
      for (const session of [...sessions]) await session.detach();
      // Session storage belongs to this tab. CDP origin data removal alone does
      // not promise to clear it. Reach earlier origins on offline documents.
      const cleared = new Set();
      for (const frame of page.frames()) {
        const origin = httpOrigin(frame.url());
        if (!origin || cleared.has(origin)) continue;
        await frame.evaluate(() => { sessionStorage.clear(); window.name = ''; });
        cleared.add(origin);
      }
      for (const origin of origins) {
        if (cleared.has(origin)) continue;
        const resetUrl = origin + '/.po-harness-clear-session';
        const fulfill = route => route.fulfill({ contentType: 'text/html', body: '<!doctype html>' });
        await page.route(resetUrl, fulfill);
        try {
          await page.goto(resetUrl);
          await page.evaluate(() => { sessionStorage.clear(); window.name = ''; });
        } finally {
          await page.unroute(resetUrl, fulfill);
        }
      }
      await page.goto('about:blank');
      for (const origin of origins) await cdp.send('Storage.clearDataForOrigin', { origin, storageTypes: 'all' });
      origins.clear();
      await cdp.send('Network.clearBrowserCookies');
      await cdp.send('Network.clearBrowserCache');
      await cdp.send('Page.resetNavigationHistory');
      await main.send('Emulation.clearDeviceMetricsOverride');
      await cdp.send('Emulation.setEmulatedMedia', { media: '', features: [] });
      await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: false });
      await cdp.send('Emulation.setLocaleOverride', { locale: '' });
      await cdp.send('Emulation.setTimezoneOverride', { timezoneId: '' });
      await cdp.send('Emulation.setUserAgentOverride', { userAgent: '' });
    };

    const applyOptions = async options => {
      if (options.viewport === null) {
        await main.send('Emulation.clearDeviceMetricsOverride');
      } else {
        const { width, height } = options.viewport;
        await main.send('Emulation.setDeviceMetricsOverride', {
          width, height, screenWidth: width, screenHeight: height, mobile: false,
          deviceScaleFactor: options.deviceScaleFactor,
          screenOrientation: { type: 'landscapePrimary', angle: 0 },
        });
      }
      await cdp.send('Emulation.setEmulatedMedia', {
        media: '', features: [{ name: 'prefers-color-scheme', value: options.colorScheme }],
      });
      await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: false });
      await cdp.send('Emulation.setUserAgentOverride', { userAgent: '', acceptLanguage: options.locale });
      await cdp.send('Emulation.setLocaleOverride', { locale: options.locale });
    };

    const info = {
      mode: 'cdp',
      browser: browser.version(),
      platform: process.platform,
      osRelease: release(),
      rasterization,
      gpuCompositing,
      renderer,
      captureContainment: containment(),
      playwright,
    };

    return {
      mode: 'cdp',
      info,
      version: () => browser.version(),
      async newPage(options) {
        if (closed) throw Error('WebView2 harness is closed');
        await reset();
        await applyOptions(optionsFor(options));
        return prepareCapture(page);
      },
      async cdpSession(which) {
        if (closed) throw Error('WebView2 harness is closed');
        const session = await which.context().newCDPSession(which);
        const detach = session.detach.bind(session);
        session.detach = async () => { if (sessions.delete(session)) await detach(); };
        sessions.add(session);
        return session;
      },
      async addInitScript(which, fn) {
        // WebView2 lazily materializes window.chrome.webview. Unless it is read
        // first, the module sees the native bridge after the fixture assigns its
        // mock. Keep the fixture function verbatim; it provides all behaviour.
        const registration = { content: 'void window.chrome?.webview;\n(' + fn.toString() + ')(undefined);' };
        const handle = await which.addInitScript(registration);
        const script = { async dispose() { if (scripts.delete(script)) await handle.dispose(); } };
        scripts.add(script);
        return script;
      },
      async closePage() {
        if (closed) return;
        await reset();
      },
      async close() {
        if (closed) return;
        try {
          await reset();
          await cdp.detach();
        } finally {
          closed = true;
          page.off('framenavigated', navigate);
          // connectOverCDP's browser.close() only disconnects; the host runs on.
          await browser.close();
        }
      },
    };
  } catch (error) {
    await browser.close().catch(() => {});
    throw error;
  }
}
