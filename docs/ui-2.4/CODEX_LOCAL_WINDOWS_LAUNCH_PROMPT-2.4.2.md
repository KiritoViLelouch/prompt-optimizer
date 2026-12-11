# Local Windows Codex: M2 update to Design Kit 2.4.2 (task prompts)

**Status: DRAFT for the owner's review.** Use it only after the owner authorises the implementation phase.

**What it replaces:** for this update it supersedes `CODEX_CLOUD_LAUNCH_PROMPT.md`, which stays unchanged as history.

**How it's used:**
- The Design Director runs each task below as its **own** local Codex CLI process, one at a time.
- Each process gets the **common block** followed by **one task block**.
- The model and effort are set per invocation, as in `HANDOFF-2.4.2.md` §8:

```powershell
& $codex exec -m <model> -c 'model_reasoning_effort="<effort>"' -c 'approval_policy="never"' -s danger-full-access --ephemeral -C $clone -o <result.md> - < <prompt.md>
```

`$codex` is the CLI inside the installed Codex desktop package. It is not on PATH, and its versioned path changes with app updates, so record it each time. The header the CLI prints (model, provider, sandbox, reasoning effort) is kept with each task's record.

## Common block (prepend to every task)

```
You are local Codex on the owner's Windows 11 PC, implementing the Prompt Optimizer (PO) M2 update to Design Kit 2.4.2 under the Design Director. PO is a Windows desktop application. Design Kit 2.4.2 (design/po-2.4.2/, DR-2.4.2 Option P) is the visual authority; you make no design decisions.

Workspace: C:\Users\o\Documents\deepseek-harness\default-workspace\po-2.4.2-impl (an isolated clone, core.autocrlf=true), branch feat/po-2.4-ui. Before anything else, report the clone path, branch, HEAD and `git status --porcelain`, and compare them with the expected state given in the task. If they differ, stop and report.

Read first, completely: docs/ui-2.4/HANDOFF-2.4.2.md (it governs this work), then the sections of docs/ui-2.4/IMPLEMENTATION-STATUS.md it refers to. If the task and the handoff disagree, or neither answers a question, stop and ask.

Python: only the dedicated test venv C:\Users\o\Documents\deepseek-harness\default-workspace\po-2.4.2-testenv\.venv\Scripts\python.exe (never install into it or any other environment), with QT_QPA_PLATFORM=offscreen, PYTHONUTF8=1 and PYTHONDONTWRITEBYTECODE=1, and the disposable profile from HANDOFF-2.4.2.md: USERPROFILE, HOME, APPDATA, LOCALAPPDATA, TEMP, TMP, every PROMPT_OPT_* path override, CODEX_SESSIONS and DSH_SESSIONS inside a fresh folder OUTSIDE %LOCALAPPDATA%\Temp (python.exe may not create files there on this PC), deleted after the run. Check that the owner's real %USERPROFILE%\.prompt-optimizer is unchanged afterwards (metadata only, never contents).

Hard rules:
- Change only the files the task lists. Commit only the commits the task names, with the messages it gives. Never push, merge, rebase, reset, force, tag or open or edit a PR. Never change global git, npm or Codex configuration.
- Never edit design/po-2.4/, design/po-2.4.1/ or design/po-2.4.2/, docs/ui-2.4/tools/t1-normalize.js, T2-VISUAL-ACCEPTANCE.md, HANDOFF-2.4.1.md, CODEX_CLOUD_LAUNCH_PROMPT.md, docs/ui-2.4/reviews/, docs/ui-2.4/evidence/m2-2.4.1/, golden HTML or fixtures. Never touch M3 (src/ui/web_runtime.py, src/ui/__init__.py, src/ui_strings.py, ui/contract/**, tests/test_web_runtime.py), Qt, Tk, Replace, Dot-first or AOI. ui_backend stays "qt". M4 does not start.
- Never weaken a test, threshold, tolerance, normaliser or assertion to get a pass, and never add an exception or filter for M2-06.
- No network except `npm ci` from the existing lockfile. No other installations, including fonts.
- No clipboard access, no keyboard or mouse input, no real model or provider calls. Never print secrets, keys, credentials, prompt text or clipboard contents.
- Don't touch processes you did not start: two Codex desktop instances and the owner's apps are running. Stop only processes you started.
- No Linux, macOS, WSL, Docker or Codex Cloud runs. Never claim T2, native-shell or visual acceptance; WebView2 acceptance is coordinated by the Design Director.
- If something unexpected needs a change outside the task, stop and report instead of improvising.

Final message (English Markdown):
- the starting and final HEAD;
- the commits made (SHA and message);
- `git diff --stat` per commit;
- the commands run, with exit codes and short results;
- files changed;
- anything not done and why;
- open questions.
```

## Task I1 · Merge the kit and add the handoff documents (L2)

```
Expected start: HEAD a57c715 (or the head the Design Director gives you), clean tree.
1. Run HANDOFF-2.4.2.md §1.2 step 1 (git parts only; the Design Director checks the PR state).
2. git merge --no-ff origin/design/po-2.4.2-kit -m "Merge Design Kit 2.4.2 (DR-2.4.2 Option P)". On any conflict: git merge --abort, stop and report.
3. Run the §1.2 step 3 checks, including the PowerShell manifest snippet from §4.1 (expect 286 / 295 / 306 entries, 0 mismatches) and the 314-addition path check.
4. Copy the approved documents from the review package folder the Design Director names into the paths in §1.2 step 4. Check that each copy's sha256 equals the checksum the Design Director gives. Commit them as "Add the DR-2.4.2 handoff documents" (commit H).
Do not run the test suites in this task.
```

## Task I2 · V1, V2 and V3: commits A and B (L2)

```
Expected start: HEAD = commit H from I1, clean tree.
Implement HANDOFF-2.4.2.md V1, then V2 and V3, as commits A and B (§5.1), with exactly these files:
- A: ui/web/.gitattributes, containing "src/css/*.css -text". After committing, rewrite the three working-tree CSS files from the index (delete them, then git checkout -- ui/web/src/css/). Show that each file's raw sha256 equals its blob.
- B: ui/web/scripts/build.mjs, ui/web/src/css/components.css (byte copy of design/po-2.4.2/src/css/components.css, sha256 d2554380b735af0bcbb528352cc440e22e8561f6208c7bd537f17286e17af0d1), ui/web/test/verification.test.mjs (kit path, previous goldens = design/po-2.4.1, the negative control asserting the 11 board names from §0, and the digest test moved out), and ui/web/test/static.test.mjs (new: the digest test with both assertions, and the V3 footer-markup checks).
Leave ui/web/package.json unchanged; its scripts change in I3.
Run: cd ui/web; npm ci; npm run build; node --test test/static.test.mjs. Then run the full Python suite with the disposable profile, and compare the failure, error and skip identities with the baseline report the Design Director names.
Do not run the browser suites.
```

## Task I3 · V5 WebView2 attach mode: commit C (L3)

```
Expected start: HEAD = commit B, clean tree.
Implement HANDOFF-2.4.2.md V5 as commit C, with exactly these files: ui/web/test/browser-harness.mjs (new), ui/web/test/verification.test.mjs, ui/web/test/live.test.mjs, ui/web/package.json (scripts only: test:static, test:browser, test) and ui/web/README.md (the Windows run).
Keep every assertion and threshold. Move only browser and server lifecycle code into the harness.
Port the verified reference tooling, read-only: C:\Users\o\Desktop\Prompt Optimizer Design\po-2.4.2-review\webview2-harness\.
- cdp-shim.mjs: page reset and reuse, init-script disposal, and the live test's chrome.webview read.
- capture-containment.mjs: prepareCapture, the V5 draft in t7-report.md. It must be applied in both attach and launch modes and must refuse any Playwright version other than 1.61.1.
- Do not copy its evidence or run folders.
Verify:
- node --check on every changed .mjs;
- npm run test:static;
- the launch path, by running npm run test:browser with PO_CHROMIUM set to Microsoft Edge (diagnostic only, not acceptance). Report its results; a failure that also appears in the baseline Edge run is not caused by this change.
- If the Design Director gives you a PO_CDP_ENDPOINT, run npm run test:browser against it and compare with the reference result.
  - Expected (HANDOFF §1.1): every test passes except the designed-surfaces padding assertion.
  - That assertion fails only with the M2-06 pattern: code.i in result-detail-filtered.json.
  - Recapture must be 5/5 byte-identical with GPU raster enabled.
  - Report the engine, mode, raster status and fonts.
```

## Task I4 · V4 footer regression test: commit D (L3)

```
Expected start: HEAD = commit C, clean tree.
Implement HANDOFF-2.4.2.md V4 as commit D, with exactly one file: ui/web/test/footers.test.mjs (new).
Use the shared harness, the existing fixtures settings-providers.json, settings-profiles.json and memory-prefs.json, and the kit pages under design/po-2.4.2 and design/po-2.4.1 as references in the same engine.
Requirements: 153 cases, named errors for missing elements and non-finite values, no skips, and evidence footer-regression.json plus the PNG crops listed in V4.
Verify: node --check, then npm run test:static, then the footer test with PO_CHROMIUM set to Edge (diagnostic only). If the Design Director gives you a PO_CDP_ENDPOINT, run it there and report the per-locale summary.
```

## Task I5 · Browser run against the Design Director's WebView2 host (L2)

```
Expected start: HEAD = commit D (or E), clean tree. The Design Director gives you PO_CDP_ENDPOINT and an evidence folder outside the repository.
Run: cd ui/web; npm run test:static, then npm run test:browser with PO_CDP_ENDPOINT and PO_WEB_EVIDENCE set.
Do not change any file.
Report, per test file and per W-check of HANDOFF-2.4.2.md §4.3:
- pass or fail and the first failing assertion;
- the engine, OS and fonts recorded;
- for a failing padding assertion, every finding in paddingFailures, each classified as M2-06 pattern or other.
```

## Task I6 · V6 documentation and static evidence: commit E (L1)

```
Expected start: HEAD = commit D, clean tree. The Design Director gives you the acceptance results to record.
Implement HANDOFF-2.4.2.md V6 as commit E, with exactly these files: docs/ui-2.4/M2-REPORT.md (a new "2.4.2 update" section at the top; history below it unchanged), docs/ui-2.4/DEVIATIONS.md (M2-05, M2-03-L, M2-01-L and M2-06 as specified), and docs/ui-2.4/evidence/m2-2.4.2/css.json and footer-markup.json (from npm run test:static with PO_WEB_EVIDENCE pointed there).
Write only what the results show. Mark anything not run as NOT RUN, with the reason.
```
