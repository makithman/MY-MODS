"""
Fonts for the text the Mini Random Car Gen puts on and around a car
====================================================================

  * font pools: readable bold fonts, every font, or the fonts you tick
  * pick_font(): a random font from a pool that really draws the text
  * make_ac_font() / ensure_ac_font(): an Assetto Corsa bitmap font
    (content/fonts/<name>.png + <name>.txt) made from any Windows font, so a
    car's digital dash (speed, gear, lap times) can use it
  * set_dash_font(): point a car's data/digital_instruments.ini at a font
  * draw_skin_icon() / draw_badge(): the skin icon (livery.png) and the car
    badge (ui/badge.png) Content Manager shows in its lists, with text

AC bitmap fonts are one strip picture of the 95 printable ASCII letters
(" " to "~"), white on black, with a .txt of where each letter starts
(0..1 of the strip's width), one line per letter.  Made fonts are named
"mcg_<font>" so they never replace a font Assetto Corsa or a mod shipped.
"""

from __future__ import annotations

import math
import os
import random
import re
import shutil

from PIL import Image, ImageDraw, ImageFont

import ac_skin_studio as S

SYMBOL_WORDS = ("wingding", "webding", "marlett", "symbol", "mdl2", "fluent icons",
                "emoji", "mt extra", "bookshelf", "holomdl", "dingbat")
BOLD_WORDS = ("bold", "black", "heavy", "impact", "extrabold", "ultra")
# bold fonts made for other scripts: they do draw A-Z, but plainly
NOT_DISPLAY = ("ebrima", "gadugi", "javanese", "leelawadee", "malgun", "jhenghei",
               "yahei", "phagspa", "tai le", "tai lue", "myanmar", "nirmala",
               "yu gothic", "mongolian", "simsun", "mingliu", "ms gothic", "meiryo",
               "sylfaen", "sitka")
EXTRA_BOLD = ("bahnschrift", "franklin gothic medium", "arial rounded mt bold",
              "rockwell extra bold", "berlin sans fb demi", "haettenschweiler")

DASH_TEST = "0123456789NR:.-"
AC_FONT_PREFIX = "mcg_"


# ---------------------------------------------------------------------------
# font pools
# ---------------------------------------------------------------------------
def all_fonts() -> list:
    """(label, path) of every installed font that draws letters (symbol
    fonts such as Wingdings are left out)."""
    return [(l, p) for l, p in S.list_system_fonts()
            if not any(w in l.lower() for w in SYMBOL_WORDS)]


def bold_fonts() -> list:
    """(label, path) of the bold, readable display fonts on this PC."""
    out = []
    for label, path in all_fonts():
        low = label.lower()
        if any(n in low for n in NOT_DISPLAY):
            continue
        if any(w in low for w in BOLD_WORDS) or any(low.startswith(e) for e in EXTRA_BOLD):
            out.append((label, path))
    return out or all_fonts()


MODES = (("bold", "Random bold fonts"), ("all", "Random from all fonts"),
         ("picked", "Only the fonts I tick"))


def font_pool(mode: str, picked=()) -> list:
    """The fonts a mode chooses from.  "picked" with nothing ticked falls
    back to the bold set."""
    if mode == "all":
        return all_fonts()
    if mode == "picked":
        want = set(picked or ())
        chosen = [(l, p) for l, p in all_fonts() if l in want]
        if chosen:
            return chosen
    return bold_fonts()


def pick_font(rng: random.Random, pool: list, text: str, tries: int = 40):
    """(label, path) of a random font in `pool` that draws every letter of
    `text`, or (None, "") when none of the tried ones does."""
    if not pool:
        return None, ""
    order = list(pool)
    rng.shuffle(order)
    for label, path in order[:tries]:
        if S.font_supports(path, text):
            return label, path
    return None, ""


# ---------------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------------
JUNK_WORDS = {"vdc", "public", "drift", "full", "street", "gravygarage", "gravy", "garage",
              "oaktree", "revive", "team", "kamikaze", "bdc", "compspec", "v2", "v1", "ks"}


def short_car_name(car) -> str:
    """A short, paintable name for a car: "VDC Nissan Silvia PS13 Public 4.0"
    -> "SILVIA PS13" (brand, series and version words dropped)."""
    name = (getattr(car, "name", "") or getattr(car, "folder", "") or "").replace("_", " ")
    brand = (getattr(car, "brand", "") or "").lower()
    keep = []
    for word in re.split(r"[\s\-]+", name):
        low = word.lower().strip("()[]")
        if not low or low == brand or low in JUNK_WORDS:
            continue
        if re.fullmatch(r"v?\d+(\.\d+)+", low):        # 4.0, v1.2
            continue
        keep.append(word.strip("()[]"))
    return " ".join(keep[:3]).upper() or (getattr(car, "folder", "CAR")[:12].upper())


def fill_text(template: str, tag: str, name: str) -> str:
    """{tag} and {name} in the icon / badge text."""
    out = (template or "{tag}").replace("{tag}", tag).replace("{name}", name)
    return out.strip() or tag or name


def _fit_font(path: str, text: str, box_w: int, box_h: int, start: int):
    size = start
    while size > 6:
        fnt = ImageFont.truetype(path, size) if path else ImageFont.load_default()
        l, t, r, b = fnt.getbbox(text)
        if r - l <= box_w and b - t <= box_h:
            return fnt
        size = int(size * 0.92)
    return ImageFont.truetype(path, 6) if path else ImageFont.load_default()


def _draw_centered(img: Image.Image, text: str, path: str, box, fill, stroke, stroke_fill):
    x0, y0, x1, y1 = box
    fnt = _fit_font(path, text, x1 - x0 - 2 * stroke, y1 - y0 - 2 * stroke,
                    int((y1 - y0) * 0.9))
    d = ImageDraw.Draw(img)
    l, t, r, b = d.textbbox((0, 0), text, font=fnt, stroke_width=stroke)
    x = x0 + (x1 - x0 - (r - l)) / 2 - l
    y = y0 + (y1 - y0 - (b - t)) / 2 - t
    d.text((x, y), text, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)


# ---------------------------------------------------------------------------
# Content Manager: skin icon and car badge
# ---------------------------------------------------------------------------
def draw_skin_icon(path: str, c1, c2, text: str, font_path: str, size: int = 128):
    """The skin icon (livery.png): the two paint colours split corner to
    corner, with `text` in the font across the middle."""
    ss = size * 4                                     # drawn big, then scaled down
    img = Image.new("RGBA", (ss, ss), tuple(c1) + (255,))
    ImageDraw.Draw(img).polygon([(ss, 0), (ss, ss), (0, ss)], fill=tuple(c2) + (255,))
    m = int(ss * 0.12)
    _draw_centered(img, text, font_path, (m, int(ss * 0.28), ss - m, int(ss * 0.72)),
                   (255, 255, 255, 255), max(2, ss // 40), (0, 0, 0, 255))
    img.resize((size, size), Image.LANCZOS).save(path, "PNG")
    return path


def draw_badge(path: str, c1, c2, text: str, font_path: str, size: int = 256):
    """The car badge (ui/badge.png): a rounded square in the two colours with
    `text` in the font."""
    ss = size * 2
    grad = Image.new("RGBA", (ss, ss))
    gd = ImageDraw.Draw(grad)
    for y in range(ss):
        t = y / max(1, ss - 1)
        col = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)) + (255,)
        gd.line([(0, y), (ss, y)], fill=col)
    mask = Image.new("L", (ss, ss), 0)
    ImageDraw.Draw(mask).rounded_rectangle((4, 4, ss - 5, ss - 5), radius=ss // 6, fill=255)
    img = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)
    ImageDraw.Draw(img).rounded_rectangle((4, 4, ss - 5, ss - 5), radius=ss // 6,
                                          outline=(0, 0, 0, 255), width=max(3, ss // 60))
    m = int(ss * 0.10)
    _draw_centered(img, text, font_path, (m, int(ss * 0.22), ss - m, int(ss * 0.78)),
                   (255, 255, 255, 255), max(3, ss // 36), (0, 0, 0, 255))
    img.resize((size, size), Image.LANCZOS).save(path, "PNG")
    return path


# ---------------------------------------------------------------------------
# in-car digital dash: Assetto Corsa bitmap fonts
# ---------------------------------------------------------------------------
def ac_font_name(label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return AC_FONT_PREFIX + (slug or "font")


def make_ac_font(ttf_path: str, name: str, fonts_dir: str, height: int = 64) -> str:
    """Write <fonts_dir>/<name>.png + .txt: an AC bitmap font of the 95
    printable ASCII letters in the TrueType font `ttf_path`.  Digits and
    capitals fill the strip's height, as in Kunos' own dash fonts."""
    chars = [chr(c) for c in range(32, 127)]
    probe = ImageFont.truetype(ttf_path, 200)
    tall = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    tops = [probe.getbbox(c)[1] for c in tall]
    bottoms = [probe.getbbox(c)[3] for c in tall]
    ink = max(1, max(bottoms) - min(tops))
    px = max(8, int(200 * height * 0.92 / ink))
    for _attempt in range(6):
        fnt = ImageFont.truetype(ttf_path, px)
        top = min(fnt.getbbox(c)[1] for c in tall)
        bot = max(fnt.getbbox(c)[3] for c in tall)
        oy = (height - (bot - top)) / 2.0 - top
        cells = []
        for ch in chars:
            adv = fnt.getlength(ch)
            l, _t, r, _b = fnt.getbbox(ch) if ch != " " else (0, 0, adv, 0)
            left = min(0.0, l)
            w = int(math.ceil(max(adv, r) - left)) + 4
            cells.append((ch, w, left))
        total = sum(w for _c, w, _l in cells)
        if total <= 4096:
            break
        px = int(px * 4096 / total * 0.97)
    tex_w = 1 << max(8, (total - 1).bit_length())
    tex_w = min(tex_w, 4096)
    img = Image.new("RGBA", (tex_w, height), (0, 0, 0, 255))
    d = ImageDraw.Draw(img)
    starts, x = [], 0
    for ch, w, left in cells:
        starts.append(x / tex_w)
        if ch != " ":
            d.text((x + 2 - left, oy), ch, font=fnt, fill=(255, 255, 255, 255))
        x += w
    os.makedirs(fonts_dir, exist_ok=True)
    img.save(os.path.join(fonts_dir, name + ".png"), "PNG")
    with open(os.path.join(fonts_dir, name + ".txt"), "w", encoding="ascii", newline="\r\n") as fh:
        fh.write("\n".join(f"{s:.10g}" for s in starts) + "\n")
    return name


def ensure_ac_font(ttf_path: str, label: str, ac_root: str) -> str:
    """The AC font name for a Windows font, made in content/fonts the first
    time it is needed (an existing mcg_ font of that name is reused)."""
    name = ac_font_name(label)
    fonts_dir = os.path.join(ac_root, "content", "fonts")
    if not (os.path.isfile(os.path.join(fonts_dir, name + ".txt"))
            and os.path.isfile(os.path.join(fonts_dir, name + ".png"))):
        make_ac_font(ttf_path, name, fonts_dir)
    return name


_FONT_LINE = re.compile(r"^(\s*FONT\s*=\s*)([^;\r\n]*?)(\s*(;.*)?)$", re.I)


def dash_fonts(car_dir: str) -> list:
    """The FONT= values of a car's data/digital_instruments.ini."""
    p = os.path.join(car_dir, "data", "digital_instruments.ini")
    if not os.path.isfile(p):
        return []
    with open(p, encoding="latin-1") as fh:
        return [m.group(2).strip() for m in map(_FONT_LINE.match, fh.read().splitlines()) if m]


def set_dash_font(car_dir: str, font_name: str) -> int:
    """Point every FONT= of the car's data/digital_instruments.ini at
    `font_name` (a .before-fonts copy is kept once).  Returns how many."""
    p = os.path.join(car_dir, "data", "digital_instruments.ini")
    if not os.path.isfile(p):
        return 0
    with open(p, "rb") as fh:
        raw = fh.read()
    nl = "\r\n" if b"\r\n" in raw else "\n"
    lines = raw.decode("latin-1").splitlines()
    n = 0
    for i, line in enumerate(lines):
        m = _FONT_LINE.match(line)
        if m:
            lines[i] = m.group(1) + font_name + (m.group(3) or "")
            n += 1
    if n:
        bak = p + ".before-fonts"
        if not os.path.exists(bak):
            shutil.copyfile(p, bak)
        with open(p, "wb") as fh:
            fh.write((nl.join(lines) + nl).encode("latin-1"))
    return n
