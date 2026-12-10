# PR #24 · Design Director review (M2/M3 at `0a87cf1`)

**Reviewer:** the Design Director. **Date:** 2026-12-10. **Scope:** M2 visual and design quality, with M3 only where it touches presentation.

**Did not:** merge or approve the PR, edit the kit, ask Codex for changes, or resume M4.

**Outcome (owner decisions, 2026-12-10):**

| Finding | Decision |
|---|---|
| 1 · Providers | DR-2.4.1-B approved |
| 3 · Appearance | DR-2.4.1-A approved |
| 2 · Liquid Glass | Fail-closed rule approved for M4 |
| 4 · T1 | Rule approved |
| 6 · T2 | Stays strict |
| 8 · Toast wording | Deferred |
| 5 · Overflow audit | Recorded as a test-tooling requirement |
| 7 · Evidence links | Recorded as a test-tooling requirement |

All of these are published in Design Kit 2.4.1 (`design/po-2.4.1/`, decisions D1–D7 in its `docs/13-revision-2.4.1.md`). They are carried into `docs/ui-2.4/HANDOFF-2.4.1.md`, together with the additional Inline Dot implementation finding (U3).

**How it was run:**
- PR head `0a87cf1`, cloned for review only.
- The Storybook and kit modules were generated with the PR's own `build.mjs` (minus the esbuild bundle step). No packages were installed.
- Rendering used the T2 stable setup (`T2-VISUAL-ACCEPTANCE.md` §2): WebView2 158.0.4370.61, Windows 11 26200 system fonts, `--hide-scrollbars --force-color-profile=srgb`, settled capture, local content only (0 network requests).
- The renderer is a review mode added to the M1 spike (local branch).

**Formal T2 status: NOT RUN (tooling).** T2 §6 items 1–5 still don't exist. The measurements below are partial T2 evidence, not a T2 pass.

## Verdict

The web package is a faithful implementation of the frozen kit:
- In the same engine, the production Storybook markup is **identical to the kit on all 90 boards**.
- The CSS is byte-identical.
- The fixtures reproduce the kit builders exactly.

The visual hierarchy and refinement of the concept boards are therefore preserved, by construction, wherever the page alone determines them.

**None of the four open M2 items is an implementation defect.** Two are fragilities in the frozen kit (M2-01, M2-02) and need a Design Director decision. One is a T1 rule gap (M2-03). The fourth risk is outside the page: Liquid Glass depends entirely on native material that isn't verified yet.

## Prioritized findings

| # | Priority | Finding | Kind | Needs |
|---|---|---|---|---|
| 1 | **High** | **M2-02 Providers:** real layout fragility, not a Linux artefact | Kit defect | DD decision: DR-2.4.1-B |
| 2 | **High** | **Liquid Glass without native material** visibly degrades | M4 design rule | DD decision (rule for M4) |
| 3 | Medium | **M2-01 Appearance:** pseudo-locale clip in a decorative preview | Kit fragility | DD decision: DR-2.4.1-A or accept |
| 4 | Medium | **M2-03 T1:** all differences are kit measurement values, none are markup | T1 rule gap | DD decision on the T1 rule (no design change) |
| 5 | Medium | The overflow audit misses content pushed into padding | Test tooling | Codex, after approval (no design change) |
| 6 | Medium | WebView2 vs headless: settings boards are 1–6 CSS px shorter | T2 S2 finding | Investigate in T2 (no change now) |
| 7 | Low | M2 and M3 evidence links point to Cloud scratch paths that aren't in the repo | Reporting | Codex, after approval |
| 8 | Low | M2-04 Unconfirmed + not copied: the wording doesn't say the result wasn't copied | Copy | Optional DD decision |

### 1 · M2-02 Providers: a 6 px overflow on Linux, and also an overflow on Windows

**Root cause:**
- `.split { grid-template-columns: 272px 1fr }`: the detail track can't shrink below its content's minimum width.
- In the detail pane's Connection row, the status message (`.field-msg`, `nowrap`) and the "Test connection" button (`nowrap`) sit on one line that can't wrap.

**Measured on Windows** (WebView2, CSS px):

| Locale | Detail pane width (track is 456) | Overflow into the 36 px right padding |
|---|---|---|
| EN | 456.8 | 0.8 |
| ZH | 456 | 0 |
| Pseudo-locale | 486.7 | **30.7** |

The Windows pseudo-locale overflow isn't clipped, so the kit audit reports the page as clean. It still breaks the page's right margin: 5 px instead of 36 px, visible in the "before" image. On Linux fonts the pane goes past the padding and `main.content` clips it, which is Codex's 6 px.

**Recommendation:** DR-2.4.1-B (`minmax(0, 1fr)` and a wrapping Connection row). EN and ZH stay visually unchanged, and the pseudo-locale wraps cleanly. Evidence: [DR-2.4.1-B glass](../design-revisions/DR-2.4.1/DR-2.4.1-B-providers-glass.png), [`overflow-webview2.json`](pr24/overflow-webview2.json).

### 2 · Liquid Glass depends entirely on native material (risk for M4, not an M2 defect)

**Correct per the rules:** `host.css` turns off page `backdrop-filter`, because the page can't see the desktop. With no native material under a transparent page, the Glass theme shows the wallpaper **unblurred**. On the Settings window the ring and ribbons pass sharply through the sidebar and cards: 2.4 % of pixels change, compared with 1.2 % on the result panel. Small surfaces (capsule, toast) are barely affected (≤ 0.4 %).

**Contrast:** the transparency-off fallback (`data-transparency="off"`) looks finished and fully legible.

**Combined with M1:**
- R3 (desktop glass capture) is NOT RUN.
- DWM backdrops may fall back to a solid colour on inactive windows.

**Recommendation (DD decision, recorded for M4):** the shell turns on the material **only after it is confirmed** for that window. Otherwise it sets `data-transparency="off"` (fail closed to the opaque fallback). The page must never sit transparent over a raw desktop.

Evidence: [glass-material-settings.png](pr24/glass-material-settings.png), [themes-result.png](pr24/themes-result.png), [themes-capsule-toast.png](pr24/themes-capsule-toast.png).

### 3 · M2-01 Appearance: a 10 px overflow on Linux, 3.3 px on Windows

**Root cause:** the illustrative capsule in the 744 px Preview stage is placed at a fixed `left: 470px`.

| Locale | Margin to the stage edge (Windows) |
|---|---|
| EN | 13.4 px |
| ZH | 41 px |
| Pseudo-locale | −3.3 px (clipped) |

It is the same in all themes and at every scale, because it is pure CSS-px layout.

**Recommendation:** DR-2.4.1-A, which anchors the capsule with a 16 px margin. For EN and ZH the only change is that the caption moves to the capsule's right end. The alternative is to accept it as a deviation, since it is decorative and affects the pseudo-locale only. Evidence: [DR-2.4.1-A glass](../design-revisions/DR-2.4.1/DR-2.4.1-A-appearance-glass.png).

### 4 · M2-03 T1: the 23 differences are measured numbers, not markup

**In WebView2 (T2 setup):**
- Production Storybook = kit, same engine: **90 / 90 identical.**
- Kit vs golden HTML: 45 / 90 identical. Linux Chromium gave 67 / 90.
- **Every remaining difference is a number inside an inline `style`. There are 0 non-numeric differences.** The numbers are:
  - the artboard height on 39 boards (`#ab` height, −1 to −6 px);
  - Batch 1 anchors on the dot, ghost, capsule, annotation, lead pin and tip (`left`, ≤ 0.01 px);
  - the Appearance preview dot and caption (`top`, +0.43 px).
- The kit's own scripts measure these values from layout at render time, so they depend on the engine and fonts. §9.2 normalises only `.stage-rel .anc`, `.tip-anc` and `.stage-rel .result`.

**Conclusion:** frozen-kit rendering differences, not implementation defects. Codex's claim is confirmed, and on Windows it holds even more broadly.

**Recommendation (DD decision on the T1 rule, no design change):**
- Make T1's gate "production = kit rendered in the same engine" (exact).
- Keep the golden HTML comparison, with normalisation extended to the measured properties above. Those are checked structurally in T2 instead.

Evidence: [`t1-webview2.json`](pr24/t1-webview2.json).

### 5 · The overflow audit misses padding intrusion

`kit.audit` only flags elements that clip (`overflow: hidden`) and controls that spill. Content that overflows a visible-overflow layout container into its parent's padding goes unreported. That is exactly finding 1 on Windows.

**Recommendation (test tooling only, no design change):** add a check in the M2 test suite, outside the frozen kit: every child box of `.content-scroll` must stay inside its content box (≤ 0.5 px). Codex can do this once approved.

### 6 · T2 structural note: WebView2 settings boards are shorter than headless

The golden artboard heights differ from WebView2 by −1 to −6 CSS px on 39 boards; Shortcuts is the largest at −6. Under the approved T2 rules (no drift propagation; board size ≤ 0.5 px) these will be **S2 failures** once T2 runs. This needs investigation in T2 (which line boxes change height), not a change now. It is the same finding already recorded in `T2-VISUAL-ACCEPTANCE.md`.

### 7 · Evidence availability

`M2-REPORT.md` and `DEVIATIONS.md` link to `/workspace/scratch/po24-evidence/…`, which exists only in the Cloud container. Reviewers can't open the T1, overflow or contrast evidence.

**Recommendation:** commit the JSON evidence (small) under `docs/ui-2.4/evidence/` and fix the links.

### 8 · M2-04 Unconfirmed, not copied (user-approved)

Rendering is consistent with the Copy-only toast: Copy result is primary, then Reopen. Copy-only says *"The result wasn't copied."*, but Unconfirmed + not copied gives no reason for the offered Copy action.

**Optional copy change (DD decision):** append the existing kit string "The result wasn't copied." Low priority. The current state is acceptable. Evidence: [m2-04-toasts.png](pr24/m2-04-toasts.png).

## Dark, Light, Liquid Glass: overall consistency

- **Dark and Light:** opaque plates. The production page renders identically to the kit (host CSS removes only page blur, which they don't depend on). Hierarchy holds:
  - one primary action per surface;
  - the original prompt is quieter than the result;
  - caption and metadata tiers are distinct;
  - the accent is used only on the primary action and the brand mark.
- **Liquid Glass (and Frosted):** inside the page, the rim highlights, tints, radii and shadows match the kit. The material itself, the defining property of the theme, is the shell's job and is unverified (finding 2). The Liquid and Frosted presets differ only subtly at surface scale. That is as the kit specifies, but it will be judged in T3 against a real desktop.
- **Text contrast:** Codex reports a minimum of 8.9:1. Not re-measured here.

## Classification of M2 failures

| Item | Resolvable without a design change? | Who |
|---|---|---|
| M2-03 T1 differences | **Yes:** T1 rule amendment (same-engine production = kit, plus normalising measured properties) | DD approves the rule; then Codex updates the test |
| Audit gap (finding 5) | **Yes:** test tooling | Codex, after approval |
| Evidence links (finding 7) | **Yes:** reporting | Codex, after approval |
| M2-02 Providers | **No:** frozen `components.css` and builder | **DD decision:** DR-2.4.1-B |
| M2-01 Appearance | **No:** frozen builder (or accept as a deviation) | **DD decision:** DR-2.4.1-A or A-alt |
| Glass material rule (finding 2) | Not an M2 item; rule for M4 | **DD decision** |
| M2-04 wording (finding 8) | Copy | Optional DD decision |

## Not covered by this review

- M3 bridge behaviour, beyond the strings added to `src/ui_strings.py`. Those are additive, and all 15 entries match kit copy exactly in EN and ZH.
- High Contrast themes under real forced colours.
- DPI scales other than 1.75 for the measurements. They are pure CSS-px layout, but scale effects belong to T3.
- Linux reruns.
- Formal T2 S1/S2/P, which is NOT RUN (tooling).
