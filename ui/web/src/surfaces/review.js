import { action, displayCandidates, fragment, targetOf } from './shared.js';

export function review(kit, model) {
  displayCandidates(kit, model);
  const target = model.target === undefined ? undefined : targetOf(model.target);
  const root = fragment(model.footer_only
    ? `<div class="rwin" style="display:block; width:980px">${kit.reviewFoot(target, false)}</div>`
    : kit.review(model.mode, { target, marks: false }));
  if (model.candidates) {
    const candidate = model.candidates[model.sel ?? 0];
    const body = root.querySelector('.pane:not(.orig) .pane-body');
    if (body) body.textContent = candidate?.text ?? '';
  }
  action(root, '.rwin-foot .copy', 'copy');
  action(root, '.rwin-foot .btn.ghost', 'edit');
  action(root, '[data-act="to-compact"]', 'back_compact');
  action(root, '.winctl .close', 'dismiss');
  action(root, '.rail > button', 'regenerate');
  for (const [index, mode] of ['compare', 'refine', 'guard'].entries()) {
    action(root, `.rwin-head .seg button:nth-child(${index + 1})`, 'review', { mode });
  }
  for (const [index, item] of [...root.querySelectorAll('.rc:not(.orig)')].entries()) {
    item.dataset.act = 'select_candidate';
    item.dataset.args = JSON.stringify({ index });
  }
  return root;
}
