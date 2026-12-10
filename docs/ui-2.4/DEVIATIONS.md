# PO 2.4 deviations

| ID | Surface | Theme / scale / language | Metric | Screenshot and diff | Cause | Proposed fix | Status |
|---|---|---|---|---|---|---|---|
| M2-01 | Settings › Appearance | Dark, Light, Glass. 100%, 125%, 150%, 175%, 200%. Pseudo-locale. | 10 px horizontal overflow in `.preview-stage`, 15 of 15 matching cases | [Linux screenshot, Glass at 175%](evidence/settings-appearance-linux.png) | The frozen preview clips its expanded sample text region in the Linux audit. | Await a Design Director decision on the preview overflow. | Open · awaiting Design Director review |
| M2-02 | Settings › Providers | Dark, Light, Glass. 100%, 125%, 150%, 175%, 200%. Pseudo-locale. | 6 px horizontal overflow in `main.content`, 15 of 15 matching cases | [Linux screenshot, Glass at 175%](evidence/settings-providers-linux.png) | The frozen Providers layout also clips in the original Storybook audit. | Await a Design Director decision on the Providers overflow. | Open · awaiting Design Director review |
| M2-03 | 23 frozen Batch 1, 2 and 2.5 artboards | Dark, Light, Glass. EN and ZH. Linux Chromium. | 67 of 90 golden HTML matches. All 23 differences reproduce in the original frozen pages on the same browser. | [Per-board comparison](/workspace/scratch/po24-evidence/m2/t1-boards.json) | Frozen artboards include measured geometry outside the named §9.2 normalization selectors, including measured root heights and early dot anchors. | Recheck against the Windows reference engine and agree any expansion of the T1 normalization rules with the Design Director. | Open |


| M2-04 | Unconfirmed toast | Dark, Light, Glass. EN and ZH. | Adds one existing action while `copied` is false | [Fixture evidence](/workspace/scratch/po24-evidence/m2/t1-fixtures.json) | B2-18 offers Reopen while §6.6 requires Copy result if the result is absent from the clipboard. | The user approved reusing Copy result as the first action. The frozen builder remains the reference for the rest of the toast. | Fixed · user-approved |

The Cloud screenshots document Linux rendering and audit measurements. Windows T2 and T3 remain pending.

## M3 safeguard clarification

The user approved preserving the core's recovery-preparation outcome. If a later clipboard or focus check fails, the core reports `paste_error` and AOI `error`. The bridge maps this to `failed` and sends no paste. Initial editor or selection failures and the final editor-validator failure remain copy-only. [Baseline implementation](../../src/prompt_optimizer_clipboard.py)
