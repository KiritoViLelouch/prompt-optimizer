"""The compact overlay, expanded feedback and full iteration share a session."""

from functools import partial

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QButtonGroup, QComboBox, QHBoxLayout, QMenu, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from ui_tokens import BRAND

from .components import (Glyph, Heading, IconButton, Overlay, ScrollPanel, SurfacePanel, TextBlock, button,
                         button_icon, label, rounded, section)
from .design import PROVIDERS, model_name, scenario_labels
from .icons import paint_icon
from . import overlay_skin
from .overlay_material import button_surface, paint_surface


STATUS = {
    "streaming": ("accent", "active"), "cached": ("accent", "active"),
    "success": ("success", "status_ok"), "copied": ("success", "status_ok"),
    "error": ("error", "status_error"), "timeout": ("warning", "status_warn"),
}

PICKER_BUTTON_SIZING = """
    QPushButton#overlay_compact_action, QPushButton#overlay_replace {
        min-height: 17px; max-height: 17px; padding-top: 5px; padding-bottom: 5px;
    }
    QComboBox[role="overlay_depth"] { padding-left: 28px; padding-right: 19px; }
    QComboBox[role="overlay_depth"]::drop-down {
        subcontrol-origin: padding; subcontrol-position: top right; width: 21px; border: none;
    }
    QComboBox[role="overlay_depth"]::down-arrow { image: none; }
"""
PICKER_GLASS_QSS = """
    QPushButton[role="overlay_model"] {
        background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #302f59,stop:1 #202444);
        border: 1px solid #454771; border-radius: 6px; padding: 3px 7px;
        min-height: 13px; text-align: left; color: #f1eeff;
    }
    QPushButton[role="overlay_model"]:hover, QPushButton[role="overlay_model"]:focus { border-color: #9b8ee1; }
    QPushButton[role="picker_tool"] {
        background: qlineargradient(x1:0,y1:0,x2:.8,y2:1,stop:0 #303159,stop:1 #242448);
        border-color: #383760; border-radius: 8px;
    }
    QPushButton[role="picker_tool"]:hover { background: #3e3668; border-color: #8577bc; }
    QPushButton#overlay_replace:enabled, QPushButton#overlay_replace_wide:enabled {
        background: qlineargradient(x1:0,y1:0,x2:.36,y2:1,
            stop:0 #9276ff,stop:.42 #7d48fa,stop:1 #6227f2);
        border-color: #9563ff;
    }
    QFrame#overlay_feedback { background: transparent; border: none; }
    QPlainTextEdit[role="feedback"] { background: #1d223f; border: 1px solid #464b75; }
    QPlainTextEdit[role="feedback"]:focus { border-color: #8e83ce; }
    QPushButton[role="chip"] { background: #282951; border-color: #36375e; }
    QComboBox[role="overlay_depth"] { background: #1a1f3f; border-color: #363b66; }
"""


class CandidateCard:
    def __init__(self, picker, index, model, depth):
        self.picker = picker
        self.labels, self.colors = picker.labels, picker.colors
        self.text, self.depth = "", depth
        self.complete, self.busy = False, True
        self.position, self.versions = 0, 0
        self.model = model
        self.requested_model, self.requested_depth = model, depth
        self.frame = SurfacePanel(self.colors, "candidate")
        layout = QVBoxLayout(self.frame)
        layout.setContentsMargins(11, 6, 11, 7)
        layout.setSpacing(5)
        headline = QHBoxLayout()
        headline.setSpacing(6)
        self.rewrite_title = label(self.labels("quick_result"), title=True, word_wrap=False)
        self.model_label = overlay_skin.GlassButton(picker, "model")
        self.model_label.setProperty("role", "overlay_model")
        self.model_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_menu = QMenu(self.model_label)
        self.result_info = self.model_menu.addAction("")
        self.result_info.setEnabled(False)
        self.model_label.clicked.connect(
            lambda: self.model_menu.popup(self.model_label.mapToGlobal(self.model_label.rect().bottomLeft()))
        )
        self.model_actions = {}
        self.detail_actions = {}
        model_group = QActionGroup(self.model_menu)
        for key, provider in PROVIDERS.items():
            catalog = [identity for identity in picker.catalog if identity.partition(":")[0] == key]
            if not catalog:
                continue
            self.model_menu.addSection(provider)
            for identity in catalog:
                action = self.model_menu.addAction(model_name(identity),
                                                   partial(picker.preference_requested.emit, index, "model", identity))
                action.setCheckable(True)
                model_group.addAction(action)
                self.model_actions[identity] = action
        self.model_menu.addSection(self.labels("detail"))
        detail_group = QActionGroup(self.model_menu)
        for level, key in (("quick", "less_detail"), ("deep", "more_detail")):
            action = self.model_menu.addAction(self.labels(key), partial(picker.preference_requested.emit, index, "depth", level))
            action.setCheckable(True)
            detail_group.addAction(action)
            self.detail_actions[level] = action
        headline.addWidget(self.rewrite_title)
        headline.addWidget(self.model_label)
        headline.addStretch()
        self.status = label("", "muted", word_wrap=False)
        headline.addWidget(self.status)
        self.previous = picker.icon("left", "previous_version", partial(picker.version_requested.emit, index, -1))
        self.next = picker.icon("right", "next_version", partial(picker.version_requested.emit, index, 1))
        self.badge = label("", "accent", word_wrap=False)
        self.version_controls = (self.previous, self.badge, self.next)
        for control in self.version_controls:
            headline.addWidget(control)
        self.headline = QWidget()
        self.headline.setLayout(headline)
        layout.addWidget(self.headline)
        self.content = overlay_skin.OverlayResult(self.colors)
        self.content_holder = QWidget()
        self.content_holder.setSizePolicy(self.content.sizePolicy())
        content_layout = QVBoxLayout(self.content_holder)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.addWidget(self.content)
        layout.addWidget(self.content_holder)

        self.regenerate = picker.icon("refresh", "regenerate", partial(picker.regenerate_requested.emit, index))
        self.more = picker.icon("more", "more_actions", self.show_menu)
        self.adjust = button(self.labels("adjust"), partial(picker.enter_feedback, index))
        self.deep = button(self.labels("open_iteration"), partial(picker.open_complete, index))
        self.copy = button(self.labels("copy"), partial(picker.copy_requested.emit, index))
        self.edit = button(self.labels("edit"), partial(picker.edit_requested.emit, index))
        self.replace = overlay_skin.GlassButton(picker, "primary", self.labels("replace"), "overlay_replace",
                                                partial(picker.replace_requested.emit, index))
        self.replace.setProperty("role", "primary")
        self.replace.setFixedSize(75, 29)
        self.replace.setObjectName("overlay_replace")
        button_icon(self.replace, "replace", self.colors["on_action"])
        for control in (self.adjust, self.deep, self.copy, self.edit, self.replace):
            control.setProperty("compact", True)

        self.tools = QWidget()
        toolbar = QHBoxLayout(self.tools)
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(5)
        for control in (self.regenerate, self.adjust, self.deep):
            toolbar.addWidget(control)
        toolbar.addStretch()
        layout.addWidget(self.tools)

        self.footer = QWidget()
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(9)
        footer.addStretch()
        self.inline_regenerate = overlay_skin.GlassButton(picker,"tool",glyph="overlay_refresh",callback=self.regenerate.click)
        self.inline_adjust = overlay_skin.GlassButton(picker,"tool",glyph="overlay_edit",callback=partial(picker.enter_feedback,index))
        for control,key in ((self.inline_regenerate,"regenerate"),(self.inline_adjust,"adjust")):
            control.setAccessibleName(self.labels(key))
            control.setToolTip(self.labels(key))
        for control in (self.inline_regenerate, self.inline_adjust):
            control.setFixedSize(38, 29)
            control.setProperty("role", "picker_tool")
            control.setProperty("bright_glyph", True)
            control.setObjectName("overlay_compact_action")
        self.more.setProperty("role", "picker_tool")
        for control in (self.inline_regenerate, self.inline_adjust, self.more, self.edit, self.copy, self.replace):
            footer.addWidget(control)
        layout.addWidget(self.footer)

        self.menu = QMenu(self.more)
        self.adjust_action = self.menu.addAction(self.labels("adjust"), partial(picker.set_mode, "adjust", index))
        self.full_action = self.menu.addAction(self.labels("open_iteration"), partial(picker.open_complete, index))
        self.compact_action = self.menu.addAction(self.labels("back_compact"), partial(picker.set_mode, "compact"))
        self.copy_action = self.menu.addAction(self.labels("copy"), self.copy.click)
        self.original_action = self.menu.addAction(self.labels("original"), picker.toggle_draft)
        self.menu.addAction(self.labels("compare"), partial(picker.set_mode, "compare", index))
        self.menu.addSeparator()
        self.menu.addAction(picker.pin)
        self.menu.setTitle(self.labels("more_actions"))
        self.model_menu.addSeparator()
        self.model_menu.addMenu(self.menu)
        self.frame.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.frame.customContextMenuRequested.connect(lambda p: self.menu.popup(self.frame.mapToGlobal(p)))
        self.update("", "loading")

    def show_menu(self):
        self.menu.popup(self.more.mapToGlobal(self.more.rect().bottomLeft()))

    def refresh_preferences(self):
        signature = (self.picker.mode, self.model, self.depth, self.requested_model, self.requested_depth, self.complete)
        if getattr(self, "_badge_preferences", None) == signature:
            return
        self._badge_preferences = signature
        detail = self.labels("less_detail" if self.requested_depth == "quick" else "more_detail")
        caption = f"{model_name(self.requested_model)} · {detail}"
        surface = self.picker.mode in ("compact", "adjust")
        displayed = self.model if self.complete else self.requested_model
        name = model_name(displayed)
        family = displayed.partition(":")[2].lower()
        self.model_label.glyph = ("openai" if family.startswith("gpt-") else "diamond" if family.startswith("gemini")
                                  else "deepseek" if family.startswith("deepseek") else "cube")
        compact = self.picker.mode == "compact"
        if surface:
            self.model_label.setFont(overlay_skin.face("Microsoft YaHei UI", 9 if compact else 10,
                                                       spacing=.25 if compact else 0))
            metrics = self.model_label.fontMetrics()
            short = metrics.elidedText(name, Qt.TextElideMode.ElideRight, 105)
            self.model_label.setText(short)
            self.model_label.setFixedSize(metrics.horizontalAdvance(short) + (34 if compact else 35),
                                          19 if compact else 20)
        else:
            self.model_label.setMinimumSize(0, 0)
            self.model_label.setMaximumSize(16777215, 16777215)
            self.model_label.setFont(self.picker.font())
            metrics = self.model_label.fontMetrics()
            self.model_label.setText(metrics.elidedText(caption, Qt.TextElideMode.ElideRight, 122) + " ⌄")
        self.model_label.setAccessibleName(self.labels("overlay_model_options"))
        help_text = self.labels("overlay_model_next", choice=caption)
        current = self.labels("overlay_model_result", model=name,
                              detail=self.labels("less_detail" if self.depth == "quick" else "more_detail"))
        if self.complete:
            help_text = current + "\n" + help_text
        self.result_info.setText(current)
        self.result_info.setVisible(self.complete)
        self.model_label.setToolTip(help_text)
        self.model_label.setAccessibleDescription(help_text)
        if self.requested_model in self.model_actions:
            self.model_actions[self.requested_model].setChecked(True)
        self.detail_actions[self.requested_depth].setChecked(True)

    def show_status(self, state):
        fg, bg = STATUS.get(state, ("muted", "shade"))
        self.status.setStyleSheet(
            f"background:{self.colors[bg]}; color:{self.colors[fg]}; border-radius:5px; padding:1px 4px;"
        )
        self.status.setText(self.labels(state))
        self.status.setVisible(state not in ("success", "cached"))

    def update(self, raw, state, *, complete=None, model=None, position=0, versions=0, depth=None):
        self.text = raw
        self.complete = bool(raw) and (state in ("success", "cached") if complete is None else complete)
        self.busy = state in ("loading", "streaming")
        self.position, self.versions = position, versions
        self.model = model or self.model
        self.depth = depth or self.depth
        self.refresh_preferences()
        self.rewrite_title.setText(self.labels("deep" if self.depth == "deep" else "quick_result"))
        self.badge.setText(f"V{position + 1} / {versions}")
        self.previous.setEnabled(position > 0)
        self.next.setEnabled(position + 1 < versions)
        self.show_status(state)
        shown = raw or (self.labels("candidate_" + state) if state in ("timeout", "error") else "")
        self.content.set_text(shown, muted=not bool(raw))
        self.content_holder.setVisible(bool(shown))
        for control in (self.copy, self.edit, self.copy_action):
            control.setEnabled(self.complete)
        self.replace.setEnabled(self.complete and self.picker.replace_allowed)
        self.regenerate.setEnabled(not self.busy)
        self.inline_regenerate.setEnabled(not self.busy)
        for control in (self.adjust, self.deep, self.adjust_action, self.full_action):
            control.setEnabled(self.complete and not self.busy)


class FeedbackEdit(QPlainTextEdit):
    LIMIT = 500

    def __init__(self, labels):
        super().__init__()
        self.labels = labels
        self.optical_hint = ""
        self.preediting = False
        self.setProperty("role", "feedback")
        self.setPlaceholderText(labels("feedback_hint"))
        self.setAccessibleName(labels("feedback"))
        self.setViewportMargins(0, 0, 0, 10)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.counter = label("", "muted", word_wrap=False)
        self.counter.setStyleSheet("background:transparent; font-size:8pt;")
        self.counter.setParent(self)
        self.counter.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.textChanged.connect(self.update_count)
        self.update_count()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_counter()

    def position_counter(self):
        self.counter.adjustSize()
        right, bottom = (7, 4) if self.optical_hint else (9, 3)
        self.counter.move(self.width()-self.counter.width()-right, self.height()-self.counter.height()-bottom)

    def set_hint(self, text, optical):
        self.optical_hint = text if optical else ""
        self.setPlaceholderText("" if optical else text)
        self.setAccessibleDescription(text)
        self.position_counter()

    def inputMethodEvent(self, event):
        self.preediting = bool(event.preeditString())
        super().inputMethodEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.optical_hint or self.preediting or not self.document().isEmpty():
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        origin = self.viewport().mapFrom(self,QPoint())
        painter.translate(origin)
        glint = QRadialGradient(QPointF(8,6),5)
        glint.setColorAt(0,QColor(147,164,255,115))
        glint.setColorAt(1,QColor(99,124,235,0))
        painter.fillRect(QRectF(6,1,3,10),glint)
        painter.setFont(overlay_skin.face("Microsoft YaHei UI",10,spacing=.13))
        painter.setPen(QColor("#bcc3dd"))
        painter.drawText(QRectF(9,8,self.width()-18,self.height()-12),
                         Qt.TextFlag.TextWordWrap|Qt.AlignmentFlag.AlignLeft,self.optical_hint)

    def update_count(self):
        draft = self.toPlainText()
        if len(draft) > self.LIMIT:
            cursor = self.textCursor()
            cursor.setPosition(len(draft[:self.LIMIT].encode("utf-16-le")) // 2)
            cursor.movePosition(cursor.MoveOperation.End, cursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            draft = self.toPlainText()
        self.counter.setText(self.labels("feedback_count", count=len(draft), limit=self.LIMIT))
        self.position_counter()


class RewriteDepthCombo(QComboBox):
    def __init__(self, colors):
        super().__init__()
        self.colors = colors
        self.setProperty("role", "overlay_depth")
        self.setMinimumWidth(112)

    def paintEvent(self, event):
        if self.colors["background"] == BRAND["midnight"]:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            button_surface(p,self.rect(),"depth",self.underMouse(),False,self.hasFocus())
            ink=self.colors["text"]
            paint_icon(p,"layers",QRectF(10,(self.height()-16)/2,16,16),ink)
            paint_icon(p,"down",QRectF(self.width()-24,(self.height()-18)/2,18,18),ink)
            p.setFont(overlay_skin.face("Microsoft YaHei UI",11,500))
            p.setPen(QColor(ink))
            p.drawText(self.rect().adjusted(34,0,-23,0),
                       Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,self.currentText())
            return
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_icon(painter, "layers", QRectF(9, (self.height()-15)/2, 15, 15), self.colors["text"])
        paint_icon(painter, "down", QRectF(self.width()-18, (self.height()-13)/2, 13, 13), self.colors["text"])


class Corner(QWidget):
    dragged = Signal(str, QPointF)
    finished = Signal()
    reset = Signal()

    def __init__(self, window, edge):
        super().__init__(window)
        self.edge = edge
        self.pointer = None
        self.setFixedSize(13, 13)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor if edge in ("nw", "se") else Qt.CursorShape.SizeBDiagCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pointer = event.globalPosition()

    def mouseMoveEvent(self, event):
        if self.pointer is not None:
            self.dragged.emit(self.edge, event.globalPosition() - self.pointer)
            self.pointer = event.globalPosition()

    def mouseReleaseEvent(self, event):
        if self.pointer is not None:
            self.pointer = None
            self.finished.emit()

    def mouseDoubleClickEvent(self, event):
        self.reset.emit()

class Picker(Overlay):
    copy_requested = Signal(int)
    replace_requested = Signal(int)
    regenerate_requested = Signal(int)
    version_requested = Signal(int, int)
    edit_requested = Signal(int)
    generation_requested = Signal(int, str, str, object)
    preference_requested = Signal(int, str, str)
    mode_changed = Signal(str)
    dismissed = Signal()
    position_reset = Signal()
    size_reset = Signal()
    position_changed = Signal()
    position_pinned = Signal(bool)
    size_changed = Signal()
    size_delta = Signal(str, QPointF)
    content_changed = Signal()
    selection_requested = Signal()

    def __init__(self, draft, candidates, labels, colors, *, scenario=None, models=(), initial_mode="compact"):
        super().__init__(colors, passive=initial_mode == "compact")
        self.draft, self.labels, self.scenario = draft, labels, scenario
        self.catalog = tuple(models)
        glass = PICKER_GLASS_QSS if colors["background"] == BRAND["midnight"] else ""
        self.standard_sheet = self.styleSheet() + PICKER_BUTTON_SIZING + glass
        self.optical_sheet = self.standard_sheet + overlay_skin.CONTROL_LAYOUT
        self.setStyleSheet(self.optical_sheet)
        self.mode, self.current = initial_mode, 0
        self.editor_values = {}
        # A clipboard-sourced result has no verified target: Copy works, Replace is disabled.
        self.source, self.replace_allowed, self.replace_reason = None, True, ""
        self.target_state, self.target_app, self.target_snippet = "hidden", "", ""
        self.reopened_minutes = None
        self.setWindowTitle("Prompt Optimizer")
        self.setMinimumSize(310, 92)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(5)
        self.head = Heading(labels("optimize_title"), None, labels, colors, self.close, compact=True, inline=True)
        self.head.layout().setSpacing(6)
        self.standard_title_font = self.head.title_label.font()
        self.divider = QWidget()
        self.divider.setStyleSheet("background: #494d76;")
        self.divider.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.head.caption_layout.insertWidget(1, self.divider)
        self.head.moved.connect(self.shift)
        self.head.position_reset.connect(self.position_reset.emit)
        self.pin = QAction(labels("pin_position"), self)
        self.pin.setCheckable(True)
        self.pin.triggered.connect(self.position_pinned.emit)
        self.pin_button = self.icon("overlay_pin", "pin_position", self.pin.trigger)
        self.pin_button.setCheckable(True)
        self.pin_button.setObjectName("overlay_pin")
        self.head.close_button.setObjectName("overlay_close")
        self.pin.toggled.connect(self.pin_button.setChecked)
        self.head.layout().insertWidget(self.head.layout().count() - 1, self.pin_button)
        self.head.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.head.customContextMenuRequested.connect(
            lambda p: self.cards[self.current].menu.popup(self.head.mapToGlobal(p)))
        self.mode_toggle = self.icon("expand", "expand_overlay", self.toggle_overlay)
        self.head.layout().insertWidget(self.head.layout().count() - 1, self.mode_toggle)
        self.header_card = None
        layout.addWidget(self.head)
        self.scroller = ScrollPanel()
        self.scroller.body.installEventFilter(self)
        self.scroller.content.setSpacing(6)
        layout.addWidget(self.scroller, 1)
        stack = self.scroller.content
        self.reopened_label = label("", "muted")
        self.reopened_label.setContentsMargins(4, 0, 4, 2)
        self.reopened_label.hide()
        stack.addWidget(self.reopened_label)
        self.original_frame, draft_layout = section(labels("original"))
        draft_layout.setContentsMargins(12, 6, 12, 6)
        draft_layout.setSpacing(3)
        self.expanded = False
        draft_layout.addWidget(TextBlock(draft, colors, muted=True))
        stack.addWidget(self.original_frame)
        self.cards = []
        for index, (model, depth) in enumerate(candidates):
            card = CandidateCard(self, index, model, depth)
            self.cards.append(card)
            stack.addWidget(card.frame)

        self.feedback_frame, panel = section()
        self.feedback_frame.setObjectName("overlay_feedback")
        self.feedback_layout = panel
        panel.setContentsMargins(8, 6, 8, 6)
        panel.setSpacing(5)
        self.feedback_title = label(labels("feedback"), title=True)
        panel.addWidget(self.feedback_title)
        self.feedback = FeedbackEdit(labels)
        self.standard_feedback_font = self.feedback.font()
        self.standard_counter_style = self.feedback.counter.styleSheet()
        self.feedback.textChanged.connect(self.refresh_generation)
        panel.addWidget(self.feedback)
        chips = QHBoxLayout()
        self.chip_row = chips
        chips.setSpacing(5)
        self.chips = {}
        for key in ("natural", "concise", "detailed", "steps"):
            chip = overlay_skin.GlassButton(self, "chip", labels(key), callback=partial(self.suggest, key))
            chip.setProperty("role", "chip")
            self.chips[key] = chip
            chips.addWidget(chip)
        chips.addStretch()
        panel.addLayout(chips)

        self.depth_row = QWidget()
        depths = QHBoxLayout(self.depth_row)
        depths.setContentsMargins(0, 0, 0, 0)
        depths.addWidget(label(labels("rewrite_depth")))
        self.depths = QButtonGroup(self)
        self.quick = button(labels("quick"), self.depth_changed, check=True)
        self.deep = button(labels("deep"), self.depth_changed, check=False)
        for choice in (self.quick, self.deep):
            self.depths.addButton(choice)
            choice.setProperty("compact", True)
            depths.addWidget(choice)
        depths.addStretch()
        panel.addWidget(self.depth_row)

        self.generate = button(labels("generate"), self.submit, primary=True)
        button_icon(self.generate, "stars", self.colors["on_action"])
        panel.addWidget(self.generate)
        self.append_note = label(labels("append_note"), "muted")
        panel.addWidget(self.append_note)

        self.adjust_footer = QWidget()
        row = QHBoxLayout(self.adjust_footer)
        row.setContentsMargins(0, 8, 0, 0)
        self.adjust_depth = RewriteDepthCombo(colors)
        self.adjust_depth.setAccessibleName(labels("rewrite_depth"))
        self.adjust_depth.addItems([labels("quick"), labels("deep")])
        self.adjust_depth.currentIndexChanged.connect(self.choose_depth)
        row.addWidget(self.adjust_depth)
        row.addStretch()
        self.adjust_generate = overlay_skin.GlassButton(self, "tool", labels("overlay_regenerate"), "overlay_refresh", self.submit)
        self.adjust_generate.setAccessibleName(labels("regenerate"))
        self.adjust_generate.setObjectName("overlay_regenerate")
        button_icon(self.adjust_generate, "refresh", self.colors["text"])
        self.adjust_replace = overlay_skin.GlassButton(self,"primary",labels("replace"),"overlay_replace",
                                                       lambda: self.replace_requested.emit(self.current))
        self.adjust_replace.setProperty("role","primary")
        self.adjust_replace.setFixedSize(80, 30)
        self.adjust_replace.setObjectName("overlay_replace_wide")
        button_icon(self.adjust_replace, "replace", self.colors["on_action"])
        for action in (self.adjust_generate, self.adjust_replace):
            action.setProperty("compact", True)
            row.addWidget(action)
        panel.addWidget(self.adjust_footer)
        stack.addWidget(self.feedback_frame)

        self.other_frame, other = section()
        other.setContentsMargins(10, 5, 10, 5)
        other.setSpacing(4)
        self.other_buttons = []
        for index in range(len(self.cards)):
            control = button("", partial(self.select_other, index))
            control.setProperty("compact", True)
            self.other_buttons.append(control)
            other.addWidget(control)
        stack.addWidget(self.other_frame)
        self.detail_footer = QWidget()
        footer = QHBoxLayout(self.detail_footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addWidget(label(labels("retained"), "muted"), 1)
        self.back = button(labels("back_compact"), partial(self.set_mode, "compact"))
        self.back.setProperty("compact", True)
        footer.addWidget(self.back)
        stack.addWidget(self.detail_footer)
        # Where Replace will write. Never a window title: {app} is the executable's friendly name.
        self.target_row = QWidget()
        self.target_row.setObjectName("target_row")
        target_layout = QHBoxLayout(self.target_row)
        target_layout.setContentsMargins(2, 2, 2, 2)
        target_layout.setSpacing(7)
        self.target_glyph = Glyph("replace", colors["muted"], 16)
        self.target_text = label("", "muted")
        self.target_button = button("", self.target_action)
        self.target_button.setProperty("compact", True)
        self.target_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        target_layout.addWidget(self.target_glyph, 0, Qt.AlignmentFlag.AlignVCenter)
        target_layout.addWidget(self.target_text, 1)
        target_layout.addWidget(self.target_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.target_layout = None
        stack.addWidget(self.target_row)
        self.target_layout = stack
        self.grips = [Corner(self, edge) for edge in ("nw", "ne", "sw", "se")]
        for grip in self.grips:
            grip.dragged.connect(self.size_delta.emit)
            grip.finished.connect(self.size_changed.emit)
            grip.reset.connect(self.size_reset.emit)
        self.update_layout()

    def icon(self, icon, key, callback):
        control = IconButton(icon, self.labels(key), self.colors, size=26)
        control.clicked.connect(callback)
        return control

    def suggest(self, key):
        self.feedback.setPlainText(" ".join(filter(None, (self.feedback.toPlainText().strip(), self.labels(key)))))

    def depth_changed(self):
        self.preference_requested.emit(self.current, "depth", "deep" if self.deep.isChecked() else "quick")

    def choose_depth(self, index):
        self.preference_requested.emit(self.current, "depth", "deep" if index == 1 else "quick")

    def sync_depth_controls(self):
        deep = self.cards[self.current].requested_depth == "deep"
        (self.deep if deep else self.quick).setChecked(True)
        with QSignalBlocker(self.adjust_depth):
            self.adjust_depth.setCurrentIndex(int(deep))

    def apply_preference(self, index, option, value):
        card = self.cards[index]
        if option == "model":
            card.requested_model = value
        else:
            card.requested_depth = value
        card.refresh_preferences()
        if index == self.current:
            self.sync_depth_controls()
        self.content_changed.emit()

    def enter_feedback(self, index):
        if self.mode == "full":
            self.feedback.setFocus()
        else:
            self.set_mode("adjust", index)

    def open_complete(self, index):
        self.set_mode("full", index)

    def select_other(self, index):
        self.set_mode(self.mode, index)

    def toggle_overlay(self):
        self.set_mode("adjust" if self.mode == "compact" else "compact")

    def set_mode(self, mode, index=None):
        index = self.current if index is None else index
        if self.current != index:
            self.editor_values[self.current] = self.feedback.toPlainText()
            self.feedback.setPlainText(self.editor_values.get(index, ""))
        self.mode, self.current = mode, index
        self.update_layout()
        self.mode_changed.emit(mode)
        self.content_changed.emit()

    def update_layout(self):
        # Streaming changes the document width/height, but it normally does not
        # reparent any controls. Fit the text without repolishing the whole window.
        signature = (self.mode, self.current, self.expanded, self.target_state,
                     self.target_app, self.target_snippet,
                     tuple((card.status.isHidden(), card.versions > 0) for card in self.cards))
        if getattr(self, "_layout_signature", None) == signature:
            self.refresh_generation()
            return
        self._layout_signature = signature
        detail = self.mode in ("compare", "full")
        adjust = self.mode == "adjust"
        full = self.mode == "full"
        refining = adjust or full
        focused = self.cards[self.current]
        sheet = self.standard_sheet if detail else self.optical_sheet
        if self.styleSheet() != sheet:
            self.setStyleSheet(sheet)
        single_header = adjust or (self.mode == "compact" and len(self.cards) == 1)
        header_card = focused if single_header else None
        if header_card is not self.header_card:
            if self.header_card:
                self.header_card.headline.layout().insertWidget(1, self.header_card.model_label)
            if header_card:
                caption_layout = self.head.caption_layout
                caption_layout.insertWidget(caption_layout.count() - 1, header_card.model_label)
            self.header_card = header_card
        if refining and self.feedback_frame.parentWidget() is not focused.frame:
            self.feedback_frame.parentWidget().layout().removeWidget(self.feedback_frame)
            card_layout = focused.frame.layout()
            card_layout.insertWidget(card_layout.count() - 1, self.feedback_frame)
        self.mode_toggle.setVisible(not detail and not single_header)
        caption = self.labels("collapse_overlay" if adjust else "expand_overlay")
        self.mode_toggle.icon = "collapse" if adjust else "expand"
        self.mode_toggle.setAccessibleName(caption)
        self.mode_toggle.setToolTip(caption)
        self.mode_toggle.update()
        self.scroller.content.setContentsMargins(0, 0, 2 if single_header else 6, 0)
        self.feedback_layout.setContentsMargins(3 if adjust else 8, 6, 0 if adjust else 8, 6)
        self.head.title_label.setText("Prompt Optimizer 2.1" if detail else self.labels("optimize_title"))
        badge = scenario_labels(self.labels, self.scenario)[1] if detail and self.scenario else ""
        self.head.subtitle.setText(badge)
        self.head.subtitle.setVisible(bool(self.head.subtitle.text()))
        self.original_frame.setVisible(self.expanded or detail)
        self.detail_footer.setVisible(detail)
        self.back.setVisible(detail)
        for index, card in enumerate(self.cards):
            current = index == self.current
            card.frame.setVisible(current or self.mode == "compact")
            card.frame.set_flat(single_header)
            card.frame.set_emphasis(current and detail)
            card.frame.layout().setContentsMargins(0 if adjust else 11,
                                                  9 if single_header and not adjust else 6,
                                                  1 if single_header else 11, 7)
            card.frame.layout().setSpacing(11 if single_header and not adjust else 5)
            card.content_holder.layout().setContentsMargins(11 if adjust else 0, 0, 0, 0)
            card.model_label.setVisible(True)
            card.rewrite_title.setVisible(detail)
            card.headline.setVisible(not single_header or not card.status.isHidden())
            for control in card.version_controls:
                control.setVisible(detail and card.versions > 0)
            card.tools.setVisible(detail)
            card.footer.setVisible(not adjust)
            card.adjust.setVisible(detail)
            card.deep.setVisible(self.mode == "compare")
            card.inline_regenerate.setVisible(self.mode == "compact")
            card.inline_adjust.setVisible(self.mode == "compact")
            card.more.setVisible(not detail and not single_header)
            for control in (card.copy, card.edit):
                control.setVisible(detail)
            card.replace.setVisible(not adjust)
            card.adjust_action.setVisible(self.mode == "compact")
            card.compact_action.setVisible(adjust)
            other = self.other_buttons[index]
            other.setText(self.labels("candidate", number=index + 1) + " · " + model_name(card.model))
            other.setVisible(not current)
        self.other_frame.setVisible((detail or adjust) and len(self.cards) > 1)
        self.feedback_frame.setVisible(refining)
        self.feedback.setFixedHeight(49 if full else 44)
        for control in (self.feedback_title, self.depth_row, self.generate, self.append_note):
            control.setVisible(full)
        self.adjust_footer.setVisible(adjust)
        self.place_target_row(focused, adjust)
        overlay_skin.arrange(self, self.mode)
        if getattr(self, "_badge_mode", None) != self.mode:
            self._badge_mode = self.mode
            for card in self.cards:
                card.refresh_preferences()
        self.sync_depth_controls()
        self.refresh_generation()

    def refresh_generation(self):
        card = self.cards[self.current]
        ready = card.complete and not card.busy
        self.generate.setEnabled(ready)
        self.adjust_generate.setEnabled(ready)
        self.adjust_replace.setEnabled(card.complete and self.replace_allowed)

    def set_target(self, state, *, app="", snippet=""):
        """hidden: no row · target: the captured selection in {app} · none: no verified target yet ·
        fresh: a selection confirmed with Use selection · failed: Use selection could not read it."""
        self.target_state, self.target_app, self.target_snippet = state, app, snippet
        self.update_layout()
        self.content_changed.emit()

    def set_reopened(self, minutes):
        self.reopened_minutes = minutes
        self.reopened_label.setText(self.labels("reopened_line", minutes=minutes) if minutes is not None else "")
        self.reopened_label.setVisible(minutes is not None)
        self.content_changed.emit()

    def target_action(self):
        # The expanded picker takes focus, so it cannot read the editor's selection itself.
        if self.mode == "compact":
            self.selection_requested.emit()
        else:
            self.set_mode("compact")

    @staticmethod
    def _tone(widget, tone):
        if widget.property("tone") != tone:
            widget.setProperty("tone", tone)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def place_target_row(self, focused, adjust):
        """Keep the target row directly above the footer that holds Replace."""
        row = self.target_row
        if self.target_layout is not None:
            self.target_layout.removeWidget(row)
        if adjust:
            layout = self.feedback_layout
            index = layout.indexOf(self.adjust_footer)
        elif self.mode == "compact" and len(self.cards) > 1:
            layout = self.scroller.content
            index = layout.indexOf(self.cards[-1].frame) + 1
        else:
            layout = focused.frame.layout()
            index = layout.indexOf(focused.footer)
        layout.insertWidget(index, row)
        self.target_layout = layout
        state, labels = self.target_state, self.labels
        row.setVisible(state != "hidden")
        compact = self.mode == "compact"
        valid = state in ("target", "fresh")
        if state == "target":
            text, caption = labels("replace_target", app=self.target_app), ""
        elif state == "fresh":
            # Change re-runs Use selection in the passive compact picker.
            text = labels("replace_target_fresh", snippet=self.target_snippet, app=self.target_app)
            caption = labels("change") if compact else ""
        elif not compact:
            text, caption = labels("expanded_needs_selection"), labels("back_compact")
        elif state == "failed":
            text, caption = labels("use_selection_failed", app=self.target_app), labels("try_again")
        else:
            text, caption = labels("reopen_no_target"), labels("use_selection")
        self.target_text.setText(text if state != "hidden" else "")
        self._tone(self.target_text, "muted" if valid or (compact and state == "none") else "warning")
        self.target_glyph.setVisible(valid)
        self.target_button.setText(caption)
        self.target_button.setVisible(bool(caption))
        # One Back to compact: the target row's button replaces the detail footer's while it is shown.
        row_back = state not in ("hidden", "target", "fresh") and not compact
        self.back.setVisible(self.mode in ("compare", "full") and not row_back)

    def set_replace_allowed(self, allowed, reason=""):
        """Gate every Replace control; the reason is shown as the disabled control's tooltip."""
        self.replace_allowed, self.replace_reason = bool(allowed), "" if allowed else reason
        for card in self.cards:
            card.replace.setEnabled(card.complete and self.replace_allowed)
        for control in [card.replace for card in self.cards] + [self.adjust_replace]:
            control.setToolTip(self.replace_reason)
        self.refresh_generation()

    def submit(self):
        card = self.cards[self.current]
        self.generation_requested.emit(self.current, self.feedback.toPlainText(),
                                       card.requested_depth, card.requested_model)

    def hit_path(self):
        mode = getattr(self, "mode", None)
        if self.colors["background"] == BRAND["midnight"] and mode in ("compact","adjust"):
            return rounded(self.body_rect(), 28*374/759 if mode=="adjust" else 27*352/748)
        return super().hit_path()

    def paintEvent(self, event):
        if self.colors["background"] != BRAND["midnight"] or self.mode in ("compare", "full"):
            super().paintEvent(event)
            return
        painter = QPainter(self)
        paint_surface(self, painter)

    def resizeEvent(self, event):
        inset = self.margin + 3
        for grip in self.grips:
            grip.move(inset if "w" in grip.edge else self.width()-inset-grip.width(),
                      inset if "n" in grip.edge else self.height()-inset-grip.height())
        super().resizeEvent(event)

    def shift(self, delta):
        self.move(self.pos() + delta.toPoint())
        self.position_changed.emit()

    def toggle_draft(self):
        self.expanded = not self.expanded
        self.update_layout()
        self.content_changed.emit()

    def update_candidate(self, index, value, state, **version):
        if 0 <= index < len(self.cards):
            self.cards[index].update(value, state, **version)
            self.update_layout()
            self.content_changed.emit()

    def content_height(self, width):
        margins = self.layout().contentsMargins()
        inner = max(1, width - margins.left() - margins.right())
        stack = self.scroller.content
        # Size a fresh window without consulting the scrollbar of the previous frame.
        measured = max(stack.minimumSize().height(), stack.totalHeightForWidth(inner))
        header = max(self.head.minimumHeight(), self.head.sizeHint().height(), self.head.heightForWidth(inner))
        extra = 0 if self.header_card is not None else 3
        return max(self.minimumHeight(), margins.top() + header + self.layout().spacing() + measured + margins.bottom() + extra)

    def eventFilter(self, widget, event):
        if widget is self.scroller.body and event.type() == QEvent.Type.LayoutRequest:
            # Child text size hints can propagate after the first queued fit.
            self.content_changed.emit()
        return super().eventFilter(widget, event)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.dismissed.emit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)


class ClipboardGate(Overlay):
    """The selection could not be read: show the clipboard text before anything is sent.

    The panel is passive like the compact picker, so the editor keeps focus and
    Read selection again can still copy its selection.
    """
    retry_requested = Signal()
    confirmed = Signal()
    dismissed = Signal()

    def __init__(self, draft, app, labels, colors):
        super().__init__(colors, passive=True)
        self.draft, self.labels = draft, labels
        self.setWindowTitle("Prompt Optimizer")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(8)
        self.head = Heading(labels("clipboard_gate_title"), None, labels, colors, self.close, compact=True, inline=True)
        self.head.moved.connect(lambda delta: self.move(self.pos() + delta.toPoint()))
        layout.addWidget(self.head)
        self.message = label(labels("clipboard_gate_body", app=app), "warning")
        layout.addWidget(self.message)
        self.text_frame, text_layout = section()
        text_layout.setContentsMargins(12, 8, 12, 8)
        text_layout.setSpacing(4)
        self.scroller = ScrollPanel()
        self.text = TextBlock(draft, colors)
        self.scroller.content.addWidget(self.text)
        text_layout.addWidget(self.scroller)
        self.source = label(labels("clipboard_gate_source", count=len(draft)), "muted")
        text_layout.addWidget(self.source)
        layout.addWidget(self.text_frame)
        self.note = label(labels("clipboard_gate_note"), "muted")
        layout.addWidget(self.note)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.retry = button(labels("read_selection_again"), self.retry_requested.emit)
        button_icon(self.retry, "refresh", colors["text"])
        self.cancel = button(labels("cancel"), self.close)
        self.optimize = button(labels("optimize_this_text"), self.confirmed.emit, primary=True)
        button_icon(self.optimize, "stars", colors["on_action"])
        row.addWidget(self.retry)
        row.addStretch()
        row.addWidget(self.cancel)
        row.addWidget(self.optimize)
        for control in (self.retry, self.cancel, self.optimize):
            control.setProperty("compact", True)
        layout.addLayout(row)

    def fit(self, width, max_height):
        """Size the window for its text; long clipboard text scrolls inside the read-only block."""
        margins = self.layout().contentsMargins()
        inner = width - margins.left() - margins.right() - 24 - 8
        self.scroller.setFixedHeight(max(24, min(168, self.text.heightForWidth(inner))))
        self.resize(width, min(max_height, max(self.minimumSizeHint().height(), self.layout().totalHeightForWidth(width))))

    def set_busy(self, busy):
        for control in (self.retry, self.optimize):
            control.setEnabled(not busy)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.dismissed.emit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)
