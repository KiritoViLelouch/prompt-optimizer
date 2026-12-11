# Batch 1 — visual direction review

Status: **paused for your review** (per brief). Nothing in the app source code was read or changed.

## What's in this batch

| Deliverable | Dark | Light | Liquid Glass | File |
|---|---|---|---|---|
| Master concept board (1920×1200 @2×) | ✅ | ✅ | ✅ | `renders/batch1/B1-board-*.png` |
| General settings (full length) | ✅ | ✅ | ✅ (+ 中文) | `B1-general-*.png` |
| Appearance settings | ✅ | ✅ | ✅ | `B1-appearance-*.png` |
| Dot states + compact capsule (A–H) | ✅ | ✅ | ✅ | `B1-floating-*.png` |
| Tokens (generated from CSS) | — | — | — | `tokens/design-tokens.json` |
| Icons (50 SVGs, 24 grid, 1.6 stroke) | — | — | — | `assets/icons/`, `assets/logo-tile.svg` |

Source of truth for every render is editable HTML/CSS/SVG in `src/` (no rasterised text). Re-render with `scripts/render.sh` (headless Edge).

## Decisions made (please confirm or redirect)

1. **Board composition follows your concept board** — numbered panels 1–4, Design System column, Appearance Previews row.
2. **Nav order** — General · Providers · Models · Prompt Profiles · Appearance · Language · *Personal:* Memory Center · Privacy · History & Advanced. Voice Input is **not** a page. Privacy has its own page so you can find the four permissions. It's linked from Memory Center as well.
3. **General page** — candidates 1–6 (segmented), "Two variants from the same model" toggle, five scenario tiles, quick theme picker (same as the board), Trigger group (Inline / Docked / **Hybrid — default**, global shortcut, mouse side button), Voice row disabled with "Coming soon".
4. **Appearance page** — three theme cards, a live preview of dot + capsule over a neutral host app, and a transparency note. I did **not** add a user-facing "Clear / Frosted / Liquid" picker or a "reduce transparency" switch, because neither exists in the app today. The three materials are internal design tokens: Clear for tooltips, Frosted for the settings window, Liquid for the capsule and dots.
5. **Capsule** — 40 px tall, ~262 px wide (EN). Exactly five items: brand · mic (disabled, amber pip) · Optimize · More · Close. No product name, no settings gear.
6. **Dot** — 28 px orb with a 32 px hit area. Inline Dot is offset 6 px right and 2 px below the end of the selection. Docked Dot is a 40 px half-tab flush with the screen edge. Hover shows only a tooltip (after 400 ms); clicking expands the capsule so the brand circle lands exactly on the dot.
7. **Colour roles** — violet marks selection and primary actions; cyan marks focus rings, info and redlines. Glow is limited to the primary button and the dot.
8. **Weights** — 400/500/600 only; no bold 700 anywhere in the UI.

## Values shown as examples (not facts about the app)

* Shortcut `Ctrl + Alt + O` and "Forward button (X2)". Replace these with the real defaults from config.
* Candidate texts, the "Development" chip and the "Intent kept" result in board panel 4. These are labelled **Simulated**.
* Timing values (400 ms tooltip delay, 180 ms expand) are design targets, not measured behaviour.

## Known limitations / open questions

1. **Missing references** — the QuillBot capsule image and the current 2.4 app screenshot were not attached. The capsule proportions follow the brief's written description.
2. **Glass realism** — renders simulate the desktop behind the glass with an in-artboard wallpaper. In the real app, `backdrop-filter` inside QWebEngineView cannot see the desktop. Native DWM Acrylic/Mica (or a layered Qt window) is required for the window, dots and capsule, and must be verified on Windows 10 and 11.
3. **Close during busy** — the busy capsule keeps Close available. Whether Close cancels the request or only hides the capsule depends on the backend. Please confirm.
4. **Capsule near a screen edge** — the item order is kept, and the capsule shifts so it stays 8 px inside the screen. Tell me if you'd prefer mirroring it.
5. **Hi-DPI** — renders are at 2× (equivalent to 200 % scaling). The 125/150/175 % checks and the DPI/accessibility notes come in Batch 3.

## Next (Batch 2, after your approval)

Providers, Models, Language, Prompt Profiles · candidate picker, comparison, refinement and version history, Intent Guard evidence · Memory Center and the four privacy permissions — in all three themes.
