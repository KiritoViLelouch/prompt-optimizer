// Renders artboards to PNG via headless Microsoft Edge + Chrome DevTools Protocol (no npm deps; Node ≥ 22).
// Each page's `.artboard` element is measured, so artboards size themselves.
// Usage: node scripts/render.mjs [batch1|batch2|qa|all] [--scale 2] [--only substring] [--audit] [--pseudo]
//   --audit   add ?audit=1 and print clipped / spilled product-UI elements per artboard (also renders/qa/audit.json)
//   --pseudo  add ?pseudo=1 (pseudo-locale, ~30 % longer strings); outputs go to renders/qa/
//   --dump-html  also write renders/golden-html/<board>.html (the artboard's exact markup)
//   qa        the review-3 QA set: key boards in pseudo-locale and at 175 % device scale, audited
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync, rmSync, mkdtempSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { basename, dirname, join } from 'node:path';
import { tmpdir } from 'node:os';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const which = args.find(a => !a.startsWith('--')) || 'batch2';
const scale = Number(args[args.indexOf('--scale') + 1]) || (args.includes('--scale') ? 2 : 2);
const only = args.includes('--only') ? args[args.indexOf('--only') + 1] : null;
const AUDIT = args.includes('--audit'), PSEUDO = args.includes('--pseudo'), DUMP = args.includes('--dump-html');
const auditLog = [];
const EDGE = process.env.EDGE || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const T = ['dark', 'light', 'glass'];

const jobs = [];
const add = (batch, file, query, out, width, dsf) => jobs.push({ batch, url: pathToFileURL(join(root, file)).href + '?' + query + (AUDIT && !query.includes('audit=1') ? '&audit=1' : '') + (PSEUDO && !query.includes('pseudo=1') ? '&pseudo=1' : ''), out: join(root, 'renders', PSEUDO && batch !== 'qa' ? 'qa' : batch, out + (PSEUDO && batch !== 'qa' ? '-pseudo' : '') + '.png'), width, dsf });
// ---- batch 1 ----
for (const th of T) add('batch1', 'src/boards/board.html', `theme=${th}`, `B1-board-${th}`, 1920);
for (const p of ['general', 'appearance']) for (const th of T) add('batch1', 'src/screens/screen.html', `page=${p}&theme=${th}`, `B1-${p}-${th}`, 1200);
for (const th of T) add('batch1', 'src/screens/floating.html', `theme=${th}`, `B1-floating-${th}`, 1600);
add('batch1', 'src/screens/screen.html', 'page=general&theme=glass&lang=zh', 'B1-general-glass-zh', 1200);
// ---- batch 2 ----
const settings = ['general', 'shortcuts', 'voice', 'providers', 'models', 'profiles', 'language', 'memory', 'memory-examples', 'privacy'];
settings.forEach((p, i) => { for (const th of T) add('batch2', 'src/screens/screen.html', `page=${p}&theme=${th}`, `B2-${String(i + 1).padStart(2, '0')}-${p}-${th}`, 1200); });
const views = ['flow', 'results', 'compare', 'refine', 'guard', 'voice', 'privacy-states', 'proposals', 'system'];
views.forEach((v, i) => { for (const th of T) add('batch2', 'src/screens/optimize.html', `view=${v}&theme=${th}`, `B2-${String(i + 11).padStart(2, '0')}-${v}-${th}`, 1600); });
for (const [p, q] of [['providers', 'page=providers'], ['memory', 'page=memory'], ['shortcuts', 'page=shortcuts']]) add('batch2', 'src/screens/screen.html', `${q}&theme=glass&lang=zh`, `B2-zh-${p}-glass`, 1200);
add('batch2', 'src/screens/optimize.html', 'view=compare&theme=dark&lang=zh', 'B2-zh-compare-dark', 1600);
for (const th of T) add('batch2', 'src/screens/optimize.html', `view=system&theme=${th}&lang=zh`, `B2-zh-system-${th}`, 1600);
// ---- batch 2.5 (coverage pass) ----
for (const th of T) add('batch25', 'src/screens/screen.html', `page=history&theme=${th}`, `B25-01-history-${th}`, 1200);
for (const [i, v] of [[2, 'states'], [3, 'onboarding']]) for (const th of T) add('batch25', 'src/screens/optimize.html', `view=${v}&theme=${th}`, `B25-0${i}-${v}-${th}`, 1600);
add('batch25', 'src/screens/screen.html', 'page=history&theme=glass&lang=zh', 'B25-zh-history-glass', 1200);
add('batch25', 'src/screens/screen.html', 'page=shortcuts&theme=dark', 'B25-04-shortcuts-final-dark', 1200);
for (const [v, th] of [['states', 'dark'], ['onboarding', 'light']]) add('batch25', 'src/screens/optimize.html', `view=${v}&theme=${th}&lang=zh`, `B25-zh-${v}-${th}`, 1600);
// ---- QA (review 3): pseudo-locale + audit on the surfaces the acceptance run found clipping on; one 175 % set ----
for (const [v, th] of [['system', 'dark'], ['proposals', 'light'], ['refine', 'light'], ['results', 'glass'], ['flow', 'dark']])
  add('qa', 'src/screens/optimize.html', `view=${v}&theme=${th}&pseudo=1&audit=1`, `QA-pseudo-${v}-${th}`, 1600);
for (const [v, th] of [['states', 'glass'], ['onboarding', 'dark']]) add('qa', 'src/screens/optimize.html', `view=${v}&theme=${th}&pseudo=1&audit=1`, `QA-pseudo-${v}-${th}`, 1600);
add('qa', 'src/screens/screen.html', 'page=history&theme=dark&pseudo=1&audit=1', 'QA-pseudo-history-dark', 1200);
for (const p of ['general', 'providers', 'profiles', 'shortcuts']) add('qa', 'src/screens/screen.html', `page=${p}&theme=light&pseudo=1&audit=1`, `QA-pseudo-${p}-light`, 1200);
for (const th of T) add('qa', 'src/screens/optimize.html', `view=system&theme=${th}&audit=1`, `QA-175-system-${th}`, 1600, 1.75);

const selected = jobs.filter(j => (which === 'all' || j.batch === which) && (!only || j.out.includes(only)));

const port = 9300 + Math.floor(Math.random() * 500);
const prof = mkdtempSync(join(tmpdir(), 'po-edge-'));
const edge = spawn(EDGE, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, '--no-first-run', '--hide-scrollbars', '--allow-file-access-from-files', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));

let target;
for (let i = 0; i < 60 && !target; i++) { try { const l = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); target = l.find(x => x.type === 'page'); } catch { } if (!target) await sleep(250); }
if (!target) { console.error('Edge did not start'); process.exit(1); }
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r, { once: true }));
let id = 0; const pending = new Map(); const waiters = [];
ws.addEventListener('message', ev => { const m = JSON.parse(ev.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } else if (m.method) waiters.filter(w => w.method === m.method).forEach(w => { w.resolve(m); waiters.splice(waiters.indexOf(w), 1); }); });
const send = (method, params = {}) => new Promise(res => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
const once = method => new Promise(resolve => waiters.push({ method, resolve }));
await send('Page.enable');

let ok = 0;
for (const j of selected) {
  mkdirSync(dirname(j.out), { recursive: true });
  await send('Emulation.setDeviceMetricsOverride', { width: j.width, height: 900, deviceScaleFactor: j.dsf || scale, mobile: false });
  const loaded = once('Page.loadEventFired');
  await send('Page.navigate', { url: j.url });
  await loaded; await sleep(350);
  const r = await send('Runtime.evaluate', { expression: `(async()=>{await document.fonts.ready; const a=document.querySelector('.artboard').getBoundingClientRect(); return JSON.stringify({w:Math.ceil(a.width),h:Math.ceil(a.height)})})()`, awaitPromise: true, returnByValue: true });
  if (!r.result || !r.result.result || typeof r.result.result.value !== 'string') { console.log(`ERR ${j.out.slice(root.length + 1)} — no .artboard (page missing or script error)`); continue; }
  const { w, h } = JSON.parse(r.result.result.value);
  if (DUMP && j.batch !== 'qa') {   // golden HTML: exact builder output per board, font-independent parity target for the production UI
    const hres = await send('Runtime.evaluate', { expression: "document.querySelector('.artboard').outerHTML", returnByValue: true });
    const gdir = join(root, 'renders', 'golden-html'); mkdirSync(gdir, { recursive: true });
    writeFileSync(join(gdir, basename(j.out).replace(/\.png$/, '.html')), hres.result.result.value);
  }
  if (j.url.includes('audit=1')) {
    const a = await send('Runtime.evaluate', { expression: 'JSON.stringify(window.__audit || null)', returnByValue: true });
    const res = JSON.parse(a.result.result.value || 'null');
    if (res) { auditLog.push({ out: j.out.slice(root.length + 1), ...res });
      console.log(`    audit: ${res.clipped.length} clipped · ${res.spilled.length} spilled · ${res.truncated} intentionally truncated` + (res.expected.length ? ` · ${res.expected.length} expected in “2.2 today” demos` : ''));
      [...res.clipped, ...res.spilled].slice(0, 12).forEach(x => console.log('      ✗ ' + x)); }
  }
  await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: j.dsf || scale, mobile: false });
  await sleep(250);
  const shot = await send('Page.captureScreenshot', { format: 'png', clip: { x: 0, y: 0, width: w, height: h, scale: 1 } });
  writeFileSync(j.out, Buffer.from(shot.result.data, 'base64')); ok++;
  console.log(`ok  ${w}×${h}  ${j.out.slice(root.length + 1)}`);
}
ws.close(); edge.kill(); await sleep(300); try { rmSync(prof, { recursive: true, force: true }); } catch { }
if (auditLog.length) { mkdirSync(join(root, 'renders', 'qa'), { recursive: true }); writeFileSync(join(root, 'renders', 'qa', 'audit.json'), JSON.stringify(auditLog, null, 2)); }
console.log(`${ok}/${selected.length} rendered at ${scale}×`);
