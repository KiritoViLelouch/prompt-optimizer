"""The first-run scene selector and reusable scenario cards."""

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui_tokens import BRAND

from .components import Glyph, Heading, Overlay, RowButton, ScrollPanel, button, button_icon, label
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
        row.setContentsMargins(15, 8, 15, 8)
        row.setSpacing(13)
        tile = QFrame()
        tile.setObjectName("scene_icon")
        tile.setFixedSize(39, 35)
        tile_row = QHBoxLayout(tile)
        tile_row.setContentsMargins(0, 0, 0, 0)
        tint = BRAND["sky"] if key in {"everyday", "writing"} else colors["accent"]
        tile_row.addWidget(Glyph(icon, tint, 23), 0, Qt.AlignmentFlag.AlignCenter)
        row.addWidget(tile)
        column = QVBoxLayout()
        column.setSpacing(2)
        column.addWidget(label(title, title=True))
        column.addWidget(label(note, "muted"))
        row.addLayout(column, 1)
        mark = Glyph("selected" if card.isChecked() else "circle", colors["accent"], 18)
        row.addWidget(mark)
        for child in card.findChildren(Glyph) + card.findChildren(QLabel) + [tile]:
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
        body.setContentsMargins(23, 13, 23, 20)
        body.setSpacing(4)
        heading = Heading(self.windowTitle(), None, labels, colors, self.close, compact=True, window_buttons=True)
        heading.moved.connect(lambda delta: self.move(self.pos() + delta.toPoint()))
        body.addWidget(heading)
        scroll = ScrollPanel()
        body.addWidget(scroll)
        self.strip = QWidget()
        scroll.content.addWidget(self.strip, 0, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        scroll.content.addStretch()
        stack = QVBoxLayout(self.strip)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(6)
        stack.addWidget(Glyph("scene_hero", colors["accent"], 67), 0, Qt.AlignmentFlag.AlignHCenter)
        title = label(labels("choose_scenario"), title=True)
        font = typography(colors, 21)
        font.setBold(True)
        title.setFont(font)
        for line in (title, label(labels("choose_note"), "muted")):
            line.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stack.addWidget(line)
        stack.addSpacing(8)
        self.group = scenario_cards(stack, labels, colors, None, self.choose)
        self.start = button(labels("start"), lambda: self.started.emit(self.selected), primary=True)
        self.start.setEnabled(False)
        self.start.setFixedHeight(42)
        button_icon(self.start, "right", colors["on_action"])
        self.start.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        stack.addSpacing(7)
        stack.addWidget(self.start)
        hint = label(labels("scenario_note"), "muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stack.addWidget(hint)

    def resizeEvent(self, event):
        self.strip.setFixedWidth(min(488, max(200, round(event.size().width() * .65))))
        super().resizeEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.colors["background"] != BRAND["midnight"]:
            return
        box = self.body_rect()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipPath(self.hit_path())
        width, height = box.width(), box.height()
        corners = ((box.topLeft(), 1, "#239afa"), (box.bottomRight(), -1, "#943ff3"))
        for origin, sign, color in corners:
            def point(x, y):
                return origin + QPointF(sign * width * x, sign * height * y)

            arc = QPainterPath(point(-.015, .30))
            arc.cubicTo(point(.045, .15), point(.105, .067), point(.24, -.012))
            glow = QRadialGradient(point(.043, .125), min(width, height) * .33)
            for distance, opacity in ((0, 190), (.45, 93), (1, 0)):
                shade = QColor(color)
                shade.setAlpha(opacity)
                glow.setColorAt(distance, shade)
            for thickness, opacity in ((21, .16), (10, .32), (3, .65), (1, 1)):
                painter.setOpacity(opacity)
                painter.setPen(QPen(glow, thickness))
                painter.drawPath(arc)

    def choose(self, key):
        self.selected = key
        self.start.setEnabled(True)
