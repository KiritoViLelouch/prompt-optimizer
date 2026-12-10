# 12 · Batch 2.5: coverage pass (final)

**Status:** final. These are Design Director decisions that close the gaps listed in the work order (§12).
**Boards:**
- `B25-01-history-*`: Settings › History & Advanced.
- `B25-02-states-*`: streaming, errors and High Contrast.
- `B25-03-onboarding-*`: onboarding.
- `B25-04-shortcuts-final-dark`: Shortcuts, final.
- ZH variants: `B25-zh-*`.
- QA renders: `QA-pseudo-{states,onboarding,history}-*`.

**Code:**
- `src/js/pages3.js`: `PO.pages.history`, `PO.resultState(kind)`, `PO.onboarding(step)`.
- The "BATCH 2.5" section in `src/css/components.css`.

## 1 · Streaming and partial results (`PO.resultState('generating' | 'partial' | 'copyfail')`)

**Opening and live updates**
- The result panel opens as soon as the request starts, so there is no separate "loading" toast.
- The title shows "Optimizing · N of M ready". The brand mark becomes a spinner.

**Each candidate slot shows its own state:**
- **Finished:** normal and selectable.
- **Being written:** text streams in with an accent caret; it can't be selected.
- **Waiting:** a three-line skeleton with "Waiting for the model".
- **Failed:** a warning row with its reason and its own **Retry**. The slot keeps its position.

**Actions while streaming**
- Copy and Replace act on the selected *finished* candidate.
- Replace follows exactly the same re-check, paste and readback path as at any other time.
- Intent Guard runs per candidate as each one finishes. The pill reads "Checking…" until the selected one is checked.
- **Stop** cancels the remaining requests and keeps finished candidates. Esc does the same. A second Esc closes the panel.

**Copy failure**
- "Copied" appears only after the clipboard read-back matches.
- Otherwise the button reads "Couldn't copy · Try again", in a danger outline, still clickable, with an aria-live announcement.
- There is no automatic retry.

**Backend notes**
- If the backend doesn't stream tokens, use the same panel and slot states without the live text: slots go from waiting straight to finished. That is acceptable and needs no deviation entry.
- The capsule's busy state (B2-11 step 4) still applies until the panel opens.

## 2 · Errors (`PO.resultState('timeout' | 'auth' | 'ratelimit' | 'offline' | 'provider')`)

When the whole request fails, the candidate list is replaced by one reading plate. It contains an icon, a title (what happened) and a description (why, plus "Nothing was replaced; your text is unchanged."), followed by at most one primary action.

| Kind | Trigger | Title | Actions |
|---|---|---|---|
| timeout | no reply within the per-request timeout | The model didn't reply in time | Retry (primary) · Providers |
| auth | 401/403 | {Provider} didn't accept the API key | Providers (primary), opening on that provider. **No Retry.** |
| ratelimit | 429 | Rate limit reached | Retry, disabled until `Retry-After` runs out, with a live countdown |
| offline | DNS, connect or proxy failure | Can't reach {Provider} | Retry |
| provider | 5xx or an invalid reply | {Provider} returned an error | Retry · Providers |

**Rules**
- The Original line stays visible.
- Response bodies, keys and prompts are never shown or logged; only the status code and the provider name are.
- Errors raised from the capsule open this panel, not a toast.
- Toasts stay for Replace outcomes only (docs/11 §2).
- Existing string keys are reused where they fit: `timeout`, `candidate_error`, `candidate_timeout`, `rewrite_error`, `clipboard_error`. The new strings (EN/ZH in `pages3.js`) are `err_timeout_title`, `err_auth_title`, `err_auth_desc`, `err_rate_title`, `err_rate_desc`, `err_offline_title`, `err_offline_desc`, `err_provider_title`, `err_provider_desc`, `nothing_replaced`, `copy_failed`, `stop`, `optimizing_progress`, `writing`, `waiting_model`. Codex adds them to `ui_strings.py` and logs them (work order §1.2).

## 3 · High Contrast

- **When:** a Windows contrast theme is on. In WebView2, `forced-colors: active` → the host sets `data-contrast="high"`, and the shell sets `data-transparency="off"` with no backdrop and no shadows.
- **What changes:**
  - Every token maps to a CSS system colour, so the user's own palette is used exactly:
    - canvas and surfaces → `Canvas`;
    - text → `CanvasText`;
    - secondary text and dividers → `GrayText`;
    - primary and selected → `Highlight` / `HighlightText`;
    - code and links → `LinkText`;
    - buttons → `ButtonFace` / `ButtonText`.
  - No glass, gradients, tints, glows or shadows.
  - Structure comes from 1 px `CanvasText` borders.
  - The selected candidate gets a 2 px Highlight border; focus is a 2 px Highlight outline.
  - Status colours (success, warning, danger) collapse to text colour; **icons and words carry meaning, never colour alone**, as everywhere else in the kit.
- `forced-color-adjust: none` is set on the root in forced-colors mode, so Chromium doesn't strip the box-shadow borders. Every colour used is still a system colour.
- The theme choice (Dark/Light/Glass) is remembered and returns when contrast is turned off.
- **Boards:** Aquatic (dark) and Desert (light) are simulated with their documented colours. **T3 check:** run under the real Aquatic and Desert themes at 100 % and 175 %.

## 4 · Shortcuts (final)

**Preset rollout**
- **New installs:** the **Win + Alt** preset:

| Action | Shortcut |
|---|---|
| Optimize | `Win+Alt+O` |
| Show capsule | `Win+Alt+P` |
| Reopen last result | `Win+Alt+Z` |
| Predict | `Win+Alt+I` (off by default) |
| Voice | `Win+Alt+V` (planned, inert) |
| Settings | unassigned |
| Show or hide the tab | unassigned |

- **Upgrades from 2.3:** keep **Current (2.3)**: `Ctrl+Shift+Alt+P/O/I`. No chord changes silently.
  - Reopen gets `Ctrl+Shift+Alt+Z` in the Current preset, because 2.3 had none.

**Registration and conflicts**
- Each chord is registered with `RegisterHotKey`.
- On failure the row shows "In use by another app" and the previous working chord stays active.
- The Windows-reserved list (docs/02 §2) is rejected in the recorder.

**In-panel keys**
- The full in-panel key list applies to the **review window** (an activating window).
- The compact panel never takes focus; its keys stay exactly as on the baseline (work order §6.5).

**Other rules**
- The tab tooltip and onboarding always show the user's actual Optimize chord.
- The XBUTTON2 safeguards are unchanged (docs/02).

## 5 · Onboarding (final, `PO.onboarding(0…4)`)

- **Format:** a normal activating window, 640 px wide, with a 5-step progress bar.
- **When it shows:** first run only. Closing at any step applies the defaults.

| Step | Content |
|---|---|
| 1 · Welcome | Theme and language, previewed live. |
| 2 · Scenario | The five 2.2 scenarios. |
| 3 · Results | Compact or Expanded. |
| 4 · Model | Provider and API key. |
| 5 · Try it | Practice in a field inside our window, using the real tab and tooltip. Nothing is sent to other apps. |

**Step 4 details**
- The key field is write-only and is masked with a fixed-length mask after saving.
- The key is checked with a minimal request.
- "Set up later" is allowed. Without a model, Optimize opens Providers instead of failing.

**Implementation notes**
- Strings reuse the existing `scene_*`, `choose_*`, `overlay_*` and `onboarding_*` keys where they exist.
- Existing users never see onboarding.
- This replaces `ui/qt/onboarding.py` in web mode.

## 6 · Settings › History & Advanced (final, `PO.pages.history`)

**Sections**
- **History:** keep on/off, retention, result cache, then a list filtered by outcome (All / Verified / Not replaced / Unconfirmed). Each item offers Copy result and Delete.
  - The success-rate line counts verified replacements only, matching `HISTORY_OUTCOMES`.
  - Clear history asks for confirmation.
- **Appearance & accessibility:** Transparency (Follow Windows / Reduce), and the High contrast status, read-only, following Windows.
- **Troubleshooting:** open the log folder; export diagnostics. Neither ever includes text, results, clipboard contents or keys.
- **Compatibility:**
  - Interface Standard/Classic: the `ui_backend` web/qt switch, applied after a restart.
  - Legacy edge capsule (`chip_enabled`) with Show only on hover (`chip_hover_only`). While it's on, General › Floating entry is disabled with a note.
- **Reset all settings:** keys, history and Memory data are kept unless the user chooses otherwise.

**Reopen and history**
- "Reopen last result" works for 10 minutes even with history off (unchanged from 2.2).
- History items are **not** Reopen targets: Copy only. Replace always needs a fresh selection.

## 7 · Voice review (still planned; not in 2.4)

**What already exists.** The concept (B2-16) and settings (B2-03) cover:
- ready, listening with a live transcript, transcribing, transcript ready, and errors (permission, no mic, endpoint unreachable, silence auto-stop);
- voice inside the feedback composer;
- privacy (audio discarded).

**Decisions that complete it for a future batch:**
1. **Placement:**
   - The listening and transcript panel uses the result-panel anchor (§6.4 of the work order): below the field, never covering it.
   - The capsule stays visible while listening. This is the only state where it shows alongside our panel, because it carries the timer and stop control.
2. **"Insert as text"** writes into the field through exactly the same re-check, paste and readback path as Replace, with the same outcome toasts. It is not a separate write path.
3. **Esc** cancels listening and discards the audio. Releasing the hold ends capture.
4. **Cloud speech-to-text** needs its own consent, like AOI cloud learning. On-device is the default when it's available.
5. **Language:** auto-detects EN/ZH. The transcript follows the UI's CJK rules.

**2.4 scope (unchanged):**
- the mic in the capsule is disabled with a "Planned" tooltip;
- the sidebar entry carries the "Planned" tag;
- no audio code.

## 8 · What is still open (owner content decisions, not design gaps)

- The provider list (which providers ship as presets).
- The final default model per scenario.

Layouts are final either way.
