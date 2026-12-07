import json
import os
from pathlib import Path
from string import Formatter
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
import unittest
from threading import Event
from unittest.mock import MagicMock, patch

from ui_fixture import UIFixture
from model_client import ModelError, Result, Usage
from ui_design import Capsule, VoiceState, capsule_region, palette
from ui_strings import STRINGS, translate


class CatalogTests(unittest.TestCase):
    def test_resources_cover_both_languages(self):
        for key, pair in STRINGS.items():
            self.assertEqual(len(pair), 2, key)
            self.assertTrue(all(pair), key)
            expected = {name for _, name, _, _ in Formatter().parse(pair[0]) if name}
            actual = {name for _, name, _, _ in Formatter().parse(pair[1]) if name}
            self.assertEqual(expected, actual, key)

    def test_three_disjoint_regions(self):
        for width, height in ((118, 36), (164, 36), (200, 40)):
            sample = [capsule_region(x, height / 2, width, height) for x in range(width)]
            self.assertEqual(list(dict.fromkeys(name for name in sample if name)),
                             ["voice", "optimize", "settings"])
            self.assertIsNone(capsule_region(width/2, 0, width, height))
            self.assertIsNone(capsule_region(width-1, height/2, width, height))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.fixture = UIFixture()
        self.addCleanup(self.fixture.close)
        self.app = self.fixture.app

    def test_legacy_config_and_model_routing(self):
        app = self.app
        self.assertEqual(app.UI_LANGUAGE, "zh-CN")
        self.assertEqual(app.UI["surface"], palette("light")["surface"])
        app._cfg.update({"verbosity": "详细", "slot_models": ["gemini-test"],
                         "chip_dwell_sec": 0.23, "popover_pos": [20, 30]})
        self.assertTrue(app.save_config({"language": "en", "theme": "dark"}))
        stored = json.loads(Path(app.CONFIG_PATH).read_text(encoding="utf-8"))
        self.assertEqual(stored["verbosity"], "详细")
        self.assertEqual(stored["slot_models"], ["gemini-test"])
        self.assertEqual(stored["chip_dwell_sec"], 0.23)
        self.assertEqual(stored["popover_pos"], [20, 30])
        with self.assertRaisesRegex(ModelError, "model_not_admitted"):
            app.model_route(app.slot_model(0))
        self.assertEqual(app.model_route(app.slot_model(1))["provider"], "opencode")

    def test_parallel_results_timeout_error_and_cache(self):
        app = self.app
        app.CANDIDATES = 4
        app._cfg["slot_models"] = ["gpt-6-luna", "deepseek-v4.1-flash", "glm-5.3-flash",
                                   "gemini-3.1-flash-lite"]
        active = __import__("threading").Barrier(3)

        def stream(_system, _message, *, model, on_delta, **_):
            active.wait(timeout=2)
            if model == "opencode:deepseek-v4.1-flash":
                raise ModelError("timeout")
            if model == "opencode:glm-5.3-flash":
                raise ModelError("empty_response")
            on_delta("part")
            return Result("complete", Usage(), 1, 0.1, 0.2, 1)

        original_cache_key = app.result_cache_key
        with patch.object(app, "_call_model_stream", side_effect=stream), \
                patch.object(app, "load_style_profile", return_value=""), \
                patch.object(app, "result_cache_key",
                             side_effect=lambda *args: "fixture-cache" if args[3] == "gemini:gemini-3.1-flash-lite"
                             else original_cache_key(*args)), \
                patch.object(app, "cache_get", side_effect=lambda key: "cached result" if key == "fixture-cache" else ""), \
                patch.object(app, "cache_put"):
            ready, progress, errors = MagicMock(), MagicMock(), MagicMock()
            result = app.generate_candidates_streaming("A fictional release note.", ready, progress, on_failure=errors)
        self.assertEqual(result, ["complete", "cached result"])
        ready.assert_any_call(0, "complete", False)
        ready.assert_any_call(3, "cached result", True)
        progress.assert_called_once_with(0, "part")
        errors.assert_any_call(1, "timeout")
        errors.assert_any_call(2, "error")

    def test_picker_disabled_revalidates_before_direct_paste(self):
        app = self.app
        app.PICKER_ENABLED = False
        with patch.object(app, "get_clipboard_text", side_effect=["Fictional draft", "Fictional rewrite"]), \
                patch.object(app, "_selection_target", return_value=(1, 2)), \
                patch.object(app, "_copy_current_selection", return_value="Fictional draft"), \
                patch.object(app, "tap_ctrl") as key, \
                patch.object(app, "optimize_text", return_value="Fictional rewrite"):
            app.process_selection()
        key.assert_called_once_with(app.VK_V)
        app.set_clipboard_text.assert_called_once_with("Fictional rewrite")
        events = []
        while not app._ui_queue.empty():
            events.append(app._ui_queue.get_nowait()[0])
        self.assertNotIn("picker", events)
        self.assertEqual(events.count("chip_busy"), 2)


    def test_replace_copies_when_focus_or_selection_changes(self):
        app = self.app
        target = (10, 20)
        for selected, focus in (("Another draft", target), ("Original", (10, 21))):
            with self.subTest(selected=selected, focus=focus), \
                    patch.object(app, "_copy_current_selection", return_value=selected), \
                    patch.object(app, "_selection_target", return_value=focus), \
                    patch.object(app, "tap_ctrl") as key:
                app.set_clipboard_text.reset_mock()
                app._apply_choice("Original", "Revised", target)
                app.set_clipboard_text.assert_called_once_with("Revised")
                key.assert_not_called()
                app.record_history.assert_not_called()


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "A Tk display is required")
class TkTests(unittest.TestCase):
    def setUp(self):
        self.fixture = UIFixture()
        self.addCleanup(self.fixture.close)
        self.app = self.fixture.app
        self.app._load_tk()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app._ui_root = self.root
        self.addCleanup(self.destroy_root)

    def destroy_root(self):
        self.root.update_idletasks()
        self.app._close_picker()
        self.app._close_settings()
        self.root.destroy()

    def test_counts_long_text_and_request_isolation(self):
        app = self.app
        for count in (1, 3, 6):
            app.CANDIDATES = count
            previous, current = object(), object()
            app._dispatch_ui(self.root, ("picker", "Fictional release notes. "*60, (1450, 1100), current))
            app._dispatch_ui(self.root, ("picker_update", previous, 0, "Stale text", "success"))
            app._dispatch_ui(self.root, ("picker_update", current, 0, "Long result. "*180, "streaming"))
            self.root.update()
            self.assertEqual(len(app._picker_state["cards"]), count)
            self.assertEqual(app._picker_state["cards"][0]["state"].cget("text"), app.tr("streaming"))
            win = app._picker_state["win"]
            self.assertLessEqual(win.winfo_y()+win.winfo_height(), win.winfo_screenheight())
            app._picker_state["canvas"].yview_moveto(1)
            self.assertGreater(app._picker_state["canvas"].yview()[0], 0.0)
            app._dispatch_ui(self.root, ("picker_update", current, 0, "", "timeout"))
            app._copy_index(0)
            app._choose_index(0)
            app._dispatch_ui(self.root, ("picker_update", current, 0, "Final", "success"))
            app._copy_index(0)
            app.set_clipboard_text.assert_called_with("Final")
            copied = Event()
            with patch.object(app, "set_clipboard_text", side_effect=lambda _: copied.set()) as clipboard:
                app._choose_index(0)
                self.assertTrue(copied.wait(1))
                clipboard.assert_called_once_with("Final")
            app._paste.assert_not_called()
            self.assertIsNone(app._picker_state["win"])

    def test_picker_keyboard_and_language(self):
        app = self.app
        app.CANDIDATES = 1
        app.UI_LANGUAGE = "en"
        app._skeleton(self.root, "Fictional draft.", (100, 100))
        app._update_picker(0, "Fictional candidate", state="success")
        win = app._picker_state["win"]
        self.root.update()
        win.focus_force()
        self.root.update()
        copied = Event()
        with patch.object(app, "set_clipboard_text", side_effect=lambda _: copied.set()) as clipboard:
            win.event_generate("<KeyPress-1>")
            self.root.update()
            self.assertTrue(copied.wait(1))
            clipboard.assert_called_once_with("Fictional candidate")
        app._paste.assert_not_called()
        app._skeleton(self.root, "Fictional draft.", (100, 100))
        win = app._picker_state["win"]
        self.root.update()
        win.focus_force()
        win.event_generate("<Escape>")
        self.root.update()
        self.assertIsNone(app._picker_state["win"])

    def test_capsule_selection_press_and_busy(self):
        callbacks = {name: MagicMock() for name in
                     ("voice", "voice_unavailable", "optimize", "settings")}
        capsule = Capsule(self.root, lambda key: translate("en", key), callbacks,
                          width=164, height=36, show_hint=MagicMock(), hide_hint=MagicMock())
        left, center, right = (SimpleNamespace(x=x, y=18) for x in (18, 82, 146))
        capsule._press(center)
        capsule._release(right)
        for event in (left, center, right):
            capsule._press(event)
            capsule._release(event)
        callbacks["voice_unavailable"].assert_called_once()
        callbacks["voice"].assert_not_called()
        callbacks["optimize"].assert_called_once()
        callbacks["settings"].assert_called_once()
        capsule.optimizing = True
        capsule._press(center)
        capsule._release(center)
        callbacks["optimize"].assert_called_once()

    def test_hover_gate_and_cooldown(self):
        app = self.app
        app.CHIP_ENABLED = True
        app.CHIP_HOVER_ONLY = True
        app._render_chip(self.root)
        field = ((100, 190, 700, 480), 10)
        app._cursor_pos.return_value = (340, 350)

        with patch.object(app.time, "time", return_value=100.0) as now, \
                patch.object(app, "_chip_show") as show, patch.object(app, "_chip_hide") as hide:
            app._on_chip_track(self.root, field)
            show.assert_not_called()
            now.return_value += app.CHIP_DWELL_SEC + 0.1
            app._on_chip_track(self.root, field)
            show.assert_called_once_with(field[0])

            app._chip.update(visible=True, pill_rect=(290, 300, 454, 336))
            for pos in ((312, 319), (365, 319), (433, 319)):
                app._cursor_pos.return_value = pos
                app._on_chip_track(self.root, field)
            hide.assert_not_called()
            app._cursor_pos.return_value = (800, 500)
            app._on_chip_track(self.root, field)
            now.return_value += app.CHIP_LEAVE_GRACE + 0.1
            app._on_chip_track(self.root, field)
            hide.assert_called_once()
            self.assertGreater(app._chip["cooldown_until"], now.return_value)

    def test_settings_language_theme_and_single_window(self):
        app = self.app
        app._settings["page"] = "appearance"
        app._render_settings(self.root)
        win = app._settings["win"]
        app._render_settings(self.root)
        self.assertIs(app._settings["win"], win)

        def children(widget):
            for item in widget.winfo_children():
                yield item
                yield from children(item)

        def click(text):
            controls = [item for item in children(app._settings["win"])
                        if isinstance(item, (tk.Button, ttk.Button)) and item.cget("text") == text]
            self.assertEqual(len(controls), 1, text)
            controls[0].invoke()
            self.root.update()

        click("英语")
        click("Dark")
        click("Generation")
        self.assertEqual(app.UI_LANGUAGE, "en")
        self.assertEqual(app.UI["surface"], palette("dark")["surface"])
        self.assertEqual(json.loads(Path(app.CONFIG_PATH).read_text(encoding="utf-8"))["language"], "en")
        app._warmup.assert_not_called()
        app.benchmark_many.assert_not_called()


if __name__ == "__main__":
    unittest.main()
