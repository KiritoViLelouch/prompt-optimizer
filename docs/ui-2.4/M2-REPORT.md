# PO 2.4.2 M2 · Design Kit 2.4.2 update

The M2 implementation in PR #24 now targets Design Kit 2.4.2 (DR-2.4.2 Option P). All commits below are local and not pushed. PR #24 is unchanged: it stays a draft, and its head on GitHub is still `a57c715`.

## Commits on `feat/po-2.4-ui`

| # | Commit | Content |
|---|---|---|
| Start | `a57c715` | Starting head |
| M | `97c266a` | Merge of `design/po-2.4.2-kit` `a033ab3`; 314 additions, 308 under `design/po-2.4.2/` and 6 under `docs/ui-2.4/design-revisions/` |
| H | `723c695` | Handoff documents |
| A | `b523a0d` | `ui/web/.gitattributes` |
| B | `a8303fb` | Kit 2.4.2 path, `components.css`, named negative control, static test |
| C | `843266c` | WebView2 attach harness |
| D | `a53c084` | Footer regression test |
| E | this commit | This report, the deviation log and the static evidence |

## Deviation from HANDOFF §5.1 file lists

- In HANDOFF §5.1, `ui/web/package.json` gained `footers.test.mjs` in commit C. It was added in commit D instead, so that every commit's scripts run.
- The I3 harness keeps its own copy of the two approved digests; `static.test.mjs` holds the other copy.

## §4.1 results

| Check | Result |
|---|---|
| Manifests | 286 / 295 / 306 entries, 0 mismatches |
| Build and static | `npm run test:static` 2/2: digests `87eeb095…` and `d2554380…`, footer markup |
| Python | 352 tests in the dedicated venv with a disposable profile outside `%LOCALAPPDATA%\Temp`; the same 3 known failure identities as the baseline, 0 new |
| Targeted M3 | `tests/test_web_runtime.py` 21/21 |
| Real profile | Unchanged |

The three Python failures are the baseline identities:

- `test_qt_migration.QtTests.test_windows_pump_registers_and_processes_on_one_worker` (error);
- `test_dot_first.DotQtTests.test_escape_outside_busy_and_settings` (failure);
- `test_dot_first.DotQtTests.test_passive_hybrid_never_reads_clipboard_requests_models_or_learns` (failure).

## W1–W15 acceptance

The run used WebView2 158.0.4370.61 on Windows 11 10.0.26200 with the T2 switches `--hide-scrollbars --force-color-profile=srgb`. It attached through `PO_CDP_ENDPOINT`. GPU rasterization was enabled, with ANGLE D3D11 on the NVIDIA GeForce RTX 5080 Laptop GPU. Capture containment was on and `playwright-core` was 1.61.1. Run: `impl-i5-acceptance-1`, 2026-12-11.

| # | Check | Result |
|---|---|---|
| W1 | Engine, OS and fonts recorded | **PASS**: engine, mode, platform, OS release and raster are recorded in every browser evidence file; footer fonts are recorded per case, Segoe UI Variable for the footer caption and buttons |
| W2 | CSS integrity and manifests | **PASS**: digests `87eeb095…` and `d2554380…`; manifests 286 / 295 / 306 |
| W3 | T1 Gate A | **PASS**, 90/90 |
| W4 | T1 Gate B | **PASS**, 90/90; the negative control fails on exactly the 11 revised boards (11/11) |
| W5 | Fixture parity | **PASS**: 84 fixtures, 0 markup differences |
| W6 | Footer regression | **PASS**, 153/153 |
| W7 | Prompt Profiles long text | **PASS**: pseudo and both stress widths, all scales including 200 %: 2 rows, `.foot-end` on one line on its own row, Save 18.00 px from the card edge, no card-edge crossing, footer overflow 0, padding intrusion 0; `QA-pseudo-profiles-light` 0 clipped, 0 spilled |
| W8 | Providers and Memory Center | **PASS**: 1 row in every case, every metric equal (±0.5 px) to the 2.4.1 kit page |
| W9 | Overflow audit | **PASS**: 3,660 surface checks, 0 clipped, 0 spilled |
| W10 | Padding intrusion | **UNRESOLVED (M2-06)**: 30 findings, all `code.i` in `result-detail-filtered.json` (the M2-06 pattern); every earlier assertion in the test passed and there is no other finding |
| W11 | Padding positive control | **PASS**: control detected, 30.705 px |
| W12 | Appearance and Inline Dot preview | **PASS**: 45 cases, 0 preview failures, minimum capsule right margin 16 px in all locales |
| W13 | Contrast | **PASS**: 12 checks, minimum 8.898:1 |
| W14 | Screenshot and measurement evidence | **PASS**: evidence is in the review package outside the repository, `po-2.4.2-review/webview2-harness/runs/impl-i5-acceptance-1` (JSON, 60 footer crops, 5 recapture PNGs); committing it is a separate owner-authorised step (§5.3) |
| W15 | Python and web functional regression | **PASS**: `live.test.mjs` passes in WebView2; Python as in §4.1; recapture 5/5 byte-identical with GPU raster on |

## NOT RUN

- **T2** (tooling, D5).
- **T3** and the native Windows shell, material, focus and DPI checks (M4).
- **M0-N**.

Edge launch mode was used only as a diagnostic.

## Delegation record

Implementation tasks I2, I3, I4 and I6 ran on OpenCode Go, model `opencode-go/deepseek-v4.1-flash`; no GPT or Claude model was used for delegated coding. I1 (merge, checks, commit H), commit A (the pilot-verified `.gitattributes`), acceptance and all commits were done by the Design Director (Claude).

# PO 2.4.1 M2 · Design Kit update

Draft PR #24 continues on `feat/po-2.4-ui` from `0a87cf1`. The normal handoff merge is `7fbcb452101f9f9ac886805380ce019089d50d04` with parent `e7cce18`. The implementation SHA is the commit containing this report. The frozen 2.4.1 kit tree matches the `1bbcb34` import.

## U1–U7 evidence

| Task | Linux result |
|---|---|
| U1 · Kit and CSS | Production CSS is byte-identical to 2.4.1. Both approved SHA-256 digests match. The build converts the revised builders mechanically. Both frozen manifests pass, 295/295 for 2.4.1 and 286/286 for 2.4. [CSS digests](evidence/m2-2.4.1/css.json) · [Integrity summary](evidence/m2-2.4.1/linux-regression.json) |
| U2 · T1 Gate A | **PASS**, 90/90 exact matches with the original kit pages in the same Chromium run under §9.2. [T1 results](evidence/m2-2.4.1/t1-boards.json) |
| U2 · T1 Gate B | **FAIL**, 87/90. The seven superseded 2.4 golden files all fail the negative control. The approved D4 normalizer and golden files are unchanged. [T1 results](evidence/m2-2.4.1/t1-boards.json) |
| U2 · Surface fixture parity | **PASS**, 84 fixtures and 3,660 comparisons, zero markup differences. [Fixture report](evidence/m2-2.4.1/t1-fixtures.json) |
| U3 · Inline Dot | **PASS**, 45/45. Dot and caption match the caret rule with a maximum error of 0 CSS px. All measured preview descendants stay inside the stage. The sample editor and Inline Dot are the only overlapping elements. [Geometry](evidence/m2-2.4.1/appearance-preview.json) |
| U4 · Overflow and padding | Zero clipped and zero spilled in 3,660 fixture combinations. The positive control detects 41.609 px of right intrusion in the old Providers detail pane. The strict padding check remains red on 45 combinations outside Appearance and Providers. [Audit](evidence/m2-2.4.1/qa-surfaces.json) · [Positive control](evidence/m2-2.4.1/padding-self-test.json) · [2.4 comparison](evidence/m2-2.4.1/padding-regression-control.json) |
| U5 · Appearance and Providers | **PASS**, all 90 cases had zero clipping, spills and padding intrusion. M2-01 and M2-02 are resolved by 2.4.1. The Linux capacity item remains open separately. [Deviations](DEVIATIONS.md) |
| U6 · Capsule width and margin | EN and ZH retain at least 16 px. Pseudo-locale retains 10.016 px, with no clipping or new overlap. [Geometry](evidence/m2-2.4.1/appearance-preview.json) |
| U7 · Review artifacts | JSON and deviation screenshots are committed under [evidence/m2-2.4.1](evidence/m2-2.4.1/). |

The one additional non-mechanical update is the Appearance surface's caret anchoring after mount and font load, reapplied on theme and locale renders and on resize or resolution changes. The previous production adaptations for live data, demo markers, and the approved Unconfirmed action carry forward.

### Batch 1 Floating Gate B deviations

The board script writes the caption using `Math.round(cap.w / 2)`. The same Linux browser produces **266 px (logical)** for Storybook and the original kit. The golden markup records **261 px (logical)**. These are open Design Director deviations under M2-03-L. [Caption source](../../design/po-2.4.1/src/screens/floating.html#L180) · [Comparison snippets](evidence/m2-2.4.1/t1-boards.json)

| Board | Linux Storybook | Frozen reference |
|---|---|---|
| B1-floating-dark | [266 px](evidence/m2-2.4.1/linux-B1-floating-dark-caption.png) | [Golden HTML](../../design/po-2.4.1/renders/golden-html/B1-floating-dark.html) · [Reference render](../../design/po-2.4.1/renders/batch1/B1-floating-dark.png) |
| B1-floating-light | [266 px](evidence/m2-2.4.1/linux-B1-floating-light-caption.png) | [Golden HTML](../../design/po-2.4.1/renders/golden-html/B1-floating-light.html) · [Reference render](../../design/po-2.4.1/renders/batch1/B1-floating-light.png) |
| B1-floating-glass | [266 px](evidence/m2-2.4.1/linux-B1-floating-glass-caption.png) | [Golden HTML](../../design/po-2.4.1/renders/golden-html/B1-floating-glass.html) · [Reference render](../../design/po-2.4.1/renders/batch1/B1-floating-glass.png) |

### Linux capsule measurements

Measurements are CSS px and are constant across all three themes and five device scales for each locale. [Detailed measurements](evidence/m2-2.4.1/appearance-preview.json)

| Locale | Width | Right margin | Clearance from Inline Dot |
|---|---:|---:|---:|
| EN | 265.953 | 16.000 | 107.063 |
| ZH | 233.016 | 40.984 | 204.500 |
| Pseudo | 283.984 | 10.016 | 62.719 |

### Regression and open items

- Full Linux Python suite ran 304 tests with the same two failures, two AOI discovery errors and ten skips as `0a87cf1` and the untouched Linux baseline. All 21 targeted M3 tests passed. The published 331-test Windows result is a separate baseline. [Regression comparison](evidence/m2-2.4.1/linux-regression.json)
- Minimum text contrast was **8.90:1** against the 4.5:1 target. The F-4 control detected six expected cases in each System QA run. Linux recaptures matched in the sampled 175% pseudo-locale cases. The visual diff self-test detected both injected defects. [Contrast](evidence/m2-2.4.1/contrast.json) · [Storybook audit](evidence/m2-2.4.1/qa-storybook.json) · [Visual diff self-test](evidence/m2-2.4.1/visual-selftest.json)
- Prompt Profiles still intrudes 6.453 px into right padding in 15 pseudo-locale cases. The Detailed Result fixture has inline code inside clamped text with raw descendant boxes extending up to 36 px below the plate in 30 cases. Both findings reproduce with the previous M2 build. The strict test records them as M2-05 and M2-06. [Deviations](DEVIATIONS.md)
- Design Director review remains open for the three Gate B captions, the Linux pseudo-locale capsule margin and the wider padding findings. The lost-paste reliability issue and M1's native glass and focus architecture decision remain open.

## NOT RUN

- **Windows T2 (tooling).** The approved tooling prerequisites remain open, including line boxes and per-line glyph offsets. The 1–6 CSS px settings-board height finding remains open under S2. [T2 methodology](T2-VISUAL-ACCEPTANCE.md)
- **Windows T3 and M0-N.** These require the local Windows acceptance environment.
- **Windows U6.** This update measured Linux Chromium. The frozen kit's earlier WebView2 validation is reference evidence. [Kit validation](../../design/po-2.4.1/renders/compare-2.4.1/validation.json)
