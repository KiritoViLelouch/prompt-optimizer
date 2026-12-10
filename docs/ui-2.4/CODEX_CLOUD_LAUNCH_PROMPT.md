# Codex Cloud: M2 update to Design Kit 2.4.1 (paste as-is)

**Status:** prepared on `handoff/po-2.4.1`. The owner issues it after review.

This supersedes the earlier M2 + M3 launch prompt in this file; that one is in git history at `9897b18`. It also supersedes `design/po-2.4/handoff/CODEX_CLOUD_LAUNCH_PROMPT.md` and its unchanged copy in `design/po-2.4.1/handoff/`. Both kits are frozen.

```
Repository: KiritoViLelouch/prompt-optimizer.
This task updates the existing M2 work in draft PR #24 (branch feat/po-2.4-ui) to Design Kit 2.4.1. M0 and M3 are done. Do not redo M0, do not rebuild or extend M3, and do not start M4.

Setup:
1. Check out feat/po-2.4-ui at its current head. It was 0a87cf1 when this was written. If it has moved, list the new commits in your report.
2. Merge the head of origin/handoff/po-2.4.1 into it with a normal merge commit. No rebase, no squash, no force-push. Check that the merged history contains commit 2808095 and that docs/ui-2.4/HANDOFF-2.4.1.md exists.
3. From the repository root, run sha256sum -c design/po-2.4.1/handoff/MANIFEST.sha256 (expect 295 OK) and sha256sum -c design/po-2.4/handoff/MANIFEST.sha256 (expect 286 OK). If a check fails or the merge conflicts, stop and report. Do not resolve anything by guessing.

Read, completely and in this order, before changing anything:
1. docs/ui-2.4/IMPLEMENTATION-STATUS.md: current state, scope and rules. It wins where documents differ.
2. docs/ui-2.4/HANDOFF-2.4.1.md: the tasks for this update (U1 to U8) and their acceptance criteria.
3. design/po-2.4.1/CHANGELOG.md and design/po-2.4.1/docs/13-revision-2.4.1.md: what 2.4.1 changes and the approved decisions D1 to D7.
4. docs/ui-2.4/reviews/PR24-DESIGN-REVIEW.md: the review findings behind them.
The Design Kit in design/po-2.4.1/ is the visual authority. It and design/po-2.4/ are frozen. Do not make design decisions. If the kit and the documents don't answer a question, stop and ask.

Do U1 to U7 of HANDOFF-2.4.1.md as one commit series on feat/po-2.4-ui:
- U1: point ui/web at design/po-2.4.1 (build script, tests and the new components.css digest). The builders arrive by mechanical conversion only.
- U2: the T1 rule. Gate A: Storybook equals the kit page in the same engine, exact, 90/90. Gate B: the golden HTML with only the measured-property normalisation in docs/ui-2.4/tools/t1-normalize.js, 90/90. Never regenerate or edit golden HTML, and never add normalisation beyond that table.
- U3: the Appearance preview Inline Dot. Apply the kit's caret rule in the surface layer and test it explicitly.
- U4: the padding-intrusion audit, with its self-test against the 2.4 Providers pseudo-locale page.
- U5: re-verify M2-01 and M2-02, then update DEVIATIONS.md.
- U6: measure the capsule width and right margin on your platform. If a platform-specific margin is under 16 px, record it as M2-01-L and change nothing.
- U7: commit the JSON evidence under docs/ui-2.4/evidence/ and replace the /workspace/scratch links.
U8: leave M3, the M2-04 toast copy (its wording change is deferred), Qt, Tk, Replace, Dot-first and AOI unchanged. ui_backend stays "qt".

Hard rules:
- Push only feat/po-2.4-ui; PR #24 stays a draft and is never merged. Never push to main, integrate/po-2.4-baseline, handoff/po-2.4.1, feat/prompt-optimizer-2.2, fix/aoi-2.3f-real-world-learning, feat/dot-first-ui, design/po-2.4-kit or design/po-2.4.1-kit. No force-push, tags, releases, deploys or packages.
- Never edit design/po-2.4/ or design/po-2.4.1/.
- No desktop glass in the page. Liquid Glass fails closed in M4 (D3). Nothing in M2 or M3 may assume native material is present.
- T2 stays strict and NOT RUN (tooling). Never claim visual fidelity, glass or native behaviour from Linux screenshots.
- Run the full suite with QT_QPA_PLATFORM=offscreen PYTHONUTF8=1, plus the ui/web tests. The baseline is the result reported in M3-REPORT.md at 0a87cf1. Report any difference, and never weaken a test.
- No real network or model calls. Fixture text only. Never print or log clipboard contents, prompts, keys or provider responses.
- No automatic paste retries. Keep the lost-paste issue open.

Report in the work order §14 format:
- the merge SHA and the update SHAs;
- per-task evidence with repository links;
- test results against the baseline;
- the U6 measurements;
- NOT RUN items with reasons;
- deviation log changes;
- open questions.
```
