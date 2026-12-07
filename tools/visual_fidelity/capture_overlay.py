"""Capture production Widgets in native pixels with a synthetic, disposable session."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
from unittest.mock import patch

from PIL import Image, ImageGrab
import psutil
from PySide6 import __version__
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, qVersion
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

ROOT = Path(os.environ.get("FIDELITY_SOURCE_ROOT",Path(__file__).resolve().parents[2])).resolve()
sys.path.insert(0, str(ROOT / "tests"))
from ui_fixture import UIFixture
from ui.qt.runtime import QtRuntime
from ui.qt.windows import to_native

TEXT = "帮我检查当前项目，找出可以改进的地方，并给出清晰、可执行的优化建议。"
MODEL = "opencode:gpt-6-luna"
MATTE = (25, 25, 48)
SECOND = (96, 115, 107)
LIGHT = (235, 239, 247)


class Backdrop(QWidget):
    rgb=MATTE
    patterned=False

    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),QColor(*self.rgb))
        if self.patterned:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for index,color in enumerate(("#7887da","#d5b8ed","#d6e5f9","#64aab8")):
                path=QPainterPath(QPointF(-100,240-index*52))
                path.cubicTo(130,20-index*30,260,290-index*45,540,22-index*27)
                p.setPen(QPen(QColor(color),30))
                p.drawPath(path)
            p.setPen(QPen(QColor("#e0eaf6"),1))
            for x in range(0,self.width(),24):p.drawLine(x,0,x,self.height())


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def widget_box(view, child):
    p = child.mapTo(view, QPoint())
    return [p.x(), p.y(), child.width(), child.height()]


def text_record(card):
    doc = card.content.document
    doc.setTextWidth(card.content.width())
    doc.documentLayout().documentSize()
    layout = doc.firstBlock().layout()
    return [{"text": doc.firstBlock().text()[line.textStart():line.textStart()+line.textLength()],
             "x": line.x(), "baseline": line.y()+line.ascent(), "advance": line.naturalTextWidth(),
             "height": line.height(),
             "families": sorted(set(g.rawFont().familyName() for g in line.glyphRuns()))}
            for i in range(layout.lineCount()) for line in [layout.lineAt(i)]]


def controls(view):
    card = view.cards[view.current]
    items = dict(star=view.head.mark, title=view.head.title_label, model=card.model_label,
                 close=view.head.close_button, body=card.content, header=view.head,
                 more=card.more, toggle=view.mode_toggle, feedback=view.feedback, count=view.feedback.counter,
                 depth=view.adjust_depth, pin=getattr(view, "pin_button", None),
                 divider=getattr(view, "divider", None), pencil=card.inline_adjust,
                 regen=view.adjust_generate if view.mode == "adjust" else card.inline_regenerate,
                 replace=view.adjust_replace if view.mode == "adjust" else card.replace, **view.chips)
    return {k:widget_box(view,v) for k,v in items.items() if v is not None and v.isVisible()}


def screen_png(view, out, name, matte, deck):
    user = ctypes.windll.user32
    rect = wintypes.RECT()
    if not user.GetWindowRect(int(view.winId()), ctypes.byref(rect)):
        raise OSError("GetWindowRect failed")
    bb = (rect.left, rect.top, rect.right, rect.bottom)
    ctypes.windll.dwmapi.DwmFlush()
    im = ImageGrab.grab(bbox=bb, include_layered_windows=True, all_screens=True).convert("RGB")
    w,h = im.size
    # Reject captures on another desktop, on an obscured surface or without our matte.
    if deck.patterned:
        point=deck.mapFromGlobal(view.mapToGlobal(QPoint()))
        q=deck.grab(view.rect().translated(point)).toImage()
        background=Image.fromqimage(q).convert("RGBA")
    else:
        background=Image.new("RGBA",(w,h),matte+(255,))
    if any(sum(abs(a-b) for a,b in zip(im.getpixel(p),background.getpixel(p)))>12
           for p in [(1,1),(w-2,1),(1,h-2),(w-2,h-2)]):
        raise RuntimeError("Synthetic backdrop is not visible on every corner")
    rgba = Image.open(out / (name.split("-")[0] + "-qt.png")).convert("RGBA")
    composed = Image.alpha_composite(background.crop((0,0,*rgba.size)), rgba)
    probe = [(int(w*t), int(h*.19)) for t in (.25,.5,.7)]
    if max(min(sum(abs(a-b) for a,b in zip(im.getpixel((x,y)), composed.getpixel((x+dx,y+dy))[:3]))
               for dx in (-1,0,1) for dy in (-1,0,1)) for x,y in probe) > 45:
        raise RuntimeError("Compositor samples do not identify the fixture window")
    im.save(out/(name+".png"))
    return list(im.size)


def source():
    h=hashlib.sha256()
    for p in sorted(p for p in (ROOT/"src").rglob("*") if p.suffix in (".py",".png",".svg")):
        h.update(p.relative_to(ROOT).as_posix().encode()+b"\0"+p.read_bytes())
    return {"git":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
            "src_sha256":h.hexdigest()}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--qt-only",action="store_true")
    ap.add_argument("--performance",action="store_true")
    args=ap.parse_args()
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    app=QApplication([])
    app.setQuitOnLastWindowClosed(False)
    screen=app.primaryScreen()
    area=screen.availableGeometry()
    origin=area.center()-QPoint(270,155)
    cfg={"language":"zh-CN","theme":"dark","scenario":"daily_dev","candidates":1,"slot_models":[MODEL]}
    fixture=UIFixture(config=cfg)
    runtime=QtRuntime(fixture.app)
    core=fixture.app
    core.set_candidate_count(1)
    core.set_slot_model(0,MODEL)
    core.set_slot_verbosity(0,"简要")
    deck=Backdrop(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
                 Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
    deck.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    deck.setGeometry(origin.x()-20,origin.y()-20,490,370)
    def backdrop(rgb,pattern=False):
        deck.rgb,deck.patterned=rgb,pattern
        deck.update()
        app.processEvents()
        QTest.qWait(75)
    anchor=to_native(origin,screen)
    def open_result():
        session=core.new_enhancement_session("离线合成草稿")
        runtime.open_picker(session.original_draft,anchor,object(),session=session)
        job=session.start_initial(session.candidate_ids[0])
        session.finish(job.ids,TEXT)
        runtime.dispatch(("session_event",job.ids,"success"))
        app.processEvents()
        return runtime.picker
    results={}
    enabled=wintypes.BOOL()
    ctypes.windll.dwmapi.DwmIsCompositionEnabled(ctypes.byref(enabled))
    env=dict(platform=app.platformName(),windows=platform.version(),qt=qVersion(),pyside=__version__,
             screen_count=len(app.screens()),screen_logical=[screen.size().width(),screen.size().height()],
             screen_physical=[ctypes.windll.user32.GetSystemMetrics(i) for i in (0,1)],
             dpr=screen.devicePixelRatio(),logical_dpi=screen.logicalDotsPerInch(),dwm=bool(enabled.value),
             qt_scale_env={k:os.environ[k] for k in ("QT_SCALE_FACTOR","QT_QPA_PLATFORM") if k in os.environ},
             format="Qt QWidget.grab RGBA; desktop Pillow ImageGrab with layered windows RGB",
             color="numeric sRGB assumption; HDR/ICC transform not determined",source=source())
    try:
        with patch("socket.socket.connect",side_effect=AssertionError("Offline fixture")):
            backdrop(MATTE)
            if not args.qt_only:
                deck.show()
                QTest.qWait(100)
            start=time.perf_counter()
            view=open_result()
            first=(time.perf_counter()-start)*1000
            for name in ("R0","R1"):
                if name=="R1":
                    view.cards[0].inline_adjust.click()
                    # Original output is Quick. The screenshot's next rewrite is Full.
                    view.adjust_depth.setCurrentIndex(1)
                view.move(origin)
                QTest.qWait(100)
                if app.focusWidget(): app.focusWidget().clearFocus()
                view.setFocus(Qt.FocusReason.OtherFocusReason)
                QTest.qWait(140)
                shot=view.grab()
                if not shot.save(str(out/(name+"-qt.png"))): raise OSError("PNG save failed")
                rec=dict(logical=[view.width(),view.height()],pixels=[shot.width(),shot.height()],
                         shell=list(view.body_rect().getRect()),controls=controls(view),
                         lines=text_record(view.cards[0]),dpr=view.devicePixelRatioF(),
                         scroll=view.scroller.verticalScrollBar().maximum(),state=view.mode,
                         selected=core.slot_model(0),current_depth=view.cards[0].depth,
                         next_depth=view.cards[0].requested_depth)
                if not args.qt_only:
                    rec["desktop"]=screen_png(view,out,name+"-desktop",MATTE,deck)
                    backdrop(SECOND)
                    screen_png(view,out,name+"-second-matte",SECOND,deck)
                    backdrop(LIGHT)
                    screen_png(view,out,name+"-light",LIGHT,deck)
                    backdrop(LIGHT,True)
                    screen_png(view,out,name+"-pattern",LIGHT,deck)
                    backdrop(MATTE)
                results[name]=rec
            env["window_dpi"]=ctypes.windll.user32.GetDpiForWindow(int(view.winId()))
            ctx=ctypes.windll.user32.GetWindowDpiAwarenessContext
            ctx.restype=ctypes.c_void_p
            env["per_monitor_v2"]=bool(ctypes.windll.user32.AreDpiAwarenessContextsEqual(
                ctypes.c_void_p(ctx(int(view.winId()))),ctypes.c_void_p(-4)))
            runtime.close_picker()
            if args.performance:
                p=psutil.Process()
                opens=[]; stream=[]
                for _ in range(12):
                    start=time.perf_counter(); view=open_result(); app.processEvents()
                    opens.append((time.perf_counter()-start)*1000)
                    for i in range(1,16):
                        start=time.perf_counter()
                        view.update_candidate(0,TEXT[:i*2],"streaming",complete=False)
                        app.processEvents(); stream.append((time.perf_counter()-start)*1000)
                    runtime.close_picker(); app.processEvents()
                view=open_result()
                p.cpu_percent()
                QTest.qWait(1200)
                dump(out/"performance.json",dict(first_ms=first,reopen_ms=opens,stream_ms=stream,
                     idle_cpu_percent=p.cpu_percent(),idle_sample_s=1.2,rss_bytes=p.memory_info().rss,
                     first_samples=1,repeat_samples=len(opens),stream_samples=len(stream)))
    finally:
        dump(out/"capture.json",dict(environment=env,states=results))
        runtime.close_picker(); deck.close(); fixture.close()
    print({k:(v["logical"],v["lines"]) for k,v in results.items()})

if __name__=="__main__":
    main()
