"""Dialogs and conditional affordances for the 2.2 local features."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QBoxLayout, QComboBox, QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

from prompt_profiles import PreferenceError
from .components import CheckBox, ScrollPanel, button, label, section
from .theme import application_palette, stylesheet, typography
from .windows import clamp


class FeatureDialog(QDialog):
    def __init__(self, parent, labels, colors, title, width):
        super().__init__(parent)
        self.labels, self.colors = labels, colors
        self.setWindowTitle(labels(title))
        self.setPalette(application_palette(colors))
        self.setFont(typography(colors))
        self.setStyleSheet(stylesheet(colors))
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(20, 16, 20, 16)
        self.outer.setSpacing(9)
        heading = label(labels(title), title=True)
        font = typography(colors, 15)
        font.setBold(True)
        heading.setFont(font)
        self.outer.addWidget(heading)
        self.scroll = ScrollPanel()
        self.body = self.scroll.content
        self.outer.addWidget(self.scroll, 1)
        screen = parent.screen() if parent else self.screen()
        self.area = screen.availableGeometry()
        self.target_width = min(width, self.area.width()-24)

    def showEvent(self, event):
        super().showEvent(event)
        width = max(240, self.target_width)
        margins = self.outer.contentsMargins()
        content_width = width-margins.left()-margins.right()-16
        body_height = max(self.body.minimumSize().height(), self.body.totalHeightForWidth(content_width))
        chrome = margins.top() + margins.bottom() + self.outer.spacing()*(self.outer.count()-1)
        chrome += sum(self.outer.itemAt(index).sizeHint().height()
                      for index in range(self.outer.count()) if self.outer.itemAt(index).widget() is not self.scroll)
        height = min(self.area.height()-36, chrome+body_height+6)
        self.resize(width, height)
        anchor = self.parentWidget().frameGeometry().center() if self.parentWidget() else self.area.center()
        self.move(clamp(anchor-self.rect().center(), self.size(), self.area))

    def actions(self, *actions, layout=None):
        row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        controls = [button(self.labels(key), callback, primary=primary) for key, callback, primary in actions]
        occupied = sum(control.sizeHint().width() for control in controls) + 7*len(controls)
        if occupied > self.target_width - (86 if layout is not None else 52):
            row.setDirection(QBoxLayout.Direction.TopToBottom)
        row.addStretch()
        for control in controls:
            row.addWidget(control)
        (layout if layout is not None else self.outer).addLayout(row)
        return tuple(controls)

    def message(self, text, tone="muted"):
        self.body.addWidget(label(text, tone))

    def plain(self, key, value="", *, readonly=False):
        edit = QPlainTextEdit(value)
        edit.setAccessibleName(self.labels(key))
        edit.setPlaceholderText(self.labels(key))
        edit.setReadOnly(readonly)
        return edit


class ProfilesDialog(FeatureDialog):
    def __init__(self, parent, labels, colors, store, confirm):
        super().__init__(parent, labels, colors, "prompt_profiles", 540)
        self.store, self.confirm = store, confirm
        self.message(labels("profile_intro"))
        active_frame, active = section(labels("profile_active"))
        self.active = QComboBox()
        self.active.setAccessibleName(labels("profile_active"))
        active.addWidget(self.active)
        self.use, = self.actions(("profile_apply", self.select, True), layout=active)
        self.body.addWidget(active_frame)

        frame, form = section(labels("profile_manage"))
        self.entries = QComboBox()
        self.entries.setAccessibleName(labels("profile_manage"))
        form.addWidget(self.entries)
        self.name, self.description = QLineEdit(), QLineEdit()
        for control, key, maximum in ((self.name, "profile_name", 100), (self.description, "profile_description", 1000)):
            control.setAccessibleName(labels(key))
            control.setPlaceholderText(labels(key))
            control.setMaxLength(maximum)
            form.addWidget(control)
        self.instructions = self.plain("profile_instructions")
        self.instructions.setFixedHeight(145)
        form.addWidget(self.instructions)
        self.enabled = CheckBox(labels("profile_enabled"), colors)
        form.addWidget(self.enabled)
        self.remove, self.save = self.actions(("delete", self.delete, False), ("save", self.save_profile, True),
                                              layout=form)
        self.body.addWidget(frame)
        self.notice = label("", "warning")
        self.body.addWidget(self.notice)
        self.actions(("close", self.reject, False))
        self.entries.currentIndexChanged.connect(self.show_entry)
        self.reload()

    def reload(self, selected=None):
        try:
            self.state = self.store.read()
        except PreferenceError:
            self.notice.setText(self.labels("profiles_unreadable"))
            for control in (self.entries, self.active, self.use, self.remove, self.save,
                            self.name, self.description, self.instructions, self.enabled):
                control.setEnabled(False)
            return
        self.active.clear()
        self.active.addItem(self.labels("profile_none"), None)
        self.entries.blockSignals(True)
        self.entries.clear()
        self.entries.addItem(self.labels("profile_new"), None)
        for profile in self.state.profiles:
            self.entries.addItem(profile.name, profile.id)
            if profile.enabled:
                self.active.addItem(profile.name, profile.id)
        self.active.setCurrentIndex(max(0, self.active.findData(self.state.active_profile_id)))
        self.entries.setCurrentIndex(max(0, self.entries.findData(selected)))
        self.entries.blockSignals(False)
        self.show_entry()

    def show_entry(self, *_):
        identity = self.entries.currentData()
        profile = next((p for p in self.state.profiles if p.id == identity), None)
        self.name.setText(profile.name if profile else "")
        self.description.setText(profile.description if profile else "")
        self.instructions.setPlainText(profile.instructions if profile else "")
        self.enabled.setChecked(profile.enabled if profile else True)
        self.remove.setEnabled(profile is not None)

    def report(self, exc):
        key = str(exc)
        allowed = ("profiles_unreadable", "invalid_profile", "profile_unavailable", "profile_missing")
        self.notice.setText(self.labels(key if key in allowed else "save_error"))

    def save_profile(self):
        try:
            profile = self.store.save(self.name.text(), self.description.text(), self.instructions.toPlainText(),
                                      self.enabled.isChecked(), self.entries.currentData())
        except PreferenceError as exc:
            self.report(exc)
            return
        self.notice.setText(self.labels("profile_saved"))
        self.reload(profile.id)

    def select(self):
        try:
            self.store.select(self.active.currentData())
        except PreferenceError as exc:
            self.report(exc)
            return
        self.notice.setText(self.labels("profile_applied"))

    def delete(self):
        identity = self.entries.currentData()
        if identity is None or not self.confirm(self, self.labels("profile_confirm_delete"), "delete"):
            return
        try:
            self.store.delete(identity)
        except PreferenceError as exc:
            self.report(exc)
            return
        self.notice.setText(self.labels("profile_deleted"))
        self.reload()


class StyleDialog(FeatureDialog):
    def __init__(self, parent, labels, colors, store, legacy, confirm):
        super().__init__(parent, labels, colors, "personal_style", 540)
        self.store, self.confirm = store, confirm
        self.message(labels("style_manage_hint"))
        if legacy:
            self.message(labels("style_existing"))
            old = self.plain("style_existing", legacy, readonly=True)
            old.setMaximumHeight(90)
            self.body.addWidget(old)
        self.entries = self.plain("style_lines")
        self.entries.setMinimumHeight(124)
        self.body.addWidget(self.entries)
        self.enabled = CheckBox(labels("style_use"), colors)
        self.body.addWidget(self.enabled)
        self.notice = label("", "warning")
        self.body.addWidget(self.notice)
        self.clear, _, self.save = self.actions(
            ("style_clear", self.clear_confirmed, False), ("close", self.reject, False), ("save", self.save_entries, True))
        self.reload()

    def reload(self):
        try:
            self.state = self.store.read()
        except PreferenceError:
            self.notice.setText(self.labels("style_unreadable"))
            for control in (self.entries, self.enabled, self.clear, self.save):
                control.setEnabled(False)
            return
        self.entries.setPlainText("\n".join(self.state.entries))
        self.enabled.setChecked(self.state.enabled)
        self.clear.setEnabled(bool(self.state.entries))

    def save_entries(self):
        self.write(self.entries.toPlainText().splitlines())

    def clear_confirmed(self):
        if self.confirm(self, self.labels("style_confirm_clear"), "style_clear"):
            self.write(())

    def write(self, entries):
        try:
            self.store.save(entries, self.enabled.isChecked(), expected=self.state)
        except PreferenceError as exc:
            known = ("style_unreadable", "invalid_style_preferences", "style_changed")
            self.notice.setText(self.labels(str(exc) if str(exc) in known else "save_error"))
            return
        self.notice.setText(self.labels("style_saved"))
        self.reload()


class CandidateEditor(FeatureDialog):
    def __init__(self, picker, card):
        super().__init__(picker, picker.labels, picker.colors, "edit", 560)
        self.remember_requested = False
        self.message(card.model_label.text())
        self.original = card.text
        self.editor = self.plain("edit", card.text)
        self.editor.setMinimumHeight(150)
        self.body.addWidget(self.editor)
        _, remember, save = self.actions(
            ("cancel", self.reject, False), ("style_save_and_remember", self.ask_to_remember, False),
            ("save", self.accept, True))

        def update():
            value = self.editor.toPlainText()
            save.setEnabled(bool(value.strip()))
            remember.setEnabled(bool(value.strip()) and value != self.original)

        self.editor.textChanged.connect(update)
        update()

    def ask_to_remember(self):
        self.remember_requested = True
        self.accept()


class RememberStyleDialog(FeatureDialog):
    def __init__(self, parent, labels, colors, store):
        super().__init__(parent, labels, colors, "style_remember", 500)
        self.store = store
        self.message(labels("style_confirm_hint"))
        self.preference = QLineEdit()
        self.preference.setAccessibleName(labels("style_preference_text"))
        self.preference.setPlaceholderText(labels("style_preference_example"))
        self.preference.setMaxLength(600)
        self.body.addWidget(self.preference)
        self.notice = label("", "warning")
        self.body.addWidget(self.notice)
        _, save = self.actions(("cancel", self.reject, False), ("style_remember", self.store_preference, True))
        save.setEnabled(False)
        self.preference.textChanged.connect(lambda text: save.setEnabled(bool(text.strip())))

    def store_preference(self):
        try:
            self.store.remember(self.preference.text())
        except PreferenceError as exc:
            known = ("style_unreadable", "invalid_style_preferences")
            self.notice.setText(self.labels(str(exc) if str(exc) in known else "save_error"))
            return
        self.accept()


def intent_dialog(picker, index, issues, language):
    labels = picker.labels
    view = FeatureDialog(picker, labels, picker.colors, "intent_guard", 535)
    view.message(labels("intent_explanation"))
    for issue in issues:
        expected = issue.expected
        if issue.kind in ("format", "deliverable", "reversal", "prohibition", "requirement") and " / " in expected:
            expected = expected.split(" / ", 1)[language == "zh-CN"]
        panel, evidence = section(labels("intent_" + issue.kind, value=expected))
        for key, text in (("intent_source", issue.source), ("intent_candidate", issue.found or labels("intent_missing"))):
            line = label(labels(key, text=text), "muted")
            line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            evidence.addWidget(line)
        view.body.addWidget(panel)
    view.actions(("close", view.reject, False), ("adjust", view.accept, True))
    if view.exec():
        picker.enter_feedback(index)


def update_intent_notice(picker, index, issues, language):
    card = picker.cards[index]
    control = getattr(card, "intent_notice", None)
    if not issues:
        if control is not None:
            control.hide()
        return
    if control is None:
        control = card.intent_notice = button("", lambda: intent_dialog(picker, index, card.intent_issues, language))
        control.setObjectName("intent_notice")
        control.setProperty("compact", True)
        control.setStyleSheet("color: " + picker.colors["warning"])
        layout = card.frame.layout()
        layout.insertWidget(layout.indexOf(card.content_holder) + 1, control, 0, Qt.AlignmentFlag.AlignLeft)
    card.intent_issues = issues
    control.setText(picker.labels("intent_notice", count=len(issues)))
    control.setVisible(True)
