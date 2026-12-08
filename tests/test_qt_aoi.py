"""Exercise the real Settings entry and bilingual Memory Center controls."""

import os
import time
import unittest

from ui_fixture import UIFixture

try:
    from PySide6.QtCore import QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
except ImportError:
    QApplication = None

if QApplication:
    from ui.qt.memory import MemoryCenter
    from ui.qt.runtime import QtRuntime


@unittest.skipUnless(QApplication, "Requires Qt")
class QtMemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name != "nt" and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setQuitOnLastWindowClosed(False)

    def wait_for(self,predicate):
        for _ in range(120):
            if predicate():
                return True
            time.sleep(.006)
            self.qt.processEvents()
            QTest.qWait(5)
        return False

    def test_settings_launch_save_and_pause_permissions_without_provider(self):
        for lang in ("en","zh-CN"):
            with self.subTest(lang=lang):
                fixture=UIFixture(config={"language":lang,"scenario":"development"})
                core=fixture.app
                runtime=QtRuntime(core)
                failures=[]
                runtime.show_settings()
                entry=next(button for button in runtime.settings.findChildren(QPushButton)
                           if button.text()==core.tr("aoi_title"))
                def interact():
                    center=next((w for w in self.qt.topLevelWidgets()
                                 if isinstance(w,MemoryCenter) and w.isVisible()),None)
                    if not center:
                        failures.append(AssertionError("Memory Center did not open"))
                        return
                    try:
                        self.assertTrue(self.wait_for(lambda:not center.busy))
                        self.assertFalse(core.aoi_store.path.exists())
                        self.assertEqual(center.windowTitle(),core.tr("aoi_title"))
                        self.assertEqual(center.tabs.count(),4)
                        self.assertFalse(center.flags["enabled"].isChecked())
                        center.flags["enabled"].click()
                        center.flags["apply"].click()
                        action=next(button for button in center.findChildren(QPushButton)
                                    if button.text()==core.tr("aoi_save_controls"))
                        action.click()
                        self.assertTrue(self.wait_for(lambda:not center.busy))
                        self.assertTrue(core.aoi_store.policy()["enabled"])
                        self.assertTrue(core.aoi_store.policy()["apply"])
                        center.flags["learn"].click()
                        action.click()
                        self.assertTrue(self.wait_for(lambda:not center.busy))
                        self.assertFalse(core.aoi_store.policy()["learn"])
                        self.assertTrue(core.aoi_store.policy()["apply"])
                        core._model_client.open_request.assert_not_called()
                    except BaseException as exc:
                        failures.append(exc)
                    finally:
                        center.reject()
                QTimer.singleShot(0,interact)
                try:
                    entry.click()
                    if failures:
                        raise failures[0]
                finally:
                    core.aoi_memory.stop()
                    for widget in self.qt.topLevelWidgets():
                        widget.close()
                        widget.deleteLater()
                    self.qt.processEvents()
                    fixture.close()
