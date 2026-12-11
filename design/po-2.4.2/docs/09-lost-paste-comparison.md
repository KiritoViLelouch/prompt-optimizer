# Lost-paste comparison (acceptance F-2): 2.2 baseline vs branch

**Date:** 9 Dec 2026.
**Builds:**
- **2.2:** `9369995`, the 2.2 baseline.
- **branch:** `feat/po-2.2-replace-recovery` at `4319c2f`.

**Status:** merged locally into `feat/prompt-optimizer-2.2` as `d04f8a0`, after the final checks in [10-final-acceptance.md](10-final-acceptance.md).
- Outcome fixes landed in `f5249ac` and were rerun natively; see "Rerun after the outcome fixes" below.
- The lost-paste root cause is still open.

## Setup

**Background processes**
- The local QA instance (`qa_rc_launch.py local`, PID 26524, build `7a97eba`) was confirmed idle. It was closed gracefully with Ctrl+C on its own console, and its temporary profile was removed on exit.
- One unrelated program stayed running throughout: OK-WW v3.8.24 (PID 87604).

**Each build**
- Only one fixture instance ran at a time, each with `--undo-check`.
- Each used its own disposable profile, pre-set to scenario "development", English and compact mode, so that onboarding doesn't open.
- Both used the same disposable two-field editor (`tests/windows_undo_editor.py`, identical in both trees), held on top during the runs.

**Each attempt**
1. Reset Edit A.
2. Click into it and select "Review the sample".
3. Press Ctrl+Shift+Alt+F9 and wait for the candidate.
4. Click Replace.
5. Read Edit A back with `WM_GETTEXT` after 2.5 s. If it is unchanged, read it again 3 s later.

**Groups**
- **single:** Edit A holds one line.
- **multi:** the same text with a CRLF inserted after the selection.

20 attempts per group per build, run in blocks of 10, alternating between groups.

**Classification, from readback only**

| Class | Meaning |
|---|---|
| changed | Edit A equals the text before + result + the text after, exactly. |
| unchanged | Edit A is identical to its state before Replace, including after the extra 3 s. |
| other | Anything else. None occurred. |

**Also recorded:**
- Whether the clipboard holds the result exactly.
- The toast text.
- The app's log line.

**Evidence:** `%TEMP%\po-f2-compare\`
- `results.jsonl`: one record per attempt.
- `run-*.out`: driver output.
- `scripts\`: the driver, launcher and tally scripts.

The driver crashed three times on a closing toast (UI Automation error) after clicking Replace. Those 3 branch attempts have no readback and are not counted. Replacement attempts were run so every group has 20 recorded attempts.

## Results

| Build | Group | Recorded | **Editor changed** | Unchanged | Other | Clipboard holds result, when unchanged | Message shown when unchanged | Log when unchanged |
|---|---|---|---|---|---|---|---|---|
| 2.2 | single | 20 | **19** | 1 | 0 | 1 of 1 | "Replacement pasted." | `applied` |
| 2.2 | multi | 20 | **17** | 3 | 0 | 3 of 3 | "Replacement pasted." | `applied` |
| branch | single | 20 | **18** | 2 | 0 | 2 of 2 | "Pasted into Python · couldn't confirm the result. Check the text there." | `applied` |
| branch | multi | 20 | **18** | 2 | 0 | 2 of 2 | same as above | `applied` |

**Every changed attempt** showed the verified message:
- 2.2: "Replaced. Undo is available briefly in this editor."
- branch: "Replaced in Python · verified".

**Readback on unchanged attempts:**
- No unchanged attempt changed later.
- None had a partial or stray edit.

## What this shows

1. **The problem predates this work.**
   - 2.2 left the editor unchanged in 4 of 40 attempts, and the branch in 4 of 40.
   - The paste path in `_apply_choice` is the same code in both.
2. **Line breaks aren't clearly a factor in this sample.**
   - 2.2: 1 single-line vs 3 multi-line. Branch: 2 vs 2.
   - The acceptance run's 6 of 18 vs 1 of 17 isn't reproduced at this size.
3. **Pattern:** 4 of the 8 unchanged attempts were the first attempt of a block, right after a pause and a new driver process. That's a lead to investigate, not a proven cause.
4. **Messages**
   - 2.2 claimed success ("Replacement pasted.") every time the editor was unchanged.
   - The branch no longer claims success, but "Pasted into …" is still wrong, because the readback shows nothing arrived.
   - Both builds log `applied`.
5. **Clipboard:** it held the result in all 8 unchanged attempts. Saying "Result copied" would have been true here, but the build doesn't check this in that path, as described under fix 2 below.

## Proposed fixes before merging (not made yet)

1. **Use the readback to tell "unchanged" apart from "unverified".**
   - For targets that support readback (the Win32 `Edit` path, where `_prepare_undo` returns a plan): extend `_confirm_undo`'s readback window. It currently gives up after about 0.25 s; I suggest about 1 s.
   - If the editor is still exactly in its "before" state, report a new outcome, `not_pasted`:
     - **Clipboard holds the result:** "Not replaced — the paste didn't reach {app}. Result copied; paste with Ctrl+V."
     - **Otherwise:** "Not replaced — the paste didn't reach {app}. Reopen to copy the result."
   - Both offer Reopen and no Undo.
   - Targets without readback keep "Pasted into … couldn't confirm".
2. **Say "Result copied" only when it's true.** `copy_only` currently says it without checking. Check `_clipboard_holds(chosen)` first; if the check fails, use the not-copied wording. `paste_error` already does this.
3. **Correct the log.** Log `applied` only after a verified or unconfirmed paste. Log `not_pasted`, `copy_only` and `paste_error` as themselves. Counts only, no text.
4. **Don't retry the paste automatically in this pass.** A retry could double-paste if the readback is late. The honest outcome, plus Reopen and the clipboard, lets the user recover safely.

Each fix gets unit tests with the existing platform doubles. Then the native single-line and multi-line comparison runs again on the branch.

## Rerun after the outcome fixes (`f5249ac`)

**Changes, one commit on top of `4319c2f`:**
- After the single Ctrl+V, the app reads the same editor back for up to `PASTE_READBACK_SECONDS = 1.0`, every 0.05 s.
- `applied` is logged only when the readback verifies the replacement.
- If the editor is still exactly as it was before, the outcome is "Not replaced — the paste didn't reach {app}." with Reopen, and the log says `not_replaced`.
- If there's no readback or it's inconclusive, the outcome is "Paste sent; result unconfirmed. Check the text in {app}." and the log says `paste_unconfirmed`.
- "Result copied" appears only if `_clipboard_holds(chosen)` is True when the outcome is reported. This now applies to not replaced, copy-only and paste error.
- The target and selection re-checks are unchanged, and Ctrl+V is still sent at most once.

**Tests**
- Suite: 117 tests, OK. The agent ran it twice, and I ran it again independently.
- Locale check: PASS, 301 keys.

**Native run**
- Same driver and editor, one instance (fixture PID 91812), a new seeded disposable profile, 20 + 20 attempts in alternating blocks of 10.
- No driver errors and no attempts skipped. One extra smoke run first, not counted.

**Editor changes, from readback only**

| Build | Group | Recorded | **Editor changed** | Unchanged | Changed later |
|---|---|---|---|---|---|
| `f5249ac` | single | 20 | **17** | 3 | 0 |
| `f5249ac` | multi | 20 | **20** | 0 | 0 |

**Message and log accuracy, scored against the readback**

| Group | Editor changed → | Editor unchanged → | Accurate |
|---|---|---|---|
| single | "Replaced in Python · verified" + `applied`, 17 of 17 | "Not replaced — the paste didn't reach Python. Result copied; paste with Ctrl+V." + `not_replaced`, 3 of 3. The clipboard held the result in 3 of 3. | **20 of 20** |
| multi | "Replaced in Python · verified" + `applied`, 20 of 20 | — | **20 of 20** |

No attempt logged `applied` without a verified change, and none said "Result copied" when the clipboard didn't hold the result.

**Not exercised natively in this run**
- The unconfirmed path, which needs a target without readback, such as Chrome or RichEdit.
- Clipboard-check-failed wording.
- Both are covered by unit tests. Acceptance case B2 covers the unconfirmed path natively.

**Underlying issue: still open.** Across all three runs, 11 of 120 native Replace attempts left the editor unchanged:

| Build | Unchanged |
|---|---|
| 2.2 | 4 of 40 |
| `4319c2f` | 4 of 40 |
| `f5249ac` | 3 of 40 |

The outcome is now reported truthfully, but the paste itself still sometimes doesn't arrive.

## Caveats

- Input was synthesized (`SendInput`). Selections used `EM_SETSEL` after a real click.
- 20 attempts per group is a small sample.
- The result cache was on: after the first run, candidates came from the cache. This was the same for both builds.
- OK-WW was running during all runs.
