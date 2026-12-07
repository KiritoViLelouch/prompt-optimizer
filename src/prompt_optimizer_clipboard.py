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
import tkinter as tk
from tkinter import font as tkfont
import urllib.request
import urllib.error
from datetime import datetime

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
CHIP_ENABLED = str(_cfg.get("chip_enabled", True)).lower() not in ("0", "false", "no") and UIA_OK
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
# Pre-rendered pill artwork (blue capsule + white mic | pencil).
CHIP_IMAGE = os.environ.get("PROMPT_OPT_CHIP_IMAGE",
                            _cfg.get("chip_image", os.path.join(os.path.expanduser("~"), ".prompt-optimizer", "chip_icon.png")))
# Pill geometry: three equal hit bands (mic | pencil | gear).
CHIP_W = int(_cfg.get("chip_width", 118))
CHIP_H = int(_cfg.get("chip_height", 36))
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
# Edge-like theme: white surfaces, hairline borders, one accent, system font, no shadows.
UI = {
    "surface":  "#ffffff",
    "surface2": "#f3f3f3",
    "border":   "#e0e0e0",
    "text":     "#1a1a1a",
    "muted":    "#6b6b6b",
    "accent":   "#0f6cbd",
    "font":     "Microsoft YaHei UI",
    # in-box pill (matches the reference screenshot: blue pill, white stroked icons)
    "chip_bg":   "#ffffff",
    "chip_pill": "#2563eb",
    "chip_hover": "#1d4ed8",
    "chip_icon": "#ffffff",
    "chip_divider": "#9dbcf7",
}
# Compact rewrite popover, anchored beside the text like Edge's "Help me rewrite".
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
    show_toast("尺寸已复位", "ok")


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
            canvas.itemconfigure(inner_win, width=max(140, int(w) - 34))
        wrap = max(140, int(w) - 56)
        for card in _picker_state.get("cards") or []:
            try:
                card["body"].configure(wraplength=wrap)
            except Exception:
                pass
        _picker_state["reflow_w"] = int(w)
    except Exception as e:
        log(f"reflow error: {e}")


def _make_draggable(win, handles):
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
        if st["dragging"] and st["moved"]:
            x, y = win.winfo_x(), win.winfo_y()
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
                  w=win.winfo_width(), h=win.winfo_height())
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

        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        nw, nh = _clamp_size(nw, nh, sw, sh)
        # Never let a drag push the frame past the screen edge.
        x = max(0, min(x, sw - nw))
        y = max(0, min(y, sh - nh))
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
        grip = tk.Frame(container, bg=UI["surface"], cursor=cursor,
                        width=RESIZE_GRIP, height=RESIZE_GRIP)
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
        return 340, 560        # narrow; height still follows content, capped here
    if n <= 4:
        return 400, 720
    return 540, 980            # wide + tall so six cards need much less scrolling
_ui_queue: "queue.Queue[tuple]" = queue.Queue()
_ui_root = None
_ui_ready = threading.Event()
_picker_state = {"win": None, "anchor": None, "cards": []}


def _ui_post(item: tuple) -> None:
    _ui_queue.put(item)


def _palette(level: str):
    """Edge-like neutral surfaces; accent used sparingly."""
    return {
        "ok":   (UI["accent"], "#ffffff"),
        "info": (UI["surface2"], UI["text"]),
        "warn": ("#8a6d1f", "#ffffff"),
        "err":  ("#c42b1c", "#ffffff"),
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
                kind = item[0]
                if kind == "toast":
                    _render_toast(root, item[1], item[2])
                elif kind == "picker":
                    _picker_state["anchor"] = item[3] if len(item) > 3 else None
                    _skeleton(root, item[1], _picker_state["anchor"])
                elif kind == "progress":
                    _render_progress(root, item[1])
                elif kind == "picker_update":
                    _update_picker(item[1], item[2], item[3] if len(item) > 3 else False)
                elif kind == "chip_track":
                    _on_chip_track(root, item[1])
                elif kind == "settings":
                    _render_settings(root)
                elif kind == "settings_models":
                    _fill_settings_models(item[1])
                elif kind == "settings_bench_done":
                    _on_bench_done(item[1])
                elif kind == "prediction":
                    _render_prediction(item[1])
                elif kind == "close_picker":
                    _close_picker()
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
        win.after(2000, win.destroy)
    except Exception:
        pass


def _close_picker() -> None:
    win = _picker_state.get("win")
    if win is not None:
        try:
            if _picker_state.get("key_unbind"):
                win.unbind_all("<Key>")
                _picker_state["key_unbind"] = False
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            pass
        _picker_state["win"] = None


def _cursor_pos():
    """Current mouse position, used to anchor the popover next to the text."""
    try:
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    except Exception:
        return None


def _skeleton(root, draft: str, anchor=None):
    """Edge-style rewrite popover: compact, anchored near the text, scrollable, never truncates."""
    _close_picker()
    pw, ph = popover_metrics(active_slots())
    win = tk.Toplevel(root)
    _picker_state["win"] = win
    _picker_state["cards"] = []
    _picker_state["draft"] = draft
    _picker_state["pw"] = pw
    _picker_state["ph"] = ph
    win.overrideredirect(True)          # Edge-like: no OS title bar
    win.configure(bg=UI["surface"])
    win.attributes("-topmost", True)

    # 1px hairline frame is the only chrome
    outer = tk.Frame(win, bg=UI["surface"], highlightthickness=1,
                     highlightbackground=UI["border"])
    outer.pack(fill="both", expand=True)

    # ---- header: "改写" + close. The header is also the drag handle.
    head = tk.Frame(outer, bg=UI["surface"])
    head.pack(fill="x", padx=12, pady=(10, 6))
    title = tk.Label(head, text="改写", bg=UI["surface"], fg=UI["text"],
                     font=(UI["font"], 10, "bold"))
    title.pack(side="left")
    close = tk.Label(head, text="✕", bg=UI["surface"], fg=UI["muted"],
                     font=(UI["font"], 10), cursor="hand2")
    close.pack(side="right")
    close.bind("<Button-1>", lambda e: _close_picker())

    _make_draggable(win, [head, title])

    def _reset_pos(ev):
        """Double-click the header: forget the saved spot and go back to the cursor."""
        set_popover_pos(None)
        _picker_state["user_pos"] = None
        _place_popover(win, anchor)
        show_toast("位置已复位", "ok")
    for w in (head, title):
        w.bind("<Double-Button-1>", _reset_pos, add="+")

    tk.Frame(outer, bg=UI["border"], height=1).pack(fill="x")

    # ---- scrollable body so long candidates are fully readable
    wrap = tk.Frame(outer, bg=UI["surface"])
    wrap.pack(fill="both", expand=True)
    canvas = tk.Canvas(wrap, bg=UI["surface"], highlightthickness=0, bd=0,
                       width=pw - 24, height=60)
    vbar = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview, width=10)
    inner = tk.Frame(canvas, bg=UI["surface"])
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    inner_win = canvas.create_window((0, 0), window=inner, anchor="nw", width=pw - 34)
    canvas.configure(yscrollcommand=vbar.set)
    canvas.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=8)
    vbar.pack(side="right", fill="y", pady=8, padx=(0, 6))

    def _wheel(ev):
        canvas.yview_scroll(int(-1 * (ev.delta / 120)), "units")
    canvas.bind_all("<MouseWheel>", _wheel)

    _picker_state.update({"canvas": canvas, "inner": inner, "wrap": wrap,
                            "inner_win": inner_win})

    for i in range(CANDIDATES):
        block = tk.Frame(inner, bg=UI["surface"])
        block.pack(fill="x", pady=(0, 10))

        bar = tk.Frame(block, bg=UI["surface"])
        bar.pack(fill="x")
        num = tk.Label(bar, text=str(i + 1), bg=UI["surface"], fg=UI["accent"],
                       font=(UI["font"], 9, "bold"))
        num.pack(side="left")
        state = tk.Label(bar, text="生成中…", bg=UI["surface"], fg=UI["muted"],
                         font=(UI["font"], 8))
        state.pack(side="left", padx=6)
        # Which model is answering this slot, plus its measured/curated profile.
        mname = slot_model(i) if i < CANDIDATES else ""
        prof = model_profile(mname) if mname else {"tier": "-", "strength": ""}
        model_lbl = tk.Label(bar, text=f"{mname} · {prof.get('tier', '')}",
                             bg=UI["surface"], fg=UI["muted"], font=(UI["font"], 8))
        model_lbl.pack(side="left")

        body = tk.Label(block, text="", bg=UI["surface"], fg=UI["text"],
                        font=(UI["font"], 9), anchor="nw", justify="left",
                        wraplength=pw - 56)
        body.pack(fill="x", pady=(2, 4))

        btns = tk.Frame(block, bg=UI["surface"])
        btns.pack(fill="x")

        def mk_btn(parent, label, cmd, primary=False):
            b = tk.Label(parent, text=label, cursor="hand2",
                         bg=UI["accent"] if primary else UI["surface2"],
                         fg="#ffffff" if primary else UI["text"],
                         font=(UI["font"], 8), padx=10, pady=3)
            b.pack(side="left", padx=(0, 6))
            b.bind("<Button-1>", lambda e: cmd())
            return b

        mk_btn(btns, "替换", lambda ix=i: _choose_index(ix), primary=True)
        mk_btn(btns, "复制", lambda ix=i: _copy_index(ix))
        _picker_state["cards"].append(
            {"block": block, "bar": bar, "body": body, "state": state, "btns": btns,
             "model": model_lbl, "model_name": mname, "filled": False})

    # ---- footer hint
    foot = tk.Frame(outer, bg=UI["surface"])
    foot.pack(fill="x", padx=12, pady=(0, 8))
    hint = ("点「替换」或「复制」· Esc 关闭" if active_slots() == 1
            else f"1–{active_slots()} 替换 · Esc 关闭")
    tk.Label(foot, text=hint, bg=UI["surface"], fg=UI["muted"],
             font=(UI["font"], 8)).pack(side="left")

    # Corner grips: created last so they sit above every other child and win the hit test.
    _picker_state["grips"] = _make_resizable(win, outer)

    def on_key(ev):
        if ev.keysym == "Escape":
            _close_picker()
        elif ev.char in "123456":
            idx = int(ev.char) - 1
            cards = _picker_state.get("cards", [])
            if 0 <= idx < len(cards) and cards[idx]["filled"]:
                _choose_index(idx)
    # Bind on both the popover and the root so digits work even without focus.
    win.bind("<Key>", on_key)
    try:
        win.bind_all("<Key>", on_key)
        _picker_state["key_unbind"] = True
    except Exception:
        pass

    _place_popover(win, anchor)
    # Re-place once the window has real geometry (Tk reports 1x1 before the first layout pass).
    win.after(10, lambda: _place_popover(win, anchor))
    win.after(60, lambda: _place_popover(win, anchor))
    # Never steal focus: the user's editor must keep the caret while the popover is open.
    try:
        win.after(30, lambda: _make_noactivate(win))
    except Exception:
        pass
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
            sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
            w, h = _clamp_size(manual[0], manual[1], sw, sh)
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
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()

        # A position the user dragged to wins over any automatic placement. It is clamped
        # because the popover height changes with the answer count, and a spot that fitted
        # three answers can push six off the bottom of the screen.
        saved = _picker_state.get("user_pos") or load_popover_pos()
        if saved:
            x = max(8, min(int(saved[0]), sw - w - 8))
            y = max(8, min(int(saved[1]), sh - h - 8))
            win.geometry(f"{w}x{h}+{x}+{y}")
            return

        if anchor:
            ax, ay = anchor
        else:
            ax, ay = sw // 2, sh // 3
        # prefer right-below the cursor; flip when it would overflow
        x = ax + 18
        y = ay + 12
        if x + w > sw - 12:
            x = max(12, ax - w - 18)
        if y + h > sh - 12:
            y = max(12, ay - h - 12)
        win.geometry(f"{w}x{h}+{x}+{y}")
    except Exception as e:
        log(f"place popover error: {e}")


def _resize_popover():
    """Grow or shrink the popover as content arrives, keeping the current spot on screen."""
    win = _picker_state.get("win")
    if not win:
        return
    size = _fit_popover(win)
    if not size:
        return
    try:
        w, h = size
        x, y = win.winfo_x(), win.winfo_y()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        # Growing for more answers can push the window off the bottom; pull it back up.
        x = max(8, min(x, sw - w - 8))
        y = max(8, min(y, sh - h - 8))
        win.geometry(f"{w}x{h}+{x}+{y}")
    except Exception:
        pass


def _update_picker(index: int, text: str, cached: bool = False) -> None:
    """Fill one block as soon as its candidate arrives; never truncate."""
    # Guard: the popover may have been closed (Esc / replaced) before a stream finished.
    win = _picker_state.get("win")
    if win is None:
        return
    try:
        if not win.winfo_exists():
            _picker_state["win"] = None
            return
    except Exception:
        _picker_state["win"] = None
        return

    cards = _picker_state.get("cards") or []
    if index >= len(cards):
        return
    card = cards[index]
    try:
        if not card["body"].winfo_exists():
            return
        if not text:
            # Empty result means every attempt failed. Say so — a card frozen on
            # "生成中…" looks like the tool hung, which is worse than a clear error.
            card["body"].configure(text="（这次没生成出来，可能是网络或模型限流。再按一次侧键重试）",
                                   fg=UI["muted"])
            card["filled"] = False
            if card["state"].winfo_exists():
                card["state"].configure(text="失败", fg="#c42b1c")
            _resize_popover()
            return
        card["body"].configure(text=text, fg=UI["text"])
        card["filled"] = True
        if card["state"].winfo_exists():
            # A hit means no request went out this time; say so instead of leaving it bare.
            card["state"].configure(text="缓存" if cached else "",
                                    fg=UI["muted"] if cached else UI["accent"])
        _resize_popover()
    except tk.TclError:
        pass
    except Exception as e:
        log(f"update_picker error: {e}")


def _choose_index(index: int) -> None:
    cards = _picker_state.get("cards") or []
    if index >= len(cards):
        return
    text = cards[index]["body"].cget("text")
    draft = _picker_state.get("draft", "")
    _close_picker()
    _apply_choice(draft, text)


def _copy_index(index: int) -> None:
    cards = _picker_state.get("cards") or []
    if index >= len(cards):
        return
    text = cards[index]["body"].cget("text")
    try:
        set_clipboard_text(text)
        cards[index]["state"].configure(text="已复制", fg=UI["accent"])
    except Exception as e:
        log(f"copy error: {e}")


def _render_picker(root, draft: str, candidates: list, on_choose) -> None:
    """Compatibility path: render all candidates at once."""
    _skeleton(root, draft, _picker_state.get("anchor"))
    for i, c in enumerate(candidates):
        _update_picker(i, c)


# ---------------- settings panel ----------------
_settings = {"win": None, "rows": [], "toggle": None, "populate": None}

SETTINGS_W = 420
SETTINGS_H = 800
# Fixed height for the scrollable model area. Without an explicit height the canvas asks
# for the full list (30+ rows) and pushes the prediction toggle out of the window.
SETTINGS_LIST_H = 280


def _open_settings():
    _ui_post(("settings",))


def _close_settings() -> None:
    win = _settings.get("win")
    if win is not None:
        try:
            win.destroy()
        except Exception:
            pass
    _settings["win"] = None
    _settings["rows"] = []
    _settings["toggle"] = None
    _settings["populate"] = None
    _settings["refresh_marks"] = None
    _settings["refresh_verb"] = None
    _settings["summary"] = None


def _render_settings(root) -> None:
    """Model picker + prediction toggle. Mirrors the popover's visual language."""
    if _settings.get("win") is not None:
        try:
            _settings["win"].lift()
            return
        except Exception:
            _settings["win"] = None

    win = tk.Toplevel(root)
    _settings["win"] = win
    # Undecorated like the popover. Without this the OS adds its own title bar, so the
    # panel showed two "设置" headings and two close buttons, and the window manager
    # cascaded the frame to the upper left instead of honouring our geometry.
    win.overrideredirect(True)
    win.configure(bg=UI["surface"])
    win.attributes("-topmost", True)

    outer = tk.Frame(win, bg=UI["surface"], highlightthickness=1,
                     highlightbackground=UI["border"])
    outer.pack(fill="both", expand=True)

    head = tk.Frame(outer, bg=UI["surface"])
    head.pack(fill="x", padx=16, pady=(14, 10))
    title = tk.Label(head, text="设置", bg=UI["surface"], fg=UI["text"],
                     font=(UI["font"], 12, "bold"))
    title.pack(side="left")
    close = tk.Label(head, text="✕", bg=UI["surface"], fg=UI["muted"],
                     font=(UI["font"], 11), cursor="hand2")
    close.pack(side="right")
    close.bind("<Button-1>", lambda e: _close_settings())

    # The header doubles as the drag handle now that there is no OS title bar.
    _make_draggable(win, [head, title])

    # ---- assignment summary: global + the three answer slots
    cur = tk.Frame(outer, bg=UI["surface2"])
    cur.pack(fill="x", padx=16, pady=(0, 10))
    cur_label = tk.Label(cur, text="", bg=UI["surface2"], fg=UI["text"],
                         font=(UI["font"], 8), anchor="w", justify="left",
                         wraplength=SETTINGS_W - 60)
    cur_label.pack(fill="x", padx=10, pady=7)

    # Shown only when two answers resolve to the same model + verbosity.
    dup_label = tk.Label(cur, text="", bg=UI["surface2"], fg="#a35a00",
                         font=(UI["font"], 8), anchor="w", justify="left",
                         wraplength=SETTINGS_W - 80)

    diversify_btn = tk.Label(cur, text="错开配置", bg=UI["surface2"], fg=UI["accent"],
                             font=(UI["font"], 8), cursor="hand2")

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

        refresh_summary()
        if changed_m or changed_v:
            show_toast(f"已错开 {changed_m} 个模型、{changed_v} 个详略", "ok")
        else:
            show_toast("已经全部错开，无需调整", "ok")

    diversify_btn.bind("<Button-1>", lambda e: diversify_slots())

    def refresh_summary():
        names = slot_models()
        vlevels = slot_verbosity_levels()
        n = active_slots()
        # Show what each answer actually runs with, not the raw "follow global" marker:
        # otherwise two slots look identical while their effective settings differ.
        resolved = [(slot_model(i), slot_verbosity(i)) for i in range(n)]

        groups = []
        for i, key in enumerate(resolved):
            if groups and groups[-1][0] == key:
                groups[-1][2] = i + 1
            else:
                groups.append([key, i + 1, i + 1])
        lines = [f"全局：{get_model()} · {get_verbosity()}"]
        if same_model_mode():
            lines.append("同模型简略 · 固定 2 个回答")
        else:
            lines.append(f"每次生成 {n} 个回答")
        for (mname, vname), lo, hi in groups:
            span = f"回答{lo}" if lo == hi else f"回答{lo}–{hi}"
            lines.append(f"{span}：{mname} · {vname}")
        try:
            cur_label.configure(text="\n".join(lines))
        except Exception:
            pass

        # Flag slots that would spend tokens on the same model at the same length; they
        # still differ by rewrite angle, but the user should know before paying twice.
        counts = {}
        for key in resolved:
            counts[key] = counts.get(key, 0) + 1
        dups = [k for k, c in counts.items() if c > 1]
        if dups:
            parts = []
            for key in dups:
                idxs = [str(i + 1) for i, r in enumerate(resolved) if r == key]
                parts.append(f"回答{'/'.join(idxs)} 同为 {key[0]} · {key[1]}")
            try:
                dup_label.configure(text="⚠ " + "；".join(parts) +
                                         "，只会因角度不同而略有差异")
                dup_label.pack(fill="x", padx=10, pady=(0, 2))
                diversify_btn.pack(anchor="e", padx=10, pady=(0, 7))
            except Exception:
                pass
        else:
            try:
                dup_label.pack_forget()
                diversify_btn.pack_forget()
            except Exception:
                pass
        _settings["summary"] = refresh_summary

    refresh_summary()

    # ---- how many answers one trigger produces (1..6, default 3)
    cnt = tk.Frame(outer, bg=UI["surface"])
    cnt.pack(fill="x", padx=16, pady=(0, 6))
    tk.Label(cnt, text="回答数量", bg=UI["surface"], fg=UI["text"],
             font=(UI["font"], 10, "bold")).pack(side="left")

    count_btns = {}
    locked = same_model_mode()

    def pick_count(n):
        if locked:
            show_toast("「同模型简略」模式固定 2 个回答，先关掉它才能改数量", "warn")
            return
        set_candidate_count(n)
        # The panel is built from the count, so rebuild it to show the new rows.
        _close_settings()
        _open_settings()

    for n in range(1, SLOT_COUNT + 1):
        active = (n == active_slots())
        dead = locked and n != 2
        b = tk.Label(cnt, text=str(n), cursor="arrow" if dead else "hand2",
                     bg=UI["accent"] if active else UI["surface2"],
                     fg="#ffffff" if active else (UI["muted"] if dead else UI["text"]),
                     font=(UI["font"], 8), padx=9, pady=3)
        b.pack(side="left", padx=(4, 0))
        b.bind("<Button-1>", lambda e, k=n: pick_count(k))
        count_btns[n] = b

    # ---- fixed mode: two answers, one model, one terse and one detailed
    smm = tk.Frame(outer, bg=UI["surface"])
    smm.pack(fill="x", padx=16, pady=(0, 8))
    smm_left = tk.Frame(smm, bg=UI["surface"])
    smm_left.pack(side="left", anchor="w")
    tk.Label(smm_left, text="同模型简略", bg=UI["surface"], fg=UI["text"],
             font=(UI["font"], 10, "bold"), anchor="w").pack(anchor="w")
    tk.Label(smm_left,
             text=("已锁定 2 路 · 同一模型 · 一简要一详细" if locked
                   else "开启后锁定 2 路同模型，只调整简要/详细给谁"),
             bg=UI["surface"], fg=UI["muted"], font=(UI["font"], 8),
             anchor="w", justify="left", wraplength=SETTINGS_W - 130).pack(anchor="w")

    smm_pill = tk.Label(smm, text="开" if locked else "关", cursor="hand2",
                        bg=UI["accent"] if locked else UI["surface2"],
                        fg="#ffffff" if locked else UI["text"],
                        font=(UI["font"], 8), padx=10, pady=3)
    smm_pill.pack(side="right", pady=2)

    def toggle_smm(_ev=None):
        set_same_model_mode(not same_model_mode())
        _close_settings()
        _open_settings()

    smm_pill.bind("<Button-1>", toggle_smm)

    # ---- target selector: which binding does a model click apply to?
    tgt = tk.Frame(outer, bg=UI["surface"])
    tgt.pack(fill="x", padx=16, pady=(0, 6))
    tk.Label(tgt, text="分配到", bg=UI["surface"], fg=UI["muted"],
             font=(UI["font"], 9)).pack(side="left", padx=(0, 8))
    target_btns = {}
    _settings["target"] = _settings.get("target", "global")

    def select_target(key):
        _settings["target"] = key
        for k, b in target_btns.items():
            on = (k == key)
            b.configure(bg=UI["accent"] if on else UI["surface2"],
                        fg="#ffffff" if on else UI["text"])
        # Both the model marks and the verbosity buttons follow the selected target.
        for name in ("refresh_marks", "refresh_verb"):
            fn = _settings.get(name)
            if fn:
                try:
                    fn()
                except Exception:
                    pass

    # Compact labels once there are more than three slots, so six targets still fit one row.
    compact = active_slots() > 3
    target_specs = [("global", "全局")] + [
        (i, str(i + 1) if compact else f"回答{i + 1}") for i in range(active_slots())
    ]
    for key, label in target_specs:
        b = tk.Label(tgt, text=label, cursor="hand2",
                     bg=UI["surface2"], fg=UI["text"],
                     font=(UI["font"], 8), padx=8, pady=3)
        b.pack(side="left", padx=(0, 5))
        b.bind("<Button-1>", lambda e, k=key: select_target(k))
        target_btns[key] = b
    select_target(_settings["target"])
    _settings["select_target"] = select_target

    tk.Label(outer, text="选择模型（点击即应用到上方选择的目标）", bg=UI["surface"],
             fg=UI["text"], font=(UI["font"], 9, "bold"),
             anchor="w").pack(fill="x", padx=16)

    listwrap = tk.Frame(outer, bg=UI["surface"])
    listwrap.pack(fill="both", expand=True, padx=16, pady=(6, 8))
    # More answer slots mean a taller summary block, so the list gives space back.
    list_h = max(150, SETTINGS_LIST_H - max(0, active_slots() - 3) * 26)
    canvas = tk.Canvas(listwrap, bg=UI["surface"], highlightthickness=0, bd=0,
                       height=list_h)
    vbar = tk.Scrollbar(listwrap, orient="vertical", command=canvas.yview, width=10)
    inner = tk.Frame(canvas, bg=UI["surface"])
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=inner, anchor="nw", width=SETTINGS_W - 60)
    canvas.configure(yscrollcommand=vbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    vbar.pack(side="right", fill="y")
    canvas.bind_all("<MouseWheel>",
                    lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

    loading = tk.Label(inner, text="正在获取模型列表…", bg=UI["surface"],
                       fg=UI["muted"], font=(UI["font"], 9), anchor="w")
    loading.pack(fill="x", pady=6)

    def metric_text(name):
        """One line of evidence, kept short enough to fit the panel width."""
        stats = load_model_stats().get(name)
        prof = model_profile(name)
        bits = [prof.get("tier", "")]
        if stats:
            if stats.get("ok"):
                bits += [f"{stats.get('total_sec', '?')}s", f"质量{stats.get('quality_score', 0)}"]
            else:
                bits.append("实测失败")
            # measured numbers already tell the story; strength text would overflow
        else:
            bits.append(prof.get("strength", ""))
        return " · ".join(b for b in bits if b)

    def populate(models):
        try:
            if loading.winfo_exists():
                loading.destroy()
        except Exception:
            pass
        _settings["rows"] = []
        for name in models:
            row = tk.Frame(inner, bg=UI["surface"], cursor="hand2")
            row.pack(fill="x", pady=1)
            mark = tk.Label(row, text="", bg=UI["surface"], fg=UI["accent"],
                            font=(UI["font"], 10), width=2)
            mark.pack(side="left")
            col = tk.Frame(row, bg=UI["surface"])
            col.pack(side="left", fill="x", expand=True, pady=3)
            lbl = tk.Label(col, text=name, bg=UI["surface"], fg=UI["text"],
                           font=(UI["font"], 9), anchor="w")
            lbl.pack(fill="x")
            meta = tk.Label(col, text=metric_text(name), bg=UI["surface"],
                            fg=UI["muted"], font=(UI["font"], 7), anchor="w")
            meta.pack(fill="x")
            rec = {"name": name, "frame": row, "label": lbl, "mark": mark, "meta": meta}
            _settings["rows"].append(rec)
            for w in (row, lbl, mark, meta, col):
                w.bind("<Button-1>", lambda e, n=name: _pick_model(n))
        _refresh_marks()

    def _refresh_marks():
        """Mark which model each target currently uses."""
        tgt_key = _settings.get("target", "global")
        if tgt_key == "global":
            want = get_model()
        else:
            want = slot_models()[tgt_key] if tgt_key < SLOT_COUNT else ""
        for r in _settings.get("rows", []):
            try:
                on = (r["name"] == want) if want else False
                r["mark"].configure(text="●" if on else "")
                r["label"].configure(fg=UI["accent"] if on else UI["text"],
                                     font=(UI["font"], 9, "bold" if on else "normal"))
            except Exception:
                pass

    _settings["populate"] = populate
    _settings["refresh_marks"] = _refresh_marks
    threading.Thread(target=lambda: _ui_post(("settings_models", fetch_models())),
                     daemon=True).start()

    tk.Frame(outer, bg=UI["border"], height=1).pack(fill="x", padx=16)

    # ---- how much detail each answer carries; follows the same target as the model picker
    verb = tk.Frame(outer, bg=UI["surface"])
    verb.pack(fill="x", padx=16, pady=(10, 4))
    tk.Label(verb, text="回答详略", bg=UI["surface"], fg=UI["text"],
             font=(UI["font"], 10, "bold")).pack(side="left")

    verb_hint = tk.Label(outer, text="", bg=UI["surface"], fg=UI["muted"],
                         font=(UI["font"], 8), anchor="w", justify="left",
                         wraplength=SETTINGS_W - 40)
    verb_hint.pack(fill="x", padx=16, pady=(0, 6))

    vbtns = {}
    VERB_CHOICES = ["跟随全局", "简要", "详细"]

    def current_verb_for_target():
        key = _settings.get("target", "global")
        if key == "global":
            return get_verbosity()
        return slot_verbosity_levels()[int(key)] or "跟随全局"

    def apply_verb(level):
        key = _settings.get("target", "global")
        if key == "global":
            if level == "跟随全局":
                return  # global has nothing to fall back to
            set_verbosity(level)
            where = "全局"
        else:
            set_slot_verbosity(int(key), "" if level == "跟随全局" else level)
            where = f"回答{int(key) + 1}"
        refresh_verb_buttons()
        summary_fn = _settings.get("summary")
        if summary_fn:
            try:
                summary_fn()
            except Exception:
                pass
        show_toast(f"{where} 详略 → {level}", "ok")

    def refresh_verb_buttons():
        cur = current_verb_for_target()
        is_global = _settings.get("target", "global") == "global"
        for k, b in vbtns.items():
            on = (k == cur) or (is_global and k == get_verbosity())
            b.configure(bg=UI["accent"] if on else UI["surface2"],
                        fg="#ffffff" if on else UI["text"])
            # "跟随全局" makes no sense as the global target itself
            b.configure(state="disabled" if (is_global and k == "跟随全局") else "normal",
                        fg=UI["muted"] if (is_global and k == "跟随全局") else
                        ("#ffffff" if on else UI["text"]))
        if is_global:
            verb_hint.configure(
                text=f"当前作用于「全局」。选中回答 1–{active_slots()} 可单独设置。")
        else:
            eff = current_verb_for_target()
            if eff == "跟随全局":
                verb_hint.configure(text=f"跟随全局（{get_verbosity()}）")
            else:
                verb_hint.configure(
                    text="两句话，只说做什么和关键约束" if eff == "简要"
                    else "三到五句，补背景、验收标准和边界，仍用连续句子")

    for level in reversed(VERB_CHOICES):
        b = tk.Label(verb, text=level, cursor="hand2", bg=UI["surface2"], fg=UI["text"],
                     font=(UI["font"], 8), padx=8, pady=3)
        b.pack(side="right", padx=(4, 0))
        b.bind("<Button-1>", lambda e, lv=level: apply_verb(lv))
        vbtns[level] = b
    _settings["refresh_verb"] = refresh_verb_buttons
    refresh_verb_buttons()

    pred = tk.Frame(outer, bg=UI["surface"])
    pred.pack(fill="x", padx=16, pady=12)
    left = tk.Frame(pred, bg=UI["surface"])
    left.pack(side="left")
    tk.Label(left, text="输入预测", bg=UI["surface"], fg=UI["text"],
             font=(UI["font"], 10, "bold"), anchor="w").pack(anchor="w")
    state_lbl = tk.Label(left, text="", bg=UI["surface"], fg=UI["muted"],
                         font=(UI["font"], 8), anchor="w")
    state_lbl.pack(anchor="w")

    sw_canvas = tk.Canvas(pred, width=44, height=24, bg=UI["surface"],
                          highlightthickness=0, bd=0, cursor="hand2")
    sw_canvas.pack(side="right", pady=2)
    _settings["toggle"] = {"canvas": sw_canvas, "state": state_lbl}
    _draw_toggle(sw_canvas, state_lbl, predict_is_on())
    sw_canvas.bind("<Button-1>", lambda e: _toggle_predict(sw_canvas, state_lbl))

    foot = tk.Frame(outer, bg=UI["surface"])
    foot.pack(fill="x", padx=16, pady=(0, 12))
    tk.Label(foot, text="改动即保存", bg=UI["surface"],
             fg=UI["muted"], font=(UI["font"], 8)).pack(side="left")

    # Benchmark the models actually in use, so the numbers next to them are measured
    # rather than guessed. Runs in the background; results land in model_stats.json.
    bench_lbl = tk.Label(foot, text="测速这几路", cursor="hand2",
                         bg=UI["surface2"], fg=UI["text"],
                         font=(UI["font"], 8), padx=8, pady=3)
    bench_lbl.pack(side="right")

    def run_bench():
        names = []
        for i in range(active_slots()):
            n = slot_model(i)
            if n and n not in names:
                names.append(n)
        if not names:
            show_toast("没有可测的模型", "warn")
            return
        bench_lbl.configure(text="测速中…", fg=UI["muted"])

        def job():
            data = benchmark_many(names)
            _ui_post(("settings_bench_done", data))

        threading.Thread(target=job, daemon=True).start()

    bench_lbl.bind("<Button-1>", lambda e: run_bench())
    _settings["bench_label"] = bench_lbl

    win.update_idletasks()
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    # Give the model list whatever is left after the rest of the panel, instead of a fixed
    # height: the summary grows with the answer count (up to one line per slot), and a
    # fixed list pushed the footer off the bottom.
    fixed = max(0, int(win.winfo_reqheight()) - int(canvas.winfo_reqheight()))
    avail_h = min(900, sh - 80)
    list_h = max(120, avail_h - fixed - 8)
    canvas.configure(height=list_h)
    # Height is derived from the parts rather than re-measured: an extra update_idletasks()
    # here makes Tk map the undecorated window at 0,0 first and our placement is lost.
    h = min(max(fixed + list_h + 4, 600), avail_h)
    # Centre on both axes: reopening after a count change should not drift to a corner.
    gx = max(20, (sw - SETTINGS_W) // 2)
    gy = max(20, (sh - h) // 2)
    win.geometry(f"{SETTINGS_W}x{h}+{gx}+{gy}")
    win.lift()


def _fill_settings_models(models: list) -> None:
    """Called from the UI thread once the model list arrives."""
    fn = _settings.get("populate")
    if fn is None:
        return
    try:
        fn(models)
    except Exception as e:
        log(f"fill_settings_models error: {e}")


def _on_bench_done(data: dict) -> None:
    """Refresh the metric line under each model once a benchmark finishes."""
    lbl = _settings.get("bench_label")
    if lbl is not None:
        try:
            lbl.configure(text="测速完成 · 再次点击重测", fg=UI["accent"])
        except Exception:
            pass
    for r in _settings.get("rows", []):
        st = (data or {}).get(r["name"])
        prof = model_profile(r["name"])
        bits = [prof.get("tier", "")]
        if st:
            if st.get("ok"):
                bits += [f"{st.get('total_sec', '?')}s", f"质量{st.get('quality_score', 0)}"]
            else:
                bits.append("实测失败")
        else:
            bits.append(prof.get("strength", ""))
        try:
            r["meta"].configure(text=" · ".join(b for b in bits if b))
        except Exception:
            pass
    show_toast(f"测速完成（{len(data or {})} 个模型）", "ok")


def _draw_toggle(canvas, label, on: bool) -> None:
    """Pill switch: filled accent when on, grey when off."""
    try:
        canvas.delete("all")
        w, h = 44, 24
        fill = UI["accent"] if on else "#c4c7cc"
        canvas.create_oval(1, 2, h - 1, h - 2, fill=fill, outline=fill)
        canvas.create_oval(w - h + 1, 2, w - 1, h - 2, fill=fill, outline=fill)
        canvas.create_rectangle(h // 2, 2, w - h // 2, h - 2, fill=fill, outline=fill)
        kx = w - h + 3 if on else 3
        canvas.create_oval(kx, 4, kx + h - 8, h - 4, fill="#ffffff", outline="")
        label.configure(text="已开启 · 会读取对话上下文" if on else "已关闭 · 不消耗 token",
                        fg=UI["accent"] if on else UI["muted"])
    except Exception as e:
        log(f"draw_toggle error: {e}")


def _toggle_predict(canvas, label) -> None:
    """Flip prediction, persist the choice, and keep the label in sync."""
    want = not predict_is_on()
    p = ensure_predictor()
    if p is None:
        save_config({"predict_enabled": want})
        _draw_toggle(canvas, label, want)
        log(f"predict_enabled -> {want} (module unavailable)")
        show_toast("预测开关已保存（预测模块未就绪）", "warn")
        return
    if want:
        p.open_session()
    else:
        p.close_session()
    save_config({"predict_enabled": want})
    _draw_toggle(canvas, label, want)
    log(f"predict_enabled -> {want}")


# ---------------- prediction trigger ----------------
# Nothing fires automatically: prediction costs a model call per request, so it runs
# only when the user asks for it (Ctrl+Shift+Alt+I), and only while the toggle is on.
_pred_state = {"win": None}


def _run_prediction() -> None:
    """One prediction on demand. This is the only entry point that spends tokens."""
    if not predict_is_on():
        show_toast("预测未开启 · 先在设置里打开", "warn")
        return
    p = ensure_predictor()
    if p is None:
        show_toast("预测模块不可用", "err")
        return

    show_toast("正在预测…", "info")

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

    head = tk.Frame(outer, bg=UI["surface"])
    head.pack(fill="x", padx=12, pady=(9, 4))
    tk.Label(head, text="预测的下一句", bg=UI["surface"], fg=UI["text"],
             font=(UI["font"], 10, "bold")).pack(side="left")
    close = tk.Label(head, text="✕", bg=UI["surface"], fg=UI["muted"],
                     font=(UI["font"], 10), cursor="hand2")
    close.pack(side="right")
    close.bind("<Button-1>", lambda e: _close_prediction())

    if not text:
        tk.Label(outer, text="这次没有预测出来（上下文不足或模型未返回）",
                 bg=UI["surface"], fg=UI["muted"], font=(UI["font"], 9),
                 wraplength=POPOVER_W - 40, justify="left", anchor="w").pack(
            fill="x", padx=12, pady=(2, 10))
    else:
        tk.Label(outer, text=text, bg=UI["surface"], fg=UI["text"],
                 font=(UI["font"], 9), wraplength=POPOVER_W - 40,
                 justify="left", anchor="w").pack(fill="x", padx=12, pady=(2, 8))
        btns = tk.Frame(outer, bg=UI["surface"])
        btns.pack(fill="x", padx=12, pady=(0, 10))

        def mk(label, cmd, primary=False):
            b = tk.Label(btns, text=label, cursor="hand2",
                         bg=UI["accent"] if primary else UI["surface2"],
                         fg="#ffffff" if primary else UI["text"],
                         font=(UI["font"], 8), padx=10, pady=3)
            b.pack(side="left", padx=(0, 6))
            b.bind("<Button-1>", lambda e: cmd())
            return b

        def copy_it():
            try:
                set_clipboard_text(text)
                show_toast("已复制", "ok")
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

        mk("填入", insert_it, primary=True)
        mk("复制", copy_it)

    win.update_idletasks()
    w = POPOVER_W
    h = max(90, win.winfo_reqheight())
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    pos = _cursor_pos() or (sw // 2, sh // 3)
    x = min(max(8, pos[0] - w // 2), sw - w - 8)
    y = min(max(8, pos[1] + 24), sh - h - 8)
    win.geometry(f"{w}x{h}+{x}+{y}")
    try:
        win.after(20, lambda: _make_noactivate(win))
    except Exception:
        pass
    win.lift()


def _pick_model(name: str) -> None:
    """Assign the clicked model to whichever target is selected in the panel."""
    key = _settings.get("target", "global")
    if key == "global":
        ok = set_model(name)
        where = "全局"
    else:
        ok = set_slot_model(int(key), name)
        where = f"回答{int(key) + 1}"
    if not ok:
        show_toast("保存失败，改动只在本次运行生效", "warn")

    fn = _settings.get("refresh_marks")
    if fn:
        try:
            fn()
        except Exception:
            pass
    fn2 = _settings.get("summary")
    if fn2:
        try:
            fn2()
        except Exception:
            pass
    # Re-prime so the first request after switching is not cold.
    threading.Thread(target=_warmup, daemon=True).start()
    show_toast(f"{where} → {name or '跟随全局'}", "ok")


def _on_chip_track(root, found) -> None:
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
        return
    if _chip.get("win") is None:
        _render_chip(root)
    if not found:
        _chip_hide()
        _chip["in_field"] = False
        return
    rect, hwnd = found
    if _picker_state.get("win") is not None:
        _chip_hide()
        return
    proc = _proc_name_of(hwnd)
    if _is_excluded(proc):
        _chip_hide()
        _chip["excluded"] = proc
        return
    _chip["excluded"] = None
    _chip["hwnd"] = hwnd

    if not CHIP_HOVER_ONLY:
        _chip_show(rect)
        return

    now = time.time()
    pos = _cursor_pos()
    if not pos:
        _chip_hide()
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
        _chip_hide()
        _chip["cooldown_until"] = now + CHIP_REARM_SEC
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
    _chip_show(rect)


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
# A tiny pill (mic + pencil) that parks inside the focused text field, visible without
# selecting anything. Clicking the pencil rewrites the whole box; clicking the mic dictates.
_chip = {"win": None, "visible": False, "rect": None, "hwnd": None,
         "last_text": "", "pill_rect": None, "excluded": None,
         "enter_at": None, "leave_at": None, "anchor_point": None,
         "in_field": False, "dwell_since": None, "dwell_origin": None,
         "cooldown_until": 0.0, "last_hide_point": None}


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
    """Build the pill from a pre-rendered RGBA image, with a real rounded window region.

    The colour-key approach leaked magenta along the anti-aliased capsule edge, which read
    as a red outline. Clipping the window with SetWindowRgn gives clean edges with no key.
    """
    try:
        win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.configure(bg=UI["chip_pill"])
        win.attributes("-topmost", True)
        try:
            win.attributes("-alpha", 0.98)
        except Exception:
            pass

        CW, CH = CHIP_W, CHIP_H
        canvas = tk.Canvas(win, width=CW, height=CH, bg=UI["chip_pill"],
                           highlightthickness=0, bd=0)
        canvas.pack()

        img_path = CHIP_IMAGE
        photo = None
        try:
            if os.path.exists(img_path):
                photo = tk.PhotoImage(file=img_path)
                canvas.create_image(0, 0, anchor="nw", image=photo)
        except Exception as e:
            log(f"chip image load failed: {e}")

        _chip["win"] = win
        _chip["photo"] = photo          # keep a reference or Tk drops the image
        _chip["canvas"] = canvas

        # Hit zones: three equal bands — dictation | rewrite | settings.
        def on_click(ev):
            try:
                band = CW / 3.0
                if ev.x < band:
                    _chip_dictate()
                elif ev.x < band * 2:
                    _chip_rewrite()
                else:
                    _open_settings()
            except Exception as e:
                log(f"chip click error: {e}")

        canvas.bind("<Button-1>", on_click)
        canvas.bind("<Enter>", lambda e: _chip_hover(True))
        canvas.bind("<Leave>", lambda e: _chip_hover(False))

        win.withdraw()
        win.after(30, lambda: _make_noactivate(win))
        win.after(60, lambda: _apply_round_region(win, CW, CH))
        log(f"in-box chip built (image={os.path.basename(img_path)}, exists={os.path.exists(img_path)})")
    except Exception as e:
        log(f"chip build error: {e}")


def _chip_hover(inside: bool) -> None:
    """Slight feedback on hover; the image itself stays crisp."""
    cv = _chip.get("canvas")
    if not cv:
        return
    try:
        cv.configure(cursor="hand2" if inside else "")
    except Exception:
        pass


def _round_rect(cv, x1, y1, x2, y2, r, **kw):
    """Draw a rounded rectangle on a canvas (smooth polygon with even control points)."""
    x2 -= 1
    y2 -= 1
    pts = [
        x1 + r, y1,
        x1 + r, y1, x2 - r, y1,
        x2 - r, y1, x2, y1,
        x2, y1, x2, y1 + r,
        x2, y1 + r, x2, y2 - r,
        x2, y2 - r, x2, y2,
        x2, y2, x2 - r, y2,
        x2 - r, y2, x1 + r, y2,
        x1 + r, y2, x1, y2,
        x1, y2, x1, y2 - r,
        x1, y2 - r, x1, y1 + r,
        x1, y1 + r, x1, y1,
    ]
    return cv.create_polygon(pts, smooth=True, **kw)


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


def _make_noactivate(win) -> None:
    """Set WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW so clicking the chip keeps editor focus."""
    try:
        win.update_idletasks()
        hwnd = int(win.wm_frame(), 16)
        GWL_EXSTYLE = -20
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOOLWINDOW = 0x00000080
        cur = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                              cur | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except Exception as e:
        log(f"noactivate failed: {e}")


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
        win.update_idletasks()
        cw, ch = win.winfo_reqwidth(), win.winfo_reqheight()

        if _chip["visible"] and _chip.get("pill_rect"):
            # Already shown: hold position, just remember the field for hover checks.
            _chip["rect"] = rect
            return

        pos = _cursor_pos() or ((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)
        mx, my = pos
        x = mx - cw // 2
        y = my - ch - 12
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        x = max(8, min(x, sw - cw - 8))
        if y < 8:
            y = my + 20
        y = max(8, min(y, sh - ch - 8))

        win.geometry(f"+{x}+{y}")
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
                    _chip["visible"] = False
                    _chip["enter_at"] = None
                    _chip["leave_at"] = None
            except Exception:
                try:
                    win.withdraw()
                    _chip["visible"] = False
                except Exception:
                    pass
        run()
    except Exception:
        pass


def _chip_hide() -> None:
    win = _chip.get("win")
    if not win or not _chip["visible"]:
        return
    try:
        # Remember the spot the pill occupied, so hovering there again stays quiet.
        # Using the pill's own anchor (not the pointer's exit point) is what makes the
        # cooldown meaningful: the user returns to the same place, not the same exit path.
        _chip["last_hide_point"] = _chip.get("anchor_point")
        _fade_out_then_hide(win)
    except Exception:
        pass


def _chip_dictate() -> None:
    """Placeholder for dictation: tell the user plainly instead of faking it."""
    _ui_post(("toast", "听写需要系统语音识别，当前未接入", "warn"))


def _chip_rewrite() -> None:
    """Rewrite the whole focused field: select all, then run the normal pipeline."""
    try:
        _chip_hide()
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(0x41, 0, 0, 0)          # Ctrl+A
        user32.keybd_event(0x41, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.15)
        threading.Thread(target=process_selection, daemon=True).start()
    except Exception as e:
        log(f"chip rewrite error: {e}")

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


def generate_candidates_streaming(text: str, on_ready, on_progress=None) -> list:
    """Generate N candidates in parallel, each streamed; on_ready(index, text) fires per result.

    Parallel + streaming is the main speed win: N requests overlap instead of one long
    serial generation, and each card fills as soon as its own stream finishes.
    Each slot runs on its own configured model (falling back to the global one).
    """
    import concurrent.futures as cf
    style = load_style_profile() or "(infer from the draft)"
    hint = _draft_hint(text)
    n = min(CANDIDATES, len(VARIANT_ANGLES))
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
        # Two attempts: a reasoning model occasionally returns an empty message when the
        # token budget is consumed by thinking. One retry covers that without stalling.
        for attempt in (1, 2):
            acc.clear()
            try:
                out = _call_model_stream(sysp, hint, max_tokens=900,
                                         temperature=0.45 if attempt == 1 else 0.6,
                                         on_delta=on_delta, model=model_name)
                out = _strip_fence(out)
            except Exception as e:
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
        if on_ready:
            try:
                on_ready(i, out, False)
            except Exception as e:
                log(f"on_ready({i}) raised: {type(e).__name__}: {e}")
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
        show_toast(f"✓ 已应用：{len(draft)} → {len(chosen)} 字", "ok")
    except Exception as e:
        log(f"apply error: {type(e).__name__}: {e}")
        show_toast(f"粘贴失败：{str(e)[:50]}", "err")


def process_selection() -> None:
    """Grab the draft, open the panel immediately, then fill cards as candidates stream in."""
    try:
        t_start = time.time()
        before = get_clipboard_text()
        tap_ctrl(VK_C)
        time.sleep(0.28)
        draft = get_clipboard_text().strip()
        if not draft:
            draft = (before or "").strip()
        if not draft:
            log("no selection / empty clipboard")
            show_toast("未选中任何文字 / 剪贴板为空", "warn")
            return
        if len(draft) < SEED_MIN_CHARS:
            log(f"draft too short even as a seed ({len(draft)})")
            show_toast("内容太短，至少给一两个字作为种子", "warn")
            return
        if len(draft) > MAX_CHARS:
            log(f"skipped oversized draft ({len(draft)} chars)")
            show_toast(f"文字过长（{len(draft)} 字），已跳过", "warn")
            return

        is_seed = len(draft) < MIN_CHARS
        anchor = _cursor_pos()
        # Open the popover first, anchored at the cursor, so the user sees it within ~200ms.
        _ui_post(("picker", draft, [], anchor))
        log(f"popover opened in {time.time()-t_start:.2f}s (seed={is_seed}, anchor={anchor})")

        if not PICKER_ENABLED:
            _apply_choice(draft, optimize_text(draft))
            return

        def on_ready(i, text, cached=False):
            _ui_post(("picker_update", i, text, cached))

        def on_progress(i, partial):
            _ui_post(("picker_update", i, partial))

        cands = generate_candidates_streaming(draft, on_ready, on_progress)
        log(f"candidates ready in {time.time()-t_start:.2f}s total ({len(cands)} good)")
        if not cands:
            show_toast("没有生成有效建议", "warn")
    except Exception as e:
        log(f"ERROR: {type(e).__name__}: {e}")
        show_toast(f"出错：{type(e).__name__}: {str(e)[:60]}", "err")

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


def main() -> int:
    # Hidden message-only window is enough for RegisterHotKey(NULL).
    if not user32.RegisterHotKey(None, HOTKEY_ID, MODS, VK_P):
        err = ctypes.get_last_error()
        log(f"RegisterHotKey failed: {err}")
        return 1
    # Secondary hotkey for the settings panel; harmless if another app owns it.
    if not user32.RegisterHotKey(None, HOTKEY_ID_SETTINGS, MODS, VK_O):
        log(f"settings hotkey unavailable (err {ctypes.get_last_error()})")
    # On-demand prediction. Only spends tokens when pressed and the toggle is on.
    if not user32.RegisterHotKey(None, HOTKEY_ID_PREDICT, MODS, VK_I):
        log(f"prediction hotkey unavailable (err {ctypes.get_last_error()})")
    # Remember the user's window BEFORE Tk exists, so focus can be handed back.
    prev_fg = user32.GetForegroundWindow()
    mouse_on = start_mouse_hook()
    threading.Thread(target=_ui_loop, daemon=True).start()
    _ui_ready.wait(timeout=5)
    # Creating the Tk root activates this process. Give the foreground back so the
    # user's editor keeps the caret; without this the chip can never detect a field.
    threading.Thread(target=_restore_focus, args=(prev_fg,), daemon=True).start()
    threading.Thread(target=_warmup, daemon=True).start()
    if CHIP_ENABLED:
        threading.Thread(target=_chip_watch_loop, daemon=True).start()
    # Prediction is a separate opt-in module (predict.py). It is never imported here, so it
    # cannot run or spend tokens. State the fact in the startup log every time.
    # Prediction is opt-in and persisted: restore it from config if it was left on.
    if _cfg.get("predict_enabled"):
        threading.Thread(target=ensure_predictor, daemon=True).start()
    log(f"started | hotkey=Ctrl+Shift+Alt+P | settings=Ctrl+Shift+Alt+O | predict=Ctrl+Shift+Alt+I | side_button={MOUSE_SIDE_BUTTON if mouse_on else 'off'} | picker={'on' if PICKER_ENABLED else 'off'} | chip={'on' if CHIP_ENABLED else 'off'} | candidates={CANDIDATES} | predict_toggle={'on' if _cfg.get('predict_enabled') else 'off'} | slots={slot_models()} | gateway={GATEWAY_URL} | model={MODEL}")
    # Show a short toast at startup so the user can see it is alive and warm.
    if SHOW_ON_START:
        show_toast("改写已就绪 · 选中文字按前进侧键", "ok")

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

    stop_mouse_hook()
    user32.UnregisterHotKey(None, HOTKEY_ID)
    user32.UnregisterHotKey(None, HOTKEY_ID_SETTINGS)
    user32.UnregisterHotKey(None, HOTKEY_ID_PREDICT)
    log("stopped")
    return 0

if __name__ == "__main__":
    sys.exit(main())
