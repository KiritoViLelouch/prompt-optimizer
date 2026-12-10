"""Dot-first tests with real Qt controls, synthetic Windows context, and no model traffic."""

from dataclasses import replace
import os
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ui_fixture import UIFixture

from dot_trigger import Context, NativeContext, trigger_mode

try:
    from PySide6.QtCore import QPoint, QRect, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    QApplication = None

if QApplication:
    from ui.qt.dots import DWELL, FRESH, REARM, dock_rect, inline_rect, logical_box
    from ui.qt.runtime import QtRuntime
    from ui.qt.windows import to_native


class NativeMetadataTests(unittest.TestCase):
    def test_uia_selection_queries_geometry_only_and_combines_ranges(self):
        source = Mock()
        source.ProcessId, source.IsPassword, source.IsEnabled, source.IsOffscreen = 41, False, True, False
        source.ControlTypeName = "EditControl"
        source.BoundingRectangle = SimpleNamespace(left=5, top=8, right=200, bottom=50)
        source.GetRuntimeId.return_value = [42, 7]
        value = Mock(IsReadOnly=False)
        rect = SimpleNamespace(left=10, top=12, right=20, bottom=30)
        caret = SimpleNamespace(left=10, top=34, right=10, bottom=45)
        pattern = Mock()
        pattern.GetSelection.return_value = [Mock(**{"GetBoundingRectangles.return_value": [rect, caret]})]
        source.GetPattern.side_effect = [value, pattern]
        auto = Mock(**{"GetFocusedControl.return_value": source})
        probe = NativeContext.__new__(NativeContext)
        probe.core = SimpleNamespace(auto=auto)

        self.assertEqual(probe._uia_editor(41), (True, (5, 8, 200, 50), (10, 12, 20, 45), (42, 7)))
        source.GetValuePattern.assert_not_called()
        pattern.GetText.assert_not_called()
        source.IsPassword = True
        source.GetPattern.reset_mock()
        self.assertEqual(probe._uia_editor(41), (False, None, None, ()))
        source.GetPattern.assert_not_called()

    def test_old_settings_do_not_enable_edge_mode(self):
        self.assertEqual(trigger_mode({"chip_enabled": True, "chip_hover_only": True}), "hybrid")
        self.assertEqual(trigger_mode({"trigger_mode": "legacy"}), "legacy")
        self.assertEqual(trigger_mode({"trigger_mode": "unknown"}), "hybrid")


@unittest.skipUnless(QApplication, "Requires requirements-qt.txt")
class DotQtTests(unittest.TestCase):
    def setUp(self):
        if os.name != "nt" and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        self.qt = QApplication.instance() or QApplication([])
        self.qt.setQuitOnLastWindowClosed(False)
        self.fixture = UIFixture(config={"scenario": "writing", "chip_enabled": True})
        self.addCleanup(self.fixture.close)
        self.core = self.fixture.app
        self.core.user32.GetForegroundWindow.return_value = 41
        self.core.protect_native_window = Mock()
        self.runtime = QtRuntime(self.core)
        self.addCleanup(self.close_runtime)
        self.core._ui_sink = self.runtime.incoming.emit
        self.dots = self.runtime.dots
        self.now = 10.0
        self.dots.clock = lambda: self.now
        self.screen = self.qt.primaryScreen()
        self.area = self.screen.availableGeometry()
        origin = self.area.topLeft()
        self.sample = Context(41, self.now, True, (41, 42),
                              self.physical(QRect(origin+QPoint(30, 20), origin+QPoint(420, 230))),
                              self.physical(QRect(origin+QPoint(100, 95), origin+QPoint(365, 165))),
                              self.physical(QRect(origin+QPoint(359, 145), origin+QPoint(360, 163))),
                              (42, 7))

    def close_runtime(self):
        from PySide6.QtCore import QCoreApplication, QEvent

        self.dots.stop()
        for widget in self.qt.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.core._ui_sink = None

    def physical(self, logical):
        return (*to_native(logical.topLeft(), self.screen), *to_native(logical.bottomRight(), self.screen))

    def tick(self, advance=0, **changes):
        self.now += advance
        self.sample = replace(self.sample, stamp=self.now, **changes)
        self.dots.refresh(self.sample)
        self.qt.processEvents()

    def settle(self):
        self.tick()
        self.tick(DWELL+.01)

    def click(self, button):
        QTest.mouseClick(button, Qt.MouseButton.LeftButton, pos=button.rect().center())
        self.qt.processEvents()

    def test_passive_hybrid_never_reads_clipboard_requests_models_or_learns(self):
        core, runtime, dots = self.core, self.runtime, self.dots
        with patch.multiple(core, get_clipboard_text=Mock(), aoi_post=Mock(), process_selection=Mock()):
            self.settle()
            self.assertTrue(dots.inline.isVisible() and dots.dock.isVisible())
            rect = dots.inline.geometry()
            self.assertFalse(rect.intersects(logical_box(self.sample.field, self.screen)))
            core._cursor_pos.return_value = (900, 900)
            self.tick(.1)
            self.assertEqual(dots.inline.geometry(), rect)
            runtime.dispatch(("chip_track", (self.sample.field, 42)))
            self.assertIsNone(runtime.capsule)
            self.click(dots.inline.button)
            capsule = runtime.capsule
            self.assertIsNone(QApplication.activeWindow())
            self.assertTrue(capsule.isVisible())
            self.assertFalse(dots.inline.isVisible() or dots.dock.isVisible())
            position = capsule.pos()
            dots.open(dots.dock, "dock")
            self.tick(.12)
            self.assertIs(runtime.capsule, capsule)
            self.assertEqual(capsule.pos(), position)
            core._cursor_pos.assert_not_called()
            core.get_clipboard_text.assert_not_called()
            core.process_selection.assert_not_called()
            core.aoi_post.assert_not_called()
            core._model_client.open_request.assert_not_called()

    def test_dwell_expiry_and_password_hide(self):
        self.settle()
        self.tick(.03, anchor=None)
        self.assertFalse(self.dots.inline.isVisible())
        self.tick(DWELL-.05)
        self.assertFalse(self.dots.inline.isVisible())
        self.tick(.06)
        self.assertTrue(self.dots.inline.isVisible())
        self.assertEqual(self.dots.inline.button.toolTip(), self.core.tr("dot_field"))
        self.dots.refresh(replace(self.sample, stamp=self.now-FRESH-.01))
        self.assertFalse(self.dots.inline.isVisible() or self.dots.dock.isVisible())
        self.tick(.1, safe=False)
        self.tick(.5)
        self.assertFalse(self.dots.inline.isVisible() or self.dots.dock.isVisible())
        self.tick(.1, safe=True, ime=True)
        self.tick(.5)
        self.assertFalse(self.dots.inline.isVisible() or self.dots.dock.isVisible())
        self.tick(.1, ime=False)
        self.tick(DWELL+.01)
        self.assertTrue(self.dots.dock.isVisible())

    def test_escape_outside_busy_and_settings(self):
        self.settle()
        dots, runtime = self.dots, self.runtime
        self.click(dots.dock.button)
        narrow = runtime.capsule.geometry()
        self.assertLess(narrow.right(), dots.dock.geometry().left())
        dots.dismiss_input({27}, QPoint())
        self.assertFalse(runtime.capsule.isVisible())
        self.tick(REARM-.01)
        self.assertFalse(dots.dock.isVisible())
        self.tick(.02)
        self.click(dots.dock.button)
        runtime.dispatch(("dot_outside_press", to_native(narrow.topLeft()-QPoint(2, 2), self.screen)))
        self.assertFalse(runtime.capsule.isVisible())
        self.tick(REARM+.1)
        self.click(dots.inline.button)
        self.click(runtime.capsule.segments["settings"])
        self.assertTrue(runtime.settings.isVisible())
        self.assertFalse(runtime.capsule.isVisible())
        self.tick(REARM+.1)
        self.assertFalse(dots.dock.isVisible())
        runtime.settings.close()
        self.tick()
        self.click(dots.dock.button)
        request = object()
        runtime.dispatch(("chip_busy", request, True))
        self.assertFalse(runtime.capsule.isVisible())
        self.tick(REARM+.1)
        self.assertFalse(dots.dock.isVisible())
        runtime.dispatch(("chip_busy", request, False))
        self.tick()
        self.assertTrue(dots.dock.isVisible())

    def test_modes_settings_and_no_stale_target(self):
        self.settle()
        self.runtime.show_settings()
        page = self.runtime.settings
        control = next(button for button in page.findChildren(QPushButton)
                       if button.text() == self.core.tr("trigger_docked"))
        self.click(control)
        self.assertEqual(self.core._cfg["trigger_mode"], "docked")
        self.assertTrue(self.core._cfg["chip_enabled"])
        page.close()
        self.tick(REARM+.1)
        self.settle()
        self.assertFalse(self.dots.inline.isVisible())
        self.assertTrue(self.dots.dock.isVisible())
        self.click(self.dots.dock.button)
        with patch.object(self.core, "process_selection") as selection:
            self.tick(.12, editor=(42, 8))
            self.assertFalse(self.runtime.capsule.isVisible())
            selection.assert_not_called()
        self.runtime.setting_changed("trigger_mode", "shortcut")
        self.settle()
        self.assertFalse(self.dots.inline.isVisible() or self.dots.dock.isVisible())

    def test_explicit_optimize_dispatches_once_on_saved_target(self):
        self.settle()
        worker = threading.Event()
        with patch.object(self.core, "_selection_target", return_value=(41, 42)), \
                patch.object(self.core, "process_selection", side_effect=lambda **_: worker.set()) as selection:
            self.click(self.dots.dock.button)
            self.click(self.runtime.capsule.segments["optimize"])
            self.assertTrue(worker.wait(.5))
            selection.assert_called_once()
            options = selection.call_args.kwargs
            self.assertTrue(options["select_field"])
            self.assertEqual(options["expected_target"], (41, 42))
            self.assertTrue(options["validate_editor"]())
            self.tick(.12, editor=(42, 8))
            self.assertFalse(options["validate_editor"]())
            self.assertFalse(self.runtime.capsule.isVisible())
            self.assertTrue(self.dots.reserved)

    def test_dot_replacement_refuses_same_native_window_with_changed_editor(self):
        core = self.core
        with patch.multiple(core, _selection_target=Mock(return_value=(41, 42)), tap_ctrl=Mock(),
                            _copy_current_selection=Mock(return_value="Original"), show_toast=Mock(),
                            _prepare_undo=Mock(), get_clipboard_text=Mock(return_value="Revised"),
                            _report_outcome=Mock()):
            # Simulate an editor transition between confirming selected text and pasting.
            core._apply_choice("Original", "Revised", (41, 42),
                               validate_editor=Mock(side_effect=[True, False]))
            core._copy_current_selection.assert_called_once_with((41, 42))
            core.tap_ctrl.assert_not_called()
            core.record_history.assert_not_called()
            core.set_clipboard_text.assert_called_once_with("Revised")
            # PO 2.4 baseline: the copy-only outcome goes through the replace-recovery outcome
            # contract ("Result copied" only when the clipboard check confirms it), not replace_copied.
            core._report_outcome.assert_called_once_with("copy_only", core._target_app((41, 42)), copied=True)
            core.show_toast.assert_not_called()

    def test_explicit_no_text_does_not_fall_back_to_clipboard(self):
        core = self.core
        for target in ((41, 42), (43, 44)):
            with self.subTest(target=target), patch.multiple(
                    core, _selection_target=Mock(return_value=target), get_clipboard_text=Mock(return_value="stale"),
                    _copy_current_selection=Mock(return_value=None), tap_ctrl=Mock(),
                    show_toast=Mock(), generate_candidates_streaming=Mock()):
                if target == (41, 42):
                    with patch.object(core.time, "sleep"):
                        core.process_selection(select_field=True, expected_target=(41, 42))
                else:
                    core.process_selection(select_field=True, expected_target=(41, 42))
                    core._copy_current_selection.assert_not_called()
                    core.tap_ctrl.assert_not_called()
                core.get_clipboard_text.assert_not_called()
                core.generate_candidates_streaming.assert_not_called()
                core.show_toast.assert_called_once_with(core.tr("dot_no_text"), "warn")


@unittest.skipUnless(QApplication, "Requires requirements-qt.txt")
class GeometryTests(unittest.TestCase):
    def test_negative_monitor_origin_geometry_at_all_requested_scales(self):
        area = QRect(-2000, -420, 920, 600)
        field = QRect(-1500, -340, 300, 120)
        caret = QRect(-1210, -237, 1, 15)
        for dpi in (1, 1.25, 1.5, 1.75, 2):
            with self.subTest(scale=dpi):
                screen = SimpleNamespace(geometry=lambda: area, devicePixelRatio=lambda: dpi)
                physical = (*to_native(caret.topLeft(), screen), *to_native(caret.bottomRight(), screen))
                self.assertEqual(logical_box(physical, screen), caret)
                inline, anchor = inline_rect(area, field, caret)
                self.assertTrue(area.contains(dock_rect(area)))
                self.assertTrue(area.contains(inline))
                self.assertEqual(anchor, "caret")
                self.assertFalse(inline.intersects(field))
                self.assertTrue(inline_rect(area, area, caret)[0].isEmpty())
                self.assertTrue(dock_rect(QRect(0, 0, 27, 29)).isEmpty())
