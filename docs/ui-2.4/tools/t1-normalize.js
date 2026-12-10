// PO 2.4 T1 normalisation (approved 2026-12-10, Design Kit 2.4.1 docs/13 D4).
// Step 1 is the work order §9.2 rule, unchanged. Step 2 removes ONLY the confirmed measured inline numeric
// properties that the kit's own scripts write from layout at render time. Nothing else is normalised.
// Use the same function on both sides of every T1 comparison. Runs in a browser page (needs <template>).
export const MEASURED_INLINE = Object.freeze({
  '.artboard': ['height'],
  '.dot': ['left', 'top'],
  '.ps-cap': ['left', 'top'],
  '.tip': ['left'],
  '.ghost': ['left'],
  '.capsule': ['left'],
  '.anno': ['left', 'width'],
  '.lead-pin': ['left'],
});

export function normalizeT1(html, { measured = true } = {}) {
  const template = document.createElement('template');
  template.innerHTML = html;
  const root = template.content;
  const dropStyle = (item, test) => {
    const style = item.getAttribute('style');
    if (style == null) return;
    const keep = style.split(';').map(entry => entry.trim()).filter(entry => entry && !test(entry));
    item.setAttribute('style', keep.join('; '));
  };
  // Step 1 · work order §9.2 (unchanged)
  for (const item of root.querySelectorAll('.stage-rel .anc, .tip-anc, .stage-rel .result')) {
    dropStyle(item, entry => /^(left|top|right|width|height)\s*:/.test(entry));
  }
  for (const item of root.querySelectorAll('.audit-clip')) {
    item.classList.remove('audit-clip');
    if (!item.className) item.removeAttribute('class');
  }
  // Step 2 · confirmed measured properties only; numeric px values only
  if (measured) {
    for (const [selector, props] of Object.entries(MEASURED_INLINE)) {
      const pattern = new RegExp('^(' + props.join('|') + ')\\s*:\\s*-?\\d+(\\.\\d+)?px$');
      for (const item of root.querySelectorAll(selector)) dropStyle(item, entry => pattern.test(entry));
    }
  }
  return template.innerHTML.replace(/\s+/g, ' ').trim();
}
