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
    "code": '<path d="m8 6-6 6 6 6m8-12 6 6-6 6m-3-14-2 16"/>',
    "chat": '<path d="M20 16a3 3 0 0 1-3 3H9l-5 3v-5a3 3 0 0 1-2-3V6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3zM7 10h1m3 0h1m3 0h1"/>',
    "book": '<path d="M12 6c-3-3-6-3-10-2v14c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2v14"/>',
    "edit": '<path d="m4 16-1 5 5-1L21 7l-4-4zM14 6l4 4"/>',
    "case": '<rect x="2" y="7" width="20" height="14" rx="3"/><path d="M8 7V4h8v3M2 13h20m-12 0v3h4v-3"/>',
    "circle": '<circle cx="12" cy="12" r="9"/>',
    "selected": '<circle cx="12" cy="12" r="9"/><path d="m7 12 3 3 6-6"/>',
    "refresh": '<path d="M20 8a8 8 0 1 0 .5 6M20 3v5h-5"/>',
    "left": '<path d="m14 6-6 6 6 6"/>',
    "right": '<path d="m9 6 6 6-6 6"/>',
    "more": '<path d="M5 12h.1m6.9 0h.1m6.9 0h.1" stroke-width="3"/>',
    "layers": '<path d="m2 8 10-5 10 5-10 5zm0 5 10 5 10-5M2 18l10 5 10-5"/>',
    "key": '<circle cx="8" cy="8" r="5"/><path d="m12 12 9 9m-5-5 3-3m0 6 3-3"/>',
    "chart": '<path d="M3 3v18h18M8 17v-5m5 5V8m5 9V5"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    "diamond": '<path d="M12 2c0 5 5 10 10 10-5 0-10 5-10 10 0-5-5-10-10-10 5 0 10-5 10-10z"/>',
    "loop": '<path d="M12 12c-4-8-10-6-10 0s6 8 10 0 10-6 10 0-6 8-10 0z"/>',
    "openai": '<path d="m12 2 8.7 5v10L12 22l-8.7-5V7zm0 5 4.3 2.5v5L12 17l-4.3-2.5v-5zM12 2v5m8.7 0-4.4 2.5m4.4 7.5-4.4-2.5M12 22v-5m-8.7 0 4.4-2.5M3.3 7l4.4 2.5"/>',
    "anthropic": '<path d="m2 19 6-14h2l6 14M5 14h8m2-9h2l5 14"/>',
    "deepseek": '<path d="M2 7c4-2 6 4 12 4 4 0 6-2 8-4-1 7-5 12-11 12S3 15 2 7zm7 7h.1"/>',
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
