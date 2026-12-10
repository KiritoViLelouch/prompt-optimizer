# Feature review — how Prompt Optimizer works today, and what to change

> **Revision after review 1 (9 Dec 2026).**
> - **Scope.** This pass is P1 (clear Replace outcomes, including gating clipboard fallback before anything is sent) and P2 (recover the last result: 10 min, no model call, fresh selection before Replace). P3 "What's applied" is a later pass, starting with an accurate per-request summary.
> - **Baseline.** Implementation starts from the 2.2 checkpoint `9369995`. Baseline: 79/79 offline tests pass with `-X utf8`.
> - **Corrections to this review:**
>   - **No tray icon exists** in 2.2 or 2.3, so the tray entry is a new surface.
>   - The real capsule has **Voice · Optimize · Settings, with no More**.
>   - Undo needs a classic Win32 `Edit` control. Windows 11 Notepad is RichEdit, so it gets an *unconfirmed* paste, not Undo.
>   - Reopen has **no hotkey** in this pass.
> - **Review 2 (9 Dec 2026).**
>   - First-release Reopen entry points are the failure toast and the existing capsule's Settings menu.
>   - **Tray and hotkey are deferred**, so the P2 row below that mentions the tray is superseded.
>   - Replace with focus moved to another editor is copy-only.
>   - The expanded picker gets a Back to compact path.
>   - The fixture gets a call counter so zero calls are observable.
> - See `05-implementation-plan.md`, `06-codex-brief-p1-p2.md` and `07-windows-acceptance-brief.md`.

**Status:** proposal for the Batch 2 review. Nothing here is implemented.

**What I inspected (read-only, nothing modified).** The most recent app tree is `~/.codex/worktrees/aoi-23f-review/prompt-optimizer`: branch `codex/aoi-23f-independent-review`, commit `7a97eba`, 9 Dec. From it I read:

- `README.md`, `AGENTS.md`
- `docs/ARCHITECTURE.md`
- `docs/PROMPT-OPTIMIZER-2.2-HANDOFF.md`
- `docs/AOI-2.3F-*.md`
- `src/ui_strings.py` (all 376 UI strings)
- `src/ui/qt/runtime.py`, `src/ui/qt/picker.py`, `src/ui/qt/settings.py`
- `src/prompt_optimizer_clipboard.py`
- `src/windows_edit.py`, `src/undo_replacement.py`
- `design/reference/*.png` (the approved 2.1 design)

I did **not** run the app. Behaviour below comes from code and docs. Where I infer something, it is marked **(assumption)**.

---

## 1 · How someone uses it today

| # | Step | What happens (evidence) |
|---|---|---|
| 1 | Setup | The user clones the repo, runs `pip install`, copies `config.json`, and writes the OpenCode Go key with PowerShell. The README says this saves the key as local plaintext in `.gokey`. Settings → Providers can instead store keys in Windows Credential Manager (`storage_note`). Default setup: `opencode:gpt-6-luna`, **one** candidate, Quick Enhance. |
| 2 | First run | Onboarding asks for a scenario (5 presets), then the overlay mode (Compact or Expanded). |
| 3 | Trigger | Three ways: **Ctrl+Shift+Alt+P** (four keys), the Forward side button, or the hover capsule in a supported field.<br>- The side button swallows the browser's Forward action by default, and changes to it need a restart (`restart_shortcuts`).<br>- The capsule's Optimize button selects the **whole field** first. |
| 4 | Capture | The app simulates Ctrl+C and checks the clipboard sequence. The README says it "can read existing clipboard text when the foreground app fails to copy". **(assumption: the panel gives no signal when this fallback is used.)** |
| 5 | Generate | Each slot (1–6) has an *angle* (Concise, Complete the thought, Complete brief, Conversational, Cautious, Action-first), a model and a detail level. The app checks the cache first, then streams into cards. |
| 6 | Choose | In the picker the user can:<br>- switch the model per card<br>- give feedback (More natural, More concise, More detailed, Add steps, Avoid overexpansion)<br>- pick Quick adjustment or Full rewrite<br>- step through versions ‹ ›<br>- Compare, Edit (a modal dialog), Copy, Replace<br><br>Two things to note:<br>- **Esc closes the whole picker** (`picker.keyPressEvent`), and there are no other keys.<br>- Switching a card to another provider opens a **confirm dialog whose default button is Cancel** (`runtime.confirm`). |
| 7 | Replace | The picker closes, focus goes back to the editor, the app re-copies the selection and compares it with the draft, then pastes (`_apply_choice`).<br>- If the check fails, the toast says "*Selection could not be verified. Result copied.*" and is shown for about 2.2 s.<br>- **Undo works only when the target is a standard Win32 `Edit`** (`windows_edit._identity`), for 30 s. That excludes browsers, VS Code, chat apps, terminals and RichEdit. |
| 8 | After | When the picker closes, the session is gone: versions, feedback and the unchosen candidates. Triggering again on the same draft returns cached text. `history.jsonl` is written, but **nothing in the UI reads it**. |
| 9 | Personalize | Four separate systems change the request:<br>- **Scenario** (General)<br>- **Prompt Profiles** (a dialog, with an explicit Apply)<br>- **Personal Style** (a dialog, plus "Remember this preference" after an edit)<br>- **AOI Memory Center** (a dialog with a master switch, 5 toggles, retention days, a target AI, a *Save permissions* button, rules, sources, examples, and cloud learning with budgets entered in **micro-USD** and prices per million tokens)<br><br>Profiles, Style and Memory all open from General → Local preferences. |
| 10 | Extras | **Next-message prediction** (**Ctrl+Shift+Alt+I**, off by default) and **Benchmark** (sends a built-in sample to each active provider). |

---

## 2 · Friction, overlap and unfinished tasks

Each finding has a severity: ● high · ◐ medium · ○ low.

| # | Finding | Severity | Evidence |
|---|---|---|---|
| F1 | **Replace can end without finishing.** When verification fails, the result is copied and the panel is already closed. The 2 s toast doesn't say where to paste, and there is no way back to the panel. | ● | `_apply_choice` → `replace_copied`; `replace_candidate` closes the picker first |
| F2 | **Users can't predict Undo.** It works in Notepad-style `Edit` controls only. Elsewhere nothing appears, and the user can't tell before clicking Replace. | ● | `windows_edit._identity` class check |
| F3 | **Closing the picker throws work away.** Esc, a click outside, or a successful Replace all discard the versions and feedback. Reopening isn't possible. | ● | `picker.keyPressEvent`, `close_picker`; no history UI |
| F4 | **Four overlapping personalization systems.** Scenario, Profiles, Personal Style and AOI rules/examples all change the prompt.<br>- "Remember this preference" (Style) and "Add rule" (AOI) record the same kind of thing.<br>- An edit is captured twice: AOI records it automatically, and an optional second modal saves it as Style.<br>- The only place that lists what gets sent is the cross-provider confirm dialog. | ● | `edit_candidate` → `RememberStyleDialog`; `aoi_add_rule`; `provider_confirmation` |
| F5 | **Possible silent clipboard fallback.** The draft may come from old clipboard text with no indication. | ◐ | README "How it works" **(assumption about the signal)** |
| F6 | **Modal interruptions.** These all open a modal dialog:<br>- the per-switch provider confirmation (default Cancel)<br>- the Edit dialog<br>- the Remember dialog | ◐ | `runtime.confirm`, `CandidateEditor`, `RememberStyleDialog` |
| F7 | **Memory Center is heavy.** It has an explicit *Save permissions* button, although the rest of Settings saves immediately (`settings_subtitle`). Budgets are typed in micro-USD with per-million prices. | ◐ | `aoi_save_controls`, `aoi_cost`, `aoi_input_price` |
| F8 | **The API key can be revealed.** A *Show* button switches the key field to plain text. This conflicts with the brief's rule "never display secrets". | ◐ | `settings.toggle_key` |
| F9 | **Trigger ergonomics.** The main chord takes four keys. Prediction is a third chord. Shortcuts can't be changed in the app, and side-button changes need a restart. | ◐ | `shortcut_*`, `restart_shortcuts` |
| F10 | **Benchmark spends real requests.** The only warning is a single note line. | ○ | `benchmark_note` |

**Corrections to my own Batch 2 design**

These came out of the same inspection. They are fixed in this pass unless noted.

- **Intent Guard.** The app shows nothing when no evidence is found, and the checker is rule-based. My green "Intent kept" overclaims. It is now **"No issues found"** in a neutral style, with a "rule-based check" note. "Review intent · N" stays as the warning.
- **Providers.**
  - Only OpenCode Go and Gemini routes are enabled. OpenAI, Anthropic and DeepSeek are *pending live validation*. The Providers sample data now says so.
  - Status words now match the app: *Key saved · connection untested*, *Connection verified*, *Connection test failed*, *Credential store unavailable*.
- **Shortcuts.** The proposal compared against chords the app doesn't use. The real defaults are **Ctrl+Shift+Alt+P / O / I**. Ctrl+Shift+Alt is AltGr+Shift on international layouts, which is a rarer clash than AltGr alone, but still a clash. The page now has a **"Current (2.3)"** preset and a **Predict next message** row.
- **Candidate variants.** In the app each slot has an angle and a detail level. The Concise / Detailed filter only applies to "One model, two versions". The cards now show the angle. *(Partly fixed: the sample cards show it; the filter was not restricted.)*
- **Not yet in my screens (still to do):**
  - **"Send related rules with normal optimizations"** (`aoi_apply`) is a privacy control that exists today. It is now named in the Applied popover, but it still needs a row on the Privacy page, or an explicit merge into control #3.

---

## 3 · Shortlist

| | Idea | Solves | Feasible because | Model calls |
|---|---|---|---|---|
| **P1** | **Replace you can trust.**<br>- Before Replace, show the target and whether Undo is available.<br>- Mark the capture source (selection or clipboard).<br>- If the paste fails, keep the result one click away: "Copied — paste with Ctrl+V in Chrome", plus **Reopen**. | F1 F2 F5 | `self.target` and `origin` exist. The `Edit` class check can run at capture time. `_apply_choice` already knows each outcome (`clipboard_fallback`, `paste_error`, `paste_unconfirmed`, `verified_paste`). | 0 |
| **P2** | **Reopen last result.** Keep the last session (candidates, versions, feedback) in process memory for 10 min after the picker closes. Reopen it from the capsule's More menu, the tray, a hotkey, or the failure toast. | F1 F3 | The session object already holds versions. `UndoState` uses the same in-memory, time-boxed pattern. Nothing is written to disk, so `history_enabled` is respected. | 0 |
| **P3** | **"Applied to this request" — one transparency layer.**<br>- A chip in the result header (*Development · Payments profile · 3 memory rules*) opens a list of exactly what was sent, and to which provider.<br>- Consent for a provider switch moves inside the panel ("Send to Gemini?"), with "Don't ask again this session".<br>- "Remember" after an edit becomes one inline line that saves an AOI **manual rule**. This removes the second modal. | F4 F6 | `settings.profile`, `settings.style` and `settings.aoi` are already assembled for `provider_confirmation`. AOI records `aoi_last_injection` (rules and examples count). Manual rules exist (`aoi_add_rule`). | 0 (unchanged) |
| P4 | Simplify Memory Center: autosave, budget presets in plain currency, and Personal Style merged in as "Rules you wrote" (the legacy Markdown is kept byte-for-byte). | F4 F7 | Store migrations already exist (`migration_*.sql`) | 0 |
| P5 | Shortcuts that apply without a restart, plus result-panel keys (1–6, ↑↓, Enter, Esc steps back). *Already designed in B2-02 and B2-12; now marked Proposed.* | F9 | `RegisterHotKey` and the mouse hook run on the input thread | 0 |

**Quick fixes (no new capability):** remove the key-reveal button (F8). Show the request count and an estimated cost before Benchmark runs (F10).

**Not pursued now:** voice (still *Planned*), new providers (blocked on live validation), and prediction changes.

## 4 · Recommendation

1. **P1 and P2 together.** They finish the core task: select → optimize → *put it in place*.
   - Both cost no model calls and send no new data.
   - Both build on code that already passed review (`undo_replacement`, `_apply_choice`, the session).
   - Every user meets this loop on every run.
2. **The quick fixes F8, F10 and the Intent Guard wording.** These take hours and remove an honesty or security risk.
3. **P3.** Once four systems can change a prompt, users need one place that answers "what did this request use?".
   - P3 also removes two modal dialogs.
   - It touches the request snapshot, so it needs privacy review.
4. **P4**, then **P5**.

In this pass I designed **P1, P2 and P3**, with P5 marked. See `B2-18-proposals-*.png`, the updated result panel and flow, and the prototype. Every proposed element carries the **Proposed** marker: a dashed outline with a pink tag. That keeps it separate from *Planned* (amber, roadmap) and *Simulated* (outlined, sample data).
