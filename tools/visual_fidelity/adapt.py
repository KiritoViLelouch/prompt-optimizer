"""Exercise responsive layouts, real Widgets and sharing with full iteration, on a synthetic profile."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from capture_overlay import ROOT, TEXT, MODEL, dump, controls, source
from ui_fixture import UIFixture
from ui.qt.runtime import QtRuntime
from ui.qt.windows import to_native

LONG="Review C:\\Projects\\sample\\src\\model_preferences.py before running update_candidate_preference_for_a_long_identifier().\n"


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--dpr",type=float,required=True);ap.add_argument("--images",action="store_true")
    args=ap.parse_args();out=args.out;out.mkdir(parents=True,exist_ok=True)
    app=QApplication([]);app.setQuitOnLastWindowClosed(False)
    dpr=app.primaryScreen().devicePixelRatio();assert abs(dpr-args.dpr)<.02,(dpr,args.dpr)
    results={};old_cursor=QCursor.pos();revision=source()
    def save(v,label):
        if args.images:assert v.grab().save(str(out/(label+".png")))
    try:
        for lang,theme in (("zh-CN","dark"),("en","light")):
            f=UIFixture(config=dict(language=lang,theme=theme,scenario="development"))
            c=f.app;r=QtRuntime(c);labels=lang+"-"+theme
            area=app.primaryScreen().availableGeometry()
            anchor=to_native(area.bottomRight()-QPoint(3,3),app.primaryScreen())
            def open_one(n):
                c.set_candidate_count(n)
                session=c.new_enhancement_session("Synthetic original")
                r.open_picker(session.original_draft,anchor,object(),session=session)
                return r.picker
            def settle():QTest.qWait(35)
            def share(v):
                return dict(font=v.feedback.font().toString(),counter=v.feedback.counter.styleSheet(),
                            spacing=v.chip_row.spacing(),chip_height=v.chips["steps"].height(),
                            role=v.chips["steps"].property("role"),head=v.head.layout().contentsMargins().left())
            try:
                for n in (1,2,3,6):
                    v=open_one(n);settle()
                    assert len(v.cards)==n
                    card=v.cards[0]
                    assert not card.replace.isEnabled()
                    v.update_candidate(0,LONG[:28],"streaming",complete=False)
                    assert not card.replace.isEnabled() and not card.inline_regenerate.isEnabled()
                    if n==1:save(v,labels+"-streaming")
                    v.update_candidate(0,"","error",complete=False)
                    assert card.status.isVisible() and card.inline_regenerate.isEnabled() and not card.replace.isEnabled()
                    if n==1:save(v,labels+"-error")
                    for i in range(n):v.update_candidate(i,(TEXT if lang=="zh-CN" else LONG.strip()) if i==0 else "test","success")
                    settle()
                    assert sum(x.frame.isVisible() for x in v.cards)==n
                    assert area.contains(v.geometry())
                    if n==6:save(v,labels+"-six")
                    if n==1:
                        assert v.scroller.verticalScrollBar().maximum()==0
                        v.update_candidate(0,LONG*120,"success")
                        # Native scroll area relayout and edge clamping arrive as separate posted events.
                        for _ in range(20):
                            settle()
                            if v.scroller.verticalScrollBar().maximum()>0 and area.contains(v.geometry()):break
                        assert v.scroller.verticalScrollBar().maximum()>0 and area.contains(v.geometry()), (
                            lang,dpr,v.geometry().getRect(),area.getRect(),v.scroller.verticalScrollBar().maximum())
                        save(v,labels+"-long")
                        v.update_candidate(0,TEXT,"success")
                        for _ in range(20):
                            settle()
                            if v.scroller.verticalScrollBar().maximum()==0:break
                        assert v.scroller.verticalScrollBar().maximum()==0, ("short result did not shrink",v.geometry())
                        if args.images:
                            # Move away from the screen edge once the edge-clamp case has passed.
                            v.move(area.center()-v.rect().center());v.raise_();settle()
                            button=card.inline_regenerate
                            QCursor.setPos(v.mapToGlobal(QPoint(5,5)));settle()
                            QCursor.setPos(button.mapToGlobal(button.rect().center()))
                            for _ in range(12):
                                settle()
                                if button.underMouse():break
                            assert button.underMouse(), (lang,button.geometry(),v.geometry(),QCursor.pos())
                            save(v,labels+"-hover")
                        QTest.mousePress(card.inline_adjust,Qt.MouseButton.LeftButton);assert card.inline_adjust.isDown()
                        save(v,labels+"-pressed")
                        QTest.mouseRelease(card.inline_adjust,Qt.MouseButton.LeftButton);settle()
                        assert v.mode=="adjust"
                        v.feedback.setPlainText("保留语气");card.model_label.click();settle()
                        assert card.model_menu.isVisible()
                        save(card.model_menu,labels+"-menu")
                        with patch.object(c,"run_enhancement") as sent:
                            v.apply_preference(0,"model","gemini:long-synthetic-identity-with-variants-0123456789")
                            assert "long-synthetic" not in card.model_label.text()
                            assert "long-synthetic" in card.model_label.toolTip()
                            assert card.text==TEXT
                            sent.assert_not_called()
                        card.model_menu.close()
                        if n==1:
                            v.update_candidate(0,TEXT,"success",model=card.requested_model)
                            assert card.model_label.width()<155 and "…" in card.model_label.text()
                            save(v,labels+"-long-model")
                        card.full_action.trigger();settle()
                        after=share(v);save(v,labels+"-full")
                        v.set_mode("compare");settle();assert v.detail_footer.isVisible()
                        save(v,labels+"-compare")
                        r.close_picker();v=open_one(1)
                        v.update_candidate(0,TEXT,"success")
                        v.cards[0].full_action.trigger();settle()
                        assert after==share(v),(after,share(v))
                    results[labels+"-"+str(n)]="PASS"
                    r.close_picker();settle()
                r.show_settings();settle();assert r.settings.isVisible()
                r.setting_changed("page","models");settle();save(r.settings,labels+"-settings")
                r.settings.close()
                results[labels+"-shared-pages"]="PASS"
            finally:r.close_picker();f.close()
    finally:
        if args.images:QCursor.setPos(old_cursor)
        dump(out/"adapt.json",dict(platform=app.platformName(),dpr=dpr,source=revision,cases=results))
    print(dpr,results)
if __name__=="__main__":main()
