"""Replace outcomes and last-result recovery (2.2 P1/P2) with offline platform doubles."""

import builtins
from contextlib import contextmanager, nullcontext
import ctypes
import inspect
import io
import json
import os
from pathlib import Path
import time
import unittest
from unittest.mock import MagicMock, patch

from ui_fixture import ROOT, UIFixture  # Adds src to the import path.
from model_client import Result, Usage
from undo_replacement import EditorState
from windows_edit import ES_PASSWORD, WindowsEdit
from windows_ui_fixture import COUNTER_FILE, build_parser, install_call_counter

try:
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    QApplication = None

if QApplication:
    from shiboken6 import isValid
    from ui.qt.runtime import QtRuntime, selection_snippet

SENTINEL = "SENTINEL-DRAFT-7f3a1c do not publish"
RESULT = "SENTINEL-RESULT-9b2e candidate text"


class FakeClock:
    """Monotonic time that only moves when the readback loop pauses."""

    def __init__(self):
        self.now, self.pauses = 0.0, []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.pauses.append(seconds)
        self.now += seconds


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
    TARGET, OTHER_TARGET = (501, 502), (601, 602)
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
        self.assertEqual(gate.note.text(), self.core.tr("clipboard_gate_note"))
        self.assertTrue(gate.note.isVisible())
        self.assertLess(gate.note.geometry().bottom(), gate.optimize.geometry().top())
        self.assertGreater(gate.note.geometry().top(), gate.text_frame.geometry().bottom())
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

    def apply(self, *, copies=None, targets=None, clipboard=None, editor=None, keys=None, clock=None):
        """Run the real _apply_choice with platform doubles and return its posted events.

        Log lines are collected in self.logs. The readback window runs on a fake clock unless
        clock=False asks for real time.
        """
        c, posted, board = self.core, [], {"text": "before"}
        self.logs = []
        self.clock = FakeClock() if clock is None else clock
        c._ui_sink = posted.append
        c.set_clipboard_text = MagicMock(side_effect=lambda text: board.__setitem__("text", text))
        c._undo_editor = editor if editor is not None else MagicMock(**{"read.return_value": None})
        sequence = list(targets or [])
        options = {"side_effect": lambda: sequence.pop(0) if len(sequence) > 1 else sequence[0]} \
            if targets else {"return_value": self.TARGET}
        with patch.object(c, "_selection_target", **options), \
                patch.object(c, "get_clipboard_text", side_effect=clipboard or (lambda: board["text"])), \
                patch.object(c, "tap_ctrl", **({"side_effect": keys} if keys else {})) as tap, \
                patch.object(c, "_target_app", return_value=self.APP), patch.object(c.time, "sleep"), \
                patch.object(c, "log", side_effect=self.logs.append),                 patch.object(c.threading, "Timer") as self.expiry_timer, \
                (patch.multiple(c, _readback_now=self.clock.monotonic, _readback_pause=self.clock.sleep)
                 if self.clock else nullcontext()):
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
        self.assertEqual(event, ("replace_outcome", "copy_only", self.APP, None, True))
        tap.assert_not_called()
        self.assertEqual(board["text"], self.CHOSEN)
        self.assert_toast(self.toast_for(event), "outcome_copy_only", "warn", 8000, app=self.APP)
        self.assertEqual(self.logs, ["copy_only"])
        # The clipboard check fails: the toast must not claim the result was copied.
        event, tap, board = self.apply(copies=["user edited the selection"], clipboard=lambda: "other")
        self.assertEqual(event, ("replace_outcome", "copy_only", self.APP, None, False))
        toast = self.toast_for(event)
        self.assert_toast(toast, "outcome_copy_only_not_copied", "warn", 8000, app=self.APP)
        self.assertNotIn("Result copied", toast.message)

    def test_focus_moved_to_another_control_is_copy_only_and_writes_nothing(self):
        editor = MagicMock()
        # The real _copy_current_selection sees a different focused control and sends no Ctrl+C.
        event, tap, board = self.apply(targets=[self.OTHER], editor=editor)
        self.assertEqual(event, ("replace_outcome", "copy_only", self.APP, None, True))
        tap.assert_not_called()  # Neither Ctrl+C nor Ctrl+V reached either control.
        editor.read.assert_not_called()
        editor.restore.assert_not_called()
        self.assertEqual(board["text"], self.CHOSEN)
        self.core.record_history.assert_not_called()

    def test_paste_error_reports_whether_the_result_was_copied(self):
        event, tap, _ = self.apply(copies=[self.DRAFT], clipboard=lambda: "clipboard write failed")
        self.assertEqual(event, ("replace_outcome", "paste_error", self.APP, None, False))
        self.assertEqual(self.logs, ["paste_error"])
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

    # ---- Readback window: applied / not replaced / unconfirmed ----

    def states(self):
        identity = (501, 502, 9, (0, 1), 3, 1001, "Edit")
        before = EditorState(identity, "A " + self.DRAFT + " B", (2, 2 + len(self.DRAFT)))
        after = EditorState(identity, "A " + self.CHOSEN + " B", (2 + len(self.CHOSEN),) * 2)
        return before, after

    def scripted_editor(self, script):
        """First read prepares the plan (before the paste); later reads follow script(now)."""
        before, _ = self.states()
        reads = []

        def read(_target):
            reads.append(self.clock.now if self.clock else time.monotonic())
            if len(reads) == 1:
                return before
            value = script(self.clock.now if self.clock else None)
            if isinstance(value, Exception):
                raise value
            return value
        editor = MagicMock()
        editor.read.side_effect = read
        editor.reads = reads
        return editor

    def pastes(self, tap):
        return [call for call in tap.call_args_list if call.args == (self.core.VK_V,)]

    def keep_result(self):
        """Keep a dismissed result so non-verified toasts can offer Reopen."""
        c, r = self.core, self.runtime
        session = c.new_enhancement_session(self.DRAFT)
        job = session.start_initial(session.candidate_ids[0])
        r.open_picker(self.DRAFT, (300, 200), object(), target=self.TARGET, session=session)
        session.finish(job.ids, self.CHOSEN)
        r.dispatch(("session_event", job.ids, "success"))
        r.close_picker()
        self.assertIsNotNone(r.last_result)

    def test_readback_verified_logs_applied_once_and_offers_undo(self):
        _, after = self.states()
        event, tap, _ = self.apply(copies=[self.DRAFT], editor=self.scripted_editor(lambda now: after))
        self.assertEqual(event[1], "verified")
        self.assertTrue(event[3])
        self.assertEqual(len(self.pastes(tap)), 1)
        self.assertEqual([line for line in self.logs if line.startswith("applied")],
                         [f"applied: {len(self.DRAFT)} -> {len(self.CHOSEN)} chars"])
        self.assertNotIn("not_replaced", self.logs)
        self.assertNotIn("paste_unconfirmed", self.logs)
        self.core.record_history.assert_called_with(self.DRAFT, self.CHOSEN, outcome="verified")
        self.assertEqual(self.toast_for(event).action.text(), self.core.tr("undo"))
        self.assertLessEqual(self.clock.now, self.core.PASTE_READBACK_POLL)  # Returned on the first match.
        # The Undo expiry is scheduled (as a double here, so no 30 s thread outlives the test).
        self.expiry_timer.assert_called_once_with(self.core.undo_state.lifetime, self.core.undo_state.clear,
                                                  args=(event[3],))

    def test_readback_unchanged_for_the_whole_window_is_not_replaced(self):
        c = self.core
        before, _ = self.states()
        self.keep_result()
        editor = self.scripted_editor(lambda now: before)
        event, tap, board = self.apply(copies=[self.DRAFT], editor=editor)
        self.assertEqual(event, ("replace_outcome", "not_replaced", self.APP, None, True))
        self.assertEqual(len(self.pastes(tap)), 1)  # No automatic retry.
        self.assertIn("not_replaced", self.logs)
        self.assertFalse([line for line in self.logs if line.startswith("applied")])
        c.record_history.assert_called_with(self.DRAFT, self.CHOSEN, outcome="not_replaced")  # Kept, marked.
        self.assertGreaterEqual(self.clock.now, c.PASTE_READBACK_SECONDS)  # It waited for the window.
        self.expiry_timer.assert_not_called()
        toast = self.toast_for(event)
        self.assert_toast(toast, "outcome_not_replaced_copied", "warn", 8000, app=self.APP)
        self.assertIn("Result copied", toast.message)
        self.assertEqual(toast.action.text(), c.tr("reopen"))
        self.assertIsNone(self.runtime.undo_notice_token)
        self.assertNotIn(c.tr("undo"), [b.text() for b in toast.findChildren(QPushButton)])

        pasted = {"done": False}
        event, tap, board = self.apply(
            copies=[self.DRAFT], editor=self.scripted_editor(lambda now: before),
            keys=lambda key: pasted.__setitem__("done", key == c.VK_V or pasted["done"]),
            clipboard=lambda: "clipboard changed" if pasted["done"] else self.CHOSEN)
        self.assertEqual(event, ("replace_outcome", "not_replaced", self.APP, None, False))
        toast = self.toast_for(event)
        self.assert_toast(toast, "outcome_not_replaced", "warn", 8000, app=self.APP)
        self.assertNotIn("Result copied", toast.message)
        self.assertEqual(toast.action.text(), c.tr("reopen"))

    def test_readback_late_change_within_the_window_is_verified(self):
        before, after = self.states()
        editor = self.scripted_editor(lambda now: before if now < 0.6 else after)
        event, tap, _ = self.apply(copies=[self.DRAFT], editor=editor)
        self.assertEqual(event[1], "verified")
        self.assertTrue(event[3])
        self.assertGreaterEqual(self.clock.now, 0.6)
        self.assertLess(self.clock.now, self.core.PASTE_READBACK_SECONDS)
        self.assertEqual(len(self.pastes(tap)), 1)
        self.assertEqual(len([line for line in self.logs if line.startswith("applied")]), 1)

    def assert_unconfirmed(self, event, tap):
        self.assertEqual(event, ("replace_outcome", "unconfirmed", self.APP, None, False))
        self.assertEqual(len(self.pastes(tap)), 1)
        self.assertIn("paste_unconfirmed", self.logs)
        self.assertFalse([line for line in self.logs if line.startswith("applied")])
        self.assertNotIn("not_replaced", self.logs)
        self.core.record_history.assert_called_with(self.DRAFT, self.CHOSEN, outcome="unconfirmed")
        toast = self.toast_for(event)
        self.assert_toast(toast, "outcome_unconfirmed", "info", 8000, app=self.APP)
        self.assertNotIn(self.core.tr("undo"), [b.text() for b in toast.findChildren(QPushButton)])

    def test_readback_inconclusive_cases_are_unconfirmed(self):
        before, after = self.states()
        other = EditorState(before.identity, "A partly typed B", (3, 3))
        self.keep_result()
        with self.subTest(case="no readback (plan is None)"):
            event, tap, _ = self.apply(copies=[self.DRAFT])
            self.assert_unconfirmed(event, tap)
            self.assertEqual(self.runtime.toast.action.text(), self.core.tr("reopen"))
        with self.subTest(case="read raised"):
            event, tap, _ = self.apply(copies=[self.DRAFT],
                                       editor=self.scripted_editor(lambda now: OSError("read failed")))
            self.assert_unconfirmed(event, tap)
        with self.subTest(case="read returned nothing"):
            event, tap, _ = self.apply(copies=[self.DRAFT], editor=self.scripted_editor(lambda now: None))
            self.assert_unconfirmed(event, tap)
        with self.subTest(case="neither before nor expected"):
            editor = self.scripted_editor(lambda now: before if now < 0.3 else other)
            event, tap, _ = self.apply(copies=[self.DRAFT], editor=editor)
            self.assert_unconfirmed(event, tap)
            self.assertGreaterEqual(self.clock.now, self.core.PASTE_READBACK_SECONDS)
        with self.subTest(case="target changed during the window"):
            # Three pre-paste target checks see the same control; the window then sees another one.
            editor = self.scripted_editor(lambda now: before)
            event, tap, _ = self.apply(copies=[self.DRAFT], editor=editor,
                                       targets=[self.TARGET, self.TARGET, self.TARGET, self.OTHER])
            self.assert_unconfirmed(event, tap)

    def test_readback_window_is_bounded(self):
        c = self.core
        before, _ = self.states()
        editor = self.scripted_editor(lambda now: before)
        self.apply(copies=[self.DRAFT], editor=editor)
        self.assertLessEqual(self.clock.now, c.PASTE_READBACK_SECONDS + 1e-9)
        self.assertTrue(all(0 <= pause <= c.PASTE_READBACK_POLL for pause in self.clock.pauses))
        self.assertLessEqual(len(editor.reads) - 1, round(c.PASTE_READBACK_SECONDS / c.PASTE_READBACK_POLL) + 1)
        # Real time: the same unchanged editor finishes within the window plus a small tolerance.
        editor = self.scripted_editor(lambda now: before)
        started = time.monotonic()
        event, tap, _ = self.apply(copies=[self.DRAFT], editor=editor, clock=False)
        elapsed = time.monotonic() - started
        self.assertEqual(event[1], "not_replaced")
        self.assertGreaterEqual(elapsed, c.PASTE_READBACK_SECONDS - 0.05)
        self.assertLess(elapsed, c.PASTE_READBACK_SECONDS + 0.5)
        self.assertEqual(len(self.pastes(tap)), 1)

    def test_ctrl_v_is_sent_at_most_once_in_every_path(self):
        before, after = self.states()
        cases = {
            "verified": dict(copies=[self.DRAFT], editor=self.scripted_editor(lambda now: after)),
            "not_replaced": dict(copies=[self.DRAFT], editor=self.scripted_editor(lambda now: before)),
            "unconfirmed": dict(copies=[self.DRAFT]),
            "copy_only": dict(copies=["edited"]),
            "paste_error": dict(copies=[self.DRAFT], clipboard=lambda: "clipboard write failed"),
        }
        for kind, options in cases.items():
            with self.subTest(kind=kind):
                event, tap, _ = self.apply(**options)
                self.assertEqual(event[1], kind)
                self.assertEqual(len(self.pastes(tap)), 1 if kind in ("verified", "not_replaced", "unconfirmed") else 0)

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


@unittest.skipUnless(QApplication, "Requires requirements-qt.txt")
class RecoveryTests(QtCase):
    DRAFT, APP = "Draft sentence for the recovery tests.", "Fixture Editor"
    FRESH = "A freshly selected sentence in the editor"

    def open_result(self, results=("Version one.",), target=None):
        c, r = self.core, self.runtime
        c.CANDIDATES = len(results)
        session = c.new_enhancement_session(self.DRAFT)
        r.open_picker(self.DRAFT, (300, 200), object(), target=target, session=session)
        pending = []
        for key, text in zip(session.candidate_ids, results):
            job = session.start_initial(key)
            pending.append(job)
            if text is not None:
                session.finish(job.ids, text)
                r.dispatch(("session_event", job.ids, "success"))
        self.settle()
        return session, r.picker, pending

    def kept(self, **options):
        session, picker, pending = self.open_result(**options)
        self.runtime.close_picker()
        self.settle()
        self.assertIsNotNone(self.runtime.last_result)
        return session, picker, pending

    def no_generation_spies(self):
        c = self.core
        spies = {name: patch.object(c, name, wraps=getattr(c, name)).start() for name in (
            "new_enhancement_session", "cache_get", "run_enhancement", "generate_candidates_streaming")}
        spies["client"] = patch.object(c._model_client, "generate", side_effect=AssertionError("model")).start()
        self.addCleanup(patch.stopall)
        return spies

    def test_reopen_restores_candidates_versions_feedback_without_any_call(self):
        c, r = self.core, self.runtime
        session, picker, _ = self.open_result(target=self.TARGET)
        key = session.candidate_ids[0]
        session.edit(key, "Version two, edited.")
        session.select(key, session.versions(key)[0].id)
        r.refresh_candidate(0)
        picker.set_mode("adjust")
        picker.feedback.setPlainText("Keep it short")
        self.settle()
        before = self.counts()
        spies = self.no_generation_spies()
        QTest.keyClick(picker, Qt.Key.Key_Escape)
        self.settle()
        self.assertIsNone(r.picker)
        self.assertIs(r.last_result.picker, picker)
        self.assertFalse(picker.isVisible())
        self.assertEqual(len(session.candidate_ids), 1)  # Session kept open.
        self.assertTrue(r.reopen_last())
        self.settle()
        self.assertIs(r.picker, picker)
        self.assertTrue(picker.isVisible())
        self.assertEqual(picker.mode, "compact")
        self.assertTrue(picker.passive)
        self.assertEqual(picker.cards[0].text, "Version one.")
        self.assertEqual((picker.cards[0].position, picker.cards[0].versions), (0, 2))
        self.assertEqual(picker.feedback.toPlainText(), "Keep it short")
        self.assertIsNone(r.target)
        self.assertIsNone(r.origin)
        self.assertTrue(picker.reopened_label.isVisible())
        self.assertEqual(picker.reopened_label.text(), c.tr("reopened_line", minutes=1))
        self.assertEqual(picker.target_text.text(), c.tr("reopen_no_target"))
        self.assertEqual(picker.target_button.text(), c.tr("use_selection"))
        self.assertTrue(picker.target_button.isVisible())
        self.assertFalse(picker.cards[0].replace.isEnabled())
        for name, spy in spies.items():
            self.assertEqual(spy.call_count, 0, name)
        self.assertEqual(self.counts(), before)  # T1 counter: zero new sessions, model calls or cache lookups.

    def test_close_while_generating_cancels_pending_and_keeps_completed(self):
        r = self.runtime
        session, picker, pending = self.kept(results=("Finished candidate.", None))
        first, second = session.candidate_ids
        self.assertEqual(session.status(second), (False, "", "cancelled"))
        self.assertEqual(session.pending_requests(), ())
        self.assertIsNone(session.finish(pending[1].ids, "Late result"))
        r.reopen_last()
        self.settle()
        self.assertEqual(picker.cards[0].text, "Finished candidate.")
        self.assertTrue(picker.cards[0].complete)
        self.assertFalse(picker.cards[1].complete)
        self.assertEqual(picker.cards[1].status.text(), self.core.tr("error"))

    def click_capsule_settings(self):
        r = self.runtime
        r.ensure_capsule()
        r.show_capsule((80, 120, 650, 450))
        self.settle()
        segment = r.capsule.segments["settings"]
        QTest.mouseClick(segment, Qt.MouseButton.LeftButton, pos=segment.rect().center())
        self.settle()

    def test_expiry_newer_run_and_quit_clear_the_kept_result(self):
        for enabled in (True, False):
            with self.subTest(history_enabled=enabled):
                self.core.HISTORY_ENABLED = enabled
                self.expiry_newer_run_and_quit()

    def expiry_newer_run_and_quit(self):
        c, r = self.core, self.runtime
        c.REOPEN_SECONDS = 0.05
        session, picker, _ = self.kept()
        self.settle(lambda: r.last_result is None)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(session.candidate_ids, ())  # session.close() ran.
        self.assertFalse(isValid(picker))
        self.click_capsule_settings()
        self.assertIsNone(r.capsule_menu)
        self.assertTrue(r.settings.isVisible())
        r.settings.close()

        c.REOPEN_SECONDS = 600
        older, _, _ = self.kept()
        newer, _, _ = self.open_result(("A newer result.",))
        self.assertIsNone(r.last_result)
        self.assertEqual(older.candidate_ids, ())
        self.assertEqual(len(newer.candidate_ids), 1)

        r.close_picker()
        self.assertIsNotNone(r.last_result)
        self.qt.aboutToQuit.emit()
        self.assertIsNone(r.last_result)
        self.assertEqual(newer.candidate_ids, ())

    @contextmanager
    def filesystem_spy(self):
        """Record every file write: open for writing, replace, makedirs, remove and Path writes."""
        writes, real_open = [], builtins.open

        def spy_open(file, mode="r", *args, **kwargs):
            if any(flag in mode for flag in "wax+"):
                writes.append(("open", str(file)))
            return real_open(file, mode, *args, **kwargs)

        def recorder(name, real):
            def record(*args, **kwargs):
                writes.append((name, str(args[0]) if args else ""))
                return real(*args, **kwargs)
            return record

        with patch("builtins.open", spy_open), \
                patch("os.replace", recorder("replace", os.replace)), \
                patch("os.makedirs", recorder("makedirs", os.makedirs)), \
                patch("os.remove", recorder("remove", os.remove)), \
                patch.object(Path, "write_text", recorder("write_text", Path.write_text)), \
                patch.object(Path, "write_bytes", recorder("write_bytes", Path.write_bytes)):
            yield writes

    def test_dismiss_keep_reopen_use_selection_and_expiry_write_nothing(self):
        c, r = self.core, self.runtime
        session, picker, _ = self.open_result(target=self.TARGET)
        with self.filesystem_spy() as writes, \
                patch.object(c, "_selection_target", return_value=self.TARGET), \
                patch.object(c, "_copy_current_selection", return_value=self.FRESH), \
                patch.object(c, "_capture_app", return_value=self.APP):
            r.close_picker()
            r.reopen_last()
            self.settle()
            picker.target_button.click()
            self.settle(lambda: picker.target_state == "fresh")
            r.close_picker()
            c.REOPEN_SECONDS = 0.05
            r.reopen_last()
            r.close_picker()
            self.settle(lambda: r.last_result is None)
        self.assertEqual(writes, [])

    def reopen_from_both_entry_points(self, history_enabled):
        """Toast and capsule Reopen restore the kept result in memory, with no calls and no file writes."""
        c, r = self.core, self.runtime
        c.HISTORY_ENABLED = history_enabled
        session, picker, _ = self.open_result(target=self.TARGET)
        before = self.counts()
        spies = self.no_generation_spies()

        def assert_reopened():
            self.assertIs(r.picker, picker)
            self.assertTrue(picker.isVisible())
            self.assertTrue(picker.reopened_label.isVisible())
            self.assertEqual(picker.cards[0].text, "Version one.")
            self.assertEqual(picker.target_state, "none")
            self.assertEqual(self.counts(), before)  # T1 counter deltas: 0 sessions, generate, cache_get.

        with self.filesystem_spy() as writes:
            r.close_picker()
            self.settle()
            self.assertIs(r.last_result.picker, picker)
            r.dispatch(("replace_outcome", "copy_only", self.APP, None, False))
            self.assertEqual(r.toast.action.text(), c.tr("reopen"))
            r.toast.action.click()  # (a) failure-toast entry point
            self.settle()
            assert_reopened()
            r.close_picker()
            self.click_capsule_settings()
            self.assertEqual(r.capsule_menu.actions()[0].text(), c.tr("reopen_last", minutes=1))
            r.capsule_menu.actions()[0].trigger()  # (b) capsule Settings menu entry point
            self.settle()
            assert_reopened()
            c.REOPEN_SECONDS = 0.05
            r.close_picker()
            self.settle(lambda: r.last_result is None)  # expiry
        self.assertEqual(writes, [])  # (c) no history file and no recovery file.
        self.assertFalse(Path(c.HISTORY_PATH).exists())
        self.assertEqual(session.candidate_ids, ())
        for name, spy in spies.items():
            self.assertEqual(spy.call_count, 0, name)

    def test_history_off_still_reopens_from_toast_and_capsule_without_calls_or_writes(self):
        self.reopen_from_both_entry_points(False)

    def test_history_on_reopen_behaves_the_same(self):
        self.reopen_from_both_entry_points(True)

    def fresh_selection(self, picker, text, target=None):
        c = self.core
        target = target or self.TARGET
        with patch.object(c, "_selection_target", return_value=target), \
                patch.object(c, "_copy_current_selection", return_value=text) as copy, \
                patch.object(c, "_capture_app", return_value=self.APP):
            picker.target_button.click()
            self.settle(lambda: picker.target_state == "fresh" and self.runtime.replace_draft == text)
        copy.assert_called_once_with(target, retry=True)

    def test_change_reruns_use_selection_and_failure_disables_replace(self):
        c, r = self.core, self.runtime
        _, picker, _ = self.kept(target=self.TARGET)
        r.reopen_last()
        self.settle()
        self.fresh_selection(picker, self.FRESH)
        self.assertTrue(picker.target_button.isVisible())
        self.assertEqual(picker.target_button.text(), c.tr("change"))
        self.assertTrue(picker.cards[0].replace.isEnabled())
        second = "Second selection in another control"
        self.fresh_selection(picker, second, self.OTHER_TARGET)  # Change: same Use selection path.
        self.assertEqual(r.target, self.OTHER_TARGET)
        self.assertEqual(picker.target_text.text(),
                         c.tr("replace_target_fresh", snippet=selection_snippet(second), app=self.APP))
        c.user32.GetClipboardSequenceNumber.return_value = 7
        c.user32.GetAsyncKeyState.return_value = 0
        with patch.object(c, "_selection_target", return_value=self.TARGET), \
                patch.object(c, "get_clipboard_text", return_value=SENTINEL) as clipboard, \
                patch.object(c, "tap_ctrl"), patch.object(c, "_capture_app", return_value=self.APP), \
                patch.object(c.time, "sleep"):
            picker.target_button.click()
            self.settle(lambda: picker.target_state == "failed")
        clipboard.assert_not_called()
        self.assertEqual(picker.target_text.text(), c.tr("use_selection_failed", app=self.APP))
        self.assertEqual(picker.target_button.text(), c.tr("try_again"))
        self.assertFalse(picker.cards[0].replace.isEnabled())
        self.assertIsNone(r.target)
        self.assertIsNone(r.replace_draft)

    def visible_back_buttons(self, picker):
        return [b for b in picker.findChildren(QPushButton) if b.isVisible() and b.text() == self.core.tr("back_compact")]

    def test_expanded_picker_shows_only_one_back_to_compact(self):
        c, r = self.core, self.runtime
        _, picker, _ = self.open_result(target=self.TARGET)
        picker.set_mode("full")
        self.settle()
        self.assertEqual(self.visible_back_buttons(picker), [picker.back])  # Valid target: footer button.
        r.close_picker()
        r.reopen_last()
        for mode in ("full", "compare"):
            picker.set_mode(mode)
            self.settle()
            with self.subTest(mode=mode):
                self.assertEqual(self.visible_back_buttons(picker), [picker.target_button])
                self.assertFalse(picker.back.isVisible())
        picker.target_button.click()
        self.settle()
        self.assertEqual(picker.mode, "compact")
        self.fresh_selection(picker, self.FRESH)
        picker.set_mode("full")
        self.settle()
        self.assertEqual(self.visible_back_buttons(picker), [picker.back])  # Restored with a valid target.
        self.assertFalse(picker.target_button.isVisible())

    def test_capsule_menu_uses_the_same_menu_skin_as_the_picker_more_menu(self):
        r = self.runtime
        _, picker, _ = self.open_result(target=self.TARGET)
        more = picker.cards[0].menu
        more.popup(picker.mapToGlobal(picker.rect().center()))
        self.settle()
        reference = more.grab().toImage()
        more.close()
        r.close_picker()
        self.click_capsule_settings()
        menu = r.capsule_menu
        image = menu.grab().toImage()
        self.assertEqual(menu.font(), more.font())
        for point in ((0, 0), (2, 2), (image.width() // 2, 2)):
            self.assertEqual(image.pixelColor(*point), reference.pixelColor(*point), point)

    def test_use_selection_never_reads_clipboard_only_text(self):
        c, r = self.core, self.runtime
        _, picker, _ = self.kept()
        r.reopen_last()
        self.settle()
        c.user32.GetClipboardSequenceNumber.return_value = 7  # Ctrl+C copied nothing new.
        c.user32.GetAsyncKeyState.return_value = 0
        with patch.object(c, "_selection_target", return_value=self.TARGET), \
                patch.object(c, "get_clipboard_text", return_value=SENTINEL) as clipboard, \
                patch.object(c, "tap_ctrl") as keys, patch.object(c, "_capture_app", return_value=self.APP), \
                patch.object(c.time, "sleep"), patch.object(c, "_apply_choice") as apply:
            picker.target_button.click()
            self.settle(lambda: picker.target_state == "failed")
            clipboard.assert_not_called()
            self.assertEqual([call.args for call in keys.call_args_list], [(c.VK_C,), (c.VK_C,)])
            self.assertIsNone(r.target)
            self.assertIsNone(r.replace_draft)
            self.assertEqual(picker.target_text.text(), c.tr("use_selection_failed", app=self.APP))
            self.assertEqual(picker.target_button.text(), c.tr("try_again"))
            self.assertTrue(picker.target_button.isEnabled())
            self.assertFalse(picker.cards[0].replace.isEnabled())
            r.replace_candidate(0)
            QTest.qWait(20)
            apply.assert_not_called()
        self.assertNotIn(SENTINEL, picker.target_text.text())

    def test_replace_without_fresh_selection_is_impossible_in_compact_and_expanded(self):
        c, r = self.core, self.runtime
        _, picker, _ = self.kept(target=self.TARGET)
        r.reopen_last()
        self.settle()
        with patch.object(c, "_apply_choice") as apply, patch.object(c, "_is_own_hwnd", return_value=False):
            for mode in ("compact", "adjust", "compare", "full"):
                picker.set_mode(mode)
                self.settle()
                with self.subTest(mode=mode):
                    replace = picker.adjust_replace if mode == "adjust" else picker.cards[0].replace
                    self.assertFalse(replace.isEnabled())
                    self.assertEqual(replace.toolTip(), c.tr("replace_needs_selection"))
                    if mode == "compact":
                        self.assertTrue(picker.passive)
                        self.assertEqual(picker.target_text.text(), c.tr("reopen_no_target"))
                        self.assertEqual(picker.target_button.text(), c.tr("use_selection"))
                    else:
                        self.assertFalse(picker.passive)
                        self.assertEqual(picker.target_text.text(), c.tr("expanded_needs_selection"))
                        self.assertEqual(picker.target_button.text(), c.tr("back_compact"))
                    for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                        QTest.keyClick(picker, key)
                        QTest.keyClick(replace, key)
                    replace.click()
                    picker.replace_requested.emit(0)
                    r.replace_candidate(0)
                    self.settle()
                    self.assertIs(r.picker, picker)
            QTest.qWait(20)
            apply.assert_not_called()
            QTest.keyClick(picker, Qt.Key.Key_Escape)  # Esc keeps its meaning in the expanded picker.
            self.settle()
            self.assertIsNone(r.picker)
            self.assertIs(r.last_result.picker, picker)

    def test_back_to_compact_then_use_selection_replaces_the_fresh_target(self):
        c, r = self.core, self.runtime
        session, picker, _ = self.kept(target=self.TARGET)
        r.reopen_last()
        picker.set_mode("full")
        self.settle()
        self.assertFalse(picker.passive)
        picker.target_button.click()
        self.settle()
        self.assertEqual(picker.mode, "compact")
        self.assertTrue(picker.passive)
        before = self.counts()
        with patch.object(c, "_selection_target", return_value=self.OTHER_TARGET), \
                patch.object(c, "_copy_current_selection", return_value=self.FRESH) as copy, \
                patch.object(c, "_capture_app", return_value=self.APP):
            picker.target_button.click()
            self.settle(lambda: picker.target_state == "fresh")
        copy.assert_called_once_with(self.OTHER_TARGET, retry=True)
        snippet = selection_snippet(self.FRESH)
        self.assertEqual(snippet, self.FRESH[:24] + "…")
        self.assertEqual(picker.target_text.text(), c.tr("replace_target_fresh", snippet=snippet, app=self.APP))
        self.assertEqual(picker.target_button.text(), c.tr("change"))  # Change re-runs Use selection.
        self.assertTrue(picker.cards[0].replace.isEnabled())
        applied = []
        with patch.object(c, "_apply_choice", side_effect=lambda *a: applied.append(a)), \
                patch.object(c, "_is_own_hwnd", return_value=False):
            picker.cards[0].replace.click()
            self.settle(lambda: applied)
        self.assertEqual(applied, [(self.FRESH, "Version one.", self.OTHER_TARGET)])
        self.assertEqual(self.counts(), before)

    def test_toast_and_capsule_entry_points(self):
        c, r = self.core, self.runtime
        _, picker, _ = self.kept(target=self.TARGET)
        for kind in ("unconfirmed", "copy_only", "paste_error"):
            r.dispatch(("replace_outcome", kind, self.APP, None, False))
            self.assertEqual(r.toast.duration_ms, 8000)
            self.assertEqual(r.toast.action.text(), c.tr("reopen"))
        r.toast.action.click()
        self.settle()
        self.assertIs(r.picker, picker)
        self.assertTrue(picker.isVisible())
        r.close_picker()
        self.click_capsule_settings()
        menu = r.capsule_menu
        self.assertTrue(menu.isVisible())
        self.assertEqual([action.text() for action in menu.actions()],
                         [c.tr("reopen_last", minutes=1), c.tr("settings")])
        self.assertIsNone(r.settings)
        menu.actions()[0].trigger()
        self.settle()
        self.assertIs(r.picker, picker)
        r.close_picker()
        self.click_capsule_settings()
        r.capsule_menu.actions()[1].trigger()
        self.settle()
        self.assertTrue(r.settings.isVisible())

    def test_fixture_reopen_seconds_flag_and_production_default(self):
        self.assertEqual(self.core.REOPEN_SECONDS, 600)
        self.assertIsNone(build_parser().parse_args([]).reopen_seconds)
        self.assertEqual(build_parser().parse_args(["--reopen-seconds", "5"]).reopen_seconds, 5.0)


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



class HistoryOutcomeTests(unittest.TestCase):
    """History keeps unsuccessful and unconfirmed results, marked so only verified ones count as successes."""

    def real_record_history(self, path):
        import ast
        from datetime import datetime
        source = (ROOT / "src/prompt_optimizer_clipboard.py").read_text(encoding="utf-8")
        node = next(n for n in ast.parse(source).body
                    if isinstance(n, ast.FunctionDef) and n.name == "record_history")
        namespace = {"os": os, "json": json, "datetime": datetime,
                     "HISTORY_ENABLED": True, "HISTORY_PATH": str(path)}
        exec(compile(ast.Module([node], []), "record_history", "exec"), namespace)
        return namespace["record_history"]

    def test_entries_carry_the_outcome_and_only_verified_counts_as_success(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            path = Path(folder) / "history.jsonl"
            record = self.real_record_history(path)
            record("d1", "r1", outcome="verified")
            record("d2", "r2", outcome="not_replaced")
            record("d3", "r3", outcome="unconfirmed")
            record("d4", "r4")  # Older callers: no outcome field, never counted as a success.
            entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e.get("outcome") for e in entries], ["verified", "not_replaced", "unconfirmed", None])
        self.assertEqual([e["result"] for e in entries], ["r1", "r2", "r3", "r4"])  # All kept in History.
        self.assertEqual(sum(e.get("outcome") == "verified" for e in entries), 1)

if __name__ == "__main__":
    unittest.main()
