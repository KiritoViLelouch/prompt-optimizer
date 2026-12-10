# Codex Cloud: launch prompt (paste as-is)

```
Repository: KiritoViLelouch/prompt-optimizer. Start from branch origin/design/po-2.4-kit.

Read design/po-2.4/handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md completely before doing anything. It is your work order. The Design Kit in design/po-2.4/ is the visual authority; do not make design decisions. If the kit and the work order do not answer a question, stop and ask.

Do these milestones, in this order, each as its own commit series and report:

1. M0, integration baseline (work order §2.2):
   - Create integrate/po-2.4-baseline from origin/fix/aoi-2.3f-real-world-learning (7a97eba).
   - Merge origin/feat/dot-first-ui (85d7991), then origin/feat/prompt-optimizer-2.2 (d04f8a0), then origin/design/po-2.4-kit.
   - Resolve the conflicts in src/ui/qt/runtime.py and src/prompt_optimizer_clipboard.py using the conflict rules in §2.2. Keep BOTH Dot-first's original-editor check and the recovery work's selection re-check, single paste, readback outcomes, clipboard gate and Reopen.
   - Run every test suite and add the combined-order Replace tests.
   - Push integrate/po-2.4-baseline. If you open a PR, it must be a draft into fix/aoi-2.3f-real-world-learning, and you must never merge it.
2. M2, web UI package (§5): ui/web from design/po-2.4/src, with Storybook = kit, T1 source parity against design/po-2.4/renders/golden-html (§9.2), and the audit and pseudo-locale checks (§9.6). Work on feat/po-2.4-ui, branched from integrate/po-2.4-baseline.
3. M3, bridge (§4): JSON schemas plus codegen, src/ui/web_runtime.py with a fake shell, and state-machine tests covering every §8 behaviour. Same branch.
4. M4 code only (§3.4): a C#/.NET 10 shell that compiles with EnableWindowsTargeting=true. It cannot run here; say so in the report.

Hard rules:
- Never push to or merge into main, feat/prompt-optimizer-2.2, fix/aoi-2.3f-real-world-learning, feat/dot-first-ui or design/po-2.4-kit.
- No force-push. No deploys, releases, tags or packages.
- Never edit design/po-2.4/ (it is frozen). Copy tokens.css and components.css byte-for-byte.
- No real network or model calls. Use only fixture text. Never print or log clipboard contents, prompts, keys or provider responses.
- No automatic paste retries. "Copied" and "applied" only after verification. Keep the lost-paste issue open.
- Linux screenshots are self-regression only, never fidelity evidence. Do not claim visual fidelity or native behaviour; those are verified on Windows later.

After each milestone, report in the §14 format: SHAs, what was done, evidence, NOT RUN items with reasons, deviation log changes, and open questions.
```
