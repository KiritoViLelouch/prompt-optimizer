"""Capture the real Qt 2.2 views with synthetic texts and an inert editor."""

from argparse import ArgumentParser
import json
from pathlib import Path

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

from ui_fixture import UIFixture
from ui.qt.preferences22 import FeatureDialog, ProfilesDialog, RememberStyleDialog, StyleDialog
from ui.qt.runtime import QtRuntime
from undo_replacement import EditorState, Replacement


def capture(directory):
    directory.mkdir(parents=True, exist_ok=True)
    qt = QApplication([])
    qt.setQuitOnLastWindowClosed(False)
    captures = {}

    def grab(view, name):
        for _ in range(3):
            qt.processEvents()
        image = view.grab()
        if image.isNull() or not image.save(str(directory / f"{name}.png")):
            raise ValueError(name)
        captures[name] = {"size": [image.width(), image.height()], "dpr": image.devicePixelRatio()}

    def grab_dialog(kind, name, launch):
        def read():
            modal = next((view for view in qt.topLevelWidgets()
                          if isinstance(view, kind) and view.isVisible()), None)
            if modal:
                if isinstance(modal, ProfilesDialog):
                    modal.entries.setCurrentIndex(1)
                grab(modal, name)
                modal.reject()
            else:
                for view in qt.topLevelWidgets():
                    if isinstance(view, FeatureDialog) and view.isVisible():
                        view.reject()
        QTimer.singleShot(0, read)
        launch()
        if name not in captures:
            raise RuntimeError(f"Dialog did not render: {name}")

    for lang in ("en", "zh-CN"):
        fixture = UIFixture(config={"scenario": "development", "language": lang,
                                    "theme": "dark", "candidates": 1})
        core = fixture.app
        ctl = QtRuntime(core)
        core._ui_sink = ctl.incoming.emit
        zh = lang == "zh-CN"
        draft = ("必须返回 JSON。不得修改 config.json。" if zh else
                 "Return JSON. Do not modify config.json.")
        wrong = ("返回 YAML，并修改 config.json。" if zh else "Return YAML and modify config.json.")
        preference = "先给结论，再列步骤。" if zh else "Lead with the conclusion, then list the steps."
        try:
            session = core.new_enhancement_session(draft)
            pending = session.start_initial(session.candidate_ids[0])
            ctl.open_picker(draft, (470, 280), object(), session=session)
            session.finish(pending.ids, wrong)
            ctl.dispatch(("session_event", pending.ids, "success"))
            picker = ctl.picker
            grab(picker, f"{lang}-intent-notice")
            grab_dialog(FeatureDialog, f"{lang}-intent-evidence", picker.cards[0].intent_notice.click)

            dialog = RememberStyleDialog(picker, picker.labels, ctl.colors, core.style_preferences)
            dialog.preference.setText(preference)
            dialog.show()
            grab(dialog, f"{lang}-style-confirm")
            dialog.reject()
            ctl.close_picker()

            plan = Replacement.prepare(EditorState((1, 2), "original", (0, 8)), "original", "result")
            token = core.undo_state.confirm((1, 2), plan, EditorState((1, 2), "result", (6, 6)))
            ctl.dispatch(("undo_offer", token))
            grab(ctl.toast, f"{lang}-undo-toast")
            ctl.show_undo_notice(token, copy_only=True)
            grab(ctl.toast, f"{lang}-undo-copy-fallback")
            ctl.toast.close()

            name = "客户端项目" if zh else "Client project"
            profile = core.prompt_profiles.save(name, "发布工作流" if zh else "Release workflow",
                                               "保留版本号并输出 Markdown。" if zh else "Keep version numbers and output Markdown.", True)
            core.prompt_profiles.select(profile.id)
            core.style_preferences.remember(preference)
            ctl.show_settings()
            buttons = ctl.settings.findChildren(QPushButton)
            prefs = next(button for button in buttons if button.text() == core.tr("prompt_profiles"))
            ctl.settings.scroller.ensureWidgetVisible(prefs)
            grab(ctl.settings, f"{lang}-settings-entry")
            grab_dialog(ProfilesDialog, f"{lang}-profiles", prefs.click)
            style = next(button for button in buttons if button.text() == core.tr("personal_style"))
            grab_dialog(StyleDialog, f"{lang}-style-manage", style.click)
        finally:
            core._ui_sink = None
            for widget in qt.topLevelWidgets():
                widget.close()
                widget.deleteLater()
            qt.processEvents()
            fixture.close()

    (directory / "render.json").write_text(json.dumps({
        "platform": qt.platformName(), "data": "offline synthetic fixtures",
        "undo": "real Qt notification with synthetic editor snapshots. Windows native NOT RUN",
        "captures": captures,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    capture(parser.parse_args().directory)
