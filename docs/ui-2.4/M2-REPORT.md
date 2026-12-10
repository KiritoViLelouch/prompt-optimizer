# PO 2.4 M2 · Web UI package

Branch `feat/po-2.4-ui` starts at `538fb35a9250a399ff38c883ec41fd660fbec20c`, which contains `42c8ce2`. The initial M2 implementation is `d61c8a68a3473f09d95c45b15ec521a0c8b7449e`. The Memory Center fixture follow-up is `59b492f82d8b7743d60e540f44db26ab5eb354f1`. The commit containing this updated report adds the approved Unconfirmed action.

## Delivered

- Generated ES modules, repointed Storybook artboards, the page host, per-surface renderers, and JSON fixtures for production surfaces and Batch 2.5 states.
- The build conversion moves initialization to modules and exposes the Batch 2.5 frames and slots so live candidate data uses the existing builders. The production wrapper uses the two-item menu from B2-18 and the inline B2-17 Memory and privacy states, removes kit demonstration markers, supplies display data and wires controls to intents. The host projects accessibility and theme attributes and leaves desktop composition to the shell.
- Added the approved EN and ZH Batch 2.5 status strings to the desktop string catalog. The frozen kit manifest passed all 286 entries.

## Evidence

| Check | Outcome |
|---|---|
| CSS SHA-256 | **PASS**, both production stylesheets match the kit byte for byte. [Digests](/workspace/scratch/po24-evidence/m2/css.json) |
| T1 golden HTML | **FAIL**, 67 of 90 match under the written normalization rules. All 23 remaining differences reproduce in the original kit under the same Chromium engine. [Per-board differences](/workspace/scratch/po24-evidence/m2/t1-boards.json) |
| Fixture markup | **PASS**, 84 fixtures and 3,660 render comparisons, zero differences. [Report](/workspace/scratch/po24-evidence/m2/t1-fixtures.json) |
| Production overflow | **FAIL**, zero spills, 30 clipped combinations across Appearance and Providers in pseudo-locale. 3,630 combinations were clean. [Measurements](/workspace/scratch/po24-evidence/m2/qa-surfaces.json) |
| F-4 positive control | **PASS**, six expected detections in each System QA run. [Storybook audit](/workspace/scratch/po24-evidence/m2/qa-storybook.json) |
| Text contrast | **PASS**, minimum 8.90:1 against a 4.5:1 target over black and white. [Ratios](/workspace/scratch/po24-evidence/m2/contrast.json) |
| Linux visual self-regression | **PASS**, sampled 175% pseudo-locale recaptures are identical. Visual diff self-test caught the 1 px shift and clipped label. [Self-test artifacts](/workspace/scratch/po24-evidence/m2/visual-selftest) |
| Existing Python suite | **UNCHANGED**, 283 tests, 2 failures, 2 import errors, 10 skips. [Untouched Linux log](/workspace/scratch/po24-evidence/baseline-linux.log) · [M2 log](/workspace/scratch/po24-evidence/m2-linux.log) |

The documented Windows baseline has 331 tests, 3 failures and 7 errors. On Linux, the two AOI modules fail discovery at `ctypes.WinDLL`, the passive-hybrid test reports an active Qt window, and executable naming fails on a Windows-style fixture path. That exact Linux result was present before M2.

## Deviations and open questions

- The user approved showing the kit’s existing **Copy result** action first in Unconfirmed when the core reports `copied: false`. Both copied and uncopied variants pass the fixture comparison.

- M2-01 and M2-02 are open and awaiting Design Director review per the user's instruction. The layout and copy use the frozen references. [Measurements and screenshots](DEVIATIONS.md)
- M2-03 records measured geometry in the original artboards outside the written normalization selectors. Windows comparison remains open. [Per-board differences](/workspace/scratch/po24-evidence/m2/t1-boards.json)

## NOT RUN

- T2 Windows Edge and WebView2 visual parity. This run used Linux Chromium.
- T3 Windows desktop glass, placement, DPI, focus, and real High Contrast themes. These require native Windows acceptance.
