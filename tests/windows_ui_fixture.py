"""Launch the native Windows app with synthetic responses and an isolated profile."""

from argparse import ArgumentParser
from functools import wraps
import json
import os
from pathlib import Path
import sys
from tempfile import mkdtemp
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
COUNTER_FILE = "fixture-calls.json"


class CallCounter:
    """Count generation-related calls and publish the counts only.

    The published file and console line never contain arguments or results, so prompt text,
    clipboard content and window titles cannot reach them.
    """

    NAMES = ("sessions", "generate", "cache_get")

    def __init__(self, path, echo=print):
        self.path = Path(path)
        self.echo = echo
        self.counts = dict.fromkeys(self.NAMES, 0)
        self.lock = threading.Lock()
        with self.lock:
            self.publish()

    def bump(self, name):
        with self.lock:
            self.counts[name] += 1
            self.publish()

    def publish(self):
        values = {name: int(self.counts[name]) for name in self.NAMES}
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps(values), encoding="utf-8")
        os.replace(temporary, self.path)
        self.echo("[fixture] " + " ".join(f"{name}={value}" for name, value in values.items()))

    def wrap(self, name, function):
        @wraps(function)
        def counted(*args, **kwargs):
            self.bump(name)
            return function(*args, **kwargs)
        return counted


def install_call_counter(app, path, echo=print):
    """Wrap the module attributes every caller resolves at call time; calls pass through unchanged."""
    counter = CallCounter(path, echo)
    app.new_enhancement_session = counter.wrap("sessions", app.new_enhancement_session)
    app._call_model_stream = counter.wrap("generate", app._call_model_stream)
    app._call_model = counter.wrap("generate", app._call_model)
    app.cache_get = counter.wrap("cache_get", app.cache_get)
    return counter


def build_parser():
    parser = ArgumentParser()
    parser.add_argument("--profile", type=Path, help="Reuse a disposable profile created by this fixture")
    parser.add_argument("--ui", choices=("qt", "tk"), default="qt", help="Select a native frontend explicitly")
    parser.add_argument(
        "--no-global-input", action="store_true",
        help="Open the isolated frontend without registering hotkeys or installing a mouse hook",
    )
    parser.add_argument("--undo-check", action="store_true",
                        help="Register Ctrl+Shift+Alt+F9 for the disposable Win32 undo editor")
    parser.add_argument("--reopen-seconds", type=float, metavar="N",
                        help="Keep the last result for N seconds instead of 600, to test expiry")
    return parser


def main():
    if sys.platform != "win32":
        raise SystemExit("Run the native fixture in a Windows desktop session.")
    parser = build_parser()
    args = parser.parse_args()
    if args.reopen_seconds is not None and args.reopen_seconds <= 0:
        parser.error("--reopen-seconds must be positive")
    if args.undo_check and (args.no_global_input or args.ui != "qt"):
        parser.error("--undo-check requires Qt with global input")
    if args.profile:
        location = args.profile.resolve()
        if not (location / ".prompt-optimizer-ui-fixture").is_file():
            raise SystemExit("Choose a disposable profile created by the fixture.")
    else:
        location = Path(mkdtemp(prefix="prompt-optimizer-ui-fixture-"))
        (location / ".prompt-optimizer-ui-fixture").touch()

    # Use the program's supported path overrides and eliminate inherited overrides.
    for key in list(os.environ):
        if key.startswith("PROMPT_OPT_"):
            del os.environ[key]
    os.environ.update({
        "PROMPT_OPT_UI": args.ui,
        "PROMPT_OPT_CONFIG": str(location / "config.json"),
        "PROMPT_OPT_STATS": str(location / "stats.json"),
        "PROMPT_OPT_HISTORY": str(location / "history.jsonl"),
        "PROMPT_OPT_CACHE": str(location / "cache.json"),
        "PROMPT_OPT_LOG": str(location / "runs.log"),
        "PROMPT_OPT_STYLE": str(location / "style.md"),
        "PROMPT_OPT_KEY_FILE": str(location / ".unused-go-key"),
        "PROMPT_OPT_GEMINI_KEY_FILE": str(location / ".unused-gemini-key"),
        "CODEX_SESSIONS": str(location / "codex"),
        "DSH_SESSIONS": str(location / "dsh"),
    })
    sys.path.insert(0, str(ROOT / "src"))
    import prompt_optimizer_clipboard as app
    from model_client import ModelError, Result, Usage

    def blocked_network(*_args, **_kwargs):
        raise AssertionError("Network is disabled for the native fixture")

    app._model_client.open_request = blocked_network

    def stream(system_prompt, _draft, *, on_delta=None, **_options):
        time.sleep(0.15)
        if "Action-first:" in system_prompt:
            raise ModelError("timeout")
        if "Cautious:" in system_prompt:
            raise ModelError("provider_error")
        first = "Review the sample release notes and describe their main changes. "
        if on_delta:
            on_delta(first)
        time.sleep(0.4)
        next_text = "Include a concise summary and identify any ambiguous wording."
        if on_delta:
            on_delta(next_text)
        return Result(first + next_text, Usage(), 0, None, 0.55, 0)

    app._warmup = lambda: None
    app._call_model_stream = stream
    app._call_model = lambda *_args, **_options: "Review the fictional release notes."
    counter = install_call_counter(app, location / COUNTER_FILE, lambda line: print(line, flush=True))
    if args.reopen_seconds is not None:
        app.REOPEN_SECONDS = args.reopen_seconds
        print(f"Last result is kept for {args.reopen_seconds:g} s (fixture only).", flush=True)
    if args.undo_check:
        app.VK_P = 0x78  # F9, separate from the usual optimization shortcut.
        app.start_mouse_hook = lambda: False
        app._register_input = lambda: bool(app.user32.RegisterHotKey(None, app.HOTKEY_ID, app.MODS, app.VK_P))
        print("Undo fixture uses Ctrl+Shift+Alt+F9. Use a disposable Windows Edit control.", flush=True)
    if args.no_global_input:
        app._register_input = lambda: True
        app.start_mouse_hook = lambda: False
        app._release_input = lambda: app.log("stopped")
        print("Global hotkeys and mouse hook are bypassed. Use the capsule to trigger optimization.", flush=True)
    print(f"Native UI fixture profile: {location}", flush=True)
    print(f"Native UI fixture call counts: {counter.path}", flush=True)
    print("Synthetic output. Use a disposable editor to exercise clipboard and paste.", flush=True)
    return app.main()


if __name__ == "__main__":
    raise SystemExit(main())
