# Keyboard & mouse shortcuts — proposal (Batch 2)

Status: **design proposal**. Nothing here is implemented. All default chords must be checked at runtime with `RegisterHotKey`; any that fail registration show the "In use" state in the Shortcuts page.

## 1 · Why replace the old pattern

| Old / candidate chord | Problem |
|---|---|
| `Ctrl + Alt + <letter>` (e.g. the Batch 1 example `Ctrl+Alt+O`) | On Polish, German, Czech and other layouts, **AltGr is sent as Ctrl+Alt**, so the chord swallows real characters (`AltGr+O` → ó on Polish). It also collides with Office: `Ctrl+Alt+O` = Outline view and `Ctrl+Alt+V` = Paste Special in Word. |
| `Ctrl + Shift + <letter / Space>` | These are heavily used by IDEs and browsers (`Ctrl+Shift+P` command palette, `Ctrl+Shift+T` reopen tab, `Ctrl+Shift+Space` parameter hints). A global hotkey steals them from the focused app. |
| `Alt + Space`, `Ctrl + Space`, `Shift + Space` | System menu / PowerToys Run, Chinese IME on/off, IME full-/half-width toggle. Unsafe for a bilingual audience. |
| `Alt + Shift` combos | Switch the input language on many Windows setups. |
| `Win + H` | Windows voice typing. We must not shadow it, and voice input should not be confused with it. |

## 2 · Recommended default set — "Win + Alt"

Applications almost never bind the Windows key, so Win-modified chords don't steal app shortcuts, and they behave the same on every keyboard layout. Windows itself reserves some `Win+Alt` chords: `D` (date/time), `K` (call mute), the Game Bar's `R / G / T / B / M / PrtScn`, `Space` (PowerToys Command Palette), `↑ / ↓` (snap) and `Enter`. None of those letters are used below.

| Action | Default | Mnemonic / rationale | Scope |
|---|---|---|---|
| **Optimize selection** | `Win + Alt + O` | **O**ptimize. Two-hand chord, so accidental presses are unlikely. | Global |
| **Optimize selection** (mouse) | `XBUTTON2` (Forward) click | One click, no keyboard. Kept from the current app. | Global, low-level mouse hook |
| Show capsule at caret | `Win + Alt + P` | **P**rompt. Opens the capsule without running Optimize. | Global |
| Reopen last result | `Win + Alt + Z` | Like undo / go back. Restores the last result panel for 10 minutes. | Global |
| Voice — hold to talk *(planned)* | hold `Win + Alt + V` | **V**oice. Release ends capture. Distinct from `Win+H`. | Global |
| Toggle dot visibility | *unassigned* | Rare action, so it doesn't use up a chord by default. | Global |
| Open settings | *unassigned* | Available from the capsule. A tray icon is deferred (2.2 and 2.3 have none). | Global |

**XBUTTON2 safeguards** (the Forward button navigates in browsers and Explorer):
1. **Pass through when no text is selected** — on by default. If the selection probe (UIA `TextPattern`, then a clipboard probe) finds nothing, the click is re-injected, so Forward still works.
2. **Per-app exclusions** — list of process names where the button is never captured (e.g. games, remote desktop).
3. Long-press XBUTTON2 for voice is an *optional* toggle (off by default, planned).

## 3 · Alternative presets (offered in the UI)

| Preset | Optimize selection | Trade-off |
|---|---|---|
| **Win + Alt** *(recommended)* | `Win+Alt+O` | Layout-safe and app-safe. Two hands. |
| **Copy twice** *(opt-in)* | `Ctrl+C` then `C` within 400 ms, holding Ctrl | One hand and fits the existing copy habit. It needs a low-level keyboard hook, collides with DeepL and some clipboard managers, and can fire by accident during fast copying. |
| **Classic** | `Ctrl+Alt+O` | Familiar, but the AltGr and Office conflicts above apply. The UI warns when a non-US layout is installed. |
| **Custom** | any | Uses the recorder; it is validated against the reserved list and checked with `RegisterHotKey`. |

## 4 · In-panel shortcuts (local, only while the result panel has focus)

| Key | Action | Notes |
|---|---|---|
| `1`–`6` | Select candidate N | Only when focus is in the candidate list, not a text field |
| `↑ / ↓` | Move selection | |
| `Enter` | Replace selection in the host app | Primary action |
| `Ctrl + C` | Copy the selected candidate | Only when no text is selected inside the panel |
| `E` | Edit the selected candidate inline | `Esc` cancels the edit |
| `R` | Regenerate | |
| `C` | Toggle Compare | |
| `/` | Focus the refine (feedback) box | |
| `Alt + ← / →` | Previous / next version | |
| `Esc` | Expanded → compact → close (one step per press) | Focus returns to the host app |

## 5 · Settings UI behaviour (see `B2-shortcuts-*.png`)

* Choosing a preset fills every row; editing any row switches the preset to **Custom**.
* Recorder flow: click field → **Listening** ("Press a shortcut… Esc to cancel"). The recorder rejects reserved chords inline and needs at least one modifier besides Shift.
* Row states: **Active** · **In use by another app** (amber; registration failed) · **Reserved by Windows** (red; blocked in the recorder) · **Not set**. The two warning states appear in the render on purpose, so all states are shown.
* "Restore defaults" button. Changes apply immediately, with no Save button.
