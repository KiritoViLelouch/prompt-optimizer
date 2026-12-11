# DR-2.4.2: Design revision proposal (Settings › Prompt Profiles detail footer)

**Status: PROPOSED. Not approved. Not to be implemented.** Codex must not implement any of this until the owner approves it.

| | |
|---|---|
| **Author** | The Design Director, 2026-12-10 |
| **Base** | Design Kit 2.4.1 (`design/po-2.4.1/`, frozen, from `design/po-2.4.1-kit` `1bbcb34`) |
| **Origin** | Deviation **M2-05**, from the review of draft PR #24 at `a57c715` |

**If approved,** this revision is published as **kit 2.4.2** on its own versioned branch, the same way 2.4.1 was:
- `design/po-2.4/` and `design/po-2.4.1/` stay frozen and unchanged.
- Production code then follows the new kit; it never diverges from it.

## 1 · Problem

The Prompt Profiles detail footer is one flex row that can't wrap:

> Delete · Duplicate · *(spacer)* · ● Unsaved changes · Discard · **Save**

DR-2.4.1-B fixed the pane width, but this row has no room left.

**Measured on Windows** (WebView2 158, T2 setup), identical in all themes and at all five scales:

| Locale | Footer | What you see |
|---|---|---|
| EN | **0 px slack** | "Unsaved changes" is squeezed onto two lines. The frozen kit render shows the same. |
| ZH | 50 px slack | Fine |
| Pseudo-locale | Over by 12.6 px | Save sits **5.4 px** from the card edge instead of 18 px, so the footer padding is visibly lopsided |
| Pseudo + 5 % wider text | Over by 15.4 px | Save is 2.6 px from the card edge |
| Pseudo + 10 % wider text | Over by 18.2 px | Save **crosses the card edge** |

**On Linux** (PR #24 evidence), Save crosses the card edge by 6.45 px. That corresponds to text about 2.5 % wider than on Windows, which the stress rows above cover.

**Not affected:** the two other footers of the same kind, Providers ("Remove provider · Changes save automatically") and Memory Center ("Forget · Edit wording · Pause"). They have room in every locale and at +10 % text width.

## 2 · Proposal

### Option P (recommended): the trailing group wraps as a unit

**Builder** (`src/js/pages2.js`): in each `.detail-foot`, the `<span class="grow"></span>` spacer and everything after it become one group:

```html
<div class="detail-foot">
  <button …>Delete</button><button …>Duplicate</button>
  <span class="foot-end"><span class="t-caption">● Unsaved changes</span><button …>Discard</button><button …>Save</button></span>
</div>
```

**Stylesheet** (`src/css/components.css`):

```css
.detail-foot { …; flex-wrap: wrap; row-gap: 10px; }
.detail-foot .foot-end { flex: 1 1 0; min-width: min-content; margin-left: 8px;
                         display: flex; justify-content: flex-end; align-items: center; gap: 8px; }
```

The `.detail-foot .grow` rule is then unused and is removed.

**How it behaves:**
- The group starts on the same row whenever its narrowest form fits; that is today's layout, pixel for pixel.
- When it doesn't fit, the group moves to a second row as a unit. The status label, Discard and Save stay together and right-aligned, so Save keeps its bottom-right position. On its own row the label has room for one line.
- `margin-left: 8px` keeps today's 16 px gap between Duplicate and the group.

**Apply it to all three footers** (Providers, Prompt Profiles, Memory Center), so the pattern is the same everywhere. For Providers and Memory Center it is a markup-only change: they render pixel-identically in every tested case.

### Option N (alternative): Option P, plus the status label never breaks

- Add `.detail-foot .foot-end > .t-caption { white-space: nowrap }`.
- This fixes the two-line "Unsaved changes" in English, but the **English footer always takes two rows**, because the label on one line doesn't fit beside Delete and Duplicate.
- ZH is unchanged.
- This changes the approved English look. I don't recommend it unless the owner prefers the one-line label to the one-row footer.

## 3 · Evidence

**Setup:** WebView2 158.0.4370.61 with the T2 setup.
- Kit 2.4.1 pages for Providers, Prompt Profiles and Memory Center.
- 3 themes × EN, ZH and pseudo-locale × 100, 125, 150, 175 and 200 %, plus wider-text stress cases at +5 % and +10 % letter spacing.
- 153 cases per variant.
- The options are applied by a **review-only script in the browser**. The kit is not edited.

**Failure criteria:**
- footer content past the footer's 18 px padding by more than 0.5 px;
- page content past the `.content-scroll` content box by more than 0.5 px.

| Variant | Cases passing | Failures |
|---|---|---|
| Kit 2.4.1 | 132 / 153 | Prompt Profiles pseudo-locale, at +0 %, +5 % and +10 % |
| **Option P** | **153 / 153** | none |
| Option N | 153 / 153 | none |

**Pixel identity, Option P vs kit 2.4.1:**
- **All 90 EN and ZH boards** (3 pages × 3 themes × 2 locales × 5 scales) are identical at tolerance 8.
- Five pairs showed tiny differences in their first capture. All were identical on re-capture except one.
- The one exception is Memory Center light, ZH, 150 %. It differs at the same pixels between two captures of the **unchanged** kit page, so it is capture noise.

**Profiles footer, by locale:**

| Locale | Kit 2.4.1 | Option P | Option N |
|---|---|---|---|
| EN | 1 row, label on 2 lines | **unchanged** | 2 rows, label on 1 line |
| ZH | 1 row | **unchanged** | unchanged |
| Pseudo | 1 row, Save 5.4 px from the card edge | 2 rows, Save 18 px from the edge | same as P |
| Pseudo + 10 % | Save crosses the card edge | 2 rows, Save 18 px from the edge | same as P |

**Files:**
- [Footer, light (with the +10 % stress row)](DR-2.4.2/DR-2.4.2-profiles-footer-light.png)
- [Footer, dark](DR-2.4.2/DR-2.4.2-profiles-footer-dark.png)
- [Footer, glass](DR-2.4.2/DR-2.4.2-profiles-footer-glass.png)
- [Whole detail card, pseudo-locale, light](DR-2.4.2/DR-2.4.2-profiles-card-pseudo-light.png)
- Per-case data: [`measurements.json`](DR-2.4.2/measurements.json)

## 4 · If approved: publication as kit 2.4.2

**Source changes:**
- `src/js/pages2.js`: the three `.detail-foot` footers, as in §2.
- `src/css/components.css`: the two rules in §2. That gives a new `components.css` digest. `tokens.css` is unchanged.
- `scripts/render.mjs`: add `QA-pseudo-profiles-light` to the QA set, so the kit's own long-text review covers this footer.

**Golden HTML:** the markup changes in the 11 boards that contain a footer:
- `B2-04-providers-{dark,light,glass}`
- `B2-06-profiles-{dark,light,glass}`
- `B2-08-memory-{dark,light,glass}`
- `B2-zh-providers-glass`
- `B2-zh-memory-glass`

**Renders:**
- No reference PNG is expected to change, because EN and ZH are pixel-identical. Publication verifies that, keeps every unchanged render byte-identical, and adds the new QA render.
- The manifest is regenerated. The changelog, a decisions note, and before/after images go into `design/po-2.4.2/`.

**Production (later, only after the owner issues a handoff):**
- The builder change arrives through the existing mechanical conversion; the CSS is copied byte for byte.
- T1 and T2 rules and thresholds are unchanged.
- This is expected to resolve M2-05 on Linux as well: +10 % stress passes, against a Linux excess of about 2.5 %.

## 5 · Not part of this proposal

The other three findings from the `a57c715` review need no kit revision and are decided separately:
- **M2-03-L:** Floating caption text, a Linux font effect. Windows Gate B is 90/90.
- **M2-01-L:** the capsule margin on Linux.
- **M2-06:** the overflow check must use the visible area. This is a test-tooling clarification.
