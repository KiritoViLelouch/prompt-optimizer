# M2-06: padding-audit visible-area correction (proposal, not approved)

**Owner:** the Design Director. **Prepared:** 2026-12-10, revision 2. **Status: PROPOSED.**

This is test tooling only, and **separate from DR-2.4.2**:
- It is not part of the 2.4.2 handoff, and it must not be bundled into its commits.
- Codex implements it only after the owner authorises it separately, as its own commit with its own report.
- Until then, M2-06 stays **unresolved**. On Windows it is reported as W10 UNRESOLVED (`HANDOFF-2.4.2.md` V7).

## Finding

**Where:** `ui/web/test/layout-audit.mjs` → `paddingIntrusions()` (lines 19–51 at `a57c715`).

**What it does:**
- It compares every non-empty descendant `getClientRects()` box with the audited container's content box, at 0.5 px tolerance.
- The containers are `.content-scroll`, `.float.plate` and `.float .plate`.
- It **does not consider clipping ancestors**: no overflow, containment or clip-path handling. Local Codex confirmed this on 2026-12-10.

**The false positive:**
- In `result-detail-filtered.json`, inline `code.i` chips sit inside line-clamped text blocks.
- Those blocks use `display: -webkit-box; -webkit-line-clamp: 3|2; overflow: hidden` (kit `src/js/pages3.js` lines 73–74; `.rc .txt` in `components.css` line 489).
- The audit reports the chips' **layout** boxes below the plate: 18 px in EN, up to 36 px in pseudo-locale.
- The 2.4.1 Linux evidence has **30** findings: 3 themes × EN and pseudo × 5 scales. ZH produces none. The 2.4 control shows the same finding.

**What the user sees:**
- Nothing: the clamp hides the chips.
- The PR #24 review measured, in WebView2 158, the layout box intersected with every clipping ancestor. It found **0 px** of visible intrusion.
- That review tool was not committed, so the per-case figures are **not in the repository**. Self-test S5 below re-measures them on Windows and makes them evidence.

## Proposed correction

In `paddingIntrusions()`, for each descendant rect:

1. **Clip it.** Walk from the element's parent up to, but not including, the audited container. Intersect the rect with the **padding box** of every ancestor that clips:
   - computed `overflow-x` or `overflow-y` is not `visible`; or
   - `contain` includes `paint`; or
   - `clip-path` is not `none`. Use the border box, the conservative choice.
2. **Measure only what's visible.**
   - An empty intersection means the content is hidden, so it is **not** an intrusion.
   - A non-empty intersection is measured against the content box with the **unchanged 0.5 px tolerance**.
3. **Keep the raw data.**
   - Return the raw layout-box findings as `hiddenByClip`, each naming its clipping ancestor.
   - They are kept in the evidence, never dropped. They don't fail the check.
4. **Change nothing else:**
   - the containers;
   - the tolerance;
   - the matrix;
   - the strictness for visible content;
   - the assertion `assert.deepEqual(padding, [])`.

There is **no allow-list, exception or filter by fixture, element or pattern**. The only change is that hidden content no longer counts as visible.

## Required self-tests (same run, same engine)

| # | Control | Expected |
|---|---|---|
| S1 | **Existing positive control:** the frozen 2.4 Providers pseudo page (`verification.test.mjs:176`) | Still detected. The visible intrusion of `div.detail` equals the uncorrected audit's value in the same engine (±0.5 px), and is recorded. References: **41.609 px** on Linux Chromium 156 (`evidence/m2-2.4.1/padding-self-test.json`) and **30.7 px** on WebView2 158 (`reviews/pr24/overflow-webview2.json`). The value depends on the engine, so neither is hard-coded. |
| S2 | Synthetic: a child inside an `overflow: hidden` wrapper that sits inside the content box, with the child pushed 40 px past the content edge | No visible intrusion. One `hiddenByClip` entry naming the wrapper. |
| S3 | Synthetic: as S2, but the wrapper itself extends 12 px past the content edge | Visible intrusion of exactly 12 px (±0.5) |
| S4 | Synthetic: an unclipped child 6 px past the content edge | 6 px intrusion (strict behaviour unchanged) |
| S5 | `result-detail-filtered.json`, every theme × EN, ZH and pseudo × 5 scales (45 cases) | 0 visible intrusions. Every former finding appears in `hiddenByClip`, with per-case figures recorded. |
| S6 | Full production matrix, before and after | No visible finding disappears except those in S5. Every change is listed. |

## Acceptance and scope

- **Where it runs:** on Windows, attached to the Design Director's persistent WebView2 host (`HANDOFF-2.4.2.md` §4.2). Local Codex implements it; the Design Director reviews it.
- **What it resolves:** only M2-06, as "Resolved: audit-tooling false positive". Nothing in the kit, the CSS, the surfaces, the fixtures or the thresholds changes.
- **Files:**
  - `ui/web/test/layout-audit.mjs`;
  - a self-test block in `ui/web/test/verification.test.mjs`;
  - `docs/ui-2.4/DEVIATIONS.md`;
  - evidence JSON.
- **Suggested delegation:** level L2 (`gpt-6.2-sol`, medium). Escalate to L3 if WebView2's clipping geometry behaves unexpectedly.
