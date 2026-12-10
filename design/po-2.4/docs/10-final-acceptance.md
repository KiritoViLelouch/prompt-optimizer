# Final acceptance and merge: P1 clear Replace outcomes · P2 recover the last result

**Date:** 10 Dec 2026.
**Status:**
- Merged locally into `feat/prompt-optimizer-2.2`. **Not pushed, deployed or released.**
- The lost-paste issue stays **open**.

## Final commits

| Commit | What |
|---|---|
| `f50dbc9` | T1 fixture call counter (test-only) |
| `2b7fd27` | T2 clipboard-fallback gate before any request |
| `501644f` | T3 target row and Replace outcome reporting |
| `fceeec9` | T4 recover the last result |
| `4319c2f` | T4 review: Reopen with history off; four UI fixes |
| `f5249ac` | Readback decides: `applied` / not replaced / unconfirmed; "Result copied" only when checked |
| **`b0f34b2`** | **Final feature commit.** History entries carry `outcome` = verified / not_replaced / unconfirmed |
| **`d04f8a0`** | **Merge commit** (`--no-ff`) on `feat/prompt-optimizer-2.2` |

**Target branch check:**
- `feat/prompt-optimizer-2.2` is the branch named in the plan (05, open question 1).
- Its remote tip, read with `git ls-remote` just before merging, was `9369995`, which is exactly this branch's base.
- No local branch existed. I created one tracking the remote and merged in a temporary worktree, which I then removed.
- The user's checkout (`fix/aoi-2.3f-real-world-learning`) was not touched.
- The merged tree is identical to `b0f34b2`.
- Local `feat/prompt-optimizer-2.2` is 8 commits ahead of `origin` (7 commits + merge). Nothing was pushed.

**Tests**
- Branch: 118 tests OK, run twice.
- Merged result: 118 tests OK.
- Locale check: PASS, 301 keys.

## History, logs and success statistics

**What is recorded is unchanged:**
- Verified, not-replaced and unconfirmed results are kept in History.
- Copy-only and paste errors write nothing.

**What `b0f34b2` adds:** each History entry carries an `outcome` field.
- Only `verified` counts as a success.
- Entries without the field (older ones) never count as successes.

**Logs:** each outcome has its own name: `applied`, `not_replaced`, `paste_unconfirmed`, `copy_only`, `paste_error`.

**Success statistics:** 2.2 has none today. Any future statistic must draw on the `outcome` field.
- 2.3F's legacy History import reads this file. The field is additive, so nothing breaks.
- When 2.2 is merged forward, the importer can use the field.

## Native acceptance on `b0f34b2`

**Setup**
- One fixture instance with a seeded disposable profile.
- Synthetic output; no model or API calls.
- The two-field Win32 test editor, plus a disposable RichEdit window, which cannot be read back.
- Evidence: `%TEMP%\po-f2-compare\accept*.jsonl`, `accept-fixture-calls.json` and `scripts\`.

| Check | Result | Evidence |
|---|---|---|
| **B2: unconfirmed path** (RichEdit, run twice) | **PASS** | Toast "Paste sent; result unconfirmed. Check the text in Python." with Reopen, **no Undo**. Log `paste_unconfirmed`; no `applied`. History outcome `unconfirmed`. 0 new calls during Replace. The editor itself did change both times: the readback shows the paste arrived. The message is honest, because the app can't confirm it. |
| **Reopen from the failure toast** | **PASS** | The picker came back with "Reopened from 1 min ago · … no model call" and the result shown. Calls changed by 0 / 0 / 0 (sessions / generate / cache_get). |
| **Manual recovery** | **PASS** | Copy from the reopened picker's card menu put the result on the clipboard. Before that I'd put a placeholder there, so the change is real. Selecting the text again and pressing Ctrl+V once replaced it. 0 calls. |
| **Reopen from the capsule** | **PASS** | The capsule's Settings showed "Reopen last result · 3 min ago" and "Settings". Reopen restored the picker with the result. Edit A was unchanged. 0 calls. |
| **C2: switching editors** (3 runs) | **PASS, 3 of 3** | Selected in Edit A, ran the hotkey, then clicked into Edit B and selected there, then clicked Replace. **Edit A and Edit B were both unchanged.** Toast "Not replaced — couldn't confirm the selection in Python. Result copied; paste with Ctrl+V." with Reopen, no Undo. The clipboard held the result. Log `copy_only`; no History entry. |
| History file written by the app | **PASS** | Outcomes: `verified, verified, unconfirmed, unconfirmed` (two warm-up Replaces, then two B2 runs). |

**Observations, not failures**
- **Copy in the single-candidate picker:** the compact single-candidate picker has no visible Copy button, as in 2.2. Copy is in the card's right-click menu and in the model chip's More actions submenu. The toast "Reopen to copy the result" therefore depends on a hidden action; the Design Kit should address this.
- **Capsule hover:** the capsule only appears while the pointer rests on a focused field (`chip_hover_only`). If it's already showing, a click on the field doesn't raise it above other windows, so the test driver had to let it hide first. This is existing 2.2 behaviour.

## Still open

- **Lost paste:**
  - About 1 in 10 Replace attempts into a native Win32 Edit change nothing: 11 of 120 across the three comparison runs in doc 09.
  - Outcome accuracy is fixed: those attempts now say "Not replaced" and log `not_replaced`. **Paste reliability has not improved.**
  - No automatic retry was added.
- **Earlier acceptance findings:** see 08 and 09. F-1 (countdown wording in the briefs) and F-4 (clipping at 175 %) predate this work and are unchanged by it.
