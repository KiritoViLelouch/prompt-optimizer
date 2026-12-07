"""Capture actual Qt widgets with fixed drafts and an isolated, offline profile."""

from argparse import ArgumentParser
import json
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QHelpEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolTip

from ui_fixture import SAMPLE, UIFixture
from ui.qt.runtime import QtRuntime
from ui.qt.windows import to_native


def capture(directory):
    directory.mkdir(parents=True, exist_ok=True)
    qt = QApplication([])
    fixture = UIFixture()
    core = fixture.app
    runtime = QtRuntime(core)
    core._ui_sink = runtime.incoming.emit
    records = {}

    def settle(widget, timeout=0.6):
        """Pump events until the widget is tall enough to hold a line of text.

        On Windows a freshly shown QToolTip reports a 0-height geometry and then grows in
        steps; one processEvents() pass (enough on Xvfb) yields a null or clipped grab.
        The tooltip can also be destroyed while waiting, so every probe is guarded.
        """
        from time import monotonic, sleep
        try:
            need = max(14, widget.fontMetrics().height())
        except RuntimeError:
            return False
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            qt.processEvents()
            try:
                if widget.width() > 0 and widget.height() >= need:
                    return True
            except RuntimeError:
                return False
            sleep(0.01)
        return False

    def grab(widget, name):
        qt.processEvents()
        image = widget.grab()
        if image.isNull() or not image.save(str(directory / f"{name}.png")):
            raise RuntimeError(f"Could not save {name}")
        records[name] = {
            "logical_px": [widget.width(), widget.height()],
            "image_px": [image.width(), image.height()],
            "device_pixel_ratio": image.devicePixelRatio(),
        }

    def picker(language, theme, count):
        draft, concise, detailed = SAMPLE[language]
        core._cfg.update(slot_models=["gpt-6-luna", "gemini-3.1-flash-lite"],
                         slot_verbosity=["简要", "详细"])
        core.CANDIDATES = count
        request = object()
        runtime.open_picker(draft if count <= 3 else (draft+" ")*9, (60, 60), request)
        panel = runtime.picker
        name = f"{language}-{theme}-picker-{count}"
        if count == 3 and theme == "dark":
            grab(panel, name + "-loading")
        for index in range(count):
            if index == 1:
                text, state = detailed*(7 if count == 6 else 1), "streaming"
            elif index == 2:
                text, state = "", "timeout"
            elif index == 4:
                text, state = "", "error"
            else:
                text, state = concise, "cached" if index else "success"
            core._ui_post(("picker_update", request, index, text, state))
        qt.processEvents()
        qt.processEvents()
        grab(panel, name)
        if count == 6 and theme == "dark":
            bar = panel.scroller.verticalScrollBar()
            bar.setValue(bar.maximum())
            grab(panel, name + "-error")
        runtime.close_picker()

    def capsule(language):
        runtime.ensure_capsule()
        runtime.show_capsule((100, 180, 630, 380))
        window = runtime.capsule
        window.hovered = None
        grab(window, f"{language}-capsule-idle")
        window.blockSignals(True)
        for name, control in window.segments.items():
            target = control.rect().center()
            event = QEnterEvent(QPointF(target), QPointF(control.mapTo(window, target)),
                                QPointF(control.mapToGlobal(target)))
            QCoreApplication.sendEvent(control, event)
            assert window.hovered == name, (language, name, window.hovered)
            grab(window, f"{language}-capsule-{name}-hover")
            QTest.mousePress(control, Qt.MouseButton.LeftButton, pos=target)
            assert control.isDown()
            grab(window, f"{language}-capsule-{name}-pressed")
            QTest.mouseRelease(control, Qt.MouseButton.LeftButton, pos=target)
            QCoreApplication.sendEvent(control, QEvent(QEvent.Type.Leave))
        window.blockSignals(False)
        control = window.segments["voice"]
        center = control.rect().center()
        event = QHelpEvent(QEvent.Type.ToolTip, center, control.mapToGlobal(center))
        QCoreApplication.sendEvent(control, event)
        tooltip = next((item for item in qt.topLevelWidgets()
                        if item.windowType() == Qt.WindowType.ToolTip and item.isVisible()), None)
        if tooltip:
            settle(tooltip)
            grab(tooltip, f"{language}-capsule-tooltip")
        QToolTip.hideText()
        window.hovered = None
        request = object()
        runtime.dispatch(("chip_busy", request, True))
        grab(window, f"{language}-capsule-optimizing")
        runtime.dispatch(("chip_busy", request, False))
        runtime.cool_capsule(True)
        grab(window, f"{language}-capsule-cooldown")
        runtime.hide_capsule()

    try:
        screen = qt.primaryScreen()
        area = screen.availableGeometry()
        core._cursor_pos.return_value = to_native(area.center(), screen)
        for language in SAMPLE:
            core.UI_LANGUAGE = language
            for theme in ("dark", "light"):
                core._cfg.update(theme=theme, language=language)
                runtime.refresh_theme()
                for count in (1, 3, 6):
                    picker(language, theme, count)
                core.CANDIDATES = 3
                for page in ("generation", "workflow", "appearance"):
                    runtime.settings_page = page
                    runtime.show_settings(rebuild=True)
                    grab(runtime.settings, f"{language}-{theme}-settings-{page}")
                runtime.settings.close()
            capsule(language)
        (directory / "render.json").write_text(json.dumps({
            "platform": qt.platformName(), "virtual_screen_logical_px": [area.width(), area.height()],
            "captures": records,
        }, indent=2) + "\n", encoding="utf-8")
    finally:
        for widget in qt.topLevelWidgets():
            widget.close()
        core._ui_sink = None
        fixture.close()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    capture(parser.parse_args().output)
