# Prompt Optimizer Design Kit: changelog

## 2.4.2 (2026-12-10)

**Revision of 2.4.1** (`design/po-2.4.1/`, frozen at `1bbcb34`; that folder is unchanged byte for byte). Approved by the owner on 2026-12-10 as DR-2.4.2, **Option P**, from the review of PR #24 at `a57c715` (deviation M2-05). Decisions: `docs/14-revision-2.4.2.md`.

### Design change

| ID | Surface | Change | Files |
|---|---|---|---|
| DR-2.4.2 (Option P) | Detail footers: Settings › Providers, Settings › Prompt Profiles, Memory Center | The `.grow` spacer and the items after it become one group, `<span class="foot-end">`. `.detail-foot` gets `flex-wrap: wrap` and a 10 px row gap (`gap: 10px 8px`). `.foot-end` is `flex: 1 1 0; min-width: min-content; margin-left: 8px; display: flex; justify-content: flex-end; align-items: center; gap: 8px`. The unused `.detail-foot .grow` rule is removed. | `src/js/pages2.js` (3 footers), `src/css/components.css` |

**Visible effect:**
- **EN and ZH:** none. Every board is pixel-identical to 2.4.1. In EN, "Unsaved changes" keeps its two-line rendering, which Option P preserves on purpose (see `docs/14-revision-2.4.2.md`, E2).
- **Long locales (pseudo-locale and wider):** the Prompt Profiles footer puts *● Unsaved changes · Discard · Save* on a second, right-aligned row. Save keeps the 18 px footer padding; in 2.4.1 it ran into it, by up to 18.17 px. Providers and Memory Center don't change.

### Kit QA set

`scripts/render.mjs` adds `QA-pseudo-profiles-light` (Prompt Profiles, light, pseudo-locale, audit, 2×). There are now 105 jobs.

### Renders and golden HTML

All 105 jobs were re-rendered with `scripts/render.mjs all --dump-html` in headless Edge 158.0.4370.61.

**Changed or added in 2.4.2.** Everything else is byte-identical to 2.4.1. The 64 PNGs that differed only by raster noise (≤ 0.004 % of pixels above tolerance 8) were reverted to the 2.4.1 bytes. No PNG changed beyond noise.

| Folder | Files |
|---|---|
| `renders/golden-html` | 11 boards, markup only: `B2-04-providers-{dark,light,glass}`, `B2-06-profiles-{dark,light,glass}`, `B2-08-memory-{dark,light,glass}`, `B2-zh-providers-glass`, `B2-zh-memory-glass`. Each equals the 2.4.1 file with the footer transform above applied. |
| `renders/qa` | New `QA-pseudo-profiles-light.png` (footer on two rows, audit clean). `audit.json` gains its entry. |

### Added files

| File | Contents |
|---|---|
| `docs/14-revision-2.4.2.md` | Decisions E1–E4 |
| `renders/compare-2.4.2/` | Before/after sheets (3 themes, card view, Providers and Memory Center), the QA footer crop, `measurements.json` (306 validation cases and 153 pixel pairs), `validation-log.txt`, `render-2.4.2.log` |

### Validation (WebView2 158.0.4370.61, T2 setup)

| Check | 2.4.1 | 2.4.2 |
|---|---|---|
| Footer cases passing (3 pages × 3 themes × EN/ZH/pseudo × 5 scales + 2 stress widths) | 132/153 | 153/153 |
| EN and ZH boards pixel-identical to 2.4.1 (tolerance 8) | — | 90/90 |
| Providers and Memory Center long-text cases pixel-identical to 2.4.1 | — | 42/42 |
| Button sizes changed | — | 0 |

## 2.4.1 (2026-12-10)

**Revision of 2.4** (`design/po-2.4/`, frozen at `0f6f242`; that folder is unchanged byte for byte). Approved by the owner on 2026-12-10, as proposal DR-2.4.1 from the PR #24 design review.

### Design changes

| ID | Surface | Change | Files |
|---|---|---|---|
| DR-2.4.1-A | Settings › Appearance, Preview illustration | The illustrative capsule keeps the kit's 34 px gap after the default Inline Dot position and a 16 px right margin. It moves left (the gap shrinks down to 14 px) only when its content needs the room. Its caption "Capsule — after a click" now sits under the capsule's **right** end. The runtime dot and capsule are unchanged. | `src/js/pages.js`, `src/css/components.css` (new `.ps-row`, `.ps-gap`, `.ps-group`) |
| DR-2.4.1-B | Settings › Providers, detail pane | `.split` uses `grid-template-columns: 272px minmax(0, 1fr)`, so the detail pane can't grow past its track. The Connection row (status + "Test connection") may wrap: `flex-wrap: wrap; gap: 6px 8px` (was `gap: 10px`). | `src/css/components.css`, `src/js/pages2.js` |

**Visible effect:**
- **EN and ZH:**
  - Appearance: the capsule caption moves to the capsule's right end. In EN the capsule moves 2.6 px left; in ZH it doesn't move.
  - Providers: the gap between the status and "Test connection" shrinks by 2 px. Nothing else changes.
- **Long locales (pseudo-locale):**
  - Appearance: the capsule moves left and keeps a 16 px margin.
  - Providers: "Test connection" wraps under the status line, and the pane stays inside the page margin.

### Renders and golden HTML

All 104 jobs were re-rendered with `scripts/render.mjs all --dump-html` in headless Edge 158.0.4370.61.

**Control:** the same pipeline, on an unmodified 2.4 copy, reproduced 2.4 exactly:
- golden HTML: 90/90 byte-identical;
- PNGs: identical sizes, ≤ 0.004 % of pixels above tolerance 8 (raster noise).

**Changed in 2.4.1** (everything else is byte-identical to 2.4; noise-only re-renders were reverted to the 2.4 bytes):

| Folder | Files |
|---|---|
| `renders/batch1` | `B1-appearance-{dark,light,glass}.png` |
| `renders/batch2` | `B2-04-providers-{dark,light,glass}.png`, `B2-zh-providers-glass.png` |
| `renders/qa` | `QA-pseudo-providers-light.png`, now 836 instead of 815 CSS px tall: the Connection row wraps |
| `renders/golden-html` | The 7 boards above (`.html`) |

### Added files

| File | Contents |
|---|---|
| `renders/compare-2.4.1/compare-{appearance,providers}-{dark,light,glass}.png` | 2.4 vs 2.4.1 for EN, ZH and pseudo-locale at 175 %, in WebView2 with the T2 setup |
| `renders/compare-2.4.1/validation.json` | The validation matrix, summarised below |
| `docs/13-revision-2.4.1.md` | The decisions recorded with this revision |
| `CHANGELOG.md` | This file |

### Validation

Two surfaces × Dark, Light and Liquid Glass × EN, ZH and pseudo-locale × 100, 125, 150, 175 and 200 % = 90 cases per kit. Engine: WebView2 158.0.4370.61 (T2 setup).

| Kit | Cases passing | Failures |
|---|---|---|
| **2.4.1** | **90 / 90** | None: 0 clipped, 0 spilled, 0 padding intrusion > 0.5 px, nothing outside the preview stage, capsule margin ≥ 16 px, no new overlaps |
| 2.4 | 45 / 90 | Appearance pseudo-locale (clipped, −3.3 px); Providers EN (0.8 px intrusion); Providers pseudo-locale (30.7 px intrusion) |

### Unchanged

- Tokens (`tokens.css`, `tokens/design-tokens.json`), icons, every other surface and board, the prototype logic, the artboard footer labels ("Prompt Optimizer 2.4 Design Kit"), and the product version shown in the UI (v2.4).
- `handoff/` documents are carried over from 2.4 as they are. They still point at `design/po-2.4/` and get updated when 2.4.1 is handed to Codex.
- `handoff/MANIFEST.sha256` is regenerated for `design/po-2.4.1/`.

## 2.4 (frozen)

The final Design Kit for the 2.4 UI upgrade: Batch 1, Batch 2, the review-3 system pass and the Batch 2.5 coverage pass. It lives in `design/po-2.4/` on `design/po-2.4-kit` (`0f6f242`) and is never edited.
