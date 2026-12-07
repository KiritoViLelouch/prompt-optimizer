# Prompt Optimizer 2.0 Design System

**Your thoughts, refined in place.** The desktop views and README share the midnight, sky and violet brand. The terminal prompt and sparkle keep the original capsule's editing-tool identity. The README uses scalable SVG. Desktop icons use native Tk Canvas strokes.

| Role | Dark | Light |
| --- | --- | --- |
| Background | `#0B1020` | `#EAE7F6` |
| Window | `#151C2D` | `#FAF9FF` |
| Card | `#222B3E` | `#F0EDF9` |
| Hover | `#344055` | `#E7DFFD` |
| Main text | `#F8FAFC` | `#1C1732` |
| Secondary text | `#94A3B8` | `#5E5771` |
| Inline accent | `#C4B5FD` | `#5B21B6` |
| Primary action | `#7C3AED` | `#7C3AED` |

Brand Violet `#8B5CF6` and Sky `#38BDF8` connect the terminal mark, capsule border and graphics. Use `#F8FAFC` on the primary action. State labels carry explicit text and semantic colors. Disabled actions use secondary text and a neutral surface.

[ui_design.py](../src/ui_design.py) is the desktop token source. It defines four- to 24-pixel spacing steps, rounded cards, button states, Canvas icons, scroll panes, typography and capsule geometry. Windows uses Segoe UI for English and Microsoft YaHei UI for Simplified Chinese. The Linux validation display uses DejaVu Sans and Noto Sans CJK SC. Existing configurations with no theme or language setting open in light mode and Simplified Chinese. Preferences are persisted only when the user changes them.

## Candidate picker

Place a draggable brand header and Close above the scroll region, and keyboard hints below it. The scroll region contains a collapsible original draft and 1–6 cards. Each card identifies its number, angle, model, detail and state before the content. Copy and Replace are disabled until text is available. An accepted partial response can be copied or pasted while streaming. Timeout and failure are independent terminal states for the affected candidate.

Keep the Tk window non-activating, use the existing Win32 positioning and resizing behavior, and coalesce content-driven resizing. Numeric keys and Esc are Tk bindings for the picker when it can receive keystrokes. The window's native focus and multi-monitor behavior are checked on Windows.

## Settings

Generation groups candidate count, one-model mode, model and detail assignment, effective configuration and benchmark. Workflow groups shortcut references, mouse-side preferences, UIA capsule preferences and opt-in next-message prediction. Appearance offers two themes and English, Simplified Chinese or system language. The already-open picker retains its original display language until the next request. Display labels never replace the model IDs or stored verbosity tokens.

Opening Settings reads local preferences, the curated catalog and local benchmark data. Model selection retains explicit prewarming, and benchmarking remains an explicit action. Mouse hook settings take effect on restart. Keyboard combinations retain the existing bindings.

## Floating capsule

The default footprint is 164 × 36. A left microphone, central Optimize, and right gear have disjoint hit regions. Configure dimensions through the existing `chip_width` and `chip_height` settings. The center receives the strongest emphasis. The quiet outer stroke, inset contrast and existing short fade limit visual interruption. Hover or press changes the active region. The right tooltip is localized and uses the same no-activate window policy.

| Region | Runtime action |
| --- | --- |
| Voice | Disabled appearance with a localized explanation. The control starts no recording. |
| Optimize | Selects the current field, then invokes the existing clipboard rewrite pipeline. Pending work and the hover gate prevent repeated capsule activation. |
| Settings | Opens or raises one settings window. Opening it uses local data. |

`VoiceState` reserves Idle, Recording, Transcribing, Ready, Error and Disabled for a future consented backend. Runtime stays Disabled. Recording and transcription captures in the evidence pack exercise the renderer with inert fixtures. Any future backend must start by explicit user action, expose a stop action and enforce a review step before using the transcript as a model prompt.

## Publication

Use [README Design](../docs/README-DESIGN.md) for SVG and screenshot rules. English and Chinese reuse text-free material under `assets/readme/shared/`, while workflow, capsule and descriptive badges use locale-specific SVG. The bilingual drawing generator imports the shared desktop palette and action labels. Record Windows captures with both real interface languages before using them as product screenshots.
