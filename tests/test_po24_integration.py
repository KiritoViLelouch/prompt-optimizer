"""PO 2.4 integration baseline: Dot-first editor safeguards + 2.2 replace recovery + AOI evidence.

Checks the combined Replace order with offline platform doubles. No network, no model calls,
no real clipboard. Clipboard and editor contents are never printed.
"""

import os
import time
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from ui_fixture import ROOT, UIFixture  # Adds src to the import path.
from undo_replacement import EditorState

try:
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication = None

if QApplication:
    from ui.qt.runtime import QtRuntime


class FakeClock:
    """Monotonic time that only moves when the readback loop pauses."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


@unittest.skipUnless(QApplication, "Requires requirements-qt.txt")
class Po24Case(unittest.TestCase):
    TARGET, OTHER = (501, 502), (601, 602)
    DRAFT, CHOSEN, APP = "原文 draft for 2.4", "改写 result for 2.4", "Fixture Editor"

    @classmethod
    def setUpClass(cls):
        if os.name != "nt" and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.fixture = UIFixture(config={"scenario": "development", "language": "en", "candidates": 1})
        self.core = self.fixture.app
        self.runtime = QtRuntime(self.core)
        self.core._ui_sink = self.runtime.incoming.emit
        self.addCleanup(self.close)

    def close(self):
        self.core._ui_sink = None
        self.core.undo_state.clear()
        self.core._aoi_undo = None
        for widget in self.qt.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.fixture.close()

    def settle(self, predicate=lambda: True, rounds=150):
        for _ in range(rounds):
            self.qt.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        self.fail("Expected a Qt state update")


class CombinedReplaceOrderTests(Po24Case):
    """Editor revalidation -> selection re-check -> one paste -> bounded readback -> outcome."""

    def states(self):
        identity = (501, 502, 9, (0, 1), 3, 1001, "Edit")
        before = EditorState(identity, "A " + self.DRAFT + " B", (2, 2 + len(self.DRAFT)))
        after = EditorState(identity, "A " + self.CHOSEN + " B", (2 + len(self.CHOSEN),) * 2)
        return before, after

    def editor(self, later):
        """The first read prepares the undo plan; every later read returns `later`."""
        before, _ = self.states()
        reads = []

        def read(_target):
            reads.append(1)
            return before if len(reads) == 1 else later
        return MagicMock(**{"read.side_effect": read})

    def apply(self, *, copies=(None,), validate_editor=None, editor=None, aoi=True):
        """Run the real _apply_choice with doubles. Returns (posted event, Ctrl+V count, AOI outcome)."""
        c, posted, board = self.core, [], {"text": "before"}
        clock = FakeClock()
        c._ui_sink = posted.append
        c.set_clipboard_text = MagicMock(side_effect=lambda text: board.__setitem__("text", text))
        c._undo_editor = editor if editor is not None else MagicMock(**{"read.return_value": None})
        evidence = SimpleNamespace(namespace="optimizer:test", source_id="po24:replace") if aoi else None
        copy = list(copies)
        with patch.object(c, "_selection_target", return_value=self.TARGET), \
                patch.object(c, "_copy_current_selection",
                             side_effect=lambda *_a, **_k: copy.pop(0) if len(copy) > 1 else copy[0]), \
                patch.object(c, "get_clipboard_text", side_effect=lambda: board["text"]), \
                patch.object(c, "tap_ctrl") as tap, \
                patch.object(c, "_target_app", return_value=self.APP), patch.object(c.time, "sleep"), \
                patch.object(c, "log"), patch.object(c.threading, "Timer"), \
                patch.object(c.aoi_evidence, "finalize") as finalize, \
                patch.multiple(c, _readback_now=clock.monotonic, _readback_pause=clock.sleep):
            options = {"validate_editor": validate_editor} if validate_editor is not None else {}
            if evidence is not None:
                options["aoi"] = evidence
            c._apply_choice(self.DRAFT, self.CHOSEN, self.TARGET, **options)
        c._ui_sink = self.runtime.incoming.emit
        self.assertEqual(len(posted), 1, "exactly one Replace outcome")
        pastes = [call for call in tap.call_args_list if call.args == (c.VK_V,)]
        outcome = finalize.call_args.args[2] if finalize.called else None
        if evidence is not None:
            finalize.assert_called_once()
        return posted[0], len(pastes), outcome

    def test_editor_revalidation_failure_before_copy_is_copy_only(self):
        event, pastes, outcome = self.apply(copies=[self.DRAFT], validate_editor=MagicMock(return_value=False))
        self.assertEqual(event[1], "copy_only")
        self.assertEqual(pastes, 0)
        self.assertEqual(outcome, "clipboard_fallback")
        self.core.record_history.assert_not_called()

    def test_editor_change_just_before_paste_is_copy_only(self):
        check = MagicMock(side_effect=[True, False])
        event, pastes, outcome = self.apply(copies=[self.DRAFT], validate_editor=check)
        self.assertEqual(event[1], "copy_only")
        self.assertEqual(pastes, 0)
        self.assertEqual(check.call_count, 2)  # Before the copy, and again right before Ctrl+V.
        self.assertEqual(outcome, "clipboard_fallback")
        self.core.record_history.assert_not_called()

    def test_editor_ok_but_selection_changed_is_copy_only(self):
        event, pastes, outcome = self.apply(copies=["the user edited the selection"],
                                            validate_editor=MagicMock(return_value=True))
        self.assertEqual(event[1], "copy_only")
        self.assertEqual(pastes, 0)
        self.assertEqual(outcome, "clipboard_fallback")

    def test_both_checks_pass_one_paste_then_verified_readback(self):
        _, after = self.states()
        check = MagicMock(return_value=True)
        event, pastes, outcome = self.apply(copies=[self.DRAFT], validate_editor=check, editor=self.editor(after))
        self.assertEqual(event[1], "verified")
        self.assertTrue(event[3])  # Undo token only after a verified readback.
        self.assertEqual(pastes, 1)
        self.assertEqual(check.call_count, 2)
        self.assertEqual(outcome, "verified_paste")
        self.assertIsNotNone(self.core._aoi_undo)
        self.core.record_history.assert_called_with(self.DRAFT, self.CHOSEN, outcome="verified")

    def test_unchanged_readback_is_not_replaced_never_adoption_and_no_retry(self):
        before, _ = self.states()
        event, pastes, outcome = self.apply(copies=[self.DRAFT], validate_editor=MagicMock(return_value=True),
                                            editor=self.editor(before))
        self.assertEqual(event[1], "not_replaced")
        self.assertIsNone(event[3])
        self.assertEqual(pastes, 1)  # No automatic retry.
        self.assertEqual(outcome, "not_replaced")
        self.assertNotEqual(outcome, "verified_paste")
        self.assertIsNone(self.core._aoi_undo)
        self.core.record_history.assert_called_with(self.DRAFT, self.CHOSEN, outcome="not_replaced")

    def test_inconclusive_readback_is_unconfirmed(self):
        before, _ = self.states()
        other = EditorState(before.identity, "A partly typed B", (3, 3))
        event, pastes, outcome = self.apply(copies=[self.DRAFT], validate_editor=MagicMock(return_value=True),
                                            editor=self.editor(other))
        self.assertEqual(event[1], "unconfirmed")
        self.assertIsNone(event[3])
        self.assertEqual(pastes, 1)
        self.assertEqual(outcome, "paste_unconfirmed")
        self.assertIsNone(self.core._aoi_undo)

    def test_paste_failure_is_error_for_aoi(self):
        c = self.core
        with patch.object(c, "_prepare_undo", side_effect=RuntimeError("boom")):
            event, pastes, outcome = self.apply(copies=[self.DRAFT])
        self.assertEqual(event[1], "paste_error")
        self.assertEqual(pastes, 0)
        self.assertEqual(outcome, "error")

    def test_aoi_outcome_vocabulary(self):
        c = self.core
        self.assertEqual(c.AOI_OUTCOMES, {"verified": "verified_paste", "unchanged": "not_replaced",
                                          "inconclusive": "paste_unconfirmed"})
        # Only a verified readback may ever reach AOI as a successful replacement.
        successes = [kind for kind, value in c.AOI_OUTCOMES.items() if value == "verified_paste"]
        self.assertEqual(successes, ["verified"])
        # No AOI module treats the new "not_replaced" value as a success.
        for path in (ROOT / "src" / "aoi").glob("*.py"):
            self.assertNotIn("not_replaced", path.read_text(encoding="utf-8"), path.name)


class DotFirstRecoveryUiTests(Po24Case):
    """Dot-first entries yield to recovery surfaces; Reopen never carries an editor validator."""

    def kept_result(self, validate_editor=None):
        c, r = self.core, self.runtime
        session = c.new_enhancement_session(self.DRAFT)
        job = session.start_initial(session.candidate_ids[0])
        r.open_picker(self.DRAFT, (300, 200), object(), target=self.TARGET, session=session,
                      validate_editor=validate_editor)
        self.assertIs(r.validate_editor, validate_editor)
        session.finish(job.ids, self.CHOSEN)
        r.dispatch(("session_event", job.ids, "success"))
        r.close_picker()
        self.settle(lambda: r.last_result is not None)
        return session

    def test_open_picker_hides_dot_entries_and_stores_the_validator(self):
        r = self.runtime
        check = MagicMock(return_value=True)
        with patch.object(r.dots, "hide_entries") as hide:
            session = self.core.new_enhancement_session(self.DRAFT)
            r.open_picker(self.DRAFT, (300, 200), object(), target=self.TARGET, session=session,
                          validate_editor=check)
        hide.assert_called()
        self.assertIs(r.validate_editor, check)

    def test_dismiss_keeps_result_and_clears_validator(self):
        r = self.runtime
        self.kept_result(validate_editor=MagicMock(return_value=True))
        self.assertIsNone(r.validate_editor)
        self.assertIsNotNone(r.last_result)

    def test_reopen_has_no_validator_no_target_and_no_model_call(self):
        c, r = self.core, self.runtime
        self.kept_result(validate_editor=MagicMock(return_value=True))
        with patch.object(c, "generate_candidates_streaming", side_effect=AssertionError("model")), \
                patch.object(c, "new_enhancement_session", side_effect=AssertionError("session")), \
                patch.object(r.dots, "hide_entries") as hide:
            self.assertTrue(r.reopen_last())
        self.settle()
        hide.assert_called()
        self.assertIsNone(r.validate_editor)
        self.assertIsNone(r.target)
        self.assertFalse(r.picker.replace_allowed)

    def test_fresh_selection_in_another_editor_drops_the_original_validator(self):
        r = self.runtime
        check = MagicMock(return_value=True)
        session = self.core.new_enhancement_session(self.DRAFT)
        r.open_picker(self.DRAFT, (300, 200), object(), target=self.TARGET, session=session, validate_editor=check)
        r.finish_fresh_selection(r.picker, self.TARGET, "same editor text", "App")
        self.assertIs(r.validate_editor, check)  # Same editor: Dot-first's check still applies.
        r.finish_fresh_selection(r.picker, self.OTHER, "another editor text", "App")
        self.assertIsNone(r.validate_editor)
        self.assertEqual(r.target, self.OTHER)

    def test_capsule_settings_opens_reopen_menu_while_a_result_is_kept(self):
        r = self.runtime
        self.kept_result()
        r.ensure_capsule()
        with patch.object(r, "show_capsule_menu") as menu, patch.object(r, "show_settings") as settings:
            r.capsule_action("settings")
        menu.assert_called_once()
        settings.assert_not_called()
        r.clear_last_result()
        with patch.object(r, "show_capsule_menu") as menu, patch.object(r, "show_settings") as settings:
            r.capsule_action("settings")
        settings.assert_called_once()
        menu.assert_not_called()

    def test_gate_hides_dot_entries_and_obstructs_them(self):
        r = self.runtime
        with patch.object(r.dots, "hide_entries") as hide:
            r.show_gate("Clipboard text that was copied earlier", (300, 200), object(), self.TARGET)
        self.settle(lambda: r.gate is not None and r.gate.isVisible())
        hide.assert_called()
        self.assertTrue(r.dots.obstructed())

    def test_dot_entry_never_reaches_the_clipboard_gate(self):
        c = self.core
        posted = []
        c._ui_sink = posted.append
        with patch.object(c, "_selection_target", return_value=self.TARGET), \
                patch.object(c, "_copy_current_selection", return_value=None), \
                patch.object(c, "get_clipboard_text", side_effect=AssertionError("clipboard read")), \
                patch.object(c, "show_toast") as toast, patch.object(c, "tap_ctrl"), \
                patch.object(c.time, "sleep"):
            c.process_selection(expected_target=self.TARGET, validate_editor=MagicMock(return_value=True))
        c._ui_sink = self.runtime.incoming.emit
        self.assertNotIn("picker_gate", [item[0] for item in posted])
        self.assertNotIn("picker", [item[0] for item in posted])
        toast.assert_called_once_with(c.tr("dot_no_text"), "warn")


if __name__ == "__main__":
    unittest.main()
