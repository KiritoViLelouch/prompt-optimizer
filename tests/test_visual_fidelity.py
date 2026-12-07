import os
from struct import unpack
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch
import zlib

from ui_fixture import UIFixture
from ui_design import BRAND, Capsule, capsule_region, font_family, palette, px
from ui_raster import capsule_png, glyph_png
from ui_strings import translate


def scanlines(png):
    width, height = unpack(">2I", png[16:24])
    offset = 8
    chunks = []
    while offset < len(png):
        size = unpack(">I", png[offset:offset+4])[0]
        if png[offset+4:offset+8] == b"IDAT":
            chunks.append(png[offset+8:offset+8+size])
        offset += 12 + size
    data = zlib.decompress(b"".join(chunks))
    assert len(data) == height * (1 + width*4)
    return width, height, data


class RasterTests(unittest.TestCase):
    def test_gradient_coverage_and_raster_cache(self):
        colors = dict(top=BRAND["capsule_top"], bottom=BRAND["midnight"],
                      cyan=BRAND["sky"], violet=BRAND["violet"], rim=BRAND["edge_mid"])
        shell = capsule_png(164, 36, **colors)
        self.assertIs(shell, capsule_png(164, 36, **colors))
        width, height, data = scanlines(shell)
        self.assertEqual((width, height), (164, 36))
        stride = 1 + width*4

        def pixel(x, y):
            start = stride*y + 1 + x*4
            return tuple(data[start:start+4])

        self.assertEqual(pixel(0, 0)[3], 0)
        self.assertGreater(pixel(82, 0)[3], 0)  # the feathered edge
        self.assertGreater(pixel(36, 2)[1], pixel(128, 2)[1])  # cyan towards violet
        for kind in ("mic", "brand", "gear"):
            _, _, raster = scanlines(glyph_png(kind, 18, "#FFFFFF", "#C4B5FD", "#38BDF8"))
            alphas = {raster[row*73+1+column*4+3] for row in range(18) for column in range(18)}
            self.assertIn(0, alphas)
            self.assertIn(255, alphas)
            self.assertTrue(alphas - {0, 255}, kind)


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "A Tk display is required")
class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.fixture = UIFixture()
        self.fixture.app._load_tk()
        self.addCleanup(self.fixture.close)
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def test_capsule_text_and_hit_alignment_all_dpis(self):
        for scale in (1, 1.25, 1.5, 2):
            self.root.tk.call("tk", "scaling", 96 * scale / 72)
            for base_width in (108, 118, 164, 200):
                for language in ("en", "zh-CN"):
                    with self.subTest(scale=scale, width=base_width, language=language):
                        width, height = px(self.root, base_width), px(self.root, 36)
                        view = Capsule(self.root, lambda key: translate(language, key), {},
                                       width=width, height=height, show_hint=lambda _: None,
                                       hide_hint=lambda: None, family=font_family(language))
                        cut = round(width / 5)
                        left, top, right, bottom = view.bbox("label")
                        self.assertGreaterEqual(left, cut + round(height * .125))
                        self.assertLessEqual(right, width-cut-round(height * .125))
                        self.assertGreaterEqual(top, 0)
                        self.assertLessEqual(bottom, height)
                        self.assertEqual(capsule_region(cut-1, height/2, width, height), "voice")
                        self.assertEqual(capsule_region(cut, height/2, width, height), "optimize")
                        self.assertEqual(capsule_region(width-cut, height/2, width, height), "settings")
                        view.destroy()

    def test_every_picker_count_and_wrapping_all_dpis(self):
        app = self.fixture.app
        for scale in (1, 1.25, 1.5, 2):
            self.root.tk.call("tk", "scaling", 96 * scale / 72)
            for language in ("en", "zh-CN"):
                app.UI_LANGUAGE = language
                app.UI.update(palette("dark", language))
                for count in range(1, 7):
                    with self.subTest(scale=scale, language=language, count=count):
                        app.CANDIDATES = count
                        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                        app._skeleton(self.root, "虚构草稿" * 120, (sw-4, sh-4))
                        app._update_picker(0, "release notes, changes and fixes. " * 160, state="streaming")
                        self.root.update()
                        state = app._picker_state
                        win = state["win"]
                        self.assertEqual(len(state["cards"]), count)
                        self.assertLessEqual(win.winfo_x()+win.winfo_width(), sw)
                        self.assertLessEqual(win.winfo_y()+win.winfo_height(), sh)
                        self.assertGreater(state["cards"][0]["body"].winfo_width(), 24)
                        self.assertLessEqual(int(state["cards"][0]["body"].cget("wraplength")),
                                             state["cards"][0]["body"].winfo_width())
                        state["canvas"].yview_moveto(1)
                        self.root.update()
                        self.assertEqual(state["canvas"].yview()[1], 1.0)
                        app._close_picker()

    def test_settings_controls_fit_or_wrap_at_all_dpis(self):
        app = self.fixture.app
        app.CANDIDATES = 6
        for scale in (1, 1.25, 1.5, 2):
            self.root.tk.call("tk", "scaling", 96 * scale / 72)
            for language in ("en", "zh-CN"):
                app.UI_LANGUAGE = language
                app.UI.update(palette("dark", language))
                app._render_settings(self.root)
                self.root.update()
                win = app._settings["win"]

                def descendants(parent):
                    for child in parent.winfo_children():
                        yield child
                        yield from descendants(child)

                buttons = [item for item in descendants(win)
                           if isinstance(item, ttk.Button) and item.cget("text") in "123456"
                           and item.cget("text")]
                self.assertEqual(len(buttons), 12)
                for control in buttons:
                    self.assertLessEqual(control.winfo_x()+control.winfo_width(),
                                         control.master.winfo_width() + 1)
                app._close_settings()

    def test_negative_monitor_work_area_clamp(self):
        app = self.fixture.app
        self.assertEqual(app._clamp_position((-1920, -100, 0, 980), 200, 60, -70, -200), (-208, -92))

    def test_empty_windows_monitor_work_area_uses_tk_screen(self):
        app = self.fixture.app
        with patch.object(app.sys, "platform", "win32"):
            self.assertEqual(app._work_area(self.root, (400, 300)),
                             (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()))


if __name__ == "__main__":
    unittest.main()
