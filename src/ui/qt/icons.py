"""Small SVG paths rendered at the final Qt painter scale."""

from functools import lru_cache
from math import cos, pi, sin

from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtSvg import QSvgRenderer

from ui_tokens import BRAND

MIC = '<rect x="8" y="2.1" width="8" height="13.3" rx="4"/><path d="M4.7 9.8v2.3a7.3 7.3 0 0 0 14.6 0V9.8M12 19.4V22m-4 0h8"/>'
sparkle = '<path d="m18.65.25 1.6 4.1 3.6 1.6-3.6 1.65-1.6 4.05-1.6-4.05-3.6-1.65 3.6-1.6z" fill="{highlight}" stroke="none"/>'
BRAND_PATH = ('<rect x="2.2" y="4.4" width="18.4" height="17.2" rx="4.5" stroke="url(#brand)"/>'
              '<path d="m6.4 9.9 5 4-5 4m7 0h3.5"/>' + sparkle)


def gear():
    points = []
    for notch in range(8):
        for phase, radius in ((0, 8.45), (.25, 8.45), (.35, 10.45), (.65, 10.45), (.75, 8.45)):
            a = (notch + phase) * pi / 4 - pi / 8
            points.append(f"{12+radius*cos(a):.2f},{12+radius*sin(a):.2f}")
    return '<polygon points="' + " ".join(points) + '"/><circle cx="12" cy="12" r="3.4"/>'


PATHS = {
    "mic": MIC, "gear": gear(), "brand": BRAND_PATH,
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M15 5V4H6a2 2 0 0 0-2 2v9h1"/>',
    "replace": '<path d="m16 8 4 4-4 4M4 12h16"/>',
    "down": '<path d="m7 10 5 5 5-5"/>',
}


@lru_cache(maxsize=80)
def renderer(name, color, highlight=BRAND["lavender"]):
    body = PATHS[name].format(highlight=highlight)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
      <defs><linearGradient id="brand" x2="1" y2="1"><stop stop-color="{BRAND['edge_mid']}"/>
        <stop offset="1" stop-color="{highlight}"/></linearGradient></defs>
      <g fill="none" stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
        {body}
      </g></svg>"""
    return QSvgRenderer(QByteArray(svg.encode("utf-8")))


def paint_icon(painter, name, box, color, highlight=BRAND["lavender"]):
    renderer(name, color, highlight).render(painter, QRectF(box))
