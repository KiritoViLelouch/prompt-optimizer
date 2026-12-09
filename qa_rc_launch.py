# -*- coding: utf-8 -*-
"""Isolated RC launcher for Windows native acceptance.

Everything the app writes is redirected into a throw-away profile, so the production
directory (C:\\Users\\o\\.prompt-optimizer) is never touched. The source is the RC
worktree, never the main clone.

    python qa_rc_launch.py capture   # entry A: static Qt capture
    python qa_rc_launch.py run       # entry B: real interactive window
    python qa_rc_launch.py env       # print the resolved isolation map
"""
import os
import runpy
import sys
from pathlib import Path

RC = Path(__file__).resolve().parent
PROFILE = RC.parent / "po-rc-profile"

FILES = {
    "PROMPT_OPT_CONFIG": "config.json",
    "PROMPT_OPT_STATS": "model_stats.json",
    "PROMPT_OPT_HISTORY": "history.jsonl",
    "PROMPT_OPT_CACHE": "result_cache.json",
    "PROMPT_OPT_LOG": "runs.log",
    "PROMPT_OPT_STYLE": "style_profile.md",
    "PROMPT_OPT_AOI": "aoi.db",
    "PROMPT_OPT_PROFILES": "prompt_profiles.json",
    "CODEX_SESSIONS": "codex_sessions",
    "DSH_SESSIONS": "dsh_sessions",
}


def prepare():
    PROFILE.mkdir(parents=True, exist_ok=True)
    for key in [k for k in os.environ if k.startswith("PROMPT_OPT_")]:
        del os.environ[key]
    for key, name in FILES.items():
        os.environ[key] = str(PROFILE / name)
    # Keys are read from the existing profile: read-only use, never copied or printed.
    os.environ.pop("PROMPT_OPT_KEY_FILE", None)
    os.environ.pop("PROMPT_OPT_GEMINI_KEY_FILE", None)
    sys.path.insert(0, str(RC / "src"))
    sys.path.insert(0, str(RC / "tests"))
    return PROFILE


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "env"
    profile = prepare()
    if mode == "env":
        print("source :", RC / "src")
        print("profile:", profile)
        for key, name in FILES.items():
            print("  %-22s %s" % (key, os.environ[key]))
        return
    if mode == "capture":
        script = RC / "tests" / "capture_qt_ui.py"
    elif mode == "run":
        script = RC / "src" / "prompt_optimizer_clipboard.py"
    else:
        raise SystemExit("usage: qa_rc_launch.py [env|capture|run]")
    print("launching:", script)
    print("profile  :", profile)
    if mode == "capture":
        # capture_qt_ui.py takes its output directory as the first argument.
        out = RC / "qa-captures-rc"
        sys.argv = [str(script), str(out)]
        print("output   :", out)
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
