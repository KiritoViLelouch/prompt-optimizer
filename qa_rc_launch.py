# -*- coding: utf-8 -*-
"""Isolated RC launcher for Windows native acceptance.

Everything the app writes is redirected into a throw-away profile, so the production
directory (C:\\Users\\o\\.prompt-optimizer) is never touched. The source is the RC
worktree, never the main clone.

    python qa_rc_launch.py capture   # entry A: static Qt capture
    python qa_rc_launch.py local     # native interaction with offline candidates
    python qa_rc_launch.py local-check  # check the local policy without input hooks
    python qa_rc_launch.py run       # legacy live-capable entry
    python qa_rc_launch.py env       # print the resolved isolation map
"""
from io import BytesIO
import json
import os
import runpy
import sys
from tempfile import TemporaryDirectory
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


def prepare(profile=PROFILE):
    profile.mkdir(parents=True, exist_ok=True)
    for key in [k for k in os.environ if k.startswith("PROMPT_OPT_")]:
        del os.environ[key]
    for key, name in FILES.items():
        os.environ[key] = str(profile / name)
    # Keys are read from the existing profile: read-only use, never copied or printed.
    os.environ.pop("PROMPT_OPT_KEY_FILE", None)
    os.environ.pop("PROMPT_OPT_GEMINI_KEY_FILE", None)
    sys.path.insert(0, str(RC / "src"))
    sys.path.insert(0, str(RC / "tests"))
    return profile


def deny_cloud(*args, **kwargs):
    raise ValueError("qa_cloud_disabled")


def offline_candidate(request, *, timeout):
    wire = json.loads(request.data)
    action = wire["messages"][-1]["content"]
    result = ("请先给出结论，再列出两项可以验证的改进建议。"
              if '"feedback"' in action else "请审阅这份示例说明，并给出两项可以验证的改进建议。")
    stream = wire["stream"]
    choice = {"delta" if stream else "message": {"content": result}, "finish_reason": "stop"}
    response = json.dumps({"choices": [choice], "usage": {"prompt_tokens": 0, "completion_tokens": 0}})
    return BytesIO((f"data: {response}\n\ndata: [DONE]\n\n" if stream else response).encode("utf-8"))


class LocalCredentialStore:
    def read(self, provider):
        return "offline-fixture-only"

    def write(self, provider, value):
        deny_cloud()


def local_mode(profile, *, check=False):
    prepare(profile)
    os.environ.update(PROMPT_OPT_UI="qt", PROMPT_OPT_HISTORY_ENABLED="0",
                      PROMPT_OPT_KEY_FILE=str(profile / "no-opencode-key"),
                      PROMPT_OPT_GEMINI_KEY_FILE=str(profile / "no-gemini-key"))
    # No inherited offscreen override for the actual Windows interaction.
    if not check:
        os.environ.pop("QT_QPA_PLATFORM", None)

    def deny_network(event, args):
        if event.startswith("socket.") and event not in ("socket.__new__", "socket.bind"):
            deny_cloud()

    sys.addaudithook(deny_network)
    import prompt_optimizer_clipboard as core
    from aoi import semantic
    from model_client import Client, Operation

    core.credentials.store = LocalCredentialStore()
    core.credentials.legacy_paths = {}
    core._model_client = Client(lambda _: "offline-fixture-only", open_request=offline_candidate)
    core.aoi_memory.authorize_semantic = deny_cloud
    permit_source = core.aoi_memory.permit_source
    def local_source_permission(namespace, permit):
        if permit:
            deny_cloud()
        return permit_source(namespace, False)
    core.aoi_memory.permit_source = local_source_permission
    core.aoi_memory.provider = deny_cloud
    core.aoi_store.configure(enabled=True, learn=True, apply=True, retain_full=False,
                             cloud_selected=False, personal_examples=False, personal_send=False,
                             external_examples=False)
    semantic.pause(core.aoi_store)
    core.aoi_evidence.refresh()
    if not core.save_config({"scenario": "writing", "overlay_mode": "compact", "candidates": 1}):
        raise RuntimeError("Cannot write the temporary QA configuration")
    print("Offline Windows QA profile", profile, flush=True)
    try:
        if not check:
            return core.main()
        if semantic.claim(core.aoi_store) is not None:
            raise RuntimeError("Cloud job unexpectedly claimable")
        session = core.new_enhancement_session("请改写这份合成示例说明。", single=True)
        candidate, = session.candidate_ids
        pending = session.start_initial(candidate)
        if not core.run_enhancement(session, pending, Operation(35, 1)):
            raise RuntimeError("Offline candidate did not complete")
        from datetime import datetime, timedelta
        from aoi.evidence import Event, LIVE
        from aoi.store import now

        core.aoi_memory.configure(personal_examples=True)
        core.aoi_store.authorize(LIVE, allow_generalize=True)
        at = datetime.fromisoformat(now())
        for i in range(3):
            event = Event(f"qa{i}", LIVE, f"qa{i}", "raw_only", "live_optimize", "human_verified",
                          "confirmed_editor", (at - timedelta(days=i+1)).isoformat(),
                          scenario="writing", raw="以后改写先给结论，再列步骤。")
            if not core.aoi_evidence.submit(event):
                raise RuntimeError("Evidence capture is unavailable")
            core.aoi_evidence.queue.join()
        edit = Event("qa-edit", LIVE, "qa-edit", "user_edited", "live_optimize", "human_verified",
                     "confirmed_editor", now(), scenario="writing", raw="请改写这份合成示例说明。",
                     ai="请审阅这份示例说明，并给出改进建议。", final="请先给出结论，再给出两条示例建议。")
        if not core.aoi_evidence.submit(edit):
            raise RuntimeError("Edited evidence could not be recorded")
        core.aoi_evidence.queue.join()
        policy = core.aoi_memory.digest()
        if not any(rule["topic"] == "conclusion_first" and rule["status"] == "active" for rule in policy["rules"]):
            raise RuntimeError("Local evidence did not activate a rule")
        if not policy["examples"] or any(example["allow_external_send"] for example in policy["examples"]):
            raise RuntimeError("Local personal example was absent or allowed to send")
        if policy["jobs"] or policy["semantic"]["enabled"] or policy["policy"]["personal_send"]:
            raise RuntimeError("Unexpected cloud or sharing state")
        print("PASS mock candidate, local governance, authorized personal example kept local, cloud disabled")
        return 0
    finally:
        core.aoi_memory.stop()
        core.aoi_evidence.queue.join()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "env"
    if mode in ("local", "local-check"):
        with TemporaryDirectory(prefix="prompt-optimizer-qa-") as folder:
            return local_mode(Path(folder), check=mode == "local-check")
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
        raise SystemExit("usage: qa_rc_launch.py [env|capture|local|local-check|run]")
    print("launching:", script)
    print("profile  :", profile)
    if mode == "capture":
        # capture_qt_ui.py takes its output directory as the first argument.
        out = RC / "qa-captures-rc"
        sys.argv = [str(script), str(out)]
        print("output   :", out)
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    sys.exit(main())
