# PO 2.4 bridge contract

Version `1.0.0` is the first shell-agnostic contract. Every JSON-RPC envelope carries `contract_version`. The Python codec reads UTF-8 NDJSON incrementally and validates both command and event directions. A malformed frame, duplicate field, unknown contract version or invalid message fails closed. The receiving runtime adds context checks for current surface IDs and permitted actions.

The checked-in schemas define the view models, intents, commands, events and envelopes. Run `python ui/contract/generate.py` from the repository root after editing a schema. This updates Python TypedDicts and the TypeScript declarations. Use `--check` to verify that both are current.

Install `ui/contract/requirements.txt` into the Python test environment alongside `requirements-qt.txt`. Run `QT_QPA_PLATFORM=offscreen PYTHONUTF8=1 python -m unittest discover -s tests -p "test_web_runtime.py"` from the repository root. The tests use disposable profiles, the in-memory fake shell, and doubles for external services and Win32. Provider keys may enter through write-only save or test intents. They never occur in view models or diagnostic errors.

The adapter is test-only. Windows transport, handshake, shell startup and restart, native focus and placement, DPI handling, desktop material, WebView2 pooling and C# wait for the M1 architecture decision.
