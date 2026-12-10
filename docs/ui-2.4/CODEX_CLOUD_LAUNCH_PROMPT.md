# Codex Cloud: M2 + M3 launch prompt (paste as-is)

This supersedes `design/po-2.4/handoff/CODEX_CLOUD_LAUNCH_PROMPT.md`. That older prompt started with M0, which is now done; it stays unchanged because the kit is frozen.

```
Repository: KiritoViLelouch/prompt-optimizer.
Start from the head of branch integrate/po-2.4-baseline. Check that its history contains the M0 baseline commit 42c8ce2 and that docs/ui-2.4/IMPLEMENTATION-STATUS.md exists; if not, stop and report. Create branch feat/po-2.4-ui from that head.

Read, completely and in this order, before changing anything:
1. docs/ui-2.4/IMPLEMENTATION-STATUS.md: current state, scope and rules. It wins where documents differ.
2. design/po-2.4/handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md: the work order (design rules, §5 web package, §8 functionality to preserve, §9 visual acceptance, §14 reporting).
3. docs/ui-2.4/M0-INTEGRATION-REPORT.md: how Replace, Dot-first, recovery and AOI fit together on this baseline.
The Design Kit in design/po-2.4/ is the visual authority and is frozen. Do not make design decisions. If the kit and the documents don't answer a question, stop and ask.

M0 is complete. Do not redo, re-merge or rewrite it.

Do these, each as its own commit series on feat/po-2.4-ui, with a report after each:

1. M2, web UI package (IMPLEMENTATION-STATUS §3, work order §5): ui/web from design/po-2.4/src. Byte-identical tokens.css and components.css (sha256 test), mechanically converted builders, surface renderers, Storybook = kit, one fixture per designed state including Batch 2.5, T1 source parity against design/po-2.4/renders/golden-html, audit + pseudo-locale, contrast check. No desktop glass in the page: CSS backdrop-filter is page-level only.

2. M3, typed Python bridge contract (IMPLEMENTATION-STATUS §4 and §5): versioned JSON schemas, typed Python models with fail-closed validation, src/ui/web_runtime.py adapting the existing core UI events, a transport interface with a JSON-RPC/NDJSON codec and an in-memory fake shell, the explicit outcome mapping table, and state-machine tests for every work order §8 behaviour and every IMPLEMENTATION-STATUS §5 safeguard. Do NOT implement the named pipe, process launch, window or material code, or anything in C#. Those wait for the M1 architecture decision. List them as open items.

Do not start M4.

Hard rules:
- Push only feat/po-2.4-ui. A draft PR into integrate/po-2.4-baseline is allowed; never merge. Never push to main, integrate/po-2.4-baseline, feat/prompt-optimizer-2.2, fix/aoi-2.3f-real-world-learning, feat/dot-first-ui or design/po-2.4-kit. No force-push, tags, releases, deploys or packages.
- Never edit design/po-2.4/.
- Preserve all existing functionality and safeguards. Do not modify src/ui/qt/*, the Tk fallback, the Replace path in src/prompt_optimizer_clipboard.py, Dot-first or AOI. ui_backend defaults to "qt" and nothing may select "web" yet.
- Run the full suite with QT_QPA_PLATFORM=offscreen PYTHONUTF8=1. The baseline is 331 tests, 3 failures and 7 errors, all pre-existing and listed in IMPLEMENTATION-STATUS §1. Report any difference; never weaken a test.
- No real network or model calls. Fixture text only. Never print or log clipboard contents, prompts, keys or provider responses.
- No automatic paste retries. "Copied" and "applied" only after verification. Keep the lost-paste issue open.
- Linux screenshots are self-regression only. Never claim visual fidelity, glass or native behaviour; those are verified on Windows later.

After each milestone, report in the work order §14 format: SHAs, what was done, evidence, test results against the baseline set, NOT RUN items with reasons, deviation log changes, open questions (for M3, also the items left open for M1).
```
