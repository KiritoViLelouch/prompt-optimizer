"""Capture real Qt Dot-first widgets using synthetic editor coordinates."""

import json
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget

from dot_trigger import Context
from ui.qt.runtime import QtRuntime
from ui.qt.windows import to_native
from ui_fixture import SAMPLE, UIFixture


def capture(directory: Path, *, sha: str, dirty: bool):
    directory.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    fixture = UIFixture(config={"scenario": "writing", "overlay_mode": "adjust", "candidates": 3})
    print(f"Synthetic capture state {fixture.profile.name}", flush=True)
    core = fixture.app
    core.user32.GetForegroundWindow.return_value = 41
    core.protect_native_window = lambda _window: None
    runtime = QtRuntime(core)
    dots = runtime.dots
    screen = app.primaryScreen()
    area = screen.availableGeometry()
    editor_rect = QRect(area.left()+60, area.top()+52, min(530, area.width()-158), min(240, area.height()-105))
    field = editor_rect.adjusted(26, 52, -26, -34)
    caret = QRect(field.right()-17, field.bottom()-25, 1, 17)
    records = {}
    now = 10.0
    dots.clock = lambda: now

    def physical(rect):
        return (*to_native(rect.topLeft(), screen), *to_native(rect.bottomRight(), screen))

    def tick():
        dots.refresh(Context(41, now, True, (41, 42), physical(editor_rect), physical(field),
                             physical(caret), (41, 42)))
        app.processEvents()

    def show_entries():
        nonlocal now
        now += .8
        tick()
        now += .4
        tick()
        assert dots.dock.isVisible() and dots.inline.isVisible()

    def save(pixmap, name):
        if pixmap.isNull() or not pixmap.save(str(directory / f"{name}.png")):
            raise RuntimeError(f"Could not capture {name}")
        records[name] = {"pixels": [pixmap.width(), pixmap.height()], "scale": pixmap.devicePixelRatio()}

    def grab(widget, name):
        app.processEvents()
        save(widget.grab(), name)

    def click(widget):
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=widget.rect().center())
        app.processEvents()

    editor = QPlainTextEdit()
    editor.setGeometry(field)
    editor.setReadOnly(True)
    editor.show()

    def composed(name):
        # Composite actual widget buffers to preserve alpha even on a headless desktop.
        # This shows the placement against a Qt fixture, not a native desktop capture.
        scale = screen.devicePixelRatio()
        image = QImage(round(area.width()*scale), round(area.height()*scale), QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(scale)
        image.fill(QColor("#303b57"))
        painter = QPainter(image)
        try:
            for widget in (editor, dots.inline, dots.dock, runtime.capsule):
                if widget and widget.isVisible():
                    painter.drawPixmap(widget.pos() - area.topLeft(), widget.grab())
        finally:
            painter.end()
        save(image, name)

    try:
        for language, (draft, _, _) in SAMPLE.items():
            core.UI_LANGUAGE = language
            core._cfg.update(language=language, theme="dark")
            runtime.refresh_theme()
            if runtime.settings:
                runtime.settings.relabel(core.tr, runtime.colors)
            editor.setPlainText(draft)
            show_entries()
            grab(dots.inline, f"{language}-inline-dot")
            grab(dots.dock, f"{language}-docked-dot")
            composed(f"{language}-hybrid")
            for name in ("inline", "dock"):
                click(getattr(dots, name).button)
                assert runtime.capsule.isVisible() and not dots.dock.isVisible() and not dots.inline.isVisible()
                runtime.capsule.hovered = None
                grab(runtime.capsule, f"{language}-{name}-expanded")
                composed(f"{language}-{name}-position")
                dots.close()
                show_entries()
            click(dots.dock.button)
            click(runtime.capsule.segments["settings"])
            panel = runtime.settings.scroller
            trigger = next(widget for widget in panel.findChildren(QWidget) if widget.property("triggerControls"))
            panel.verticalScrollBar().setValue(trigger.y()-12)
            grab(runtime.settings, f"{language}-trigger-settings")
            runtime.settings.close()

        core._cfg["theme"] = "light"
        runtime.refresh_theme()
        show_entries()
        grab(dots.inline, "light-inline-dot")
        composed("light-hybrid")
        (directory / "render.json").write_text(json.dumps({
            "head": sha, "dirty": dirty, "qt_platform": app.platformName(),
            "editor": "Synthetic context. Positions are composed from real Qt widget buffers.",
            "work_area_dip": [area.width(), area.height()], "captures": records,
        }, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    finally:
        for widget in app.topLevelWidgets():
            widget.close()
        fixture.close()
