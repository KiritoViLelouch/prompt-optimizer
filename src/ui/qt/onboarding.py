"""The first-run scene selector and reusable scenario cards."""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QStackedWidget, QVBoxLayout, QWidget,
)

from ui_tokens import BRAND

from .components import Glyph, Heading, Overlay, RowButton, ScrollPanel, button, button_icon, label, rounded
from .design import SCENARIO_CARDS, scenario_labels
from .icons import paint_icon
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
        row.setContentsMargins(15, 7, 15, 7)
        row.setSpacing(13)
        tile = QFrame()
        tile.setObjectName("scene_icon")
        tile.setProperty("tone", "cyan" if key in {"everyday", "writing"} else "violet")
        tile.setFixedSize(39, 35)
        tile_row = QHBoxLayout(tile)
        tile_row.setContentsMargins(0, 0, 0, 0)
        tint = BRAND["sky"] if key in {"everyday", "writing"} else colors["accent"]
        tile_row.addWidget(Glyph(icon, tint, 23), 0, Qt.AlignmentFlag.AlignCenter)
        row.addWidget(tile)
        separator = QFrame()
        separator.setObjectName("scene_divider")
        separator.setFixedSize(1, 31)
        separator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(separator)
        column = QVBoxLayout()
        column.setSpacing(2)
        title_label = label(title, title=True)
        font = typography(colors, 11)
        font.setBold(True)
        title_label.setFont(font)
        column.addWidget(title_label)
        column.addWidget(label(note, "muted"))
        row.addLayout(column, 1)
        mark = Glyph("scene_selected" if card.isChecked() else "circle", colors["accent"], 19)
        row.addWidget(mark)
        for child in card.findChildren(Glyph) + card.findChildren(QLabel) + [tile]:
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        card.toggled.connect(lambda checked, mark=mark: select_mark(mark, checked))
        card.clicked.connect(lambda checked, key=key: choose(key) if checked else None)
        group.addButton(card)
        layout.addWidget(card)
    return group


def select_mark(mark, checked):
    mark.icon = "scene_selected" if checked else "circle"
    mark.update()


class SceneHero(Glyph):
    def __init__(self, colors):
        super().__init__("scene_hero", colors["accent"], 88)
        self.setFixedHeight(63)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_icon(painter, self.icon, QRectF(0, -12, self.width(), self.width()), self.color)


class Onboarding(Overlay):
    started = Signal(str, str)

    def __init__(self, labels, colors):
        super().__init__(colors, passive=False, ambient=True)
        self.setWindowTitle("Prompt Optimizer 2.1")
        self.setObjectName("onboarding")
        self.selected = None
        self.mode = None
        body = QVBoxLayout(self)
        body.setContentsMargins(23, 13, 23, 20)
        body.setSpacing(4)
        heading = Heading(self.windowTitle(), None, labels, colors, self.close, compact=True, window_buttons=True)
        heading.mark.icon = "app_star"
        heading.mark.setFixedSize(27, 27)
        heading.title_label.setTextFormat(Qt.TextFormat.RichText)
        brand_font = typography(colors, 10)
        brand_font.setBold(True)
        heading.title_label.setFont(brand_font)
        version_color = "#8067f4" if colors["background"] == BRAND["midnight"] else colors["accent"]
        heading.title_label.setText(f'Prompt Optimizer <span style="color:{version_color}">2.1</span>')
        heading.moved.connect(lambda delta: self.move(self.pos() + delta.toPoint()))
        body.addWidget(heading)
        scroll = ScrollPanel()
        body.addWidget(scroll)
        self.pages = QStackedWidget()
        scroll.content.addWidget(self.pages, 0, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        scroll.content.addStretch()
        main_page = QWidget()
        self.pages.addWidget(main_page)
        stack = QVBoxLayout(main_page)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(6)
        hero = SceneHero(colors)
        stack.addWidget(hero, 0, Qt.AlignmentFlag.AlignHCenter)
        title = label(labels("choose_scenario"), title=True)
        font = typography(colors, 22)
        font.setBold(True)
        title.setFont(font)
        for line in (title, label(labels("choose_note"), "muted")):
            line.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stack.addWidget(line)
        stack.addSpacing(3)
        self.group = scenario_cards(stack, labels, colors, None, self.choose)
        self.start = button(labels("onboarding_continue"), lambda: self.pages.setCurrentIndex(1), primary=True)
        self.start.setObjectName("scene_continue")
        self.start.setEnabled(False)
        self.start.setFixedHeight(42)
        button_icon(self.start, "arrow_right", colors["on_action"])
        start_font = typography(colors, 12)
        start_font.setBold(True)
        self.start.setFont(start_font)
        self.start.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        stack.addSpacing(7)
        stack.addWidget(self.start)
        if colors["background"] == BRAND["midnight"]:
            self.setStyleSheet(self.styleSheet() + """
                #onboarding QPushButton[role="scene"] {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                        stop:0 #192842, stop:.61 #172541, stop:1 #15213c);
                    border-color: #293a59;
                }
                #onboarding QPushButton[role="scene"]:hover { border-color: #859ce5; }
                #onboarding QPushButton[role="scene"]:checked {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                        stop:0 #322650, stop:.62 #2e2556, stop:1 #2b224b);
                    border-color: #9e63f2;
                }
                #onboarding QFrame#scene_divider { background: #465879; border: none; }
                #onboarding QPushButton[role="scene"]:checked QFrame#scene_divider { background: #7858bc; }
                #onboarding QFrame#scene_icon[tone="cyan"] {
                    background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #203a5b,stop:1 #172b4a);
                    border-color: transparent;
                }
                #onboarding QFrame#scene_icon[tone="violet"] {
                    background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #403575,stop:1 #262858);
                    border-color: transparent;
                }
                #onboarding QPushButton#scene_continue { min-height: 28px; max-height: 28px; }
                #onboarding QPushButton[role="primary"]:enabled {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 #934bff, stop:.18 #8841fb, stop:.42 #7c3cf7, stop:1 #6631f0);
                    border-color: #a96af5;
                }
            """)
            for widget, color, blur in ((hero, "#385cee", 34), (self.start, "#5521d4", 28)):
                glow = QGraphicsDropShadowEffect(widget)
                glow.setBlurRadius(blur)
                glow.setOffset(0, 3)
                glow.setColor(QColor(color))
                widget.setGraphicsEffect(glow)
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(Glyph("gear", colors["muted"], 14))
        footer.addWidget(label(labels("scenario_note"), "muted", word_wrap=False))
        footer.addStretch()
        stack.addLayout(footer)
        self.build_mode_page(labels, colors)

    def build_mode_page(self, labels, colors):
        page = QWidget()
        stack = QVBoxLayout(page)
        stack.setContentsMargins(0, 4, 0, 14)
        stack.setSpacing(12)
        stack.addStretch()
        stack.addWidget(Glyph("layers", colors["accent"], 52), 0, Qt.AlignmentFlag.AlignHCenter)
        title = label(labels("overlay_open_mode"), title=True)
        font = typography(colors, 19)
        font.setBold(True)
        title.setFont(font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stack.addWidget(title)
        stack.addSpacing(10)
        self.mode_buttons = {}
        modes = QButtonGroup(page)
        for mode, name, description, glyph in (
            ("compact", "overlay_compact", "onboarding_compact_note", "collapse"),
            ("adjust", "overlay_expanded", "onboarding_expanded_note", "expand"),
        ):
            card = RowButton()
            card.setProperty("role", "scene")
            card.setCheckable(True)
            card.setAccessibleName(labels(name))
            row = QHBoxLayout(card)
            row.setContentsMargins(16, 11, 16, 11)
            row.addWidget(Glyph(glyph, colors["accent"], 28))
            text = QVBoxLayout()
            text.setSpacing(4)
            text.addWidget(label(labels(name), title=True))
            text.addWidget(label(labels(description), "muted"))
            row.addLayout(text, 1)
            mark = Glyph("circle", colors["accent"], 18)
            row.addWidget(mark)
            for child in card.findChildren(Glyph) + card.findChildren(QLabel):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            card.toggled.connect(lambda checked, mark=mark: select_mark(mark, checked))
            card.clicked.connect(lambda _checked, mode=mode: self.choose_mode(mode))
            modes.addButton(card)
            self.mode_buttons[mode] = card
            stack.addWidget(card)
        previous = button(labels("onboarding_back"), lambda: self.pages.setCurrentIndex(0))
        self.finish = button(labels("start"), lambda: self.started.emit(self.selected, self.mode), primary=True)
        self.finish.setEnabled(False)
        actions = QHBoxLayout()
        actions.addWidget(previous)
        actions.addWidget(self.finish, 1)
        stack.addLayout(actions)
        stack.addStretch()
        self.pages.addWidget(page)

    def choose_mode(self, mode):
        self.mode = mode
        self.finish.setEnabled(True)

    def resizeEvent(self, event):
        self.pages.setFixedWidth(min(478, max(200, round(event.size().width() * .64))))
        super().resizeEvent(event)

    def paintEvent(self, event):
        if self.colors["background"] != BRAND["midnight"]:
            super().paintEvent(event)
            return
        box = self.body_rect()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = self.hit_path()
        for spread, alpha in ((8, 10), (5, 16), (2, 25)):
            painter.fillPath(rounded(box.adjusted(-spread, -spread, spread, spread), 17 + spread),
                             QColor(9, 8, 34, alpha))
        painter.save()
        painter.setClipPath(path)
        base = QLinearGradient(box.topLeft(), box.bottomRight())
        base.setColorAt(0, QColor("#0a1736"))
        base.setColorAt(.43, QColor("#0a0f2a"))
        base.setColorAt(1, QColor("#15113c"))
        painter.fillRect(box, base)
        paint_corner_light(painter, box, box.topLeft(), 1, "#0dc7ff", "#102f82")
        paint_corner_light(painter, box, box.bottomRight(), -1, "#a145ff", "#321855")
        title_bar = QLinearGradient(box.topLeft(), box.topRight())
        title_bar.setColorAt(0, QColor("#dd0e1b34"))
        title_bar.setColorAt(1, QColor("#ea10162d"))
        painter.fillRect(box.adjusted(1, 1, -1, 37 - box.height()), title_bar)
        painter.restore()
        rim = QLinearGradient(box.topLeft(), box.bottomRight())
        rim.setColorAt(0, QColor("#309de7"))
        rim.setColorAt(.38, QColor("#394a83"))
        rim.setColorAt(1, QColor("#4a4678"))
        painter.setPen(QPen(rim, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def choose(self, key):
        self.selected = key
        self.start.setEnabled(True)


def paint_corner_light(painter, box, origin, direction, bright, reflected):
    def point(x, y):
        return origin + QPointF(direction * box.width() * x, direction * box.height() * y)

    center = point(.050, .16)
    ambient = QRadialGradient(center, box.width() * .31)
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
    glow = QRadialGradient(center, box.width() * .23)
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
