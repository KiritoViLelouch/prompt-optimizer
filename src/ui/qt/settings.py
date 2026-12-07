"""Settings keeps its window and page controls while the controller supplies current state."""

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QBoxLayout, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .components import (
    CheckBox, Glyph, Heading, Overlay, ProviderGlyph, RowButton, ScrollPanel,
    SurfacePanel, TextBlock, button, button_icon, label, section,
)
from .design import PROVIDERS, SCENARIO_CARDS
from .onboarding import scenario_cards
from .theme import application_palette, stylesheet, typography


PAGES = (
    ("general", "gear"), ("providers", "layers"), ("models", "cube"),
    ("refinement", "edit"), ("usage", "chart"), ("appearance", "circle"), ("language", "globe"),
)


def text_if_changed(widget, value):
    if widget.text() != value:
        widget.setText(value)


class Choices(QWidget):
    """Keep the buttons when only the selected option or enabled state changes."""

    def __init__(self, activate, *, compact=False):
        super().__init__()
        self.activate, self.compact = activate, compact
        self.options = ()
        self.buttons = {}
        self.group = QButtonGroup(self)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(5)
        self.row.addStretch()

    def update_choices(self, options, selected, enabled):
        options = tuple(options)
        if options != self.options:
            for control in self.buttons.values():
                self.group.removeButton(control)
                self.row.removeWidget(control)
                control.hide()
                control.deleteLater()
            self.options = options
            self.buttons = {}
            for value, title in options:
                control = button(title, lambda _checked, key=value: self.activate(key), check=False)
                if self.compact:
                    control.setProperty("compact", True)
                self.group.addButton(control)
                self.row.insertWidget(self.row.count() - 1, control)
                self.buttons[value] = control
        if selected in self.buttons:
            self.buttons[selected].setChecked(True)
        elif self.group.checkedButton() is not None:
            self.group.setExclusive(False)
            self.group.checkedButton().setChecked(False)
            self.group.setExclusive(True)
        for control in self.buttons.values():
            control.setEnabled(enabled)


class ModelRow(RowButton):
    def __init__(self, model, activate, colors, *, icon="diamond", provider=None):
        super().__init__()
        self.setAccessibleName(model)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("role", "provider_row" if provider else "model_row")
        content = QHBoxLayout(self)
        content.setContentsMargins(10, 9 if provider else 2, 8, 9 if provider else 2)
        content.setSpacing(9)
        self.mark = ProviderGlyph(provider, colors, 21) if provider else Glyph(icon, colors["accent"], 20)
        content.addWidget(self.mark)
        stack = QVBoxLayout()
        stack.setSpacing(0)
        title = label(model, title=True, word_wrap=False)
        title_font = typography(colors, 10 if provider else 9)
        title_font.setBold(True)
        title.setFont(title_font)
        stack.addWidget(title)
        self.caption = label("", "muted", word_wrap=False)
        self.caption.setFont(typography(colors, 8))
        stack.addWidget(self.caption)
        content.addLayout(stack, 1)
        self.metric_label = label("", "muted", word_wrap=False)
        self.metric_label.setFont(typography(colors, 8))
        self.metric_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        content.addWidget(self.metric_label)
        if provider:
            content.addWidget(Glyph("right", colors["muted"], 13))
        for child in (self.findChildren(Glyph) + self.findChildren(QLabel)):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clicked.connect(activate)

    def nextCheckState(self):
        # Selection is applied from the controller after the action.
        pass

    def update_row(self, caption, metric, selected, *, active=None):
        text_if_changed(self.caption, caption)
        text_if_changed(self.metric_label, metric)
        self.metric_label.setVisible(bool(metric))
        self.setChecked(selected)
        if active is not None:
            self.mark.set_active(active)


class Settings(Overlay):
    changed = Signal(str, object)

    def __init__(self, labels, colors, state, *, page="general", target=-1):
        super().__init__(colors, passive=False, ambient=True)
        self.labels, self.state = labels, state
        self.setWindowTitle(labels("settings"))
        self.page, self.target = None, target
        self.panels, self.updaters, self.nav_buttons = {}, {}, {}
        self.provider_columns = None
        self.provider_revision = 0
        self.setMinimumWidth(340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(21, 14, 21, 20)
        layout.setSpacing(9)
        self.heading = Heading("Prompt Optimizer 2.1", labels("settings"), labels, colors, self.close,
                               compact=True, window_buttons=True)
        self.heading.moved.connect(lambda delta: self.move(self.pos() + delta.toPoint()))
        layout.addWidget(self.heading)
        columns = QHBoxLayout()
        columns.setSpacing(12)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(8, 11, 8, 9)
        nav.setSpacing(5)
        self.nav_title = label(labels("settings"), title=True)
        nav.addWidget(self.nav_title)
        nav.addSpacing(4)
        nav_group = QButtonGroup(sidebar)
        for name, icon in PAGES:
            control = button(self.page_title(name), lambda _checked, key=name: self.change("page", key), check=False)
            control.setProperty("role", "nav")
            control.setMinimumHeight(29)
            marker = Glyph(icon, colors["accent"], 15, control)
            marker.move(9, 7)
            marker.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            nav_group.addButton(control)
            nav.addWidget(control)
            self.nav_buttons[name] = control
        nav.addStretch()
        sidebar.setFixedWidth(155)
        columns.addWidget(sidebar)
        self.stack = QStackedWidget()
        columns.addWidget(self.stack, 1)
        layout.addLayout(columns, 1)
        self.builders = {
            "general": self.general, "providers": self.providers, "models": self.models,
            "refinement": self.generation, "usage": self.usage, "appearance": self.appearance,
            "language": self.language,
        }
        self.update_state(state, page, target)

    def page_title(self, page):
        return self.labels("language_nav" if page == "language" else page)

    def update_state(self, state, page, target):
        self.state, self.target = state, target
        if page not in self.panels:
            panel = ScrollPanel()
            self.stack.addWidget(panel)
            self.panels[page] = panel
            self.updaters[page] = []
            self.scroller, self.page = panel, page
            panel.content.setSpacing(9)
            self.builders[page]()
            panel.content.addStretch()
        self.scroller, self.page = self.panels[page], page
        for update in self.updaters[page]:
            update()
        self.nav_buttons[page].setChecked(True)
        self.stack.setCurrentWidget(self.scroller)

    def relabel(self, labels, colors):
        """A locale or theme change can refresh page contents without closing the shell."""
        self.labels, self.colors = labels, colors
        self.setWindowTitle(labels("settings"))
        self.heading.subtitle.setText(labels("settings"))
        self.heading.close_button.setAccessibleName(labels("close"))
        self.heading.close_button.setToolTip(labels("close"))
        self.setPalette(application_palette(colors))
        self.setFont(typography(colors))
        theme = stylesheet(colors)
        if self.styleSheet() != theme:
            self.setStyleSheet(theme)
        text_if_changed(self.nav_title, labels("settings"))
        for name, control in self.nav_buttons.items():
            control.setText(self.page_title(name))
            glyph = control.findChild(Glyph)
            glyph.color = colors["accent"]
            glyph.update()
        selected = self.page
        # Retain the scroll surfaces, including their native window and navigation.
        for name, panel in self.panels.items():
            scroll = panel.verticalScrollBar().value()
            current = panel.takeWidget()
            current.hide()
            current.deleteLater()
            panel.body = QWidget()
            panel.content = QVBoxLayout(panel.body)
            panel.content.setContentsMargins(0, 0, 6, 0)
            panel.content.setSpacing(9)
            panel.setWidget(panel.body)
            self.scroller, self.page = panel, name
            self.updaters[name].clear()
            self.builders[name]()
            panel.content.addStretch()
            panel.content.activate()
            panel.verticalScrollBar().setValue(scroll)
        self.scroller, self.page = self.panels[selected], selected
        self.update()

    def watch(self, callback):
        self.updaters[self.page].append(callback)

    def general(self):
        scenarios = self.group("scenario")
        group = scenario_cards(scenarios, self.labels, self.colors, self.state.scenario,
                               lambda value: self.change("scenario", value))
        cards = dict(zip(SCENARIO_CARDS, group.buttons()))
        self.watch(lambda: cards[self.state.scenario].setChecked(True) if self.state.scenario in cards else None)
        self.workflow()

    def banner(self, title, description, icon):
        panel = SurfacePanel(self.colors, "banner")
        row = QHBoxLayout(panel)
        row.setContentsMargins(15, 11, 14, 11)
        row.setSpacing(12)
        row.addWidget(Glyph(icon, self.colors["accent"], 32))
        column = QVBoxLayout()
        column.setSpacing(3)
        caption = label(self.labels(title), title=True)
        font = typography(self.colors, 15)
        font.setBold(True)
        caption.setFont(font)
        column.addWidget(caption)
        column.addWidget(label(self.labels(description), "muted"))
        row.addLayout(column, 1)
        self.scroller.content.addWidget(panel)

    def providers(self):
        self.banner("api_providers", "providers_note", "layers")
        columns = self.provider_columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        columns.setSpacing(10)
        listing, options = section(f"{self.labels('provider_list')} ({len(PROVIDERS)})")
        listing.setProperty("role", "provider_panel")
        listing.setMinimumWidth(166)
        options.setContentsMargins(15, 15, 15, 16)
        columns.addWidget(listing, 2)
        rows = {}
        for key, name in PROVIDERS.items():
            row = ModelRow(name, lambda _checked, key=key: self.change("provider", key), self.colors, provider=key)
            options.addWidget(row)
            rows[key] = row
        options.addStretch()
        panel, details = section()
        panel.setProperty("role", "provider_panel")
        details.setContentsMargins(16, 17, 16, 16)
        details.setSpacing(10)
        heading = QHBoxLayout()
        self.provider_mark = ProviderGlyph(self.state.provider, self.colors, 37)
        heading.addWidget(self.provider_mark)
        names = QVBoxLayout()
        self.provider_name = label("", title=True)
        self.provider_activation = label("", "muted", word_wrap=False)
        self.provider_activation.setProperty("role", "credential")
        provider_title = QHBoxLayout()
        provider_title.addWidget(self.provider_name)
        provider_title.addWidget(self.provider_activation)
        provider_title.addStretch()
        names.addLayout(provider_title)
        self.provider_status = label("", "muted")
        names.addWidget(self.provider_status)
        heading.addLayout(names, 1)
        details.addLayout(heading)
        details.addSpacing(10)
        details.addWidget(label(self.labels("api_key"), title=True))
        key_row = QHBoxLayout()
        self.key_entry = QLineEdit()
        self.key_entry.setAccessibleName(self.labels("api_key"))
        self.key_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_entry.setMinimumHeight(32)
        self.key_entry.textEdited.connect(self.provider_input_edited)
        key_row.addWidget(self.key_entry, 1)
        self.key_visibility = button(self.labels("show_key"), lambda: self.toggle_key(self.key_visibility))
        self.key_visibility.setProperty("compact", True)
        key_row.addWidget(self.key_visibility)
        details.addLayout(key_row)
        self.test_key = button(self.labels("test_connection"), lambda: self.change("test_key", self.key_entry.text()))
        save = button(self.labels("save_key"), lambda: self.change("save_key", self.key_entry.text()), primary=True)
        self.test_key.setMinimumHeight(34)
        save.setMinimumHeight(34)
        button_icon(save, "save", self.colors["on_action"])
        row = QHBoxLayout()
        row.addWidget(self.test_key, 1)
        row.addWidget(save, 1)
        details.addLayout(row)
        details.addSpacing(5)
        divider = QFrame()
        divider.setObjectName("line")
        divider.setFixedHeight(1)
        details.addWidget(divider)
        change = button(self.labels("change_key"), self.key_entry.setFocus)
        remove = button(self.labels("delete_key"), lambda: self.change("delete_key"))
        remove.setProperty("role", "danger")
        row = QHBoxLayout()
        row.addWidget(change)
        row.addWidget(remove)
        row.addStretch()
        details.addLayout(row)
        storage, storage_row = section()
        storage.setProperty("role", "credential_note")
        storage_row.setContentsMargins(9, 7, 9, 7)
        storage_row.addWidget(label(self.labels("storage_note"), "muted"))
        details.addWidget(storage)
        details.addStretch()
        columns.addWidget(panel, 4)
        self.scroller.content.addLayout(columns)
        self._shown_provider = None

        def refresh():
            state = self.state
            for key, row in rows.items():
                active = key in state.providers_active
                row.update_row(self.labels("key_configured" if active else "key_missing"),
                               "", key == state.provider, active=active)
            if self._shown_provider != state.provider:
                self.clear_provider_entry()
                self._shown_provider = state.provider
            self.provider_mark.set_provider(state.provider)
            active = state.provider in state.providers_active
            self.provider_mark.set_active(active)
            placeholder = "•" * 16 if active else ""
            if self.key_entry.placeholderText() != placeholder:
                self.key_entry.setPlaceholderText(placeholder)
            text_if_changed(self.provider_name, PROVIDERS[state.provider])
            status = state.provider_status[state.provider]
            activation = "key_configured" if active else "unverified" if status == "unavailable" else "key_missing"
            text_if_changed(self.provider_activation, self.labels(activation))
            if self.provider_activation.property("configured") != active:
                self.provider_activation.setProperty("configured", active)
                style = self.provider_activation.style()
                style.unpolish(self.provider_activation)
                style.polish(self.provider_activation)
            self.show_provider_state(status)
            self.test_key.setEnabled(not state.provider_testing)

        self.watch(refresh)
        self.arrange_provider_columns()

    def provider_input_edited(self):
        self.provider_revision += 1
        self.show_provider_state(self.state.provider_status[self.state.provider])

    def show_provider_state(self, status):
        key = "connection_untested" if status in {"stored", "legacy", "missing"} else status
        text_if_changed(self.provider_status, self.labels(key))

    def clear_provider_entry(self):
        self.provider_revision += 1
        self.key_entry.clear()
        self.key_entry.setEchoMode(QLineEdit.EchoMode.Password)
        text_if_changed(self.key_visibility, self.labels("show_key"))

    def toggle_key(self, control):
        hidden = self.key_entry.echoMode() == QLineEdit.EchoMode.Password
        self.key_entry.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)
        control.setText(self.labels("hide_key" if hidden else "show_key"))

    def models(self):
        self.scroller.content.setSpacing(6)
        self.banner("lightweight_models", "models_note", "cube")
        assignment = QWidget()
        assignments = QHBoxLayout(assignment)
        assignments.setContentsMargins(6, 0, 5, 0)
        assignments.addWidget(label(self.labels("assign_to"), "muted", word_wrap=False))
        self.choices(assignments, "target", self.targets, lambda: self.target)
        inherit = button(self.labels("inherit"), lambda: self.change("model", ""), check=False)
        inherit.setAutoExclusive(True)
        inherit.setProperty("compact", True)
        assignments.addWidget(inherit)
        assignments.addStretch()
        self.scroller.content.addWidget(assignment)

        def refresh_inherit():
            inherit.setVisible(self.target >= 0)
            inherit.setChecked(not self.state.model)

        self.watch(refresh_inherit)
        for key, provider in PROVIDERS.items():
            panel, group_layout = section()
            panel.setProperty("role", "model_panel")
            group_layout.setContentsMargins(6, 4, 6, 4)
            group_layout.setSpacing(2)
            header = button(provider, lambda checked, key=key: self.change("model_group", (key, checked)), check=False)
            header.setAccessibleName(provider)
            header.setProperty("role", "model_group")
            group_layout.addWidget(header)
            content = QWidget()
            group_layout.addWidget(content)
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(1)
            models = [(identity, title) for identity, title in self.state.models if identity.partition(":")[0] == key]
            for identity, title in models:
                icon = "moon" if "luna" in identity else "bolt" if "glm" in identity else "diamond"
                row = ModelRow(title, lambda _checked, model=identity: self.change("model", model), self.colors, icon=icon)
                layout.addWidget(row)
                self.watch(lambda row=row, identity=identity, provider=provider, key=key:
                           self.refresh_model(row, identity, provider, key))
            if not models:
                layout.addWidget(label(self.labels("unverified"), "muted"))
            self.watch(lambda header=header, content=content, key=key, provider=provider, count=len(models):
                       self.refresh_model_group(header, content, key, provider, count))
            self.scroller.content.addWidget(panel)

    def refresh_model_group(self, header, content, key, provider, count):
        expanded = key in self.state.model_groups
        active = key in self.state.providers_active
        if header.property("provider_active") is not active:
            header.setProperty("provider_active", active)
            button_icon(header, key, ProviderGlyph.COLORS[key], opacity=1.0 if active else .50)
        header.setChecked(expanded)
        text_if_changed(header, f"{provider}   ·   {self.labels('model_count', count=count)}   {'⌃' if expanded else '⌄'}")
        content.setVisible(expanded)

    def refresh_model(self, row, identity, provider, key):
        state = self.state
        stats = state.model_stats.get(identity) or {}
        verified = stats if isinstance(stats, dict) and stats.get("ok") else {}
        speed = verified.get("total_sec")
        quality = verified.get("quality_score")
        metrics = self.labels("metrics", speed=f"{speed:g} s" if isinstance(speed, (int, float)) else self.labels("untested"),
                              cost=self.labels("unverified"),
                              quality=str(quality) if isinstance(quality, (int, float)) else self.labels("unverified"))
        status = self.labels("key_configured" if key in state.providers_active else "key_missing")
        row.update_row(f"{provider}   ·   {status}", metrics, identity == state.model)

    def change(self, name, value=None):
        self.changed.emit(name, value)

    def group(self, key, **values):
        panel, layout = section(self.labels(key, **values))
        self.scroller.content.addWidget(panel)
        return layout

    def describe(self, layout, key):
        layout.addWidget(TextBlock(self.labels(key), self.colors, muted=True, points=9))

    def targets(self):
        return [(-1, self.labels("global"))] + [(i, str(i + 1)) for i in range(self.state.count)]

    def choices(self, layout, name, options, selected, *, enabled=lambda: True):
        control = Choices(lambda value: self.change(name, value), compact=name in ("count", "target"))
        layout.addWidget(control)
        self.watch(lambda: control.update_choices(options(), selected(), enabled()))

    def switch(self, layout, name, title, value, *, enabled=lambda: True):
        control = CheckBox(self.labels(title), self.colors)
        control.toggled.connect(lambda value: self.change(name, value))
        layout.addWidget(control)

        def refresh():
            with QSignalBlocker(control):
                control.setChecked(value())
            control.setEnabled(enabled())

        self.watch(refresh)

    def generation(self):
        t = self.labels
        general = self.group("candidate_count")
        self.choices(general, "count", lambda: [(i, str(i)) for i in range(1, 7)], lambda: self.state.count,
                     enabled=lambda: not self.state.locked)
        self.switch(general, "locked", "same_model", lambda: self.state.locked)
        self.describe(general, "same_model_hint")
        models = self.group("detail")
        self.describe(models, "assign_to")
        self.choices(models, "target", self.targets, lambda: self.target)
        self.choices(models, "detail", lambda: self.state.detail_options, lambda: self.state.detail)

        panel, summary = section()
        self.scroller.content.addWidget(panel)
        heading = label("", "accent", title=True)
        summary.addWidget(heading)
        rows = [TextBlock("", self.colors, points=9) for _ in range(6)]
        for row in rows:
            summary.addWidget(row)
        notes = [label("", "warning") for _ in range(3)]
        for note in notes:
            summary.addWidget(note)
        diversify = button(t("diversify"), lambda: self.change("diversify"))
        summary.addWidget(diversify, 0, Qt.AlignmentFlag.AlignLeft)

        def resolved():
            state = self.state
            text_if_changed(heading, t("candidates", count=state.count))
            for index, row in enumerate(rows):
                row.setVisible(index < state.count)
                if index < state.count:
                    _, model, detail = state.resolved[index]
                    row.set_text(f"{t('candidate', number=index + 1)}   ·   {model}   ·   {detail}")
            for index, note in enumerate(notes):
                note.setVisible(index < len(state.duplicates))
                if index < len(state.duplicates):
                    text_if_changed(note, state.duplicates[index])
            diversify.setVisible(bool(state.duplicates))

        self.watch(resolved)

    def usage(self):
        bench = self.group("benchmark")
        self.describe(bench, "benchmark_note")
        trigger = button("", lambda: self.change("benchmark"), primary=True)
        bench.addWidget(trigger, 0, Qt.AlignmentFlag.AlignLeft)

        def refresh():
            busy = self.state.bench_running
            trigger.setEnabled(not busy)
            text_if_changed(trigger, self.labels("benchmark_busy" if busy else "benchmark"))

        self.watch(refresh)

    def workflow(self):
        t = self.labels
        shortcuts = self.group("shortcuts")
        for key in ("shortcut_optimize", "shortcut_settings", "shortcut_predict"):
            shortcuts.addWidget(label(t(key)))
        self.describe(shortcuts, "side_button")
        self.choices(shortcuts, "mouse_side_button",
                     lambda: [("xbutton2", t("mouse_forward")), ("xbutton1", t("mouse_back")), ("off", t("off"))],
                     lambda: self.state.mouse_side_button)
        self.switch(shortcuts, "swallow_side_button", "consume_side", lambda: self.state.swallow_side_button)
        self.describe(shortcuts, "restart_shortcuts")
        capsule = self.group("capsule")
        self.describe(capsule, "capsule_hint")
        self.switch(capsule, "chip_enabled", "capsule", lambda: self.state.chip_requested,
                    enabled=lambda: self.state.uia)
        self.switch(capsule, "chip_hover_only", "hover_only", lambda: self.state.chip_hover_only,
                    enabled=lambda: self.state.uia)
        self.describe(capsule, "voice_unavailable")
        prediction = self.group("prediction")
        self.describe(prediction, "prediction_hint")
        self.switch(prediction, "prediction", "prediction", lambda: self.state.prediction)

    def language(self):
        t = self.labels
        languages = self.group("language")
        self.describe(languages, "language_note")
        self.choices(languages, "language", lambda: [("en", t("english")), ("zh-CN", t("chinese")), ("system", t("system"))],
                     lambda: self.state.language)

    def appearance(self):
        theme = self.group("theme")
        self.choices(theme, "theme", lambda: [(value, self.labels(value)) for value in ("dark", "light")],
                     lambda: self.state.theme)

    def arrange_provider_columns(self):
        if self.provider_columns is not None:
            direction = (QBoxLayout.Direction.TopToBottom if self.width() < 670 else
                         QBoxLayout.Direction.LeftToRight)
            self.provider_columns.setDirection(direction)

    def resizeEvent(self, event):
        self.arrange_provider_columns()
        super().resizeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)
