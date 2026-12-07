"""The first-run scene selector and reusable scenario cards."""

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QButtonGroup, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget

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
        self.setObjectName("onboarding")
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
        hero = Glyph("scene_hero", colors["accent"], 67)
        stack.addWidget(hero, 0, Qt.AlignmentFlag.AlignHCenter)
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
        if colors["background"] == BRAND["midnight"]:
            self.setStyleSheet(self.styleSheet() + """
                #onboarding QPushButton[role="scene"] {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                        stop:0 #1b2b47, stop:.64 #142039, stop:1 #1a2851);
                    border-color: #2c3f67;
                }
                #onboarding QPushButton[role="scene"]:hover { border-color: #859ce5; }
                #onboarding QPushButton[role="scene"]:checked {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                        stop:0 #382462, stop:.56 #292448, stop:1 #3b2863);
                    border-color: #a86dff;
                }
                #onboarding QPushButton[role="primary"]:enabled {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 #a552ff, stop:.32 #8438f6, stop:1 #5d27e4);
                    border-color: #b472ff;
                }
            """)
            for widget, color, blur in ((hero, "#6754ef", 31), (self.start, "#612be2", 24)):
                glow = QGraphicsDropShadowEffect(widget)
                glow.setBlurRadius(blur)
                glow.setOffset(0, 3)
                glow.setColor(QColor(color))
                widget.setGraphicsEffect(glow)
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
        base = QLinearGradient(box.topLeft(), box.bottomRight())
        base.setColorAt(0, QColor("#101a39"))
        base.setColorAt(.45, QColor("#0c112b"))
        base.setColorAt(1, QColor("#181347"))
        painter.fillRect(box.adjusted(1, 1, -1, -1), base)
        paint_corner_light(painter, box, box.topLeft(), 1, "#1cbbff", "#253496")
        paint_corner_light(painter, box, box.bottomRight(), -1, "#a24fff", "#362999")
        title_bar = QLinearGradient(box.topLeft(), box.topRight())
        title_bar.setColorAt(0, QColor("#dd0e1b34"))
        title_bar.setColorAt(1, QColor("#ea10162d"))
        painter.fillRect(box.adjusted(1, 1, -1, 37 - box.height()), title_bar)

    def choose(self, key):
        self.selected = key
        self.start.setEnabled(True)


def paint_corner_light(painter, box, origin, direction, bright, reflected):
    def point(x, y):
        return origin + QPointF(direction * box.width() * x, direction * box.height() * y)

    center = point(.047, .17)
    ambient = QRadialGradient(center, box.width() * .36)
    ambient.setColorAt(0, QColor(reflected))
    ambient.setColorAt(1, QColor(Qt.GlobalColor.transparent))
    painter.setOpacity(.62)
    painter.fillRect(box, ambient)

    edge = QPainterPath(point(-.015, .305))
    edge.cubicTo(point(.042, .165), point(.119, .087), point(.247, -.005))
    ribbon = QPainterPath(edge)
    ribbon.lineTo(point(.31, -.003))
    ribbon.cubicTo(point(.171, .12), point(.081, .208), point(-.015, .45))
    ribbon.closeSubpath()
    glow = QRadialGradient(center, box.width() * .29)
    for distance, alpha in ((0, 255), (.35, 153), (1, 0)):
        shade = QColor(bright)
        shade.setAlpha(alpha)
        glow.setColorAt(distance, shade)
    painter.setOpacity(.27)
    painter.fillPath(ribbon, glow)
    for width, opacity in ((52, .022), (46, .026), (40, .031), (34, .039),
                           (28, .054), (22, .073), (16, .098), (10, .14), (5, .22), (1.2, .9)):
        painter.setOpacity(opacity)
        painter.setPen(QPen(glow, width))
        painter.drawPath(edge)
    painter.setOpacity(1)
