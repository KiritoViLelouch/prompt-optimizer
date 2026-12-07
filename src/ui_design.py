"""Shared Tk styling and the three-region capsule renderer."""

import sys
import tkinter as tk
from enum import Enum

BRAND = {
    "midnight": "#0B1020", "secondary": "#151C2D", "card": "#222B3E",
    "hover": "#344055", "violet": "#8B5CF6", "action": "#7C3AED",
    "sky": "#38BDF8", "lavender": "#C4B5FD", "snow": "#F8FAFC", "muted": "#94A3B8",
}
THEMES = {
    "dark": dict(background=BRAND["midnight"], surface=BRAND["secondary"],
                 surface2=BRAND["card"], hover=BRAND["hover"], border="#3C4962",
                 text=BRAND["snow"], muted=BRAND["muted"], accent=BRAND["lavender"],
                 success="#86EFAC", error="#FDA4AF", warning="#FCD34D"),
    "light": dict(background="#EAE7F6", surface="#FAF9FF",
                  surface2="#F0EDF9", hover="#E7DFFD", border="#D7D0E6",
                  text="#1C1732", muted="#5E5771", accent="#5B21B6",
                  success="#166534", error="#A31643", warning="#854D0E"),
}
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}
CAPSULE_SIZE = (164, 36)


class VoiceState(Enum):
    DISABLED = "disabled"
    IDLE = "voice"
    RECORDING = "recording"
    TRANSCRIBING = "transcribing"
    READY = "voice_ready"
    ERROR = "voice_error"


def font_family(language):
    if sys.platform == "win32":
        return "Microsoft YaHei UI" if language == "zh-CN" else "Segoe UI"
    return "Noto Sans CJK SC" if language == "zh-CN" else "DejaVu Sans"


def palette(theme, language="en"):
    return {**THEMES.get(theme, THEMES["light"]), "font": font_family(language),
            "action": BRAND["action"], "on_action": BRAND["snow"]}


def button(parent, theme, text, command, *, primary=False, compact=False):
    bg = theme["action"] if primary else theme["surface2"]
    fg = theme["on_action"] if primary else theme["text"]
    return tk.Button(
        parent, text=text, command=command, cursor="hand2", relief="flat",
        bg=bg, fg=fg, activebackground=theme["hover"], activeforeground=theme["text"],
        disabledforeground=theme["muted"], highlightbackground=theme["surface"],
        highlightcolor=theme["accent"], highlightthickness=1, borderwidth=0,
        padx=SPACE["sm"] if compact else SPACE["md"], pady=3 if compact else 6,
        font=(theme["font"], 9, "bold" if primary else "normal"),
    )


def brand_mark(canvas, x, y, size):
    r = size / 2
    canvas.create_oval(x-r, y-r, x+r, y+r, fill=BRAND["midnight"], outline=BRAND["violet"])
    canvas.create_line(x-r*.56, y-r*.35, x-r*.17, y, x-r*.56, y+r*.34,
                       width=1.6, fill=BRAND["sky"], capstyle="round", joinstyle="round")
    canvas.create_line(x+r*.02, y+r*.35, x+r*.50, y+r*.35, width=1.6,
                       fill=BRAND["lavender"], capstyle="round")
    canvas.create_polygon(x+r*.42, y-r*.58, x+r*.52, y-r*.28, x+r*.76, y-r*.18,
                          x+r*.52, y-r*.09, x+r*.42, y+r*.14, x+r*.31, y-r*.09,
                          x+r*.10, y-r*.18, x+r*.31, y-r*.28, fill=BRAND["lavender"])


def heading(parent, theme, title, *, subtitle=None):
    frame = tk.Frame(parent, bg=theme["surface"])
    mark = tk.Canvas(frame, bg=theme["surface"], width=32, height=32,
                     borderwidth=0, highlightthickness=0)
    mark.pack(side="left", padx=(0, SPACE["sm"]))
    brand_mark(mark, 16, 16, 26)
    column = tk.Frame(frame, bg=theme["surface"])
    column.pack(side="left")
    label = tk.Label(column, text=title, bg=theme["surface"], fg=theme["text"],
                     font=(theme["font"], 13, "bold"), anchor="w")
    label.pack(anchor="w")
    if subtitle:
        tk.Label(column, text=subtitle, bg=theme["surface"], fg=theme["muted"],
                 font=(theme["font"], 9), anchor="w").pack(anchor="w")
    return frame, (frame, mark, column, label)


def card(parent, theme, *, padx=SPACE["sm"], pady=(0, SPACE["sm"])):
    frame = tk.Frame(parent, bg=theme["surface"])
    frame.pack(fill="x", padx=padx, pady=pady)
    backing = tk.Canvas(frame, bg=theme["surface"], borderwidth=0, highlightthickness=0)
    backing.place(relwidth=1, relheight=1)
    body = tk.Frame(frame, bg=theme["surface2"])
    body.pack(fill="x", padx=SPACE["sm"], pady=SPACE["sm"])

    def paint(event):
        backing.delete("card")
        w, h = event.width - 1, event.height - 1
        r = min(11, w // 2, h // 2)
        points = (r, 1, w-r, 1, w-1, 1, w-1, r, w-1, h-r, w-1, h-1,
                  w-r, h-1, r, h-1, 1, h-1, 1, h-r, 1, r, 1, 1)
        backing.create_polygon(points, smooth=True, fill=theme["surface2"],
                               outline=theme["border"], tags="card")

    backing.bind("<Configure>", paint)
    return body


def section(parent, theme, title):
    inner = card(parent, theme, pady=(0, SPACE["md"]))
    tk.Label(inner, text=title, bg=theme["surface2"], fg=theme["accent"],
             font=(theme["font"], 10, "bold"), anchor="w").pack(fill="x", pady=(2, SPACE["sm"]))
    return inner


class ScrollPane(tk.Frame):
    def __init__(self, parent, theme, *, height=100):
        super().__init__(parent, bg=theme["surface"])
        self.canvas = tk.Canvas(self, bg=theme["surface"], height=height,
                                highlightthickness=0, borderwidth=0)
        bar = tk.Scrollbar(self, command=self.canvas.yview, width=10, borderwidth=0,
                           highlightthickness=0, bg=theme["border"],
                           activebackground=theme["hover"], troughcolor=theme["surface2"])
        self.body = tk.Frame(self.canvas, bg=theme["surface"])
        self.item = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(side="left", expand=True, fill="both")
        bar.pack(side="right", fill="y")
        self.body.bind("<Configure>", self._update_region)
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(self.item, width=event.width))
        # Bind at the Toplevel tag so scrolling doesn't affect other windows.
        window = parent.winfo_toplevel()
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            window.bind(event, self._wheel)

    def _update_region(self, _event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _wheel(self, event):
        if event.num in (4, 5):
            units = -1 if event.num == 4 else 1
        else:
            units = -int(event.delta / 120)
        if units:
            self.canvas.yview_scroll(units, "units")


def capsule_region(x, y, width, height):
    """Three disjoint hit regions, with a 2 px safety border."""
    if not 2 <= x < width - 2 or not 2 <= y < height - 2:
        return None
    side = min(height + 2, width // 4)
    if x < side:
        return "voice"
    if x >= width - side:
        return "settings"
    return "optimize"


class Capsule(tk.Canvas):
    """Draw and dispatch controls. Only a supplied, explicit callback can act."""

    def __init__(self, parent, translator, actions, *, width, height, show_hint, hide_hint, family=None):
        super().__init__(parent, width=width, height=height, highlightthickness=0,
                         borderwidth=0, bg=BRAND["midnight"], takefocus=False)
        self.w, self.h = width, height
        self.family = family or font_family("en")
        self.tr = translator
        self.actions = actions
        self.show_hint, self.hide_hint = show_hint, hide_hint
        self.hovered = self.pressed = self.hint_job = None
        self.voice = VoiceState.DISABLED
        self.optimizing = self.cooldown = False
        self.bind("<Motion>", self._motion)
        self.bind("<Enter>", self._motion)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.paint()

    def _hint(self, region):
        if region == "voice":
            return self.tr("voice_unavailable" if self.voice is VoiceState.DISABLED else self.voice.value)
        if region == "optimize":
            return self.tr("optimizing" if self.optimizing else "cooldown" if self.cooldown else "optimize")
        return self.tr("settings")

    def _motion(self, event):
        region = capsule_region(event.x, event.y, self.w, self.h)
        if self.hovered == region:
            return
        self._cancel_hint()
        self.hovered = region
        blocked = region == "voice" and self.voice is VoiceState.DISABLED
        self.configure(cursor="hand2" if region and not blocked else "")
        if region:
            self.hint_job = self.after(450, lambda: self.show_hint(self._hint(region)))
        self.paint()

    def _cancel_hint(self):
        if self.hint_job is not None:
            self.after_cancel(self.hint_job)
            self.hint_job = None
        self.hide_hint()

    def _leave(self, _event=None):
        self._cancel_hint()
        self.hovered = self.pressed = None
        self.paint()

    def _press(self, event):
        self._cancel_hint()
        self.pressed = capsule_region(event.x, event.y, self.w, self.h)
        self.paint()

    def _release(self, event):
        region = capsule_region(event.x, event.y, self.w, self.h)
        pressed, self.pressed = self.pressed, None
        self.paint()
        if region is None or region != pressed:
            return
        if region == "optimize" and (self.optimizing or self.cooldown):
            return
        action = "voice_unavailable" if region == "voice" and self.voice is VoiceState.DISABLED else region
        callback = self.actions.get(action)
        if callback is not None:
            callback()

    def paint(self):
        self.delete("all")
        w, h = self.w, self.h
        side = min(h + 2, w // 4)
        y = h / 2
        # Two rounded strokes, from a cool blue shadow to a quiet violet inset.
        for pad, color in ((1, "#323B67"), (3, BRAND["violet"])):
            d = h - 2 * pad
            self.create_oval(pad, pad, pad+d, h-pad, outline=color)
            self.create_oval(w-pad-d, pad, w-pad, h-pad, outline=color)
            self.create_rectangle(pad+d/2, pad, w-pad-d/2, h-pad,
                                  fill=BRAND["midnight"], outline="")
            self.create_line(pad+d/2, pad, w-pad-d/2, pad, fill=color)
            self.create_line(pad+d/2, h-pad, w-pad-d/2, h-pad, fill=color)
        for region, left, right in (("voice", 5, side), ("optimize", side, w-side),
                                     ("settings", w-side, w-5)):
            bg = (BRAND["action"] if self.pressed == region else BRAND["hover"]
                  if self.hovered == region else BRAND["card"] if region == "optimize" else "")
            if region == "voice" and self.voice is VoiceState.DISABLED:
                bg = BRAND["secondary"] if self.hovered == "voice" else ""
            if bg:
                self.create_rectangle(left+2, 7, right-2, h-7, fill=bg, outline="")
        for x in (side, w-side):
            self.create_line(x, 9, x, h-9, fill="#435174")
        mic = side / 2 + 2
        mic_color = ("#FDA4AF" if self.voice is VoiceState.RECORDING else
                     BRAND["muted"] if self.voice is VoiceState.DISABLED else BRAND["snow"])
        self.create_oval(mic-3, y-7, mic+3, y+3, outline=mic_color, width=1.5)
        self.create_arc(mic-6, y-6, mic+6, y+7, start=180, extent=180,
                        style="arc", outline=mic_color, width=1.4)
        self.create_line(mic, y+6, mic, y+9, fill=mic_color, width=1.4)
        gear = w - side / 2 - 2
        self.create_oval(gear-5, y-5, gear+5, y+5, outline=BRAND["lavender"], width=1.5)
        self.create_oval(gear-2, y-2, gear+2, y+2, fill=BRAND["lavender"], outline="")
        for a, b, c, d in ((-7, 0, -5, 0), (7, 0, 5, 0), (0, -7, 0, -5),
                            (0, 7, 0, 5), (-5, -5, -4, -4), (5, 5, 4, 4),
                            (-5, 5, -4, 4), (5, -5, 4, -4)):
            self.create_line(gear+a, y+b, gear+c, y+d, fill=BRAND["lavender"], width=1.5)
        compact = w < 142
        brand_mark(self, side + 8 if compact else side + 12, y, 12 if compact else 16)
        self.create_text(side + (16 if compact else 24), y, anchor="w", text=self.tr("optimize"),
                         font=(self.family, 7 if compact else 9, "bold"),
                         fill=BRAND["muted"] if self.cooldown else BRAND["snow"])
        if self.optimizing or self.voice is VoiceState.RECORDING:
            cx = w-side-6 if self.optimizing else side-8
            self.create_oval(cx-2, 6, cx+2, 10, fill=BRAND["sky"] if self.optimizing else "#FDA4AF", outline="")
