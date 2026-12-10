"""Non-activating inline and docked entries for the existing Qt capsule."""

from contextlib import nullcontext
import sys
import threading
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal, QObject, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication

from dot_trigger import Context, NativeContext, trigger_mode
from ui_tokens import BRAND

from .components import Overlay, glossy_edge, gradient
from .icons import paint_icon
from .windows import clamp, from_native, native_bounds, screen_for_native


SIZE = 36
FRESH = .55
DWELL = .38
REARM = .55


def logical_box(box, screen):
    if not box:
        return QRect()
    return QRect(from_native(box[:2], screen), from_native(box[2:], screen)).normalized()


def dock_rect(area):
    if area.width() < SIZE or area.height() < SIZE:
        return QRect()
    size = QRect(0, 0, SIZE, SIZE).size()
    desired = QPoint(area.right() - SIZE - 11, area.top() + round(area.height() * .65) - SIZE//2)
    return QRect(clamp(desired, size, area), size)


def inline_rect(area, field, anchor):
    if field.isEmpty() or not area.intersects(field):
        return QRect(), ""
    if not anchor.isEmpty() and field.adjusted(-2,-2,2,2).contains(anchor):
        points = ((anchor.right()+10, anchor.bottom()+10), (anchor.left()-SIZE-10, anchor.bottom()+10),
                  (anchor.right()+10, anchor.top()-SIZE-10), (anchor.left()-SIZE-10, anchor.top()-SIZE-10))
        for x, y in points:
            result = QRect(x,y,SIZE,SIZE)
            if area.contains(result) and not result.intersects(field):
                return result, "caret"
    y = (anchor.center().y() if field.contains(anchor) else field.bottom()) - SIZE//2
    points = ((field.right()+10,y), (field.left()-SIZE-10,y),
              (field.right()-SIZE,field.bottom()+10), (field.right()-SIZE,field.top()-SIZE-10))
    for x,y in points:
        result = QRect(x,y,SIZE,SIZE)
        if area.contains(result) and not result.intersects(field):
            return result, "field"
    return QRect(), ""


class DotButton(QAbstractButton):
    def enterEvent(self, event):
        self.parentWidget().update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.parentWidget().update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        pass

    def hitButton(self, position):
        return self.parentWidget().hit_path().contains(QPointF(position))


class Dot(Overlay):
    def __init__(self, colors, caption, name):
        super().__init__(colors, margin=3)
        self.setFixedSize(SIZE,SIZE)
        self.setObjectName(name)
        self.button = DotButton(self)
        self.button.setGeometry(self.rect())
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button.setToolTip(caption)
        self.button.setAccessibleName(caption)
        self.button.pressed.connect(self.update)
        self.button.released.connect(self.update)

    def hit_path(self):
        path = QPainterPath()
        path.addEllipse(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5))
        return path

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = self.body_rect()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(8,11,24,55))
        p.drawPath(self.hit_path())
        colors = self.colors
        surface = colors["surface"]
        if self.button.isDown():
            surface = colors["active"]
        elif self.button.underMouse():
            surface = colors["hover"]
        p.setBrush(gradient(box, surface, colors["background"]))
        rim = gradient(box, BRAND["edge_mid"], BRAND["violet"], horizontal=True)
        p.setPen(QPen(rim,1))
        p.drawEllipse(box)
        if colors["background"] == BRAND["midnight"]:
            p.save()
            p.setClipPath(self.hit_path())
            glossy_edge(p, box, box.width()/2)
            p.restore()
        paint_icon(p, "brand", box.adjusted(5, 5, -5, -5), colors["text"])


class Probe:
    """A single bounded mailbox. Slow or late COM providers never queue GUI callbacks."""

    def __init__(self, core):
        self.core = core
        self.native = NativeContext(core)
        self.latest = None
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="dot-context", daemon=True)

    def run(self):
        core = self.core
        try:
            initializer = core.auto.UIAutomationInitializerInThread(debug=False) if core.UIA_OK else nullcontext()
        except Exception:
            core.log("dot_context_uia_initialization_failed")
            return
        with initializer:
            while not self.stop_event.is_set():
                if trigger_mode(core._cfg) not in ("legacy", "shortcut"):
                    try:
                        self.latest = self.native.sample()
                    except Exception:
                        self.latest = None
                else:
                    self.latest = None
                self.stop_event.wait(.13)


class DotController(QObject):
    def __init__(self, runtime, *, clock=time.monotonic):
        super().__init__(runtime)
        self.runtime, self.core, self.clock = runtime, runtime.core, clock
        self.context = None
        self.expanded = None
        self.expanded_screen = None
        self.last_editor_screen = None
        self.reserved = False
        self.reserved_until = 0.0
        self.suppress_until = 0.0
        self.stable_since = 0.0
        self.dock_since = 0.0
        self.inline = self.dock = self.probe = None
        self.keys = set()
        self.pulse = QTimer(self)
        self.pulse.setInterval(35)
        self.pulse.timeout.connect(self.tick)

    def start(self):
        if sys.platform != "win32" or self.probe:
            return
        try:
            self.probe = Probe(self.core)
            self.probe.thread.start()
            self.pulse.start()
        except (AttributeError, OSError):
            self.core.log("dot_context_unavailable")

    def stop(self):
        self.pulse.stop()
        if self.probe:
            self.probe.stop_event.set()
            self.probe.thread.join(timeout=.18)
        self.close()
        for dot in (self.inline, self.dock):
            if dot:
                dot.close()

    def retheme(self):
        for dot in (self.inline, self.dock):
            if dot:
                dot.colors = self.runtime.colors
                dot.update()

    def hide_entries(self):
        for dot in (self.inline,self.dock):
            if dot and dot.isVisible():
                dot.hide()

    def obstructed(self):
        runtime = self.runtime
        return (self.reserved or bool(self.core._chip["busy"]) or bool(QApplication.activePopupWidget())
                or bool(QApplication.activeModalWidget())
                or any(view and view.isVisible() for view in
                       (runtime.picker,runtime.settings,runtime.onboarding,runtime.prediction,
                     getattr(runtime,"gate",None))))

    def current(self, sample):
        if (not sample or not sample.safe or not sample.window or
                not 0 <= self.clock()-sample.stamp <= FRESH):
            return False
        return self.core.user32.GetForegroundWindow() == sample.foreground

    @staticmethod
    def screen(box):
        point = ((box[0]+box[2])//2, (box[1]+box[3])//2)
        return screen_for_native(point)

    def refresh(self, sample, *, foreground_keys=None):
        """Called on the GUI thread. Tests can supply the same native-shaped snapshots."""
        now = self.clock()
        old = self.context
        mode = trigger_mode(self.core._cfg)
        valid = mode not in ("legacy","shortcut") and self.current(sample)
        if valid:
            full = native_bounds(self.screen(sample.window))
            x1,y1,x2,y2 = sample.window
            valid = not (x1<=full.left()+2 and y1<=full.top()+2 and
                         x2>=full.right()-2 and y2>=full.bottom()-2)
        self.context = sample if valid else None
        if not valid or not old or old.signature != sample.signature:
            self.stable_since = now
        if not valid or not old or (old.foreground,old.window) != (sample.foreground,sample.window):
            self.dock_since = now
        if self.reserved and now > self.reserved_until and not self.core._chip["busy"]:
            self.reserved = False
        if self.expanded:
            if (not valid or sample.ime or sample.foreground != self.expanded.foreground or
                    sample.target != self.expanded.target or sample.editor != self.expanded.editor):
                self.close()
            elif foreground_keys:
                self.dismiss_input(*foreground_keys)
            if self.expanded:
                capsule = self.runtime.capsule
                screens = QApplication.screens()
                anchor_screen = self.expanded_screen if self.expanded_screen in screens else capsule.screen()
                if anchor_screen:
                    point = clamp(capsule.pos(),capsule.size(),anchor_screen.availableGeometry())
                    if capsule.pos() != point:
                        capsule.move(point)
            return
        if not valid or sample.ime or self.obstructed() or now < self.suppress_until:
            self.hide_entries()
            return
        editor_screen = self.screen(sample.anchor or sample.field) if sample.field else None
        if editor_screen and now-self.dock_since >= DWELL:
            self.last_editor_screen = editor_screen
        screens = QApplication.screens()
        dock_screen = self.last_editor_screen if self.last_editor_screen in screens else QApplication.primaryScreen()
        dock_area = dock_rect(dock_screen.availableGeometry())
        if mode in ("hybrid", "docked") and now-self.dock_since >= DWELL and not dock_area.isEmpty():
            self.place("dock", dock_area, "")
        elif self.dock:
            self.dock.hide()
        if mode in ("hybrid", "inline") and editor_screen and now-self.stable_since >= DWELL:
            area = editor_screen.availableGeometry()
            point, kind = inline_rect(area, logical_box(sample.field, editor_screen),
                                      logical_box(sample.anchor, editor_screen))
            if not point.isEmpty() and (not self.dock or not self.dock.isVisible() or not point.intersects(self.dock.geometry())):
                self.place("inline",point,kind)
                return
        if self.inline:
            self.inline.hide()

    def place(self, name, rect, kind):
        dot = getattr(self,name)
        caption = self.core.tr("dot_field" if kind=="field" else "dot_open")
        if dot is None:
            dot = Dot(self.runtime.colors,caption,name+"Dot")
            dot.button.clicked.connect(lambda: self.open(dot,name))
            setattr(self,name,dot)
        if dot.button.toolTip() != caption:
            dot.button.setToolTip(caption)
            dot.button.setAccessibleName(caption)
        if dot.geometry()!=rect:
            dot.move(rect.topLeft())
        if not dot.isVisible():
            self.runtime.reveal(dot)

    def tick(self):
        if self.probe:
            keys = None
            if self.expanded:
                held = {key for key in (1,2,27) if self.core.user32.GetAsyncKeyState(key) & 0x8000}
                keys = held,QCursor.pos()
            self.refresh(self.probe.latest,foreground_keys=keys)

    def outside_mouse_down(self, point):
        if self.expanded and not self.obstructed():
            capsule = self.runtime.capsule
            if not capsule.hit_path().contains(QPointF(capsule.mapFromGlobal(
                    from_native(point, self.expanded_screen or capsule.screen())))):
                self.close()

    def dismiss_input(self, held, pointer):
        pressed, self.keys = held-self.keys, held
        capsule = self.runtime.capsule
        if self.obstructed():
            return
        if 27 in pressed or (pressed.intersection({1,2}) and not capsule.geometry().contains(pointer)):
            self.close()

    def open(self, dot, name):
        sample = self.context
        mode = trigger_mode(self.core._cfg)
        if (mode not in ("hybrid", "inline" if name == "inline" else "docked") or self.expanded or
                self.obstructed() or not self.current(sample) or not dot.isVisible()):
            return
        self.expanded = sample
        self.core._chip["dot_expanded"] = True
        self.expanded_screen = dot.screen()
        self.keys = ({key for key in (1,2,27) if self.core.user32.GetAsyncKeyState(key) & 0x8000}
                     if sys.platform == "win32" else set())
        self.hide_entries()
        self.runtime.ensure_capsule()
        capsule = self.runtime.capsule
        box = dot.geometry()
        if name == "dock":
            position = QPoint(box.left()-capsule.width()-8,box.center().y()-capsule.height()//2)
        else:
            area = dot.screen().availableGeometry()
            field = logical_box(sample.field,dot.screen())
            possible = (QPoint(box.right()+8,box.top()),QPoint(box.left()-capsule.width()-8,box.top()),
                        QPoint(box.left(),box.bottom()+8),QPoint(box.left(),box.top()-capsule.height()-8))
            position = next((p for p in possible if area.contains(QRect(p,capsule.size()))
                             and not field.intersects(QRect(p,capsule.size()))), None)
            if position is None:
                position = QPoint(box.left()-capsule.width()-8,box.center().y()-capsule.height()//2)
        self.runtime.show_capsule(sample.field or sample.window, position=position, screen=dot.screen())

    def close(self):
        self.expanded = self.expanded_screen = None
        self.core._chip["dot_expanded"] = False
        self.suppress_until = self.clock()+REARM
        self.runtime.hide_capsule()

    def optimize(self):
        current, initial = self.context, self.expanded
        if initial is None:
            return False
        self.close()
        if (not self.current(current) or not initial.target or current.ime or
                current.signature != initial.signature or self.core._selection_target()!=initial.target):
            self.runtime.show_toast(self.core.tr("dot_no_text"),"warn")
            return True
        def editor_still_matches():
            # The clipboard worker may call this. Read only the immutable mailbox
            # and native focus, with no Qt access from that worker.
            sample = self.probe.latest if self.probe else self.context
            return (self.current(sample) and not sample.ime and sample.target == initial.target
                    and sample.editor == initial.editor and self.core._selection_target() == initial.target)

        self.reserved = True
        self.reserved_until = self.clock()+1
        threading.Thread(target=self.core.process_selection,
                         kwargs={"select_field": True, "expected_target": initial.target,
                                 "validate_editor": editor_still_matches},
                         name="dot-optimize", daemon=True).start()
        return True
