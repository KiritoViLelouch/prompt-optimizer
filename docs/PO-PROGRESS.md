# Prompt Optimizer: progress ledger

**This is the canonical, repository-grounded status of PO development.** It is updated at every meaningful milestone, and the newest entry wins over older status files:
- `docs/ui-2.4/IMPLEMENTATION-STATUS.md` (2.4.2 sequencing, now historical);
- the milestone reports in `docs/ui-2.4/`.

**Last updated:** 2026-12-11, by the Design Director (Claude).

**Ledger branch:** the newest work branch, now `feat/po-2.4-m4-shell` (local, built on `feat/po-2.4-ui`). On GitHub, PR #24 (`feat/po-2.4-ui`) is a draft and has not been merged.

## At a glance

| Item | State |
|---|---|
| **Current phase** | PO 2.4 UI redesign. M2 (web UI package on Design Kit 2.4.2) and M3 (typed bridge) are done. **M4, the native Windows shell, is in progress: M4.0 is done** ([decision](ui-2.4/M4-ARCHITECTURE-DECISION.md)). |
| **Desktop UI backend in the running app** | **Qt (PySide6), with the Tk fallback.** There is no `ui_backend` switch in the code yet. The redesigned web UI is **not** used by the application. |
| **Latest verified commit** | **`3e5ba9a`** (M4.0) on local branch `feat/po-2.4-m4-shell`, on top of `61a347c` (this ledger and the M4 decision). On GitHub: `feat/po-2.4-ui` at `cf76a3c`, pushed 2026-12-11. `61a347c` and `3e5ba9a` are not pushed. |
| **Base branches** | `integrate/po-2.4-baseline` `e7cce18` (M0 baseline `42c8ce2` plus handoff commits). `main` is untouched. |
| **Target platform** | Windows 11 only (owner decision, 2026-12-10). No Linux or macOS runs. |

## Milestones (M0–M8)

| # | Milestone | Status | Evidence |
|---|---|---|---|
| M0 | Integration baseline: AOI 2.3F + Dot-first + 2.2 recovery | **Done.** Implemented and tested offscreen. | `docs/ui-2.4/M0-INTEGRATION-REPORT.md` |
| M0-N | Native Windows re-acceptance of the baseline | **NOT RUN** | — |
| M1 | Windows spikes S1–S6 | **Partly done.** S5 PASS (warm pool). S1: stable WebView2 reference. S2 glass NOT RUN. S3/S4 NOT RUN (need real input). S6 NOT RUN (single monitor). The **W1/W2 decision is made: W1** (2026-12-11). | `spikes/M1-TIER-A-REPORT.md` on local branch `spike/po-2.4-m1` (not pushed); [decision](ui-2.4/M4-ARCHITECTURE-DECISION.md) |
| M2 | Web UI package (`ui/web`) from Design Kit 2.4.2 | **Done and verified in WebView2 158.** Lives in the repository as a package only; not integrated into the app. | `docs/ui-2.4/M2-REPORT.md` (2.4.2 section) |
| M3 | Typed bridge contract 1.0.0 and Python adapter | **Done.** The adapter is **test-only**, with a fake shell. | `docs/ui-2.4/M3-REPORT.md` |
| M4 | Native Windows shell (W1: C# + WebView2 composition) | **In progress.** **M4.0 done** (`3e5ba9a`): `shell/PromptOptimizer.Shell` builds offline with 0 warnings; self-test 10/10 twice. M4.1 (Python transport) is next, then M4.2 (budgets, focus). | [decision](ui-2.4/M4-ARCHITECTURE-DECISION.md), `shell/README.md` |
| M4-G | Desktop glass (HostBackdropBrush) | **Not started.** Needs an owner package approval. Until then, Glass fails closed to solid tokens (D3). | — |
| M5 | Surfaces behind `ui_backend="web"` (toast first) | Not started | — |
| M6 | Native visual acceptance (T3) | Not started | — |
| M7 | Native functional acceptance | Not started | — |
| M8 | Release readiness, owner switch of the default | Not started | — |

## How far each piece has got

| Functionality | Implemented | Tested | Integrated in the app | Enabled by default | Released |
|---|---|---|---|---|---|
| Existing PO core: hotkeys and XBUTTON2, optimize selection, Replace with readback and Undo, Dot-first, AOI learning, Intent Guard, profiles, providers, history | Yes | Python suite (352 tests on Windows offscreen; 3 known failures) | Yes | Yes (Qt UI) | Earlier 2.x versions as distributed; nothing new released |
| Redesigned web UI (`ui/web`, kit 2.4.2) | Yes | Yes: WebView2 158 acceptance | **No** | No | No |
| Typed bridge (`ui/contract`, `src/ui/web_runtime.py`) | Yes | Yes: 21 M3 tests | **No** (test-only) | No | No |
| Native shell (W1), M4.0 skeleton | Yes | Yes: self-test 10/10, details below | **No** (nothing starts it yet) | No | No |
| `ui_backend` config switch | No | — | — | — | — |

**The normal desktop application has gained no new user-visible functionality from the 2.4 work yet.** The first opt-in change is M5.1, the redesigned outcome toast with `ui_backend="web"`.

## Latest verified test results

**WebView2 acceptance,** 2026-12-11, at `a53c084` (code identical to `cf76a3c`). Run `impl-i5-acceptance-1`: Windows 11 10.0.26200, WebView2 158.0.4370.61, GPU raster on.

| Check | Result |
|---|---|
| Footer regression | 153/153 |
| T1 Gate A | 90/90 |
| T1 Gate B | 90/90 |
| Negative control | 11/11 |
| Fixture parity | 84 fixtures, 0 differences |
| Overflow | 0 of 3,660 |
| Appearance | 45/45, margin ≥ 16 px |
| Contrast | minimum 8.898:1 |
| Recapture | 5/5 |
| Live bridge test | pass |
| **Padding (W10)** | **UNRESOLVED (M2-06)**, 30 findings, all of the M2-06 pattern |

**Static (no browser):** `npm run test:static` 2/2 (CSS digests and footer markup).

**Python:** dedicated venv, disposable profile.

| Suite | Result |
|---|---|
| Full suite | 352 tests. 3 known failures, 0 new: `test_qt_migration…test_windows_pump_registers_and_processes_on_one_worker` (ERROR) and two `test_dot_first.DotQtTests` tests (FAIL). |
| M3 (`tests/test_web_runtime.py`) | 21/21 |

**Native shell M4.0 self-test**, 2026-12-11, `3e5ba9a`, WebView2 158.0.4370.61, 175 % DPI: **10/10, twice, by the Design Director** after a clean offline rebuild (0 warnings).
- Per-Monitor-v2 awareness;
- no-activate, tool-window and topmost styles;
- `WM_MOUSEACTIVATE` answers `MA_NOACTIVATE`;
- the foreground window is unchanged;
- `shell.ready` arrives with contract 1.0.0;
- the verified-toast fixture renders in 120–129 ms;
- a page intent reaches the pipe;
- external navigation and requests are blocked;
- `contract_version` 9.9.9 fails closed (-32600, pipe closed, exit 3);
- no WebView2 process is left after exit.

The surface stayed off-screen, and no OS input was injected.

**Not run:**
- T2 (its tooling is missing);
- T3 and native shell checks;
- M0-N;
- real focus, paste and DPI on the native desktop.

## Known unresolved issues

| ID | Issue | State |
|---|---|---|
| M2-06 | The padding audit counts `code.i` chips hidden by a line clamp in `result-detail-filtered.json` (30 findings). Nothing visible overflows (0 px measured in WebView2). | **Open, tracked separately.** Recommendation below. |
| — | Lost-paste issue: a paste can occasionally be lost | Open. No automatic paste retries, by rule. |
| — | 3 known Python failures (Qt pump, two Dot-first Qt tests) | Baseline, unchanged since before 2.4.2 |
| M3 | Retry-After and provider-specific error details need core metadata before the live web rollout | Open (M5) |
| M1 | Desktop glass, real-click focus, click-through and multi-monitor DPI are unverified | Open (M4 / M4-G) |

## M2-06 recommendation

The correction proposal (`docs/ui-2.4/M2-06-AUDIT-CORRECTION-PROPOSAL.md`) is sound:
- it clips each measured box by its clipping ancestors and measures only what is visible;
- the 0.5 px tolerance and the strict assertion stay unchanged;
- there is no allow-list or filter;
- the hidden boxes are kept as `hiddenByClip` evidence;
- it requires self-tests, including the existing positive control.

Genuine visible overflow stays a failure.

**Recommendation:**
- Implement it as its own small commit (OpenCode, DeepSeek V4.1 Flash) **as soon as the owner authorises it**.
- It blocks nothing in M4.
- It must land **before M5 reaches the result surface**, so that W10 can pass cleanly there.

## Open owner decisions

1. **Authorise the M2-06 audit correction**, as a separate commit.
2. **Approve `Microsoft.Windows.SDK.NET.Ref`** (and choose a saturation approach) for M4-G desktop glass. Not needed for M4.0–M5.
3. **Commit the 2.4.2 acceptance evidence** into `docs/ui-2.4/evidence/m2-2.4.2/` (handoff §5.3).
4. **Update PR #24's title** to name the 2.4.2 update; it stays a draft.
5. **Run the short manual checks** when M4.2 is ready: real click focus with Notepad and VS Code, and click-through.

Standing rules:
- never merge PR #24;
- no release or deploy;
- the default stays Qt until M8.

## Next recommended milestone

**M4.1, the Python transport:**
- a new `src/ui/web_shell.py` starts `PromptOptimizer.Shell.exe`, connects to its pipe, and drives the unchanged M3 codec and adapter;
- a crash, timeout or contract mismatch → Qt fallback;
- tests against the real shell.

After that come M4.2 (budgets and focus), then M5.1 (redesigned toast, opt-in). See the [decision](ui-2.4/M4-ARCHITECTURE-DECISION.md).

## OpenCode model usage and routing history

**Policy (owner, 2026-12-11):**
- OpenCode Go is the primary delegated-coding channel.
- Default `opencode-go/deepseek-v4.1-flash`. Escalate to `deepseek-v4-pro`, `kimi-k3.1-pro` or `glm-5.4` only on failed verification.
- No GPT or Claude models for delegated coding. No Astra Max by default.

The model never commits. The Design Director reviews, verifies and commits.

| Date | Task | Model | Result | Time | Tokens (input / output / reasoning) |
|---|---|---|---|---|---|
| 2026-12-11 | P1 pilot: `.gitattributes` and digest preflight | deepseek-v4.1-flash | Accepted; became commit A | ~2 min | 26,167 / 4,639 / 2,837 |
| 2026-12-11 | I2: kit 2.4.2 path, static test (B) | deepseek-v4.1-flash | First attempt | 207 s | 82,666 / 7,115 / 8,169 |
| 2026-12-11 | I3: WebView2 attach harness (C) | deepseek-v4.1-flash | First attempt | 989 s | 144,075 / 22,401 / 34,857 |
| 2026-12-11 | I4: footer regression test (D) | deepseek-v4.1-flash | First attempt; +2 count assertions by the DD | 425 s | 99,776 / 15,959 / 23,100 |
| 2026-12-11 | I6: report and deviation log (E) | deepseek-v4.1-flash | First attempt | 90 s | 38,662 / 4,601 / 2,630 |
| 2026-12-11 | M4.0: native shell skeleton (C#, WebView2 composition, pipe) | deepseek-v4.1-flash | First attempt; it fixed its own pipe-framing bug | 1,499 s | 189,316 / 33,215 / 67,312 |

- OpenCode reports $0.00 per step on the Go subscription. Quota consumption is not visible in the CLI.
- **Earlier (2026-12-10):** before the owner's switch away from GPT, Codex models ran the preparation tasks: `gpt-6.2-sol` for T2/T3, and `gpt-6.2-astra` for T4–T7 (T5–T7 at max effort).

## Update log

- **2026-12-11:** M4.0 shell skeleton committed (`3e5ba9a`, local) and verified 10/10 twice.
- **2026-12-11:** ledger created. 2.4.2 M2 update implemented, verified and pushed (`cf76a3c`). W1 decided for M4.
