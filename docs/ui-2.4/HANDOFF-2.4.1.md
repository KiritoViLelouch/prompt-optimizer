# PO 2.4: M2 update to Design Kit 2.4.1 (work order addendum)

**Owner:** the Design Director. **Prepared:** 2026-12-10. **Status:** prepared for the owner's review. Codex starts only when the owner issues `CODEX_CLOUD_LAUNCH_PROMPT.md`.

This file says how to bring the **existing** M2 implementation in draft PR #24 (`feat/po-2.4-ui`, head `0a87cf1` when this was written) up to **Design Kit 2.4.1**.
- It is an addendum to `IMPLEMENTATION-STATUS.md`, which still wins where documents differ.
- The decisions it carries are recorded in `design/po-2.4.1/docs/13-revision-2.4.1.md` (D1 to D7).

## 0 · What changes and what doesn't

| Item | State |
|---|---|
| **M2 visual authority** | **`design/po-2.4.1/`** (see "Kit source" below) |
| `design/po-2.4/` | Frozen. It stays as the historical 2.4 reference. Never edit it. |
| M0 | Done. Do not redo, re-merge or rewrite it. |
| M2 | Done in PR #24. **Update it in place** (tasks U1 to U7). Do not rebuild it. |
| M3 | Done in PR #24. **Do not rebuild or extend it** (U8). |
| M4 | **Do not start.** |

**Kit source:** `design/po-2.4.1/` was imported unchanged from branch `design/po-2.4.1-kit` at `1bbcb34`.
- The import commit is `2808095`; its tree equals `1bbcb34:design/po-2.4.1`.
- `design/po-2.4.1/handoff/MANIFEST.sha256` verifies 295/295.
- Never edit, regenerate or replace anything in `design/po-2.4.1/`, including its renders and golden HTML.

**What 2.4.1 changes for M2:**
- `components.css` (new digest);
- the Appearance and Providers builders (`src/js/pages.js`, `src/js/pages2.js`);
- the 7 affected golden HTML files and renders.

`tokens.css`, icons, every other builder, board and fixture are unchanged. See `design/po-2.4.1/CHANGELOG.md`.

## 1 · Starting point

1. Start from the current head of `feat/po-2.4-ui`.
   - It was `0a87cf1` when this was written.
   - If it has moved, list the new commits in the report before going on.
2. Merge the head of `handoff/po-2.4.1` into `feat/po-2.4-ui` with a **normal merge commit**. No rebase, no squash, no force-push.
3. **Before changing anything**, check:
   - commit `2808095` is in the merged history;
   - `sha256sum -c design/po-2.4.1/handoff/MANIFEST.sha256` reports 295 OK;
   - `sha256sum -c design/po-2.4/handoff/MANIFEST.sha256` reports 286 OK.

   If any check fails, stop and report.
4. **No conflicts are expected.**
   - The handoff branch touches only `design/po-2.4.1/` and these paths in `docs/ui-2.4/`: `IMPLEMENTATION-STATUS.md`, `CODEX_CLOUD_LAUNCH_PROMPT.md`, `T2-VISUAL-ACCEPTANCE.md`, `HANDOFF-2.4.1.md`, `design-revisions/`, `reviews/`, `tools/`, and `evidence/*.json`.
   - PR #24 changes none of those.
   - If a conflict appears anyway, stop and report it. Do not resolve it by guessing.

## 2 · Tasks

### U1 · Point the web package at kit 2.4.1

**Paths to change:**
- `ui/web/scripts/build.mjs`: `design/po-2.4/` → `design/po-2.4.1/`.
- `ui/web/test/verification.test.mjs`: the `kit` path, and the `/design/po-2.4/` page URL used for the same-engine comparison.
- Every other reference. Find them with `git grep -n "po-2\.4/"` outside `design/` and `docs/`. **The `design/po-2.4/` folder itself stays untouched.**

**CSS:** copy `design/po-2.4.1/src/css/components.css` to `ui/web/src/css/components.css` byte for byte. The CSS digest test must then read the 2.4.1 kit:

| File | sha256 |
|---|---|
| `components.css` | `f3e55ae830cca65e15dddf763adbdab40985e04ec7161d8b80ac73d3e9309309` (new) |
| `tokens.css` | `87eeb0953f1e3c8100a48d511413477b1dcf29f8cc0bdd90d48341563971d9dc` (unchanged) |

**Builders and Storybook:**
- Regenerate `src/kit` and the Storybook with the build script.
- The changed builders arrive through the existing **mechanical** conversion. No hand edits in generated kit modules.
- The non-mechanical edit list in `M2-REPORT.md` gains only U3.

### U2 · T1 acceptance rule (decision D4, approved)

Replace the single golden comparison with **two gates**. Both are required.

**Gate A (primary): same engine, exact.**
- Compare each Storybook board with the kit's own page (`design/po-2.4.1/<file>?<query>`), rendered in the same browser in the same run.
- Use the §9.2 normalisation only.
- Required result: **90 / 90 identical.**
- The test already collects `sameEngineDifferences`. Make that list asserting.

**Gate B: golden HTML, immutable.**
- Compare each Storybook board with `design/po-2.4.1/renders/golden-html/<board>.html`.
- Use the §9.2 normalisation **plus** the confirmed measured inline numeric properties, exactly as in the reference implementation `docs/ui-2.4/tools/t1-normalize.js`:

  | Element | Inline properties |
  |---|---|
  | `.artboard` | `height` |
  | `.dot` | `left`, `top` |
  | `.ps-cap` | `left`, `top` |
  | `.tip` | `left` |
  | `.ghost` | `left` |
  | `.capsule` | `left` |
  | `.anno` | `left`, `width` |
  | `.lead-pin` | `left` |

  Numeric px values only.
- Port or import the reference implementation, and keep its table identical.
- Required result: **90 / 90 identical.**

**Rules for both gates:**
- **The golden HTML is never regenerated, edited or replaced.**
- Do not add selectors, properties or value forms to the normalisation. Any other difference is a failure: report it with a diff.
- The surface-fixture comparison (§9.2, last bullet) is unchanged.

**Reference evidence:** `docs/ui-2.4/evidence/t1-normalization-validation.json` (WebView2, T2 setup).
- For both kits (2.4 and 2.4.1), the normaliser takes the kit page against its own golden HTML from 45/90 to 90/90.
- **Negative control:** 2.4.1 pages compared with the 2.4 golden HTML of the 7 revised boards fail on all 7. So the rule does not hide real markup changes.
- The original per-board measurements of PR #24 are in `docs/ui-2.4/reviews/pr24/t1-webview2.json`.

### U3 · Appearance preview: Inline Dot position (implementation defect)

**Finding (PR #24 review):**
- In the kit, the Settings › Appearance board places the illustrative Inline Dot right after the sample text's caret. The rule lives in the artboard script `design/po-2.4.1/src/screens/screen.html`, lines 50–58.
- The production settings surface (`ui/web/src/surfaces/settings.js`) renders only `kit.window({ body: kit.pages.appearance() })`, so that script never runs.
- Production therefore shows the dot at the builder default of `left: 404px; top: 96px`, with its caption at 396 / 134.
- The kit shows it at **304.6 / 134.4 (EN)** and **233.5 / 133.6 (ZH)** in WebView2: about 100 px to the left and 38 px lower.
- T1 can't catch this. The fixture test compares against builder output, which has no anchoring either, and Gate B normalises `.dot` and `.ps-cap` positions.
- Evidence: `docs/ui-2.4/evidence/appearance-inline-dot-webview2.json`.

**Required:** in the surface layer (`ui/web/src/surfaces/`, not in `src/kit` or `design/`), apply the kit's rule. All values are in CSS px, relative to `.preview-stage`.

| Element | Inline style |
|---|---|
| `.dot` | `left = caret.right − stage.left + 6`, `top = caret.bottom − stage.top + 2`, `z-index: 4` |
| first `.ps-cap` (the Inline Dot caption) | `left = dot.left − 10`, `top = dot.top + 34` |

**When to apply:**
- after the Appearance page is in the document and `document.fonts.ready` has resolved;
- again after anything that can move the caret: a locale change, a theme change, font loading, and a resize or DPI change.

**Scope:**
- List it as a non-mechanical edit.
- Do not touch the 2.4.1 capsule row, the Docked Dot, or any runtime dot behaviour.

**Test it explicitly:**
- Run 3 themes × EN, ZH and pseudo-locale × 100, 125, 150, 175 and 200 %.
- Dot and caption must match the rule within **0.5 CSS px**. For the pseudo-locale, apply the rule after the pseudo text is in place.
- Nothing may extend outside `.preview-stage`.
- The only allowed overlap is the designed one, `.ps-host` × `.dot`.
- Measured in WebView2, the dot keeps at least 84 px clear of the capsule in all three locales.

### U4 · Overflow audit: padding intrusion (decision D7, test tooling)

Add a check to the production overflow matrix in `ui/web/test/`, outside the frozen kit.

**Coverage:**
- Every descendant box of each settings page's `.content-scroll` must stay inside that element's content box, within 0.5 CSS px.
- The same applies to the content box of every floating surface's plate.
- Run it in every theme × EN, ZH and pseudo-locale × all five scales of the existing matrix.

**On failure, report:**
- the fixture, theme, locale and scale;
- the element;
- its fixture text;
- the overflow in px.

**Self-test.** The check must flag the known 2.4 defect: render `design/po-2.4/src/screens/screen.html?page=providers&pseudo=1` and expect a failure. That proves the check works, like the System board's `expect-clip` control does for the clip audit. On Windows the intrusion is 30.7 px.

### U5 · Re-verify M2-01 and M2-02 against 2.4.1

**Expected result:** with U1 to U4 in place, the overflow matrix reports 0 clipped, 0 spilled and 0 padding intrusion on Settings › Providers and Settings › Appearance in every theme, locale and scale. The one exception is the platform item in U6.

The kit's own Windows validation is 90 / 90: `design/po-2.4.1/renders/compare-2.4.1/validation.json`.

**`DEVIATIONS.md` updates:**
- M2-01 and M2-02 become **Resolved by Design Kit 2.4.1 (DR-2.4.1-A, DR-2.4.1-B)**, with the new evidence.
- M2-03 becomes **Resolved by the T1 rule (D4)**.

### U6 · Platform-specific verification: capsule capacity (no design change)

**The 2.4.1 capacity:**
- The illustrative capsule fits up to **278 CSS px wide** with its 16 px right margin.
- In the Windows pseudo-locale it measures **277.3 px**: it fits with 0.7 px to spare.
- Windows WebView2 is the reference platform.

**Linux prediction:**
- On Linux fonts, the PR #24 measurement (10 px over the stage at the old `left: 470px`) implies about **284 px**.
- The capsule would then take about 6 px of its 16 px right margin, leaving about 10 px.
- It would **not** be clipped, so neither the clip audit nor U4 would catch it.

**Required:**
- Measure and report the capsule's width and its right margin to `.preview-stage` on every platform you run, for EN, ZH and pseudo-locale.
- EN and ZH must keep **≥ 16 px** everywhere.
- If the Linux pseudo-locale margin is below 16 px:
  - record it in `DEVIATIONS.md` as **M2-01-L, platform-specific, awaiting Design Director**, with the measured px;
  - report it, and go on.
- **Do not change the design, CSS, builders or audit thresholds for it.**
- Only a Design Director decision may change the capacity.

### U7 · Evidence in the repository

`M2-REPORT.md` and `DEVIATIONS.md` currently link to `/workspace/scratch/…`, which reviewers can't open.

**Commit the small JSON evidence to `docs/ui-2.4/evidence/` and link to it there.** This covers:
- the CSS digests;
- T1 Gate A and Gate B;
- the fixture comparison;
- the overflow, padding-intrusion and Inline Dot results;
- the U6 measurement.

**Rules:**
- Commit PNGs only where a deviation needs a picture.
- Never put clipboard contents, prompts, keys or provider responses in evidence. Fixture text only.

### U8 · Unchanged: M3, the toast copy, and everything outside M2

- **M3** (schemas, typed models, `src/ui/web_runtime.py`, transport, codec, fake shell, outcome mapping, state-machine tests): no rebuild and no new features.
  - Kit 2.4.1 changes no view model, so `contract_version` stays the same.
  - Touch M3 only if a test breaks because of the kit path, and say so in the report.
- **M2-04 toast:** keep the current, approved implementation. The optional wording change is **deferred** (D6). Do not change the copy.
- **Out of bounds:** do not modify `src/ui/qt/*`, the Tk fallback, the Replace path, Dot-first or AOI.
- **Runtime selection:** `ui_backend` stays `"qt"`, and nothing selects `"web"`.

## 3 · Rules carried by 2.4.1 (binding, nothing to implement in this update)

**D3 · Liquid Glass fails closed (for M4):**
- The native shell turns on desktop material for a window only after it is verified for that window. The check must cover that window and state, including inactive.
- Otherwise the shell sets the opaque fallback (`data-transparency="off"`).
- A transparent WebView is never shown over an unblurred desktop.
- **For M2 and M3:**
  - the page never implements desktop glass;
  - the contract keeps `transparency` as data that the shell decides;
  - nothing may assume the material is present.

**D5 · T2 stays strict:**
- `T2-VISUAL-ACCEPTANCE.md` applies unchanged, now against kit 2.4.1. No tolerance is widened.
- T2 remains **NOT RUN (tooling)** until its §6 items exist.
- The 1–6 px shorter settings boards in WebView2 remain an open S2 finding.

## 4 · Report

**Format:** report in work order §14 format.

**Include:**
- the merge SHA and the update SHAs;
- per-task evidence links in the repository;
- the full test-suite result.

**Test baseline:** the result reported in `M3-REPORT.md` at `0a87cf1` (on top of the 331 / 3 / 7 pre-existing baseline). Report any difference, and never weaken a test.

**List as NOT RUN, with reasons:**
- T2 (tooling);
- T3 and M0-N (Windows, local);
- the U6 Windows measurement, if it was not run on Windows.
