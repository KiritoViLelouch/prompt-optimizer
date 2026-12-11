# Codex brief — P1 clear Replace outcomes, P2 recover the last result

**Status:** draft for review (revision 3). Don't start until approved.

## Base and rules

- Repo: `prompt-optimizer`. Branch `feat/po-2.2-replace-recovery` from `9369995`, unless review question 1 in `05` says otherwise.
- Follow `AGENTS.md`:
  - Keep the approved 2.1 visual language.
  - No restyle and no new components beyond what's listed here.
  - Take screenshots of the real app for every UI change.
  - Record PASS / FAIL / NOT RUN against `design/acceptance/*`.
- No new dependencies.
- Results stay in memory only: write nothing new to disk, and log no prompt text, window titles or clipboard content.
- One commit per task, T1 → T2 → T3 → T4. Each commit leaves the suite green.
- **Test command (Windows):**
  ```
  QT_QPA_PLATFORM=offscreen python -X utf8 -m unittest discover -s tests
  ```
  Also run `python -X utf8 scripts/check_ui_locales.py`. The baseline is 79/79 and 273 keys.
- **Out of scope:**
  - "What's applied", consent or Remember changes.
  - **Any tray icon and any new hotkey.**
  - The Batch 2 restyle, candidate filters and AOI.

## T1 · Fixture call counter (test-only)

**Where:** `tests/windows_ui_fixture.py` only. No production code.

**Purpose:** the acceptance tester must be able to see that **zero** generation calls happen before clipboard confirmation and on reopen.

1. After the fixture installs its synthetic `stream` and `_call_model`, wrap these module attributes on `app` with counters:

   | Counter | Wraps |
   |---|---|
   | `sessions` | `new_enhancement_session` |
   | `generate` | `_call_model_stream` and `_call_model`. Every model call goes through these, including prediction and AOI. |
   | `cache_get` | `cache_get` |

   Wrappers call through unchanged.
2. After every increment, publish:
   - **File:** rewrite `<profile>\fixture-calls.json` atomically with `{"sessions": n, "generate": n, "cache_get": n}`.
   - **Console:** print `[fixture] sessions=n generate=n cache_get=n`.

   Counts only: **no prompt text, no clipboard text, no window titles**.
3. Write the file with zeros at startup and print its path next to the profile path.
4. If any caller holds a direct reference that bypasses the module attribute (for example `from … import`), wrap it there too and say so in the report.

**Tests:**
- Use an offscreen unit test, or a small helper the fixture shares.
- A normal synthetic run increments `sessions` and `generate`. This is the positive control: a zero is only meaningful if a normal run counts.
- The file never contains draft or candidate text. Seed a sentinel draft and assert it's absent.

## T2 · Gate clipboard-fallback text before any request

**Where:** `prompt_optimizer_clipboard.process_selection` and `ui/qt/runtime.open_picker`.

1. When `_copy_current_selection` returns nothing but the clipboard (`before`) has text:
   - Keep the original `target` as `gate_target`, for retry only.
   - Post a new `("picker_gate", draft, anchor, request, gate_target)` event.
   - **Don't** call `new_enhancement_session`, `generate_candidates_streaming`, the cache, prediction or AOI.
2. In Qt, show the picker in a **gate state** using existing components:
   - Title: `clipboard_gate_title`.
   - Warning text: `clipboard_gate_body` with `{app}`.
   - The draft text, read-only, with its character count and `clipboard_gate_source`.
   - Buttons: **Read selection again** (runs `_copy_current_selection(gate_target, retry=True)`; on success, continue as a normal selection), **Cancel**, and **Optimize this text** (primary).
3. **Optimize this text** continues the normal flow with `target=None` and a `source="clipboard"` flag on the picker. While that flag is set:
   - Replace is disabled, with tooltip `replace_needs_selection`.
   - Copy works.
4. The whole-field capsule path (`select_field=True`) uses the same gate when Ctrl+A plus copy still returns nothing.
5. The Tk / `PICKER_ENABLED=False` path never sends clipboard text. It shows the toast `selection_unreadable` and returns.

**Tests:**
- A spy shows 0 session, model-client, cache and prediction calls before confirmation.
- Cancel leaves the clipboard unchanged.
- Retry success switches to the normal flow.
- Replace is disabled for `source="clipboard"`.
- The Tk path makes no request.

## T3 · Target row and outcome reporting

1. **Target row** (compact and expanded) above the footer: `replace_target` "Replaces your selection in {app}".
   - `{app}` is the executable's friendly name. Use the process image's FileDescription, falling back to the exe base name, resolved from `target[0]` at capture time.
   - Never use a window title.
   - Hide the row when the target is `None`.
2. **Outcomes.** Change `_apply_choice` to compute one outcome and post `("replace_outcome", kind, app, token)`.
   - **Keep the existing re-check exactly.** It re-copies the selection in the captured control and compares it with the draft, then compares `_selection_target()` with the captured target.

   | Kind | When | Replaces | String |
   |---|---|---|---|
   | `verified` | The readback token exists. Log `applied` **only** here. | — (keeps `undo_offer` and the 30 s Undo toast) | `outcome_verified` |
   | `not_replaced` | *(review 3)* Readback is available, the target is the same control, and after the bounded readback window (`PASTE_READBACK_SECONDS`) the editor still matches its "before" state exactly. Log `not_replaced`. | `applied` ("Replacement pasted.") when nothing arrived | "Not replaced — the paste didn't reach {app}." + "Result copied; paste with Ctrl+V." only if the clipboard check confirms, else "Reopen to copy the result." |
   | `unconfirmed` | Pasted, but readback is unavailable or inconclusive. Log `paste_unconfirmed`. | `applied` ("Replacement pasted.") | `outcome_unconfirmed`: "Paste sent; result unconfirmed. Check the text in {app}." |
   | `copy_only` | The re-check failed for any reason: text edited, selection moved, or **focus moved to another control or window**. Nothing is written anywhere. Log `copy_only`. | `replace_copied` | `outcome_copy_only`: "Not replaced — couldn't confirm the selection in {app}." + "Result copied; paste with Ctrl+V." only if the clipboard check confirms, else "Reopen to copy the result." |
   | `paste_error` | The paste failed. If `get_clipboard_text() == chosen`, say the result was copied; otherwise say it wasn't. | — | `outcome_paste_error` |
3. **Toasts.** Failure and unconfirmed toasts last 8 s and use the toast's existing single `action` slot for **Reopen**. The action stays hidden until T4 lands. Verified toasts are unchanged.
4. **Undo logic is unchanged.** Don't touch `undo_replacement.py` or `WindowsEdit` beyond reading the app name.

**Tests:** use the existing platform doubles.
- One test per outcome checks the kind, string key, tone and duration.
- **Focus moved:** with `_selection_target()` returning a second control after capture, Replace gives `copy_only`. Neither control is written: no paste keystroke is sent, and the readback double sees no change. The clipboard holds the result.
- Undo is offered only with a token.
- A `RichEdit`, browser or password target never produces `verified`.
- The app name never comes from `GetWindowText`.

## T4 · Recover the last result

1. **On dismiss** (Close, Esc, or Replace of any outcome):
   - Cancel pending ids with `session.cancel(...)`.
   - **Hide** the picker instead of `deleteLater`.
   - Keep the session open.
   - Store `LastResult(picker, session, created_at)`.
   - Start a 10-minute single-shot timer; on expiry, call `session.close()` and `deleteLater()`.
   - A newer `open_picker`, and app quit, clear the kept result first.
2. **Reopen:**
   - Re-show the kept picker in **compact** mode with the same candidates, selected version and feedback text.
   - Set `target=None` and `origin=None`.
   - Show the info line `reopened_line` with `{minutes}`.
   - Make **no** session, model call or cache lookup.
3. **Fresh selection, compact picker.** While reopened, the target row shows `reopen_no_target` and a **Use selection** button, and Replace is disabled. Use selection:
   - Run `t = _selection_target()`, then `text = _copy_current_selection(t, retry=True)`, **with no clipboard fallback**. The compact picker is passive, so the editor still has focus.
   - **Success:** the target row shows `replace_target_fresh` "Replaces “{snippet}” in {app}" (24 characters, ellipsis) and Replace is enabled. Replace then calls `_apply_choice(text, chosen, t)`, so the T3 re-check and readback apply unchanged, including copy-only when focus moves.
   - **Failure:** show `use_selection_failed` and **Try again**. Replace stays disabled.
4. **Expanded picker with no valid target** (reopened, clipboard source or failed Use selection):
   - The expanded target row shows `expanded_needs_selection`: "Replace needs a fresh selection. Go back to compact, select the text, then click Use selection."
   - It also shows a **Back to compact** button. Reuse the existing `back_compact` string and `set_mode("compact")`.
   - `change_picker_mode` already makes the picker passive again and restores focus to `origin`. While reopened, `origin` is `None`, so nothing is focused for the user; they click into their editor and select.
   - Replace and Enter are disabled in the expanded picker. Esc keeps its current meaning.
   - There's **no** Use selection button in expanded mode: it takes focus, so it can't read the editor's selection.
5. **Entry points (first release):**
   - **Toast:** the Reopen action from T3.
   - **Capsule:** while a result is kept, the existing Settings segment opens a two-item menu, `reopen_last` with its age · Settings. Otherwise Settings opens as today. No new capsule segment.
   - **No tray icon and no hotkey.**
6. **Fixture only:** add a `--reopen-seconds N` flag to `tests/windows_ui_fixture.py` so acceptance can test expiry. Production stays at 600 s.

**Tests:**
- Reopen makes no session, model or cache call. Use a spy, plus the T1 counter in the fixture-level test.
- Expiry, a newer run and quit each clear the kept result. After expiry, Settings on the capsule opens Settings directly.
- A filesystem spy shows no writes.
- `history_enabled=false` is respected.
- Use selection never reads clipboard-only text: a sentinel left on the clipboard isn't used.
- Replace from a reopened panel without a fresh selection is impossible, in both compact and expanded mode.
- Back to compact from expanded switches the picker to passive compact, and Use selection works afterwards.

## New strings (EN / ZH)

`clipboard_gate_title`, `clipboard_gate_body`, `clipboard_gate_source`, `replace_needs_selection`, `selection_unreadable`, `replace_target`, `replace_target_fresh`, `outcome_verified`, `outcome_unconfirmed`, `outcome_copy_only`, `outcome_paste_error`, `reopen_last`, `reopened_line`, `reopen_no_target`, `use_selection`, `use_selection_failed`, `expanded_needs_selection`.

Reused, not new: `back_compact`.

The English and Chinese wording is in the B2-18 board (`renders/batch2/B2-18-proposals-*.png`) and the prototype. Use those texts.

## Deliverables

- Four commits.
- Suite and locale output.
- Real-app offscreen screenshots of the following, in EN and ZH, light and dark, at 100 % and 200 %. Extend `tests/capture_features_22.py`.
  - Gate.
  - Target row.
  - Each outcome toast.
  - Reopened with no target.
  - Fresh target.
  - Use-selection failure.
  - The expanded picker with no target.
  - The capsule menu.
- A PASS / FAIL / NOT RUN table covering every test above.
- A list of anything you couldn't do, with the reason.
