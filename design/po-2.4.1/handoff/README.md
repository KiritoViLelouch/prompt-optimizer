# Handoff package: Prompt Optimizer 2.4 UI upgrade

**Status:** authorized by the owner on 2026-12-10 (A1–A3). Nothing has been deployed or released. The app's production code is unchanged.

## Contents (paths relative to this kit; it becomes `design/po-2.4/` in the repo)

| What | Where |
|---|---|
| **Work order for Codex** | `handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md` |
| Launch prompt, Codex Cloud | `handoff/CODEX_CLOUD_LAUNCH_PROMPT.md` |
| Launch prompt, local Codex (M1 spikes) | `handoff/LOCAL_CODEX_M1_SPIKES_PROMPT.md` |
| Final design rules and decisions | `docs/11-system-pass-review3.md` and `docs/12-coverage-pass.md` (both final), plus docs/03 for component and interaction detail |
| Tokens (single source of truth) | `src/css/tokens.css`; generated `tokens/design-tokens.json` |
| Components and builders | `src/css/components.css`, `src/js/{icons,kit,optimize,pages,pages2,pages3}.js` |
| Icons | `assets/icons/*.svg` (51) |
| Artboard pages (Storybook) | `src/boards/`, `src/screens/` (`optimize.html?view=system` is the System board) |
| Interactive prototype (behaviour reference) | `src/prototype/index.html` (field-edge tab, gate, outcomes, Reopen, Copy contract) |
| **Reference renders (frozen)** | `renders/batch1/`, `renders/batch2/`, `renders/batch25/` at 2×, Dark, Light and Glass, EN and ZH |
| QA renders | `renders/qa/` (pseudo-locale, 175 %, `audit.json`): 14 renders |
| **Golden markup (frozen)** | `renders/golden-html/`: the exact markup behind each reference render |
| QA tooling | `scripts/render.mjs` (`--audit`, `--pseudo`, `--dump-html`, `qa`), `?pseudo=1`, `?audit=1` |
| Visual comparison | `handoff/tools/visual_diff.py` (with `--selftest`) |
| Integrity | `handoff/MANIFEST.sha256` (`sha256sum -c`, run from the repo root) |

## Execution sequence

| Wave | Codex Cloud | Local Codex (Windows) | Design Director (Claude) |
|---|---|---|---|
| **1 · now, in parallel** | **M0** integration baseline, then **M2** web UI package (can start from `design/po-2.4/` while M0 runs) and **M3** bridge | **M1** spikes S1–S6 (needs only the kit branch) | Review the M0 conflict report |
| 2 | M2/M3 continue; **M4** shell code (compile-only) | **M0-N** native re-acceptance of the merged baseline | **Decide W1 or W2** from the spike report; review T1 parity |
| 3 | Fixes from review | Build and run M4; T2 engine parity on M2 | Review T2 and the deviations |
| 4 | **M5** surfaces behind `ui_backend = "web"` | M5 native integration, surface by surface | Per-surface sign-off |
| 5 | Fixes | **M6** native visual acceptance (175 % first), **M7** functional acceptance | Final visual sign-off |
| 6 | M8 packaging scripts | M8 fallback and rollback drills | Recommend switching the default; **the owner approves**. No release without approval. |

Parallel rules: M1 and M0/M2/M3 are independent. M4 needs the M1 decision. M5 needs M2, M3 and M4. Cloud work never counts as native evidence.
