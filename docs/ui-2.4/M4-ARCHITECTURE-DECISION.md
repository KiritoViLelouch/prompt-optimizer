# PO 2.4 M4/M5: architecture decision (W1) and the smallest path to a usable redesigned desktop UI

**Decided by:** the Design Director (Claude), 2026-12-11, under the owner's directive to resolve W1/W2 by engineering judgment. **Status: DECIDED.** It can be reversed by the owner. The decision rule is the work order, `design/po-2.4/handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md`, §3.3–§3.6 and §13.

## Decision

**W1: a C#/.NET 10 native shell (`PromptOptimizer.Shell.exe`) hosting WebView2 through composition (`CoreWebView2CompositionController`).** It talks to the existing Python process over a named pipe, using the M3 contract 1.0.0 (JSON-RPC 2.0, NDJSON).

**Desktop glass (HostBackdropBrush) is split out as M4-G.** Until M4-G passes, the Glass theme fails closed to the kit's solid, transparency-off tokens (rule D3). It never fakes glass.

## Why W1, and why not W2

| Question | M1 evidence (`spikes/M1-TIER-A-REPORT.md` on `spike/po-2.4-m1`) | Consequence |
|---|---|---|
| Can the UI run in WebView2 within budget? | S5 **PASS** with a warm pool. Stable WebView2 reference: 0.000 % between runs. The M2 suite passes in WebView2 158 (`M2-REPORT.md`, 2.4.2 section). | The web UI is viable in both W1 and W2. |
| Can PO surfaces avoid stealing focus? (This is a hard requirement for Replace.) | HWND hosting (W2) **cannot** use the subclass fallback: WebView2's input windows belong to its own processes. Composition hosting forwards input with `SendMouseInput` and lets the top-level window answer `WM_MOUSEACTIVATE` with `MA_NOACTIVATE`. | Only W1 has a credible no-activate path. W2's focus story is the weakest link. |
| Can W2 deliver glass? | DWM system backdrops are documented to fall back to a solid colour while a window is **inactive**. PO surfaces are never activated, by design. The R3 capture showed DWM frame parts only. | W2 would most likely give no glass at all, with rectangular 8 px corners. Its one advantage, staying in PySide6, doesn't outweigh the focus risk. |
| Is W1 buildable here? | The spike already builds a WinForms + DirectComposition WebView2 host offline (.NET SDK 10.0.405, `Microsoft.Web.WebView2`, `Microsoft.Windows.CsWin32`, packages in `spikes/.nuget/packages`). | No new dependency is needed except for glass (M4-G). |

W2 stays the documented fallback only if M4's own focus test fails.

## Smallest safe path

| Step | Scope | Exit evidence | The normal app changes? |
|---|---|---|---|
| **M4.0 Shell skeleton** | `shell/PromptOptimizer.Shell` (.NET 10, offline restore). One composition-hosted surface window with `WS_EX_NOACTIVATE \| WS_EX_TOOLWINDOW \| WS_EX_TOPMOST`, `MA_NOACTIVATE`, Per-Monitor-v2, and the T2 switches. It loads `ui/web/dist` from disk via a virtual host. The named-pipe JSON-RPC handshake checks `contract_version` 1.0.0 and fails closed. Solid materials only. | Builds with 0 warnings. A shell self-test (no OS input injection) covers the handshake, a version mismatch failing closed, the window styles, the `WM_MOUSEACTIVATE` reply sent by its own messages, DPI awareness, and a clean exit. | No |
| **M4.1 Python transport** | A new `src/ui/web_shell.py` starts the shell, connects the pipe, and drives the M3 codec. The contract and `web_runtime.py` semantics stay unchanged. Crash, timeout or mismatch → the caller falls back to Qt. | Python tests against the real shell, including fallback tests. No new identity in the full suite. | No |
| **M4.2 Budgets and focus** | Warm pool of 1. S5 budgets re-measured through the real shell. Focus check against a shell-owned Win32 edit window (foreground and selection unchanged after programmatic show and own-message activation). | Latency and memory JSON within §3.5. The owner's 5-minute manual click check in Notepad and VS Code (S3/S4; OS input injection stays forbidden for agents). | No |
| **M5.1 Toast behind `ui_backend`** | Config key `ui_backend`, default `"qt"`. `"web"` is opt-in. The outcome toast is shown by the shell. Any shell failure → Qt toast. | Toast T2 in the shell. Functional tests for all 5 outcomes. No Ctrl+V repeats. | **Yes, opt-in:** with `ui_backend="web"` the owner sees the redesigned toast. |
| M5.2… | The work-order order: gate → result (B25 states) → capsule menu → tab/capsule → review → settings → memory → onboarding. | Per surface: T2 and functional tests. | Each surface becomes usable opt-in. |
| M4-G | HostBackdropBrush glass. Needs the owner to approve `Microsoft.Windows.SDK.NET.Ref`, plus a saturation approach. | The S2 criteria through faithful capture. | Glass theme becomes real glass. |
| M6–M8 | T3 visual, native functional acceptance, then release readiness. **Owner approval to switch the default.** | As in the work order. | The default switches only at M8. |

**Kept unchanged throughout:**
- the Python core, Replace, Dot-first, AOI, the M3 contract;
- Qt as the default and as the fallback;
- Windows as the only target platform.

The shell never reads or writes the clipboard or the user's text.

## Verification limits

Agents may not inject OS-level keyboard or mouse input, or interact with other applications. So:
- real-click focus (S3), click-through (S4) and multi-monitor DPI (S6) are verified by short owner procedures;
- or they are verified by shell-owned windows and messages, with that limitation stated.

T2 remains NOT RUN until its §6 tooling exists.
