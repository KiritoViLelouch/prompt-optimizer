# CODEX_CLOUD_UI_IMPLEMENTATION.md
## Prompt Optimizer 2.4 UI upgrade: implementation work order

**Issued by:** Design Director / Technical Architect (Claude)
**Implementation:** Codex Cloud (most of the work), then local Codex (native Windows integration and acceptance)
**Status:** **authorized by the owner on 2026-12-10** (approvals A1–A3 granted). Codex Cloud may start M0, M2 and M3. Nothing may be deployed or released.
**Visual authority:** the Prompt Optimizer 2.4 Design Kit, at `design/po-2.4/` on branch `design/po-2.4-kit` (see §2.3)

> **The rule that overrides everything else:** you are the implementation team, not the design team. Don't make aesthetic decisions. When the kit and this document don't answer a question, stop and ask (§13). Every visible difference from the reference renders is either fixed or recorded in the deviation log (§9.5) for sign-off. Don't claim fidelity without the evidence in §9.

---

## 0 · Summary

| Item | Decision |
|---|---|
| Goal | Bring the Design Kit into the real app at full visual and interaction fidelity, in Dark, Light and Liquid Glass, EN and 中文, at 100–200 % scale. |
| Architecture | **Web UI on a native composition shell.** The kit's own HTML, CSS, JS and SVG become the production UI layer. It is rendered by **WebView2**, the same Edge/Chromium engine that produced the reference renders. A thin native Windows shell (C#, .NET 10) owns the windows, real desktop glass (Windows.UI.Composition), no-activate focus, placement, DPI and input. The Python backend stays and drives the UI over a typed JSON bridge. |
| Why not keep Qt Widgets? | Qt can only *rebuild* the design by hand (QPainter plus PNG material atlases), and two independent implementations drift apart. CSS behaviour the design relies on, such as balanced CJK wrapping, container queries, layered gradients and backdrop compositing, has no Qt Widgets equivalent. See §3. |
| Gate | Milestone M1 is a set of native **spikes** with go/no-go criteria. I take the final architecture decision from their evidence. §3.6 sets out the fallbacks in advance. |
| Baseline | One integration branch combining AOI 2.3F, Dot-first and the 2.2 replace-recovery work. This needs the owner's approval to push. See §2. |
| Safety net | The Qt UI stays intact behind `ui_backend = "qt"`, with automatic fallback (§11). |

---

## 1 · Ground rules for Codex

1. **The design is fixed.** Reuse the kit's code (`design/po-2.4/src/css/tokens.css`, `components.css`, `js/icons.js`, `kit.js`, `optimize.js`, `pages.js`, `pages2.js`, `assets/icons/*.svg`). Don't retype tokens, re-draw icons, rename classes, change spacing or radii, swap fonts, or rewrite copy.
2. **Strings:** take EN and ZH text from the kit builders and `src/ui_strings.py`. If the two disagree, the kit wins for text that is visible in the kit. Log every string you had to add (§9.5).
3. **No invented states.** If a state isn't designed (§12 lists the known gaps), keep the current Qt behaviour for that surface and record it. Don't design it.
4. **Functional behaviour is fixed too.** Everything in §8 must behave exactly as on the integration baseline. The UI work doesn't change replace, readback, clipboard, history or AOI semantics.
5. **Privacy and safety in tests:**
   - Use only sample text from the kit (`PO.D`) or test fixtures.
   - Never print or log clipboard contents, prompts, API keys or provider responses.
   - Use disposable profiles (`qa_dot_launch.py` style, with mocked credentials and no network).
6. **Git:**
   - Work on the branches named in §2.
   - Don't push to `main`, `feat/prompt-optimizer-2.2` or `fix/aoi-2.3f-real-world-learning`.
   - Don't force-push shared branches.
   - Every PR description lists the evidence produced (§9).
7. **Honesty:**
   - "Visually identical" requires the §9 reports.
   - "Native verified" requires a Windows run by local Codex.
   - A green Linux or Cloud run is **not** native evidence.

---

## 2 · Implementation baseline (read first)

### 2.1 What the investigation found (2026-12-10, after `git fetch`)

```
9369995  origin/feat/prompt-optimizer-2.2   (2.2 checkpoint: intent checks, safe undo, profiles)
 ├─ AOI line ─ 2.3a … 2.3d ─ c636ce6 ─ c93d018 ─┬─ 3f4010c ─ 7a97eba  origin/fix/aoi-2.3f-real-world-learning (tip)
 │                                               └─ 14a5314 ─ 85d7991  origin/feat/dot-first-ui (Dot-first triggers)
 └─ replace-recovery ─ … ─ f5249ac ─ b0f34b2 ─ d04f8a0  feat/prompt-optimizer-2.2 (LOCAL ONLY, 8 ahead, 0 behind origin)
```

- **AOI 2.3F tip and Dot-first merge cleanly** (checked with `git merge-tree`).
- **Merging the replace-recovery work into either one conflicts** in `src/ui/qt/runtime.py` (6 hunks) and `src/prompt_optimizer_clipboard.py` (6 hunks), about 400 lines in conflict. The overlap is semantic as well as textual:
  - Dot-first adds an **original-editor revalidation before Replace** (`validate_editor`).
  - Recovery adds a **selection re-check, readback-decided outcomes, the clipboard gate, Reopen (`last_result`) and the capsule menu**.
- The owner's working checkout (`fix/aoi-2.3f-real-world-learning`) is 3 commits behind origin and has untracked QA files. **Don't touch it.**

### 2.2 Baseline plan

| Step | Who | Needs owner approval |
|---|---|---|
| A1 · Push local `feat/prompt-optimizer-2.2` (`d04f8a0`) to origin, fast-forward. | Claude | **Done** (`9369995..d04f8a0`) |
| A2 · Push the Design Kit as branch `design/po-2.4-kit` (adds only `design/po-2.4/`, §2.3). | Claude | **Done** (SHA in `design/po-2.4/handoff/README.md`) |
| A3 · The 2.4 baseline = AOI 2.3F tip + Dot-first + 2.2 recovery, in a dedicated integration branch. | Owner | **Approved** |
| M0 · Create `integrate/po-2.4-baseline` from `origin/fix/aoi-2.3f-real-world-learning` (`7a97eba`). Merge `origin/feat/dot-first-ui` (`85d7991`), then `origin/feat/prompt-optimizer-2.2` (`d04f8a0`), then `origin/design/po-2.4-kit` (adds `design/po-2.4/` only). Resolve conflicts with the rules below. Push only `integrate/po-2.4-baseline`, and open a draft PR into `fix/aoi-2.3f-real-world-learning` for review. **Never merge it.** | Codex Cloud | Start now |
| M0-N · Native re-acceptance of the merged baseline (§10.2). | Local Codex | — |
| UI work branches from the accepted baseline: `feat/po-2.4-ui`, with PRs per milestone into it. | Codex | — |

**Conflict rules for M0** (don't improvise):
1. Keep **both** protections, applied in this order before any write:
   1. Dot-first's original-editor identity check;
   2. recovery's selection and focus re-check (copy-only if either fails);
   3. a single paste;
   4. a bounded readback.

   The outcome is `verified`, `not_replaced` or `unconfirmed` (as in `HISTORY_OUTCOMES`).
2. The **clipboard gate** (no silent clipboard fallback) applies to Dot-first entry points too.
3. **Reopen:**
   - `last_result` is kept for 10 minutes, in memory only.
   - Reopening calls no model and keeps no target, so Replace needs a fresh *Use selection*.
   - Dot-first closes or hides its entries when a picker opens; keep that, and also hide them for the gate and the capsule menu.
4. The **capsule Settings segment** opens the two-item menu (Reopen last result · Settings) while a result is kept, in both Dot-first and legacy-edge modes.
5. **Tests:** all test suites from all three lines must pass unchanged, including `tests/test_replace_recovery.py`, `tests/test_dot_first.py`, `tests/test_aoi_rc_review.py`, `tests/test_prompt_optimizer_22.py` and `tests/test_qt_*.py`. Add tests for the combined Replace order above.
6. The PR description lists every conflict hunk and how it was resolved.

### 2.3 Design Kit location in the repo

Commit the kit folder as `design/po-2.4/` (A2):

```
design/po-2.4/
  README.md                          kit overview
  index.html                         gallery of all renders
  docs/00–12                         decisions, handoffs and acceptance history (11 = system pass, 12 = coverage pass; both final)
  src/css/tokens.css                 ← SINGLE SOURCE OF TRUTH for tokens (per theme)
  src/css/components.css             ← product components
  src/css/artboard.css               presentation only (never ship it)
  src/js/icons.js kit.js optimize.js pages.js pages2.js   ← component builders
  src/boards/ src/screens/           artboard pages (they become the Storybook, §5.3)
  src/prototype/index.html           interactive prototype (behaviour reference)
  assets/icons/*.svg                 51 icons, 24 px grid, 1.6 stroke, currentColor
  tokens/design-tokens.json          generated from tokens.css
  renders/batch1, batch2, batch25    reference renders at 2× (the visual references)
  renders/qa/                        11 QA renders: pseudo-locale, 175 % and audit.json
  renders/golden-html/               exact artboard markup per reference render (§9.2)
  scripts/render.mjs build-tokens.mjs export-icons.mjs
  handoff/                           this document, tools/visual_diff.py, MANIFEST.sha256
```

**The older files in `design/`** (`UI-DESIGN-SPEC.md`, `DESIGN-SYSTEM.md`, `design/acceptance/`, `design/reference/`) document the 2.2/2.3 Qt UI. They stay as historical reference for the Qt fallback (`ui_backend = "qt"`). For 2.4, `design/po-2.4/` wins wherever they differ. Don't edit or delete them.

The reference renders and `renders/golden-html/` are **frozen**. Never regenerate them in place. If the design changes, I issue new references with a new manifest. `handoff/MANIFEST.sha256` lets you check integrity.

---

## 3 · Architecture recommendation

### 3.1 What "fidelity" needs

The design depends on several things working together:
- CSS layout and text behaviour: balanced or pretty wrapping, CJK line breaking, container queries, `text-overflow` with tooltips;
- layered gradients, rims and specular highlights;
- soft shadows outside rounded shapes;
- motion curves;
- SVG icons;
- **real blur of whatever is behind the window**, which here is other apps.

### 3.2 Two kinds of glass (don't confuse them)

| | Browser-rendered glass (the boards) | Windows desktop composition (the app) |
|---|---|---|
| What gets blurred | Only content *inside the same page* (the artboard wallpaper) | Whatever is on the desktop behind the window: other apps, the wallpaper |
| Mechanism | CSS `backdrop-filter: blur() saturate()` | DWM / Windows.UI.Composition `HostBackdropBrush` (Win 11, `DWMWA_USE_HOSTBACKDROPBRUSH`), or the DWM system backdrop |
| In WebView2 on a transparent window | `backdrop-filter` sees a transparent page, so there's **nothing to blur** | A composition backdrop visual sits **under** the transparent WebView2 and is clipped to the same rounded shape |

**Production model for Glass.** Each surface is three layers:
1. Blurred desktop: `HostBackdropBrush` plus a `SaturationEffect` of 1.6, clipped to the surface's rounded rectangle.
2. A transparent WebView2 that paints the kit's CSS: the tint `--float-bg` and `--win-bg`, the reading plate, rims, highlights and content.
3. Shadows: CSS inside the page margin, or a composition `DropShadow` (decided by spike S2).

This is mathematically the same stack as the boards, where blur(background) sits under the CSS tint. Only the blur kernel differs: the system host-backdrop blur is fixed, against 32 px in CSS. Record that difference as an accepted platform deviation only if spike S2 measures it as visible (§9.4).

### 3.3 Options considered

Ratings: ●●● strong · ●● adequate · ● weak

| Option | Visual fidelity | Native integration | Real desktop glass | Performance | Memory | Maintainability | DPI | Fit with the Python backend |
|---|---|---|---|---|---|---|---|---|
| **Q1 · Qt Widgets (today)** | ● hand-rebuilt; text layout differs | ●●● | ● PNG atlases with no real blur; translucent without blur (H1-b) | ●●● | ●●● | ● two codebases that drift | ●● fixed sizes clipped (F-4) | ●●● |
| Q2 · Qt Quick / QML | ●● rebuilt; GPU, good motion | ●●● | ●● needs DWM anyway; MultiEffect blurs only in-scene content | ●●● | ●● | ●● still a second implementation | ●●● | ●●● |
| Q3 · Qt + QtWebEngine | ●●● reuses the kit, but Qt bundles an older Chromium than the reference engine, with its own font stack | ●● | ● transparent web content over DWM backdrops is fragile | ●● | ● +PySide6-Addons, a large Chromium per app | ●● | ●● | ●●● |
| **W1 · WebView2 + native composition shell (recommended)** | ●●● **same engine as the references**; the kit code ships as-is | ●●● full control of windows, focus and z-order | ●●● HostBackdropBrush with a rounded clip, transparency-off fallback | ●● (warm pool, §3.5) | ●● shared Evergreen runtime, already on the machine (158.x) | ●●● one design codebase | ●●● Per-Monitor-v2 in the shell; CSS works in logical px | ●● via the bridge (§4) |
| W2 · WebView2 in a PySide6 window (HWND hosting) | ●●● | ●● focus is risky: WebView2 child HWNDs activate on click | ●● DWM system backdrop only: rectangular, 8 px corners (the kit uses 12/16 px and pills) | ●● | ●● | ●● | ●● | ●●● |
| E1 · Electron | ●●● (bundles its own Chromium) | ●● (`focusable:false`, `backgroundMaterial`) | ●● whole-window acrylic only | ●● | ● ~150 MB more per install | ●● | ●●● | ●● |
| T1 · Tauri (WebView2 + Rust) | ●●● | ●● | ●● whole-window effects (`window-vibrancy`) | ●●● | ●●● | ●● Rust toolchain | ●●● | ●● sidecar |

**Recommendation: W1.**
- **Fidelity by construction.** The references were rendered by Edge, and WebView2 is the same engine family. The production UI runs the kit's own CSS and builders, so most fidelity is inherited rather than rebuilt.
- **Real glass, correct shapes and no-activate focus.** In visual-hosting mode the shell forwards input to WebView2 (`CoreWebView2CompositionController.SendMouseInput`). The top-level window can therefore answer `WM_MOUSEACTIVATE` with `MA_NOACTIVATE`, which keeps the user's editor focused and its selection intact. That is a hard requirement for reliable Replace.
- **Dependencies:** this requires no PySide6-Addons. WebView2 Evergreen ships with Windows 11; the shell checks for it and falls back if it's missing (§11).

W2 is the **pre-approved fallback** if a spike fails (§3.6). Q2 is the fallback only if both web options fail, and that would need my sign-off on a reduced-fidelity plan.

### 3.4 Process and module layout (W1)

```
┌──────────── Python (existing PO process) ────────────┐        ┌──────── PromptOptimizer.Shell.exe (C#/.NET 10) ────────┐
│ hotkeys · XBUTTON2 · dot_trigger (UIA/caret/field)   │  named │ SurfaceManager: tab · capsule · result · gate · menu     │
│ process_selection · _apply_choice · readback · undo  │  pipe  │   tooltip · toast · review · settings · memory · onboard │
│ clipboard gate · last_result (Reopen) · history      │◄──────►│ Composition: HostBackdropBrush + clip + shadow (Glass)   │
│ AOI · Intent Guard · profiles · providers · models   │ JSON-  │ WebView2 CompositionController per surface (warm pool)   │
│ ui/web_runtime.py  (implements the UI runtime API)   │  RPC   │ focus: WS_EX_NOACTIVATE + MA_NOACTIVATE, topmost rules   │
│ ui/qt/*            (unchanged, ui_backend="qt")       │        │ DPI: Per-Monitor-v2 · EnableTransparency/HC watcher      │
└──────────────────────────────────────────────────────┘        └──────────────┬───────────────────────────────────────────┘
                                                                                │ postMessage (same contract)
                                                                ┌───────────────▼──────────── ui/web (from design/po-2.4/) ───────┐
                                                                │ tokens.css · components.css · icons · builders → ES mods │
                                                                │ surface renderers: view-model JSON → kit markup           │
                                                                └──────────────────────────────────────────────────────────┘
```

- **Python stays the source of truth** for every decision that touches the user's text. The web layer renders view models and sends back *intents* (`copy`, `replace`, `use_selection`, `reopen`, `regenerate`, `select_candidate`, `set_filter`, …). The shell never reads or writes the clipboard or the user's text.
- **Python keeps QtCore as its event loop** (timers, Dot-first's COM-thread mailbox). The widgets in `src/ui/qt` stay untouched for rollback.
- **The contract is defined once:**
  - JSON Schema files in `ui/contract/*.schema.json`;
  - from them, generate Python dataclasses (`ui/contract/py/`) and TypeScript types (`ui/web/src/contract.d.ts`);
  - version it with `contract_version` and fail closed on a mismatch.

### 3.5 Budgets (measured in the spikes, enforced in acceptance)

| Metric | Budget | Source |
|---|---|---|
| Tab visible after the selection settles | 250 ms settle + 120 ms fade, ±30 ms | docs/03, docs/11 |
| Click on the tab → capsule fully visible | P95 < 200 ms (≥ 20 samples) | Dot-first QA |
| Intent → result panel first paint, once data is ready | P95 < 100 ms | new |
| Idle memory: the whole PO process tree, including WebView2, before any panel has opened | ≤ 180 MB private working set | new |
| After result, review and settings have each been opened once | ≤ 380 MB | new |
| Host app focus or selection change caused by hovering or clicking the tab, capsule or compact panel | **0** | P1/P2 reliability |

**Warm-pool rule:**
- Pre-create one hidden WebView2 controller for the capsule and result surfaces.
- If S5 shows the warm pool alone costs more than 120 MB, draw the **tab and capsule natively** instead: composition shapes plus the kit's SVGs, rasterized per DPI, validated against the same references. Keep everything else web-rendered.

### 3.6 Spikes (M1, local Codex on Windows) and pre-agreed fallbacks

| Spike | What to build | Pass criteria | If it fails |
|---|---|---|---|
| **S1 Engine parity** | Load `design/po-2.4/src/screens/optimize.html?view=system&theme=glass` in a WebView2 window at a 2× DPI scale. | Screenshot vs `B2-19-system-glass.png`: same size, mismatch ≤ 0.5 % at tol 8 (the wallpaper is part of the page here). Record both the WebView2 and Edge versions. | Report the deviations; pin the font fallback list. |
| **S2 Real glass** | A transparent result-panel surface (W1) over a busy desktop (a fixed wallpaper plus a code editor). HostBackdropBrush + Saturation 1.6 + a 16 px rounded clip + shadow. | (a) Corners exactly 16 px at 100/150/175 %. (b) The §9.4 glass comparison passes. (c) Transparency off → solid tokens, no blur. (d) No flicker while moving. | **W2:** DWM `DWMWA_SYSTEMBACKDROP_TYPE = acrylic` on a rectangular window with 8 px DWM corners. **Needs my sign-off**, logged as a deviation (radius 16 → 8). |
| **S3 No-activate focus** | Show the tab, capsule and compact panel while Notepad, a Chrome textarea and VS Code hold a selection. Hover, click and scroll inside our surfaces. | `GetForegroundWindow`, the focused control and the selection are unchanged (UIA + `EM_GETSEL`), 0 failures in 50 tries per app. | Try HWND hosting plus subclassing WebView2's `Chrome_WidgetWin_*` children for `WM_MOUSEACTIVATE`. If that also fails: native tab, capsule and compact panel (Q2-style), designed against the same references. |
| **S4 Click-through margins** | Shadow margins and transparent areas around rounded surfaces. | Clicks in the shadow and transparent margin reach the app underneath. | A separate layered, click-through shadow window. |
| **S5 Latency and memory** | A cold and warm WebView2 pool; open the capsule 20 times. | The §3.5 budgets. | The warm-pool rule (§3.5). |
| **S6 DPI** | Per-Monitor-v2 across 100 % and 175 % monitors; drag the review window between them. | No blurry text, no layout jump beyond one frame, anchors correct (negative coordinates too). | Report it; don't ship around it. |

Local Codex delivers one **spike report** with screenshots, numbers and the code. **I decide W1 or W2 from that report.** Cloud milestones M2 and M3 don't depend on the decision and can start right away.

---

## 4 · Bridge contract (M3)

- **Transport (Python ⇄ shell):**
  - a Windows named pipe `\\.\pipe\PromptOptimizer.UI.<session-id>`, carrying UTF-8 NDJSON and JSON-RPC 2.0;
  - the shell is started by Python with the pipe name and a one-time token, and must present that token;
  - Shell ⇄ page uses `chrome.webview.postMessage` carrying the same message objects.
- **Shell RPC (Python → shell):** `surface.show(type, id, anchor, view_model)`, `surface.update(id, patch)`, `surface.hide(id, reason)`, `theme.set(theme, glass_preset, transparency, high_contrast)`, `locale.set(lang)`.
- **Events (shell → Python):** `intent(surface_id, name, args)`, `surface.closed`, `surface.focus_changed`, `display.changed`, `shell.ready(versions)`.
- **Anchors** are in physical screen pixels, as produced by `dot_trigger`: `{monitor, field_rect, selection_rect?, caret_rect?, mode: field|margin|docked}`. The shell converts them to logical pixels per monitor and applies the placement rules (§6.4).
- **View models** are plain data. They contain only what is displayed: candidate text, labels and outcome kind. They never carry clipboard contents beyond what the panel already shows, and never credentials.
- The **outcome toast** view model carries `kind ∈ {verified, notreplaced, unconfirmed, copyonly, failed}`, `app`, `copied: bool` and `undo_token?`. The UI must not infer outcomes.
- **Fail closed:**
  - on a contract-version mismatch, or a shell crash and restart failing, fall back to the Qt UI (§11);
  - while the pipe is down, Replace is disabled.

---

## 5 · Web UI package (M2, Codex Cloud)

### 5.1 Structure

```
ui/web/
  package.json            (no framework; esbuild only; no runtime dependencies)
  src/kit/                ← generated by a build step from design/po-2.4/src/js/*.js (converted to ES modules, otherwise unchanged)
  src/css/                ← copied from design/po-2.4/src/css/tokens.css + components.css (byte-identical; checked in CI)
  src/surfaces/*.js       one renderer per surface: view model → kit builder call → DOM; wires intents
  src/host.js             bridge client (postMessage), theme/lang switching, focus rules inside the page
  storybook/              the kit's artboard pages, re-pointed at ui/web/src (proves that one source renders both)
  test/                   parity, contract, audit, visual (Linux) tests
```

### 5.2 Rules

- `tokens.css` and `components.css` are **copied, not edited**. CI fails if they differ from `design/po-2.4/` (sha256).
- **Production-only CSS** goes in `ui/web/src/css/host.css`, and only for:
  - (a) `[data-host="desktop"]`, which sets `backdrop-filter: none` on floats and windows because blur comes from the shell (§3.2);
  - (b) transparent page backgrounds;
  - (c) `user-select` and cursor rules.

  Every rule in `host.css` needs a comment that justifies it.
- **Builders are converted mechanically.** IIFE and global `PO` become ES module exports; the function bodies don't change. Any non-mechanical edit must be listed in the PR.
- **Kit-only helpers stay out of production surfaces:** `PO.wallpaper`, `PO.legend`, `PO.propTag`, the `.prop` markers, `.chip.sim` ("Simulated") and the artboard labels. Their absence is masked in comparisons (§9.3).

### 5.3 Storybook equals the kit

The kit's artboard pages (`design/po-2.4/src/screens/*.html`, `design/po-2.4/src/boards/*.html`) must run from `ui/web/src` as well. That proves the production modules produce the reference boards: the same DOM (§9.2) and the same pixels on Windows (§9.3).

---

## 6 · Surfaces: mapping and rules

### 6.1 Mapping table

| Kit builder / board | Production surface | Window type | Replaces (Qt) | Backend hooks (baseline) | References |
|---|---|---|---|---|---|
| `PO.tab`, `.cap-peek.icon-only`, `PO.tabTip` | `tab` | floating, no-activate, topmost over the host | `ui/qt/dots.py` visuals; legacy `capsule.py` edge chip | `dot_trigger` geometry; Dot-first modes | B2-11 steps 1–2, B2-19 §4 |
| `PO.capsule` | `capsule` | floating, no-activate | `ui/qt/capsule.py` | `_begin_capsule_rewrite`, Settings segment | B1-floating, B2-11 step 3–4, B2-18 |
| capsule menu (`.float.menu`: Reopen last result · Settings) | `menu` | floating, no-activate | `runtime.show_capsule_menu` (QMenu) | `reopen_last`, `kept_minutes` | B2-18 |
| `PO.result` + `PO.actbar`, `PO.copyBtn`, `PO.targetRow`, `PO.filterBar`, `PO.styleMenu`, `PO.reopenedLine` | `result` (compact picker) | floating, no-activate (keys as on the baseline, §6.5) | `ui/qt/picker.py` compact | `process_selection`, `_apply_choice`, Use selection, Reopen, regenerate, candidate edit | B2-12, B2-18, B2-19 §2 |
| `PO.clipGate` | `gate` | floating, no-activate | `picker.ClipboardGate` | gate send / cancel / read again | B2-18 |
| `PO.outcome` | `toast` | floating, no-activate, never takes focus | runtime notifications | outcome kinds, Undo token, Reopen, Copy result | B2-11 step 6, B2-18, B2-19 |
| `PO.review` (`compare`, `refine`, `guard`), `PO.reviewFoot` | `review` | normal activating window, custom title bar | `picker.py` expanded/adjust | refine, versions, Intent Guard evidence, Back to compact | B2-13, B2-14, B2-15 |
| `screen.html?page=…` (`pages.js`, `pages2.js`, `pages3.js`) | `settings` | normal window, custom title bar | `ui/qt/settings.py`, `preferences22.py` | config, providers, models, profiles, shortcuts, language, privacy, history, `ui_backend`, legacy chip | B2-01…B2-10, B1-appearance, B25-01, B25-04 |
| `PO.resultState(kind)`: generating, partial, copyfail, timeout, auth, ratelimit, offline, provider | `result` states | as `result` | `picker.py` loading/error paths | candidate progress events, per-candidate errors, Stop, Retry, Retry-After | B25-02 §A–B, docs/12 §1–2 |
| `PO.onboarding(0…4)` | `onboarding` | normal activating window | `ui/qt/onboarding.py` | scenario, overlay mode, provider/key check, practice field | B25-03, docs/12 §5 |
| Memory Center pages and states | `settings` (Memory) | normal window | `ui/qt/memory.py` | AOI store, evidence, local learning, cloud-consent states | B2-08, B2-09, B2-17 |
| Voice (`view=voice`, page `voice`) | **not implemented** except the disabled mic in the capsule and the sidebar entry with its "Planned" tag | — | — | — | B2-16 (concept), B2-03 |
| `PO.appliedPop` (P3 "What's applied") | **deferred** | — | — | — | — |

### 6.2 Themes and materials

- **Themes:** Dark, Light and Liquid Glass (`data-theme`). The token values are in `tokens.css`.
- **Glass presets:**
  - `data-glass = frosted` (default), `liquid` or `clear`;
  - Appearance offers all three;
  - Frosted is the default for new and migrated profiles.
- **Transparency off:** `data-transparency="off"` whenever Windows "Transparency effects" is off (`HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize\EnableTransparency = 0`), on battery saver, or when the composition backdrop is unavailable (for example over RDP). The shell watches for changes and updates live.
- **Reading plates and the readability floor** (docs/11 §1): never put text on an unblurred translucent fill. Dark and Light plates are opaque.
- **Contrast:**
  - Body text ≥ 4.5 : 1 against the plate composited over pure white and pure black.
  - Add an automated check in M2 using the token values.
  - In M6, also check over sampled real backdrops.
- **High contrast** (docs/12 §3, B25-02 §C): when `forced-colors: active`, the host sets `data-contrast="high"`. Every token then maps to a CSS system colour, the shell drops backdrop and shadows, and the user's theme choice is remembered. The CSS ships in `components.css`; boards simulate Aquatic and Desert.

### 6.3 Typography and CJK

- **Fonts:**
  - `--font-ui`: Segoe UI Variable Text → Segoe UI Variable → Segoe UI → Microsoft YaHei UI → …
  - `--font-display`
  - `--font-mono`: Cascadia Mono → …
- Use the system fonts only; don't bundle Segoe.
- Follow the CJK rules in docs/11 §5:
  - `.nb` keep-together units;
  - `line-break: strict`;
  - `text-wrap: balance` or `pretty`;
  - `:lang(zh)` leading.
- Set `<html lang>` from the UI language. These rules depend on it.

### 6.4 Floating placement (final; replaces docs/03 §3.1 where they differ)

1. **Anchor to the field, outside it.** Try these positions in order:
   1. above the field's top-right corner (gap `--capsule-gap` = 6 px);
   2. below its bottom-right corner;
   3. in the right margin beside the selection's first line, for fields taller than half the window;
   4. docked to the right edge of the work area of the monitor with the last verified editor, at **42 %** of its height (Dot-first currently uses about 65 %; change it to 42 %).

   The geometry comes from `dot_trigger` in this order: UIA selection rect → caret → field outer edge. Dot-first's suppression rules stay: password fields, secure desktop, higher-integrity processes, fullscreen and IME windows.
2. **Resting tab:**
   - 22 px (`--tab-size`), **icon-only**;
   - fades in 120 ms after the selection is stable for 250 ms;
   - **Hover** for 400 ms (`--tooltip-delay`) shows only the tooltip `PO.tabTip()`, with the user's current Optimize shortcut;
   - only a **click** opens the capsule;
   - **ordinary pointer movement never expands anything** (Dot-first QA rule).
3. **Capsule:**
   - grows outward from the tab over 180 ms (`--ease-emphasized`), with right edges aligned;
   - sits above the field when the tab is above, below it when the tab is below;
   - Esc, Close or a click outside returns to the tab.
4. **Result panel and gate:**
   - open 8 px below the field, with left edges aligned;
   - open above the field when there's less than 420 px below;
   - are clamped 8 px inside the work area;
   - shift, never mirror.
   - In docked mode they sit beside the docked tab.
5. **Yielding.** The tab and capsule are hidden:
   - while typing (any key within 1.5 s, `--typing-quiet`);
   - during a drag-select;
   - while **any** of our panels, gates, menus or toasts is open (acceptance H1-a);
   - whenever their rectangle would overlap the selection.
6. **Toasts:**
   - anchored like the result panel (below the field, left edges aligned, above it if there's no room);
   - in docked mode, at the bottom-right of the work area;
   - shown for 8 s (verified: Undo for 30 s), never taking focus.
7. **Z-order:** the tab and capsule are topmost over the host app only. Our panels always sit above them.

The prototype (`design/po-2.4/src/prototype/index.html`) implements rules 1–5 (the margin position only natively) and is the behavioural reference. The boards B2-11 and B2-19 are the visual reference.

### 6.5 Keyboard and focus (as on the baseline)

- Floating surfaces never take activation on show, hover or click.
- The compact picker's keys behave **exactly as on the integration baseline**. M0 must document which keys it handles and how they are delivered, and the web runtime must keep that mechanism.
- **Global shortcuts** (docs/12 §4):
  - New installs use the Win + Alt preset: `Win+Alt+O` Optimize, `P` capsule, `Z` Reopen, `I` Predict (off), `V` Voice (planned, inert).
  - Upgrades keep the 2.3 chords, adding `Ctrl+Shift+Alt+Z` for Reopen.
  - On a registration failure, the previous chord stays active.
- The in-panel key list on the Shortcuts page applies to the review window.
- The review, settings and memory windows are normal windows.
- `back_compact` returns focus to the editor (2.2 behaviour).

### 6.6 Action-bar contract (docs/11 §2)

- **Order:** `[guard · Edit] ……… [Copy] [Replace]` on every result surface.
- **Copy is never only in a menu.**
- **When Replace can't run,** Copy becomes `primary` and Replace stays visible, `disabled`, with its reason in a tooltip.
- **"Copied"** (`PO.copyBtn(_, true)`) appears only after the clipboard read-back matches, and is held for 1.5 s with an aria-live announcement. If the check fails, show "Couldn't copy · Try again" (`PO.resultState('copyfail')`, B25-02).
- **Toasts** never say "Reopen to copy". When the result isn't on the clipboard, **Copy result** is the first action.

### 6.7 Motion

Use the tokens `--ease-standard`, `--ease-emphasized`, `--ease-exit` and `--dur-fast/base/slow`. Composition-level animations (moving or resizing whole surfaces) must use the same curves and durations as the CSS ones. Respect "Animation effects" off: no motion, only cross-fades ≤ 120 ms.

---

## 7 · Status of the design (what is final)

| Area | Boards | Status |
|---|---|---|
| Tokens, materials, readability floor, Glass presets, transparency off | tokens.css, B2-19 §1 | **Final** |
| Resting tab, capsule, placement and yielding | B2-11, B2-19 §4, prototype | **Final** |
| Compact results, action bar, clipboard gate, outcome toasts, Reopen | B2-12, B2-18, B2-19 §2 | **Final** |
| Review window: Compare, Refine and versions, Intent Guard | B2-13, B2-14, B2-15 | **Final** |
| Settings: General, Shortcuts, Providers, Models, Profiles, Language, Memory, Memory examples, Privacy, Appearance, History & Advanced | B2-01, B2-02, B2-04…B2-10, B1-appearance, B25-01, B25-04 | **Final.** Shortcut defaults are final (docs/12 §4); B25-04 supersedes the B2-02 content. The provider preset list is **provisional content**. |
| Result streaming, partial, copy-failure and error states; High Contrast; onboarding | B25-02, B25-03, docs/12 | **Final** |
| Privacy and Memory states | B2-17 | **Final**, except "cloud learning on, with data", which is intentionally undesigned. |
| Batch 1 general and floating boards | B1-* | **Superseded** where they differ from Batch 2 and docs/11 (resting dot → tab). Use them only for the capsule's visual states. |
| Voice | B2-03, B2-16, docs/12 §7 | **Planned concept.** Don't implement beyond §6.1. |
| P3 "What's applied" | B2-18 note | **Deferred** |

---

## 8 · Functionality that must be preserved

Every item is checked by tests that already exist on the baseline, plus the new tests named here. A UI change must never weaken them.

| Area | Must keep | Evidence |
|---|---|---|
| Replace | Identity and selection re-check before writing; one paste; readback decides `verified` / `not_replaced` / `unconfirmed`; Undo only with a readback token; no automatic retries. | `test_replace_recovery.py`, `test_dot_first.py`, M0 combined-order tests, native B/C scenarios (docs/07). |
| Clipboard | No silent clipboard fallback (the gate); "Result copied" only after verification; the user's clipboard restored as on the baseline; **contents never logged**. | Existing tests, the gate scenarios A1/A2. |
| Reopen and recovery | `last_result` kept for 10 minutes in memory; no model call when reopening; Replace needs a fresh *Use selection*; Reopen available from toasts and from the capsule menu. | D/E scenarios. |
| History | `entry["outcome"]` ∈ verified / not_replaced / unconfirmed; unsuccessful results are kept in History but excluded from success statistics; History off still allows Reopen. | `HistoryOutcomeTests`. |
| Stale selection | Switching editor, focus or selection before Replace leads to copy-only and nothing written. | C1–C4, E4. |
| AOI 2.3F | Evidence capture, local learning, proposals tied to cited evidence, cloud consent states, error containment. | `test_aoi_*`, `test_qt_aoi.py` (re-targeted to the web surfaces in M5). |
| Intent Guard | Rule-based checks, pill states, the evidence view. | `test_prompt_optimizer_22.py`, the guard UI fixtures. |
| Prompt Profiles and style preferences | As on the baseline. | Existing tests. |
| Providers and models | BYOK; keys masked with a fixed-length mask and **never revealed**; connection checks. | Existing tests; no network in CI. |
| Triggers | Global hotkey, XBUTTON2, Dot-first modes (beside field / docked / hybrid / shortcut only), the legacy edge chip settings (`chip_enabled`, `chip_hover_only`), and the Tk fallback where it exists. | `test_dot_first.py`, `test_qt_migration.py`. |
| i18n | EN and ZH everywhere; the language switch applies live. | Contract tests and pseudo-locale. |

---

## 9 · Visual acceptance (objective evidence)

### 9.1 Tiers

| Tier | Where | Proves | Gate |
|---|---|---|---|
| T1 Source parity | Cloud | Production modules produce exactly the kit's markup | Every PR touching `ui/web` |
| T2 Engine parity | Windows (local Codex), headless Edge and WebView2 | Production pages match the reference PNGs pixel for pixel | M2 and M5 exits |
| T3 Native fidelity | Windows desktop, real windows | Real surfaces (glass, shadows, placement, DPI) match the design | M6 |
| QA overflow | Cloud + Windows | No clipped or spilled controls in EN, ZH or pseudo-locale at every scale | Every PR touching `ui/web` |

### 9.2 T1: source parity (Cloud, font-independent)

- `design/po-2.4/renders/golden-html/<board>.html` holds the exact artboard markup that produced each reference render. It was produced by `node scripts/render.mjs all --dump-html`.
- Run the Storybook pages (§5.3) from `ui/web/src` and dump the same markup.
- They must be **identical after normalising**. Normalising means three things:
  - collapse whitespace;
  - remove the inline `left`, `top`, `right`, `width` and `height` values that the artboard anchoring scripts set from measured layout (`.stage-rel .anc`, `.tip-anc`, `.stage-rel .result`), because those depend on fonts;
  - drop `audit-clip` classes.

  Report any other difference with a diff. The anchored positions themselves are checked in T2 and T3.
- For surface fixtures (one JSON view model per designed state; full list in M2), render the production surface and compare its DOM to the kit builder's output for the same state.

### 9.3 T2: engine parity (Windows)

- Use `design/po-2.4/scripts/render.mjs`, pointed at the Storybook pages, with the same viewport widths and 2× scale.
- Compare with `handoff/tools/visual_diff.py --pairs pairs.json`:
  - tolerance 8/255;
  - budget 0.1 % mismatching pixels per board;
  - masks only for the kit-only overlays listed in §5.2.
- **Run `visual_diff.py --selftest` first.** It must report a 1 px shift and a clipped label as FAIL. If it doesn't, the comparison is invalid.
- Record the Edge and WebView2 versions in the report.

### 9.4 T3: native fidelity (Windows desktop)

**Setup:**
- a fixed test wallpaper (provided in M1: a high-detail image);
- a fixed host app with sample text;
- each scale: 100, 125, 150, **175** and 200 %;
- EN and ZH;
- Dark, Light, Glass (Frosted, Liquid) and Glass with transparency off.

**Capture:** use Windows.Graphics.Capture or `PrintWindow` on the actual windows, plus a full-region capture of the same area with our surface hidden (the "backdrop").

**Glass comparison (the objective test for real glass):**
1. Inject the captured backdrop as the page background of the matching kit artboard (`?bg=<file>`; add this in M1).
2. Render it in Edge at the same scale.
3. Compare it with the native screenshot. Budget: 2 % mismatch at tol 12, to allow for blur-kernel differences; content and rim areas must match at tol 8.

**Non-glass surfaces:** use the T2 budgets.

**Placement:** for every scenario, check the measured rects against §6.4: tab and field gap 6 ± 1 px, right edges aligned ± 1 px, panel 8 ± 1 px below the field, never overlapping the selection.

### 9.5 Deviation log (mandatory)

`docs/ui-2.4/DEVIATIONS.md`, with one row per deviation:

| ID | Surface | Theme / scale / lang | Metric (mismatch %, px) | Screenshot and diff | Cause | Proposed fix | Status: open · fixed · accepted-by-Design-Director |
|---|---|---|---|---|---|---|---|

Nothing counts as accepted until I mark it accepted. Platform-forced deviations (for example the host-backdrop blur kernel, or 8 px DWM corners under W2) still need my sign-off.

### 9.6 QA overflow tooling (reuse it)

- `?pseudo=1` gives the pseudo-locale (about 30 % longer, accented); `?audit=1` runs the overflow audit; `render.mjs qa` runs the set.
- The audit must report **0 clipped and 0 spilled** controls on production surfaces.
- The System board's F-4 demo is marked `data-audit="expect-clip"` and must be reported as **expected** in every run, which shows the audit still works.
- In the native app, run the same audit inside each WebView2 surface: `window.__poAudit()` is exposed in debug builds only.

---

## 10 · Workflows

### 10.1 Codex Cloud (Linux container)

- **Toolchain:**
  - Node 20+, Python 3.12, `pip install -r requirements-qt.txt pillow pytest`;
  - Playwright with Chromium for Linux visual tests;
  - `QT_QPA_PLATFORM=offscreen` for the existing Qt tests;
  - .NET 10 SDK with `EnableWindowsTargeting=true` to **compile** the shell. It can't run there.
- **Can do:** M0 (merge and tests), M2 (web package, parity, Linux visual self-baselines, audit and pseudo-locale), M3 (contract, Python adapter with a fake shell, state-machine tests for every outcome kind), M4 code (compile-only), docs.
- **Can't do:** anything that needs Windows composition, WebView2, real focus, DPI, Segoe and YaHei fonts, or the reference engine. Linux screenshots use different fonts, so they're **self-regression only and never fidelity evidence**.
- **Each PR attaches:**
  - test summary;
  - the T1 report;
  - the audit report;
  - Linux visual self-diffs;
  - a list of non-mechanical changes;
  - deviation log updates.

### 10.2 Local Codex (Windows 11, this machine class)

- Disposable profiles via `qa_dot_launch.py` (mocked credentials, no network, isolated folders).
- One app instance at a time. Never print clipboard contents. Restore the user's clipboard after a run.
- **Runs:** M0-N (docs/07 scenarios A–E, Dot-first's manual table), M1 spikes, M4 build and run, T2, T3, M7.
- Capture evidence under `qa/ui-2.4/<milestone>/` with a `runs.log` that holds counts and timings only.

---

## 11 · Integration and rollback

- **Flag:** `ui_backend = "web" | "qt"` in config. The default stays `"qt"` until M7 passes; then the default becomes `"web"` with the owner's approval.
- **Automatic fallback to Qt (logged)** when:
  - the WebView2 runtime is missing;
  - the shell fails to start twice;
  - the contract version mismatches;
  - the pipe drops and restarting fails.
- Python owns all state, so a shell restart loses nothing. `last_result` survives.
- **No config migration** beyond adding `ui_backend`, `glass_preset` (default `frosted`) and `trigger_mode` mapping (Dot-first values unchanged).
- **Packaging:** the shell is published framework-dependent (.NET 10 Desktop Runtime) or self-contained. Decide at M8 from size measurements. WebView2 Evergreen is a prerequisite check, not bundled.
- **Branches:**
  - integration `integrate/po-2.4-baseline`;
  - UI `feat/po-2.4-ui`, with milestone PRs into it;
  - a final PR to the release branch the owner names.
- Nothing merges or pushes to shared branches without the owner's approval.
- **Rollback:**
  - flip `ui_backend` to `"qt"`, no reinstall;
  - the Qt UI code remains untouched for the whole 2.4 cycle.

---

## 12 · Design coverage (complete as of Batch 2.5)

Every gap from the first draft is now designed in docs/12 and the B25 boards: streaming and partial results, errors, onboarding, History & Advanced (including the legacy edge chip and the `ui_backend` switch), and High Contrast. The shortcut defaults are final.

| Remaining item | Rule for Codex |
|---|---|
| Provider preset list | Content, not layout: keep the baseline's provider presets. |
| Tray icon | Out of scope (none exists today). |
| Voice | Out of scope (§6.1). |
| P3 "What's applied" | Deferred. |
| Anything else you find undesigned | Stop and ask (§13). Keep the Qt behaviour in the meantime. |

---

## 13 · Milestones, dependencies and owners

| # | Milestone | Owner | Depends on | Exit evidence |
|---|---|---|---|---|
| **M0** | Integration baseline (§2.2) | Cloud | Owner approvals A1–A3 | All suites green; conflict report |
| M0-N | Native re-acceptance of the baseline | Local | M0 | docs/07 A–E + Dot-first table results, NOT RUN items listed with reasons |
| **M1** | Spikes S1–S6 (§3.6) | Local | — (can start before M0) | Spike report → **Design Director decides W1/W2** |
| **M2** | `ui/web` package from the kit, Storybook = kit, fixtures for every designed state, T1 parity, audit + pseudo, contrast check | **Cloud (start immediately after A2)** | A2 | T1 identical; audit 0/0 with the expected-clip check; Linux self-baselines |
| **M3** | Bridge contract, schemas and codegen, `ui/web_runtime.py` with a fake shell, outcome state machine tests | **Cloud (parallel with M2)** | M0 | Contract tests; every §8 behaviour covered at the adapter level |
| M4 | Native shell: SurfaceManager, composition materials, WebView2 pool, focus, DPI, transparency/HC watcher | Cloud writes and compiles; Local builds and runs | M1 decision | Compiles in Cloud; runs on Windows; S-criteria still pass |
| M5 | Surface integration behind `ui_backend="web"` in this order: toast → gate → result (including the B25 states) → capsule menu → tab/capsule → review → settings (including History & Advanced) → memory → onboarding | Cloud + Local | M2, M3, M4 | Per surface: T2 pass and functional tests pass |
| M6 | Native visual acceptance (T3) across the full matrix, with 175 % prioritized | Local | M5 | T3 report, deviation log → **Design Director review** |
| M7 | Native functional acceptance: docs/07 scenarios, Dot-first table, focus test (0 changes), latency and memory budgets | Local | M5 | Acceptance report in the style of docs/08 |
| M8 | Release readiness: packaging, fallback drills, rollback drill | Local + Cloud | M6, M7 | Owner approval to switch the default |

**When to stop and ask the Design Director:**
- an undesigned state;
- a conflict between the kit and this document;
- any deviation above budget;
- a spike failure;
- a string that doesn't fit at 175 % or in pseudo-locale (don't shorten copy yourself);
- any change to tokens.

Ask with screenshots and measurements, and propose options without picking one.

---

## 14 · Reporting format back to the Design Director

For each milestone, send one Markdown report with:
- the commit SHAs;
- what was done;
- the evidence links (reports, diff images);
- budgets as measured against the targets;
- the deviation log delta;
- NOT RUN items with reasons;
- open questions.

Keep raw logs out of the report and attach them instead.

---

## Appendix A · Commands

```bash
# Kit references (Windows, Edge): never overwrite the frozen design/po-2.4/renders
node design/po-2.4/scripts/render.mjs batch2 --scale 2 --only 19-system          # re-render into a scratch copy for comparison
node design/po-2.4/scripts/render.mjs qa --scale 1                                # pseudo-locale + audit + 175 % set (writes renders/qa/audit.json)
node design/po-2.4/scripts/render.mjs all --scale 2 --dump-html                   # golden markup (already frozen in design/po-2.4/renders/golden-html)
python design/po-2.4/handoff/tools/visual_diff.py --selftest --out out/vd         # must report shift_1px=FAIL, clipped_label=FAIL
python design/po-2.4/handoff/tools/visual_diff.py REF.png CAND.png --out out/vd --tol 8 --budget 0.001
sha256sum -c design/po-2.4/handoff/MANIFEST.sha256                                # integrity of the frozen references
```

## Appendix B · Key references

- `design/po-2.4/docs/11-system-pass-review3.md`: the five system rules (final), material tiers and final decisions.
- `design/po-2.4/docs/03-batch2-handoff.md`: components, interaction specs (§3.1 partly superseded by §6.4 here) and PySide6 notes (historical).
- `design/po-2.4/docs/07-windows-acceptance-brief.md` and `08-windows-acceptance-report.md`: the native scenarios and how they were run.
- `design/po-2.4/docs/10-final-acceptance.md`: replace-recovery final state.
- `docs/DOT-FIRST-QA.md` (repo, `feat/dot-first-ui`): trigger engine, suppression rules, QA launcher.
- WebView2 `DefaultBackgroundColor` (transparent allowed; semi-transparent is rejected): learn.microsoft.com, CoreWebView2Controller.DefaultBackgroundColor.
- `CoreWebView2CompositionController` (visual hosting): learn.microsoft.com.
- Win32 HostBackdropBrush requires `DWMWA_USE_HOSTBACKDROPBRUSH` (Windows 11): learn.microsoft.com Q&A, "blur behind classic Win32 window using the WinRT Visual Layer".
- Why `WS_EX_NOACTIVATE` alone can fail, and the `WM_MOUSEACTIVATE` → `MA_NOACTIVATE` pattern: The Old New Thing, 2024-09-19.
