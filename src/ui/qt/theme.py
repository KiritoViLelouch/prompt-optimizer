"""Qt style tokens. The same palette is also used by the rollback UI."""

from PySide6.QtGui import QColor, QFont, QPalette

from ui_tokens import BRAND, palette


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
    dark = c["background"] == BRAND["midnight"]
    recessed = "#171E36" if dark else c["surface2"]
    raised = "#211E42" if dark else c["active"]
    return f"""
        QWidget {{ color: {c['text']}; }}
        QFrame#section {{ background: {c['surface2']}; border: 1px solid {c['border']}; border-radius: 15px; }}
        QFrame#line {{ background: {c['border']}; border: none; }}
        QFrame#scene_icon {{ background: {c['shade']}; border: 1px solid {c['border']}; border-radius: 9px; }}
        QLabel[tone="muted"] {{ color: {c['muted']}; }}
        QLabel[tone="accent"] {{ color: {c['accent']}; }}
        QLabel[tone="warning"] {{ color: {c['warning']}; }}
        QLabel[tone="error"] {{ color: {c['error']}; }}
        QLabel[role="model_badge"] {{ background: {c['shade']}; border-radius: 6px; }}
        QLabel[role="credential"] {{ background: {c['shade']}; border-radius: 7px; padding: 3px 7px; }}
        QLabel[role="credential"][configured="true"] {{ background: {c['status_ok']}; color: {c['success']}; }}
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
                stop:0 {c['action_top']}, stop:.36 {c['action']}, stop:1 {c['action_bottom']});
            color: {c['on_action']}; font-weight: 600;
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
        QFrame#section[highlight="true"] {{
            border: 1px solid qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {BRAND["sky"]},stop:1 {BRAND["violet"]});
        }}
        QFrame#section[role="provider_panel"], QFrame#section[role="model_panel"] {{
            background: {recessed}; border-radius: 12px;
        }}
        QFrame#section[role="credential_note"] {{
            background: {raised}; border-radius: 7px;
        }}
        QFrame#sidebar {{ background: {c['background']}; border-radius: 12px; }}
        QPushButton[role="scene"] {{ background: {c['surface2']}; border-radius: 10px; }}
        QPushButton[role="scene"]:hover {{ border-color: {c['accent']}; }}
        QPushButton[role="scene"]:checked {{ background: {c['active']}; border-color: {c['accent']}; }}
        QPushButton[role="nav"] {{ text-align:left; background: transparent; border-color: transparent; padding-left:28px; }}
        QPushButton[role="nav"]:hover {{ background: {c['hover']}; }}
        QPushButton[role="nav"]:checked {{
            background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {c['active_edge']},stop:1 {c['active']});
            border-color: {c['active_edge']};
        }}
        QPushButton[role="provider_row"] {{ border-radius: 9px; }}
        QPushButton[role="model_row"] {{ background: transparent; border-color: transparent; border-radius: 6px; }}
        QPushButton[role="model_row"]:hover {{ background: {c['hover']}; }}
        QPushButton[role="model_row"]:checked {{ background: {c['active']}; border-color: {c['active_edge']}; }}
        QPushButton[role="model_group"] {{
            text-align:left; background: {raised}; border-radius: 5px; padding: 2px 8px;
        }}
        QPushButton[role="model_group"]:hover {{ border-color: {c['accent']}; }}
        QPushButton[role="chip"] {{ border-radius: 10px; padding: 2px 7px; }}
        QPushButton[role="picker_tool"] {{ border-radius: 9px; background: {c['shade']}; }}
        QPushButton[role="picker_tool"]:hover {{ background: {c['hover']}; }}
        QPlainTextEdit[role="feedback"]:focus {{ border: 1px solid {c['accent']}; }}
        QPushButton[role="danger"] {{ color: {c['error']}; }}
        QPlainTextEdit, QLineEdit, QComboBox {{
            background: {c['background']}; border: 1px solid {c['border']}; border-radius: 8px;
            padding: 5px 8px; selection-background-color: {c['active_edge']};
        }}
        QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
        QComboBox[compact="true"] {{ padding: 2px 7px; }}
        QMenu {{ background: {c['surface']}; border: 1px solid {c['border']}; padding: 4px; }}
        QMenu::item {{ padding: 6px 12px; }}
        QMenu::item:selected {{ background: {c['active']}; }}
        QCheckBox {{ spacing: 8px; padding: 3px 0; }}
        QCheckBox:disabled {{ color: {c['muted']}; }}
        QCheckBox::indicator {{ width: 15px; height: 15px; }}
        QToolTip {{
            color: {c['text']}; background: {c['surface']}; border: 1px solid {c['active_edge']};
            border-radius: 6px; padding: 5px 8px;
        }}
    """
