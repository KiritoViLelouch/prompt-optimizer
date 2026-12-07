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
    "overlay_star": ('<defs><linearGradient id="optical" x1="0" y1="0" x2=".72" y2="1">'
        '<stop stop-color="#eae9ff"/><stop offset=".45" stop-color="#afa7ff"/>'
        '<stop offset=".82" stop-color="#9352ff"/><stop offset="1" stop-color="#702ade"/>'
        '</linearGradient></defs><path d="M10.3 3.4C11.8 10.3 13.5 12.1 20 13.5'
        'c-6.7 1.4-8.3 3.5-9.7 10.2C8.8 17 7.4 15 0.5 13.5c6.8-1.5 8.4-3.5 9.8-10.1z"'
        ' fill="url(#optical)" stroke="none"/><path d="M18.7.3c.8 3.9 1.7 4.8 5.1 5.6'
        '-3.4.7-4.4 1.8-5.1 5.4-.8-3.7-1.6-4.7-5-5.4 3.4-.8 4.3-1.8 5-5.6z"'
        ' fill="#e8edff" stroke="none"/>'),
    "overlay_pin": '<path d="m11.8 1.7 8.1 4.6-2.8 1.5-2.2 5 2.5 4.5-2 1-5-2.8-4.1 7.1-1.2-.8 3.7-7.1-4.6-2.9.7-1.9 4.9.3 2.7-5.2z"/>',
    "overlay_refresh": '<path d="M2.5 10.2a9.8 9.8 0 0 1 17.8-4.1l1.5 2.2M22 3.8v5.1h-5.2M21.6 14a9.8 9.8 0 0 1-18 4l-1.4-2M2 20v-5h5.1"/>',
    "overlay_edit": '<path d="m2.4 21.6 1.8-6.9L16.6 2.3a2.2 2.2 0 0 1 3.2 0L22 4.5a2.2 2.2 0 0 1 0 3.2L9.8 20.2zM13.6 5.6l5.2 5.2M4.5 14.8l4.6 4.8"/>',
    "overlay_replace": '<path d="M2 7.2h19m-4.5-4.5 4.7 4.5-4.7 4.5M22 16.8H3m4.5-4.5-4.7 4.5 4.7 4.5"/>',
    "overlay_close": '<path d="m3.1 3.1 17.8 17.8m0-17.8L3.1 20.9" stroke-width="1.65"/>',
    "mic": MIC, "gear": gear(), "brand": BRAND_PATH,
    "stars": ('<path d="M9.7 3.1c1.6 4.3 3 5.6 7 7-4 1.6-5.4 3-7 7.9-1.3-4.9-2.8-6.3-7-7.9'
              ' 4.2-1.4 5.7-2.7 7-7z" fill="url(#brand)" stroke="none"/>'
              '<path d="M19 2c.7 2.7 1.4 3.2 3.6 4-2.2.7-2.9 1.5-3.6 4-.8-2.5-1.5-3.3-3.8-4 2.3-.8 3-1.3 3.8-4z" '
              'fill="#ebdcff" stroke="none"/>'),
    "scene_hero": ('<path d="M3 12.5l7.5-4.4a3 3 0 0 1 3 0l7.5 4.4a2.1 2.1 0 0 1 0 3.6l-7.5 4.4a3 3 0 0 1-3 0'
                   'L3 16.1a2.1 2.1 0 0 1 0-3.6z" fill="#181e58" stroke="url(#scene)" stroke-width=".8"/>'
                   '<path d="M3 8.5l7.5-4.4a3 3 0 0 1 3 0L21 8.5a2.1 2.1 0 0 1 0 3.6l-7.5 4.4a3 3 0 0 1-3 0L3 12.1'
                   'a2.1 2.1 0 0 1 0-3.6z" fill="url(#scene)" stroke="none"/>'
                   '<path d="M12 5.8c.7 2.7 1.7 3.6 4.4 4.5-2.7.8-3.7 1.8-4.4 4.5-.9-2.7-1.8-3.7-4.4-4.5'
                   ' 2.6-.9 3.5-1.8 4.4-4.5z" fill="#fff6ff" stroke="none"/>'),
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "minimize": '<path d="M5 12h14"/>',
    "maximize": '<rect x="5.4" y="5.4" width="13.2" height="13.2" rx="1.6"/>',
    "expand": '<path d="M5 5h14m-11 7 4 4 4-4M5 20h14"/>',
    "collapse": '<path d="M5 5h14m-11 11 4-4 4 4M5 20h14"/>',
    "arrow_right": '<path d="M3 12h17m-7-7 7 7-7 7"/>',
    "pin": '<path d="m9 4 9 4-2 3 .4 4-4-1.7-4.6 7m6-6.4-4.7-2.1L7.5 9 9 4z"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M15 5V4H6a2 2 0 0 0-2 2v9h1"/>',
    "replace": '<path d="m16 4 4 4-4 4M4 8h16M8 12l-4 4 4 4m12-4H4"/>',
    "save": '<path d="M4 4h14l2 2v14H4zM8 4v6h8V4M8 20v-6h8v6"/>',
    "code": '<path d="m8 6-6 6 6 6m8-12 6 6-6 6m-3-14-2 16"/>',
    "chat": '<path d="M20 16a3 3 0 0 1-3 3H9l-5 3v-5a3 3 0 0 1-2-3V6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3zM7 10h1m3 0h1m3 0h1"/>',
    "book": '<path d="M12 6c-3-3-6-3-10-2v14c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2v14"/>',
    "edit": '<path d="m4 16-1 5 5-1L21 7l-4-4zM14 6l4 4"/>',
    "case": '<rect x="2" y="7" width="20" height="14" rx="3"/><path d="M8 7V4h8v3M2 13h20m-12 0v3h4v-3"/>',
    "circle": '<circle cx="12" cy="12" r="9"/>',
    "selected": '<circle cx="12" cy="12" r="9"/><path d="m7 12 3 3 6-6"/>',
    "scene_selected": ('<circle cx="12" cy="12" r="10" fill="#8f5bfa" stroke="none"/>'
                       '<path d="m7 12 3 3 7-7" stroke="#fff7ff" stroke-width="2.3"/>'),
    "app_star": ('<path d="M12 1c1.5 6.2 4.6 9.4 11 11-6.4 1.6-9.5 4.8-11 11'
                 'C10.4 16.8 7.2 13.6 1 12 7.2 10.4 10.4 7.2 12 1z" fill="url(#scene)" stroke="none"/>'),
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
    "opencode": '<path d="M12 12c-4-8-10-6-10 0s6 8 10 0 10-6 10 0-6 8-10 0z" stroke-width="2.8"/>',
    "gemini": ('<path fill="#4285f4" stroke="none" d="M21.6 12.2c0-.7-.1-1.4-.2-2H12v3.8h5.4a4.8 4.8 0 0 1-2 3v2.5h3.2'
               'a9.7 9.7 0 0 0 3-7.3z"/>'
               '<path fill="#34a853" stroke="none" d="M12 22c2.7 0 5-.9 6.6-2.5L15.4 17c-.9.6-2 1-3.4 1a6 6 0 0 1-5.6-4.2H3.1'
               'v2.6A10 10 0 0 0 12 22z"/>'
               '<path fill="#fbbc05" stroke="none" d="M6.4 13.8a6 6 0 0 1 0-3.6V7.6H3.1a10 10 0 0 0 0 8.8z"/>'
               '<path fill="#ea4335" stroke="none" d="M12 6c1.5 0 2.8.5 3.8 1.5L18.7 4A9.6 9.6 0 0 0 12 2a10 10 0 0 0-8.9 5.6'
               'l3.3 2.6A6 6 0 0 1 12 6z"/>'),
    "openai": ('<path id="knot" d="M7.7 13.9V6.8c0-3 2.2-5 5-5 2 0 3.7 1.1 4.6 3L11 8.5v4.3"/>'
               + "".join(f'<use href="#knot" xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="#knot" '
                         f'transform="rotate({angle},12,12)"/>' for angle in range(60, 360, 60))),
    "anthropic": '<path d="m2 19 5.5-14h2.7l5.6 14M4.7 14.5h8m3.3-9.5h2.5l5.3 14" stroke-width="2.45"/>',
    "deepseek": ('<path d="M2 10c1.7 0 2.5-1.4 3.9-1.6 4.2-.5 5.3 4.7 9.3 4.7 2.1 0 3.4-1 4.2-2.5'
                 'C17 8.4 18 5.3 19.6 4.2c.6 2.2 1.6 3.6 4 3.7-.1 2.6-2.1 3.8-3 4.5-.2 4.5-3.3 7-7.8 7'
                 'C7.6 19.4 3.5 16.5 2 10z" fill="currentColor" style="fill:inherit"/>'
                 '<path d="M8.1 13.4h.1" stroke-width="2.2"/>'),
    "down": '<path d="m7 10 5 5 5-5"/>',
    "cube": '<path d="m12 2 8.5 5v10L12 22l-8.5-5V7zM3.5 7l8.5 5 8.5-5M12 12v10"/>',
    "moon": '<path d="M16.6 3.9a8.6 8.6 0 1 0 3.5 12.8A7.8 7.8 0 0 1 16.6 3.9z" fill="currentColor"/>',
    "bolt": '<path d="m13 2-8.7 11.3h6.5l-.6 8.7 9.6-12H13z"/>',
}


@lru_cache(maxsize=80)
def renderer(name, color, highlight=BRAND["lavender"]):
    body = PATHS[name].format(highlight=highlight)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" color="{color}">
      <defs><linearGradient id="brand" x2="1" y2="1"><stop stop-color="{BRAND['edge_mid']}"/>
        <stop offset="1" stop-color="{highlight}"/></linearGradient>
        <linearGradient id="scene" x1="0" y1="1" x2="1" y2="0"><stop stop-color="#20aff8"/>
        <stop offset="1" stop-color="#8938ff"/></linearGradient></defs>
      <g fill="none" stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
        {body}
      </g></svg>"""
    return QSvgRenderer(QByteArray(svg.encode("utf-8")))


def paint_icon(painter, name, box, color, highlight=BRAND["lavender"]):
    renderer(name, color, highlight).render(painter, QRectF(box))
