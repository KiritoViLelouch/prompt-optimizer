"""Capture the real Qt 2.2 views with synthetic texts and an inert editor."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

from ui_fixture import UIFixture
from ui.qt.preferences22 import FeatureDialog, ProfilesDialog, RememberStyleDialog, StyleDialog
from ui.qt.runtime import QtRuntime
from undo_replacement import EditorState, Replacement


REPLACE_RECOVERY = {
    "en": {"app": "Notepad", "draft": "write a weekly status update for the team with blockers and next steps",
           "result": "Write a weekly status update for the team. List blockers first, then next steps with owners.",
           "fresh": "weekly status update for the team"},
    "zh-CN": {"app": "记事本", "draft": "给团队写一份周报，包含受阻事项和下一步",
              "result": "为团队撰写一份周报：先列出受阻事项，再写出下一步计划及负责人。",
              "fresh": "给团队写一份周报，包含受阻事项和下一步"},
}


def capture_replace_recovery(qt, grab, lang, theme):
    """2.2 P1/P2 states: gate, target row, outcome toasts, reopened picker and the capsule menu."""
    sample = REPLACE_RECOVERY[lang]
    fixture = UIFixture(config={"scenario": "development", "language": lang, "theme": theme, "candidates": 1})
    core = fixture.app
    ctl = QtRuntime(core)
    core._ui_sink = ctl.incoming.emit
    target, prefix = (101, 102), f"{lang}-{theme}"
    core._captured_apps[target] = sample["app"]
    try:
        ctl.show_gate(sample["draft"], (470, 280), object(), target)
        grab(ctl.gate, f"{prefix}-p1-gate")
        ctl.close_gate()

        session = core.new_enhancement_session(sample["draft"])
        pending = session.start_initial(session.candidate_ids[0])
        ctl.open_picker(sample["draft"], (470, 280), object(), target=target, session=session)
        session.finish(pending.ids, sample["result"])
        ctl.dispatch(("session_event", pending.ids, "success"))
        picker = ctl.picker
        grab(picker, f"{prefix}-p1-target-row")
        picker.set_mode("full")
        grab(picker, f"{prefix}-p1-target-row-expanded")
        picker.set_mode("compact")
        more = picker.cards[0].menu  # Reference skin for the capsule menu.
        more.popup(picker.mapToGlobal(picker.rect().center()))
        grab(more, f"{prefix}-p2-picker-more-menu-reference")
        more.close()
        ctl.close_picker()  # Kept for Reopen, so the failure toasts carry the action.

        plan = Replacement.prepare(EditorState((1, 2), "original", (0, 8)), "original", "result")
        token = core.undo_state.confirm((1, 2), plan, EditorState((1, 2), "result", (6, 6)))
        for name, event in (("verified", ("verified", token, False)), ("unconfirmed", ("unconfirmed", None, False)),
                            ("not-replaced", ("not_replaced", None, False)),
                            ("not-replaced-copied", ("not_replaced", None, True)),
                            ("copy-only", ("copy_only", None, True)), ("copy-only-not-copied", ("copy_only", None, False)),
                            ("paste-error", ("paste_error", None, False)),
                            ("paste-error-copied", ("paste_error", None, True))):
            kind, value, copied = event
            ctl.dispatch(("replace_outcome", kind, sample["app"], value, copied))
            grab(ctl.toast, f"{prefix}-p1-outcome-{name}")
        core.undo_state.clear()
        ctl.toast.close()

        ctl.reopen_last()
        grab(picker, f"{prefix}-p2-reopened-no-target")
        picker.set_mode("full")
        grab(picker, f"{prefix}-p2-expanded-no-target")
        picker.set_mode("compact")
        ctl.finish_fresh_selection(picker, None, None, sample["app"])
        grab(picker, f"{prefix}-p2-use-selection-failed")
        ctl.finish_fresh_selection(picker, target, sample["fresh"], sample["app"])
        grab(picker, f"{prefix}-p2-fresh-target")
        ctl.close_picker()

        ctl.ensure_capsule()
        ctl.show_capsule((80, 120, 650, 450))
        ctl.show_capsule_menu()
        grab(ctl.capsule, f"{prefix}-p2-capsule")
        grab(ctl.capsule_menu, f"{prefix}-p2-capsule-menu")
        ctl.capsule_menu.close()
    finally:
        ctl.clear_last_result()
        core._ui_sink = None
        for widget in qt.topLevelWidgets():
            widget.close()
            widget.deleteLater()
        qt.processEvents()
        fixture.close()


def capture(directory):
    directory.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM", "").startswith("offscreen"):
        # The offscreen platform has no system font database on Windows.
        os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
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

    for lang in ("en", "zh-CN"):
        for theme in ("light", "dark"):
            capture_replace_recovery(qt, grab, lang, theme)

    (directory / "render.json").write_text(json.dumps({
        "platform": qt.platformName(), "data": "offline synthetic fixtures",
        "undo": "real Qt notification with synthetic editor snapshots. Windows native NOT RUN",
        "replace_recovery": "real Qt views with synthetic targets; app names are fixture values. Windows native NOT RUN",
        "scale": os.environ.get("QT_SCALE_FACTOR", "1"),
        "captures": captures,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    capture(parser.parse_args().directory)
