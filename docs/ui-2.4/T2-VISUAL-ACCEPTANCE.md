# PO 2.4: T2 visual acceptance methodology (official)

**Owner:** the Design Director. **Approved by the project owner:** 2026-12-10. **Status:** in force.

**Kit version (2026-12-10).** Design Kit 2.4.1 is the M2 visual authority. In this file, every `design/po-2.4/` path means `design/po-2.4.1/`: renders, golden HTML, kit pages and `render.mjs`. The 2.4 kit stays frozen. 2.4.1 differs from it in 8 of 104 renders and 7 of 90 golden HTML files; all the others are byte-identical. Nothing else in this file changes:
- no tolerance is widened;
- the 0.5 px box rule, the per-line 2.5 px text rule and the no-drift rule stay as they are;
- T2 stays NOT RUN until the §6 tooling exists (decision D5, `design/po-2.4.1/docs/13-revision-2.4.1.md`).

This file **replaces work order §9.3** (`design/po-2.4/handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md`) for every surface that ships in WebView2. Where they differ, this file wins. §9.2 (T1), §9.4 (T3), §9.5 (deviation log) and §9.6 (overflow audit) still apply unchanged. The Design Kit in `design/po-2.4/` is not changed.

**Evidence it rests on:** M1 R1 follow-up (local branch `spike/po-2.4-m1`, `spikes/M1-TIER-A-REPORT.md`):
- A settled WebView2 capture reproduces at 0.000 % between fresh runs.
- Against the headless-Edge kit renders, WebView2 places text 0–2.5 CSS px lower, and the board is 1 CSS px wider and 2 CSS px shorter.
- After aligning each block to its best offset, the average pixel difference is under 1 colour level.

## 1 · Two references, two jobs

| Reference | What it is | Used for |
|---|---|---|
| **Canonical design reference** | The kit's headless-Edge renders and markup: `design/po-2.4/renders/**` and `renders/golden-html/` | Design intent and **structure** (check S2). Never changed or regenerated. |
| **WebView2 pixel reference** | The kit's own pages (`design/po-2.4/src`), rendered with the **stable WebView2 setup** in §2 | The **primary pixel reference** for production WebView2 pages (check P), plus same-engine structure (check S1) |

The pixel reference is derived from the unchanged kit. It isn't a new design. If it ever disagrees with the kit's intent, the kit wins, and the difference is logged as a deviation.

## 2 · The stable WebView2 setup (identical for every reference and implementation capture)

| Setting | Value |
|---|---|
| WebView2 Runtime | **158.0.4370.61** (SDK 1.0.4370.26), recorded on every capture |
| OS and fonts | Windows 11 10.0.26200 system fonts: Segoe UI Variable, Microsoft YaHei UI, Cascadia Mono. Record each font's file version on every capture. No web or embedded substitutes. |
| Viewport | The board's width from `design/po-2.4/scripts/render.mjs` (for example, System = 1600 CSS px). Set via CDP `Emulation.setDeviceMetricsOverride` with `mobile: false`, then resized to the measured `.artboard` box, exactly as `render.mjs` does. |
| Device pixel ratio | **2** (or the job's `dsf` in `render.mjs`, where one is given) |
| Browser flags | `--hide-scrollbars --force-color-profile=srgb`, plus the isolation flags (no first run, background networking, component update or sync). GPU raster stays **on**. No other rendering flags. |
| Profile and content | A fresh, isolated user-data folder per run; pages served from local virtual hosts; **0 network requests** leave the machine. |
| Display | Capture is off-screen through CDP, so desktop scale doesn't enter the image. The machine's scale is still recorded. |

**Settled capture** (every image, reference or implementation):
1. Wait for load and `document.fonts.ready`.
2. Finish every finite animation and transition. Pause infinite ones (caret blink, skeleton shimmer) at time 0.
3. Wait two animation frames.
4. Capture repeatedly, 400 ms apart, until two consecutive captures differ by at most 3 levels per channel, with a maximum of 12 rounds. If it never settles, the capture is **invalid**, not just noisy.
5. Save a JSON record with the image: runtime and SDK versions, applied flags (as actually passed), viewport and DPR, the fonts actually rendered (CDP `CSS.getPlatformFontsForNode` on text nodes), font file versions, capture rounds, and the animation list.

**Version changes:** the WebView2 Runtime updates itself, and installing a fixed-version runtime isn't approved. When the runtime or a font file version differs from the record:
- stop comparing;
- regenerate the WebView2 pixel reference from the kit;
- re-validate it (§3, step 1) before any acceptance run.

Never compare images captured under different setups.

## 3 · Acceptance checks (separate; each must pass on its own)

Run in this order. **A pixel pass never compensates for a structural fail, and the reverse is also true.** Each check reports per board.

**Step 1: reference validity.**
- Generate the WebView2 pixel reference twice, each in a fresh process and profile. The two must agree to 0.000 % of pixels above tolerance 8.
- Run `handoff/tools/visual_diff.py --selftest`. It must report a 1 px shift and a clipped label as FAIL.
- If either fails, nothing below counts.

**Check S1: structure, same engine.** Production page vs kit page, both captured with the §2 setup.
- Compare every element box and every text line box (x, y, width, height in CSS px).
- **No allowance:** the difference must be at most 0.5 CSS px (sub-pixel rounding only).
- The engine and fonts are identical, so any difference is the implementation's.

**Check S2: structure against the canonical design reference.** Production in WebView2 vs the headless-Edge kit render of the same board.

| Measured | Allowance |
|---|---|
| Component boundaries, control geometry, icon size and position within their component | **None** (≤ 0.5 CSS px rounding) |
| Container dimensions: explicit sizes, padding, borders, radii | **None** (≤ 0.5 CSS px) |
| Spacing: gaps between siblings; offset of a child from its parent's content edge | **None** (≤ 0.5 CSS px) |
| Alignment: shared edges and centres that are equal in the reference | Must stay equal (≤ 0.5 CSS px) |
| Absolute position of every component box on the page, including components below text | **None** (≤ 0.5 CSS px). No inherited text drift. |
| **Glyph position inside each individual text line box** | **≤ 2.5 CSS px per axis**, and only when the cause is the rendering environment (font metrics, rasterisation) |
| Text line boxes themselves: line height and the position of each line box | **None** (≤ 0.5 CSS px) |
| Text wrapping: line count and the character at which each line starts | **Identical** |
| Content visibility and clipping | **Identical.** The overflow audit (§9.6) reports 0 clipped and 0 spilled on production surfaces. Text that is visible in the reference is fully visible. |
| Board size | **None** (≤ 0.5 CSS px per dimension) |

How the 2.5 CSS px is applied:
- It applies **only to each text line on its own**: where the glyphs sit within that line's box. It is measured per line, against that line's own box, never accumulated.
- Every box (components, containers, line boxes and the board) keeps the ≤ 0.5 CSS px rule. Text drift **must not propagate**:
  - a line may not push the next line, its container or any component below it;
  - a component may not sit lower on the page because of text above it;
  - a container's height may not grow or shrink because of the text inside it.
- Any accumulated vertical displacement down the page is a **FAIL**, even when each line on its own is within 2.5 CSS px.
- Line height, line count, wrap points, content visibility and clipping must be consistent with the reference.
- The allowance is a **ceiling, not a budget to spend**. Report every non-zero text offset.

**Known finding from M1 (to resolve, not to tolerate):** the kit's own System board in WebView2 already shows displacement that accumulates down the page (up to 2.5 CSS px), and the board is 1 × 2 CSS px off the headless render. Under this rule that is an S2 FAIL. It must be investigated (for example, line boxes whose height depends on font metrics), fixed without editing `design/po-2.4/`, or logged in `DEVIATIONS.md` for the Design Director's decision. It must never be absorbed by the text allowance.

**Check P: pixels.** Production page vs the WebView2 pixel reference.
- Tolerance 8/255 per channel. Budget: **≤ 0.1 %** mismatching pixels per board.
- Masks: only the kit-only overlays named in work order §5.2, listed by selector in the report. **No glyph-edge masking**, no anti-alias dilation, and no masks added to make a board pass.
- Report the mismatch heat map and the three largest connected regions for every board, including passing ones.
- A pixel difference against the headless kit render may be reported for information only. It isn't a gate, because the engines differ (≈ 6 %, almost entirely from text position).

**Language and theme coverage:** EN, ZH and the pseudo-locale; Dark, Light and Glass (page view); High Contrast where the kit has it. Use the same boards that `render.mjs` produces.

## 4 · What T2 does not prove

- **No desktop glass.** CSS `backdrop-filter` in a page only blurs page content. A T2 pass, on Glass boards included, says nothing about native Windows composition.
- **Desktop material is T3** (§9.4), on real windows. M1 R3 is **NOT RUN**: a GDI screen copy leaves out DirectComposition and WebView2 content, so it isn't a valid capture. It stays NOT RUN until it is genuinely verified, with a faithful capture method or the owner's manual observation (procedure in the M1 report).
- Placement, focus, DPI and click-through are T3 and M1 Tier B items.

## 5 · Where it runs

- **Windows only** (local), with the §2 setup.
- Codex Cloud (Linux) runs T1, the overflow audit and Linux self-regression. It never claims T2, glass or native results.
- T2 gates the M2 exit (production Storybook pages) and the M5 exit (production surfaces in the shell).

## 6 · Tooling to finish before the first T2 run (open items)

1. **Text line boxes:** one rect per rendered line via `Range.getClientRects()`, plus the first-character offset of each line. The M1 spike currently dumps element boxes only.
2. **Rendered-font record:** CDP `CSS.getPlatformFontsForNode`, plus the file versions of the system fonts.
3. **Settle criterion:** the spike currently waits for byte-identical captures and, under GPU raster, gives up after 12 rounds. Change it to "≤ 3 levels between consecutive captures" (§2).
4. **Structural data for the canonical reference:** S2 needs the headless-Edge renders' line and element boxes. These come from a box-dump run of `render.mjs` in the original environment, writing to a folder **outside** `design/po-2.4/` (needs owner approval to launch headless Edge). The kit renders don't record their Edge version; the run records it.
5. **Per-line glyph offset for S2:** measures where the glyphs sit within each line's own box, separately from the line box itself. This is what keeps the 2.5 CSS px allowance from ever applying to box positions.

Until items 1–5 exist, T2 can't be claimed as passed. Report it as **NOT RUN (tooling)**, not as a pass.
