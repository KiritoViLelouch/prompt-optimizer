"""Capture the final design from the real Qt controller with isolated synthetic versions."""

from argparse import ArgumentParser
import json
from pathlib import Path

from PySide6.QtWidgets import QApplication

from ui_fixture import SAMPLE, UIFixture
from ui.qt.runtime import QtRuntime
from ui.qt.windows import to_native


def capture(directory):
    directory.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    fixture = UIFixture()
    core = fixture.app
    runtime = QtRuntime(core)
    screen = app.primaryScreen()
    area = screen.availableGeometry()
    anchor = to_native(area.center(), screen)
    core._cursor_pos.return_value = anchor
    records = {}

    def grab(widget, name):
        for _ in range(4):
            app.processEvents()
        image = widget.grab()
        if image.isNull() or not image.save(str(directory / f"{name}.png")):
            raise RuntimeError(f"Could not capture {name}")
        records[name] = {
            "logical_size": [widget.width(), widget.height()],
            "dpi_scale": image.devicePixelRatio(),
        }

    def picker(count, *, loading=False):
        if count > 1:
            # An explicit count turns off the onboarding single-card default.
            if not core.set_candidate_count(count):
                raise RuntimeError("Could not configure the fixture's candidate count")
        else:
            core.CANDIDATES = 1
        session = core.new_enhancement_session(draft)
        assert len(session.candidate_ids) == count
        runtime.open_picker(draft, anchor, object(), session=session)
        for index, key in enumerate(session.candidate_ids):
            initial = session.start_initial(key)
            if loading:
                session.progress(initial.ids, concise[:22])
            else:
                session.finish(initial.ids, concise if index == 0 else detailed)
            runtime.dispatch(("session_event", initial.ids, "streaming" if loading else "success"))
        return session, runtime.picker

    try:
        for language, (draft, concise, detailed) in SAMPLE.items():
            core.UI_LANGUAGE = language
            core._cfg.update(theme="dark", language=language, slot_models=["gpt-6-luna", "gemini-3.1-flash-lite"])
            core._cfg.pop("scenario", None)
            runtime.refresh_theme()
            runtime.show_onboarding()
            wizard = runtime.onboarding
            wizard.group.buttons()[0].click()
            grab(wizard, f"{language}-01-onboarding")
            wizard.start.click()
            grab(wizard, f"{language}-01-overlay-choice")
            wizard.mode_buttons["compact"].click()
            wizard.finish.click()
            app.processEvents()

            session, view = picker(1, loading=True)
            grab(view, f"{language}-02-loading")
            runtime.close_picker()
            session, view = picker(1)
            grab(view, f"{language}-02-compact-one")
            view.cards[0].adjust_action.trigger()
            view.feedback.setPlainText("更简洁，并保留审阅步骤。" if language == "zh-CN" else
                                       "Keep the review steps and make the wording more concise.")
            grab(view, f"{language}-02B-adjust")
            view.cards[0].full_action.trigger()
            key = session.candidate_ids[0]
            iteration = session.prepare(key, "refine", feedback=view.feedback.toPlainText(), depth="deep")
            pending = session.begin(iteration)
            session.finish(pending.ids, detailed)
            runtime.dispatch(("session_event", pending.ids, "success"))
            grab(view, f"{language}-03-refinement")
            retry = session.begin(session.prepare(key, "regenerate"))
            session.fail(retry.ids, "timeout")
            runtime.dispatch(("session_event", retry.ids, "timeout"))
            grab(view, f"{language}-03-failed-retry")
            runtime.close_picker()

            session, view = picker(2)
            grab(view, f"{language}-02-compact-multiple")
            view.set_mode("compare", 0)
            grab(view, f"{language}-03B-compare")
            runtime.close_picker()
            for page, file in (("providers", "04-providers"), ("models", "05-models")):
                runtime.settings_page = page
                runtime.show_settings(rebuild=True)
                grab(runtime.settings, f"{language}-{file}")
                runtime.settings.close()
            runtime.ensure_capsule()
            runtime.show_capsule((0, 0, 900, 700))
            runtime.capsule.hovered = None
            grab(runtime.capsule, f"{language}-06-capsule")
            runtime.hide_capsule()
        (directory / "render.json").write_text(json.dumps({
            "platform": app.platformName(), "screen": [area.width(), area.height()], "captures": records,
        }, indent=2) + "\n", encoding="utf-8")
    finally:
        for widget in app.topLevelWidgets():
            widget.close()
        fixture.close()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    capture(parser.parse_args().output)
