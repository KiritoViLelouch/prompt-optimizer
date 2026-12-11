import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

const repo = fileURLToPath(new URL('../../../', import.meta.url));
const kit = resolve(repo, 'design/po-2.4.2');
const out = process.env.PO_WEB_EVIDENCE && resolve(process.env.PO_WEB_EVIDENCE);
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const commit = () => execFileSync('git', ['rev-parse', 'HEAD'], { cwd: repo, encoding: 'utf8' }).trim();

const approved = {
  'tokens.css': '87eeb0953f1e3c8100a48d511413477b1dcf29f8cc0bdd90d48341563971d9dc',
  'components.css': 'd2554380b735af0bcbb528352cc440e22e8561f6208c7bd537f17286e17af0d1',
};

async function evidence(name, payload) {
  if (!out) return;
  await mkdir(out, { recursive: true });
  await writeFile(resolve(out, name), JSON.stringify({
    commit: commit(), platform: process.platform, ...payload,
  }, null, 2) + '\n');
}

test('CSS digests match the frozen kit', async () => {
  const hashes = {};
  for (const [file, digest] of Object.entries(approved)) {
    const actual = sha(await readFile(new URL('../src/css/' + file, import.meta.url)));
    const frozen = sha(await readFile(resolve(kit, 'src/css', file)));
    assert.equal(actual, frozen, file + ': working copy must match design/po-2.4.2/src/css/' + file);
    assert.equal(actual, digest, file + ': working copy must match the approved digest');
    hashes[file] = actual;
  }
  await evidence('css.json', { hashes });
});

const OPEN = '<div class="detail-foot">';
const GROUP_OPEN = '<span class="foot-end">';
const DIV_CLOSE = '</div>';
const SPAN_CLOSE = '</span>';

function detailFooters(source) {
  const blocks = [];
  let from = 0;
  while ((from = source.indexOf(OPEN, from)) !== -1) {
    const close = source.indexOf(DIV_CLOSE, from + OPEN.length);
    assert.notEqual(close, -1, 'Unclosed detail-foot block at offset ' + from);
    blocks.push(source.slice(from, close + DIV_CLOSE.length));
    from = close + DIV_CLOSE.length;
  }
  return blocks;
}

function spanEnd(html, start) {
  const tag = /<\/?span\b[^>]*>/g;
  tag.lastIndex = start;
  let depth = 0;
  let match;
  while ((match = tag.exec(html))) {
    depth += match[0].startsWith('</') ? -1 : 1;
    if (depth === 0) return match.index + match[0].length;
    assert.ok(depth > 0, 'Unbalanced span starting at offset ' + start);
  }
  assert.fail('Unclosed span starting at offset ' + start);
}

function labelOf(html) {
  const match = html.match(/\$\{t\('([^']+)'/);
  assert.ok(match, 'Cannot read a button or caption label near: ' + html.slice(0, 160));
  return match[1];
}

function buttonsIn(html) {
  return [...html.matchAll(/<button\b([^>]*)>([\s\S]*?)<\/button>/g)].map(match => ({
    attrs: match[1],
    label: labelOf(match[2]),
  }));
}

function topLevelElements(html) {
  const elements = [];
  const tag = /<\/?([a-z][a-z0-9-]*)\b[^>]*>/gi;
  let depth = 0;
  let start = -1;
  let match;
  while ((match = tag.exec(html))) {
    if (match[0].startsWith('</')) {
      depth--;
      if (depth === 0) {
        elements.push(html.slice(start, match.index + match[0].length));
        start = -1;
      }
    } else {
      if (depth === 0) start = match.index;
      depth++;
    }
  }
  return elements;
}

function itemsIn(html) {
  return topLevelElements(html).map(element => {
    const opening = element.slice(0, element.indexOf('>') + 1);
    const className = opening.match(/class="([^"]*)"/)?.[1] ?? '';
    const kind = element.startsWith('<button')
      ? 'button'
      : className.split(/\s+/).includes('t-caption') ? 'caption' : 'span';
    return { kind, label: labelOf(element), className, html: element };
  });
}

const expectedFooters = {
  Providers: {
    before: ['Remove provider'],
    group: [{ kind: 'caption', label: 'Changes save automatically' }],
  },
  'Prompt Profiles': {
    before: ['Delete', 'Duplicate'],
    group: [
      { kind: 'caption', label: 'Unsaved changes', includes: '<span class="sdot warn"></span>' },
      { kind: 'button', label: 'Discard' },
      { kind: 'button', label: 'Save', className: 'btn primary sm' },
    ],
  },
  'Memory Center': {
    before: ['Forget'],
    group: [{ kind: 'button', label: 'Edit wording' }, { kind: 'button', label: 'Pause' }],
  },
};

function nameOf(beforeLabels) {
  if (beforeLabels[0] === 'Remove provider') return 'Providers';
  if (beforeLabels[0] === 'Delete') return 'Prompt Profiles';
  if (beforeLabels[0] === 'Forget') return 'Memory Center';
  return null;
}

test('Detail footers group their trailing controls (.foot-end)', async () => {
  const source = await readFile(new URL('../src/kit/pages2.js', import.meta.url), 'utf8');
  const blocks = detailFooters(source);
  assert.equal(blocks.length, 3, 'The built pages2.js must contain exactly three detail-foot blocks');

  const rows = [];
  for (const [index, block] of blocks.entries()) {
    const position = 'detail-foot block ' + (index + 1);
    assert.ok(!/class="[^"]*\bgrow\b/.test(block), position + ': must not contain a "grow" spacer');

    const inner = block.slice(OPEN.length, -DIV_CLOSE.length);
    const groupStart = inner.indexOf(GROUP_OPEN);
    assert.notEqual(groupStart, -1, position + ': is missing the foot-end group');
    assert.equal(inner.indexOf(GROUP_OPEN, groupStart + 1), -1, position + ': has more than one foot-end group');

    const groupEnd = spanEnd(inner, groupStart);
    assert.equal(inner.slice(groupEnd), '', position + ': the foot-end group must be the last child');
    assert.ok(inner.lastIndexOf(SPAN_CLOSE, groupEnd) === groupEnd - SPAN_CLOSE.length, position + ': foot-end group must close with </span>');

    const beforeHtml = inner.slice(0, groupStart);
    const groupHtml = inner.slice(groupStart + GROUP_OPEN.length, groupEnd - SPAN_CLOSE.length);
    const beforeButtons = buttonsIn(beforeHtml);
    const beforeLabels = beforeButtons.map(button => button.label);
    const groupItems = itemsIn(groupHtml);
    const name = nameOf(beforeLabels);
    assert.ok(name, position + ': unknown footer with leading controls ' + JSON.stringify(beforeLabels));

    for (const button of buttonsIn(block)) {
      assert.ok(!/\bdata-act\b/.test(button.attrs), name + ': footer buttons must not carry a data-act attribute');
    }

    const expected = expectedFooters[name];
    assert.deepEqual(beforeLabels, expected.before, name + ': controls before .foot-end must be ' + JSON.stringify(expected.before));
    assert.deepEqual(groupItems.map(item => item.label), expected.group.map(item => item.label),
      name + ': .foot-end contents must be ' + JSON.stringify(expected.group.map(item => item.label)) + ' in order');
    assert.deepEqual(groupItems.map(item => item.kind), expected.group.map(item => item.kind),
      name + ': .foot-end element types must be ' + JSON.stringify(expected.group.map(item => item.kind)));
    for (const [index, expectedItem] of expected.group.entries()) {
      const actual = groupItems[index];
      if (expectedItem.className) {
        assert.equal(actual.className, expectedItem.className, name + ': ' + expectedItem.label + ' must have class exactly "' + expectedItem.className + '"');
      }
      if (expectedItem.includes) {
        assert.ok(actual.html.includes(expectedItem.includes), name + ': ' + expectedItem.label + ' must contain ' + expectedItem.includes);
      }
    }

    rows.push({ name, before: beforeLabels, group: groupItems.map(item => item.label) });
  }

  assert.deepEqual(rows.map(row => row.name), ['Providers', 'Prompt Profiles', 'Memory Center'],
    'The footer order must remain Providers, Prompt Profiles, Memory Center');
  await evidence('footer-markup.json', { footers: rows });
});
