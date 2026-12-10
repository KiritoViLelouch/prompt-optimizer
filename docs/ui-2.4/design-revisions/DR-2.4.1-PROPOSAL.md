# DR-2.4.1: Design revision proposal (overflow in Settings › Appearance and Settings › Providers)

**Status: APPROVED by the owner on 2026-12-10 and published as Design Kit 2.4.1** (`design/po-2.4.1-kit` `1bbcb34`, imported as `design/po-2.4.1/`).
- The published kit is authoritative. This proposal and its review-harness emulation are the historical record.
- Implementation follows `docs/ui-2.4/HANDOFF-2.4.1.md` once the owner issues it.

~~Status: PROPOSED. Not approved. Not to be implemented.~~
**Author:** the Design Director, 2026-12-10. **Base:** Design Kit 2.4 (`design/po-2.4/`, frozen, `0f6f242`). **Origin:** PR #24 review, deviations M2-01 and M2-02.

If approved, this revision would be published as **kit 2.4.1** on the design branch. Approval means:
- the kit's own builders and stylesheet change;
- `tokens.css` and `components.css` get new digests;
- the golden HTML and renders for the affected boards are regenerated.

Production code then follows the kit; it never diverges from it.

## Rendering conditions for the before/after images

| Setting | Value |
|---|---|
| Engine and fonts | WebView2 158.0.4370.61, Windows 11 26200 system fonts, DPR 1.75, settled capture (T2 §2) |
| "Before" | The production package of PR #24 at `0a87cf1`, which is identical to the frozen kit |
| "After" | The same page with the proposed change applied in a review-only harness. The kit is not edited. |
| Measurements | `../reviews/pr24/overflow-webview2.json` |

## DR-2.4.1-A · Appearance preview: the capsule keeps a right margin

**Problem.** In the "Preview" stage (744 × 200 CSS px, `overflow: hidden`), the illustrative capsule is placed at a fixed `left: 470px`, so it grows only to the right.

| Locale | Capsule right edge | Stage edge | Margin (CSS px) |
|---|---|---|---|
| EN | 730.6 | 744 | 13.4 |
| ZH | 703 | 744 | 41 |
| Pseudo-locale | 747.3 | 744 | **−3.3** (clipped, in every theme) |

On Linux fonts the pseudo-locale overflow is 10 px (Codex's M2-01).

**Change** (kit `pages.js`, Appearance page): wrap the capsule and its caption in a row, like this:

```html
<div class="ps-row" style="position:absolute; left:436px; right:16px; top:92px; display:flex; align-items:flex-start">
  <span style="flex:0 1 34px; min-width:14px"></span>
  <div class="ps-group" style="flex:none; display:flex; flex-direction:column; align-items:flex-end; gap:8px">
    capsule (position:relative) · caption "Capsule — after a click"
  </div>
</div>
```

How it behaves:
- The row starts at the Inline Dot's right edge (436).
- The spacer keeps the kit's 34 px gap to the dot. It shrinks, down to 14 px, only when the capsule would otherwise cross a 16 px right margin.
- The caption sits under the capsule's right end, so it never collides with the "Inline Dot" caption when the capsule moves left.

**Effect:**

| Locale | Capsule position | Caption | Result |
|---|---|---|---|
| ZH | Unchanged (470) | Moves from the capsule's left end to its right end | — |
| EN | 2.6 px further left (467.4) | Moves to the capsule's right end | — |
| Pseudo | 450.7, 16 px margin | — | No clipping and no new overlaps (checked by box intersection) |

The capacity limit is a capsule of 278 CSS px. Longer content would still clip. The Linux pseudo-locale capsule is about 284 px wide, so it is predicted to still clip by about 6 px there. If that matters, the alternative is A-alt.

**Visible change for real users:** EN and ZH only see the caption move to the capsule's right end. Everything else is identical within 3 px.

**A-alt (no kit change):** accept M2-01 as a logged deviation. It affects only the pseudo-locale of a decorative illustration, and EN and ZH keep at least 13 px of margin on Windows. This needs a Design Director sign-off in `DEVIATIONS.md`.

Before/after: [glass](DR-2.4.1/DR-2.4.1-A-appearance-glass.png) · [light](DR-2.4.1/DR-2.4.1-A-appearance-light.png)

## DR-2.4.1-B · Providers detail: the column can shrink and the Connection row wraps

**Problem.** `.split { grid-template-columns: 272px 1fr }`: a `1fr` track can't go below its content's minimum width. In the Connection row of the detail pane, two items can't wrap:
- the `field-msg` ("Verified 2 min ago", `white-space: nowrap`);
- the "Test connection" button (`nowrap`).

That fixes the detail pane's minimum width. On Windows the pane pushes into the page's right padding:

| Locale | Overflow into the right padding (CSS px) |
|---|---|
| EN | 0.8 |
| Pseudo-locale | **30.7** |
| ZH | 0 |

**The kit audit doesn't catch this on Windows**, because `.split` has visible overflow and isn't a control. On Linux fonts the overflow exceeds the 36 px padding and is clipped by `main.content` (Codex's M2-02, 6 px). This is a real layout fragility, not a Linux artefact.

**Change:**
1. `components.css`: `.split { grid-template-columns: 272px minmax(0, 1fr); }`
2. Kit `pages2.js`, Providers detail, value cell of the Connection row: replace `display:flex; gap:10px; align-items:center` with `display:flex; flex-wrap:wrap; gap:6px 8px; align-items:center`.

**Effect:**

| Locale | Result |
|---|---|
| EN | Visually unchanged: one line, the gap 2 px smaller; the pane now fits exactly (456 px) |
| ZH | Unchanged |
| Pseudo-locale | "Test connection" wraps under the status line; the pane keeps its 36 px right padding; nothing clipped |

On Linux the clipping should also go away, because the pane can no longer exceed its track. That is predicted, not measured; Codex must confirm it on Linux.

Before/after: [glass](DR-2.4.1/DR-2.4.1-B-providers-glass.png) · [light](DR-2.4.1/DR-2.4.1-B-providers-light.png)

## What approval would trigger (only after the owner approves)

1. The Design Director applies A (or A-alt) and B to the kit on `design/po-2.4-kit` as **2.4.1**, regenerating the affected golden HTML and renders. Codex does not edit `design/`.
2. Codex re-syncs `ui/web` from kit 2.4.1, updates the SHA-256 test, and re-runs T1 and the overflow matrix on Linux.
3. On Windows, the T2 overflow matrix for Appearance and Providers is re-run in WebView2.
