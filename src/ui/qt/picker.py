"""The compact overlay, expanded feedback and full iteration share a session."""

from functools import partial

from PySide6.QtCore import QPointF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAction, QColor, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QComboBox, QHBoxLayout, QMenu, QPlainTextEdit, QVBoxLayout, QWidget

from .components import Heading, IconButton, Overlay, ScrollPanel, SurfacePanel, TextBlock, button, button_icon, label, section
from .design import model_name, scenario_labels


STATUS = {
    "streaming": ("accent", "active"), "cached": ("accent", "active"),
    "success": ("success", "status_ok"), "copied": ("success", "status_ok"),
    "error": ("error", "status_error"), "timeout": ("warning", "status_warn"),
}


class CandidateCard:
    def __init__(self, picker, index, model):
        self.labels, self.colors = picker.labels, picker.colors
        self.text, self.depth = "", "quick"
        self.complete, self.busy = False, True
        self.position, self.versions = 0, 0
        self.model = model
        self.frame = SurfacePanel(self.colors, "candidate")
        layout = QVBoxLayout(self.frame)
        layout.setContentsMargins(11, 6, 11, 7)
        layout.setSpacing(5)
        headline = QHBoxLayout()
        headline.setSpacing(6)
        self.rewrite_title = label(self.labels("quick_result"), title=True, word_wrap=False)
        self.model_label = label(model_name(model), "accent", title=True, word_wrap=False)
        self.model_label.setProperty("role", "model_badge")
        self.model_label.setContentsMargins(6, 2, 6, 2)
        headline.addWidget(self.rewrite_title)
        headline.addWidget(self.model_label)
        headline.addStretch()
        self.status = label("", "muted", word_wrap=False)
        headline.addWidget(self.status)
        self.previous = picker.icon("left", "previous_version", partial(picker.version_requested.emit, index, -1))
        self.next = picker.icon("right", "next_version", partial(picker.version_requested.emit, index, 1))
        self.badge = label("", "accent", word_wrap=False)
        self.version_controls = (self.previous, self.badge, self.next)
        for control in self.version_controls:
            headline.addWidget(control)
        self.headline = QWidget()
        self.headline.setLayout(headline)
        layout.addWidget(self.headline)
        self.content = TextBlock("", self.colors, points=10)
        layout.addWidget(self.content)

        self.regenerate = picker.icon("refresh", "regenerate", partial(picker.regenerate_requested.emit, index))
        self.more = picker.icon("more", "more_actions", self.show_menu)
        self.adjust = button(self.labels("adjust"), partial(picker.enter_feedback, index))
        self.deep = button(self.labels("open_iteration"), partial(picker.open_complete, index))
        self.copy = button(self.labels("copy"), partial(picker.copy_requested.emit, index))
        self.edit = button(self.labels("edit"), partial(picker.edit_requested.emit, index))
        self.replace = button(self.labels("replace"), partial(picker.replace_requested.emit, index), primary=True)
        self.replace.setMinimumWidth(76)
        button_icon(self.replace, "replace", self.colors["on_action"])
        for control in (self.adjust, self.deep, self.copy, self.edit, self.replace):
            control.setProperty("compact", True)

        self.tools = QWidget()
        toolbar = QHBoxLayout(self.tools)
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(5)
        for control in (self.regenerate, self.adjust, self.deep):
            toolbar.addWidget(control)
        toolbar.addStretch()
        layout.addWidget(self.tools)

        self.footer = QWidget()
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(6)
        footer.addStretch()
        self.inline_regenerate = picker.icon("refresh", "regenerate", self.regenerate.click)
        self.inline_adjust = picker.icon("edit", "adjust", partial(picker.enter_feedback, index))
        for control in (self.inline_regenerate, self.inline_adjust):
            control.setFixedSize(40, 32)
            control.setProperty("role", "picker_tool")
        self.more.setProperty("role", "picker_tool")
        for control in (self.inline_regenerate, self.inline_adjust, self.more, self.edit, self.copy, self.replace):
            footer.addWidget(control)
        layout.addWidget(self.footer)

        self.menu = QMenu(self.more)
        self.adjust_action = self.menu.addAction(self.labels("adjust"), partial(picker.set_mode, "adjust", index))
        self.full_action = self.menu.addAction(self.labels("open_iteration"), partial(picker.open_complete, index))
        self.compact_action = self.menu.addAction(self.labels("back_compact"), partial(picker.set_mode, "compact"))
        self.copy_action = self.menu.addAction(self.labels("copy"), self.copy.click)
        self.original_action = self.menu.addAction(self.labels("original"), picker.toggle_draft)
        self.menu.addAction(self.labels("compare"), partial(picker.set_mode, "compare", index))
        self.menu.addSeparator()
        self.menu.addAction(picker.pin)
        self.update("", "loading")

    def show_menu(self):
        self.menu.popup(self.more.mapToGlobal(self.more.rect().bottomLeft()))

    def show_status(self, state):
        fg, bg = STATUS.get(state, ("muted", "shade"))
        self.status.setStyleSheet(
            f"background:{self.colors[bg]}; color:{self.colors[fg]}; border-radius:5px; padding:1px 4px;"
        )
        self.status.setText(self.labels(state))
        self.status.setVisible(state not in ("success", "cached"))

    def update(self, raw, state, *, complete=None, model=None, position=0, versions=0, depth=None):
        self.text = raw
        self.complete = bool(raw) and (state in ("success", "cached") if complete is None else complete)
        self.busy = state in ("loading", "streaming")
        self.position, self.versions = position, versions
        self.model = model or self.model
        self.depth = depth or self.depth
        self.model_label.setText(model_name(self.model))
        self.rewrite_title.setText(self.labels("deep" if self.depth == "deep" else "quick_result"))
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
        self.inline_regenerate.setEnabled(not self.busy)
        for control in (self.adjust, self.deep, self.adjust_action, self.full_action):
            control.setEnabled(self.complete and not self.busy)


class FeedbackEdit(QPlainTextEdit):
    LIMIT = 500

    def __init__(self, labels):
        super().__init__()
        self.labels = labels
        self.setProperty("role", "feedback")
        self.setPlaceholderText(labels("feedback_hint"))
        self.setAccessibleName(labels("feedback"))
        self.setViewportMargins(0, 0, 0, 10)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.counter = label("", "muted", word_wrap=False)
        self.counter.setStyleSheet("background:transparent; font-size:8pt;")
        self.counter.setParent(self)
        self.counter.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.textChanged.connect(self.update_count)
        self.update_count()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_counter()

    def position_counter(self):
        self.counter.adjustSize()
        self.counter.move(self.width()-self.counter.width()-9, self.height()-self.counter.height()-3)

    def update_count(self):
        draft = self.toPlainText()
        if len(draft) > self.LIMIT:
            cursor = self.textCursor()
            cursor.setPosition(len(draft[:self.LIMIT].encode("utf-16-le")) // 2)
            cursor.movePosition(cursor.MoveOperation.End, cursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            draft = self.toPlainText()
        self.counter.setText(self.labels("feedback_count", count=len(draft), limit=self.LIMIT))
        self.position_counter()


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
    position_pinned = Signal(bool)
    size_changed = Signal()
    size_delta = Signal(str, QPointF)
    content_changed = Signal()

    def __init__(self, draft, candidates, labels, colors, *, scenario=None, models=(), initial_mode="compact"):
        super().__init__(colors, passive=initial_mode == "compact")
        self.draft, self.labels, self.scenario = draft, labels, scenario
        self.mode, self.current = initial_mode, 0
        self.editor_values = {}
        self.setWindowTitle("Prompt Optimizer")
        self.setMinimumSize(310, 92)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(5)
        self.head = Heading(labels("optimize_title"), None, labels, colors, self.close, compact=True, inline=True)
        self.head.moved.connect(self.shift)
        self.head.position_reset.connect(self.position_reset.emit)
        self.pin = QAction(labels("pin_position"), self)
        self.pin.setCheckable(True)
        self.pin.triggered.connect(self.position_pinned.emit)
        self.mode_toggle = self.icon("expand", "expand_overlay", self.toggle_overlay)
        self.head.layout().insertWidget(self.head.layout().count() - 1, self.mode_toggle)
        self.header_card = None
        layout.addWidget(self.head)
        self.scroller = ScrollPanel()
        self.scroller.content.setSpacing(6)
        layout.addWidget(self.scroller, 1)
        stack = self.scroller.content
        self.original_frame, draft_layout = section(labels("original"))
        draft_layout.setContentsMargins(12, 6, 12, 6)
        draft_layout.setSpacing(3)
        self.expanded = False
        draft_layout.addWidget(TextBlock(draft, colors, muted=True))
        stack.addWidget(self.original_frame)
        self.cards = []
        for index, model in enumerate(candidates):
            card = CandidateCard(self, index, model)
            self.cards.append(card)
            stack.addWidget(card.frame)

        self.feedback_frame, panel = section()
        panel.setContentsMargins(8, 6, 8, 6)
        panel.setSpacing(5)
        self.feedback_title = label(labels("feedback"), title=True)
        panel.addWidget(self.feedback_title)
        self.feedback = FeedbackEdit(labels)
        self.feedback.textChanged.connect(self.refresh_generation)
        panel.addWidget(self.feedback)
        chips = QHBoxLayout()
        chips.setSpacing(5)
        self.chips = {}
        for key in ("natural", "concise", "detailed", "steps"):
            chip = button(labels(key), partial(self.suggest, key))
            chip.setProperty("role", "chip")
            self.chips[key] = chip
            chips.addWidget(chip)
        chips.addStretch()
        panel.addLayout(chips)

        self.depth_row = QWidget()
        depths = QHBoxLayout(self.depth_row)
        depths.setContentsMargins(0, 0, 0, 0)
        depths.addWidget(label(labels("rewrite_depth")))
        self.depths = QButtonGroup(self)
        self.quick = button(labels("quick"), self.depth_changed, check=True)
        self.deep = button(labels("deep"), self.depth_changed, check=False)
        for choice in (self.quick, self.deep):
            self.depths.addButton(choice)
            choice.setProperty("compact", True)
            depths.addWidget(choice)
        depths.addStretch()
        panel.addWidget(self.depth_row)

        self.model_row = QWidget()
        model_layout = QHBoxLayout(self.model_row)
        model_layout.setContentsMargins(0, 0, 0, 0)
        model_layout.addWidget(label(labels("use_model")))
        self.models = QComboBox()
        self.models.setProperty("compact", True)
        self.models.setAccessibleName(labels("models"))
        self.models.addItem(labels("current_model"), None)
        for identity in models:
            self.models.addItem(model_name(identity), identity)
        model_layout.addWidget(self.models, 1)
        panel.addWidget(self.model_row)
        self.generate = button(labels("generate"), self.submit, primary=True)
        button_icon(self.generate, "stars", self.colors["on_action"])
        panel.addWidget(self.generate)
        self.append_note = label(labels("append_note"), "muted")
        panel.addWidget(self.append_note)

        self.adjust_footer = QWidget()
        row = QHBoxLayout(self.adjust_footer)
        row.setContentsMargins(0, 0, 0, 0)
        self.adjust_depth = QComboBox()
        self.adjust_depth.setAccessibleName(labels("rewrite_depth"))
        self.adjust_depth.addItems([labels("quick"), labels("deep")])
        self.adjust_depth.currentIndexChanged.connect(self.choose_depth)
        row.addWidget(self.adjust_depth)
        row.addStretch()
        self.adjust_generate = button(labels("regenerate"), self.submit)
        button_icon(self.adjust_generate, "refresh", self.colors["text"])
        self.adjust_replace = button(labels("replace"), lambda: self.replace_requested.emit(self.current), primary=True)
        self.adjust_replace.setMinimumWidth(76)
        button_icon(self.adjust_replace, "replace", self.colors["on_action"])
        for action in (self.adjust_generate, self.adjust_replace):
            action.setProperty("compact", True)
            row.addWidget(action)
        panel.addWidget(self.adjust_footer)
        stack.addWidget(self.feedback_frame)

        self.other_frame, other = section()
        other.setContentsMargins(10, 5, 10, 5)
        other.setSpacing(4)
        self.other_buttons = []
        for index in range(len(self.cards)):
            control = button("", partial(self.select_other, index))
            control.setProperty("compact", True)
            self.other_buttons.append(control)
            other.addWidget(control)
        stack.addWidget(self.other_frame)
        self.detail_footer = QWidget()
        footer = QHBoxLayout(self.detail_footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addWidget(label(labels("retained"), "muted"), 1)
        self.back = button(labels("back_compact"), partial(self.set_mode, "compact"))
        self.back.setProperty("compact", True)
        footer.addWidget(self.back)
        stack.addWidget(self.detail_footer)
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

    def depth_changed(self):
        with QSignalBlocker(self.adjust_depth):
            self.adjust_depth.setCurrentIndex(int(self.deep.isChecked()))
        self.refresh_generation()

    def choose_depth(self, index):
        (self.deep if index == 1 else self.quick).setChecked(True)
        self.refresh_generation()

    def enter_feedback(self, index):
        if self.mode == "full":
            self.feedback.setFocus()
        else:
            self.set_mode("adjust", index)

    def open_complete(self, index):
        self.set_mode("full", index)

    def select_other(self, index):
        self.set_mode(self.mode, index)

    def toggle_overlay(self):
        self.set_mode("adjust" if self.mode == "compact" else "compact")

    def set_mode(self, mode, index=None):
        index = self.current if index is None else index
        if self.current != index:
            self.editor_values[self.current] = (
                self.feedback.toPlainText(), self.deep.isChecked(), self.models.currentIndex(),
            )
            feedback, deep, model = self.editor_values.get(index, ("", False, 0))
            self.feedback.setPlainText(feedback)
            (self.deep if deep else self.quick).setChecked(True)
            self.models.setCurrentIndex(model)
            self.depth_changed()
        self.mode, self.current = mode, index
        self.update_layout()
        self.mode_changed.emit(mode)
        self.content_changed.emit()

    def update_layout(self):
        detail = self.mode in ("compare", "full")
        adjust = self.mode == "adjust"
        full = self.mode == "full"
        refining = adjust or full
        focused = self.cards[self.current]
        single_header = adjust or (self.mode == "compact" and len(self.cards) == 1)
        header_card = focused if single_header else None
        if header_card is not self.header_card:
            if self.header_card:
                footer = self.header_card.footer.layout()
                footer.insertWidget(3, self.header_card.more)
            if header_card:
                head = self.head.layout()
                head.insertWidget(head.indexOf(self.mode_toggle), header_card.more)
            self.header_card = header_card
        if refining and self.feedback_frame.parentWidget() is not focused.frame:
            self.feedback_frame.parentWidget().layout().removeWidget(self.feedback_frame)
            card_layout = focused.frame.layout()
            card_layout.insertWidget(card_layout.count() - 1, self.feedback_frame)
        self.mode_toggle.setVisible(not detail)
        caption = self.labels("collapse_overlay" if adjust else "expand_overlay")
        self.mode_toggle.icon = "collapse" if adjust else "expand"
        self.mode_toggle.setAccessibleName(caption)
        self.mode_toggle.setToolTip(caption)
        self.mode_toggle.update()
        self.head.title_label.setText("Prompt Optimizer 2.1" if detail else self.labels("optimize_title"))
        badge = scenario_labels(self.labels, self.scenario)[1] if detail and self.scenario else ""
        self.head.subtitle.setText(model_name(focused.model) if single_header else badge)
        self.head.subtitle.setVisible(bool(self.head.subtitle.text()))
        self.original_frame.setVisible(self.expanded or detail)
        self.detail_footer.setVisible(detail)
        self.back.setVisible(detail)
        for index, card in enumerate(self.cards):
            current = index == self.current
            card.frame.setVisible(current or self.mode == "compact")
            card.frame.set_flat(single_header)
            card.frame.set_emphasis(current and detail)
            card.model_label.setVisible(not single_header)
            card.rewrite_title.setVisible(detail)
            card.headline.setVisible(not single_header or card.status.isVisibleTo(card.frame))
            for control in card.version_controls:
                control.setVisible(detail and card.versions > 0)
            card.tools.setVisible(detail)
            card.footer.setVisible(not adjust)
            card.adjust.setVisible(detail)
            card.deep.setVisible(self.mode == "compare")
            card.inline_regenerate.setVisible(self.mode == "compact")
            card.inline_adjust.setVisible(self.mode == "compact")
            card.more.setVisible(not detail)
            for control in (card.copy, card.edit):
                control.setVisible(detail)
            card.replace.setVisible(not adjust)
            card.adjust_action.setVisible(self.mode == "compact")
            card.compact_action.setVisible(adjust)
            other = self.other_buttons[index]
            other.setText(self.labels("candidate", number=index + 1) + " · " + model_name(card.model))
            other.setVisible(not current)
        self.other_frame.setVisible((detail or adjust) and len(self.cards) > 1)
        self.feedback_frame.setVisible(refining)
        self.feedback.setFixedHeight(49 if full else 44)
        for control in (self.feedback_title, self.depth_row, self.model_row, self.generate, self.append_note):
            control.setVisible(full)
        self.adjust_footer.setVisible(adjust)
        self.refresh_generation()

    def refresh_generation(self):
        card = self.cards[self.current]
        ready = card.complete and not card.busy
        self.generate.setEnabled(ready)
        self.adjust_generate.setEnabled(ready)
        self.adjust_replace.setEnabled(card.complete)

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
        # Size a fresh window without consulting the scrollbar of the previous frame.
        measured = max(stack.minimumSize().height(), stack.totalHeightForWidth(inner))
        header = max(self.head.sizeHint().height(), self.head.heightForWidth(inner))
        return max(self.minimumHeight(), margins.top() + header + self.layout().spacing() + measured + margins.bottom() + 3)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.dismissed.emit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)
