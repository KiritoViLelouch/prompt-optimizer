"""Shared Qt controls and translucent surfaces."""

import sys

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAbstractTextDocumentLayout, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPalette,
    QPixmap, QRadialGradient, QPen, QTextDocument, QTextOption,
)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QStyle, QStyleOptionButton, QVBoxLayout, QWidget,
)

from ui_tokens import BRAND

from .icons import paint_icon
from .theme import application_palette, stylesheet, typography


def rounded(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path


def gradient(rect, a, b, *, horizontal=False):
    box = QRectF(rect)
    end = box.topRight() if horizontal else box.bottomRight()
    fill = QLinearGradient(box.topLeft(), end)
    fill.setColorAt(0, QColor(a))
    fill.setColorAt(1, QColor(b))
    return fill


def label(text, tone=None, *, title=False, word_wrap=True):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(word_wrap)
    if tone:
        widget.setProperty("tone", tone)
    if title:
        font = widget.font()
        font.setBold(True)
        widget.setFont(font)
    return widget


def button(text, callback, *, primary=False, check=None):
    control = QPushButton(text)
    control.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        control.setProperty("role", "primary")
    if check is not None:
        control.setCheckable(True)
        control.setChecked(check)
    control.clicked.connect(callback)
    return control


def button_icon(control, name, color, *, opacity=1.0):
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setOpacity(opacity)
    paint_icon(painter, name, QRectF(1, 1, 46, 46), color)
    painter.end()
    control.setIcon(QIcon(pixmap))
    control.setIconSize(QSize(15, 15))


class RowButton(QPushButton):
    """A button whose size comes from its icon and text layout."""

    def sizeHint(self):
        return self.layout().sizeHint() if self.layout() else super().sizeHint()

    def minimumSizeHint(self):
        return self.layout().minimumSize() if self.layout() else super().minimumSizeHint()


class Glyph(QWidget):
    def __init__(self, icon, color, size=26, parent=None):
        super().__init__(parent)
        self.icon, self.color = icon, color
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_icon(painter, self.icon, self.rect(), self.color)


class ProviderGlyph(Glyph):
    COLORS = {"opencode": "#4DAAF5", "gemini": "#4285F4", "openai": "#FAFAFF",
              "anthropic": "#D99A72", "deepseek": "#627EFF"}

    def __init__(self, provider, colors, size=24):
        super().__init__(provider, colors["accent"], size)
        self.active = False

    def set_provider(self, provider):
        if provider != self.icon:
            self.icon = provider
            self.update()

    def set_active(self, active):
        if active != self.active:
            self.active = active
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(1.0 if self.active else .50)
        paint_icon(painter, self.icon, self.rect(), self.COLORS[self.icon])


class IconButton(QPushButton):
    def __init__(self, icon, caption, colors, *, size=30):
        super().__init__()
        self.icon, self.colors = icon, colors
        self.setAccessibleName(caption)
        self.setToolTip(caption)
        self.setProperty("role", "subtle")
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.colors["text"] if self.underMouse() or self.property("bright_glyph") else self.colors["muted"]
        area = QRectF(self.rect())
        side = min(area.width(), area.height()) - 10
        if self.icon in ("overlay_close", "overlay_pin"):
            side = 11 if self.icon == "overlay_close" else 14
            color = self.colors["accent"] if self.isChecked() else self.colors["text"]
        icon = QRectF(0, 0, side, side)
        icon.moveCenter(area.center())
        if self.icon in ("overlay_close","overlay_pin"):
            icon.translate(self.property("optical_x") or 0,0)
        paint_icon(painter, self.icon, icon, color)


class TextBlock(QWidget):
    """Selectable actions use the original string; this view wraps even unbroken tokens."""

    def __init__(self, text, colors, *, muted=False, points=10):
        super().__init__()
        self.colors, self.muted = colors, muted
        self.document = QTextDocument(self)
        self.document.setDocumentMargin(0)
        self.document.setDefaultFont(typography(colors, points))
        options = QTextOption()
        options.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document.setDefaultTextOption(options)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.set_text(text, muted=muted)

    def set_text(self, text, *, muted=False):
        if self.accessibleName() == text and self.muted == muted and not self.document.isEmpty():
            return
        self.muted = muted
        self.document.setPlainText(text)
        self.setAccessibleName(text)
        self.updateGeometry()
        self.update()

    def heightForWidth(self, width):
        self.document.setTextWidth(max(1, width))
        return max(1, round(self.document.size().height() + .5))

    def sizeHint(self):
        return QSize(300, self.heightForWidth(300))

    def minimumSizeHint(self):
        return QSize(1, self.document.defaultFont().pointSize() + 2)

    def paintEvent(self, event):
        self.document.setTextWidth(self.width())
        painter = QPainter(self)
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette.setColor(QPalette.ColorRole.Text, QColor(self.colors["muted" if self.muted else "text"]))
        self.document.documentLayout().draw(painter, context)


class CheckBox(QCheckBox):
    """Checkbox that draws its own indicator and text.

    Drawing the label through CE_CheckBoxLabel placed the text at the position the style
    computed, which disagreed with the indicator box drawn here; on Windows the box then
    covered the first glyph, so "同模型简略" rendered as "模型简略". Painting both parts
    from one measured origin removes the discrepancy at any DPI or style.
    """

    INDICATOR = 18
    GAP = 8

    def __init__(self, caption, colors):
        super().__init__(caption)
        self.colors = colors
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self):
        metrics = self.fontMetrics()
        width = self.INDICATOR + self.GAP + metrics.horizontalAdvance(self.text()) + 2
        height = max(self.INDICATOR + 8, metrics.height() + 8)
        return QSize(width, height)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        c = self.colors
        enabled = self.isEnabled()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        size = self.INDICATOR
        box = QRectF(1, (self.height() - size) / 2.0, size - 2, size - 2)
        active = enabled and (self.hasFocus() or self.underMouse())
        edge = c["accent"] if active else c["border"]
        fill = c["active"] if self.isChecked() and enabled else c["shade"]
        painter.setPen(QPen(QColor(edge), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(box, 4, 4)

        if self.isChecked():
            mark = QPainterPath(QPointF(box.left() + box.width() * .23, box.center().y()))
            mark.lineTo(box.left() + box.width() * .43, box.top() + box.height() * .68)
            mark.lineTo(box.left() + box.width() * .77, box.top() + box.height() * .30)
            painter.setPen(QPen(QColor(c["accent"] if enabled else c["muted"]), 1.65,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(mark)

        left = box.right() + self.GAP
        painter.setPen(QColor(c["text"] if enabled else c["muted"]))
        painter.drawText(QRectF(left, 0, max(0.0, self.width() - left), self.height()),
                         int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                         self.text())


class ScrollPanel(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.body = QWidget()
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(0, 0, 6, 0)
        self.content.setSpacing(10)
        self.setWidget(self.body)


def section(title=None):
    frame = QFrame()
    frame.setObjectName("section")
    stack = QVBoxLayout(frame)
    stack.setContentsMargins(13, 11, 13, 11)
    stack.setSpacing(7)
    if title is not None:
        stack.addWidget(label(title, "accent", title=True))
    return frame, stack


def glossy_edge(painter, box, radius, *, strong=False):
    """Use a narrow spectral edge with a controlled alpha falloff."""
    path = rounded(box, radius)
    stops = ((0, "#9daaff"), (.23, "#53a5fb"), (.49, "#b3bdff"),
             (.76, "#8065f5"), (1, "#e17bff"))
    for width, opacity in ((9, 8), (6, 15), (3, 30), (1.15 if strong else 1, 218)):
        rim = QLinearGradient(box.bottomLeft(), box.topRight())
        for position, color in stops:
            tint = QColor(color)
            tint.setAlpha(opacity if strong or width < 2 else round(opacity * .6))
            rim.setColorAt(position, tint)
        painter.setPen(QPen(rim, width))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)


class SurfacePanel(QFrame):
    """Paint local highlights without making the contents or hit areas translucent."""

    def __init__(self, colors, kind):
        super().__init__()
        self.colors, self.kind = colors, kind
        self.emphasized = kind == "banner"
        self.flat = False

    def set_flat(self, flat):
        if flat != self.flat:
            self.flat = flat
            self.update()

    def set_emphasis(self, value):
        if value != self.emphasized:
            self.emphasized = value
            self.update()

    def paintEvent(self, event):
        if self.flat:
            return
        box = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        dark = self.colors["background"] == BRAND["midnight"]
        path = rounded(box, 10)
        painter.setPen(QPen(QColor(self.colors["border"]), 1))
        painter.setBrush(gradient(box, self.colors["surface2"], self.colors["background"]))
        painter.drawPath(path)
        if dark and self.emphasized:
            painter.save()
            painter.setClipPath(path)
            for point, color in ((box.topLeft(), "#388ce6"), (box.topRight(), "#812df6")):
                sheen = QRadialGradient(point, box.width() * .66)
                shade = QColor(color)
                shade.setAlpha(58 if self.kind == "banner" else 35)
                sheen.setColorAt(0, shade)
                shade.setAlpha(0)
                sheen.setColorAt(1, shade)
                painter.fillRect(box, sheen)
            if self.kind == "banner":
                wave = QPainterPath()
                wave.moveTo(box.left() + box.width()*.52, box.bottom()+3)
                wave.cubicTo(box.left() + box.width()*.72, box.top() + box.height()*.02,
                             box.left() + box.width()*.82, box.bottom() + box.height()*.46,
                             box.right() - box.width()*.018, box.top()-2)
                sheen = QLinearGradient(box.center(), box.topRight())
                sheen.setColorAt(0, QColor("#00508cfa"))
                sheen.setColorAt(.45, QColor("#b94b79ff"))
                sheen.setColorAt(1, QColor("#fda158e8"))
                for width, opacity in ((14, .13), (8, .24), (3, .5), (1, .85)):
                    painter.setPen(QPen(sheen, width))
                    painter.setOpacity(opacity)
                    painter.drawPath(wave)
            painter.restore()
            glossy_edge(painter, box, 10, strong=self.kind != "banner")


class Heading(QWidget):
    moved = Signal(QPointF)
    position_reset = Signal()

    def __init__(self, title, subtitle, labels, colors, dismiss, *, compact=False, inline=False, window_buttons=False):
        super().__init__()
        self._pointer = None
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.mark = Glyph("stars", colors["text"], 22 if compact else 30)
        row.addWidget(self.mark)
        column = QHBoxLayout() if inline else QVBoxLayout()
        column.setSpacing(8 if inline else 2)
        name = label(title, title=True)
        font = typography(colors, 11 if compact else 15)
        font.setBold(True)
        name.setFont(font)
        column.addWidget(name)
        self.title_label = name
        self.subtitle = label(subtitle or "", "muted")
        self.caption_layout = column
        self.subtitle.setVisible(bool(subtitle))
        if inline:
            self.subtitle.setProperty("role", "model_badge")
            self.subtitle.setContentsMargins(6, 3, 6, 3)
        column.addWidget(self.subtitle)
        if inline:
            column.addStretch()
        row.addLayout(column, 1)
        if window_buttons:
            minimize = IconButton("minimize", labels("minimize"), colors, size=24)
            maximize = IconButton("maximize", labels("maximize"), colors, size=24)
            minimize.clicked.connect(lambda: self.window().showMinimized())
            maximize.clicked.connect(self.toggle_maximize)
            row.addWidget(minimize)
            row.addWidget(maximize)
        close = IconButton("close", labels("close"), colors)
        self.close_button = close
        close.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        close.clicked.connect(dismiss)
        row.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.setCursor(Qt.CursorShape.SizeAllCursor)

    def toggle_maximize(self):
        window = self.window()
        (window.showNormal if window.isMaximized() else window.showMaximized)()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pointer = event.globalPosition()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._pointer is not None:
            self.moved.emit(event.globalPosition() - self._pointer)
            self._pointer = event.globalPosition()

    def mouseReleaseEvent(self, event):
        self._pointer = None

    def mouseDoubleClickEvent(self, event):
        self.position_reset.emit()


class Overlay(QWidget):
    """Alpha-backed tool window with a shared dark/light panel treatment."""

    def __init__(self, colors, *, passive=True, margin=10, ambient=False):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        if passive:
            flags |= Qt.WindowType.WindowDoesNotAcceptFocus
        super().__init__(None, flags)
        self.colors, self.passive, self.margin = colors, passive, margin
        self.ambient = ambient
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if passive:
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFont(typography(colors))
        self.setPalette(application_palette(colors))
        self.setStyleSheet(stylesheet(colors))

    def body_rect(self):
        return QRectF(self.rect()).adjusted(self.margin, self.margin, -self.margin, -self.margin)

    def hit_path(self):
        return rounded(self.body_rect(), 17)

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and self.passive:
            from .windows import passive_event
            result = passive_event(self, message)
            if result is not None:
                return True, result
        return super().nativeEvent(event_type, message)

    def paintEvent(self, event):
        box = self.body_rect()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for pad, opacity in ((7, 16), (5, 24), (3, 34)):
            shadow = QColor(BRAND["window_shadow"])
            shadow.setAlpha(opacity)
            painter.fillPath(rounded(box.adjusted(-pad, -pad, pad, pad + 2), 17 + pad), shadow)
        rim = (gradient(box, BRAND["edge_mid"], BRAND["violet"], horizontal=True)
               if self.colors["background"] == BRAND["midnight"] else QColor(self.colors["border"]))
        painter.setPen(QPen(rim, 1))
        painter.setBrush(gradient(box, self.colors["surface"], self.colors["background"]))
        painter.drawPath(self.hit_path())
        if self.colors["background"] == BRAND["midnight"]:
            painter.save()
            painter.setClipPath(self.hit_path())
            for point, color in ((box.topLeft(), BRAND["sky"]), (box.bottomRight(), BRAND["violet"])):
                glow = QRadialGradient(point, box.width() * .49)
                shade = QColor(color)
                shade.setAlpha(64 if self.ambient else 35)
                glow.setColorAt(0, shade)
                shade.setAlpha(0)
                glow.setColorAt(1, shade)
                painter.fillRect(box, glow)
            painter.restore()
            glossy_edge(painter, box, 17, strong=not self.ambient)

    def reveal(self):
        self.show()
        if QApplication.platformName() != "offscreen":
            self.raise_()
