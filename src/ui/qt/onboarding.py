"""The first-run scene selector and reusable scenario cards."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QVBoxLayout

from .components import Glyph, Heading, Overlay, RowButton, ScrollPanel, button, label
from .design import SCENARIO_CARDS, scenario_labels
from .theme import typography


def scenario_cards(layout, labels, colors, selected, choose):
    group = QButtonGroup(layout.parentWidget())
    for key in SCENARIO_CARDS:
        icon, title, note = scenario_labels(labels, key)
        card = RowButton()
        card.setAccessibleName(title)
        card.setCheckable(True)
        card.setChecked(key == selected)
        card.setProperty("role", "scene")
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(card)
        row.setContentsMargins(12, 8, 12, 8)
        row.addWidget(Glyph(icon, colors["accent"], 24))
        column = QVBoxLayout()
        column.setSpacing(2)
        column.addWidget(label(title, title=True))
        column.addWidget(label(note, "muted"))
        row.addLayout(column, 1)
        mark = Glyph("selected" if card.isChecked() else "circle", colors["accent"], 18)
        row.addWidget(mark)
        for child in card.findChildren(Glyph) + card.findChildren(QLabel):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        card.toggled.connect(lambda checked, mark=mark: select_mark(mark, checked))
        card.clicked.connect(lambda checked, key=key: choose(key) if checked else None)
        group.addButton(card)
        layout.addWidget(card)
    return group


def select_mark(mark, checked):
    mark.icon = "selected" if checked else "circle"
    mark.update()


class Onboarding(Overlay):
    started = Signal(str)

    def __init__(self, labels, colors):
        super().__init__(colors, passive=False, ambient=True)
        self.setWindowTitle("Prompt Optimizer 2.1")
        self.selected = None
        body = QVBoxLayout(self)
        body.setContentsMargins(23, 19, 23, 20)
        heading = Heading(self.windowTitle(), None, labels, colors, self.close)
        heading.moved.connect(lambda delta: self.move(self.pos() + delta.toPoint()))
        body.addWidget(heading)
        scroll = ScrollPanel()
        body.addWidget(scroll)
        stack = scroll.content
        stack.setContentsMargins(23, 6, 23, 0)
        stack.addWidget(Glyph("brand", colors["accent"], 52), 0, Qt.AlignmentFlag.AlignHCenter)
        title = label(labels("choose_scenario"), title=True)
        font = typography(colors, 17)
        font.setBold(True)
        title.setFont(font)
        for line in (title, label(labels("choose_note"), "muted")):
            line.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stack.addWidget(line)
        self.group = scenario_cards(stack, labels, colors, None, self.choose)
        self.start = button(labels("start"), lambda: self.started.emit(self.selected), primary=True)
        self.start.setEnabled(False)
        stack.addWidget(self.start)
        hint = label(labels("scenario_note"), "muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stack.addWidget(hint)

    def choose(self, key):
        self.selected = key
        self.start.setEnabled(True)
