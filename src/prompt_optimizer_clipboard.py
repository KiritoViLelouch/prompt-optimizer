#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Grammarly-style global prompt optimizer.

Workflow in any app (dsh / Codex / browser / terminal):
  1. type a draft prompt
  2. select it (Ctrl+A in an empty-ish composer, or select the draft text)
  3. press the hotkey (default: Ctrl+Shift+Alt+P)
  4. the selected text is optimized through the local Magpie OpenAI-compatible
     gateway and the result replaces the selection via Ctrl+V.

Design notes:
  - Uses Win32 RegisterHotKey through ctypes: no third-party packages needed.
  - Uses Win32 clipboard through ctypes: no pyperclip dependency.
  - Sends Ctrl+C / Ctrl+V with keybd_event through ctypes.
  - Keeps a tiny GUI hidden; hotkey works globally.
  - Short prompts are left unchanged (only whitespace/obvious noise is cleaned).
"""
import ctypes
from ctypes import wintypes
import json
import hashlib
import os
import queue
import sys
import threading
import time
import urllib.request
import urllib.error
from datetime import datetime

from ui_tokens import CAPSULE_SIZE, SPACE, palette
from ui_strings import ANGLE_KEYS, DETAIL_KEYS, resolve_language, translate


def _load_tk():
    """Import the rollback presentation only when it is selected."""
    global tk, Capsule, ScrollPane, button, card, flow_buttons, heading
    global px, section, status_style, toolbar_rule, ui_scale
    import tkinter as tk
    from ui_design import (
        Capsule, ScrollPane, button, card, flow_buttons, heading, px,
        section, status_style, toolbar_rule, ui_scale,
    )


# UI Automation is optional: without it the in-box chip cannot track the caret.
try:
    import uiautomation as auto
    UIA_OK = True
except Exception:
    auto = None
    UIA_OK = False

# ---------------- configuration ----------------
# Edit ~/.prompt-optimizer/config.json to switch model/gateway without touching code.
# Environment variables still override the config file.
CONFIG_PATH = os.environ.get("PROMPT_OPT_CONFIG", os.path.join(os.path.expanduser("~"), ".prompt-optimizer", "config.json"))
_cfg = {}
try:
    with open(CONFIG_PATH, "r", encoding="utf-8") as _f:
        _cfg = json.load(_f) or {}
except Exception:
    pass

GATEWAY_URL = os.environ.get("PROMPT_OPT_GATEWAY", _cfg.get("gateway", "https://opencode.ai/inference/go/openai/v1/chat/completions"))
MODEL = os.environ.get("PROMPT_OPT_MODEL", _cfg.get("model", "gpt-6-luna"))
# The key is never written to logs.
KEY_FILE = os.environ.get("PROMPT_OPT_KEY_FILE", os.path.join(os.path.expanduser("~"), ".prompt-optimizer", ".gokey"))
API_KEY = os.environ.get("PROMPT_OPT_API_KEY", _cfg.get("api_key", ""))
if not API_KEY:
    try:
        with open(KEY_FILE, "r", encoding="utf-8") as _kf:
            API_KEY = _kf.read().strip()
    except Exception:
        API_KEY = ""
SESSION_ID = os.environ.get("PROMPT_OPT_SESSION", _cfg.get("session", "prompt-optimizer"))

# ---------------- providers ----------------
# Two backends, both speaking the OpenAI chat-completions shape, so the request code is
# identical and only the URL, credentials and per-model extras differ.
GEMINI_KEY_FILE = os.environ.get(
    "PROMPT_OPT_GEMINI_KEY_FILE",
    os.path.join(os.path.expanduser("~"), ".prompt-optimizer", ".gemini_key"))
GEMINI_KEY = os.environ.get("PROMPT_OPT_GEMINI_KEY", _cfg.get("gemini_api_key", ""))
if not GEMINI_KEY:
    try:
        with open(GEMINI_KEY_FILE, "r", encoding="utf-8") as _gf:
            GEMINI_KEY = _gf.read().strip()
    except Exception:
        GEMINI_KEY = ""
GEMINI_URL = os.environ.get(
    "PROMPT_OPT_GEMINI_URL",
    _cfg.get("gemini_gateway",
             "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"))

# The models kept on purpose. Everything else was removed: the OpenCode catalogue had 33
# entries and the Gemini project 36, most of which were retired, audio-only, or never used.
# Each entry records what was measured on this machine, not a guess.
CURATED_MODELS = [
    {"name": "gpt-6-luna", "provider": "opencode", "slot": "默认",
     "tier": "快", "note": "4.2s · 质量2/9 · 最快，无缓存"},
    {"name": "deepseek-v4.1-flash", "provider": "opencode", "slot": "中文",
     "tier": "中", "note": "14.3s · 质量6/9 · 缓存命中95%"},
    {"name": "glm-5.3-flash", "provider": "opencode", "slot": "轻量",
     "tier": "中", "note": "9.8s · 质量7/9 · 轻量里最好"},
    {"name": "gemini-3.1-flash-lite", "provider": "gemini", "slot": "省",
     "tier": "快", "note": "2.3s · 质量5-6/9 · 单价最低", "effort": "none"},
    {"name": "gemini-3.5-flash-lite", "provider": "gemini", "slot": "最快",
     "tier": "快", "note": "1.6s · 质量1-5/9 · 风格不稳", "effort": None},
    {"name": "gemini-3.8-flash", "provider": "gemini", "slot": "均衡",
     "tier": "中", "note": "5.8s · 质量7/9", "effort": "none"},
]

_CURATED_NAMES = [c["name"] for c in CURATED_MODELS]
_CURATED_BY_NAME = {c["name"]: c for c in CURATED_MODELS}


def model_route(name: str) -> dict:
    """Resolve a model name to its endpoint, credential and per-model extras."""
    meta = _CURATED_BY_NAME.get(name)
    provider = (meta or {}).get("provider")
    if not provider:
        # unknown name: assume the default provider so a hand-edited config still works
        provider = "gemini" if name.startswith("gemini") or name.startswith("gemma") else "opencode"
    if provider == "gemini":
        return {"url": GEMINI_URL, "key": GEMINI_KEY, "provider": "gemini",
                "effort": (meta or {}).get("effort"),
                # Gemini 3.x spends tokens thinking; a small budget truncates the answer.
                "max_tokens_floor": 2500}
    return {"url": GATEWAY_URL, "key": API_KEY, "provider": "opencode",
            "effort": None, "max_tokens_floor": 0}



def save_config(updates: dict) -> bool:
    """Merge keys into config.json and keep the in-memory copy in sync.

    Writes atomically (temp file + replace) so a crash mid-write cannot leave a
    truncated config that fails to load on next start.
    """
    global _cfg
    try:
        merged = dict(_cfg)
        merged.update(updates)
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, CONFIG_PATH)
        _cfg = merged
        return True
    except Exception as e:
        log(f"save_config failed: {type(e).__name__}: {e}")
        return False


def set_model(name: str) -> bool:
    """Switch the model for every subsequent request and persist the choice."""
    global MODEL
    if not name:
        return False
    MODEL = name
    ok = save_config({"model": name})
    log(f"model switched -> {name} (persisted={ok})")
    return ok


def get_model() -> str:
    return MODEL


# Only the kept models are offered. The full catalogues (33 on OpenCode, 36 on the
# Gemini project) were dominated by retired entries, audio/image models and options that
# never got used; see CURATED_MODELS for the four that survived and why.
_MODELS = [c["name"] for c in CURATED_MODELS]

_models_cache = {"list": None, "at": 0.0}

# ---------------- per-slot models ----------------
# Each of the three answer cards can run on its own model. An empty entry means
# "use the global model".
# Storage capacity for per-answer settings. The number actually used per trigger is
# CANDIDATES (1..6); arrays are kept this long so raising the count does not lose the
# settings already made for the slots above it.
SLOT_COUNT = 6
SLOT_LABELS = [f"回答 {i + 1}" for i in range(SLOT_COUNT)]


def set_candidate_count(n: int) -> bool:
    """Change how many answers a trigger produces, persist it, and apply immediately."""
    global CANDIDATES
    try:
        n = int(n)
    except Exception:
        return False
    n = max(1, min(SLOT_COUNT, n))
    CANDIDATES = n
    ok = save_config({"candidates": n})
    log(f"candidates -> {n} (persisted={ok})")
    return ok


def same_model_mode() -> bool:
    """True when the fixed "two answers, one model, one terse one detailed" mode is on."""
    return bool(_cfg.get("same_model_mode", False))


def set_same_model_mode(on: bool) -> bool:
    """Turn the fixed two-answer mode on or off.

    Turning it on pins the trigger to two answers; the model stays whatever the picker
    gives 回答 1, and the pair is always one 简要 plus one 详细.
    """
    on = bool(on)
    if on:
        global CANDIDATES
        CANDIDATES = 2
        ok = save_config({"same_model_mode": True, "candidates": 2})
    else:
        ok = save_config({"same_model_mode": False})
    log(f"same_model_mode -> {on} (persisted={ok})")
    return ok


def active_slots() -> int:
    """How many answers this trigger produces. The fixed mode always yields two."""
    if same_model_mode():
        return 2
    return max(1, min(SLOT_COUNT, CANDIDATES))


def slot_models() -> list:
    """Per-slot model names, padded/trimmed to SLOT_COUNT. '' means use the global model."""
    raw = _cfg.get("slot_models") or []
    out = [str(x).strip() if x else "" for x in raw][:SLOT_COUNT]
    while len(out) < SLOT_COUNT:
        out.append("")
    return out


def slot_model(i: int) -> str:
    """Effective model for slot i (falls back to the global model)."""
    # The fixed mode requires both answers on one model, so the second mirrors the first
    # instead of adding another model picker the user would have to keep in sync.
    if i > 0 and same_model_mode():
        i = 0
    names = slot_models()
    if 0 <= i < len(names) and names[i]:
        return names[i]
    return MODEL


def set_slot_model(i: int, name: str) -> bool:
    names = slot_models()
    if not (0 <= i < SLOT_COUNT):
        return False
    names[i] = (name or "").strip()
    ok = save_config({"slot_models": names})
    log(f"slot {i + 1} model -> {names[i] or '(global)'} (persisted={ok})")
    return ok


# ---------------- model profiles ----------------
# Two kinds of information, deliberately kept apart:
#   strength_*  — curated judgement, a reference not a measurement
#   stats       — measured on this machine against the real task
MODEL_PROFILES = {
    "gpt-6-luna":            {"tier": "快", "strength": "最快，但缓存吃不到", "note": "默认"},
    "deepseek-v4.1-flash":   {"tier": "中", "strength": "中文表达好，缓存命中 95%", "note": "省钱首选"},
    "glm-5.3-flash":         {"tier": "中", "strength": "轻量档里结构最完整", "note": "质量7/9"},
    "gemini-3.1-flash-lite": {"tier": "快", "strength": "单价最低，短改写够用", "note": ""},
    "gemini-3.5-flash-lite": {"tier": "快", "strength": "实测最快，输出风格不稳", "note": "只要速度选它"},
    "gemini-3.8-flash":      {"tier": "中", "strength": "结构与完整性平衡", "note": "2027 起涨价"},
}


def model_profile(name: str) -> dict:
    """Profile for a model in the kept list; anything else is reported as not kept."""
    p = MODEL_PROFILES.get(name)
    if p:
        return p
    return {"tier": "未保留", "strength": "不在保留清单内", "note": ""}


# ---------------- measured stats ----------------
STATS_PATH = os.environ.get("PROMPT_OPT_STATS", os.path.join(os.path.expanduser("~"), ".prompt-optimizer", "model_stats.json"))
_stats_cache = {"data": None}


def load_model_stats() -> dict:
    if _stats_cache["data"] is not None:
        return _stats_cache["data"]
    try:
        with open(STATS_PATH, "r", encoding="utf-8") as f:
            _stats_cache["data"] = json.load(f) or {}
    except Exception:
        _stats_cache["data"] = {}
    return _stats_cache["data"]


def save_model_stats(data: dict) -> None:
    _stats_cache["data"] = data
    try:
        os.makedirs(os.path.dirname(STATS_PATH), exist_ok=True)
        tmp = STATS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATS_PATH)
    except Exception as e:
        log(f"save_model_stats failed: {e}")


BENCH_DRAFT = "帮我看看这个脚本 然后"


def benchmark_model(name: str, draft: str = BENCH_DRAFT) -> dict:
    """Measure one model on the real task. Records only what is observable.

    Uses the STRUCTURED angle on purpose: that prompt explicitly asks for goal / steps /
    output format, so counting those markers actually discriminates between models. The
    minimal angle strips structure by design and would score every model identically.
    """
    style = load_style_profile() or "(infer from the draft)"
    angle = VARIANT_ANGLES[-1][1]          # 结构化
    sysp = (ANGLE_SYSTEM.replace("{angle}", angle)
                .replace("{verbosity}", VERBOSITY_RULES[get_verbosity()])
                .replace("{style_profile}", style))
    hint = _draft_hint(draft)

    t0 = time.time()
    first = {"t": None}
    out, err = "", ""

    def on_delta(_c):
        if first["t"] is None:
            first["t"] = time.time() - t0

    try:
        out = _call_model_stream(sysp, hint, max_tokens=900, temperature=0.45,
                                 on_delta=on_delta, model=name)
        out = _strip_fence(out)
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:60]}"
    total = time.time() - t0

    # structural signals a good rewrite should carry
    signals = 0
    for marker in ("目标", "步骤", "输出", "约束", "验收", "格式", "保留", "不要"):
        if marker in out:
            signals += 1
    # did it keep the subject of the draft?
    kept = 1 if ("脚本" in out or "代码" in out) else 0

    return {
        "ok": bool(out),
        "error": err,
        "first_token_sec": round(first["t"], 2) if first["t"] else None,
        "total_sec": round(total, 2),
        "chars": len(out),
        "signals": signals,
        "kept_subject": kept,
        "quality_score": signals + kept,
        "at": datetime.now().isoformat(timespec="seconds"),
        "model": name,
    }


def benchmark_many(names: list, on_progress=None) -> dict:
    """Run benchmark_model over several models, persisting each result."""
    data = dict(load_model_stats())
    for idx, n in enumerate(names):
        if on_progress:
            try:
                on_progress(idx, len(names), n)
            except Exception:
                pass
        r = benchmark_model(n)
        data[n] = r
        log(f"bench {n}: ok={r['ok']} {r['total_sec']}s chars={r['chars']} score={r['quality_score']}")
    save_model_stats(data)
    return data



def models_url() -> str:
    """Derive the model-list endpoint from the chat-completions gateway URL."""
    u = GATEWAY_URL
    for suffix in ("/openai/v1/chat/completions", "/v1/chat/completions"):
        if u.endswith(suffix):
            return u[: -len(suffix)] + "/v1/models"
    return u.rsplit("/", 2)[0] + "/v1/models"


def probe_model(name: str, timeout: float = 20) -> bool:
    """One tiny call to confirm a model still answers. Used to flag dead entries.

    Cheap on purpose: 'ok' plus a hard cap, so it costs a handful of tokens.
    """
    try:
        out = _call_model("Reply with the single word: ok", "ping",
                          max_tokens=32, temperature=0, model=name)
        return bool((out or "").strip())
    except Exception as e:
        log(f"probe {name} failed: {type(e).__name__}: {str(e)[:60]}")
        return False


def fetch_models(force: bool = False, ttl: float = 300.0, probe: bool = False) -> list:
    """Return the kept models only.

    The catalogue is deliberately short. `probe=True` sends one tiny request per model
    and drops any that no longer answer, so a retired model cannot sit in the list looking
    usable.
    """
    now = time.time()
    if not force and _models_cache["list"] and now - _models_cache["at"] < ttl:
        return _models_cache["list"]

    names = list(_MODELS)
    if probe:
        alive = []
        for n in names:
            if probe_model(n):
                alive.append(n)
            else:
                log(f"models: {n} did not answer, hidden from the list")
        if alive:
            names = alive

    _models_cache["list"] = names
    _models_cache["at"] = now
    return names


# ---------------- prediction module (optional, opt-in) ----------------
_predictor = None


def ensure_predictor():
    """Load predict.py on demand and return a configured Predictor, or None.

    Loaded lazily so a missing or broken predict.py never stops the optimizer itself.
    """
    global _predictor
    if _predictor is not None:
        return _predictor
    try:
        import importlib.util as _ilu
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(here, "predict.py")
        if not os.path.exists(path):
            log("predict: predict.py not found")
            return None
        spec = _ilu.spec_from_file_location("po_predict", path)
        mod = _ilu.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _predictor = mod.Predictor(config=_cfg, call_model=_call_model, log=log)
        if _cfg.get("predict_enabled"):
            _predictor.open_session()
            log("predict: restored ON from config")
        return _predictor
    except Exception as e:
        log(f"predict: load failed {type(e).__name__}: {e}")
        return None


def predict_is_on() -> bool:
    """Prediction state for the UI: the live session flag, or the saved preference."""
    if _predictor is not None:
        return bool(_predictor.active)
    return bool(_cfg.get("predict_enabled", False))


# Mouse side button to trigger optimization: "xbutton1" (back), "xbutton2" (forward), or "off".
MOUSE_SIDE_BUTTON = os.environ.get("PROMPT_OPT_MOUSE_BUTTON", _cfg.get("mouse_side_button", "xbutton2")).lower()
# When True, the configured side button is swallowed so the browser will not navigate back/forward.
SWALLOW_SIDE_BUTTON = str(_cfg.get("swallow_side_button", True)).lower() not in ("0", "false", "no")
# Style profile: injected into the optimizer so rewrites keep the user's own voice.
STYLE_PROFILE_PATH = os.environ.get("PROMPT_OPT_STYLE", os.path.join(os.path.expanduser("~"), ".prompt-optimizer", "style_profile.md"))
# Input-history sampling: recent drafts are stored locally for later style mining.
HISTORY_PATH = os.environ.get("PROMPT_OPT_HISTORY", os.path.join(os.path.expanduser("~"), ".prompt-optimizer", "history.jsonl"))
HISTORY_ENABLED = os.environ.get("PROMPT_OPT_HISTORY_ENABLED", str(_cfg.get("history_enabled", True))).lower() not in ("0", "false", "no")
# How many suggestion candidates to offer in the interactive picker.
# How many answer cards to produce per trigger. 1..6; each card carries its own angle,
# model and verbosity. Default stays 3.
CANDIDATES = max(1, min(6, int(os.environ.get("PROMPT_OPT_CANDIDATES", str(_cfg.get("candidates", 3))))))
# Below this length, treat the text as a seed to predict/expand from instead of skipping it.
SEED_MIN_CHARS = max(1, int(os.environ.get("PROMPT_OPT_SEED_MIN_CHARS", str(_cfg.get("seed_min_chars", 2)))))
# Show the interactive picker. When false, the first candidate is pasted straight away.
PICKER_ENABLED = str(_cfg.get("picker_enabled", True)).lower() not in ("0", "false", "no")
# Open the panel once at startup so the user can see it is alive.
SHOW_ON_START = str(_cfg.get("show_on_start", True)).lower() not in ("0", "false", "no")
# Edge-style in-box chip: a small pill that follows the focused text field.
def _boolean_setting(key, default=True):
    return str(_cfg.get(key, default)).lower() not in ("0", "false", "no")


CHIP_ENABLED = _boolean_setting("chip_enabled") and UIA_OK
CHIP_POLL_SEC = float(os.environ.get("PROMPT_OPT_CHIP_POLL", str(_cfg.get("chip_poll_sec", 0.45))))
# Show the pill only while the pointer hovers the field (Edge-style), not permanently.
CHIP_HOVER_ONLY = str(_cfg.get("chip_hover_only", True)).lower() not in ("0", "false", "no")
# Hover-intent timings: dwell before showing, grace before hiding.
CHIP_DWELL_SEC = float(os.environ.get("PROMPT_OPT_CHIP_DWELL", str(_cfg.get("chip_dwell_sec", 0.28))))
CHIP_LEAVE_GRACE = float(os.environ.get("PROMPT_OPT_CHIP_GRACE", str(_cfg.get("chip_leave_grace", 0.55))))
CHIP_ALPHA = float(os.environ.get("PROMPT_OPT_CHIP_ALPHA", str(_cfg.get("chip_alpha", 0.98))))
# Stillness gate: the pointer must stay within this many px during the dwell window.
CHIP_MOVE_TOLERANCE = int(os.environ.get("PROMPT_OPT_CHIP_MOVE_TOL", str(_cfg.get("chip_move_tolerance", 6))))
# After hiding, ignore the same spot for this long so it does not re-fire immediately.
CHIP_REARM_SEC = float(os.environ.get("PROMPT_OPT_CHIP_REARM", str(_cfg.get("chip_rearm_sec", 1.6))))
# ...unless the pointer moved at least this far (Manhattan px) from where it hid.
CHIP_REARM_DISTANCE = int(os.environ.get("PROMPT_OPT_CHIP_REARM_DIST", str(_cfg.get("chip_rearm_distance", 120))))
# Reject controls larger than this: a real composer is never this big.
CHIP_FIELD_MAX_W = int(os.environ.get("PROMPT_OPT_CHIP_MAX_W", str(_cfg.get("chip_field_max_w", 1800))))
CHIP_FIELD_MAX_H = int(os.environ.get("PROMPT_OPT_CHIP_MAX_H", str(_cfg.get("chip_field_max_h", 700))))
# Self-drawn apps (Qt shells like WeChat) expose no edit control; fall back to the
# bottom strip of their window. Matched against the window class name, lowercased.
QT_FALLBACK_CLASSES = [c.lower() for c in _cfg.get("qt_fallback_classes", ["qt5", "mmuirendersubwindow"])]
# Process names (lowercase substrings) where the chip must stay hidden — Edge conflicts.
CHIP_EXCLUDE = [p.lower() for p in _cfg.get("chip_exclude", ["msedge.exe", "msedgewebview2.exe"])]
# Preserve configured geometry. The larger default gives the action room for a label.
CHIP_W = max(108, int(_cfg.get("chip_width", CAPSULE_SIZE[0])))
CHIP_H = max(28, int(_cfg.get("chip_height", CAPSULE_SIZE[1])))
MIN_CHARS = int(os.environ.get("PROMPT_OPT_MIN_CHARS", "12"))
MAX_CHARS = int(os.environ.get("PROMPT_OPT_MAX_CHARS", "12000"))
TIMEOUT_SEC = int(os.environ.get("PROMPT_OPT_TIMEOUT", "45"))
LOG_PATH = os.environ.get("PROMPT_OPT_LOG", os.path.join(os.path.expanduser("~"), ".prompt-optimizer", "runs.log"))

# Hotkey: Ctrl + Shift + Alt + P
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_P = 0x50
VK_O = 0x4F
VK_I = 0x49
HOTKEY_ID = 1
HOTKEY_ID_SETTINGS = 2
HOTKEY_ID_PREDICT = 3
MODS = MOD_CONTROL | MOD_SHIFT | MOD_ALT | MOD_NOREPEAT

# Win32 constants
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_XBUTTONDOWN = 0x020B
WM_XBUTTONUP = 0x020C
XBUTTON1 = 0x0001
XBUTTON2 = 0x0002
HC_ACTION = 0
WH_MOUSE_LL = 14
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_MENU = 0x12
VK_C = 0x43
VK_V = 0x56

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.LONG
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, wintypes.DWORD, ctypes.c_size_t]
user32.keybd_event.restype = None
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE

kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL

# ---- low-level mouse hook plumbing ----
class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]

HOOKPROC = ctypes.WINFUNCTYPE(wintypes.LPARAM, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = wintypes.LPARAM
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongW.restype = ctypes.c_long
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
user32.SetWindowRgn.restype = ctypes.c_int
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.CreateRoundRectRgn.restype = wintypes.HRGN
_mouse_hook = wintypes.HHOOK()
_last_side_fire = 0.0

# ---------------- clipboard helpers ----------------
def get_clipboard_text() -> str:
    for attempt in range(8):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("OpenClipboard failed for read")
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()

def set_clipboard_text(text: str) -> None:
    for attempt in range(8):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("OpenClipboard failed for write")
    try:
        user32.EmptyClipboard()
        data = text.encode("utf-16-le") + b"\x00\x00"
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h:
            raise RuntimeError("GlobalAlloc failed")
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            raise RuntimeError("GlobalLock failed")
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h)
        if not user32.SetClipboardData(CF_UNICODETEXT, h):
            raise RuntimeError("SetClipboardData failed")
    finally:
        user32.CloseClipboard()

# ---------------- keyboard helpers ----------------
def tap_ctrl(cvk):
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(cvk, 0, 0, 0)
    user32.keybd_event(cvk, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

def log(msg: str) -> None:
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().isoformat(timespec='seconds')}] {msg}\n")
    except Exception:
        pass

def show_toast(message: str, level: str = "info") -> None:
    """Non-blocking auto-dismiss toast; posted to the GUI thread's queue."""
    _ui_post(("toast", message, level))

# ---------------- GUI thread (single Tk root, queue driven) ----------------
UI_LANGUAGE = resolve_language(_cfg.get("language"))
UI = palette(_cfg.get("theme"), UI_LANGUAGE)


def tr(key, **values):
    return translate(UI_LANGUAGE, key, **values)


def _detail(level):
    return tr(DETAIL_KEYS.get(level, "inherit"))


POPOVER_W = 380              # legacy default, kept for callers that read it directly
POPOVER_MAX_H = 640

# Where the user last dragged the popover to. None means "place it near the cursor".
# Stored in config as popover_pos: [x, y] so the position survives a restart.
_popover_pos = {"loaded": False, "pos": None}


def load_popover_pos():
    """Read the remembered popover position once, then cache it."""
    if not _popover_pos["loaded"]:
        raw = _cfg.get("popover_pos")
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            try:
                _popover_pos["pos"] = (int(raw[0]), int(raw[1]))
            except Exception:
                _popover_pos["pos"] = None
        _popover_pos["loaded"] = True
    return _popover_pos["pos"]


def set_popover_pos(pos):
    """Remember (or clear) the user's chosen position and persist it."""
    _popover_pos["pos"] = tuple(pos) if pos else None
    _popover_pos["loaded"] = True
    save_config({"popover_pos": list(pos) if pos else None})


# ---- manual resize ---------------------------------------------------------
# The four corner grips let the user set width and height independently. A manual
# size wins over the content-derived sizing in _fit_popover until it is cleared.
RESIZE_MIN_W = 300           # narrower than this and the cards cannot wrap sensibly
RESIZE_MIN_H = 190           # header + one readable line + footer
RESIZE_GRIP = 12             # hit area of each corner, in px
_popover_size = {"loaded": False, "size": None}


def load_popover_size():
    """Read the remembered popover size once, then cache it."""
    if not _popover_size["loaded"]:
        raw = _cfg.get("popover_size")
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            try:
                _popover_size["size"] = (int(raw[0]), int(raw[1]))
            except Exception:
                _popover_size["size"] = None
        _popover_size["loaded"] = True
    return _popover_size["size"]


def set_popover_size(size):
    """Remember (or clear) the user's chosen size and persist it."""
    _popover_size["size"] = tuple(size) if size else None
    _popover_size["loaded"] = True
    save_config({"popover_size": list(size) if size else None})


def _clamp_size(w, h, sw, sh):
    """Keep a size usable and inside the screen."""
    w = max(RESIZE_MIN_W, min(int(w), max(RESIZE_MIN_W, sw - 16)))
    h = max(RESIZE_MIN_H, min(int(h), max(RESIZE_MIN_H, sh - 16)))
    return w, h


def _reset_popover_size(win):
    """Drop the manual size so the popover goes back to sizing itself from content."""
    set_popover_size(None)
    _picker_state["user_size"] = None
    _place_popover(win, _picker_state.get("anchor"))
    show_toast(tr("size_reset"), "ok")


def _wrap_label(label, width):
    width = max(24, int(width))
    if int(label.cget("wraplength")) != width:
        label.configure(wraplength=width)


def _reflow_width(w):
    """Re-wrap the cards for a new width.

    Card labels get their wraplength when the popover is built, from the count-derived
    width. Resizing the window afterwards would otherwise leave them wrapping at the old
    width, so text wider than the frame got clipped.
    """
    try:
        canvas = _picker_state.get("canvas")
        inner_win = _picker_state.get("inner_win")
        if canvas and inner_win:
            canvas.itemconfigure(inner_win, width=max(140, int(w) - 37))
        wrap = max(32, int(w) - 90)
        draft_label = _picker_state.get("draft_label")
        if draft_label is not None:
            _wrap_label(draft_label, min(wrap, draft_label.winfo_width()) if draft_label.winfo_width() > 1 else wrap)
        for card in _picker_state.get("cards") or []:
            try:
                _wrap_label(card["body"], min(wrap, card["body"].winfo_width()) if card["body"].winfo_width() > 1 else wrap)
            except Exception:
                pass
        _picker_state["reflow_w"] = int(w)
    except Exception as e:
        log(f"reflow error: {e}")


def _make_draggable(win, handles, *, persist=True):
    """Let the given widgets drag the window; persist the drop position."""
    st = {"dx": 0, "dy": 0, "dragging": False, "moved": False}

    def press(ev):
        st["dx"] = ev.x_root - win.winfo_x()
        st["dy"] = ev.y_root - win.winfo_y()
        st["dragging"] = True
        st["moved"] = False

    def motion(ev):
        if not st["dragging"]:
            return
        st["moved"] = True
        win.geometry(f"+{ev.x_root - st['dx']}+{ev.y_root - st['dy']}")

    def release(ev):
        if persist and st["dragging"] and st["moved"]:
            x, y = win.winfo_x(), win.winfo_y()
            area = _work_area(win, (ev.x_root, ev.y_root))
            _picker_state["area"] = area
            x, y = _clamp_position(area, win.winfo_width(), win.winfo_height(), x, y)
            win.geometry(f"+{x}+{y}")
            _picker_state["user_pos"] = (x, y)
            set_popover_pos((x, y))
            log(f"popover moved -> ({x},{y})")
        st["dragging"] = False

    for w in handles:
        try:
            w.configure(cursor="fleur")
            w.bind("<Button-1>", press, add="+")
            w.bind("<B1-Motion>", motion, add="+")
            w.bind("<ButtonRelease-1>", release, add="+")
        except Exception:
            pass


def _make_resizable(win, container):
    """Add four corner grips that resize the window freely (width and height apart).

    The grips are separate widgets placed over the container's corners, so the header's
    drag-to-move binding is untouched: a press that lands on a corner resizes, a press
    anywhere else on the header still moves.
    """
    st = {"corner": None, "px": 0, "py": 0,
          "x": 0, "y": 0, "w": 0, "h": 0}

    def press(ev, corner):
        st.update(corner=corner, px=ev.x_root, py=ev.y_root,
                  x=win.winfo_x(), y=win.winfo_y(),
                  w=win.winfo_width(), h=win.winfo_height(),
                  area=_picker_state["area"])
        return "break"

    def motion(ev):
        if not st["corner"]:
            return "break"
        dx = ev.x_root - st["px"]
        dy = ev.y_root - st["py"]
        x, y, w, h = st["x"], st["y"], st["w"], st["h"]

        # West/north edges move the origin as well as the size; east/south only resize.
        if "w" in st["corner"]:
            nw = max(RESIZE_MIN_W, w - dx)
            x = x + (w - nw)
        else:
            nw = max(RESIZE_MIN_W, w + dx)
        if "n" in st["corner"]:
            nh = max(RESIZE_MIN_H, h - dy)
            y = y + (h - nh)
        else:
            nh = max(RESIZE_MIN_H, h + dy)

        left, top, right, bottom = st["area"]
        nw, nh = _clamp_size(nw, nh, right-left, bottom-top)
        x, y = _clamp_position(st["area"], nw, nh, x, y)
        win.geometry(f"{nw}x{nh}+{x}+{y}")
        # Re-wrap only when the width moved enough to matter, so dragging stays smooth.
        if abs(nw - _picker_state.get("reflow_w", 0)) >= 8:
            _reflow_width(nw)
        return "break"

    def release(ev):
        if st["corner"]:
            w, h = win.winfo_width(), win.winfo_height()
            _reflow_width(w)
            _picker_state["user_size"] = (w, h)
            set_popover_size((w, h))
            log(f"popover resized -> {w}x{h}")
        st["corner"] = None
        return "break"

    # nw / ne / sw / se. The cursor names are the real Windows ones.
    specs = (
        ("nw", "nw", 0.0, 0.0, "size_nw_se"),
        ("ne", "ne", 1.0, 0.0, "size_ne_sw"),
        ("sw", "sw", 0.0, 1.0, "size_nw_se"),
        ("se", "se", 1.0, 1.0, "size_ne_sw"),
    )
    handles = []
    for corner, anchor, rx, ry, cursor in specs:
        grip = tk.Frame(container, bg=UI["surface"], width=RESIZE_GRIP, height=RESIZE_GRIP)
        try:
            grip.configure(cursor=cursor)
        except tk.TclError:
            grip.configure(cursor="sizing")
        grip.place(relx=rx, rely=ry, anchor=anchor,
                   width=RESIZE_GRIP, height=RESIZE_GRIP)
        grip.bind("<Button-1>", lambda e, c=corner: press(e, c), add="+")
        grip.bind("<B1-Motion>", motion, add="+")
        grip.bind("<ButtonRelease-1>", release, add="+")
        # Double-click mirrors the header's reset: forget the manual size and go back to
        # sizing from content.
        grip.bind("<Double-Button-1>", lambda e: _reset_popover_size(win), add="+")
        # A faint L-shaped bracket so the grip is visible without adding chrome.
        inset = 3
        arm = 7
        horizontal = tk.Frame(grip, bg=UI["border"], height=1, width=arm)
        vertical = tk.Frame(grip, bg=UI["border"], width=1, height=arm)
        if "n" in corner:
            horizontal.place(x=inset, y=inset)
        else:
            horizontal.place(x=inset, rely=1.0, y=-inset - 1)
        if "w" in corner:
            vertical.place(x=inset, y=inset)
        else:
            vertical.place(relx=1.0, x=-inset - 1, y=inset)
        handles.append(grip)
        grip.lift()

    return handles


def popover_metrics(n=None):
    """Width and height ceiling for the answer popover, scaled to the answer count.

    One card in a 380x520 box looked empty; six cards in the same box meant each got
    ~60px and the rest scrolled. Width grows for larger counts so each card wraps less,
    and the height ceiling rises with the count instead of staying fixed.
    """
    n = n or active_slots()
    if n <= 2:
        return 360, 560        # narrow; height still follows content, capped here
    if n <= 4:
        return 440, 720
    return 532, 960            # wide + tall so six cards need much less scrolling
_ui_queue: "queue.Queue[tuple]" = queue.Queue()
_ui_root = None
_ui_ready = threading.Event()
_picker_state = {"win": None, "anchor": None, "cards": []}


_ui_sink = None


def _ui_post(item: tuple) -> None:
    sink = _ui_sink
    if sink is None:
        _ui_queue.put(item)
    else:
        sink(item)


def _palette(level: str):
    """Edge-like neutral surfaces; accent used sparingly."""
    return {
        "ok":   (UI["surface2"], UI["success"]),
        "info": (UI["surface2"], UI["text"]),
        "warn": (UI["surface2"], UI["warning"]),
        "err":  (UI["surface2"], UI["error"]),
    }.get(level, (UI["surface2"], UI["text"]))


def _ui_loop() -> None:
    """Owns the Tk root for the whole process; all windows are Toplevels of it."""
    global _ui_root
    root = tk.Tk()
    root.withdraw()
    # The helper must never take focus away from the user's editor.
    root.after(50, lambda: _make_noactivate(root))
    _ui_root = root
    _ui_ready.set()

    def pump():
        try:
            while True:
                item = _ui_queue.get_nowait()
                _dispatch_ui(root, item)
        except queue.Empty:
            pass
        except Exception as e:
            log(f"ui pump error: {e}")
        try:
            root.after(60, pump)
        except Exception:
            pass

    root.after(40, pump)
    root.mainloop()


def _dispatch_ui(root, item):
    kind = item[0]
    if kind == "toast":
        _render_toast(root, item[1], item[2])
    elif kind == "picker":
        _picker_state["anchor"] = item[2]
        _skeleton(root, item[1], item[2], request=item[3])
    elif kind == "progress":
        _render_progress(root, item[1])
    elif kind == "picker_update":
        if _picker_state.get("request") is item[1]:
            _update_picker(item[2], item[3], state=item[4])
    elif kind == "chip_busy":
        busy = _chip["busy"]
        (busy.add if item[2] else busy.discard)(item[1])
        chip = _chip.get("canvas")
        if chip and chip.optimizing != bool(busy):
            chip.optimizing = bool(busy)
            chip.paint()
    elif kind == "chip_track":
        _on_chip_track(root, item[1])
    elif kind == "settings":
        _render_settings(root)
    elif kind == "settings_bench_done":
        _on_bench_done(item[1])
    elif kind == "prediction":
        _render_prediction(item[1])
    elif kind == "close_picker":
        _close_picker()


def _render_toast(root, message: str, level: str) -> None:
    try:
        bg, fg = _palette(level)
        win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        frame = tk.Frame(win, bg=bg, highlightthickness=1,
                         highlightbackground=UI["border"])
        frame.pack(fill="both", expand=True)
        tk.Label(frame, text=message, bg=bg, fg=fg,
                 font=(UI["font"], 9), padx=14, pady=8,
                 justify="left", anchor="w").pack()
        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        ww, wh = win.winfo_width(), win.winfo_height()
        win.geometry(f"+{sw-ww-32}+{sh-wh-72}")
        _make_noactivate(win)
        win.after(2200, win.destroy)
    except Exception:
        pass


def _close_picker() -> None:
    win = _picker_state.get("win")
    if win is not None:
        pending = _picker_state.pop("resize_job", None)
        if pending is not None:
            win.after_cancel(pending)
        win.destroy()
        _picker_state["win"] = None
        _picker_state["request"] = None


def _cursor_pos():
    """Current mouse position, used to anchor the popover next to the text."""
    try:
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    except Exception:
        return None


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def _work_area(win, point):
    """Use the cursor or saved position's monitor, including negative origins."""
    if sys.platform == "win32":
        try:
            monitor_from_point = user32.MonitorFromPoint
            monitor_from_point.argtypes = [wintypes.POINT, wintypes.DWORD]
            monitor_from_point.restype = wintypes.HANDLE
            get_monitor_info = user32.GetMonitorInfoW
            get_monitor_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]
            get_monitor_info.restype = wintypes.BOOL
            monitor = monitor_from_point(wintypes.POINT(*point), 2)
            info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
            if monitor and get_monitor_info(monitor, ctypes.byref(info)):
                work = info.work
                return work.left, work.top, work.right, work.bottom
        except (AttributeError, OSError):
            pass
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()


def _clamp_position(area, width, height, x, y):
    left, top, right, bottom = area
    return (max(left+8, min(x, right-width-8)), max(top+8, min(y, bottom-height-8)))


def _skeleton(root, draft: str, anchor=None, *, request=None):
    """Build the non-activating picker. Only its scroll body contains long text."""
    _close_picker()
    count = active_slots()
    language = UI_LANGUAGE

    def local(key, **values):
        return translate(language, key, **values)

    pw, ph = popover_metrics(count)
    win = tk.Toplevel(root)
    win.withdraw()
    win.overrideredirect(True)
    win.configure(bg=UI["surface"])
    win.attributes("-topmost", True)
    area = _work_area(win, load_popover_pos() or anchor or (0, 0))
    _picker_state.update(win=win, request=request, cards=[], draft=draft, anchor=anchor, area=area,
                         pw=min(px(win, pw), area[2]-area[0]-16),
                         ph=min(px(win, ph), area[3]-area[1]-16),
                         chrome=None, user_size=None, user_pos=None, reflow_w=None,
                         text=local, theme=UI.copy())

    outer = tk.Frame(win, bg=UI["surface"], highlightthickness=1,
                     highlightbackground=UI["border"])
    outer.pack(fill="both", expand=True)
    head, handles = heading(outer, UI, "Prompt Optimizer")
    head.pack(fill="x", padx=SPACE["md"], pady=(SPACE["md"], SPACE["sm"]))
    button(head, UI, "", _close_picker, compact=True, icon="close").pack(side="right")
    toolbar_rule(outer, UI).pack(fill="x", padx=SPACE["md"], pady=(0, SPACE["sm"]))
    _make_draggable(win, handles)

    def reset_position(_event):
        set_popover_pos(None)
        _picker_state["user_pos"] = None
        _picker_state["area"] = _work_area(win, anchor or (0, 0))
        _place_popover(win, anchor)
        show_toast(local("position_reset"), "ok")

    for handle in handles:
        handle.bind("<Double-Button-1>", reset_position, add="+")

    foot = tk.Label(outer, text=local("keyboard", keys="1" if count == 1 else f"1–{count}"),
                    bg=UI["surface"], fg=UI["muted"], font=(UI["font"], 9), anchor="w")
    foot.pack(side="bottom", fill="x", padx=SPACE["lg"], pady=SPACE["sm"])
    pane = ScrollPane(outer, UI, height=60)
    pane.pack(fill="both", expand=True, padx=SPACE["sm"])
    pane.canvas.configure(width=_picker_state["pw"]-34)
    pane.canvas.itemconfigure(pane.item, width=_picker_state["pw"]-37)
    _picker_state.update(canvas=pane.canvas, inner=pane.body, wrap=pane, inner_win=pane.item)

    draft_card = card(pane.body, UI, padx=SPACE["xs"], pady=(0, SPACE["md"]))
    tk.Label(draft_card, text=local("original"), bg=UI["surface2"], fg=UI["accent"],
             font=(UI["font"], 9, "bold")).pack(anchor="w", padx=SPACE["md"], pady=(8, 2))
    excerpt = draft[:148].rstrip() + "…" if len(draft) > 148 else draft
    draft_label = tk.Label(draft_card, text=excerpt, bg=UI["surface2"], fg=UI["muted"],
                           justify="left", anchor="w", font=(UI["font"], 9),
                           wraplength=_picker_state["pw"]-70)
    draft_label.pack(fill="x", padx=SPACE["md"], pady=(0, SPACE["sm"]))
    draft_label.bind("<Configure>", lambda event: _wrap_label(draft_label, event.width))
    _picker_state["draft_label"] = draft_label
    if excerpt != draft:
        def toggle_draft():
            expanded = draft_label.cget("text") == draft
            draft_label.configure(text=excerpt if expanded else draft)
            expand.configure(text=local("expand" if expanded else "collapse"))
            _resize_popover()
        expand = button(draft_card, UI, local("expand"), toggle_draft, compact=True)
        expand.pack(anchor="w", padx=SPACE["sm"], pady=(0, SPACE["xs"]))

    tk.Label(pane.body, text=local("candidates", count=count), bg=UI["surface"], fg=UI["text"],
             font=(UI["font"], 10, "bold")).pack(anchor="w", padx=SPACE["xs"], pady=(0, SPACE["sm"]))
    for i in range(count):
        block = card(pane.body, UI, padx=SPACE["xs"])
        bar = tk.Frame(block, bg=UI["surface2"])
        bar.pack(fill="x", padx=SPACE["md"], pady=(SPACE["sm"], 0))
        bar.columnconfigure(0, weight=1)
        title = tk.Label(bar, text=f"{i+1:02d}  {local(ANGLE_KEYS[i])}", bg=UI["surface2"],
                         fg=UI["text"], font=(UI["font"], 10, "bold"), anchor="w", justify="left")
        title.grid(row=0, column=0, sticky="ew", padx=(0, SPACE["xs"]))
        state = tk.Label(bar, text=local("loading"), **status_style(UI, "loading"),
                         padx=px(win, 6), pady=px(win, 2), font=(UI["font"], 8))
        state.grid(row=0, column=1, sticky="ne")
        title.bind("<Configure>", lambda event, label=title: _wrap_label(label, event.width))
        model = slot_model(i)
        model_label = tk.Label(block, text=f"{model}  ·  {local(DETAIL_KEYS[slot_verbosity(i)])}",
                               bg=UI["surface2"], fg=UI["accent"], font=(UI["font"], 8),
                               anchor="w", justify="left")
        model_label.pack(fill="x", padx=SPACE["md"])
        model_label.bind("<Configure>", lambda e, label=model_label: _wrap_label(label, e.width))
        body = tk.Label(block, text="", bg=UI["surface2"], fg=UI["text"],
                        font=(UI["font"], 10), anchor="nw", justify="left",
                        wraplength=_picker_state["pw"]-70)
        body.pack(fill="x", padx=SPACE["md"], pady=(SPACE["xs"], SPACE["sm"]))
        body.bind("<Configure>", lambda event, label=body: _wrap_label(label, event.width))
        actions = tk.Frame(block, bg=UI["surface2"])
        actions.pack(fill="x", padx=SPACE["sm"], pady=(0, SPACE["sm"]))
        copy = button(actions, UI, local("copy"), lambda i=i: _copy_index(i), compact=True)
        replace = button(actions, UI, local("replace"), lambda i=i: _choose_index(i),
                         primary=True, compact=True)
        for action in (replace, copy):
            action.configure(state="disabled")
            action.pack(side="right", padx=(SPACE["xs"], 0))
        _picker_state["cards"].append(dict(body=body, state=state, copy=copy, replace=replace,
                                           filled=False, block=block))

    _picker_state["grips"] = _make_resizable(win, outer)

    def on_key(event):
        if event.keysym == "Escape":
            _close_picker()
            return "break"
        if event.char and event.char in "123456":
            _choose_index(int(event.char) - 1)
            return "break"

    win.bind("<Key>", on_key)
    _reflow_width(_picker_state["pw"])
    _place_popover(win, anchor)
    _protect_focus(win)
    win.deiconify()
    win.lift()


def _fit_popover(win=None):
    """Size the popover to its real content, bounded by the count-derived ceiling.

    The canvas used to request ~460px on its own, which forced every popover to the
    height ceiling regardless of how many cards there were. Setting the canvas height
    explicitly is what lets one card shrink and six cards grow.
    """
    win = win or _picker_state.get("win")
    canvas = _picker_state.get("canvas")
    inner = _picker_state.get("inner")
    if not win or not canvas or not inner:
        return None
    try:
        pw = _picker_state.get("pw", POPOVER_W)
        ph = _picker_state.get("ph", POPOVER_MAX_H)
        win.update_idletasks()
        content = max(int(inner.winfo_reqheight()), 1)
        chrome = _picker_state.get("chrome")
        if chrome is None:
            chrome = max(64, int(win.winfo_reqheight()) - int(canvas.winfo_reqheight()))
            _picker_state["chrome"] = chrome

        # Once the user has resized the frame, their size wins over the content-derived
        # one. The canvas still takes whatever vertical room is left, so the cards stay
        # scrollable instead of being clipped.
        manual = _picker_state.get("user_size") or load_popover_size()
        if manual:
            left, top, right, bottom = _picker_state["area"]
            w, h = _clamp_size(manual[0], manual[1], right-left, bottom-top)
            canvas.configure(height=max(44, h - chrome))
            # Cards were wrapped for the count-derived width; match them to this one.
            if int(w) != _picker_state.get("reflow_w"):
                _reflow_width(w)
            _picker_state["win_size"] = (w, h)
            return w, h

        avail = max(60, ph - chrome)
        ch = max(44, min(content, avail))
        canvas.configure(height=ch)
        h = chrome + ch
        _picker_state["win_size"] = (pw, h)
        return pw, h
    except Exception as e:
        log(f"fit popover error: {e}")
        return None


def _place_popover(win, anchor=None):
    """Place at the user's chosen spot if there is one, otherwise near the cursor."""
    try:
        size = _fit_popover(win) or (POPOVER_W, POPOVER_MAX_H)
        w, h = size
        win.update_idletasks()
        area = _picker_state["area"]
        left, top, right, bottom = area
        saved = _picker_state.get("user_pos") or load_popover_pos()
        if saved:
            x, y = saved
        else:
            ax, ay = anchor or ((left + right) // 2, top + (bottom - top) // 3)
            x, y = ax + 18, ay + 12
            if x + w > right - 12:
                x = ax - w - 18
            if y + h > bottom - 12:
                y = ay - h - 12
        x, y = _clamp_position(area, w, h, x, y)
        win.geometry(f"{w}x{h}+{x}+{y}")
    except Exception as e:
        log(f"place popover error: {e}")


def _resize_popover():
    """Coalesce streamed changes after Tk applies the initial placement."""
    win = _picker_state.get("win")
    if not win or _picker_state.get("resize_job") is not None:
        return

    def fit():
        try:
            size = _fit_popover(win)
            if size is None:
                return
            w, h = size
            x, y = _clamp_position(_picker_state["area"], w, h, win.winfo_x(), win.winfo_y())
            win.geometry(f"{w}x{h}+{x}+{y}")
        finally:
            _picker_state["resize_job"] = None

    _picker_state["resize_job"] = win.after_idle(fit)


def _update_picker(index: int, text: str, *, state="success") -> None:
    """Render one slot without affecting the remaining streams."""
    cards = _picker_state.get("cards") or []
    if not _picker_state.get("win") or not 0 <= index < len(cards):
        return
    card = cards[index]
    enabled = bool(text) and state in ("streaming", "success", "cached")
    card["filled"] = enabled
    local = _picker_state["text"]
    theme = _picker_state["theme"]
    card["state"].configure(text=local(state), **status_style(theme, state))
    if state in ("error", "timeout"):
        text = local("candidate_" + state)
    card["body"].configure(text=text, fg=theme["text"] if enabled else theme["muted"])
    for action in (card["copy"], card["replace"]):
        action.configure(state="normal" if enabled else "disabled")
    _resize_popover()


def _choose_index(index: int) -> None:
    cards = _picker_state.get("cards") or []
    if not 0 <= index < len(cards) or not cards[index]["filled"]:
        return
    text = cards[index]["body"].cget("text")
    draft = _picker_state.get("draft", "")
    _close_picker()
    _apply_choice(draft, text)


def _copy_index(index: int) -> None:
    cards = _picker_state.get("cards") or []
    if not 0 <= index < len(cards) or not cards[index]["filled"]:
        return
    card = cards[index]
    try:
        set_clipboard_text(card["body"].cget("text"))
        card["state"].configure(text=_picker_state["text"]("copied"), **status_style(_picker_state["theme"], "copied"))
    except Exception as e:
        log(f"copy error: {e}")
        show_toast(tr("clipboard_error"), "err")


# ---------------- settings panel ----------------
_settings = {"win": None, "page": "generation", "target": "global", "bench_running": False}


def _open_settings():
    _ui_post(("settings",))


def _close_settings() -> None:
    win = _settings.get("win")
    if win is not None:
        win.destroy()
    _settings["win"] = None
    _settings["refresh_benchmark"] = None


def _model_metric(stats):
    if not stats:
        return tr("unmeasured")
    if not stats.get("ok"):
        return tr("benchmark_failed")
    return f"{stats.get('total_sec', '?')} s  ·  {tr('quality', score=stats.get('quality_score', 0))}"


def _preference(updates):
    ok = save_config(updates)
    if not ok:
        show_toast(tr("save_error"), "warn")
    return ok


def diversify_slots():
    """Spread duplicated answers across models and detail levels.

    Models are made distinct first; the detail level then alternates 简要 / 详细 so
    six answers differ in length as well as in model, instead of six takes of the
    same size. Slots left on "follow global" are pinned, otherwise a later change to
    the global setting would collapse them back together.
    """
    n = active_slots()
    pool = [c["name"] for c in CURATED_MODELS]
    resolved = [(slot_model(i), slot_verbosity(i)) for i in range(n)]
    counts = {}
    for key in resolved:
        counts[key] = counts.get(key, 0) + 1
    duplicated = {k for k, c in counts.items() if c > 1}

    levels = ["简要", "详细"]
    used = []
    changed_m = 0
    changed_v = 0
    for i in range(n):
        cur_model = slot_model(i)
        if resolved[i] in duplicated and not slot_models()[i]:
            # Pin to the effective model so it stops tracking the global setting.
            set_slot_model(i, cur_model)
        if cur_model in used:
            for cand in pool:
                if cand not in used:
                    set_slot_model(i, cand)
                    cur_model = cand
                    changed_m += 1
                    break
        used.append(cur_model)

        # Alternate the length so the answers are not all the same size. Write it
        # explicitly even when it matches the global setting: a slot left on "follow
        # global" would lose the rhythm the moment the global level changed.
        want = levels[i % len(levels)]
        if slot_verbosity_levels()[i] != want:
            set_slot_verbosity(i, want)
            changed_v += 1

    show_toast(tr("diversified", models=changed_m, details=changed_v), "ok")


def _render_settings(root) -> None:
    """One settings window. The three pages preserve the existing config operations."""
    if _settings["win"] is not None:
        _settings["win"].lift()
        return
    win = tk.Toplevel(root)
    _settings["win"] = win
    win.withdraw()
    win.title(tr("settings"))
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.bind("<Escape>", lambda _event: _close_settings())
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    width, height = min(px(win, 570), sw - 20), min(px(win, 810), sh - 32)
    win.geometry(f"{width}x{height}+{(sw-width)//2}+{(sh-height)//2}")
    outer = tk.Frame(win, bg=UI["surface"], highlightthickness=1,
                     highlightbackground=UI["border"])
    outer.pack(fill="both", expand=True)

    head, handles = heading(outer, UI, tr("settings"), subtitle=tr("settings_subtitle"))
    head.pack(fill="x", padx=SPACE["lg"], pady=SPACE["md"])
    button(head, UI, "", _close_settings, compact=True, icon="close").pack(side="right")
    _make_draggable(win, handles, persist=False)
    toolbar_rule(outer, UI).pack(fill="x", padx=SPACE["lg"], pady=(0, SPACE["sm"]))
    nav = tk.Frame(outer, bg=UI["surface"])
    nav.pack(fill="x", padx=SPACE["lg"], pady=(0, SPACE["sm"]))
    flow_buttons(nav, [button(nav, UI, tr(name), lambda name=name: rebuild(name),
                              primary=name == _settings["page"], compact=True)
                       for name in ("generation", "workflow", "appearance")])

    pane = ScrollPane(outer, UI)
    pane.pack(fill="both", expand=True, padx=SPACE["sm"], pady=(0, SPACE["sm"]))
    _settings["scroll"] = pane.canvas

    def rebuild(page=None):
        x, y = win.winfo_x(), win.winfo_y()
        scroll = pane.canvas.yview()[0] if not page else 0.0
        if page:
            _settings["page"] = page
        _close_settings()
        _render_settings(root)
        _settings["win"].geometry(f"+{x}+{y}")
        canvas = _settings["scroll"]
        canvas.update_idletasks()
        canvas.yview_moveto(scroll)

    def note(parent, text, *, fg=None, gap=6):
        tk.Label(parent, text=text, bg=UI["surface2"], fg=fg or UI["muted"],
                 font=(UI["font"], 9), wraplength=width-86, justify="left",
                 anchor="w").pack(fill="x", pady=(0, gap))

    def choose(parent, options, current, callback):
        row = tk.Frame(parent, bg=UI["surface2"])
        row.pack(fill="x", pady=(0, SPACE["sm"]))
        flow_buttons(row, [button(row, UI, title, lambda key=value: callback(key),
                                  primary=value == current, compact=True) for value, title in options])
        return row

    def toggle(parent, title, selected, callback, *, enabled=True):
        def update():
            callback(bool(var.get()))
            rebuild()
        var = tk.BooleanVar(parent, value=selected)
        field = tk.Checkbutton(parent, text=title, variable=var, command=update,
                               bg=UI["surface2"], fg=UI["text"], selectcolor=UI["surface"],
                               activebackground=UI["hover"], activeforeground=UI["text"],
                               disabledforeground=UI["muted"], font=(UI["font"], 10),
                               highlightbackground=UI["surface2"], highlightcolor=UI["accent"],
                               anchor="w", state="normal" if enabled else "disabled")
        field.pack(fill="x", pady=(0, SPACE["xs"]))

    def pref_and_refresh(key, value):
        _preference({key: value})
        rebuild()

    def diversify_and_rebuild():
        diversify_slots()
        rebuild()

    if _settings["page"] == "generation":
        general = section(pane.body, UI, tr("candidate_count"))
        n = active_slots()
        locked = same_model_mode()

        def count(value):
            if set_candidate_count(value):
                _settings["target"] = "global"
            else:
                show_toast(tr("save_error"), "warn")
            rebuild()

        count_row = choose(general, [(i, str(i)) for i in range(1, SLOT_COUNT+1)], n, count)
        if locked:
            for control in count_row.winfo_children():
                control.configure(state="disabled")

        def fixed_mode(value):
            _settings["target"] = "global"
            if not set_same_model_mode(value):
                show_toast(tr("save_error"), "warn")

        toggle(general, tr("same_model"), locked, fixed_mode)
        note(general, tr("same_model_hint"))

        models = section(pane.body, UI, tr("models"))
        current = _settings.get("target", "global")
        if current != "global" and not 0 <= int(current) < n:
            current = "global"
        _settings["target"] = current
        note(models, tr("assign_to"))
        targets = [("global", tr("global"))] + [(i, str(i+1)) for i in range(n)]

        def target(value):
            _settings["target"] = value
            rebuild()

        choose(models, targets, current, target)
        note(models, tr("detail"))
        effective = get_verbosity() if current == "global" else slot_verbosity_levels()[int(current)]
        detail_options = [(value, _detail(value)) for value in (("简要", "详细") if current == "global"
                                                               else ("", "简要", "详细"))]

        def detail(value):
            ok = set_verbosity(value) if current == "global" else set_slot_verbosity(int(current), value)
            if not ok:
                show_toast(tr("save_error"), "warn")
            rebuild()

        choose(models, detail_options, effective, detail)

        def assign(name):
            slot = 0 if locked and current != "global" else current
            if slot == "global":
                ok = set_model(name)
            else:
                ok = set_slot_model(int(slot), name)
            if not ok:
                show_toast(tr("save_error"), "warn")
            # Keep the existing explicit model-selection prewarm. Opening Settings
            # only reads the curated catalog and local metrics.
            if name:
                threading.Thread(target=_warmup, daemon=True).start()
            rebuild()

        names = list(fetch_models())
        current_model = get_model() if current == "global" else slot_models()[0 if locked else int(current)]
        if current != "global":
            names.insert(0, "")
        if current_model not in names:
            names.insert(0, current_model)
        stats = load_model_stats()
        metric = {}
        for name in names:
            selected = current_model == name
            surface = UI["active"] if selected else UI["surface2"]
            row = tk.Frame(models, bg=surface, highlightthickness=1,
                           highlightbackground=UI["active_edge"] if selected else UI["border"])
            row.pack(fill="x", pady=2)
            row.columnconfigure(0, weight=1)
            action = lambda name=name: assign(name)
            label = tk.Button(row, text=name or tr("inherit"), command=action, cursor="hand2",
                              relief="flat", borderwidth=0, highlightthickness=1,
                              highlightbackground=surface, highlightcolor=UI["accent"], anchor="w",
                              font=(UI["font"], 9), bg=surface,
                              fg=UI["accent"] if selected else UI["text"], activeforeground=UI["text"],
                              activebackground=UI["hover"], padx=px(win, 8), pady=px(win, 4))
            label.grid(row=0, column=0, sticky="nsew")
            if name:
                meta = tk.Label(row, text=_model_metric(stats.get(name)), bg=surface, fg=UI["muted"],
                                font=(UI["font"], 8), anchor="e", padx=px(win, 8))
                meta.grid(row=0, column=1, sticky="nsew")
                meta.bind("<Button-1>", lambda _event, action=action: action())
                metric[name] = meta
            label.bind("<Configure>", lambda e, label=label:
                       _wrap_label(label, e.width - px(win, 16)))

        summary = section(pane.body, UI, tr("candidates", count=n))
        resolved = [(slot_model(i), slot_verbosity(i)) for i in range(n)]
        for i, (model, level) in enumerate(resolved):
            note(summary, f"{tr('candidate', number=i+1)}   ·   {model}   ·   {_detail(level)}",
                 fg=UI["text"], gap=3)
        duplicates = {pair for pair in resolved if resolved.count(pair) > 1}
        for model, level in sorted(duplicates):
            slots = "/".join(str(i+1) for i, pair in enumerate(resolved) if pair == (model, level))
            note(summary, tr("duplicates", slots=slots, model=model, detail=_detail(level)), fg=UI["warning"])
        if duplicates:
            button(summary, UI, tr("diversify"), diversify_and_rebuild, compact=True).pack(anchor="w")

        bench = section(pane.body, UI, tr("benchmark"))
        note(bench, tr("benchmark_note"))

        def run_benchmark():
            if _settings["bench_running"]:
                return
            active = list(dict.fromkeys(slot_model(i) for i in range(active_slots())))
            _settings["bench_running"] = True
            trigger.configure(text=tr("benchmark_busy"), state="disabled")

            def job():
                try:
                    data = benchmark_many(active)
                except Exception as exc:
                    log(f"benchmark error: {exc}")
                    data = None
                _ui_post(("settings_bench_done", data))

            threading.Thread(target=job, daemon=True).start()

        busy = _settings["bench_running"]
        trigger = button(bench, UI, tr("benchmark_busy" if busy else "benchmark"), run_benchmark)
        trigger.configure(state="disabled" if busy else "normal")
        trigger.pack(anchor="w")

        def refresh_benchmark(data):
            trigger.configure(text=tr("benchmark"), state="normal")
            for name, label in metric.items():
                label.configure(text=_model_metric((data or {}).get(name)))
        _settings["refresh_benchmark"] = refresh_benchmark

    elif _settings["page"] == "workflow":
        shortcuts = section(pane.body, UI, tr("shortcuts"))
        for key in ("shortcut_optimize", "shortcut_settings", "shortcut_predict"):
            note(shortcuts, tr(key), fg=UI["text"])
        note(shortcuts, tr("side_button"))
        side_options = [("xbutton2", tr("mouse_forward")), ("xbutton1", tr("mouse_back")), ("off", tr("off"))]
        choose(shortcuts, side_options, str(_cfg.get("mouse_side_button", "xbutton2")).lower(),
               lambda value: pref_and_refresh("mouse_side_button", value))
        toggle(shortcuts, tr("consume_side"),
               str(_cfg.get("swallow_side_button", True)).lower() not in ("0", "false", "no"),
               lambda value: _preference({"swallow_side_button": value}))
        note(shortcuts, tr("restart_shortcuts"))

        capsule = section(pane.body, UI, tr("capsule"))
        note(capsule, tr("capsule_hint"))
        toggle(capsule, tr("capsule"), _boolean_setting("chip_enabled"), _set_capsule_enabled, enabled=UIA_OK)
        toggle(capsule, tr("hover_only"), CHIP_HOVER_ONLY, _set_capsule_hover, enabled=UIA_OK)
        note(capsule, tr("voice_unavailable"))

        prediction = section(pane.body, UI, tr("prediction"))
        note(prediction, tr("prediction_hint"))
        toggle(prediction, tr("prediction"), predict_is_on(), _toggle_predict)

    else:
        language = section(pane.body, UI, tr("language"))
        note(language, tr("language_note"))
        choose(language, [(key, tr(label)) for key, label in
                          (("en", "english"), ("zh-CN", "chinese"), ("system", "system"))],
               _cfg.get("language", "zh-CN"), lambda value: apply_appearance("language", value, rebuild))
        theme = section(pane.body, UI, tr("theme"))
        choose(theme, [(key, tr(key)) for key in ("light", "dark")],
               _cfg.get("theme", "light"), lambda value: apply_appearance("theme", value, rebuild))

    win.deiconify()
    win.lift()


def set_appearance(key, value):
    global UI_LANGUAGE
    if not _preference({key: value}):
        return False
    UI_LANGUAGE = resolve_language(_cfg.get("language"))
    UI.update(palette(_cfg.get("theme"), UI_LANGUAGE))
    return True


def apply_appearance(key, value, rebuild):
    if not set_appearance(key, value):
        return
    # Keep any in-flight picker and its model text. Desktop preferences change in
    # Settings immediately and on the next picker or prediction window.
    capsule = _chip.get("canvas")
    if capsule:
        capsule.family = UI["font"]
        capsule._leave()
    rebuild()


def _on_bench_done(data) -> None:
    _settings["bench_running"] = False
    refresh = _settings.get("refresh_benchmark")
    if refresh:
        refresh(data)
    show_toast(tr("benchmark_done" if data is not None else "benchmark_failed"),
               "ok" if data is not None else "err")


def _toggle_predict(want: bool) -> None:
    """Use the existing prediction session and persist the toggle."""
    if not _preference({"predict_enabled": want}):
        return
    predictor = ensure_predictor() if want else _predictor
    if predictor is None:
        if want:
            show_toast(tr("prediction_unavailable"), "warn")
    elif want:
        predictor.open_session()
    else:
        predictor.close_session()


# ---------------- prediction trigger ----------------
# Nothing fires automatically: prediction costs a model call per request, so it runs
# only when the user asks for it (Ctrl+Shift+Alt+I), and only while the toggle is on.
_pred_state = {"win": None}


def _run_prediction() -> None:
    """One prediction on demand. This is the only entry point that spends tokens."""
    if not predict_is_on():
        show_toast(tr("prediction_off"), "warn")
        return
    p = ensure_predictor()
    if p is None:
        show_toast(tr("prediction_unavailable"), "err")
        return

    show_toast(tr("predicting"), "info")

    def job():
        try:
            text = p.predict()
        except Exception as e:
            log(f"predict run failed: {type(e).__name__}: {e}")
            text = ""
        _ui_post(("prediction", text))

    threading.Thread(target=job, daemon=True).start()


def _close_prediction() -> None:
    win = _pred_state.get("win")
    if win is not None:
        try:
            win.destroy()
        except Exception:
            pass
    _pred_state["win"] = None


def _render_prediction(text: str) -> None:
    """Show the predicted next prompt with copy / insert actions."""
    _close_prediction()
    root = _ui_root
    if root is None:
        return
    win = tk.Toplevel(root)
    _pred_state["win"] = win
    win.overrideredirect(True)
    win.configure(bg=UI["surface"])
    win.attributes("-topmost", True)

    outer = tk.Frame(win, bg=UI["surface"], highlightthickness=1,
                     highlightbackground=UI["border"])
    outer.pack(fill="both", expand=True)

    head, _handles = heading(outer, UI, tr("next_message"))
    head.pack(fill="x", padx=SPACE["md"], pady=SPACE["sm"])
    button(head, UI, "", _close_prediction, compact=True, icon="close").pack(side="right")

    if not text:
        tk.Label(outer, text=tr("no_prediction"),
                 bg=UI["surface"], fg=UI["muted"], font=(UI["font"], 9),
                 wraplength=POPOVER_W - 40, justify="left", anchor="w").pack(
            fill="x", padx=12, pady=(2, 10))
    else:
        tk.Label(outer, text=text, bg=UI["surface"], fg=UI["text"],
                 font=(UI["font"], 9), wraplength=POPOVER_W - 40,
                 justify="left", anchor="w").pack(fill="x", padx=12, pady=(2, 8))
        btns = tk.Frame(outer, bg=UI["surface"])
        btns.pack(fill="x", padx=12, pady=(0, 10))

        def copy_it():
            try:
                set_clipboard_text(text)
                show_toast(tr("copied"), "ok")
            except Exception as e:
                log(f"prediction copy failed: {e}")

        def insert_it():
            try:
                set_clipboard_text(text)
                time.sleep(0.05)
                tap_ctrl(VK_V)
                _close_prediction()
            except Exception as e:
                log(f"prediction insert failed: {e}")

        button(btns, UI, tr("insert"), insert_it, primary=True).pack(side="right")
        button(btns, UI, tr("copy"), copy_it).pack(side="right", padx=(0, SPACE["sm"]))

    win.update_idletasks()
    w = POPOVER_W
    h = max(90, win.winfo_reqheight())
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    pos = _cursor_pos() or (sw // 2, sh // 3)
    x = min(max(8, pos[0] - w // 2), sw - w - 8)
    y = min(max(8, pos[1] + 24), sh - h - 8)
    win.geometry(f"{w}x{h}+{x}+{y}")
    _make_noactivate(win)
    win.lift()


def _set_capsule_enabled(value, *, hide=None):
    global CHIP_ENABLED
    if not _preference({"chip_enabled": value}):
        return
    CHIP_ENABLED = value and UIA_OK
    if CHIP_ENABLED:
        _start_chip_watcher()
    else:
        (hide or _chip_hide)()


def _set_capsule_hover(value):
    global CHIP_HOVER_ONLY
    if _preference({"chip_hover_only": value}):
        CHIP_HOVER_ONLY = value


def _on_chip_track(root, found) -> None:
    def cool(cooling):
        canvas = _chip.get("canvas")
        if canvas and canvas.cooldown != cooling:
            canvas.cooldown = cooling
            canvas.paint()
    _track_capsule(found, ensure=lambda: _render_chip(root), show=_chip_show, hide=_chip_hide,
                   cool=cool, picker_open=lambda: _picker_state.get("win") is not None)


def _track_capsule(found, *, ensure, show, hide, cool, picker_open) -> None:
    """Hover-intent gate. Four conditions must all hold before the pill appears.

    Diagnosed from the run log: 40 rapid re-shows at 1-4s intervals, each at a new
    position. The cause was that hiding cleared the dwell timer, so a pointer still
    resting in the field re-armed and re-fired 0.28s later, forever.

    Conditions (all required, in this order):
      1. Stillness — the pointer must not have moved more than CHIP_MOVE_TOLERANCE px
         during the dwell window. Sweeping across the field never triggers.
      2. Dwell — that stillness must last CHIP_DWELL_SEC.
      3. Cooldown — after a hide, the pointer must leave the field and stay out for
         CHIP_REARM_SEC, or move to a clearly different spot, before re-arming.
      4. Target validity — an editable field must be focused, not excluded, no popover.
    """
    if not CHIP_ENABLED:
        hide()
        return
    if _chip.get("win") is None:
        ensure()
    if not found:
        hide()
        _chip["in_field"] = False
        return
    rect, hwnd = found
    if picker_open():
        hide()
        return
    proc = _proc_name_of(hwnd)
    if _is_excluded(proc):
        hide()
        _chip["excluded"] = proc
        return
    _chip["excluded"] = None
    _chip["hwnd"] = hwnd

    if not CHIP_HOVER_ONLY:
        show(rect)
        return

    now = time.time()
    cool(now < _chip["cooldown_until"])
    pos = _cursor_pos()
    if not pos:
        hide()
        return
    x, y = pos
    inside_field = _point_in_rect(x, y, rect, pad=4)
    inside_pill = _point_in_rect(x, y, _chip.get("pill_rect"), pad=10)

    # ---- visible: sticky logic with safe-triangle corridor
    if _chip["visible"]:
        if inside_field or inside_pill or _point_in_safe_triangle(x, y, rect):
            _chip["leave_at"] = None
            _chip["rect"] = rect
            return
        if _chip.get("leave_at") is None:
            _chip["leave_at"] = now + CHIP_LEAVE_GRACE
            return
        if now < _chip["leave_at"]:
            return
        _chip["cooldown_until"] = now + CHIP_REARM_SEC
        hide()
        _chip["in_field"] = False
        _chip["dwell_since"] = None
        _chip["dwell_origin"] = None
        return

    # ---- not visible
    if not inside_field:
        _chip["in_field"] = False
        _chip["dwell_since"] = None
        _chip["dwell_origin"] = None
        return

    _chip["in_field"] = True

    # Cooldown: after a hide, the same spot stays quiet for a while. Leaving the field
    # does NOT clear it — only genuine distance from where it hid does, so re-entering
    # at the same place cannot re-fire immediately.
    cd = _chip.get("cooldown_until") or 0.0
    if now < cd:
        last = _chip.get("last_hide_point")
        moved_far = last and (abs(x - last[0]) + abs(y - last[1])) >= CHIP_REARM_DISTANCE
        if not moved_far:
            _chip["dwell_since"] = None
            _chip["dwell_origin"] = (x, y)
            return
        # Moved far enough: this is a fresh, deliberate hover.
        _chip["cooldown_until"] = 0.0

    # Stillness: reset the dwell timer whenever the pointer moves beyond tolerance.
    origin = _chip.get("dwell_origin")
    if origin is None or (abs(x - origin[0]) + abs(y - origin[1])) > CHIP_MOVE_TOLERANCE:
        _chip["dwell_origin"] = (x, y)
        _chip["dwell_since"] = now
        return
    if _chip.get("dwell_since") is None:
        _chip["dwell_since"] = now
        return
    if now - _chip["dwell_since"] < CHIP_DWELL_SEC:
        return
    show(rect)


def _point_in_rect(x, y, rect, pad: int = 0) -> bool:
    if not rect:
        return False
    try:
        l, t, r, b = rect
        return (l - pad) <= x <= (r + pad) and (t - pad) <= y <= (b + pad)
    except Exception:
        return False


def _point_in_safe_triangle(x, y, rect) -> bool:
    """Safe-triangle test between the pointer's entry point and the pill.

    When the pointer heads from the field toward the pill, the shortest path can clip
    outside both boxes and kill the pill mid-reach. Menus solve this by treating the
    triangle spanned by the pointer and the target's near edge as "still inside"
    (Smashing Magazine, "Better Context Menus With Safe Triangles"). The reference
    implementation found a curved path works even better than a straight triangle, so
    the corridor here is the triangle inflated by a few pixels.
    """
    pr = _chip.get("pill_rect")
    anchor = _chip.get("anchor_point")
    if not pr or not anchor:
        return False
    ax, ay = anchor
    # Target edge facing the anchor.
    tx = pr[0] if ax < pr[0] else (pr[2] if ax > pr[2] else ax)
    ty = pr[1] if ay < pr[1] else (pr[3] if ay > pr[3] else ay)
    # Triangle: anchor, and the target edge's two corners.
    p1 = (ax, ay)
    p2 = (pr[0], pr[1])
    p3 = (pr[2], pr[1]) if abs(ty - pr[1]) < abs(ty - pr[3]) else (pr[2], pr[3])
    p4 = (pr[0], pr[3]) if p3 == (pr[2], pr[3]) else (pr[0], pr[1])

    def sign(ax_, ay_, bx, by, cx, cy):
        return (ax_ - cx) * (by - cy) - (bx - cx) * (ay_ - cy)

    def in_tri(px, py, a, b, c):
        d1 = sign(px, py, a[0], a[1], b[0], b[1])
        d2 = sign(px, py, b[0], b[1], c[0], c[1])
        d3 = sign(px, py, c[0], c[1], a[0], a[1])
        has_neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
        has_pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
        return not (has_neg and has_pos)

    # Inflate by treating the two halves of the target edge separately.
    return (in_tri(x, y, p1, p2, p3) or in_tri(x, y, p1, p3, p4)
            or _point_in_rect(x, y, pr, pad=12))


def _cursor_in_rect(rect) -> bool:
    try:
        pos = _cursor_pos()
        if not pos:
            return False
        x, y = pos
        # Keep showing while the pointer is on the pill itself, so it does not vanish
        # the moment the user moves toward it.
        pr = _chip.get("pill_rect")
        if pr and (pr[0] - 6) <= x <= (pr[2] + 6) and (pr[1] - 6) <= y <= (pr[3] + 6):
            return True
        l, t, r, b = rect
        return (l - 4) <= x <= (r + 4) and (t - 4) <= y <= (b + 4)
    except Exception:
        return False


_proc_cache = {}


def _proc_name_of(hwnd) -> str:
    """Executable name owning a window, lowercased (cached per hwnd)."""
    if not hwnd:
        return ""
    if hwnd in _proc_cache:
        return _proc_cache[hwnd]
    name = ""
    try:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value:
            import subprocess
            out = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid.value}", "/FO", "CSV", "/NH"],
                capture_output=True, text=True, timeout=3,
                creationflags=0x08000000)
            line = (out.stdout or "").strip().splitlines()
            if line:
                name = line[0].split(",")[0].strip('"').lower()
    except Exception:
        name = ""
    _proc_cache[hwnd] = name
    return name


def _is_excluded(proc: str) -> bool:
    """True when this process must not show the chip (Edge conflicts with it)."""
    if not proc:
        return False
    for pat in CHIP_EXCLUDE:
        if pat and pat in proc:
            return True
    return False


def _render_progress(root, message: str) -> None:
    """Small persistent status chip shown right after startup/trigger."""
    _ui_post(("toast", message, "info"))

# ---------------- Edge-style in-box chip ----------------
# Three independent controls share the existing focused-field tracking and fade lifecycle.
_chip = {"win": None, "visible": False, "rect": None, "hwnd": None,
         "last_text": "", "pill_rect": None, "excluded": None,
         "enter_at": None, "leave_at": None, "anchor_point": None,
         "in_field": False, "dwell_since": None, "dwell_origin": None,
         "cooldown_until": 0.0, "last_hide_point": None, "busy": set()}


def _is_editable(ctrl) -> bool:
    """True when the focused control looks like a text input we can assist."""
    try:
        ct = ctrl.ControlTypeName
        if ct not in ("EditControl", "DocumentControl"):
            return False
        r = ctrl.BoundingRectangle
        # skip tiny/hidden fields; require a usable writing area
        return r.width() > 120 and r.height() > 18
    except Exception:
        return False


def _read_focus(diag: dict = None):
    """Locate the caret in the focused text field.

    Returns (rect, hwnd) where rect is the editable field's box, or None.
    Chromium browsers expose no child focus hwnd, so the caret is taken from the
    TextPattern selection rect instead of GetGUIThreadInfo.
    """
    if not UIA_OK:
        return None
    try:
        ctrl = auto.GetFocusedControl()
        own_focus = False
        if ctrl is not None:
            try:
                own_focus = _is_own_hwnd(ctrl.NativeWindowHandle)
            except Exception:
                own_focus = False
        if ctrl is None or own_focus:
            if diag is not None:
                diag["last_reason"] = "own-window" if own_focus else "no-focus"
                if ctrl is not None:
                    diag["last_type"] = ctrl.ControlTypeName
            # Our own pill can hold focus (it is NOACTIVATE, but UIA may still report it),
            # and self-drawn apps report no editable node at all. Either way, try the
            # foreground window's composer fallback before giving up.
            fg = user32.GetForegroundWindow()
            approx = _qt_fallback_rect(fg)
            if approx:
                if diag is not None:
                    diag["last_reason"] = "qt-fallback"
                return approx, fg
            return None
        if diag is not None:
            diag["last_type"] = ctrl.ControlTypeName

        # Walk up a few levels: Chromium often focuses a leaf inside the real editor.
        node = ctrl
        for depth in range(5):
            if node is None:
                break
            try:
                if _is_own_hwnd(node.NativeWindowHandle):
                    # Skip our own windows and keep climbing to the app underneath.
                    node = node.GetParentControl()
                    continue
            except Exception:
                pass
            rect = _editor_rect(node)
            if rect:
                if diag is not None:
                    diag["last_reason"] = f"hit(d{depth})"
                return rect, node.NativeWindowHandle
            try:
                node = node.GetParentControl()
            except Exception:
                break
        if diag is not None:
            diag["last_reason"] = "no-caret"
        # Self-drawn apps (Qt shells such as WeChat) expose no editable node at all.
        # Fall back to the window's composer strip so the app stays usable.
        fg = user32.GetForegroundWindow()
        approx = _qt_fallback_rect(fg)
        if approx:
            if diag is not None:
                diag["last_reason"] = "qt-fallback"
            return approx, fg
        return None
    except Exception as e:
        log(f"read_focus error: {type(e).__name__}: {e}")
        if diag is not None:
            diag["last_reason"] = "error"
        return None


def _editor_rect(node):
    """Return the field box for a node that exposes an editable text area, else None.

    A page-level DocumentControl also reports TextPattern and a huge bounding box
    (measured here: 2547x1371, i.e. the whole viewport). Accepting that made every
    point on the page count as "inside the field", which is why the pill fired
    outside the composer. Such containers are rejected below.
    """
    try:
        ct = node.ControlTypeName
        if ct not in ("EditControl", "DocumentControl", "PaneControl", "GroupControl"):
            return None
        box = node.BoundingRectangle
        bw, bh = box.width(), box.height()
        if bw <= 120 or bh <= 18:
            return None

        # Reject containers that swallow the page or most of the screen.
        if _is_oversized_box(box):
            return None

        # Prefer the caret rect from TextPattern: it proves the node is really editable.
        try:
            tp = node.GetPattern(auto.PatternId.TextPattern)
        except Exception:
            tp = None
        if tp:
            try:
                sel = tp.GetSelection()
                if sel:
                    rects = sel[0].GetBoundingRectangles()
                    if rects:
                        r = rects[0]
                        if r.width() >= 0 and r.height() > 8:
                            return (box.left, box.top, box.right, box.bottom)
            except Exception:
                pass
        # Fallback: a plainly editable control with a sane box.
        if ct in ("EditControl", "DocumentControl"):
            return (box.left, box.top, box.right, box.bottom)
    except Exception:
        pass
    return None


def _is_oversized_box(box) -> bool:
    """True when a control's box is too large to be a real text field.

    Guards against page-level DocumentControls and similar containers.
    """
    try:
        bw, bh = box.width(), box.height()
        # Absolute limits: a composer is never 1800px wide AND 900px tall.
        if bw > CHIP_FIELD_MAX_W or bh > CHIP_FIELD_MAX_H:
            return True
        # Relative limit: more than ~40% of the screen area is a page, not a field.
        sw = user32.GetSystemMetrics(0)
        sh = user32.GetSystemMetrics(1)
        if sw > 0 and sh > 0 and (bw * bh) > (sw * sh * 0.40):
            return True
    except Exception:
        pass
    return False


def _is_own_hwnd(hwnd) -> bool:
    """True when the hwnd belongs to this process (our chip or popover)."""
    try:
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value == os.getpid()
    except Exception:
        return False


def _qt_fallback_rect(hwnd):
    """Approximate composer box for self-drawn apps that expose no edit control.

    WeChat renders everything inside one MMUIRenderSubWindowHW pane, so UI Automation
    reports no EditControl and no TextPattern anywhere in the window. Rather than leave
    the app unusable, fall back to the region where the composer actually sits.

    Measured on WeChat 4.x (window 1405x878 at 1040,213): the chat composer occupies the
    lower-left of the message pane — roughly 18%-62% across and 73%-92% down. The right
    side at that height is the article/notification pane, not a text field.
    """
    try:
        if not hwnd or not _is_selfdrawn_app(hwnd):
            return None
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        if w < 300 or h < 300:
            return None
        left = r.left + int(w * 0.13)
        right = r.left + int(w * 0.55)
        top = r.top + int(h * 0.73)
        bottom = r.top + int(h * 0.92)
        if right - left < 200 or bottom - top < 40:
            return None
        return (left, top, right, bottom)
    except Exception:
        return None


def _is_selfdrawn_app(hwnd) -> bool:
    """True for apps that draw their own UI (Qt / custom shells) with no edit control."""
    try:
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        name = (cls.value or "").lower()
        for pat in QT_FALLBACK_CLASSES:
            if pat and pat in name:
                return True
    except Exception:
        pass
    return False


_com_tls = threading.local()


def _ensure_com() -> None:
    """Initialise COM (apartment threaded) once per worker thread."""
    if getattr(_com_tls, "done", False):
        return
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    except Exception:
        pass
    _com_tls.done = True


_chip_watch_thread = None


def _start_chip_watcher():
    global _chip_watch_thread
    if UIA_OK and (_chip_watch_thread is None or not _chip_watch_thread.is_alive()):
        _chip_watch_thread = threading.Thread(target=_chip_watch_loop, daemon=True)
        _chip_watch_thread.start()


def _chip_watch_loop() -> None:
    """Poll the focused control and tell the UI thread where to park the chip."""
    if not UIA_OK:
        return
    stats = {"polls": 0, "hits": 0, "errs": 0}
    last_report = time.time()
    # The library's initialiser must wrap the whole loop (context manager), not be entered
    # by hand: COM has to stay initialised for the life of the thread.
    with auto.UIAutomationInitializerInThread(debug=False):
        while True:
            if not CHIP_ENABLED:
                time.sleep(0.45)
                continue
            try:
                stats["polls"] += 1
                found = _read_focus(stats)
                if found:
                    stats["hits"] += 1
                _ui_post(("chip_track", found))
            except Exception as e:
                stats["errs"] += 1
                log(f"chip watch error: {type(e).__name__}: {e}")
            if time.time() - last_report > 60:
                log(f"chip watch: polls={stats['polls']} hits={stats['hits']} errs={stats['errs']} "
                    f"last={stats.get('last_type','-')}/{stats.get('last_reason','-')} "
                    f"excluded={_chip.get('excluded')}")
                stats = {"polls": 0, "hits": 0, "errs": 0}
                last_report = time.time()
            # Hover-only mode needs a faster tick so the pill appears/disappears promptly.
            time.sleep(CHIP_POLL_SEC if not CHIP_HOVER_ONLY else min(CHIP_POLL_SEC, 0.08))


def _render_chip(root) -> None:
    """Keep the Win32-owned window and draw its controls as one compact canvas."""
    win = tk.Toplevel(root)
    win.withdraw()
    win.overrideredirect(True)
    win.attributes("-topmost", True)

    def hide_hint():
        hint = _chip.pop("hint", None)
        if hint is not None:
            hint.destroy()

    def show_hint(message):
        if not _chip["visible"] or _chip.get("hiding"):
            return
        hint = tk.Toplevel(win)
        hint.withdraw()
        hint.overrideredirect(True)
        hint.attributes("-topmost", True)
        hint.configure(bg=UI["surface"])
        body = card(hint, UI, padx=0, pady=0)
        label = tk.Label(body, text=message, bg=UI["surface2"], fg=UI["text"],
                         font=(UI["font"], 9), padx=px(win, 3), pady=px(win, 2),
                         wraplength=px(win, 240), justify="left")
        label.pack()
        hint.update_idletasks()
        area = _work_area(win, (win.winfo_x(), win.winfo_y()))
        x, y = _clamp_position(area, hint.winfo_reqwidth(), hint.winfo_reqheight(),
                               win.winfo_x(), win.winfo_y()-hint.winfo_reqheight()-px(win, 4))
        hint.geometry(f"+{x}+{y}")
        _make_noactivate(hint)
        _chip["hint"] = hint
        hint.deiconify()

    canvas = Capsule(win, tr, {"voice_unavailable": _chip_dictate, "optimize": _chip_rewrite,
                               "settings": _open_settings},
                     width=px(win, CHIP_W), height=px(win, CHIP_H), show_hint=show_hint, hide_hint=hide_hint,
                     family=UI["font"])
    canvas.optimizing = bool(_chip["busy"])
    canvas.pack()
    _chip.update(win=win, canvas=canvas)
    _protect_focus(win)
    _apply_round_region(win, canvas.w, canvas.h)
    win.bind("<Map>", lambda event: _apply_round_region(win, canvas.w, canvas.h)
             if event.widget is win else None, add="+")


def _apply_round_region(win, w: int, h: int) -> None:
    """Clip the window to a capsule shape so its corners are truly transparent."""
    try:
        win.update_idletasks()
        hwnd = int(win.wm_frame(), 16)
        rgn = gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, h, h)
        if rgn:
            user32.SetWindowRgn(hwnd, rgn, True)
            # SetWindowRgn takes ownership of the region; do not delete it.
    except Exception as e:
        log(f"round region failed: {e}")


def protect_native_window(hwnd):
    """Apply the same non-activation policy to either frontend's HWND."""
    GWL_EXSTYLE = -20
    WS_EX_NOACTIVATE = 0x08000000
    WS_EX_TOOLWINDOW = 0x00000080
    cur = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, cur | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)


def _make_noactivate(win) -> None:
    try:
        win.update_idletasks()
        protect_native_window(int(win.wm_frame(), 16))
    except Exception as e:
        log(f"noactivate failed: {e}")


def _protect_focus(win):
    _make_noactivate(win)
    win.bind("<Map>", lambda event: _make_noactivate(win) if event.widget is win else None, add="+")


def _chip_show(rect) -> None:
    """Park the pill above the pointer the first time, then keep it still so it can be clicked.

    Re-parking on every poll would make the pill flee the cursor — the user could never
    reach it. So the position is chosen once per appearance and only re-chosen after the
    pill has been hidden.
    """
    win = _chip.get("win")
    if not win or not rect:
        return
    try:
        if _chip["visible"] and _chip.get("pill_rect"):
            # Already shown: hold position, just remember the field for hover checks.
            _chip["rect"] = rect
            return

        pos = _cursor_pos() or ((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)
        mx, my = pos
        area = _work_area(win, pos)
        left, top, right, bottom = area
        canvas = _chip["canvas"]
        unit = min(ui_scale(win), (right-left-16)/CHIP_W, (bottom-top-16)/CHIP_H)
        cw, ch = round(CHIP_W * unit), round(CHIP_H * unit)
        changed_size = (canvas.w, canvas.h) != (cw, ch)
        canvas.set_size(cw, ch)
        y = my - ch - px(win, 12)
        if y < top + 8:
            y = my + px(win, 20)
        x, y = _clamp_position(area, cw, ch, mx - cw // 2, y)
        win.geometry(f"{cw}x{ch}+{x}+{y}")
        if changed_size:
            _apply_round_region(win, cw, ch)
        canvas.cooldown = False
        canvas.paint()
        _make_noactivate(win)
        win.deiconify()
        win.lift()
        _chip["visible"] = True
        _chip["rect"] = rect
        _chip["pill_rect"] = (x, y, x + cw, y + ch)
        # Anchor for the safe-triangle corridor: where the pointer was when it appeared.
        _chip["anchor_point"] = (mx, my)
        _fade_in(win)
        log(f"chip shown at ({x},{y})")
    except Exception as e:
        log(f"chip show error: {e}")


def _fade_in(win, step: float = 0.12) -> None:
    """Short opacity ramp — Edge's bubble fades in rather than popping."""
    try:
        target = CHIP_ALPHA
        def run(a=0.0):
            try:
                if _chip.get("hiding"):
                    return
                a2 = min(target, a + step)
                win.attributes("-alpha", a2)
                if a2 < target:
                    win.after(16, lambda: run(a2))
            except Exception:
                pass
        run(0.0)
    except Exception:
        pass


def _fade_out_then_hide(win) -> None:
    """Fade out, then withdraw."""
    try:
        def run(a=CHIP_ALPHA):
            try:
                a2 = max(0.0, a - 0.15)
                win.attributes("-alpha", a2)
                if a2 > 0.01:
                    win.after(16, lambda: run(a2))
                else:
                    win.withdraw()
                    _chip.update(visible=False, hiding=False)
                    _chip["enter_at"] = None
                    _chip["leave_at"] = None
            except Exception:
                try:
                    win.withdraw()
                    _chip.update(visible=False, hiding=False)
                except Exception:
                    pass
        run()
    except Exception:
        pass


def _chip_hide() -> None:
    win = _chip.get("win")
    if not win or not _chip["visible"] or _chip.get("hiding"):
        return
    try:
        _chip["hiding"] = True
        _chip["canvas"]._leave()
        # Remember the spot the pill occupied, so hovering there again stays quiet.
        # Using the pill's own anchor (not the pointer's exit point) is what makes the
        # cooldown meaningful: the user returns to the same place, not the same exit path.
        _chip["last_hide_point"] = _chip.get("anchor_point")
        _fade_out_then_hide(win)
    except Exception:
        pass


def _chip_dictate() -> None:
    """Describe the disabled Voice control without initiating capture."""
    show_toast(tr("voice_unavailable"), "info")


def _begin_capsule_rewrite(hide, defer) -> None:
    """Select the focused editor and let the existing worker run."""
    if _chip.get("hiding") or _chip["busy"]:
        return
    try:
        hide()
        tap_ctrl(0x41)  # Ctrl+A
        defer(150, lambda: threading.Thread(target=process_selection, daemon=True).start())
    except Exception as e:
        log(f"chip rewrite error: {e}")


def _chip_rewrite() -> None:
    _begin_capsule_rewrite(_chip_hide, _chip["win"].after)


# ---------------- mouse side-button hook ----------------
def _mouse_proc(nCode, wParam, lParam):
    """Low-level mouse hook: fire on configured side button, and swallow it so no navigation happens."""
    global _last_side_fire
    handled = False
    try:
        if nCode == HC_ACTION and wParam in (WM_XBUTTONDOWN, WM_XBUTTONUP) and MOUSE_SIDE_BUTTON != "off":
            info = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            which = (info.mouseData >> 16) & 0xFFFF
            want = XBUTTON1 if MOUSE_SIDE_BUTTON == "xbutton1" else XBUTTON2
            if which == want:
                handled = True  # swallow both DOWN and UP -> browser never navigates
                if wParam == WM_XBUTTONDOWN:
                    now = time.time()
                    if now - _last_side_fire > 0.8:  # debounce: ignore double-fire
                        _last_side_fire = now
                        threading.Thread(target=process_selection, daemon=True).start()
    except Exception as e:
        log(f"mouse hook error: {e}")
    if handled and SWALLOW_SIDE_BUTTON:
        # Returning non-zero stops the event from reaching the app -> no forward/back navigation.
        return 1
    return user32.CallNextHookEx(_mouse_hook, nCode, wParam, lParam)

_mouse_proc_c = HOOKPROC(_mouse_proc)

def start_mouse_hook() -> bool:
    global _mouse_hook
    if MOUSE_SIDE_BUTTON == "off":
        return False
    # GetModuleHandleW(NULL) -> the process module, needed for WH_MOUSE_LL.
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    hmod = kernel32.GetModuleHandleW(None)
    _mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, _mouse_proc_c, hmod, 0)
    if not _mouse_hook:
        log(f"SetWindowsHookExW failed: {ctypes.get_last_error()}")
        return False
    log(f"mouse hook armed on {MOUSE_SIDE_BUTTON}")
    return True

def stop_mouse_hook() -> None:
    global _mouse_hook
    if _mouse_hook:
        user32.UnhookWindowsHookEx(_mouse_hook)
        _mouse_hook = wintypes.HHOOK()

# ---------------- optimizer prompt ----------------
def load_style_profile() -> str:
    try:
        with open(STYLE_PROFILE_PATH, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""

def record_history(draft: str, optimized: str) -> None:
    """Sample recent drafts + results locally so style habits can be mined later."""
    if not HISTORY_ENABLED:
        return
    try:
        os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
        entry = {"ts": datetime.now().isoformat(timespec="seconds"),
                 "draft": draft[:2000], "result": optimized[:2000]}
        with open(HISTORY_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        # cap the file to the most recent 500 entries
        try:
            with open(HISTORY_PATH, "r", encoding="utf-8") as f:
                lines = f.readlines()
            if len(lines) > 500:
                with open(HISTORY_PATH, "w", encoding="utf-8") as f:
                    f.writelines(lines[-500:])
        except Exception:
            pass
    except Exception:
        pass


# ---------------- result cache ----------------
# Without this, re-running the same draft with the same settings paid for the same
# generation again. The key covers everything that shapes the answer, so a cache hit can
# only ever return text the model would have produced for this exact request:
#   draft text + rewrite angle + verbosity + model + style profile + request shape.
CACHE_PATH = os.environ.get(
    "PROMPT_OPT_CACHE",
    os.path.join(os.path.expanduser("~"), ".prompt-optimizer", "result_cache.json"))
CACHE_ENABLED = os.environ.get(
    "PROMPT_OPT_CACHE_ENABLED",
    str(_cfg.get("cache_enabled", True))).lower() not in ("0", "false", "no")
CACHE_TTL_DAYS = int(_cfg.get("cache_ttl_days", 14))
CACHE_MAX = int(_cfg.get("cache_max_entries", 300))

_result_cache = {"loaded": False, "entries": {}}
_cache_lock = threading.Lock()
_cache_stats = {"hit": 0, "miss": 0, "stored": 0}


def _cache_norm(text: str) -> str:
    """Canonical form of a draft: line endings unified, trailing blanks trimmed.

    Only outer and trailing whitespace is normalised — internal spacing is left alone so
    two different code snippets cannot collide.
    """
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in t.split("\n")).strip()


def result_cache_key(draft: str, angle: str, verbosity: str, model: str,
                     style: str = "", shape: str = "") -> str:
    """Stable cache key for one (draft, direction, settings) combination."""
    parts = [
        _cache_norm(draft),
        f"angle={angle}",
        f"verbosity={verbosity}",
        f"model={model}",
        f"shape={shape}",
        f"style={hashlib.sha256((style or '').encode('utf-8')).hexdigest()[:16]}",
    ]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def _cache_load():
    if not _result_cache["loaded"]:
        entries = {}
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                obj = json.load(f)
            if isinstance(obj, dict) and isinstance(obj.get("entries"), dict):
                entries = obj["entries"]
        except FileNotFoundError:
            pass
        except Exception as e:
            log(f"cache load failed: {type(e).__name__}: {e}")
        _result_cache["entries"] = entries
        _result_cache["loaded"] = True
    return _result_cache["entries"]


def cache_get(key: str):
    """Return the cached text for this key, or None. Expired entries are ignored."""
    if not CACHE_ENABLED:
        return None
    with _cache_lock:
        entry = _cache_load().get(key)
        if not entry:
            _cache_stats["miss"] += 1
            return None
        ts = entry.get("ts", 0)
        if CACHE_TTL_DAYS > 0 and (time.time() - ts) > CACHE_TTL_DAYS * 86400:
            _result_cache["entries"].pop(key, None)
            _cache_stats["miss"] += 1
            return None
        text = (entry.get("text") or "").strip()
        if not text:
            _cache_stats["miss"] += 1
            return None
        _cache_stats["hit"] += 1
        return text


def cache_put(key: str, text: str, meta: dict = None) -> None:
    """Store one result and persist, pruning the oldest entries past CACHE_MAX."""
    if not CACHE_ENABLED or not (text or "").strip():
        return
    with _cache_lock:
        entries = _cache_load()
        entry = {"text": text, "ts": time.time()}
        if meta:
            entry.update({k: v for k, v in meta.items() if k != "text"})
        entries[key] = entry
        if len(entries) > CACHE_MAX:
            ordered = sorted(entries.items(), key=lambda kv: kv[1].get("ts", 0))
            for old_key, _ in ordered[:len(entries) - CACHE_MAX]:
                entries.pop(old_key, None)
        try:
            os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
            tmp = CACHE_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "entries": entries}, f, ensure_ascii=False)
            os.replace(tmp, CACHE_PATH)
            _cache_stats["stored"] += 1
        except Exception as e:
            log(f"cache write failed: {type(e).__name__}: {e}")


def cache_clear() -> int:
    """Drop every cached result. Returns how many entries were removed."""
    with _cache_lock:
        entries = _cache_load()
        n = len(entries)
        entries.clear()
        try:
            os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
            with open(CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "entries": {}}, f)
        except Exception:
            pass
    log(f"cache cleared ({n} entries)")
    return n


def cache_stats() -> dict:
    with _cache_lock:
        n = len(_cache_load())
    return {"entries": n, "hit": _cache_stats["hit"],
            "miss": _cache_stats["miss"], "stored": _cache_stats["stored"],
            "enabled": CACHE_ENABLED}


OPTIMIZER_SYSTEM = """You are an inline prompt intelligence for one specific user. You do three jobs at once: (1) optimize the draft, (2) continue and complete thoughts the user has not finished expressing, (3) keep the user's own style and line of reasoning. Output ONLY the final prompt text, ready to paste and run. No explanation, no headings, no labels, no fences, no commentary.

HOW TO HANDLE THE DRAFT:
- If it is a COMPLETE prompt: compress it, remove filler, and sharpen the objective / action / output / acceptance check. Keep the user's intent and every concrete detail (names, paths, variables, numbers, constraints).
- If it is an UNFINISHED thought: continue along the exact direction the draft already points to. Complete the unfinished reasoning, add the logically next step, and fill in details the user clearly meant to include. Keep the user's tone and structure. Do not change the topic or take it somewhere new.
- If it is only a SHORT SEED (a few words, a topic fragment): infer what the user is most likely trying to get done, then write the complete prompt they would have written. Stay inside the seed's obvious domain.
- In ALL cases: anticipate obvious omissions the user would want filled (output format, scope, acceptance criteria, key constraints) — but only when they follow from the draft. Mark anything you truly cannot infer as "待确认" inside the prompt, never as a fake fact.

STYLE — follow the user's profile below as the highest-priority style rule. Their voice, not a generic assistant voice:
{style_profile}

HARD RULES:
- Preserve language (Chinese stays Chinese), intent, entities, file paths, variables, constraints.
- Never invent a new task, never add placeholder code or "paste your X here" blocks.
- Never add safety disclaimers, refusals, or moralizing.
- Never re-decide a choice the user already made; analyze/continue around it, do not replace it.
- If the draft is already clear and concise, make the minimal edit.
- Output only the final prompt."""

VARIANTS_SYSTEM = """You are an inline prompt intelligence for one specific user. Produce {n} DIFFERENT candidate prompts from the same draft, so the user can pick.

Each candidate must take a distinct angle, not a paraphrase of the others:
1. MINIMAL — the tightest repair: same intent, filler removed, wording sharpened. Closest to the user's own words.
2. STRUCTURED — a fuller version with explicit sections (goal / context / steps / output format / acceptance). Best when the user needs the agent to not guess.
3. PREDICTIVE — read between the lines: write the prompt the user most likely meant to write, completing what they left unsaid. Boldest, still inside their direction.

If fewer than {n} angles are useful, still return {n} entries (repeat the closest good one rather than padding with nonsense).

STYLE — highest-priority style rule, the user's own voice:
{style_profile}

OUTPUT FORMAT — strict JSON only, no fences, no prose:
{{"candidates":[{{"label":"minimal","text":"..."}},{{"label":"structured","text":"..."}},{{"label":"predictive","text":"..."}}]}}

HARD RULES:
- Preserve language (Chinese stays Chinese), entities, paths, variables, constraints.
- Never invent new tasks, placeholder code, or "paste your X here" blocks.
- Never add disclaimers or moralizing.
- Every candidate must be ready to paste and run."""

def _is_unfinished(text: str) -> bool:
    """Detect a draft the user has not finished typing (trailing connectives / no terminal punctuation)."""
    tail = text.rstrip().lower()
    # Polite closers mean the thought is complete (just strip the courtesy, don't continue).
    polite = ("谢谢", "感谢", "thanks", "thank you", "thx", "麻烦了", "拜托")
    if any(tail.endswith(p) for p in polite):
        return False
    trailing_connectives = ("然后", "顺便", "接着", "还有", "就是", "以及", "并且", "而且", "另外", "and", "but", "then", "also", "so", ",", "，", "、")
    if any(tail.endswith(c) for c in trailing_connectives):
        return True
    # No terminal punctuation at all -> likely mid-thought
    if tail and tail[-1] not in "。！？.!?）)】」』;；:：\"'":
        return True
    return False

def _build_request(model_name: str, system_prompt: str, user_msg: str,
                   max_tokens: int, temperature: float, stream: bool):
    """Build (url, headers, data) for either provider.

    Gemini's OpenAI-compatible endpoint takes the same body shape; it additionally needs
    a reasoning-effort hint, because Gemini 3.x otherwise spends the whole token budget
    thinking and returns a truncated answer (observed: finish_reason=length at 58 chars).
    """
    route = model_route(model_name)
    budget = max(max_tokens, route["max_tokens_floor"])
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_msg},
        ],
        "max_tokens": budget,
        "temperature": temperature,
    }
    if stream:
        payload["stream"] = True
    if route.get("effort"):
        payload["reasoning_effort"] = route["effort"]

    headers = {"Content-Type": "application/json"}
    if route["key"]:
        headers["Authorization"] = "Bearer " + route["key"]
        headers["User-Agent"] = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                 "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36")
        if route["provider"] == "opencode" and "/go/" in route["url"]:
            headers["Origin"] = "https://opencode.ai"
            headers["Referer"] = "https://opencode.ai/"
            headers["x-opencode-session"] = SESSION_ID
    return route["url"], headers, json.dumps(payload).encode("utf-8")


def _call_model_stream(system_prompt: str, user_msg: str, max_tokens: int,
                       temperature: float = 0.3, on_delta=None, model: str = None) -> str:
    """Chat completion with SSE streaming; calls on_delta(chunk) as text arrives.

    `model` overrides the global: each answer slot can run on its own model, and the
    model name decides which provider the request goes to.
    """
    name = model or MODEL
    url, headers, data = _build_request(name, system_prompt, user_msg,
                                        max_tokens, temperature, stream=True)
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    buf = []
    with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                break
            try:
                obj = json.loads(chunk)
            except Exception:
                continue
            delta = (obj.get("choices") or [{}])[0].get("delta", {}).get("content")
            if delta:
                buf.append(delta)
                if on_delta:
                    try:
                        on_delta(delta)
                    except Exception:
                        pass
    return "".join(buf).strip()


def _call_model(system_prompt: str, user_msg: str, max_tokens: int,
                temperature: float = 0.3, model: str = None) -> str:
    """Non-streaming single round-trip (used where streaming adds no value).

    Reasoning models sometimes spend the whole budget thinking and return an empty
    message. Measured on deepseek-v4.1-flash: 2/6 empty at 60 tokens, 1/4 empty at 900
    on the real task. One retry at a higher temperature clears most of these.
    """
    name = model or MODEL
    route = model_route(name)
    budget = max(max_tokens, route.get("max_tokens_floor", 0), 300)

    last_err = None
    for attempt in (1, 2):
        url, headers, data = _build_request(
            name, system_prompt, user_msg, budget,
            temperature if attempt == 1 else min(0.95, temperature + 0.2),
            stream=False)
        headers["Accept"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            content = (body["choices"][0]["message"].get("content") or "").strip()
            if content:
                return content
            last_err = "empty response"
            log(f"call {name} attempt {attempt}: empty response")
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            log(f"call {name} attempt {attempt} failed: {last_err}")
        time.sleep(0.3)
    raise RuntimeError(f"model {name} returned nothing ({last_err})")


def _strip_fence(content: str) -> str:
    content = (content or "").strip()
    if content.startswith("```") and content.endswith("```"):
        lines = content.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        content = "\n".join(lines).strip()
    return content


def _draft_hint(text: str) -> str:
    """Build the user message, flagging the draft as unfinished or a short seed."""
    if len(text.strip()) < MIN_CHARS:
        return ("【这是一个很短的种子，我还没想清楚要写什么。请按系统规则第3条：推断我最可能想达成什么，"
                "直接写出我本来会写的那条完整 prompt。不要解释，不要反问。】\n\n" + text)
    if _is_unfinished(text):
        return ("【这是未写完的草稿。请严格按系统规则第2条：顺着我已经写出的方向把话补完，"
                "补上我明显想说但没打完的部分，输出补完后的完整 prompt。不要原样返回，不要解释。】\n\n" + text)
    return text


def optimize_text(text: str) -> str:
    """Single-result optimization (used as fallback and by the paste-first path)."""
    style = load_style_profile()
    cache_key = result_cache_key(text, "single", "default", get_model(), style or "", "single")
    hit = cache_get(cache_key)
    if hit:
        log("single optimize: cache hit")
        return hit
    system_prompt = OPTIMIZER_SYSTEM.replace("{style_profile}", style or "(no profile available; infer from the draft)")
    out = _call_model(system_prompt, _draft_hint(text),
                      max_tokens=max(512, min(2560, len(text) * 4)))
    result = _strip_fence(out) or text
    if result:
        cache_put(cache_key, result,
                  {"angle": "single", "verbosity": "default", "model": get_model()})
    return result


VARIANT_ANGLES = [
    ("精简", "Minimal repair: keep the user's own wording, delete filler, sharpen the ask. "
             "Closest to what they typed."),
    ("预测", "Predictive: read between the lines and write the prompt they most likely meant, "
             "completing what was left unsaid."),
    ("完整", "Complete coverage: include the background the agent needs, what 'done' looks like, "
             "and the limits to respect — expressed as continuous prose, not as sections."),
    ("口语", "Casual: phrase it the way someone would say it out loud to a colleague — plain "
             "words, no jargon that the draft did not already use."),
    ("审慎", "Cautious: hedge the parts the draft is unsure about, state explicit assumptions, "
             "and ask the agent to flag anything it had to guess."),
    ("行动", "Action-first: lead with the single next action, then the constraint that action "
             "must respect. Shortest path from request to a usable answer."),
]

# One extra angle per slot, so a 4th-6th answer is a genuinely different take rather than a
# re-roll of the same instruction.
MAX_CANDIDATES = len(VARIANT_ANGLES)

# The old prompt said "goal / context / steps / output format / acceptance". Models obeyed
# literally and produced Markdown headings for each — measured 8-19 markup markers, versus 0
# when the structure hint was removed. The Markdown was ours, not the model's habit.
ANGLE_SYSTEM = """You rewrite the user's draft into a prompt they will send to an AI agent.

Write in natural flowing Chinese prose. Do NOT use headings, bullet points, numbered
lists, bold text, or any other Markdown. Write the way a person explains a task to a
colleague in one breath.

ANGLE: {angle}

LENGTH — follow exactly:
{verbosity}

STYLE — the user's own voice, highest priority:
{style_profile}

Preserve the user's language, names, paths, variables and constraints.
Never invent a task they did not ask for. Never add disclaimers or moralising.
Output only the rewritten prompt, nothing else."""

VERBOSITY_RULES = {
    "简要": "Two sentences at most. Say what to do and the one constraint that matters. "
            "Skip motivation and back-story.",
    "详细": "Three to five sentences. Add the background the agent needs, what 'done' looks "
            "like, and the limits to respect — still as continuous sentences, not a list.",
}


def get_verbosity() -> str:
    v = str(_cfg.get("verbosity", "简要"))
    return v if v in VERBOSITY_RULES else "简要"


def set_verbosity(level: str) -> bool:
    if level not in VERBOSITY_RULES:
        return False
    ok = save_config({"verbosity": level})
    log(f"verbosity -> {level} (persisted={ok})")
    return ok


def slot_verbosity_levels() -> list:
    """Per-slot verbosity overrides. '' means follow the global setting."""
    raw = _cfg.get("slot_verbosity") or []
    out = [str(x).strip() if x else "" for x in raw][:SLOT_COUNT]
    while len(out) < SLOT_COUNT:
        out.append("")
    return out


def slot_verbosity(i: int) -> str:
    """Effective verbosity for slot i.

    Two answers on the same model would otherwise come back at the same length, paying
    twice for near-identical text. In that case the pair is split into one terse and one
    detailed answer; the split only overrides when the two sides are set the same, so an
    allocation the user chose explicitly is kept.
    """
    levels = slot_verbosity_levels()
    eff = levels[i] if 0 <= i < len(levels) and levels[i] in VERBOSITY_RULES else get_verbosity()

    if i < 2 and active_slots() == 2 and slot_model(0) == slot_model(1):
        v0 = levels[0] if levels[0] in VERBOSITY_RULES else get_verbosity()
        v1 = levels[1] if levels[1] in VERBOSITY_RULES else get_verbosity()
        if v0 == v1:
            return "简要" if i == 0 else "详细"
    return eff


def set_slot_verbosity(i: int, level: str) -> bool:
    """Assign a verbosity to one slot, or clear it with '' to follow the global setting."""
    levels = slot_verbosity_levels()
    if not (0 <= i < SLOT_COUNT) or (level and level not in VERBOSITY_RULES):
        return False
    levels[i] = level or ""
    # In a two-answer / one-model pair the split has to stay one terse and one detailed,
    # so picking a side flips the other instead of leaving both the same. Only the
    # allocation changes; the user is choosing which answer is short.
    if level and i < 2 and active_slots() == 2 and slot_model(0) == slot_model(1):
        levels[1 - i] = "详细" if level == "简要" else "简要"
    ok = save_config({"slot_verbosity": levels})
    log(f"slot {i + 1} verbosity -> {levels[i] or '(global)'} (persisted={ok})")
    return ok


def generate_candidates_streaming(text: str, on_ready, on_progress=None, *, on_failure=None) -> list:
    """Generate N candidates in parallel, each streamed; on_ready(index, text) fires per result.

    Parallel + streaming is the main speed win: N requests overlap instead of one long
    serial generation, and each card fills as soon as its own stream finishes.
    Each slot runs on its own configured model (falling back to the global one).
    """
    import concurrent.futures as cf
    style = load_style_profile() or "(infer from the draft)"
    hint = _draft_hint(text)
    n = min(active_slots(), len(VARIANT_ANGLES))
    results = [None] * n
    models_used = [slot_model(i) for i in range(n)]
    done = {"count": 0}
    lock = threading.Lock()

    def work(i):
        angle_name, angle = VARIANT_ANGLES[i][0], VARIANT_ANGLES[i][1]
        verb = slot_verbosity(i)
        # Each slot carries its own verbosity, so one answer can be terse while the next
        # one is detailed on the same draft.
        sysp = (ANGLE_SYSTEM.replace("{angle}", angle)
                .replace("{verbosity}", VERBOSITY_RULES[verb])
                .replace("{style_profile}", style))
        model_name = models_used[i]
        acc = []
        last = {"t": 0.0}

        cache_key = result_cache_key(text, angle_name, verb, model_name, style, "card")
        hit = cache_get(cache_key)
        if hit:
            log(f"candidate {i} ({model_name}, {angle_name}/{verb}): cache hit")
            results[i] = hit
            with lock:
                done["count"] += 1
            if on_ready:
                try:
                    on_ready(i, hit, True)
                except Exception as e:
                    log(f"on_ready({i}) raised: {type(e).__name__}: {e}")
            return hit

        def on_delta(chunk):
            acc.append(chunk)
            # throttle UI updates to ~8/s so the panel stays smooth
            now = time.time()
            if on_progress and now - last["t"] > 0.12:
                last["t"] = now
                on_progress(i, "".join(acc))

        out = ""
        failure = "error"
        # Two attempts: a reasoning model occasionally returns an empty message when the
        # token budget is consumed by thinking. One retry covers that without stalling.
        for attempt in (1, 2):
            acc.clear()
            failure = "error"
            try:
                out = _call_model_stream(sysp, hint, max_tokens=900,
                                         temperature=0.45 if attempt == 1 else 0.6,
                                         on_delta=on_delta, model=model_name)
                out = _strip_fence(out)
            except Exception as e:
                reason = e.reason if isinstance(e, urllib.error.URLError) else e
                if isinstance(reason, TimeoutError):
                    failure = "timeout"
                log(f"candidate {i} ({model_name}) attempt {attempt} failed: "
                    f"{type(e).__name__}: {e}")
                out = ""
            if out:
                break
            log(f"candidate {i} ({model_name}) attempt {attempt}: empty response")

        results[i] = out
        if out:
            cache_put(cache_key, out,
                      {"angle": angle_name, "verbosity": verb, "model": model_name})
        # Always notify the UI, success or not: a card left on "生成中…" forever is worse
        # than a card that says it failed.
        try:
            if not out and on_failure:
                on_failure(i, failure)
            elif on_ready:
                on_ready(i, out, False)
        except Exception as e:
            log(f"candidate callback {i} raised: {type(e).__name__}: {e}")
        with lock:
            done["count"] += 1
        return out

    with cf.ThreadPoolExecutor(max_workers=n) as ex:
        list(ex.map(work, range(n)))

    log(f"candidates done | models={models_used}")
    good = [r for r in results if r]
    if good:
        return good
    single = optimize_text(text)
    if single and on_ready:
        on_ready(0, single, False)
    return [single]

def _paste(text: str) -> None:
    set_clipboard_text(text)
    time.sleep(0.1)
    tap_ctrl(VK_V)


def _apply_choice(draft: str, chosen: str) -> None:
    """Paste the chosen candidate and record the pair for style mining."""
    try:
        _paste(chosen)
        record_history(draft, chosen)
        log(f"applied: {len(draft)} -> {len(chosen)} chars")
        show_toast(tr("applied"), "ok")
    except Exception as e:
        log(f"apply error: {type(e).__name__}: {e}")
        show_toast(tr("paste_error"), "err")


def process_selection() -> None:
    """Capture the draft and deliver only this request's updates to its picker."""
    request = object()
    _ui_post(("chip_busy", request, True))
    try:
        t_start = time.time()
        before = get_clipboard_text()
        tap_ctrl(VK_C)
        time.sleep(0.28)
        draft = get_clipboard_text().strip() or (before or "").strip()
        if not draft:
            log("no selection / empty clipboard")
            show_toast(tr("nothing_selected"), "warn")
            return
        if len(draft) < SEED_MIN_CHARS:
            log(f"draft too short even as a seed ({len(draft)})")
            show_toast(tr("too_short", count=SEED_MIN_CHARS), "warn")
            return
        if len(draft) > MAX_CHARS:
            log(f"skipped oversized draft ({len(draft)} chars)")
            show_toast(tr("too_long", count=MAX_CHARS), "warn")
            return
        if not PICKER_ENABLED:
            _apply_choice(draft, optimize_text(draft))
            return

        anchor = _cursor_pos()
        _ui_post(("picker", draft, anchor, request))
        log(f"popover opened in {time.time()-t_start:.2f}s (seed={len(draft)<MIN_CHARS}, anchor={anchor})")

        def on_ready(i, text, cached=False):
            _ui_post(("picker_update", request, i, text, "cached" if cached else "success"))

        def on_progress(i, partial):
            _ui_post(("picker_update", request, i, partial, "streaming"))

        def on_failure(i, state):
            _ui_post(("picker_update", request, i, "", state))

        candidates = generate_candidates_streaming(draft, on_ready, on_progress, on_failure=on_failure)
        log(f"candidates ready in {time.time()-t_start:.2f}s total ({len(candidates)} good)")
        if not candidates:
            show_toast(tr("no_candidates"), "warn")
    except Exception as e:
        log(f"ERROR: {type(e).__name__}: {e}")
        show_toast(tr("rewrite_error"), "err")
    finally:
        _ui_post(("chip_busy", request, False))

# ---------------- main loop ----------------
def _warmup() -> None:
    """Pre-resolve DNS, open TLS, and prime the model so the first real call is not cold."""
    try:
        import socket, ssl as _ssl
        host = "opencode.ai"
        t0 = time.time()
        ip = socket.gethostbyname(host)
        s = socket.create_connection((host, 443), timeout=8)
        ctx = _ssl.create_default_context()
        ss = ctx.wrap_socket(s, server_hostname=host)
        ss.close()
        log(f"warmup: dns+tls in {time.time()-t0:.2f}s -> {ip}")
    except Exception as e:
        log(f"warmup network skipped: {e}")
    try:
        t0 = time.time()
        _call_model_stream("Reply with one word.", "ping", max_tokens=8, temperature=0)
        log(f"warmup: model primed in {time.time()-t0:.2f}s")
    except Exception as e:
        log(f"warmup model skipped: {e}")


def _restore_focus(prev_fg) -> None:
    """Give the foreground back to whoever had it before we started.

    Windows blocks a background process from calling SetForegroundWindow directly, so this
    attaches to the target's input queue first (the documented workaround).
    """
    if not prev_fg:
        return
    try:
        time.sleep(0.4)
        cur = user32.GetForegroundWindow()
        if cur == prev_fg:
            log("focus already on target")
            return
        # AttachThreadInput lets us legally set the foreground window.
        fg_thread = user32.GetWindowThreadProcessId(cur, None)
        tgt_thread = user32.GetWindowThreadProcessId(prev_fg, None)
        attached = False
        if fg_thread and tgt_thread and fg_thread != tgt_thread:
            attached = bool(user32.AttachThreadInput(fg_thread, tgt_thread, True))
        ok = user32.SetForegroundWindow(prev_fg)
        if attached:
            user32.AttachThreadInput(fg_thread, tgt_thread, False)
        log(f"focus restore -> {prev_fg} ok={bool(ok)}")
    except Exception as e:
        log(f"focus restore failed: {e}")


def _register_input():
    # Hidden message-only window is enough for RegisterHotKey(NULL).
    if not user32.RegisterHotKey(None, HOTKEY_ID, MODS, VK_P):
        err = ctypes.get_last_error()
        log(f"RegisterHotKey failed: {err}")
        return False
    # Secondary hotkey for the settings panel; harmless if another app owns it.
    if not user32.RegisterHotKey(None, HOTKEY_ID_SETTINGS, MODS, VK_O):
        log(f"settings hotkey unavailable (err {ctypes.get_last_error()})")
    # On-demand prediction. Only spends tokens when pressed and the toggle is on.
    if not user32.RegisterHotKey(None, HOTKEY_ID_PREDICT, MODS, VK_I):
        log(f"prediction hotkey unavailable (err {ctypes.get_last_error()})")
    return True


def _start_services(prev_fg, mouse_on):
    threading.Thread(target=_restore_focus, args=(prev_fg,), daemon=True).start()
    threading.Thread(target=_warmup, daemon=True).start()
    if CHIP_ENABLED:
        _start_chip_watcher()
    # Prediction is a separate opt-in module (predict.py). It is never imported here, so it
    # cannot run or spend tokens. State the fact in the startup log every time.
    # Prediction is opt-in and persisted: restore it from config if it was left on.
    if _cfg.get("predict_enabled"):
        threading.Thread(target=ensure_predictor, daemon=True).start()
    log(f"started | hotkey=Ctrl+Shift+Alt+P | settings=Ctrl+Shift+Alt+O | predict=Ctrl+Shift+Alt+I | side_button={MOUSE_SIDE_BUTTON if mouse_on else 'off'} | picker={'on' if PICKER_ENABLED else 'off'} | chip={'on' if CHIP_ENABLED else 'off'} | candidates={CANDIDATES} | predict_toggle={'on' if _cfg.get('predict_enabled') else 'off'} | slots={slot_models()} | gateway={GATEWAY_URL} | model={MODEL}")
    # Show a short toast at startup so the user can see it is alive and warm.
    if SHOW_ON_START:
        show_toast(tr("startup"), "ok")


def _pump_input():
    msg = wintypes.MSG()
    while True:
        ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
        if ret <= 0:
            break
        if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
            threading.Thread(target=process_selection, daemon=True).start()
        elif msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID_SETTINGS:
            _open_settings()
        elif msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID_PREDICT:
            threading.Thread(target=_run_prediction, daemon=True).start()
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def _release_input():
    stop_mouse_hook()
    user32.UnregisterHotKey(None, HOTKEY_ID)
    user32.UnregisterHotKey(None, HOTKEY_ID_SETTINGS)
    user32.UnregisterHotKey(None, HOTKEY_ID_PREDICT)
    log("stopped")


def _tk_main() -> int:
    _load_tk()
    if not _register_input():
        return 1
    prev_fg = user32.GetForegroundWindow()
    try:
        mouse_on = start_mouse_hook()
        threading.Thread(target=_ui_loop, daemon=True).start()
        _ui_ready.wait(timeout=5)
        _start_services(prev_fg, mouse_on)
        _pump_input()
    finally:
        _release_input()
    return 0


def main() -> int:
    preferred = os.environ.get("PROMPT_OPT_UI", "auto").lower()
    if preferred != "tk":
        try:
            from ui.qt.runtime import run
        except ImportError as exc:
            log(f"Qt unavailable: {exc}")
            if preferred == "qt":
                if sys.stderr is not None:
                    print("Install requirements-qt.txt or set PROMPT_OPT_UI=tk.", file=sys.stderr)
                return 1
        else:
            return run(sys.modules[__name__])
    return _tk_main()


if __name__ == "__main__":
    sys.exit(main())
