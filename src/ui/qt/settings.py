"""Settings editor, operating on a controller snapshot and explicit actions."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout

from .components import CheckBox, Heading, Overlay, ScrollPanel, TextBlock, button, label, section


class ModelRow(QPushButton):
    def __init__(self, model, metric, selected, activate):
        super().__init__()
        self.setAccessibleName(model)
        self.setCheckable(True)
        self.setChecked(selected)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        content = QHBoxLayout(self)
        content.setContentsMargins(10, 6, 10, 6)
        for text, tone, stretch in ((model, None, 1), (metric, "muted", 0)):
            child = label(text, tone)
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            if tone:
                child.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            content.addWidget(child, stretch)
        self.clicked.connect(activate)


class Settings(Overlay):
    changed = Signal(str, object)

    def __init__(self, labels, colors, state, *, page="generation", target=-1):
        super().__init__(colors, passive=False)
        self.labels, self.state = labels, state
        self.setWindowTitle(labels("settings"))
        self.page, self.target = page, target
        self.setMinimumWidth(330)
        body = QVBoxLayout(self)
        body.setContentsMargins(24, 20, 22, 22)
        body.setSpacing(11)
        heading = Heading(labels("settings"), labels("settings_subtitle"), labels, colors, self.close)
        heading.moved.connect(lambda delta: self.move(self.pos() + delta.toPoint()))
        body.addWidget(heading)

        nav = QHBoxLayout()
        for name in ("generation", "workflow", "appearance"):
            nav.addWidget(button(labels(name), lambda checked=False, name=name: self.change("page", name),
                                 check=name == page))
        nav.addStretch()
        body.addLayout(nav)
        self.scroller = ScrollPanel()
        body.addWidget(self.scroller, 1)
        if page == "generation":
            self.generation()
        elif page == "workflow":
            self.workflow()
        else:
            self.appearance()
        self.scroller.content.addStretch()

    def change(self, name, value=None):
        self.changed.emit(name, value)

    def group(self, key, **values):
        panel, layout = section(self.labels(key, **values))
        self.scroller.content.addWidget(panel)
        return layout

    def describe(self, layout, key):
        layout.addWidget(TextBlock(self.labels(key), self.colors, muted=True, points=9))

    def choices(self, layout, name, options, selected, *, enabled=True):
        row = QHBoxLayout()
        row.setSpacing(5)
        for value, title in options:
            control = button(title, lambda checked=False, value=value: self.change(name, value), check=value == selected)
            control.setEnabled(enabled)
            if name in ("count", "target"):
                control.setProperty("compact", True)
            row.addWidget(control)
        row.addStretch()
        layout.addLayout(row)

    def switch(self, layout, name, title, value, *, enabled=True):
        control = CheckBox(self.labels(title), self.colors)
        control.setChecked(value)
        control.setEnabled(enabled)
        control.toggled.connect(lambda value: self.change(name, value))
        layout.addWidget(control)

    def generation(self):
        t, state = self.labels, self.state
        general = self.group("candidate_count")
        self.choices(general, "count", [(i, str(i)) for i in range(1, 7)], state.count, enabled=not state.locked)
        self.switch(general, "locked", "same_model", state.locked)
        self.describe(general, "same_model_hint")

        models = self.group("models")
        self.describe(models, "assign_to")
        targets = [(-1, t("global"))]+[(i, str(i+1)) for i in range(state.count)]
        self.choices(models, "target", targets, self.target)
        self.describe(models, "detail")
        self.choices(models, "detail", state.detail_options, state.detail)
        for model, title, metric in state.models:
            models.addWidget(ModelRow(title, metric, model == state.model,
                                     lambda checked=False, model=model: self.change("model", model)))

        summary = self.group("candidates", count=state.count)
        for index, model, detail in state.resolved:
            summary.addWidget(TextBlock(f"{t('candidate', number=index+1)}   ·   {model}   ·   {detail}",
                                        self.colors, points=9))
        for note in state.duplicates:
            summary.addWidget(label(note, "warning"))
        if state.duplicates:
            summary.addWidget(button(t("diversify"), lambda: self.change("diversify")), 0, Qt.AlignmentFlag.AlignLeft)

        bench = self.group("benchmark")
        self.describe(bench, "benchmark_note")
        trigger = button(t("benchmark_busy" if state.bench_running else "benchmark"),
                         lambda: self.change("benchmark"), primary=True)
        trigger.setEnabled(not state.bench_running)
        bench.addWidget(trigger, 0, Qt.AlignmentFlag.AlignLeft)

    def workflow(self):
        t, s = self.labels, self.state
        shortcuts = self.group("shortcuts")
        for key in ("shortcut_optimize", "shortcut_settings", "shortcut_predict"):
            shortcuts.addWidget(label(t(key)))
        self.describe(shortcuts, "side_button")
        self.choices(shortcuts, "mouse_side_button", [("xbutton2", t("mouse_forward")),
                                                       ("xbutton1", t("mouse_back")), ("off", t("off"))],
                     s.mouse_side_button)
        self.switch(shortcuts, "swallow_side_button", "consume_side", s.swallow_side_button)
        self.describe(shortcuts, "restart_shortcuts")

        capsule = self.group("capsule")
        self.describe(capsule, "capsule_hint")
        self.switch(capsule, "chip_enabled", "capsule", s.chip_requested, enabled=s.uia)
        self.switch(capsule, "chip_hover_only", "hover_only", s.chip_hover_only, enabled=s.uia)
        self.describe(capsule, "voice_unavailable")
        prediction = self.group("prediction")
        self.describe(prediction, "prediction_hint")
        self.switch(prediction, "prediction", "prediction", s.prediction)

    def appearance(self):
        t, s = self.labels, self.state
        languages = self.group("language")
        self.describe(languages, "language_note")
        self.choices(languages, "language", [("en", t("english")), ("zh-CN", t("chinese")),
                                            ("system", t("system"))], s.language)
        theme = self.group("theme")
        self.choices(theme, "theme", [(value, t(value)) for value in ("dark", "light")], s.theme)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)
