"""The compact overlay, comparison, and refinement share one session view."""

from functools import partial

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QHBoxLayout, QMenu, QPlainTextEdit, QVBoxLayout, QWidget,
)

from .components import Heading, IconButton, Overlay, ScrollPanel, TextBlock, button, label, section
from .design import model_name, scenario_labels

STATUS = {
    "streaming": ("accent", "active"), "cached": ("accent", "active"),
    "success": ("success", "status_ok"), "copied": ("success", "status_ok"),
    "error": ("error", "status_error"), "timeout": ("warning", "status_warn"),
}


class CandidateCard:
    def __init__(self, picker, index, model):
        self.labels, self.colors = picker.labels, picker.colors
        self.text = ""
        self.complete = False
        self.busy = True
        self.position = 0
        self.versions = 0
        self.model = model
        self.frame, layout = section()
        headline = QHBoxLayout()
        headline.setSpacing(5)
        self.model_label = label(model_name(self.model), "accent", title=True)
        headline.addWidget(self.model_label, 1)
        self.status = label("", "muted")
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        headline.addWidget(self.status)
        self.previous = picker.icon("left", "previous_version", partial(picker.version_requested.emit, index, -1))
        self.next = picker.icon("right", "next_version", partial(picker.version_requested.emit, index, 1))
        self.badge = label("", "accent", word_wrap=False)
        self.version_controls = (self.previous, self.badge, self.next)
        for control in self.version_controls:
            headline.addWidget(control)
        layout.addLayout(headline)
        self.content = TextBlock("", self.colors)
        layout.addWidget(self.content)
        actions = QHBoxLayout()
        actions.setSpacing(5)
        self.regenerate = picker.icon("refresh", "regenerate", partial(picker.regenerate_requested.emit, index))
        self.more = picker.icon("more", "more_actions", self.show_menu)
        self.adjust = button(picker.labels("adjust"), partial(picker.set_mode, "adjust", index))
        self.adjust.setProperty("compact", True)
        self.replace = button(self.labels("replace"), partial(picker.replace_requested.emit, index), primary=True)
        self.replace.setProperty("compact", True)
        self.copy = picker.icon("copy", "copy", partial(picker.copy_requested.emit, index))
        self.edit = picker.icon("edit", "edit", partial(picker.edit_requested.emit, index))
        self.deep = button(picker.labels("more_complete"), partial(picker.open_complete, index))
        for control in (self.regenerate, self.more, self.adjust, self.deep):
            actions.addWidget(control)
        actions.addStretch()
        for control in (self.edit, self.copy, self.replace):
            actions.addWidget(control)
        layout.addLayout(actions)
        self.menu = QMenu(self.more)
        self.copy_action = self.menu.addAction(self.labels("copy"), self.copy.click)
        self.original_action = self.menu.addAction(self.labels("original"), picker.toggle_draft)
        self.menu.addAction(picker.labels("compare"), partial(picker.set_mode, "compare", index))
        self.update("", "loading")

    def show_menu(self):
        self.menu.popup(self.more.mapToGlobal(self.more.rect().bottomLeft()))

    def show_status(self, state):
        fg, bg = STATUS.get(state, ("muted", "shade"))
        self.status.setStyleSheet(f"background:{self.colors[bg]}; color:{self.colors[fg]}; border-radius:5px; padding:2px 5px;")
        self.status.setText(self.labels(state))
        self.status.setVisible(state not in ("success", "cached"))

    def update(self, raw, state, *, complete=None, model=None, position=0, versions=0):
        self.text = raw
        self.complete = bool(raw) and (state in ("success", "cached") if complete is None else complete)
        self.busy = state in ("loading", "streaming")
        self.position, self.versions = position, versions
        self.model = model or self.model
        self.model_label.setText(model_name(self.model))
        self.badge.setText(f"V{position + 1} / {versions}")
        self.previous.setEnabled(position > 0)
        self.next.setEnabled(position + 1 < versions)
        self.show_status(state)
        shown = raw or (self.labels("candidate_" + state) if state in ("timeout", "error") else "")
        self.content.set_text(shown, muted=not bool(raw))
        self.content.setVisible(bool(shown))
        for control in (self.replace, self.copy, self.edit, self.copy_action):
            control.setEnabled(self.complete)
        self.regenerate.setEnabled(not self.busy)
        for control in (self.adjust, self.deep):
            control.setEnabled(self.complete and not self.busy)


class Corner(QWidget):
    dragged = Signal(str, QPointF)
    finished = Signal()
    reset = Signal()

    def __init__(self, window, edge):
        super().__init__(window)
        self.edge = edge
        self.pointer = None
        self.setFixedSize(13, 13)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor if edge in ("nw", "se") else Qt.CursorShape.SizeBDiagCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pointer = event.globalPosition()

    def mouseMoveEvent(self, event):
        if self.pointer is not None:
            self.dragged.emit(self.edge, event.globalPosition() - self.pointer)
            self.pointer = event.globalPosition()

    def mouseReleaseEvent(self, event):
        if self.pointer is not None:
            self.pointer = None
            self.finished.emit()

    def mouseDoubleClickEvent(self, event):
        self.reset.emit()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(QPen(QColor(self.parentWidget().colors["border"]), 1))
        x, y = (3 if "w" in self.edge else 10), (3 if "n" in self.edge else 10)
        painter.drawLine(x, y, x + (5 if "w" in self.edge else -5), y)
        painter.drawLine(x, y, x, y + (5 if "n" in self.edge else -5))


class Picker(Overlay):
    copy_requested = Signal(int)
    replace_requested = Signal(int)
    regenerate_requested = Signal(int)
    version_requested = Signal(int, int)
    edit_requested = Signal(int)
    generation_requested = Signal(int, str, str, object)
    mode_changed = Signal(str)
    dismissed = Signal()
    position_reset = Signal()
    size_reset = Signal()
    position_changed = Signal()
    size_changed = Signal()
    size_delta = Signal(str, QPointF)
    content_changed = Signal()

    def __init__(self, draft, candidates, labels, colors, *, scenario=None, models=()):
        super().__init__(colors)
        self.draft, self.labels, self.scenario = draft, labels, scenario
        self.mode, self.current = "compact", 0
        self.editor_values = {}
        self.setWindowTitle("Prompt Optimizer")
        self.setMinimumSize(310, 104)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 20, 17)
        layout.setSpacing(7)
        self.head = Heading(self.labels("optimize_title"), None, labels, colors, self.close, compact=True, inline=True)
        self.head.moved.connect(self.shift)
        self.head.position_reset.connect(self.position_reset.emit)
        layout.addWidget(self.head)
        self.scroller = ScrollPanel()
        layout.addWidget(self.scroller, 1)
        stack = self.scroller.content
        self.original_frame, draft_layout = section(labels("original"))
        self.expanded = False
        draft_layout.addWidget(TextBlock(draft, colors, muted=True))
        stack.addWidget(self.original_frame)
        self.cards = []
        for index, model in enumerate(candidates):
            card = CandidateCard(self, index, model)
            self.cards.append(card)
            stack.addWidget(card.frame)
        self.feedback_frame, panel = section(self.labels("feedback"))
        self.feedback = QPlainTextEdit()
        self.feedback.setPlaceholderText(self.labels("feedback_hint"))
        self.feedback.setAccessibleName(self.labels("feedback"))
        self.feedback.setFixedHeight(70)
        self.feedback.textChanged.connect(self.refresh_generation)
        panel.addWidget(self.feedback)
        chips = QHBoxLayout()
        self.chips = {}
        for key in ("natural", "concise", "detailed", "steps", "restrain"):
            chip = button(self.labels(key), partial(self.suggest, key))
            chip.setProperty("compact", True)
            self.chips[key] = chip
            chips.addWidget(chip)
        panel.addLayout(chips)
        depths = QHBoxLayout()
        self.depths = QButtonGroup(self)
        self.quick = button(self.labels("quick"), self.refresh_generation, check=True)
        self.deep = button(self.labels("deep"), self.ensure_full, check=False)
        for choice in (self.quick, self.deep):
            self.depths.addButton(choice)
            depths.addWidget(choice)
        panel.addLayout(depths)
        self.models = QComboBox()
        self.models.setAccessibleName(labels("models"))
        for identity in models:
            self.models.addItem(model_name(identity), identity)
        panel.addWidget(self.models)
        self.generate = button(self.labels("generate"), self.submit, primary=True)
        panel.addWidget(self.generate)
        panel.addWidget(label(self.labels("append_note"), "muted"))
        stack.addWidget(self.feedback_frame)
        self.other_frame, other = section()
        self.other_buttons = []
        for index in range(len(self.cards)):
            control = button("", partial(self.select_other, index))
            self.other_buttons.append(control)
            other.addWidget(control)
        stack.addWidget(self.other_frame)
        self.detail_footer = label(self.labels("retained"), "muted")
        stack.addWidget(self.detail_footer)
        self.back = button(self.labels("back_compact"), partial(self.set_mode, "compact"))
        stack.addWidget(self.back, 0, Qt.AlignmentFlag.AlignLeft)
        self.grips = [Corner(self, edge) for edge in ("nw", "ne", "sw", "se")]
        for grip in self.grips:
            grip.dragged.connect(self.size_delta.emit)
            grip.finished.connect(self.size_changed.emit)
            grip.reset.connect(self.size_reset.emit)
        self.update_layout()

    def icon(self, icon, key, callback):
        control = IconButton(icon, self.labels(key), self.colors, size=26)
        control.clicked.connect(callback)
        return control

    def suggest(self, key):
        self.feedback.setPlainText(" ".join(filter(None, (self.feedback.toPlainText().strip(), self.labels(key)))))

    def ensure_full(self):
        if self.mode == "adjust":
            self.set_mode("full")
            self.deep.setChecked(True)
        self.refresh_generation()

    def open_complete(self, index):
        self.set_mode("full", index)
        self.deep.setChecked(True)
        self.refresh_generation()

    def select_other(self, index):
        self.set_mode(self.mode, index)

    def set_mode(self, mode, index=None):
        index = self.current if index is None else index
        changed = index != self.current
        if changed or mode in ("compare", "compact"):
            self.editor_values[self.current] = self.feedback.toPlainText()
        if changed:
            self.feedback.setPlainText(self.editor_values.get(index, ""))
        if changed or mode in ("compare", "compact"):
            self.quick.setChecked(True)
        self.mode, self.current = mode, index
        model = self.models.findData(self.cards[index].model)
        if model >= 0:
            self.models.setCurrentIndex(model)
        self.update_layout()
        self.mode_changed.emit(mode)
        self.content_changed.emit()

    def update_layout(self):
        detail = self.mode in ("compare", "full")
        refining = self.mode in ("adjust", "full")
        focused = self.cards[self.current]
        stack = self.scroller.content
        if self.feedback_frame.parentWidget() not in (self.scroller.body, focused.frame) or (self.mode == "full") != (
            self.feedback_frame.parentWidget() is focused.frame
        ):
            self.feedback_frame.parentWidget().layout().removeWidget(self.feedback_frame)
            if self.mode == "full":
                card_layout = focused.frame.layout()
                card_layout.insertWidget(card_layout.count() - 1, self.feedback_frame)
            else:
                stack.addWidget(self.feedback_frame)
        global_model = len(self.cards) == 1 and not detail
        self.head.title_label.setText("Prompt Optimizer 2.1" if detail else self.labels("optimize_title"))
        self.head.subtitle.setText(scenario_labels(self.labels, self.scenario)[1]
                                   if detail and self.scenario else model_name(focused.model) if global_model else "")
        self.head.subtitle.setVisible(bool(self.head.subtitle.text()))
        self.original_frame.setVisible(self.expanded or detail)
        self.detail_footer.setVisible(detail)
        self.back.setVisible(self.mode != "compact")
        for index, card in enumerate(self.cards):
            current = index == self.current
            card.frame.setVisible(current or not detail)
            card.model_label.setVisible(not global_model)
            card.frame.setProperty("highlight", current and self.mode != "compact")
            card.frame.style().unpolish(card.frame)
            card.frame.style().polish(card.frame)
            for control in card.version_controls:
                control.setVisible(card.versions > 1 or (detail and card.versions > 0))
            for control in (card.copy, card.edit):
                control.setVisible(detail)
            card.deep.setVisible(self.mode == "compare")
            card.adjust.setVisible(not refining or not current)
            card.more.setVisible(not detail)
            other = self.other_buttons[index]
            other.setText(self.labels("candidate", number=index + 1) + " · " + model_name(card.model))
            other.setVisible(not current)
        self.other_frame.setVisible(detail and len(self.cards) > 1)
        self.feedback_frame.setVisible(refining)
        self.models.setVisible(self.mode == "full")
        if self.mode == "adjust":
            stack.removeWidget(self.feedback_frame)
            stack.insertWidget(stack.indexOf(focused.frame) + 1, self.feedback_frame)
        for key in ("steps", "restrain"):
            self.chips[key].setVisible(key == ("steps" if self.mode == "adjust" else "restrain"))
        self.refresh_generation()

    def refresh_generation(self):
        card = self.cards[self.current]
        self.generate.setEnabled(card.complete and not card.busy and (
            bool(self.feedback.toPlainText().strip()) or self.deep.isChecked()
        ))

    def submit(self):
        self.generation_requested.emit(self.current, self.feedback.toPlainText(),
                                       "deep" if self.deep.isChecked() else "quick",
                                       self.models.currentData() if self.mode == "full" else None)

    def resizeEvent(self, event):
        inset = self.margin + 3
        for grip in self.grips:
            grip.move(inset if "w" in grip.edge else self.width()-inset-grip.width(),
                      inset if "n" in grip.edge else self.height()-inset-grip.height())
        super().resizeEvent(event)

    def shift(self, delta):
        self.move(self.pos() + delta.toPoint())
        self.position_changed.emit()

    def toggle_draft(self):
        self.expanded = not self.expanded
        self.update_layout()
        self.content_changed.emit()

    def update_candidate(self, index, value, state, **version):
        if 0 <= index < len(self.cards):
            self.cards[index].update(value, state, **version)
            self.update_layout()
            self.content_changed.emit()

    def content_height(self, width):
        margins = self.layout().contentsMargins()
        inner = max(1, width - margins.left() - margins.right())
        stack = self.scroller.content
        target = inner - (self.scroller.verticalScrollBar().sizeHint().width() if
                          self.scroller.verticalScrollBar().isVisible() else 0)
        measured = max(stack.minimumSize().height(), stack.totalHeightForWidth(max(1, target)))
        header = max(self.head.sizeHint().height(), self.head.heightForWidth(inner))
        return max(self.minimumHeight(), margins.top() + header + self.layout().spacing() + measured + margins.bottom() + 2)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.dismissed.emit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif self.mode == "compact" and event.text() in ("1", "2", "3", "4", "5", "6"):
            self.replace_requested.emit(int(event.text()) - 1)
        else:
            super().keyPressEvent(event)
