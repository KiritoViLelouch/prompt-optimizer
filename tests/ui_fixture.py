"""Load the production Tk views with isolated state and inert platform/model calls."""

import ctypes
import importlib.util
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


class UIFixture:
    def __init__(self, source=None):
        self.profile = TemporaryDirectory()
        location = Path(self.profile.name)
        self.env = patch.dict(os.environ, {
            **{key: "" for key in os.environ if key.startswith("PROMPT_OPT_")},
            "PROMPT_OPT_CONFIG": str(location / "config.json"),
            "PROMPT_OPT_KEY_FILE": str(location / ".gokey"),
            "PROMPT_OPT_GEMINI_KEY_FILE": str(location / ".gemini_key"),
            "PROMPT_OPT_LOG": str(location / "runs.log"),
            "PROMPT_OPT_STATS": str(location / "model_stats.json"),
            "PROMPT_OPT_STYLE": str(location / "style_profile.md"),
            "PROMPT_OPT_HISTORY": str(location / "history.jsonl"),
            "PROMPT_OPT_CACHE": str(location / "result_cache.json"),
            "PROMPT_OPT_CHIP_IMAGE": str(ROOT / "assets/chip_icon.png"),
            "CODEX_SESSIONS": str(location / "codex"),
            "DSH_SESSIONS": str(location / "dsh"),
        })
        # Remove inherited knobs entirely. The program treats an empty value as
        # an override for some numeric settings.
        self.env.start()
        for key in list(os.environ):
            if key.startswith("PROMPT_OPT_") and not os.environ[key]:
                del os.environ[key]
        app_path = source or ROOT / "src/prompt_optimizer_clipboard.py"
        spec = importlib.util.spec_from_file_location("offline_prompt_optimizer", app_path)
        app = importlib.util.module_from_spec(spec)
        self.network = patch("urllib.request.urlopen", side_effect=AssertionError("Network is disabled"))
        self.network.start()
        with patch.object(ctypes, "WinDLL", side_effect=lambda *_a, **_kw: MagicMock(), create=True), \
                patch.object(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, create=True):
            spec.loader.exec_module(app)
        self.app = app
        # _warmup also uses a raw socket. Replace it before any view callbacks run.
        app._warmup = MagicMock()
        app._make_noactivate = MagicMock()
        app._apply_round_region = MagicMock()
        app._proc_name_of = MagicMock(return_value="fixture-editor.exe")
        app.record_history = MagicMock()
        app._cursor_pos = MagicMock(return_value=(400, 280))
        app._paste = MagicMock()
        app.set_clipboard_text = MagicMock()
        app.benchmark_many = MagicMock(return_value={})

    def close(self):
        self.network.stop()
        self.env.stop()
        self.profile.cleanup()
