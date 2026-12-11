# Prompt Optimizer web UI

From this directory, run `npm ci` and `npm run build` with Node 20 or newer. The build generates ES modules and Storybook pages from the frozen 2.4 kit. The standalone page bundle is in `dist/`. The application keeps using Qt. The bundle takes view models and emits intents through the WebView message API.

## Running the tests on Windows

WebView2 is the acceptance engine. PO is a Windows desktop application; Linux and macOS are not target platforms.

1. `npm ci`
2. `npm run test:static` — the digest gate. A CSS digest mismatch stops everything, and no browser starts.
3. Acceptance reaches the existing browser with `npm run test:browser` and `PO_CDP_ENDPOINT=http://127.0.0.1:<port>` set to the local WebView2 host's DevTools endpoint. The harness attaches with `chromium.connectOverCDP` and reuses the host's single page, so the two browser files run serially (`--test-concurrency=1`).
   - Requirements: the WebView2 Runtime, the T2 rendering switches `--hide-scrollbars --force-color-profile=srgb`, and **GPU rasterization enabled** (`SystemInfo.getInfo` → `featureStatus.rasterization` starts with `enabled`). A software-raster host is refused.
   - Set `PO_WEB_EVIDENCE` to a directory to capture JSON reports and PNG evidence. Every report records the mode, `browser.version()`, `process.platform`, `os.release()`, the raster mode and the GL renderer.
   - `PO_EXPECT_ENGINE` is optional. When set, a different `browser.version()` stops the run.
4. `PO_CHROMIUM` (for example `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`) starts a launched browser with `PO_CDP_ENDPOINT` unset. **This is debugging only, not acceptance.**
5. `PO_CAPTURE_CONTAINMENT=0` disables the screenshot containment shim. Diagnosis only; the recapture check then reflects the stock capture path.

`npm test` chains the static gate and the browser files, serial execution included.

The golden parity and overflow tests enforce both original acceptance limits. The currently observed deviations are recorded in [DEVIATIONS.md](../../docs/ui-2.4/DEVIATIONS.md).

To see the generated Storybook, serve the repository root over HTTP and open `/ui/web/storybook/screens/optimize.html?view=system&theme=glass`. The generated Storybook loads the same builder modules as the standalone bundle. The artboard stylesheet stays in Storybook.
