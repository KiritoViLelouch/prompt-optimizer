# Prompt Optimizer 2.4 — Design Kit 2.4.2 (revision of the final 2.4 kit)

**Version 2.4.2 (2026-12-10).** This revises the frozen kit 2.4.1 (`design/po-2.4.1/`, unchanged) with one owner-approved fix:

- **DR-2.4.2 (Option P):** the detail footers in Providers, Prompt Profiles and Memory Center group their trailing actions. When the group can't fit on the row, it moves to a second, right-aligned row as a unit. EN and ZH are pixel-identical to 2.4.1.

See `CHANGELOG.md`, `docs/14-revision-2.4.2.md` and `renders/compare-2.4.2/`.

**2.4.1 (included):** it revised the frozen 2.4 kit (`design/po-2.4/`, unchanged) with two owner-approved fixes:

- **DR-2.4.1-A:** the Appearance preview capsule keeps a 16 px right margin.
- **DR-2.4.1-B:** the Providers detail pane shrinks and its Connection row wraps.

See `CHANGELOG.md`, `docs/13-revision-2.4.1.md` (all decisions recorded with this revision) and `renders/compare-2.4.1/`. Everything else is identical to 2.4.

**Handoff status:** 2.4.2 has not been handed to Codex. The `handoff/` documents are carried over from 2.4 and still point at `design/po-2.4/`. The current M2 handoff (`docs/ui-2.4/HANDOFF-2.4.1.md` on the integration branch) names 2.4.1; it is updated only when the owner authorises a 2.4.2 handoff.

This is a Windows desktop UI kit in three themes (Dark · Light · Liquid Glass), with EN and 中文 text.
**Batch 2 and the review-3 system pass are final. This kit is the visual authority for the 2.4 UI upgrade.** Start with `handoff/README.md` and `handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md`.

```
README.md
handoff/                     ← Codex work order, visual_diff.py, MANIFEST.sha256
index.html                   ← gallery of every render, with links to the live artboards
docs/
  00-reference-analysis.md   ← how each reference was used; conflicts; glass caveat
  01-batch1-review.md        ← Batch 1 decisions and open questions
  02-shortcuts-proposal.md   ← Batch 2: new shortcut scheme, trade-offs, conflicts
  03-batch2-handoff.md       ← Batch 2: Codex handoff (screens, components, states, PySide6 notes)
  04-feature-review.md       ← journey through 2.3F, friction/overlap, shortlist P1–P5, recommendation
  05-implementation-plan.md  ← revision 3: P1+P2 on checkpoint 9369995, tasks, deferred scope
  06-codex-brief-p1-p2.md    ← Codex implementation brief (implemented)
  07-windows-acceptance-brief.md ← independent Windows acceptance brief (incl. B3 readback scoring)
  08-windows-acceptance-report.md ← independent acceptance report for 4319c2f
  09-lost-paste-comparison.md ← native 2.2 vs branch comparison; outcome fixes rerun
  10-final-acceptance.md     ← final commit, last native checks, merge into feat/prompt-optimizer-2.2
  11-system-pass-review3.md  ← Batch 2 system pass (final): readability floor, Copy contract, scale, placement, CJK
  12-coverage-pass.md        ← Batch 2.5 (final): streaming, errors, onboarding, History & Advanced, High Contrast, shortcuts, voice review
  13-revision-2.4.1.md       ← 2.4.1: DR-2.4.1-A/B, Liquid Glass fallback rule (M4), T1 rule, T2 strict, deferred copy, audit follow-up
  14-revision-2.4.2.md       ← 2.4.2: DR-2.4.2 Option P (detail footers wrap their trailing group), status-label clarification
tokens/design-tokens.json    ← generated from src/css/tokens.css (node scripts/build-tokens.mjs)
assets/icons/*.svg           ← icons (24 grid, 1.6 stroke, currentColor), node scripts/export-icons.mjs
src/
  css/tokens.css             ← single source of truth for tokens, per theme
  css/components.css         ← product components (Batch 1 and Batch 2)
  css/artboard.css           ← presentation only (wallpapers, panels, callouts)
  js/icons.js · kit.js · pages.js · pages2.js · optimize.js
  boards/board.html?theme=dark|light|glass
  screens/screen.html?page=<page>&theme=…&lang=en|zh
       pages: general appearance shortcuts voice providers models profiles language memory memory-examples privacy
  screens/optimize.html?view=flow|results|compare|refine|guard|voice|privacy-states|proposals|system&theme=…&lang=…
       QA: &pseudo=1 (pseudo-locale) · &audit=1 (overflow audit)
  screens/floating.html?theme=…
  prototype/index.html       ← interactive prototype (simulated), ?theme=…&lang=…
renders/batch1/*.png, renders/batch2/*.png   ← 2× renders · renders/qa/ ← pseudo-locale, 175 %, audit.json · renders/golden-html/ ← frozen markup
scripts/render.mjs           ← node scripts/render.mjs [batch1|batch2|qa|all] [--scale 2] [--only <substr>] [--audit] [--pseudo]
```

## Run the prototype

The prototype is plain HTML with no build step, but it has to be served over HTTP rather than opened as a file:

```powershell
python -m http.server 4321 --bind 127.0.0.1
```

Then open `http://127.0.0.1:4321/src/prototype/index.html`. (Port 8765 is reserved by Windows on this PC.)

Things to try:

- **Inline dot:** select text in the first editor and the Inline dot appears.
- **Docked dot:** select text in the second editor. Hybrid mode falls back to the Docked dot.
- **Dot to result:** click the dot, then Optimize, and the result panel opens. Keys: `1–3` / `↑↓` select, `Enter` replaces (Undo is in the toast), `C` opens Compare, and `Esc` steps back one level.
- **Intent Guard:** click the guard pill. In the warning, "Fix with refinement" pre-fills the composer.
- **Top bar (prototype chrome):** switches theme, language and dot mode, and opens Settings, where every page is clickable.
- **Simulated hotkey:** `Alt+O` stands in for `Win+Alt+O`, because a browser can't capture Win-key chords.

## Proposed vs existing

A dashed pink outline and a `PROPOSED` tag mark new behaviour that 2.3 doesn't have yet (P1 clear Replace outcomes, P2 recover the last result, shortcut recording, result-panel keys). The prototype's top bar can hide the marks. Proposed paths in the prototype:

- **Classic editor (top, a standard Win32 `Edit` control):** readback is supported, so Replace gives a **verified replacement** with Undo (30 s). Edit the text inside the selection, or click into another editor and select there, before Replace to see the **copy-only** fallback: nothing is written to either editor, the result is copied and Reopen is offered.
- **Chat app (middle):** Replace pastes but can't read back, so it's an **unconfirmed paste**: no Undo, and **Reopen** is offered.
- **Canvas editor (bottom):** the selection can't be read. The panel asks before sending **clipboard text**, and nothing is sent until you confirm. Results can be copied; Replace stays disabled until **Use selection** captures a fresh selection somewhere readable.
- **Reopen** is available from the failure toast and the capsule. The capsule uses the shipped 2.2 layout (Voice · Optimize · Settings): while a result is kept, Settings opens "Reopen last result · Settings". Reopen restores the panel without a model call and always needs a fresh selection before Replace. In the expanded view, **Back to compact** (or Esc) returns to the compact panel, where **Use selection** confirms the target. Tray icon and hotkey are deferred.
- **Filters:** *Style* (the slot's angle) and *detail* (Concise / Detailed). Each control appears only when the candidates differ on it.

"What's applied" (P3) is a later pass and is no longer in the screens.

## Honesty rules

All candidate text, models, provider states, Intent Guard results, memory examples and timings are **sample data**, labelled "Simulated", "Example data" or "Planned". No benchmark, provider status or cloud-learning result is claimed. Voice input is a **planned concept**.
