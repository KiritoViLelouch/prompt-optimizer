# Implementation plan — core workflow first (revision 3)

> **Status, 10 Dec 2026:**
> - P1 and P2 are implemented, accepted natively, and merged locally into `feat/prompt-optimizer-2.2` (`d04f8a0`; not pushed or released). See [10-final-acceptance.md](10-final-acceptance.md).
> - The lost-paste issue stays open ([09](09-lost-paste-comparison.md)).
> - P3 "What's applied" is next in line.

Scope after review 1: **P1 Clear Replace outcomes** and **P2 Recover the last result**. "What's applied" (P3) moves to a later pass. Code references are to checkpoint `9369995` ("Add local intent checks, safe undo, profiles and style preferences", 8 Dec 2026, on `origin/feat/prompt-optimizer-2.2`).

**Changes in revision 3 (review 2):**

- **Replace re-check.** Replace re-checks the target. If focus or the selection moved, even to another editor, nothing is written, the result is copied and Reopen is offered. The prototype now behaves this way, matching `_apply_choice`.
- **Expanded picker.** It gets a **Back to compact** path for confirming a fresh selection.
- **Reopen entry points.** First release: **the failure toast and the existing capsule** only. **Tray and hotkey are deferred.**
- **Zero calls are observable.** A new fixture-only call counter (T1) makes "zero generation calls" checkable before clipboard confirmation and on reopen. Tasks are renumbered accordingly.

## T0 · Baseline check — done, isolated

| Item | Result |
|---|---|
| Source | `git archive 9369995` exported to a scratch folder. No worktree was created and the repo wasn't touched. |
| Relation to `main` | `9369995` is **not** an ancestor of `main` (`e5cb0fb`). It *is* contained in every 2.3 branch, including `fix/aoi-2.3f-real-world-learning`. It has `undo_replacement.py`, `windows_edit.py`, `intent_guard.py` and the Qt picker; `main` has none of them. |
| Environment | Windows 11. PySide6 6.8.3 from the existing `prompt-optimizer-v21-windows` venv. `QT_QPA_PLATFORM=offscreen`. `APPDATA` and `LOCALAPPDATA` redirected to a scratch folder. |
| Offline suite, UTF-8 mode (`-X utf8`) | **PASS, 79/79, twice** (36 s and 41 s). |
| Offline suite, default locale | 77/79. 1 ERROR: `test_prompt_optimizer_21.py:265` reads JSON with the locale codec (GBK on this machine). That's a test portability bug, not an app bug. 1 FAIL: `test_capsule_independent_hits_busy_and_alpha`, which then passed 3/3 alone and in both full UTF-8 runs. Treat it as a timing flake to watch. |
| `scripts/check_ui_locales.py` | **PASS**: 273 bilingual keys. |
| Design-lock captures (XCB), benchmark, native Windows, real API | **NOT RUN**. XCB needs Linux/X11. Windows-native acceptance is the separate brief (`07`). |

**Rule for every task:** run the suite on Windows with `-X utf8`, and with Qt offscreen.

## What the code does today, and the changes

| Moment | Today at `9369995` | Change |
|---|---|---|
| Capture | `process_selection`: if Ctrl+C copies nothing, `draft = … else before`, which is the existing clipboard. The target is set to `None` and generation starts immediately. | **P1a:** the clipboard text is shown first and **nothing is sent** (no session, cache lookup, model call or prediction) until the user confirms. A result that came from the clipboard has Replace disabled; Copy works. |
| Before Replace | No target is shown. | **P1b:** a target row: "Replaces your selection in *{app}*". No Undo promise. |
| At Replace | `_apply_choice` re-copies the selection in the captured control and compares it with the draft, then checks the focused control is still the target. If either fails, it copies the result and writes nothing. | **Unchanged logic**, clearer outcome. Moving focus or the selection, including into another editor, gives **copy-only**: neither editor changes, the result is on the clipboard and Reopen is offered. |
| After Replace | `_apply_choice` shows `undo_review` + Undo when the readback token exists. Otherwise it shows `applied` ("Replacement pasted."), `replace_copied` (2.2 s) or `paste_error`. | **P1b:** three named outcomes plus one edge case. Undo is still offered **only** with a token from `_confirm_undo`. Failure toasts last 8 s and carry Reopen. |
| Close | `dismiss_picker` calls `session.close()`, which clears candidates and versions, then `deleteLater()`. | **P2:** pending generation is cancelled. The picker is hidden, not deleted, and the session stays open for 10 min in memory. |
| Reopen | Not available. | **P2:** from the **failure toast** or the **existing capsule** (Settings opens "Reopen last result · Settings" while a result is kept). Restores candidates, versions and feedback **without a model call**. Replace needs a **fresh, explicit selection** ("Use selection" in the compact picker), with no clipboard fallback, and shows the target before writing. |
| Expanded picker | Takes focus. Has `back_compact` ("Back to compact"); switching to compact restores focus to the editor. | With no valid target, it shows "Replace needs a fresh selection…" and a **Back to compact** button. Replace stays disabled there. |

## Tasks

Run them in order. T2–T4 touch `prompt_optimizer_clipboard.py` and `ui/qt/runtime.py`, so all four go to **one Codex agent, one commit per task**.

| # | Task | Depends on | Key acceptance checks (full list in `06`) |
|---|---|---|---|
| T1 | Fixture call counter (test-only) | T0 | `tests/windows_ui_fixture.py` counts sessions, model calls and cache lookups and publishes counts only. A normal run increments it (positive control). No production code changes. |
| T2 | P1a clipboard-fallback gate | T1 | A spy proves no session, model, cache or prediction call before confirmation. Confirm runs the normal flow with `target=None`. Replace is disabled for clipboard results. The Tk / no-picker path sends nothing. |
| T3 | P1b target row and outcome reporting | T2 | One test per outcome checks the string key, tone, duration and action. Focus moved to another control gives copy-only. Undo appears only with a token. The target name is the executable's friendly name, never a window title. EN/ZH keys pass the locale check. |
| T4 | P2 recover the last result | T3 | No session, model or cache call on reopen. 10-min expiry. A newer run replaces the kept result. Nothing is written to disk. Fresh selection without clipboard fallback. Toast and capsule entry points. Back to compact from the expanded picker. |
| T5 | Integration and review (me) | T4 | Full suite twice with `-X utf8`. Diff review against this plan. Real-app screenshots compared with B2-18. Hand-off to the Windows acceptance agent. |
| T6 | Windows-native acceptance (independent agent, plus you for physical input) | T5 | `07-windows-acceptance-brief.md`. Every row PASS / FAIL / NOT RUN with evidence. |

The candidate filter (style and detail) is a design fix only. The 2.2 picker has no filter today, so there's no implementation task.

## Deferred

- **Tray icon.** 2.2 and 2.3 have none, so it would be a new surface.
- **Reopen hotkey.** Decided with the shortcut redesign.

## Later pass · What's applied

1. Start with an accurate **per-request summary**: what was sent (draft, scenario, profile, style, Memory rules and examples) and to which provider and model. Build it from the same function that produces `provider_confirmation`, plus an equality test between the two.
2. Then review **consent** and **Remember** separately.

## Settled in review

| Topic | Decision |
|---|---|
| Entry points | Failure toast and the existing capsule. Settings opens the two-item menu only while a result is kept. |
| Tray and hotkey | Deferred. |
| Expanded mode | Back to compact, then Use selection in the compact picker. |

## Open questions

1. **Branch.** Proposal: a new branch `feat/po-2.2-replace-recovery` from `9369995`, with a PR into `feat/prompt-optimizer-2.2`, then merged forward into 2.3F. 2.3F also changes `runtime.py`, so expect conflicts there. Or should it stack on 2.3F directly?
2. **Close while generating.** Proposal: cancel pending candidates and keep the completed ones.
3. **Legacy Tk / no-picker path.** It has no UI to ask for consent. Proposal: stop with a "couldn't read the selection" toast and send nothing.
4. **Target name.** Proposal: the executable's friendly name (for example "Google Chrome"). Window titles can contain document or chat names.

## Delegation

- **Codex:** T1–T4 from `06-codex-brief-p1-p2.md`.
- **Independent Windows acceptance:** `07-windows-acceptance-brief.md`. Proposed: a DeepSeek or Claude agent that hasn't seen Codex's reasoning, plus you for steps that need physical input.
- **Me:** briefs, diff review, suite runs, screenshot comparison, merge, and the acceptance record.

I can't start Codex or DeepSeek from this session. You can hand them the briefs, or I can run the same briefs with isolated Claude agents.
