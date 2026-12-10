# 14 · Revision 2.4.2: decisions (owner-approved 2026-12-10)

These decisions come from the review of draft PR #24 at `a57c715` (deviation M2-05). The owner approved them on 2026-12-10 as **DR-2.4.2, Option P**. The proposal and its emulated before/after are in `docs/ui-2.4/design-revisions/DR-2.4.2-PROPOSAL.md`, on this kit's branch. `CHANGELOG.md` lists the file-level changes.

## E1 · DR-2.4.2 Option P: detail footers wrap their trailing group (approved)

**Structure.** In every `.detail-foot`, the trailing items form one group, `.foot-end`. This applies to all three footers:

| Page | Footer |
|---|---|
| Providers | Remove provider · *Changes save automatically* |
| Prompt Profiles | Delete · Duplicate · *● Unsaved changes · Discard · Save* |
| Memory Center | Forget · *Edit wording · Pause* |

The group replaces the old `.grow` spacer.

**Behaviour:**
- The group stays on the footer row while its narrowest form fits. That is the 2.4.1 layout, pixel for pixel.
- Otherwise it moves to a second, right-aligned row as a unit, 10 px below the first. The primary action keeps its bottom-right position.
- The footer keeps its 18 px padding on every side in every case. Nothing may extend into it.

**Unchanged:** button sizes, spacing between controls (the gap between the leading buttons and the group stays 16 px), typography, colours, interaction semantics and visual hierarchy.

## E2 · Status label clarification (supersedes an earlier statement)

- In English, the Prompt Profiles label "Unsaved changes" keeps the **two-line** rendering of 2.4.1 whenever the group shares the row.
- That is intended: the approved English and Chinese layouts must stay pixel-identical to 2.4.1.
- When the group moves to its own row (long locales), the label has room for one line.
- **Option N** (a never-breaking label, which would make the English footer two rows) was **not adopted**.
- This supersedes the earlier review remark that the status label must never wrap.

## E3 · Coverage in the kit's own QA set

- `scripts/render.mjs` adds `QA-pseudo-profiles-light`: Prompt Profiles, light, pseudo-locale, with the audit, at 2×.
- That makes the kit's own long-text review exercise this footer in its two-row form.

## E4 · Unchanged by 2.4.2

- `tokens.css` and every other builder, board and surface are unchanged.
- The decisions D1–D7 of 2.4.1 (`docs/13-revision-2.4.1.md`) still apply.
- T1 and T2 rules and thresholds are unchanged.
- Production code and PR #24 are not touched. A 2.4.2 handoff needs a separate owner authorisation.
