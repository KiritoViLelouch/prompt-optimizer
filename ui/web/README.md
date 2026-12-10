# Prompt Optimizer web UI

From this directory, run `npm ci` and `npm run build` with Node 20 or newer. The build generates ES modules and Storybook pages from the frozen 2.4 kit. The standalone page bundle is in `dist/`. The application keeps using Qt. The bundle takes view models and emits intents through the WebView message API.

Run `npm test` with Chromium installed. Set `PO_CHROMIUM` to its executable if it differs from `/usr/bin/chromium`. Set `PO_WEB_EVIDENCE` to an output directory to capture JSON reports and Linux screenshots. The golden parity and overflow tests enforce both original acceptance limits. The currently observed deviations are recorded in [DEVIATIONS.md](../../docs/ui-2.4/DEVIATIONS.md).

To see the generated Storybook, serve the repository root over HTTP and open `/ui/web/storybook/screens/optimize.html?view=system&theme=glass`. The generated Storybook loads the same builder modules as the standalone bundle. The artboard stylesheet stays in Storybook.
