"""Exercise the actual 2.2 Qt actions with an isolated offline profile."""

import os
import unittest
from unittest.mock import MagicMock

from ui_fixture import UIFixture
from undo_replacement import EditorState, Replacement

try:
    from PySide6.QtCore import QCoreApplication, QEvent, Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    QApplication = None

if QApplication:
    from ui.qt.preferences22 import CandidateEditor, FeatureDialog, ProfilesDialog, RememberStyleDialog, StyleDialog
    from ui.qt.runtime import QtRuntime


@unittest.skipUnless(QApplication, "Requires requirements-qt.txt")
class FeatureTests(unittest.TestCase):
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
        for widget in self.qt.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.fixture.close()

    def settle(self, predicate=lambda: True):
        for _ in range(25):
            self.qt.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        self.fail("Expected a Qt state update")

    def modal(self, kind, operation, launch):
        failures = []
        seen = []

        def interact():
            dialog = next((w for w in self.qt.topLevelWidgets() if isinstance(w, kind) and w.isVisible()), None)
            if dialog is None:
                failures.append(AssertionError(f"{kind.__name__} did not open"))
                for widget in self.qt.topLevelWidgets():
                    if isinstance(widget, FeatureDialog) and widget.isVisible():
                        widget.reject()
                return
            seen.append(dialog)
            try:
                operation(dialog)
            except BaseException as exc:
                failures.append(exc)
            finally:
                if dialog.isVisible():
                    dialog.reject()

        QTimer.singleShot(0, interact)
        launch()
        if failures:
            raise failures[0]
        self.assertTrue(seen)

    def by_text(self, parent, key):
        return next(w for w in parent.findChildren(QPushButton) if w.text() == self.core.tr(key))

    def open_result(self, draft, result=None):
        c, r = self.core, self.runtime
        c.CANDIDATES = 1
        session = c.new_enhancement_session(draft)
        pending = session.start_initial(session.candidate_ids[0])
        r.open_picker(draft, (170, 110), object(), session=session)
        if result is not None:
            session.finish(pending.ids, result)
            r.dispatch(("session_event", pending.ids, "success"))
        return session, pending

    def test_intent_notice_only_final_open_details_or_continue(self):
        r, c = self.runtime, self.core
        session, pending = self.open_result("Must return JSON. Do not edit config.json.")
        session.progress(pending.ids, "Return Y")
        r.dispatch(("session_event", pending.ids, "streaming"))
        card = r.picker.cards[0]
        self.assertFalse(hasattr(card, "intent_notice"))
        session.finish(pending.ids, "Return YAML. Edit config.json.")
        r.dispatch(("session_event", pending.ids, "success"))
        self.settle()
        self.assertTrue(card.intent_notice.isVisible())
        self.assertTrue(card.replace.isEnabled())
        def inspect(dialog):
            self.assertEqual(dialog.windowTitle(), c.tr("intent_guard"))
            self.by_text(dialog, "close").click()
        self.modal(FeatureDialog, inspect, card.intent_notice.click)
        self.assertEqual(r.picker.mode, "compact")
        self.assertTrue(card.replace.isEnabled())
        self.modal(FeatureDialog, lambda dlg: self.by_text(dlg, "adjust").click(), card.intent_notice.click)
        self.assertEqual(r.picker.mode, "adjust")

    def test_settings_profile_save_and_explicit_activation(self):
        c, r = self.core, self.runtime
        r.show_settings()
        def fill(dialog):
            self.assertTrue(dialog.screen().availableGeometry().contains(dialog.geometry()))
            dialog.name.setText("Fixture project")
            dialog.instructions.setPlainText("Use concise JSON.")
            dialog.save.click()
            self.assertIsNone(c.prompt_profiles.read().active)
            dialog.active.setCurrentIndex(1)
            dialog.use.click()
            self.assertEqual(c.prompt_profiles.read().active.instructions, "Use concise JSON.")
        self.modal(ProfilesDialog, fill, self.by_text(r.settings, "prompt_profiles").click)

    def test_style_cancel_changed_confirmation_and_management(self):
        c, r = self.core, self.runtime
        self.open_result("Rewrite this draft.", "A candidate for editing.")
        def edit(label, confirmed):
            def finish(dlg):
                dlg.editor.setPlainText(dlg.original + " Edited.")
                if label is None:
                    self.by_text(dlg, "save").click()
                    return
                def review():
                    dialog = next(w for w in self.qt.topLevelWidgets()
                                  if isinstance(w, RememberStyleDialog) and w.isVisible())
                    dialog.preference.setText(label)
                    dialog.preference.setText(label + " Revised.")
                    self.by_text(dialog, "style_remember" if confirmed else "cancel").click()
                QTimer.singleShot(0, review)
                self.by_text(dlg, "style_save_and_remember").click()
            self.modal(CandidateEditor, finish, lambda: r.edit_candidate(0))

        edit(None, False)
        self.assertFalse(c.style_preferences.path.exists())
        edit("Rejected preference.", False)
        self.assertFalse(c.style_preferences.path.exists())
        edit("Lead with the conclusion.", True)
        self.assertEqual(c.style_preferences.read().entries, ("Lead with the conclusion. Revised.",))
        r.close_picker()
        r.show_settings()
        def pause(dialog):
            self.assertTrue(dialog.enabled.isChecked())
            dialog.enabled.setChecked(False)
            dialog.save.click()
        self.modal(StyleDialog, pause, self.by_text(r.settings, "personal_style").click)
        self.assertFalse(c.style_preferences.read().enabled)

    def test_undo_toast_stays_passive_and_refusal_only_copies(self):
        c, r = self.core, self.runtime
        target, identity = (10, 20), (10, 20, 30, 40)
        plan = Replacement.prepare(EditorState(identity, "original", (0, 8)), "original", "new")
        token = c.undo_state.confirm(target, plan, EditorState(identity, "new", (3, 3)))
        c._undo_editor = editor = MagicMock()
        editor.read.return_value = None
        r.dispatch(("undo_offer", token))
        toast = r.toast
        self.assertTrue(toast.passive)
        undo = self.by_text(toast, "undo")
        self.assertEqual(undo.focusPolicy(), Qt.FocusPolicy.NoFocus)
        undo.click()
        self.settle(lambda: r.toast is not toast)
        self.by_text(r.toast, "undo_copy_original").click()
        self.settle(lambda: c.set_clipboard_text.called)
        c.set_clipboard_text.assert_called_once_with("original")
        editor.restore.assert_not_called()


if __name__ == "__main__":
    unittest.main()
