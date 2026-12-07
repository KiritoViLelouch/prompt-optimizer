"""Optical measurements for the two everyday overlay surfaces, in device-independent pixels."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import QPushButton

from .components import TextBlock, button_icon
from .icons import paint_icon
from .overlay_material import button_surface
from ui_tokens import BRAND


CONTROL_LAYOUT = """
    QPushButton[role="overlay_model"] {padding: 0 3px; min-height: 0; text-align: center;}
    QPushButton#overlay_pin, QPushButton#overlay_close {min-height: 0; padding: 0;}
    QPushButton[role="overlay_chip"] {min-height: 0; padding: 0 6px; border-radius: 10px;}
    QComboBox[role="overlay_depth"] {min-height: 0; padding-top: 0; padding-bottom: 0;}
    QPushButton#overlay_regenerate, QPushButton#overlay_replace_wide {min-height: 0; padding: 0;}
"""


def face(family, pixels, weight=400, spacing=0):
    f=QFont(family)
    f.setPixelSize(pixels)
    f.setWeight(QFont.Weight(weight))
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


class GlassButton(QPushButton):
    def __init__(self, picker, kind, caption="", glyph=None, callback=None):
        super().__init__(caption)
        self.picker, self.kind, self.glyph = picker, kind, glyph
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if glyph:
            button_icon(self, glyph, picker.colors["text"])
        if callback:
            self.clicked.connect(callback)

    def paintEvent(self, event):
        if self.picker.mode not in ("compact","adjust") or self.picker.colors["background"] != BRAND["midnight"]:
            return super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        if not self.isEnabled():
            p.setOpacity(.43)
        button_surface(p, self.rect(), self.kind, self.underMouse(), self.isDown(), self.hasFocus(),
                       expanded=self.picker.mode=="adjust")
        small = self.picker.mode=="compact"
        if self.kind=="model":
            f=self.font()
        else:
            f=face("Microsoft YaHei UI", 12 if self.kind != "chip" else 11, 600 if self.kind in ("chip","primary") else 500)
        p.setFont(f)
        text=self.text()
        glyph=self.glyph
        side=(13 if small else 14) if self.kind=="model" else (14 if small else 15)
        gap=(4 if self.kind=="model" else 7) if text and glyph else 0
        tw=p.fontMetrics().horizontalAdvance(text)
        left=(self.width()-tw-gap-(side if glyph else 0))*.5
        if glyph:
            paint_icon(p,glyph,QRectF(left,(self.height()-side)*.5,side,side),"#fbfaff")
            left+=side+gap
        if text:
            p.setPen(QColor("#faf8ff"))
            p.drawText(QRectF(left,0,tw+1,self.height()),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,text)


class OverlayResult(TextBlock):
    def __init__(self, colors):
        self.presentation = None
        super().__init__("", colors, points=10)
        self.standard_font = self.document.defaultFont()

    def set_presentation(self, mode):
        if self.presentation == mode:
            return
        self.presentation = mode
        self.document.setDefaultFont(
            face("Microsoft YaHei UI", 12, spacing=.64) if mode == "compact" else
            face("Microsoft YaHei UI", 13, spacing=.23) if mode == "adjust" else self.standard_font)
        self.apply_leading()
        self.updateGeometry()
        self.update()

    def apply_leading(self):
        fmt = QTextBlockFormat()
        if self.presentation:
            fmt.setLineHeight(20, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        cursor = QTextCursor(self.document)
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.setBlockFormat(fmt)

    def set_text(self, text, *, muted=False):
        changed = text != self.accessibleName()
        super().set_text(text, muted=muted)
        if changed and self.presentation:
            self.apply_leading()


def arrange(view, mode):
    """Fit chrome to the fixed reference. The content column and scroll area keep their normal layout."""
    adjust = mode == "adjust"
    surface = mode in ("compact", "adjust")
    single = adjust or (mode == "compact" and len(view.cards) == 1)
    view.divider.setVisible(single)
    view.pin_button.setVisible(surface)
    view.head.close_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    if surface:
        view.layout().setContentsMargins(16, 10, 16, 23 if adjust else 21)
        view.layout().setSpacing(0)
        head = view.head
        head.setFixedHeight(40 if adjust else 38)
        head.layout().setSpacing(7 if adjust else 6)
        head.layout().setAlignment(head.close_button, Qt.AlignmentFlag.AlignVCenter)
        head.mark.setFixedSize(21 if adjust else 20, 21 if adjust else 20)
        head.title_label.setWordWrap(False)
        head.title_label.setFont(face("Microsoft YaHei UI", 15 if adjust else 14, 500))
        head.caption_layout.setSpacing(11)
        head.layout().setContentsMargins(12 if adjust else 11, 0, 2 if adjust else 0, 0)
        head.mark.icon = "overlay_star"
        head.close_button.icon = "overlay_close"
        head.close_button.setProperty("optical_x",-.5 if adjust else 2)
        view.pin_button.setProperty("optical_x",2 if adjust else 3.5)
        view.divider.setFixedSize(1, 14 if adjust else 13)
        head.close_button.setFixedSize(28, 26)
    else:
        view.head.mark.icon = "stars"
        view.head.close_button.icon = "close"
        view.layout().setContentsMargins(20,14,20,14)
        view.layout().setSpacing(5)
        view.head.setMinimumHeight(0)
        view.head.setMaximumHeight(16777215)
        view.head.layout().setContentsMargins(0,0,0,0)
        view.head.layout().setSpacing(6)
        view.head.layout().setAlignment(view.head.close_button,Qt.AlignmentFlag.AlignTop)
        view.head.mark.setFixedSize(22,22)
        view.head.title_label.setFont(view.standard_title_font)
        view.head.title_label.setWordWrap(True)
        view.head.caption_layout.setSpacing(8)
        view.head.close_button.setFixedSize(30,30)
        view.head.close_button.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
    if not adjust and getattr(view,"_last_optical_mode",None)=="adjust":
        view.chip_row.setSpacing(5)
        for chip in view.chips.values():
            chip.setProperty("role","chip")
            chip.setMinimumSize(0,0)
            chip.setMaximumSize(16777215,16777215)
            chip.style().unpolish(chip)
            chip.style().polish(chip)
        view.feedback.setFont(view.standard_feedback_font)
        view.feedback.counter.setStyleSheet(view.standard_counter_style)
        view.feedback_layout.setSpacing(5)
        view.adjust_footer.layout().setContentsMargins(0,8,0,0)
        view.adjust_footer.layout().setSpacing(-1)
    view._last_optical_mode = mode
    view.feedback.set_hint(view.labels("overlay_feedback_hint" if adjust else "feedback_hint"),
                           adjust and view.colors["background"]==BRAND["midnight"])
    for card in view.cards:
        card.content.set_presentation(mode if single else None)
    if not single:
        return
    card = view.cards[view.current]
    view.scroller.content.setContentsMargins(0,0,0,0)
    layout = card.frame.layout()
    if adjust:
        layout.setContentsMargins(6,0,6,0)
        layout.setSpacing(10)
        card.content_holder.layout().setContentsMargins(8,0,8,0)
        view.feedback_layout.setContentsMargins(0,0,0,0)
        view.feedback_layout.setSpacing(7)
        view.feedback.setFixedHeight(44)
        view.feedback.setFont(face("Microsoft YaHei UI",11))
        view.feedback.counter.setStyleSheet("background:transparent; font-size:9px; color:#b4bbd5;" if
                                           view.colors["background"]==BRAND["midnight"] else "background:transparent; font-size:9px;")
        for key, chip in view.chips.items():
            chip.setProperty("role","overlay_chip")
            chip.setFixedHeight(21)
            chip.setMinimumWidth(66 if key=="steps" else 56)
        view.chip_row.setSpacing(10)
        view.adjust_footer.layout().setContentsMargins(0,9,0,0)
        view.adjust_footer.layout().setSpacing(11)
        view.adjust_depth.setFixedSize(max(112,view.adjust_depth.fontMetrics().horizontalAdvance(view.labels("deep"))+46),30)
        view.adjust_generate.setFixedSize(max(86,view.adjust_generate.sizeHint().width()),30)
        view.adjust_replace.setFixedSize(max(82,view.adjust_replace.sizeHint().width()),30)
    else:
        layout.setContentsMargins(5,5,5,0)
        card.content_holder.layout().setContentsMargins(8,0,6,0)
        layout.setSpacing(11)
        card.footer.layout().setSpacing(9)

