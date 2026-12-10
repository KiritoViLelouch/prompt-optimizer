# Batch 2 — Codex handoff

Prompt Optimizer 2.4 · Dark / Light / Liquid Glass · EN / 中文.
This document covers interactions, states and implementation notes. The renders and live HTML are the visual spec, and `src/css/tokens.css` is the source of truth for values. Do not hard-code numbers from screenshots.

> **Proposed vs existing.** Elements with a dashed pink outline and a `PROPOSED` tag are new behaviour that 2.3 doesn't have (P1–P3, shortcut recording, result-panel keys). Everything else restyles existing 2.3 features, except Voice, which is *Planned*. The marker is for review only and never ships.
>
> **Simulated data.** Candidate text, model names, Intent Guard results, timings, provider rows and memory examples are sample data and are labelled "Simulated" in every artboard. Nothing here claims a provider status, a benchmark or a cloud-learning result.

---

## 1 · Screen inventory

| ID | View | Live source | Notes |
|---|---|---|---|
| B2-01 | General (updated) | `screen.html?page=general` | New shortcut defaults; voice row shows "Planned". |
| B2-02 | Shortcuts | `?page=shortcuts` | Presets, recorder states, in-panel keys, XBUTTON2 rules. See `02-shortcuts-proposal.md`. |
| B2-03 | Voice (planned) | `?page=voice` | Concept page; every control is disabled except "See concept". |
| B2-04 | Providers (BYOK) | `?page=providers` | List + detail split; the key is never displayed. |
| B2-05 | Models | `?page=models` | Candidate slots (count, variant, model per slot). |
| B2-06 | Prompt profiles | `?page=profiles` | Per-scenario profiles with EN/ZH instructions. |
| B2-07 | Language | `?page=language` | UI language, output language rule, live ZH capsule preview. |
| B2-08/09 | Memory Center | `?page=memory` / `memory-examples` | Learned preferences with evidence; Examples tab. |
| B2-10 | Privacy | `?page=privacy` | Four independent permissions. |
| B2-11 | Optimization flow | `optimize.html?view=flow` | Inline / Docked / Hybrid, then the five-step storyboard. |
| B2-12 | Compact results | `?view=results` | Single vs multi candidate, Intent Guard pill states, More menu. |
| B2-13 | Compare | `?view=compare` | Review window: Original vs candidate, word diff. |
| B2-14 | Refine + versions | `?view=refine` | Feedback composer, version timeline. |
| B2-15 | Intent Guard | `?view=guard` | Evidence list, inline marks, fix paths. |
| B2-16 | Voice concept | `?view=voice` | Ready, listening, transcript, transcribing, error, voice feedback. |
| B2-17 | Privacy states | `?view=privacy-states` | Cloud-learning states, revoke dialog, empty Memory, toast. |
| B2-18 | **Proposals P1–P2** | `?view=proposals` | Clipboard-fallback gate, target row, three Replace outcomes plus paste error (copy-only also covers focus moved to another editor), Reopen from the failure toast and the existing capsule's Settings menu, fresh selection before Replace, and Back to compact from the expanded picker. Tray and hotkey are deferred. **Proposed**, see `05`–`07`. "What's applied" comes later. |
| — | Interactive prototype | `src/prototype/index.html` | Run through a local server (see README). |

Every view exists in all three themes. ZH renders: `B2-zh-*`.

---

## 2 · New components (Batch 2)

All of these are in `components.css` and use tokens only.

| Component | Class | Used in |
|---|---|---|
| Split list/detail | `.split .list .li .detail` | Providers, Profiles, Memory |
| Key/value row | `.kv` | Provider detail (key is a fixed-length mask `••••••••••••••••`; never shown, never revealed) |
| Candidate slots | `.slots .slot` | Models |
| Feedback chips | `.fchips .fchip` | Refine composer, Profiles |
| Tabs | `.tabs` | Memory Center |
| Evidence item | `.evi` | Memory preference → supporting edits |
| Permission row | `.perm` | Privacy (lead icon, title, description, state chip, toggle) |
| Banner | `.banner` + `.warn` / `.plan` | Guard warning, planned features |
| Shortcut recorder | `.keys` + `.field-msg` | Shortcuts |
| Review window | `.rwin .rwin-head .rwin-body(.three) .rail .rc .main .cmp .pane .rside .rwin-foot` | Compare / Refine / Guard |
| Version timeline | `.vers .ver` | Refine |
| Composer | `.composer` | Refine, voice feedback |
| Guard check | `.chk`, `.quote`, `mark.g-ok`, `mark.g-warn` | Intent Guard |
| Voice | `.rec .pulse .meter .transcript` | Voice concept |
| Dialog / Toast / Menu / Empty | `.dialog .toast .menu .mi .msep .empty` | Throughout |

Builders in `src/js/optimize.js` (`PO.result()`, `PO.review(mode)`) show exactly which markup each state needs.

---

## 3 · Interaction specs

### 3.1 Dot → Capsule → Result

> **Superseded in part by review 3 (docs/11 §4):** the capsule now anchors outside the focused field and rests as a small tab. It yields while typing and while any of our surfaces is open. Toasts, the result action bar, materials and CJK rules are also revised there.

| Stage | Enter | Exit |
|---|---|---|
| **Hidden** | — | The selection is stable for 250 ms → **Dot** |
| **Dot** | Fade 120 ms. Inline: 6 px right of the selection end and 2 px below the caret line. Docked: active monitor edge, at 42 % of the height. | Click → Capsule. Selection cleared → Hidden. Focus moves to another app → Hidden. |
| **Capsule** | Grows from the dot over 180 ms (`--ease-emphasized`). The left edge stays on the dot. The capsule never resizes on hover. | Optimize → Busy. Close / Esc → Dot. |
| **Busy** | The Optimize slot becomes "Optimizing" with a spinner. The selection is captured once. | Done → Result. Esc / Close → cancel the request → Capsule. |
| **Result** | Opens 8 px below the capsule, with its left edge aligned to it. Flips above when there is less than 420 px below. It never covers the capsule. | Replace / Enter → Replaced. Expand / C → Review. Esc → Capsule. |
| **Replaced** | Pastes over the original selection, restores the clipboard, and shows the toast "Replaced · Undo" for 6 s. | Undo puts the original text back. |

- **Hybrid rule:** use Inline only when the caret rectangle is reliable (UIA `TextPattern` or `GetGUIThreadInfo` caret, with a non-zero rect inside the window). Otherwise use Docked. This is decided once per focus change. **Nothing follows the mouse.**
- **Hover:** a tooltip appears after 400 ms ("Click to open Prompt Optimizer"; the mic shows "Voice input · Planned"). Hover never expands anything.
- **Edges:** clamp the panel 8 px inside the work area of the monitor that holds the anchor. Shift it, never mirror it.
- **Focus:** the dot and capsule are `WS_EX_NOACTIVATE`, so the host keeps focus and selection. The result panel takes keyboard focus only after the user presses a key or clicks inside it.

### 3.2 Result panel keys (local, only while the panel has focus)

`1–6` select · `↑ ↓` move · `Enter` replace · `Ctrl+C` copy · `E` edit · `R` regenerate · `C` compare (review) · `/` focus feedback · `Alt+← / →` previous/next version · `Esc` back one level (Review → Result → Capsule → Dot).

### 3.3 Candidates

- The count and the variant per slot come from **Models**. With "Two variants from the same model", the Concise / Detailed / All filter appears. With one candidate, the list and the filter are hidden (B2-12, left).
- Each candidate shows its index, its text (4 lines when selected, 2 otherwise), a variant chip, the model in mono, and a Copy action on hover.
- **Regenerate** replaces all candidates. Versions belong to a single candidate (see 3.4).
- **Original** is always reachable: the strip in the compact panel, and the first item in the review rail.

### 3.4 Review window: Compare / Refine / Intent Guard

- A native, resizable window: 980 px wide in Compare and 1120 px in the three-column modes. It opens centred on the host app's monitor. Esc closes it and keeps the compact panel's state.
- **Compare:** left and right pickers each accept Original, any candidate or any version. "Show changes" toggles word-level insert/delete highlights. Replace, Copy and Edit act on the right-hand pane.
- **Refine:** the composer (free text plus chips such as More concise, More detailed, Add steps and Keep my wording) applies **only to the selected candidate** and creates `v(n+1)`.
  - The version timeline shows the feedback that produced each version, and "Back to vN" restores an older one.
  - Versions are kept until the result is closed. "Reopen last result" (`Win+Alt+Z`) brings them back for 10 minutes.
- **Intent Guard:** five check types (constraint, negation, identifier, formatting, deliverable).
  - Each check quotes the user's words ("You") and the result's words ("Result").
  - Inline marks: `g-ok` is an underline, and `g-warn` is a wavy amber line.
  - "Fix with refinement" pre-fills the composer with `Keep: <constraint>`.
  - **Guard never blocks Replace.**

### 3.5 Intent Guard pill states

| State | Pill | When |
|---|---|---|
| No issues | neutral `No issues found` (tooltip: rule-based, not a guarantee) | All checks pass. 2.3 shows nothing here; never word it as “kept”. |
| Needs attention | amber `Review intent · N` (2.3 wording) | At least one check is warn |
| Not checked | neutral | The text is too short or has no extractable constraints |
| Check failed | red, with retry | The guard request errored or timed out. Never show it as "kept". |

### 3.6 Providers, models and profiles

- **BYOK:** the key field accepts paste and stores the key in **Windows Credential Manager** (DPAPI). The UI only ever shows a fixed-length mask, with no reveal button.
  - Use the 2.3 status vocabulary: *Connection verified* · *Key saved · connection untested* · *Connection test failed* · *Credential store unavailable*. "Verified" comes only from a real "Test connection" call.
  - 2.3 routes: OpenCode Go (default) and Gemini are enabled. OpenAI, Anthropic and DeepSeek direct routes are **pending live validation** and are shown that way (B2-04).
  - 2.3 has a Show/Hide key button; the design removes it (secrets are never displayed).
- Models list only the models the provider returns, or the ones the user typed. The tables are populated from simulated data.
- Profiles are per scenario, and each one can hold separate EN and 中文 instructions. The output-language rule is on Language: *Match input* (default), *Always EN* or *Always 中文*.

### 3.7 Memory Center and privacy

There are four **independent** permissions:

| # | Permission | Default |
|---|---|---|
| 1 | Learn from my edits | On |
| 2 | Retain personal examples locally | On |
| 3 | Allow personal examples to be sent externally (to your configured provider) | Off |
| 4 | Allow cloud semantic learning | Off |

The only dependency is that #3 needs #2. Turning #2 off also turns #3 off, and the dialog says so (B2-17).

Cloud semantic learning has these states:

| State | Toggle | Shows |
|---|---|---|
| Authorization required | Off | "Review & authorize…" |
| Pending verification | On | Spinner and "Nothing learned in the cloud yet" |
| Validation failed | Off | Error and Retry |
| Revoked | Off | Deletion requested and pending |

- **Show no success stats** until a real provider has been verified.
- Revoke dialog: *Keep existing examples* (default) or *Delete all N* (can't be undone).
- Memory empty state: "Nothing learned yet".

### 3.8 Voice (planned)

Hold the mic (or `Win+Alt+V`) to talk, and release to stop. Auto-stop after 8 s of silence. The flow is: Listening (timer, level and partial transcript) → Transcribing → Transcript ready.

- By default the transcript is shown with **Optimize / Insert as text / Retry**. The "Optimize immediately" option skips that step.
- Errors: mic blocked by Windows, no mic found, endpoint unreachable, nothing heard.
- The capsule keeps the same five items. Only the Optimize slot changes content.

---

## 4 · Implementation notes (PySide6)

1. **Native first, WebView optional.**
   - Native: settings window, capsule, dot, toasts.
   - The review window can use `QWebEngineView` with these exact CSS files (the tokens map 1:1), or native `QTextBrowser` plus a custom diff renderer.
   - Use one engine per window and don't mix them inside one surface.
2. **Glass.** CSS `backdrop-filter` blurs only web content, not the desktop.
   - For real translucency, use DWM: `DwmSetWindowAttribute(DWMWA_SYSTEMBACKDROP_TYPE = DWMSBT_TRANSIENTWINDOW)` (Acrylic) for floating surfaces and `DWMSBT_MAINWINDOW` (Mica) for Settings, with `WA_TranslucentBackground`.
   - The tint and rim come from the glass tokens.
   - Fallback (Windows 10, "Transparency effects" off, battery saver): render Glass with the Dark theme's solid `--win-bg`, keeping the glass rim and accent. (Not yet a token; add `--glass-fallback-bg` in Batch 3.)
3. **Global shortcuts.** Use `RegisterHotKey` with `MOD_WIN | MOD_ALT | MOD_NOREPEAT`. A failed registration is the "In use by another app" state.
   - Keep a reserved list (Win+Alt+D, K, R, G, T, B, M, PrtScn, Space, ↑, ↓, Enter) and check it before registering.
   - Register as soon as the user records a chord. There is no Save button.
4. **XBUTTON2.** Use a `WH_MOUSE_LL` hook on its own thread, and return quickly (Windows drops slow hooks after roughly 300 ms).
   - Swallow the event **only** when a non-empty selection exists and the foreground process is not on the exclusion list. Otherwise pass it through, so browser Forward still works.
5. **Selection and caret.**
   - Try UIA `TextPattern.GetSelection()` first, then `GetGUIThreadInfo` for the caret.
   - Fall back to a simulated Ctrl+C with clipboard save and restore. This fallback forces Docked mode.
   - Replace: set the clipboard, send Ctrl+V, then restore the clipboard after 300 ms.
6. **Scaling.** Everything is in DIPs. Set Per-Monitor V2 awareness, and anchor positions use physical pixels converted per monitor. Verify at 100, 125, 150, 175 and 200 %.
7. **Fonts.** Use Segoe UI Variable (with Segoe UI as fallback) and Microsoft YaHei UI for CJK, at weights 400/500/600 only. The ZH line height uses the same tokens. The ZH layouts were checked and nothing truncates in B2-zh-*.
8. **Motion.** Use `--dur-*` and `--ease-*` from the tokens. Respect "Animation effects" off (`SPI_GETCLIENTAREAANIMATION`) by switching to instant transitions.
9. **Accessibility.**
   - Every icon button has an accessible name (the `aria-label` in the HTML maps to `setAccessibleName`).
   - The guard state is announced as text, not as colour alone.
   - Focus rings use `--focus-ring`.
   - The minimum hit target is 32 px.

---

## 5 · Decisions needed (before Batch 3)

1. **Close while busy:** should it cancel the request (current design) or keep it running in the background, with "Reopen last result"?
2. **Shortcut defaults:** adopt the "Win + Alt" set, or keep the current Ctrl-based defaults with Win+Alt as an option?
3. **Providers:** which providers does 2.4 actually support? The list in B2-04 is illustrative.
4. **Candidate limit:** General offers 1–6 candidates (and in-panel keys `1–6`); the Models page shows 3 slots as an example. Confirm the real maximum.
5. **Voice engine** (when it ships): on-device (e.g. Windows.Media.SpeechRecognition / Whisper) or provider endpoint? This changes the "audio discarded" copy.
