"""A single alpha-backed vector surface with three independent Qt button targets."""

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QToolTip

from ui_tokens import BRAND, CAPSULE_SIZE

from .components import Overlay, gradient, rounded
from .icons import paint_icon
from .theme import typography


class Segment(QAbstractButton):
    def __init__(self, capsule, name):
        super().__init__(capsule)
        self.capsule, self.name = capsule, name
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.pressed.connect(capsule.update)
        self.released.connect(capsule.update)

    def paintEvent(self, event):
        # The parent paints one continuous surface. This widget owns the accessible hit target.
        pass

    def hitButton(self, position):
        local = QPointF(self.mapToParent(position))
        return self.capsule.hit_path().contains(local)

    def enterEvent(self, event):
        self.update_hover(event.position().toPoint())
        super().enterEvent(event)

    def mouseMoveEvent(self, event):
        self.update_hover(event.position().toPoint())
        super().mouseMoveEvent(event)

    def update_hover(self, point):
        hovered = self.name if self.hitButton(point) else None
        if self.capsule.hovered != hovered:
            self.capsule.hovered = hovered
            self.capsule.update()

    def leaveEvent(self, event):
        if self.capsule.hovered == self.name:
            self.capsule.hovered = None
        self.capsule.update()
        super().leaveEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            if self.hitButton(event.pos()):
                QToolTip.showText(event.globalPos(), self.capsule.tooltip(self.name), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)


class Capsule(Overlay):
    activated = Signal(str)

    def __init__(self, labels, colors, *, width=CAPSULE_SIZE[0], height=CAPSULE_SIZE[1]):
        # Layout dimensions are logical pixels. The halo has its own alpha-only margin.
        super().__init__(colors, margin=7)
        self.labels = labels
        self.hovered = None
        self.busy = self.cooling = False
        self.segments = {}
        for name in ("voice", "optimize", "settings"):
            control = Segment(self, name)
            control.clicked.connect(lambda checked=False, name=name: self.activate(name))
            self.segments[name] = control
        self.localize(labels, colors)
        self.set_body_size(width, height)

    def activate(self, name):
        if name != "optimize" or not (self.busy or self.cooling):
            self.activated.emit(name)

    def localize(self, labels, colors):
        self.labels, self.colors = labels, colors
        self.setFont(typography(colors))
        for name, control in self.segments.items():
            control.setAccessibleName(labels(name))
            control.setAccessibleDescription(self.tooltip(name))
        self.update()

    def tooltip(self, name):
        if name == "voice":
            return self.labels("voice_unavailable")
        if name == "optimize" and self.busy:
            return self.labels("optimizing")
        if name == "optimize" and self.cooling:
            return self.labels("cooldown")
        return self.labels(name)

    def set_body_size(self, width, height):
        self.setFixedSize(width + 2*self.margin, height + 2*self.margin)
        self._position_segments()

    def hit_path(self):
        box = self.body_rect()
        return rounded(box, box.height() / 2)

    def _position_segments(self):
        box = self.body_rect().toRect()
        side = round(box.width() / 5)
        for name, offset, width in (("voice", 0, side), ("optimize", side, box.width()-2*side),
                                    ("settings", box.width()-side, side)):
            self.segments[name].setGeometry(box.x()+offset, box.y(), width, box.height())

    def resizeEvent(self, event):
        self._position_segments()
        super().resizeEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = self.body_rect().adjusted(.5, .5, -.5, -.5)
        scale = box.height() / 36
        rim = QLinearGradient(box.topLeft(), box.bottomRight())
        for position, color in ((0, BRAND["sky"]), (.48, BRAND["edge_mid"]), (1, BRAND["violet"])):
            rim.setColorAt(position, QColor(color))
        # Alpha feathers blend into the desktop. Drawing only on state changes
        # keeps the glow static and leaves the outside corners transparent.
        p.setBrush(Qt.BrushStyle.NoBrush)
        for width, opacity in ((12, 7), (10, 9), (8, 12), (6, 15), (4, 18)):
            halo = QLinearGradient(rim)
            for position, color in rim.stops():
                color.setAlpha(opacity)
                halo.setColorAt(position, color)
            p.setPen(QPen(halo, width))
            p.drawPath(self.hit_path())
        p.setPen(QPen(rim, max(1.05, 1.35*scale)))
        p.setBrush(gradient(box, BRAND["capsule_top"], BRAND["midnight"]))
        p.drawPath(rounded(box, box.height()/2))

        side = self.segments["voice"].width()
        divider = QColor("#687799")
        divider.setAlpha(139)
        cuts = (self.segments["optimize"].x(), self.segments["settings"].x())
        p.setPen(QPen(divider, .8))
        for x in cuts:
            p.drawLine(QPointF(x, box.top() + box.height()*.24), QPointF(x, box.bottom() - box.height()*.24))
        text_y = box.center().y()
        for name, icon in (("voice", "mic"), ("settings", "gear")):
            control = self.segments[name]
            inset = min(3.0, side*.1)
            center = control.x()+control.width()/2 + (inset if name == "voice" else -inset)
            if self.hovered == name or control.isDown():
                size = min(side-5, box.height()*.78)
                fill = BRAND["capsule_pressed"] if control.isDown() else BRAND["hover"]
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(fill))
                p.drawEllipse(QRectF(center-size/2, text_y-size/2, size, size))
            size = min(side-6, box.height()*.54)
            paint_icon(p, icon, QRectF(center-size/2, text_y-size/2, size, size),
                       BRAND["icon_disabled" if name == "voice" else "icon"])

        control = self.segments["optimize"]
        pad = max(3, box.height()*.13)
        action = QRectF(control.geometry()).adjusted(pad, box.height()*.14, -pad, -box.height()*.14)
        start = BRAND["capsule_pressed"] if control.isDown() else (
            BRAND["capsule_hover"] if self.hovered == "optimize" else BRAND["card"])
        action_rim = gradient(action, BRAND["edge_mid"], BRAND["violet"], horizontal=True)
        p.setPen(QPen(action_rim, max(.85, scale)))
        p.setBrush(gradient(action, start, BRAND["deep_violet"]))
        p.drawPath(rounded(action, action.height()/2))
        text = self.labels("optimize")
        mark = min(action.width()*.27, box.height()*.56)
        gap = max(3, box.height()*.12)
        font = self.font()
        pixel = max(7, round(box.height()*.37))
        font.setBold(True)
        while True:
            font.setPixelSize(pixel)
            metric = QFontMetrics(font)
            text_width = metric.horizontalAdvance(text)
            if pixel <= 7 or text_width + mark + gap <= action.width() - 8:
                break
            pixel -= 1
        start_x = (action.left()+action.right()-text_width-mark-gap)/2
        paint_icon(p, "brand", QRectF(start_x, text_y-mark/2, mark, mark), BRAND["snow"])
        p.setFont(font)
        p.setPen(QColor(BRAND["muted" if self.cooling else "snow"]))
        p.drawText(QPointF(start_x+mark+gap, text_y+(metric.ascent()-metric.descent())/2), text)
        if self.busy:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(BRAND["sky"]))
            p.drawEllipse(QPointF(action.right()-5, action.top()+5), 1.6, 1.6)
