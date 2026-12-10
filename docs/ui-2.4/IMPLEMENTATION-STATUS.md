# PO 2.4: implementation status and M2/M3 work-order addendum

**Owner of this file:** the Design Director. **As of:** 2026-12-10.

This file **supersedes** the sequencing and status parts of `design/po-2.4/handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md` (the "work order") and the launch prompt `design/po-2.4/handoff/CODEX_CLOUD_LAUNCH_PROMPT.md`. Both stay as they are, because `design/po-2.4/` is the frozen Design Kit. Everything else in the work order still applies: design rules, surfaces, functionality to preserve (§8), visual acceptance (§9) and reporting (§14). Where this file and the work order differ, this file wins.

## 1 · Current state (verified)

| Item | State | Ref |
|---|---|---|
| Design Kit | **Final and frozen** | `design/po-2.4/` (from `design/po-2.4-kit` `0f6f242`) |
| **M0** integration baseline | **Done** (Design Director, 2026-12-10). Do not redo it. | `integrate/po-2.4-baseline` **`42c8ce2`**; report `docs/ui-2.4/M0-INTEGRATION-REPORT.md` |
| M0-N native re-acceptance | Not run (Windows, local) | n/a |
| M1 Windows spikes | Tier A and R1/R3 follow-up done: S5 pass; S1 has a stable WebView2 reference (0.000 % between runs; text 0–2.5 CSS px off headless Edge); desktop glass **NOT RUN** (no faithful capture); Tier B not run; **W1 vs W2 undecided**. Does not block M2/M3. | local `spike/po-2.4-m1`, `spikes/M1-TIER-A-REPORT.md` |
| **T2 visual acceptance** | **Official methodology approved** (2026-12-10); its tooling is still open | `docs/ui-2.4/T2-VISUAL-ACCEPTANCE.md` |
| **M2** web UI package | **Start now** (Codex Cloud) | this file §3 |
| **M3** bridge contract | **Start now, contract and adapter only** (Codex Cloud) | this file §4 |
| M4 native shell | **Do not start.** It waits for the W1/W2 decision. | n/a |
| M5–M8 | Not started | n/a |

**Baseline composition:** AOI 2.3F `7a97eba` + Dot-first `85d7991` + 2.2 replace recovery `d04f8a0` + kit `0f6f242`.

**Baseline tests:**
- Run with `QT_QPA_PLATFORM=offscreen PYTHONUTF8=1 python -m unittest discover -s tests -p "test_*.py"`.
- Result: 331 tests, 3 failures and 7 errors, **all pre-existing** on their source branches. They are:
  - 6 AOI `sqlite3.OperationalError: unable to open database file` errors;
  - `test_windows_pump_registers_and_processes_on_one_worker`;
  - the Dot-first tests `test_escape_outside_busy_and_settings`, `test_passive_hybrid_never_reads_clipboard_requests_models_or_learns` and `test_first_run_waits_for_mode_and_compact_starts_one_candidate`.
- Report any change to this set. Never "fix" a test by weakening it.

## 2 · Branch rules

- Create **`feat/po-2.4-ui` from the head of `integrate/po-2.4-baseline`**. That head is the M0 baseline `42c8ce2` plus the handoff commit that adds this file. M2 and M3 commit there, each as its own commit series.
- Push only `feat/po-2.4-ui`. Opening a draft PR into `integrate/po-2.4-baseline` is allowed. **Never merge** anything.
- Never push to `main`, `integrate/po-2.4-baseline`, `feat/prompt-optimizer-2.2`, `fix/aoi-2.3f-real-world-learning`, `feat/dot-first-ui` or `design/po-2.4-kit`. No force-push, tags, releases or deploys.
- **Never edit `design/po-2.4/`.**

## 3 · M2: web UI package (as work order §5, unchanged in substance)

Build `ui/web/` from the kit exactly as §5 describes:
- `tokens.css` and `components.css` byte-identical, with a sha256 check in tests;
- mechanical ES-module conversion of the kit builders, with every non-mechanical edit listed;
- `src/surfaces/*` renderers from view model to kit builder;
- Storybook equals the kit;
- one JSON fixture per designed state, including the Batch 2.5 states: streaming, errors, onboarding, History & Advanced, High Contrast;
- **T1 source parity** against `design/po-2.4/renders/golden-html` (§9.2);
- the audit and pseudo-locale checks (§9.6);
- the contrast check.

**Material, M2-specific:**
- `host.css` may set `[data-host="desktop"] … { backdrop-filter: none }` exactly as §5.2(a) says. The desktop material comes from the shell, not from the page.
- **Do not implement any desktop glass in the page.** CSS `backdrop-filter` only blurs page content; it cannot see the desktop.
- Linux screenshots are self-regression only.
- Visual acceptance on Windows (T2) follows `docs/ui-2.4/T2-VISUAL-ACCEPTANCE.md`, which replaces work order §9.3. Cloud does not run T2.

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

## 6 · Codex Cloud environment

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
