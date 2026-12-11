# 00 · Reference analysis — Prompt Optimizer 2.4 Design Kit

Status: Batch 1 (visual direction). Source code of the app was not read or modified.

## Inputs used and how

| Reference | Used for | Explicitly NOT used for |
|---|---|---|
| Full concept board (user-attached) | Product IA, sidebar order, General page content, three-theme intent, capsule/dot/candidate presence, design-system column | Exact pixel layout. Several board details conflict with the brief (see "Conflicts") |
| Glass Lab screenshot (`glass-lab-material-reference.png`, from earlier kit) | Liquid Glass material: thin luminous rim, low surface opacity (~5–10 %), 12–32 px backdrop blur, 180–220 % saturation, specular top-left highlight, Clear / Frosted / Liquid split | Typography, layout, sliders |
| QuillBot-style capsule (described in brief; no image supplied in this session) | Compact proportion: ~40 px tall pill, icon buttons 32 px, single short primary button, hover tooltip | — |
| Current app 2.1 settings (`current-settings-before.png`) | Feature inventory: candidate count 1–6, "same model, two variants", five scenarios, nav = General / Providers / Models / Appearance / Language | Visual style (heavy borders, card-in-card, large bold Chinese labels) |
| 2.1 capsule + compact overlay renders | Continuity of brand gradient and result-panel actions (regenerate / edit / replace, refine chips) | Capsule size (far too large), settings gear inside capsule, product name in capsule |
| Earlier dot-first mock (`dot-first-reference.png`) | Inline vs Docked dot placement concept | Capsule with "Prompt Optimizer" text + grey Optimize button (violates brief) |

> Missing input: the QuillBot reference image and the current 2.4 screenshot were not attached to this session. Proportions follow the brief's written description; please attach them if you want a closer match.

## Conflicts between the concept board and the brief (resolved in favour of the brief)

1. **Voice Input** — the board shows a live toggle, Push-to-Talk / Continuous modes and a hotkey. Voice is **not implemented**: the kit shows the microphone icon disabled with a "Coming soon" label, no modes, no waveform, no permission flow.
2. **Voice Input as a sidebar page** — removed; it lives as one row in General ("voice entry").
3. **Capsule** — the board's capsule is acceptable in proportion; the kit tightens it to 40 px height and keeps exactly five items: sparkle · mic (disabled) · Optimize · More · Close.
4. **Candidate copy / Intent Guard numbers** — any candidate text, model names or check counts in renders are *simulated* and marked as such.
5. **Card-in-card** — the board nests scenario cards inside a section card inside the window. The kit uses one surface level per region (flat groups, hairline dividers).

## Visual direction summary

* **Dark** — midnight navy `#070B1F → #0B1131`, never neutral grey. Violet `#8B7BFF` = selection/primary; cyan `#3FD8F2` = focus, info, secondary highlights. Glow only on the primary button and the active dot.
* **Light** — cool white `#F7F9FC` window over blue-grey desktop; violet `#6A4DF4`, cyan `#0A8EAD` (AA-safe on white). Elevation by soft layered shadows, not borders.
* **Liquid Glass (flagship)** — window surface ≈ 6–10 % white over 32 px blur + 170 % saturation, 1 px gradient rim (bright top-left → near-zero → faint cyan bottom-right), inner specular wash. Three materials: **Clear** (8 px blur, 4 % tint), **Frosted** (32 px, 10 %), **Liquid** (18 px, 220 % sat, refractive rim + caustic highlight).

## Platform caveat (must be repeated in handoff)

CSS `backdrop-filter` in a `QWebEngineView` only blurs pixels **inside that WebView's own compositor**. It cannot see the Windows desktop or other apps. Real cross-process translucency for the settings window, dots and capsule requires native composition (DWM Mica/Acrylic via `DwmSetWindowAttribute` / `SetWindowCompositionAttribute`, or a layered Qt window) and must be verified separately on Windows 10 and 11. The renders here simulate the desktop behind the glass with a wallpaper layer inside the artboard.
