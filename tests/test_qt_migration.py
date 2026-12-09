"""Offline coverage for the Qt controller and widget entry points."""

from ctypes import POINTER, cast, wintypes
import json
import os
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from ui_fixture import UIFixture

try:
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRect, QThread, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QScrollArea
except ImportError:
    QApplication = None

if QApplication:
    from ui.qt.capsule import Capsule
    from ui.qt.components import CheckBox, TextBlock
    from ui.qt.design import model_name
    from ui.qt.runtime import QtRuntime, run
    from ui.qt.windows import from_native, to_native


@unittest.skipUnless(QApplication, "Requires requirements-qt.txt")
class QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name != "nt" and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.fixture = UIFixture()
        self.core = self.fixture.app
        self.runtime = QtRuntime(self.core)
        self.core._ui_sink = self.runtime.incoming.emit
        self.addCleanup(self.close_fixture)

    def close_fixture(self):
        for widget in self.qt.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.core._ui_sink = None
        self.fixture.close()

    def settle(self):
        for _ in range(3):
            self.qt.processEvents()

    def click(self, button):
        QTest.mouseClick(button, Qt.MouseButton.LeftButton, pos=button.rect().center())
        self.settle()

    def choose(self, text):
        return next(button for button in self.runtime.settings.findChildren(QPushButton)
                    if button.isVisible() and text in (button.text(), button.accessibleName()))

    def switch_overlay(self, picker):
        card = picker.cards[picker.current]
        if picker.mode == "compact":
            self.assertTrue(card.inline_adjust.isVisible())
            self.click(card.inline_adjust)
            return
        self.assertTrue(card.model_label.isVisible())
        self.click(card.model_label)
        card.model_menu.setActiveAction(card.menu.menuAction())
        QTest.keyClick(card.model_menu, Qt.Key.Key_Right)
        self.settle()
        self.assertTrue(card.menu.isVisible())
        target = card.menu.actionGeometry(card.compact_action).center()
        QTest.mouseClick(card.menu, Qt.MouseButton.LeftButton, pos=target)
        self.settle()

    def test_capsule_independent_hits_busy_and_alpha(self):
        runtime, core = self.runtime, self.core
        runtime.ensure_capsule()
        runtime.show_capsule((80, 120, 650, 450))
        self.settle()
        widget = runtime.capsule
        picker_worker = threading.Event()
        with patch.object(core, "_chip_dictate") as voice, patch.object(core, "tap_ctrl") as key, \
                patch.object(core, "process_selection", side_effect=lambda **_options: picker_worker.set()) as process:
            self.click(widget.segments["voice"])
            voice.assert_called_once()
            self.click(widget.segments["settings"])
            self.assertTrue(runtime.settings.isVisible())
            runtime.settings.close()
            widget.cooling = True
            self.click(widget.segments["optimize"])
            key.assert_not_called()
            process.assert_not_called()
            widget.cooling = False
            self.click(widget.segments["optimize"])
            key.assert_not_called()
            QTest.qWait(180)
            self.assertTrue(picker_worker.is_set())
            process.assert_called_once_with(select_field=True)
        image = widget.grab().toImage()
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        middle = image.width()//2
        self.assertTrue(any(0 < image.pixelColor(middle, y).alpha() < 255 for y in range(image.height()//4)))
        voice_zone, optimize_zone, settings_zone = widget.segments.values()
        self.assertEqual(voice_zone.width(), settings_zone.width())
        self.assertEqual(optimize_zone.width()+2*voice_zone.width(), core.CHIP_W)
        self.assertFalse(voice_zone.hitButton(QPoint(0, 0)))
        self.assertTrue(voice_zone.hitButton(voice_zone.rect().center()))
        for language in ("en", "zh-CN"):
            core.UI_LANGUAGE = language
            compact = Capsule(core.tr, runtime.colors, width=108)
            self.assertFalse(compact.grab().isNull())
            self.assertEqual(compact.segments["optimize"].accessibleName(), core.tr("optimize"))
            compact.deleteLater()

    def test_queued_worker_updates_gui_and_discards_stale_results(self):
        c, r = self.core, self.runtime
        c.CANDIDATES = 2
        request = object()
        c._ui_post(("picker", "Mixed 草稿", (130, 100), request))
        self.assertIsNone(r.picker)
        self.settle()
        picker = r.picker
        update = picker.update_candidate
        update_threads = []

        def receive(*args):
            update_threads.append(QThread.currentThread())
            update(*args)

        picker.update_candidate = receive
        def feed():
            c._ui_post(("picker_update", object(), 0, "Obsolete", "success"))
            c._ui_post(("picker_update", request, 0, "Current 当前", "streaming"))
            c._ui_post(("picker_update", request, 1, "", "error"))

        worker = threading.Thread(target=feed)
        worker.start()
        worker.join()
        self.assertFalse(update_threads)
        self.settle()
        self.assertEqual(update_threads, [self.qt.thread(), self.qt.thread()])
        self.assertEqual(picker.cards[0].text, "Current 当前")
        self.assertEqual(picker.cards[1].status.text(), c.tr("error"))
        self.assertFalse(picker.cards[1].replace.isEnabled())
        self.assertFalse(picker.cards[0].copy.isEnabled())
        self.assertFalse(picker.cards[0].replace.isEnabled())
        picker.replace_requested.emit(0)
        c.set_clipboard_text.assert_not_called()
        c._paste.assert_not_called()
        c.record_history.assert_not_called()
        self.assertIs(r.picker, picker)
        c._ui_post(("picker_update", request, 0, "Committed", "success"))
        self.settle()
        picker.cards[0].copy_action.trigger()
        c.set_clipboard_text.assert_called_once_with("Committed")
        self.click(picker.cards[0].replace)
        QTest.qWait(30)
        self.assertIsNone(r.picker)
        c._paste.assert_not_called()
        c.record_history.assert_not_called()

    def test_queued_hover_gate_respects_dwell_and_cooldown(self):
        c, r = self.core, self.runtime
        c.CHIP_ENABLED = c.CHIP_HOVER_ONLY = True
        c._cfg["trigger_mode"] = "legacy"
        field = ((100, 100, 680, 520), 10)
        c._cursor_pos.return_value = (340, 350)

        def track():
            c._ui_post(("chip_track", field))
            self.settle()

        with patch.object(c.time, "time", return_value=100.0) as now:
            track()
            self.assertFalse(r.capsule.isVisible())
            now.return_value += c.CHIP_DWELL_SEC + .1
            track()
            self.assertTrue(r.capsule.isVisible())
            left, top, right, bottom = c._chip["pill_rect"]
            c._cursor_pos.return_value = ((left+right)//2, (top+bottom)//2)
            track()
            self.assertTrue(r.capsule.isVisible())
            c._cursor_pos.return_value = (900, 650)
            track()
            now.return_value += c.CHIP_LEAVE_GRACE + .1
            track()
            self.assertFalse(r.capsule.isVisible())
            self.assertGreater(c._chip["cooldown_until"], now.return_value)
            c._cursor_pos.return_value = (340, 350)
            track()
            self.assertTrue(r.capsule.cooling)
            self.assertFalse(r.capsule.isVisible())

    def test_picker_all_counts_and_languages_fit_and_scroll(self):
        c, r = self.core, self.runtime
        for lang in ("en", "zh-CN"):
            c.UI_LANGUAGE = lang
            r.refresh_theme()
            for count in range(1, 7):
                with self.subTest(lang=lang, count=count):
                    c.CANDIDATES = count
                    r.open_picker("虚构原稿" * 120, (30000, 30000), object())
                    widget = r.picker
                    widget.update_candidate(count-1, "unbrokenword"*900, "success")
                    widget.cards[0].original_action.trigger()
                    self.settle()
                    self.assertTrue(widget.expanded)
                    self.assertEqual(len(widget.cards), count)
                    self.assertTrue(widget.screen().availableGeometry().contains(widget.geometry()))
                    scroller = widget.scroller.verticalScrollBar()
                    self.assertGreater(scroller.maximum(), 0)
                    scroller.setValue(scroller.maximum())
                    self.assertEqual(scroller.value(), scroller.maximum())
        r.resize_picker("se", QPointF(10, -30))
        r.persist_size()
        self.assertIsNotNone(c.load_popover_size())
        r.reset_size()
        self.assertIsNone(c.load_popover_size())
        r.persist_position()
        self.assertIsNotNone(c.load_popover_pos())
        r.reset_position()
        self.assertIsNone(c.load_popover_pos())

    def test_picker_keeps_width_and_fits_each_request_with_a_saved_size(self):
        c, r = self.core, self.runtime
        dpr = self.qt.primaryScreen().devicePixelRatio()
        stored = (round(349 * dpr), round(300 * dpr))
        c.set_popover_size(stored)
        text = "Review the fictional release notes."

        def open_candidates(count):
            c.set_candidate_count(count)
            r.open_picker("An example draft", (40, 40), object())
            picker = r.picker
            for index in range(count):
                picker.update_candidate(index, text, "success")
            QTest.qWait(30)
            self.assertEqual(picker.width(), 349)
            self.assertEqual(picker.scroller.verticalScrollBar().maximum(), 0)
            return picker

        short = open_candidates(1)
        short_height = short.height()
        self.assertLess(short_height, 300)
        short.update_candidate(0, "\n".join([text] * 12), "success")
        QTest.qWait(30)
        self.assertGreater(short.height(), short_height)
        short.update_candidate(0, text, "success")
        QTest.qWait(30)
        self.assertEqual(short.height(), short_height)

        self.assertGreater(open_candidates(3).height(), short_height)
        self.assertEqual(open_candidates(1).height(), short_height)
        self.assertEqual(c.load_popover_size(), stored)

    def test_settings_actions_and_config_survive_language_switch(self):
        r, c = self.runtime, self.core
        c._cfg["legacy_extra"] = ["keep"]
        r.show_settings()
        first = r.settings
        r.show_settings()
        self.assertIs(r.settings, first)
        self.assertNotIn("refinement", first.nav_buttons)
        self.click(self.choose(c.tr("models")))
        page = first.scroller
        self.click(self.choose("OpenCode Go"))
        self.assertIs(first.scroller, page)
        self.assertNotIn("opencode", r.model_groups)
        self.click(self.choose(c.tr("language_nav")))
        self.click(self.choose(c.tr("english")))
        self.click(self.choose(c.tr("appearance")))
        self.click(self.choose(c.tr("light")))
        self.click(self.choose(c.tr("dark")))
        with patch.object(c, "save_config") as save:
            self.click(self.choose(c.tr("dark")))
            self.click(self.choose(c.tr("appearance")))
            save.assert_not_called()
        self.assertIs(r.settings, first)
        self.assertEqual(c.UI_LANGUAGE, "en")
        self.assertEqual(r.settings.windowTitle(), "Settings")
        saved = json.loads(Path(c.CONFIG_PATH).read_text(encoding="utf-8"))
        self.assertEqual(saved["theme"], "dark")
        self.assertEqual(saved["legacy_extra"], ["keep"])
        self.assertTrue(r.settings.screen().availableGeometry().contains(r.settings.geometry()))

    def test_general_restores_candidate_count_same_model_and_diversification(self):
        r, c = self.runtime, self.core
        r.show_settings()
        self.click(self.choose("4"))
        self.assertEqual(c.active_slots(), 4)
        diversify = self.choose(c.tr("diversify"))
        self.click(diversify)
        self.assertEqual([c.slot_verbosity(i) for i in range(4)], ["简要", "详细", "简要", "详细"])
        same_model = next(control for control in r.settings.findChildren(CheckBox)
                          if control.text() == c.tr("same_model"))
        indicator = QPoint(same_model.INDICATOR // 2, same_model.height() // 2)
        QTest.mouseClick(same_model, Qt.MouseButton.LeftButton, pos=indicator)
        self.settle()
        self.assertTrue(c.same_model_mode())
        self.assertEqual(c.active_slots(), 2)
        self.assertFalse(diversify.isEnabled())
        self.assertFalse(self.choose("4").isEnabled())
        QTest.mouseClick(same_model, Qt.MouseButton.LeftButton, pos=indicator)
        self.settle()
        self.assertTrue(self.choose("4").isEnabled())
        self.assertTrue(diversify.isEnabled())

    def test_model_evaluation_refreshes_saved_results_without_running_a_model(self):
        r, c = self.runtime, self.core
        identity = "gemini:gemini-3.1-flash-lite"
        with patch.object(c, "benchmark_many") as bench:
            r.show_settings()
            self.click(self.choose(c.tr("models")))
            self.assertNotIn("usage", r.settings.nav_buttons)
            self.assertNotIn(identity, c.load_model_stats())
            Path(c.STATS_PATH).write_text(json.dumps({
                identity: {"ok": True, "total_sec": 1.25, "quality_score": 88},
            }), encoding="utf-8")
            self.click(self.choose(c.tr("refresh_benchmark")))
            self.assertEqual(c.load_model_stats()[identity]["quality_score"], 88)
            bench.assert_not_called()

    def test_overlay_badge_sets_next_model_and_detail_in_compact_and_expanded(self):
        r, c = self.runtime, self.core
        current, next_model = "opencode:gpt-6-luna", "opencode:glm-5.3-flash"
        c.set_candidate_count(1)
        c.set_slot_model(0, current)
        c.set_slot_verbosity(0, "简要")
        session = c.new_enhancement_session("Review a fictional proposal.")
        r.open_picker(session.original_draft, (40, 40), object(), session=session)
        picker = r.picker
        key = session.candidate_ids[0]
        initial = session.start_initial(key)
        session.finish(initial.ids, "Existing result.")
        r.dispatch(("session_event", initial.ids, "success"))
        card = picker.cards[0]
        self.click(card.model_label)
        self.assertTrue(card.model_menu.isVisible())
        with patch.object(c, "run_enhancement") as generate:
            card.model_actions[next_model].trigger()
            card.detail_actions["deep"].trigger()
            card.model_menu.close()
            generate.assert_not_called()
            self.assertEqual(c.slot_model(0), next_model)
            self.assertEqual(c.slot_verbosity(0), "详细")
            self.assertEqual(card.text, "Existing result.")
            self.switch_overlay(picker)
            self.assertEqual(picker.mode, "adjust")
            self.assertTrue(card.model_label.isVisible())
            self.assertTrue(card.model_actions[next_model].isChecked())
            self.assertEqual(picker.adjust_depth.currentIndex(), 1)
            invoked = threading.Event()
            generate.side_effect = lambda *_args, **_kwargs: invoked.set()
            self.click(picker.adjust_generate)
            self.assertTrue(invoked.wait(1))
            generated = generate.call_args.args[1]
            self.assertEqual((generated.settings.model, generated.settings.depth), (next_model, "deep"))
        r.close_picker()
        reopened = c.new_enhancement_session("Review a second fictional proposal.")
        chosen = reopened.settings(reopened.candidate_ids[0])
        self.assertEqual((chosen.model, chosen.depth), (next_model, "deep"))

    def test_general_sets_opening_mode_without_turning_the_window_toggle_into_a_preference(self):
        r, c = self.runtime, self.core
        self.assertEqual(c.get_overlay_mode(), "compact")
        r.show_settings()
        self.click(self.choose(c.tr("overlay_expanded")))
        self.assertEqual(json.loads(Path(c.CONFIG_PATH).read_text(encoding="utf-8"))["overlay_mode"], "adjust")
        r.settings.close()
        r.open_picker("An example draft", (40, 40), object())
        picker = r.picker
        self.assertEqual(picker.mode, "adjust")
        self.assertFalse(picker.passive)
        self.assertTrue(picker.feedback_frame.isVisible())
        self.switch_overlay(picker)
        self.assertEqual(picker.mode, "compact")
        self.assertTrue(picker.passive)
        self.assertFalse(picker.feedback_frame.isVisible())
        self.assertEqual(c.get_overlay_mode(), "adjust")
        r.close_picker()
        r.open_picker("Another example", (40, 40), object())
        self.assertEqual(r.picker.mode, "adjust")

    def test_first_compact_choice_starts_one_without_losing_the_three_candidate_profile(self):
        r, c = self.runtime, self.core
        self.assertTrue(c.set_candidate_count(3))
        self.assertTrue(c.set_slot_model(1, "gemini:gemini-3.1-flash-lite"))
        self.assertEqual(c.get_overlay_mode(), "compact")
        self.assertEqual(c.active_slots(), 3)
        r.show_settings()
        compact = self.choose(c.tr("overlay_compact"))
        expanded = self.choose(c.tr("overlay_expanded"))
        self.click(compact)
        self.assertEqual(c.active_slots(), 1)
        session = c.new_enhancement_session("Review a fictional draft.")
        self.assertEqual(len(session.candidate_ids), 1)
        r.open_picker(session.original_draft, (40, 40), object(), session=session)
        self.assertEqual(len(r.picker.cards), 1)
        r.close_picker()
        self.click(expanded)
        self.assertEqual(c.active_slots(), 3)
        self.assertEqual(c.slot_model(1), "gemini:gemini-3.1-flash-lite")

        self.click(compact)
        self.click(self.choose("2"))
        self.assertEqual(c.active_slots(), 2)
        self.click(expanded)
        self.click(compact)
        self.assertEqual(c.active_slots(), 2)
        saved = json.loads(Path(c.CONFIG_PATH).read_text(encoding="utf-8"))
        self.assertEqual(saved["candidates"], 2)
        self.assertFalse(saved["compact_single_default"])

    def test_progressive_refinement_only_commits_valid_versions(self):
        c, r = self.core, self.runtime
        c.CANDIDATES = 2
        session = c.new_enhancement_session("An immutable sample draft.")
        r.open_picker(session.original_draft, (40, 40), object(), session=session)
        picker = r.picker
        first, second = session.candidate_ids
        for key, result in ((first, "A ready result."), (second, "An independent alternative.")):
            pending = session.start_initial(key)
            session.finish(pending.ids, result)
            r.dispatch(("session_event", pending.ids, "success"))
        self.settle()
        self.assertTrue(picker.passive)
        self.assertFalse(picker.original_frame.isVisible())
        self.assertFalse(picker.feedback_frame.isVisible())
        self.assertEqual(picker.scroller.verticalScrollBar().maximum(), 0)
        with patch.object(c, "_apply_choice") as apply:
            QTest.keyClick(picker, Qt.Key.Key_1)
            self.settle()
            apply.assert_not_called()

        with patch.object(c, "run_enhancement") as generate:
            self.assertFalse(picker.cards[0].adjust.isVisible())
            self.click(picker.cards[0].inline_adjust)
            self.settle()
            self.assertEqual(picker.mode, "adjust")
            self.assertTrue(picker.feedback_frame.isVisible())
            QTest.keyClicks(picker.feedback, "Keep 123456")
            self.assertEqual(picker.feedback.toPlainText(), "Keep 123456")
            self.assertIs(r.picker, picker)
            self.click(picker.chips["concise"])
            feedback = picker.feedback.toPlainText()
            self.switch_overlay(picker)
            self.assertEqual(picker.mode, "compact")
            self.switch_overlay(picker)
            self.assertEqual(picker.feedback.toPlainText(), feedback)
            generate.assert_not_called()
            picker.adjust_depth.setCurrentIndex(1)
            self.assertEqual(picker.mode, "adjust")
            generate.assert_not_called()

            def finish(s, job, _op, *, on_event):
                self.assertEqual(job.ids.candidate_id, first)
                self.assertEqual(job.settings.depth, "deep")
                s.finish(job.ids, "A revised result.")
                on_event(job.ids, "success", "A revised result.")

            generate.side_effect = finish
            self.click(picker.adjust_generate)
            for _ in range(20):
                if picker.cards[0].versions == 2:
                    break
                QTest.qWait(10)
            generate.assert_called_once()
            self.assertEqual(picker.cards[0].text, "A revised result.")
            self.assertEqual(picker.cards[1].text, "An independent alternative.")
            self.assertEqual(session.original_draft, "An immutable sample draft.")
            picker.cards[0].full_action.trigger()
            self.settle()
            self.assertEqual(picker.mode, "full")
            self.assertEqual(picker.feedback.toPlainText(), feedback)
            self.click(picker.cards[0].previous)
            self.assertEqual(picker.cards[0].text, "A ready result.")
            r.close_picker()
            r.dispatch(("session_event", pending.ids, "success"))
            self.assertIsNone(r.picker)
        c.set_clipboard_text.assert_not_called()

    def test_optimize_hotkey_waits_for_modifiers_before_copying(self):
        c = self.core
        c.user32.GetForegroundWindow.return_value = 20
        c.user32.GetAsyncKeyState.side_effect = [-32768] + [0] * 6
        with patch.object(c, "_selection_target", return_value=(20, 21)), \
                patch.object(c.time, "monotonic", side_effect=[0, .01, .03, .08]), \
                patch.object(c.time, "sleep") as wait, patch.object(c, "process_selection") as optimize:
            c._optimize_hotkey()
        self.assertEqual(wait.call_count, 2)
        optimize.assert_called_once_with(retry_copy=True)

    def test_hotkey_selection_retries_when_the_clipboard_did_not_change(self):
        c = self.core
        c.user32.GetClipboardSequenceNumber.side_effect = [7, 7, 8, 8]
        c.user32.GetAsyncKeyState.return_value = 0
        with patch.object(c, "_selection_target", return_value=(20, 21)), \
                patch.object(c, "tap_ctrl") as tap, patch.object(c.time, "sleep"), \
                patch.object(c, "get_clipboard_text", return_value="Selected draft"):
            self.assertEqual(c._copy_current_selection((20, 21), retry=True), "Selected draft")
        self.assertEqual(tap.call_count, 2)

    def test_provider_art_updates_from_credentials_without_recreating_the_page(self):
        r, c = self.runtime, self.core
        statuses = {"gemini": "managed"}
        with patch.object(c.credentials, "status", side_effect=lambda name: statuses.get(name, "missing")):
            r.settings_page = "providers"
            r.show_settings()
            window = r.settings
            pane = window.scroller
            self.assertFalse(window.provider_mark.active)
            self.click(self.choose("Google Gemini"))
            self.assertIs(window.scroller, pane)
            self.assertTrue(window.provider_mark.active)
            r.provider_results["gemini"] = "connection_failed"
            r.update_settings()
            self.assertTrue(window.provider_mark.active)
            self.assertEqual(window.provider_status.text(), c.tr("connection_failed"))
            statuses.clear()
            r.update_settings()
            self.assertIs(r.settings, window)
            self.assertFalse(window.provider_mark.active)

    def test_replace_gives_back_owned_foreground_before_closing_picker(self):
        c, r = self.core, self.runtime
        target = (10, 11)
        for foreground, expected in ((30, ["focus", "close"]), (40, ["close"])):
            with self.subTest(foreground=foreground):
                request, applied, order = object(), threading.Event(), []
                r.open_picker("Original draft", (40, 40), request, target=target)
                r.dispatch(("picker_update", request, 0, "Finished candidate", "success"))
                c.user32.GetForegroundWindow.return_value = foreground

                def focus(window):
                    order.append("focus")
                    c.user32.GetForegroundWindow.return_value = window

                def close():
                    order.append("close")
                    r.picker.close()

                with patch.object(c, "_is_own_hwnd", side_effect=lambda hwnd: hwnd == 30), \
                        patch.object(c.user32, "SetForegroundWindow", side_effect=focus) as restore, \
                        patch.object(c, "_selection_target", return_value=None), \
                        patch.object(c, "_restore_focus") as settle, \
                        patch.object(c, "_restore_editor_input") as restore_editor, \
                        patch.object(r, "close_picker", side_effect=close), \
                        patch.object(c, "_apply_choice", side_effect=lambda *_: applied.set()) as apply:
                    r.replace_candidate(0)
                    self.assertTrue(applied.wait(1))
                    self.assertEqual(order, expected)
                    if foreground == 30:
                        restore.assert_called_once_with(target[0])
                        settle.assert_called_once_with(target[0], own_only=True)
                        restore_editor.assert_called_once_with(target)
                    else:
                        restore.assert_not_called()
                        settle.assert_not_called()
                        restore_editor.assert_not_called()
                    apply.assert_called_once_with("Original draft", "Finished candidate", target)

    def test_restore_editor_input_leaves_a_new_control_focused(self):
        c = self.core
        target = (10, 11)
        c.user32.IsChild.return_value = True
        c.user32.GetWindowThreadProcessId.return_value = 17
        c.user32.AttachThreadInput.return_value = True
        c.user32.SetFocus.reset_mock()
        with patch.object(c, "_selection_target", side_effect=[(10, 10), (10, 12)]):
            c._restore_editor_input(target)
        c.user32.SetFocus.assert_not_called()
        self.assertEqual(c.user32.AttachThreadInput.call_count, 2)
        self.assertFalse(c.user32.AttachThreadInput.call_args.args[-1])

    def test_first_run_waits_for_mode_and_compact_starts_one_candidate(self):
        r, c = self.runtime, self.core
        with patch.object(c, "run_enhancement") as generate:
            r.show_onboarding()
            self.assertEqual(r.onboarding.start.text(), c.tr("onboarding_continue"))
            self.assertFalse(r.onboarding.start.isEnabled())
            self.click(r.onboarding.group.buttons()[3])
            self.assertTrue(r.onboarding.start.isEnabled())
            self.click(r.onboarding.start)
            self.assertIsNone(c.get_scenario())
            self.assertFalse(r.onboarding.finish.isEnabled())
            self.assertFalse(any(button.isChecked() for button in r.onboarding.mode_buttons.values()))
            self.click(r.onboarding.mode_buttons["compact"])
            self.click(r.onboarding.finish)
            self.assertEqual(c.get_scenario(), "writing")
            saved = json.loads(Path(c.CONFIG_PATH).read_text(encoding="utf-8"))
            self.assertEqual(saved["scenario"], "writing")
            self.assertEqual(saved["overlay_mode"], "compact")
            self.assertEqual(c.active_slots(), 1)
            self.assertIsNotNone(r.toast)
            message = "onboarding_ready_capsule" if c.CHIP_ENABLED else "onboarding_ready"
            self.assertEqual(r.toast.findChild(TextBlock).document.toPlainText(),
                             c.tr(message, shortcut=c.optimize_shortcut()))
            r.show_onboarding()
            generate.assert_not_called()

    def test_provider_controls_share_existing_credential_boundary(self):
        r, c = self.runtime, self.core
        store = MagicMock()
        store.status.return_value = "missing"
        store.save.return_value = store.delete.return_value = True
        r.settings_page = "providers"
        with patch.object(c, "credentials", store), \
                patch.object(c, "test_provider_connection", return_value="ok") as probe, \
                patch.object(r, "confirm", return_value=True):
            r.show_settings()
            self.click(self.choose("Google Gemini"))
            entry = r.settings.key_entry
            self.assertEqual(entry.echoMode(), QLineEdit.EchoMode.Password)
            entry.setText("synthetic-fixture-value")
            self.click(self.choose(c.tr("show_key")))
            self.assertEqual(entry.echoMode(), QLineEdit.EchoMode.Normal)
            self.click(self.choose(c.tr("hide_key")))
            self.click(self.choose(c.tr("test_connection")))
            for _ in range(20):
                if r.settings.test_key.isEnabled():
                    break
                QTest.qWait(10)
            probe.assert_called_once_with("gemini", pending="synthetic-fixture-value")
            self.assertEqual(r.settings.provider_status.text(), c.tr("connected"))
            store.save.assert_not_called()
            self.click(self.choose(c.tr("save_key")))
            store.save.assert_called_once_with("gemini", "synthetic-fixture-value")
            self.assertEqual(r.settings.key_entry.text(), "")
            self.click(self.choose(c.tr("delete_key")))
            store.delete.assert_called_once_with("gemini")
        self.assertFalse(Path(c.CONFIG_PATH).exists())

    def test_prediction_scroll_and_insert_with_focus_guard(self):
        r, c = self.runtime, self.core
        text = "Synthetic prediction. "*350
        c.user32.GetForegroundWindow.side_effect = [19, 23, 19]
        with patch.object(c, "_is_own_hwnd", return_value=True), patch.object(c, "_restore_focus") as restore:
            r.show_prediction(text)
            self.settle()
            scroll = r.prediction.findChild(QScrollArea).verticalScrollBar()
            self.assertGreater(scroll.maximum(), 0)
            for control in r.prediction.findChildren(QPushButton):
                if control.text() == c.tr("insert"):
                    self.click(control)
                    break
            for _ in range(10):
                if c._paste.called:
                    break
                QTest.qWait(10)
            restore.assert_called_once_with(19)
            c._paste.assert_called_once_with(text)

    def test_negative_monitor_coordinate_round_trip(self):
        monitor = SimpleNamespace(geometry=lambda: QRect(-2560, -300, 1280, 720), devicePixelRatio=lambda: 2)
        self.assertEqual(from_native((-1920, 100), monitor), QPoint(-2240, -100))
        self.assertEqual(to_native(QPoint(-2240, -100), monitor), (-1920, 100))

    def test_windows_pump_registers_and_processes_on_one_worker(self):
        c = self.core
        calls = []
        win_thread = threading.Event()
        c._start_services = MagicMock()
        c._restore_focus = MagicMock()

        def register(*_args):
            calls.append(("register", threading.get_ident()))
            return True

        def get_message(address, *_args):
            calls.append(("pump", threading.get_ident()))
            if win_thread.is_set():
                return 0
            msg = cast(address, POINTER(wintypes.MSG)).contents
            msg.message, msg.wParam = c.WM_HOTKEY, c.HOTKEY_ID_SETTINGS
            win_thread.set()
            return 1

        c.user32.RegisterHotKey.side_effect = register
        c.user32.GetMessageW.side_effect = get_message
        with patch.object(c, "start_mouse_hook", return_value=True), patch.object(c, "stop_mouse_hook"):
            self.assertEqual(run(c), 0)
        self.assertEqual(c.user32.RegisterHotKey.call_count, 3)
        self.assertEqual(c.user32.UnregisterHotKey.call_count, 3)
        self.assertEqual(len({thread for _, thread in calls}), 1)
        self.assertNotEqual(calls[0][1], threading.get_ident())


if __name__ == "__main__":
    unittest.main()
