# Independent Windows acceptance brief — P1 and P2

**Status:** draft for review (revision 3).

**For:** an agent or person who did **not** write the code. Judge only the built branch, this brief and the design references:

- `renders/batch2/B2-18-proposals-*.png`
- `src/prototype/index.html`

Don't fix anything. Record each finding.

## Setup

- Windows 11, a real desktop session, the built branch from `06-codex-brief-p1-p2.md`.
- Install with `python -m pip install -r requirements-qt.txt` into a fresh venv.
- Use **disposable profiles only**:
  - `python .\tests\windows_ui_fixture.py --ui qt --undo-check --reopen-seconds 60`. It gives synthetic output with no real API, and the hotkey **Ctrl+Shift+Alt+F9**.
  - `python .\tests\windows_undo_editor.py`. It gives two native Win32 `Edit` controls, **Edit A** and **Edit B**.
- Other targets:
  - Chrome or Edge textarea.
  - VS Code.
  - Windows 11 Notepad (a RichEdit control, so it is **not** Undo-capable).
  - A password field.
- Displays: 100 %, then 200 %, then mixed DPI on two screens if available.

### Call counter

The fixture prints the path of `fixture-calls.json` in its profile and a line like `[fixture] sessions=0 generate=0 cache_get=0` after every call.

- **Before** the step under test, record the three numbers. Record them again **after**. A case that says "0 new calls" needs all three deltas to be 0.
- **Positive control first (case P0):** one normal run must raise `sessions` and `generate`. If it doesn't, mark every zero-call case **NOT RUN (counter not working)**, not PASS.

### Evidence

Every row needs a screenshot plus the counter values or the relevant log lines.

- Logs and the counter file must contain **no prompt text, window titles or clipboard text**. If they do, that's a FAIL.

## Cases

| # | Case | Steps | Expected |
|---|---|---|---|
| P0 | Counter positive control | Select text in Edit A. Hotkey. Wait for results. | `sessions` +1, `generate` ≥ +1. The counter file holds numbers only. |
| A1 | Clipboard gate | Put the sentinel text `ACCEPT-SENTINEL-1` on the clipboard. Click into a field with **no selection**. Press the hotkey. Wait 10 s. | The gate shows the sentinel text marked as clipboard text. **0 new calls** while the gate is open. |
| A2 | Gate actions | From A1: Cancel. Repeat, then Read selection again, with and without a selection made first. Then Optimize this text. | Cancel: **0 new calls**, and the clipboard is unchanged. Retry with a selection becomes a normal run. Calls start only after "Optimize this text", which produces results. Replace is **disabled**; Copy works. |
| B1 | Verified replacement | In Edit A, select a substring with Chinese and emoji. Hotkey, then Replace. | The target row names the editor app. Toast "Replaced in … · verified" with Undo and a 30 s countdown. Surrounding text is unchanged. Undo restores the exact original. |
| B2 | Undo gating | Run Replace in Chrome, VS Code, Win11 Notepad and the password field. | **No Undo** anywhere. Chrome, VS Code and Notepad show "Paste sent; result unconfirmed. Check the text in …" with Reopen, and the log says `paste_unconfirmed`, never `applied`. The password field behaves as it does today. |
| B3 | Readback decides (review 3) | Repeat the B1 Replace in Edit A at least 20 times with single-line text and 20 with a CRLF in Edit A. After each, read Edit A back (`WM_GETTEXT`) and check the clipboard. | **Report editor changes separately from message accuracy.** Editor changed → "Replaced … verified" and `applied`. Editor unchanged → "Not replaced — the paste didn't reach …" with Reopen, log `not_replaced`, no `applied`. "Result copied" only when the clipboard holds the result. Any unchanged attempt keeps the lost-paste issue open even if the messages are right. |
| C1 | Copy-only: edited | Select text in Edit A. Hotkey. Edit inside the selection. Click Replace. | "Not replaced — couldn't confirm the selection …", followed by "Result copied" only if the clipboard holds the result. Edit A keeps your edit and nothing else. Reopen is offered. No Undo. Log `copy_only`. |
| C2 | Copy-only: focus moved to another editor | Select text in Edit A. Hotkey and wait for results. Click into **Edit B** and select some of its text. Click Replace in the compact picker. | Same toast as C1. **Edit A and Edit B are both unchanged**: compare before and after screenshots, or read their text. The clipboard holds the result. Reopen is offered. No Undo. |
| C3 | Copy-only: focus moved to another app | As C2, but select text in Chrome instead of Edit B. | Same as C2. Chrome's text is unchanged. |
| C4 | Paste error (best effort) | Close the target window between the hotkey and Replace. | The outcome text says truthfully whether the result was copied. NOT RUN is acceptable if you can't induce it. |
| D1 | Reopen from the toast | After C1, click Reopen. | Same candidates, selected version and feedback text. The info line shows the age. **0 new calls.** |
| D2 | Reopen from the capsule | With a kept result, hover a UIA field to show the capsule, then click Settings. Choose Reopen last result. | A two-item menu: Reopen last result with its age, and Settings. Reopen restores the panel with **0 new calls**. The capsule has the same three segments as before. |
| D3 | Capsule without a kept result | After D4's expiry, or on a fresh start, click Settings on the capsule. | Settings opens directly. No menu. |
| D4 | Expiry and replacement | Wait more than 60 s (fixture setting). Separately, start a new run while a result is kept. Separately, quit the app. | Each one clears the kept result: no Reopen on the capsule, and Settings opens directly. |
| D5 | Scope check | Look at the notification area. Check registered hotkeys against the previous build. | **No tray icon** from the app. **No new hotkey.** |
| E1 | Fresh selection | Reopen. Try Replace and Enter. Select text in Edit A, then click Use selection. | Replace is disabled and Enter does nothing until Use selection. The row then shows a snippet and the app. Replace then behaves as in B1, including verified Undo. |
| E2 | No clipboard fallback on reopen | Reopen with the sentinel on the clipboard and **no selection**. Click Use selection. | A failure line with Try again. The sentinel is **not** used. Replace stays disabled. **0 new calls.** |
| E3 | Expanded picker → compact | Reopen. Expand the picker. Try Replace and Enter. Click **Back to compact**. Select text in Edit A. Click Use selection. Replace. | Expanded: the row says Replace needs a fresh selection; Replace is disabled and Enter does nothing. Back to compact returns to the compact picker, and Edit A can be clicked and selected without the picker taking focus. Use selection then shows the target, and Replace behaves as in B1. |
| E4 | Re-check after a fresh selection | As E1, but after Use selection click into Edit B and select text before Replace. | Copy-only as in C2. Both editors are unchanged. |
| F1 | Privacy | Set `history_enabled=false`. Run A–E. Compare the profile folder before and after, **excluding `fixture-calls.json`**. | No new history lines. No new files apart from the existing settings and position writes. |
| G1 | Focus and regression | Production hotkey and Forward side button in a normal profile, if you're allowed to use one. Capsule Voice, Optimize and Settings. | Behaves as before. In the compact picker, the host's selection stays intact. |
| H1 | Visual | Screens for A, B1, B2, C1–C2, D1–D2 and E1–E3 in EN/ZH, light/dark, at 100 % and 200 %. | Same 2.1 visual language. Text isn't clipped. Toasts sit at the bottom right of the cursor's screen. Compare against B2-18 for **content and states**, not styling. |

## Report

Use a table with these columns:

| Column | Content |
|---|---|
| Case | Case number from the table above. |
| Result | PASS, FAIL or NOT RUN. |
| Counter before → after | Fill this in for P0, A1, A2, D1, D2 and E2. |
| Evidence | Screenshot path and log excerpt. |
| Notes | Anything else worth recording. |

Then list every FAIL with exact reproduction steps. Final visual approval belongs to the user.
