"""Qt style tokens. The same palette is also used by the rollback UI."""

from PySide6.QtGui import QColor, QFont, QPalette

from ui_tokens import palette


def application_palette(colors):
    result = QPalette()
    for role, key in (
        (QPalette.Window, "surface"), (QPalette.WindowText, "text"),
        (QPalette.Base, "background"), (QPalette.AlternateBase, "surface2"),
        (QPalette.Text, "text"), (QPalette.Button, "surface2"),
        (QPalette.ButtonText, "text"), (QPalette.Highlight, "active_edge"),
        (QPalette.HighlightedText, "text"), (QPalette.ToolTipText, "text"),
        (QPalette.ToolTipBase, "surface"), (QPalette.PlaceholderText, "muted"),
    ):
        result.setColor(role, QColor(colors[key]))
    result.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(colors["muted"]))
    return result


def typography(colors, points=10):
    font = QFont(colors["font"])
    font.setPointSizeF(points)
    return font


def scheme(name, language):
    return palette(name, language)


def stylesheet(c):
    return f"""
        QWidget {{ color: {c['text']}; }}
        QFrame#section {{ background: {c['surface2']}; border: 1px solid {c['border']}; border-radius: 15px; }}
        QFrame#line {{ background: {c['border']}; border: none; }}
        QLabel[tone="muted"] {{ color: {c['muted']}; }}
        QLabel[tone="accent"] {{ color: {c['accent']}; }}
        QLabel[tone="warning"] {{ color: {c['warning']}; }}
        QLabel[tone="error"] {{ color: {c['error']}; }}
        QScrollArea {{ background: transparent; border: none; }}
        QScrollArea > QWidget > QWidget {{ background: transparent; }}
        QScrollBar:vertical {{
            width: 8px; background: {c['shade']}; border-radius: 4px; margin: 4px 0;
        }}
        QScrollBar::handle:vertical {{
            background: {c['border']}; border-radius: 4px; min-height: 24px;
        }}
        QScrollBar::handle:vertical:hover {{ background: {c['active_edge']}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        QPushButton {{
            border: 1px solid {c['border']}; border-radius: 8px;
            background: {c['surface2']}; padding: 6px 11px; min-height: 16px;
        }}
        QPushButton:hover {{ background: {c['hover']}; border-color: {c['active_edge']}; }}
        QPushButton:pressed {{ background: {c['active']}; }}
        QPushButton:focus {{ border-color: {c['accent']}; }}
        QPushButton[role="primary"], QPushButton:checked {{
            background: {c['active']}; border-color: {c['active_edge']}; color: {c['text']};
        }}
        QPushButton[role="primary"] {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 {c['hover']}, stop:1 {c['active']}); font-weight: 600;
        }}
        QPushButton[compact="true"] {{ padding: 5px 7px; }}
        QPushButton[role="primary"]:hover, QPushButton:checked:hover {{
            border-color: {c['accent']};
        }}
        QPushButton[role="primary"]:pressed, QPushButton:checked:pressed {{
            background: {c['hover']};
        }}
        QPushButton:disabled, QPushButton[role="primary"]:disabled, QPushButton:checked:disabled {{
            background: {c['shade']}; color: {c['muted']}; border-color: {c['border']};
        }}
        QPushButton[role="subtle"] {{ background: transparent; border: 1px solid transparent; }}
        QPushButton[role="subtle"]:hover {{ background: {c['hover']}; }}
        QPushButton[role="subtle"]:focus {{ border-color: {c['accent']}; }}
        QCheckBox {{ spacing: 8px; padding: 3px 0; }}
        QCheckBox:disabled {{ color: {c['muted']}; }}
        QCheckBox::indicator {{ width: 15px; height: 15px; }}
        QToolTip {{
            color: {c['text']}; background: {c['surface']}; border: 1px solid {c['active_edge']};
            border-radius: 6px; padding: 5px 8px;
        }}
    """
