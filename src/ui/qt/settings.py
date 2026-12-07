"""Settings editor, operating on a controller snapshot and explicit actions."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout

from .components import CheckBox, Glyph, Heading, Overlay, RowButton, ScrollPanel, TextBlock, button, label, section
from .design import PROVIDERS
from .onboarding import scenario_cards


class ModelRow(RowButton):
    def __init__(self, model, caption, metric, selected, activate, colors, *, icon="diamond"):
        super().__init__()
        self.setAccessibleName(model)
        self.setCheckable(True)
        self.setChecked(selected)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        content = QHBoxLayout(self)
        content.setContentsMargins(10, 6, 10, 6)
        content.addWidget(Glyph(icon, colors["accent"], 19))
        stack = QVBoxLayout()
        stack.setSpacing(3)
        stack.addWidget(label(model, title=True, word_wrap=False))
        stack.addWidget(label(caption, "muted"))
        if metric:
            details = label(metric, "muted")
            details.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        content.addLayout(stack, 2)
        if metric:
            content.addWidget(details, 3)
        for child in self.findChildren(Glyph) + self.findChildren(QLabel):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clicked.connect(activate)


class Settings(Overlay):
    changed = Signal(str, object)

    def __init__(self, labels, colors, state, *, page="general", target=-1):
        super().__init__(colors, passive=False, ambient=True)
        self.labels, self.state = labels, state
        self.setWindowTitle(labels("settings"))
        self.page, self.target = page, target
        self.setMinimumWidth(330)
        body = QVBoxLayout(self)
        body.setContentsMargins(24, 20, 22, 22)
        body.setSpacing(11)
        heading = Heading("Prompt Optimizer 2.1", labels("settings"), labels, colors, self.close, compact=True)
        heading.moved.connect(lambda delta: self.move(self.pos() + delta.toPoint()))
        body.addWidget(heading)

        columns = QHBoxLayout()
        columns.setSpacing(12)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(7, 9, 7, 9)
        nav.setSpacing(5)
        for name, icon in (("general", "gear"), ("providers", "layers"), ("models", "diamond"),
                           ("refinement", "edit"), ("usage", "chart"), ("appearance", "circle"),
                           ("language", "globe")):
            title = self.labels("language_nav" if name == "language" else name)
            control = button(title, lambda checked=False, name=name: self.change("page", name), check=name == page)
            control.setProperty("role", "nav")
            control.setStyleSheet("padding-left:29px;")
            marker = Glyph(icon, colors["accent"], 16, control)
            marker.move(9, 7)
            marker.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            nav.addWidget(control)
        nav.addStretch()
        sidebar.setFixedWidth(145)
        columns.addWidget(sidebar, 0)
        self.scroller = ScrollPanel()
        self.provider_columns = None
        columns.addWidget(self.scroller, 1)
        body.addLayout(columns, 1)
        self.model_groups = set(state.model_groups)
        pages = {
            "general": self.general, "providers": self.providers, "models": self.models,
            "refinement": self.generation, "usage": self.usage, "appearance": self.appearance,
            "language": self.language,
        }
        pages[page]()
        self.scroller.content.addStretch()

    def general(self):
        scenarios = self.group("scenario")
        scenario_cards(scenarios, self.labels, self.colors, self.state.scenario,
                       lambda value: self.change("scenario", value))
        self.workflow()

    def banner(self, title, description, icon):
        panel, layout = section()
        panel.setProperty("highlight", True)
        row = QHBoxLayout()
        row.addWidget(Glyph(icon, self.colors["accent"], 30))
        column = QVBoxLayout()
        column.addWidget(label(self.labels(title), title=True))
        column.addWidget(label(self.labels(description), "muted"))
        row.addLayout(column, 1)
        layout.addLayout(row)
        self.scroller.content.addWidget(panel)

    def providers(self):
        self.banner("providers", "providers_note", "layers")
        columns = self.provider_columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        columns.setSpacing(10)
        listing, options = section(self.labels("provider_list"))
        listing.setMinimumWidth(172)
        columns.addWidget(listing, 2)
        provider = self.state.provider
        for key, name in PROVIDERS.items():
            status = self.state.provider_status[key]
            metric = self.labels({"stored": "key_configured", "legacy": "key_configured",
                             "missing": "key_missing"}.get(status, status))
            option = ModelRow(name, metric, "", provider == key,
                              lambda checked=False, key=key: self.change("provider", key), self.colors,
                              icon=self.provider_icon(key))
            options.addWidget(option)
        options.addStretch()
        panel, details = section()
        panel.setProperty("highlight", True)
        heading = QHBoxLayout()
        heading.addWidget(Glyph(self.provider_icon(provider), self.colors["accent"], 29))
        names = QVBoxLayout()
        names.addWidget(label(PROVIDERS[provider], title=True))
        self.provider_status = label(self.labels(self.state.provider_status[provider]), "muted")
        names.addWidget(self.provider_status)
        heading.addLayout(names, 1)
        details.addLayout(heading)
        details.addWidget(label(self.labels("api_key"), title=True))
        key_row = QHBoxLayout()
        self.key_entry = QLineEdit()
        self.key_entry.setAccessibleName(self.labels("api_key"))
        self.key_entry.setEchoMode(QLineEdit.EchoMode.Password)
        key_row.addWidget(self.key_entry, 1)
        toggle = button(self.labels("show_key"), lambda: self.toggle_key(toggle))
        toggle.setProperty("compact", True)
        key_row.addWidget(toggle)
        details.addLayout(key_row)
        self.test_key = button(self.labels("test_connection"), lambda: self.change("test_key", self.key_entry.text()))
        self.test_key.setEnabled(not self.state.provider_testing)
        self.key_entry.textEdited.connect(lambda: self.provider_status.setText(
            self.labels(self.state.provider_status[provider])
        ))
        save = button(self.labels("save_key"), lambda: self.change("save_key", self.key_entry.text()), primary=True)
        row = QHBoxLayout()
        row.addWidget(self.test_key, 1)
        row.addWidget(save, 1)
        details.addLayout(row)
        change = button(self.labels("change_key"), self.key_entry.setFocus)
        remove = button(self.labels("delete_key"), lambda: self.change("delete_key", None))
        remove.setProperty("role", "danger")
        row = QHBoxLayout()
        row.addWidget(change)
        row.addWidget(remove)
        details.addLayout(row)
        details.addWidget(label(self.labels("storage_note"), "muted"))
        details.addStretch()
        columns.addWidget(panel, 5)
        self.scroller.content.addLayout(columns)

    @staticmethod
    def provider_icon(provider):
        return {"opencode": "loop", "gemini": "diamond"}.get(provider, provider)

    def toggle_key(self, control):
        hidden = self.key_entry.echoMode() == QLineEdit.EchoMode.Password
        self.key_entry.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)
        control.setText(self.labels("hide_key" if hidden else "show_key"))

    def models(self):
        self.banner("models", "models_note", "diamond")
        t, state = self.labels, self.state
        assignments = self.group("assign_to")
        targets = [(-1, t("global"))] + [(i, str(i+1)) for i in range(state.count)]
        self.choices(assignments, "target", targets, self.target)
        if self.target >= 0:
            assignments.addWidget(button(t("inherit"), lambda: self.change("model", ""), check=not state.model))
        for key, provider in PROVIDERS.items():
            panel, rows = section()
            self.scroller.content.addWidget(panel)
            header = button(provider, lambda checked, k=key: self.change("model_group", (k, checked)),
                            check=key in self.model_groups)
            rows.addWidget(header)
            if key not in self.model_groups:
                continue
            models = [item for item in state.models if item[0].partition(":")[0] == key]
            if not models:
                rows.addWidget(label(self.labels("unverified"), "muted"))
            for identity, title, stats in models:
                verified = stats if isinstance(stats, dict) and stats.get("ok") else {}
                speed = verified.get("total_sec")
                quality = verified.get("quality_score")
                metric = self.labels("metrics", speed=f"{speed:g} s" if isinstance(speed, (int, float)) else self.labels("untested"),
                                cost=self.labels("unverified"),
                                quality=str(quality) if isinstance(quality, (int, float)) else self.labels("unverified"))
                status = {"stored": "key_configured", "legacy": "key_configured",
                          "missing": "key_missing"}.get(state.provider_status[key], state.provider_status[key])
                caption = f"{self.labels('lightweight')} · {self.labels('admitted')} · {self.labels(status)}"
                rows.addWidget(ModelRow(title, caption, metric, identity == state.model,
                                        lambda checked=False, model=identity: self.change("model", model),
                                        self.colors))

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

        models = self.group("detail")
        self.describe(models, "assign_to")
        targets = [(-1, t("global"))] + [(i, str(i+1)) for i in range(state.count)]
        self.choices(models, "target", targets, self.target)
        self.choices(models, "detail", state.detail_options, state.detail)

        summary = self.group("candidates", count=state.count)
        for index, model, detail in state.resolved:
            summary.addWidget(TextBlock(f"{t('candidate', number=index+1)}   ·   {model}   ·   {detail}",
                                        self.colors, points=9))
        for note in state.duplicates:
            summary.addWidget(label(note, "warning"))
        if state.duplicates:
            summary.addWidget(button(t("diversify"), lambda: self.change("diversify")), 0, Qt.AlignmentFlag.AlignLeft)

    def usage(self):
        t, state = self.labels, self.state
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

    def language(self):
        t, s = self.labels, self.state
        languages = self.group("language")
        self.describe(languages, "language_note")
        self.choices(languages, "language", [("en", t("english")), ("zh-CN", t("chinese")),
                                            ("system", t("system"))], s.language)
    def appearance(self):
        t, s = self.labels, self.state
        theme = self.group("theme")
        self.choices(theme, "theme", [(value, t(value)) for value in ("dark", "light")], s.theme)

    def resizeEvent(self, event):
        if self.provider_columns:
            direction = (QBoxLayout.Direction.TopToBottom if self.width() < 680 else
                         QBoxLayout.Direction.LeftToRight)
            self.provider_columns.setDirection(direction)
        super().resizeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)
