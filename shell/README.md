# Prompt Optimizer native shell (M4.0)

`shell/PromptOptimizer.Shell` is the M4.0 skeleton of the C#/.NET 10 desktop shell decided in
`docs/ui-2.4/M4-ARCHITECTURE-DECISION.md`. It hosts the existing `ui/web/dist` page in WebView2 through a
DirectComposition visual (`CoreWebView2CompositionController`), and talks to the Python process over the
M3 contract 1.0.0 named pipe (JSON-RPC 2.0, UTF-8 NDJSON).

M4.0 is intentionally narrow:

- one hidden, never-activated surface window
  (`WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST`, `MA_NOACTIVATE`, Per-Monitor-v2);
- one named-pipe server (`\\.\pipe\<name>`, current user SID only, duplex, byte mode, one instance);
- `shell.ready`, then the five commands `surface.show`, `surface.update`, `surface.hide`, `theme.set`,
  `locale.set`, forwarded to the page; `intent` envelopes come back on the pipe;
- `surface.closed` is sent for `surface.hide` using exactly the `Params_surface_closed` schema (`id` only);
- any malformed frame, wrong `jsonrpc`, wrong `contract_version`, or unknown command writes one
  `-32600` error envelope, closes the pipe, disposes WebView2 and exits with code 3;
- the page is loaded only from `https://po-shell.invalid`; other navigations and all other network
  requests are blocked;
- solid materials only. Glass is **not** implemented (rule D3: M4-G fails closed);
- no clipboard access, no OS keyboard/mouse injection, no window activation.

## Build

From the repository root (SDK 10.0.405, packages already present in the configured NuGet package folder):

```sh
dotnet build shell/PromptOptimizer.Shell -c Release
```

The build must be offline and warning-free (`TreatWarningsAsErrors`). Output:

```
shell/artifacts/bin/PromptOptimizer.Shell/release/PromptOptimizer.Shell.exe
```

## Run

```sh
shell/artifacts/bin/PromptOptimizer.Shell/release/PromptOptimizer.Shell.exe \
  --pipe <name> --web-root ui/web/dist [--user-data <dir>] [--parent-pid <pid>]
```

The shell is the pipe server. Build the web page first if `ui/web/dist` is missing:

```sh
cd ui/web && npm.cmd run build
```

## Self-test

```sh
shell/artifacts/bin/PromptOptimizer.Shell/release/PromptOptimizer.Shell.exe \
  --self-test .oc/evidence/m40/self-test.json \
  --web-root ui/web/dist --user-data .oc/tmp/m40/wv2
```

The self-test runs in one process, puts the surface off-screen at `-32000,-32000`, starts the real pipe
server on a random name and connects to it in-process. It does not inject OS input and does not touch
other applications. It checks DPI awareness, the extended styles, `WM_MOUSEACTIVATE`, foreground
stability, `shell.ready`, the toast fixture rendering, a page intent reaching the pipe, blocked external
navigation/requests, a `9.9.9` contract mismatch failing closed, and that the WebView2 browser process
has exited. Exit code 0 only when all checks pass.

## Not done yet (later milestones)

- **M4.1 Python transport**: no Python process starts this shell yet and no `src/ui/web_shell.py` exists.
- **M4.2 budgets and focus**: warm pool, latency/memory budgets, and the real-app focus procedure are not
  implemented or measured here.
- **M4-G glass**: `HostBackdropBrush` is absent. The Glass theme must continue to fail closed to the
  kit's solid, transparency-off tokens; the shell never fakes glass.
- Only the toast/surface skeleton is wired; per-surface lifetime, tooltips, focus-change events,
  `display.changed`, and multi-monitor placement refinements beyond the M4.0 baseline are M4.2/M5.
