# M0: PO 2.4 integration baseline report

**Branch:** `integrate/po-2.4-baseline`.
**Status:** implemented and tested offscreen. **Native Windows re-acceptance (M0-N) has NOT been run.**
**Done by:** Claude (Design Director). Local Codex could not run on this machine: the sandboxed mode needs a UAC elevation prompt, and the unsandboxed mode was declined by the session's safety policy. Codex Cloud has no environment configured yet.

## Composition

| Step | Commit | Source |
|---|---|---|
| Base | `7a97eba` | `origin/fix/aoi-2.3f-real-world-learning` (AOI 2.3F tip) |
| Merge Dot-first (clean) | `5739a38` | `origin/feat/dot-first-ui` `85d7991` |
| Merge 2.2 replace recovery (12 conflict hunks resolved) | `7015a7c` | `origin/feat/prompt-optimizer-2.2` `d04f8a0` |
| Integration tests | `5355017` | new `tests/test_po24_integration.py` |
| Merge Design Kit (clean, adds `design/po-2.4/` only) | `04ad379` | `origin/design/po-2.4-kit` `0f6f242` |

No commit touches `main`, and nothing has been deployed or released.

## Combined Replace order (as implemented)

`src/prompt_optimizer_clipboard.py`:

1. Dot-first editor revalidation, then the selection copy, which must equal the draft (`:3424`). If either fails, copy-only: nothing is pasted, the AOI outcome is `clipboard_fallback`, and nothing goes to History.
2. Recovery re-check of the target and clipboard, plus undo-plan preparation. A failure is `paste_error` (AOI `error`).
3. Dot-first editor revalidation **again, immediately before the paste** (`:3441`). A failure is copy-only.
4. **Exactly one** Ctrl+V (`:3446`).
5. A bounded readback (`:3448`) classifies the result as `verified` / `unchanged` / `inconclusive`. That maps to:
   - the Replace outcome: `verified` / `not_replaced` / `unconfirmed`;
   - History: `HISTORY_OUTCOMES`;
   - AOI: `AOI_OUTCOMES` (`:3409`) → `verified_paste` / `not_replaced` / `paste_unconfirmed`.

   An Undo token, and AOI's undo link, exist only after `verified`.
6. `aoi_evidence.finalize` always runs in `finally` (`:3475`).
7. There are no automatic retries anywhere.

**New AOI value:** `not_replaced` means the paste was sent but the editor still holds the original. It is never read as adoption. Only `verified_paste` is success, and no module in `src/aoi` mentions `not_replaced` (checked by `test_aoi_outcome_vocabulary`).

## Conflict resolution

| # | File · location | Dot-first / AOI side | Recovery side | Resolution |
|---|---|---|---|---|
| 1 | clipboard · `_apply_choice` signature | `aoi=`, `validate_editor=`, AOI `outcome` | outcome model (`OUTCOME_TOASTS`, `_report_outcome`, `HISTORY_OUTCOMES`) | Both. Added `AOI_OUTCOMES`. |
| 2 | clipboard · pre-paste copy-only branch | `clipboard_fallback` toast | `_report_outcome("copy_only", copied=verified)` | Recovery's reporting, plus the AOI outcome `clipboard_fallback`. |
| 3 | clipboard · paste | second `validate_editor()` before Ctrl+V; token-only outcome | one Ctrl+V; `readback, token` | Second editor check kept, then one paste, then readback; AOI outcome mapped from the readback. |
| 4 | clipboard · error path | toast + `finally: finalize` | `_report_outcome("paste_error")`, plus the new `_admit_draft`, `_run_request`, `_guarded_request`, gate functions | Recovery reporting, plus AOI `finally`. All the recovery functions kept. |
| 5 | clipboard · `process_selection` after capture | Dot-first post-capture recheck; silent clipboard fallback | `_capture_app`; selected text goes to `_run_request`; unreadable text goes to the **clipboard gate** | Dot-first recheck kept (Dot-first entries never read the clipboard). The silent fallback is replaced by the gate. |
| 6 | clipboard · request body | session, AOI draft evidence, picker message with `validate_editor` | `_guarded_request(request, capture)` | `_run_request` now carries the AOI draft evidence and `validate_editor`. The picker message is `(draft, anchor, request, target, session, source, validate_editor)`. |
| 7 | runtime · imports | `MemoryCenter`, `Picker` | `ClipboardGate, Picker` | Both. |
| 8 | runtime · `__init__` | `validate_editor` | gate, `last_result`, `capsule_menu`, `last_timer` | Both. |
| 9 | runtime · `chip_busy` | hide or close Dot-first entries while busy; reset `reserved` | gate busy reset | Both. |
| 10 | runtime · `capsule_action` + `open_picker` | Optimize goes to `dots.optimize()`; `open_picker` hides Dot-first entries | Settings opens the Reopen menu while a result is kept; Reopen; Use selection; gate | Both. New `hide_dot_entries()` is used by `open_picker`, `reopen_last` and `show_gate`. `open_picker(..., source=None, validate_editor=None)`. |
| 11 | runtime · `dismiss_picker` | AOI `dismiss` evidence; close session; clear `validate_editor` | cancel pending requests; keep a selected result for Reopen | AOI evidence first, then recovery's keep or close. `validate_editor` is cleared. |
| 12 | runtime · `replace_candidate` | `check_editor = self.validate_editor` | `draft = self.replace_draft or picker.draft` | Both. |

**Changes outside the conflict hunks, made for the safety rules:**
- `runtime.reopen_last` clears `validate_editor`, because a reopened result has no editor.
- `runtime.finish_fresh_selection` drops the original Dot-first validator when the fresh selection is in a different editor. The recovery selection re-check still guards that editor.
- `dots.obstructed()` now counts the clipboard gate (`dots.py:205`).

**Test change:** in `tests/test_dot_first.py`, `test_dot_replacement_refuses_same_native_window_with_changed_editor`, one assertion moved from the old `replace_copied` toast to the recovery outcome contract (`_report_outcome("copy_only", ..., copied=True)`). Every safety assertion in it is unchanged: no paste, no History, the clipboard set once.

## Tests (offscreen; `PYTHONUTF8=1`; PySide6 6.8.3; Python 3.12.10)

| Tree | Tests | Failures | Errors |
|---|---|---|---|
| AOI 2.3F `7a97eba` (baseline) | 267 | 0 | 6 |
| Dot-first `85d7991` (baseline) | 273 | 3 | 7 |
| Recovery `d04f8a0` (baseline) | 118 | 0 | 0 |
| **Integrated `04ad379`** | **331** | **3** | **7** |

**New failures caused by the merge: 0.** Every remaining failure also fails on its source branch:
- 6 × AOI `sqlite3.OperationalError: unable to open database file`: few_shot, adaptation (2), learning, candidate_choice, integration. They reproduce with AOI run alone and from PowerShell.
- 1 × `test_qt_migration.test_windows_pump_registers_and_processes_on_one_worker`.
- 3 × Dot-first: `test_escape_outside_busy_and_settings`, `test_passive_hybrid_never_reads_clipboard_requests_models_or_learns`, `test_qt_migration.test_first_run_waits_for_mode_and_compact_starts_one_candidate`.

Without `PYTHONUTF8=1`, extra failures appear because this machine's default encoding is GBK. That is an environment issue.

**New tests:** `tests/test_po24_integration.py`, 15 tests, all passing.
- **Replace order:**
  - editor check failing before the copy → copy-only;
  - editor change just before the paste → copy-only, checked twice;
  - selection changed → copy-only;
  - verified readback → one paste, Undo token, AOI `verified_paste`;
  - unchanged readback → `not_replaced`, no retry, no Undo, never adoption;
  - inconclusive readback → `unconfirmed`;
  - paste failure → AOI `error`;
  - the AOI outcome vocabulary.
- **Dot-first + recovery UI:**
  - `open_picker` hides entries and stores the validator;
  - dismissing keeps the result and clears the validator;
  - Reopen has no validator, no target and makes no model call;
  - a fresh selection in another editor drops the validator;
  - the capsule Settings segment opens the Reopen menu while a result is kept;
  - the gate hides and obstructs Dot-first entries;
  - a Dot-first entry never reaches the clipboard gate.

Logs: `po-2.4-evidence/M0-baselines/*-utf8.log`, `po-2.4-evidence/M0-final.log` (local, not committed).

## NOT RUN

- Native Windows re-acceptance (M0-N): the docs/07 scenarios A–E and the Dot-first manual table (`docs/DOT-FIRST-QA.md`). This needs a real desktop session with disposable profiles.
- The full Dot-first native checks (focus, IME, password and elevated apps): Dot-first's own QA doc still lists them as NOT RUN.

## Open items

1. The 6 AOI 2.3F sqlite errors are pre-existing on the 2.3F tip and need their own fix (they are outside M0's scope).
2. Dot-first's 3 pre-existing failures concern capsule visibility and activation offscreen. Check them natively in M0-N.
3. In docked or hybrid mode, the capsule menu anchors to `runtime.capsule.segments["settings"]`, which Dot-first also uses. Placement needs native verification.
