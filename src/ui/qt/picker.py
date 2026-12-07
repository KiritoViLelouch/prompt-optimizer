"""Streaming candidate picker. Only the controller owns clipboard and model actions."""

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .components import Heading, Overlay, ScrollPanel, TextBlock, button, label, section

STATUS = {
    "streaming": ("accent", "active"), "cached": ("accent", "active"),
    "success": ("success", "status_ok"), "copied": ("success", "status_ok"),
    "error": ("error", "status_error"), "timeout": ("warning", "status_warn"),
}


class CandidateCard:
    def __init__(self, index, entry, labels, colors, copy, replace):
        self.labels, self.colors = labels, colors
        angle, model, detail = entry
        self.text = ""
        self.frame, layout = section()
        headline = QHBoxLayout()
        headline.setSpacing(8)
        headline.addWidget(label(f"{index+1:02d}   {angle}", title=True), 1)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setContentsMargins(7, 3, 7, 3)
        headline.addWidget(self.status, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(headline)
        layout.addWidget(TextBlock(f"{model}  ·  {detail}", colors, muted=True, points=9))
        self.content = TextBlock("", colors)
        layout.addWidget(self.content)
        actions = QHBoxLayout()
        actions.addStretch()
        self.copy = button(labels("copy"), lambda: copy(index))
        self.replace = button(labels("replace"), lambda: replace(index), primary=True)
        for control in (self.copy, self.replace):
            control.setProperty("compact", True)
        actions.addWidget(self.copy)
        actions.addWidget(self.replace)
        layout.addLayout(actions)
        self.update("", "loading")

    def show_status(self, state):
        foreground, surface = STATUS.get(state, ("muted", "shade"))
        self.status.setStyleSheet(f"background:{self.colors[surface]}; color:{self.colors[foreground]}; border-radius:6px;")
        self.status.setText(self.labels(state))

    def update(self, raw, state):
        self.text = raw if state in ("streaming", "success", "cached") else ""
        self.show_status(state)
        shown = self.labels("candidate_" + state) if state in ("timeout", "error") else raw
        self.content.set_text(shown, muted=not bool(self.text))
        self.content.setVisible(bool(shown))
        self.copy.setEnabled(bool(self.text))
        self.replace.setEnabled(bool(self.text))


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
    position_reset = Signal()
    size_reset = Signal()
    position_changed = Signal()
    size_changed = Signal()
    size_delta = Signal(str, QPointF)
    content_changed = Signal()

    def __init__(self, draft, entries, labels, colors):
        super().__init__(colors)
        self.draft, self.labels = draft, labels
        self.setWindowTitle("Prompt Optimizer")
        self.setMinimumSize(300, 190)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 20, 21)
        layout.setSpacing(8)
        head = Heading("Prompt Optimizer", None, labels, colors, self.close)
        head.moved.connect(self.shift)
        head.position_reset.connect(self.position_reset.emit)
        layout.addWidget(head)
        self.scroller = ScrollPanel()
        layout.addWidget(self.scroller, 1)

        original, draft_layout = section(labels("original"))
        self.expanded = False
        self.excerpt = draft[:148].rstrip() + "…" if len(draft) > 148 else draft
        self.original = TextBlock(self.excerpt, colors, muted=True)
        draft_layout.addWidget(self.original)
        if self.excerpt != draft:
            self.expand = button(labels("expand"), self.toggle_draft)
            draft_layout.addWidget(self.expand, 0, Qt.AlignmentFlag.AlignLeft)
        self.scroller.content.addWidget(original)
        self.scroller.content.addWidget(label(labels("candidates", count=len(entries)), title=True))
        self.cards = []
        for index, entry in enumerate(entries):
            card = CandidateCard(index, entry, labels, colors, self.copy_requested.emit, self.replace_requested.emit)
            self.cards.append(card)
            self.scroller.content.addWidget(card.frame)
        self.scroller.content.addStretch()
        keys = "1" if len(entries) == 1 else f"1–{len(entries)}"
        layout.addWidget(label(labels("keyboard", keys=keys), "muted", word_wrap=False))
        self.grips = [Corner(self, edge) for edge in ("nw", "ne", "sw", "se")]
        for grip in self.grips:
            grip.dragged.connect(self.size_delta.emit)
            grip.finished.connect(self.size_changed.emit)
            grip.reset.connect(self.size_reset.emit)

    def resizeEvent(self, event):
        inset = self.margin + 4
        for grip in self.grips:
            grip.move(inset if "w" in grip.edge else self.width()-inset-grip.width(),
                      inset if "n" in grip.edge else self.height()-inset-grip.height())
        super().resizeEvent(event)

    def shift(self, delta):
        self.move(self.pos() + delta.toPoint())
        self.position_changed.emit()

    def toggle_draft(self):
        self.expanded = not self.expanded
        self.original.set_text(self.draft if self.expanded else self.excerpt, muted=True)
        self.expand.setText(self.labels("collapse" if self.expanded else "expand"))
        self.content_changed.emit()

    def update_candidate(self, index, text, state):
        if 0 <= index < len(self.cards):
            self.cards[index].update(text, state)
            self.content_changed.emit()

    def content_height(self, width):
        target = max(1, width-self.layout().contentsMargins().left()-self.layout().contentsMargins().right()-14)
        measured = self.scroller.content.totalHeightForWidth(target)
        return max(self.minimumHeight(), 93+max(self.scroller.body.minimumSizeHint().height(), measured))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        elif event.text() and event.text() in "123456":
            self.replace_requested.emit(int(event.text())-1)
        else:
            super().keyPressEvent(event)
