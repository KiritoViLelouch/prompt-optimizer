"""Replace outcomes and last-result recovery (2.2 P1/P2) with offline platform doubles."""

import ctypes
import inspect
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from ui_fixture import UIFixture  # Adds src to the import path.
from model_client import Result, Usage
from undo_replacement import EditorState
from windows_edit import ES_PASSWORD, WindowsEdit
from windows_ui_fixture import COUNTER_FILE, install_call_counter

try:
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    QApplication = None

if QApplication:
    from ui.qt.runtime import QtRuntime

SENTINEL = "SENTINEL-DRAFT-7f3a1c do not publish"
RESULT = "SENTINEL-RESULT-9b2e candidate text"


def synthetic_stream(_system, _message, *, on_delta=None, **_options):
    if on_delta:
        on_delta(RESULT)
    return Result(RESULT, Usage(), 0, None, 0.01, 0)


class FixtureCounterTests(unittest.TestCase):
    def setUp(self):
        self.fixture = UIFixture(config={"scenario": "development", "language": "en", "candidates": 1})
        self.addCleanup(self.fixture.close)
        self.app = self.fixture.app
        self.app._call_model_stream = synthetic_stream
        self.output = io.StringIO()
        self.path = Path(self.fixture.profile.name) / COUNTER_FILE
        self.counter = install_call_counter(self.app, self.path, lambda line: self.output.write(line + "\n"))
        self.addCleanup(setattr, self.app, "_ui_sink", None)

    def counts(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_startup_publishes_zeros(self):
        self.assertEqual(self.counts(), {"sessions": 0, "generate": 0, "cache_get": 0})
        self.assertIn("[fixture] sessions=0 generate=0 cache_get=0", self.output.getvalue())

    def test_normal_run_counts_and_publishes_counts_only(self):
        app, posted = self.app, []
        app._ui_sink = posted.append
        with patch.object(app, "_selection_target", return_value=(5, 6)), \
                patch.object(app, "_copy_current_selection", return_value=SENTINEL), \
                patch.object(app, "get_clipboard_text", return_value="clipboard " + SENTINEL), \
                patch.object(app, "_selection_anchor", return_value=(10, 10)):
            app.process_selection()
        data = self.counts()
        self.assertEqual(set(data), {"sessions", "generate", "cache_get"})
        # Positive control: a zero later is only meaningful because a normal run counts here.
        self.assertEqual(data["sessions"], 1)
        self.assertGreaterEqual(data["generate"], 1)
        self.assertGreaterEqual(data["cache_get"], 1)
        self.assertIn("picker", [item[0] for item in posted])
        published = self.path.read_text(encoding="utf-8") + self.output.getvalue()
        for secret in (SENTINEL, RESULT, "clipboard"):
            self.assertNotIn(secret, published)
        self.assertRegex(self.output.getvalue().splitlines()[-1],
                         r"^\[fixture\] sessions=\d+ generate=\d+ cache_get=\d+$")

    def test_wrappers_call_through_unchanged(self):
        app = self.app
        self.assertEqual(app._call_model_stream("system", "draft").text, RESULT)
        self.assertEqual(self.counts()["generate"], 1)
        with self.assertRaises(Exception):
            app._call_model("system", "draft", 10, task="predict")  # network stays blocked
        self.assertEqual(self.counts()["generate"], 2)
        self.assertIsNone(app.cache_get("missing-key"))
        self.assertEqual(self.counts()["cache_get"], 1)


class QtCase(unittest.TestCase):
    TARGET = (501, 502)
    CLIPBOARD = "Clipboard text that was copied earlier"

    @classmethod
    def setUpClass(cls):
        if os.name != "nt" and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.fixture = UIFixture(config={"scenario": "development", "language": "en", "candidates": 1})
        self.core = self.fixture.app
        self.core._call_model_stream = synthetic_stream
        self.runtime = QtRuntime(self.core)
        self.core._ui_sink = self.runtime.incoming.emit
        self.counter_output = io.StringIO()
        self.counter_path = Path(self.fixture.profile.name) / COUNTER_FILE
        install_call_counter(self.core, self.counter_path, lambda line: self.counter_output.write(line + "\n"))
        self.addCleanup(self.close)

    def close(self):
        self.core._ui_sink = None
        self.core.undo_state.clear()
        for widget in self.qt.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.fixture.close()

    def counts(self):
        return json.loads(self.counter_path.read_text(encoding="utf-8"))

    def settle(self, predicate=lambda: True, rounds=150):
        for _ in range(rounds):
            self.qt.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        self.fail("Expected a Qt state update")

    def capture(self, copied, *, select_field=False):
        """Run the real process_selection with a captured target and a scripted copy result."""
        c = self.core
        copies = copied if isinstance(copied, list) else [copied]
        with patch.object(c, "_selection_target", return_value=self.TARGET), \
                patch.object(c, "_copy_current_selection", side_effect=copies) as copy, \
                patch.object(c, "get_clipboard_text", return_value=self.CLIPBOARD), \
                patch.object(c, "_selection_anchor", return_value=(300, 200)), \
                patch.object(c, "tap_ctrl") as keys, patch.object(c.time, "sleep"):
            c.process_selection(select_field=select_field)
        return copy, keys


@unittest.skipUnless(QApplication, "Requires requirements-qt.txt")
class ClipboardGateTests(QtCase):
    def spies(self):
        c = self.core
        spies = {
            "session": patch.object(c, "new_enhancement_session", wraps=c.new_enhancement_session),
            "generate": patch.object(c, "generate_candidates_streaming", wraps=c.generate_candidates_streaming),
            "cache": patch.object(c, "cache_get", wraps=c.cache_get),
            "client": patch.object(c._model_client, "generate", side_effect=AssertionError("model call")),
            "predict": patch.object(c, "ensure_predictor"),
            "predict_run": patch.object(c, "_run_prediction"),
            "optimize_text": patch.object(c, "optimize_text"),
        }
        started = {name: spy.start() for name, spy in spies.items()}
        for spy in spies.values():
            self.addCleanup(spy.stop)
        return started

    def assert_nothing_sent(self, spies):
        for name, spy in spies.items():
            self.assertEqual(spy.call_count, 0, name)
        self.assertEqual(self.counts(), {"sessions": 0, "generate": 0, "cache_get": 0})

    def open_gate(self, **options):
        self.capture(None, **options)
        self.settle(lambda: self.runtime.gate is not None and self.runtime.gate.isVisible())
        return self.runtime.gate

    def test_spies_see_no_request_before_confirmation_then_clipboard_source(self):
        spies = self.spies()
        gate = self.open_gate()
        self.assertIsNone(self.runtime.picker)
        self.assertTrue(gate.passive)
        self.assertEqual(gate.text.accessibleName(), self.CLIPBOARD)
        self.assertEqual(gate.head.title_label.text(), self.core.tr("clipboard_gate_title"))
        self.assertEqual(gate.message.text(), self.core.tr("clipboard_gate_body", app=self.core.tr("app_unknown")))
        self.assertEqual(gate.source.text(), self.core.tr("clipboard_gate_source", count=len(self.CLIPBOARD)))
        QTest.qWait(50)
        self.assert_nothing_sent(spies)

        gate.optimize.click()
        self.settle(lambda: self.runtime.picker is not None and self.runtime.picker.cards[0].complete)
        picker = self.runtime.picker
        self.assertEqual(picker.source, "clipboard")
        self.assertIsNone(self.runtime.target)
        self.assertEqual(spies["session"].call_args.args, (self.CLIPBOARD,))
        self.assertEqual(self.counts()["sessions"], 1)  # Positive control for the zero above.
        spies["client"].assert_not_called()

    def test_whole_field_capsule_path_uses_the_same_gate(self):
        spies = self.spies()
        c = self.core
        with patch.object(c, "_selection_target", return_value=self.TARGET), \
                patch.object(c, "_copy_current_selection", side_effect=[None, None]) as copy, \
                patch.object(c, "get_clipboard_text", return_value=self.CLIPBOARD), \
                patch.object(c, "_selection_anchor", return_value=(300, 200)), \
                patch.object(c, "tap_ctrl") as keys, patch.object(c.time, "sleep"):
            c.process_selection(select_field=True)
        keys.assert_called_once_with(0x41)
        self.assertEqual(copy.call_count, 2)
        self.settle(lambda: self.runtime.gate is not None)
        self.assert_nothing_sent(spies)

    def test_cancel_leaves_the_clipboard_unchanged(self):
        spies = self.spies()
        gate = self.open_gate()
        gate.cancel.click()
        self.settle(lambda: self.runtime.gate is None)
        self.core.set_clipboard_text.assert_not_called()
        self.assert_nothing_sent(spies)
        # Esc dismisses the same way.
        gate = self.open_gate()
        QTest.keyClick(gate, Qt.Key.Key_Escape)
        self.settle(lambda: self.runtime.gate is None)
        self.core.set_clipboard_text.assert_not_called()
        self.assert_nothing_sent(spies)

    def test_retry_success_switches_to_the_normal_flow(self):
        c = self.core
        gate = self.open_gate()
        fresh = "Freshly selected draft text"
        with patch.object(c, "_copy_current_selection", return_value=fresh) as copy, \
                patch.object(c, "_selection_target", return_value=self.TARGET):
            gate.retry.click()
            self.settle(lambda: self.runtime.picker is not None and self.runtime.picker.cards[0].complete)
        copy.assert_called_once_with(self.TARGET, retry=True)
        picker = self.runtime.picker
        self.assertIsNone(picker.source)
        self.assertEqual(picker.draft, fresh)
        self.assertEqual(self.runtime.target, self.TARGET)
        self.assertTrue(picker.replace_allowed)
        self.assertTrue(picker.cards[0].replace.isEnabled())
        self.assertIsNone(self.runtime.gate)

    def test_retry_failure_keeps_the_gate_and_sends_nothing(self):
        spies = self.spies()
        c = self.core
        gate = self.open_gate()
        with patch.object(c, "_copy_current_selection", return_value=None), \
                patch.object(c, "_selection_target", return_value=self.TARGET):
            gate.retry.click()
            self.settle(lambda: gate.optimize.isEnabled() and self.runtime.toast is not None)
        self.assertIs(self.runtime.gate, gate)
        self.assertTrue(gate.isVisible())
        self.assertEqual(self.runtime.toast.findChild(type(gate.text)).accessibleName(),
                         c.tr("selection_unreadable"))
        self.assert_nothing_sent(spies)

    def test_replace_is_disabled_for_clipboard_source_and_copy_works(self):
        c = self.core
        gate = self.open_gate()
        gate.optimize.click()
        self.settle(lambda: self.runtime.picker is not None and self.runtime.picker.cards[0].complete)
        picker = self.runtime.picker
        card = picker.cards[0]
        self.assertFalse(card.replace.isEnabled())
        self.assertEqual(card.replace.toolTip(), c.tr("replace_needs_selection"))
        picker.set_mode("adjust")
        self.settle()
        self.assertFalse(picker.adjust_replace.isEnabled())
        picker.set_mode("compact")
        self.settle()
        self.assertTrue(card.copy.isEnabled())
        with patch.object(c, "_apply_choice") as apply:
            picker.replace_requested.emit(0)
            self.runtime.replace_candidate(0)
            QTest.qWait(30)
            apply.assert_not_called()
        self.assertIs(self.runtime.picker, picker)
        card.copy_action.trigger()
        c.set_clipboard_text.assert_called_once_with(RESULT)


@unittest.skipUnless(QApplication, "Requires requirements-qt.txt")
class OutcomeTests(QtCase):
    DRAFT, CHOSEN, OTHER, APP = "原文 draft", "改写 result", (501, 777), "Fixture Editor"

    def apply(self, *, copies=None, targets=None, clipboard=None, editor=None, keys=None):
        """Run the real _apply_choice with platform doubles and return its posted events."""
        c, posted, board = self.core, [], {"text": "before"}
        c._ui_sink = posted.append
        c.set_clipboard_text = MagicMock(side_effect=lambda text: board.__setitem__("text", text))
        c._undo_editor = editor if editor is not None else MagicMock(**{"read.return_value": None})
        sequence = list(targets or [])
        options = {"side_effect": lambda: sequence.pop(0) if len(sequence) > 1 else sequence[0]} \
            if targets else {"return_value": self.TARGET}
        with patch.object(c, "_selection_target", **options), \
                patch.object(c, "get_clipboard_text", side_effect=clipboard or (lambda: board["text"])), \
                patch.object(c, "tap_ctrl", **({"side_effect": keys} if keys else {})) as tap, \
                patch.object(c, "_target_app", return_value=self.APP), patch.object(c.time, "sleep"):
            if copies is None:
                c._apply_choice(self.DRAFT, self.CHOSEN, self.TARGET)
            else:
                with patch.object(c, "_copy_current_selection", side_effect=copies):
                    c._apply_choice(self.DRAFT, self.CHOSEN, self.TARGET)
        c._ui_sink = self.runtime.incoming.emit
        self.assertEqual(len(posted), 1, posted)
        return posted[0], tap, board

    def toast_for(self, event):
        self.runtime.dispatch(event)
        return self.runtime.toast

    def assert_toast(self, toast, key, level, duration, **values):
        self.assertEqual(toast.message, self.core.tr(key, **values))
        self.assertEqual(toast.level, level)
        self.assertEqual(toast.duration_ms, duration)

    def readback_editor(self):
        identity = (501, 502, 9, (0, 1), 3, 1001, "Edit")
        before = EditorState(identity, "A " + self.DRAFT + " B", (2, 2 + len(self.DRAFT)))
        after = EditorState(identity, "A " + self.CHOSEN + " B", (2 + len(self.CHOSEN),) * 2)
        return MagicMock(**{"read.side_effect": [before, after]})

    def test_verified_outcome_keeps_undo_toast(self):
        event, tap, board = self.apply(copies=[self.DRAFT], editor=self.readback_editor())
        kind, app, token, copied = event[1:]
        self.assertEqual((event[0], kind, app, copied), ("replace_outcome", "verified", self.APP, False))
        self.assertTrue(token)
        tap.assert_called_once_with(self.core.VK_V)
        toast = self.toast_for(event)
        self.assertEqual(toast.message, self.core.tr("outcome_verified", app=self.APP))
        self.assertEqual(toast.level, "ok")
        self.assertGreater(toast.duration_ms, 29000)
        self.assertLessEqual(toast.duration_ms, 30000)
        self.assertEqual(toast.action.text(), self.core.tr("undo"))
        self.assertEqual(self.runtime.undo_notice_token, token)

    def test_unconfirmed_outcome_has_no_undo(self):
        event, tap, board = self.apply(copies=[self.DRAFT])
        self.assertEqual(event, ("replace_outcome", "unconfirmed", self.APP, None, False))
        tap.assert_called_once_with(self.core.VK_V)
        toast = self.toast_for(event)
        self.assert_toast(toast, "outcome_unconfirmed", "info", 8000, app=self.APP)
        self.assertNotEqual(toast.message, self.core.tr("applied"))
        self.assertIsNone(self.runtime.undo_notice_token)
        self.assertNotIn(self.core.tr("undo"), [b.text() for b in toast.findChildren(QPushButton)])

    def test_copy_only_when_the_text_was_edited(self):
        event, tap, board = self.apply(copies=["user edited the selection"])
        self.assertEqual(event, ("replace_outcome", "copy_only", self.APP, None, False))
        tap.assert_not_called()
        self.assertEqual(board["text"], self.CHOSEN)
        self.assert_toast(self.toast_for(event), "outcome_copy_only", "warn", 8000, app=self.APP)

    def test_focus_moved_to_another_control_is_copy_only_and_writes_nothing(self):
        editor = MagicMock()
        # The real _copy_current_selection sees a different focused control and sends no Ctrl+C.
        event, tap, board = self.apply(targets=[self.OTHER], editor=editor)
        self.assertEqual(event, ("replace_outcome", "copy_only", self.APP, None, False))
        tap.assert_not_called()  # Neither Ctrl+C nor Ctrl+V reached either control.
        editor.read.assert_not_called()
        editor.restore.assert_not_called()
        self.assertEqual(board["text"], self.CHOSEN)
        self.core.record_history.assert_not_called()

    def test_paste_error_reports_whether_the_result_was_copied(self):
        event, tap, _ = self.apply(copies=[self.DRAFT], clipboard=lambda: "clipboard write failed")
        self.assertEqual(event, ("replace_outcome", "paste_error", self.APP, None, False))
        tap.assert_not_called()
        self.assert_toast(self.toast_for(event), "outcome_paste_error", "err", 8000)
        event, tap, board = self.apply(copies=[self.DRAFT], targets=[self.TARGET, self.OTHER])
        self.assertEqual(event, ("replace_outcome", "paste_error", self.APP, None, True))
        tap.assert_not_called()
        self.assert_toast(self.toast_for(event), "outcome_paste_error_copied", "err", 8000)

        def fail(_key):
            raise OSError("keyboard")
        event, tap, board = self.apply(copies=[self.DRAFT], keys=fail)
        self.assertEqual(event, ("replace_outcome", "paste_error", self.APP, None, True))

    def test_richedit_browser_and_password_targets_are_never_verified(self):
        for name, style in (("RichEdit20W", 0), ("Chrome_RenderWidgetHostHWND", 0), ("Edit", ES_PASSWORD)):
            with self.subTest(control=name):
                user = MagicMock()
                user.GetClassNameW.side_effect = lambda _hwnd, buffer, _size, value=name: (
                    setattr(buffer, "value", value) or len(value))
                user.GetWindowLongW.return_value = style
                editor = WindowsEdit(user, MagicMock(), lambda: self.TARGET)
                self.assertIsNone(editor.read(self.TARGET))
                event, tap, _ = self.apply(copies=[self.DRAFT], editor=editor)
                self.assertEqual(event[1], "unconfirmed")
                self.assertIsNone(event[3])
                tap.assert_called_once_with(self.core.VK_V)

    def test_app_name_is_the_executable_never_the_window_title(self):
        c = self.core
        source = "".join(inspect.getsource(f) for f in (c._app_name_of, c._process_image, c._file_description,
                                                        c._capture_app, c._target_app))
        self.assertNotIn("GetWindowText", source)
        c._app_descriptions.clear()
        with patch.object(c, "_process_image", return_value=r"C:\Apps\Fixture\fixture-editor.exe"), \
                patch.object(c, "_file_description", return_value="Fixture Editor"):
            self.assertEqual(c._app_name_of(42), "Fixture Editor")
        c._app_descriptions.clear()
        with patch.object(c, "_process_image", return_value=r"C:\Apps\Fixture\fixture-editor.exe"), \
                patch.object(c, "_file_description", return_value=""):
            self.assertEqual(c._capture_app((42, 43)), "fixture-editor")
            self.assertEqual(c._target_app((42, 43)), "fixture-editor")

        path = r"C:\Apps\Fixture\fixture-editor.exe"
        c.user32.GetWindowThreadProcessId.side_effect = lambda _hwnd, pid: setattr(pid._obj, "value", 77) or 5
        c.kernel32.OpenProcess.return_value = 99
        c.kernel32.QueryFullProcessImageNameW.side_effect = lambda _h, _f, buffer, _size: (
            setattr(buffer, "value", path) or True)
        try:
            self.assertEqual(c._process_image(42), path)
        finally:
            c.user32.GetWindowThreadProcessId.side_effect = None
        c.kernel32.CloseHandle.assert_called_with(99)
        c.user32.GetWindowTextW.assert_not_called()
        c.user32.GetWindowTextLengthW.assert_not_called()

    def test_target_row_compact_and_expanded_hidden_without_target(self):
        c, r = self.core, self.runtime
        with patch.object(c, "_target_app", return_value=self.APP):
            session = c.new_enhancement_session(self.DRAFT)
            pending = session.start_initial(session.candidate_ids[0])
            r.open_picker(self.DRAFT, (300, 200), object(), target=self.TARGET, session=session)
        session.finish(pending.ids, self.CHOSEN)
        r.dispatch(("session_event", pending.ids, "success"))
        self.settle()
        picker = r.picker
        expected = c.tr("replace_target", app=self.APP)
        for mode in ("compact", "adjust", "full", "compare", "compact"):
            picker.set_mode(mode)
            self.settle()
            with self.subTest(mode=mode):
                self.assertTrue(picker.target_row.isVisible())
                self.assertEqual(picker.target_text.text(), expected)
                self.assertFalse(picker.target_button.isVisible())
                replace = picker.adjust_replace if mode == "adjust" else picker.cards[0].replace
                self.assertTrue(replace.isEnabled())
                footer = picker.adjust_footer if mode == "adjust" else picker.cards[0].footer
                self.assertLess(picker.target_row.mapTo(picker, picker.target_row.rect().topLeft()).y(),
                                footer.mapTo(picker, footer.rect().topLeft()).y())
        r.close_picker()
        r.open_picker(self.DRAFT, (300, 200), object(), session=c.new_enhancement_session(self.DRAFT))
        self.settle()
        self.assertFalse(r.picker.target_row.isVisible())


class TkGateTests(unittest.TestCase):
    def test_tk_and_no_picker_paths_never_send_clipboard_text(self):
        for picker_enabled in (False, True):
            with self.subTest(picker_enabled=picker_enabled):
                fixture = UIFixture(config={"scenario": "development", "language": "en"})
                self.addCleanup(fixture.close)
                app = fixture.app
                app.PICKER_ENABLED = picker_enabled
                self.assertIsNone(app._ui_sink)
                spies = [patch.object(app, name).start() for name in (
                    "new_enhancement_session", "generate_candidates_streaming", "cache_get",
                    "_call_model_stream", "_call_model", "optimize_text", "_apply_choice", "ensure_predictor")]
                self.addCleanup(patch.stopall)
                with patch.object(app, "_selection_target", return_value=(7, 8)), \
                        patch.object(app, "_copy_current_selection", return_value=None), \
                        patch.object(app, "get_clipboard_text", return_value="Unrelated clipboard text"):
                    app.process_selection()
                posted = []
                while not app._ui_queue.empty():
                    posted.append(app._ui_queue.get_nowait())
                for spy in spies:
                    spy.assert_not_called()
                self.assertIn(("toast", app.tr("selection_unreadable"), "warn"), posted)
                self.assertNotIn("picker", [item[0] for item in posted])
                patch.stopall()


if __name__ == "__main__":
    unittest.main()
