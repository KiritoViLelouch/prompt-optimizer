"""Run the Dot-first QA build with isolated state, synthetic models and no networking."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parent
MARKER = ".dot-first-qa"
FILES = {
    "PROMPT_OPT_CONFIG": "config.json",
    "PROMPT_OPT_PROFILES": "prompt_profiles.json",
    "PROMPT_OPT_STYLE": "style_profile.md",
    "PROMPT_OPT_AOI": "aoi.db",
    "PROMPT_OPT_LOG": "runs.log",
    "PROMPT_OPT_STATS": "model_stats.json",
    "PROMPT_OPT_HISTORY": "history.jsonl",
    "PROMPT_OPT_CACHE": "result_cache.json",
    "PROMPT_OPT_KEY_FILE": "unused-opencode-key",
    "PROMPT_OPT_GEMINI_KEY_FILE": "unused-gemini-key",
    "CODEX_SESSIONS": "mock-codex-sessions",
    "DSH_SESSIONS": "mock-dsh-sessions",
}


def prepare(requested):
    profile = requested or Path(tempfile.mkdtemp(prefix="prompt-optimizer-dot-first-"))
    if not profile.is_absolute():
        raise SystemExit("Use an absolute QA profile path.")
    profile = profile.resolve()
    production = (Path.home() / ".prompt-optimizer").resolve()
    if profile == production or profile in production.parents or production in profile.parents:
        raise SystemExit("Choose a separate QA profile outside the production directory.")
    profile.mkdir(parents=True, exist_ok=True)
    paths = {key: profile / entry for key, entry in FILES.items()}
    marker = profile / MARKER
    for path in (*profile.iterdir(), *paths.values()):
        if path.resolve() != path:
            raise SystemExit(f"Redirected QA path refused: {path}")
    if not marker.is_file():
        if any(profile.iterdir()):
            raise SystemExit("The QA profile must be empty or already marked by this launcher.")
        marker.touch(exist_ok=False)
    for key in tuple(os.environ):
        if key.startswith("PROMPT_OPT_"):
            del os.environ[key]
    os.environ.update({key: str(path) for key, path in paths.items()})
    os.environ["PROMPT_OPT_UI"] = "qt"
    os.environ["TMP"] = os.environ["TEMP"] = str(profile)
    tempfile.tempdir = str(profile)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "tests"))
    return profile, paths


def block_network(event, _arguments):
    if event in {"socket.connect", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo", "socket.gethostbyname"}:
        raise OSError("Network is disabled in isolated Dot-first QA.")


class MemoryCredentials:
    def __init__(self, _path):
        self.keys = {}

    def read(self, provider):
        return self.keys.get(provider)

    def write(self, provider, value):
        self.keys[provider] = value


def install_mock(core):
    from model_client import ModelError, Result, Usage

    from ui_fixture import SAMPLE

    def generate(model, task, system, message, *, depth="quick", on_delta=None, cancelled=None, **_):
        concise, detailed = SAMPLE[core.UI_LANGUAGE][1:]
        text = f"[Mock] {detailed if depth == 'deep' else concise}"
        start = time.monotonic()
        for part in (text[:len(text)//2], text[len(text)//2:]):
            if cancelled and cancelled():
                raise ModelError("cancelled")
            if on_delta:
                on_delta(part)
            time.sleep(.18)
        return Result(text, Usage(), 0, 0, time.monotonic()-start, 1)

    def blocked(*_args, **_kwargs):
        raise ModelError("connection_failed")

    # Require synthetic output for all model routes. Even explicit provider probes
    # and AOI authorization in QA cannot enable outbound requests.
    core._model_client.generate = generate
    core._model_client.connection = blocked
    core._model_client.open_request = blocked
    core.aoi_memory.provider = blocked
    def block_semantic(**_options):
        raise ValueError("AOI cloud is disabled in isolated QA")

    core.aoi_memory.authorize_semantic = block_semantic


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("env", "capture", "run"))
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--no-global-input", action="store_true")
    parser.add_argument("--mock-error", action="store_true", help="Return a synthetic timeout during optimization.")
    args = parser.parse_args()
    profile, paths = prepare(args.profile)

    sha = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    dirty = bool(subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain"], text=True).strip())
    print(f"HEAD {sha} ({'dirty' if dirty else 'clean'})\nPython {sys.executable}\nSource {ROOT / 'src'}")
    print(f"Profile {profile}\nCredentials in memory only\nModel Mock\nNetwork blocked in capture/run\nAOI cloud disabled")
    for key, path in paths.items():
        print(f"{key} {path}")
    print(f"Temporary files {profile}", flush=True)
    if args.mode == "env":
        return 0
    if args.mode == "run" and sys.platform != "win32":
        parser.error("Live QA requires a native Windows desktop. Use capture for real widget rendering elsewhere.")
    if args.mode == "run" and os.environ.get("QT_QPA_PLATFORM", "windows").split(":")[0] != "windows":
        parser.error("Live QA requires the Windows Qt plugin. Unset QT_QPA_PLATFORM first.")
    sys.addaudithook(block_network)
    if args.mode == "capture":
        from capture_dot_first import capture

        out = (args.output or profile / "captures").resolve()
        production = (Path.home() / ".prompt-optimizer").resolve()
        if out == production or production in out.parents:
            parser.error("Choose a capture directory outside the production profile.")
        print(f"Captures {out}", flush=True)
        capture(out, sha=sha, dirty=dirty)
        return 0

    config = paths["PROMPT_OPT_CONFIG"]
    if not config.exists():
        with config.open("x", encoding="utf-8") as stream:
            json.dump({"scenario": "writing", "overlay_mode": "adjust", "candidates": 3,
                       "theme": "dark", "history_enabled": True, "cache_enabled": False}, stream)
    import provider_credentials

    windows_credentials = provider_credentials.WindowsCredentials
    provider_credentials.WindowsCredentials = MemoryCredentials
    try:
        import prompt_optimizer_clipboard as core
    finally:
        provider_credentials.WindowsCredentials = windows_credentials
    install_mock(core)
    if args.mock_error:
        from model_client import ModelError

        def mock_error(*_args, **_kwargs):
            raise ModelError("timeout")
        core._model_client.generate = mock_error
    if args.no_global_input:
        core._register_input = lambda: True
        core.start_mouse_hook = lambda: False
    mode = "disabled" if args.no_global_input else "enabled"
    print(f"Global input {mode}. Press Ctrl+C in this console to quit.", flush=True)
    from ui.qt.runtime import run
    code = run(core)
    if code:
        print("QA startup failed. Check runs.log. If the production shortcut is registered, "
              "exit production manually or use --no-global-input.", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
