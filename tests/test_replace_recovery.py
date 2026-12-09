"""Replace outcomes and last-result recovery (2.2 P1/P2) with offline platform doubles."""

import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from ui_fixture import UIFixture  # Adds src to the import path.
from model_client import Result, Usage
from windows_ui_fixture import COUNTER_FILE, install_call_counter

try:
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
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
