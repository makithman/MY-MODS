#!/usr/bin/env python3
"""
Mini Random Car Gen
===================

One small window that builds a new car from any car in the library:

  * two paint colours - pick them, or roll a random vivid pair
  * a PNG of your own tiled over the paint, at the size, density, opacity
    and random turn / size you set (a live preview shows the tiling)
  * a widebody of ONLY fender width, fender size and wheel track, front and
    rear (no skirts, bumper tuck, camber or preset on top)
  * coloured flames, longer or shorter, wider or thinner
  * words painted on the car (its name, your tag, your words), each in a
    different font - random bold fonts, any font, or the fonts you tick -
    and the same fonts on the Content Manager skin icon and car badge and
    on the car's in-car digital dash
  * the new car's name, description and author in Content Manager in a
    different letter style (bold, script, fraktur, double-struck...), with
    the car's build details written into its description
  * RANDOMIZE ALL rolls every setting; each section can also roll on its own
    and re-roll for every car, so "Cars to build: 10" makes ten different cars

It runs AC Car Studio (ac_skin_studio.py) hidden behind it and uses the same
build as the studio's RANDOM LOOK + WIDEBODY button, so the new cars come out
exactly like that button's: a new car folder with only the new skin, the drift
package as set on the studio's FLAMES tab, and the grip / power from its
TYRES tab.  The original cars are never changed.

Run:   python mini_car_gen.py            (or double-click "Mini Random Car Gen.bat")
       python mini_car_gen.py --root "D:\\Steam\\steamapps\\common\\assettocorsa"
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
import os
import random
import re
import sys
import traceback
import tkinter as tk
import tkinter.font as tkfont
from tkinter import colorchooser, filedialog, messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
from PIL import Image, ImageTk  # noqa: E402

import ac_skin_studio as S  # noqa: E402
import car_text_fonts as T  # noqa: E402
import cm_text_styles as CMS  # noqa: E402

APP_TITLE = "Mini Random Car Gen"
SETTINGS_KEY = "mini_gen"
PREVIEW_PX = 120
HEAD_FG = "#f0abfc"      # section headings
HELP_FG = "#a3acba"      # explanations under them

STYLES = (("opposites", "Opposites"), ("any", "Any two"), ("close", "Close shades"))

DEFAULTS = {
    "car": "", "random_car": False,
    "c1": [255, 0, 90], "c2": [0, 200, 255], "style": "opposites", "rand_colors": True,
    "tile_on": True, "tile_png": "", "tile_size": 6.0, "tile_count": 14,
    "tile_opacity": 100.0, "tile_turn": 40.0, "tile_scale": 20.0, "tile_gap": 0.0,
    "rand_tile": True, "words": True, "tint_png": False,
    "wide_on": True, "front": 55.0, "rear": 110.0, "rand_wide": True,
    "fsize_front": 720.0, "fsize_rear": 880.0, "track_front": 35.0, "track_rear": 70.0,
    "flames_on": True, "flame_rgb": [0, 120, 255], "flame_match": True,
    "flame_len": 150.0, "flame_wid": 130.0, "rand_flames": True,
    "word_list": "", "word_name": True, "word_tag": True, "word_drift": True,
    "words_min": 3.0, "words_max": 6.0, "wsize_min": 6.0, "wsize_max": 14.0,
    "woutline": 14.0, "wsideways": True,
    "font_mode": "bold", "fonts_picked": [], "icon_on": True, "badge_on": True,
    "dash_on": True, "icon_text": "{tag}",
    "cm_style": "random", "cm_name": True, "cm_desc": True, "cm_author": True,
    "cm_skin": True, "cm_brand": False, "cm_details": True,
    "count": 1, "geo": "",
}


# ---------------------------------------------------------------------------
# random rolls (own generator: the studio's COLOR OPTIONS seed reseeds the
# shared one, which would give every car the same "random" look)
# ---------------------------------------------------------------------------
def roll_colours(rng: random.Random, style: str) -> list:
    """Two vivid colours: opposites, any two, or two close shades."""
    h1 = rng.random()
    if style == "opposites":
        h2 = h1 + 0.5 + rng.uniform(-0.03, 0.03)
    elif style == "close":
        h2 = h1 + rng.choice((-1, 1)) * rng.uniform(0.07, 0.16)
    else:
        h2 = h1 + rng.uniform(0.22, 0.78)
    return [S._hsv255(h1, rng.uniform(0.9, 1.0), 1.0),
            S._hsv255(h2, rng.uniform(0.9, 1.0), 1.0)]


def roll_tile(rng: random.Random) -> dict:
    """Density first, then a size that fills a sensible share of each tile."""
    count = rng.randint(6, 26)
    size = rng.uniform(0.45, 1.05) / count
    return {"tile_count": count, "tile_size": round(max(1.0, min(30.0, size * 100)), 1),
            "tile_opacity": float(rng.choice((70, 85, 100, 100))),
            "tile_turn": float(rng.choice((0, 15, 30, 45, 90, 180))),
            "tile_scale": float(rng.randint(0, 10) * 5),
            "tile_gap": float(rng.choice((-20, 0, 0, 20, 50)))}


def roll_widebody(rng: random.Random) -> dict:
    """Fender width, fender size and wheel track, front and rear.  The rear is
    at least as wide as the front, and each wheel track stays inside its
    fender (45-80 % of the flare) so the wheels sit under the arches."""
    front = 5 * rng.randint(4, 24)                         # 20 .. 120 mm out
    rear = min(300, front + 5 * rng.randint(0, 24))
    size_f = 10 * rng.randint(55, 95)                      # 550 .. 950 mm
    size_r = min(1300, size_f + 10 * rng.randint(0, 25))
    track_f = 5 * round(front * rng.uniform(0.45, 0.8) / 5)
    track_r = max(track_f, 5 * round(rear * rng.uniform(0.45, 0.8) / 5))
    return {"front": float(front), "rear": float(rear),
            "fsize_front": float(size_f), "fsize_rear": float(size_r),
            "track_front": float(track_f), "track_rear": float(track_r)}


def roll_flames(rng: random.Random) -> dict:
    return {"flame_rgb": list(S._hsv255(rng.random(), 1.0, 1.0)),
            "flame_len": float(5 * rng.randint(16, 52)),    # 80 .. 260 %
            "flame_wid": float(5 * rng.randint(14, 40))}    # 70 .. 200 %


def roll_text(rng: random.Random) -> dict:
    """How many words, how big, how thick the outline."""
    lo = rng.randint(2, 6)
    smin = float(rng.choice((4, 5, 6, 8)))
    return {"words_min": float(lo), "words_max": float(lo + rng.randint(0, 4)),
            "wsize_min": smin, "wsize_max": smin + float(rng.choice((4, 6, 8, 12))),
            "woutline": float(rng.choice((8, 12, 14, 18, 22)))}


class QuietDialogs:
    """While a car builds, the studio's message boxes go to the log instead of
    popping up behind the window; questions are answered yes."""

    def __init__(self, log):
        self.log = log
        self.errors = []

    def __enter__(self):
        mb = S.messagebox
        self.saved = (mb.showinfo, mb.showwarning, mb.showerror, mb.askyesno, mb.askokcancel)

        def first(title=None, message=None, *_a, **_k):
            line = (str(message or "").strip().splitlines() or [""])[0]
            return f"{title}: {line}" if title else line

        def info(*a, **k):
            self.log(first(*a, **k), "info")

        def warn(*a, **k):
            self.log(first(*a, **k), "warn")

        def err(*a, **k):
            text = first(*a, **k)
            self.errors.append(text)
            self.log(text, "err")

        mb.showinfo, mb.showwarning, mb.showerror = info, warn, err
        mb.askyesno = mb.askokcancel = lambda *a, **k: True
        return self

    def __exit__(self, *_exc):
        mb = S.messagebox
        (mb.showinfo, mb.showwarning, mb.showerror, mb.askyesno, mb.askokcancel) = self.saved
        return False


class MiniGen(tk.Toplevel):
    def __init__(self, studio, cfg: dict | None = None):
        super().__init__(studio)
        self.studio = studio
        self.lib = studio.skin
        self.rng = random.Random()
        c = dict(DEFAULTS)
        if not c["tile_png"] and S.LOOK_STATE.get("tile_picture"):
            c["tile_png"] = S.LOOK_STATE["tile_picture"]
        c.update(cfg or {})
        self.cfg = c
        self._busy = False
        self._stop = False
        self._rolling = False
        self._preview_job = None
        self._preview_seed = self.rng.randint(1, 99999)
        self._preview_pat = self.rng.choice(S.LEAF_PATTERNS)
        self._log_i = len(S.DEBUG.history)
        self._thumb = None
        self._pv = None
        # Flame size 100 % = what the studio's own GENERATE gives with your
        # FLAMES tab as you left it.  Fixed here: the panel's own "100 %"
        # follows the car it last built, so it would stack from car to car.
        fv = studio.flames.v
        self._fl_base = (max(0.01, float(fv["length"].get())),
                         max(0.01, float(fv["size"].get())))

        self.title(APP_TITLE)
        self.configure(bg=S.BG)
        self._setup_fonts()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.c1 = tuple(c["c1"])
        self.c2 = tuple(c["c2"])
        self.flame_rgb = tuple(c["flame_rgb"])
        self._make_vars()
        self._build()
        if c.get("geo"):
            try:
                self.geometry(studio._fit_to_desktop(c["geo"]))
            except Exception:
                pass
        self._refresh_tag_example()
        self._refresh_png_thumb()
        self._schedule_preview()
        self.after(250, self._pump_log)
        self.log(f"{len(self.lib.cars)} cars found in {self.lib.ac_root}", "status")

    # ------------------------------------------------------------------ vars
    def _make_vars(self):
        c = self.cfg
        B, D = tk.BooleanVar, tk.DoubleVar
        self.v_car = tk.StringVar(value="")
        self.v_rand_car = B(value=bool(c["random_car"]))
        self.v_style = tk.StringVar(value=dict(STYLES).get(c["style"], "Opposites"))
        self.v_rand_col = B(value=bool(c["rand_colors"]))
        self.v_tile_on = B(value=bool(c["tile_on"]))
        self.v_png = tk.StringVar(value=c["tile_png"])
        self.v_tsize = D(value=float(c["tile_size"]))
        self.v_tcount = D(value=float(c["tile_count"]))
        self.v_topac = D(value=float(c["tile_opacity"]))
        self.v_tturn = D(value=float(c["tile_turn"]))
        self.v_tscale = D(value=float(c["tile_scale"]))
        self.v_tgap = D(value=float(c["tile_gap"]))
        self.v_rand_tile = B(value=bool(c["rand_tile"]))
        self.v_words = B(value=bool(c["words"]))
        self.v_tint_png = B(value=bool(c["tint_png"]))
        self.v_word_list = tk.StringVar(value=c["word_list"])
        self.v_word_name = B(value=bool(c["word_name"]))
        self.v_word_tag = B(value=bool(c["word_tag"]))
        self.v_word_drift = B(value=bool(c["word_drift"]))
        self.v_wmin = D(value=float(c["words_min"]))
        self.v_wmax = D(value=float(c["words_max"]))
        self.v_wsmin = D(value=float(c["wsize_min"]))
        self.v_wsmax = D(value=float(c["wsize_max"]))
        self.v_wout = D(value=float(c["woutline"]))
        self.v_wside = B(value=bool(c["wsideways"]))
        self.v_font_mode = tk.StringVar(value=c["font_mode"] if c["font_mode"] in
                                        dict(T.MODES) else "bold")
        self.fonts_picked = [str(x) for x in (c["fonts_picked"] or [])]
        self.v_icon_on = B(value=bool(c["icon_on"]))
        self.v_badge_on = B(value=bool(c["badge_on"]))
        self.v_dash_on = B(value=bool(c["dash_on"]))
        self.v_icon_text = tk.StringVar(value=c["icon_text"])
        self.v_cm_style = tk.StringVar(value=self._cm_style_label(c["cm_style"]))
        self.v_cm_name = B(value=bool(c["cm_name"]))
        self.v_cm_desc = B(value=bool(c["cm_desc"]))
        self.v_cm_author = B(value=bool(c["cm_author"]))
        self.v_cm_skin = B(value=bool(c["cm_skin"]))
        self.v_cm_brand = B(value=bool(c["cm_brand"]))
        self.v_cm_details = B(value=bool(c["cm_details"]))
        self.v_wide_on = B(value=bool(c["wide_on"]))
        self.v_front = D(value=float(c["front"]))
        self.v_rear = D(value=float(c["rear"]))
        self.v_rand_wide = B(value=bool(c["rand_wide"]))
        self.v_fsize_f = D(value=float(c["fsize_front"]))
        self.v_fsize_r = D(value=float(c["fsize_rear"]))
        self.v_track_f = D(value=float(c["track_front"]))
        self.v_track_r = D(value=float(c["track_rear"]))
        self.v_fl_on = B(value=bool(c["flames_on"]))
        self.v_fl_match = B(value=bool(c["flame_match"]))
        self.v_flen = D(value=float(c["flame_len"]))
        self.v_fwid = D(value=float(c["flame_wid"]))
        self.v_rand_fl = B(value=bool(c["rand_flames"]))
        self.v_drift = B(value=bool(self.studio.flames.v_drift.get()))
        self.v_count = tk.IntVar(value=int(c["count"]))
        self.v_sym = tk.StringVar(value=S.GROUP_STATE["symbol"])
        self.v_tagname = tk.StringVar(value=S.GROUP_STATE["name"])
        self.v_state = tk.StringVar(value="ready")

    def state_dict(self) -> dict:
        def num(v, d):
            try:
                return float(v.get())
            except (tk.TclError, ValueError):
                return d
        return {
            "car": self.v_car.get(), "random_car": self.v_rand_car.get(),
            "c1": list(self.c1), "c2": list(self.c2), "style": self._style_key(),
            "rand_colors": self.v_rand_col.get(),
            "tile_on": self.v_tile_on.get(), "tile_png": self.v_png.get().strip(),
            "tile_size": num(self.v_tsize, 6.0), "tile_count": int(round(num(self.v_tcount, 14))),
            "tile_opacity": num(self.v_topac, 100), "tile_turn": num(self.v_tturn, 40),
            "tile_scale": num(self.v_tscale, 20), "tile_gap": num(self.v_tgap, 0),
            "rand_tile": self.v_rand_tile.get(), "words": self.v_words.get(),
            "tint_png": self.v_tint_png.get(),
            "wide_on": self.v_wide_on.get(), "front": num(self.v_front, 55),
            "rear": num(self.v_rear, 110), "rand_wide": self.v_rand_wide.get(),
            "fsize_front": num(self.v_fsize_f, 720), "fsize_rear": num(self.v_fsize_r, 880),
            "track_front": num(self.v_track_f, 35), "track_rear": num(self.v_track_r, 70),
            "flames_on": self.v_fl_on.get(), "flame_rgb": list(self.flame_rgb),
            "flame_match": self.v_fl_match.get(), "flame_len": num(self.v_flen, 150),
            "flame_wid": num(self.v_fwid, 130), "rand_flames": self.v_rand_fl.get(),
            "word_list": self.v_word_list.get(), "word_name": self.v_word_name.get(),
            "word_tag": self.v_word_tag.get(), "word_drift": self.v_word_drift.get(),
            "words_min": num(self.v_wmin, 3), "words_max": num(self.v_wmax, 6),
            "wsize_min": num(self.v_wsmin, 6), "wsize_max": num(self.v_wsmax, 14),
            "woutline": num(self.v_wout, 14), "wsideways": self.v_wside.get(),
            "font_mode": self.v_font_mode.get(), "fonts_picked": list(self.fonts_picked),
            "icon_on": self.v_icon_on.get(), "badge_on": self.v_badge_on.get(),
            "dash_on": self.v_dash_on.get(), "icon_text": self.v_icon_text.get(),
            "cm_style": self._cm_style_key(), "cm_name": self.v_cm_name.get(),
            "cm_desc": self.v_cm_desc.get(), "cm_author": self.v_cm_author.get(),
            "cm_skin": self.v_cm_skin.get(), "cm_brand": self.v_cm_brand.get(),
            "cm_details": self.v_cm_details.get(),
            "count": max(1, int(num(self.v_count, 1))), "geo": self.geometry(),
        }

    def _style_key(self) -> str:
        return next((k for k, lbl in STYLES if lbl == self.v_style.get()), "opposites")

    def save_settings(self):
        try:
            self.studio._save_settings(**{SETTINGS_KEY: self.state_dict()})
        except Exception:
            traceback.print_exc()

    # ------------------------------------------------------------------- UI
    def _setup_fonts(self):
        """Bahnschrift (Windows' DIN-style font) for the whole mini window, in
        its own Mini.* styles so the hidden studio keeps its own look."""
        fams = set(tkfont.families(self))

        def pick(*names):
            return next((n for n in names if n in fams), "Segoe UI")
        reg = pick("Bahnschrift", "Segoe UI")
        semi = pick("Bahnschrift SemiBold", "Segoe UI Semibold")
        light = pick("Bahnschrift SemiLight", "Bahnschrift Light", "Segoe UI Semilight")
        mono = pick("Cascadia Mono", "Consolas")
        self.F = {
            "title": (semi, 21), "subtitle": (light, 10), "head": (semi, 12),
            "body": (reg, 10), "help": (light, 10), "value": (semi, 10),
            "button": (semi, 10), "big": (semi, 16), "big2": (semi, 13),
            "caption": (light, 9), "log": (mono, 9),
        }
        st = ttk.Style(self)
        st.configure("Sec.TFrame", background=S.BG2)
        st.configure("Mini.TLabelframe", background=S.BG2)
        st.configure("Mini.TLabelframe.Label", background=S.BG2, foreground=HEAD_FG,
                     font=self.F["head"])
        st.configure("Mini.TLabel", background=S.BG2, foreground=S.FG, font=self.F["body"])
        st.configure("Mini.Help.TLabel", background=S.BG2, foreground=HELP_FG,
                     font=self.F["help"])
        st.configure("Mini.Caption.TLabel", background=S.BG2, foreground=HELP_FG,
                     font=self.F["caption"])
        st.configure("Mini.Val.TLabel", background=S.BG2, foreground=S.ACCENT,
                     font=self.F["value"])
        st.configure("Mini.TCheckbutton", background=S.BG2, font=self.F["body"])
        st.configure("Mini.TRadiobutton", background=S.BG2, font=self.F["body"])
        st.map("Mini.TRadiobutton",
               indicatorbackground=[("selected", "#c026d3"), ("!selected", S.BG3)],
               indicatorforeground=[("selected", "#ffffff"), ("!selected", S.BG3)])
        st.configure("Mini.TButton", font=self.F["button"])

    def _build(self):
        top = tk.Frame(self, bg=S.BG2)
        top.pack(fill="x")
        head = tk.Frame(top, bg=S.BG2)
        head.pack(side="left", padx=14, pady=(6, 6))
        tk.Label(head, text="MINI RANDOM CAR GEN", bg=S.BG2, fg="#f0abfc",
                 font=self.F["title"]).pack(anchor="w")
        tk.Label(head, bg=S.BG2, fg=HELP_FG, font=self.F["subtitle"], text=(
            "Pick a car, set the look yourself or roll it at random, and build a "
            "brand-new car in one click.")).pack(anchor="w")
        S.tipped(tk.Button(top, text="Show full studio", command=self.toggle_studio,
                           bg=S.BG3, fg=S.FG, relief="flat", padx=10, pady=3,
                           font=self.F["button"], cursor="hand2"),
                 "Brings up the full AC Car Studio window that does the building in "
                 "the background. Press it again (or that window's X) to hide it.").pack(
            side="right", padx=12)

        body = ttk.Frame(self, padding=(10, 8))
        body.pack(fill="both", expand=True)
        cols = []
        for i in range(3):
            body.columnconfigure(i, weight=1, uniform="col")
            col = ttk.Frame(body)
            col.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0 if i == 2 else 6))
            col.columnconfigure(0, weight=1)
            cols.append(col)
        left, mid, right = cols

        self._build_car(left)
        self._build_colours(left)
        self._build_tile(left)
        self._build_cm_details(left)
        self._build_widebody(mid)
        self._build_flames(mid)
        self._build_text(mid)
        self._build_fonts(right)
        self._build_extras(right)
        self._build_go(right)

    # -- building blocks -----------------------------------------------------
    def _section(self, parent, title, help_text=""):
        f = ttk.LabelFrame(parent, text=f" {title} ", padding=(10, 6, 10, 8),
                           style="Mini.TLabelframe")
        f.pack(fill="x", pady=(0, 8))
        f.columnconfigure(1, weight=1)
        if help_text:
            self._help(f, help_text).grid(row=0, column=0, columnspan=3, sticky="w",
                                          pady=(0, 6))
        return f

    def _help(self, parent, text, wrap=370, style="Mini.Help.TLabel"):
        return ttk.Label(parent, text=text, style=style, wraplength=wrap, justify="left")

    def _check(self, parent, var, text, tip="", command=None):
        w = ttk.Checkbutton(parent, variable=var, text=text, style="Mini.TCheckbutton",
                            command=command)
        return S.tipped(w, tip) if tip else w

    def _slider(self, parent, row, label, var, lo, hi, unit, tip, command,
                fmt="{:.0f}"):
        """A studio slider row in the mini window's fonts, with a hover note on
        its name and its slider (Ctrl+click either to type a value)."""
        scale, val, _w = S.slider_row(parent, label, var, lo, hi, row, fmt=fmt,
                                      unit=unit, command=command)
        val.configure(style="Mini.Val.TLabel")
        for w in parent.grid_slaves(row=row, column=0):
            w.configure(style="Mini.TLabel")
            S.Tooltip(w, tip)
        S.Tooltip(scale, tip + "\nCtrl+click to type an exact value.")
        return scale

    def _roll_button(self, parent, command, tip="Roll new random values for this "
                                                "section now."):
        return S.tipped(tk.Button(parent, text="RANDOM", command=command, bg="#a21caf",
                                  fg="#ffffff", activebackground="#c026d3",
                                  activeforeground="#ffffff", relief="flat", padx=10,
                                  font=self.F["button"], cursor="hand2"), tip)

    # -- 1 car -------------------------------------------------------------
    def _build_car(self, parent):
        f = self._section(parent, "1 · CAR TO BUILD FROM",
                          "A copy of this car gets the new look; the original stays.")
        labels = [c.label for c in self.lib.cars]
        self.cb_car = S.tipped(ttk.Combobox(f, textvariable=self.v_car, values=labels,
                                            height=24, font=self.F["body"]),
                               "Type part of a name to filter the list, then pick a car.")
        self.cb_car.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.cb_car.bind("<KeyRelease>", self._filter_cars)
        want = self.cfg.get("car") or ""
        if want in labels:
            self.v_car.set(want)
        elif self.lib.car is not None and self.lib.car.label in labels:
            self.v_car.set(self.lib.car.label)
        elif labels:
            self.v_car.set(labels[0])
        self._check(f, self.v_rand_car, "Pick a random car for every build",
                    "Each build starts from a random car of your library. Cars you "
                    "already made (folders starting with a tag symbol such as $ or %) "
                    "and cars with no paint texture are skipped.").grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

    def _filter_cars(self, _e=None):
        words = self.v_car.get().strip().lower().split()
        labels = [c.label for c in self.lib.cars]
        self.cb_car.configure(values=[l for l in labels if all(w in l.lower() for w in words)]
                              if words else labels)

    # -- 2 colours ---------------------------------------------------------
    def _build_colours(self, parent):
        f = self._section(parent, "2 · PAINT COLOURS",
                          "Each paint texture: main colour -> 1, second colour -> 2.")
        row = ttk.Frame(f, style="Sec.TFrame")
        row.grid(row=1, column=0, columnspan=3, sticky="ew")
        for i, which in enumerate((1, 2)):
            cell = ttk.Frame(row, style="Sec.TFrame")
            cell.pack(side="left", padx=(0 if i == 0 else 8, 0))
            sw = S.Swatch(cell, self.c1 if which == 1 else self.c2, size=36,
                          command=lambda _c, w=which: self.pick_colour(w),
                          tip=f"Colour {which} - click to choose it yourself (this turns "
                              f"'new random colours' off, so your choice is kept)")
            sw.pack()
            ttk.Label(cell, text=f"Colour {which}", style="Mini.Caption.TLabel").pack()
            if which == 1:
                self.sw1 = sw
            else:
                self.sw2 = sw
        side = ttk.Frame(row, style="Sec.TFrame")
        side.pack(side="left", padx=(16, 0), anchor="n")
        self._roll_button(side, self.roll_colours_now,
                          "Roll a new vivid pair now, in the style picked beside it.").pack(
            side="left")
        ttk.Label(side, text="  Style", style="Mini.TLabel").pack(side="left")
        S.tipped(ttk.Combobox(side, textvariable=self.v_style, state="readonly", width=12,
                              values=[lbl for _k, lbl in STYLES], font=self.F["body"]),
                 "How RANDOM picks the pair:\n"
                 "Opposites - a colour and its opposite on the colour wheel\n"
                 "Any two - two unrelated vivid colours\n"
                 "Close shades - two neighbouring shades of one colour").pack(
            side="left", padx=(6, 0))
        self._check(f, self.v_rand_col, "New random colours for every car",
                    "Ticked: after each car the two colours are rolled again, so every "
                    "car of a run gets its own pair.").grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

    # -- 3 tiled picture ---------------------------------------------------
    def _build_tile(self, parent):
        f = self._section(parent, "3 · TILED PICTURE (PNG)",
                          "Your picture repeated in a grid over the whole paint sheet.")
        self._check(f, self.v_tile_on, "Tile a picture over the paint",
                    "Unticked: the paint stays plain, in the two colours only.",
                    command=self._schedule_preview).grid(
            row=1, column=0, columnspan=3, sticky="w")
        prow = ttk.Frame(f, style="Sec.TFrame")
        prow.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(4, 4))
        prow.columnconfigure(1, weight=1)
        self.lbl_thumb = tk.Label(prow, bg=S.BG2, width=5, height=2, font=self.F["caption"])
        self.lbl_thumb.grid(row=0, column=0, rowspan=2, padx=(0, 6))
        ent = S.tipped(ttk.Entry(prow, textvariable=self.v_png, font=self.F["body"]),
                       "The picture to tile. A PNG with a see-through background works best.")
        ent.grid(row=0, column=1, sticky="ew")
        ent.bind("<FocusOut>", lambda e: (self._refresh_png_thumb(), self._schedule_preview()))
        ent.bind("<Return>", lambda e: (self._refresh_png_thumb(), self._schedule_preview()))
        ttk.Button(prow, text="Browse…", command=self.browse_png, style="Mini.TButton").grid(
            row=0, column=2, padx=(4, 0))
        self._help(prow, "Leave it empty for a random pattern in the paint colours.",
                   style="Mini.Caption.TLabel").grid(row=1, column=1, columnspan=2, sticky="w")

        box = ttk.Frame(f, style="Sec.TFrame")
        box.grid(row=3, column=0, columnspan=3, sticky="ew")
        touch = lambda: self._touched(self.v_rand_tile, preview=True)   # noqa: E731
        tile_sliders = (
            ("Picture size", self.v_tsize, 1, 30, " %", "{:.1f}",
             "How big each picture is, as a share of the paint sheet's width "
             "(5 % is about 200 px on a 4096 px sheet)."),
            ("Tiles across", self.v_tcount, 2, 32, "", "{:.0f}",
             "Density: how many pictures fit across the sheet in one row (the rows "
             "follow). More tiles = a tighter grid."),
            ("Opacity", self.v_topac, 10, 100, " %", "{:.0f}",
             "How solid the pictures are: 100 % covers the paint fully, lower lets "
             "the paint show through."),
            ("Random turn", self.v_tturn, 0, 180, " °", "{:.0f}",
             "Each picture is turned by a random angle of up to this much either way. "
             "0 = all upright."),
            ("Random size", self.v_tscale, 0, 80, " %", "{:.0f}",
             "Each picture is made up to this much bigger or smaller, so the grid "
             "looks less regular."),
            ("Gap between", self.v_tgap, -40, 150, " %", "{:+.0f}",
             "Extra space between the pictures. Below 0 they overlap."),
        )
        for i, (label, var, lo, hi, unit, fmt, tip) in enumerate(tile_sliders):
            self._slider(box, i, label, var, lo, hi, unit, tip, touch, fmt=fmt)
        prev = ttk.Frame(f, style="Sec.TFrame")
        prev.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        self.lbl_prev = S.tipped(tk.Label(prev, bg=S.BG2),
                                 "Live preview of the whole paint sheet with your picture "
                                 "and colours.")
        self.lbl_prev.pack(side="left")
        side = ttk.Frame(prev, style="Sec.TFrame")
        side.pack(side="left", fill="y", padx=(10, 0))
        self._roll_button(side, self.roll_tile_now,
                          "Roll a new picture size, density, opacity, turn, size spread "
                          "and gap now.").pack(anchor="w", pady=(8, 0))
        self._check(side, self.v_rand_tile, "New size and density\nfor every car",
                    "Ticked: after each car the tile settings are rolled again. Moving a "
                    "tile slider by hand turns this off.").pack(anchor="w", pady=(6, 0))
        self._check(side, self.v_tint_png, "Tint the picture in\nthe paint colours",
                    "Ticked: the picture is recoloured in a blend of Colour 1 and Colour 2. "
                    "Unticked: it keeps the colours it has in the PNG.",
                    command=self._schedule_preview).pack(anchor="w", pady=(6, 0))

    # -- 4 widebody --------------------------------------------------------
    def _build_widebody(self, parent):
        f = self._section(parent, "4 · WIDEBODY - FENDERS + WHEEL TRACK",
                          "Starts from the stock body and changes only fender width, fender "
                          "size and wheel track. Skirts, bumpers and camber stay stock.")
        self._check(f, self.v_wide_on, "Build a widebody",
                    "Unticked: the new car keeps the stock body and wheel track.").grid(
            row=1, column=0, columnspan=3, sticky="w")
        box = ttk.Frame(f, style="Sec.TFrame")
        box.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        touch = lambda: self._touched(self.v_rand_wide)   # noqa: E731
        rows = (("Front fender width", self.v_front, 0, 250,
                 "How far the front fenders flare out from the body."),
                ("Rear fender width", self.v_rear, 0, 300,
                 "How far the rear fenders flare out from the body."),
                ("Front fender size", self.v_fsize_f, 300, 1300,
                 "Radius of the front arch area that is widened: bigger = a longer, "
                 "smoother flare along the body."),
                ("Rear fender size", self.v_fsize_r, 300, 1300,
                 "Radius of the rear arch area that is widened: bigger = a longer, "
                 "smoother flare along the body."),
                ("Front wheel track", self.v_track_f, 0, 250,
                 "How far each front wheel moves out, per side. Keep it below the "
                 "fender width so the wheels stay under the arches."),
                ("Rear wheel track", self.v_track_r, 0, 300,
                 "How far each rear wheel moves out, per side. Keep it below the "
                 "fender width so the wheels stay under the arches."))
        for i, (label, var, lo, hi, tip) in enumerate(rows):
            self._slider(box, i, label, var, lo, hi, " mm", tip, touch)
        row = ttk.Frame(f, style="Sec.TFrame")
        row.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self._roll_button(row, self.roll_wide_now,
                          "Roll a new widebody now. The rear is always at least as wide "
                          "as the front, and each wheel track stays inside its fender.").pack(
            side="left")
        self._check(row, self.v_rand_wide, "New widebody for every car",
                    "Ticked: after each car the six widebody values are rolled again. "
                    "Moving a slider by hand turns this off.").pack(side="left", padx=10)

    # -- 5 flames ----------------------------------------------------------
    def _build_flames(self, parent):
        f = self._section(parent, "5 · EXHAUST FLAMES",
                          "Recolours the flame textures and the in-game flame colour, and "
                          "makes the flames longer or shorter, wider or thinner.")
        self._check(f, self.v_fl_on, "Colour and resize the flames",
                    "Unticked: the new car keeps the flames as the studio normally "
                    "makes them.").grid(row=1, column=0, columnspan=3, sticky="w")
        crow = ttk.Frame(f, style="Sec.TFrame")
        crow.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(crow, text="Flame colour", style="Mini.TLabel").pack(side="left")
        self.sw_fl = S.Swatch(crow, self.flame_rgb, size=26,
                              command=lambda _c: self.pick_flame_colour(),
                              tip="Flame colour - click to choose it yourself")
        self.sw_fl.pack(side="left", padx=(8, 12))
        self._check(crow, self.v_fl_match, "Use one of the paint colours",
                    "Ticked: the flames take Colour 1 or Colour 2 of the paint, picked at "
                    "random for each car.").pack(side="left")
        box = ttk.Frame(f, style="Sec.TFrame")
        box.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        touch = lambda: self._touched(self.v_rand_fl)   # noqa: E731
        base = ("100 % = the flame size the full studio's GENERATE gives with its "
                "FLAMES tab as you last left it.")
        self._slider(box, 0, "Flame length", self.v_flen, 10, 500, " %",
                     "How long the flames shoot out. " + base, touch)
        self._slider(box, 1, "Flame width", self.v_fwid, 10, 500, " %",
                     "How wide the flames are. " + base, touch)
        row = ttk.Frame(f, style="Sec.TFrame")
        row.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self._roll_button(row, self.roll_flames_now,
                          "Roll a new flame colour, length and width now.").pack(side="left")
        self._check(row, self.v_rand_fl, "New flames for every car",
                    "Ticked: after each car the flame colour and size are rolled again. "
                    "Moving a slider by hand turns this off.").pack(side="left", padx=10)

    # -- 6 text on the car ------------------------------------------------
    def _build_text(self, parent):
        f = self._section(parent, "6 · TEXT ON THE CAR",
                          "Words painted on the paint sheet, each in its own font from "
                          "section 7. They show on the car in Content Manager's showroom "
                          "and in game.")
        self._check(f, self.v_words, "Paint words on the car",
                    "Unticked: no words, only the paint colours and the tiled picture.").grid(
            row=1, column=0, columnspan=3, sticky="w")
        erow = ttk.Frame(f, style="Sec.TFrame")
        erow.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(4, 2))
        erow.columnconfigure(1, weight=1)
        ttk.Label(erow, text="Your words", style="Mini.TLabel").grid(row=0, column=0, sticky="w")
        S.tipped(ttk.Entry(erow, textvariable=self.v_word_list, font=self.F["body"]),
                 "Your own words, separated by commas - for example: 420, SEND IT, TEAM "
                 "GRAVY. Every word you type is painted at least once.").grid(
            row=0, column=1, sticky="ew", padx=(8, 0))
        srow = ttk.Frame(f, style="Sec.TFrame")
        srow.grid(row=3, column=0, columnspan=3, sticky="w", pady=(2, 2))
        self._check(srow, self.v_word_name, "Car name",
                    "Paints the car's short name too, for example SILVIA PS13 (brand, "
                    "series and version words are left out).").pack(side="left")
        self._check(srow, self.v_word_tag, "Folder tag",
                    "Paints your folder tag too, for example %30.").pack(side="left", padx=12)
        self._check(srow, self.v_word_drift, "Drift words",
                    "Fills the other spots with built-in words like DRIFT, SIDEWAYS and "
                    "SEND IT. Unticked: your words are repeated instead.").pack(side="left")
        box = ttk.Frame(f, style="Sec.TFrame")
        box.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        none = lambda: None   # noqa: E731
        rows = (("Fewest words", self.v_wmin, 1, 15, "", "{:.0f}",
                 "The least words painted on a car (your words always fit)."),
                ("Most words", self.v_wmax, 1, 15, "", "{:.0f}",
                 "The most words painted on a car; each car gets a random number "
                 "between the two."),
                ("Smallest word", self.v_wsmin, 2, 30, " %", "{:.0f}",
                 "Letter height of the smallest word, as a share of the paint sheet."),
                ("Biggest word", self.v_wsmax, 2, 40, " %", "{:.0f}",
                 "Letter height of the biggest word, as a share of the paint sheet."),
                ("Outline", self.v_wout, 0, 30, " %", "{:.0f}",
                 "Thickness of the black or white outline around the letters."))
        for i, (label, var, lo, hi, unit, fmt, tip) in enumerate(rows):
            self._slider(box, i, label, var, lo, hi, unit, tip, none, fmt=fmt)
        row = ttk.Frame(f, style="Sec.TFrame")
        row.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self._roll_button(row, self.roll_text_now,
                          "Roll a new number of words, word sizes and outline now.").pack(
            side="left")
        self._check(row, self.v_wside, "Turn some words sideways",
                    "Some words are turned 90° or tilted; unticked they all read left "
                    "to right.").pack(side="left", padx=10)

    # -- 7 fonts -------------------------------------------------------------
    def _build_fonts(self, parent):
        f = self._section(parent, "7 · FONTS",
                          "Every word, the skin icon, the badge and the dash get a font "
                          "from this choice - a new pick for every word and every car.")
        self._font_list = T.all_fonts()
        counts = {"bold": len(T.bold_fonts()), "all": len(self._font_list)}
        texts = {"bold": f"Random bold fonts ({counts['bold']} on this PC)",
                 "all": f"Random from all fonts ({counts['all']})",
                 "picked": "Only the fonts I tick in the list"}
        tips = {"bold": "Each word gets a random bold, readable font: Impact, Arial Black, "
                        "Segoe UI Black, Bahnschrift and the like.",
                "all": "Each word gets any installed font at random - thin, script and "
                       "fancy ones too. Fonts that cannot draw the letters are skipped.",
                "picked": "Each word gets one of the fonts you tick below. Tick a single "
                          "font to use only that one."}
        for i, (key, _label) in enumerate(T.MODES):
            S.tipped(ttk.Radiobutton(f, variable=self.v_font_mode, value=key, text=texts[key],
                                     style="Mini.TRadiobutton",
                                     command=self._refresh_font_count),
                     tips[key]).grid(row=1 + i, column=0, columnspan=3, sticky="w")
        lf = ttk.Frame(f, style="Sec.TFrame")
        lf.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        lf.columnconfigure(0, weight=1)
        self.lst_fonts = tk.Listbox(lf, selectmode="multiple", height=5, exportselection=False,
                                    bg=S.BG, fg=S.FG, selectbackground="#a21caf",
                                    selectforeground="#ffffff", font=self.F["body"],
                                    relief="flat", highlightthickness=0, activestyle="none")
        self.lst_fonts.grid(row=0, column=0, sticky="ew")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.lst_fonts.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.lst_fonts.configure(yscrollcommand=sb.set)
        picked = set(self.fonts_picked)
        for i, (label, _p) in enumerate(self._font_list):
            self.lst_fonts.insert("end", label)
            if label in picked:
                self.lst_fonts.selection_set(i)
        S.Tooltip(self.lst_fonts, "Click fonts to tick or untick them (ticking one switches "
                                  "to 'Only the fonts I tick'). Hover a font to preview it.")
        self._ticked_before = set(self.lst_fonts.curselection())
        self.lst_fonts.bind("<<ListboxSelect>>", self._fonts_ticked)
        self.lst_fonts.bind("<Motion>", self._font_hover)
        brow = ttk.Frame(f, style="Sec.TFrame")
        brow.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        self.lbl_font_count = ttk.Label(brow, style="Mini.Help.TLabel")
        self.lbl_font_count.pack(side="left")
        ttk.Button(brow, text="Clear ticks", style="Mini.TButton",
                   command=self._clear_font_ticks).pack(side="right")
        S.tipped(ttk.Button(brow, text="Show a random one", style="Mini.TButton",
                            command=self._preview_random_font),
                 "Preview a random font from the current choice.").pack(side="right", padx=4)
        self.lbl_font_prev = tk.Label(f, bg=S.BG2)
        self.lbl_font_prev.grid(row=6, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self._font_prev_img = None
        self._refresh_font_count()
        first = next(((l, p) for l, p in self._font_list if l in picked), None) or \
            next(iter(T.bold_fonts()), None)
        if first:
            self._show_font_preview(*first)

    def _fonts_ticked(self, _e=None):
        sel = set(self.lst_fonts.curselection())
        added = sel - self._ticked_before
        self._ticked_before = sel
        self.fonts_picked = [self._font_list[i][0] for i in sorted(sel)]
        if self.fonts_picked:
            self.v_font_mode.set("picked")
        if added:
            self._show_font_preview(*self._font_list[max(added)])
        self._refresh_font_count()

    def _clear_font_ticks(self):
        self.lst_fonts.selection_clear(0, "end")
        self._ticked_before = set()
        self.fonts_picked = []
        if self.v_font_mode.get() == "picked":
            self.v_font_mode.set("bold")
        self._refresh_font_count()

    def _font_hover(self, event):
        i = self.lst_fonts.nearest(event.y)
        if 0 <= i < len(self._font_list) and i != getattr(self, "_hover_i", None):
            self._hover_i = i
            self._show_font_preview(*self._font_list[i])

    def _preview_random_font(self):
        pool = T.font_pool(self.v_font_mode.get(), self.fonts_picked)
        label, path = T.pick_font(self.rng, pool, self._sample_text())
        if path:
            self._show_font_preview(label, path)

    def _sample_text(self) -> str:
        car = self._car_by_label(self.v_car.get())
        return (T.short_car_name(car) if car else "DRIFT") + " 0123"

    def _show_font_preview(self, label, path):
        w, h = 380, 42
        img = Image.new("RGBA", (w, h), S.BG2)
        text = self._sample_text()
        try:
            from PIL import ImageDraw, ImageFont
            fnt = ImageFont.truetype(path, 26)
            d = ImageDraw.Draw(img)
            ok = S.font_supports(path, text)
            d.text((6, 2), text if ok else "(cannot draw these letters)", font=fnt if ok
                   else ImageFont.truetype(self._ui_font_path(), 16),
                   fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
            small = ImageFont.truetype(self._ui_font_path(), 12)
            d.text((w - 6, h - 4), label, font=small, fill=(163, 172, 186, 255), anchor="rd")
        except Exception:
            traceback.print_exc()
        self._font_prev_img = ImageTk.PhotoImage(img)
        self.lbl_font_prev.configure(image=self._font_prev_img)

    def _ui_font_path(self) -> str:
        d = dict(S.list_system_fonts())
        return d.get("Bahnschrift") or d.get("Segoe UI") or S.default_font_path()

    def _refresh_font_count(self):
        mode = self.v_font_mode.get()
        n = len(self.fonts_picked)
        if mode == "picked" and not n:
            text = "None ticked: bold set used"
        else:
            text = f"{n} font{'s' if n != 1 else ''} ticked"
        try:
            self.lbl_font_count.configure(text=text)
        except (tk.TclError, AttributeError):
            pass

    # -- 8 content manager icons + dash ---------------------------------------
    def _build_extras(self, parent):
        f = self._section(parent, "8 · CONTENT MANAGER ICONS + DASH",
                          "One font per car (from section 7) is also used here. The icon "
                          "and badge show in Content Manager's lists; the dash shows inside "
                          "the car in game.")
        self._check(f, self.v_icon_on, "Skin icon (livery.png): both colours + the text",
                    "The round skin icon Content Manager and the game show for the new "
                    "skin: the two paint colours split corner to corner, with the text "
                    "below in the font.").grid(row=1, column=0, columnspan=3, sticky="w")
        self._check(f, self.v_badge_on, "Car badge (ui/badge.png): the text on a badge",
                    "The brand badge Content Manager shows next to the car's name: the text "
                    "in the font on a badge in the two colours.").grid(
            row=2, column=0, columnspan=3, sticky="w")
        self._check(f, self.v_dash_on, "In-car digital dash: speed, gear and times in the font",
                    "Rewrites the car's data/digital_instruments.ini to use a dash font "
                    "made from the chosen font (saved once in content\\fonts as "
                    "mcg_<font>). Cars without a digital dash are left as they are.").grid(
            row=3, column=0, columnspan=3, sticky="w")
        trow = ttk.Frame(f, style="Sec.TFrame")
        trow.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        trow.columnconfigure(1, weight=1)
        ttk.Label(trow, text="Icon + badge text", style="Mini.TLabel").grid(
            row=0, column=0, sticky="w")
        S.tipped(ttk.Entry(trow, textvariable=self.v_icon_text, width=14, font=self.F["body"]),
                 "{tag} = your folder tag, {name} = the car's short name - or type any "
                 "short text.").grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.lbl_icon_text = ttk.Label(trow, style="Mini.Help.TLabel")
        self.lbl_icon_text.grid(row=0, column=2, sticky="w", padx=(8, 0))
        self.v_icon_text.trace_add("write", lambda *a: self._refresh_tag_example())

    # -- 10 content manager car details --------------------------------------
    CM_RANDOM = "Random style (new for every car)"

    def _cm_style_label(self, key) -> str:
        return CMS.STYLE_LABELS.get(key, self.CM_RANDOM)

    def _cm_style_key(self) -> str:
        label = self.v_cm_style.get()
        return next((k for k, l in CMS.STYLES if l == label), "random")

    def _build_cm_details(self, parent):
        f = self._section(parent, "10 · CONTENT MANAGER CAR DETAILS",
                          "Styled letters, so the details show in another font in CM.")
        row = ttk.Frame(f, style="Sec.TFrame")
        row.grid(row=1, column=0, columnspan=3, sticky="w")
        ttk.Label(row, text="Letter style", style="Mini.TLabel").pack(side="left")
        S.tipped(ttk.Combobox(row, textvariable=self.v_cm_style, state="readonly", width=30,
                              values=[self.CM_RANDOM] + [l for _k, l in CMS.STYLES],
                              font=self.F["body"]),
                 "The look of the letters in Content Manager. Random picks a new style for "
                 "every car.").pack(side="left", padx=(8, 0))
        self.lbl_cm_prev = tk.Label(f, bg=S.BG2)
        self.lbl_cm_prev.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 2))
        self._cm_prev_img = None
        self.v_cm_style.trace_add("write", lambda *a: self._refresh_cm_preview())
        crow = ttk.Frame(f, style="Sec.TFrame")
        crow.grid(row=3, column=0, columnspan=3, sticky="w")
        self._check(crow, self.v_cm_name, "Car name",
                    "The name in Content Manager's car list and title. Your folder tag "
                    "stays plain. Note: Content Manager's search box finds styled names "
                    "only by their styled letters, and some in-game apps may show boxes.").pack(
            side="left")
        self._check(crow, self.v_cm_desc, "Description",
                    "The text block beside the car's picture in Content Manager.").pack(
            side="left", padx=10)
        self._check(crow, self.v_cm_author, "Author",
                    "The Author line of the car's details.").pack(side="left")
        crow2 = ttk.Frame(f, style="Sec.TFrame")
        crow2.grid(row=4, column=0, columnspan=3, sticky="w")
        self._check(crow2, self.v_cm_skin, "Skin name",
                    "The name of the new skin in Content Manager's skin list.").pack(
            side="left")
        self._check(crow2, self.v_cm_brand, "Brand",
                    "The Brand line too. Content Manager groups and filters cars by brand, "
                    "so the new car then sits under its own styled brand.").pack(
            side="left", padx=10)
        self._check(f, self.v_cm_details, "Write the build details into the description",
                    "Adds the colours, widebody, flames, words and font of this build at the "
                    "top of the description, in the same letter style.").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(2, 0))
        self._refresh_cm_preview()

    def _cm_preview_font(self, text):
        fdir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        for name in ("seguisym.ttf", "msgothic.ttc", "segoeui.ttf"):
            pth = os.path.join(fdir, name)
            if os.path.isfile(pth) and S.font_supports(pth, text):
                return pth
        return os.path.join(fdir, "segoeui.ttf")

    def _refresh_cm_preview(self):
        key = self._cm_style_key()
        car = self._car_by_label(self.v_car.get())
        sample = T.short_car_name(car).title() if car else "Silvia Ps13"
        shown = key if key != "random" else self.rng.choice([k for k, _l in CMS.STYLES])
        text = CMS.stylize(f"{sample} 2026", shown)
        img = Image.new("RGBA", (380, 34), S.BG2)
        try:
            from PIL import ImageDraw, ImageFont
            d = ImageDraw.Draw(img)
            d.text((4, 3), text, font=ImageFont.truetype(self._cm_preview_font(text), 20),
                   fill=(237, 240, 245, 255))
            if key == "random":
                d.text((376, 30), "e.g. " + CMS.STYLE_LABELS[shown],
                       font=ImageFont.truetype(self._ui_font_path(), 11),
                       fill=(163, 172, 186, 255), anchor="rd")
        except Exception:
            traceback.print_exc()
        self._cm_prev_img = ImageTk.PhotoImage(img)
        try:
            self.lbl_cm_prev.configure(image=self._cm_prev_img)
        except (tk.TclError, AttributeError):
            pass

    # -- 9 build -----------------------------------------------------------
    def _build_go(self, parent):
        f = self._section(parent, "9 · BUILD",
                          "Each new car gets its own folder: the tag plus the car's name, "
                          "with only the new skin. Grip and power come from the full "
                          "studio's TYRES tab.")
        trow = ttk.Frame(f, style="Sec.TFrame")
        trow.grid(row=1, column=0, columnspan=3, sticky="w")
        ttk.Label(trow, text="Folder tag", style="Mini.TLabel").pack(side="left")
        S.tipped(ttk.Combobox(trow, textvariable=self.v_sym, values=list(S.GROUP_SYMBOLS),
                              width=3, state="readonly", font=self.F["body"]),
                 "The symbol in front of every new car's folder, so your cars sort "
                 "together in Content Manager.").pack(side="left", padx=(8, 2))
        S.tipped(ttk.Entry(trow, textvariable=self.v_tagname, width=10, font=self.F["body"]),
                 "Optional group name after the symbol (letters and numbers).").pack(
            side="left")
        self.lbl_tag = ttk.Label(f, style="Mini.Help.TLabel")
        self.lbl_tag.grid(row=2, column=0, columnspan=3, sticky="w", pady=(2, 0))
        for v in (self.v_sym, self.v_tagname, self.v_car):
            v.trace_add("write", lambda *a: self._refresh_tag_example())
        orow = ttk.Frame(f, style="Sec.TFrame")
        orow.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self._check(orow, self.v_drift, "Drift package",
                    "Adds the drift setup to the new car (steering lock, handbrake, "
                    "drift grip and flame triggers), the same as on the studio's FLAMES "
                    "tab.").pack(side="left")
        ttk.Label(orow, text="     Cars to build", style="Mini.TLabel").pack(side="left")
        S.tipped(tk.Spinbox(orow, from_=1, to=50, textvariable=self.v_count, width=4,
                            bg=S.BG2, fg=S.FG, buttonbackground=S.BG3,
                            insertbackground=S.FG, relief="flat", font=self.F["body"]),
                 "Build this many cars in a row. Sections ticked 'for every car' roll new "
                 "values after each one.").pack(side="left", padx=6)

        brow = ttk.Frame(f, style="Sec.TFrame")
        brow.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        brow.columnconfigure(0, weight=1)
        brow.columnconfigure(1, weight=2)
        self.btn_all = S.tipped(tk.Button(
            brow, text="RANDOMIZE ALL", command=self.randomize_all, bg="#a21caf",
            fg="#ffffff", activebackground="#c026d3", activeforeground="#ffffff",
            font=self.F["big2"], relief="flat", pady=8, cursor="hand2"),
            "Roll new colours, tile settings, widebody, flames and text sizes now - "
            "every section at once. The car, the picture and your words stay as they are.")
        self.btn_all.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.btn_go = S.tipped(tk.Button(
            brow, text="GENERATE CAR", command=self.generate, bg="#c026d3",
            fg="#ffffff", activebackground="#d946ef", activeforeground="#ffffff",
            font=self.F["big"], relief="flat", pady=5, cursor="hand2"),
            "Build the new car(s) with the settings shown. About a minute per car.")
        self.btn_go.grid(row=0, column=1, sticky="ew")
        self.btn_stop = S.tipped(tk.Button(
            brow, text="Stop after this car", command=self.stop, bg=S.BG3, fg=S.FG,
            relief="flat", state="disabled", font=self.F["button"], cursor="hand2"),
            "Ends a run of several cars once the car being built is finished.")
        self.btn_stop.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Label(f, textvariable=self.v_state, style="Mini.Help.TLabel", wraplength=370,
                  justify="left").grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 2))
        self.txt = tk.Text(f, height=5, width=48, bg="#0d1117", fg="#c8d3e0",
                           relief="flat", wrap="word", font=self.F["log"])
        self.txt.grid(row=6, column=0, columnspan=3, sticky="nsew")
        for tag, col in (("info", "#c8d3e0"), ("status", "#7ee787"), ("warn", "#e3b341"),
                         ("err", "#ff7b72"), ("car", "#f0abfc")):
            self.txt.tag_configure(tag, foreground=col)
        self.txt.configure(state="disabled")

    # -------------------------------------------------------------- helpers
    def log(self, text: str, tag: str = "info"):
        text = str(text).strip()
        if not text:
            return
        try:
            self.txt.configure(state="normal")
            self.txt.insert("end", text + "\n", tag)
            self.txt.see("end")
            self.txt.configure(state="disabled")
        except tk.TclError:
            pass

    def _pump_log(self):
        """Show the studio's status / warning / error lines while it builds."""
        hist = S.DEBUG.history
        if self._log_i > len(hist):
            self._log_i = max(0, len(hist) - 50)
        new, self._log_i = hist[self._log_i:], len(hist)
        for text, tag in new:
            line = re.sub(r"^\[\s*[\d.]+s\]\s?", "", text)
            if tag in ("status", "warn", "err"):
                self.log(line, tag)
            elif self._busy and tag == "info" and line:
                self.v_state.set(line[:200])
        try:
            self.after(250, self._pump_log)
        except tk.TclError:
            pass

    def _touched(self, rand_var, preview=False):
        """A slider moved by hand: keep that value (no re-roll for that section)."""
        if not self._rolling:
            rand_var.set(False)
        if preview:
            self._schedule_preview()

    def _refresh_tag_example(self):
        S.GROUP_STATE["symbol"] = self.v_sym.get() or "$"
        S.GROUP_STATE["name"] = self.v_tagname.get()[:24]
        car = self._car_by_label(self.v_car.get())
        base = re.sub(r"[^a-z0-9_]+", "_", (car.folder if car else "car").lower()).strip("_")
        try:
            self.lbl_tag.configure(text=f"→ {S.group_folder_tag()}{base}_drift")
            self.lbl_icon_text.configure(text="→ " + self._icon_text(car))
        except (tk.TclError, AttributeError):
            pass

    def _icon_text(self, car) -> str:
        return T.fill_text(self.v_icon_text.get(), S.group_display_tag().strip(),
                           T.short_car_name(car) if car else "CAR")

    def _car_by_label(self, label):
        return next((c for c in self.lib.cars if c.label == label), None)

    def toggle_studio(self):
        if self.studio.state() == "withdrawn":
            self.studio.deiconify()
        else:
            self.studio.withdraw()

    # -------------------------------------------------------------- colours
    def pick_colour(self, which):
        cur = self.c1 if which == 1 else self.c2
        c = colorchooser.askcolor(color=S.hex_of(cur), parent=self,
                                  title=f"Paint colour {which}")
        if not c or not c[0]:
            return
        rgb = tuple(int(x) for x in c[0])
        if which == 1:
            self.c1 = rgb
            self.sw1.set_rgb(rgb)
        else:
            self.c2 = rgb
            self.sw2.set_rgb(rgb)
        self.v_rand_col.set(False)
        self._schedule_preview()

    def pick_flame_colour(self):
        c = colorchooser.askcolor(color=S.hex_of(self.flame_rgb), parent=self,
                                  title="Flame colour")
        if c and c[0]:
            self.flame_rgb = tuple(int(x) for x in c[0])
            self.sw_fl.set_rgb(self.flame_rgb)
            self.v_fl_match.set(False)
            self.v_rand_fl.set(False)

    # ---------------------------------------------------------------- rolls
    def _set_rolled(self, pairs):
        self._rolling = True
        try:
            for var, value in pairs:
                var.set(value)
        finally:
            self._rolling = False

    def roll_colours_now(self):
        self.c1, self.c2 = (tuple(c) for c in roll_colours(self.rng, self._style_key()))
        self.sw1.set_rgb(self.c1)
        self.sw2.set_rgb(self.c2)
        self._schedule_preview()

    def roll_tile_now(self):
        t = roll_tile(self.rng)
        self._set_rolled(((self.v_tcount, t["tile_count"]), (self.v_tsize, t["tile_size"]),
                          (self.v_topac, t["tile_opacity"]), (self.v_tturn, t["tile_turn"]),
                          (self.v_tscale, t["tile_scale"]), (self.v_tgap, t["tile_gap"])))
        self._preview_seed = self.rng.randint(1, 99999)
        self._preview_pat = self.rng.choice(S.LEAF_PATTERNS)
        self._schedule_preview()

    def roll_wide_now(self):
        w = roll_widebody(self.rng)
        self._set_rolled(((self.v_front, w["front"]), (self.v_rear, w["rear"]),
                          (self.v_fsize_f, w["fsize_front"]), (self.v_fsize_r, w["fsize_rear"]),
                          (self.v_track_f, w["track_front"]), (self.v_track_r, w["track_rear"])))

    def roll_flames_now(self):
        fl = roll_flames(self.rng)
        if self.v_fl_match.get():
            fl["flame_rgb"] = list(self.rng.choice((self.c1, self.c2)))
        self.flame_rgb = tuple(fl["flame_rgb"])
        self.sw_fl.set_rgb(self.flame_rgb)
        self._set_rolled(((self.v_flen, fl["flame_len"]), (self.v_fwid, fl["flame_wid"])))

    def roll_text_now(self):
        w = roll_text(self.rng)
        self._set_rolled(((self.v_wmin, w["words_min"]), (self.v_wmax, w["words_max"]),
                          (self.v_wsmin, w["wsize_min"]), (self.v_wsmax, w["wsize_max"]),
                          (self.v_wout, w["woutline"])))

    def randomize_all(self):
        self.roll_colours_now()
        self.roll_tile_now()
        self.roll_wide_now()
        self.roll_flames_now()
        self.roll_text_now()
        self.log("rolled new colours, tile, widebody, flames and text", "status")

    def _roll_for_next_car(self):
        if self.v_rand_col.get():
            self.roll_colours_now()
        if self.v_rand_tile.get():
            self.roll_tile_now()
        if self.v_rand_wide.get():
            self.roll_wide_now()
        if self.v_rand_fl.get():
            self.roll_flames_now()
        elif self.v_fl_match.get():
            self.flame_rgb = tuple(self.rng.choice((self.c1, self.c2)))
            self.sw_fl.set_rgb(self.flame_rgb)

    # ------------------------------------------------------------ tile png
    def browse_png(self):
        start = os.path.dirname(self.v_png.get()) if self.v_png.get() else HERE
        path = filedialog.askopenfilename(
            parent=self, title="Picture to tile (a PNG with a see-through background works best)",
            initialdir=start if os.path.isdir(start) else None,
            filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")])
        if path:
            self.v_png.set(path)
            self.v_tile_on.set(True)
            self._refresh_png_thumb()
            self._schedule_preview()

    def _png_ok(self) -> bool:
        p = self.v_png.get().strip()
        return bool(p) and os.path.isfile(p)

    def _refresh_png_thumb(self):
        if not self._png_ok():
            self.lbl_thumb.configure(image="", text="no\nPNG", fg=S.FG_DIM, width=5, height=2)
            self._thumb = None
            return
        try:
            with Image.open(self.v_png.get().strip()) as im:
                im = im.convert("RGBA")
                im.thumbnail((40, 40))
            bg = Image.new("RGBA", (40, 40), (60, 64, 72, 255))
            bg.alpha_composite(im, ((40 - im.width) // 2, (40 - im.height) // 2))
            self._thumb = ImageTk.PhotoImage(bg)
            self.lbl_thumb.configure(image=self._thumb, text="", width=40, height=40)
        except Exception:
            self.lbl_thumb.configure(image="", text="bad\nPNG", fg=S.ERR_C, width=5, height=2)
            self._thumb = None

    def _tile_decal(self, colours, seed):
        png = self.v_png.get().strip() if self._png_ok() else ""
        kind = "sticker" if png else "pattern"
        own = bool(png) and not self.v_tint_png.get()
        return S.Decal(
            kind=kind, sticker_path=png, name="Tile mini", pattern=self._preview_pat,
            color=(255, 255, 255) if own else tuple(colours[0]),
            color2=(255, 255, 255) if own else tuple(colours[1]), gradient=not own,
            size=float(self.v_tsize.get()) / 100.0, tile=True,
            tile_count=int(round(self.v_tcount.get())), jitter=25.0, rotation=0.0,
            rand_rot=float(self.v_tturn.get()), rand_scale=float(self.v_tscale.get()),
            rand_flip=(kind == "pattern"), gap=float(self.v_tgap.get()),
            opacity=float(self.v_topac.get()), seed=seed, x=0.5, y=0.5)

    def _schedule_preview(self):
        if self._preview_job is not None:
            try:
                self.after_cancel(self._preview_job)
            except tk.TclError:
                pass
        self._preview_job = self.after(120, self._refresh_preview)

    def _refresh_preview(self):
        self._preview_job = None
        n = PREVIEW_PX
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) / (n - 1)
        t = (xx * 0.6 + yy * 0.4)[..., None]
        c1 = np.asarray(self.c1, np.float32)
        c2 = np.asarray(self.c2, np.float32)
        shade = (0.82 + 0.18 * np.cos(yy * 6.0))[..., None]
        rgb = (c1 * (1 - t) + c2 * t) * shade
        arr = np.dstack([np.clip(rgb, 0, 255), np.full((n, n), 255, np.float32)]).astype(np.uint8)
        if self.v_tile_on.get():
            try:
                layers = S.render_decal_layer([self._tile_decal((self.c1, self.c2),
                                                                self._preview_seed)], n, n)
                arr = S.composite_decal_layer(arr, layers)
            except Exception:
                traceback.print_exc()
        self._pv = ImageTk.PhotoImage(Image.fromarray(arr, "RGBA"))
        self.lbl_prev.configure(image=self._pv)

    # ---------------------------------------------------------------- build
    def _car_pool(self):
        syms = set(S.GROUP_SYMBOLS)
        return [c for c in self.lib.cars if c.folder[:1] not in syms and c.skins()]

    def stop(self):
        self._stop = True
        self.btn_stop.configure(text="stopping after this car…", state="disabled")

    def _set_busy(self, busy: bool):
        self._busy = busy
        st = "disabled" if busy else "normal"
        for b in (self.btn_go, self.btn_all):
            b.configure(state=st)
        self.btn_stop.configure(state="normal" if busy else "disabled",
                                text="Stop after this car")
        if not busy:
            self.v_state.set("ready")

    def generate(self):
        if self._busy:
            return
        if not self.v_rand_car.get() and self._car_by_label(self.v_car.get()) is None:
            messagebox.showinfo(APP_TITLE, "Pick a car from the list first "
                                "(or tick 'random car every build').", parent=self)
            return
        try:
            count = max(1, min(50, int(self.v_count.get())))
        except (tk.TclError, ValueError):
            count = 1
        self._stop = False
        self._set_busy(True)
        self.save_settings()
        made, failed = [], 0
        try:
            for i in range(count):
                if self._stop:
                    self.log("stopped", "warn")
                    break
                if i:
                    self._roll_for_next_car()
                new = None
                for _try in range(6):
                    car = (self.rng.choice(self._car_pool()) if self.v_rand_car.get()
                           else self._car_by_label(self.v_car.get()))
                    if car is None:
                        break
                    self.log(f"[{i + 1}/{count}] {car.folder}", "car")
                    new = self.build_one(car)
                    if new != "skip" or not self.v_rand_car.get():
                        break
                if new and new != "skip":
                    made.append(new)
                else:
                    failed += 1
            if self.v_rand_col.get() or self.v_rand_tile.get() or \
                    self.v_rand_wide.get() or self.v_rand_fl.get():
                self._roll_for_next_car()        # the window shows what the next car gets
        finally:
            self._set_busy(False)
            self.save_settings()
        if made:
            self.log(f"done: {len(made)} new car(s): {', '.join(made)}", "status")
        if failed:
            self.log(f"{failed} build(s) made no car - see the lines above", "err")

    def build_one(self, car):
        """Build one new car from `car` with the window's settings.  Returns the
        new folder, "skip" when the car has no paint texture, or None."""
        st, lib = self.studio, self.lib
        random.seed()       # fresh randomness for tile positions and words
        before = {c.folder for c in lib.cars}
        lib.v_filter.set("")
        lib.apply_filter()
        lib.v_car.set(car.label)
        lib.on_car_selected()
        st.update()
        if lib.skin is None or not S.has_body_texture(lib.textures):
            self.log(f"{car.folder}: no paint texture in its skin folder - skipped", "warn")
            return "skip"
        colours = [self.c1, self.c2]
        self.log(f"colours {S.hex_of(self.c1)} / {S.hex_of(self.c2)}", "info")

        L = S.LOOK_STATE
        saved_look = dict(L)
        png_ok = self._png_ok()
        L.update(
            pattern=bool(self.v_tile_on.get()),
            tile_source="picture" if png_ok else "random",
            tile_picture=self.v_png.get().strip() if png_ok else L.get("tile_picture", ""),
            tile_own_colours=not bool(self.v_tint_png.get()),
            tile_count=int(round(self.v_tcount.get())),
            tile_size=float(self.v_tsize.get()) / 100.0,
            tile_opacity=float(self.v_topac.get()),
            tile_rand_scale=float(self.v_tscale.get()), tile_angle=0.0,
            tile_rand_angle=float(self.v_tturn.get()), tile_gap=float(self.v_tgap.get()),
            **self._word_settings(car),
            widebody=bool(self.v_wide_on.get()),
            wide_mode="fenders",            # fender width / size + wheel track only
            fender_front=float(self.v_front.get()),
            fender_rear=float(self.v_rear.get()),
            fender_size_front=float(self.v_fsize_f.get()),
            fender_size_rear=float(self.v_fsize_r.get()),
            track_front=float(self.v_track_f.get()),
            track_rear=float(self.v_track_r.get()))
        if self.v_tile_on.get():
            what = os.path.basename(self.v_png.get()) if png_ok else "random pattern"
            self.log(f"tile {what}: size {self.v_tsize.get():.1f} %, "
                     f"{int(round(self.v_tcount.get()))} across", "info")
        if self.v_wide_on.get():
            self.log(f"widebody: width {self.v_front.get():.0f} / {self.v_rear.get():.0f} mm, "
                     f"size {self.v_fsize_f.get():.0f} / {self.v_fsize_r.get():.0f} mm, "
                     f"track {self.v_track_f.get():.0f} / {self.v_track_r.get():.0f} mm "
                     f"(front / rear)", "info")

        fl = st.flames
        # every car's flame % counts from the same base (see __init__)
        fl.v["length"].set(self._fl_base[0])
        fl.v["size"].set(self._fl_base[1])
        fl.sizes_applied(self._fl_base)
        if self.v_fl_on.get():
            fl.tint_rgb = tuple(self.flame_rgb)
            for key, val in (("hue", 0.0), ("sat", 1.5), ("bri", 1.25),
                             ("opacity", 1.15), ("tint", 1.0)):
                fl.v[key].set(val)
            fl.v_link.set(False)
            fl.v_pct["length"].set(float(self.v_flen.get()))
            fl.v_pct["size"].set(float(self.v_fwid.get()))
            fl._pct_moved("length")
            self.log(f"flames {S.hex_of(self.flame_rgb)}, length {self.v_flen.get():.0f} %, "
                     f"width {self.v_fwid.get():.0f} %", "info")
        else:
            fl.reset()           # no recolour, sizes at 100 %
        fl.v_drift.set(bool(self.v_drift.get()))

        quiet = QuietDialogs(self.log)
        try:
            with quiet:
                st.random_pattern_car(picks=colours)
            st.update()
        except Exception as exc:
            traceback.print_exc()
            self.log(f"{car.folder}: build failed - {exc}", "err")
            return None
        finally:
            L.clear()
            L.update(saved_look)
        new = sorted({c.folder for c in lib.cars} - before)
        if not new:
            self.log(f"{car.folder}: no new car appeared", "err")
            return None
        for name in new:
            self.log(f"NEW CAR: {name}", "car")
        self._finish_car(car, new[0])
        self._style_details(car, new[0])
        return new[0]

    def _build_details_text(self) -> str:
        lines = ["Built with Mini Random Car Gen",
                 f"Paint: {S.hex_of(self.c1)} + {S.hex_of(self.c2)}"]
        if self.v_tile_on.get():
            what = os.path.basename(self.v_png.get()) if self._png_ok() else "random pattern"
            lines.append(f"Tiled: {what}, {self.v_tsize.get():.1f} %, "
                         f"{int(round(self.v_tcount.get()))} across")
        if self.v_wide_on.get():
            lines.append(f"Widebody: fenders {self.v_front.get():.0f}/{self.v_rear.get():.0f} mm, "
                         f"size {self.v_fsize_f.get():.0f}/{self.v_fsize_r.get():.0f} mm, "
                         f"track {self.v_track_f.get():.0f}/{self.v_track_r.get():.0f} mm")
        if self.v_fl_on.get():
            lines.append(f"Flames: {S.hex_of(self.flame_rgb)}, length {self.v_flen.get():.0f} %, "
                         f"width {self.v_fwid.get():.0f} %")
        if self.v_words.get() and getattr(self, "_last_words", None):
            lines.append("Words: " + ", ".join(self._last_words))
        if getattr(self, "_last_font", None):
            lines.append(f"Font: {self._last_font}")
        lines.append("Made " + time.strftime("%d %b %Y %H:%M"))
        return "<br>".join(lines)

    def _style_details(self, car, folder):
        """The new car's details in Content Manager: name, description,
        author, brand and skin name in the chosen letter style, and the build
        details at the top of the description."""
        flags = (self.v_cm_name.get(), self.v_cm_desc.get(), self.v_cm_author.get(),
                 self.v_cm_skin.get(), self.v_cm_brand.get(), self.v_cm_details.get())
        if not any(flags):
            return
        key = self._cm_style_key()
        if key == "random":
            key = self.rng.choice([k for k, _l in CMS.STYLES])
        car_dir = os.path.join(self.lib.ac_root, "content", "cars", folder)
        path = os.path.join(car_dir, "ui", "ui_car.json")
        try:
            data = S.read_ac_json(path) if os.path.isfile(path) else {}
            if not data:
                self.log("CM details: the new car has no ui/ui_car.json - skipped", "warn")
                return
            if not os.path.exists(path + ".before-style"):
                shutil.copyfile(path, path + ".before-style")
            done = []
            if self.v_cm_name.get() and data.get("name"):
                name = str(data["name"])
                tag = S.group_display_tag()
                if tag.strip() and name.startswith(tag):
                    data["name"] = tag + CMS.stylize(name[len(tag):], key)
                else:
                    data["name"] = CMS.stylize(name, key)
                done.append("name")
            desc = str(data.get("description", "") or "")
            if self.v_cm_desc.get():
                desc = CMS.stylize_markup(desc, key)
                done.append("description")
            if self.v_cm_details.get():
                details = self._build_details_text()
                if self.v_cm_desc.get():
                    details = CMS.stylize_markup(details, key)
                desc = details + ("<br><br>" + desc if desc else "")
                done.append("build details")
            data["description"] = desc
            for field, var in (("author", self.v_cm_author), ("brand", self.v_cm_brand)):
                if var.get() and data.get(field):
                    data[field] = CMS.stylize(str(data[field]), key)
                    done.append(field)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            if self.v_cm_skin.get():
                skins = os.path.join(car_dir, "skins")
                for sk in sorted(os.listdir(skins)):
                    sp = os.path.join(skins, sk, "ui_skin.json")
                    if not os.path.isfile(sp):
                        continue
                    meta = S.read_ac_json(sp)
                    if meta.get("skinname"):
                        meta["skinname"] = CMS.stylize(str(meta["skinname"]), key)
                        with open(sp, "w", encoding="utf-8") as fh:
                            json.dump(meta, fh, ensure_ascii=False, indent=2)
                        done.append("skin name")
            self.log(f"CM details in {CMS.STYLE_LABELS[key]}: {', '.join(done)}", "status")
        except Exception as exc:
            traceback.print_exc()
            self.log(f"CM details failed - {exc}", "err")

    # ------------------------------------------------- text, fonts, extras
    def _word_settings(self, car) -> dict:
        """The studio's word settings for this car: the words that are always
        painted, the pool for the other spots, sizes and the fonts."""
        always = [w.strip().upper() for w in re.split(r"[,\n]", self.v_word_list.get())
                  if w.strip()]
        if self.v_word_name.get():
            always.append(T.short_car_name(car))
        tag = S.group_display_tag().strip()
        if self.v_word_tag.get() and tag:
            always.append(tag)
        always = list(dict.fromkeys(always))
        self._last_words = list(always)
        if self.v_word_drift.get() or not always:
            pool = list(S.SkinStudio.RANDOM_WORDS)
        else:
            pool = always
        lo = int(round(min(self.v_wmin.get(), self.v_wmax.get())))
        hi = int(round(max(self.v_wmin.get(), self.v_wmax.get())))
        smin = min(self.v_wsmin.get(), self.v_wsmax.get()) / 100.0
        smax = max(self.v_wsmin.get(), self.v_wsmax.get()) / 100.0
        fonts = T.font_pool(self.v_font_mode.get(), self.fonts_picked)
        if self.v_words.get():
            self.log(f"words: always {', '.join(always) or '-'}; {lo}-{hi} words; "
                     f"fonts: {dict(T.MODES)[self.v_font_mode.get()].lower()} "
                     f"({len(fonts)})", "info")
        return {"words": bool(self.v_words.get()), "words_min": lo, "words_max": hi,
                "word_size_min": smin, "word_size_max": smax,
                "word_outline": float(self.v_wout.get()),
                "word_sideways": bool(self.v_wside.get()),
                "custom_words": ", ".join(pool), "words_always": always,
                "word_fonts": [list(f) for f in fonts]}

    def _finish_car(self, car, folder):
        """The new car's skin icon, badge and digital dash, in one font."""
        icon, badge, dash = self.v_icon_on.get(), self.v_badge_on.get(), self.v_dash_on.get()
        self._last_font = None
        if not (icon or badge or dash):
            return
        car_dir = os.path.join(self.lib.ac_root, "content", "cars", folder)
        text = self._icon_text(car)
        need = text + (T.DASH_TEST if dash else "")
        pool = T.font_pool(self.v_font_mode.get(), self.fonts_picked)
        label, path = T.pick_font(self.rng, pool, need)
        if not path:
            label, path = T.pick_font(self.rng, T.bold_fonts(), need)
        if not path:
            self.log("no installed font can draw the icon / dash text - skipped", "warn")
            return
        self.log(f"icon / badge / dash font: {label}", "status")
        self._last_font = label
        if icon:
            try:
                skins = os.path.join(car_dir, "skins")
                for sk in sorted(os.listdir(skins)):
                    if not os.path.isdir(os.path.join(skins, sk)):
                        continue
                    p = os.path.join(skins, sk, "livery.png")
                    size = 128
                    if os.path.isfile(p):
                        with Image.open(p) as im:
                            size = max(64, min(512, im.width))
                    T.draw_skin_icon(p, self.c1, self.c2, text, path, size)
                    self.log(f"skin icon: {sk}/livery.png '{text}' in {label}", "status")
            except Exception as exc:
                traceback.print_exc()
                self.log(f"skin icon failed - {exc}", "err")
        if badge:
            try:
                ui = os.path.join(car_dir, "ui")
                os.makedirs(ui, exist_ok=True)
                p = os.path.join(ui, "badge.png")
                size = 256
                if os.path.isfile(p):
                    with Image.open(p) as im:
                        if im.width == im.height and 64 <= im.width <= 1024:
                            size = im.width
                T.draw_badge(p, self.c1, self.c2, text, path, size)
                self.log(f"car badge: ui/badge.png '{text}' in {label}", "status")
            except Exception as exc:
                traceback.print_exc()
                self.log(f"car badge failed - {exc}", "err")
        if dash:
            try:
                import apply_drift_mod as adm
                if os.path.isfile(os.path.join(car_dir, "data.acd")):
                    adm.ensure_data_folder(car_dir, lambda *a, **k: None)
                    adm._activate_data(car_dir, lambda m, *a: self.log(m, "info"))
                if not T.dash_fonts(car_dir):
                    self.log("dash: this car has no digital dash text "
                             "(no FONT= in data/digital_instruments.ini)", "warn")
                else:
                    name = T.ensure_ac_font(path, label, self.lib.ac_root)
                    n = T.set_dash_font(car_dir, name)
                    self.log(f"dash: {n} digital display item(s) now use {name} ({label})",
                             "status")
            except Exception as exc:
                traceback.print_exc()
                self.log(f"dash font failed - {exc}", "err")

    def on_close(self):
        if self._busy:
            if messagebox.askyesno(APP_TITLE, "A car is being built. Stop after it?",
                                   parent=self):
                self.stop()
            return
        self.save_settings()
        try:
            self.studio.destroy()
        except tk.TclError:
            pass


def load_cfg(studio) -> dict:
    import json
    try:
        with open(studio._settings_path, encoding="utf-8") as fh:
            return dict(json.load(fh).get(SETTINGS_KEY, {}))
    except Exception:
        return {}


def main() -> int:
    ap = argparse.ArgumentParser(description=APP_TITLE)
    ap.add_argument("--root", help="path to the assettocorsa folder")
    args = ap.parse_args()
    S.DEBUG.install()
    root_dir = S.ask_ac_root(args.root)
    if root_dir is None:
        return 1
    # The studio runs hidden behind the mini window: no group-tag popup (the
    # tag is set in the mini window), and its window is never shown.
    S.CarStudio.ask_group_tag = lambda self: None
    orig_setup = S.setup_main_window

    def hidden_setup(win, *a, **k):
        orig_setup(win, *a, **k)
        win.withdraw()
    S.setup_main_window = hidden_setup
    try:
        studio = S.CarStudio(root_dir, tab="paint", model="", body_module=None,
                             body_problem="")
    finally:
        S.setup_main_window = orig_setup
    studio.withdraw()
    studio.protocol("WM_DELETE_WINDOW", studio.withdraw)   # its X just hides it again
    gen = MiniGen(studio, load_cfg(studio))
    gen.lift()
    gen.focus_force()
    studio.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
