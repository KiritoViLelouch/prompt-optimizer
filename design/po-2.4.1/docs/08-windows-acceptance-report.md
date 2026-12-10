# Windows acceptance report: P1 and P2

**Build:** branch `feat/po-2.2-replace-recovery`, commit `4319c2f` (checked with `git rev-parse --short HEAD` before and after testing; worktree left clean).
**Brief:** `07-windows-acceptance-brief.md` (revision 3).
**Tester:** independent agent. I did not write the code and I changed nothing in the worktree.
**Date:** 2026-12-09, from about 21:30 to 22:05 local time.
**Evidence folder:** `%TEMP%\po-acceptance-4319c2f\` (`C:\Users\o\AppData\Local\Temp\po-acceptance-4319c2f\`). The driver scripts are in its `scripts\` subfolder.

**Summary:** 14 PASS, 5 FAIL (B1, E1, E3, F1, H1), 1 NOT RUN (G1). B2 passes for 3 of its 4 targets; VS Code was not run.

- The P1 and P2 logic worked. The gate, copy-only, Reopen, Use selection, expiry and zero-call behaviour all did what the brief expects.
- The FAILs come from four things:
  1. **F-1:** The verified toast shows no 30 s countdown.
  2. **F-2:** Some Replace attempts paste nothing. The toast still says "Pasted into Python…" and the log says `applied`.
  3. **F-3:** With `history_enabled=false`, the app still creates a new `cache.json` file holding result text.
  4. **F-4:** Text is clipped in the expanded picker at 175 %.

## Results

Counter values are `sessions/generate/cache_get`, read from `fixture-calls.json`. The fixture app was restarted for D4 (quit) and for H1, and each restart sets the counters back to 0. All the counter rows below come from the first app session, which kept one profile throughout.

| Case | Result | Counter before → after | Evidence | Notes |
|---|---|---|---|---|
| P0 | PASS | 0/0/0 → 1/1/1 | `P0-results.png`; `runs.log` lines "popover opened…", "candidates ready…" | `sessions` +1 and `generate` +1. The counter file holds only `{"sessions": n, "generate": n, "cache_get": n}`. The target row read "Replaces your selection in Python". The undo editor runs under python.exe, whose FileDescription is "Python". |
| A1 | PASS | 1/1/1 → 1/1/1 (gate open for 10 s) | `A1-gate.png`; log "clipboard gate opened; nothing sent" | The panel "Use clipboard text?" showed `ACCEPT-SENTINEL-1` with "17 characters · from clipboard" and the warning "The selection in Python couldn't be read… has not been sent." The clipboard sequence number did not change. |
| A2 | PASS | Cancel 1/1/1 → 1/1/1. Read selection again with no selection: 1/1/1 → 1/1/1. Read selection again with a selection: 1/1/1 → 2/2/2. Gate open: 4/2/4 → 4/2/4. After "Optimize this text": 4/2/4 → 5/3/5 | `A2-after-cancel.png`, `A2-retry-no-selection-toast.png`, `A2-retry-with-selection.png`, `A2-optimize-this-text.png`, `A2-context-menu.png`, `A2-copied.png` | **Cancel:** 0 calls, and the clipboard still held the sentinel with an unchanged sequence number. **Retry, no selection:** the toast said "Couldn't read the selection. Nothing was sent." and the gate stayed open. **Retry, with a selection:** a normal run, with Replace enabled and the target row shown. **Optimize this text:** results appeared, with Replace **disabled** and the row "No target yet — select text, then [Use selection]". Clicking the disabled Replace made no calls. **Copy:** it worked; the clipboard equalled the result. The compact single-candidate picker has **no visible Copy button**, though, so Copy is reachable only from the right-click card menu. B2-18 shows a visible Copy button. |
| B1 | **FAIL** | (normal run, +1/+1/+1) | `B1-before-replace.png`, `B1-toast.png`, `B1-toast-later.png` (16.6 s), `B1-after-undo.png` | **What passed:** The selection was "notes · 🧪 发布说明". After Replace the prefix and suffix were byte-identical and only the selection was replaced. The toast read "Replaced in Python · verified" with an **Undo** button, bottom right of the screen. Undo restored the exact original (WM_GETTEXT equality) and showed "Original text restored." **What failed:** No **30 s countdown** is shown at any time (F-1). Separately, F-2 (a lost paste) was seen in B1-equivalent runs. |
| B2 | PASS (VS Code NOT RUN) | n/a | `B2-chrome-picker.png`, `B2-chrome-toast.png`, `B2-notepad-picker.png`, `B2-notepad-toast.png`, `B2-password-hotkey.png`, `B2-password-optimized.png` | **Chrome textarea:** "Pasted into Google Chrome · couldn't confirm the result. Check the text there." with Reopen and no Undo; the text was replaced. **Win11 Notepad:** "Pasted into Notepad.exe · couldn't confirm…" with Reopen and no Undo; the text was replaced. The app name shows as "Notepad.exe", not "Notepad". **Password field:** Ctrl+C is blocked, so the clipboard gate opened with the sentinel. After Optimize this text, Replace was disabled; there was no Undo and the field was unchanged. I did not run the previous build, so I can't confirm this matches "as it does today". **VS Code:** NOT RUN (not installed). |
| C1 | PASS | (run +1/+1/+1; Replace 7/5/7 → 7/5/7) | `C1-edited-before-replace.png`, `C1-toast.png` | I typed "Z" inside the selected "Keep JSON and version". The toast read "Not replaced — couldn't confirm the selection in Python. Result copied; paste with Ctrl+V." with Reopen and no Undo. Edit A kept exactly my edit ("JSZON"), Edit B was unchanged, and the clipboard equalled the result. |
| C2 | PASS | (run 35/7/35 → 36/7/36, a cache hit) | `C2-before-replace.png`, `C2-toast.png` | After the run I clicked into Edit B, selected "focus and selection", then clicked Replace. The copy-only toast appeared with Reopen and no Undo. Edit A and Edit B were both unchanged (WM_GETTEXT before and after), and the clipboard equalled the result. |
| C3 | PASS | 3/2/3 → 4/2/4 | `C3-before-replace.png`, `C3-toast.png` | Focus moved to the Chrome textarea (Ctrl+A). The copy-only toast appeared with Reopen. Chrome's value, Edit A and Edit B were all unchanged, and the clipboard equalled the result. |
| C4 | PASS | 4/2/4 → 5/2/5 | `C4-before-replace.png`, `C4-toast.png` | I used a second undo-editor instance and closed it with WM_CLOSE between the hotkey and Replace. The outcome was the copy-only toast, "…Result copied; paste with Ctrl+V.", and the clipboard did hold the result, so the text is truthful. The paste-error wording itself was not induced. Foreground fell to Chrome, and Chrome's text stayed unchanged. |
| D1 | PASS | 7/5/7 → 7/5/7 | `D1-reopened.png`, `D1-feedback-restored.png` | Clicking Reopen in the C1 toast showed the same candidate and version. The info line read "Reopened from 1 min ago · candidates, versions and feedback restored · no model call". Feedback text ("keep it short") typed before a later close came back after Reopen (UIA value). The age shows "1 min" even about 10 s after closing, because it is rounded up to at least 1 min. |
| D2 | PASS | 8/6/8 → 8/6/8 | `D2-capsule.png`, `D2-capsule-menu.png`, `D2-reopened.png`, `H1-en-light-D2-menu.png` | The capsule kept its three segments: Voice, Optimize, Settings. Settings opened a two-item menu: "Reopen last result · 1 min ago" and "Settings". Reopen restored the panel with 0 calls. |
| D3 | PASS | 37/7/37 → 37/7/37 | `D3-settings-direct.png`, `D4-after-quit-settings.png` | With no kept result, Settings on the capsule opened the Settings window directly, with no menu. |
| D4 | PASS | n/a | `D4-expiry-before.png`, `D4-expiry-after.png`, `D4-new-run-picker.png`, `D4-new-run-replaced-kept.png`, `D4-after-quit-capsule.png`, `D4-after-quit-settings.png` | **Expiry:** the menu was present before the limit; at 69 s Settings opened directly. **New run:** after a second run (draft from Edit B), Reopen restored that run's draft (shown under "Original draft"), not the first. **Quit:** the app has no Quit control and no tray icon, so I quit by force-terminating the process and relaunched on the same profile. Settings then opened directly. A graceful quit (console Ctrl+C) was not tested. |
| D5 | PASS | n/a | `D5-taskbar.png`, `D5-tray-overflow.png` | **Tray:** no Prompt Optimizer or Python icon in the notification area or its overflow, and `src` has no `QSystemTrayIcon` or `Shell_NotifyIcon`. **Hotkeys:** `git diff 9369995 4319c2f -- src` has no changes to `RegisterHotKey`, VK codes or modifiers. As a probe, Ctrl+Shift+Alt+F9 is held by the fixture. P, O and I are held by another Prompt Optimizer instance that was already running (see Environment), so I could not attribute those three from this process. |
| E1 | **FAIL** (intermittent, F-2) | Use selection 7/5/7 → 7/5/7 | `E1-after-replace-and-enter.png`, `E1-toast.png` (failed attempt), `E1-fresh-selection.png`, `E1-fresh-toast.png`, `E1-after-undo.png` | **Before Use selection:** Replace was disabled, and clicking it did nothing. Enter did nothing in the app, but because the compact picker is passive the key went to the host and **inserted a newline in Edit A**. **After Use selection:** the row read "Replaces "Review the sample" in Python" with a Change button, Replace was enabled, and there were 0 calls. **First attempt, following the brief's steps:** the toast said "Pasted into Python · couldn't confirm the result", but **nothing was pasted** (F-2). **Later attempt:** "Replaced in Python · verified" with Undo, and Undo restored the exact text. |
| E2 | PASS | 38/7/38 → 38/7/38 | `E2-use-selection-failed.png` | Reopened with the sentinel on the clipboard and the caret in Edit A, no selection. Use selection showed "Couldn't read the selection in Python." with Try again. Replace stayed disabled, the sentinel was not used (clipboard unchanged, same sequence number), and Edit A was unchanged. |
| E3 | **FAIL** (intermittent, F-2) | 38/7/38 → 38/7/38 throughout | `E3-expanded.png`, `E3-feedback-typed.png`, `E3-back-compact.png`, `E3-use-selection.png`, `E3-toast.png` (failed attempt), `E3-toast-2.png` | **Expanded (Refine):** the row read "Replace needs a fresh selection. Go back to compact, select the text, then click Use selection." with a Back to compact button. Replace was disabled, and Enter only added a newline to the feedback box. **Back to compact:** foreground returned to the editor, and Edit A could be clicked and selected. **Use selection:** the target was shown. **First Replace:** "Pasted into Python · couldn't confirm" with Edit A **unchanged** (F-2). **Second attempt:** verified, with a working Undo. |
| E4 | PASS | 37/7/37 → 37/7/37 | `E4-before-replace.png`, `E4-toast.png` | After Use selection in Edit A, I clicked into Edit B and selected text, then clicked Replace. The copy-only toast appeared with Reopen. Both editors were unchanged, and the clipboard equalled the result. |
| F1 | **FAIL** | n/a | `F1-profile-before.json`, `F1-profile-after.json` | `history_enabled=false` was set in the disposable profile's `config.json` before A–E; the whole A–E run used this profile. There is no `history.jsonl` and `config.json` is unchanged, but there is **one new file, `cache.json`**. It holds the result text, with entries keyed by hashes (F-3). `runs.log` grew. |
| G1 | NOT RUN (fixture-capsule part observed: PASS) | n/a | `G1-capsule-voice.png`, `G1-capsule-before-optimize.png`, `G1-capsule-optimize.png` | **NOT RUN:** the production hotkey, the Forward side button and the normal profile (not permitted; the side button also needs physical hardware). **In the fixture profile:** capsule Voice showed "Voice input is unavailable. No microphone is active." with 0 calls. Capsule Optimize with a selection opened the compact picker, and Edit A's selection (11,31), focus and text all stayed intact. Capsule Settings: see D2 and D3. |
| H1 | **FAIL** (at 175 %); 100 %, 200 % and mixed DPI NOT RUN | n/a | `H1-{en-light,zh-light,zh-dark}-*.png`; EN-dark is the main-run set (`A1-gate.png`, `B1-toast.png`, `C1-toast.png`, `D1-reopened.png`, `D2-capsule-menu.png`, `E1-fresh-selection.png`, `E2-use-selection-failed.png`, `E3-expanded.png`, `B2-chrome-toast.png`) | **Coverage:** captured at the display's actual 175 % scale in EN/ZH × light/dark. Content and states match B2-18: gate, target row, the three outcome toasts with Reopen, the reopened line, the capsule menu, the fresh, failed and expanded rows. Toasts sat at the bottom right of the only screen. **Clipping (F-4):** see the FAIL entry for details. **Other observations for the user's visual review:** (a) Our own capsule stayed on top of the clipboard gate and hid the start of its title ("…clipboard text?") when the pointer was over the field (`H1-en-light-A-gate.png`). (b) In dark compact and expanded views, the window content behind shows through the panel strongly (`A2-copied.png`, `H1-zh-dark-*`). (c) In ZH light the reopened line wraps one character ("未调用模 / 型"). |

## FAIL details and reproduction

### F-1: no countdown in the verified toast (B1)
1. Run `windows_undo_editor.py` and `windows_ui_fixture.py --ui qt --undo-check --reopen-seconds 60`.
2. In Edit A, select `notes · 🧪 发布说明`.
3. Press Ctrl+Shift+Alt+F9, wait for the result, then click Replace.
4. The toast shows "Replaced in Python · verified" and an Undo button only. The brief and B2-18 call for a visible 30 s countdown ("Undo · 30 s"). None is shown at 1 s or at 16.6 s (`B1-toast.png`, `B1-toast-later.png`). The toast does disappear at the end of the undo window.

### F-2: Replace sometimes pastes nothing, yet reports "Pasted into …" and logs `applied` (B1 path, E1, E3)
1. Same setup.
2. Optionally put a line break in Edit A. This makes the failure more frequent but is not required.
3. Click into Edit A and select `Review the sample`, using EM_SETSEL after a real click. Press the hotkey, wait for the result, then click Replace.
4. Repeat. In some attempts:
   - The toast says "Pasted into Python · couldn't confirm the result. Check the text there." with Reopen.
   - Edit A is **unchanged**, both its text and its selection (0,17), even seconds later.
   - `runs.log` still records `applied: 17 -> 126 chars`.
   - The result is left on the clipboard.

**Frequency (35 Replace attempts in Edit A that passed the selection check):**
- With a CRLF in Edit A's text: 6 of 18 failed.
- Without one: 1 of 17 failed (the first E3 attempt).

**Diagnosis so far:** A low-level keyboard hook trace of a failing attempt (`scripts\hooktrace.py`) shows the app's injected Ctrl+C, then about 0.3 s later its injected Ctrl+V, both while Edit A had keyboard focus. My driver sent no input in that window, and a manual Ctrl+V into the same control pastes normally. The root cause is not established. One possibility, not verified, is that something else had the clipboard open when the Edit control processed Ctrl+V.

**Impact:**
- An Undo-capable target silently fails to change.
- The toast's "Pasted into…" and the log's `applied` both overstate what happened. The toast's "couldn't confirm… Check the text there" is still accurate.

Evidence: `E1-toast.png`, `E1-repro-toast.png`, `var2-crlf-toast.png`, `E3-toast.png`, `scripts\flaky.py`, `scripts\hooktrace.py`.

### F-3: a new file appears with history off (F1)
1. Set `"history_enabled": false` in a disposable profile's `config.json` and relaunch with `--profile`.
2. Snapshot the profile folder.
3. Run A–E.
4. Snapshot the folder again. Result:
   - `cache.json` (3.5 KB) has been created. Its entries hold result text, keyed by hashes.
   - No history lines were written, and `config.json` is unchanged.

The brief allows only the existing settings and position writes. `cache.json` is the result cache, which is controlled by `cache_enabled`, not `history_enabled`. It is likely pre-existing behaviour, but I did not check it against the previous build.

### F-4: clipped text in the expanded picker at 175 % (H1)
1. Run in EN with a light or dark theme.
2. Reopen a result, then click Refine to expand the picker.
3. The rewrite-depth combobox shows "Quick adju…" (dark) or "Quick a…" (light).
4. In light theme, the feedback chips are clipped at both edges: "Vlore natura", "Vlore concis", "Vlore detaile".

Evidence: `E3-feedback-typed.png`, `H1-en-light-E3-expanded.png`. ZH ("快速调整") fits.

## NOT RUN, with reasons
- **B2 / VS Code:** VS Code is not installed.
- **C4 paste-error wording:** I could not induce that path. Closing the target gave the copy-only outcome, whose text was truthful.
- **G1:** the production hotkey and a normal profile are not permitted. The mouse Forward side button needs physical hardware.
- **H1 at 100 %, 200 % and mixed DPI:** the display is a single 2560×1600 monitor at 175 % (168 DPI), and changing display scaling was not permitted. Only 175 % was captured.
- **"Behaves as today" comparisons** (B2 password field, D5 hotkeys at runtime, F3 cache file): I did not run the previous build. D5 used a source diff instead.

## Environment
- **OS:** Windows 11 Home China, version 25H2, build 26200.9974. The registry ProductName string says "Windows 10 Home China", as usual. Interactive desktop session.
- **Display:** one monitor, 2560×1600, 168 DPI (**175 %**).
- **Python:** 3.12.10, using the existing venv `C:\Users\o\.codex\worktrees\prompt-optimizer-v21-windows\prompt-optimizer\.venv` with PySide6 6.8.3, uiautomation 2.0.29, comtypes 1.5.0 and Pillow. **Deviation from the brief:** no fresh venv and no `pip install`.
- **Launch:** both scripts were started from the worktree root with `-X utf8`:
  - `tests\windows_ui_fixture.py --ui qt --undo-check --reopen-seconds 60`. A disposable profile, `%TEMP%\prompt-optimizer-ui-fixture-_qbamfup`, was created on the first launch and reused with `--profile`.
  - `tests\windows_undo_editor.py`.
- **Profile setup:** onboarding was completed once (Development, Compact). That gives 1 candidate. Then I set `language`, `theme` and `history_enabled=false` in the profile's config.
- **Targets:**
  - The fixture's Win32 Edit A and Edit B, plus a second editor instance for C4.
  - Win11 Notepad 11.2609.11.0 (RichEditD2DPT).
  - Google Chrome, as a separate instance with a throwaway `--user-data-dir` under `%TEMP%`, opening a local HTML file with a textarea, a password input and a text input.
  - Edge was not used: it is on the app's capsule exclusion list. VS Code is not installed.
- **Input:**
  - All keyboard and mouse input was synthesized from Python with ctypes `SendInput`: key chords, Unicode typing, mouse down and up after `SetCursorPos`, in physical coordinates from a per-monitor-DPI-aware process.
  - In the Edit controls, a real click set focus first, then `EM_SETSEL` made the selection. In Chrome and Notepad, the selection was Ctrl+A.
  - Text was read with `WM_GETTEXT` and `EM_GETSEL`, focus with `GetGUIThreadInfo`, and the clipboard with ctypes `CF_UNICODETEXT`.
  - UI Automation was used only to locate the app's controls and to read Chrome and Notepad values. Every click was a synthesized mouse click, made only after `WindowFromPoint` confirmed the topmost window under the point belonged to the fixture process.
  - Screenshots were taken with Pillow `ImageGrab`.
- **Synthesized vs physical input:** hotkeys and clicks arrived as injected input, and selections were made with `EM_SETSEL` rather than a mouse drag. The timing of physical input may differ. The F-2 lost pastes happen on the app's own injected Ctrl+V while my driver was idle.
- **Another instance was running:** a Prompt Optimizer RC started by `qa_rc_launch.py local`, PID 26524, was already running and was left untouched. It shows its own Chinese capsule over the same fields and holds Ctrl+Shift+Alt+P, O and I.
  - Once its capsule covered ours and I opened its Settings window by mistake. I closed that window with WM_CLOSE, and the three screenshots from that moment are renamed `INVALID-other-instance-*.png`.
  - After that, clicks were guarded so they only reach our windows.
- **Privacy scan:** I searched `runs.log`, `fixture-calls.json` and all fixture console logs for the sentinel, the editor, Chrome and Notepad sample texts, window titles, the feedback text and the result text. There were **0 hits**.
  - `runs.log` holds only counts, timings and the app name, never prompt text, titles or clipboard text.
  - One minor inaccuracy: the `started` line always says `hotkey=Ctrl+Shift+Alt+P`, even under the fixture's F9.
- **Cleanup:**
  - I stopped the fixture app, both undo editors and the throwaway Chrome, and deleted Chrome's profile folder.
  - I closed Notepad with WM_CLOSE; no save prompt appeared. Win11 Notepad keeps session state, so its next launch may restore an unsaved tab for `%TEMP%\po-acceptance-4319c2f\notepad-target.txt`. That tab can be closed without saving.
  - I saved the user's clipboard text at the start (not logged) and restored it at the end; I checked that it was equal.
