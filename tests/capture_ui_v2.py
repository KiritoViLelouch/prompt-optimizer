"""Capture Tk views on a local display using synthetic drafts and inert I/O."""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import tkinter as tk
from time import perf_counter

from PIL import ImageGrab

from ui_fixture import ROOT, UIFixture
from ui_design import VoiceState, palette


SAMPLE = {
    "en": ("Review the release notes before publishing. Flag any unclear changes.",
           "Review the release notes and identify unclear changes before publication.",
           "Group changes by impact and explain why each change matters to readers. "),
    "zh-CN": ("发布前审阅这份更新说明，标出表述含糊的变更。",
              "审阅更新说明，标出可能引起误解的变更，并在发布前修订。",
              "按影响范围归类变更，说明每项变更对读者的意义，并建议可以直接采用的改写。"),
}


def settle(root):
    root.update_idletasks()
    root.update()


def screenshot(root, win, path):
    settle(root)
    l, t = win.winfo_rootx(), win.winfo_rooty()
    w, h = win.winfo_width(), win.winfo_height()
    ImageGrab.grab(bbox=(l, t, l+w, t+h)).save(path)
    return w, h


def capture_v2(directory, scale):
    fixture = UIFixture()
    root = tk.Tk()
    root.tk.call("tk", "scaling", scale * 96 / 72)
    root.withdraw()
    app = fixture.app
    timings = {}
    try:
        for lang in SAMPLE:
            draft, concise, detailed = SAMPLE[lang]
            app.UI_LANGUAGE = lang
            app._cfg["language"] = lang
            for theme in ("light", "dark"):
                app.UI.update(palette(theme, lang))
                app._cfg["theme"] = theme
                for count in (1, 3, 6):
                    app.CANDIDATES = count
                    app._cfg.update(slot_models=["gpt-6-luna", "gemini-3.1-flash-lite"],
                                    slot_verbosity=["简要", "详细"])
                    started = perf_counter()
                    app._skeleton(root, draft if count <= 3 else (draft+" ")*9, (60, 60))
                    for i in range(count):
                        if i == 1:
                            app._update_picker(i, detailed*(7 if count == 6 else 1), state="streaming")
                        elif i == 2:
                            app._update_picker(i, "", state="timeout")
                        elif i == 4:
                            app._update_picker(i, "", state="error")
                        else:
                            app._update_picker(i, concise, state="cached" if i else "success")
                    settle(root)
                    name = f"{lang}-{theme}-picker-{count}"
                    elapsed = (perf_counter()-started)*1000
                    w, h = screenshot(root, app._picker_state["win"], directory / f"{name}.png")
                    timings[name] = {"width": w, "height": h, "fixture_construction_ms": round(elapsed, 1)}
                    app._close_picker()
                app.CANDIDATES = 3
                for page in ("generation", "workflow", "appearance"):
                    app._settings["page"] = page
                    app._render_settings(root)
                    screenshot(root, app._settings["win"], directory / f"{lang}-{theme}-settings-{page}.png")
                    app._close_settings()

            app._render_chip(root)
            chip = app._chip["canvas"]
            window = app._chip["win"]
            window.geometry("+40+40")
            window.deiconify()
            app._chip["visible"] = True
            states = (
                ("idle", None, None, VoiceState.DISABLED, False, False),
                ("hover", "settings", None, VoiceState.DISABLED, False, False),
                ("voice-hover", "voice", None, VoiceState.DISABLED, False, False),
                ("voice-pressed", "voice", "voice", VoiceState.DISABLED, False, False),
                ("optimize-hover", "optimize", None, VoiceState.DISABLED, False, False),
                ("pressed", "optimize", "optimize", VoiceState.DISABLED, False, False),
                ("settings-pressed", "settings", "settings", VoiceState.DISABLED, False, False),
                ("optimizing", None, None, VoiceState.DISABLED, True, False),
                ("cooldown", None, None, VoiceState.DISABLED, False, True),
                ("mock-recording", None, None, VoiceState.RECORDING, False, False),
                ("mock-transcribing", "voice", None, VoiceState.TRANSCRIBING, False, False),
            )
            for name, hovered, pressed, voice, optimizing, cooldown in states:
                chip.hovered, chip.pressed, chip.voice = hovered, pressed, voice
                chip.optimizing, chip.cooldown = optimizing, cooldown
                chip.paint()
                if name == "mock-transcribing":
                    chip.show_hint(chip._hint("voice"))
                    settle(root)
                    hint = app._chip["hint"]
                    l, t = min(window.winfo_rootx(), hint.winfo_rootx()), hint.winfo_rooty()
                    r = max(window.winfo_rootx()+window.winfo_width(), hint.winfo_rootx()+hint.winfo_width())
                    ImageGrab.grab(bbox=(l, t, r, window.winfo_rooty()+window.winfo_height())).save(
                        directory / f"{lang}-capsule-{name}.png")
                    chip.hide_hint()
                else:
                    screenshot(root, window, directory / f"{lang}-capsule-{name}.png")
            timings[f"{lang}-capsule"] = {"width": chip.w, "height": chip.h,
                                           "tk_dpi": round(root.winfo_fpixels("1i"), 2)}
            window.destroy()
            app._chip.update(win=None, canvas=None, visible=False)
        (directory / "fixture-timings.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")
    finally:
        root.destroy()
        fixture.close()


def capture_before(directory, before):
    source = subprocess.check_output(["git", "show", f"{before}:src/prompt_optimizer_clipboard.py"],
                                     cwd=ROOT, encoding="utf-8")
    # The only X11 compatibility substitutions in the baseline are cursor names.
    source = source.replace('"size_nw_se"', '"sizing"').replace('"size_ne_sw"', '"sizing"')
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as temp:
        location = Path(temp) / "baseline.py"
        location.write_text(source, encoding="utf-8")
        fixture = UIFixture(location)
        root = tk.Tk()
        root.withdraw()
        app = fixture.app
        try:
            draft, concise, detailed = SAMPLE["zh-CN"]
            app._skeleton(root, draft, (60, 60))
            for index, text in enumerate((concise, detailed, "")):
                app._update_picker(index, text)
            screenshot(root, app._picker_state["win"], directory / "before-picker.png")
            app._close_picker()
            app._render_settings(root)
            app._fill_settings_models(app.fetch_models())
            screenshot(root, app._settings["win"], directory / "before-settings.png")
            app._close_settings()
            app._render_chip(root)
            win = app._chip["win"]
            win.geometry("+40+40")
            win.deiconify()
            screenshot(root, win, directory / "before-capsule.png")
        finally:
            root.destroy()
            fixture.close()


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--before", help="Git revision for the old Tk views")
    parser.add_argument("--scale", type=int, choices=(100, 125, 150, 200), default=100,
                        help="Tk scaling as a percentage of 96 DPI")
    options = parser.parse_args()
    options.directory.mkdir(parents=True, exist_ok=True)
    capture_v2(options.directory, options.scale / 100)
    if options.before:
        capture_before(options.directory, options.before)
