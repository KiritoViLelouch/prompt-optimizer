"""Measure one offline frontend process. Run each sample in a fresh process."""

from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from time import perf_counter

from ui_fixture import SAMPLE, UIFixture


def rss_mib():
    # Windows native performance is measured separately from this Linux fixture.
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return round(int(line.split()[1])/1024, 2)


def benchmark(backend):
    fixture = UIFixture()
    core = fixture.app
    core.UI_LANGUAGE = "en"
    core._cfg.update(language="en", theme="dark", slot_models=["gpt-6-luna", "gemini-3.1-flash-lite"])
    core.UI.update(core.palette("dark", "en"))
    core.CANDIDATES = 3
    draft, _, result = SAMPLE["en"]
    request = object()
    durations = {}

    def measure(name, call):
        start = perf_counter()
        call()
        for _ in range(3):
            settle()
        durations[name] = round((perf_counter()-start)*1000, 2)

    started = perf_counter()
    try:
        if backend == "qt":
            from PySide6.QtWidgets import QApplication
            from ui.qt.runtime import QtRuntime
            app = QApplication([sys.argv[0]])
            runtime = QtRuntime(core)
            settle = app.processEvents

            def capsule():
                runtime.ensure_capsule()
                runtime.show_capsule((100, 100, 680, 420))

            def picker():
                runtime.open_picker(draft, (400, 280), request)

            def update():
                runtime.incoming.emit(("picker_update", request, 1, result, "streaming"))

            settings = runtime.show_settings
        else:
            core._load_tk()
            root = core.tk.Tk()
            root.withdraw()
            settle = root.update

            def capsule():
                core._render_chip(root)
                core._chip_show((100, 100, 680, 420))

            def picker():
                core._skeleton(root, draft, (400, 280), request=request)

            def update():
                core._dispatch_ui(root, ("picker_update", request, 1, result, "streaming"))

            def settings():
                core._render_settings(root)

        settle()
        durations["ui_start_ms"] = round((perf_counter()-started)*1000, 2)
        durations["idle_rss_mib"] = rss_mib()
        measure("first_capsule_ms", capsule)
        measure("picker_open_ms", picker)
        measure("picker_update_ms", update)
        measure("settings_open_ms", settings)
        durations["open_windows_rss_mib"] = rss_mib()
        return durations
    finally:
        fixture.close()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=("qt", "tk"))
    print(json.dumps(benchmark(parser.parse_args().backend)))
