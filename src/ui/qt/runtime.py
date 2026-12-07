"""Qt main-thread controller and bridge to the existing Windows/application workers."""

import ctypes
from ctypes import wintypes
from functools import partial
import signal
import sys
import threading
from types import SimpleNamespace

from PySide6.QtCore import QObject, QPoint, QSize, Qt, Signal, Slot, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QVBoxLayout

from ui_strings import ANGLE_KEYS, DETAIL_KEYS, translate

from .capsule import Capsule
from .components import Heading, Overlay, ScrollPanel, TextBlock, button
from .picker import Picker
from .settings import Settings
from .theme import application_palette, scheme, stylesheet
from .windows import clamp, from_native, screen_for_native, to_native


class QtRuntime(QObject):
    incoming = Signal(object)
    native_finished = Signal(int)

    def __init__(self, core):
        super().__init__()
        self.core = core
        self.capsule = self.picker = self.settings = self.prediction = self.toast = None
        self.request = self.origin = self.anchor = None
        self.user_size = None
        self.settings_page, self.settings_target, self.bench_running = "generation", -1, False
        self.colors = {}
        self.incoming.connect(self.dispatch, Qt.ConnectionType.QueuedConnection)
        self.fit_timer = QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.timeout.connect(self.fit_picker)
        self.refresh_theme()

    def refresh_theme(self):
        self.colors = scheme(self.core._cfg.get("theme"), self.core.UI_LANGUAGE)
        QApplication.instance().setPalette(application_palette(self.colors))
        QApplication.instance().setStyleSheet(stylesheet(self.colors))
        if self.capsule:
            self.capsule.localize(self.core.tr, self.colors)

    def reveal(self, widget):
        if sys.platform == "win32" and widget.passive:
            self.core.protect_native_window(int(widget.winId()))
        widget.reveal()

    @Slot(object)
    def dispatch(self, event):
        kind, *args = event
        try:
            if kind in ("toast", "progress"):
                self.show_toast(*args)
            elif kind == "picker":
                self.open_picker(*args)
            elif kind == "picker_update":
                request, index, text, state = args
                if self.picker and self.request is request:
                    self.picker.update_candidate(index, text, state)
            elif kind == "chip_busy":
                request, busy = args
                active = self.core._chip["busy"]
                (active.add if busy else active.discard)(request)
                if self.capsule and self.capsule.busy != bool(active):
                    self.capsule.busy = bool(active)
                    self.capsule.update()
            elif kind == "chip_track":
                self.core._track_capsule(args[0], ensure=self.ensure_capsule, show=self.show_capsule,
                                         hide=self.hide_capsule, cool=self.cool_capsule,
                                         picker_open=lambda: self.picker is not None and self.picker.isVisible())
            elif kind == "settings":
                self.show_settings()
            elif kind == "settings_bench_done":
                self.bench_running = False
                self.show_toast(self.core.tr("benchmark_done" if args[0] is not None else "benchmark_failed"),
                                "ok" if args[0] is not None else "err")
                if self.settings and self.settings.isVisible():
                    self.show_settings(rebuild=True)
            elif kind == "prediction":
                self.show_prediction(args[0])
            elif kind == "close_picker":
                self.close_picker()
        except Exception as exc:
            self.core.log(f"Qt dispatch {kind}: {exc}")

    def ensure_capsule(self):
        if self.capsule is None:
            c = self.core
            self.capsule = Capsule(c.tr, self.colors, width=c.CHIP_W, height=c.CHIP_H)
            self.capsule.activated.connect(self.capsule_action)
            self.capsule.busy = bool(c._chip["busy"])
            c._chip["win"] = self.capsule

    def cool_capsule(self, cooling):
        if self.capsule and self.capsule.cooling != cooling:
            self.capsule.cooling = cooling
            self.capsule.update()

    def show_capsule(self, rect):
        c = self.core
        if c._chip["visible"]:
            c._chip["rect"] = rect
            return
        px, py = c._cursor_pos() or ((rect[0]+rect[2])//2, (rect[1]+rect[3])//2)
        screen = screen_for_native((px, py))
        pointer = from_native((px, py), screen)
        area = screen.availableGeometry()
        capsule = self.capsule
        width = min(c.CHIP_W, area.width()-2*capsule.margin)
        height = min(c.CHIP_H, area.height()-2*capsule.margin)
        capsule.set_body_size(width, height)
        capsule.cooling = False
        point = pointer - capsule.rect().bottomLeft() - QPoint(capsule.width()//2, 8)
        if point.y() < area.top():
            point.setY(pointer.y()+13)
        capsule.move(clamp(point, capsule.size(), area))
        if sys.platform == "win32":
            capsule.setWindowOpacity(c.CHIP_ALPHA)
        self.reveal(capsule)
        body = capsule.body_rect()
        # The native hover gate still works in Win32 physical coordinates.
        lt = to_native(capsule.mapToGlobal(body.topLeft().toPoint()), screen)
        rb = to_native(capsule.mapToGlobal(body.bottomRight().toPoint()), screen)
        c._chip.update(visible=True, rect=rect, pill_rect=(*lt, *rb), anchor_point=(px, py), hiding=False)

    def hide_capsule(self):
        c = self.core
        if self.capsule and c._chip["visible"]:
            self.capsule.hide()
            self.capsule.hovered = None
            c._chip.update(visible=False, hiding=False, enter_at=None, leave_at=None,
                           last_hide_point=c._chip.get("anchor_point"))

    @Slot(str)
    def capsule_action(self, name):
        if name == "voice":
            self.core._chip_dictate()
        elif name == "settings":
            self.show_settings()
        else:
            self.core._begin_capsule_rewrite(self.hide_capsule, QTimer.singleShot)

    def detail(self, value):
        return self.core.tr(DETAIL_KEYS.get(value, "inherit"))

    def open_picker(self, draft, anchor, request):
        self.close_picker()
        self.hide_capsule()
        c = self.core
        self.origin = c.user32.GetForegroundWindow()
        self.request, self.anchor = request, anchor
        language = c.UI_LANGUAGE
        labels = partial(translate, language)
        entries = [(labels(ANGLE_KEYS[i]), c.slot_model(i), self.detail(c.slot_verbosity(i)))
                   for i in range(c.active_slots())]
        self.picker = picker = Picker(draft, entries, labels, self.colors)
        saved_pos = c.load_popover_pos()
        position_screen = screen_for_native(saved_pos or anchor)
        saved_size = c.load_popover_size()
        dpr = position_screen.devicePixelRatio()
        self.user_size = QSize(round(saved_size[0]/dpr), round(saved_size[1]/dpr)) if saved_size else None
        picker.copy_requested.connect(self.copy_candidate)
        picker.replace_requested.connect(self.replace_candidate)
        picker.position_reset.connect(self.reset_position)
        picker.position_changed.connect(self.persist_position)
        picker.size_reset.connect(self.reset_size)
        picker.size_delta.connect(self.resize_picker)
        picker.size_changed.connect(self.persist_size)
        picker.content_changed.connect(self.request_fit)
        self.fit_picker(reposition=True, saved_pos=saved_pos)
        self.reveal(picker)

    def close_picker(self):
        self.fit_timer.stop()
        if self.picker:
            self.picker.close()
            self.picker.deleteLater()
        self.picker, self.request = None, None

    def candidate(self, index):
        if self.picker and self.picker.isVisible() and 0 <= index < len(self.picker.cards):
            return self.picker.cards[index]
        return None

    def copy_candidate(self, index):
        card = self.candidate(index)
        if card is not None and card.text:
            try:
                self.core.set_clipboard_text(card.text)
                card.show_status("copied")
            except Exception as exc:
                self.core.log(f"copy error: {exc}")
                self.show_toast(self.core.tr("clipboard_error"), "err")

    def restore_then(self, origin, action):
        c = self.core

        def send():
            try:
                foreground = c.user32.GetForegroundWindow()
                if origin and c._is_own_hwnd(foreground):
                    c._restore_focus(origin)
                    if c.user32.GetForegroundWindow() != origin:
                        c.show_toast(c.tr("paste_error"), "err")
                        return
                action()
            except Exception as exc:
                c.log(f"Qt paste error: {exc}")
                c.show_toast(c.tr("paste_error"), "err")

        threading.Thread(target=send, daemon=True).start()

    def replace_candidate(self, index):
        card = self.candidate(index)
        if card is not None and card.text:
            draft, text = self.picker.draft, card.text
            self.close_picker()
            self.restore_then(self.origin, lambda: self.core._apply_choice(draft, text))

    def request_fit(self):
        if not self.fit_timer.isActive():
            self.fit_timer.start(0)

    def fit_picker(self, *, reposition=False, saved_pos=None):
        picker = self.picker
        if picker is None or (not reposition and not picker.isVisible()):
            return
        screen = screen_for_native(saved_pos or self.anchor) if reposition else picker.screen()
        area = screen.availableGeometry()
        nominal_w, nominal_h = self.core.popover_metrics(len(picker.cards))
        width = min(area.width(), self.user_size.width() if self.user_size else nominal_w)
        height = min(area.height(), self.user_size.height() if self.user_size
                     else min(nominal_h, picker.content_height(width)))
        picker.resize(width, height)
        point = picker.pos()
        if reposition:
            pointer = from_native(saved_pos or self.anchor, screen)
            point = pointer if saved_pos else pointer + QPoint(12, 12)
            if not saved_pos and point.x()+width > area.right():
                point.setX(pointer.x()-width-12)
            if not saved_pos and point.y()+height > area.bottom():
                point.setY(pointer.y()-height-12)
        picker.move(clamp(point, picker.size(), area))

    def reset_position(self):
        self.core.set_popover_pos(None)
        self.fit_picker(reposition=True)
        self.show_toast(self.core.tr("position_reset"))

    def reset_size(self):
        self.core.set_popover_size(None)
        self.user_size = None
        self.fit_picker()
        self.show_toast(self.core.tr("size_reset"))

    def persist_position(self):
        if self.picker:
            self.core.set_popover_pos(to_native(self.picker.pos(), self.picker.screen()))

    def persist_size(self):
        if self.picker:
            ratio = self.picker.screen().devicePixelRatio()
            self.core.set_popover_size((round(self.picker.width()*ratio), round(self.picker.height()*ratio)))

    def resize_picker(self, edge, delta):
        if not self.picker:
            return
        p = self.picker
        area = p.screen().availableGeometry()
        dx, dy = delta.toPoint().x(), delta.toPoint().y()
        w = max(p.minimumWidth(), min(area.width(), p.width() + (-dx if "w" in edge else dx)))
        h = max(p.minimumHeight(), min(area.height(), p.height() + (-dy if "n" in edge else dy)))
        left = p.x() + (p.width()-w if "w" in edge else 0)
        top = p.y() + (p.height()-h if "n" in edge else 0)
        self.user_size = QSize(w, h)
        p.resize(self.user_size)
        p.move(clamp(QPoint(left, top), p.size(), area))

    def settings_state(self):
        c = self.core
        data = c._cfg
        count, locked = c.active_slots(), c.same_model_mode()
        if self.settings_target >= count:
            self.settings_target = -1
        target = self.settings_target
        global_target = target < 0
        model = c.get_model() if global_target else c.slot_models()[0 if locked else target]
        detail = c.get_verbosity() if global_target else c.slot_verbosity_levels()[target]
        names = list(dict.fromkeys(c.fetch_models()))
        if not global_target:
            names.insert(0, "")
        if model not in names:
            names.insert(0, model)
        stats = c.load_model_stats()
        models = [(name, name or c.tr("inherit"), c._model_metric(stats.get(name)) if name else "")
                  for name in names]
        resolved = [(i, c.slot_model(i), self.detail(c.slot_verbosity(i))) for i in range(count)]
        duplicates = []
        for name, level in sorted({(name, level) for _, name, level in resolved}):
            indices = [i+1 for i, other, other_level in resolved if other == name and other_level == level]
            if len(indices) > 1:
                duplicates.append(c.tr("duplicates", slots="/".join(map(str, indices)), model=name, detail=level))
        options = ("简要", "详细") if global_target else ("", "简要", "详细")
        return SimpleNamespace(count=count, locked=locked, model=model, detail=detail, models=models,
                               detail_options=[(value, self.detail(value)) for value in options],
                               resolved=resolved, duplicates=duplicates, bench_running=self.bench_running,
                               mouse_side_button=str(data.get("mouse_side_button", "xbutton2")).lower(),
                               swallow_side_button=c._boolean_setting("swallow_side_button"),
                               uia=c.UIA_OK, chip_requested=c._boolean_setting("chip_enabled"),
                               chip_hover_only=c.CHIP_HOVER_ONLY, prediction=c.predict_is_on(),
                               language=data.get("language", "zh-CN"), theme=data.get("theme", "light"))

    def show_settings(self, *, rebuild=False):
        scroll = 0
        if self.settings and self.settings.isVisible() and not rebuild:
            self.settings.reveal()
            self.settings.activateWindow()
            return
        previous = None
        if self.settings:
            previous = self.settings.pos()
            if self.settings.page == self.settings_page:
                scroll = self.settings.scroller.verticalScrollBar().value()
            self.settings.close()
            self.settings.deleteLater()
        self.settings = window = Settings(self.core.tr, self.colors, self.settings_state(),
                                          page=self.settings_page, target=self.settings_target)
        window.changed.connect(self.setting_changed)
        area = screen_for_native(self.core._cursor_pos()).availableGeometry()
        window.resize(min(560, area.width()), min(790, area.height()))
        window.move(clamp(previous if previous is not None else area.center()-window.rect().center(),
                          window.size(), area))
        window.reveal()
        window.activateWindow()
        QTimer.singleShot(0, window, lambda: window.scroller.verticalScrollBar().setValue(scroll))

    @Slot(str, object)
    def setting_changed(self, name, value):
        c = self.core
        if name == "page":
            self.settings_page = value
        elif name == "target":
            self.settings_target = value
        elif name == "count":
            if c.set_candidate_count(value):
                self.settings_target = -1
            else:
                c.show_toast(c.tr("save_error"), "warn")
        elif name == "locked":
            self.settings_target = -1
            if not c.set_same_model_mode(value):
                c.show_toast(c.tr("save_error"), "warn")
        elif name == "detail":
            ok = c.set_verbosity(value) if self.settings_target < 0 else c.set_slot_verbosity(self.settings_target, value)
            if not ok:
                c.show_toast(c.tr("save_error"), "warn")
        elif name == "model":
            slot = 0 if c.same_model_mode() else self.settings_target
            ok = c.set_model(value) if self.settings_target < 0 else c.set_slot_model(slot, value)
            if not ok:
                c.show_toast(c.tr("save_error"), "warn")
            elif value:
                threading.Thread(target=c._warmup, daemon=True).start()
        elif name == "diversify":
            c.diversify_slots()
        elif name == "benchmark":
            self.run_benchmark()
        elif name == "prediction":
            c._toggle_predict(value)
        elif name == "chip_enabled":
            c._set_capsule_enabled(value, hide=self.hide_capsule)
        elif name == "chip_hover_only":
            c._set_capsule_hover(value)
        elif name in ("language", "theme"):
            if c.set_appearance(name, value):
                self.refresh_theme()
        elif name in ("mouse_side_button", "swallow_side_button"):
            c._preference({name: value})
        self.show_settings(rebuild=True)

    def run_benchmark(self):
        if self.bench_running:
            return
        self.bench_running = True
        c = self.core
        active = list(dict.fromkeys(c.slot_model(i) for i in range(c.active_slots())))

        def worker():
            try:
                data = c.benchmark_many(active)
            except Exception as exc:
                c.log(f"benchmark error: {exc}")
                data = None
            c._ui_post(("settings_bench_done", data))

        threading.Thread(target=worker, daemon=True).start()

    def show_toast(self, message, level="info"):
        if self.toast:
            self.toast.close()
            self.toast.deleteLater()
        self.toast = window = Overlay(self.colors, margin=6)
        tone = {"warn": "warning", "err": "error", "ok": "success"}.get(level, "text")
        colors = {**self.colors, "text": self.colors[tone]}
        layout = QVBoxLayout(window)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.addWidget(TextBlock(message, colors, points=9))
        window.resize(330, 60)
        area = screen_for_native(self.core._cursor_pos()).availableGeometry()
        window.move(area.bottomRight()-QPoint(window.width()+18, window.height()+30))
        self.reveal(window)
        QTimer.singleShot(2200, window, window.hide)

    def show_prediction(self, text):
        if self.prediction:
            self.prediction.close()
            self.prediction.deleteLater()
        c = self.core
        origin = c.user32.GetForegroundWindow()
        self.prediction = window = Overlay(self.colors)
        layout = QVBoxLayout(window)
        layout.setContentsMargins(21, 18, 21, 21)
        layout.addWidget(Heading(c.tr("next_message"), None, c.tr, self.colors, window.close))
        displayed = TextBlock(text or c.tr("no_prediction"), self.colors, muted=not bool(text))
        scroll = ScrollPanel()
        scroll.content.addWidget(displayed)
        scroll.content.addStretch()
        layout.addWidget(scroll, 1)
        if text:
            def insert():
                window.close()
                self.restore_then(origin, lambda: c._paste(text))

            def copy():
                try:
                    c.set_clipboard_text(text)
                    self.show_toast(c.tr("copied"), "ok")
                except Exception as exc:
                    c.log(f"prediction copy failed: {exc}")
                    self.show_toast(c.tr("clipboard_error"), "err")

            actions = QHBoxLayout()
            actions.addStretch()
            actions.addWidget(button(c.tr("copy"), copy))
            actions.addWidget(button(c.tr("insert"), insert, primary=True))
            layout.addLayout(actions)
        screen = screen_for_native(c._cursor_pos())
        area = screen.availableGeometry()
        window.resize(360, min(280, displayed.heightForWidth(318) + 100))
        window.move(clamp(from_native(c._cursor_pos(), screen)+QPoint(10, 16), window.size(), area))
        self.reveal(window)


def run(core):
    """Own the Qt application on the main thread and a Win32 pump on one worker."""
    prev_fg = core.user32.GetForegroundWindow()
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("Prompt Optimizer")
    app.setQuitOnLastWindowClosed(False)
    controller = QtRuntime(core)
    core._ui_sink = controller.incoming.emit
    controller.native_finished.connect(app.exit, Qt.ConnectionType.QueuedConnection)
    registered = threading.Event()

    def native():
        registered_input = False
        code = 1
        try:
            registered_input = core._register_input()
            if not registered_input:
                return
            registered.set()
            mouse_on = core.start_mouse_hook()
            core._start_services(prev_fg, mouse_on)
            core._pump_input()
            code = 0
        except Exception as exc:
            core.log(f"Win32 input loop error: {exc}")
        finally:
            if registered_input:
                core._release_input()
            controller.native_finished.emit(code)

    thread = threading.Thread(target=native, name="win32-input", daemon=True)
    # The event loop must periodically return to Python to deliver console Ctrl+C.
    pulse = QTimer(controller)
    pulse.timeout.connect(lambda: None)
    previous_interrupt = signal.signal(signal.SIGINT, lambda *_: app.quit())
    thread.start()
    pulse.start(500)
    try:
        return app.exec()
    finally:
        pulse.stop()
        signal.signal(signal.SIGINT, previous_interrupt)
        if thread.is_alive():
            registered.wait(timeout=.5)
        if registered.is_set() and thread.is_alive():
            post = core.user32.PostThreadMessageW
            post.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            post.restype = wintypes.BOOL
            post(thread.native_id, core.WM_QUIT, 0, 0)
            thread.join(timeout=1.5)
        core._ui_sink = None
