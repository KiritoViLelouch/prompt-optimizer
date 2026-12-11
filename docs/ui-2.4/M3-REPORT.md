# PO 2.4 M3 · Typed bridge and adapter

Branch `feat/po-2.4-ui`. Baseline `538fb35a9250a399ff38c883ec41fd660fbec20c`. M2 commits `d61c8a6`, `59b492f` and `ef8656e`. The M3 implementation SHA is the commit containing this report.

## Delivered

- Contract **1.0.0**. Closed JSON schemas, generated Python and TypeScript models, bidirectional validation, incremental JSON-RPC 2.0 / NDJSON, and an in-memory shell.
- A test-only adapter consumes the core event tuples, tracks surface identity and state in Python, and routes validated intents to existing core operations. Replace runs through `_apply_choice`. The application continues to start Qt or its existing fallback.
- On connection loss or invalid protocol input, the test adapter rejects subsequent intents. The adapter tests verify that a valid operation never automatically repeats a paste.

| Core outcome | Web toast |
|---|---|
| `verified` | `verified` |
| `not_replaced` | `notreplaced` |
| `unconfirmed` | `unconfirmed` |
| `copy_only` | `copyonly` |
| `paste_error` | `failed` |

The core's copied flag passes through as a boolean. Only verified results can carry an Undo token.

## Evidence

- **PASS**, 21 targeted tests for schema and codec behavior, Replace order, actual core outcomes, verified copying, validator lifecycle, stale requests, gate admission, Dot-first yielding, AOI outcome and consent, Reopen expiry, History outcome rules, profile and style preferences, provider key handling, language switching and connection failure. All model and Windows interactions used test doubles. [Targeted log](/workspace/scratch/po24-evidence/m3-targeted.log)
- **Unchanged failure set**, full Linux suite ran 304 tests with the same 2 failures, 2 AOI discovery errors and 10 skips as the untouched 283-test run. The 21 additional tests passed. [Untouched Linux log](/workspace/scratch/po24-evidence/baseline-linux.log) · [M3 full log](/workspace/scratch/po24-evidence/m3-linux.log)
- **Documented Windows comparison**, 331 tests, 3 failures and 7 errors. Linux produces a different baseline because the AOI modules require `ctypes.WinDLL` and two baseline tests fail under Linux. M3 introduces no additional failure identity on Linux.
- **Frozen kit**, 286 manifest entries verified. Git checks confirm the design and protected Qt, Tk, Replace, Dot-first and AOI paths are unchanged.

## Deviations and open items

- The approved safeguard exception preserves a late recovery-preparation failure as `paste_error` → `failed`, with zero Ctrl+V presses and AOI `error`. [Deviation log](DEVIATIONS.md)
- The existing candidate error event carries a code. Retry-After and provider-specific details need core metadata before the live web rollout. The rate-limited adapter state does not issue a retry without that timing information.
- Prediction and generic notices, plus cloud learning with verified data, remain on the existing fallback path. Native implementation and the M5 wiring for the full Settings, History and onboarding interfaces remain open. The lost-paste issue remains open.
- M1 owns real transport and handshake, process startup and restart, focus and window placement, DPI, W1/W2 material rendering, the WebView2 pool and warm-up, and C#.

## NOT RUN

- Windows T2/T3, real focus, physical paste, real display geometry and native shortcut registration. They require the Windows acceptance environment.
- Real provider requests and native shell startup. M3 uses a fake shell and offline test fixtures.
