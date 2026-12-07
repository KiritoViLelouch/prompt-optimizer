"""Cached, text-free optical layers for the small dark overlay."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from .components import rounded

ASSETS = Path(__file__).with_name("assets")


@lru_cache(maxsize=5)
def material_file(name):
    pix = QPixmap(str(ASSETS / name))
    if pix.isNull():
        raise RuntimeError("Missing overlay material " + name)
    return pix


def paint_surface(widget, painter):
    """Only one frame per live picker. No new blur or resampling during streaming."""
    box = widget.body_rect()
    dpr = widget.devicePixelRatioF()
    expanded = widget.mode == "adjust"
    key = (widget.width(), widget.height(), dpr, expanded)
    cached = getattr(widget, "_surface_cache", None)
    if cached is None or cached[0] != key:
        image = QImage(round(widget.width()*dpr),round(widget.height()*dpr),QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(dpr)
        image.fill(Qt.GlobalColor.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        ratio = 374/759 if expanded else 352/748
        header = 74*ratio
        path = rounded(box, (28 if expanded else 27)*ratio)
        p.save()
        p.setClipPath(path)
        atlas = material_file("overlay-fields.png")
        offset = 26 if expanded else 0
        for dst,sy in ((QRectF(box.x(),box.y(),box.width(),header),offset),
                       (QRectF(box.x(),box.y()+header,box.width(),box.height()-header),offset+13)):
            p.setOpacity(.82 if sy==offset else .74)
            p.drawPixmap(dst,atlas,QRectF(0,sy,27,13))
        p.restore()
        rim = material_file("overlay-rim-R1.png" if expanded else "overlay-rim-R0.png")
        pad = 20*ratio
        rect = box.adjusted(-pad,-pad,pad,pad)
        # Preserve both corners and the header/body junction on the side pieces.
        sx=(0,62,rim.width()-62,rim.width())
        sy=(0,99,rim.height()-57,rim.height())
        dx=(rect.left(),rect.left()+62*ratio,rect.right()-62*ratio,rect.right())
        dy=(rect.top(),rect.top()+99*ratio,rect.bottom()-57*ratio,rect.bottom())
        for row in range(3):
            for col in range(3):
                if row==1 and col==1:continue
                p.drawPixmap(QRectF(dx[col],dy[row],dx[col+1]-dx[col],dy[row+1]-dy[row]),rim,
                             QRectF(sx[col],sy[row],sx[col+1]-sx[col],sy[row+1]-sy[row]))
        p.end()
        widget._surface_cache = key,image
    painter.drawImage(QPointF(),widget._surface_cache[1])


FILLS = {
    "primary": ("#8a7cfe","#7957fd","#743ef7","#6828f1","#9b70f8"),
    "tool": ("#2b2a4f","#28274c","#25264c","#29254d","#38385f"),
    "chip": ("#302e56","#2c2b51","#2a294f","#2b284f","#302d55"),
    "model": ("#2a2d50","#242943","#20243f","#242742","#373b64"),
    "depth": ("#1d2347","#1b203f","#1b203e","#1e2242","#363b66"),
}


def button_surface(p, rect, kind, hover, down, focus, *, expanded=False):
    top,a,b,bottom,edge = FILLS[kind]
    r=QRectF(rect).adjusted(.46,.46,-.46,-.46)
    radius=5 if kind=="model" else 10 if kind=="chip" else 7.6
    fill=QLinearGradient(r.topLeft(),QPointF(r.left()+r.width()*.20,r.bottom()))
    for pos,c in ((0,top),(.19,a),(.65,b),(1,bottom)):
        color=QColor(c)
        if down:color=color.darker(120)
        elif hover:color=color.lighter(115)
        fill.setColorAt(pos,color)
    p.setPen(QPen(QColor("#aaa0ea" if focus else edge),.78))
    p.setBrush(fill)
    p.drawRoundedRect(r,radius,radius)
    if kind=="primary":
        p.save()
        p.setClipPath(rounded(r.adjusted(.45,.45,-.45,-.45),radius-.45))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        tex=material_file("overlay-primary-R1.png" if expanded else "overlay-primary-R0.png")
        p.drawPixmap(r,tex,QRectF(tex.rect()))
        if hover or down:
            p.fillRect(r,QColor(17,8,40,60) if down else QColor(238,226,255,26))
        p.restore()

