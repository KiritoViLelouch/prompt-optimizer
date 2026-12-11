# PO 2.4: implementation status and M2/M3 work-order addendum

**Owner of this file:** the Design Director. **As of:** 2026-12-10, updated for **Design Kit 2.4.2**.

**Current step: update M2 in PR #24 to Design Kit 2.4.2, following `docs/ui-2.4/HANDOFF-2.4.2.md`, once the owner authorises it.** M0 and M3 are done; do not redo them. M4 does not start.

**Execution (owner decision, 2026-12-10):**
- PO is a Windows desktop application.
- **Local Windows Codex** implements and runs the static, build, Python and web tests in an isolated clone.
- The **Design Director** delegates the tasks, reviews them and coordinates WebView2 visual acceptance.
- No Codex Cloud, Linux, macOS, WSL or Docker runs.
- `HANDOFF-2.4.1.md`, `CODEX_CLOUD_LAUNCH_PROMPT.md` and §6 below are history.

This file **supersedes** the sequencing and status parts of `design/po-2.4/handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md` (the "work order") and the launch prompt `design/po-2.4/handoff/CODEX_CLOUD_LAUNCH_PROMPT.md`. Both stay as they are, because `design/po-2.4/` is the frozen Design Kit. Their copies in `design/po-2.4.1/handoff/` and `design/po-2.4.2/handoff/` are carried over unchanged and still name `design/po-2.4/`: for M2, read every such path as `design/po-2.4.2/`. Everything else in the work order still applies: design rules, surfaces, functionality to preserve (§8), visual acceptance (§9) and reporting (§14). Where this file and the work order differ, this file wins.

## 1 · Current state (verified)

| Item | State | Ref |
|---|---|---|
| **Design Kit 2.4.2** | **M2 visual authority** (owner-approved 2026-12-10). Change from 2.4.1: DR-2.4.2 Option P, the detail footers group their trailing items in `.foot-end` and may wrap. Decisions E1–E4 in `design/po-2.4.2/docs/14-revision-2.4.2.md`. | `design/po-2.4.2/` (merged unchanged from `design/po-2.4.2-kit` `a033ab3`; manifest 306 entries) |
| Design Kit 2.4.1 | Frozen. Superseded for M2 by 2.4.2 (owner-approved 2026-12-10). Changes from 2.4: DR-2.4.1-A (Appearance preview capsule) and DR-2.4.1-B (Providers detail). Decisions D1–D7 in `design/po-2.4.1/docs/13-revision-2.4.1.md`. | `design/po-2.4.1/` (imported unchanged from `design/po-2.4.1-kit` `1bbcb34`; manifest 295 entries) |
| Design Kit 2.4 | Frozen. Historical reference; superseded for M2 by 2.4.1, then 2.4.2. | `design/po-2.4/` (from `design/po-2.4-kit` `0f6f242`; manifest 286 entries) |
| **M0** integration baseline | **Done** (Design Director, 2026-12-10). Do not redo it. | `integrate/po-2.4-baseline` **`42c8ce2`**; report `docs/ui-2.4/M0-INTEGRATION-REPORT.md` |
| M0-N native re-acceptance | Not run (Windows, local) | n/a |
| M1 Windows spikes | Tier A and R1/R3 follow-up done: S5 pass; S1 has a stable WebView2 reference (0.000 % between runs; text 0–2.5 CSS px off headless Edge); desktop glass **NOT RUN** (no faithful capture); Tier B not run; **W1 vs W2 undecided**. Does not block M2/M3. | local `spike/po-2.4-m1`, `spikes/M1-TIER-A-REPORT.md` |
| **T1 source parity** | **Rule amended and approved** (2026-12-10, D4): Gate A same-engine exact; Gate B golden HTML with the confirmed measured-property normalisation only. Golden HTML stays immutable. | `HANDOFF-2.4.1.md` U2; `docs/ui-2.4/tools/t1-normalize.js` |
| **T2 visual acceptance** | **Official methodology approved** (2026-12-10) and **unchanged** by 2.4.1 (D5) and 2.4.2; its tooling is still open | `docs/ui-2.4/T2-VISUAL-ACCEPTANCE.md` |
| **M2** web UI package | **Updated to kit 2.4.1** in draft PR #24 (`feat/po-2.4-ui` `a57c715`). **Next, after owner authorisation: update in place to kit 2.4.2** (tasks V1–V7). | `HANDOFF-2.4.2.md`; this file §3 |
| **M3** bridge contract | **Done** in draft PR #24 (`0a87cf1`). Do not rebuild, extend or touch it for 2.4.2 (V8). | `M3-REPORT.md` on `feat/po-2.4-ui`; this file §4 |
| M4 native shell | **Do not start.** It waits for the W1/W2 decision. When it starts, Liquid Glass must fail closed (D3, `HANDOFF-2.4.2.md` §3). | n/a |
| M5–M8 | Not started | n/a |

**Baseline composition:** AOI 2.3F `7a97eba` + Dot-first `85d7991` + 2.2 replace recovery `d04f8a0` + kit `0f6f242`.

**Baseline tests:**
- Run with `QT_QPA_PLATFORM=offscreen PYTHONUTF8=1 python -m unittest discover -s tests -p "test_*.py"`.
- Result: 331 tests, 3 failures and 7 errors, **all pre-existing** on their source branches. They are:
  - 6 AOI `sqlite3.OperationalError: unable to open database file` errors;
  - `test_windows_pump_registers_and_processes_on_one_worker`;
  - the Dot-first tests `test_escape_outside_busy_and_settings`, `test_passive_hybrid_never_reads_clipboard_requests_models_or_learns` and `test_first_run_waits_for_mode_and_compact_starts_one_candidate`.
- Report any change to this set. Never "fix" a test by weakening it.
- **For the 2.4.2 update** this M0 set is history. The comparison baseline is the Windows run at the PR head `a57c715` (`HANDOFF-2.4.2.md` §1.1).
  - It used the dedicated test venv `po-2.4.2-testenv` and a disposable profile whose `TEMP` is writable by Python.
  - Result: 352 tests, 349 passed, the 3 known Qt/Dot-first identities, and M3 21/21.
  - The 6 AOI errors are environmental: `python.exe` may not create files under `%LOCALAPPDATA%\Temp` on the reference PC.

## 2 · Branch rules

- **`feat/po-2.4-ui` already exists** (draft PR #24). Continue on it; never recreate, rebase or reset it. For kit 2.4.2, merge `design/po-2.4.2-kit` (`a033ab3`) into it with a normal merge commit, add the approved handoff documents, then commit the update as its own series (`HANDOFF-2.4.2.md` §1.2, §5.1). (History: for kit 2.4.1, `handoff/po-2.4.1` was merged the same way.)
- (History: `feat/po-2.4-ui` was created from `integrate/po-2.4-baseline`, the M0 baseline `42c8ce2` plus the handoff commits.)
- Push only `feat/po-2.4-ui`, fast-forward, by the Design Director, with the owner's authorisation. Local Codex never pushes. PR #24 stays a draft. **Never merge** anything, and never open a replacement PR.
- Never push to `main`, `integrate/po-2.4-baseline`, `feat/prompt-optimizer-2.2`, `fix/aoi-2.3f-real-world-learning`, `feat/dot-first-ui`, `design/po-2.4-kit`, `design/po-2.4.1-kit`, `design/po-2.4.2-kit` or `handoff/po-2.4.1`. No force-push, tags, releases or deploys.
- **Never edit `design/po-2.4/`, `design/po-2.4.1/` or `design/po-2.4.2/`**, including their renders and golden HTML.

## 3 · M2: web UI package (as work order §5, unchanged in substance)

**Kit version:** since 2.4.2, every `design/po-2.4/` path in this section means `design/po-2.4.2/`, and T1 follows the amended rule (D4, `HANDOFF-2.4.1.md` U2). The 2.4.2 update tasks (V1–V8) are in `HANDOFF-2.4.2.md`. The 2.4.1 update tasks (U1–U8) are in that file.

Build `ui/web/` from the kit exactly as §5 describes:
- `tokens.css` and `components.css` byte-identical, with a sha256 check in tests;
- mechanical ES-module conversion of the kit builders, with every non-mechanical edit listed;
- `src/surfaces/*` renderers from view model to kit builder;
- Storybook equals the kit;
- one JSON fixture per designed state, including the Batch 2.5 states: streaming, errors, onboarding, History & Advanced, High Contrast;
- **T1 source parity:** Gate A (same engine, exact) and Gate B against `design/po-2.4.2/renders/golden-html` (§9.2 as amended in `HANDOFF-2.4.1.md` U2);
- the audit and pseudo-locale checks (§9.6);
- the contrast check.

**Material, M2-specific:**
- `host.css` may set `[data-host="desktop"] … { backdrop-filter: none }` exactly as §5.2(a) says. The desktop material comes from the shell, not from the page.
- **Do not implement any desktop glass in the page.** CSS `backdrop-filter` only blurs page content; it cannot see the desktop.
- Linux screenshots in earlier evidence are history and self-regression only. No new Linux runs.
- Visual acceptance on Windows (T2) follows `docs/ui-2.4/T2-VISUAL-ACCEPTANCE.md`, which replaces work order §9.3. T2 remains NOT RUN until its tooling exists; 2.4.2 acceptance is WebView2-based (`HANDOFF-2.4.2.md` §4).

## 4 · M3: typed Python bridge contract (shell-agnostic)

**Goal:** a versioned, typed contract and a Python adapter that drives the web surfaces from today's core events, tested against a fake shell. It must not presuppose how the native shell is built (W1 composition or W2 DWM), so nothing here becomes hard to change after M1.

**In scope:**
1. **Schemas** (JSON Schema, `contract_version` = semver) for:
   - every view model: toast/outcome, gate, result incl. B25 states, capsule menu, tab/capsule, review, settings incl. History & Advanced, memory, onboarding;
   - intents (page → Python);
   - shell RPC and events, as in work order §4: `surface.show/update/hide`, `theme.set`, `locale.set`, `intent`, `surface.closed`, `surface.focus_changed`, `display.changed`, `shell.ready`.
2. **Typed Python models** (dataclasses or TypedDict) generated from, or tested against, the schemas, with validation on both directions. Unknown fields or versions are refused (fail closed).
3. **`src/ui/web_runtime.py`:** an adapter that consumes the **existing** core UI events. The core posts these tuples to `_ui_sink`:
   - `picker`, `picker_update`, `session_event`, `picker_gate`, `picker_gate_failed`, `replace_outcome`, `undo_offer`, `undo_result`, `fresh_selection`, `chip_busy`, `chip_track`, `close_picker`, `settings`, `onboarding`, `prediction`, `provider_result`.

   It maps them to view models. It calls the core's existing functions for intents, exactly as `src/ui/qt/runtime.py` does today.
4. A **transport interface** (`ShellTransport`: `send(message)`, `on_message(callback)`, `close()`), plus:
   - a JSON-RPC 2.0 / NDJSON codec that knows nothing about the transport;
   - an **in-memory fake shell** for tests.
5. **Outcome mapping, explicit and tested; the UI never infers an outcome:**

   | Core `replace_outcome` kind | Contract toast `kind` |
   |---|---|
   | `verified` | `verified` |
   | `not_replaced` | `notreplaced` |
   | `unconfirmed` | `unconfirmed` |
   | `copy_only` | `copyonly` |
   | `paste_error` | `failed` |

   `copied` and `undo_token` pass through unchanged. An Undo token appears only for `verified`.
6. **State-machine tests** covering every §8 behaviour at the adapter level, using the fake shell (see §5 below).

**Deliberately NOT locked in M3. Leave these open, behind interfaces, with a TODO pointing at M1:**
- the real transport (the §4 named pipe is the *proposed* transport; implement no pipe and no process launch);
- the shell process model and its start and restart policy;
- window creation, placement implementation and DPI handling;
- the material: `theme.set` carries `glass_preset`, `transparency` and `high_contrast` as plain data; how the shell renders glass (HostBackdropBrush or DWM backdrop) is not part of the contract;
- the WebView2 pool and warm-up;
- anything in C#.

**Must not change in M3:**
- the Qt UI (`src/ui/qt/*`) and the Tk fallback;
- the Replace path in `src/prompt_optimizer_clipboard.py`;
- Dot-first (`src/dot_trigger.py`, `src/ui/qt/dots.py`);
- AOI.

`ui_backend` may be added to config with default `"qt"`. Nothing may select `"web"` at runtime yet. The adapter is test-only until M4/M5.

## 5 · Safeguards the adapter tests must prove (in addition to work order §8)

These come from the M0 merge (`docs/ui-2.4/M0-INTEGRATION-REPORT.md`). The adapter must route Replace through the **existing** `_apply_choice` and must never reimplement it:

1. **Replace order:**
   - Dot-first editor check;
   - the selection must equal the draft;
   - the editor check again immediately before the paste;
   - **one** Ctrl+V;
   - a bounded readback decides `verified` / `not_replaced` / `unconfirmed`;
   - every failed pre-paste check ends as copy-only, with nothing written.
2. **Editor validator lifecycle:**
   - the picker's `validate_editor` (from Dot-first) is passed to Replace;
   - it is cleared on dismiss and Reopen;
   - it is dropped when a fresh selection comes from a different editor.
3. **AOI:**
   - outcomes `verified_paste` / `not_replaced` / `paste_unconfirmed` / `clipboard_fallback` / `error`;
   - `not_replaced` is **never** adoption;
   - the dismiss evidence is posted before keep-for-Reopen.
4. **Clipboard gate:**
   - nothing is sent before the user confirms;
   - Dot-first entries never reach the gate and never read the clipboard.
5. **Reopen:**
   - no model call;
   - no target;
   - Replace is disabled until *Use selection*;
   - the capsule Settings segment opens the Reopen menu while a result is kept.
6. **Dot-first entries** hide while the picker, the Reopen menu or the gate is shown.
7. **No automatic paste retry anywhere.** "Copied" and "applied" are shown only after verification. The lost-paste issue stays open.
8. **Clipboard contents, prompts, keys and provider responses are never logged or printed.** This includes test output: use fixture text only.

## 6 · Codex Cloud environment (history)

**Not used from 2026-12-10:** the default executor is local Windows Codex (see the top of this file). The text below is kept as history.

**Updated 2026-12-10.** The owner has a published Codex Cloud environment for `KiritoViLelouch/prompt-optimizer` and submits tasks themselves. (The Design Director's local CLI is signed in to a workspace that can't see it; that doesn't mean the environment is missing.)

**Environment needs:**
- Python 3.12 with `requirements-qt.txt`, for offscreen Qt tests;
- Node 20+ with esbuild, for M2;
- no secrets;
- internet access off after setup.

## 7 · Reporting

Use work order §14, once per milestone. Also include:
- the full test-suite result against the baseline set in §1;
- for M3, the contract version and the list of items left open for M1.
