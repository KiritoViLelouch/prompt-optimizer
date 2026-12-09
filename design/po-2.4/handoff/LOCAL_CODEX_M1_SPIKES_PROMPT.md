# Local Codex (Windows): M1 spike prompt (paste as-is)

```
Work on this Windows 11 machine. Make a fresh clone of KiritoViLelouch/prompt-optimizer in a new folder and create branch spike/po-2.4-m1 from origin/design/po-2.4-kit. Do NOT use or modify the existing checkout at default-workspace/prompt-optimizer, the installed app, or any process you did not start.

Read design/po-2.4/handoff/CODEX_CLOUD_UI_IMPLEMENTATION.md §3 (architecture) and §9.4 (T3). Build throwaway spikes S1–S6 from §3.6 in spikes/ (C#/.NET 10, WebView2 CompositionController, Windows.UI.Composition HostBackdropBrush):
- S1 engine parity: the System board in WebView2 at 2× vs design/po-2.4/renders/batch2/B2-19-system-glass.png, compared with design/po-2.4/handoff/tools/visual_diff.py. Run --selftest first.
- S2 real glass with a 16 px rounded clip, over a fixed wallpaper and code editor, at 100/150/175 %; also transparency off.
- S3 no focus steal: 50 hover/click/scroll runs each over Notepad, a Chrome textarea and VS Code holding a selection. Record foreground window, focused control and selection before and after.
- S4 click-through shadow margins.
- S5 click to capsule P95 (20 or more samples), and memory cold vs warm (private working set of the whole process tree).
- S6 Per-Monitor-v2 at 100 % and 175 %, mixed DPI.

Rules:
- Disposable test data only. No model or network calls. Never print or log clipboard contents, and restore the clipboard after a run.
- Run one instance at a time.
- Do not push anything except spike/po-2.4-m1, and do not merge.

Deliver qa/ui-2.4/M1/SPIKE_REPORT.md with pass/fail against each §3.6 criterion, screenshots, diff images, numbers, versions (Windows, WebView2, .NET) and NOT RUN items with reasons. Make no recommendation beyond the facts; the Design Director decides W1 or W2.
```
