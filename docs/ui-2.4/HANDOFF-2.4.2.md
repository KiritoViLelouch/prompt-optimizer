# PO 2.4: M2 update to Design Kit 2.4.2 (work order addendum, local Windows)

**Owner:** the Design Director. **Prepared:** 2026-12-10, revision 2 (local Windows execution). **Status: DRAFT for the owner's review.**

**No production change until the owner authorises the implementation phase.** Until then, only inspection, the baseline run (§1.1) and document preparation are allowed.

This file says how to bring the **existing** M2 implementation in draft PR #24 up to **Design Kit 2.4.2**.
- PR #24 is on branch `feat/po-2.4-ui`, based on `integrate/po-2.4-baseline` (`e7cce18`). Its head was `a57c715` on 2026-12-10.
- The design authority is DR-2.4.2 **Option P**, recorded in `design/po-2.4.2/docs/14-revision-2.4.2.md` (E1–E4).

**Short names in this file:**
- **The work order** is `design/po-2.4/handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md`.
- **§9.2** and **§14** mean the sections of that work order.

**Which document wins:**
- For this update, this file **supersedes `HANDOFF-2.4.1.md`** and `CODEX_CLOUD_LAUNCH_PROMPT.md`. Both stay unchanged as history.
- `IMPLEMENTATION-STATUS.md` still applies, with `design/po-2.4.2/` in place of `design/po-2.4.1/`. The proposed update (`IMPLEMENTATION-STATUS-2.4.2-PROPOSED.md`) records that.

## Execution model (owner decision, 2026-12-10)

**Platform:**
- PO is a **Windows desktop application**. Linux and macOS are not target platforms.
- No Linux, macOS, WSL, Docker or Podman runs, and no Codex Cloud.

| Role | Responsibility |
|---|---|
| **Local Windows Codex** (the CLI that ships with the Codex desktop app, run as a separate process; full access only inside the isolated clone) | Implements V1–V7. Runs the static, build, Python and web test suites. Diagnoses and fixes implementation defects. Reports exact commits, diffs, tests and the model and effort used. **Never pushes, merges, deploys or publishes.** |
| **Design Director** (Claude) | Splits the work into tasks and chooses each task's model and effort (§8). Reviews every diff and result. Runs the **persistent local WebView2 acceptance host** and coordinates WebView2 visual acceptance (§4.2). Writes the reports. Pushes `feat/po-2.4-ui` only with the owner's authorisation. |
| **Owner** | Approves the implementation phase, scope changes, pushes, PR state changes and merges. Makes final product and design decisions. |

**Workspace:**
- The isolated clone is `C:\Users\o\Documents\deepseek-harness\default-workspace\po-2.4.2-impl`, with `core.autocrlf=true`.
- The owner's own checkout is never used.
- **Before every delegated task, check:**
  - the clone path, branch and head;
  - `git status --porcelain`;
  - the task's permitted files (§5.1).
- **Python:** the dedicated test venv `default-workspace\po-2.4.2-testenv\.venv`, owner-approved on 2026-12-10.
  - Python 3.12.10, from `requirements-qt.txt` and `ui/contract/requirements.txt`.
  - Resolved versions: PySide6-Essentials 6.8.3, shiboken6 6.8.3, jsonschema 4.26.0, jsonschema-specifications 2025.9.1, referencing 0.37.0, rpds-py 2026.9.1, attrs 26.1.0, typing_extensions 4.16.0, pip 25.0.1.
  - `po-qa-py6` and the global Python stay untouched; install nothing into them.
- **Disposable profile:** Python tests run with these pointed at a fresh disposable folder:
  - `USERPROFILE`, `HOME`, `APPDATA`, `LOCALAPPDATA`;
  - every `PROMPT_OPT_*` path override;
  - `CODEX_SESSIONS`, `DSH_SESSIONS`;
  - **`TEMP` and `TMP`**.
- **That folder must sit outside `%LOCALAPPDATA%\Temp`,** for example `default-workspace\po-242-run-<id>`.
  - On this PC, `python.exe` is refused file creation anywhere under `%LOCALAPPDATA%\Temp` (`PermissionError` 13), while PowerShell is not.
  - With `TEMP` there, Python's `tempfile` falls back to the current directory (the repository), and SQLite cannot create its scratch files. That is the cause of the 6 AOI errors (§1.1).
  - Delete the folder after the run.
  - The app keeps its config, keys, history, stats and logs under `~\.prompt-optimizer`.
  - The real profile is checked unchanged after each run (metadata only).

## 0 · What changes and what doesn't

| Item | State |
|---|---|
| **M2 visual authority** | **`design/po-2.4.2/`**, from `design/po-2.4.2-kit` at `a033ab3`. Manifest: 306 entries. |
| `design/po-2.4.1/` and `design/po-2.4/` | Frozen history. Never edit them. |
| M0 | Done. Do not redo it. |
| M2 | Done in PR #24 against 2.4.1. **Update it in place** (V1–V7). Do not rebuild it. |
| M3 | Done in PR #24. **Do not touch it** (V8). Kit 2.4.2 changes no view model. |
| M4 | **Do not start.** |
| Runtime backend | `ui_backend` stays `"qt"`. Nothing selects `"web"`. |

**What 2.4.2 changes** (`design/po-2.4.2/CHANGELOG.md`):

| Kit file | Change |
|---|---|
| `src/css/components.css` | `.detail-foot` may wrap (`flex-wrap: wrap; gap: 10px 8px`, padding 12 px vertical, 18 px horizontal). New `.detail-foot .foot-end` rule. The unused `.detail-foot .grow` rule is removed. |
| `src/js/pages2.js` | In the three detail footers (Providers line 94, Prompt Profiles line 149, Memory Center line 202), the `grow` spacer and everything after it become one `<span class="foot-end">` group. |
| `renders/golden-html/` | 11 boards change **markup only**: `B2-04-providers-{dark,light,glass}`, `B2-06-profiles-{dark,light,glass}`, `B2-08-memory-{dark,light,glass}`, `B2-zh-providers-glass` and `B2-zh-memory-glass`. Removing the footer block from each 2.4.1/2.4.2 pair leaves identical bytes. |
| `scripts/render.mjs` | New QA board `QA-pseudo-profiles-light`, captured at 2×. |

**Unchanged:** `tokens.css`, icons, every other builder, board and fixture, and the reference PNGs.

**What it looks like:**
- **EN and ZH:** pixel-identical to 2.4.1. In English the "Unsaved changes" label keeps its two-line rendering (E2). **Option N is not adopted.**
- **Long locales:** the Prompt Profiles trailing group (*● Unsaved changes · Discard · Save*) moves to a second, right-aligned row as a unit. Save keeps 18 px from the card edge.
- **Providers and Memory Center:** never wrap in the validated matrix.

**Kit evidence** (Windows WebView2 158.0.4370.61):
- `design/po-2.4.2/renders/compare-2.4.2/`: 153/153 footer cases pass (2.4.1: 132/153). EN and ZH are 90/90 pixel-identical to 2.4.1.
- `docs/ui-2.4/evidence/m2-2.4.2/t1-2.4.2-webview2-precheck.json`: **kit-only** pre-check. Each kit page against its own golden HTML under the D4 normaliser: 90/90. The 2.4.1 golden HTML fails on all 11 revised boards. This is not production acceptance; production Gate A and Gate B run in §4.2.

## 1 · Starting point

### 1.1 Windows baseline at the current head (2026-12-10, before authorisation)

**Where it was measured:** at `a57c715`, unchanged. Reports and logs are in `po-2.4.2-review/baseline/` (T2) and `po-2.4.2-review/baseline-v2/` (T3 plus the Design Director's verification run).
- This is the **comparison baseline** for §5.2.
- The historical M0 figure (331 / 3 / 7 at `04ad379`) is history.
- If the head has moved when implementation is authorised, run the baseline again first.

**Python, comparison baseline.** Dedicated test venv, disposable profile with a Python-writable `TEMP` (Workspace above), offscreen, `PYTHONUTF8=1`:
- **352 tests: 349 passed, 2 failures, 1 error, 0 skips.** Log: `python-full-writable-temp.log`.
- **Known identities (expected to stay):**
  - `test_qt_migration.QtTests.test_windows_pump_registers_and_processes_on_one_worker` (error);
  - `test_dot_first.DotQtTests.test_escape_outside_busy_and_settings` (failure);
  - `test_dot_first.DotQtTests.test_passive_hybrid_never_reads_clipboard_requests_models_or_learns` (failure).
- **M3:** all **21** tests in `tests/test_web_runtime.py` pass. Run on their own: 21 collected, 21 passed.
- **Known flaky:** `test_qt_migration.QtTests.test_picker_keeps_width_and_fits_each_request_with_a_saved_size` failed once in 3 full runs (the picker stayed at 154 px). It is not a regression, but it must be reported whenever it appears.
- **How the M0 set resolves:**

  | M0 item | Classification | Evidence |
  |---|---|---|
  | 6 AOI `sqlite3.OperationalError` errors | ENVIRONMENT | They occur only when `TEMP` is under `%LOCALAPPDATA%\Temp`, the PC restriction above. With a writable `TEMP`, all 84 AOI tests pass. |
  | `test_first_run_waits_for_mode_and_compact_starts_one_candidate` | GONE in the dedicated venv, cause undetermined | It still failed in the `po-qa-py6` run. It passed in all 3 runs in the dedicated venv. |
  | The other 3 | HISTORICAL | They recur |

- **Supporting runs:**
  - T3 with `TEMP` under `%LOCALAPPDATA%\Temp`: 352 / 342 / 3 / 7 and 352 / 343 / 2 / 7.
  - T2 in `po-qa-py6`: 332 / 321 / 3 / 8, where the M3 file couldn't import without `jsonschema`.
- **The owner's real profile:** unchanged in every run (17 entries, same newest write time; metadata only).

**Web** (T2, T6, T7, Design Director; `po-2.4.2-review/webview2-harness/`):
- `npm ci` and the build pass.
- **Unchanged suites without a browser path:** all 6 tests fail at launch (`/usr/bin/chromium`). V5 fixes this.
- **CSS digests:** pass once the three CSS files hold their committed LF bytes (V1). The pre-authorisation runs wrote those bytes into the clone's working tree: blob-identical, `git diff --quiet HEAD` = 0.
- **WebView2 acceptance environment** (WebView2 158.0.4370.61, T2 switches only, **GPU raster `enabled` on the NVIDIA RTX 5080 Laptop GPU**, ANGLE D3D11):
  - Tests unchanged, through the local preload `cdp-shim.mjs` plus `capture-containment.mjs` (local review tooling, not in the repository).
  - Runs: T7 three runs, the Design Director one.

  | Check | Every run |
  |---|---|
  | `live.test.mjs` (Playwright clicks inside its own test page) | pass |
  | CSS digests | pass |
  | T1 Gate A, kit 2.4.1 | 90/90 |
  | T1 Gate B, kit 2.4.1 | 90/90 |
  | Older goldens rejected | 7/7 |
  | Padding positive control | 30.705 px |
  | Contrast | 12/12, min 8.898:1 |
  | **Recapture, 5 fixtures** | **5/5 byte-identical** |
  | Surface checks | 3,660; 0 builder differences; 45/45 preview geometry; 16 px min capsule margin; 0 overflow |
  | **Designed surfaces: content-box containment** | **fails, M2-06 only** |

- **The M2-06 failure:**
  - Each run has 30 findings: `code.i` chips in the line-clamped, overflow-hidden blocks of `result-detail-filtered.json`, below `div.cands.plate`, by 1.143 or 19.143 px.
  - Across EN and pseudo-locale × 3 themes × 5 scales: **90/90 findings in T7 match the M2-06 pattern, 0 exceptions.**
  - Padding is the test's last assertion, so nothing is skipped.
  - Until M2-06 is approved separately, this is the expected result (V7).
- **Edge 158** (diagnostic only, never acceptance): 5 of 6 pass. Edge headless still re-rasterises `result-detail-filtered` between two contained captures, so its recapture check fails. This doesn't affect WebView2.

**Recapture determinism** (`verification.test.mjs:283–288`; T4, T5, T7; `po-2.4.2-review/recapture/`, `raster-gpu/`, `webview2-harness/t7-report.md`):
- **What it does:** with evidence enabled, the test screenshots `#surface` twice at 175 % pseudo-locale Glass (and for any case with findings), and requires the PNG bytes to be identical. **This stays strict.**
- **Root cause:**
  - WebView2 reports the surface as **1440.0001220703125** CSS px wide at 1.75: 2520 device px through a float32 reciprocal of 1.75. Its CSS, client and scroll widths are exactly 1440.
  - Playwright 1.61.1 (`Screenshotter.screenshotElement`) compares that unrounded width with the 1440 px viewport, decides the element doesn't fit, and captures its *integer* clip with `captureBeyondViewport: true`.
  - That makes WebView2 resize its visual viewport and re-rasterise: 8–9 GPU raster tasks per capture.
  - GPU re-raster on this PC is not byte-stable: ±1–2 levels, mostly in gradients.
  - **The production surface fits; this is not a production defect.**
- **Fix, with GPU raster kept on:**
  - When the integer clip actually lies inside the visual viewport, capture it with `captureBeyondViewport: false`. That means 0 raster tasks.
  - Elements genuinely larger than the viewport are unchanged: verified with 1441 px and 1600 px wide and 1200 px tall controls.
  - **Result:** 240/240 identical pairs on two NVIDIA hosts; 5/5 recaptures in all 4 suite runs.
  - **Image change** against the stock first capture: 0.11–3.58 % of pixels, max Δ 3, none above 32.
- **Ruled out by T5:** 93 GPU-raster startup-switch sets (ANGLE backends, Graphite/Dawn, MSAA, partial raster, tile size, raster threads, the Intel adapter). The best hardware result was 97/120.
- **Superseded:** software raster (`--disable-gpu-rasterization`) also gives 30/30. **The owner rejected it for acceptance (2026-12-10): GPU raster stays enabled.** It is diagnostic only.
- **Where the permanent fix goes:** V5 (`browser-harness.mjs`, `prepareCapture`).

### 1.2 Merge the kit (after authorisation)

1. **Check the head.**
   - Fetch. Confirm `origin/feat/po-2.4-ui` equals the local head and the recorded head. List any new commits and stop if there are some.
   - Confirm that `origin/integrate/po-2.4-baseline` is `e7cce18` and an ancestor of the head.
   - Confirm that PR #24 is a draft (Design Director, `gh pr view 24`).
2. **Merge the kit.** Merge `origin/design/po-2.4.2-kit` (`a033ab3`) into `feat/po-2.4-ui` with a **normal merge commit** (`git merge --no-ff`). No rebase, squash or force-push. There is no `handoff/po-2.4.2` branch.
3. **Check the merge:**
   - `fbda5b4` and `a033ab3` are ancestors of `HEAD`.
   - `git diff --name-status HEAD^1 HEAD` shows **314 additions only**: 308 under `design/po-2.4.2/` and 6 under `docs/ui-2.4/design-revisions/` (`DR-2.4.2-PROPOSAL.md` and `DR-2.4.2/*`).
   - The three manifests verify on raw bytes: **286** (`design/po-2.4`), **295** (`design/po-2.4.1`) and **306** (`design/po-2.4.2`). Use the PowerShell snippet in §4.1.

   If any check fails or the merge conflicts, stop and report. Don't resolve anything by guessing.
4. **Commit H · handoff documents.** Commit the owner-approved documents **exactly as approved** (byte-identical to the review package):
   - `docs/ui-2.4/HANDOFF-2.4.2.md`;
   - `docs/ui-2.4/CODEX_LOCAL_WINDOWS_LAUNCH_PROMPT-2.4.2.md`;
   - `docs/ui-2.4/M2-06-AUDIT-CORRECTION-PROPOSAL.md`;
   - `docs/ui-2.4/evidence/m2-2.4.2/t1-2.4.2-webview2-precheck.json`;
   - and, if the owner approves it, the `IMPLEMENTATION-STATUS.md` update.

## 2 · Tasks

### V1 · Exact CSS bytes on Windows checkouts (first; blocks everything else)

**Finding (verified twice on this PC):**
- `ui/web/` has no `.gitattributes`. The root attributes give its CSS `text: auto`. With `core.autocrlf=true`, git writes CRLF line endings.
- So the working-tree `components.css` hashes to `653b68e4…` instead of the committed `f3e55ae8…`. `tokens.css` and `host.css` are affected the same way.
- Converting CRLF to LF restores the committed bytes exactly. The kit folders are safe because they carry `* -text`.

**Required:**
1. Add `ui/web/.gitattributes` containing `src/css/*.css -text`.
2. Rewrite the three working-tree CSS files from the index: delete them, then `git checkout -- ui/web/src/css/`. An attribute change alone does not rewrite existing files.
3. Check the raw SHA-256 of each file against its blob. Do not renormalise or change any committed blob.

### V2 · Point the web package at kit 2.4.2

**Paths to change.** These are the only old-kit references outside `design/` and `docs/`:
- `ui/web/scripts/build.mjs:6`: `design/po-2.4.1/` → `design/po-2.4.2/`.
- `ui/web/test/verification.test.mjs:12`: `kitPath` → `/design/po-2.4.2`.
- `ui/web/test/verification.test.mjs:113`: `previousGoldens` → `design/po-2.4.1/renders/golden-html`.
  - Change the negative control from `assert.equal(negativeControl.length, 7)` to the **exact names** of the 11 revised boards in §0. Every one must still mismatch after normalisation.
- `ui/web/test/verification.test.mjs:176` stays unchanged: it is the frozen **2.4** Providers pseudo-locale positive control.

**CSS:** copy `design/po-2.4.2/src/css/components.css` to `ui/web/src/css/components.css` byte for byte. The approved digests become:

| File | sha256 |
|---|---|
| `components.css` | `d2554380b735af0bcbb528352cc440e22e8561f6208c7bd537f17286e17af0d1` (new) |
| `tokens.css` | `87eeb0953f1e3c8100a48d511413477b1dcf29f8cc0bdd90d48341563971d9dc` (unchanged) |

**Builders and Storybook:**
- Run `npm run build`. It regenerates `src/kit/`, `storybook/` and `dist/` by the existing **mechanical** conversion: no hand edits.
- Those outputs are git-ignored; commit the inputs only.
- The non-mechanical edit list in `M2-REPORT.md` gains nothing.

### V3 · The `.foot-end` grouping, plus static checks that run before any browser

**How it arrives:**
- The grouping comes **only** through the regenerated `pages2.js`.
- `ui/web/src/surfaces/settings.js` calls the kit builder, and `memory.js` reuses it. No surface, `host.js` or `host.css` writes footer markup.

**Required:**
- Add no footer markup, CSS or layout code anywhere in production.
- Keep the surface architecture and interaction semantics as they are:
  - same buttons, order, classes and labels;
  - no `data-act` on footer buttons, as today;
  - DOM focus order unchanged;
  - live Memory `preferences` still remove `.detail`.

**New `ui/web/test/static.test.mjs` (no browser):**
1. **CSS digests.** Move the digest test here from `verification.test.mjs`, with both assertions unchanged in substance (kit bytes and approved digest). It runs **first**, and a mismatch stops the run (§4.1, the `test` script).
2. **Footer markup.** The built `src/kit/pages2.js` contains exactly three `<div class="detail-foot">` blocks. Each ends with exactly one `<span class="foot-end">` group, and none contains a `grow` spacer.

| Footer | Before the group | In `.foot-end` |
|---|---|---|
| Providers | Remove provider | status caption *Changes save automatically* |
| Prompt Profiles | Delete · Duplicate | status dot and caption *Unsaved changes* · Discard · Save (`btn primary sm`) |
| Memory Center | Forget | Edit wording · Pause |

### V4 · Production footer regression test (browser; runs in WebView2)

**New file:** `ui/web/test/footers.test.mjs`. It renders the production surfaces from the existing fixtures:
- `settings-providers.json`;
- `settings-profiles.json`;
- `memory-prefs.json`.

**Matrix (153 cases), the same as the kit validation:**
- 3 fixtures × Dark, Light, Glass × EN, ZH, pseudo-locale × 100, 125, 150, 175 and 200 % = 135.
- Plus 18 **synthetic** cases: pseudo-locale with `letter-spacing` of 0.025em and 0.05em on `.detail-foot`, at 100 %, for each fixture and theme. Mark them `synthetic_stress: true`.

**Measured per case, in CSS px.** A missing element or a non-finite value fails the case with a named error:
- number of button rows and status-label lines;
- the distance from Save (or the last control) to the `.detail` card's right edge;
- overflow past the footer content box, and `.content-scroll` intrusion (`paddingIntrusions`, unchanged);
- whether any control crosses the card edge;
- button widths and heights;
- whether `.foot-end` is on one line, and whether it is on its own row.

**Kit comparison, same engine, same run:**
- For each case, load `design/po-2.4.2/src/screens/screen.html?page=<page>&theme=…[&lang=zh|&pseudo=1]` with the same letter-spacing.
- Require equality within **0.5 CSS px** for rows, label lines, Save-to-edge distance, and button widths and heights.
- Also load the **2.4.1** kit page as the "before" reference.

**Required results:**

| Footer | Locale | Expected |
|---|---|---|
| Prompt Profiles | EN | 1 row. Label on 2 lines. Save 18 px from the card edge. Equal to the 2.4.1 kit page. |
| Prompt Profiles | ZH | 1 row. Label on 1 line. Save 18 px. Equal to the 2.4.1 kit page. |
| Prompt Profiles | pseudo, both stress widths, **including 200 %** | **2 rows.** `.foot-end` on its own row, on one line, right-aligned. Save **18 px** (±0.5). Nothing crosses the card edge. |
| Providers, Memory Center | all | 1 row. Metrics equal to the **2.4.1** kit page. |
| All | all | Footer overflow ≤ 0.5 px. `.content-scroll` intrusion ≤ 0.5 px. Button height 28 px. Widths equal to the kit. |

**Evidence:**
- `footer-regression.json` (every case, every value, engine and rendered fonts);
- PNG crops of the Prompt Profiles footer, 2.4.1 kit page vs production 2.4.2, for each theme × EN, ZH, pseudo at 175 % and 200 %;
- the same for Providers and Memory Center in Light.

**The test asserts; it never skips.**

### V5 · WebView2 attach mode for the browser tests

**Shared harness.** New `ui/web/test/browser-harness.mjs` holds the loopback file server and the browser connection for `verification.test.mjs`, `live.test.mjs` and `footers.test.mjs`. The call sites to move:
- `verification.test.mjs`: L36 (launch), L40 (close); `newCDPSession` L68 and L115; `newPage` L108, L175, L198 and L322; `page.close` L160, L182, L292 and L355.
- `live.test.mjs`: L27 (launch), L28 (`newPage`), L29 (`addInitScript`), L90 (close).

**`PO_CDP_ENDPOINT` set** (WebView2, acceptance):
- `chromium.connectOverCDP(endpoint)`. Use the **existing** page of the first context, because WebView2 creates no new targets.
- Turn `newPage()` into "reset and reuse":
  - navigate to `about:blank`;
  - clear the `Emulation` overrides, then set viewport and `deviceScaleFactor` with `Emulation.setDeviceMetricsOverride`.
- Make page and browser `close()` no-ops.
- `addInitScript` shims must be removed or overridden on reuse, so the `live.test.mjs` bridge shim never leaks into another test. Check this works alongside the real `window.chrome.webview` of the host.
- One page means **serial execution**: run the browser files with `node --test --test-concurrency=1`.

**`PO_CDP_ENDPOINT` unset:**
- `chromium.launch({ executablePath: process.env.PO_CHROMIUM || '/usr/bin/chromium' })`, as today.
- On Windows this is for debugging only, for example with `PO_CHROMIUM` set to Edge. It is **not acceptance**.

**Before connecting:**
- The harness re-checks the two CSS digests and refuses to start a browser if either one differs.

**Every browser evidence file records:**
- `browser.version()`, the mode (`cdp` or `launch`), `process.platform` and `os.release()`;
- for footer cases, the fonts actually rendered (CDP `CSS.getPlatformFontsForNode`).
- A runtime other than the one recorded at the start of the run is flagged, never hidden.
- Static evidence (`css.json`, `footer-markup.json`) records only the commit and the platform.

**Recapture determinism (`verification.test.mjs:283–288`):**
- Keep the check and its strictness. Root cause and evidence: §1.1.
- **Capture containment:** the harness applies `prepareCapture(page)` to every page it returns (attach and launch).
  - It wraps Playwright 1.61.1's `Screenshotter._screenshot` so that an element clip rejected as "not fitting" is rechecked against `Page.getLayoutMetrics().cssVisualViewport`.
  - If the clip lies inside, it is captured with `captureBeyondViewport: false`; otherwise nothing changes.
  - It refuses any other Playwright version: revalidate after upgrades.
  - `PO_CAPTURE_CONTAINMENT=0` disables it, for diagnosis only.
  - Reference implementation and narrowness proof: `po-2.4.2-review/webview2-harness/capture-containment.mjs` and `t7-report.md` (V5 draft).
- **Reference behaviour:** the local tooling version passed 5/5 recaptures in all four WebView2 runs with GPU raster on.
- No assertion, threshold or screenshot comparison changes.

**`window.chrome.webview`:** the built host subscribes through the real `window.chrome.webview`.
- In WebView2, assigning the `live.test.mjs` mock directly missed the listener 3 times out of 3.
- Reading the native property once before the unchanged test assigns its mock made it pass 3 times out of 3.
- The harness does this only for the live test. Reference: `cdp-shim.mjs`.

**Platform-specific labels:**
- The Linux-only Appearance margin exemption (`verification.test.mjs:306`) stays as code. It never applies on `win32`, where the 16 px margin is strict in every locale.
- Screenshot names and labels that say `linux` take the actual platform.

**`package.json` scripts:**
- `"test:static": "npm run build && node --test test/static.test.mjs"`;
- `"test:browser": "node --test --test-concurrency=1 test/verification.test.mjs test/live.test.mjs test/footers.test.mjs"`;
- `"test": "npm run test:static && npm run test:browser"`, so the digest check gates every browser run.

**`ui/web/README.md`:** document the Windows run (§4.2).

Do not change any threshold, tolerance, normaliser (`docs/ui-2.4/tools/t1-normalize.js`), golden file or fixture.

### V6 · Documentation and deviation log

**`docs/ui-2.4/DEVIATIONS.md`:**
- **M2-05:** "Resolved by Design Kit 2.4.2 (DR-2.4.2 Option P), pending Windows acceptance". It becomes "Resolved" only after W6–W8 pass.
- **M2-03-L, M2-01-L:** "Historical Linux-specific observation. Not a Windows acceptance blocker. No further investigation (owner decision, 2026-12-10)". Keep their text and evidence.
- **M2-06:** unchanged, plus: "Audit-tooling false positive. Correction proposed separately in `M2-06-AUDIT-CORRECTION-PROPOSAL.md`. Not part of DR-2.4.2. Unresolved."

**`docs/ui-2.4/M2-REPORT.md`:** add a **"2.4.2 update"** section at the top. Keep the 2.4.1 content below it as history.

**Static evidence:** `docs/ui-2.4/evidence/m2-2.4.2/css.json` and `footer-markup.json`. Leave `evidence/m2-2.4.1/` untouched.

### V7 · M2-06 is not part of this update

- Leave `ui/web/test/layout-audit.mjs` and the strict padding assertion (`verification.test.mjs`, `assert.deepEqual(padding, [])`) **unchanged**. No exception, allow-list or filter.
- **Consequence on Windows:** if WebView2 reproduces the M2-06 pattern, the "designed surfaces" test fails at its **last** assertion.
  - The pattern is `code.i` inside line-clamped `overflow: hidden` text in `result-detail-filtered.json` (30 cases on Linux).
  - Acceptance then reports **W10 as UNRESOLVED (M2-06)**, provided that:
    - every finding in `qa-surfaces.json` → `paddingFailures` matches that pattern;
    - every earlier assertion in that test passed.
  - Any other finding fails W10.
- The correction (`M2-06-AUDIT-CORRECTION-PROPOSAL.md`) waits for a separate owner authorisation.

### V8 · Unchanged

- **M3:** `src/ui/web_runtime.py`, `src/ui/__init__.py`, `src/ui_strings.py`, `ui/contract/**` and `tests/test_web_runtime.py`. If a change here seems necessary, stop and report; don't edit.
- **M2-04 toast:** keep the approved implementation. The wording change stays deferred (D6).
- **Out of bounds:** Qt (`src/ui/qt/**`), the Tk fallback, Replace (`src/prompt_optimizer_clipboard.py`), Dot-first (`src/dot_trigger.py`, `src/ui/qt/dots.py`) and AOI (`src/aoi/**`).

## 3 · Rules carried forward (binding)

- **D3:** Liquid Glass fails closed in M4. The page never implements desktop glass.
- **D4:** Gate A is same-engine and exact. Gate B is immutable golden HTML with only the `t1-normalize.js` table. Never regenerate golden HTML and never add normalisation.
- **D5:** T2 stays strict (`T2-VISUAL-ACCEPTANCE.md`, now against 2.4.2). It is **NOT RUN (tooling)** until its §6 items exist. Do not claim T2 from §4.
- **Native shell:** nothing here verifies native Windows shell behaviour (material, focus, DPI, windowing). That is M4 / T3. Do not claim it.

## 4 · Acceptance (Windows only)

### 4.1 Codex: static, build and functional checks (in the isolated clone)

**Manifests** (PowerShell, repository root):
```powershell
foreach ($k in 'po-2.4','po-2.4.1','po-2.4.2') { $bad = 0; $n = 0
  foreach ($l in Get-Content "design/$k/handoff/MANIFEST.sha256") { if (-not $l.Trim()) { continue }; $n++
    $h, $p = $l -split '\s+\*?', 2
    if (-not (Test-Path -LiteralPath $p -PathType Leaf) -or (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash.ToLower() -ne $h) { $bad++ } }
  "$k $n entries, $bad mismatches" }
```
Manifest paths are relative to the repository root. A missing file counts as a mismatch. Tested on this PC against `a033ab3`. Expect 286 / 295 / 306 entries with 0 mismatches.

| Check | Command | Required |
|---|---|---|
| Manifests | snippet above | 286 / 295 / 306, 0 mismatches |
| Build and static | `cd ui/web; npm ci; npm run test:static` | Build succeeds. Digests `d2554380…` and `87eeb095…` match. Footer markup passes. **A digest mismatch stops everything.** |
| Python | `$env:QT_QPA_PLATFORM='offscreen'; $env:PYTHONUTF8='1'; <venv>\python -m unittest discover -s tests -p "test_*.py"` with the disposable profile | Exactly the 3 known identities in §1.1. No new ones. The known flaky picker test is reported if it fails. |
| Targeted M3 | `tests/test_web_runtime.py` (21 tests), in an environment that has `jsonschema` | All 21 pass (baseline 21/21, §1.1) |

### 4.2 WebView2 visual acceptance (coordinated by the Design Director)

**Persistent host** (ready and verified 2026-12-10; `po-2.4.2-review/webview2-host/HOST-READINESS.md`):
- **What it is:** the local, uncommitted `host` mode of the M1 spike, `Spike.Web.exe host --port 9333`. It is not production code.
- **Engine:** WebView2 Runtime 158.0.4370.61, with the T2 switches `--hide-scrollbars --force-color-profile=srgb`.
- **Access:** DevTools bound to 127.0.0.1; network limited to loopback; throwaway profile; off-screen and never activated.
- **Attach:** Playwright attaches with `connectOverCDP` to its single page. Scale emulation, loopback pages, font queries and repeatable screenshots are verified.
- **Recorded:** the runtime version, switches and start time. The ready file is `spikes/out/host.json` for 9333 and `host-<port>.json` for any other port; the exit record is next to it.
- **Reference tooling:** `po-2.4.2-review/webview2-harness/run-webview2.mjs`.
  - It starts a host on its own port, attaches the unchanged tests through the shim, collects evidence, and stops the host by its stop file.
  - Until V5 is in the repository, it is the reference for what V5 must reproduce.

**The run:**
- Codex (or the Design Director) runs `npm run test:browser` with `PO_CDP_ENDPOINT=http://127.0.0.1:9333` and `PO_WEB_EVIDENCE` set to the review evidence folder.
- The Design Director reviews the JSON and the crops against the kit independently.

| Item | Required |
|---|---|
| OS | Windows 11. Record the build (reference: 10.0.26200, 25H2). |
| Engine | The WebView2 Runtime found at run time (reference: 158.0.4370.61), from `browser.version()` and the registry. A mismatch stops the run. The raster mode (`SystemInfo.getInfo` → `featureStatus.rasterization`) is recorded. It must be GPU (`enabled…`) on a hardware adapter; software raster is not acceptance (owner, §1.1). |
| Fonts | Installed fonts as found, recorded per case with `CSS.getPlatformFontsForNode`. On the reference PC, Chromium 158 renders **Cascadia Mono** for `--font-mono` (verified 2026-12-10) and Microsoft YaHei UI for CJK. Cascadia is supplied by an installed app package, not `C:\Windows\Fonts`, so removing that package would change code text to Consolas: a run where the rendered fonts differ from the reference is flagged. Install or substitute nothing. |
| Themes, locales, scales | Dark, Light, Glass; EN, ZH, pseudo-locale; 100–200 % by `deviceScaleFactor` emulation. The OS display scale is not changed. |

### 4.3 Acceptance matrix

| # | Check | Required |
|---|---|---|
| W1 | Engine, OS and fonts recorded in every browser evidence file | As §4.2. A mismatch stops the run. |
| W2 | CSS integrity and manifests | Digests `87eeb095…` and `d2554380…`; manifests 286 / 295 / 306 |
| W3 | **T1 Gate A**, 90 boards, Storybook vs kit 2.4.2 page, same WebView2, §9.2 | **90 / 90** exact |
| W4 | **T1 Gate B**, 90 boards vs `design/po-2.4.2/renders/golden-html`, D4 | **90 / 90**. The negative control fails on exactly the 11 named boards. |
| W5 | Fixture parity, all fixtures × themes × EN/ZH/pseudo × 5 scales | 0 markup differences |
| W6 | **Footer regression**, 153 cases (V4) | All pass as tabled in V4 |
| W7 | **Prompt Profiles long text**: V4 pseudo and stress cases, including 200 %, plus `QA-pseudo-profiles-light` at **2×** | 2 rows, Save 18 px (±0.5), no card-edge crossing, 0 footer overflow, 0 padding intrusion, audit clean |
| W8 | **Providers and Memory Center regression** | 1 row, every metric equal to the 2.4.1 kit page, audit clean |
| W9 | Overflow audit, production matrix | 0 clipped, 0 spilled |
| W10 | Padding intrusion, production matrix | 0. The M2-06 pattern alone is reported **UNRESOLVED (M2-06)** (V7). Anything else fails. |
| W11 | Padding positive control (frozen 2.4 Providers pseudo page) | Detected, with its value recorded. References: 41.609 px on Linux Chromium 156 (2.4.1 evidence), 30.7 px on WebView2 158 (PR #24 review). |
| W12 | Appearance and Inline Dot preview (2.4.1 U3/U6), 45 cases | Dot and caption anchoring within 0.5 px. Capsule margin ≥ 16 px in **all** locales. |
| W13 | Contrast | ≥ 4.5 : 1 |
| W14 | Screenshot and measurement evidence | V4 crops plus T1, footer, overflow, padding, Appearance and contrast JSON, in the review package. Committing them is §5.3. |
| W15 | Python and web functional regression | §4.1 rows. `live.test.mjs` passes in WebView2. |

**Input in the test page (owner-approved 2026-12-10: Playwright interactions inside isolated local test pages only):**
- `live.test.mjs` clicks an element of the test page through Playwright. That click is a DevTools `Input.dispatch…` event delivered to that page only.
- It is not OS-level keyboard or mouse injection, and reaches no other window or application. The host window is off-screen and never activated.
- OS-level (global desktop) input injection stays forbidden. Acceptance runs this file (W15).

**Not claimed:** T2 (NOT RUN, tooling); native Windows shell, material, focus and DPI behaviour (M4 / T3); M0-N.

## 5 · Branches, commits, regression and rollback

### 5.1 Commit series on `feat/po-2.4-ui` (local; Codex never pushes)

| # | Commit | Files |
|---|---|---|
| M | Merge Design Kit 2.4.2 (`a033ab3`) | merge commit (§1.2) |
| H | Add the DR-2.4.2 handoff documents | the approved documents (§1.2, step 4) |
| A | Keep the web CSS bytes on Windows checkouts | `ui/web/.gitattributes` (new) |
| B | Point the web package at Design Kit 2.4.2 | `ui/web/scripts/build.mjs`, `ui/web/src/css/components.css`, `ui/web/test/verification.test.mjs` (kit path, previous goldens, named negative control, digest test moved out), `ui/web/test/static.test.mjs` (new) |
| C | Add the Windows WebView2 test attach mode | `ui/web/test/browser-harness.mjs` (new), `ui/web/test/verification.test.mjs`, `ui/web/test/live.test.mjs`, `ui/web/package.json` (scripts only), `ui/web/README.md` |
| D | Add the DR-2.4.2 detail-footer regression test | `ui/web/test/footers.test.mjs` (new) |
| E | Record the 2.4.2 update and deviation status | `docs/ui-2.4/M2-REPORT.md`, `docs/ui-2.4/DEVIATIONS.md`, `docs/ui-2.4/evidence/m2-2.4.2/{css,footer-markup}.json` |

**No other file changes.** Unchanged in particular:
- `ui/web/src/surfaces/**`, `ui/web/src/host.*`, `ui/web/src/css/{tokens,host}.css`, `ui/web/src/contract.d.ts`;
- `ui/web/test/layout-audit.mjs`, `ui/web/test/fixtures/**`, `ui/web/package-lock.json`;
- `ui/contract/**`, `src/**`, `tests/**`;
- every `design/**` folder and `docs/ui-2.4/tools/**`.

**Pushing:** only `feat/po-2.4-ui`, fast-forward, by the Design Director, after acceptance and with the owner's authorisation. PR #24 stays a draft. Its title, base and draft state change only on the owner's instruction. Never merge it.

### 5.2 Regression requirements

- Every existing assertion keeps its strength. The digest test moves into `static.test.mjs` with both of its assertions.
- No threshold, tolerance, normaliser, golden file or fixture changes.
- Python: the same identities as the §1.1 baseline.
- W5, W9, W12 and W13 keep their 2.4.1 results; a change is a regression.

### 5.3 Evidence

- Acceptance evidence is written to the review package, outside the repository.
- Committing it to `docs/ui-2.4/evidence/m2-2.4.2/` is a **separate owner-authorised step**.
- Until W6–W8 pass, `DEVIATIONS.md` keeps M2-05 as "pending Windows acceptance".

### 5.4 Rollback

**Never reset, rebase or force-push.**
- **Before a push:** the owner may instead discard the local branch state. The clone is disposable, and `origin/feat/po-2.4-ui` still holds `a57c715`.
- **After a push:** roll back with new commits only.
  - To return to kit 2.4.1, `git revert` E, D and B, in that order.
  - A and C are platform fixes and stay.
  - M and H are additive; revert M (`-m 1`) only on the owner's request.
- **Stop and report** on any W3–W8 failure that would need a change to the kit, its CSS or its golden HTML, and on any engine or font mismatch. The Design Director decides; nobody patches the design.

## 6 · Exclusions and protected paths

**Never edit:**
- `design/po-2.4/`, `design/po-2.4.1/`, `design/po-2.4.2/`;
- `docs/ui-2.4/tools/t1-normalize.js`, `T2-VISUAL-ACCEPTANCE.md`;
- `HANDOFF-2.4.1.md`, `CODEX_CLOUD_LAUNCH_PROMPT.md`;
- `docs/ui-2.4/reviews/**`, `evidence/m2-2.4.1/**`;
- `IMPLEMENTATION-STATUS.md`, except the owner-approved update in commit H.

**Never touch** M3, M4, Qt, Tk, Replace, Dot-first or AOI (V8).

**Never push to:**
- `main`, `integrate/po-2.4-baseline`;
- `handoff/po-2.4.1`;
- `design/po-2.4-kit`, `design/po-2.4.1-kit`, `design/po-2.4.2-kit`;
- `feat/prompt-optimizer-2.2`, `fix/aoi-2.3f-real-world-learning`, `feat/dot-first-ui`.

No force-push, tags, releases, deploys or packages.

**Never:**
- create a replacement PR or merge PR #24;
- start M4 or select `"web"`;
- run Linux, macOS, WSL, Docker or Codex Cloud acceptance;
- claim T2 or native-shell acceptance;
- make real network or model calls (fixtures only);
- read or print the clipboard, prompts, keys or provider responses;
- use the owner's real profile or checkout;
- interfere with the running Codex desktop instances;
- add automatic paste retries (the lost-paste issue stays open);
- bundle M2-06 or any unrelated change.

## 7 · Report

Use the §14 format. Include:
- the starting head, the M and H SHAs, and the SHAs of commits A–E;
- the §1.2 checks;
- per-task diffs, tests and results;
- the §4.1 results against the baseline;
- W1–W15 with evidence paths, and W10 stated as UNRESOLVED (M2-06) where it applies;
- NOT RUN with reasons: T2, T3, M0-N, native shell;
- deviation-log changes;
- the delegation record (§8);
- open questions. If the kit and these documents don't answer something, stop and ask. Don't make design decisions.

## 8 · Delegation plan (Design Director)

Each task runs as its own local Codex process, with an explicit model and effort for that run (`-m`, `-c model_reasoning_effort=…`). The CLI prints the model, provider, sandbox and effort it ran with; that header is recorded. A task is escalated only for the reason stated in its record.

| Task | Scope | Level | Model / effort (initial) |
|---|---|---|---|
| T2 | Windows baseline (§1.1), before authorisation | L2 | `gpt-6.2-sol` / medium (done) |
| T3 | Dedicated test venv and Python baseline, before authorisation | L2 | `gpt-6.2-sol` / medium (done) |
| T4 | Recapture determinism diagnosis, before authorisation | L3 | `gpt-6.2-astra` / high (done) |
| T5 | GPU-raster determinism matrix, before authorisation | L4 | `gpt-6.2-astra` / max (done) |
| T6 | WebView2 attach harness (local tooling) and suite runs, before authorisation | L4 | `gpt-6.2-astra` / max (done) |
| T7 | Capture containment and acceptance-environment runs, before authorisation | L4 | `gpt-6.2-astra` / max, Fast (done) |
| I1 | §1.2 merge, checks, commit H | L2 | `gpt-6.2-sol` / medium |
| I2 | V1 + V2 + V3, commits A and B, static tests | L2 | `gpt-6.2-sol` / medium |
| I3 | V5 attach harness (port the reference tooling, including `prepareCapture`), commit C | L3 | `gpt-6.2-astra` / high |
| I4 | V4 footer regression test, commit D | L3 | `gpt-6.2-astra` / high |
| I5 | §4.2 browser run, attached to the Design Director's host | L2 | `gpt-6.2-sol` / medium |
| I6 | V6 docs and static evidence, commit E | L1 | `gpt-6-luna` / low |
| Fixes | targeted, per finding | L2–L4 | escalate by cause; L4 (`gpt-6.2-astra` / xhigh or max) only for cross-module reliability problems |

Tasks run **one at a time**: every task writes to the same branch and some share files.
