# 13 · Revision 2.4.1: decisions (owner-approved 2026-12-10)

These decisions come from the PR #24 design review. They were approved by the project owner on 2026-12-10. `CHANGELOG.md` lists the file-level changes.

## D1 · DR-2.4.1-A: Appearance preview (approved)

- The illustrative capsule in the Preview stage keeps a **16 px right margin** and moves left **only when its content needs the room**.
  - The default is the kit's 34 px gap after the default Inline Dot position.
  - The smallest gap is 14 px.
  - Its caption sits under the capsule's **right end**.
- This is an illustration in Settings. The **runtime** Inline Dot, Docked Dot and capsule (their placement and behaviour, work order §6.4) are **not changed**.
- Capacity limit: a capsule up to 278 CSS px wide fits. That is the pseudo-locale on Windows fonts (277.3 px) with 0.7 px to spare. Anything wider would clip again and must come back to the Design Director.

## D2 · DR-2.4.1-B: Providers detail (approved)

- The detail track is `minmax(0, 1fr)`, so the pane can never grow past its column.
- The Connection row (status message and "Test connection") wraps naturally when it can't fit on one line.
- EN and ZH look the same as in 2.4 (the gap is 2 px smaller). Long locales wrap inside the page margins.

## D3 · Liquid Glass fallback (rule for M4, the native shell)

- Native desktop material is turned on for a window **only after it has been verified for that window**. The material must be confirmed active for that window and state, including when the window is inactive.
- Otherwise the shell uses the opaque **transparency-off fallback** (`data-transparency="off"`).
- **A transparent WebView is never shown over an unblurred desktop.**
- Background: page CSS can't blur the desktop. Without native material, the Glass theme shows the wallpaper sharply through the Settings window (PR #24 review, finding 2). M1 R3 (desktop glass capture) is NOT RUN, and DWM backdrops may fall back to a solid colour on inactive windows.

## D4 · T1 acceptance rule (approved; documentation and tests only, no design change)

**1. Primary gate:** the production Storybook markup must be **exactly equal** to the kit page rendered **in the same engine and run**, after the existing §9.2 normalisation.

**2. The golden HTML stays immutable.** The comparison against it keeps the §9.2 normalisation. In addition, it normalises **only** these confirmed measured inline numeric properties, which the kit's own scripts write from layout at render time:

| Element (class) | Inline properties normalised |
|---|---|
| `.artboard` (`#ab`) | `height` |
| `.dot` | `left`, `top` |
| `.ps-cap` | `left`, `top` |
| `.tip` | `left` |
| `.ghost` | `left` |
| `.capsule` | `left` |
| `.anno` | `left`, `width` |
| `.lead-pin` | `left` |

Nothing else is normalised: no other element, no other property, no non-numeric attribute.

**3.** These positions and sizes are checked **structurally in T2** instead. The source data is `docs/ui-2.4/reviews/pr24/t1-webview2.json`, on the review branch.

## D5 · T2 stays strict

- `docs/ui-2.4/T2-VISUAL-ACCEPTANCE.md` applies unchanged. No tolerance is widened.
- The known engine difference remains an open T2 S2 finding to investigate, not something to tolerate: WebView2 settings boards are 1–6 CSS px shorter than the headless kit renders.

## D6 · Unconfirmed toast wording (deferred)

The optional copy change (saying why "Copy result" is offered when the result wasn't copied) is **deferred**. The approved implementation (M2-04) stays as it is.

## D7 · Follow-up requirement: the overflow audit must detect padding intrusion (test tooling)

The kit audit (`?audit=1`) flags only clipped elements and spilled controls. It misses content that overflows a visible-overflow layout container into its parent's padding. That is how the Providers problem passed every 2.4 audit on Windows.

**Requirement for the production test suite**, outside the frozen kit, when Codex is next instructed:
- Every descendant box of a settings page's `.content-scroll` must stay inside its content box, within 0.5 CSS px.
- The same applies to the content box of every floating surface's plate.
- Run it in EN, ZH and pseudo-locale, and in every theme and scale of the overflow matrix.
- Fail with the element, its text and the overflow in px.

The 2.4.1 validation already applies this check: see `renders/compare-2.4.1/validation.json`.
