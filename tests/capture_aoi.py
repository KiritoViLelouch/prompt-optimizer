"""Render the actual Memory Center with isolated local author evidence."""

from argparse import ArgumentParser
from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ui_fixture import UIFixture
from aoi.adaptation import add_example
from aoi.store import scope
from test_aoi_adaptation import train
from ui.qt.memory import MemoryCenter
from ui.qt.runtime import QtRuntime


def capture(out):
    out.mkdir(parents=True,exist_ok=True)
    qt=QApplication([])
    for lang in ("en","zh-CN"):
        fixture=UIFixture(config={"language":lang,"theme":"dark","scenario":"development"})
        c=fixture.app
        ctl=QtRuntime(c)
        try:
            c.aoi_store.configure(enabled=True,apply=True,external_examples=True)
            c.aoi_evidence.refresh()
            train(c.aoi_store,Path(fixture.profile.name)/"fixture.json")
            add_example(c.aoi_store,"terms",scope("scenario","development"),permit=True)
            ctl.show_settings()
            center=MemoryCenter(ctl.settings,c,ctl.colors,ctl.confirm)
            center.show()
            for _ in range(100):
                if not center.busy:
                    break
                QTest.qWait(10)
            assert center.state and center.state["rules"][0]["status"]=="active"
            for index,name in enumerate(("controls","rules","sources","semantic")):
                center.tabs.setCurrentIndex(index)
                QTest.qWait(25)
                assert center.grab().save(str(out/f"{lang}-{name}.png"))
            assert center.screen().availableGeometry().contains(center.geometry())
        finally:
            for widget in qt.topLevelWidgets():
                widget.close()
                widget.deleteLater()
            qt.processEvents()
            c.aoi_memory.stop()
            fixture.close()


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    capture(parser.parse_args().output)
