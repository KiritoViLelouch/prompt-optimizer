# 11 · Batch 2 system pass (review 3)

**Status:** approved and finalized (decisions below). It is the visual authority for the 2.4 UI upgrade; see `handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md`. Nothing here is implemented in the app yet.

This pass is design work only. It is separate from the completed 2.2 reliability work (`d04f8a0`, local, not pushed), and no application source file was changed. The lost-paste issue stays open (docs/09, docs/10).

**Main board:** `renders/batch2/B2-19-system-{dark,light,glass}.png`. Chinese versions are `B2-zh-system-*`. Live page: `src/screens/optimize.html?view=system&theme=…&lang=…`.

## Approach

The Windows acceptance run (docs/08) gave five pieces of real-world feedback. I didn't patch each screen. I wrote one rule per problem, put it into tokens and components, and let every surface inherit it in all three themes.

| # | Acceptance finding | Root cause | System rule |
|---|---|---|---|
| 1 | Content behind showed through dark compact and expanded panels (H1-b). | `overlay_material.py` paints the header at .82 and the body at .74 opacity, with **nothing blurring what's behind**. The kit's Glass float was .30. | **Readability floor.** Translucency is only allowed with blur behind it. Text sits on a reading plate. |
| 2 | Single-candidate and reopened pickers had no visible Copy; recovery needed the right-click menu (A2). | Compact mode hides `card.copy`, and `more` is hidden when `single_header`. | **Action-bar contract.** Copy is always visible. When Replace can't run, Copy becomes the primary button. |
| 3 | "Quick adju…" and the clipped feedback chips at 175 % (F-4). | Fixed pixel sizes (`setFixedSize(75, 29)`, `(38, 29)`, and so on) sized to 100 % font metrics. | **Content-sized controls,** each with a declared overflow strategy, tested with a scale, language and pseudo-locale matrix. |
| 4 | Our capsule covered the title of our own clipboard gate (H1-a). | The capsule follows the pointer over the field. When already visible it only updates its rect, and it stays topmost over our own panels. | **Placement and yielding.** The capsule anchors outside the field, rests as a small tab and hides while any of our surfaces is open. |
| 5 | "未调用模 / 型": a Chinese term split across lines, leaving one orphaned character (H1-c). | Long status sentences built from fragments and wrapped per character. | **CJK rules.** Keep-together units, strict line breaking, no orphans, CJK leading, and writing short status lines for the space. |

## 1 · Readability floor (materials)

Each surface belongs to one of four tiers:

| Tier | Dark | Light | Glass (Frosted, default) |
|---|---|---|---|
| Chrome (rim, header, capsule) | solid | solid | blur 32 · tint .66 |
| Panel body (result, gate, review window) | solid | solid | blur 32 · tint .66 (was .30) |
| Reading plate (candidates, original text, editors) | 1.0 | 1.0 | ≥ .78 |
| Text-only floats (menus, toasts, dialogs) | 1.0 | 1.0 | .82 |

- **No blur, no translucency.** If the OS backdrop (Windows 11 acrylic) isn't available, the surface is solid. A semi-transparent fill over sharp content is never used. This is what H1-b showed in Dark.
- **Glass keeps its character in the chrome:** the rim, the header sheen and colour from the wallpaper. Text contrast comes from the plate, not from the preset.
- **Presets change the chrome only.** Frosted (default): window .56, float .66. Liquid: .48 / .60 with blur 40. Clear: .40 / .52 with blur 24. In Clear the plate gets *more* opaque (.82) to compensate. The old window tint was .38.
- **Transparency effects off** (Windows setting, or High contrast): Glass keeps its colours and rims, and every tier becomes solid (`[data-transparency="off"]`). The app reads this from `HKCU\…\Themes\Personalize\EnableTransparency`.
- **Contrast check:** body text must be ≥ 4.5 : 1 against the plate composited over pure white *and* pure black.

Tokens: `--plate-bg`, `--plate-border`, `--plate-alpha`, `--float-text-bg` and `--float-blur` in every theme. The Glass presets are `[data-glass="liquid|clear"]`.

## 2 · Copy is always one click away (action-bar contract)

Every result surface (compact picker, reopened picker, expanded footer) uses the same order: `[guard · Edit] ……… [Copy] [Replace]`.

- **Copy is never only in a menu.** This includes single-candidate and reopened results.
- **When Replace can't run** (no verified target, the clipboard gate, a reopened result), **Copy takes the primary style.** Replace stays visible but disabled, with the reason in its tooltip.
- **"Copied" means verified.** "Copied" (with a check icon) appears only after the clipboard read-back matches, and is held for 1.5 s and announced to screen readers. If the check fails, the button reads "Couldn't copy · Try again".
- **Toasts never say "Reopen to copy".** If the clipboard doesn't hold the result, **Copy result** is the toast's first action. Reopen stays for candidates and versions.
- **Keys:** with focus in the panel, Ctrl+C copies the selected candidate and Enter replaces.
- **Narrow panels** (< 400 px): Edit collapses to an icon. If the row still doesn't fit, the actions wrap below the guard pill, right-aligned. Copy and Replace keep their labels at every width. The panel's minimum width is 340 px.

Builders: `PO.actbar`, `PO.copyBtn`, `PO.result({ copied })`, `PO.reviewFoot`, `PO.outcome`.

## 3 · Sized by content, tested at 175 %

- **Nothing that holds text has a fixed width.** Buttons, chips, combos and tabs declare a minimum width and grow with their label. In Qt, use `setMinimumSize` plus `sizeHint`, never `setFixedSize`, on text controls.
- **Every row declares its overflow strategy.** The strategies are:
  - wrap (messages, chip rows);
  - truncate with a tooltip (titles, app names, the Original strip);
  - a short label (Edit becomes an icon);
  - an overflow menu.

  Clipping is never a strategy.
- **Toasts use one deterministic layout.**
  - The builder picks the shape; it doesn't depend on whether the text happens to fit.
  - The "inline" shape (one short status and one action) is used only for the verified toast.
  - Every other toast is "stacked": icon and message, with the actions on their own row, right-aligned.
  - Width is 300–520 px, with balanced wrapping and at most 3 lines.
- **Test matrix:**
  - Scales: 100, 125, 150, 175 and 200 %.
  - Languages: EN, ZH and pseudo-locale (accented text, about 30 % longer).
  - Logical widths of reference screens: 2560 px at 175 % is 1463 px (the acceptance PC), 1920 at 150 % is 1280, 1366 at 125 % is 1093.

**Kit tooling** (new in this pass):
- `?pseudo=1` turns product-UI strings into the pseudo-locale.
- `?audit=1` outlines and lists every product-UI element whose content is clipped or spills out of its box. Intentional ellipsis and line clamps are counted separately.
- `node scripts/render.mjs qa` renders the QA set into `renders/qa/` and writes `renders/qa/audit.json`.

The board's "2.2 today" F-4 demo is marked `data-audit="expect-clip"`, so every run shows the audit catching that clipping.

**Current result:** 0 clipped and 0 spilled across all 11 QA renders. Eight are in pseudo-locale: 5 optimization views (system, proposals, refine, results, flow) and 3 settings pages (general, providers, shortcuts). The other three are the system board at 175 % in each theme. In every render that includes the F-4 demo, the audit reported its 5–6 clipped controls as expected.

**What the 175 % renders do not show:** browser layout works in logical pixels, so it doesn't reproduce Qt's fixed-pixel failure. The pseudo-locale and audit pass is the real guard for this. Implementation still needs a native check at 175 % on the acceptance PC.

## 4 · Never cover what the user is reading (capsule placement)

- **Anchor to the field, outside it.** Try these positions in order:
  1. above the field's top-right corner;
  2. below its bottom-right corner;
  3. in the right margin beside the selection's first line (fields taller than half the window);
  4. docked to the monitor edge (no field outline from UI Automation).

  The capsule never goes inside the text rectangle and never follows the mouse.
- **Rest small.** The capsule rests as a 22 px **icon-only** tab. A 400 ms hover shows a tooltip with the Optimize shortcut, and only a **click** opens the capsule, which grows outward from the tab with right edges aligned. Ordinary pointer movement never expands anything; Dot-first's QA rule (zero automatic expansion) is kept. Esc, Close or a click outside returns to the tab.
- **Yield.** It hides:
  - while typing (any key within 1.5 s);
  - during a drag-select;
  - while any of our panels, gates, menus or toasts is open;
  - whenever its rectangle would overlap the selection.
- **Z-order.** The tab is topmost over the host app only. Our own panels always sit above it.
- **Result panel position:** 8 px below the field with the left edges aligned. It flips above the field when there's less than 420 px below.

This replaces the caret-anchored dot in docs/03 §3.1. The caret is still used to choose the margin position for tall fields. Tokens: `--capsule-gap`, `--tab-size`, `--typing-quiet` and `--tooltip-delay`. The prototype (`src/prototype/index.html`) implements this placement.

## 5 · Chinese text that wraps well

- **Keep-together units:** app names, key chords, a number with its unit ("2 分钟"), and fixed terms ("未调用模型", "重新打开"). In the kit they use `.nb`. In Qt, join them with U+2060 WORD JOINER.
- **Strict line breaking:** no line starts with 。，、；：！？）」 and no line ends with （「.
- **No orphans:** if the last line would hold fewer than 3 characters, narrow the wrap width until it doesn't (balanced wrapping, at most 3 lines). Qt has no `text-wrap: pretty`, so measure with `QTextLayout` and step the width down.
- **Leading:** CJK body text uses 13 px with a 22 px line (Latin uses 13 / 20). The font fallback is Segoe UI Variable, then Microsoft YaHei UI.
- **Write for the space.** A status line is a short phrase plus chips, not a sentence of clauses. The reopened line is now "已重新打开 · 2 分钟前 [未调用模型]", and the details moved to its tooltip.

## Changed in the kit

- `src/css/tokens.css`: plate and float tokens per theme; Glass tints .30 → .66 (float) and .38 → .56 (window); transparency-off and Liquid / Clear presets; CJK leading; placement and scale tokens.
- `src/css/components.css`: the "SYSTEM PASS" section: plate, action bar, toasts, CJK, reopened line, `.cap-peek` tab, wrapping composer rows, audit outline.
- `src/js/optimize.js`: `PO.actbar`, `PO.copyBtn`, `PO.reopenedLine`; the result panel uses plates; outcome toasts are structured and offer Copy result; the expanded footer follows the contract.
- `src/js/kit.js`: the `?pseudo=1` and `?audit=1` QA tooling.
- `src/screens/optimize.html`: the new `view=system` board; the flow view now uses field-edge placement.
- `src/prototype/index.html`: buttons are routed by role rather than style, because Copy can now be primary; toast Copy result is wired up. A headless smoke test passed: Reopen gives primary Copy and disabled Replace, with no script errors. The prototype still places the capsule at the caret; field-edge placement is shown on the boards.
- `scripts/render.mjs`: the `qa` batch, `--audit`, `--pseudo`, and a per-job device scale.

## Final decisions (design finalization)

1. **Glass default: Frosted; Liquid remains an alternative.** Frosted is the only preset whose body (.66) and plate (.78) pass the contrast check over both white and black backgrounds while still reading as glass. Liquid (.60 / .78, blur 40) is offered in Appearance for users who want more colour. Clear stays as a third option because the plate compensates.
2. **Resting entry: icon-only tab, as you preferred, with one change.** Hover shows the tooltip but no longer expands the tab (review 3 said a 300 ms dwell would expand it). Dot-first's QA already treats "no automatic expansion from normal pointer movement" as a requirement, and a tooltip is enough for discovery. Onboarding introduces the tab once.
3. **Copy becomes primary when Replace is unavailable.** The primary button is always an action that will work right now. Replace stays visible, disabled, with its reason in the tooltip.
