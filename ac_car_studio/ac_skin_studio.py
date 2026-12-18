#!/usr/bin/env python3
"""
AC Skin Color Studio
====================

A desktop app for Assetto Corsa skins:

  * pick a car from a dropdown (read from  content/cars )
  * pick one of that car's skins (read from  <car>/skins )
  * pick any texture inside the skin and preview it (DDS / PNG / JPG / TGA / BMP)
  * MULTI-LAYER ISOLATED COLOR EDITING: create separate isolated color layers
    per texture, each with its own sampled color, isolation rules, and
    recolour settings, and edit each color independently.
  * RANDOM COLOR GENERATOR: randomize all distinct colors detected in the
    active texture at once with a single button, or randomize individual/all
    color layers on demand.
  * MULTI-FILE NEW SKIN SAVE: tracks edits across all textures in a skin (and
    auto-applies any unapplied recolour on the active texture) so saving a new
    skin writes every edited file under its exact detected filename (e.g.
    `body.dds` -> `body.dds`).
  * FRESH LIVERY BADGE: generates a new `livery.png` every time a new skin is
    saved, reflecting the new skin name and changed colors.
  * FRESH CAR PREVIEW: generates a new `preview.jpg` every time a new skin is
    saved, from the changed DDS: each edited texture is compared with the
    original file, and the colour change measured there is carried over to
    the skin's preview render, so the new skin shows its own colors in AC and
    Content Manager instead of inheriting the source skin's picture.
  * LIVERY BUILDER: a tab for putting your own artwork on the texture — text
    in any font on this machine, with its own colour, gradient, outline,
    letter spacing, size and rotation, plus built-in patterns (weed leaf,
    buds, flames, fire, smoke, flowers, mushroom, pills, skull, star,
    lightning, splatter, tribal, heart, checker, camo, stripes) as single
    decals or repeated over the whole sheet. Click the texture to place an
    element, then bake it in at full resolution.

  * AC CAR STUDIO: the studio shares its window with the Widebody Lab
    (widebody_lab_obj.py, next to this file).  PAINT & LIVERY is everything
    above; WIDEBODY & BODY KIT flares arches, adds aero and sets stance on
    the car's .kn5 model.  The car picked here is the car the Widebody tab
    opens.

Requires: Python 3.9+, Pillow, numpy  (tkinter ships with Python on Windows).
The Widebody tab also uses kn5_format.py, and moderngl + pyopengltk for its
GPU preview when they are installed.

Run:   python ac_skin_studio.py                      # AC Car Studio, paint side
       python ac_skin_studio.py --tab body           # ... Widebody side
       python ac_skin_studio.py car.kn5              # ... with that model open
       python ac_skin_studio.py --standalone         # the skin studio alone
       python ac_skin_studio.py --root "D:\\Steam\\steamapps\\common\\assettocorsa"
"""

from __future__ import annotations

import argparse
import colorsys
import copy
import filecmp
import time
import io
import json
import math
import os
import random
import re
import shutil
import struct
import sys
import tkinter as tk
import traceback
from dataclasses import dataclass, field
from tkinter import colorchooser, filedialog, messagebox, ttk

try:
    import numpy as np
except ImportError:  # pragma: no cover
    raise SystemExit("numpy is required:  pip install numpy")

try:
    from PIL import (Image, ImageChops, ImageDraw, ImageFilter, ImageFont,
                     ImageTk)
except ImportError:  # pragma: no cover
    raise SystemExit("Pillow is required:  pip install pillow")

# flames_editor.py sits next to this file: the FLAME EDITOR page reads and
# writes flames.ini through it
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.append(_HERE)
import flames_editor as fe  # noqa: E402


APP_NAME = "AC Skin Color Studio"
APP_VERSION = "1.9"

Image.MAX_IMAGE_PIXELS = 512 * 1024 * 1024
BIG_FILE_WARN_MB = 48

IMAGE_EXTS = (".dds", ".png", ".jpg", ".jpeg", ".tga", ".bmp")

BODY_HINTS = (
    "skinbase", "ext_skin", "ext_body", "carpaint", "car_paint", "paint",
    "skin_0", "skin_1", "_skin", "skin", "body", "chassis", "exterior",
    "color", "colour", "diffuse", "ext_detail",
)
MAP_HINTS = (
    "_nm", "_normal", "_norm", "_ao", "_map", "metal_detail", "plate_",
    "ac_crew", "_blur", "preview", "rim_", "glass", "carpet", "leather",
    "suit", "gloves", "helmet", "steer", "screen", "window", "sticker",
    "licenseplate", "nut_", "rollcage", "damage", "dirt", "interior",
)
BADGE_NAMES = ("livery",)

TARGET_FPS = 144
FRAME_MS = 7                   # ~144 Hz frame pacing (6.94 ms)
DEBOUNCE_MS = 14               # 2-frame debounce for slider responsiveness
PROXY_MAX = 1024
PREVIEW_PROXY_MAX = 1280       # live "Car preview" tab working size
PREVIEW_OUT_MAX = 1600         # largest preview.jpg we will render on save
PREVIEW_JPEG_QUALITY = 92
PREVIEW_NAMES = ("preview.jpg", "preview.png", "preview_original.jpg")
PALETTE_SIZE = 14
CONTIG_MAX = 384
UNDO_LIMIT = 10
DARK_SKIP = 12                 # brightest channel at or below this = background, not paint

BG = "#14161a"
BG2 = "#1c1f26"
BG3 = "#262a34"
FG = "#edf0f5"
FG_DIM = "#8c94a3"
ACCENT = "#3b9eff"
OK_C = "#47c978"
WARN_C = "#f0a83a"
ERR_C = "#f05c4d"


# ============================================================================
# helpers
# ============================================================================
def read_ac_json(path: str) -> dict:
    """AC ships plenty of slightly broken JSON.  Be forgiving."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return {}
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        return {}
    for attempt in range(3):
        try:
            data = json.loads(text, strict=False)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            if attempt == 0:
                text = re.sub(r",(\s*[}\]])", r"\1", text)
            elif attempt == 1:
                text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    return {}


def human_size(num_bytes: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num_bytes < 1024 or unit == "GB":
            if unit == "B":
                return f"{num_bytes} B"
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return ""


def hex_of(rgb) -> str:
    r, g, b = (int(max(0, min(255, round(c)))) for c in rgb[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def contrast_fg(rgb) -> str:
    r, g, b = rgb[:3]
    return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


# ---- colour options (COLOR OPTIONS window) ----------------------------------
COLOR_STATE = {
    "harmony": "random",     # random | complementary | analogous | triadic | split | tetradic
    "count": 2,              # how many colours in the palette (2-5)
    "min_sat": 0.35,         # saturation range lower limit
    "min_val": 0.75,         # brightness range lower limit
    "neon": False,           # full saturation + brightness
    "distinct": True,        # reject palettes whose colours look alike
    "seed": "",              # same seed -> same palette
    "fixed": None,           # a chosen palette to reuse instead of random ones
    "history": [],           # last palettes made
    "favorites": [],         # palettes you starred
}
# ---- RANDOM LOOK button settings (LOOK SETTINGS window) ---------------------
LOOK_STATE = {
    "vibrant": True,          # full-saturation, full-brightness colours
    "opposites": True,        # colour 2 is the exact opposite (complement) of a random colour 1
    "pattern": True,          # small tiled pattern on the main texture
    "tile_count": 28,         # pattern tiles across the texture (more = smaller, denser)
    "tile_size": 0.035,       # size of each pattern element
    "tile_opacity": 90,       # %
    "tile_source": "random",  # what gets tiled: random | leaf | picture | words | a pattern key
    "tile_picture": "",       # PNG used when tile_source is "picture"
    "tile_own_colours": False,  # True: the picture keeps its own colours (else tinted in the 2 colours)
    "tile_text": "DRIFT, SLIDE, SEND IT",   # words tiled when tile_source is "words"
    "tile_rand_scale": 15,    # +/- % random size per tile
    "tile_angle": 0,          # base angle of every tile (degrees)
    "tile_rand_angle": 40,    # +/- degrees of random turn per tile
    "tile_gap": 0,            # % extra gap between tiles (negative = overlap)
    "words": True,            # random words at random spots
    "words_min": 5,
    "words_max": 8,
    "word_size_min": 0.07,
    "word_size_max": 0.15,
    "word_outline": 14,       # % of the letter size
    "word_sideways": True,    # some words turned 90 degrees / tilted
    "custom_words": "",       # your own words, comma separated (empty = built-in list)
    "word_fonts": [],         # [(label, path)]: each word gets one of these (empty = Impact)
    "words_always": [],       # words always painted (car name, tag...), before the random ones
    "widebody": True,         # staggered widebody on the selected car
    "fender_front": 55,       # mm
    "fender_rear": 110,       # mm (bigger than the front)
    "track_front": 0,         # mm; 0 = follow the front fender
    "track_rear": 0,          # mm; 0 = follow the rear fender (always wider than front)
    "wide_mode": "stagger",   # stagger = Drift Stagger preset | fenders = fenders + track only
    "fender_size_front": 720,  # mm arch region radius (fenders mode)
    "fender_size_rear": 880,
}

HARMONIES = {
    "random": None,
    "complementary": [0.0, 0.5],
    "analogous": [0.0, 0.08, -0.08, 0.16, -0.16],
    "triadic": [0.0, 1 / 3, 2 / 3],
    "split": [0.0, 0.4167, 0.5833],
    "tetradic": [0.0, 0.25, 0.5, 0.75],
}


def _hsv255(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (int(r * 255 + 0.5), int(g * 255 + 0.5), int(b * 255 + 0.5))


def make_palette(n=None, record=True, ignore_fixed=False, use_seed=True) -> list:
    """A palette of n colours following the COLOR OPTIONS (harmony, saturation /
    brightness limits, neon, distinct colours, seed, or the fixed palette)."""
    st = COLOR_STATE
    if st.get("fixed") and not ignore_fixed:
        return [tuple(c) for c in st["fixed"]]
    n = max(2, min(5, int(n or st.get("count", 2))))
    seed = str(st.get("seed", "")).strip()
    if seed and use_seed:
        try:
            random.seed(int(seed))
        except ValueError:
            random.seed(seed)
    offs = HARMONIES.get(st.get("harmony", "random"))
    thr = 50 if st.get("harmony") == "analogous" else 90
    cols = []
    for _ in range(40):
        base = random.random()
        if offs is None:
            hues = [(base + i / n + random.uniform(-0.06, 0.06)) % 1.0 for i in range(n)]
        else:
            hues = [(base + offs[i % len(offs)]) % 1.0 for i in range(n)]
        cols = []
        for h in hues:
            if st.get("neon"):
                s, v = 1.0, 1.0
            else:
                s = random.uniform(st.get("min_sat", 0.35), 1.0)
                v = random.uniform(st.get("min_val", 0.75), 1.0)
            cols.append(_hsv255(h, s, v))
        if not st.get("distinct", True):
            break
        dmin = min(math.dist(a, b) for i, a in enumerate(cols) for b in cols[i + 1:])
        if dmin >= thr:
            break
    if record:
        hist = st.setdefault("history", [])
        hist.insert(0, [list(c) for c in cols])
        del hist[30:]
    return cols


def palette_from_image(path, n=3) -> list:
    """The n most common reasonably-colourful colours of a picture."""
    im = Image.open(path).convert("RGB")
    im.thumbnail((96, 96))
    q = im.quantize(colors=12)
    pal = q.getpalette()[:36]
    counts = sorted(q.getcolors(), reverse=True)
    out = []
    for _cnt, idx in counts:
        c = tuple(pal[idx * 3:idx * 3 + 3])
        if len(c) == 3 and colorsys.rgb_to_hsv(*(x / 255.0 for x in c))[1] > 0.2:
            if all(math.dist(c, o) > 60 for o in out):
                out.append(c)
        if len(out) >= n:
            break
    while len(out) < max(2, n):
        out.append(make_palette(2, record=False, ignore_fixed=True)[len(out) % 2])
    return out


def random_two_colors() -> list:
    """The palette for the 2-colour buttons (see COLOR OPTIONS)."""
    return make_palette()


def spread_shades(cols, n) -> list:
    """n DIFFERENT shades spread evenly from the first colour to the last (the
    end colours included), in hue + saturation + brightness.  Hue and saturation
    use different shuffles, so neighbouring regions don't look alike."""
    if n <= 0:
        return []
    cols = [tuple(c) for c in cols]
    hsv = [colorsys.rgb_to_hsv(*(x / 255.0 for x in c)) for c in cols]
    segs = len(cols) - 1
    ts = [i / (n - 1) if n > 1 else 0.5 for i in range(n)]
    order = list(range(n))
    random.shuffle(order)                      # which region gets which step
    sat_order = list(range(n))
    random.shuffle(sat_order)                  # separate spread for saturation
    out = []
    for r in range(n):
        t = ts[order[r]]
        ts_sat = ts[sat_order[r]]

        def at(tt):
            x = min(tt * segs, segs - 1e-9)
            i = int(x)
            return i, x - i
        i, f = at(t)
        h0, s0, v0 = hsv[i]
        h1, s1, v1 = hsv[i + 1]
        dh = ((h1 - h0 + 0.5) % 1.0) - 0.5
        j, g = at(ts_sat)
        sa, sb = hsv[j][1], hsv[j + 1][1]
        out.append(_hsv255(h0 + dh * f, sa + (sb - sa) * g, v0 + (v1 - v0) * f))
    return out


def random_between_list(cols) -> tuple:
    """A random shade along the chain of colours (hue + saturation blended)."""
    if len(cols) == 2:
        return random_between_colors(cols[0], cols[1])
    i = random.randrange(len(cols) - 1)
    return random_between_colors(cols[i], cols[i + 1])


def random_between_colors(a, b) -> tuple:
    """A random point between colours a and b in hue and saturation (hue goes the
    short way round the colour wheel), brightness blended the same way."""
    ha, sa, va = colorsys.rgb_to_hsv(*(c / 255.0 for c in a))
    hb, sb, vb = colorsys.rgb_to_hsv(*(c / 255.0 for c in b))
    t = random.random()
    dh = ((hb - ha + 0.5) % 1.0) - 0.5
    r, g, bl = colorsys.hsv_to_rgb((ha + dh * t) % 1.0, sa + (sb - sa) * random.random(),
                                   va + (vb - va) * t)
    return (int(r * 255 + 0.5), int(g * 255 + 0.5), int(bl * 255 + 0.5))


def random_vibrant_rgb(avoid: list[tuple[int, int, int]] | None = None,
                       base_hue: float | None = None) -> tuple[int, int, int]:
    """Generate a distinct, lively RGB color."""
    avoid = avoid or []
    best = (77, 163, 255)
    best_dist = -1.0
    for _ in range(28):
        if base_hue is not None:
            h = (base_hue + random.uniform(0.14, 0.86)) % 1.0
        else:
            h = random.random()
        s = random.uniform(0.55, 0.96)
        v = random.uniform(0.52, 0.98)
        r, g, b = (int(round(c * 255.0)) for c in colorsys.hsv_to_rgb(h, s, v))
        cand = (r, g, b)
        if not avoid:
            return cand
        min_d = min(
            abs(cand[0] - a[0]) + abs(cand[1] - a[1]) + abs(cand[2] - a[2])
            for a in avoid
        )
        if min_d > best_dist:
            best_dist = min_d
            best = cand
        if min_d >= 165:
            return cand
    return best


def resolve_detected_filename(skin_path: str, filename: str) -> str:
    """Return the exact filename on disk in `skin_path` matching `filename`."""
    direct = os.path.join(skin_path, filename)
    if os.path.isfile(direct):
        return filename
    low = filename.lower()
    try:
        for ent in os.scandir(skin_path):
            if ent.is_file() and ent.name.lower() == low:
                return ent.name
    except OSError:
        pass
    return filename


# ---------------------------------------------------------------------------
# vectorised RGB <-> HSV  (float32, 0..1)
# ---------------------------------------------------------------------------
_PAR_MIN_PIXELS = 1 << 19      # below ~0.5 MP a single thread is quicker
_POOL = None


def _parallel_rows(fn, arr: np.ndarray) -> np.ndarray:
    """Run a per-pixel numpy function over row bands on all cores (numpy
    releases the GIL).  Big textures (4096) otherwise stall the UI thread."""
    global _POOL
    h = arr.shape[0]
    pixels = int(np.prod(arr.shape[:-1]))
    if arr.ndim < 3 or pixels < _PAR_MIN_PIXELS or h < 8:
        return fn(arr)
    import concurrent.futures as cf
    workers = max(1, min(8, os.cpu_count() or 1))
    if workers == 1:
        return fn(arr)
    if _POOL is None:
        _POOL = cf.ThreadPoolExecutor(max_workers=workers)
    bands = np.array_split(np.arange(h), workers * 2)
    first = bands[0]
    out = None
    futs = []
    for b in bands:
        if len(b):
            futs.append((b[0], b[-1] + 1, _POOL.submit(fn, arr[b[0]:b[-1] + 1])))
    for lo, hi, f in futs:
        part = f.result()
        if out is None:
            out = np.empty((h,) + part.shape[1:], dtype=part.dtype)
        out[lo:hi] = part
    return out


def rgb_to_hsv_np(rgb: np.ndarray) -> np.ndarray:
    return _parallel_rows(_rgb_to_hsv_np, rgb)


def hsv_to_rgb_np(hsv: np.ndarray) -> np.ndarray:
    return _parallel_rows(_hsv_to_rgb_np, hsv)


def _rgb_to_hsv_np(rgb: np.ndarray) -> np.ndarray:
    rgb = rgb.astype(np.float32, copy=False)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.max(rgb, axis=-1)
    mn = np.min(rgb, axis=-1)
    delta = mx - mn
    nz = delta > 1e-7
    safe = np.where(nz, delta, np.float32(1.0))
    rm = mx == r
    gm = (mx == g) & ~rm
    # branch-free hue (no boolean-mask fancy indexing: that was the slow part)
    h = np.where(rm, ((g - b) / safe) % 6.0,
                 np.where(gm, (b - r) / safe + 2.0, (r - g) / safe + 4.0))
    h = np.where(nz, h, 0.0).astype(np.float32) / np.float32(6.0)
    s = np.where(mx > 1e-7, delta / np.maximum(mx, 1e-7), 0.0).astype(np.float32)
    return np.stack([h, s, mx], axis=-1)


def _hsv_to_rgb_np(hsv: np.ndarray) -> np.ndarray:
    h = (hsv[..., 0] % 1.0) * 6.0
    s = np.clip(hsv[..., 1], 0.0, 1.0)
    v = np.clip(hsv[..., 2], 0.0, 1.0)
    vs = v * s

    def chan(n):
        k = (n + h) % 6.0
        return v - vs * np.clip(np.minimum(k, 4.0 - k), 0.0, 1.0)

    return np.stack([chan(5.0), chan(3.0), chan(1.0)], axis=-1).astype(np.float32)


# ---------------------------------------------------------------------------
# DDS format sniffing / writing
# ---------------------------------------------------------------------------
DDPF_FOURCC = 0x4


def dds_format(path: str) -> str:
    """Return 'DXT1' / 'DXT3' / 'DXT5' / 'RGBA32' / 'DX10:n' / '?'."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(148)
    except OSError:
        return "?"
    if len(head) < 128 or head[:4] != b"DDS ":
        return "?"
    pf_flags = struct.unpack_from("<I", head, 80)[0]
    fourcc = head[84:88]
    bitcount = struct.unpack_from("<I", head, 88)[0]
    if pf_flags & DDPF_FOURCC:
        cc = fourcc.decode("ascii", "replace").strip("\x00").strip()
        if cc == "DX10" and len(head) >= 132:
            return f"DX10:{struct.unpack_from('<I', head, 128)[0]}"
        return cc or "?"
    return f"RGB{bitcount}"


DDPF_RGB = 0x40
DDSD_PITCH = 0x8
_MASK_TO_BYTE = {0x000000FF: 0, 0x0000FF00: 1, 0x00FF0000: 2, 0xFF000000: 3}


# DX10-header DDS files holding plain BC1/BC2/BC3 (= DXT1/DXT3/DXT5) data.
# Pillow refuses the sRGB-flagged codes (72, 75, 78), which many mod skins
# use, so those are re-labelled as the classic FourCC in memory.
_DXGI_AS_FOURCC = {70: b"DXT1", 71: b"DXT1", 72: b"DXT1",
                   73: b"DXT3", 74: b"DXT3", 75: b"DXT3",
                   76: b"DXT5", 77: b"DXT5", 78: b"DXT5"}


def _dx10_as_legacy(path: str):
    """The bytes of a DX10 BC1-3 DDS rewritten with a classic DXT header,
    or None when the file is something else."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    if len(data) < 148 or data[:4] != b"DDS " or data[84:88] != b"DX10":
        return None
    cc = _DXGI_AS_FOURCC.get(struct.unpack_from("<I", data, 128)[0])
    if cc is None:
        return None
    head = bytearray(data[:128])
    head[84:88] = cc
    return bytes(head) + data[148:]


def open_image(path: str) -> Image.Image:
    """Open and load an image file, DX10 DXT-in-disguise DDS included."""
    try:
        im = Image.open(path)
        im.load()
        return im
    except Exception as first:
        if path.lower().endswith(".dds"):
            legacy = _dx10_as_legacy(path)
            if legacy is not None:
                im = Image.open(io.BytesIO(legacy))
                im.load()
                return im
        raise first


def image_size(path: str) -> tuple:
    """(width, height) without decoding; read from the header for DDS."""
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        pass
    try:
        with open(path, "rb") as fh:
            head = fh.read(20)
        if head[:4] == b"DDS ":
            return (struct.unpack_from("<I", head, 16)[0],
                    struct.unpack_from("<I", head, 12)[0])
    except OSError:
        pass
    return (0, 0)


def read_uncompressed_dds(path: str):
    """Read a 32bpp uncompressed DDS straight into a numpy RGBA array."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(128)
            if len(head) < 128 or head[:4] != b"DDS ":
                return None
            flags = struct.unpack_from("<I", head, 8)[0]
            height = struct.unpack_from("<I", head, 12)[0]
            width = struct.unpack_from("<I", head, 16)[0]
            pitch = struct.unpack_from("<I", head, 20)[0]
            pf_flags = struct.unpack_from("<I", head, 80)[0]
            bitcount = struct.unpack_from("<I", head, 88)[0]
            rmask, gmask, bmask, amask = struct.unpack_from("<IIII", head, 92)

            if not (pf_flags & DDPF_RGB) or bitcount != 32:
                return None
            if not (0 < width <= 16384 and 0 < height <= 16384):
                return None
            if (flags & DDSD_PITCH) and pitch and pitch != width * 4:
                return None

            ri = _MASK_TO_BYTE.get(rmask)
            gi = _MASK_TO_BYTE.get(gmask)
            bi = _MASK_TO_BYTE.get(bmask)
            ai = _MASK_TO_BYTE.get(amask)
            if ri is None or gi is None or bi is None:
                return None

            need = width * height * 4
            data = fh.read(need)
            if len(data) < need:
                return None
    except OSError:
        return None

    raw = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 4)
    out = np.empty((height, width, 4), dtype=np.uint8)
    out[..., 0] = raw[..., ri]
    out[..., 1] = raw[..., gi]
    out[..., 2] = raw[..., bi]
    if ai is None:
        out[..., 3] = 255
    else:
        out[..., 3] = raw[..., ai]
    return out


def write_uncompressed_dds(arr: np.ndarray, path: str) -> bool:
    """Write a 32bpp BGRA uncompressed DDS, the layout AC and Pillow read."""
    try:
        height, width = arr.shape[:2]
        header = bytearray(128)
        header[0:4] = b"DDS "
        struct.pack_into("<I", header, 4, 124)
        struct.pack_into("<I", header, 8, 0x1 | 0x2 | 0x4 | 0x1000 | DDSD_PITCH)
        struct.pack_into("<I", header, 12, height)
        struct.pack_into("<I", header, 16, width)
        struct.pack_into("<I", header, 20, width * 4)
        struct.pack_into("<I", header, 28, 0)
        struct.pack_into("<I", header, 76, 32)
        struct.pack_into("<I", header, 80, DDPF_RGB | 0x1)
        struct.pack_into("<I", header, 88, 32)
        struct.pack_into("<I", header, 92, 0x00FF0000)
        struct.pack_into("<I", header, 96, 0x0000FF00)
        struct.pack_into("<I", header, 100, 0x000000FF)
        struct.pack_into("<I", header, 104, 0xFF000000)
        struct.pack_into("<I", header, 108, 0x1000)

        bgra = np.empty_like(arr)
        bgra[..., 0] = arr[..., 2]
        bgra[..., 1] = arr[..., 1]
        bgra[..., 2] = arr[..., 0]
        bgra[..., 3] = arr[..., 3]
        with open(path, "wb") as fh:
            fh.write(header)
            fh.write(bgra.tobytes())
        return True
    except (OSError, ValueError):
        return False


def _dxt_level(img: Image.Image, fourcc: str) -> bytes:
    """One mip level compressed by Pillow, without its DDS header."""
    buf = io.BytesIO()
    img.save(buf, "DDS", pixel_format=fourcc)
    data = buf.getvalue()
    if data[84:88] == b"DX10":
        return data[148:]
    return data[128:]


def dds_mip_levels(path: str) -> int:
    """Mip levels stored in a DDS (1 when the header says none)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(32)
        n = struct.unpack_from("<I", head, 28)[0]
        return max(1, n)
    except (OSError, struct.error):
        return 1


def write_dxt_dds(img: Image.Image, path: str, fourcc: str = "DXT5",
                  max_levels: int | None = None):
    """A DXT1/DXT5 DDS the way Assetto Corsa's DirectX loader wants it: a
    correct header (Pillow writes a wrong linear size, which AC rejects and
    then shows the car's built-in texture instead) and a full mipmap chain
    down to 1x1, like the textures AC ships."""
    img = img.convert("RGBA")
    if fourcc == "DXT1":
        # DXT1 has no alpha channel, and a fully see-through pixel is stored
        # as BLACK - so any colour sitting under alpha 0 went black in game.
        img.putalpha(255)
    w, h = img.size
    levels = []
    cur = img
    while True:
        levels.append(_dxt_level(cur, fourcc))
        if cur.width == 1 and cur.height == 1:
            break
        if max_levels and len(levels) >= max_levels:
            break
        cur = resize_rgba(cur, (max(1, cur.width // 2),
                                max(1, cur.height // 2)), Image.BOX)
    block = 8 if fourcc == "DXT1" else 16
    linear = max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * block
    header = bytearray(128)
    header[0:4] = b"DDS "
    struct.pack_into("<I", header, 4, 124)
    multi = len(levels) > 1
    # CAPS | HEIGHT | WIDTH | PIXELFORMAT | (MIPMAPCOUNT) | LINEARSIZE
    struct.pack_into("<I", header, 8, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000
                     | (0x20000 if multi else 0))
    struct.pack_into("<I", header, 12, h)
    struct.pack_into("<I", header, 16, w)
    struct.pack_into("<I", header, 20, linear)
    struct.pack_into("<I", header, 28, len(levels) if multi else 0)
    struct.pack_into("<I", header, 76, 32)
    struct.pack_into("<I", header, 80, DDPF_FOURCC)
    header[84:88] = fourcc.encode("ascii")
    # TEXTURE | (COMPLEX | MIPMAP)
    struct.pack_into("<I", header, 108, 0x1000 | ((0x8 | 0x400000) if multi else 0))
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(header)
        for data in levels:
            fh.write(data)
    os.replace(tmp, path)


def save_image_like(img: Image.Image, path: str, src_format: str) -> str:
    """Write `img` to `path`, matching the source DDS compression where we can."""
    ext = os.path.splitext(path)[1].lower()
    if ext != ".dds":
        if ext in (".jpg", ".jpeg"):
            img.convert("RGB").save(path, quality=95)
        else:
            img.save(path)
        return ext.lstrip(".").upper()

    fmt = (src_format or "").upper()
    if fmt.startswith("DX10:"):
        try:
            code = int(fmt.split(":", 1)[1])
        except ValueError:
            code = 0
        if _DXGI_AS_FOURCC.get(code) == b"DXT1":
            fmt = "DXT1"        # DX10-wrapped BC1 stays the same size
    if fmt.startswith("DXT1"):
        target = "DXT1"
    elif fmt.startswith("DXT3") or fmt.startswith("DXT5") or fmt.startswith("DX10"):
        target = "DXT5"
    elif fmt.startswith("RGB"):
        target = None
    else:
        target = "DXT5"

    if target is None:
        arr = np.asarray(img.convert("RGBA"), dtype=np.uint8)
        if write_uncompressed_dds(arr, path):
            return "DDS uncompressed"
        img.save(path, "DDS")
        return "DDS uncompressed"
    try:
        write_dxt_dds(img, path, target)
        return f"DDS {target} + mipmaps"
    except Exception:
        img.save(path, "DDS")
        return "DDS uncompressed"


# --- group ID tag for new cars -------------------------------------------
GROUP_SYMBOLS = "$#!@%&+~^="     # selectable tag symbols ("$" is the classic one)
GROUP_STATE = {"symbol": "$", "name": ""}


def group_folder_tag() -> str:
    """Prefix for a new car's folder: symbol + optional group name + '_'."""
    nm = re.sub(r"[^a-z0-9]+", "_", GROUP_STATE["name"].lower()).strip("_")
    return GROUP_STATE["symbol"] + (nm + "_" if nm else "")


def group_display_tag() -> str:
    """Prefix for a new car's display name: symbol + optional group name."""
    nm = GROUP_STATE["name"].strip()
    return GROUP_STATE["symbol"] + (nm + " " if nm else "")


HIRES = 6000        # the Livery & Decals tab can save the selected texture at this size
PAINT_MAX_RES = 4096  # generated skins keep each texture's own size, up to this square


def to_output_res(img: Image.Image) -> Image.Image:
    """`img` as a square at its own size (UVs are 0..1, so a square keeps everything
    in place), capped at PAINT_MAX_RES.  A 2048 paint sheet stays 2048, a 1024 one
    stays 1024; nothing is shrunk unless it is bigger than the cap."""
    size = min(PAINT_MAX_RES, max(img.width, img.height))
    if img.width == size and img.height == size:
        return img
    return resize_rgba(img, (size, size))


def mirror_png_edits_to_dds(car_path: str, dest: str, edits: dict, prep=None) -> list:
    """Assetto Corsa only loads the .dds names the car's kn5 refers to
    (e.g. carpaint86.dds), never the sibling carpaint.png.  For every edited
    PNG/JPG/TGA texture, rewrite the matching game DDS (same stem prefix, named
    in the kn5, not edited itself) with the same pixels and its own format.
    prep(dds name, pixels, edited name) may adjust the pixels for that DDS
    first (see unmask_detail_paint)."""
    done = []
    kn5_blob = b""
    try:
        for f in os.listdir(car_path):
            if f.lower().endswith(".kn5") and f.lower() != "collider.kn5":
                with open(os.path.join(car_path, f), "rb") as fh:
                    kn5_blob += fh.read().lower()
    except OSError:
        pass
    edited_low = {resolve_detected_filename(dest, n).lower() for n in edits}
    for tex_name, (arr, _fmt) in edits.items():
        stem, ext = os.path.splitext(os.path.basename(tex_name))
        if ext.lower() == ".dds":
            continue
        for cand in os.listdir(dest):
            cl = cand.lower()
            if not cl.endswith(".dds") or cl in edited_low:
                continue
            if not cl.startswith(stem.lower()):
                continue
            if kn5_blob and cl.encode() not in kn5_blob:
                continue
            path = os.path.join(dest, cand)
            try:
                px = prep(cand, arr, tex_name) if prep is not None else arr
                desc = save_image_like(to_output_res(Image.fromarray(px, "RGBA")),
                                       path, dds_format(path))
                done.append(f"{cand} ({desc}, from {tex_name})")
            except Exception:
                traceback.print_exc()
    return done


def extra_dds_copies(dest: str, since: float) -> list:
    """A second DDS next to every DDS written during this generation
    (<name>_new.dds, identical pixels) so the new colours are kept as their
    own file too."""
    done = []
    for name in os.listdir(dest):
        low = name.lower()
        if not low.endswith(".dds") or low.endswith("_new.dds"):
            continue
        src = os.path.join(dest, name)
        try:
            if os.path.getmtime(src) < since:
                continue
            copy = os.path.join(dest, os.path.splitext(name)[0] + "_new.dds")
            shutil.copyfile(src, copy)
            done.append(os.path.basename(copy))
        except OSError:
            traceback.print_exc()
    return done


def shrink_big_dds(skin_dir: str) -> list:
    """Every DDS in the new skin folder bigger than PAINT_MAX_RES (8192, ...) is
    rewritten at PAINT_MAX_RES x PAINT_MAX_RES in its own DDS format."""
    done = []
    for name in os.listdir(skin_dir):
        if not name.lower().endswith(".dds"):
            continue
        path = os.path.join(skin_dir, name)
        try:
            arr = load_rgba_any(path)
            if arr is None or max(arr.shape[:2]) <= PAINT_MAX_RES:
                continue
            save_image_like(to_output_res(Image.fromarray(arr, "RGBA")), path,
                            dds_format(path))
            done.append(f"{name} ({arr.shape[1]}x{arr.shape[0]} -> {PAINT_MAX_RES}px)")
        except Exception:
            traceback.print_exc()
    return done


def make_metal_detail(w: int, h: int, rgb=(0, 0, 0), seed=None) -> np.ndarray:
    """A fresh, SEAMLESS metal-flake detail map (uint8 RGBA, h x w).  AC's
    metal_detail textures are one flat flake colour in RGB with the flake
    pattern in ALPHA, so RGB is `rgb` (the colour of the file being replaced)
    and the alpha holds fine flakes + mid grain + soft cloudiness + a few
    bright sparkles.  Built with FFT-filtered noise, so it tiles perfectly."""
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    r2 = fx * fx + fy * fy

    def grain(sigma_px):
        n = rng.standard_normal((h, w))
        g = np.exp(-2.0 * (np.pi ** 2) * (sigma_px ** 2) * r2)
        out = np.real(np.fft.ifft2(np.fft.fft2(n) * g))
        return out / (out.std() + 1e-9)

    fine = grain(0.7)
    mid = grain(3.0)
    cloud = grain(28.0)
    sparkle = np.clip(grain(0.55) - 2.6, 0.0, 1.5)         # rare bright flakes
    a = 205.0 + 20.0 * fine + 11.0 * mid + 7.0 * cloud + 55.0 * sparkle
    out = np.empty((h, w, 4), dtype=np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
    out[..., 3] = np.clip(a, 150, 255).astype(np.uint8)
    return out


METAL_DETAIL_RE = re.compile(r"^metal_detail.*\.dds$", re.I)


def replace_metal_detail(skin_dir: str, log=None) -> list:
    """Replace EVERY metal_detail*.dds in a skin folder with a freshly made
    seamless flake map of the same size and DDS format (the flake colour of the
    old file is kept).  Tiny placeholders (< 64 px) are left alone.  The original
    is copied once to <file>.acss-backup.  Returns notes for the status line."""
    done = []
    if not skin_dir or not os.path.isdir(skin_dir):
        return done
    for name in sorted(os.listdir(skin_dir)):
        if not METAL_DETAIL_RE.match(name) or "_nm" in name.lower():
            continue
        path = os.path.join(skin_dir, name)
        try:
            arr = load_rgba_any(path)
            if arr is None:
                continue
            h, w = arr.shape[:2]
            if min(h, w) < 64 or max(h, w) > 4096:
                continue
            rgb = tuple(int(v) for v in np.median(arr[..., :3].reshape(-1, 3), axis=0))
            fmt = dds_format(path)
            new = make_metal_detail(w, h, rgb)
            if not os.path.exists(path + ".acss-backup"):
                shutil.copy2(path, path + ".acss-backup")
            save_image_like(Image.fromarray(new, "RGBA"), path, fmt)
            done.append(f"{name} (new metal detail {w}x{h})")
            if log:
                log(f"metal detail: {name} replaced ({w}x{h})")
        except Exception:
            traceback.print_exc()
    return done


# ============================================================================
# paint under a detail texture (useDetail=1)
# ============================================================================
# Most cars colour their paint with a DETAIL texture.  The paint material
# (ksPerPixelMultiMap and friends) multiplies its sheet by txDetail wherever
# the sheet's alpha is below 255; alpha 0 means fully multiplied.  On
# vdc_nissan_ps13_public, EXT_BODY.dds is a white sheet with alpha 0
# everywhere, and each skin's EXT_DETAIL.dds holds the paint colour (bayside
# blue is RGB 0,33,93).  Paint written into such a sheet is multiplied by
# that OLD colour in game: red x blue is black, blue drops to a third.  So
# the new paint came out dark and weak.
#
# The fix: every texel an edit repaints is written with alpha 255, and the
# game then shows it exactly as painted.  Texels left alone keep their alpha
# and look as before.  Texels that ANOTHER material draws with a different,
# coloured detail (the black plastic skirts that share the S15 and GT86 paint
# sheet) are left alone too: that material's UVs are drawn from the kn5 to
# find them.  A sheet whose paint material is see-through, or whose CSP car
# paint reads the diffuse alpha as a mask (UseDiffuseAlphaAsMask = 1 in
# ext_config.ini), is not touched at all.
DETAIL_WHITE_MIN = 230      # a detail this bright in every channel barely tints
                            # (under 10 % darker): left as it is
DETAIL_SAME_TOL = 6         # details this close in colour count as the same paint
DETAIL_CHANGE_MIN = 3       # RGB difference where a texel starts to count as repainted
DETAIL_CHANGE_FULL = 12     # ... and counts fully
DETAIL_MASK_RES = 1024      # the other materials' UVs are drawn at this size
DETAIL_BAND = 512           # rows handled at once (keeps memory down at 6000 px)

_KN5_MATS_CACHE: dict = {}
_DETAIL_RGB_CACHE: dict = {}
_DETAIL_PAINT_CACHE: dict = {}
_CSP_ALPHA_CACHE: dict = {}


def _csp_config_paths(car_path: str) -> list:
    """The CSP configs of a car: its own extension/ext_config.ini and the one
    CSP keeps in extension/config/cars/loaded/<car>.ini."""
    car_path = os.path.normpath(car_path)
    root = os.path.dirname(os.path.dirname(os.path.dirname(car_path)))
    return [os.path.join(car_path, "extension", "ext_config.ini"),
            os.path.join(root, "extension", "config", "cars", "loaded",
                         os.path.basename(car_path) + ".ini")]


def _ini_sections(path: str) -> list:
    """[(section name, {key lower: value})] in file order; CSP repeats names."""
    out, cur = [], None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                line = raw.split(";", 1)[0].split("//", 1)[0].strip()
                if not line:
                    continue
                if line.startswith("[") and "]" in line:
                    cur = (line[1:line.index("]")].strip(), {})
                    out.append(cur)
                elif cur is not None and "=" in line:
                    key, value = line.split("=", 1)
                    cur[1][key.strip().lower()] = value.strip()
    except OSError:
        pass
    return out


def csp_alpha_mask_materials(car_path: str) -> set:
    """Lower-case names of the materials whose CSP car paint reads the
    diffuse ALPHA as a mask (UseDiffuseAlphaAsMask, ...AsClearCoatMask and
    the like set to 1 or INVERT).  Their paint effects or clear coat follow
    the alpha, so it is not changed on those sheets."""
    paths = _csp_config_paths(car_path)
    key = tuple((os.path.normcase(p), _file_stamp(p)) for p in paths)
    if key in _CSP_ALPHA_CACHE:
        return _CSP_ALPHA_CACHE[key]
    flagged = set()
    for path in paths:
        sections = _ini_sections(path)
        default = set()
        for name, kv in sections:
            if name.upper().startswith("INCLUDE") and "carpaint" in name.lower():
                default |= {m.strip().lower()
                            for m in kv.get("carpaintmaterial", "").split(",") if m.strip()}
        for name, kv in sections:
            if not name.lower().startswith("material_carpaint"):
                continue
            if not any(k.startswith("usediffusealphaas")
                       and v.strip().lower() not in ("", "0", "false")
                       for k, v in kv.items()):
                continue
            mats = kv.get("materials")
            flagged |= default if mats is None else {
                m.strip().lower() for m in mats.split(",") if m.strip()}
    _CSP_ALPHA_CACHE[key] = flagged
    return flagged


def car_main_kn5(car_path: str) -> str | None:
    """The car's main model: <folder>.kn5, else the biggest .kn5 that is not
    the collider (LODs are smaller)."""
    try:
        names = [f for f in os.listdir(car_path)
                 if f.lower().endswith(".kn5") and f.lower() != "collider.kn5"]
    except OSError:
        return None
    if not names:
        return None
    folder = os.path.basename(os.path.normpath(car_path)).lower()
    for f in names:
        if os.path.splitext(f)[0].lower() == folder:
            return os.path.join(car_path, f)
    return max((os.path.join(car_path, f) for f in names), key=os.path.getsize)


def _file_stamp(path: str):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def _kn5_materials(kn5_path: str):
    """(materials, {embedded texture name: (offset, size)}) of a kn5, cached."""
    import kn5_format
    key = os.path.normcase(os.path.abspath(kn5_path))
    stamp = _file_stamp(kn5_path)
    hit = _KN5_MATS_CACHE.get(key)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    info = kn5_format.read_materials(kn5_path)
    _KN5_MATS_CACHE[key] = (stamp, info)
    return info


def _skin_file(skin_dir: str, name: str) -> str | None:
    """The file called `name` in the skin folder, matched without case."""
    if not skin_dir or not os.path.isdir(skin_dir):
        return None
    low = name.lower()
    for f in os.listdir(skin_dir):
        if f.lower() == low:
            return os.path.join(skin_dir, f)
    return None


def _detail_rgb(kn5_path: str, where: dict, skin_dir: str, name: str,
                mult: float):
    """The RGB (0..255 floats) the detail `name` multiplies paint by, as the
    skin sees it: the skin's own file, else the one embedded in the kn5.
    With detailUVMultiplier 0 the game reads one texel, so that one is used.
    None when there is no such texture."""
    path = _skin_file(skin_dir, name)
    if path is not None:
        key = ("file", os.path.normcase(path), _file_stamp(path), mult <= 0)
    else:
        hit = next((k for k in where if k.lower() == name.lower()), None)
        if hit is None:
            return None
        key = ("kn5", os.path.normcase(kn5_path), _file_stamp(kn5_path), hit, mult <= 0)
    if key in _DETAIL_RGB_CACHE:
        return _DETAIL_RGB_CACHE[key]
    arr = None
    try:
        if path is not None:
            arr = load_rgba_any(path)
        else:
            import kn5_format
            import tempfile
            data = kn5_format.read_embedded_texture(kn5_path, *where[key[3]])
            ext = os.path.splitext(key[3])[1] or ".dds"
            fd, tmp = tempfile.mkstemp(suffix=ext)
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                arr = load_rgba_any(tmp)
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    except Exception:
        traceback.print_exc()
    rgb = None
    if arr is not None and arr.size:
        if mult <= 0:
            rgb = tuple(float(v) for v in arr[0, 0, :3])
        else:
            rgb = tuple(float(v) for v in arr[..., :3].reshape(-1, 3).mean(axis=0))
    _DETAIL_RGB_CACHE[key] = rgb
    return rgb


def _uv_triangles(kn5_path: str, material_ids: set):
    """Yield (material id, T x 3 x 2 UV triangles) for the meshes of
    `material_ids`.  V wraps the way the game samples it: each triangle is
    moved by whole tiles so it starts inside 0..1 (row = frac(v) * height)."""
    import kn5_format
    kn5 = kn5_format.KN5File.read(kn5_path)
    hidden = kn5_format.encrypted_mesh_names(kn5)
    for node, _parents in kn5.iter_nodes():
        mesh = node.mesh
        if mesh is None or mesh.material_id not in material_ids or node.name in hidden:
            continue
        uv = mesh.vertex_arrays()["uv"]
        idx = np.frombuffer(mesh.indices, dtype=np.uint16)
        idx = idx[: len(idx) - len(idx) % 3].reshape(-1, 3)
        if not len(idx) or int(idx.max()) >= len(uv):
            continue
        tri = uv[idx].astype(np.float64)
        yield mesh.material_id, tri - np.floor(tri.min(axis=1, keepdims=True))


def _uv_areas(kn5_path: str, material_ids: set) -> dict:
    """{material id: UV area its triangles cover} (1.0 = the whole sheet)."""
    out = {i: 0.0 for i in material_ids}
    for mid, tri in _uv_triangles(kn5_path, material_ids):
        e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        out[mid] += float(np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum() * 0.5)
    return out


def _draw_uv_mask(kn5_path: str, material_ids: set, size: int) -> np.ndarray:
    """size x size bool mask of the texels the meshes of `material_ids` use."""
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    for _mid, tri in _uv_triangles(kn5_path, material_ids):
        for t in tri * size:
            draw.polygon([(t[0, 0], t[0, 1]), (t[1, 0], t[1, 1]), (t[2, 0], t[2, 1])],
                         fill=255)
    # grow by a few texels: mip-maps read across an island's edge
    mask = mask.filter(ImageFilter.MaxFilter(5))
    return np.asarray(mask) > 0


@dataclass
class DetailPaint:
    """How the game colours one paint sheet of one skin."""
    sheet: str                    # the sheet's name in the kn5 (txDiffuse)
    detail: str                   # the paint detail's file name
    rgb: tuple                    # its colour, 0..255
    keep: np.ndarray | None       # DETAIL_MASK_RES^2 bool: texels another
                                  # material darkens its own way - left alone

    @property
    def tint(self) -> np.ndarray:
        return np.asarray(self.rgb, dtype=np.float32) / 255.0

    def describe(self) -> str:
        r, g, b = (int(round(v)) for v in self.rgb)
        return f"{self.detail} tints it RGB {r},{g},{b}"

    def _keep_at(self, h: int, w: int) -> np.ndarray | None:
        if self.keep is None:
            return None
        if self.keep.shape == (h, w):
            return self.keep
        img = Image.fromarray(self.keep.astype(np.uint8) * 255)
        return np.asarray(img.resize((w, h), Image.NEAREST)) > 0

    def raise_alpha(self, arr: np.ndarray, weight_fn) -> tuple[np.ndarray, int]:
        """`arr` with alpha raised toward 255 by weight_fn(y0, y1) (0..1 per
        texel of those rows), never on the texels to keep.  Returns the new
        array and how many texels now show their own colour in full."""
        h, w = arr.shape[:2]
        keep = self._keep_at(h, w)
        out = arr.copy()
        full = 0
        for y0 in range(0, h, DETAIL_BAND):
            y1 = min(h, y0 + DETAIL_BAND)
            wgt = weight_fn(y0, y1)
            if keep is not None:
                wgt = np.where(keep[y0:y1], 0.0, wgt)
            a = arr[y0:y1, :, 3].astype(np.float32)
            na = a + (255.0 - a) * wgt
            out[y0:y1, :, 3] = np.clip(na + 0.5, 0, 255).astype(np.uint8)
            full += int(((out[y0:y1, :, 3] == 255) & (arr[y0:y1, :, 3] < 255)).sum())
        return out, full

    def unmask(self, new: np.ndarray, base: np.ndarray | None) -> tuple[np.ndarray, int]:
        """Alpha 255 on every texel of `new` whose colour differs from `base`
        (what the edit started from), so the game shows the repaint as it
        is instead of multiplied by the old colour.  Texels left alone keep
        their alpha."""
        h, w = new.shape[:2]
        if base is None:
            return new, 0
        if base.shape[:2] != (h, w):
            base = np.asarray(resize_rgba(base, (w, h)), dtype=np.uint8)
        span = float(DETAIL_CHANGE_FULL - DETAIL_CHANGE_MIN)

        def weight(y0, y1):
            d = np.abs(new[y0:y1, :, :3].astype(np.int16)
                       - base[y0:y1, :, :3].astype(np.int16)).max(axis=-1)
            return np.clip((d - DETAIL_CHANGE_MIN) / span, 0.0, 1.0)

        return self.raise_alpha(new, weight)

    def unmask_coverage(self, arr: np.ndarray, coverage) -> tuple[np.ndarray, int]:
        """Alpha raised by `coverage` (HxW 0..1, e.g. where livery elements
        were drawn), so elements drawn over untouched paint show as drawn."""
        return self.raise_alpha(arr, lambda y0, y1: coverage[y0:y1])

    def effective_rgb(self, rgba: np.ndarray) -> np.ndarray:
        """The colour the game shows for these texels (N x 4 or HxWx4)."""
        a = rgba[..., 3:4].astype(np.float32) / 255.0
        mult = self.tint + (1.0 - self.tint) * a
        return np.clip(rgba[..., :3].astype(np.float32) * mult + 0.5, 0, 255).astype(np.uint8)

    def effective_pair(self, orig: np.ndarray, new: np.ndarray):
        """(original, edited) RGB as the game shows them: the original with
        its detail tint, the edit as it will be written (repaints unmasked).
        Both HxWx4 on the same texel grid."""
        fixed, _n = self.unmask(new, orig)
        return self.effective_rgb(orig), self.effective_rgb(fixed)


def detail_paint(car_path: str, skin_dir: str, sheet_name: str) -> DetailPaint | None:
    """A DetailPaint when the game multiplies the skin's sheet `sheet_name`
    by a coloured detail texture; None when it does not (no such material,
    useDetail off, a white detail, or a see-through paint material)."""
    if not car_path or not sheet_name:
        return None
    kn5_path = car_main_kn5(car_path)
    if kn5_path is None:
        return None
    try:
        materials, where = _kn5_materials(kn5_path)
    except Exception:
        traceback.print_exc()
        return None
    sheet_low = os.path.basename(sheet_name).lower()
    users = []
    for i, m in enumerate(materials):
        slots = {t.name: t.texture for t in m.mappings_for_writing()}
        if slots.get("txDiffuse", "").lower() == sheet_low:
            users.append((i, m, slots))
    if not users:
        return None

    detail_files = []
    for _i, m, slots in users:
        if m.properties.get("useDetail", 0) >= 0.5 and slots.get("txDetail"):
            p = _skin_file(skin_dir, slots["txDetail"])
            detail_files.append((slots["txDetail"].lower(), _file_stamp(p) if p else None))
    csp_alpha = csp_alpha_mask_materials(car_path)
    key = (os.path.normcase(kn5_path), _file_stamp(kn5_path),
           os.path.normcase(skin_dir or ""), sheet_low, tuple(sorted(detail_files)),
           tuple(sorted(csp_alpha)))
    if key in _DETAIL_PAINT_CACHE:
        return _DETAIL_PAINT_CACHE[key]

    # each material's look: the detail colour it multiplies the sheet by, or
    # None when it shows the sheet as it is (no detail, or a white one)
    looks = {}             # material index -> (rgb or None, detail name, per skin)
    for i, m, slots in users:
        rgb, own = None, False
        if m.properties.get("useDetail", 0) >= 0.5 and slots.get("txDetail"):
            mult = float(m.properties.get("detailUVMultiplier", 1.0))
            rgb = _detail_rgb(kn5_path, where, skin_dir, slots["txDetail"], mult)
            own = _skin_file(skin_dir, slots["txDetail"]) is not None
            if rgb is not None and min(rgb) >= DETAIL_WHITE_MIN:
                rgb = None
        looks[i] = (rgb, slots.get("txDetail", ""), own)

    def same(a, b):
        if a is None or b is None:
            return a is None and b is None
        return max(abs(x - y) for x, y in zip(a, b)) <= DETAIL_SAME_TOL

    result = None
    if any(look[0] is not None for look in looks.values()):
        # the PAINT material: the one whose detail the skin brings itself
        # (that is the per-skin colour), else the one covering most of the sheet
        own = sorted((i for i, look in looks.items() if look[2]),
                     key=lambda i: looks[i][0] is None)
        distinct = []
        for look in looks.values():
            if not any(same(look[0], d) for d in distinct):
                distinct.append(look[0])
        if own:
            paint = own[0]
        elif len(distinct) == 1:
            paint = next(iter(looks))
        else:
            try:
                areas = _uv_areas(kn5_path, set(looks))
            except Exception:
                traceback.print_exc()
                areas = {}
            paint = max(looks, key=lambda i: areas.get(i, 0.0))
        paint_rgb, paint_detail, _own = looks[paint]
        paint_ids = {i for i, look in looks.items() if same(look[0], paint_rgb)}
        # a see-through paint material, or one whose CSP paint effects follow
        # the alpha: the alpha is not ours to change
        see_through = any(m.blend_mode != 0 or m.alpha_tested
                          or m.name.strip().lower() in csp_alpha
                          for i, m, _s in users if i in paint_ids)
        if paint_rgb is not None and not see_through:
            # other materials on this sheet whose look depends on its alpha:
            # another coloured detail (plastic, carbon), or transparency
            other = {i for i, look in looks.items()
                     if i not in paint_ids and look[0] is not None}
            other |= {i for i, m, _s in users
                      if i not in paint_ids and (m.blend_mode != 0 or m.alpha_tested
                                                 or m.name.strip().lower() in csp_alpha)}
            keep = None
            if other:
                try:
                    keep = _draw_uv_mask(kn5_path, other, DETAIL_MASK_RES)
                except Exception:
                    traceback.print_exc()
                    keep = np.ones((DETAIL_MASK_RES, DETAIL_MASK_RES), bool)
            result = DetailPaint(sheet=os.path.basename(sheet_name),
                                 detail=paint_detail, rgb=paint_rgb, keep=keep)
    _DETAIL_PAINT_CACHE[key] = result
    return result


def unmask_detail_paint(car_path: str, skin_dir: str, sheet_name: str,
                        new: np.ndarray, base, notes: list | None = None) -> np.ndarray:
    """`new` ready to write as `sheet_name` of the skin in `skin_dir`: if the
    game tints that sheet with a detail texture, every repainted texel gets
    alpha 255 so the paint shows at full strength.  `base` is what the edit
    started from (an array, or a function returning one, called only when it
    is needed).  A note goes into `notes`."""
    try:
        dp = detail_paint(car_path, skin_dir, sheet_name)
    except Exception:
        traceback.print_exc()
        return new
    if dp is None:
        return new
    if callable(base):
        base = base()
    if base is None:
        return new
    out, n = dp.unmask(new, base)
    if notes is not None and n:
        notes.append(f"{os.path.basename(sheet_name)}: {n:,} texels at full colour "
                     f"({dp.describe()})")
    return out


def stamp_made_on(img: Image.Image) -> Image.Image:
    """The preview with 'MADE  date  time' printed in its bottom-right corner."""
    out = img.convert("RGBA")
    text = "MADE  " + time.strftime("%d %b %Y   %H:%M")
    size = max(14, out.height // 28)
    font = None
    for name in ("arialbd.ttf", "segoeuib.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, size)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    d = ImageDraw.Draw(out)
    box = d.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    pad = max(6, size // 3)
    x1, y1 = out.width - pad, out.height - pad
    x0, y0 = x1 - tw - pad * 2, y1 - th - pad * 2
    over = Image.new("RGBA", out.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    od.rounded_rectangle((x0, y0, x1, y1), radius=pad, fill=(0, 0, 0, 150))
    od.text((x0 + pad - box[0], y0 + pad - box[1]), text, font=font, fill=(255, 255, 255, 255))
    out = Image.alpha_composite(out, over)
    return out.convert(img.mode if img.mode in ("RGB", "RGBA") else "RGB")


def decal_coverage(layers, width: int):
    """weight_fn(y0, y1) for DetailPaint.raise_alpha: how much of each texel
    of those rows the livery layers (painted, stickers) cover, 0..1."""
    if isinstance(layers, Image.Image):
        layers = (layers, None)

    def cover(y0, y1):
        c = np.zeros((y1 - y0, width), dtype=np.float32)
        for lay in layers:
            if lay is None:
                continue
            a = np.asarray(lay.crop((0, y0, width, y1)).getchannel("A"),
                           dtype=np.float32) / 255.0
            c = np.maximum(c, a)
        return c
    return cover


def hires_with_decals(base_arr: np.ndarray, decals, size: int, progress=None,
                      dp: DetailPaint | None = None) -> Image.Image:
    """base_arr (any size) stretched to size x size, then the enabled livery
    elements (text / patterns / stickers) DRAWN at the full size - so they are
    sharp - and composited on in bands to keep memory down.  With `dp` (the
    sheet is tinted by a detail texture in game) the elements get alpha 255,
    so they show as drawn over untouched paint too."""
    base = resize_rgba(Image.fromarray(base_arr, "RGBA"), (size, size))
    act = [d for d in decals if d.enabled]
    if not act:
        return base
    lum = (base_arr[..., 0] * 0.299 + base_arr[..., 1] * 0.587
           + base_arr[..., 2] * 0.114) / 255.0
    med = float(np.median(lum))
    layers = render_decal_layer(act, size, size)
    out = Image.new("RGBA", (size, size))
    band = 400
    for y0 in range(0, size, band):
        y1 = min(size, y0 + band)
        strip = np.asarray(base.crop((0, y0, size, y1)), dtype=np.uint8)
        cut = (layers[0].crop((0, y0, size, y1)), layers[1].crop((0, y0, size, y1)))
        res = composite_decal_layer(strip, cut, med_lum=med)
        out.paste(Image.fromarray(res, "RGBA"), (0, y0))
        if progress:
            progress(y1 / size)
    if dp is not None:
        arr, _n = dp.raise_alpha(np.asarray(out, dtype=np.uint8),
                                 decal_coverage(layers, size))
        out = Image.fromarray(arr, "RGBA")
    return out


def upscale_skin_textures(skin_dir: str, stems, size: int, log=print,
                          decals_by_stem=None, detail=None) -> int:
    """Rewrite the DDS files of a skin whose name (without extension) is in
    `stems` at size x size, in their own DDS format.  Livery elements listed in
    `decals_by_stem` are drawn in at the full size.  detail(name) gives the
    DetailPaint of a sheet the game tints (or None).  Returns how many."""
    n = 0
    decals_by_stem = decals_by_stem or {}
    for name in sorted(os.listdir(skin_dir)):
        base, ext = os.path.splitext(name)
        if ext.lower() != ".dds" or base.lower() not in stems:
            continue
        path = os.path.join(skin_dir, name)
        try:
            arr = load_rgba_any(path)
            if arr is None or max(arr.shape[:2]) >= size:
                continue
            fmt = dds_format(path)
            dp = None
            if detail is not None:
                try:
                    dp = detail(name)
                except Exception:
                    traceback.print_exc()
            img = hires_with_decals(arr, decals_by_stem.get(base.lower(), []), size,
                                    dp=dp)
            save_image_like(img, path, fmt)
            n += 1
            log(f"hires: {name} -> {size}x{size}")
        except Exception as exc:
            traceback.print_exc()
            log(f"hires: {name} FAILED - {exc}")
    return n


def resize_decal_files(skin_dir: str) -> list:
    """Decal texture files bigger than PAINT_MAX_RES are shrunk to it; smaller ones
    keep their own size.  Same format."""
    done = []
    for name in os.listdir(skin_dir):
        low = name.lower()
        if "decal" not in low or not low.endswith((".dds", ".png", ".jpg", ".jpeg")):
            continue
        path = os.path.join(skin_dir, name)
        try:
            fmt = dds_format(path) if low.endswith(".dds") else ""
            arr = load_rgba_any(path)
            if arr is None or max(arr.shape[:2]) <= PAINT_MAX_RES:
                continue
            save_image_like(to_output_res(Image.fromarray(arr, "RGBA")), path, fmt)
            done.append(name)
        except Exception:
            traceback.print_exc()
    return done


def load_rgba_any(path: str) -> np.ndarray | None:
    """Load an image file into a uint8 HxWx4 RGBA numpy array."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".dds":
        fast = read_uncompressed_dds(path)
        if fast is not None:
            return fast
    try:
        with open_image(path) as im:
            return np.asarray(im.convert("RGBA"), dtype=np.uint8).copy()
    except Exception:
        return None


def resize_rgba(src, size, resample=Image.LANCZOS) -> Image.Image:
    """Resize RGBA pixels without letting alpha bleed into the colours.

    Pillow 13 resamples RGBA in premultiplied-alpha space, which drags the
    colour of low-alpha pixels toward black. An AC skin keeps a gloss mask in
    its alpha channel rather than transparency — most of a paint sheet has a
    low alpha — so colour and alpha are resized separately here.
    """
    img = src if isinstance(src, Image.Image) else Image.fromarray(src, "RGBA")
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    r, g, b = img.convert("RGB").resize(size, resample).split()
    alpha = img.getchannel("A").resize(size, resample)
    return Image.merge("RGBA", (r, g, b, alpha))


def extract_changed_colors(orig_rgba: np.ndarray, new_rgba: np.ndarray,
                           max_colors: int = 6) -> tuple[list[tuple[int, int, int]], float]:
    """Return distinct changed RGB colors and median hue shift between two images."""
    oh, ow = orig_rgba.shape[:2]
    nh, nw = new_rgba.shape[:2]
    if (oh, ow) != (nh, nw):
        new_rgba = np.asarray(resize_rgba(new_rgba, (ow, oh), Image.BILINEAR),
                              dtype=np.uint8)

    diff = np.abs(new_rgba[..., :3].astype(np.int16) - orig_rgba[..., :3].astype(np.int16))
    changed = diff.max(axis=-1) > 8
    if not np.any(changed):
        return [], 0.0

    ohsv = rgb_to_hsv_np(orig_rgba[..., :3].astype(np.float32) / 255.0)
    nhsv = rgb_to_hsv_np(new_rgba[..., :3].astype(np.float32) / 255.0)
    sat_ok = changed & (ohsv[..., 1] > 0.12) & (nhsv[..., 1] > 0.12)
    hue_shift = 0.0
    if np.any(sat_ok):
        dh = ((nhsv[sat_ok, 0] - ohsv[sat_ok, 0] + 0.5) % 1.0) - 0.5
        hue_shift = float(np.median(dh))

    pts = new_rgba[changed][..., :3]
    if len(pts) > 50000:
        step = max(1, len(pts) // 50000)
        pts = pts[::step]
    strip = Image.fromarray(pts.reshape(-1, 1, 3).astype(np.uint8), "RGB")
    try:
        q = strip.quantize(colors=min(32, max(4, max_colors * 4)))
        pal = q.getpalette() or []
        counts = sorted(q.getcolors() or [], key=lambda c: -c[0])
    except Exception:
        counts, pal = [], []

    swatches: list[tuple[int, int, int]] = []
    for _cnt, idx in counts:
        base = idx * 3
        if base + 2 >= len(pal):
            continue
        rgb = (int(pal[base]), int(pal[base + 1]), int(pal[base + 2]))
        if all(
            max(abs(rgb[k] - s[k]) for k in range(3)) >= 32
            for s in swatches
        ):
            swatches.append(rgb)
            if len(swatches) >= max_colors:
                break

    if not swatches:
        med = tuple(int(v) for v in np.median(pts, axis=0))
        swatches.append(med)

    return swatches, hue_shift


def generate_livery_badge(src_skin_path: str,
                          edited_items: dict[str, tuple[np.ndarray, str]],
                          display_name: str) -> Image.Image:
    """Create a fresh `livery.png` referencing the changed colors and skin name."""
    swatches: list[tuple[int, int, int]] = []
    hue_shifts: list[float] = []

    for tex_name, (new_arr, _fmt) in edited_items.items():
        if os.path.splitext(tex_name)[0].lower() in BADGE_NAMES:
            continue
        detected_name = resolve_detected_filename(src_skin_path, tex_name)
        orig_path = os.path.join(src_skin_path, detected_name)
        orig_arr = load_rgba_any(orig_path) if os.path.isfile(orig_path) else None
        if orig_arr is not None:
            cols, hshift = extract_changed_colors(orig_arr, new_arr, max_colors=6)
            hue_shifts.append(hshift)
            for c in cols:
                if all(max(abs(c[k] - s[k]) for k in range(3)) >= 28 for s in swatches):
                    swatches.append(c)
        else:
            img = Image.fromarray(new_arr, "RGBA").convert("RGB").resize((64, 64))
            q = img.quantize(colors=8)
            pal = q.getpalette() or []
            for _n, rgb_idx in (q.getcolors() or [])[:4]:
                b = rgb_idx * 3
                if b + 2 < len(pal):
                    c = (int(pal[b]), int(pal[b + 1]), int(pal[b + 2]))
                    if all(max(abs(c[k] - s[k]) for k in range(3)) >= 28 for s in swatches):
                        swatches.append(c)

    if not swatches:
        swatches = [(77, 163, 255), (232, 97, 77), (85, 197, 122)]

    swatches = swatches[:6]
    avg_shift = float(np.median(hue_shifts)) if hue_shifts else 0.0

    src_livery = os.path.join(src_skin_path, resolve_detected_filename(src_skin_path, "livery.png"))
    if os.path.isfile(src_livery):
        try:
            with Image.open(src_livery) as im:
                im.load()
                base_img = im.convert("RGBA")
        except Exception:
            base_img = Image.new("RGBA", (256, 128), (30, 32, 36, 255))
    else:
        base_img = Image.new("RGBA", (256, 128), (30, 32, 36, 255))

    w, h = base_img.size
    if abs(avg_shift) > 1e-4:
        rgb01 = np.asarray(base_img, dtype=np.uint8)[..., :3].astype(np.float32) / 255.0
        hsv = rgb_to_hsv_np(rgb01)
        sat_mask = hsv[..., 1] > 0.10
        hsv[..., 0] = np.where(sat_mask, (hsv[..., 0] + avg_shift) % 1.0, hsv[..., 0])
        shifted_rgb = np.clip(hsv_to_rgb_np(hsv) * 255.0 + 0.5, 0, 255).astype(np.uint8)
        out_arr = np.asarray(base_img, dtype=np.uint8).copy()
        out_arr[..., :3] = shifted_rgb
        badge = Image.fromarray(out_arr, "RGBA")
    else:
        badge = base_img.copy()

    draw = ImageDraw.Draw(badge, "RGBA")
    bar_h = max(14, int(round(h * 0.22)))
    draw.rectangle([0, h - bar_h, w, h], fill=(18, 20, 24, 230))

    seg_w = w / float(len(swatches))
    for idx, col in enumerate(swatches):
        x0 = int(round(idx * seg_w))
        x1 = w if idx == len(swatches) - 1 else int(round((idx + 1) * seg_w))
        draw.rectangle([x0 + 1, h - bar_h + 2, max(x0 + 1, x1 - 1), h - 2],
                       fill=(col[0], col[1], col[2], 255))

    label = (display_name or "NEW SKIN").strip()
    if label:
        font = ImageFont.load_default()
        text_box_h = min(max(14, int(round(h * 0.20))), max(14, h - bar_h - 2))
        draw.rectangle([0, 0, w, text_box_h], fill=(15, 17, 20, 185))
        draw.text((4, 2), label[:36], fill=(240, 242, 245, 255), font=font)

    return badge


# ============================================================================
# library model
# ============================================================================
@dataclass
class SkinInfo:
    folder: str
    path: str
    display: str

    @property
    def label(self) -> str:
        if self.display and self.display.lower() != self.folder.lower():
            return f"{self.display}   [{self.folder}]"
        return self.folder


@dataclass
class CarInfo:
    folder: str
    path: str
    name: str = ""
    brand: str = ""
    _skins: list | None = field(default=None, repr=False)

    @property
    def label(self) -> str:
        title = self.name or self.folder
        if self.brand and not title.lower().startswith(self.brand.lower()):
            title = f"{self.brand} {title}"
        return f"{title}   [{self.folder}]"

    def skins(self) -> list:
        if self._skins is None:
            out = []
            sdir = os.path.join(self.path, "skins")
            if os.path.isdir(sdir):
                try:
                    entries = sorted(os.scandir(sdir), key=lambda e: e.name.lower())
                except OSError:
                    entries = []
                for ent in entries:
                    if not ent.is_dir():
                        continue
                    meta = read_ac_json(os.path.join(ent.path, "ui_skin.json"))
                    disp = str(meta.get("skinname") or "").strip()
                    out.append(SkinInfo(ent.name, ent.path, disp))
            self._skins = out
        return self._skins


def texture_tier(name: str, width: int = 0, height: int = 0) -> int:
    """0 = likely car paint, 1 = other small texture, 2 = badge, 3 = map/trim."""
    low = name.lower()
    base = os.path.splitext(low)[0]
    if any(hint in low for hint in MAP_HINTS):
        return 3
    if base in BADGE_NAMES:
        return 2
    return 0 if max(width, height) >= 512 else 1


def texture_rank(name: str, width: int = 0, height: int = 0) -> tuple:
    """Sort key putting the most likely car-paint texture first."""
    low = name.lower()
    base = os.path.splitext(low)[0]
    tier = texture_tier(name, width, height)
    score = 99
    for i, hint in enumerate(BODY_HINTS):
        if hint in base:
            score = i
            break
    # DDS first on a tie: it is the file the game actually loads
    return (tier, score, 0 if low.endswith(".dds") else 1, -max(width, height), low)


def scan_textures(skin_path: str) -> list:
    """[(filename, w, h, format, bytes)] with likely body textures first."""
    out = []
    try:
        entries = list(os.scandir(skin_path))
    except OSError:
        return out
    for ent in entries:
        if not ent.is_file():
            continue
        ext = os.path.splitext(ent.name)[1].lower()
        if ext not in IMAGE_EXTS:
            continue
        try:
            size = ent.stat().st_size
        except OSError:
            size = 0
        dims = image_size(ent.path)
        fmt = dds_format(ent.path) if ext == ".dds" else ext.lstrip(".").upper()
        out.append((ent.name, dims[0], dims[1], fmt, size))
    out.sort(key=lambda row: texture_rank(row[0], row[1], row[2]))
    return out


def has_body_texture(textures: list) -> bool:
    """True when the skin carries a paint texture big enough to be the body."""
    return any(texture_tier(name, w, h) == 0 for name, w, h, _f, _s in textures)


def find_ac_root(explicit: str | None = None) -> str | None:
    cands = []
    if explicit:
        cands.append(explicit)
    env = os.environ.get("AC_ROOT")
    if env:
        cands.append(env)
    here = os.path.abspath(os.path.dirname(__file__))
    node = here
    for _ in range(4):
        cands.append(node)
        node = os.path.dirname(node)
    cfg = os.path.join(here, "ac_root.txt")
    if os.path.isfile(cfg):
        try:
            with open(cfg, encoding="utf-8") as fh:
                cands.append(fh.read().strip())
        except OSError:
            pass
    for drive in ("C:", "D:", "E:", "F:"):
        cands.append(drive + r"\Program Files (x86)\Steam\steamapps\common\assettocorsa")
        cands.append(drive + r"\Program Files\Steam\steamapps\common\assettocorsa")
        cands.append(drive + r"\SteamLibrary\steamapps\common\assettocorsa")
        cands.append(drive + r"\Games\Steam\steamapps\common\assettocorsa")
    for cand in cands:
        if cand and os.path.isdir(os.path.join(cand, "content", "cars")):
            return os.path.abspath(cand)
    return None


def scan_cars(root: str) -> list:
    cars_dir = os.path.join(root, "content", "cars")
    cars = []
    try:
        entries = sorted(os.scandir(cars_dir), key=lambda e: e.name.lower())
    except OSError:
        return cars
    for ent in entries:
        if not ent.is_dir():
            continue
        meta = read_ac_json(os.path.join(ent.path, "ui", "ui_car.json"))
        cars.append(CarInfo(
            folder=ent.name,
            path=ent.path,
            name=str(meta.get("name") or "").strip(),
            brand=str(meta.get("brand") or "").strip(),
        ))
    cars.sort(key=lambda c: ((c.brand or "zzz").lower(), (c.name or c.folder).lower()))
    return cars


# ============================================================================
# isolation + recolour engine + independent color layers
# ============================================================================
@dataclass
class Isolation:
    pick_rgb: tuple = (200, 30, 30)
    mode: str = "hsv"            # hsv | hue | rgb
    hue_tol: float = 18.0        # degrees
    sat_tol: float = 35.0        # percent
    val_tol: float = 45.0        # percent
    rgb_tol: float = 14.0        # percent of the RGB diagonal
    min_sat: float = 10.0        # percent, hue-only mode
    softness: float = 45.0       # percent of tolerance used as a ramp
    feather: float = 1.0         # pixels (proxy scale)
    grow: float = 0.0            # pixels (proxy scale), negative shrinks
    protect_shadows: float = 6.0
    protect_highlights: float = 4.0
    contiguous: bool = False
    invert: bool = False
    seed: tuple | None = None    # (x, y, w, h)

    @property
    def pick_hsv(self) -> tuple:
        r, g, b = (c / 255.0 for c in self.pick_rgb)
        return colorsys.rgb_to_hsv(r, g, b)


@dataclass
class Recolor:
    mode: str = "shift"          # shift | replace
    hue_shift: float = 0.0       # -180..180
    saturation: float = 100.0    # percent multiplier
    brightness: float = 0.0      # -100..100 added to V*100
    contrast: float = 0.0        # -100..100
    target_rgb: tuple = (40, 90, 220)
    preserve_shading: bool = True
    strength: float = 100.0
    full_hs: bool = False        # replace mode: hue AND saturation fully become the target's

    @property
    def is_identity(self) -> bool:
        if self.mode == "replace":
            return self.strength <= 0.01
        return (abs(self.hue_shift) < 0.01 and abs(self.saturation - 100.0) < 0.01
                and abs(self.brightness) < 0.01 and abs(self.contrast) < 0.01) \
            or self.strength <= 0.01


@dataclass
class ColorLayer:
    """One independent isolated-color edit layer."""
    name: str = "Color 1"
    enabled: bool = True
    iso: Isolation = field(default_factory=Isolation)
    rec: Recolor = field(default_factory=Recolor)

    def clone(self, new_name: str | None = None) -> "ColorLayer":
        return ColorLayer(
            name=new_name if new_name is not None else self.name,
            enabled=self.enabled,
            iso=copy.deepcopy(self.iso),
            rec=copy.deepcopy(self.rec),
        )


def _falloff(dist: np.ndarray, tol: float, softness: float) -> np.ndarray:
    """1.0 inside `tol`, smooth ramp to 0.0 at tol*(1+softness)."""
    tol = max(float(tol), 1e-6)
    if softness <= 0.0:
        return (dist <= tol).astype(np.float32)
    outer = tol * (1.0 + softness)
    span = max(outer - tol, 1e-6)
    x = np.clip((outer - dist) / span, 0.0, 1.0).astype(np.float32)
    return x * x * (3.0 - 2.0 * x)


def _flood(binary: np.ndarray, sy: int, sx: int, max_iter: int = 700) -> np.ndarray:
    """4-connected flood fill of `binary` from a seed, numpy slice dilation."""
    if not (0 <= sy < binary.shape[0] and 0 <= sx < binary.shape[1]):
        return binary
    if not binary[sy, sx]:
        return np.zeros_like(binary)
    cur = np.zeros_like(binary)
    cur[sy, sx] = True
    count = 1
    for _ in range(max_iter):
        grown = cur.copy()
        grown[1:, :] |= cur[:-1, :]
        grown[:-1, :] |= cur[1:, :]
        grown[:, 1:] |= cur[:, :-1]
        grown[:, :-1] |= cur[:, 1:]
        grown &= binary
        new_count = int(grown.sum())
        cur = grown
        if new_count == count:
            break
        count = new_count
    return cur


def compute_mask(rgb01: np.ndarray, hsv: np.ndarray, iso: Isolation,
                 scale: float = 1.0,
                 extra_mask: np.ndarray | None = None) -> np.ndarray:
    """Soft float32 0..1 selection mask."""
    soft = max(iso.softness, 0.0) / 100.0
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    ph, ps, pv = iso.pick_hsv

    if iso.mode == "rgb":
        pick = np.asarray([c / 255.0 for c in iso.pick_rgb], dtype=np.float32)
        dist = np.sqrt(np.sum((rgb01 - pick) ** 2, axis=-1)) / 1.7320508
        mask = _falloff(dist, max(iso.rgb_tol, 0.01) / 100.0, soft)
    else:
        dh = np.abs(h - ph)
        dh = np.minimum(dh, 1.0 - dh) * 360.0
        achromatic_pick = ps < 0.08
        if achromatic_pick:
            mask = _falloff(np.abs(s - ps), max(iso.sat_tol, 0.01) / 100.0, soft)
            mask = mask * _falloff(np.abs(v - pv),
                                   max(iso.val_tol, 0.01) / 100.0, soft)
        else:
            mask = _falloff(dh, iso.hue_tol, soft)
            mask = mask * np.clip(
                s / max(iso.min_sat / 100.0, 0.02), 0.0, 1.0).astype(np.float32)
            if iso.mode == "hsv":
                mask = mask * _falloff(np.abs(s - ps),
                                       max(iso.sat_tol, 0.01) / 100.0, soft)
                mask = mask * _falloff(np.abs(v - pv),
                                       max(iso.val_tol, 0.01) / 100.0, soft)

    if iso.protect_shadows > 0:
        thr = iso.protect_shadows / 100.0
        mask = mask * np.clip(v / max(thr, 1e-5), 0.0, 1.0).astype(np.float32)
    if iso.protect_highlights > 0:
        thr = iso.protect_highlights / 100.0
        mask = mask * np.clip((1.0 - v) / max(thr, 1e-5), 0.0, 1.0).astype(np.float32)

    if iso.contiguous and iso.seed is not None:
        mask = _apply_contiguous(mask, iso.seed, scale)
    if extra_mask is not None:
        mask = mask * extra_mask

    if iso.invert:
        mask = 1.0 - mask

    grow = iso.grow * scale
    feather = iso.feather * scale
    if abs(grow) >= 0.5 or feather >= 0.2:
        img = Image.fromarray(np.clip(mask * 255.0, 0, 255).astype(np.uint8), "L")
        step = int(round(abs(grow)))
        if step >= 1:
            step = min(step, 12)
            size = 2 * step + 1
            img = img.filter(ImageFilter.MaxFilter(size) if grow > 0
                             else ImageFilter.MinFilter(size))
        if feather >= 0.2:
            img = img.filter(ImageFilter.GaussianBlur(min(feather, 40.0)))
        mask = np.asarray(img, dtype=np.float32) / 255.0

    return np.clip(mask, 0.0, 1.0)


def _apply_contiguous(mask: np.ndarray, seed_full: tuple, scale: float) -> np.ndarray:
    """Restrict `mask` to the blob of selected pixels touching the clicked pixel."""
    hh, ww = mask.shape
    seed_w = max(int(seed_full[2]), 1)
    seed_h = max(int(seed_full[3]), 1)
    sx = int(round(seed_full[0] * (ww / seed_w)))
    sy = int(round(seed_full[1] * (hh / seed_h)))
    sx = max(0, min(ww - 1, sx))
    sy = max(0, min(hh - 1, sy))

    binary = mask > 0.25
    if not binary[sy, sx]:
        return np.zeros_like(mask)

    factor = max(1, int(np.ceil(max(hh, ww) / CONTIG_MAX)))
    if factor > 1:
        sw = max(1, ww // factor)
        sh = max(1, hh // factor)
        small = np.asarray(
            Image.fromarray(binary.astype(np.uint8) * 255, "L")
            .resize((sw, sh), Image.BOX), dtype=np.uint8) > 0
        ssy = min(sh - 1, sy // factor)
        ssx = min(sw - 1, sx // factor)
        small[ssy, ssx] = True
        blob = _flood(small, ssy, ssx)
        blob_big = np.asarray(
            Image.fromarray(blob.astype(np.uint8) * 255, "L")
            .resize((ww, hh), Image.NEAREST), dtype=np.uint8) > 127
    else:
        blob_big = _flood(binary, sy, sx)
    return mask * blob_big.astype(np.float32)


def apply_recolor(rgba: np.ndarray, mask: np.ndarray, rec: Recolor,
                  pick_hsv: tuple) -> np.ndarray:
    """Blend the recolour into `rgba` (uint8 HxWx4) through `mask`."""
    weight = mask * (max(0.0, min(100.0, rec.strength)) / 100.0)
    sel = weight > 0.002
    if not sel.any():
        return rgba

    # Only the selected pixels are converted / recoloured / written back
    # (an isolated colour is usually a small part of the texture).
    full_rgba = rgba
    weight = weight[sel].astype(np.float32)
    rgb01 = rgba[..., :3][sel].astype(np.float32) / 255.0
    hsv = rgb_to_hsv_np(rgb01)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]

    if rec.mode == "replace":
        th, ts, tv = colorsys.rgb_to_hsv(*(c / 255.0 for c in rec.target_rgb))
        _, ps, pv = pick_hsv
        nh = np.full_like(h, th, dtype=np.float32)
        if rec.full_hs:
            # complete hue + saturation change: no trace of the original colour's
            # hue or saturation; only the light/dark shading of the pixel is kept
            ns = np.full_like(s, ts, dtype=np.float32)
            nv = np.clip(v + (tv - pv), 0.0, 1.0)
        elif rec.preserve_shading:
            ns = np.clip(s + (ts - ps), 0.0, 1.0)
            nv = np.clip(v + (tv - pv), 0.0, 1.0)
        else:
            ns = np.full_like(s, ts, dtype=np.float32)
            nv = np.full_like(v, tv, dtype=np.float32)
    else:
        nh = h + np.float32(rec.hue_shift / 360.0)
        ns = np.clip(s * np.float32(rec.saturation / 100.0), 0.0, 1.0)
        nv = np.clip(v, 0.0, 1.0)

    if rec.mode == "replace":
        if abs(rec.saturation - 100.0) > 0.01:
            ns = np.clip(ns * np.float32(rec.saturation / 100.0), 0.0, 1.0)
        if abs(rec.hue_shift) > 0.01:
            nh = nh + np.float32(rec.hue_shift / 360.0)
    if abs(rec.brightness) > 0.01:
        nv = np.clip(nv + np.float32(rec.brightness / 100.0), 0.0, 1.0)
    if abs(rec.contrast) > 0.01:
        k = np.float32(1.0 + rec.contrast / 100.0)
        nv = np.clip((nv - 0.5) * k + 0.5, 0.0, 1.0)

    dh = ((nh - h + 0.5) % 1.0) - 0.5
    out_hsv = np.stack([
        (h + dh * weight) % 1.0,
        s + (ns - s) * weight,
        v + (nv - v) * weight,
    ], axis=-1)

    out = full_rgba.copy()
    out[..., :3][sel] = np.clip(hsv_to_rgb_np(out_hsv) * 255.0 + 0.5,
                                0, 255).astype(np.uint8)
    return out


# ============================================================================
# livery builder — fonts
# ============================================================================
FONT_EXTS = (".ttf", ".otf", ".ttc")
FAVOURITE_FONTS = ("impact.ttf", "arialbd.ttf", "ariblk.ttf", "arial.ttf")

_FONT_LIST: list | None = None
_FONT_CACHE: dict = {}


def font_dirs() -> list[str]:
    out = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        out.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
    return [d for d in out if os.path.isdir(d)]


def list_system_fonts() -> list:
    """(label, path) for every usable font on this machine, cached."""
    global _FONT_LIST
    if _FONT_LIST is not None:
        return _FONT_LIST
    found: dict[str, str] = {}
    for d in font_dirs():
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name.lower())
        except OSError:
            continue
        for ent in entries:
            if not ent.is_file() or not ent.name.lower().endswith(FONT_EXTS):
                continue
            try:
                fnt = ImageFont.truetype(ent.path, 16)
                family, style = fnt.getname()
            except Exception:
                continue
            family = (family or os.path.splitext(ent.name)[0]).strip()
            style = (style or "").strip()
            label = family if style.lower() in ("", "regular") else f"{family} {style}"
            found.setdefault(label, ent.path)
    _FONT_LIST = sorted(found.items(), key=lambda kv: kv[0].lower())
    return _FONT_LIST


def default_font_path() -> str:
    """Impact if this machine has it — the classic livery face — else Arial."""
    for d in font_dirs():
        for name in FAVOURITE_FONTS:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    fonts = list_system_fonts()
    return fonts[0][1] if fonts else ""


def load_font(path: str, px: int):
    """A truetype font at `px`, falling back to something that exists."""
    px = max(4, min(DECAL_MAX_PX, int(px)))
    key = (path or "", px)
    hit = _FONT_CACHE.get(key)
    if hit is not None:
        return hit
    for cand in (path, default_font_path()):
        if not cand:
            continue
        try:
            fnt = ImageFont.truetype(cand, px)
            _FONT_CACHE[key] = fnt
            return fnt
        except Exception:
            continue
    fnt = ImageFont.load_default()
    _FONT_CACHE[key] = fnt
    return fnt


_SUPPORT_CACHE: dict = {}


def font_supports(path: str, text: str) -> bool:
    """True when the font really draws every letter of `text`: none of them
    comes out empty or as the font's "missing letter" box (Wingdings and
    other symbol fonts, or a font without these letters, fail)."""
    if not path:
        return False
    try:
        fnt = ImageFont.truetype(path, 36)
    except Exception:
        return False

    def glyph(ch):
        key = (path, ch)
        hit = _SUPPORT_CACHE.get(key)
        if hit is None:
            im = Image.new("L", (72, 72), 0)
            ImageDraw.Draw(im).text((12, 12), ch, font=fnt, fill=255)
            hit = np.asarray(im).tobytes()
            _SUPPORT_CACHE[key] = hit
        return hit

    missing = glyph("")            # a private-use letter no font has
    blank = bytes(72 * 72)
    for ch in set(text):
        if ch.isspace():
            continue
        g = glyph(ch)
        if g == missing or g == blank:
            return False
    return True


def _advance(font, ch: str) -> float:
    try:
        return float(font.getlength(ch))
    except AttributeError:          # very old Pillow
        return float(font.getsize(ch)[0])


# ============================================================================
# livery builder — pattern artwork
# ============================================================================
PATTERN_SS = 3                 # supersampling, for clean edges on the masks
DECAL_MAX_PX = 5000           # safety cap on one element's pixel size

PATTERNS = (
    ("cannabis", "weed leaf"),
    ("cannabis_fan", "weed leaf, 9-leaflet fan"),
    ("cannabis_five", "weed leaf, 5-leaflet"),
    ("cannabis_trio", "weed leaf trio"),
    ("leaf_simple", "leaf with veins"),
    ("maple", "maple leaf"),
    ("buds", "buds"),
    ("flames", "flames"),
    ("fireball", "fire"),
    ("smoke", "smoke"),
    ("flower", "flower"),
    ("aster", "flower, many petals"),
    ("mushroom", "mushroom"),
    ("pills", "pills"),
    ("skull", "skull"),
    ("star", "star"),
    ("lightning", "lightning"),
    ("splatter", "paint splatter"),
    ("tribal", "tribal swoosh"),
    ("heart", "heart"),
    ("checker", "checker block"),
    ("camo", "camo blobs"),
    ("stripes", "stripes"),
)
PATTERN_BLUR = {"smoke": 0.030}          # post-blur, as a fraction of the box


def _P(S: float, pts) -> list:
    return [(x * S, y * S) for x, y in pts]


def _circle(d, S, cx, cy, r, fill=255):
    d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=fill)


def _bez(p0, p1, p2, n=16) -> list:
    out = []
    for i in range(n + 1):
        t = i / float(n)
        u = 1.0 - t
        out.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return out


def _ell_poly(cx, cy, rx, ry, ang=0.0, n=30) -> list:
    a = math.radians(ang)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(n):
        t = 2.0 * math.pi * i / n
        px, py = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + px * ca - py * sa, cy + px * sa + py * ca))
    return pts


def _blob(cx, cy, r, rng, wobble=0.35, n=16) -> list:
    pts = []
    for i in range(n):
        t = 2.0 * math.pi * i / n
        rr = r * (1.0 + rng.uniform(-wobble, wobble))
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    return pts


def _tongue(base_x, base_y, half_w, tip_x, tip_y, curl=0.5, n=16) -> list:
    """A flame lick: two curves from a base to a tip."""
    left = _bez((base_x - half_w, base_y),
                (base_x - half_w * 0.5 + (tip_x - base_x) * curl * 0.35,
                 base_y + (tip_y - base_y) * 0.55), (tip_x, tip_y), n)
    right = _bez((base_x + half_w, base_y),
                 (base_x + half_w * 1.1 + (tip_x - base_x) * curl,
                  base_y + (tip_y - base_y) * 0.30), (tip_x, tip_y), n)
    return left + list(reversed(right))


def _leaflet(cx, cy, ang, length, slim=0.105, teeth=13) -> list:
    """A serrated cannabis leaflet pointing `ang` degrees off straight up."""
    a = math.radians(ang)
    ux, uy = math.sin(a), -math.cos(a)        # along the leaflet
    px, py = math.cos(a), math.sin(a)         # across it
    maxw = length * slim
    right, left = [], []
    for i in range(teeth + 1):
        t = i / float(teeth)
        env = math.sin(math.pi * (t ** 0.72)) ** 0.8
        spike = 1.0 if i % 2 == 0 else 0.55
        w = maxw * env * spike
        dd = length * t
        bx, by = cx + ux * dd, cy + uy * dd
        right.append((bx + px * w, by + py * w))
        left.append((bx - px * w, by - py * w))
    tip = (cx + ux * length, cy + uy * length)
    return right + [tip] + list(reversed(left))


def _pat_cannabis(d, a, S, rng):
    bx, by = 0.5, 0.88
    for ang, length in ((0.0, 0.80), (31.0, 0.70), (-31.0, 0.70),
                        (61.0, 0.56), (-61.0, 0.56), (89.0, 0.39), (-89.0, 0.39)):
        d.polygon(_P(S, _leaflet(bx, by, ang, length)), fill=255)
    d.polygon(_P(S, [(bx - 0.016, by), (bx + 0.016, by),
                     (bx + 0.012, 1.0), (bx - 0.012, 1.0)]), fill=255)


def _pat_buds(d, a, S, rng):
    rows = ((0.86, 0.092, (0.39, 0.50, 0.61)),
            (0.73, 0.092, (0.39, 0.52, 0.63)),
            (0.61, 0.088, (0.41, 0.55)),
            (0.50, 0.080, (0.44, 0.57)),
            (0.39, 0.070, (0.45, 0.56)),
            (0.29, 0.060, (0.47, 0.55)),
            (0.19, 0.052, (0.50,)),
            (0.11, 0.042, (0.50,)))
    for cy, r, xs in rows:
        for cx in xs:
            d.polygon(_P(S, _ell_poly(cx, cy, r, r * 1.18, rng.uniform(-18, 18))),
                      fill=255)
    for cy, ang, length in ((0.90, -76, 0.34), (0.90, 76, 0.34),
                            (0.76, -62, 0.30), (0.76, 62, 0.30),
                            (0.56, -56, 0.24), (0.56, 56, 0.24)):
        d.polygon(_P(S, _leaflet(0.5, cy, ang, length, slim=0.14, teeth=7)),
                  fill=255)
    for cx, cy, ang in ((0.40, 0.70, -38), (0.61, 0.62, 34), (0.44, 0.44, -26),
                        (0.57, 0.36, 22), (0.50, 0.22, 0)):
        a.polygon(_P(S, _ell_poly(cx, cy, 0.011, 0.075, ang)), fill=255)


def _pat_flames(d, a, S, rng):
    d.polygon(_P(S, [(0.0, 1.0), (1.0, 1.0), (1.0, 0.70), (0.55, 0.78),
                     (0.25, 0.72), (0.0, 0.80)]), fill=255)
    for bx, hw, tx, ty in ((0.16, 0.14, 0.34, 0.16), (0.44, 0.12, 0.60, 0.34),
                           (0.70, 0.11, 0.88, 0.12), (0.90, 0.08, 1.02, 0.44)):
        d.polygon(_P(S, _tongue(bx, 0.86, hw, tx, ty, curl=0.55)), fill=255)
    for bx, hw, tx, ty in ((0.20, 0.07, 0.33, 0.37), (0.49, 0.06, 0.61, 0.52),
                           (0.73, 0.055, 0.86, 0.34)):
        a.polygon(_P(S, _tongue(bx, 0.90, hw, tx, ty, curl=0.5)), fill=255)


def _pat_fireball(d, a, S, rng):
    d.polygon(_P(S, _ell_poly(0.5, 0.70, 0.36, 0.30)), fill=255)
    for bx, hw, tx, ty in ((0.22, 0.13, 0.17, 0.26), (0.40, 0.15, 0.37, 0.05),
                           (0.62, 0.15, 0.68, 0.10), (0.80, 0.12, 0.86, 0.30)):
        d.polygon(_P(S, _tongue(bx, 0.86, hw, tx, ty, curl=0.25)), fill=255)
    a.polygon(_P(S, _ell_poly(0.5, 0.74, 0.20, 0.17)), fill=255)
    for bx, hw, tx, ty in ((0.36, 0.08, 0.34, 0.34), (0.56, 0.08, 0.62, 0.30),
                           (0.47, 0.07, 0.49, 0.22)):
        a.polygon(_P(S, _tongue(bx, 0.88, hw, tx, ty, curl=0.2)), fill=255)


def _pat_smoke(d, a, S, rng):
    for cx, cy, r in ((0.32, 0.62, 0.20), (0.52, 0.52, 0.26), (0.72, 0.62, 0.19),
                      (0.44, 0.74, 0.21), (0.62, 0.76, 0.17), (0.50, 0.34, 0.15),
                      (0.36, 0.44, 0.13), (0.66, 0.42, 0.12)):
        _circle(d, S, cx, cy, r)


def _pat_flower(d, a, S, rng):
    for i in range(6):
        ang = i * 60.0
        cx = 0.5 + 0.26 * math.sin(math.radians(ang))
        cy = 0.5 - 0.26 * math.cos(math.radians(ang))
        d.polygon(_P(S, _ell_poly(cx, cy, 0.13, 0.22, ang)), fill=255)
    a.polygon(_P(S, _ell_poly(0.5, 0.5, 0.15, 0.15)), fill=255)


def _pat_aster(d, a, S, rng):
    for i in range(16):
        ang = i * 22.5
        cx = 0.5 + 0.28 * math.sin(math.radians(ang))
        cy = 0.5 - 0.28 * math.cos(math.radians(ang))
        d.polygon(_P(S, _ell_poly(cx, cy, 0.055, 0.20, ang)), fill=255)
    a.polygon(_P(S, _ell_poly(0.5, 0.5, 0.11, 0.11)), fill=255)


def _pat_mushroom(d, a, S, rng):
    d.polygon(_P(S, [(0.30, 0.92), (0.34, 0.52), (0.66, 0.52), (0.70, 0.92),
                     (0.60, 0.97), (0.40, 0.97)]), fill=255)
    cap = _ell_poly(0.5, 0.52, 0.46, 0.34)
    d.polygon(_P(S, [(x, min(y, 0.52)) for x, y in cap] + [(0.96, 0.52), (0.04, 0.52)]),
              fill=255)
    for cx, cy, r in ((0.32, 0.38, 0.075), (0.56, 0.28, 0.065), (0.72, 0.42, 0.055),
                      (0.45, 0.46, 0.045)):
        _circle(a, S, cx, cy, r)


def _pat_pills(d, a, S, rng):
    ang = math.radians(-32.0)
    ux, uy = math.cos(ang), math.sin(ang)
    cx, cy, half, r = 0.37, 0.40, 0.21, 0.115
    e0 = (cx - ux * half, cy - uy * half)
    e1 = (cx + ux * half, cy + uy * half)
    nx, ny = -uy * r, ux * r
    d.polygon(_P(S, [(e0[0] + nx, e0[1] + ny), (e1[0] + nx, e1[1] + ny),
                     (e1[0] - nx, e1[1] - ny), (e0[0] - nx, e0[1] - ny)]), fill=255)
    _circle(d, S, e0[0], e0[1], r)
    _circle(d, S, e1[0], e1[1], r)
    a.polygon(_P(S, [(cx + nx, cy + ny), (e1[0] + nx, e1[1] + ny),
                     (e1[0] - nx, e1[1] - ny), (cx - nx, cy - ny)]), fill=255)
    _circle(a, S, e1[0], e1[1], r)
    _circle(d, S, 0.70, 0.76, 0.21)
    a.polygon(_P(S, [(0.70 - 0.19, 0.745), (0.70 + 0.19, 0.745),
                     (0.70 + 0.19, 0.775), (0.70 - 0.19, 0.775)]), fill=255)


def _pat_skull(d, a, S, rng):
    d.polygon(_P(S, _ell_poly(0.5, 0.42, 0.34, 0.36)), fill=255)
    d.polygon(_P(S, [(0.28, 0.62), (0.72, 0.62), (0.66, 0.92), (0.34, 0.92)]), fill=255)
    d.polygon(_P(S, _ell_poly(0.5, 0.90, 0.16, 0.07)), fill=255)
    d.polygon(_P(S, _ell_poly(0.345, 0.44, 0.115, 0.135, -12)), fill=0)
    d.polygon(_P(S, _ell_poly(0.655, 0.44, 0.115, 0.135, 12)), fill=0)
    d.polygon(_P(S, [(0.5, 0.52), (0.565, 0.645), (0.435, 0.645)]), fill=0)
    for x in (0.40, 0.50, 0.60):
        d.polygon(_P(S, [(x - 0.012, 0.74), (x + 0.012, 0.74),
                         (x + 0.012, 0.93), (x - 0.012, 0.93)]), fill=0)
    d.polygon(_P(S, [(0.30, 0.755), (0.70, 0.755), (0.70, 0.785), (0.30, 0.785)]),
              fill=0)


def _pat_star(d, a, S, rng, points=5):
    pts = []
    for i in range(points * 2):
        r = 0.48 if i % 2 == 0 else 0.20
        t = math.pi * i / points - math.pi / 2.0
        pts.append((0.5 + r * math.cos(t), 0.5 + r * math.sin(t)))
    d.polygon(_P(S, pts), fill=255)


def _pat_lightning(d, a, S, rng):
    d.polygon(_P(S, [(0.56, 0.02), (0.22, 0.56), (0.45, 0.56), (0.34, 0.98),
                     (0.80, 0.42), (0.54, 0.42), (0.74, 0.02)]), fill=255)


def _pat_splatter(d, a, S, rng):
    d.polygon(_P(S, _blob(0.48, 0.52, 0.30, rng, 0.30, 22)), fill=255)
    for _ in range(7):
        cx = rng.uniform(0.08, 0.92)
        cy = rng.uniform(0.08, 0.92)
        d.polygon(_P(S, _blob(cx, cy, rng.uniform(0.03, 0.10), rng, 0.45, 12)),
                  fill=255)
    for _ in range(10):
        cx = rng.uniform(0.04, 0.96)
        cy = rng.uniform(0.04, 0.96)
        _circle(d, S, cx, cy, rng.uniform(0.008, 0.025))


def _pat_tribal(d, a, S, rng):
    d.polygon(_P(S, _tongue(0.14, 0.88, 0.09, 0.86, 0.14, curl=0.9, n=22)), fill=255)
    d.polygon(_P(S, _tongue(0.30, 0.94, 0.06, 0.60, 0.30, curl=0.7, n=22)), fill=255)
    a.polygon(_P(S, _tongue(0.52, 0.92, 0.045, 0.92, 0.50, curl=0.8, n=22)), fill=255)


def _pat_heart(d, a, S, rng):
    _circle(d, S, 0.32, 0.34, 0.22)
    _circle(d, S, 0.68, 0.34, 0.22)
    d.polygon(_P(S, [(0.105, 0.40), (0.895, 0.40), (0.5, 0.95)]), fill=255)


def _pat_checker(d, a, S, rng, n=4):
    step = 1.0 / n
    for r in range(n):
        for c in range(n):
            tgt = d if (r + c) % 2 == 0 else a
            tgt.polygon(_P(S, [(c * step, r * step), ((c + 1) * step, r * step),
                               ((c + 1) * step, (r + 1) * step),
                               (c * step, (r + 1) * step)]), fill=255)


def _pat_camo(d, a, S, rng):
    for cx, cy in ((0.24, 0.26), (0.72, 0.20), (0.30, 0.74), (0.78, 0.68)):
        d.polygon(_P(S, _blob(cx + rng.uniform(-0.05, 0.05),
                              cy + rng.uniform(-0.05, 0.05),
                              rng.uniform(0.14, 0.19), rng, 0.26, 24)), fill=255)
    for cx, cy in ((0.52, 0.48), (0.12, 0.54), (0.88, 0.44)):
        a.polygon(_P(S, _blob(cx + rng.uniform(-0.04, 0.04),
                              cy + rng.uniform(-0.04, 0.04),
                              rng.uniform(0.09, 0.14), rng, 0.28, 22)), fill=255)


def _pat_stripes(d, a, S, rng):
    for x0, x1 in ((0.20, 0.36), (0.44, 0.60)):
        d.polygon(_P(S, [(x0, -0.05), (x1, -0.05), (x1, 1.05), (x0, 1.05)]), fill=255)
    a.polygon(_P(S, [(0.66, -0.05), (0.72, -0.05), (0.72, 1.05), (0.66, 1.05)]),
              fill=255)


def _pat_cannabis_fan(d, a, S, rng):
    """Wide 9-leaflet fan leaf."""
    bx, by = 0.5, 0.90
    for ang, length in ((0.0, 0.84), (23.0, 0.76), (-23.0, 0.76),
                        (46.0, 0.64), (-46.0, 0.64), (68.0, 0.50), (-68.0, 0.50),
                        (87.0, 0.34), (-87.0, 0.34)):
        d.polygon(_P(S, _leaflet(bx, by, ang, length, slim=0.085, teeth=11)), fill=255)
    d.polygon(_P(S, [(bx - 0.014, by), (bx + 0.014, by),
                     (bx + 0.010, 1.0), (bx - 0.010, 1.0)]), fill=255)


def _pat_cannabis_five(d, a, S, rng):
    """Fat 5-leaflet leaf with a long stem."""
    bx, by = 0.5, 0.80
    for ang, length in ((0.0, 0.76), (36.0, 0.64), (-36.0, 0.64),
                        (74.0, 0.42), (-74.0, 0.42)):
        d.polygon(_P(S, _leaflet(bx, by, ang, length, slim=0.14, teeth=9)), fill=255)
    d.polygon(_P(S, [(bx - 0.018, by), (bx + 0.018, by),
                     (bx + 0.012, 1.0), (bx - 0.012, 1.0)]), fill=255)


def _pat_cannabis_trio(d, a, S, rng):
    """Three small 7-leaflet leaves in a cluster."""
    for bx, by, k in ((0.5, 0.52, 0.55), (0.24, 0.90, 0.46), (0.76, 0.90, 0.46)):
        for ang, length in ((0.0, 0.80), (31.0, 0.70), (-31.0, 0.70),
                            (61.0, 0.56), (-61.0, 0.56), (89.0, 0.39), (-89.0, 0.39)):
            d.polygon(_P(S, _leaflet(bx, by, ang, length * k, teeth=11)), fill=255)


def _pat_leaf_simple(d, a, S, rng):
    """One serrated leaf with a centre vein (accent colour)."""
    d.polygon(_P(S, _leaflet(0.5, 0.96, 0.0, 0.94, slim=0.30, teeth=19)), fill=255)
    a.line(_P(S, [(0.5, 0.96), (0.5, 0.12)]), fill=255, width=max(1, int(0.016 * S)))
    for i in range(1, 6):
        y = 0.96 - i * 0.14
        a.line(_P(S, [(0.5, y), (0.5 - 0.15, y - 0.09)]), fill=255, width=max(1, int(0.010 * S)))
        a.line(_P(S, [(0.5, y), (0.5 + 0.15, y - 0.09)]), fill=255, width=max(1, int(0.010 * S)))


def _pat_maple(d, a, S, rng):
    """Maple-style 5-lobe leaf."""
    cx, cy = 0.5, 0.54
    angs = (-150, -110, -85, -60, -30, 0, 30, 60, 85, 110, 150)
    rads = (0.18, 0.30, 0.17, 0.40, 0.19, 0.48, 0.19, 0.40, 0.17, 0.30, 0.18)
    pts = [(cx + r * math.sin(math.radians(t)), cy - r * math.cos(math.radians(t)))
           for t, r in zip(angs, rads)]
    d.polygon(_P(S, pts), fill=255)
    d.polygon(_P(S, [(cx - 0.015, cy), (cx + 0.015, cy), (cx + 0.01, 1.0), (cx - 0.01, 1.0)]),
              fill=255)


# every leaf pattern: the random-colour GENERATE starts with one of these
LEAF_PATTERNS = ("cannabis", "cannabis_fan", "cannabis_five", "cannabis_trio",
                 "leaf_simple", "maple")

_PATTERN_FUNCS = {
    "cannabis_fan": _pat_cannabis_fan, "cannabis_five": _pat_cannabis_five,
    "cannabis_trio": _pat_cannabis_trio, "leaf_simple": _pat_leaf_simple,
    "maple": _pat_maple,
    "cannabis": _pat_cannabis, "buds": _pat_buds, "flames": _pat_flames,
    "fireball": _pat_fireball, "smoke": _pat_smoke, "flower": _pat_flower,
    "aster": _pat_aster, "mushroom": _pat_mushroom, "pills": _pat_pills,
    "skull": _pat_skull, "star": _pat_star, "lightning": _pat_lightning,
    "splatter": _pat_splatter, "tribal": _pat_tribal, "heart": _pat_heart,
    "checker": _pat_checker, "camo": _pat_camo, "stripes": _pat_stripes,
}


def pattern_masks(name: str, size: int, seed: int = 1):
    """(main mask, accent mask or None) for a pattern, size x size, mode L."""
    size = max(8, min(DECAL_MAX_PX, int(size)))
    ss = PATTERN_SS
    while size * ss > 4096 and ss > 1:
        ss -= 1
    S = size * ss
    main = Image.new("L", (S, S), 0)
    acc = Image.new("L", (S, S), 0)
    fn = _PATTERN_FUNCS.get(name, _pat_star)
    fn(ImageDraw.Draw(main), ImageDraw.Draw(acc), S, random.Random(seed or 1))
    blur = PATTERN_BLUR.get(name)
    if blur:
        main = main.filter(ImageFilter.GaussianBlur(max(1.0, S * blur)))
    if ss > 1:
        main = main.resize((size, size), Image.LANCZOS)
        acc = acc.resize((size, size), Image.LANCZOS)
    return main, (acc if acc.getbbox() else None)


# ============================================================================
# livery builder — decals
# ============================================================================
@dataclass
class Decal:
    """One text, pattern, or sticker PNG element placed on a texture."""
    kind: str = "text"                   # text | pattern | sticker
    sticker_path: str = ""
    name: str = "Text 1"
    enabled: bool = True
    x: float = 0.5                       # 0..1 of the texture width
    y: float = 0.5                       # 0..1 of the texture height
    size: float = 0.20                   # of the texture's shortest side
    rotation: float = 0.0                # degrees, clockwise
    opacity: float = 100.0
    color: tuple = (255, 255, 255)
    color2: tuple = (255, 120, 0)
    gradient: bool = False               # colour -> colour 2, top to bottom
    # text
    text: str = "TEXT"
    font_path: str = ""
    font_label: str = ""
    spacing: float = 0.0                 # letter spacing, % of size
    outline: float = 0.0                 # outline width, % of size
    outline_color: tuple = (0, 0, 0)
    # pattern
    pattern: str = "cannabis"
    tile: bool = False
    tile_count: int = 5
    jitter: float = 35.0                 # % of the tile step (position scatter)
    rand_rot: float = 45.0               # +/- degrees random rotation per tile
    rand_scale: float = 25.0             # +/- % random scale per tile
    rand_flip: bool = True               # randomly mirror tiles horizontally
    gap: float = 0.0                     # % extra spacing between tiles (negative = overlap)
    seed: int = 1

    def clone(self, new_name: str | None = None) -> "Decal":
        out = copy.deepcopy(self)
        if new_name:
            out.name = new_name
        return out

    @property
    def summary(self) -> str:
        mark = "ON " if self.enabled else "off"
        if self.kind == "text":
            body = f'"{self.text[:14]}"'
        elif self.kind == "sticker":
            s_name = os.path.basename(self.sticker_path) if self.sticker_path else "sticker.png"
            body = f"[{s_name[:14]}]"
            if self.tile:
                body += f" x{self.tile_count}"
        else:
            body = dict(PATTERNS).get(self.pattern, self.pattern)
            if self.tile:
                body += f" x{self.tile_count}"
        return f"[{mark}] {self.name[:14]:<14} {body}"


def _colorize(mask: Image.Image, c1, c2=None, metallic: bool = False,
              seed: int = 1) -> Image.Image:
    """An RGBA image of `mask` in c1, or a vertical c1 -> c2 gradient."""
    w, h = mask.size
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    if c2 is None:
        base = np.zeros((h, w, 3), dtype=np.float32)
        base[..., 0], base[..., 1], base[..., 2] = float(c1[0]), float(c1[1]), float(c1[2])
    else:
        t = np.linspace(0.0, 1.0, max(1, h), dtype=np.float32)[:, None]
        base = np.zeros((h, w, 3), dtype=np.float32)
        for i in range(3):
            base[..., i] = c1[i] * (1.0 - t) + c2[i] * t

    if metallic:
        rng = np.random.default_rng(seed * 9973 + 17)
        flake = rng.normal(1.0, 0.14, size=(h, w, 1)).astype(np.float32)
        sparkle = (rng.random((h, w, 1)) > 0.94).astype(np.float32) * 55.0
        base = base * flake + sparkle

    arr[..., :3] = np.clip(base + 0.5, 0, 255).astype(np.uint8)
    arr[..., 3] = np.asarray(mask, dtype=np.uint8)
    return Image.fromarray(arr, "RGBA")


def _apply_weathering(img: Image.Image, seed: int = 1) -> Image.Image:
    """Break up solid edges and surface with organic paint wear/scratches."""
    w, h = img.size
    if w < 4 or h < 4:
        return img
    rng = np.random.default_rng(seed * 3571 + 29)
    coarse_w, coarse_h = max(2, w // 12), max(2, h // 12)
    med_w, med_h = max(2, w // 4), max(2, h // 4)
    n1 = np.asarray(
        Image.fromarray((rng.random((coarse_h, coarse_w)) * 255).astype(np.uint8), "L")
        .resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0
    n2 = np.asarray(
        Image.fromarray((rng.random((med_h, med_w)) * 255).astype(np.uint8), "L")
        .resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0
    wear = np.clip((n1 * 0.65 + n2 * 0.35 - 0.22) / 0.45, 0.15, 1.0)
    arr = np.asarray(img, dtype=np.uint8).copy()
    arr[..., 3] = np.clip(arr[..., 3].astype(np.float32) * wear, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def _fade(img: Image.Image, factor: float) -> Image.Image:
    if factor >= 0.999:
        return img
    arr = np.asarray(img, dtype=np.uint8).copy()
    arr[..., 3] = np.clip(arr[..., 3].astype(np.float32) * max(0.0, factor),
                          0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def render_text_element(dec: Decal, px: int) -> Image.Image | None:
    """The decal's text as a cropped RGBA image."""
    text = (dec.text or "").strip()
    if not text:
        return None
    px = max(6, min(DECAL_MAX_PX, int(px)))
    font = load_font(dec.font_path, px)
    spacing = dec.spacing / 100.0 * px
    stroke = int(round(max(0.0, dec.outline) / 100.0 * px))
    adv = [_advance(font, ch) for ch in text]
    try:
        asc, desc = font.getmetrics()
    except Exception:
        asc, desc = px, int(px * 0.25)
    pad = stroke + max(4, int(px * 0.25))
    w = int(sum(adv) + spacing * max(0, len(text) - 1)) + 2 * pad
    h = asc + desc + 2 * pad
    if w < 2 or h < 2 or w * h > 64 * 1024 * 1024:
        return None

    fill_mask = Image.new("L", (w, h), 0)
    fd = ImageDraw.Draw(fill_mask)
    edge_mask = Image.new("L", (w, h), 0) if stroke else None
    ed = ImageDraw.Draw(edge_mask) if stroke else None
    x = float(pad)
    y = float(pad + asc)
    for i, ch in enumerate(text):
        if ed is not None:
            ed.text((x, y), ch, font=font, fill=255, anchor="ls",
                    stroke_width=stroke, stroke_fill=255)
        fd.text((x, y), ch, font=font, fill=255, anchor="ls")
        x += adv[i] + spacing

    top = _colorize(fill_mask, dec.color, dec.color2 if dec.gradient else None,
                    metallic=False, seed=dec.seed)
    if edge_mask is not None:
        ring = ImageChops.subtract(edge_mask, fill_mask)
        img = Image.alpha_composite(
            _colorize(ring, dec.outline_color, metallic=False, seed=dec.seed + 1),
            top)
    else:
        img = top
    box = img.getbbox()
    return img.crop(box) if box else None


def render_pattern_element(dec: Decal, px: int, seed_override: int | None = None) -> Image.Image | None:
    px = max(8, min(DECAL_MAX_PX, int(px)))
    s_val = dec.seed if seed_override is None else seed_override
    main, acc = pattern_masks(dec.pattern, px, s_val)
    img = _colorize(main, dec.color, dec.color2 if dec.gradient else None,
                    metallic=False, seed=s_val)
    if acc is not None:
        img = Image.alpha_composite(
            img, _colorize(acc, dec.color2, metallic=False, seed=s_val + 3))
    box = img.getbbox()
    return img.crop(box) if box else None


_STICKER_CACHE: dict[str, Image.Image] = {}


def load_sticker_rgba(path: str) -> Image.Image | None:
    """Load a sticker image (PNG/RGBA) from disk with caching."""
    if not path or not os.path.isfile(path):
        return None
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = 0.0
    key = f"{os.path.abspath(path)}::{mtime}"
    hit = _STICKER_CACHE.get(key)
    if hit is not None:
        return hit.copy()
    try:
        with Image.open(path) as im:
            im.load()
            rgba = im.convert("RGBA")
    except Exception:
        return None
    if len(_STICKER_CACHE) > 64:
        _STICKER_CACHE.clear()
    _STICKER_CACHE[key] = rgba.copy()
    return rgba


def text_to_sticker_png(text: str) -> str:
    """Render `text` (white, Impact / default font) into a PNG in the temp folder and
    return its path, so words can be tiled like a sticker.  '' on failure."""
    import tempfile
    try:
        el = render_text_element(Decal(kind="text", text=text, color=(255, 255, 255),
                                       outline=0.0), 220)
        if el is None:
            return ""
        safe = re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_") or "word"
        path = os.path.join(tempfile.gettempdir(), f"acss_tile_{safe}.png")
        el.save(path, "PNG")
        return path
    except Exception:
        traceback.print_exc()
        return ""


def render_sticker_element(dec: Decal, px: int) -> Image.Image | None:
    """Render a custom PNG sticker scaled to `px` with finish/gradient/tint options."""
    base_rgba = load_sticker_rgba(dec.sticker_path)
    if base_rgba is None:
        return None
    box = base_rgba.getbbox()
    if box:
        base_rgba = base_rgba.crop(box)
    w, h = base_rgba.size
    if w < 2 or h < 2:
        return None
    px = max(8, min(DECAL_MAX_PX, int(px)))
    longest = max(w, h)
    scale = px / float(longest)
    nw = max(2, min(DECAL_MAX_PX, int(round(w * scale))))
    nh = max(2, min(DECAL_MAX_PX, int(round(h * scale))))
    img = resize_rgba(base_rgba, (nw, nh), Image.LANCZOS)

    arr = np.asarray(img, dtype=np.uint8).copy()
    # Apply optional gradient/tint or metallic flake if user shifted away from pure white
    if dec.gradient:
        t = np.linspace(0.0, 1.0, max(1, nh), dtype=np.float32)[:, None, None]
        c1 = np.asarray(dec.color[:3], dtype=np.float32)[None, None, :]
        c2 = np.asarray(dec.color2[:3], dtype=np.float32)[None, None, :]
        grad = c1 * (1.0 - t) + c2 * t
        orig_rgb = arr[..., :3].astype(np.float32)
        arr[..., :3] = np.clip(orig_rgb * (grad / 255.0), 0.0, 255.0).astype(np.uint8)
    elif dec.color != (255, 255, 255):
        tint = np.asarray(dec.color[:3], dtype=np.float32)[None, None, :]
        orig_rgb = arr[..., :3].astype(np.float32)
        arr[..., :3] = np.clip(orig_rgb * (tint / 255.0), 0.0, 255.0).astype(np.uint8)

    out = Image.fromarray(arr, "RGBA")
    bbox = out.getbbox()
    return out.crop(bbox) if bbox else None


def render_decal_element(dec: Decal, ref_px: int,
                         seed_override: int | None = None) -> Image.Image | None:
    """One decal as a standalone RGBA image, rotated and faded."""
    px = max(6, int(round(max(0.005, dec.size) * ref_px)))
    if dec.kind == "text":
        el = render_text_element(dec, px)
    elif dec.kind == "sticker":
        el = render_sticker_element(dec, px)
    else:
        el = render_pattern_element(dec, px, seed_override=seed_override)
    if el is None:
        return None
    el = _fade(el, max(0.0, min(100.0, dec.opacity)) / 100.0)
    if abs(dec.rotation) > 0.01:
        el = el.rotate(-dec.rotation, expand=True, resample=Image.BICUBIC)
    return el


def _paste_rgba_wrapped(dst: Image.Image, el: Image.Image, cx: float, cy: float,
                        wrap: bool = False):
    """Alpha-composite `el` centred on (cx, cy), optionally wrapping across UV borders."""
    offsets = [(0, 0)]
    if wrap:
        w, h = dst.width, dst.height
        hw, hh = el.width / 2.0, el.height / 2.0
        xs = [0]
        ys = [0]
        if cx - hw < 0:
            xs.append(w)
        if cx + hw > w:
            xs.append(-w)
        if cy - hh < 0:
            ys.append(h)
        if cy + hh > h:
            ys.append(-h)
        offsets = [(dx, dy) for dx in xs for dy in ys]

    for dx, dy in offsets:
        x0 = int(round(cx + dx - el.width / 2.0))
        y0 = int(round(cy + dy - el.height / 2.0))
        sx0, sy0 = max(0, -x0), max(0, -y0)
        sx1 = min(el.width, dst.width - x0)
        sy1 = min(el.height, dst.height - y0)
        if sx1 <= sx0 or sy1 <= sy0:
            continue
        piece = el if (sx0, sy0, sx1, sy1) == (0, 0, el.width, el.height)             else el.crop((sx0, sy0, sx1, sy1))
        dst.alpha_composite(piece, dest=(x0 + sx0, y0 + sy0))


def _tint_variant(el: Image.Image, rng: random.Random,
                  hue_jitter: float = 0.035, val_jitter: float = 0.12) -> Image.Image:
    """Subtle per-instance color/opacity variation so tiled patterns feel organic."""
    arr = np.asarray(el, dtype=np.uint8).copy()
    rgb = arr[..., :3].astype(np.float32) / 255.0
    hsv = rgb_to_hsv_np(rgb)
    hsv[..., 0] = (hsv[..., 0] + rng.uniform(-hue_jitter, hue_jitter)) % 1.0
    hsv[..., 1] = np.clip(hsv[..., 1] * rng.uniform(0.88, 1.12), 0.0, 1.0)
    hsv[..., 2] = np.clip(hsv[..., 2] * rng.uniform(1.0 - val_jitter, 1.0 + val_jitter), 0.0, 1.0)
    arr[..., :3] = np.clip(hsv_to_rgb_np(hsv) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    alpha_scale = rng.uniform(0.82, 1.0)
    arr[..., 3] = np.clip(arr[..., 3].astype(np.float32) * alpha_scale, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def render_decal_layer(decals, width: int, height: int,
                       progress=None) -> tuple[Image.Image, Image.Image]:
    """Return (painted_layer, solid_sticker_layer) for compositing."""
    painted_layer = Image.new("RGBA", (max(1, width), max(1, height)), (0, 0, 0, 0))
    sticker_layer = Image.new("RGBA", (max(1, width), max(1, height)), (0, 0, 0, 0))

    active = [d for d in decals if d.enabled]
    if not active:
        return painted_layer, sticker_layer

    ref = min(width, height)
    for i, dec in enumerate(active):
        target_layer = sticker_layer if dec.kind == "sticker" else painted_layer

        if dec.kind in ("pattern", "sticker") and dec.tile:
            n = max(1, min(32, int(dec.tile_count)))
            step_x = width / float(n)
            # GAP between tiles: % extra spacing (negative = overlap); the
            # elements keep their size, so a bigger gap means fewer, further apart
            step_x *= max(0.3, 1.0 + float(getattr(dec, "gap", 0.0)) / 100.0)
            step_y = step_x * 0.88
            rows = max(1, int(math.ceil(height / step_y)) + 1)
            cols = max(n, int(math.ceil(width / step_x))) + 1
            rng = random.Random(dec.seed * 7919 + 13)
            jit = max(0.0, min(100.0, dec.jitter)) / 100.0 * step_x
            r_rot = max(0.0, min(180.0, dec.rand_rot))
            r_scl = max(0.0, min(80.0, dec.rand_scale)) / 100.0

            base_px = max(8, int(round(max(0.005, dec.size) * ref)))
            pool_size = 8
            variant_pool = []
            for p_idx in range(pool_size):
                try:
                    if dec.kind == "sticker":
                        v_el = render_sticker_element(dec, base_px)
                    else:
                        v_el = render_pattern_element(
                            dec, base_px, seed_override=dec.seed + p_idx * 37)
                except Exception:
                    traceback.print_exc()
                    v_el = None
                if v_el is not None:
                    v_el = _fade(v_el, max(0.0, min(100.0, dec.opacity)) / 100.0)
                    variant_pool.append(v_el)

            # Per-instance HSV tinting was the slowest part of a bake (a full
            # colour-space round trip for every one of ~1000 stamps), so build
            # a few tinted copies of each variant once and pick from those.
            do_tint = dec.kind != "sticker" and (dec.jitter > 1.0 or r_rot > 1.0)
            if variant_pool and do_tint:
                variant_pool = [_tint_variant(v_el, rng)
                                for v_el in variant_pool for _ in range(3)]

            if variant_pool:
                # Phase 1: draw every random value in the same order as
                # before (cheap), so the result does not depend on threading.
                plan = []
                for r in range(rows):
                    row_offset = 0.5 * step_x if (r % 2 == 1) else 0.0
                    for c in range(cols):
                        base_el = rng.choice(variant_pool)
                        flip = bool(dec.rand_flip and rng.random() < 0.5)
                        sf = (rng.uniform(max(0.25, 1.0 - r_scl), 1.0 + r_scl)
                              if r_scl > 0.005 else None)
                        ang = dec.rotation + (rng.uniform(-r_rot, r_rot) if r_rot > 0.01 else 0.0)
                        cx = (c + 0.5) * step_x + row_offset + (rng.uniform(-jit, jit) if jit else 0.0)
                        cy = (r + 0.5) * step_y + (rng.uniform(-jit, jit) if jit else 0.0)
                        plan.append((base_el, flip, sf, ang, cx, cy))

                def make_inst(job):
                    inst, flip, sf, ang = job[0], job[1], job[2], job[3]
                    if flip:
                        inst = inst.transpose(Image.FLIP_LEFT_RIGHT)
                    if sf is not None:
                        inst = inst.resize((max(2, int(round(inst.width * sf))),
                                            max(2, int(round(inst.height * sf)))),
                                           Image.BILINEAR)
                    if abs(ang) > 0.01:
                        inst = inst.rotate(-ang, expand=True, resample=Image.BILINEAR)
                    return inst

                # Phase 2: resize / rotate every stamp on all cores (PIL
                # releases the GIL), then paste them in order.
                workers = max(1, min(8, os.cpu_count() or 1))
                ex = None
                if workers > 1 and len(plan) > 16:
                    import concurrent.futures as _cf
                    ex = _cf.ThreadPoolExecutor(max_workers=workers)
                try:
                    chunk = 64          # bounds memory: stamps can be 400px+
                    for i0 in range(0, len(plan), chunk):
                        jobs = plan[i0:i0 + chunk]
                        insts = (list(ex.map(make_inst, jobs)) if ex is not None
                                 else [make_inst(j) for j in jobs])
                        for inst, job in zip(insts, jobs):
                            _paste_rgba_wrapped(target_layer, inst, job[4], job[5],
                                                wrap=True)
                finally:
                    if ex is not None:
                        ex.shutdown()
        else:
            try:
                el = render_decal_element(dec, ref)
            except Exception:
                traceback.print_exc()
                el = None
            if el is not None:
                cx, cy = dec.x * width, dec.y * height
                _paste_rgba_wrapped(target_layer, el, cx, cy, wrap=False)

        if progress is not None:
            progress((i + 1) / float(len(active)))
    return painted_layer, sticker_layer


def composite_decal_layer(base: np.ndarray, layers, med_lum=None) -> np.ndarray:
    """Composite decals onto `base` (uint8 HxWx4); imported PNG stickers are solid."""
    if isinstance(layers, Image.Image):
        painted_img, sticker_img = layers, None
    else:
        painted_img, sticker_img = layers

    h, w = base.shape[:2]
    out = base.astype(np.float32)

    base_lum = (out[..., 0] * 0.299 + out[..., 1] * 0.587 + out[..., 2] * 0.114) / 255.0
    if med_lum is None:
        med_lum = float(np.median(base_lum)) if base_lum.size else 0.5
    med_lum = max(0.18, min(0.85, med_lum))
    shade_factor = np.clip(base_lum / med_lum, 0.25, 1.25)[..., None]

    if painted_img is not None:
        if painted_img.size != (w, h):
            painted_img = painted_img.resize((w, h), Image.LANCZOS)
        pa = np.asarray(painted_img, dtype=np.float32)
        alpha_p = pa[..., 3:4] / 255.0
        if np.any(alpha_p > 0.001):
            shaded_rgb = np.clip(pa[..., :3] * shade_factor, 0.0, 255.0)
            out[..., :3] = out[..., :3] * (1.0 - alpha_p) + shaded_rgb * alpha_p

    if sticker_img is not None:
        if sticker_img.size != (w, h):
            sticker_img = sticker_img.resize((w, h), Image.LANCZOS)
        sa = np.asarray(sticker_img, dtype=np.float32)
        alpha_s = sa[..., 3:4] / 255.0
        if np.any(alpha_s > 0.001):
            out[..., :3] = out[..., :3] * (1.0 - alpha_s) + sa[..., :3] * alpha_s

    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


# ============================================================================
# texture document
# ============================================================================
WHITE_END_DEFAULT = (128, 128, 128)   # the color the darkest white part fades to, until one is picked


WHITE_MIN_CHANNEL = 120   # "white" = every shade from this bright up (silver, light grey, white)
WHITE_MAX_SAT = 40        # ... and nearly grey: the largest spread between its colour channels


def white_to_color(px: np.ndarray, end) -> np.ndarray:
    """New colours for white paint pixels `px` (N x 3): a ramp from white (the
    brightest white parts) down to the color `end` (the darkest), by each pixel's own
    brightness, so the shading of the white parts is kept."""
    lum = px.astype(np.float32) @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    lo, hi = np.percentile(lum, [2, 98])
    if hi - lo >= 1.0:
        t = np.clip((lum - lo) / (hi - lo), 0.0, 1.0)
    else:
        t = np.ones_like(lum)               # one flat white: all of it stays white
    e = np.asarray(end, dtype=np.float32)[None, :]
    out = e + (255.0 - e) * t[:, None]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


NEUTRAL_MAX_CHROMA = 70   # a paint pixel whose channels are all within this of each other is black, gray or white


def ramp_neutrals(out: np.ndarray, source: np.ndarray, neutral: np.ndarray, c1, c2) -> np.ndarray:
    """A copy of `out` (RGBA uint8) with every `neutral` pixel (black, gray or white) set on
    the line from c1 (the darkest of them) to c2 (the lightest), by its brightness in
    `source` (the texture before shading), so the shading of those parts is kept."""
    out = out.copy()
    if not neutral.any():
        return out
    lw = np.array([0.299, 0.587, 0.114], dtype=np.float32)
    lum = source[..., :3][neutral].astype(np.float32) @ lw
    lo, hi = np.percentile(lum, [2, 98])
    if hi - lo >= 1.0:
        t = np.clip((lum - lo) / (hi - lo), 0.0, 1.0)
    else:
        t = np.full_like(lum, 0.5)           # one flat shade: halfway between the two colors
    a = np.asarray(c1, dtype=np.float32)[None, :3]
    b = np.asarray(c2, dtype=np.float32)[None, :3]
    px = a + (b - a) * t[:, None]
    out[..., :3][neutral] = np.clip(px + 0.5, 0, 255).astype(np.uint8)
    return out


def shade_regions(full: np.ndarray, regions: list, shades: list):
    """`full` (RGBA uint8) with every paint pixel moved to the shade of the region
    it belongs to.  A pixel belongs to exactly one region: the palette colour it is
    nearest to, so the regions never overlap.  Its own lightness relative to that
    region is kept, so the texture's shading and detail survive.  Pixels at or
    below DARK_SKIP (background) are left alone.  Returns None if nothing to do."""
    rgb = full[..., :3]
    paint = rgb.max(axis=2) > DARK_SKIP
    if not paint.any() or not regions or len(shades) != len(regions):
        return None
    px = rgb[paint].astype(np.float32)                       # N x 3
    best = np.full(len(px), np.inf, dtype=np.float32)
    pick = np.zeros(len(px), dtype=np.int32)
    for i, reg in enumerate(regions):
        d = ((px - np.asarray(reg, dtype=np.float32)) ** 2).sum(axis=1)
        closer = d < best
        best[closer] = d[closer]
        pick[closer] = i
    lum_w = np.asarray([0.299, 0.587, 0.114], dtype=np.float32)
    region_lum = (np.asarray(regions, dtype=np.float32) @ lum_w)[pick]
    ratio = np.clip((px @ lum_w) / np.maximum(region_lum, 8.0), 0.25, 1.5)
    sh = np.asarray(shades, dtype=np.float32)[pick]
    out = full.copy()
    out[..., :3][paint] = np.clip(sh * ratio[:, None] + 0.5, 0, 255).astype(np.uint8)
    return out


def dominant_colours(img: Image.Image, count: int = 2, skip_dark: int = 0) -> list:
    """The `count` most common, visually distinct colours of an RGB image, most
    common first.  This is the ranking behind the colour swatch row: the image is
    quantised, the palette entries are ordered by how many pixels they cover, and
    entries too close to one already kept are dropped.

    skip_dark: pixels whose brightest channel is at or below this are left out
    of the count (background and unpainted black)."""
    if skip_dark > 0:
        rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)
        kept = rgb[rgb.max(axis=2) > skip_dark]
        if kept.size == 0:
            return []
        img = Image.fromarray(kept.reshape(-1, 1, 3), "RGB")
    try:
        quant = img.quantize(colors=min(256, max(16, count * 8)))
    except Exception:
        return []
    pal = quant.getpalette() or []
    counts = sorted(quant.getcolors() or [], key=lambda c: -c[0])

    candidates = []
    for n, idx in counts:
        base = idx * 3
        if base + 2 < len(pal):
            candidates.append((n, (pal[base], pal[base + 1], pal[base + 2])))
    if not candidates:
        return []

    def far_enough(rgb, kept, min_rgb, min_hue):
        r, g, b = (c / 255.0 for c in rgb)
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        for krgb in kept:
            kr, kg, kb = (c / 255.0 for c in krgb)
            if max(abs(r - kr), abs(g - kg), abs(b - kb)) < min_rgb:
                kh, ks, kv = colorsys.rgb_to_hsv(kr, kg, kb)
                dh = abs(h - kh)
                dh = min(dh, 1.0 - dh)
                if not (s > 0.2 and ks > 0.2 and dh > min_hue):
                    return False
        return True

    for min_rgb, min_hue in ((0.14, 0.06), (0.08, 0.04), (0.04, 0.02), (0.0, 0.0)):
        kept = []
        for _n, rgb in candidates:
            if min_rgb <= 0.0 or far_enough(rgb, kept, min_rgb, min_hue):
                kept.append(rgb)
            if len(kept) >= count:
                break
        if len(kept) >= min(count, 6) or min_rgb <= 0.0:
            return kept[:count]
    return candidates[0][1:count] or []


class TextureDoc:
    """One editable texture: full-res pixels plus a proxy for live preview."""

    def __init__(self, path: str):
        self.path = path
        self.name = os.path.basename(path)
        self.ext = os.path.splitext(path)[1].lower()
        self.src_format = dds_format(path) if self.ext == ".dds" else self.ext.lstrip(".").upper()

        fast = read_uncompressed_dds(path) if self.ext == ".dds" else None
        if fast is not None:
            self.full = fast
            self.original = Image.fromarray(fast, "RGBA")
        else:
            with open_image(path) as im:
                self.original = im.convert("RGBA")
            self.full = np.asarray(self.original, dtype=np.uint8).copy()

        # Paint keeps its own size up to PAINT_MAX_RES; bigger than that is brought
        # down to the cap so the recolor / randomize / DDS steps stay workable.
        if max(self.full.shape[:2]) > PAINT_MAX_RES:
            small = resize_rgba(Image.fromarray(self.full, "RGBA"),
                                (PAINT_MAX_RES, PAINT_MAX_RES))
            self.original = small
            self.full = np.asarray(small, dtype=np.uint8).copy()

        self.height, self.width = self.full.shape[:2]
        self.dirty = False
        self._undo: list = []
        self._redo: list = []
        self._rebuild_proxy()

    @property
    def original(self) -> Image.Image:
        """The texture as it is on disk (what edits are measured against)."""
        return self._original

    @original.setter
    def original(self, img: Image.Image):
        self._original = img
        self._original_proxy = None

    def original_proxy(self) -> np.ndarray:
        """`original` at proxy size, resampled exactly the way `proxy` is."""
        if self._original_proxy is None:
            ph, pw = self.proxy.shape[:2]
            if (pw, ph) == self._original.size:
                arr = np.asarray(self._original.convert("RGBA"), dtype=np.uint8)
            else:
                arr = np.asarray(resize_rgba(self._original, (pw, ph)),
                                 dtype=np.uint8)
            self._original_proxy = arr
        return self._original_proxy

    def _rebuild_proxy(self):
        longest = max(self.width, self.height)
        self.proxy_scale = min(1.0, PROXY_MAX / float(longest)) if longest else 1.0
        if self.proxy_scale < 1.0:
            pw = max(1, int(round(self.width * self.proxy_scale)))
            ph = max(1, int(round(self.height * self.proxy_scale)))
            small = resize_rgba(self.full, (pw, ph))
            self.proxy = np.asarray(small, dtype=np.uint8).copy()
        else:
            self.proxy = self.full.copy()
        self.proxy_rgb01 = self.proxy[..., :3].astype(np.float32) / 255.0
        self.proxy_hsv = rgb_to_hsv_np(self.proxy_rgb01)

    def commit(self, new_full: np.ndarray):
        self._undo.append(self.full)
        if len(self._undo) > UNDO_LIMIT:
            self._undo.pop(0)
        self._redo.clear()
        self.full = new_full
        self.dirty = True
        self._rebuild_proxy()

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self.full)
        self.full = self._undo.pop()
        self.dirty = bool(self._undo)
        self._rebuild_proxy()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self.full)
        self.full = self._redo.pop()
        self.dirty = True
        self._rebuild_proxy()
        return True

    def revert(self):
        self._undo.clear()
        self._redo.clear()
        self.full = np.asarray(self.original, dtype=np.uint8).copy()
        self.dirty = False
        self._rebuild_proxy()

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def pixel(self, x: int, y: int) -> tuple:
        x = max(0, min(self.width - 1, int(x)))
        y = max(0, min(self.height - 1, int(y)))
        px = self.full[y, x]
        return (int(px[0]), int(px[1]), int(px[2]))

    def palette(self, count: int = PALETTE_SIZE) -> list:
        """Dominant but visually distinct colours, most common first (the
        swatch row).  Counted on a 384px copy, which is fast for the live UI."""
        img = Image.fromarray(self.proxy, "RGBA").convert("RGB")
        longest = max(img.size)
        if longest > 384:
            k = 384.0 / longest
            img = img.resize((max(1, int(img.width * k)),
                              max(1, int(img.height * k))), Image.LANCZOS)
        return dominant_colours(img, count)

    def palette_source(self, count: int = 2) -> list:
        """The same ranking as palette(), counted on the texture AT ITS SOURCE
        RESOLUTION: the file on disk, before the editor's PAINT_MAX_RES cap.  Every
        pixel counts, so small and fine colour areas are not lost to the cap."""
        src = load_rgba_any(self.path)
        if src is None:
            return self.palette(count)
        # Pure black cannot take a hue in the recolour's replace mode, so it is
        # background, not paint: it is left out of the count.
        return dominant_colours(Image.fromarray(src, "RGBA").convert("RGB"), count,
                                skip_dark=DARK_SKIP)

    def apply_layers_full(self, layers: list[ColorLayer], progress=None) -> np.ndarray:
        """Apply a list of independent color layers sequentially at full resolution."""
        active_layers = [ly for ly in layers if ly.enabled and not ly.rec.is_identity]
        if not active_layers:
            return self.full.copy()

        out = self.full.copy()
        scale = 1.0 / max(self.proxy_scale, 1e-6)
        total_steps = max(1, len(active_layers))

        for l_idx, ly in enumerate(active_layers):
            iso = ly.iso
            rec = ly.rec
            pick_hsv = iso.pick_hsv
            src_arr = out.copy()

            if self.proxy_scale < 1.0:
                pw = max(1, int(round(self.width * self.proxy_scale)))
                ph = max(1, int(round(self.height * self.proxy_scale)))
                src_proxy = np.asarray(resize_rgba(src_arr, (pw, ph)), dtype=np.uint8)
            else:
                src_proxy = src_arr.copy()
            src_p_rgb01 = src_proxy[..., :3].astype(np.float32) / 255.0
            src_p_hsv = rgb_to_hsv_np(src_p_rgb01)

            blob = None
            band_iso = iso
            if iso.contiguous and iso.seed is not None:
                raw = copy.copy(iso)
                raw.invert = False
                raw.feather = 0.0
                raw.grow = 0.0
                proxy_blob = compute_mask(src_p_rgb01, src_p_hsv, raw,
                                          scale=1.0) > 0.25
                # The proxy region only says WHERE; grow it a little past the
                # proxy's pixel steps so the full-resolution colour match below
                # draws the actual edge (no blocky half-resolution outline).
                big = (Image.fromarray(proxy_blob.astype(np.uint8) * 255, "L")
                       .resize((self.width, self.height), Image.BILINEAR)
                       .point(lambda v: 255 if v > 115 else 0))
                grow_px = int(math.ceil(scale)) * 2 + 1
                if scale > 1.0:
                    big = big.filter(ImageFilter.MaxFilter(grow_px | 1))
                blob = np.asarray(big, dtype=np.float32) / 255.0
                band_iso = copy.copy(iso)
                band_iso.contiguous = False
                band_iso.seed = None

            pad = int(np.ceil(abs(iso.grow) * scale + iso.feather * scale * 3)) + 2
            band = max(128, min(1024, int(16_000_000 / max(self.width, 1))))
            y = 0
            while y < self.height:
                y1 = min(self.height, y + band)
                lo = max(0, y - pad)
                hi = min(self.height, y1 + pad)
                chunk = src_arr[lo:hi]
                rgb01 = chunk[..., :3].astype(np.float32) / 255.0
                hsv = rgb_to_hsv_np(rgb01)
                mask = compute_mask(rgb01, hsv, band_iso, scale=scale,
                                    extra_mask=None if blob is None else blob[lo:hi])
                del rgb01, hsv
                res = apply_recolor(chunk, mask, rec, pick_hsv)
                out[y:y1] = res[y - lo:y1 - lo]
                if progress:
                    layer_frac = (l_idx + (y1 / float(self.height))) / total_steps
                    progress(layer_frac)
                y = y1

        return out


# ============================================================================
# image viewer with zoom / pan / eyedropper
# ============================================================================
class ImageViewer(ttk.Frame):
    """144 Hz frame-paced viewport with bilinear interaction resampling & item reuse."""
    def __init__(self, master, on_pick=None, on_hover=None, on_drag_pick=None):
        super().__init__(master, style="Card.TFrame")
        self.on_pick = on_pick
        self.on_hover = on_hover
        self.on_drag_pick = on_drag_pick
        self._pil: Image.Image | None = None
        self._tk = None
        self._img_item = None
        self._empty_item = None
        self._dirty = True
        self._interacting = False
        self._settle_job = None
        self.zoom = 1.0
        self.view_x = 0.0
        self.view_y = 0.0
        self._fit = True
        self._drag = None
        self._pending = None
        self.fps_estimate = 144.0
        self._last_frame_ns = 0

        self.canvas = tk.Canvas(self, bg="#0f1115", highlightthickness=0, bd=0,
                                cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<Configure>", lambda e: self.schedule())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<ButtonPress-2>", self._press_pan)
        self.canvas.bind("<B2-Motion>", self._pan)
        self.canvas.bind("<ButtonPress-3>", self._press_pan)
        self.canvas.bind("<B3-Motion>", self._pan)

    def set_image(self, pil_img: Image.Image | None, keep_view: bool = False):
        first = self._pil is None or (self._pil.size != (pil_img.size if pil_img else None))
        self._pil = pil_img
        self._dirty = True
        if not keep_view or first:
            self._fit = True
        self.schedule()

    def fit(self):
        self._fit = True
        self._dirty = True
        self.schedule()

    def _mark_interacting(self):
        self._interacting = True
        if self._settle_job is not None:
            try:
                self.after_cancel(self._settle_job)
            except Exception:
                pass
        # Sharpen with Lanczos 90 ms after wheel/pan stops
        self._settle_job = self.after(90, self._settle_hq)

    def _settle_hq(self):
        self._settle_job = None
        if self._interacting:
            self._interacting = False
            self._dirty = True
            self.schedule()

    def set_zoom(self, zoom: float, anchor=None):
        if self._pil is None:
            return
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        if anchor is None:
            anchor = (cw / 2.0, ch / 2.0)
        ix = self.view_x + anchor[0] / self.zoom
        iy = self.view_y + anchor[1] / self.zoom
        self.zoom = max(0.02, min(32.0, zoom))
        self.view_x = ix - anchor[0] / self.zoom
        self.view_y = iy - anchor[1] / self.zoom
        self._fit = False
        self._clamp()
        self._dirty = True
        self._mark_interacting()
        self.schedule()

    def _clamp(self):
        if self._pil is None:
            return
        w, h = self._pil.size
        cw = max(1, self.canvas.winfo_width()) / self.zoom
        ch = max(1, self.canvas.winfo_height()) / self.zoom
        self.view_x = 0.0 if cw >= w else max(0.0, min(w - cw, self.view_x))
        self.view_y = 0.0 if ch >= h else max(0.0, min(h - ch, self.view_y))

    def schedule(self):
        if self._pending is not None:
            return
        self._pending = self.after(FRAME_MS, self._render)

    def _render(self):
        self._pending = None
        import time
        now_ns = time.perf_counter_ns()
        if self._last_frame_ns:
            dt_ms = max(0.5, (now_ns - self._last_frame_ns) / 1_000_000.0)
            inst_fps = min(144.0, 1000.0 / dt_ms)
            self.fps_estimate = self.fps_estimate * 0.85 + inst_fps * 0.15
        self._last_frame_ns = now_ns

        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        if self._pil is None:
            if self._img_item is not None:
                self.canvas.delete(self._img_item)
                self._img_item = None
            if self._empty_item is None:
                self._empty_item = self.canvas.create_text(
                    cw // 2, ch // 2, text="No texture loaded",
                    fill=FG_DIM, font=("Segoe UI", 11))
            else:
                self.canvas.coords(self._empty_item, cw // 2, ch // 2)
            return

        if self._empty_item is not None:
            self.canvas.delete(self._empty_item)
            self._empty_item = None

        w, h = self._pil.size
        if self._fit:
            self.zoom = min(cw / w, ch / h) if w and h else 1.0
            self.zoom = max(0.02, min(32.0, self.zoom))
            self.view_x = 0.0
            self.view_y = 0.0
            self._clamp()

        vw = min(w, cw / self.zoom)
        vh = min(h, ch / self.zoom)
        x0 = int(np.floor(self.view_x))
        y0 = int(np.floor(self.view_y))
        x1 = int(min(w, np.ceil(self.view_x + vw)))
        y1 = int(min(h, np.ceil(self.view_y + vh)))
        if x1 <= x0 or y1 <= y0:
            return
        crop = self._pil.crop((x0, y0, x1, y1))
        tw = max(1, int(round((x1 - x0) * self.zoom)))
        th = max(1, int(round((y1 - y0) * self.zoom)))
        if self.zoom >= 2.0:
            resample = Image.NEAREST
        elif self._interacting:
            resample = Image.BILINEAR
        else:
            resample = Image.LANCZOS
        shown = crop.resize((tw, th), resample)
        self._tk = ImageTk.PhotoImage(shown)
        px = int(round((x0 - self.view_x) * self.zoom))
        py = int(round((y0 - self.view_y) * self.zoom))
        if tw < cw:
            px += (cw - tw) // 2
        if th < ch:
            py += (ch - th) // 2
        self._origin = (px, py)
        if self._img_item is None:
            self._img_item = self.canvas.create_image(px, py, image=self._tk, anchor="nw")
        else:
            self.canvas.coords(self._img_item, px, py)
            self.canvas.itemconfigure(self._img_item, image=self._tk)

    def to_image(self, cx: float, cy: float):
        if self._pil is None:
            return None
        px, py = getattr(self, "_origin", (0, 0))
        ix = self.view_x + (cx - px) / self.zoom
        iy = self.view_y + (cy - py) / self.zoom
        w, h = self._pil.size
        if 0 <= ix < w and 0 <= iy < h:
            return int(ix), int(iy)
        return None

    def _press(self, ev):
        self._drag = (ev.x, ev.y, self.view_x, self.view_y, False)

    def _motion(self, ev):
        if self._drag is None:
            return
        sx, sy, vx, vy, moved = self._drag
        if self.on_drag_pick is not None and (abs(ev.x - sx) > 2 or abs(ev.y - sy) > 2):
            pos = self.to_image(ev.x, ev.y)
            if pos:
                self._drag = (sx, sy, vx, vy, True)
                self.on_drag_pick(pos[0], pos[1])
            return
        if abs(ev.x - sx) > 2 or abs(ev.y - sy) > 2:
            self.view_x = vx - (ev.x - sx) / self.zoom
            self.view_y = vy - (ev.y - sy) / self.zoom
            self._fit = False
            self._clamp()
            self._drag = (sx, sy, vx, vy, True)
            self._mark_interacting()
            self.schedule()

    def _release(self, ev):
        if self._drag is None:
            return
        _, _, _, _, moved = self._drag
        self._drag = None
        if not moved and self.on_pick:
            pos = self.to_image(ev.x, ev.y)
            if pos:
                self.on_pick(pos[0], pos[1])

    def _press_pan(self, ev):
        self._drag = (ev.x, ev.y, self.view_x, self.view_y, True)

    def _pan(self, ev):
        if self._drag is None:
            return
        sx, sy, vx, vy, _ = self._drag
        self.view_x = vx - (ev.x - sx) / self.zoom
        self.view_y = vy - (ev.y - sy) / self.zoom
        self._fit = False
        self._clamp()
        self._mark_interacting()
        self.schedule()

    def _hover(self, ev):
        if self.on_hover:
            self.on_hover(self.to_image(ev.x, ev.y))

    def _wheel(self, ev):
        if self._pil is None:
            return
        factor = 1.15 if ev.delta > 0 else 1 / 1.15
        self.set_zoom(self.zoom * factor, anchor=(ev.x, ev.y))


# ============================================================================
# small widgets
# ============================================================================
class Tooltip:
    """A short hover note for any widget.  `text` is a string, or a function
    that returns one, so a note can show live state (a colour's hex code).
    It appears after a short pause and goes on leave or click."""

    DELAY_MS = 450

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self._after = None
        self._win = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", lambda e: self.hide(), add="+")
        widget.bind("<ButtonPress>", lambda e: self.hide(), add="+")
        widget.bind("<Destroy>", lambda e: self.hide(), add="+")

    def _current(self) -> str:
        text = self.text() if callable(self.text) else self.text
        return (text or "").strip()

    def _schedule(self, _event=None):
        self._cancel_timer()
        if self._current():
            self._after = self.widget.after(self.DELAY_MS, self._show)

    def _cancel_timer(self):
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def _drop_window(self):
        if self._win is not None:
            try:
                self._win.destroy()
            except tk.TclError:
                pass
            self._win = None

    def _show(self, text: str | None = None):
        self._after = None
        self._drop_window()
        text = (text or self._current()).strip()
        if not text:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            win = tk.Toplevel(self.widget)
        except tk.TclError:
            return
        win.withdraw()
        win.overrideredirect(True)
        win.configure(bg="#5b6270")
        tk.Label(win, text=text, bg="#0b0d11", fg=FG, justify="left",
                 font=("Segoe UI", 9), padx=8, pady=4).pack(padx=1, pady=1)
        win.geometry(f"+{x}+{y}")
        win.deiconify()
        self._win = win

    def hide(self):
        self._cancel_timer()
        self._drop_window()

    def flash(self, text: str, ms: int = 1200):
        """Show `text` straight away for a moment, e.g. 'copied #3b9eff'."""
        self.hide()
        self._show(text)
        try:
            self._after = self.widget.after(ms, self.hide)
        except tk.TclError:
            pass


def tipped(widget, text):
    """Attach a hover note to `widget` and return it, so it can still be packed inline."""
    Tooltip(widget, text)
    return widget


class Swatch(tk.Frame):
    """A colour chip.  A click uses it when it has a command.  Hovering shows
    the hex code; right-click copies that code to the clipboard."""

    def __init__(self, master, rgb=(0, 0, 0), size=22, command=None, tip=""):
        super().__init__(master, width=size, height=size, bg=hex_of(rgb),
                         highlightthickness=1, highlightbackground="#555a62",
                         cursor="hand2" if command else "arrow")
        self.pack_propagate(False)
        self.rgb = rgb
        self.command = command
        self.tip = tip
        self._tooltip = Tooltip(self, self._tip_text)
        self.bind("<Button-1>", self._clicked)
        self.bind("<Button-3>", self._copy_hex)

    def _tip_text(self) -> str:
        head = "  ".join(p for p in (self.tip, hex_of(self.rgb)) if p)
        return head + "\nright-click to copy the hex code"

    def _clicked(self, _event=None):
        self._tooltip.hide()
        if self.command:
            self.command(self.rgb)

    def _copy_hex(self, _event=None):
        code = hex_of(self.rgb)
        self.clipboard_clear()
        self.clipboard_append(code)
        self._tooltip.flash(f"copied {code}")

    def set_rgb(self, rgb):
        self.rgb = rgb
        self.configure(bg=hex_of(rgb))


def slider_row(parent, label, var, lo, hi, row, fmt="{:.0f}", command=None,
               unit=""):
    """A label / ttk.Scale / live value row."""
    ttk.Label(parent, text=label, style="Dim.TLabel").grid(
        row=row, column=0, sticky="w", padx=(0, 6), pady=1)
    val_lbl = ttk.Label(parent, text=fmt.format(var.get()) + unit,
                        style="Val.TLabel", width=7, anchor="e")
    val_lbl.grid(row=row, column=2, sticky="e", pady=1)

    scale = ttk.Scale(parent, from_=lo, to=hi, variable=var, orient="horizontal")
    scale.grid(row=row, column=1, sticky="ew", pady=1)
    parent.columnconfigure(1, weight=1)

    def on_write(*_):
        try:
            val_lbl.configure(text=fmt.format(var.get()) + unit)
        except tk.TclError:
            return
        if command:
            command()

    var.trace_add("write", on_write)

    def type_value(event=None):
        """Ctrl+click the slider (or its number) to type an exact value.
        Typed values are not limited to the slider's range."""
        if getattr(val_lbl, "_editing", False):
            return "break"
        val_lbl._editing = True
        ent = ttk.Entry(parent, width=8, justify="right")
        ent.grid(row=row, column=2, sticky="e", pady=1)
        try:
            ent.insert(0, fmt.format(var.get()).strip())
        except tk.TclError:
            pass
        ent.focus_set()
        ent.select_range(0, "end")

        def done(commit):
            if not val_lbl._editing:
                return
            val_lbl._editing = False
            text = ent.get().replace(unit, "").replace(",", ".").strip() if unit else \
                ent.get().replace(",", ".").strip()
            ent.destroy()
            if commit:
                try:
                    var.set(float(text))
                except (ValueError, tk.TclError):
                    DEBUG.log(f"'{text}' is not a number - value unchanged", "warn")

        ent.bind("<Return>", lambda e: done(True))
        ent.bind("<KP_Enter>", lambda e: done(True))
        ent.bind("<Escape>", lambda e: done(False))
        ent.bind("<FocusOut>", lambda e: done(True))
        return "break"

    scale.bind("<Control-Button-1>", type_value)
    val_lbl.bind("<Control-Button-1>", type_value)
    return scale, val_lbl, on_write


def scrollable_column(parent, width: int = 340):
    """A vertically scrollable frame; returns the inner frame to fill."""
    outer = ttk.Frame(parent)
    outer.rowconfigure(0, weight=1)
    outer.columnconfigure(0, weight=1)
    canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, bd=0, width=width)
    canvas.grid(row=0, column=0, sticky="nsew")
    vs = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    vs.grid(row=0, column=1, sticky="ns")
    canvas.configure(yscrollcommand=vs.set)
    inner = ttk.Frame(canvas)
    win = canvas.create_window((0, 0), window=inner, anchor="nw")
    inner.bind("<Configure>",
               lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
    canvas.bind("<MouseWheel>",
                lambda e: canvas.yview_scroll(-1 * (e.delta // 120), "units"))
    inner.columnconfigure(0, weight=1)
    return outer, inner


# ============================================================================
# main application
# ============================================================================
def virtual_desktop(win) -> tuple:
    """(left, top, width, height) of every monitor together, in the same pixels
    Tk uses for window positions."""
    if sys.platform == "win32":
        try:
            import ctypes
            user32 = ctypes.windll.user32
            return (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77),
                    user32.GetSystemMetrics(78), user32.GetSystemMetrics(79))
        except Exception:
            pass
    return (0, 0, win.winfo_screenwidth(), win.winfo_screenheight())


def setup_main_window(win, title: str, min_w: int = 1050, min_h: int = 680):
    """Size and place a main window the way the studio always opened."""
    win.title(title)
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    win_w = max(1100, min(1500, sw - 80))
    win_h = max(700, min(940, sh - 90))
    win.geometry(f"{win_w}x{win_h}+{max(0, (sw - win_w) // 2)}+"
                 f"{max(0, (sh - win_h) // 3)}")
    win.minsize(min_w, min_h)
    win.configure(bg=BG)


def apply_theme(widget):
    """The studio's look.  ttk styles belong to the whole window, so this is
    the look of every widget in it that does not name a style of its own -
    the Widebody tab names its own ("Wb.*")."""
    st = ttk.Style(widget)
    try:
        if st.theme_use() != "clam":
            st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure(".", background=BG, foreground=FG,
                 fieldbackground=BG3, font=("Segoe UI", 9))
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=BG2)
    st.configure("TLabel", background=BG, foreground=FG)
    st.configure("Card.TLabel", background=BG2, foreground=FG)
    st.configure("Dim.TLabel", background=BG2, foreground=FG_DIM)
    st.configure("Val.TLabel", background=BG2, foreground=ACCENT,
                 font=("Consolas", 9))
    st.configure("Head.TLabel", background=BG2, foreground=ACCENT,
                 font=("Segoe UI Semibold", 10))
    st.configure("Title.TLabel", background=BG, foreground=FG,
                 font=("Segoe UI Semibold", 11))
    st.configure("Status.TLabel", background=BG2, foreground=FG_DIM)
    st.configure("TButton", background=BG3, foreground=FG, borderwidth=0,
                 padding=(9, 5), focuscolor=BG3)
    st.map("TButton",
           background=[("active", "#323846"), ("disabled", "#1d2027")],
           foreground=[("disabled", "#555c68")])
    st.configure("Accent.TButton", background=ACCENT, foreground="#071019",
                 font=("Segoe UI Semibold", 9), padding=(10, 6))
    st.map("Accent.TButton",
           background=[("active", "#63b3ff"), ("disabled", "#243242")],
           foreground=[("disabled", "#687585")])
    st.configure("TCheckbutton", background=BG2, foreground=FG)
    st.map("TCheckbutton", background=[("active", BG2)])
    st.configure("TRadiobutton", background=BG2, foreground=FG)
    st.map("TRadiobutton", background=[("active", BG2)])
    st.configure("TScale", background=BG2, troughcolor=BG3, borderwidth=0)
    st.configure("TCombobox", fieldbackground=BG3, background=BG3,
                 foreground=FG, arrowcolor=FG, selectbackground=BG3,
                 selectforeground=FG, padding=4)
    st.map("TCombobox", fieldbackground=[("readonly", BG3)])
    st.configure("TEntry", fieldbackground=BG3, foreground=FG,
                 insertcolor=FG, borderwidth=0, padding=5)
    st.configure("TLabelframe", background=BG2, foreground=ACCENT,
                 borderwidth=1, relief="flat")
    st.configure("TLabelframe.Label", background=BG2, foreground=ACCENT,
                 font=("Segoe UI Semibold", 9))
    st.configure("TNotebook", background=BG, borderwidth=0)
    st.configure("TNotebook.Tab", background=BG2, foreground=FG_DIM,
                 padding=(16, 7), borderwidth=0, font=("Segoe UI Semibold", 9))
    st.map("TNotebook.Tab",
           background=[("selected", BG3)], foreground=[("selected", FG)])
    st.configure("TProgressbar", background=ACCENT, troughcolor=BG3,
                 borderwidth=0)
    widget.option_add("*TCombobox*Listbox.background", BG3)
    widget.option_add("*TCombobox*Listbox.foreground", FG)
    widget.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    widget.option_add("*TCombobox*Listbox.selectForeground", "#071019")
    widget.option_add("*TCombobox*Listbox.font", "{Segoe UI} 9")


class SkinStudio(ttk.Frame):
    """The skin studio.  It builds into any parent: a window of its own
    (run_standalone) or the Paint & Livery tab of AC Car Studio."""

    def __init__(self, master, root_dir: str):
        super().__init__(master)
        # called with the CarInfo each time another car is picked
        self.on_car_changed = None

        self.ac_root = root_dir
        self.cars: list = []
        self.car_labels: list = []
        self.filtered: list = []
        self.car: CarInfo | None = None
        self.skin: SkinInfo | None = None
        self.textures: list = []
        self.doc: TextureDoc | None = None
        self.skin_edits: dict[str, tuple[np.ndarray, str]] = {}
        # MASK on top: (skin path, texture) -> (white-part mask, shades); applied last
        self.top_masks: dict = {}
        self._white_end = WHITE_END_DEFAULT    # the color White Color Change last faded to

        # Per-texture independent color layers
        self.tex_layers: dict[str, list[ColorLayer]] = {}
        self.active_layer_idx: int = 0
        self._syncing_vars: bool = False

        # The car preview is repainted from the edited textures themselves:
        # sampled texels of each original file on disk, kept between repaints.
        self._orig_texels: dict = {}

        self.preview_img: Image.Image | None = None
        self._preview_proxy = None
        self._preview_subject = None
        self._preview_job = None
        self._mask = None
        self._mask_frac = 0.0
        self._live_rgba = None
        self._update_job = None
        self._busy = False

        # livery builder
        self.tex_decals: dict[str, list[Decal]] = {}
        self.active_decal_idx: int = 0
        self._syncing_decal: bool = False
        self._livery_job = None
        self._livery_dirty = False
        self._fonts_loaded = False
        self._font_paths: dict[str, str] = {}

        self._build_style()
        self._build_vars()
        self._build_ui()
        self._bind_keys()
        self.reload_library(initial=True)

    # ------------------------------------------------------------------ style
    def _build_style(self):
        apply_theme(self)

    def _build_vars(self):
        self.iso = Isolation()
        self.rec = Recolor()

        self.v_filter = tk.StringVar()
        self.v_car = tk.StringVar()
        self.v_layer_enabled = tk.BooleanVar(value=True)
        self.v_layer_name = tk.StringVar(value="Color 1")
        self.v_show_adv_iso = tk.BooleanVar(value=False)
        self.v_mode = tk.StringVar(value=self.iso.mode)
        self.v_hue_tol = tk.DoubleVar(value=self.iso.hue_tol)
        self.v_sat_tol = tk.DoubleVar(value=self.iso.sat_tol)
        self.v_val_tol = tk.DoubleVar(value=self.iso.val_tol)
        self.v_rgb_tol = tk.DoubleVar(value=self.iso.rgb_tol)
        self.v_min_sat = tk.DoubleVar(value=self.iso.min_sat)
        self.v_soft = tk.DoubleVar(value=self.iso.softness)
        self.v_feather = tk.DoubleVar(value=self.iso.feather)
        self.v_grow = tk.DoubleVar(value=self.iso.grow)
        self.v_shadow = tk.DoubleVar(value=self.iso.protect_shadows)
        self.v_highl = tk.DoubleVar(value=self.iso.protect_highlights)
        self.v_contig = tk.BooleanVar(value=self.iso.contiguous)
        self.v_invert = tk.BooleanVar(value=self.iso.invert)

        self.v_rmode = tk.StringVar(value=self.rec.mode)
        self.v_hue_shift = tk.DoubleVar(value=self.rec.hue_shift)
        self.v_sat = tk.DoubleVar(value=self.rec.saturation)
        self.v_bright = tk.DoubleVar(value=self.rec.brightness)
        self.v_contrast = tk.DoubleVar(value=self.rec.contrast)
        self.v_strength = tk.DoubleVar(value=self.rec.strength)
        self.v_preserve = tk.BooleanVar(value=self.rec.preserve_shading)

        # livery builder
        self.v_dec_name = tk.StringVar(value="")
        self.v_dec_enabled = tk.BooleanVar(value=True)
        self.v_dec_text = tk.StringVar(value="TEXT")
        self.v_dec_font = tk.StringVar(value="")
        self.v_dec_spacing = tk.DoubleVar(value=0.0)
        self.v_dec_outline = tk.DoubleVar(value=0.0)
        self.v_dec_pattern = tk.StringVar(value=PATTERNS[0][1])
        self.v_dec_tile = tk.BooleanVar(value=False)
        self.v_dec_tiles = tk.DoubleVar(value=5.0)
        self.v_dec_gap = tk.DoubleVar(value=0.0)
        self.v_dec_jitter = tk.DoubleVar(value=35.0)
        self.v_dec_rand_rot = tk.DoubleVar(value=45.0)
        self.v_dec_rand_scale = tk.DoubleVar(value=25.0)
        self.v_dec_rand_flip = tk.BooleanVar(value=True)
        self.v_dec_gradient = tk.BooleanVar(value=False)
        self.v_dec_size = tk.DoubleVar(value=20.0)
        self.v_dec_rot = tk.DoubleVar(value=0.0)
        self.v_dec_opacity = tk.DoubleVar(value=100.0)
        self.v_dec_x = tk.DoubleVar(value=50.0)
        self.v_dec_y = tk.DoubleVar(value=50.0)
        self.v_livinfo = tk.StringVar(value="No texture loaded")

        self.v_overlay = tk.StringVar(value="off")
        self.v_status = tk.StringVar(value="Ready")
        self.v_coords = tk.StringVar(value="")
        self.v_hz = tk.StringVar(value="144 Hz")
        self.v_selinfo = tk.StringVar(value="Nothing selected")
        self.v_texinfo = tk.StringVar(value="")

    # --------------------------------------------------------------------- ui
    def _build_ui(self):
        top = ttk.Frame(self, padding=(12, 8, 12, 6))
        top.pack(fill="x")
        ttk.Label(top, text=APP_NAME, style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="   Assetto Corsa Livery & Color Studio",
                  foreground=FG_DIM).pack(side="left")

        self.lbl_root = ttk.Label(top, text="", foreground=FG_DIM)
        self.lbl_root.pack(side="right", padx=10)

        body = ttk.Frame(self, padding=(10, 0, 10, 6))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, minsize=300)
        body.columnconfigure(1, weight=1)
        body.columnconfigure(2, minsize=360)
        body.rowconfigure(0, weight=1)

        self._build_left(body)
        self._build_center(body)
        self._build_right(body)

        bar = ttk.Frame(self, style="Card.TFrame", padding=(12, 5))
        bar.pack(fill="x")
        ttk.Label(bar, textvariable=self.v_status, style="Status.TLabel").pack(side="left")
        ttk.Label(bar, textvariable=self.v_hz, style="Val.TLabel").pack(side="right", padx=(10, 0))
        ttk.Label(bar, textvariable=self.v_coords, style="Status.TLabel").pack(side="right")
        self.progress = ttk.Progressbar(bar, length=150, mode="determinate")
        self.progress.pack(side="right", padx=12)

    def _build_left(self, parent):
        col = ttk.Frame(parent)
        col.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        col.rowconfigure(1, weight=3)
        col.rowconfigure(2, weight=4)
        col.columnconfigure(0, weight=1)

        box = ttk.Labelframe(col, text=" CAR ", padding=8)
        box.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)
        ent = ttk.Entry(box, textvariable=self.v_filter)
        ent.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.cb_car = ttk.Combobox(box, textvariable=self.v_car, state="readonly",
                                   height=24)
        self.cb_car.grid(row=1, column=0, sticky="ew")
        self._placeholder(ent, "Search cars…")
        self.ent_filter = ent
        ent.bind("<Escape>", self._clear_car_search)
        Tooltip(ent, "Search by name or brand.  Ctrl+F jumps here, Esc clears it.")
        self.v_filter.trace_add("write", lambda *_: self.apply_filter())
        self.cb_car.bind("<<ComboboxSelected>>", lambda e: self.on_car_selected())
        self.lbl_carinfo = ttk.Label(box, text="", style="Dim.TLabel",
                                     wraplength=270, justify="left")
        self.lbl_carinfo.grid(row=2, column=0, sticky="w", pady=(5, 0))

        sbox = ttk.Labelframe(col, text=" SKINS ", padding=8)
        sbox.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        sbox.rowconfigure(0, weight=1)
        sbox.columnconfigure(0, weight=1)
        self.lst_skin = tk.Listbox(
            sbox, bg=BG3, fg=FG, selectbackground=ACCENT, selectforeground="#071019",
            highlightthickness=0, bd=0, activestyle="none", exportselection=False,
            font=("Segoe UI", 9))
        self.lst_skin.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(sbox, orient="vertical", command=self.lst_skin.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.lst_skin.configure(yscrollcommand=sb.set)
        self.lst_skin.bind("<<ListboxSelect>>", lambda e: self.on_skin_selected())

        tbox = ttk.Labelframe(col, text=" TEXTURES ", padding=8)
        tbox.grid(row=2, column=0, sticky="nsew")
        tbox.rowconfigure(0, weight=1)
        tbox.columnconfigure(0, weight=1)
        self.lst_tex = tk.Listbox(
            tbox, bg=BG3, fg=FG, selectbackground=ACCENT, selectforeground="#071019",
            highlightthickness=0, bd=0, activestyle="none", exportselection=False,
            font=("Consolas", 8))
        self.lst_tex.grid(row=0, column=0, sticky="nsew")
        sb2 = ttk.Scrollbar(tbox, orient="vertical", command=self.lst_tex.yview)
        sb2.grid(row=0, column=1, sticky="ns")
        self.lst_tex.configure(yscrollcommand=sb2.set)
        self.lst_tex.bind("<<ListboxSelect>>", lambda e: self.on_texture_selected())
        ttk.Label(tbox, textvariable=self.v_texinfo, style="Dim.TLabel",
                  font=("Consolas", 8)).grid(row=1, column=0, columnspan=2,
                                             sticky="w", pady=(5, 0))

    def _placeholder(self, entry, text):
        def focus_in(_):
            if entry.get() == text:
                entry.delete(0, "end")
                entry.configure(foreground=FG)

        def focus_out(_):
            if not entry.get():
                entry.insert(0, text)
                entry.configure(foreground=FG_DIM)

        entry.insert(0, text)
        entry.configure(foreground=FG_DIM)
        entry.bind("<FocusIn>", focus_in)
        entry.bind("<FocusOut>", focus_out)
        self._filter_placeholder = text

    def _build_center(self, parent):
        col = ttk.Frame(parent)
        col.grid(row=0, column=1, sticky="nsew")
        col.rowconfigure(1, weight=1)
        col.columnconfigure(0, weight=1)

        bar = ttk.Frame(col, style="Card.TFrame", padding=(10, 6))
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(bar, text="Mask View:", style="Dim.TLabel").pack(side="left")
        for text, val in (("Off", "off"), ("Highlight", "highlight"),
                          ("Isolate", "isolate"), ("Mask", "mask"),
                          ("Gloss Alpha", "alpha")):
            ttk.Radiobutton(bar, text=text, value=val, variable=self.v_overlay,
                            command=self.refresh_view).pack(side="left", padx=(8, 0))


        self.nb = ttk.Notebook(col)
        self.nb.grid(row=1, column=0, sticky="nsew")

        page1 = ttk.Frame(self.nb)
        self.viewer = ImageViewer(page1, on_pick=self.pick_at, on_hover=self.hover_at)
        self.viewer.pack(fill="both", expand=True)
        self.nb.add(page1, text="  Texture Editor  ")

        page2 = ttk.Frame(self.nb)
        self.prev_viewer = ImageViewer(page2)
        self.prev_viewer.pack(fill="both", expand=True)
        self.nb.add(page2, text="  Car Preview  ")
        self.preview_tab = 1

        page3 = ttk.Frame(self.nb)
        page3.rowconfigure(0, weight=1)
        page3.columnconfigure(0, weight=1)
        self.liv_viewer = ImageViewer(page3, on_pick=self.livery_click,
                                      on_hover=self.hover_at,
                                      on_drag_pick=self.livery_drag)
        self.liv_viewer.grid(row=0, column=0, sticky="nsew")
        panel, inner = scrollable_column(page3, width=335)
        panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self._build_livery_panel(inner)
        self.nb.add(page3, text="  Livery & Decals  ")
        self.livery_tab = 2

        self.nb.bind("<<NotebookTabChanged>>",
                     lambda e: (self.refresh_view(), self._update_hires_btn()))

    def _zoom_100(self):
        v = self._active_viewer()
        if v is not None:
            v.set_zoom(1.0)

    def _active_viewer(self):
        try:
            idx = self.nb.index(self.nb.select())
        except Exception:
            idx = 0
        if idx == 1:
            return self.prev_viewer
        if idx == 2:
            return self.liv_viewer
        return self.viewer

    def _build_right(self, parent):
        outer = ttk.Frame(parent)
        outer.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        outer.rowconfigure(0, weight=1)
        outer.rowconfigure(1, weight=0)
        outer.columnconfigure(0, weight=1)

        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, bd=0, width=355)
        canvas.grid(row=0, column=0, sticky="nsew")
        vs = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        vs.grid(row=0, column=1, sticky="ns")
        canvas.configure(yscrollcommand=vs.set)
        col = ttk.Frame(canvas)
        win = canvas.create_window((0, 0), window=col, anchor="nw")
        col.bind("<Configure>",
                 lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.bind("<MouseWheel>",
                    lambda e: canvas.yview_scroll(-1 * (e.delta // 120), "units"))
        col.columnconfigure(0, weight=1)

        self._build_layers_box(col)
        self._build_isolate(col)
        self._build_recolor(col)

        footer = ttk.Frame(outer)
        footer.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        footer.columnconfigure(0, weight=1)
        self._build_actions(footer)

    def _build_layers_box(self, parent):
        box = ttk.Labelframe(parent, text=" COLOR LAYERS ", padding=8)
        box.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        list_wrap = ttk.Frame(box, style="Card.TFrame")
        list_wrap.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        list_wrap.columnconfigure(0, weight=1)

        self.lst_layers = tk.Listbox(
            list_wrap, bg=BG3, fg=FG, selectbackground=ACCENT, selectforeground="#071019",
            highlightthickness=0, bd=0, activestyle="none", exportselection=False,
            font=("Consolas", 8), height=4)
        self.lst_layers.grid(row=0, column=0, sticky="ew")
        lsb = ttk.Scrollbar(list_wrap, orient="vertical", command=self.lst_layers.yview)
        lsb.grid(row=0, column=1, sticky="ns")
        self.lst_layers.configure(yscrollcommand=lsb.set)
        self.lst_layers.bind("<<ListboxSelect>>", lambda e: self.on_layer_selected())

        btn_row = ttk.Frame(box, style="Card.TFrame")
        btn_row.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        for c in range(5):
            btn_row.columnconfigure(c, weight=1)
        ttk.Button(btn_row, text="+ Color", style="Accent.TButton",
                   command=self.add_color_layer).grid(row=0, column=0, sticky="ew", padx=(0, 2))
        ttk.Button(btn_row, text="Clone",
                   command=self.clone_color_layer).grid(row=0, column=1, sticky="ew", padx=1)
        ttk.Button(btn_row, text="Up",
                   command=lambda: self.move_color_layer(-1)).grid(row=0, column=2, sticky="ew", padx=1)
        ttk.Button(btn_row, text="Down",
                   command=lambda: self.move_color_layer(1)).grid(row=0, column=3, sticky="ew", padx=1)
        ttk.Button(btn_row, text="Del",
                   command=self.delete_color_layer).grid(row=0, column=4, sticky="ew", padx=(2, 0))

        ctrl_row = ttk.Frame(box, style="Card.TFrame")
        ctrl_row.grid(row=2, column=0, sticky="ew", pady=(0, 5))
        ttk.Checkbutton(ctrl_row, text="On", variable=self.v_layer_enabled,
                        command=self.on_layer_meta_changed).pack(side="left")
        ttk.Label(ctrl_row, text="Name:", style="Dim.TLabel").pack(side="left", padx=(8, 4))
        ent_name = ttk.Entry(ctrl_row, textvariable=self.v_layer_name, width=16)
        ent_name.pack(side="left", fill="x", expand=True)
        self.v_layer_name.trace_add("write", lambda *_: self.on_layer_meta_changed())

        rand_row = ttk.Frame(box, style="Card.TFrame")
        rand_row.grid(row=3, column=0, sticky="ew")
        rand_row.columnconfigure(0, weight=1)
        rand_row.columnconfigure(1, weight=1)
        ttk.Button(rand_row, text="Randomize Each Color", style="Accent.TButton",
                   command=self.randomize_each_texture_color).grid(row=0, column=0, sticky="ew", padx=(0, 2))
        ttk.Button(rand_row, text="Randomize Layers",
                   command=self.randomize_all_colors).grid(row=0, column=1, sticky="ew", padx=(2, 0))
        shades_btn = ttk.Button(rand_row, text="Shades of 2 Picked Colors",
                                command=self.randomize_shades_of_two)
        shades_btn.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        tipped(shades_btn, "Pick 2 colors. Colored areas of the texture take those two colors. "
                           "Black and gray areas blend from the first color to the second, so "
                           "every shade of them sits between the two.")
        white_btn = ttk.Button(rand_row, text="White Color Change",
                               command=self.randomize_white_color)
        white_btn.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        tipped(white_btn, "Pick a color. Turns only the white words and markings of the "
                          "selected DDS into shades of white, from white down to the color "
                          "you pick, and keeps them on top of everything. Nothing else on "
                          "the texture changes.")
        mask_btn = ttk.Button(rand_row, text="Mask White on Top",
                              command=self.mask_white_on_top)
        mask_btn.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        tipped(mask_btn, "Re-applies the white-to-color mask of White Color Change (the last "
                         "color picked) on top of everything for the selected DDS.")



    def _toggle_adv_iso(self):
        if self.v_show_adv_iso.get():
            self.adv_iso_frame.grid()
        else:
            self.adv_iso_frame.grid_remove()

    def _build_isolate(self, parent):
        box = ttk.Labelframe(parent, text=" 1 · SELECT COLOR TO CHANGE ", padding=8)
        box.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        row = ttk.Frame(box, style="Card.TFrame")
        row.grid(row=0, column=0, sticky="ew")
        ttk.Label(row, text="Sample:", style="Dim.TLabel").pack(side="left")
        self.sw_pick = Swatch(row, self.iso.pick_rgb, size=28)
        self.sw_pick.pack(side="left", padx=6)
        self.lbl_pick = ttk.Label(row, text="", style="Val.TLabel")
        self.lbl_pick.pack(side="left")
        ttk.Button(row, text="Choose…", width=8,
                   command=self.choose_pick_color).pack(side="right")


        ttk.Label(box, text="Click texture to sample · or pick a detected color:",
                  style="Dim.TLabel").grid(row=1, column=0, sticky="w", pady=(5, 3))

        self.pal_frame = ttk.Frame(box, style="Card.TFrame")
        self.pal_frame.grid(row=2, column=0, sticky="ew", pady=(0, 6))

        mrow = ttk.Frame(box, style="Card.TFrame")
        mrow.grid(row=3, column=0, sticky="ew", pady=(0, 5))
        ttk.Label(mrow, text="Match:", style="Dim.TLabel").pack(side="left", padx=(0, 6))
        for text, val in (("Exact Shade", "hsv"), ("All Paint Tones", "hue"),
                          ("RGB", "rgb")):
            ttk.Radiobutton(mrow, text=text, value=val, variable=self.v_mode,
                            command=self.on_params_changed).pack(side="left", padx=(0, 6))

        grid = ttk.Frame(box, style="Card.TFrame")
        grid.grid(row=4, column=0, sticky="ew")
        grid.columnconfigure(1, weight=1)
        cb = self.on_params_changed
        self.sc_hue = slider_row(grid, "Color range", self.v_hue_tol, 0, 90, 0,
                                 command=cb, unit="°")[0]
        self.sc_sat = slider_row(grid, "Saturation tol", self.v_sat_tol, 0, 100, 1,
                                 command=cb, unit="%")[0]
        self.sc_val = slider_row(grid, "Brightness tol", self.v_val_tol, 0, 100, 2,
                                 command=cb, unit="%")[0]
        self.sc_rgb = slider_row(grid, "RGB range", self.v_rgb_tol, 0, 100, 3,
                                 command=cb, unit="%")[0]
        slider_row(grid, "Edge softness", self.v_soft, 0, 150, 4, command=cb, unit="%")

        crow = ttk.Frame(box, style="Card.TFrame")
        crow.grid(row=5, column=0, sticky="ew", pady=(5, 0))
        ttk.Checkbutton(crow, text="Clicked patch only",
                        variable=self.v_contig,
                        command=self.on_params_changed).pack(side="left")
        ttk.Checkbutton(crow, text="Advanced…",
                        variable=self.v_show_adv_iso,
                        command=self._toggle_adv_iso).pack(side="right")

        self.adv_iso_frame = ttk.Frame(box, style="Card.TFrame")
        self.adv_iso_frame.grid(row=6, column=0, sticky="ew", pady=(6, 0))
        self.adv_iso_frame.columnconfigure(1, weight=1)
        slider_row(self.adv_iso_frame, "Min saturation", self.v_min_sat, 0, 60, 0, command=cb, unit="%")
        slider_row(self.adv_iso_frame, "Blur edge", self.v_feather, 0, 12, 1, command=cb,
                   fmt="{:.1f}", unit="px")
        slider_row(self.adv_iso_frame, "Expand/shrink", self.v_grow, -8, 8, 2, command=cb,
                   fmt="{:+.0f}", unit="px")
        slider_row(self.adv_iso_frame, "Protect darks", self.v_shadow, 0, 60, 3, command=cb, unit="%")
        slider_row(self.adv_iso_frame, "Protect lights", self.v_highl, 0, 60, 4, command=cb, unit="%")
        ttk.Checkbutton(self.adv_iso_frame, text="Invert selection", variable=self.v_invert,
                        command=self.on_params_changed).grid(row=5, column=0, columnspan=3, sticky="w", pady=(3, 0))
        self.adv_iso_frame.grid_remove()

        self.lbl_sel = ttk.Label(box, textvariable=self.v_selinfo, style="Val.TLabel")
        self.lbl_sel.grid(row=7, column=0, sticky="w", pady=(5, 0))

    def _build_recolor(self, parent):
        box = ttk.Labelframe(parent, text=" 2 · NEW COLOR & FINISH ", padding=8)
        box.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        mrow = ttk.Frame(box, style="Card.TFrame")
        mrow.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        ttk.Radiobutton(mrow, text="Hue Shift", value="shift",
                        variable=self.v_rmode,
                        command=self.on_params_changed).pack(side="left")
        ttk.Radiobutton(mrow, text="Solid Paint Color", value="replace",
                        variable=self.v_rmode,
                        command=self.on_params_changed).pack(side="left", padx=(10, 0))


        trow = ttk.Frame(box, style="Card.TFrame")
        trow.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        ttk.Label(trow, text="Target:", style="Dim.TLabel").pack(side="left")
        self.sw_target = Swatch(trow, self.rec.target_rgb, size=28,
                                command=lambda rgb: self.choose_target_color())
        self.sw_target.pack(side="left", padx=6)
        self.lbl_target = ttk.Label(trow, text="", style="Val.TLabel")
        self.lbl_target.pack(side="left")
        ttk.Button(trow, text="Random", width=8,
                   command=self.randomize_active_color).pack(side="right", padx=(4, 0))
        ttk.Button(trow, text="Choose…", width=8,
                   command=self.choose_target_color).pack(side="right")


        quick = ttk.Frame(box, style="Card.TFrame")
        quick.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        presets = [
            ("#c81f1f", "red"), ("#1f4fc8", "blue"), ("#16a34a", "green"),
            ("#f4b400", "yellow"), ("#ff6a00", "orange"), ("#8b2fc9", "purple"),
            ("#17bec9", "cyan"), ("#ff4fa3", "pink"), ("#f2f2f2", "white"),
            ("#8a8f98", "silver"), ("#1c1f24", "black"), ("#6b4a2a", "bronze"),
        ]
        for i, (hx, _name) in enumerate(presets):
            rgb = tuple(int(hx[j:j + 2], 16) for j in (1, 3, 5))
            sw = Swatch(quick, rgb, size=20, command=self.set_target_rgb)
            sw.grid(row=i // 12, column=i % 12, padx=1, pady=1)

        grid = ttk.Frame(box, style="Card.TFrame")
        grid.grid(row=3, column=0, sticky="ew")
        grid.columnconfigure(1, weight=1)
        cb = self.on_params_changed
        slider_row(grid, "Hue shift", self.v_hue_shift, -180, 180, 0, command=cb,
                   fmt="{:+.0f}", unit="°")
        slider_row(grid, "Saturation", self.v_sat, 0, 300, 1, command=cb, unit="%")
        slider_row(grid, "Brightness", self.v_bright, -100, 100, 2, command=cb,
                   fmt="{:+.0f}")
        slider_row(grid, "Contrast", self.v_contrast, -100, 100, 3, command=cb,
                   fmt="{:+.0f}")
        slider_row(grid, "Opacity", self.v_strength, 0, 100, 4, command=cb, unit="%")

        ttk.Checkbutton(box, text="Keep car shading, reflections & panel gaps",
                        variable=self.v_preserve,
                        command=self.on_params_changed).grid(
            row=4, column=0, sticky="w", pady=(5, 0))

    def _build_actions(self, parent):
        # The single GENERATE button lives in the top bar of the main window
        # (CarStudio) and drives every enabled tab at once.
        self.btn_generate_all = None

    # ------------------------------------------------------- livery builder ui
    def _build_livery_panel(self, parent):
        self._pattern_labels = [lbl for _k, lbl in PATTERNS]
        self._pattern_by_label = {lbl: key for key, lbl in PATTERNS}

        box = ttk.Labelframe(parent, text=" DECAL & TEXT LAYERS ", padding=8)
        box.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        box.columnconfigure(0, weight=1)

        wrap = ttk.Frame(box, style="Card.TFrame")
        wrap.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        wrap.columnconfigure(0, weight=1)
        self.lst_decals = tk.Listbox(
            wrap, bg=BG3, fg=FG, selectbackground=ACCENT,
            selectforeground="#071019", highlightthickness=0, bd=0,
            activestyle="none", exportselection=False, font=("Consolas", 8),
            height=5)
        self.lst_decals.grid(row=0, column=0, sticky="ew")
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.lst_decals.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.lst_decals.configure(yscrollcommand=sb.set)
        self.lst_decals.bind("<<ListboxSelect>>", lambda e: self.on_decal_selected())

        add = ttk.Frame(box, style="Card.TFrame")
        add.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        add.columnconfigure(0, weight=1)
        add.columnconfigure(1, weight=1)
        add.columnconfigure(2, weight=1)
        ttk.Button(add, text="+ Text", style="Accent.TButton",
                   command=self.add_text_decal).grid(row=0, column=0, sticky="ew",
                                                     padx=(0, 2))
        ttk.Button(add, text="+ Pattern", style="Accent.TButton",
                   command=self.add_pattern_decal).grid(row=0, column=1,
                                                        sticky="ew", padx=1)
        ttk.Button(add, text="+ Sticker PNG", style="Accent.TButton",
                   command=self.add_sticker_decal).grid(row=0, column=2,
                                                        sticky="ew", padx=(2, 0))

        btns = ttk.Frame(box, style="Card.TFrame")
        btns.grid(row=2, column=0, sticky="ew")
        for c in range(4):
            btns.columnconfigure(c, weight=1)
        ttk.Button(btns, text="Clone", command=self.clone_decal).grid(
            row=0, column=0, sticky="ew", padx=(0, 2))
        ttk.Button(btns, text="Up", command=lambda: self.move_decal(-1)).grid(
            row=0, column=1, sticky="ew", padx=1)
        ttk.Button(btns, text="Down", command=lambda: self.move_decal(1)).grid(
            row=0, column=2, sticky="ew", padx=1)
        ttk.Button(btns, text="Del", command=self.delete_decal).grid(
            row=0, column=3, sticky="ew", padx=(2, 0))

        meta = ttk.Frame(box, style="Card.TFrame")
        meta.grid(row=3, column=0, sticky="ew", pady=(5, 0))
        ttk.Checkbutton(meta, text="On", variable=self.v_dec_enabled,
                        command=self.on_decal_changed).pack(side="left")
        ttk.Label(meta, text="Name:", style="Dim.TLabel").pack(side="left",
                                                               padx=(8, 4))
        ttk.Entry(meta, textvariable=self.v_dec_name, width=14).pack(
            side="left", fill="x", expand=True)
        self.v_dec_name.trace_add("write", lambda *_: self.on_decal_changed())

        # ---------------------------------------------------------- text box
        self.box_text = ttk.Labelframe(parent, text=" TEXT OPTIONS ", padding=8)
        self.box_text.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.box_text.columnconfigure(0, weight=1)
        ent = ttk.Entry(self.box_text, textvariable=self.v_dec_text)
        ent.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        self.v_dec_text.trace_add("write", lambda *_: self.on_decal_changed())

        frow = ttk.Frame(self.box_text, style="Card.TFrame")
        frow.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        frow.columnconfigure(0, weight=1)
        self.cb_font = ttk.Combobox(frow, textvariable=self.v_dec_font,
                                    state="readonly", values=[], height=20)
        self.cb_font.grid(row=0, column=0, sticky="ew")
        self.cb_font.bind("<<ComboboxSelected>>", lambda e: self.on_font_chosen())
        ttk.Button(frow, text="Font…", width=6, command=self.browse_font).grid(
            row=0, column=1, padx=(4, 0))


        tgrid = ttk.Frame(self.box_text, style="Card.TFrame")
        tgrid.grid(row=2, column=0, sticky="ew")
        tgrid.columnconfigure(1, weight=1)
        cb = self.on_decal_changed
        slider_row(tgrid, "Letter space", self.v_dec_spacing, -20, 80, 0,
                   command=cb, unit="%")
        slider_row(tgrid, "Outline", self.v_dec_outline, 0, 30, 1,
                   command=cb, unit="%")

        orow = ttk.Frame(self.box_text, style="Card.TFrame")
        orow.grid(row=3, column=0, sticky="ew", pady=(5, 0))
        ttk.Label(orow, text="Outline color:", style="Dim.TLabel").pack(side="left")
        self.sw_dec_outline = Swatch(orow, (0, 0, 0), size=24,
                                     command=lambda rgb: self.choose_decal_color("outline"))
        self.sw_dec_outline.pack(side="left", padx=6)
        ttk.Button(orow, text="Choose…", width=8,
                   command=lambda: self.choose_decal_color("outline")).pack(side="right")


        # ------------------------------------------------------- pattern box
        self.box_pattern = ttk.Labelframe(parent, text=" PATTERN & TILING ", padding=8)
        self.box_pattern.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        self.box_pattern.columnconfigure(0, weight=1)
        prow = self.pat_pick_row = ttk.Frame(self.box_pattern, style="Card.TFrame")
        prow.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        prow.columnconfigure(0, weight=1)
        self.cb_pattern = ttk.Combobox(prow, textvariable=self.v_dec_pattern,
                                       state="readonly",
                                       values=self._pattern_labels, height=20)
        self.cb_pattern.grid(row=0, column=0, sticky="ew")
        self.cb_pattern.bind("<<ComboboxSelected>>", lambda e: self.on_decal_changed())
        ttk.Button(prow, text="Shuffle", width=8, command=self.reseed_decal).grid(
            row=0, column=1, padx=(4, 0))


        ttk.Checkbutton(self.box_pattern, text="Tile across the full texture",
                        variable=self.v_dec_tile,
                        command=self.on_decal_changed).grid(row=1, column=0,
                                                            sticky="w")
        pgrid = ttk.Frame(self.box_pattern, style="Card.TFrame")
        pgrid.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        pgrid.columnconfigure(1, weight=1)
        slider_row(pgrid, "Density", self.v_dec_tiles, 1, 24, 0, command=cb)
        slider_row(pgrid, "Scatter", self.v_dec_jitter, 0, 100, 1, command=cb,
                   unit="%")
        slider_row(pgrid, "Rand angle", self.v_dec_rand_rot, 0, 180, 2, command=cb,
                   fmt="±{:.0f}", unit="°")
        slider_row(pgrid, "Rand size", self.v_dec_rand_scale, 0, 75, 3, command=cb,
                   fmt="±{:.0f}", unit="%")
        slider_row(pgrid, "Gap", self.v_dec_gap, -40, 300, 4, command=cb,
                   fmt="{:+.0f}", unit="%")
        ttk.Checkbutton(self.box_pattern, text="Randomly mirror tiles",
                        variable=self.v_dec_rand_flip,
                        command=self.on_decal_changed).grid(row=3, column=0,
                                                            sticky="w", pady=(3, 0))

        # --------------------------------------------------------- sticker box
        self.box_sticker = ttk.Labelframe(parent, text=" STICKER PNG ", padding=8)
        self.box_sticker.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.box_sticker.columnconfigure(0, weight=1)
        self.v_dec_sticker_path = tk.StringVar(value="")
        srow = ttk.Frame(self.box_sticker, style="Card.TFrame")
        srow.grid(row=0, column=0, sticky="ew")
        srow.columnconfigure(0, weight=1)
        ttk.Entry(srow, textvariable=self.v_dec_sticker_path,
                  state="readonly").grid(row=0, column=0, sticky="ew")
        ttk.Button(srow, text="PNG…", width=6,
                   command=self.browse_sticker_png).grid(row=0, column=1, padx=(4, 0))

        ttk.Label(self.box_sticker,
                  text="Tip: Color tints non-white pixels; White leaves PNG colors as-is.",
                  style="Dim.TLabel", wraplength=290, justify="left").grid(
            row=1, column=0, sticky="w", pady=(4, 0))

        # -------------------------------------------------------- common box
        look = ttk.Labelframe(parent, text=" STYLE & POSITION ", padding=8)
        look.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        look.columnconfigure(0, weight=1)

        crow = ttk.Frame(look, style="Card.TFrame")
        crow.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ttk.Label(crow, text="Color:", style="Dim.TLabel").pack(side="left")
        self.sw_dec_color = Swatch(crow, (255, 255, 255), size=24,
                                   command=lambda rgb: self.choose_decal_color("main"))
        self.sw_dec_color.pack(side="left", padx=6)
        ttk.Label(crow, text="2nd:", style="Dim.TLabel").pack(side="left", padx=(6, 0))
        self.sw_dec_color2 = Swatch(crow, (255, 120, 0), size=24,
                                    command=lambda rgb: self.choose_decal_color("second"))
        self.sw_dec_color2.pack(side="left", padx=6)
        ttk.Button(crow, text="Random", width=8,
                   command=self.randomize_decal_colors).pack(side="right")


        quick = ttk.Frame(look, style="Card.TFrame")
        quick.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        for i, hx in enumerate(("#ffffff", "#111111", "#c81f1f", "#ff6a00",
                                "#f4b400", "#16a34a", "#1f4fc8", "#17bec9",
                                "#8b2fc9", "#ff4fa3", "#8a8f98", "#6b4a2a")):
            rgb = tuple(int(hx[j:j + 2], 16) for j in (1, 3, 5))
            Swatch(quick, rgb, size=20,
                   command=lambda c: self.set_decal_color("main", c)).grid(
                row=0, column=i, padx=1)

        ttk.Checkbutton(look, text="Gradient fade (Color → 2nd Color)",
                        variable=self.v_dec_gradient,
                        command=self.on_decal_changed).grid(row=2, column=0,
                                                            sticky="w")

        grid = ttk.Frame(look, style="Card.TFrame")
        grid.grid(row=3, column=0, sticky="ew", pady=(4, 0))
        grid.columnconfigure(1, weight=1)
        slider_row(grid, "Size", self.v_dec_size, 1, 120, 0, command=cb, unit="%")
        slider_row(grid, "Rotation", self.v_dec_rot, -180, 180, 1, command=cb,
                   fmt="{:+.0f}", unit="°")
        slider_row(grid, "Opacity", self.v_dec_opacity, 0, 100, 2, command=cb,
                   unit="%")
        slider_row(grid, "Pos X", self.v_dec_x, 0, 100, 3, command=cb, unit="%")
        slider_row(grid, "Pos Y", self.v_dec_y, 0, 100, 4, command=cb, unit="%")

        hint = ttk.Frame(look, style="Card.TFrame")
        hint.grid(row=4, column=0, sticky="ew", pady=(5, 0))
        ttk.Button(hint, text="Center", width=8,
                   command=self.centre_decal).pack(side="left")
        ttk.Label(hint, text="  Click or drag on texture to place",
                  style="Dim.TLabel").pack(side="left")

        # -------------------------------------------------------------- bake
        bake = ttk.Labelframe(parent, text=" BAKE INTO TEXTURE ", padding=8)
        bake.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        bake.columnconfigure(0, weight=1)
        self.btn_bake = ttk.Button(bake, text="Bake Decals  (Full Resolution)",
                                   style="Accent.TButton", command=self.bake_decals)
        self.btn_bake.grid(row=0, column=0, sticky="ew")
        ttk.Button(bake, text="Random pattern livery",
                   command=self.add_random_livery).grid(row=2, column=0, sticky="ew",
                                                        pady=(5, 0))
        ttk.Label(bake, textvariable=self.v_livinfo, style="Dim.TLabel",
                  wraplength=300, justify="left").grid(row=1, column=0,
                                                       sticky="w", pady=(5, 0))
        self.btn_hires = tk.Button(
            bake, text=f"Save selected texture DDS  {HIRES}x{HIRES}",
            command=self.save_hires_dds, bg="#16a34a", fg="#ffffff",
            activebackground="#22c55e", activeforeground="#ffffff",
            font=("Segoe UI Semibold", 10), relief="flat", pady=5, cursor="hand2")
        self.btn_hires.grid(row=3, column=0, sticky="ew", pady=(8, 0))
    # ---------------------------------------------------- livery builder data
    def _current_decals(self) -> list:
        if self.doc is None:
            return []
        return self.tex_decals.setdefault(self.doc.name, [])

    def drop_auto_decals(self) -> int:
        """Remove the decals the random-colour GENERATE adds on its own
        ('Rand n' patterns and the 'Weed tile') from every texture, so a
        later non-random build never bakes them in again."""
        n = 0
        for lst in self.tex_decals.values():
            keep = [d for d in lst
                    if not (d.name.startswith("Rand ") or d.name == "Weed tile")]
            n += len(lst) - len(keep)
            lst[:] = keep
        if n:
            try:
                self._refresh_decal_listbox()
            except Exception:
                pass
        return n

    def _active_decal(self) -> Decal | None:
        decals = self._current_decals()
        if not decals:
            return None
        self.active_decal_idx = max(0, min(len(decals) - 1, self.active_decal_idx))
        return decals[self.active_decal_idx]

    def _refresh_decal_listbox(self):
        decals = self._current_decals()
        self.lst_decals.delete(0, "end")
        for dec in decals:
            self.lst_decals.insert("end", dec.summary)
        if decals:
            idx = max(0, min(len(decals) - 1, self.active_decal_idx))
            self.lst_decals.selection_clear(0, "end")
            self.lst_decals.selection_set(idx)
            self.lst_decals.see(idx)
        self._update_livery_boxes()

    def _update_livery_boxes(self):
        dec = self._active_decal()
        kind = dec.kind if dec else "text"
        if kind == "text":
            self.box_text.grid()
            self.box_pattern.grid_remove()
            self.box_sticker.grid_remove()
        elif kind == "sticker":
            # a PNG sticker can be tiled too: the tiling controls show for it,
            # without the pattern-shape picker
            self.box_text.grid_remove()
            self.box_sticker.grid()
            self.box_pattern.grid()
            self.pat_pick_row.grid_remove()
            self.box_pattern.configure(text=" TILE THE PNG ")
        else:
            self.box_text.grid_remove()
            self.box_pattern.grid()
            self.pat_pick_row.grid()
            self.box_pattern.configure(text=" PATTERN & TILING ")
            self.box_sticker.grid_remove()

        self._update_hires_btn()
        bakeable = any(d.enabled for d in self._current_decals())
        try:
            self.btn_bake.configure(
                state="normal" if (bakeable and self.doc is not None)
                else "disabled")
        except tk.TclError:
            pass


    def _ensure_fonts(self):
        if getattr(self, "_fonts_loaded", False):
            return
        self.set_status("reading the fonts on this machine…")
        self.update_idletasks()
        fonts = list_system_fonts()
        self.cb_font.configure(values=[lbl for lbl, _p in fonts])
        self._font_paths = dict(fonts)
        self._fonts_loaded = True
        self.set_status(f"{len(fonts)} fonts available for livery text", OK_C)

    def _load_decal_into_ui(self, dec: Decal | None):
        self._syncing_decal = True
        try:
            if dec is None:
                self.v_dec_name.set("")
                self.v_dec_text.set("")
                return
            self.v_dec_name.set(dec.name)
            self.v_dec_enabled.set(dec.enabled)
            self.v_dec_text.set(dec.text)
            self.v_dec_font.set(dec.font_label or os.path.basename(dec.font_path))
            self.v_dec_spacing.set(dec.spacing)
            self.v_dec_outline.set(dec.outline)
            self.v_dec_pattern.set(dict(PATTERNS).get(dec.pattern, PATTERNS[0][1]))
            self.v_dec_tile.set(dec.tile)
            self.v_dec_tiles.set(float(dec.tile_count))
            self.v_dec_gap.set(float(getattr(dec, "gap", 0.0)))
            self.v_dec_jitter.set(dec.jitter)
            self.v_dec_rand_rot.set(dec.rand_rot)
            self.v_dec_rand_scale.set(dec.rand_scale)
            self.v_dec_rand_flip.set(dec.rand_flip)
            self.v_dec_gradient.set(dec.gradient)
            self.v_dec_size.set(dec.size * 100.0)
            self.v_dec_rot.set(dec.rotation)
            self.v_dec_opacity.set(dec.opacity)
            self.v_dec_x.set(dec.x * 100.0)
            self.v_dec_y.set(dec.y * 100.0)
            self.v_dec_sticker_path.set(dec.sticker_path or "")
            self.sw_dec_color.set_rgb(dec.color)
            self.sw_dec_color2.set_rgb(dec.color2)
            self.sw_dec_outline.set_rgb(dec.outline_color)
        finally:
            self._syncing_decal = False
        self._update_livery_boxes()

    def _gather_decal(self):
        dec = self._active_decal()
        if dec is None or self._syncing_decal:
            return None
        name = self.v_dec_name.get().strip()
        if name:
            dec.name = name
        dec.enabled = bool(self.v_dec_enabled.get())
        dec.text = self.v_dec_text.get()
        dec.spacing = float(self.v_dec_spacing.get())
        dec.outline = float(self.v_dec_outline.get())
        dec.pattern = self._pattern_by_label.get(self.v_dec_pattern.get(),
                                                 dec.pattern)
        dec.tile = bool(self.v_dec_tile.get())
        dec.tile_count = int(round(self.v_dec_tiles.get()))
        dec.gap = float(self.v_dec_gap.get())
        dec.jitter = float(self.v_dec_jitter.get())
        dec.rand_rot = float(self.v_dec_rand_rot.get())
        dec.rand_scale = float(self.v_dec_rand_scale.get())
        dec.rand_flip = bool(self.v_dec_rand_flip.get())
        dec.gradient = bool(self.v_dec_gradient.get())
        dec.size = max(0.005, float(self.v_dec_size.get()) / 100.0)
        dec.rotation = float(self.v_dec_rot.get())
        dec.opacity = float(self.v_dec_opacity.get())
        dec.x = float(self.v_dec_x.get()) / 100.0
        dec.y = float(self.v_dec_y.get()) / 100.0
        return dec

    # ------------------------------------------------- livery builder actions
    def on_decal_changed(self):
        if self._syncing_decal:
            return
        if self._gather_decal() is None:
            return
        idx = self.active_decal_idx
        decals = self._current_decals()
        if 0 <= idx < len(decals):
            self.lst_decals.delete(idx)
            self.lst_decals.insert(idx, decals[idx].summary)
            self.lst_decals.selection_set(idx)
        self._update_livery_boxes()
        self.schedule_livery()

    def on_decal_selected(self):
        sel = self.lst_decals.curselection()
        if not sel:
            return
        self.active_decal_idx = sel[0]
        self._load_decal_into_ui(self._active_decal())
        self.schedule_livery()

    def _add_decal(self, dec: Decal):
        if self.doc is None:
            self.set_status("open a texture first", WARN_C)
            return
        decals = self._current_decals()
        decals.append(dec)
        self.active_decal_idx = len(decals) - 1
        self._refresh_decal_listbox()
        self._load_decal_into_ui(dec)
        self.schedule_livery()
        self.set_status(f"added {dec.name} — click the texture to place it", OK_C)

    def add_text_decal(self):
        self._ensure_fonts()
        n = sum(1 for d in self._current_decals() if d.kind == "text") + 1
        path = default_font_path()
        label = next((lbl for lbl, p in (self._font_paths or {}).items()
                      if p == path), os.path.basename(path))
        self._add_decal(Decal(kind="text", name=f"Text {n}", text="TEAM",
                              font_path=path, font_label=label,
                              color=(255, 255, 255), outline=6.0,
                              outline_color=(16, 16, 16), size=0.18,
                              x=0.5, y=0.5))

    def add_pattern_decal(self):
        n = sum(1 for d in self._current_decals() if d.kind == "pattern") + 1
        key = self._pattern_by_label.get(self.v_dec_pattern.get(), PATTERNS[0][0])
        label = dict(PATTERNS).get(key, key)
        self._add_decal(Decal(kind="pattern", name=f"{label[:10]} {n}",
                              pattern=key, color=(60, 190, 80),
                              color2=(240, 140, 30), size=0.22,
                              jitter=35.0,
                              rand_rot=45.0, rand_scale=25.0, rand_flip=True,
                              seed=random.randint(1, 9999), x=0.5, y=0.5))

    def add_weed_tile(self):
        """Tiled weed-leaf pattern across the whole open texture (replaces the
        previous 'Weed tile'); baked by Generate."""
        if self.doc is None:
            return False
        decals = self._current_decals()
        decals[:] = [d for d in decals if d.name != "Weed tile"]
        decals.append(Decal(
            kind="pattern", name="Weed tile", pattern=random.choice(LEAF_PATTERNS),
            color=(60, 190, 80), color2=(20, 120, 40), gradient=True,
            size=0.07, tile=True, tile_count=12, jitter=30.0,
            rand_rot=45.0, rand_scale=20.0, rand_flip=True, opacity=90.0,
            seed=random.randint(1, 99999), x=0.5, y=0.5))
        self.active_decal_idx = len(decals) - 1
        self._refresh_decal_listbox()
        self._load_decal_into_ui(self._active_decal())
        self.schedule_livery()
        return True

    def add_random_livery(self, count=None) -> int:
        """Replace earlier 'Rand n' elements on this texture with a fresh set
        of random patterns (random shapes, colours, sizes, places, tiling).
        They are baked into new DDS by Generate / Save as new car."""
        if self.doc is None:
            self.set_status("open a texture first", WARN_C)
            return 0
        decals = self._current_decals()
        decals[:] = [d for d in decals if not d.name.startswith("Rand ")]
        n = count or random.randint(4, 7)
        used = []
        for i in range(n):
            c1 = random_vibrant_rgb(avoid=used)
            used.append(c1)
            # first pattern is always a leaf; about half of the rest are leaves too
            if i == 0 or random.random() < 0.5:
                pat = random.choice(LEAF_PATTERNS)
            else:
                pat = random.choice(PATTERNS)[0]
            decals.append(Decal(
                kind="pattern", name=f"Rand {i + 1}",
                pattern=pat,
                color=c1, color2=random_vibrant_rgb(avoid=[c1]),
                gradient=random.random() < 0.4,
                size=0.25,                      # fixed size
                x=random.uniform(0.1, 0.9), y=random.uniform(0.1, 0.9),
                rotation=random.uniform(0, 360),
                opacity=random.uniform(65, 100),
                tile=True, tile_count=6,        # fixed density
                jitter=random.uniform(20, 60), rand_rot=random.uniform(15, 90),
                rand_scale=random.uniform(10, 40), rand_flip=random.random() < 0.5,
                seed=random.randint(1, 9999)))
        self.active_decal_idx = len(decals) - 1
        self._refresh_decal_listbox()
        self._load_decal_into_ui(self._active_decal())
        self.schedule_livery()
        self.set_status(f"added {n} random pattern element(s) to {self.doc.name}", OK_C)
        return n

    def add_sticker_decal(self):
        if self.doc is None:
            self.set_status("open a texture first", WARN_C)
            return
        path = filedialog.askopenfilename(
            parent=self, title="Select a sticker PNG",
            filetypes=[("PNG images", "*.png"), ("Image files", "*.png *.jpg *.jpeg *.webp *.tga"),
                       ("All files", "*.*")])
        if not path:
            return
        if load_sticker_rgba(path) is None:
            messagebox.showerror("Sticker PNG", f"Could not load sticker image:\n{path}",
                                   parent=self)
            return
        n = sum(1 for d in self._current_decals() if d.kind == "sticker") + 1
        stem = os.path.splitext(os.path.basename(path))[0]
        self._add_decal(Decal(kind="sticker", name=f"{stem[:10]} {n}",
                              sticker_path=path, color=(255, 255, 255),
                              color2=(255, 120, 0), size=0.25,
                              x=0.5, y=0.5))

    def browse_sticker_png(self):
        dec = self._active_decal()
        if dec is None:
            return
        path = filedialog.askopenfilename(
            parent=self, title="Select a sticker PNG",
            filetypes=[("PNG images", "*.png"), ("Image files", "*.png *.jpg *.jpeg *.webp *.tga"),
                       ("All files", "*.*")])
        if not path:
            return
        if load_sticker_rgba(path) is None:
            messagebox.showerror("Sticker PNG", f"Could not load sticker image:\n{path}",
                                   parent=self)
            return
        dec.sticker_path = path
        self.v_dec_sticker_path.set(path)
        self._refresh_decal_listbox()
        self.schedule_livery()

    def clone_decal(self):
        dec = self._active_decal()
        if dec is None:
            return
        copy_dec = dec.clone(f"{dec.name} copy")
        copy_dec.x = min(0.95, dec.x + 0.06)
        copy_dec.y = min(0.95, dec.y + 0.06)
        decals = self._current_decals()
        decals.insert(self.active_decal_idx + 1, copy_dec)
        self.active_decal_idx += 1
        self._refresh_decal_listbox()
        self._load_decal_into_ui(copy_dec)
        self.schedule_livery()

    def move_decal(self, delta: int):
        decals = self._current_decals()
        i = self.active_decal_idx
        j = i + delta
        if not decals or not (0 <= i < len(decals)) or not (0 <= j < len(decals)):
            return
        decals[i], decals[j] = decals[j], decals[i]
        self.active_decal_idx = j
        self._refresh_decal_listbox()
        self.schedule_livery()

    def delete_decal(self):
        decals = self._current_decals()
        i = self.active_decal_idx
        if not decals or not (0 <= i < len(decals)):
            return
        gone = decals.pop(i)
        self.active_decal_idx = max(0, i - 1)
        self._refresh_decal_listbox()
        self._load_decal_into_ui(self._active_decal())
        self.schedule_livery()
        self.set_status(f"removed {gone.name}")

    def reseed_decal(self):
        dec = self._active_decal()
        if dec is None:
            return
        dec.seed = random.randint(1, 99999)
        self.schedule_livery()

    def set_decal_color(self, which: str, rgb):
        dec = self._active_decal()
        if dec is None:
            return
        rgb = tuple(int(c) for c in rgb[:3])
        if which == "main":
            dec.color = rgb
            self.sw_dec_color.set_rgb(rgb)
        elif which == "second":
            dec.color2 = rgb
            self.sw_dec_color2.set_rgb(rgb)
        else:
            dec.outline_color = rgb
            self.sw_dec_outline.set_rgb(rgb)
        self.schedule_livery()

    def choose_decal_color(self, which: str):
        dec = self._active_decal()
        if dec is None:
            return
        cur = {"main": dec.color, "second": dec.color2}.get(which, dec.outline_color)
        res = colorchooser.askcolor(color=hex_of(cur), parent=self,
                                    title="Livery colour")
        if res and res[0]:
            self.set_decal_color(which, tuple(int(c) for c in res[0]))

    def randomize_decal_colors(self):
        dec = self._active_decal()
        if dec is None:
            return
        c1 = random_vibrant_rgb()
        self.set_decal_color("main", c1)
        self.set_decal_color("second", random_vibrant_rgb(avoid=[c1]))

    def centre_decal(self):
        if self._active_decal() is None:
            return
        self.v_dec_x.set(50.0)
        self.v_dec_y.set(50.0)

    def on_font_chosen(self):
        dec = self._active_decal()
        if dec is None:
            return
        label = self.v_dec_font.get()
        path = (self._font_paths or {}).get(label)
        if path:
            dec.font_label = label
            dec.font_path = path
            self.schedule_livery()

    def browse_font(self):
        path = filedialog.askopenfilename(
            parent=self, title="Pick a font file",
            filetypes=[("Font files", "*.ttf *.otf *.ttc"), ("All files", "*.*")])
        if not path:
            return
        dec = self._active_decal()
        if dec is None:
            return
        try:
            label = " ".join(x for x in ImageFont.truetype(path, 16).getname() if x)
        except Exception:
            messagebox.showerror("Font", f"Pillow cannot use\n{path}", parent=self)
            return
        self._font_paths = dict(self._font_paths or {})
        self._font_paths[label] = path
        self.cb_font.configure(values=sorted(self._font_paths))
        self.v_dec_font.set(label)
        dec.font_label, dec.font_path = label, path
        self.schedule_livery()

    def livery_drag(self, x: int, y: int):
        """Dragging on the livery canvas moves the active decal smoothly at 144 Hz."""
        dec = self._active_decal()
        if dec is None or self.doc is None or dec.tile:
            return
        pw = max(1, self.doc.proxy.shape[1])
        ph = max(1, self.doc.proxy.shape[0])
        self._syncing_decal = True
        try:
            self.v_dec_x.set(max(0.0, min(100.0, x / pw * 100.0)))
            self.v_dec_y.set(max(0.0, min(100.0, y / ph * 100.0)))
        finally:
            self._syncing_decal = False
        dec.x = max(0.0, min(1.0, x / pw))
        dec.y = max(0.0, min(1.0, y / ph))
        self.schedule_livery()

    def livery_click(self, x: int, y: int):
        """Clicking the livery canvas drops the selected element there."""
        dec = self._active_decal()
        if dec is None or self.doc is None:
            self.hover_at((x, y))
            return
        pw = max(1, self.doc.proxy.shape[1])
        ph = max(1, self.doc.proxy.shape[0])
        self._syncing_decal = True
        try:
            self.v_dec_x.set(max(0.0, min(100.0, x / pw * 100.0)))
            self.v_dec_y.set(max(0.0, min(100.0, y / ph * 100.0)))
        finally:
            self._syncing_decal = False
        dec.x = max(0.0, min(1.0, x / pw))
        dec.y = max(0.0, min(1.0, y / ph))
        self.schedule_livery()
        self.set_status(f"{dec.name} placed at {dec.x * 100:.0f}%, "
                        f"{dec.y * 100:.0f}%")

    # ---------------------------------------------------- livery builder view
    def _livery_visible(self) -> bool:
        try:
            return self.nb.index(self.nb.select()) == self.livery_tab
        except Exception:
            return False

    def schedule_livery(self):
        if self._livery_job is not None:
            try:
                self.after_cancel(self._livery_job)
            except Exception:
                pass
        self._livery_job = self.after(DEBOUNCE_MS, self.refresh_livery)

    def refresh_livery(self):
        self._livery_job = None
        if self.doc is None:
            self.liv_viewer.set_image(None)
            self.v_livinfo.set("no texture loaded")
            self._livery_dirty = False
            return
        if not self._livery_visible():
            self._livery_dirty = True
            return
        self._livery_dirty = False
        decals = self._current_decals()
        base = self._live_rgba if self._live_rgba is not None else self.doc.proxy
        try:
            layer = render_decal_layer(decals, base.shape[1], base.shape[0])
            shown = composite_decal_layer(base, layer)
            self.liv_viewer.set_image(
                Image.fromarray(shown, "RGBA").convert("RGB"), keep_view=True)
        except Exception as exc:
            traceback.print_exc()
            self.liv_viewer.set_image(
                Image.fromarray(base, "RGBA").convert("RGB"), keep_view=True)
            self.set_status(f"livery preview failed: {exc}", ERR_C)
            return
        n = sum(1 for d in decals if d.enabled)
        self.v_livinfo.set(
            f"{n} element(s) on {self.doc.name} — {self.doc.width}x"
            f"{self.doc.height}; preview is the {int(self.doc.proxy_scale * 100)}% "
            f"proxy, baking uses full resolution")

    def _update_hires_btn(self):
        """The 6000x6000 save only works while the Livery & Decals tab is open."""
        try:
            on = self._livery_visible() and self.doc is not None and self.skin is not None
            self.btn_hires.configure(state="normal" if on else "disabled")
        except (tk.TclError, AttributeError):
            pass

    def save_hires_dds(self):
        """Save the SELECTED texture (with its edits and any enabled livery
        elements) into the selected skin as a HIRES x HIRES DDS.  Decals are
        drawn at the full size, so text and patterns stay sharp.  Only allowed
        while the Livery & Decals tab is open."""
        if not self._livery_visible():
            self.set_status("open the Livery & Decals tab to save a "
                            f"{HIRES}x{HIRES} DDS", WARN_C)
            return
        if self.doc is None or self.skin is None or self._busy:
            self.set_status("pick a car, a skin and a texture first", WARN_C)
            return
        self._gather_decal()
        decals = [d for d in self._current_decals() if d.enabled]
        exact = resolve_detected_filename(self.skin.path, self.doc.name)
        stem = os.path.splitext(exact)[0]
        target = os.path.join(self.skin.path, stem + ".dds")
        fmt = self.doc.src_format if self.doc.ext == ".dds" else "DXT5"
        if not messagebox.askyesno(
                f"Save {HIRES}x{HIRES} DDS",
                f"Write {stem}.dds at {HIRES} x {HIRES} into skin\n{self.skin.folder}?\n\n"
                f"{len(decals)} livery element(s) are drawn in at full size.\n"
                "The existing file is copied to .acss-backup first.\n"
                "This is large (about 50 MB) and takes a while.", parent=self):
            return
        self._busy = True
        self.config(cursor="watch")
        self.progress.configure(value=0)
        try:
            S = HIRES
            self.set_status(f"building {S}x{S} texture…")
            self.update_idletasks()
            # a sheet the game tints with a detail texture: repainted texels
            # (and the livery drawn below) get alpha 255 to show at full colour
            dp = self._detail_paint(os.path.basename(target))
            full = self.doc.full
            if dp is not None:
                full, _n = dp.unmask(full, self._edit_base(exact))
            base = resize_rgba(Image.fromarray(full, "RGBA"), (S, S))
            lum = (self.doc.full[..., 0] * 0.299 + self.doc.full[..., 1] * 0.587
                   + self.doc.full[..., 2] * 0.114) / 255.0
            med = float(np.median(lum))
            if decals:
                self.set_status(f"drawing {len(decals)} livery element(s) at {S}x{S}…")
                self.update_idletasks()
                layers = render_decal_layer(decals, S, S)
                out = Image.new("RGBA", (S, S))
                band = 400
                for y0 in range(0, S, band):
                    y1 = min(S, y0 + band)
                    strip = np.asarray(base.crop((0, y0, S, y1)), dtype=np.uint8)
                    cut = (layers[0].crop((0, y0, S, y1)), layers[1].crop((0, y0, S, y1)))
                    res = composite_decal_layer(strip, cut, med_lum=med)
                    out.paste(Image.fromarray(res, "RGBA"), (0, y0))
                    self.progress.configure(value=y1 / S * 70)
                    self.update_idletasks()
                if dp is not None:
                    arr, _n = dp.raise_alpha(np.asarray(out, dtype=np.uint8),
                                             decal_coverage(layers, S))
                    out = Image.fromarray(arr, "RGBA")
                    del arr
                base = out
                del layers
            self.set_status(f"compressing {S}x{S} DDS (this takes a moment)…")
            self.progress.configure(value=80)
            self.update_idletasks()
            old = os.path.join(self.skin.path, exact)
            if os.path.isfile(old) and not os.path.exists(old + ".acss-backup"):
                shutil.copy2(old, old + ".acss-backup")
            written = save_image_like(base, target, fmt)
            self.set_status(f"saved {stem}.dds at {S}x{S} ({written}) into "
                            f"{self.skin.folder}"
                            + (f"  - paint at full colour ({dp.describe()})"
                               if dp is not None else ""), OK_C)
        except MemoryError:
            self.set_status(f"out of memory making the {HIRES}x{HIRES} texture", ERR_C)
        except Exception as exc:
            traceback.print_exc()
            self.set_status(f"{HIRES}x{HIRES} save failed: {exc}", ERR_C)
        finally:
            self.progress.configure(value=0)
            self._busy = False
            self.config(cursor="")
            self.update_buttons()

    def bake_decals(self):
        """Write the decals into the texture's pixels at full resolution."""
        if self.doc is None or self._busy:
            return
        self._gather_decal()
        decals = [d for d in self._current_decals() if d.enabled]
        if not decals:
            self.set_status("no livery elements to bake", WARN_C)
            return
        self._busy = True
        self.config(cursor="watch")
        self.set_status(f"baking {len(decals)} element(s) into {self.doc.name}…")
        self.progress.configure(value=0)
        self.update_idletasks()

        def prog(frac):
            self.progress.configure(value=frac * 100)
            self.update_idletasks()

        try:
            layer = render_decal_layer(decals, self.doc.width, self.doc.height,
                                       progress=prog)
            self.doc.commit(composite_decal_layer(self.doc.full, layer))
            self._stash_current_doc_edit()
            # Write straight into the selected car's selected skin (the
            # original is kept once as <file>.acss-backup).
            wrote = ""
            if self.skin is not None:
                exact = resolve_detected_filename(self.skin.path, self.doc.name)
                target = os.path.join(self.skin.path, exact)
                if os.path.isfile(target) and not os.path.exists(target + ".acss-backup"):
                    shutil.copy2(target, target + ".acss-backup")
                paint_notes = []
                px = self._ready_for_game(exact, self.doc.full, paint_notes)
                save_image_like(to_output_res(Image.fromarray(px, "RGBA")),
                                target, self.doc.src_format)
                self.skin_edits.pop(exact, None)   # already on disk
                wrote = f" and saved into skin {self.skin.folder}"
                if paint_notes:
                    wrote += " (paint at full colour)"
                replace_metal_detail(self.skin.path)
            # They are in the pixels now: switch them off rather than throw
            # them away, so Ctrl+Z and a re-tweak are still possible.
            for dec in decals:
                dec.enabled = False
            self._refresh_decal_listbox()
            self._load_decal_into_ui(self._active_decal())
            self.build_palette(self.doc.palette())
            self._do_recompute()
            self.set_status(
                f"baked {len(decals)} element(s) into {self.doc.name}{wrote} — "
                f"switched off in the list now", OK_C)
        except MemoryError:
            self.set_status("out of memory baking the livery", ERR_C)
        except Exception as exc:
            traceback.print_exc()
            self.set_status(f"bake failed: {exc}", ERR_C)
        finally:
            self.progress.configure(value=0)
            self._busy = False
            self.config(cursor="")
            self.update_buttons()

    def _bind_keys(self):
        # Bound on the window, so the keys work wherever the focus is; each
        # checks that the studio is on screen, so inside AC Car Studio they
        # leave the Widebody tab alone.
        top = self.winfo_toplevel()

        def when_shown(action):
            def handler(event=None):
                if self.winfo_viewable():
                    action(event)
            return handler

        top.bind("<Control-z>", when_shown(lambda e: self.undo()), add="+")
        top.bind("<Control-y>", when_shown(lambda e: self.redo()), add="+")
        top.bind("<Control-s>", when_shown(lambda e: self.save_as_new_skin()),
                 add="+")
        top.bind("<Control-Return>", when_shown(lambda e: self.apply_edit()),
                 add="+")
        top.bind("<F1>", when_shown(lambda e: self.show_help()), add="+")
        top.bind("<f>", when_shown(self._fit_shortcut), add="+")
        top.bind("<Control-f>", when_shown(lambda e: self._focus_car_search()),
                 add="+")

    def _fit_shortcut(self, ev=None):
        """`f` fits the visible canvas — unless a text box has the focus."""
        try:
            focused = self.focus_get()
        except Exception:
            focused = None
        if isinstance(focused, (tk.Entry, tk.Text, tk.Spinbox, tk.Listbox)):
            return
        (self.liv_viewer if self._livery_visible() else self.viewer).fit()

    # ---------------------------------------------------- independent layers
    def _focus_car_search(self):
        """Ctrl+F: put the cursor in the car search box, with its text selected."""
        ent = self.ent_filter
        if ent.get() == getattr(self, "_filter_placeholder", ""):
            ent.delete(0, "end")
            ent.configure(foreground=FG)
        ent.focus_set()
        ent.select_range(0, "end")
        ent.icursor("end")

    def _clear_car_search(self, _event=None):
        """Esc in the car search box: clear it so every car is listed again."""
        self.v_filter.set("")
        return "break"

    def _current_layers(self) -> list[ColorLayer]:
        if self.doc is None:
            return []
        key = self.doc.name
        if key not in self.tex_layers or not self.tex_layers[key]:
            self.tex_layers[key] = [ColorLayer(name="Color 1", enabled=True)]
        return self.tex_layers[key]

    def _active_layer(self) -> ColorLayer | None:
        layers = self._current_layers()
        if not layers:
            return None
        self.active_layer_idx = max(0, min(len(layers) - 1, self.active_layer_idx))
        return layers[self.active_layer_idx]

    def _refresh_layer_listbox(self):
        layers = self._current_layers()
        self.lst_layers.delete(0, "end")
        for idx, ly in enumerate(layers):
            mark = "[ON] " if ly.enabled else "[OFF]"
            r_desc = (f"->{hex_of(ly.rec.target_rgb)}" if ly.rec.mode == "replace"
                      else f"hue{ly.rec.hue_shift:+.0f}°")
            p_desc = hex_of(ly.iso.pick_rgb)
            self.lst_layers.insert("end", f"{mark} {ly.name[:14]:<14} {p_desc} {r_desc}")
        if layers:
            self.active_layer_idx = max(0, min(len(layers) - 1, self.active_layer_idx))
            self.lst_layers.selection_set(self.active_layer_idx)
            self.lst_layers.see(self.active_layer_idx)


    def _load_layer_into_ui(self, ly: ColorLayer):
        self._syncing_vars = True
        try:
            self.iso = ly.iso
            self.rec = ly.rec
            self.v_layer_enabled.set(ly.enabled)
            self.v_layer_name.set(ly.name)

            self.sw_pick.set_rgb(self.iso.pick_rgb)
            h, s, v = self.iso.pick_hsv
            self.lbl_pick.configure(
                text=f"{hex_of(self.iso.pick_rgb)}  h{h * 360:.0f}° "
                     f"s{s * 100:.0f}% v{v * 100:.0f}%")

            self.v_mode.set(self.iso.mode)
            self.v_hue_tol.set(self.iso.hue_tol)
            self.v_sat_tol.set(self.iso.sat_tol)
            self.v_val_tol.set(self.iso.val_tol)
            self.v_rgb_tol.set(self.iso.rgb_tol)
            self.v_min_sat.set(self.iso.min_sat)
            self.v_soft.set(self.iso.softness)
            self.v_feather.set(self.iso.feather)
            self.v_grow.set(self.iso.grow)
            self.v_shadow.set(self.iso.protect_shadows)
            self.v_highl.set(self.iso.protect_highlights)
            self.v_contig.set(self.iso.contiguous)
            self.v_invert.set(self.iso.invert)

            self.v_rmode.set(self.rec.mode)
            self.v_hue_shift.set(self.rec.hue_shift)
            self.v_sat.set(self.rec.saturation)
            self.v_bright.set(self.rec.brightness)
            self.v_contrast.set(self.rec.contrast)
            self.v_strength.set(self.rec.strength)
            self.v_preserve.set(self.rec.preserve_shading)
            self.sw_target.set_rgb(self.rec.target_rgb)
            self.lbl_target.configure(text=hex_of(self.rec.target_rgb))
        finally:
            self._syncing_vars = False

    def on_layer_selected(self):
        if self._syncing_vars:
            return
        sel = self.lst_layers.curselection()
        if not sel:
            return
        layers = self._current_layers()
        if sel[0] >= len(layers):
            return
        self.gather_params()
        self.active_layer_idx = sel[0]
        self._load_layer_into_ui(layers[self.active_layer_idx])
        self.recompute(force=True)

    def on_layer_meta_changed(self):
        if self._syncing_vars:
            return
        ly = self._active_layer()
        if ly is None:
            return
        ly.enabled = bool(self.v_layer_enabled.get())
        new_name = self.v_layer_name.get().strip()
        if new_name:
            ly.name = new_name
        self._refresh_layer_listbox()
        self.recompute()

    def add_color_layer(self):
        if self.doc is None:
            return
        self.gather_params()
        layers = self._current_layers()
        idx = len(layers) + 1
        pick_rgb = self.doc.pixel(self.doc.width // 2, self.doc.height // 2)
        pal = self.doc.palette()
        if pal:
            pick_rgb = pal[min(idx - 1, len(pal) - 1)]
        new_ly = ColorLayer(
            name=f"Color {idx}",
            enabled=True,
            iso=Isolation(pick_rgb=pick_rgb),
            rec=Recolor(target_rgb=random_vibrant_rgb()),
        )
        layers.append(new_ly)
        self.active_layer_idx = len(layers) - 1
        self._load_layer_into_ui(new_ly)
        self._refresh_layer_listbox()
        self.recompute(force=True)
        self.set_status(f"added {new_ly.name} — pick a color and tune it independently", OK_C)

    def clone_color_layer(self):
        ly = self._active_layer()
        if ly is None:
            return
        self.gather_params()
        layers = self._current_layers()
        cloned = ly.clone(new_name=f"{ly.name} copy")
        layers.insert(self.active_layer_idx + 1, cloned)
        self.active_layer_idx += 1
        self._load_layer_into_ui(cloned)
        self._refresh_layer_listbox()
        self.recompute(force=True)
        self.set_status(f"cloned {ly.name} into {cloned.name}", OK_C)

    def move_color_layer(self, delta: int):
        layers = self._current_layers()
        if len(layers) < 2:
            return
        self.gather_params()
        target = self.active_layer_idx + delta
        if not (0 <= target < len(layers)):
            return
        layers[self.active_layer_idx], layers[target] = layers[target], layers[self.active_layer_idx]
        self.active_layer_idx = target
        self._refresh_layer_listbox()
        self.recompute(force=True)

    def delete_color_layer(self):
        layers = self._current_layers()
        if len(layers) <= 1:
            return
        self.gather_params()
        removed = layers.pop(self.active_layer_idx)
        self.active_layer_idx = max(0, min(len(layers) - 1, self.active_layer_idx))
        self._load_layer_into_ui(layers[self.active_layer_idx])
        self._refresh_layer_listbox()
        self.recompute(force=True)
        self.set_status(f"removed {removed.name}", WARN_C)

    # ---------------------------------------------- random color generator
    def randomize_active_color(self):
        """Randomize the active layer's recolor (target color or hue shift)."""
        ly = self._active_layer()
        if ly is None:
            return
        self.gather_params()
        used = [other.rec.target_rgb for i, other in enumerate(self._current_layers())
                if i != self.active_layer_idx]
        new_rgb = random_vibrant_rgb(avoid=used)
        ly.rec.target_rgb = new_rgb
        if ly.rec.mode == "shift":
            ly.rec.mode = "replace"
            ly.rec.hue_shift = 0.0
        else:
            ly.rec.hue_shift = float(random.randint(-150, 150))
        self._load_layer_into_ui(ly)
        self._refresh_layer_listbox()
        self.recompute(force=True)
        self.set_status(f"[{ly.name}] random color -> {hex_of(new_rgb)}", OK_C)

    def randomize_all_colors(self):
        """Randomize the recolor across every layer on the active texture."""
        layers = self._current_layers()
        if not layers:
            return
        self.gather_params()
        used: list[tuple[int, int, int]] = []
        base_h = random.random()
        for idx, ly in enumerate(layers):
            rgb = random_vibrant_rgb(avoid=used, base_hue=(base_h + idx * 0.27) % 1.0)
            used.append(rgb)
            ly.rec.target_rgb = rgb
            ly.rec.mode = "replace"
            ly.rec.hue_shift = 0.0
            ly.enabled = True
        active = self._active_layer()
        if active is not None:
            self._load_layer_into_ui(active)
        self._refresh_layer_listbox()
        self.recompute(force=True)
        self.set_status(
            f"randomized colors for all {len(layers)} layer(s): "
            + ", ".join(hex_of(c) for c in used),
            OK_C,
        )

    def randomize_color_layers(self):
        """Create separate layers from distinct texture colors with random new colors."""
        if self.doc is None:
            return
        pal = self.doc.palette(count=6)
        if not pal:
            self.randomize_all_colors()
            return
        count = min(4, len(pal))
        used: list[tuple[int, int, int]] = []
        base_h = random.random()
        new_layers: list[ColorLayer] = []
        for i in range(count):
            pick = pal[i]
            rand_rgb = random_vibrant_rgb(avoid=used, base_hue=(base_h + i * 0.29) % 1.0)
            used.append(rand_rgb)
            new_layers.append(ColorLayer(
                name=f"Rand {i + 1}",
                enabled=True,
                iso=Isolation(pick_rgb=pick, mode="hsv"),
                rec=Recolor(mode="replace", target_rgb=rand_rgb, preserve_shading=True),
            ))
        self.tex_layers[self.doc.name] = new_layers
        self.active_layer_idx = 0
        self._load_layer_into_ui(new_layers[0])
        self._refresh_layer_listbox()
        self.recompute(force=True)
        self.set_status(
            f"generated {len(new_layers)} random color layers -> "
            + ", ".join(hex_of(c) for c in used),
            OK_C,
        )

    def randomize_each_texture_color(self, colors=None):
        """Create a separate isolated layer for every displayed texture color with a random color.
        colors: optional list of RGB tuples - then those (alternating) are used
        instead of random ones."""
        if self.doc is None:
            return
        # Two colours chosen: they go onto the texture's two most common colours,
        # counted at the texture's source resolution.  Anything else keeps the
        # palette of up to PALETTE_SIZE colours.
        two = bool(colors) and len(colors) == 2
        pal = self.doc.palette_source(count=2) if two else []
        if not pal:
            two = False
            pal = self.doc.palette(count=PALETTE_SIZE)
        if not pal:
            self.randomize_all_colors()
            return

        used_targets: list[tuple[int, int, int]] = []
        base_h = random.random()
        new_layers: list[ColorLayer] = []
        shades = spread_shades(colors, len(pal)) if colors and len(colors) >= 2 and not two else None
        for idx, src_rgb in enumerate(pal):
            if shades:
                # every region gets its own shade, spread evenly between the colours
                rand_rgb = shades[idx]
            elif colors:
                rand_rgb = tuple(colors[idx % len(colors)])
            else:
                rand_rgb = random_vibrant_rgb(
                    avoid=used_targets + [src_rgb],
                    base_hue=(base_h + idx * (0.61803398875)) % 1.0,
                )
            used_targets.append(rand_rgb)
            new_layers.append(ColorLayer(
                name=f"Color {idx + 1} ({hex_of(src_rgb)})",
                enabled=True,
                # wider isolation so whole colour families (their lighter / darker /
                # paler tones) change too, not just one exact shade
                # the two-colour path recolours the whole of each of its two colors,
                # bright ones included; the highlight guard would keep fully lit paint
                iso=Isolation(pick_rgb=src_rgb, mode="hsv", hue_tol=30.0,
                              sat_tol=65.0, val_tol=65.0,
                              protect_highlights=0.0 if two else 4.0),
                rec=Recolor(mode="replace", target_rgb=rand_rgb, preserve_shading=True,
                            full_hs=True),
            ))

        self.tex_layers[self.doc.name] = new_layers
        self.active_layer_idx = 0
        self._load_layer_into_ui(new_layers[0])
        self._refresh_layer_listbox()
        self.recompute(force=True)
        if two:
            msg = (f"applied the 2 colors to the {len(new_layers)} most common colors "
                   f"of {self.doc.name} (counted at source resolution)")
        else:
            msg = f"randomized each of the {len(new_layers)} isolated colors in {self.doc.name}"
        self.set_status(msg, OK_C)

    def randomize_shades_of_two(self):
        """Ask for two colors you pick.  Colored areas of the texture are painted with those
        two colors, each region one of them with its own lightness kept.  Black, gray and
        white areas are blended from the first color (their darkest) to the second (their
        lightest), so every shade of them sits between the two picked colors.  Written as
        an edit, so Undo works."""
        if self.doc is None:
            self.set_status("open a texture first", WARN_C)
            return
        picks = []
        for n in (1, 2):
            c = colorchooser.askcolor(parent=self, title=f"Shades: color {n} of 2")
            if not c or not c[0]:
                return
            picks.append(tuple(int(round(v)) for v in c[0]))
        c1, c2 = picks
        full = self.doc.full
        rgb = full[..., :3]
        paint = rgb.max(axis=2) > DARK_SKIP
        if not paint.any():
            self.set_status(f"no paint pixels to shade in {self.doc.name}", WARN_C)
            return
        chroma = rgb.max(axis=2).astype(np.int32) - rgb.min(axis=2)
        neutral = paint & (chroma <= NEUTRAL_MAX_CHROMA)
        colored = paint & ~neutral
        shaded = full
        if colored.any():
            # palette of the colored areas only, so grays and blacks never take a colored region's place
            only = np.where(colored[..., None], rgb, 0).astype(np.uint8)
            thumb = Image.fromarray(only, "RGB")
            thumb.thumbnail((512, 512))
            regions = dominant_colours(thumb, count=PALETTE_SIZE, skip_dark=DARK_SKIP)
            if regions:
                which = [c1 if k % 2 == 0 else c2 for k in range(len(regions))]
                random.shuffle(which)
                result = shade_regions(full, regions, which)
                if result is not None:
                    shaded = result
        shaded = ramp_neutrals(shaded, full, neutral, c1, c2)
        self._commit_shaded_texture(
            shaded, f"shades of {hex_of(c1)} and {hex_of(c2)} on {self.doc.name}: colored areas "
                    f"take the two colors, black and gray blend between them")

    def randomize_white_color(self):
        """Turn the white parts (white words, markings) of the selected DDS into shades of
        white: the brightest stay white and the darkest fade to the color you pick, so
        the shading of the white parts is kept.  Those parts are also kept on top of
        everything (the same mask as Mask White on Top), so later recolors and generates
        cannot change them.  Nothing else on the texture changes, the texture's colour
        layers are kept, and nothing happens if the texture has no white."""
        if self.doc is None:
            self.set_status("open a texture first", WARN_C)
            return
        c = colorchooser.askcolor(color=hex_of(self._white_end), parent=self,
                                  title=f"White parts of {self.doc.name}: fade to color")
        if not c or not c[0]:
            return
        self._white_end = tuple(int(round(x)) for x in c[0][:3])
        white, values = self._original_white_parts(self._white_end)
        if white is None:
            self.set_status(f"could not read the original {self.doc.name}", ERR_C)
            return
        if not white.any():
            self.set_status(f"no white parts in {self.doc.name} - nothing changed", WARN_C)
            return
        # always on top: these parts keep their shades through every later recolor and generate
        self._apply_top_mask(white, values,
                             f"{int(white.sum())} white pixels on {self.doc.name} faded from "
                             f"white to {hex_of(self._white_end)} and kept on top of everything")

    def _original_white_parts(self, end):
        """(mask, values) for the white parts (white words, markings) of the ORIGINAL file
        of the open texture, at the size the editor holds it.  mask is a bool array;
        values is the new shade of each masked pixel, fading from white to the color
        `end` (see white_to_color).  (None, None) if the file can't be read."""
        src = load_rgba_any(os.path.join(self.skin.path, self.doc.name))
        if src is None:
            return None, None
        h, w = self.doc.full.shape[:2]
        if src.shape[:2] != (h, w):
            # same downsizing the editor uses, so the mask lines up with the saved pixels
            src = np.asarray(resize_rgba(Image.fromarray(src, "RGBA"), (w, h)), dtype=np.uint8)
        rgb = src[..., :3].astype(np.int32)
        white = ((src[..., 3] > 0) & (rgb.min(axis=2) >= WHITE_MIN_CHANNEL)
                 & ((rgb.max(axis=2) - rgb.min(axis=2)) <= WHITE_MAX_SAT))
        if not white.any():
            return white, None
        return white, white_to_color(src[..., :3][white], end)

    def _apply_top_mask(self, white, values, msg: str):
        """Set the `white` parts of the open texture to `values` (one shade per masked
        pixel) on top of everything: recorded so every later save sets them last, and
        set on the open texture now."""
        key = (self.skin.path, resolve_detected_filename(self.skin.path, self.doc.name))
        self.top_masks[key] = (white, values)
        out = self.doc.full.copy()
        out[..., :3][white] = values
        self.doc.commit(out)
        self._stash_current_doc_edit()
        self.recompute(force=True)
        self.set_status(msg, OK_C)

    def mask_white_on_top(self):
        """MASK: put the white parts of the selected DDS on top of everything, shaded
        white to grey as White Color Change does.  The white parts are found in the
        ORIGINAL texture, so they are still found after other recolours, and they are set
        again every time this texture is saved for generation, after every recolour.
        Lasts until the app is closed or the mask is set again."""
        if self.doc is None or self.skin is None:
            self.set_status("open a texture first", WARN_C)
            return
        white, values = self._original_white_parts(self._white_end)
        if white is None:
            self.set_status(f"could not read the original {self.doc.name}", ERR_C)
            return
        if not white.any():
            self.set_status(f"no white parts in {self.doc.name} - nothing masked", WARN_C)
            return
        self._apply_top_mask(white, values,
                             f"{int(white.sum())} white pixels of {self.doc.name} masked "
                             f"from white to {hex_of(self._white_end)} on top of everything")

    def _commit_shaded_texture(self, shaded, msg: str):
        """Write a recoloured texture in as an edit and clear the colour layers it replaces."""
        self.doc.commit(shaded)
        self.tex_layers[self.doc.name] = []      # this replaces the texture's colour layers
        self.active_layer_idx = 0
        self._refresh_layer_listbox()
        self.recompute(force=True)
        self._stash_current_doc_edit()
        self.set_status(msg, OK_C)

    _NOT_COLOUR_TEX = re.compile(
        r"(_nm|_n\b|normal|nrm|glass|plate|needle|temp_fuel|preview|livery|"
        r"weed|_new\b|decal|car_paint\.dds\.png)", re.I)

    def generate_two_color_dds(self):
        """Ask for two colours, recolour every colour texture with just those
        two, and write the result as a new DDS skin in the selected car (no
        new car, no tyres/flames/power)."""
        if self.skin is None or self.car is None or self._busy:
            messagebox.showinfo("2-colour DDS", "Pick a car and skin on the Paint tab first.",
                                parent=self)
            return
        picks = []
        for n in (1, 2):
            c = colorchooser.askcolor(parent=self, title=f"2-colour DDS: colour {n} of 2")
            if not c or not c[0]:
                return
            picks.append(tuple(int(x) for x in c[0]))
        self.randomize_every_car_color(colors=picks)
        folder = self.generate_overall_state()
        if folder:
            self.set_status(f"2-colour DDS skin written: {folder}", OK_C)

    def generate_new_car_two_colors(self):
        """4th generate button: ask for two colours, recolour EVERY colour DDS
        of the skin and EVERY flame DDS with just those two, and write it all
        into a NEW car folder.  No drift setup, tyres, power or widebody."""
        if self.skin is None or self.car is None or self._busy:
            messagebox.showinfo("New car: 2 colours",
                                "Pick a car and skin on the Paint tab first.", parent=self)
            return
        picks = []
        for n in (1, 2):
            c = colorchooser.askcolor(parent=self, title=f"New car: colour {n} of 2")
            if not c or not c[0]:
                return
            picks.append(tuple(int(x) for x in c[0]))
        self.randomize_every_car_color(colors=picks)

        def write_flames(dest, log=None):
            folder = os.path.join(str(dest), "texture", "flames")
            if not os.path.isdir(folder):
                return ["no texture\\flames folder - no flame DDS to recolour"]
            n = 0
            names = sorted((f for f in os.listdir(folder) if f.lower().endswith(".dds")),
                           key=str.lower)
            for i, name in enumerate(names):
                p = os.path.join(folder, name)
                arr = load_rgba_any(p)
                if arr is None:
                    continue
                fmt = "DXT1" if dds_format(p).startswith("DXT1") else "DXT5"
                levels = dds_mip_levels(p)
                ed = edit_flame_pixels(arr, 0.0, 1.0, 1.0, 1.0, picks[i % len(picks)], 1.0)
                write_dxt_dds(Image.fromarray(ed, "RGBA"), p, fmt, max_levels=levels)
                n += 1
            return [f"{n} flame DDS recoloured with the 2 colours"]

        self.save_as_new_car(quick=True, drift_override=False, flames=write_flames,
                             flame_fix=False, force_paint=True, folder_suffix="2col")

    def _small_tiled_decal(self, picks) -> "Decal":
        """A small, densely tiled pattern in the two picked colours."""
        src = LOOK_STATE.get("tile_source", "random")
        kind, pat, sticker = "pattern", None, ""
        if src == "picture" and os.path.isfile(LOOK_STATE.get("tile_picture", "")):
            kind, sticker = "sticker", LOOK_STATE["tile_picture"]
        elif src == "words":
            words = [w.strip().upper() for w in re.split(r"[,\n]", LOOK_STATE.get("tile_text", ""))
                     if w.strip()] or ["DRIFT"]
            sticker = text_to_sticker_png(random.choice(words))
            kind = "sticker" if sticker else "pattern"
        elif src == "leaf":
            pat = random.choice(LEAF_PATTERNS)
        elif src in dict(PATTERNS):
            pat = src
        if pat is None:
            pat = random.choice(list(LEAF_PATTERNS) + [k for k, _l in PATTERNS])
        # a picture of your own can keep its own colours (no tint, no gradient)
        own = kind == "sticker" and src == "picture" and bool(LOOK_STATE.get("tile_own_colours"))
        return Decal(
            kind=kind, sticker_path=sticker, name="Tile 2c", pattern=pat,
            color=(255, 255, 255) if own else tuple(picks[0]),
            color2=(255, 255, 255) if own else tuple(picks[1]), gradient=not own,
            size=float(LOOK_STATE["tile_size"]), tile=True,
            tile_count=int(LOOK_STATE["tile_count"]), jitter=25.0,
            rotation=float(LOOK_STATE["tile_angle"]),
            rand_rot=float(LOOK_STATE["tile_rand_angle"]),
            rand_scale=float(LOOK_STATE["tile_rand_scale"]),
            rand_flip=(kind == "pattern"),      # never mirror words / pictures
            gap=float(LOOK_STATE["tile_gap"]),
            opacity=float(LOOK_STATE["tile_opacity"]),
            seed=random.randint(1, 99999), x=0.5, y=0.5)

    RANDOM_WORDS = (
        "DRIFT", "SIDEWAYS", "SMOKE", "SEND IT", "ANGLE", "NO GRIP", "SLIDE", "TOUGE",
        "BURNOUT", "TANDEM", "CHAOS", "TURBO", "NEON", "WILD", "RAW", "FAST", "LOUD",
        "KING", "VIBES", "HYPE", "FULL SEND", "MAYHEM", "REBEL", "SPEED", "FLOW",
        "HEAT", "RIOT", "NITRO", "SAVAGE", "OVERSTEER", "CLUTCH KICK", "DRIFT KING")

    def _word_decals(self, n: int) -> list:
        """n random words (Impact, outlined) in vivid colours at random spots,
        some turned sideways or tilted.  LOOK_STATE["words_always"] are put on
        first (each at least once; n grows to fit them), the rest come from
        the word pool."""
        out = []
        mine = [w.strip().upper() for w in re.split(r"[,\n]", LOOK_STATE.get("custom_words", ""))
                if w.strip()]
        pool = mine or list(self.RANDOM_WORDS)
        always = list(dict.fromkeys(w.strip().upper() for w in (LOOK_STATE.get("words_always") or [])
                                    if str(w).strip()))
        if always:
            n = max(n, len(always))
            rest = [w for w in pool if w not in always]
            words = always + random.sample(rest, min(n - len(always), len(rest)))
            while len(words) < n:                      # nothing else to add: repeat
                words.append(random.choice(always))
        else:
            words = random.sample(pool, min(n, len(pool)))
            if mine and n > len(pool):                    # fewer words than spots: repeat
                words += [random.choice(pool) for _ in range(n - len(pool))]
        smin = float(LOOK_STATE["word_size_min"])
        smax = max(smin, float(LOOK_STATE["word_size_max"]))
        # word_fonts: [(label, path)] - each word gets one of them (one that
        # really draws its letters); empty = the default face (Impact)
        fonts = [tuple(f) for f in (LOOK_STATE.get("word_fonts") or []) if f and len(f) == 2]
        # where the paint is on the sheet: a word centred on the black gaps
        # between the UV islands never shows on the car
        paint = None
        try:
            if self.doc is not None:
                small = np.asarray(Image.fromarray(self.doc.proxy[..., :3]).resize((128, 128)))
                paint = small.max(axis=-1) > 24
                if paint.mean() < 0.05:
                    paint = None
        except Exception:
            paint = None

        def on_paint(px, py):
            if paint is None:
                return True
            x, y = int(px * 127), int(py * 127)
            win = paint[max(0, y - 5):y + 6, max(0, x - 7):x + 8]
            return win.size > 0 and win.mean() > 0.8
        spots = []
        used = []
        for i, w in enumerate(words):
            font_label, font_path = "", ""
            for _try in range(30 if fonts else 0):
                lab, pth = random.choice(fonts)
                if font_supports(pth, w):
                    font_label, font_path = lab, pth
                    break
            used.append(f"{w} ({font_label or 'default font'})")
            best = None
            for _try in range(300):         # on the paint, apart from each other
                px, py = random.uniform(0.12, 0.88), random.uniform(0.12, 0.88)
                if not on_paint(px, py):
                    continue
                if best is None:
                    best = (px, py)
                if all(math.hypot(px - sx, py - sy) > 0.22 for sx, sy in spots):
                    best = (px, py)
                    break
            px, py = best or (random.uniform(0.12, 0.88), random.uniform(0.12, 0.88))
            spots.append((px, py))
            col = _hsv255(random.random(), 1.0, 1.0)
            out.append(Decal(
                kind="text", name=f"Word {i + 1}", text=w, color=col,
                font_path=font_path, font_label=font_label,
                outline=float(LOOK_STATE["word_outline"]),
                outline_color=(0, 0, 0) if random.random() < 0.7 else (255, 255, 255),
                size=random.uniform(smin, smax), opacity=100.0,
                rotation=(random.choice([0.0, 0.0, 90.0, -90.0, random.uniform(-30, 30)])
                          if LOOK_STATE["word_sideways"] else 0.0),
                x=px, y=py, seed=random.randint(1, 99999)))
        if out:
            DEBUG.log("words: " + ", ".join(used), "status")
        return out

    def randomize_every_car_color(self, colors=None, tile_pattern=False, words=0) -> int:
        """Randomize the colours of EVERY colour texture in the selected skin
        (body, calipers, leather, brakes, trim...).  Normal maps, glass, plates,
        gauges and tiny placeholder textures are left alone.  Each result is
        stashed in skin_edits, ready for the DDS generate step.  Returns the
        number of textures recoloured."""
        if self.skin is None:
            return 0
        if colors is None and (COLOR_STATE.get("fixed") or COLOR_STATE.get("harmony") != "random"
                               or COLOR_STATE.get("neon")):
            colors = make_palette()     # COLOR OPTIONS: one palette shared by every texture
            DEBUG.log("palette: " + " ".join(hex_of(c) for c in colors), "status")
        done = 0
        cands = [(n, w, h) for n, w, h, _f, _s in self.textures
                 if n.lower().endswith((".dds", ".png", ".jpg", ".jpeg", ".tga"))
                 and not self._NOT_COLOUR_TEX.search(n.lower()) and not (w and min(w, h) < 64)]
        body_tex = None
        if (tile_pattern or words) and colors and len(colors) >= 2 and cands:
            # the main (largest) colour texture gets the small tiled pattern
            body_tex = max(cands, key=lambda c: ((c[1] or 0) * (c[2] or 0),
                                                 "body" in c[0].lower()))[0]
        for name, w, h, _fmt, _size in list(self.textures):
            low = name.lower()
            if not low.endswith((".dds", ".png", ".jpg", ".jpeg", ".tga")):
                continue
            if self._NOT_COLOUR_TEX.search(low) or (w and min(w, h) < 64):
                continue
            self.load_doc(os.path.join(self.skin.path, name))
            if self.doc is None:
                continue
            self.randomize_each_texture_color(colors)
            self._busy = True
            try:
                if self._apply_live_if_pending():
                    done += 1
                if name == body_tex:
                    # bake the small tiled pattern into the recoloured pixels (edit
                    # only - nothing is written to the original skin on disk)
                    wd = self._word_decals(words) if words else []
                    decs = ([self._small_tiled_decal(colors)] if tile_pattern else []) + wd
                    if decs:
                        layer = render_decal_layer(decs, self.doc.width, self.doc.height)
                        self.doc.commit(composite_decal_layer(self.doc.full, layer))
                        self._stash_current_doc_edit()
                    DEBUG.log(f"{'tiled pattern + ' if tile_pattern else ''}words "
                              f"{[d.text for d in wd]} baked into {name}", "status")
            finally:
                self._busy = False
            self.update_idletasks()
        self.set_status(f"randomized colours on {done} texture(s)", OK_C)
        return done

    # --------------------------------------------------------- edit tracking
    def _stash_current_doc_edit(self):
        """Record the active texture's current pixels in `self.skin_edits`.  A texture
        with a MASK on top gets its masked pixels set last, after every recolour."""
        if self.doc is not None and self.skin is not None and self.doc.dirty:
            detected_name = resolve_detected_filename(self.skin.path, self.doc.name)
            arr = self.doc.full.copy()
            top = self.top_masks.get((self.skin.path, detected_name))
            if top is not None and top[0].shape == arr.shape[:2]:
                arr[..., :3][top[0]] = top[1]
            self.skin_edits[detected_name] = (
                arr,
                self.doc.src_format,
            )

    def _has_unapplied_layer_changes(self) -> bool:
        self.gather_params()
        return any(ly.enabled and not ly.rec.is_identity for ly in self._current_layers())

    def _apply_live_if_pending(self, progress=None) -> bool:
        """Apply active color layers on `self.doc` if any have recolor changes.

        No `_busy` check here: its only callers (Generate and Save as NEW
        skin) set `_busy` themselves just before calling, so the check made
        every save skip the recolour and write the textures unchanged."""
        if self.doc is None:
            return False
        if not self._has_unapplied_layer_changes():
            return False
        layers = self._current_layers()
        new_full = self.doc.apply_layers_full(layers, progress=progress)
        self.doc.commit(new_full)
        self.reset_sliders(keep_pick=True)
        self._do_recompute()
        self.build_palette(self.doc.palette())
        self._stash_current_doc_edit()
        return True

    # ------------------------------------------------------------- library
    def reload_library(self, initial: bool = False):
        self.lbl_root.configure(text=self.ac_root)
        self.set_status("scanning cars…")
        self.update_idletasks()
        self.cars = scan_cars(self.ac_root)
        self.car_labels = [c.label for c in self.cars]
        self.apply_filter()
        if self.cars:
            self.set_status(f"{len(self.cars)} cars found in {self.ac_root}")
            if initial:
                self.cb_car.current(0)
                self.on_car_selected()
        else:
            self.set_status("no cars found — check the AC folder", ERR_C)

    def apply_filter(self):
        term = self.v_filter.get().strip().lower()
        if term == getattr(self, "_filter_placeholder", "").lower():
            term = ""
        if term:
            words = term.split()
            self.filtered = [
                c for c in self.cars
                if all(w in c.label.lower() for w in words)
            ]
        else:
            self.filtered = list(self.cars)
        labels = [c.label for c in self.filtered]
        self.cb_car.configure(values=labels)
        if self.car and self.car in self.filtered:
            self.cb_car.set(self.car.label)
        elif labels:
            self.cb_car.set(labels[0])
        else:
            self.cb_car.set("")

    def on_car_selected(self):
        label = self.v_car.get()
        car = next((c for c in self.filtered if c.label == label), None)
        if car is None:
            car = next((c for c in self.cars if c.label == label), None)
        if car is None:
            return
        self._stash_current_doc_edit()
        self.skin_edits.clear()
        self.tex_layers.clear()
        self.tex_decals.clear()
        self._orig_texels.clear()
        self.car = car
        skins = car.skins()
        self.lbl_carinfo.configure(
            text=f"{len(skins)} skin(s)" if skins
            else "this car has no skins folder")

        self.lst_skin.delete(0, "end")
        for sk in skins:
            self.lst_skin.insert("end", sk.label)
        self.skin = None
        self.lst_tex.delete(0, "end")
        self.textures = []
        self.load_doc(None)
        if skins:
            self.lst_skin.selection_set(0)
            self.lst_skin.see(0)
            self.on_skin_selected()
        else:
            self.set_status(f"{car.folder}: no skins", WARN_C)
        if self.on_car_changed is not None:
            try:
                self.on_car_changed(car)
            except Exception:
                traceback.print_exc()

    def on_skin_selected(self):
        if not self.car:
            return
        sel = self.lst_skin.curselection()
        if not sel:
            return
        skins = self.car.skins()
        if sel[0] >= len(skins):
            return
        self._stash_current_doc_edit()
        self.skin_edits.clear()
        self.tex_layers.clear()
        self.tex_decals.clear()
        self._orig_texels.clear()
        self.skin = skins[sel[0]]
        self.set_status(f"reading {self.skin.folder}…")
        self.update_idletasks()
        self.textures = scan_textures(self.skin.path)
        self.lst_tex.delete(0, "end")
        for name, w, h, fmt, size in self.textures:
            dims = f"{w}x{h}" if w else "?"
            self.lst_tex.insert("end", f"{name[:26]:<26} {dims:>10}  {fmt:<9} "
                                       f"{human_size(size):>9}")
        self.load_preview_jpg()
        self.load_doc(None)
        if self.textures:
            self.lst_tex.selection_set(0)
            self.lst_tex.see(0)
            self.on_texture_selected()
            if not has_body_texture(self.textures):
                self.set_status(
                    "this skin has no body/paint texture — this car keeps its "
                    "paint inside the .kn5 model, so only the files listed here "
                    "can be edited", WARN_C)
        else:
            self.set_status("no image files in this skin folder", WARN_C)

    def on_texture_selected(self):
        sel = self.lst_tex.curselection()
        if not sel or not self.skin or sel[0] >= len(self.textures):
            return
        name, w, h, fmt, size = self.textures[sel[0]]
        detected_name = resolve_detected_filename(self.skin.path, name)
        if self.doc is not None and self.doc.name == detected_name:
            return
        if self.doc is not None and self.doc.dirty:
            self._stash_current_doc_edit()
        if size > BIG_FILE_WARN_MB * 1024 * 1024:
            if not messagebox.askyesno(
                    "Large texture",
                    f"{detected_name} is {human_size(size)} ({w}x{h}).\n"
                    "Loading it may take a while and use a lot of memory.\n\n"
                    "Open it anyway?", parent=self):
                return
        self.load_doc(os.path.join(self.skin.path, detected_name))
        if self.doc is not None and self.doc.name in self.skin_edits:
            saved_arr, _fmt = self.skin_edits[self.doc.name]
            self.doc.full = saved_arr.copy()
            self.doc.dirty = True
            self.doc._rebuild_proxy()
            self.recompute(force=True)
            self.update_buttons()

    def load_doc(self, path: str | None):
        self.doc = None
        self._mask = None
        self._live_rgba = None
        if path is None:
            self.v_texinfo.set("")
            self.viewer.set_image(None)
            self.build_palette([])
            self._refresh_layer_listbox()
            self._refresh_decal_listbox()
            self.refresh_livery()
            self.update_buttons()
            return
        self.set_status(f"loading {os.path.basename(path)}…")
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            self.doc = TextureDoc(path)
        except NotImplementedError:
            self.set_status("unsupported DDS compression (BC7/DX10) — "
                            "Pillow cannot decode it", ERR_C)
            self.viewer.set_image(None)
        except Exception as exc:
            self.set_status(f"could not open: {exc}", ERR_C)
            self.viewer.set_image(None)
        finally:
            self.config(cursor="")
        if self.doc is None:
            self.v_texinfo.set("")
            self.build_palette([])
            self._refresh_layer_listbox()
            self.update_buttons()
            return

        d = self.doc
        self.v_texinfo.set(f"{d.width}x{d.height}  {d.src_format}  "
                           f"proxy {int(d.proxy_scale * 100)}%")
        pal = d.palette()
        self.build_palette(pal)

        layers = self._current_layers()
        if len(layers) == 1 and layers[0].iso.seed is None and pal:
            best = max(pal, key=lambda c: colorsys.rgb_to_hsv(
                *(v / 255.0 for v in c))[1])
            layers[0].iso.pick_rgb = best

        self.active_layer_idx = 0
        self._load_layer_into_ui(layers[0])
        self._refresh_layer_listbox()
        self.active_decal_idx = 0
        self._refresh_decal_listbox()
        self._load_decal_into_ui(self._active_decal())
        self.recompute(force=True)
        self.viewer.fit()
        self.liv_viewer.fit()
        self.set_status(f"{d.name} loaded — edit each color layer independently", OK_C)
        self.update_buttons()

    def load_preview_jpg(self):
        self.preview_img = None
        self._preview_proxy = None
        self._preview_subject = None
        if not self.skin:
            self.prev_viewer.set_image(None)
            return
        for cand in PREVIEW_NAMES:
            p = os.path.join(self.skin.path, resolve_detected_filename(self.skin.path, cand))
            if os.path.isfile(p):
                try:
                    with Image.open(p) as im:
                        im.load()
                        img = im.convert("RGBA")
                    longest = max(img.size)
                    if longest > PREVIEW_PROXY_MAX:
                        k = float(PREVIEW_PROXY_MAX) / longest
                        img = img.resize((int(img.width * k), int(img.height * k)),
                                         Image.LANCZOS)
                    self.preview_img = img.convert("RGB")
                    arr = np.asarray(img, dtype=np.uint8).copy()
                    self._preview_proxy = arr
                    self._preview_subject = subject_mask(
                        arr[..., :3].astype(np.float32) / 255.0)
                except Exception:
                    self.preview_img = None
                break
        self.prev_viewer.set_image(self.preview_img)

    # ------------------------------------------------------- palette / pick
    def build_palette(self, colors: list):
        for child in self.pal_frame.winfo_children():
            child.destroy()
        if not colors:
            ttk.Label(self.pal_frame, text="—", style="Dim.TLabel").pack(side="left")
            return
        for i, rgb in enumerate(colors):
            sw = Swatch(self.pal_frame, rgb, size=21, command=self.set_pick_rgb)
            sw.grid(row=i // 7, column=i % 7, padx=1, pady=1)

    def set_pick_rgb(self, rgb, update: bool = True):
        self.iso.pick_rgb = tuple(int(c) for c in rgb[:3])
        self.sw_pick.set_rgb(self.iso.pick_rgb)
        h, s, v = self.iso.pick_hsv
        self.lbl_pick.configure(
            text=f"{hex_of(self.iso.pick_rgb)}  h{h * 360:.0f}° "
                 f"s{s * 100:.0f}% v{v * 100:.0f}%")
        self._refresh_layer_listbox()
        if update:
            self.recompute()

    def set_target_rgb(self, rgb):
        self.rec.target_rgb = tuple(int(c) for c in rgb[:3])
        self.sw_target.set_rgb(self.rec.target_rgb)
        self.lbl_target.configure(text=hex_of(self.rec.target_rgb))
        if self.v_rmode.get() != "replace":
            self.v_rmode.set("replace")
        self._refresh_layer_listbox()
        self.recompute()

    def choose_pick_color(self):
        res = colorchooser.askcolor(color=hex_of(self.iso.pick_rgb),
                                    title="Colour to isolate", parent=self)
        if res and res[0]:
            self.set_pick_rgb(tuple(int(c) for c in res[0]))

    def choose_target_color(self):
        res = colorchooser.askcolor(color=hex_of(self.rec.target_rgb),
                                    title="New colour", parent=self)
        if res and res[0]:
            self.set_target_rgb(tuple(int(c) for c in res[0]))

    def _to_full_res(self, x: int, y: int) -> tuple:
        """Viewer coordinates are proxy pixels; the texture is full size."""
        s = self.doc.proxy_scale if self.doc and self.doc.proxy_scale else 1.0
        fx = int(max(0, min(self.doc.width - 1, round(x / s))))
        fy = int(max(0, min(self.doc.height - 1, round(y / s))))
        return fx, fy

    def pick_at(self, x: int, y: int):
        if self.doc is None:
            return
        fx, fy = self._to_full_res(x, y)
        rgb = self.doc.pixel(fx, fy)
        self.iso.seed = (fx, fy, self.doc.width, self.doc.height)
        self.set_pick_rgb(rgb)
        ly = self._active_layer()
        lname = ly.name if ly else "layer"
        self.set_status(f"[{lname}] sampled {hex_of(rgb)} at {fx},{fy}")

    def hover_at(self, pos):
        v = self._active_viewer()
        if v is not None:
            self.v_hz.set(f"{int(round(v.fps_estimate))} FPS")
        if pos is None or self.doc is None:
            self.v_coords.set("")
            return
        fx, fy = self._to_full_res(*pos)
        rgb = self.doc.pixel(fx, fy)
        self.v_coords.set(f"{fx},{fy}  ·  {hex_of(rgb)}  ·  rgb{rgb}")

    # -------------------------------------------------------- live pipeline
    def gather_params(self):
        if self._syncing_vars:
            return
        self.iso.mode = self.v_mode.get()
        self.iso.hue_tol = self.v_hue_tol.get()
        self.iso.sat_tol = self.v_sat_tol.get()
        self.iso.val_tol = self.v_val_tol.get()
        self.iso.rgb_tol = self.v_rgb_tol.get()
        self.iso.min_sat = self.v_min_sat.get()
        self.iso.softness = self.v_soft.get()
        self.iso.feather = self.v_feather.get()
        self.iso.grow = self.v_grow.get()
        self.iso.protect_shadows = self.v_shadow.get()
        self.iso.protect_highlights = self.v_highl.get()
        self.iso.contiguous = self.v_contig.get()
        self.iso.invert = self.v_invert.get()

        self.rec.mode = self.v_rmode.get()
        self.rec.hue_shift = self.v_hue_shift.get()
        self.rec.saturation = self.v_sat.get()
        self.rec.brightness = self.v_bright.get()
        self.rec.contrast = self.v_contrast.get()
        self.rec.strength = self.v_strength.get()
        self.rec.preserve_shading = self.v_preserve.get()

        ly = self._active_layer()
        if ly is not None:
            ly.enabled = bool(self.v_layer_enabled.get())
            txt = self.v_layer_name.get().strip()
            if txt:
                ly.name = txt

        state_hsv = "normal" if self.iso.mode != "rgb" else "disabled"
        self.sc_hue.configure(state=state_hsv)
        self.sc_sat.configure(state="normal" if self.iso.mode == "hsv" else "disabled")
        self.sc_val.configure(state="normal" if self.iso.mode == "hsv" else "disabled")
        self.sc_rgb.configure(state="normal" if self.iso.mode == "rgb" else "disabled")

    def on_params_changed(self):
        if self._syncing_vars:
            return
        self._refresh_layer_listbox()
        self.recompute()

    def recompute(self, force: bool = False):
        if self._update_job is not None:
            try:
                self.after_cancel(self._update_job)
            except Exception:
                pass
        delay = 0 if force else DEBOUNCE_MS
        self._update_job = self.after(delay, self._do_recompute)

    def _do_recompute(self):
        self._update_job = None
        self.gather_params()
        self.lbl_target.configure(text=hex_of(self.rec.target_rgb))
        if self.doc is None:
            self.v_selinfo.set("nothing selected")
            return
        d = self.doc
        layers = self._current_layers()
        total = d.width * d.height

        try:
            running = d.proxy.copy()
            active_mask = np.zeros((running.shape[0], running.shape[1]), dtype=np.float32)

            for idx, ly in enumerate(layers):
                if not ly.enabled:
                    if idx == self.active_layer_idx:
                        active_mask = np.zeros_like(active_mask)
                    continue
                if idx == self.active_layer_idx:
                    l_rgb01 = running[..., :3].astype(np.float32) / 255.0
                    l_hsv = rgb_to_hsv_np(l_rgb01)
                    active_mask = compute_mask(l_rgb01, l_hsv, ly.iso, scale=1.0)
                    running = apply_recolor(running, active_mask, ly.rec, ly.iso.pick_hsv)
                elif not ly.rec.is_identity:
                    l_rgb01 = running[..., :3].astype(np.float32) / 255.0
                    l_hsv = rgb_to_hsv_np(l_rgb01)
                    m = compute_mask(l_rgb01, l_hsv, ly.iso, scale=1.0)
                    running = apply_recolor(running, m, ly.rec, ly.iso.pick_hsv)

            self._mask = active_mask
            self._live_rgba = running
        except Exception as exc:
            self.set_status(f"mask failed: {exc}", ERR_C)
            return

        self._mask_frac = float(self._mask.mean())
        active_ly = self._active_layer()
        lname = active_ly.name if active_ly else "layer"
        self.v_selinfo.set(
            f"[{lname}] {self._mask_frac * 100:.1f}%  "
            f"≈{int(self._mask_frac * total):,} px"
        )
        self.refresh_view()

    def refresh_view(self):
        if self.doc is None:
            self.viewer.set_image(None)
            self.liv_viewer.set_image(None)
            return
        base = self._live_rgba if self._live_rgba is not None else self.doc.proxy
        mode = self.v_overlay.get()
        mask = self._mask

        if mode == "alpha":
            img = Image.fromarray(base[..., 3], "L")
        elif mode == "mask" and mask is not None:
            grey = np.clip(mask * 255.0, 0, 255).astype(np.uint8)
            img = Image.fromarray(grey, "L").convert("RGBA")
        elif mode == "highlight" and mask is not None:
            out = base.astype(np.float32)
            tint = np.asarray([255.0, 0.0, 200.0], dtype=np.float32)
            a = (mask * 0.45)[..., None]
            out[..., :3] = out[..., :3] * (1.0 - a) + tint * a
            img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")
        elif mode == "isolate" and mask is not None:
            out = base.astype(np.float32)
            lum = out[..., :3] @ np.asarray([0.299, 0.587, 0.114], dtype=np.float32)
            dim = np.repeat((lum * 0.35)[..., None], 3, axis=-1)
            a = mask[..., None]
            out[..., :3] = out[..., :3] * a + dim * (1.0 - a)
            img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")
        else:
            img = Image.fromarray(base, "RGBA")

        self.viewer.set_image(img.convert("RGB"), keep_view=True)
        self.refresh_preview()
        self.schedule_livery()

    def _preview_visible(self) -> bool:
        try:
            return self.nb.index(self.nb.select()) == self.preview_tab
        except Exception:
            return False

    def _edited_texture_pixels(self) -> dict[str, np.ndarray]:
        """Edited pixels of every texture queued for the new skin."""
        return {name: arr for name, (arr, _fmt) in self.skin_edits.items()}

    # ---- paint under a detail texture (see DetailPaint) -------------------
    def _detail_paint(self, name: str) -> DetailPaint | None:
        """How the game tints the selected skin's sheet `name`, or None."""
        if self.car is None or self.skin is None or not name:
            return None
        try:
            return detail_paint(self.car.path, self.skin.path,
                                resolve_detected_filename(self.skin.path, name))
        except Exception:
            traceback.print_exc()
            return None

    def _edit_base(self, exact_name: str) -> np.ndarray | None:
        """The pixels an edit of the skin's texture `exact_name` started from:
        the open texture's own baseline, else the file in the skin folder."""
        if self.skin is None:
            return None
        d = self.doc
        if d is not None and resolve_detected_filename(
                self.skin.path, d.name).lower() == exact_name.lower():
            return np.asarray(d.original.convert("RGBA"), dtype=np.uint8)
        path = os.path.join(self.skin.path, exact_name)
        return load_rgba_any(path) if os.path.isfile(path) else None

    def _ready_for_game(self, sheet_name: str, arr: np.ndarray, notes=None,
                        base_name: str | None = None) -> np.ndarray:
        """`arr` as it should be written for the selected skin's texture
        `sheet_name`: when the game multiplies that sheet by a coloured detail
        texture, every repainted texel gets alpha 255 so the new paint shows
        at full strength (unmask_detail_paint).  `base_name` is the texture
        the edit started from when that is another file (an edited PNG
        mirrored into its DDS)."""
        if self.car is None or self.skin is None:
            return arr
        return unmask_detail_paint(
            self.car.path, self.skin.path, sheet_name, arr,
            lambda: self._edit_base(base_name or sheet_name), notes)

    def _game_prep(self, notes):
        """prep() for mirror_png_edits_to_dds: the same fix for mirrored DDS."""
        def prep(dds_name, arr, edited_name):
            return self._ready_for_game(
                dds_name, arr, notes,
                base_name=resolve_detected_filename(self.skin.path, edited_name))
        return prep

    def _live_texel_pairs(self) -> list:
        """Original-vs-current texels of every edited texture.

        Queued edits come from `skin_edits`; the open texture is taken as it
        looks right now, applied edits and unapplied layer sliders included.
        """
        if self.skin is None:
            return []
        edited = self._edited_texture_pixels()
        d = self.doc
        active = None
        if d is not None:
            active = resolve_detected_filename(self.skin.path, d.name)
            edited.pop(active, None)
            edited.pop(d.name, None)
        pairs = skin_texel_pairs(self.skin.path, edited, self._orig_texels,
                                 details=self._detail_paint)
        if d is not None and texture_drives_preview(active):
            cur = self._live_rgba
            if cur is None or cur.shape != d.proxy.shape:
                cur = d.proxy
            if d.dirty or not np.array_equal(cur, d.proxy):
                orig, step = sample_texels(d.original_proxy(), channels=4)
                area = float(step * step) / max(d.proxy_scale, 1e-6) ** 2
                o, n = texel_rgb_pair(orig, cur[::step, ::step],
                                      self._detail_paint(active))
                pairs.append((o, n, area))
        return pairs

    def refresh_preview(self):
        """Queue a repaint of the Car Preview tab from the edited textures."""
        if self._preview_job is not None:
            try:
                self.after_cancel(self._preview_job)
            except Exception:
                pass
            self._preview_job = None
        if self.preview_img is None or self._preview_proxy is None:
            return
        if not self._preview_visible():
            return              # repainted when the tab is opened
        self._preview_job = self.after(PREVIEW_DEBOUNCE_MS, self._paint_preview)

    def _paint_preview(self):
        """Repaint the preview render from the original-vs-edited textures.

        Same method as the preview.jpg written for a new skin, so the tab
        shows what will be saved.
        """
        self._preview_job = None
        if self.preview_img is None or self._preview_proxy is None:
            return
        img = self.preview_img
        try:
            transfers = color_transfers(self._live_texel_pairs())
            if any(t.strength > 0.01 for t in transfers):
                out = apply_color_transfers(self._preview_proxy, transfers,
                                            self._preview_subject)
                img = Image.fromarray(out, "RGBA").convert("RGB")
        except Exception:
            traceback.print_exc()
        self.prev_viewer.set_image(img, keep_view=True)

    # ------------------------------------------------------------- actions
    def apply_edit(self):
        if self.doc is None or self._busy:
            return
        if not self._has_unapplied_layer_changes():
            self.set_status("nothing to apply — adjust at least one enabled layer's recolour",
                            WARN_C)
            return
        self._busy = True

        self.config(cursor="watch")
        self.set_status("applying all color layers at full resolution…")
        self.progress.configure(value=0)
        self.update_idletasks()

        def prog(frac):
            self.progress.configure(value=frac * 100)
            self.update_idletasks()

        try:
            layers = self._current_layers()
            new_full = self.doc.apply_layers_full(layers, progress=prog)
            self.doc.commit(new_full)
            self._stash_current_doc_edit()
            self.reset_sliders(keep_pick=True)
            self._do_recompute()
            self.build_palette(self.doc.palette())
            self.set_status(
                f"applied layers to {self.doc.name} ({len(self.skin_edits)} edited "
                f"file(s) queued for new skin) — not saved to disk yet",
                OK_C,
            )
        except MemoryError:
            self.set_status("out of memory on this texture", ERR_C)
        except Exception as exc:
            self.set_status(f"apply failed: {exc}", ERR_C)
            traceback.print_exc()
        finally:
            self.progress.configure(value=0)
            self._busy = False
            self.config(cursor="")
            self.update_buttons()

    def reset_sliders(self, keep_pick: bool = True):
        """Return the active layer's recolour controls to neutral (isolation kept)."""
        self._syncing_vars = True
        try:
            self.v_hue_shift.set(0.0)
            self.v_sat.set(100.0)
            self.v_bright.set(0.0)
            self.v_contrast.set(0.0)
            self.v_strength.set(100.0)
            self.v_rmode.set("shift")
        finally:
            self._syncing_vars = False
        self.gather_params()
        self._refresh_layer_listbox()
        self.recompute(force=True)

    def undo(self):
        if self.doc and self.doc.undo():
            if self.doc.dirty:
                self._stash_current_doc_edit()
            else:
                detected = resolve_detected_filename(self.skin.path, self.doc.name) if self.skin else self.doc.name
                self.skin_edits.pop(detected, None)
                self.skin_edits.pop(self.doc.name, None)
            self._do_recompute()
            self.build_palette(self.doc.palette())
            self.set_status("undone")
        self.update_buttons()

    def redo(self):
        if self.doc and self.doc.redo():
            self._stash_current_doc_edit()
            self._do_recompute()
            self.build_palette(self.doc.palette())
            self.set_status("redone")
        self.update_buttons()

    def revert(self):
        if self.doc is None:
            return
        if not messagebox.askyesno("Revert", "Throw away every edit to "
                                             f"{self.doc.name}?", parent=self):
            return
        self.doc.revert()
        detected = resolve_detected_filename(self.skin.path, self.doc.name) if self.skin else self.doc.name
        self.skin_edits.pop(detected, None)
        self.skin_edits.pop(self.doc.name, None)
        self._do_recompute()
        self.build_palette(self.doc.palette())
        self.set_status("reverted to the file on disk")
        self.update_buttons()

    def update_buttons(self):
        has = self.doc is not None and self.skin is not None and self.car is not None
        if getattr(self, "btn_generate_all", None) is not None:
            self.btn_generate_all.configure(
                state="normal" if (has and not self._busy) else "disabled"
            )
        if getattr(self, "lst_decals", None) is not None:
            self._update_livery_boxes()

    # --------------------------------------------------------------- saving
    def _edited_image(self) -> Image.Image:
        return Image.fromarray(self.doc.full, "RGBA")

    def save_in_place(self):
        if self.doc is None or not self.doc.dirty:
            return
        d = self.doc
        detected_name = resolve_detected_filename(self.skin.path, d.name) if self.skin else d.name
        target_path = os.path.join(self.skin.path, detected_name) if self.skin else d.path
        backup = target_path + ".acss-backup"
        msg = (f"Overwrite\n\n{target_path}\n\n"
               f"written as {d.src_format or d.ext}.")
        if os.path.exists(backup):
            msg += "\n\nA backup from an earlier save already exists and will " \
                   "be kept as it is."
        else:
            msg += f"\n\nThe current file is copied to\n{os.path.basename(backup)}" \
                   " first."
        msg += "\n\nContinue?"
        if not messagebox.askyesno("Overwrite texture", msg, parent=self):
            return
        try:
            if not os.path.exists(backup):
                shutil.copy2(target_path, backup)
            paint_notes = []
            fixed = self._ready_for_game(detected_name, d.full, paint_notes)
            written = save_image_like(Image.fromarray(fixed, "RGBA"), target_path,
                                      d.src_format)
            if fixed is not d.full:
                # the saved alpha becomes the new baseline: later saves keep it
                d.full = fixed
                d._rebuild_proxy()
            replace_metal_detail(self.skin.path if self.skin else os.path.dirname(target_path))
            d.original = self._edited_image()
            d.dirty = False
            self.skin_edits.pop(detected_name, None)
            self.skin_edits.pop(d.name, None)
            self.set_status(f"saved {detected_name} as {written}  (backup: "
                            f"{os.path.basename(backup)})"
                            + ("  - " + "; ".join(paint_notes) if paint_notes else ""), OK_C)
            self.refresh_texture_row()
        except Exception as exc:
            messagebox.showerror("Save failed", str(exc), parent=self)
            self.set_status(f"save failed: {exc}", ERR_C)
        self.update_buttons()

    def _write_new_preview(self, dest: str) -> str | None:
        """Write a freshly recoloured preview into the new skin folder.

        The colour change is measured from the edited DDS/textures against
        the source skin's files and applied to the source skin's preview
        render, so the new skin shows its own paint in AC and Content Manager
        instead of the original's. Returns a short note for the status line,
        or None when nothing was written.
        """
        if self.skin is None:
            return None

        def prog(frac):
            self.progress.configure(value=frac * 100)
            self.update_idletasks()

        try:
            rendered = render_new_preview(self.skin.path,
                                          self._edited_texture_pixels(),
                                          cache=self._orig_texels,
                                          progress=prog,
                                          details=self._detail_paint)
        except Exception:
            traceback.print_exc()
            return None
        finally:
            self.progress.configure(value=0)
        if rendered is None:
            return None
        img, src_name = rendered
        img = stamp_made_on(img)
        # Keep the file name AC already knows for this skin; fall back to
        # preview.jpg when only a preview_original.jpg was there to work from.
        out_name = src_name if os.path.splitext(src_name)[0].lower() == "preview" \
            else "preview.jpg"
        out_path = os.path.join(dest, resolve_detected_filename(dest, out_name))
        try:
            if os.path.splitext(out_path)[1].lower() == ".png":
                img.save(out_path, "PNG")
                kind = "NEW PNG"
            else:
                img.save(out_path, "JPEG", quality=PREVIEW_JPEG_QUALITY,
                         subsampling=0)
                kind = "NEW JPEG"
            # Also a preview.png in the new DDS colours (same render as the jpg)
            png_path = os.path.join(dest, "preview.png")
            if os.path.normcase(png_path) != os.path.normcase(out_path):
                img.save(png_path, "PNG")
                kind += " + preview.png"
        except Exception:
            traceback.print_exc()
            return None
        return f"{os.path.basename(out_path)} ({kind} {img.width}x{img.height})"

    def generate_overall_state(self):
        """One-button overall state generator:
        1. Randomizes every detected color in the active texture if no color edits exist yet.
        2. Bakes any active decals/text/patterns at full resolution.
        3. Applies all color layers at full resolution to produce the updated DDS/textures.
        4. Generates a new skin folder with all DDS textures, fresh livery.png, and fresh preview.jpg.
        """
        if self.skin is None or self.car is None or self._busy:
            return

        # Step 1: If user hasn't configured color edits or already dirtied textures,
        # randomize every color in the current texture so one click always generates a fresh look.
        if (
            PAINT_ENABLED
            and self.doc is not None
            and not self._has_unapplied_layer_changes()
            and not self.skin_edits
            and not self.doc.dirty
        ):
            self.randomize_each_texture_color()

        # Step 2: Bake any enabled decals on any texture in the skin
        if self.doc is not None:
            self._gather_decal()
            enabled_decals = [d for d in self._current_decals() if d.enabled]
            if enabled_decals and getattr(self, "hires_mode", False):
                # purple button: keep the patterns/text/stickers as vector-like
                # elements and draw them at the full HIRES size later (sharp),
                # instead of baking them into the 1024 pixels now
                stem = os.path.splitext(
                    resolve_detected_filename(self.skin.path, self.doc.name))[0].lower()
                self._hires_decals[stem] = [copy.copy(d) for d in enabled_decals]
                for d in enabled_decals:
                    d.enabled = False
                self._stash_current_doc_edit()
            elif enabled_decals:
                self.bake_decals()

        # Step 3: Apply any live color layers at full resolution
        if self.doc is not None and self._has_unapplied_layer_changes():
            self._busy = True
            self.config(cursor="watch")
            self.set_status("applying color layers at full resolution…")
            self.progress.configure(value=0)
            self.update_idletasks()

            def prog(frac):
                self.progress.configure(value=frac * 100)
                self.update_idletasks()

            try:
                self._apply_live_if_pending(progress=prog)
            finally:
                self.progress.configure(value=0)
                self._busy = False
                self.config(cursor="")

        self._stash_current_doc_edit()

        # Step 4: Automatically build a new skin folder with DDS + livery.png + preview.jpg
        base = re.sub(r"[^a-z0-9_]+", "_", (self.skin.folder or "skin").lower()).strip("_")
        folder = f"{base}_gen"
        idx = 2
        while os.path.exists(os.path.join(self.car.path, "skins", folder)):
            folder = f"{base}_gen{idx}"
            idx += 1
        display = f"{self.skin.display or self.skin.folder} Gen"
        dest = os.path.join(self.car.path, "skins", folder)

        written_files = []
        try:
            self._busy = True
            self.update_buttons()
            self.set_status(f"generating {folder}: DDS + livery.png + preview.jpg…")
            self.config(cursor="watch")
            self.update_idletasks()

            shutil.copytree(self.skin.path, dest)
            gen_started = time.time() - 1.0
            for name in os.listdir(dest):
                if name.endswith(".acss-backup"):
                    try:
                        os.remove(os.path.join(dest, name))
                    except OSError:
                        pass

            # Write all edited textures (DDS / PNG / etc.) under exact detected names
            paint_notes = []
            for tex_name, (arr, src_fmt) in self.skin_edits.items():
                exact_name = resolve_detected_filename(self.skin.path, tex_name)
                out_path = os.path.join(dest, exact_name)
                px = self._ready_for_game(exact_name, arr, paint_notes)
                fmt_desc = save_image_like(
                    to_output_res(Image.fromarray(px, "RGBA")), out_path, src_fmt
                )
                written_files.append(f"{exact_name} ({fmt_desc} {arr.shape[1]}px)")
            written_files += mirror_png_edits_to_dds(self.car.path, dest, self.skin_edits,
                                                     prep=self._game_prep(paint_notes))
            written_files += paint_notes
            written_files += extra_dds_copies(dest, gen_started)
            for name in resize_decal_files(dest):
                written_files.append(f"{name} (shrunk to {PAINT_MAX_RES}px)")
            written_files += shrink_big_dds(dest)   # any DDS bigger than the cap -> cap
            written_files += replace_metal_detail(dest)   # fresh metal_detail every time

            # Generate fresh livery.png
            livery_img = generate_livery_badge(
                self.skin.path, self.skin_edits, display
            )
            livery_name = resolve_detected_filename(self.skin.path, "livery.png")
            livery_img.save(os.path.join(dest, livery_name), "PNG")
            written_files.append(f"{livery_name} (PNG)")

            # Generate fresh preview.jpg / preview.png
            preview_note = self._write_new_preview(dest)
            if preview_note:
                written_files.append(preview_note)

            # Save a small tiled weed pattern with every generate
            try:
                if not PAINT_ENABLED:
                    raise StopIteration   # no extra weed tile in the skin
                wd = Decal(kind="pattern", name="Weed tile", pattern="cannabis",
                           color=(60, 190, 80), tile=True, tile_count=6,
                           size=0.14, seed=random.randint(1, 99999))
                weed_img, _stk = render_decal_layer([wd], 256, 256)
                weed_name = "weed_pattern_small.png"
                weed_img.save(os.path.join(dest, weed_name), "PNG")
                written_files.append(f"{weed_name} (PNG 256x256)")
            except StopIteration:
                pass
            except Exception:
                traceback.print_exc()

            meta_path = os.path.join(dest, "ui_skin.json")
            meta = read_ac_json(meta_path)
            meta["skinname"] = display
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2)
        except Exception as exc:
            messagebox.showerror("Generation failed", str(exc), parent=self)
            self.set_status(f"generation failed: {exc}", ERR_C)
            return
        finally:
            self._busy = False
            self.config(cursor="")

        if self.doc is not None:
            detected = resolve_detected_filename(self.skin.path, self.doc.name)
            if detected in self.skin_edits or self.doc.name in self.skin_edits:
                self.doc.original = self._edited_image()
                self.doc.dirty = False
        # remember which textures this run wrote (the purple button saves them at HIRES)
        self._last_gen_textures = {os.path.splitext(k)[0].lower() for k in self.skin_edits}
        self.skin_edits.clear()
        self.car._skins = None

        skins = self.car.skins()
        self.lst_skin.delete(0, "end")
        for sk in skins:
            self.lst_skin.insert("end", sk.label)
        for i, sk in enumerate(skins):
            if sk.folder == folder:
                self.lst_skin.selection_clear(0, "end")
                self.lst_skin.selection_set(i)
                self.lst_skin.see(i)
                self.skin = sk
                self.load_preview_jpg()
                break

        self.set_status(
            f"generated {folder}: " + ", ".join(written_files),
            OK_C,
        )
        self.update_buttons()
        return folder

    def _has_any_paint_work(self) -> bool:
        """True when there is anything the DDS generator would bake in."""
        if self.skin_edits or self._has_unapplied_layer_changes():
            return True
        if self.doc is not None:
            if self.doc.dirty:
                return True
            self._gather_decal()
            if any(d.enabled for d in self._current_decals()):
                return True
        return False

    def save_as_new_skin(self):
        if self.skin is None or self.car is None or self._busy:
            return

        if self.doc is not None and self._has_unapplied_layer_changes():
            self._busy = True
            self.config(cursor="watch")
            self.set_status("applying color layers before saving new skin…")
            self.progress.configure(value=0)
            self.update_idletasks()

            def prog(frac):
                self.progress.configure(value=frac * 100)
                self.update_idletasks()

            try:
                self._apply_live_if_pending(progress=prog)
            finally:
                self.progress.configure(value=0)
                self._busy = False
                self.config(cursor="")

        self._stash_current_doc_edit()
        if not self.skin_edits:
            self.set_status("no texture edits to write into a new skin", WARN_C)
            self.update_buttons()
            return

        dlg = NewSkinDialog(self, self.car, self.skin,
                            edited_names=list(self.skin_edits.keys()),
                            has_preview=find_preview_file(self.skin.path) is not None)
        self.wait_window(dlg)
        if not dlg.result:
            return
        folder, display, make_preview = dlg.result
        dest = os.path.join(self.car.path, "skins", folder)
        if os.path.exists(dest):
            messagebox.showerror("Exists", f"{folder} already exists.", parent=self)
            return

        written_files = []
        try:
            self._busy = True
            self.set_status(f"copying skin to {folder}…")
            self.config(cursor="watch")
            self.update_idletasks()
            shutil.copytree(self.skin.path, dest)
            gen_started = time.time() - 1.0
            for name in os.listdir(dest):
                if name.endswith(".acss-backup"):
                    try:
                        os.remove(os.path.join(dest, name))
                    except OSError:
                        pass

            paint_notes = []
            for tex_name, (arr, src_fmt) in self.skin_edits.items():
                exact_name = resolve_detected_filename(self.skin.path, tex_name)
                out_path = os.path.join(dest, exact_name)
                px = self._ready_for_game(exact_name, arr, paint_notes)
                fmt_desc = save_image_like(
                    Image.fromarray(px, "RGBA"), out_path, src_fmt
                )
                written_files.append(f"{exact_name} ({fmt_desc})")
            written_files += mirror_png_edits_to_dds(self.car.path, dest, self.skin_edits,
                                                     prep=self._game_prep(paint_notes))
            written_files += paint_notes
            written_files += shrink_big_dds(dest)   # any leftover 4096 DDS -> 1024
            written_files += replace_metal_detail(dest)   # fresh metal_detail every time
            written_files += extra_dds_copies(dest, gen_started)

            # Generate a fresh livery.png every time reflecting changed colors
            livery_img = generate_livery_badge(
                self.skin.path, self.skin_edits, display
            )
            livery_name = resolve_detected_filename(self.skin.path, "livery.png")
            livery_path = os.path.join(dest, livery_name)
            livery_img.save(livery_path, "PNG")
            written_files.append(f"{livery_name} (NEW PNG)")

            # Generate a fresh car preview showing the new colors
            if make_preview:
                self.set_status(f"rendering a new preview for {folder}…")
                self.update_idletasks()
                preview_note = self._write_new_preview(dest)
                if preview_note:
                    written_files.append(preview_note)

            meta_path = os.path.join(dest, "ui_skin.json")
            meta = read_ac_json(meta_path)
            meta["skinname"] = display
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump(meta, fh, indent=2)
        except Exception as exc:
            messagebox.showerror("Save failed", str(exc), parent=self)
            self.set_status(f"save failed: {exc}", ERR_C)
            return
        finally:
            self._busy = False
            self.config(cursor="")

        if self.doc is not None:
            detected = resolve_detected_filename(self.skin.path, self.doc.name)
            if detected in self.skin_edits or self.doc.name in self.skin_edits:
                self.doc.original = self._edited_image()
                self.doc.dirty = False
        self.skin_edits.clear()
        self.car._skins = None
        self.set_status(
            f"new skin created: {folder} — updated {len(written_files)} file(s): "
            + ", ".join(written_files),
            OK_C,
        )
        skins = self.car.skins()
        self.lst_skin.delete(0, "end")
        for sk in skins:
            self.lst_skin.insert("end", sk.label)
        for i, sk in enumerate(skins):
            if sk.folder == folder:
                self.lst_skin.selection_clear(0, "end")
                self.lst_skin.selection_set(i)
                self.lst_skin.see(i)
                self.skin = sk
                self.load_preview_jpg()
                break
        self.update_buttons()

    def save_as_new_car(self, quick=False, grip=None, body=None, power=None,
                        random_livery=False, flames=None, drift_override=None,
                        flame_fix=True, force_paint=False, folder_suffix=None,
                        only_new_skin=False, hires=False, force_widebody=False):
        """Copy the selected car (with its exported widebody model and any
        unsaved paint edits) to a new car folder, with the drift package from
        apply_drift_mod.py applied to the copy.  The original is untouched.
        quick=True skips the dialog (auto name, drift + gearing on); grip is
        (front_x, front_y, rear_x, rear_y) tyre multipliers to apply last;
        body is the Widebody tab's App, whose current settings are baked into
        the new car's .kn5."""
        if self.car is None or self._busy:
            return
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.append(here)
        try:
            import car_cloner
        except Exception as exc:
            messagebox.showerror("Save as new car", f"car_cloner.py: {exc}", parent=self)
            return
        if quick:
            cars_dir = os.path.dirname(self.car.path)
            base = re.sub(r"[^a-z0-9_]+", "_", self.car.folder.lower()).strip("_")
            sfx = folder_suffix or "drift"
            folder, i = f"${base}_{sfx}", 2
            while os.path.exists(os.path.join(cars_dir, folder)):
                folder, i = f"${base}_{sfx}{i}", i + 1
            drift = True if drift_override is None else bool(drift_override)
            display = f"{car_display_name(self.car)} " + (
                "Drift" if drift else "2 Color" if folder_suffix else "Full")
            gearing = drift
        else:
            dlg = NewCarDialog(self, self.car)
            self.wait_window(dlg)
            if not dlg.result:
                return
            folder, display, drift, gearing = dlg.result
        # every generated car's folder and display name start with the group tag
        # (symbol + optional group name) chosen when the app opened
        folder = group_folder_tag() + folder.lstrip(GROUP_SYMBOLS)
        display = group_display_tag() + display.lstrip(GROUP_SYMBOLS).lstrip()
        cars_dir0 = os.path.dirname(self.car.path)
        f0, n = folder, 2
        while os.path.exists(os.path.join(cars_dir0, folder)):
            folder, n = f"{f0}{n}", n + 1

        if random_livery and PAINT_ENABLED:
            if self.doc is None or not self.add_random_livery():
                messagebox.showwarning(
                    "Random livery",
                    "No texture is open on the Paint tab, so no random patterns "
                    "were added. Open the car's body texture first.", parent=self)
        # Bake the paint work into new DDS first (same as GENERATE PREVIEW,
        # LIVERY & DDS): a new skin folder that becomes the new car's default.
        gen_skin = None
        if self.skin is not None and (force_paint or self._has_any_paint_work()):
            gen_skin = self.generate_overall_state()
            if not gen_skin:
                self.set_status("DDS generation failed - new car not created", ERR_C)
                return
        self._stash_current_doc_edit()

        edits = dict(self.skin_edits)
        skin_folder = self.skin.folder if self.skin is not None else None
        src_skin_path = self.skin.path if self.skin is not None else None
        lines = []
        wb_done = []

        def log(msg, _kind=""):
            lines.append(msg)
            self.set_status(msg.strip())
            self.update_idletasks()

        def write_skin_edits(dest):
            # Models (.kn5) are NEVER edited: the new car keeps a raw copy.
            if body is not None:
                if WIDEBODY_ENABLED or force_widebody:
                    try:
                        body.export_for_car(str(dest), log)
                        wb_done.append(True)
                        log("widebody: body kit baked into the new car's .kn5")
                    except Exception as exc:
                        traceback.print_exc()
                        log(f"widebody: FAILED - {exc} (model left as a raw copy)")
                else:
                    log("widebody: skipped - .kn5 models are copied raw, never edited")
            if flames is not None:
                try:
                    for note in flames(str(dest), log):
                        log(f"flames: {note}")
                except Exception as exc:
                    traceback.print_exc()
                    log(f"flames: FAILED - {exc}")
            if gen_skin:
                # AC and Content Manager pick the first skin folder by name
                skins_dir = os.path.join(str(dest), "skins")
                first = gen_skin if gen_skin.startswith("000_") else f"000_{gen_skin}"
                os.rename(os.path.join(skins_dir, gen_skin),
                          os.path.join(skins_dir, first))
                log(f"paint: new DDS skin {first} set as the default skin")
                if only_new_skin:
                    # purple button: the new car gets ONLY the new skin, none of the old ones
                    for old in os.listdir(skins_dir):
                        if old != first and os.path.isdir(os.path.join(skins_dir, old)):
                            shutil.rmtree(os.path.join(skins_dir, old), ignore_errors=True)
                    log("paint: old skins NOT copied to the new car")
                if hires:
                    # purple button: the new skin's textures are saved at HIRES x HIRES
                    hd = getattr(self, "_hires_decals", {})
                    first_dir = os.path.join(skins_dir, first)
                    src_car = self.car.path
                    got = upscale_skin_textures(
                        first_dir,
                        getattr(self, "_last_gen_textures", set()) | set(hd), HIRES, log,
                        decals_by_stem=hd,
                        detail=lambda n: detail_paint(src_car, first_dir, n))
                    log(f"paint: {got} texture(s) saved at {HIRES}x{HIRES} in the new car")
            if not edits or not skin_folder:
                return
            skin_dir = os.path.join(str(dest), "skins", skin_folder)
            paint_notes = []
            for tex_name, (arr, src_fmt) in edits.items():
                exact = resolve_detected_filename(src_skin_path, tex_name)
                px = self._ready_for_game(exact, arr, paint_notes)
                save_image_like(to_output_res(Image.fromarray(px, "RGBA")),
                                os.path.join(skin_dir, exact), src_fmt)
            log(f"paint: {len(edits)} unsaved texture edit(s) written into skin {skin_folder}")
            for note in paint_notes:
                log(f"paint: {note}")

        self._busy = True
        self.config(cursor="watch")
        try:
            # keep_own_flames: the new car keeps the selected car's own flame
            # positions (the drift package used to swap them for generic ones)
            dest = car_cloner.clone_car(self.ac_root, self.car.path, folder, display,
                                        drift=drift, gearing=gearing, log=log,
                                        before_drift=write_skin_edits,
                                        flame_fix=bool(flame_fix), keep_own_flames=True)
            if flame_fix and flames is None:
                # the drift package already fixes flames; this also covers a
                # non-drift copy.  Skipped when the FLAMES tab wrote its own.
                here = os.path.dirname(os.path.abspath(__file__))
                if here not in sys.path:
                    sys.path.append(here)
                import apply_drift_mod
                try:
                    apply_drift_mod.apply_flames(dest, log=log, keep_own=True)
                except Exception as exc:
                    log(f"flames: skipped ({exc})")
            if grip or power:
                here = os.path.dirname(os.path.abspath(__file__))
                if here not in sys.path:
                    sys.path.append(here)
                import apply_drift_mod
                if grip:
                    apply_drift_mod.apply_tyre_grip(dest, *grip, log=log)
                if power:
                    apply_drift_mod.apply_power(dest, *power, log=log)
            enforce_raw_copy(self.car.path, str(dest), log, skip_models=bool(wb_done))
        except Exception as exc:
            if (grip or power) and "dest" in locals() and os.path.isdir(str(dest)):
                shutil.rmtree(str(dest), ignore_errors=True)  # no half-built car
            traceback.print_exc()
            messagebox.showerror("Save as new car failed", str(exc), parent=self)
            self.set_status(f"new car failed: {exc}", ERR_C)
            return
        finally:
            self._busy = False
            self.config(cursor="")

        if gen_skin:  # it now lives in the new car: keep the original car clean
            shutil.rmtree(os.path.join(self.car.path, "skins", gen_skin),
                          ignore_errors=True)
        self.reload_library()
        new = next((c for c in self.cars if os.path.normcase(c.path)
                    == os.path.normcase(str(dest))), None)
        if new is not None:
            self.v_filter.set("")
            self.apply_filter()
            self.cb_car.set(new.label)
            self.on_car_selected()
        self.set_status(f"new car created: {folder}", OK_C)
        messagebox.showinfo("New car created",
                            f"{display}  ({folder})\n\n" + "\n".join(
                                l.strip() for l in lines if l.strip())[-3000:],
                            parent=self)

    def export_png(self):
        if self.doc is None:
            return
        initial = os.path.splitext(self.doc.name)[0] + "_edited.png"
        path = filedialog.asksaveasfilename(
            parent=self, title="Export PNG", defaultextension=".png",
            initialfile=initial, filetypes=[("PNG image", "*.png")])
        if not path:
            return
        try:
            self._edited_image().save(path)
            self.set_status(f"exported {path}", OK_C)
        except Exception as exc:
            messagebox.showerror("Export failed", str(exc), parent=self)

    def restore_backup(self):
        if self.doc is None:
            return
        detected_name = resolve_detected_filename(self.skin.path, self.doc.name) if self.skin else self.doc.name
        target_path = os.path.join(self.skin.path, detected_name) if self.skin else self.doc.path
        backup = target_path + ".acss-backup"
        if not os.path.exists(backup):
            self.set_status("no backup exists for this texture", WARN_C)
            return
        if not messagebox.askyesno(
                "Restore backup",
                f"Replace\n{detected_name}\nwith the backup made before the "
                "first save?", parent=self):
            return
        try:
            shutil.copy2(backup, target_path)
            self.skin_edits.pop(detected_name, None)
            self.skin_edits.pop(self.doc.name, None)
            self.load_doc(target_path)
            self.set_status("backup restored", OK_C)
        except Exception as exc:
            messagebox.showerror("Restore failed", str(exc), parent=self)

    def open_skin_folder(self):
        if self.skin and os.path.isdir(self.skin.path):
            try:
                os.startfile(self.skin.path)  # noqa: S606  (Windows only)
            except Exception as exc:
                self.set_status(f"could not open folder: {exc}", ERR_C)

    def refresh_texture_row(self):
        if not self.skin:
            return
        sel = self.lst_tex.curselection()
        self.textures = scan_textures(self.skin.path)
        self.lst_tex.delete(0, "end")
        for name, w, h, fmt, size in self.textures:
            dims = f"{w}x{h}" if w else "?"
            self.lst_tex.insert("end", f"{name[:26]:<26} {dims:>10}  {fmt:<9} "
                                       f"{human_size(size):>9}")
        if sel:
            idx = min(sel[0], max(0, len(self.textures) - 1))
            self.lst_tex.selection_set(idx)

    # ---------------------------------------------------------------- misc
    def change_root(self):
        path = filedialog.askdirectory(
            parent=self, title="Select the assettocorsa folder",
            initialdir=self.ac_root)
        if not path:
            return
        if not os.path.isdir(os.path.join(path, "content", "cars")):
            messagebox.showerror(
                "Not an AC folder",
                "That folder has no content\\cars inside it.", parent=self)
            return
        self.ac_root = os.path.abspath(path)
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "ac_root.txt"), "w", encoding="utf-8") as fh:
                fh.write(self.ac_root)
        except OSError:
            pass
        self.skin_edits.clear()
        self.tex_layers.clear()
        self.tex_decals.clear()
        self._orig_texels.clear()
        self.car = None
        self.skin = None
        self.load_doc(None)
        self.reload_library(initial=True)

    def set_status(self, text: str, color: str = FG_DIM):
        DEBUG.log(text, "err" if color == ERR_C else "warn" if color == WARN_C
                  else "status" if color == OK_C else "info")
        self.v_status.set(text)
        try:
            ttk.Style(self).configure("Status.TLabel", foreground=color)
        except tk.TclError:
            pass

    def show_help(self):
        messagebox.showinfo(
            f"{APP_NAME} {APP_VERSION}",
            "WORKFLOW\n"
            "  1. pick a car, then a skin, then a texture\n"
            "  2. use COLOR LAYERS to add separate color edits (+ Color),\n"
            "     or click 'Randomize Each Texture Color' to isolate every\n"
            "     displayed color in the texture and give each a random color\n"
            "  3. set 'view' to highlight or isolate to inspect the active layer's\n"
            "     selection mask\n"
            "  4. add text and patterns in the LIVERY BUILDER tab if you want\n"
            "     artwork on the skin, and bake them in\n"
            "  5. Apply all layers (or switch textures to edit more files),\n"
            "     then 'Save as NEW skin' to write all edited files under their\n"
            "     exact detected names plus a fresh livery.png and a fresh\n"
            "     preview.jpg rendered in the new colours\n\n"
            "LIVERY BUILDER TAB\n"
            "  '+ Text' writes in any font on this machine; '+ Pattern' drops\n"
            "  a weed leaf, flames, fire, buds, skull, flower, star and more\n"
            "  click the texture to place the selected element, or use the\n"
            "  across / down sliders; size, rotation, opacity, colour, a 2nd\n"
            "  colour for gradients, and an outline for text\n"
            "  'repeat it over the whole texture' tiles a pattern across the\n"
            "  sheet, with scatter to break up the grid\n"
            "  'Bake decals into the texture' writes them into the pixels at\n"
            "  full resolution — the alpha (gloss) channel is left alone\n\n"
            "ISOLATION\n"
            "  hue+sat+val  one specific shade\n"
            "  hue only     every tone of that colour, shadows and highlights\n"
            "               included — best for car paint\n"
            "  rgb          plain distance in RGB\n"
            "  keep shadows / keep highlights push very dark and very bright\n"
            "  pixels out of the selection, so chrome, glass and black trim\n"
            "  are left alone\n"
            "  contiguous   only the patch you clicked\n\n"
            "VIEW\n"
            "  click sample · drag pan · wheel zoom · f fit\n"
            "  the Car preview tab recolours the skin's preview render from the\n"
            "  changed textures (original vs edited DDS), so you can judge the\n"
            "  result on the car — the same render is written as the new skin's\n"
            "  preview.jpg when you save\n\n"
            "KEYS\n"
            "  Ctrl+Z / Ctrl+Y undo, redo\n"
            "  Ctrl+Enter      apply all layers\n"
            "  Ctrl+S          save as new skin\n"
            "  Ctrl+1 to 4     jump to the PAINT, TYRES, FLAMES or WIDEBODY tab\n"
            "  Ctrl+F          find a car (Esc clears the search)\n"
            "  F12             the debug log\n\n"
            "TIPS\n"
            "  hover a button or a colour chip for a note; right-click a colour\n"
            "  chip to copy its hex code\n"
            "  a dot in front of the window title means there are edits that\n"
            "  have not been saved yet\n\n"
            "Overwriting a texture copies the original to '<name>.acss-backup'\n"
            "first, and 'Restore from backup' puts it back.",
            parent=self)

    def has_unsaved_edits(self) -> bool:
        """True while some edited texture has not been saved to the skin."""
        return bool(self.skin_edits) or bool(self.doc is not None and self.doc.dirty)

    def confirm_close(self) -> bool:
        """True when the window may close: nothing is unsaved, or the user
        says to quit anyway."""
        self._stash_current_doc_edit()
        if self.has_unsaved_edits():
            return bool(messagebox.askyesno(
                "Unsaved changes",
                "There are edited textures that have not been saved to disk.\n\n"
                "Quit anyway?",
                parent=self))
        return True

    def on_close(self):
        if self.confirm_close():
            self.winfo_toplevel().destroy()


def subject_mask(rgb01: np.ndarray) -> np.ndarray:
    """Rough mask of the car in an AC preview render."""
    h, w = rgb01.shape[:2]
    edge = max(4, int(w * 0.06))
    border = np.concatenate([rgb01[:, :edge], rgb01[:, -edge:]], axis=1)
    bg = np.median(border, axis=1)
    diff = np.abs(rgb01 - bg[:, None, :]).max(axis=-1)
    subj = np.clip((diff - 0.05) / 0.06, 0.0, 1.0)
    img = Image.fromarray((subj * 255.0).astype(np.uint8), "L")
    img = img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.5))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# car preview, measured from the edited textures
#
# The preview render is repainted from what actually changed in the DDS: the
# original and the edited texels are compared colour family by colour family
# (24 hue families plus 5 grey/black/white ones), and each family's change is
# carried over to the matching colour in the render. Whatever produced the
# edit (layers, randomize, baked decals, contiguous picks) is measured the
# same way, so the picture follows the written textures, not the settings.
# ---------------------------------------------------------------------------
TRANSFER_SAMPLE_MAX = 512      # texels per side compared, original vs edit
TRANSFER_CHANGED_MIN = 12      # RGB difference that counts a texel as repainted
TRANSFER_HUE_BINS = 24         # colour families of 15 degrees
TRANSFER_GREY_BINS = 5         # black .. white families for unsaturated colour
TRANSFER_GREY_SAT = 0.15       # below this saturation a colour counts as grey
TRANSFER_DARK_VAL = 0.08       # below this brightness a colour counts as black
TRANSFER_MIN_AREA = 0.002      # families smaller than this share are ignored
PREVIEW_HUE_TOL = 9.0          # degrees fully matched around a family's hue
PREVIEW_HUE_SOFT = 1.2         # ramp past it, as a fraction of the tolerance
PREVIEW_SHADOW_GUARD = 0.10    # render pixels darker than this are eased out
PREVIEW_HIGHLIGHT_GUARD = 0.04
PREVIEW_DEBOUNCE_MS = 120      # live Car Preview waits for slider moves to settle
NON_COLOUR_HINTS = ("_nm", "_normal", "_norm", "_ao", "_map", "metal_detail",
                    "_blur", "damage", "dirt")


def texture_drives_preview(name: str) -> bool:
    """Whether edits to this texture should show up in the car preview."""
    low = name.lower()
    if os.path.splitext(low)[0] in BADGE_NAMES or low in PREVIEW_NAMES:
        return False
    return not any(hint in low for hint in NON_COLOUR_HINTS)


def sample_texels(arr: np.ndarray, max_side: int = TRANSFER_SAMPLE_MAX,
                  channels: int = 3) -> tuple[np.ndarray, int]:
    """Every n-th texel (RGB, or RGBA with channels=4), n chosen so the
    longest side is <= max_side.

    Plain striding keeps every sample a real texel, so an original and its
    edit sampled with the same stride line up texel for texel.
    """
    h, w = arr.shape[:2]
    step = max(1, int(math.ceil(max(h, w) / float(max_side))))
    return np.ascontiguousarray(arr[::step, ::step, :channels]), step


def texel_rgb_pair(orig: np.ndarray, new: np.ndarray, dp: DetailPaint | None):
    """(original RGB, edited RGB) of sampled RGBA texels.  With `dp` (the game
    tints the sheet with a detail texture) both are the colours the game
    shows, so the preview follows the paint as it looks in game."""
    if dp is not None and orig.shape[-1] == 4 and new.shape[-1] == 4:
        o, n = dp.effective_pair(orig, new)
        return np.ascontiguousarray(o), np.ascontiguousarray(n)
    return np.ascontiguousarray(orig[..., :3]), np.ascontiguousarray(new[..., :3])


def original_texels(path: str, cache: dict | None = None):
    """((height, width), stride, RGBA samples) of a texture file, cached."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = os.path.normcase(os.path.abspath(path))
    stamp = (st.st_mtime_ns, st.st_size)
    if cache is not None:
        hit = cache.get(key)
        if hit is not None and hit[0] == stamp:
            return hit[1]
    arr = load_rgba_any(path)
    if arr is None:
        return None
    samples, step = sample_texels(arr, channels=4)
    info = (arr.shape[:2], step, samples)
    if cache is not None:
        cache[key] = (stamp, info)
    return info


def texel_pair(info, new_arr: np.ndarray, dp: DetailPaint | None = None
               ) -> tuple[np.ndarray, np.ndarray, float]:
    """(original RGB samples, edited RGB samples, texel area of one sample)."""
    (h, w), step, orig = info
    if new_arr.shape[:2] != (h, w):
        new_arr = np.asarray(resize_rgba(new_arr, (w, h), Image.NEAREST),
                             dtype=np.uint8)
    o, n = texel_rgb_pair(orig, new_arr[::step, ::step], dp)
    return o, n, float(step * step)


def skin_texel_pairs(src_skin_path: str, edited: dict[str, np.ndarray],
                     cache: dict | None = None, details=None) -> list:
    """Original-vs-edited texel pairs for every edited colour texture.
    details(name) gives the DetailPaint of a sheet the game tints, or None."""
    pairs = []
    for name, arr in edited.items():
        if not texture_drives_preview(name):
            continue
        path = os.path.join(src_skin_path,
                            resolve_detected_filename(src_skin_path, name))
        info = original_texels(path, cache)
        if info is not None:
            dp = None
            if details is not None:
                try:
                    dp = details(name)
                except Exception:
                    traceback.print_exc()
            pairs.append(texel_pair(info, arr, dp))
    return pairs


@dataclass
class ColorTransfer:
    """How one colour family of the original textures looks in the edit."""
    grey: bool                       # the original colour is black/grey/white
    src_h: float
    src_s: float
    src_v: float
    tgt_h: float = 0.0
    tgt_s: float = 0.0
    tgt_v: float = 0.0
    hue_shift: float | None = None   # turns; None sets the hue to tgt_h
    strength: float = 0.0            # 0 = this colour was left as it was


def _wrap_hue(d):
    return ((d + 0.5) % 1.0) - 0.5


def _circ_mean(hue: np.ndarray, weight: np.ndarray) -> float:
    ang = hue.astype(np.float64) * (2.0 * math.pi)
    w = weight.astype(np.float64) + 1e-6
    return (math.atan2(float((np.sin(ang) * w).sum()),
                       float((np.cos(ang) * w).sum())) / (2.0 * math.pi)) % 1.0


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _colour_family(hsv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Family index per pixel: hue families first, then grey by brightness."""
    h, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    grey = (s < TRANSFER_GREY_SAT) | (v < TRANSFER_DARK_VAL)
    hue_fam = np.floor(h * TRANSFER_HUE_BINS + 0.5).astype(np.int32) % TRANSFER_HUE_BINS
    grey_fam = TRANSFER_HUE_BINS + np.minimum(
        (v * TRANSFER_GREY_BINS).astype(np.int32), TRANSFER_GREY_BINS - 1)
    return np.where(grey, grey_fam, hue_fam), grey


def color_transfers(pairs: list) -> list[ColorTransfer]:
    """Measure, colour family by colour family, how the textures were repainted.

    `pairs` holds (original RGB samples, edited RGB samples, texel area). A
    family's strength is how much of it was repainted, so a decal over a small
    part of the paint barely moves it while a full recolour moves it all the
    way; families left alone are kept too, so they hold on to their pixels.
    """
    if not pairs:
        return []
    o8 = np.concatenate([p[0].reshape(-1, 3) for p in pairs])
    n8 = np.concatenate([p[1].reshape(-1, 3) for p in pairs])
    wt = np.concatenate([np.full(p[0].reshape(-1, 3).shape[0], p[2], np.float64)
                         for p in pairs])
    if len(o8) == 0:
        return []
    changed = np.abs(n8.astype(np.int16) - o8.astype(np.int16)).max(axis=1) \
        > TRANSFER_CHANGED_MIN
    if int(changed.sum()) < 16:
        return []

    nfam = TRANSFER_HUE_BINS + TRANSFER_GREY_BINS
    ohsv = rgb_to_hsv_np(o8.astype(np.float32) / 255.0)
    fam, _ = _colour_family(ohsv)
    area = np.bincount(fam, weights=wt, minlength=nfam)
    area_chg = np.bincount(fam[changed], weights=wt[changed], minlength=nfam)
    min_area = float(wt.sum()) * TRANSFER_MIN_AREA

    chg = np.flatnonzero(changed)
    fam_c = fam[chg]
    wt_c = wt[chg]
    ohsv_c = ohsv[chg]
    nhsv_c = rgb_to_hsv_np(n8[chg].astype(np.float32) / 255.0)
    nfam_c, ngrey_c = _colour_family(nhsv_c)

    out: list[ColorTransfer] = []
    for k in range(nfam):
        if area[k] <= 0 or area[k] < min_area:
            continue
        grey = k >= TRANSFER_HUE_BINS
        strength = _smoothstep(0.08, 0.5, float(area_chg[k] / area[k]))
        in_k = fam_c == k
        if strength <= 0.01 or int(in_k.sum()) < 8:
            src = ohsv[fam == k]
            out.append(ColorTransfer(
                grey=grey, src_h=_circ_mean(src[:, 0], src[:, 1]),
                src_s=float(np.median(src[:, 1])),
                src_v=float(np.median(src[:, 2]))))
            continue

        src, dst = ohsv_c[in_k], nhsv_c[in_k]
        # the colour most of this family was repainted to
        dom = int(np.argmax(np.bincount(nfam_c[in_k], weights=wt_c[in_k],
                                        minlength=nfam)))
        if dom < TRANSFER_HUE_BINS:
            near = ~ngrey_c[in_k] & (np.abs(_wrap_hue(
                dst[:, 0] - dom / float(TRANSFER_HUE_BINS)))
                <= 1.5 / TRANSFER_HUE_BINS)
        else:
            centre = (dom - TRANSFER_HUE_BINS + 0.5) / TRANSFER_GREY_BINS
            near = ngrey_c[in_k] & (np.abs(dst[:, 2] - centre)
                                    <= 1.5 / TRANSFER_GREY_BINS)
        if int(near.sum()) >= 8:
            src, dst = src[near], dst[near]

        t = ColorTransfer(
            grey=grey,
            src_h=_circ_mean(src[:, 0], src[:, 1]),
            src_s=float(np.median(src[:, 1])),
            src_v=float(np.median(src[:, 2])),
            tgt_h=_circ_mean(dst[:, 0], dst[:, 1]),
            tgt_s=float(np.median(dst[:, 1])),
            tgt_v=float(np.median(dst[:, 2])),
            strength=strength)
        if not grey and dom < TRANSFER_HUE_BINS:
            # colour to colour: shift the hue, keep the render's hue variation
            t.hue_shift = float(np.median(_wrap_hue(dst[:, 0] - src[:, 0])))
        out.append(t)
    return out


def _tone(x, src: float, dst: float):
    """Move `x` so `src` lands on `dst`, keeping the spread around it."""
    if abs(dst - src) < 1e-3:
        return x
    if dst < src:
        return x * (dst / max(src, 1e-4))
    return 1.0 - (1.0 - x) * ((1.0 - dst) / max(1.0 - src, 1e-4))


def _transfer_mask(t: ColorTransfer, h, s, v):
    """How much each render pixel looks like the transfer's original colour."""
    if t.grey:
        # white paint in a render picks up a tint from the sky and the room
        # (saturation up to ~0.2), so greys are matched generously
        m = _falloff(s, max(0.15, t.src_s + 0.10), 1.2)
        return m * _falloff(np.abs(v - t.src_v), 0.22, 1.0)
    dh = np.abs(h - t.src_h)
    dh = np.minimum(dh, 1.0 - dh) * 360.0
    floor = min(0.2, max(0.06, t.src_s * 0.5))
    return _falloff(dh, PREVIEW_HUE_TOL, PREVIEW_HUE_SOFT) * \
        np.clip(s / floor, 0.0, 1.0)


def _transfer_hsv(t: ColorTransfer, hsv: np.ndarray) -> np.ndarray:
    h, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    if t.hue_shift is not None:
        nh = (h + np.float32(t.hue_shift)) % 1.0
    else:
        nh = np.full_like(h, t.tgt_h)
    ns = np.clip(_tone(s, t.src_s, t.tgt_s), 0.0, 1.0)
    nv = np.clip(_tone(v, t.src_v, t.tgt_v), 0.0, 1.0)
    return np.stack([nh, ns, nv], axis=-1).astype(np.float32)


def apply_color_transfers(arr: np.ndarray, transfers: list[ColorTransfer],
                          subject: np.ndarray | None = None,
                          progress=None) -> np.ndarray:
    """Repaint a preview render (uint8 HxWx4) the way the textures changed."""
    active = [t for t in transfers if t.strength > 0.01]
    if not active:
        return arr
    rgb01 = arr[..., :3].astype(np.float32) / 255.0
    val = rgb01.max(axis=-1)
    guard = np.clip(val / PREVIEW_SHADOW_GUARD, 0.0, 1.0) * \
        np.clip((1.0 - val) / PREVIEW_HIGHLIGHT_GUARD, 0.0, 1.0)
    if subject is not None:
        guard = guard * subject
    sel = guard > 0.002
    if not np.any(sel):
        return arr

    rgb = rgb01[sel]
    hsv = rgb_to_hsv_np(rgb)
    h, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    total = np.zeros_like(h)
    masks = []
    for t in transfers:
        m = _transfer_mask(t, h, s, v)
        total += m
        if t.strength > 0.01:
            masks.append((t, m))
    # overlapping families share a pixel rather than stacking up on it
    share = guard[sel] / np.maximum(total, 1.0)

    acc = np.zeros_like(rgb)
    for i, (t, m) in enumerate(masks):
        w = m * share * np.float32(t.strength)
        idx = w > 0.002
        if np.any(idx):
            moved = hsv_to_rgb_np(_transfer_hsv(t, hsv[idx]))
            acc[idx] += (moved - rgb[idx]) * w[idx][:, None]
        if progress is not None:
            progress((i + 1) / float(len(masks)))

    out = arr.copy()
    view = out[..., :3]
    view[sel] = np.clip((rgb + acc) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return out


def find_preview_file(skin_path: str) -> str | None:
    """Path of the skin's preview render, or None when it has none."""
    for cand in PREVIEW_NAMES:
        p = os.path.join(skin_path, resolve_detected_filename(skin_path, cand))
        if os.path.isfile(p):
            return p
    return None


def render_new_preview(src_skin_path: str, edited: dict[str, np.ndarray],
                       max_side: int = PREVIEW_OUT_MAX, cache: dict | None = None,
                       progress=None, details=None) -> tuple[Image.Image, str] | None:
    """Build a fresh preview render for a new skin from its edited textures.

    `edited` maps texture file names to their edited RGBA pixels. Each is
    compared with the same file in `src_skin_path`, and the colour change
    measured there is applied to the source skin's preview picture at its
    full size. details(name) gives the DetailPaint of a sheet the game tints
    with a detail texture, so that sheet is measured in the colours the game
    shows (the preview picture shows those too). Returns (image, source file
    name), or None when the skin has no preview, the preview itself was
    edited by hand, or no texture change shows up in its colours.
    """
    src = find_preview_file(src_skin_path)
    if src is None:
        return None
    src_low = os.path.basename(src).lower()
    if any(name.lower() == src_low for name in edited):
        return None          # the preview was edited directly: keep that one
    transfers = color_transfers(skin_texel_pairs(src_skin_path, edited, cache,
                                                 details=details))
    if not any(t.strength > 0.01 for t in transfers):
        return None
    try:
        with Image.open(src) as im:
            im.load()
            img = im.convert("RGBA")
    except Exception:
        return None
    longest = max(img.size)
    if longest > max_side:
        k = max_side / float(longest)
        img = img.resize((max(1, int(round(img.width * k))),
                          max(1, int(round(img.height * k)))), Image.LANCZOS)
    out = np.asarray(img, dtype=np.uint8).copy()
    subject = subject_mask(out[..., :3].astype(np.float32) / 255.0)
    out = apply_color_transfers(out, transfers, subject, progress=progress)
    return Image.fromarray(out, "RGBA").convert("RGB"), os.path.basename(src)


class NewSkinDialog(tk.Toplevel):
    def __init__(self, master, car: CarInfo, skin: SkinInfo,
                 edited_names: list[str] | None = None,
                 has_preview: bool = True):
        super().__init__(master)
        self.title("Save as new skin")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.result = None
        self.transient(master.winfo_toplevel())
        self.grab_set()

        base = re.sub(r"[^a-z0-9_]+", "_", (skin.folder or "skin").lower()).strip("_")
        folder = f"{base}_recolor"
        i = 2
        while os.path.exists(os.path.join(car.path, "skins", folder)):
            folder = f"{base}_recolor{i}"
            i += 1
        disp = (skin.display or skin.folder) + " recolour"

        frm = ttk.Frame(self, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"Copy  {skin.folder}  to a new skin of "
                            f"{car.folder}", style="Title.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        ttk.Label(frm, text="folder name").grid(row=1, column=0, sticky="w",
                                                padx=(0, 8))
        self.v_folder = tk.StringVar(value=folder)
        e1 = ttk.Entry(frm, textvariable=self.v_folder, width=38)
        e1.grid(row=1, column=1, sticky="ew", pady=2)

        ttk.Label(frm, text="display name").grid(row=2, column=0, sticky="w",
                                                 padx=(0, 8))
        self.v_display = tk.StringVar(value=disp)
        ttk.Entry(frm, textvariable=self.v_display, width=38).grid(
            row=2, column=1, sticky="ew", pady=2)

        names_str = ", ".join(edited_names) if edited_names else "current texture"
        ttk.Label(
            frm,
            text=f"Every file of the original skin is copied, all edited\n"
                 f"textures ({names_str}) are written under their exact\n"
                 f"detected names, and a new livery.png is generated.",
            foreground=FG_DIM,
            justify="left",
            wraplength=360,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 6))

        self.v_newpreview = tk.BooleanVar(value=bool(has_preview))
        chk = ttk.Checkbutton(
            frm, variable=self.v_newpreview,
            text="generate a new preview picture in the new colours"
                 if has_preview else
                 "generate a new preview picture (this skin has none)")
        chk.grid(row=4, column=0, columnspan=2, sticky="w")
        if not has_preview:
            chk.state(["disabled"])
        ttk.Label(
            frm,
            text="The skin's preview render is recoloured by the colour change\n"
                 "measured in the edited DDS — an approximation, not a new 3D\n"
                 "render.",
            foreground=FG_DIM, justify="left", wraplength=360,
        ).grid(row=5, column=0, columnspan=2, sticky="w", padx=(22, 0),
               pady=(0, 12))

        btns = ttk.Frame(frm)
        btns.grid(row=6, column=0, columnspan=2, sticky="e")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right",
                                                                   padx=(6, 0))
        ttk.Button(btns, text="Create skin", style="Accent.TButton",
                   command=self._ok).pack(side="right")
        e1.focus_set()
        e1.selection_range(0, "end")
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _ok(self):
        folder = re.sub(r'[<>:"/\\|?*]', "_", self.v_folder.get().strip())
        if not folder:
            messagebox.showerror("Name required", "Enter a folder name.",
                                 parent=self)
            return
        self.result = (folder, self.v_display.get().strip() or folder,
                       bool(self.v_newpreview.get()))
        self.destroy()


class NewCarDialog(tk.Toplevel):
    """Folder / display name and drift options for 'Save as New Drift Car'."""

    def __init__(self, master, car: CarInfo):
        super().__init__(master)
        self.title("Save as new car")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.result = None
        self.transient(master.winfo_toplevel())
        self.grab_set()
        cars_dir = os.path.dirname(car.path)
        base = re.sub(r"[^a-z0-9_]+", "_", car.folder.lower()).strip("_")
        folder, i = f"${base}_drift", 2
        while os.path.exists(os.path.join(cars_dir, folder)):
            folder, i = f"${base}_drift{i}", i + 1
        self.cars_dir = cars_dir

        frm = ttk.Frame(self, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"Copy  {car.folder}  to a new car",
                  style="Title.TLabel").grid(row=0, column=0, columnspan=2,
                                             sticky="w", pady=(0, 10))
        ttk.Label(frm, text="folder name").grid(row=1, column=0, sticky="w", padx=(0, 8))
        self.v_folder = tk.StringVar(value=folder)
        e1 = ttk.Entry(frm, textvariable=self.v_folder, width=40)
        e1.grid(row=1, column=1, sticky="ew", pady=2)
        ttk.Label(frm, text="display name").grid(row=2, column=0, sticky="w", padx=(0, 8))
        self.v_display = tk.StringVar(value=f"{car_display_name(car)} Drift")
        ttk.Entry(frm, textvariable=self.v_display, width=40).grid(
            row=2, column=1, sticky="ew", pady=2)

        self.v_drift = tk.BooleanVar(value=True)
        self.v_gear = tk.BooleanVar(value=True)
        ttk.Checkbutton(frm, variable=self.v_drift,
                        text="apply the drift package (apply_drift_mod.py settings)").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Checkbutton(frm, variable=self.v_gear,
                        text="copy gearing from the drift reference car").grid(
            row=4, column=0, columnspan=2, sticky="w", padx=(22, 0))
        ttk.Label(
            frm,
            text="Everything in the car folder is copied: models (including an\n"
                 "exported widebody .kn5), skins, unsaved paint edits on the\n"
                 "current skin, sounds. data.acd is unpacked into a data folder.\n"
                 "Widebody changes must be exported on the Widebody tab first.",
            foreground=FG_DIM, justify="left", wraplength=380,
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 12))

        btns = ttk.Frame(frm)
        btns.grid(row=6, column=0, columnspan=2, sticky="e")
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(btns, text="Create car", style="Accent.TButton",
                   command=self._ok).pack(side="right")
        e1.focus_set()
        e1.selection_range(0, "end")
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _ok(self):
        folder = self.v_folder.get().strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", folder or ""):
            messagebox.showerror("Folder name", "Use letters, digits, _ and - only.",
                                 parent=self)
            return
        if os.path.exists(os.path.join(self.cars_dir, folder)):
            messagebox.showerror("Exists", f"{folder} already exists.", parent=self)
            return
        self.result = (folder, self.v_display.get().strip() or folder,
                       bool(self.v_drift.get()), bool(self.v_gear.get()))
        self.destroy()


# ============================================================================
# AC Car Studio: the skin studio and the Widebody Lab in one window
# ============================================================================
SUITE_NAME = "AC Car Studio"


WIDEBODY_ENABLED = os.environ.get("ACCS_WIDEBODY") == "1"   # set by "AC Car Studio (Widebody).bat"; False: the Widebody Lab is never loaded, so nothing
#                            reads, edits or re-exports any car .kn5 (encrypted
#                            models get corrupted by a re-export)


# (random colours are now chosen by the two GENERATE buttons in the top bar)
PAINT_ENABLED = False      # True: also add the weed tile + random pattern livery.


def enforce_raw_copy(src_car: str, new_car: str, log=print, skip_models: bool = False) -> int:
    """A new car is a RAW copy of its source: the only files allowed to differ
    are the drift setup (data folder, *.ini), DDS textures, the new skin's own
    files, and the two small text files that name the car (ui_car.json and
    sfx/GUIDs.txt).  Anything else - the .kn5 models above all - that is not
    byte-identical to the source is restored from the source.  Returns the
    number of files restored."""
    skip_dirs = {"data", "data_backup_original"}
    skip_names = {"data.acd", "data.acd.bak"}
    old_bank = os.path.basename(src_car.rstrip("\\/")).lower() + ".bank"
    new_bank = os.path.basename(new_car.rstrip("\\/")).lower() + ".bank"
    restored = 0
    for root, dirs, files in os.walk(src_car):
        rel_dir = os.path.relpath(root, src_car)
        parts = [] if rel_dir == "." else rel_dir.replace("\\", "/").lower().split("/")
        dirs[:] = [d for d in dirs
                   if not (not parts and d.lower() in skip_dirs)
                   and not (not parts and d.lower() == "skins")]   # skins: new/edited DDS + generated files
        for f in files:
            low = f.lower()
            rel = "/".join(parts + [low])
            if (not parts and low in skip_names) or low.endswith(".acss-backup"):
                continue
            if low.endswith((".ini", ".dds")):          # drift setup / new textures
                continue
            if skip_models and low.endswith(".kn5"):    # widebody export wrote it
                continue
            if rel in ("ui/ui_car.json", "sfx/guids.txt"):
                continue
            s = os.path.join(root, f)
            name = new_bank if (parts == ["sfx"] and low == old_bank) else f
            d = os.path.normpath(os.path.join(new_car, rel_dir if rel_dir != "." else "", name))
            if not os.path.isfile(d) or not filecmp.cmp(s, d, shallow=False):
                os.makedirs(os.path.dirname(d), exist_ok=True)
                shutil.copyfile(s, d)
                restored += 1
                log(f"raw copy: {os.path.relpath(d, new_car)} restored from the original")
    log(f"raw copy check: all models and other files match the original"
        + (f" ({restored} restored)" if restored else ""))
    return restored


def load_widebody(force: bool = False):
    """(module, problem): widebody_lab_obj.py from next to this file, or None
    and the reason when it is missing or will not load - the paint side then
    runs on its own.  force=True loads it even when the Widebody tab is off
    (the RANDOM LOOK + WIDEBODY button)."""
    if not WIDEBODY_ENABLED and not force:
        return None, ""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.append(here)
    try:
        import widebody_lab_obj
    except Exception as exc:  # any failure just means "no Widebody tab"
        traceback.print_exc()
        return None, f"{type(exc).__name__}: {exc}"
    if not hasattr(widebody_lab_obj, "build_gui"):
        return None, "widebody_lab_obj.py is an older version with no tab mode"
    return widebody_lab_obj, ""


def car_display_name(car: CarInfo) -> str:
    """Brand and model, without the folder name CarInfo.label adds."""
    title = car.name or car.folder
    if car.brand and not title.lower().startswith(car.brand.lower()):
        title = f"{car.brand} {title}"
    return title


# ---------------------------------------------------------------------------
# external debug window
# ---------------------------------------------------------------------------
import queue as _queue
import threading as _threading

DEBUG_LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "ac_studio_debug.log")


class DebugHub:
    """Collects everything the app prints (stdout, stderr, tracebacks, status
    line messages, Tk callback errors) so the debug window can show it, and
    mirrors it to ac_studio_debug.log.  Safe to call from any thread."""

    def __init__(self):
        self.q = _queue.Queue()
        self.history = []          # [(text, tag)] so a window opened late catches up
        self._t0 = time.time()
        self._lock = _threading.Lock()
        self._fh = None
        try:
            # Keep the log from growing without limit: past 2 MB the old file
            # becomes <name>.1 and a fresh log starts.
            if os.path.getsize(DEBUG_LOG_FILE) > 2 * 1024 * 1024:
                os.replace(DEBUG_LOG_FILE, DEBUG_LOG_FILE + ".1")
        except OSError:
            pass
        try:
            self._fh = open(DEBUG_LOG_FILE, "a", encoding="utf-8", buffering=1)
            self._fh.write(f"\n===== session {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        except OSError:
            self._fh = None

    def log(self, text: str, tag: str = "info"):
        if not text:
            return
        stamp = f"[{time.time() - self._t0:8.2f}s] "
        for line in str(text).rstrip("\n").splitlines() or [""]:
            item = (stamp + line, tag)
            with self._lock:
                self.history.append(item)
                if len(self.history) > 5000:
                    del self.history[:1000]
                if self._fh:
                    try:
                        self._fh.write(item[0] + "\n")
                    except (OSError, ValueError):
                        self._fh = None
            self.q.put(item)

    def install(self):
        """Tee stdout / stderr into the hub (works under pythonw, where they are None)."""
        hub = self

        class _Tee:
            def __init__(self, orig, tag):
                self.orig, self.tag, self._buf = orig, tag, ""

            def write(self, s):
                if self.orig is not None:
                    try:
                        self.orig.write(s)
                    except Exception:
                        pass
                self._buf += s
                while "\n" in self._buf:
                    line, self._buf = self._buf.split("\n", 1)
                    hub.log(line, self.tag)
                return len(s)

            def flush(self):
                if self.orig is not None:
                    try:
                        self.orig.flush()
                    except Exception:
                        pass

            def isatty(self):
                return False

        sys.stdout = _Tee(sys.stdout, "out")
        sys.stderr = _Tee(sys.stderr, "err")
        old_hook = sys.excepthook

        def _hook(et, ev, tb):
            hub.log("".join(traceback.format_exception(et, ev, tb)), "err")
            try:
                old_hook(et, ev, tb)
            except Exception:
                pass
        sys.excepthook = _hook
        try:
            _threading.excepthook = lambda a: hub.log(
                "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)), "err")
        except Exception:
            pass
        hub.log(f"debug hub started - python {sys.version.split()[0]}, "
                f"Pillow {getattr(Image, '__version__', '?')}, numpy {np.__version__}")


DEBUG = DebugHub()
BATCH_ALL = False    # set by --all-cars (ILLEGAL.bat)


class DebugWindow(tk.Toplevel):
    """A separate window that shows the live log.  Close it any time; F12 or the
    Debug button in the main window brings it back with the full history."""

    TAGS = {"info": "#c8d3e0", "out": "#9fb4cc", "err": "#ff7b72",
            "status": "#7ee787", "warn": "#e3b341"}

    def __init__(self, master):
        super().__init__(master)
        self.title("AC Car Studio - Debug")
        self.geometry("900x520+80+80")
        self.configure(bg="#0d1117")
        bar = tk.Frame(self, bg="#161b22")
        bar.pack(fill="x")
        self.autoscroll = tk.BooleanVar(value=True)
        self.errors_only = tk.BooleanVar(value=False)
        for label, cmd in (("Clear", self.clear), ("Copy all", self.copy_all),
                           ("Save…", self.save), ("Open log file", self.open_log)):
            tk.Button(bar, text=label, command=cmd, bg="#21262d", fg="#c9d1d9",
                      relief="flat", padx=10).pack(side="left", padx=4, pady=4)
        for label, var in (("Auto-scroll", self.autoscroll), ("Errors only", self.errors_only)):
            tk.Checkbutton(bar, text=label, variable=var, bg="#161b22", fg="#c9d1d9",
                           selectcolor="#0d1117", activebackground="#161b22",
                           command=self._refill if var is self.errors_only else None
                           ).pack(side="left", padx=8)
        self.count = tk.Label(bar, text="", bg="#161b22", fg="#8b949e")
        self.count.pack(side="right", padx=8)
        body = tk.Frame(self, bg="#0d1117")
        body.pack(fill="both", expand=True)
        self.text = tk.Text(body, bg="#0d1117", fg="#c9d1d9", insertbackground="#c9d1d9",
                            font=("Consolas", 10), wrap="none", state="disabled", borderwidth=0)
        ys = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        xs = ttk.Scrollbar(body, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)
        for tag, col in self.TAGS.items():
            self.text.tag_configure(tag, foreground=col)
        self.lines = 0
        self._refill()
        self._poll()

    def _append(self, text, tag):
        if self.errors_only.get() and tag != "err":
            return
        self.text.configure(state="normal")
        self.text.insert("end", text + "\n", tag if tag in self.TAGS else "info")
        self.text.configure(state="disabled")
        self.lines += 1

    def _refill(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.lines = 0
        with DEBUG._lock:
            hist = list(DEBUG.history)
            try:                      # history already holds everything queued
                while True:
                    DEBUG.q.get_nowait()
            except _queue.Empty:
                pass
        for text, tag in hist:
            self._append(text, tag)
        self._after_update()

    def _after_update(self):
        self.count.configure(text=f"{self.lines} lines")
        if self.autoscroll.get():
            self.text.see("end")

    def _poll(self):
        try:
            changed = False
            for _ in range(500):
                text, tag = DEBUG.q.get_nowait()
                if self.winfo_exists():
                    self._append(text, tag)
                    changed = True
        except _queue.Empty:
            pass
        if changed:
            self._after_update()
        try:
            self.after(150, self._poll)
        except tk.TclError:
            pass

    def clear(self):
        with DEBUG._lock:
            DEBUG.history.clear()
        self._refill()

    def copy_all(self):
        self.clipboard_clear()
        self.clipboard_append(self.text.get("1.0", "end"))

    def save(self):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".log",
                                            initialfile="ac_studio_debug.log")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.text.get("1.0", "end"))

    def open_log(self):
        try:
            os.startfile(DEBUG_LOG_FILE)
        except Exception as exc:
            DEBUG.log(f"cannot open log file: {exc}", "warn")


def files_under(folder: str) -> int:
    """How many files a folder holds, counting everything below it (0 if missing)."""
    if not os.path.isdir(folder):
        return 0
    return sum(len(files) for _r, _d, files in os.walk(folder))


class BatchControl(tk.Toplevel):
    """Pause, resume or stop the ILLEGAL run.  Pause and stop take effect between
    cars: the car in progress always finishes, so none is left half-written."""

    def __init__(self, master, total: int):
        super().__init__(master)
        self.title("ILLEGAL run - controls")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.total = total
        self.paused = False
        self.stop_requested = False
        self.busy = False
        self.v_status = tk.StringVar(value=f"0 of {total} done")
        self.v_detail = tk.StringVar(value="starting...")
        tk.Label(self, textvariable=self.v_status, bg=BG, fg=FG,
                 font=("Segoe UI Semibold", 11)).pack(padx=14, pady=(12, 2), anchor="w")
        tk.Label(self, textvariable=self.v_detail, bg=BG, fg=FG_DIM,
                 font=("Segoe UI", 9), justify="left", wraplength=440
                 ).pack(padx=14, anchor="w")
        row = tk.Frame(self, bg=BG)
        row.pack(padx=14, pady=12, fill="x")
        self.btn_pause = tk.Button(row, text="Pause", width=12, command=self.toggle_pause,
                                   bg=ACCENT, fg="#071019", relief="flat",
                                   font=("Segoe UI Semibold", 10), padx=10, pady=4,
                                   cursor="hand2")
        self.btn_pause.pack(side="left")
        self.btn_stop = tk.Button(row, text="Stop after this car", command=self.request_stop,
                                  bg=BG3, fg=FG, relief="flat",
                                  font=("Segoe UI Semibold", 10), padx=10, pady=4,
                                  cursor="hand2")
        self.btn_stop.pack(side="left", padx=(8, 0))
        self.protocol("WM_DELETE_WINDOW", self.request_stop)

    def toggle_pause(self):
        if self.stop_requested:
            return
        self.paused = not self.paused
        self.btn_pause.configure(text="Resume" if self.paused else "Pause")
        if self.paused and self.busy:
            self.v_detail.set("pausing: the car in progress finishes first")
        else:
            self.v_detail.set("paused" if self.paused else "running")
        DEBUG.log("ILLEGAL run " + ("paused" if self.paused else "resumed"), "status")

    def request_stop(self):
        if self.stop_requested:
            return
        self.stop_requested = True
        self.paused = False
        self.btn_pause.configure(state="disabled")
        self.btn_stop.configure(state="disabled")
        self.v_detail.set("stopping after the car in progress...")
        DEBUG.log("ILLEGAL run: stop requested, finishing the car in progress", "warn")

    def car_started(self, n: int, folder: str):
        self.busy = True
        self.v_status.set(f"{n} of {self.total}  -  {folder}")
        self.v_detail.set("generating...")

    def car_finished(self, done: int, ok: int, bad: int):
        self.busy = False
        self.v_status.set(f"{done} of {self.total} done  -  {ok} ok, {bad} failed")
        if self.paused:
            self.v_detail.set("paused: waiting for you to resume")
        elif not self.stop_requested:
            self.v_detail.set("running")

    def finish(self, text: str):
        self.busy = False
        self.v_status.set(text)
        self.v_detail.set("the new cars are written to content\\cars")
        self.btn_pause.configure(state="disabled")
        self.btn_stop.configure(text="Close", state="normal", command=self.destroy)
        self.protocol("WM_DELETE_WINDOW", self.destroy)


class CarStudio(tk.Tk):
    """One window, two workshops.

    PAINT & LIVERY is the skin studio: colours, liveries and decals on the
    skin textures.  WIDEBODY & BODY KIT is the Widebody Lab: arches, aero and
    stance on the car's .kn5 model.  The car picked on the paint side is the
    car the Widebody side opens."""

    def __init__(self, root_dir: str, tab: str = "paint", model: str = "",
                 body_module=None, body_problem: str = ""):
        super().__init__()
        title = f"{SUITE_NAME}  ·  {APP_NAME} {APP_VERSION}"
        if body_module is not None:
            title += f"  +  Widebody Lab {body_module.APP_VER}"
        setup_main_window(self, title, min_w=1100, min_h=700)
        apply_theme(self)
        st = ttk.Style(self)
        st.configure("Mode.TNotebook", background=BG, borderwidth=0,
                     tabmargins=(10, 6, 10, 0))
        st.configure("Mode.TNotebook.Tab", background=BG2, foreground=FG_DIM,
                     padding=(22, 7), borderwidth=0,
                     font=("Segoe UI Semibold", 10))
        st.map("Mode.TNotebook.Tab",
               background=[("selected", ACCENT), ("active", BG3)],
               foreground=[("selected", "#071019"), ("active", FG)])

        # Big master switch: turns the whole Widebody tab off (and keeps it
        # out of every build).  Remembered between runs.
        self._settings_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "studio_settings.json")
        try:
            with open(self._settings_path, encoding="utf-8") as fh:
                _cfg = json.load(fh)
            saved_off = bool(_cfg.get("widebody_disabled", False))
            if str(_cfg.get("group_symbol", "$")) in list(GROUP_SYMBOLS):
                GROUP_STATE["symbol"] = str(_cfg.get("group_symbol", "$"))
            GROUP_STATE["name"] = str(_cfg.get("group_name", ""))[:24]
            COLOR_STATE.update(_cfg.get("color_opts", {}))
            LOOK_STATE.update(_cfg.get("look_opts", {}))
        except Exception:
            saved_off = False
        if BATCH_ALL:
            self.after(1500, self.run_all_cars)   # ILLEGAL.bat: no dialogs, run every car
        else:
            self.after(300, self.ask_group_tag)   # group ID tag picker on every launch
        saved_off = not WIDEBODY_ENABLED  # Widebody tab only on via the Widebody .bat
        self.v_wb_off = tk.BooleanVar(value=saved_off)
        topbar = tk.Frame(self, bg=BG2)
        topbar.pack(fill="x")
        tipped(tk.Checkbutton(
            topbar, text="  DISABLE WIDEBODY TAB", variable=self.v_wb_off,
            command=self._wb_toggle, bg=BG2, fg=FG, activebackground=BG3,
            activeforeground=FG, selectcolor=BG3, font=("Segoe UI Semibold", 13),
            indicatoron=True, padx=14, pady=8, cursor="hand2", anchor="w",
        ), "Takes the WIDEBODY & BODY KIT tab out of every build while ticked.",
        ).pack(side="left")
        tipped(tk.Button(
            topbar, text="  GENERATE RANDOM PAINT + EVERYTHING  ",
            command=lambda: self.generate_everything(random_paint=True),
            bg=ACCENT, fg="#071019",
            activebackground=ACCENT, font=("Segoe UI Semibold", 13), relief="flat",
            padx=14, pady=4, cursor="hand2",
        ), "Recolours every paint texture at random, then builds a new car from "
           "every tab: paint, tyres, flames and widebody.",
        ).pack(side="left", padx=(20, 6), pady=4)
        tipped(tk.Button(
            topbar, text="  GENERATE EVERYTHING (NO RANDOM PAINT)  ",
            command=lambda: self.generate_everything(random_paint=False),
            bg=BG3, fg=FG,
            activebackground=BG3, font=("Segoe UI Semibold", 13), relief="flat",
            padx=14, pady=4, cursor="hand2",
        ), "The same build as the random one, but the paint stays exactly as it is now.",
        ).pack(side="left", padx=(6, 6), pady=4)
        self.btn_group = tipped(tk.Button(
            topbar, text="", command=self.ask_group_tag, bg=BG3, fg=FG,
            activebackground=BG3, font=("Segoe UI Semibold", 13), relief="flat",
            padx=14, pady=4, cursor="hand2"),
            "Group tag at the start of every new car's name and folder. Click to change it.")
        self.btn_group.pack(side="left", padx=(6, 6), pady=4)
        self._refresh_group_btn()
        tipped(tk.Button(
            topbar, text="  DDS ONLY: 2 CUSTOM COLORS  ",
            command=lambda: self.skin.generate_two_color_dds(),
            bg=BG3, fg=FG,
            activebackground=BG3, font=("Segoe UI Semibold", 13), relief="flat",
            padx=14, pady=4, cursor="hand2",
        ), "Pick two colours and recolour every paint texture with just those two. "
           "Saved as a new DDS skin on the selected car; no new car is made.",
        ).pack(side="left", padx=(6, 6), pady=4)
        tipped(tk.Button(
            topbar, text="  NEW CAR: 2 COLORS ON ALL DDS + FLAMES  ",
            command=lambda: self.skin.generate_new_car_two_colors(),
            bg=BG3, fg=FG,
            activebackground=BG3, font=("Segoe UI Semibold", 13), relief="flat",
            padx=14, pady=4, cursor="hand2",
        ), "Pick two colours, recolour every paint and flame texture with them, "
           "then build a new car from the result.",
        ).pack(side="left", padx=(6, 6), pady=4)
        tipped(tk.Button(
            topbar, text="  RANDOM LOOK + WIDEBODY  (SELECTED CAR)  ",
            command=self.random_pattern_car,
            bg="#c026d3", fg="#ffffff", activebackground="#d946ef",
            activeforeground="#ffffff", font=("Segoe UI Semibold", 13), relief="flat",
            padx=14, pady=4, cursor="hand2",
        ), "Two random vivid colours, a tiled pattern and words, and a staggered "
           "widebody, built as a new car from the selected car. The gear beside it "
           "holds the options.",
        ).pack(side="left", padx=(6, 0), pady=4)
        tipped(tk.Button(
            topbar, text=" ⚙ ", command=self.open_look_settings,
            bg="#a21caf", fg="#ffffff", activebackground="#c026d3",
            activeforeground="#ffffff", font=("Segoe UI Semibold", 13), relief="flat",
            padx=8, pady=4, cursor="hand2",
        ), "Options for the RANDOM LOOK button: colours, pattern, words and widebody.",
        ).pack(side="left", padx=(2, 6), pady=4)
        tipped(tk.Button(
            topbar, text="  COLOR OPTIONS  ", command=self.open_color_options,
            bg="#d97706", fg="#ffffff", activebackground="#f59e0b",
            activeforeground="#ffffff", font=("Segoe UI Semibold", 13), relief="flat",
            padx=14, pady=4, cursor="hand2",
        ), "Harmony, neon, distinct colours and the seed for random colours, "
           "plus saved favourites.",
        ).pack(side="left", padx=(6, 6), pady=4)
        tipped(tk.Button(
            topbar, text="  PRINT SKIN  (SKINS FOLDER ONLY)  ",
            command=self.print_skin_only,
            bg="#16a34a", fg="#ffffff", activebackground="#22c55e",
            activeforeground="#ffffff", font=("Segoe UI Semibold", 13), relief="flat",
            padx=14, pady=4, cursor="hand2",
        ), "Writes only a new skin folder for the selected car, from the paint as it "
           "is now. No new car, tyres, flames or widebody.",
        ).pack(side="left", padx=(6, 20), pady=4)

        # Big purple button: builds a new car from the app exactly as it is now
        # (paint, decals, colour layers, tyres, flames, widebody) - no re-randomising.
        tipped(tk.Button(
            self, text="GEN ALL  -  BUILD EVERYTHING FROM THE CURRENT STATE OF THE APP",
            command=lambda: self.generate_everything(random_paint=False, only_new_skin=True),
            bg="#8a2be2", fg="#ffffff", activebackground="#a24df0",
            activeforeground="#ffffff", font=("Segoe UI Black", 20), relief="flat",
            pady=14, cursor="hand2",
        ), "Builds a new car from the app exactly as it is now: paint, decals, colour "
           "layers, tyres, flames and widebody. Nothing is re-randomised.",
        ).pack(fill="x", padx=10, pady=(6, 4))

        self.modes = ttk.Notebook(self, style="Mode.TNotebook")
        self.modes.pack(fill="both", expand=True)

        paint_page = ttk.Frame(self.modes)
        self.modes.add(paint_page, text="  PAINT & LIVERY  ")
        self.skin = SkinStudio(paint_page, root_dir)
        self.skin.pack(fill="both", expand=True)

        tyre_page = ttk.Frame(self.modes)
        self.modes.add(tyre_page, text="  TYRES & GRIP  ")
        self.tyres = TyrePanel(
            tyre_page,
            on_build=self._build_car,
            body_ready=lambda car_dir, need_edit=True: self.body is not None
            and not self.v_wb_off.get()
            and self.body.widebody_ready(car_dir, need_edit))
        self.tyres.pack(fill="both", expand=True)

        flames_page = ttk.Frame(self.modes)
        self.modes.add(flames_page, text="  FLAMES  ")
        self.flames = FlamesPanel(flames_page, on_full=self._build_full_car,
                                  get_body=lambda: self.body)
        self.flames.pack(fill="both", expand=True)

        self.body = None
        self.body_page = None
        if body_module is not None:
            self.body_page = ttk.Frame(self.modes)
            self.modes.add(self.body_page, text="  WIDEBODY & BODY KIT  ")
            try:
                self.body = body_module.build_gui(self.body_page,
                                                  preload=model,
                                                  standalone=False)
            except Exception as exc:
                traceback.print_exc()
                self.modes.forget(self.body_page)
                self.body_page = None
                body_problem = f"{type(exc).__name__}: {exc}"
        if self.body is None and body_problem:
            self.skin.set_status(
                f"Widebody tab unavailable — {body_problem}", WARN_C)

        self.skin.on_car_changed = self._car_changed
        if self.skin.car is not None:
            self._car_changed(self.skin.car)
        self._restore_app_state()
        self.modes.bind("<<NotebookTabChanged>>", self._mode_changed)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._base_title = title
        self._shown_title = ""
        self._title_tick()
        self.debug_win = None
        self.report_callback_exception = lambda et, ev, tb: DEBUG.log(
            "".join(traceback.format_exception(et, ev, tb)), "err")
        self.bind_all("<F12>", lambda e: self.show_debug())
        # Ctrl+1..4 jump straight to a workshop tab.
        for n in range(1, 5):
            self.bind(f"<Control-Key-{n}>",
                      lambda e, i=n - 1: self._go_tab(i), add="+")
        tk.Button(self, text="Debug (F12)", command=self.show_debug, bg=BG3, fg=FG,
                  relief="flat", padx=8, pady=1, cursor="hand2"
                  ).place(relx=1.0, x=-8, y=3, anchor="ne")
        if "--debug" in sys.argv:
            self.after(300, self.show_debug)
        if tab == "body" and self.body_page is not None and not saved_off:
            self.modes.select(self.body_page)
        self._wb_toggle(save=False)

    def _go_tab(self, index: int):
        """Ctrl+1..4: jump to a workshop tab.  A tab that is switched off, or
        not built, is skipped, so the key does nothing there."""
        try:
            if index < self.modes.index("end") and \
                    self.modes.tab(index, "state") != "disabled":
                self.modes.select(index)
        except tk.TclError:
            pass

    def _title_tick(self):
        """Keeps the title honest: a dot in front while some edit has not been
        saved to disk (the same edits the close prompt guards)."""
        try:
            dirty = self.skin.has_unsaved_edits()
            text = ("● " if dirty else "") + self._base_title
            if text != self._shown_title:
                self.title(text)
                self._shown_title = text
            self.after(700, self._title_tick)
        except tk.TclError:
            pass   # the window is closing

    def _fit_to_desktop(self, geo: str) -> str:
        """Pull a remembered "WxH+X+Y" back onto the desktop.  A window saved on
        a monitor that is no longer connected would otherwise open where
        nothing can reach it.  Positions that already fit are left alone."""
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", geo.strip())
        if not m:
            return geo
        w, h, x, y = (int(g) for g in m.groups())
        vx, vy, vw, vh = virtual_desktop(self)
        w, h = min(w, vw), min(h, vh)
        x = min(max(x, vx), vx + vw - w)
        y = min(max(y, vy), vy + vh - h)
        return f"{w}x{h}+{x}+{y}"

    def _wb_toggle(self, save=True):
        """Grey out / restore the WIDEBODY & BODY KIT tab from the big checkbox."""
        off = self.v_wb_off.get()
        if self.body_page is not None:
            try:
                if off and self.modes.select() == str(self.body_page):
                    self.modes.select(0)
                self.modes.tab(self.body_page, state="disabled" if off else "normal")
            except tk.TclError:
                pass
        try:
            self.tyres._body_state()
        except Exception:
            pass
        DEBUG.log(f"widebody tab {'DISABLED' if off else 'enabled'}", "status")
        if save:
            self._save_settings(widebody_disabled=off)

    def _save_settings(self, **changes):
        try:
            try:
                with open(self._settings_path, encoding="utf-8") as fh:
                    cfg = json.load(fh)
            except Exception:
                cfg = {}
            cfg.update(changes)
            cfg["group_symbol"] = GROUP_STATE["symbol"]
            cfg["group_name"] = GROUP_STATE["name"]
            with open(self._settings_path, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh)
        except OSError as exc:
            DEBUG.log(f"cannot save settings: {exc}", "warn")

    def _refresh_group_btn(self):
        self.btn_group.configure(
            text=f"  GROUP TAG: {group_display_tag().strip()}  ")

    def ask_group_tag(self):
        """Pick the group ID tag (symbol + optional name) put in front of
        every new car's folder and display name."""
        dlg = tk.Toplevel(self)
        dlg.title("Group ID tag for new cars")
        dlg.configure(bg=BG)
        dlg.transient(self)
        dlg.resizable(False, False)
        tk.Label(dlg, text="Pick a group tag for the new cars you generate.",
                 bg=BG, fg=FG, font=("Segoe UI Semibold", 11)).grid(
            row=0, column=0, columnspan=2, padx=16, pady=(14, 8), sticky="w")
        tk.Label(dlg, text="Tag symbol", bg=BG, fg=FG_DIM).grid(
            row=1, column=0, padx=(16, 8), pady=4, sticky="w")
        v_sym = tk.StringVar(value=GROUP_STATE["symbol"])
        cb = ttk.Combobox(dlg, textvariable=v_sym, values=list(GROUP_SYMBOLS),
                          state="readonly", width=6, font=("Segoe UI", 13))
        cb.grid(row=1, column=1, padx=(0, 16), pady=4, sticky="w")
        tk.Label(dlg, text="Group name (optional)", bg=BG, fg=FG_DIM).grid(
            row=2, column=0, padx=(16, 8), pady=4, sticky="w")
        v_name = tk.StringVar(value=GROUP_STATE["name"])
        ent = tk.Entry(dlg, textvariable=v_name, width=24, font=("Segoe UI", 12))
        ent.grid(row=2, column=1, padx=(0, 16), pady=4, sticky="w")
        prev = tk.Label(dlg, text="", bg=BG, fg=ACCENT, font=("Consolas", 10))
        prev.grid(row=3, column=0, columnspan=2, padx=16, pady=(8, 4), sticky="w")

        def update_prev(*_):
            old = dict(GROUP_STATE)
            GROUP_STATE["symbol"] = v_sym.get() or "$"
            GROUP_STATE["name"] = v_name.get()[:24]
            prev.configure(text=f"folder: {group_folder_tag()}mycar_drift\n"
                                f"name:   {group_display_tag()}My Car")
            GROUP_STATE.update(old)
        v_sym.trace_add("write", update_prev)
        v_name.trace_add("write", update_prev)
        update_prev()

        def ok(_e=None):
            GROUP_STATE["symbol"] = v_sym.get() or "$"
            GROUP_STATE["name"] = v_name.get().strip()[:24]
            self._save_settings()
            self._refresh_group_btn()
            DEBUG.log(f"group tag: {group_folder_tag()}", "status")
            dlg.destroy()
        tk.Button(dlg, text="  OK  ", command=ok, bg=ACCENT, fg="#071019",
                  relief="flat", font=("Segoe UI Semibold", 11), padx=12,
                  cursor="hand2").grid(row=4, column=0, columnspan=2, pady=(6, 14))
        dlg.bind("<Return>", ok)
        dlg.protocol("WM_DELETE_WINDOW", ok)
        ent.focus_set()
        dlg.grab_set()

    def show_debug(self):
        if self.debug_win is not None:
            try:
                if self.debug_win.winfo_exists():
                    self.debug_win.deiconify()
                    self.debug_win.lift()
                    return
            except tk.TclError:
                pass
        self.debug_win = DebugWindow(self)

    def open_color_options(self):
        ColorOptionsDialog(self, on_change=self._save_color_opts)

    def _save_color_opts(self):
        self._save_settings(color_opts={k: v for k, v in COLOR_STATE.items()})

    def open_look_settings(self):
        LookSettingsDialog(self, on_change=self._save_look_opts)

    def _save_look_opts(self):
        self._save_settings(look_opts=dict(LOOK_STATE))

    def run_all_cars(self):
        """ILLEGAL.bat mode: for EVERY car in the library, generate a fresh random
        skin and duplicate the car with that skin + the drift data (the same as the
        random-paint GENERATE button).  Every dialog is auto-answered; everything
        is logged live in the debug window and console."""
        self.show_debug()
        lib = self.skin
        lib.v_filter.set("")
        lib.apply_filter()
        tag = group_folder_tag()
        todo = [c.folder for c in lib.cars
                if not c.folder.startswith(tag) and c.skins()]
        total = len(todo)
        DEBUG.log(f"=== ILLEGAL run: {total} car(s) to generate "
                  f"(skipping cars that already start with '{tag}') ===", "status")
        ok = bad = done = 0
        stopped_early = False
        t0 = time.time()
        ctl = BatchControl(self, total)      # pause / resume / stop window
        for n, folder in enumerate(todo, 1):
            # Pause and stop act only here, between cars, so no car is ever
            # left half-written on disk.
            while ctl.paused and not ctl.stop_requested:
                self.update()
                time.sleep(0.1)
            if ctl.stop_requested:
                stopped_early = True
                break
            car = next((c for c in lib.cars if c.folder == folder), None)
            if car is None:
                continue
            ctl.car_started(n, folder)
            DEBUG.log(f"[{n}/{total}] {folder}: generating skin + new car ...", "status")
            t1 = time.time()
            try:
                lib.v_filter.set("")
                lib.apply_filter()
                lib.v_car.set(car.label)
                lib.on_car_selected()
                self.update()
                before = {c.folder for c in lib.cars}
                self.generate_everything(random_paint=True)
                self.update()
                new = sorted({c.folder for c in lib.cars} - before)
                # A new car only counts once its files are really on disk.
                sizes = {}
                for name in new:
                    nc = next((c for c in lib.cars if c.folder == name), None)
                    sizes[name] = files_under(nc.path) if nc else 0
                if new and all(sizes.values()):
                    ok += 1
                    DEBUG.log(f"[{n}/{total}] OK  {folder} -> {', '.join(new)} "
                              f"({time.time() - t1:.1f}s, "
                              f"{sum(sizes.values())} files on disk)", "status")
                elif new:
                    bad += 1
                    DEBUG.log(f"[{n}/{total}] FAILED {folder}: "
                              f"{', '.join(k for k, v in sizes.items() if not v)} "
                              f"not on disk", "err")
                else:
                    bad += 1
                    DEBUG.log(f"[{n}/{total}] FAILED {folder}: no new car appeared", "err")
            except Exception:
                bad += 1
                DEBUG.log(f"[{n}/{total}] ERROR {folder}:\n{traceback.format_exc()}", "err")
            done += 1
            ctl.car_finished(done, ok, bad)
        verdict = "stopped early" if stopped_early else "complete"
        DEBUG.log(f"=== ILLEGAL run finished ({verdict}): {ok} ok, {bad} failed, "
                  f"{done} of {total} cars, {(time.time() - t0) / 60:.1f} min ===", "status")
        ctl.finish(f"{verdict}: {ok} ok, {bad} failed, {done} of {total} cars")

    def print_skin_only(self):
        """Green button: write ONLY a new skin folder (DDS, livery, preview)
        into the selected car's skins folder from the app as it is now.
        No new car, tyres, flames, power or widebody; no random re-paint."""
        if self.skin.car is None or self.skin.skin is None:
            messagebox.showinfo("Print skin", "Pick a car and skin on the Paint tab first.",
                                parent=self)
            return
        global PAINT_ENABLED
        prev_paint = PAINT_ENABLED
        PAINT_ENABLED = False          # no auto-randomising: print exactly what is set
        try:
            try:
                self.skin.drop_auto_decals()
            except Exception:
                traceback.print_exc()
            folder = self.skin.generate_overall_state()
        finally:
            PAINT_ENABLED = prev_paint
        if folder:
            self.skin.set_status(f"skin printed to skins folder: {folder}", OK_C)

    def _ensure_widebody(self, car) -> bool:
        """Load the Widebody Lab on demand (it is off in normal use), open the
        selected car's .kn5 in it and apply the stagger: rear fenders AND rear
        wheel track bigger than the front.  Returns True when ready to bake."""
        if self.body is None:
            mod, problem = load_widebody(force=True)
            if mod is None:
                DEBUG.log(f"widebody: cannot load the Widebody Lab - {problem}", "err")
                return False
            try:
                self.body_page = ttk.Frame(self.modes)
                self.modes.add(self.body_page, text="  WIDEBODY & BODY KIT  ")
                self.body = mod.build_gui(self.body_page, preload="", standalone=False)
            except Exception:
                traceback.print_exc()
                return False
        try:
            self.modes.tab(self.body_page, state="normal")
            self.body.set_car(car.path, car_display_name(car))
            self.modes.select(self.body_page)      # shows the tab: loads the car's .kn5
            t0 = time.time()
            while not self.body.widebody_ready(car.path, need_edit=False):
                self.update()
                time.sleep(0.05)
                if getattr(self.body, "_failed_car", None) or time.time() - t0 > 180:
                    DEBUG.log("widebody: the car's .kn5 did not load", "err")
                    return False
            L = LOOK_STATE
            if L.get("wide_mode") == "fenders":
                # Mini Random Car Gen: from stock, ONLY fender width / size and
                # the wheel track - no skirts, bumper tuck, camber or preset
                self.body.apply_fenders_track(
                    front_out_mm=float(L["fender_front"]), rear_out_mm=float(L["fender_rear"]),
                    front_size_mm=float(L.get("fender_size_front", 720)),
                    rear_size_mm=float(L.get("fender_size_rear", 880)),
                    track_front_mm=float(L["track_front"]),
                    track_rear_mm=float(L["track_rear"]))
            else:
                self.body.apply_stagger(
                    front_mm=float(L["fender_front"]), rear_mm=float(L["fender_rear"]),
                    track_front_mm=float(L["track_front"]) or None,
                    track_rear_mm=float(L["track_rear"]) or None)
            self.update()
            return True
        except Exception:
            traceback.print_exc()
            return False
        finally:
            try:
                self.modes.select(0)               # back to Paint & Livery
                self._wb_toggle(save=False)        # tab goes back to its normal on/off state
            except Exception:
                pass

    def random_pattern_car(self, picks=None):
        """RANDOM LOOK + WIDEBODY button, on the SELECTED car: 2 random colours (a
        different shade for every colour region, spread between them), a small
        densely tiled pattern in those colours, and a staggered widebody (rear
        fenders and rear wheel track bigger than the front) - built as a new car
        with only the new skin.  The Widebody Lab is used for this button only.
        `picks` (two RGB colours) replaces the random pair: the Mini Random Car
        Gen passes the colours it rolled or the user picked."""
        lib = self.skin
        car = lib.car
        if car is None or lib.skin is None:
            messagebox.showinfo("Random look", "Pick a car and skin on the Paint tab first.",
                                parent=self)
            return
        L = LOOK_STATE
        if picks is None:
            # VIBRANT: full-saturation, full-brightness colours for this button
            prev_neon, prev_harm = COLOR_STATE.get("neon"), COLOR_STATE.get("harmony")
            COLOR_STATE["neon"] = bool(L["vibrant"]) or bool(prev_neon)
            if L["opposites"]:
                COLOR_STATE["harmony"] = "complementary"   # one random colour + its opposite
            try:
                picks = make_palette(2, ignore_fixed=True)
            finally:
                COLOR_STATE["neon"], COLOR_STATE["harmony"] = prev_neon, prev_harm
        picks = [tuple(int(v) for v in c) for c in picks[:2]]
        DEBUG.log(f"random look: {car.folder}  colours {hex_of(picks[0])} / "
                  f"{hex_of(picks[1])}", "status")
        wide_ok = False
        if L["widebody"]:
            lib.set_status(f"{car.folder}: preparing the widebody…")
            self.update_idletasks()
            wide_ok = self._ensure_widebody(car)
            if not wide_ok:
                DEBUG.log("widebody not available for this car - building without it", "warn")
        lib.set_status(f"{car.folder}: recolouring + patterns + words…")
        self.update_idletasks()
        n_words = 0
        if L["words"]:
            lo, hi = sorted((int(L["words_min"]), int(L["words_max"])))
            n_words = random.randint(max(0, lo), max(0, hi))
        lib.randomize_every_car_color(colors=picks, tile_pattern=bool(L["pattern"]),
                                      words=n_words)
        self.generate_everything(random_paint=False, only_new_skin=True, hires=False,
                                 force_body=wide_ok)

    def generate_everything(self, random_paint: bool = True, only_new_skin: bool = False,
                            hires=None, force_body: bool = False):
        """The GENERATE buttons: a new car folder built from every enabled
        tab - paint DDS, tyre grip + power, flames, and the Widebody tab
        unless it is disabled.  random_paint=True recolours every colour
        texture first; False bakes the paint exactly as it is now."""
        car = self.skin.car
        if car is None:
            messagebox.showinfo("Generate", "Pick a car on the Paint tab first.", parent=self)
            return
        # the flame editor's unsaved edits (positions, sizes) go into the car first,
        # so the generated car has what the editor shows
        ed = self.flames.editor
        if ed.dirty:
            ed.save()
            if ed.dirty:
                messagebox.showerror("Generate", "The flame editor's edits could not be "
                                     "exported, so nothing was generated. See the message "
                                     "on the FLAMES page.", parent=self)
                return
        ty = self.tyres
        grip = tuple(ty.v[k].get() for k in ("front_x", "front_y", "rear_x", "rear_y"))
        power = ty._power_args()
        ultra = False
        body = None
        if self.body is not None and (force_body or not self.v_wb_off.get()):
            try:
                ultra = (not force_body) and ty.v_ultra.get() and ty._ultra_ready()
                if ultra:
                    self.body.apply_ultrawide()
                if self.body.widebody_ready(car.path, need_edit=False):
                    body = self.body
            except Exception:
                traceback.print_exc()
        # Paint: fresh random colours + random patterns + tiled weed across
        # the texture, all baked by the generate step below.
        if random_paint:
            try:
                self.skin.randomize_every_car_color()
            except Exception:
                traceback.print_exc()
        else:
            # purple GEN ALL / no-random: build the app exactly as it is -
            # no new random edits, and no leftovers from an earlier random run
            try:
                self.skin.drop_auto_decals()
            except Exception:
                traceback.print_exc()
        # Random-colour GENERATE only: leaf patterns first + tiled leaf layer.
        # (PAINT_ENABLED is switched on just for this run so the livery and
        # tile are baked by the generate step; the no-random button is unchanged.)
        global PAINT_ENABLED
        prev_paint = PAINT_ENABLED
        PAINT_ENABLED = prev_paint or random_paint
        self.skin.hires_mode = bool(only_new_skin if hires is None else hires)  # patterns drawn at HIRES
        self.skin._hires_decals = {}
        try:
            if PAINT_ENABLED and self.skin.doc is not None:
                try:
                    self.skin.add_weed_tile()
                except Exception:
                    traceback.print_exc()
            self.skin.save_as_new_car(
                quick=True, grip=grip, body=body, power=power,
                random_livery=PAINT_ENABLED, flames=self.flames.write_into_car,
                drift_override=self.flames.v_drift.get(),
                flame_fix=ty.v_flames.get(), force_paint=True,
                only_new_skin=only_new_skin,
                hires=only_new_skin if hires is None else hires,
                force_widebody=bool(force_body and body is not None))
        finally:
            PAINT_ENABLED = prev_paint
            self.skin.hires_mode = False

    def _build_full_car(self, flames_writer, drift):
        """Legacy: flames + liveries + the Widebody tab's
        settings + ext_config, into a new car folder."""
        car = self.skin.car
        body = None
        if self.body is not None and car is not None and not self.v_wb_off.get():
            try:
                if self.body.widebody_ready(car.path, need_edit=False):
                    body = self.body
            except Exception:
                traceback.print_exc()
        if car is not None and self.body is not None and body is None:
            DEBUG.log("full car: Widebody tab has no model of this car loaded - "
                      "the body will not be re-exported", "warn")
        self.skin.save_as_new_car(quick=True, body=body, flames=flames_writer,
                                  drift_override=drift)

    def _build_car(self, grip, wb, power, ultra, rand, flame_fix=True):
        if self.v_wb_off.get():
            # Widebody disabled: never write an edited .kn5 into the new car
            wb = False
            ultra = False
        if ultra and self.body is not None:
            self.body.apply_ultrawide()
        self.skin.save_as_new_car(quick=True, grip=grip,
                                  body=self.body if wb else None, power=power,
                                  random_livery=rand, flame_fix=flame_fix)

    def _car_changed(self, car: CarInfo):
        self.tyres.set_car(car)
        self.flames.set_car(car)
        if self.body is not None:
            self.body.set_car(car.path, car_display_name(car))

    def _mode_changed(self, _event=None):
        if self.body is None or self.body_page is None:
            return
        try:
            on_body = self.modes.select() == str(self.body_page)
        except tk.TclError:
            return
        if on_body:
            self.body.on_shown()

    def on_close(self):
        if not self.skin.confirm_close():
            return
        if self.body is not None and not self.body.confirm_close():
            return
        try:
            self._save_app_state()
        except Exception:
            traceback.print_exc()
        self.destroy()

    # ---- remembered app state (saved on close, restored on launch) ----
    def _state_vars(self):
        """name -> tk Variable for the Tyres and Flames panels."""
        out = {}
        for pname, panel in (("tyres", self.tyres), ("flames", self.flames)):
            for k, var in getattr(panel, "v", {}).items():
                if isinstance(var, tk.Variable):
                    out[f"{pname}.v.{k}"] = var
            for k, var in vars(panel).items():
                if isinstance(var, tk.Variable):
                    out[f"{pname}.{k}"] = var
        return out

    def _save_app_state(self):
        state = {}
        for name, var in self._state_vars().items():
            try:
                state[name] = var.get()
            except Exception:
                pass
        try:
            tab = self.modes.index(self.modes.select())
        except Exception:
            tab = 0
        car = self.skin.car
        self._save_settings(
            app_state=state, window_geometry=self.geometry(), last_tab=tab,
            last_car=getattr(car, "folder", None) if car else None,
            last_skin=getattr(self.skin.skin, "folder", None) if self.skin.skin else None)

    def _restore_app_state(self):
        try:
            with open(self._settings_path, encoding="utf-8") as fh:
                cfg = json.load(fh)
        except Exception:
            return
        for name, var in self._state_vars().items():
            if name in cfg.get("app_state", {}):
                try:
                    var.set(cfg["app_state"][name])
                except Exception:
                    pass
        geo = cfg.get("window_geometry")
        if geo:
            try:
                self.geometry(self._fit_to_desktop(geo))
            except Exception:
                pass
        try:
            tab = int(cfg.get("last_tab", 0))
            if 0 <= tab < self.modes.index("end"):
                self.modes.select(tab)
        except Exception:
            pass


class LookSettingsDialog(tk.Toplevel):
    """Settings for the RANDOM LOOK + WIDEBODY button (the gear next to it)."""

    def __init__(self, master, on_change=None):
        super().__init__(master)
        self.title("Random look settings")
        self.configure(bg=BG)
        self.on_change = on_change
        L = LOOK_STATE
        self.vars = {}
        f = tk.Frame(self, bg=BG)
        f.pack(padx=14, pady=12)
        self.row = 0

        def head(text):
            tk.Label(f, text=text, bg=BG, fg=ACCENT, font=("Segoe UI Semibold", 11)).grid(
                row=self.row, column=0, columnspan=3, sticky="w", pady=(10, 2))
            self.row += 1

        def check(key, text):
            v = tk.BooleanVar(value=bool(L[key]))
            v.trace_add("write", lambda *a: self.apply())
            self.vars[key] = v
            tk.Checkbutton(f, text=text, variable=v, bg=BG, fg=FG, selectcolor=BG3,
                           activebackground=BG, activeforeground=FG).grid(
                row=self.row, column=0, columnspan=3, sticky="w")
            self.row += 1

        def num(key, text, lo, hi, step, unit=""):
            v = tk.DoubleVar(value=float(L[key]))
            self.vars[key] = v
            tk.Label(f, text=text, bg=BG, fg=FG).grid(row=self.row, column=0, sticky="w")
            tk.Spinbox(f, from_=lo, to=hi, increment=step, textvariable=v, width=8,
                       command=self.apply).grid(row=self.row, column=1, sticky="w", padx=6)
            v.trace_add("write", lambda *a: self.apply())
            tk.Label(f, text=unit, bg=BG, fg=FG_DIM).grid(row=self.row, column=2, sticky="w")
            self.row += 1

        head("COLOURS")
        check("vibrant", "Vibrant (full saturation + brightness)")
        check("opposites", "Opposite colours: one random colour + its exact opposite")
        head("TILED PATTERN")
        check("pattern", "Add a small tiled pattern")
        # what gets tiled
        self.src_opts = [("random", "Random pattern"), ("leaf", "Random leaf"),
                         ("picture", "My picture (PNG)"), ("words", "Words (text)")] + \
            [(k, lbl) for k, lbl in PATTERNS]
        cur = L.get("tile_source", "random")
        self.v_src = tk.StringVar(value=dict(self.src_opts).get(cur, "Random pattern"))
        tk.Label(f, text="Tile with", bg=BG, fg=FG).grid(row=self.row, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.v_src, state="readonly", width=24,
                     values=[lbl for _k, lbl in self.src_opts]).grid(
            row=self.row, column=1, columnspan=2, sticky="w", padx=6)
        self.v_src.trace_add("write", lambda *a: self.apply())
        self.row += 1
        self.v_pic = tk.StringVar(value=L.get("tile_picture", ""))
        tk.Label(f, text="My picture", bg=BG, fg=FG).grid(row=self.row, column=0, sticky="w")
        tk.Entry(f, textvariable=self.v_pic, width=26).grid(row=self.row, column=1, padx=6)
        tk.Button(f, text="Browse…", command=self.pick_picture, bg=BG3, fg=FG, relief="flat",
                  cursor="hand2").grid(row=self.row, column=2, sticky="w")
        self.v_pic.trace_add("write", lambda *a: self.apply())
        self.row += 1
        check("tile_own_colours", "My picture keeps its own colours (not tinted)")
        self.v_ttxt = tk.StringVar(value=L.get("tile_text", ""))
        tk.Label(f, text="Words to tile", bg=BG, fg=FG).grid(row=self.row, column=0, sticky="w")
        tk.Entry(f, textvariable=self.v_ttxt, width=26).grid(row=self.row, column=1, padx=6)
        tk.Label(f, text="comma separated", bg=BG, fg=FG_DIM).grid(
            row=self.row, column=2, sticky="w")
        self.v_ttxt.trace_add("write", lambda *a: self.apply())
        self.row += 1
        num("tile_count", "Tiles across", 4, 32, 1)
        num("tile_size", "Element size", 0.01, 0.3, 0.005, "of texture (smaller = finer)")
        num("tile_opacity", "Opacity", 10, 100, 5, "%")
        num("tile_rand_scale", "Scale randomness", 0, 80, 5, "% bigger/smaller per tile")
        num("tile_angle", "Angle", -180, 180, 5, "° every tile is turned")
        num("tile_rand_angle", "Angle randomness", 0, 180, 5, "° random turn per tile")
        num("tile_gap", "Gap between tiles", -40, 300, 5, "% (0 = normal, negative = overlap)")
        head("RANDOM WORDS")
        check("words", "Add random words at random spots")
        num("words_min", "Fewest words", 0, 20, 1)
        num("words_max", "Most words", 0, 20, 1)
        num("word_size_min", "Smallest word size", 0.02, 0.4, 0.01)
        num("word_size_max", "Biggest word size", 0.02, 0.4, 0.01)
        num("word_outline", "Outline", 0, 30, 1, "% of letter size")
        check("word_sideways", "Turn some words sideways / tilted")
        tk.Label(f, text="Your own words (comma separated,\nempty = built-in drift words)",
                 bg=BG, fg=FG, justify="left").grid(row=self.row, column=0, sticky="nw", pady=(4, 0))
        self.txt = tk.Text(f, width=34, height=3, bg=BG2, fg=FG, insertbackground=FG,
                           relief="flat")
        self.txt.grid(row=self.row, column=1, columnspan=2, pady=(4, 0), sticky="w")
        self.txt.insert("1.0", L.get("custom_words", ""))
        self.txt.bind("<KeyRelease>", lambda e: self.apply())
        self.row += 1
        head("WIDEBODY (this button only)")
        check("widebody", "Staggered widebody on the selected car")
        num("fender_front", "Front fender flare", 0, 250, 5, "mm")
        num("fender_rear", "Rear fender flare (bigger)", 0, 300, 5, "mm")
        num("track_front", "Front wheel track", 0, 200, 5, "mm  (0 = follow the front fender)")
        num("track_rear", "Rear wheel track", 0, 300, 5, "mm  (0 = follow the rear fender)")
        tk.Button(f, text="Reset to defaults", command=self.reset, bg=BG3, fg=FG,
                  relief="flat", padx=8, pady=3, cursor="hand2").grid(
            row=self.row, column=0, columnspan=3, pady=(12, 0), sticky="w")

    def pick_picture(self):
        path = filedialog.askopenfilename(
            parent=self, title="Picture to tile (a PNG with a see-through background works best)",
            filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")])
        if path:
            self.v_pic.set(path)
            self.v_src.set(dict(self.src_opts)["picture"])

    def apply(self):
        for k, v in self.vars.items():
            try:
                val = v.get()
            except (tk.TclError, ValueError):
                continue
            LOOK_STATE[k] = bool(val) if isinstance(LOOK_STATE[k], bool) else (
                int(round(val)) if isinstance(LOOK_STATE[k], int) else float(val))
        LOOK_STATE["custom_words"] = self.txt.get("1.0", "end").strip()
        label = self.v_src.get()
        LOOK_STATE["tile_source"] = next((k for k, lbl in self.src_opts if lbl == label), "random")
        LOOK_STATE["tile_picture"] = self.v_pic.get().strip()
        LOOK_STATE["tile_text"] = self.v_ttxt.get()
        if self.on_change:
            self.on_change()

    def reset(self):
        defaults = {"vibrant": True, "opposites": True, "pattern": True, "tile_own_colours": False,
                    "tile_count": 28, "tile_size": 0.035,
                    "tile_opacity": 90, "tile_rand_scale": 15, "tile_angle": 0,
                    "tile_rand_angle": 40, "tile_gap": 0, "words": True, "words_min": 5, "words_max": 8,
                    "word_size_min": 0.07, "word_size_max": 0.15, "word_outline": 14,
                    "word_sideways": True, "widebody": True, "fender_front": 55,
                    "fender_rear": 110, "track_front": 0, "track_rear": 0}
        for k, val in defaults.items():
            self.vars[k].set(val)
        self.txt.delete("1.0", "end")
        self.v_src.set("Random pattern")
        self.v_pic.set("")
        self.v_ttxt.set("DRIFT, SLIDE, SEND IT")
        self.apply()


class ColorOptionsDialog(tk.Toplevel):
    """COLOR OPTIONS: how the random / 2-colour buttons choose their colours."""

    def __init__(self, master, on_change=None):
        super().__init__(master)
        self.title("Color options")
        self.configure(bg=BG)
        self.on_change = on_change
        st = COLOR_STATE
        self.v_harm = tk.StringVar(value=st["harmony"])
        self.v_count = tk.IntVar(value=int(st["count"]))
        self.v_sat = tk.DoubleVar(value=float(st["min_sat"]))
        self.v_val = tk.DoubleVar(value=float(st["min_val"]))
        self.v_neon = tk.BooleanVar(value=bool(st["neon"]))
        self.v_dist = tk.BooleanVar(value=bool(st["distinct"]))
        self.v_seed = tk.StringVar(value=str(st["seed"]))
        self.rows = []          # preview palettes

        left = tk.Frame(self, bg=BG)
        left.grid(row=0, column=0, sticky="n", padx=12, pady=10)
        right = tk.Frame(self, bg=BG)
        right.grid(row=0, column=1, sticky="n", padx=(0, 12), pady=10)

        def lab(text, r):
            tk.Label(left, text=text, bg=BG, fg=FG).grid(row=r, column=0, sticky="w", pady=3)

        lab("Harmony", 0)
        ttk.Combobox(left, textvariable=self.v_harm, state="readonly", width=20,
                     values=list(HARMONIES)).grid(row=0, column=1, sticky="w")
        lab("Colours in palette", 1)
        tk.Spinbox(left, from_=2, to=5, textvariable=self.v_count, width=5,
                   command=self.changed).grid(row=1, column=1, sticky="w")
        lab("Min saturation", 2)
        tk.Scale(left, variable=self.v_sat, from_=0.0, to=1.0, resolution=0.05,
                 orient="horizontal", length=170, bg=BG, fg=FG, highlightthickness=0,
                 command=lambda e: self.changed()).grid(row=2, column=1, sticky="w")
        lab("Min brightness", 3)
        tk.Scale(left, variable=self.v_val, from_=0.2, to=1.0, resolution=0.05,
                 orient="horizontal", length=170, bg=BG, fg=FG, highlightthickness=0,
                 command=lambda e: self.changed()).grid(row=3, column=1, sticky="w")
        for i, (text, var) in enumerate((
                ("Neon (full saturation + brightness)", self.v_neon),
                ("Colours must look clearly different", self.v_dist))):
            tk.Checkbutton(left, text=text, variable=var, command=self.changed, bg=BG,
                           fg=FG, selectcolor=BG3, activebackground=BG,
                           activeforeground=FG).grid(row=4 + i, column=0, columnspan=2, sticky="w")
        lab("Seed (empty = random)", 6)
        e = tk.Entry(left, textvariable=self.v_seed, width=14)
        e.grid(row=6, column=1, sticky="w")
        e.bind("<KeyRelease>", lambda ev: self.changed())
        self.lbl_fixed = tk.Label(left, text="", bg=BG, fg=ACCENT, wraplength=260, justify="left")
        self.lbl_fixed.grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 2))
        for r, (text, cmd) in enumerate((
                ("Clear chosen palette (go random again)", self.clear_fixed),
                ("Palette from a picture…", self.from_image))):
            tk.Button(left, text=text, command=cmd, bg=BG3, fg=FG, relief="flat",
                      padx=8, pady=2, cursor="hand2").grid(
                row=8 + r, column=0, columnspan=2, sticky="we", pady=2)

        tk.Label(right, text="Preview palettes - click one to USE it for every build",
                 bg=BG, fg=FG).pack(anchor="w")
        self.cv = tk.Canvas(right, width=330, height=6 * 34 + 4, bg=BG2, highlightthickness=0)
        self.cv.pack(pady=4)
        self.cv.bind("<Button-1>", self.pick_row)
        self.cv.bind("<Button-3>", self.fav_row)
        tk.Button(right, text="Reroll previews", command=self.reroll, bg=ACCENT,
                  fg="#071019", relief="flat", padx=8, pady=3, cursor="hand2").pack(anchor="w")
        tk.Label(right, text="Left-click = use    Right-click = save to favourites",
                 bg=BG, fg=FG_DIM).pack(anchor="w", pady=(2, 8))
        tk.Label(right, text="Favourites", bg=BG, fg=FG).pack(anchor="w")
        self.cv_fav = tk.Canvas(right, width=330, height=5 * 26 + 4, bg=BG2, highlightthickness=0)
        self.cv_fav.pack(pady=4)
        self.cv_fav.bind("<Button-1>", self.pick_fav)
        self.cv_fav.bind("<Button-3>", self.del_fav)
        tk.Label(right, text="Left-click = use    Right-click = delete", bg=BG,
                 fg=FG_DIM).pack(anchor="w")
        self.v_harm.trace_add("write", lambda *a: self.changed())
        self.changed(save=False)
        self.reroll()

    def changed(self, save=True):
        st = COLOR_STATE
        st["harmony"] = self.v_harm.get()
        try:
            st["count"] = max(2, min(5, int(self.v_count.get())))
        except (tk.TclError, ValueError):
            pass
        st["min_sat"], st["min_val"] = float(self.v_sat.get()), float(self.v_val.get())
        st["neon"], st["distinct"] = bool(self.v_neon.get()), bool(self.v_dist.get())
        st["seed"] = self.v_seed.get().strip()
        fx = st.get("fixed")
        self.lbl_fixed.configure(
            text=("Using chosen palette: " + " ".join(hex_of(tuple(c)) for c in fx))
            if fx else "Palette: new one each build (per the settings above)")
        self.draw_fav()
        if save and self.on_change:
            self.on_change()

    def _draw(self, cv, pals, h):
        cv.delete("all")
        for i, pal in enumerate(pals):
            w = 320 / max(1, len(pal))
            for j, c in enumerate(pal):
                cv.create_rectangle(5 + j * w, 3 + i * h, 5 + (j + 1) * w, 3 + i * h + h - 4,
                                    fill=hex_of(tuple(c)), outline="")

    def reroll(self):
        self.rows = [make_palette(record=False, ignore_fixed=True, use_seed=False)
                     for _ in range(6)]
        self._draw(self.cv, self.rows, 34)

    def draw_fav(self):
        self._draw(self.cv_fav, COLOR_STATE["favorites"][:5], 26)

    def _row(self, ev, h, n):
        i = int((ev.y - 3) // h)
        return i if 0 <= i < n else None

    def pick_row(self, ev):
        i = self._row(ev, 34, len(self.rows))
        if i is not None:
            COLOR_STATE["fixed"] = [list(c) for c in self.rows[i]]
            self.changed()

    def fav_row(self, ev):
        i = self._row(ev, 34, len(self.rows))
        if i is not None:
            COLOR_STATE["favorites"].insert(0, [list(c) for c in self.rows[i]])
            del COLOR_STATE["favorites"][5:]
            self.changed()

    def pick_fav(self, ev):
        i = self._row(ev, 26, len(COLOR_STATE["favorites"][:5]))
        if i is not None:
            COLOR_STATE["fixed"] = [list(c) for c in COLOR_STATE["favorites"][i]]
            self.changed()

    def del_fav(self, ev):
        i = self._row(ev, 26, len(COLOR_STATE["favorites"][:5]))
        if i is not None:
            del COLOR_STATE["favorites"][i]
            self.changed()

    def clear_fixed(self):
        COLOR_STATE["fixed"] = None
        self.changed()

    def from_image(self):
        path = filedialog.askopenfilename(
            parent=self, title="Pick a picture",
            filetypes=[("Pictures", "*.png *.jpg *.jpeg *.bmp *.webp"), ("All", "*.*")])
        if not path:
            return
        try:
            COLOR_STATE["fixed"] = [list(c) for c in
                                    palette_from_image(path, int(self.v_count.get()))]
        except Exception as exc:
            messagebox.showerror("Palette from picture", str(exc), parent=self)
            return
        self.changed()


FLAMES_BACKUP = "flames_backup_original"
FLAME_DEFAULT_SCALE = 30.0 # every generated car gets flames this many times bigger (length and width)
FLAME_COLOR_SCALE = 10.0    # in-game flame colour (CSP COLOR_MULT) is multiplied by this


def edit_flame_pixels(arr: np.ndarray, hue: float, sat: float, bri: float,
                      opacity: float, tint_rgb, tint_amt: float) -> np.ndarray:
    """Recolour one flame texture (uint8 RGBA).  hue in degrees; sat / bri /
    opacity are multipliers; tint blends the colour towards tint_rgb while
    keeping each pixel's own brightness.

    Saturation comes last, after the tint, so it saturates the colour you end
    up with (flame textures are near grey: before the tint they have almost no
    colour to boost, and boosting their orange only made a tint greyer).
    Above x1 it keeps going past the HSV limit: the weaker channels are pushed
    down towards 0, so x1.5-x2 gives a deep, pure colour instead of a pale one."""
    rgb = arr[..., :3].astype(np.float32) / 255.0
    hsv = rgb_to_hsv_np(rgb)
    hsv[..., 0] = (hsv[..., 0] + hue / 360.0) % 1.0
    hsv[..., 2] = np.clip(hsv[..., 2] * bri, 0.0, 1.0)
    out = hsv_to_rgb_np(hsv)
    if tint_amt > 0:
        t = np.array(tint_rgb, dtype=np.float32) / 255.0
        v = np.max(out, axis=-1, keepdims=True)
        out = out * (1.0 - tint_amt) + (t[None, None, :] * v) * tint_amt
    if abs(sat - 1.0) > 1e-6:
        v = np.max(out, axis=-1, keepdims=True)
        out = np.clip(v - (v - out) * sat, 0.0, 1.0)
    res = arr.copy()
    res[..., :3] = np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)
    if abs(opacity - 1.0) > 1e-6:
        res[..., 3] = np.clip(arr[..., 3].astype(np.float32) * opacity + 0.5,
                              0, 255).astype(np.uint8)
    return res


# CSP draws its own (procedural) exhaust flames: their colour does not come from
# texture\flames but from [PARTICLES_FX_EXHAUST_FLAMES] COLOR_MULT, a multiplier
# on CSP's base flame colour.  That base is warm (orange at the default
# TEMPERATURE_MULT=1); this is an estimate of it, as CSP ships no shader source.
# It errs on the warm side on purpose: a too-warm estimate makes a blue edit a
# little bluer in the game, a too-cool one drifts it towards cyan / green.
CSP_FLAME_BASE = (1.0, 0.5, 0.18)


def csp_flame_colour_mult(params) -> tuple:
    """COLOR_MULT (r, g, b) that turns CSP's base flame colour into the colour the
    FLAMES sliders make: the base goes through the same hue / saturation /
    brightness / tint edit as the textures, and the multiplier is new / base.
    Default sliders give an even FLAME_COLOR_SCALE on every channel.

    (The old multiplier was the textures' new / old average colour.  The
    original textures are pale grey while CSP's base is orange, so a blue edit
    came out cyan or green in the game.)"""
    px = np.zeros((1, 1, 4), dtype=np.uint8)
    px[0, 0, :3] = np.round(np.array(CSP_FLAME_BASE, dtype=np.float32) * 255.0)
    px[0, 0, 3] = 255
    base = px[0, 0, :3].astype(np.float32) / 255.0
    new = edit_flame_pixels(px, *params)[0, 0, :3].astype(np.float32) / 255.0
    mult = new / np.maximum(base, 1e-3) * FLAME_COLOR_SCALE
    return tuple(float(x) for x in np.clip(mult, 0.0, 100.0))


def write_csp_flame_colour(car_dir: str, params) -> str:
    """Write the in-game flame colour for the FLAMES sliders' params into the car's
    extension\\ext_config.ini ([PARTICLES_FX_EXHAUST_FLAMES] COLOR_MULT).  The
    file gets a .before-flames copy the first time.  Returns the value written."""
    import apply_drift_mod as adm
    value = ", ".join(adm.fmt(x, 3) for x in csp_flame_colour_mult(params)) + ", 1"
    cfg = os.path.join(car_dir, "extension", "ext_config.ini")
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    if not os.path.isfile(cfg):
        open(cfg, "w", encoding="latin-1").close()
    _backup_once(cfg)
    ini = adm.Ini(cfg)
    sec = "PARTICLES_FX_EXHAUST_FLAMES"
    if ini.key_index(sec, "COLOR_MULT") is not None:
        ini.set(sec, "COLOR_MULT", value)
    elif ini.find(sec) is not None:
        ini.lines.insert(ini.find(sec)[0] + 1, f"COLOR_MULT={value}")
    else:
        ini.lines += ["", f"[{sec}]", f"COLOR_MULT={value}"]
    ini.save(cfg)
    return value


DEFAULT_FLAME_REF = "matsuri_mayhem_mazda_rx7"

_DEFAULT_EXHAUST_FLAMES = """[EXHAUST_FLAMES]
ANTILAG=1
ANTILAG_DELAY=0
ANTILAG_INTENSITY=90
ANTILAG_INTERVAL_MAX=2
ANTILAG_INTERVAL_MIN=0.1
ANTILAG_TURBO_THRESHOLD=1
DISCHARGE=1
DISCHARGE_CHARGE_TIME=0.03
DISCHARGE_DELAY=0.01
DISCHARGE_DURATION=1.6
DISCHARGE_PROBABILITY=100
DISCHARGE_INTENSITY=30
DISCHARGE_RPM_THRESHOLD_MAX=8000
DISCHARGE_RPM_THRESHOLD_MIN=0
DISCHARGE_WATER_TEMPERATURE_THRESHOLD=0
FLAT_SHIFT=1
FLAT_SHIFT_COOLDOWN=0.05
FLAT_SHIFT_DURATION=0.7
FLAT_SHIFT_INTENSITY=200
FLAT_SHIFT_GAS_THRESHOLD=0.3
FLAT_SHIFT_PROBABILITY=100
FLAT_SHIFT_RPM_THRESHOLD=1000
LIMITER=1
LIMITER_DELAY=0
LIMITER_INTENSITY=3
LIMITER_RPM_THRESHOLD=1000""".splitlines()


SIZE_BACKUP = ".before-flamesize"


def apply_flame_dimensions(car_dir: str, length: float = 1.0, size: float = 1.0,
                           log=None) -> list:
    """Scale a car's flames from their ORIGINAL values (first call keeps a
    *.before-flamesize copy, so re-applying never stacks).
      length -> flames.ini LSIZE, and the flame intensities in ext_config
                [EXHAUST_FLAMES] (CSP's "flame size" per trigger)
      size   -> flames.ini VSIZE_START / VSIZE_END (width), and CSP
                [PARTICLES_FX_EXHAUST_FLAMES] SIZE_MULT
    Returns notes."""
    import apply_drift_mod as adm
    from pathlib import Path
    log = log or DEBUG.log
    car = Path(car_dir)
    notes = []
    data = Path(adm.ensure_data_folder(car, log))
    fl = data / "flames.ini"
    if fl.is_file():
        bak = Path(str(fl) + SIZE_BACKUP)
        if not bak.is_file():
            shutil.copyfile(fl, bak)
        # positions, directions and every other key stay as the file has them
        # now; only the sizes are rebuilt from the un-scaled originals
        base, ini = adm.Ini(bak), adm.Ini(fl)
        n = 0
        for name, _, _ in base.sections():
            if not re.fullmatch(r"FLAME_\d+", name) or ini.find(name) is None:
                continue
            for key, mult in (("LSIZE", length), ("VSIZE_START", size), ("VSIZE_END", size)):
                v = base.getf(name, key)
                if v is not None:
                    ini.set(name, key, adm.fmt(v * mult, 4))
            n += 1
        ini.save(fl)
        notes.append(f"flames.ini: {n} flame(s), length x{length:g}, width x{size:g}")
    else:
        notes.append("no data\\flames.ini to scale")
    cfg = car / "extension" / "ext_config.ini"
    if cfg.is_file():
        bak = Path(str(cfg) + SIZE_BACKUP)
        if not bak.is_file():
            shutil.copyfile(cfg, bak)
        # edit ext_config as it is now; only the intensity values come from the
        # un-scaled copy.  (Rebuilding the whole file from that old copy threw
        # away everything written since - the in-game flame colour COLOR_MULT too.)
        base, ini = adm.Ini(bak), adm.Ini(cfg)
        sec = "EXHAUST_FLAMES"
        hit = 0
        if base.find(sec):
            for name, s, e in base.sections():
                if name != sec:
                    continue
                for i in range(s + 1, e):
                    st = base.strip(base.lines[i])
                    if "=" not in st:
                        continue
                    key = st.split("=", 1)[0].strip().upper()
                    if key.endswith("_INTENSITY") and key != "DAMAGE_INTENSITY":
                        v = base.getf(sec, key)
                        if v is not None:
                            ini.set(sec, key, adm.fmt(v * length, 3))
                            hit += 1
        psec = "PARTICLES_FX_EXHAUST_FLAMES"
        if ini.key_index(psec, "SIZE_MULT") is not None:
            ini.set(psec, "SIZE_MULT", adm.fmt(size, 3))
        elif ini.find(psec) is not None:
            ini.lines.insert(ini.find(psec)[0] + 1, f"SIZE_MULT={adm.fmt(size, 3)}")
        else:
            ini.lines += ["", f"[{psec}]", f"SIZE_MULT={adm.fmt(size, 3)}"]
        ini.save(cfg)
        notes.append(f"ext_config: {hit} flame intensit{'y' if hit == 1 else 'ies'} x{length:g}, "
                     f"SIZE_MULT {size:g}")
    return notes


def sync_flame_size_base(car_dir: str, length: float, size: float, log=None) -> bool:
    """flames.ini.before-flamesize is the copy the Flame length / size sliders
    scale from.  Make it match the car's flames.ini as it is now, given the
    slider values flames.ini was last written with.  Anything else that rewrote
    the sizes since (a reference copy, an older tool, a hand edit) left it out
    of date, and the sliders then jumped the flames back to old sizes (the RX8
    VDC's lengths would have gone from 2.67 m to 0.2 m).  Positions are copied
    as they are.  Returns True when the copy was rewritten."""
    import apply_drift_mod as adm
    from pathlib import Path
    if length <= 0 or size <= 0:
        return False
    data = Path(adm.ensure_data_folder(Path(car_dir), log or DEBUG.log))
    fl = data / "flames.ini"
    if not fl.is_file():
        return False
    bak = Path(str(fl) + SIZE_BACKUP)
    cur = fe.read(fl)

    def close(a, b):
        return abs(a - b) <= 2e-4 + 1e-3 * abs(b)

    if bak.is_file():
        base = fe.read(bak)
        if len(base.flames) == len(cur.flames) and all(
                close(b.length * length, c.length) and close(b.w0 * size, c.w0)
                and close(b.w1 * size, c.w1) for b, c in zip(base.flames, cur.flames)):
            return False
    fe.write(bak, fe.FlamesFile(cur.header, fe.scaled(cur.flames, 1.0 / length, 1.0 / size),
                                cur.tail, cur.bom, cur.nl), places=6)
    (log or DEBUG.log)(f"flames: size copy re-synced to the current flames.ini "
                       f"(length x{length:g}, width x{size:g})", "status")
    return True


def fit_flames_to_car(car_dir: str, apply: bool = True, log=None) -> list:
    """Look at a car and make its exhaust flames able to fire.  Works for any
    car; reads its own engine (idle, limiter, turbo) and fixes what stops
    flames: packed data.acd hiding the data folder, a missing flames.ini or
    [EXHAUST_FLAMES] block, rpm thresholds above the car's limiter, anti-lag
    timings given in rpm instead of seconds, a water-temperature gate,
    throttle gates that need full throttle, and CSP Particles FX switched off.
    Returns [(problem, fixed_bool)].  apply=False only reports."""
    import apply_drift_mod as adm
    from pathlib import Path
    log = log or DEBUG.log
    car = Path(car_dir)
    found = []

    def note(msg, fixed=False):
        found.append((msg, fixed and apply))

    # 1. packed data hides the data folder
    if (car / "data.acd").is_file():
        if apply:
            adm.ensure_data_folder(car, log)
            adm._activate_data(car, log)
        note("data.acd is packed, so the game ignores the data folder", True)
    data = car / "data"
    # 2. flames.ini
    if not (data / "flames.ini").is_file():
        note("no data\\flames.ini - the car has no flame positions (needs adding)")
    # 3. engine facts
    eng = adm.Ini(data / "engine.ini") if (data / "engine.ini").is_file() else None
    limiter = (eng.getf("ENGINE_DATA", "LIMITER") if eng else None) or 7000.0
    idle = (eng.getf("ENGINE_DATA", "MINIMUM") if eng else None) or 900.0
    has_turbo = bool(eng and any(n.startswith("TURBO_") for n, _, _ in eng.sections()))
    # 4. ext_config [EXHAUST_FLAMES]
    cfg = car / "extension" / "ext_config.ini"
    if not cfg.is_file():
        note("no extension\\ext_config.ini - CSP flames need one")
        if apply:
            cfg.parent.mkdir(parents=True, exist_ok=True)
            cfg.write_text("", encoding="latin-1")
    if cfg.is_file():
        ini = adm.Ini(cfg)
        changed = []
        if ini.find("EXHAUST_FLAMES") is None:
            note("no [EXHAUST_FLAMES] block in ext_config.ini", True)
            if apply:
                ini.lines += [""] + _DEFAULT_EXHAUST_FLAMES
                changed.append("added block")
        S = "EXHAUST_FLAMES"

        def fix(key, bad, new, why):
            v = ini.getf(S, key)
            if v is not None and bad(v):
                note(f"{key}={v:g}: {why}", True)
                if apply:
                    ini.set(S, key, adm.fmt(new(v), 3))
                    changed.append(key)

        if ini.find(S) is not None:
            fix("FLAT_SHIFT_RPM_THRESHOLD", lambda v: v > limiter - 300,
                lambda v: idle + 300, f"above the {limiter:.0f} rpm limiter, never fires")
            fix("DOWN_SHIFT_RPM_THRESHOLD", lambda v: v > limiter - 300,
                lambda v: idle + 500, f"above the {limiter:.0f} rpm limiter, never fires")
            fix("DISCHARGE_RPM_THRESHOLD_MAX", lambda v: v < limiter,
                lambda v: limiter, "stops lift-off flames below the limiter")
            fix("DISCHARGE_RPM_THRESHOLD_MIN", lambda v: v > idle + 1500,
                lambda v: idle, "no lift-off flames at low rpm")
            fix("LIMITER_RPM_THRESHOLD", lambda v: v > limiter - 300 or v > idle + 2500,
                lambda v: idle + 100, "limiter flames cannot start")
            fix("ANTILAG_INTERVAL_MAX", lambda v: v > 60, lambda v: 2.0,
                "is in seconds, not rpm")
            fix("ANTILAG_INTERVAL_MIN", lambda v: v > 60, lambda v: 0.1,
                "is in seconds, not rpm")
            fix("DISCHARGE_WATER_TEMPERATURE_THRESHOLD", lambda v: v > 0, lambda v: 0.0,
                "needs engine water temperature that many cars never reach")
            for k in ("FLAT_SHIFT_GAS_THRESHOLD", "DOWN_SHIFT_GAS_THRESHOLD"):
                fix(k, lambda v: v > 0.5, lambda v: 0.3, "needs near-full throttle")
            if not has_turbo:
                # Naturally aspirated: anti-lag waits for turbo boost that never
                # comes.  Drop the boost requirement and make sure every other
                # trigger (lift-off, up/down shift) is on and always fires.
                for key, want in (("ANTILAG_TURBO_THRESHOLD", 0.0),
                                  ("DISCHARGE_PROBABILITY", 1.0),
                                  ("FLAT_SHIFT_PROBABILITY", 1.0),
                                  ("DOWN_SHIFT_PROBABILITY", 1.0)):
                    v = ini.getf(S, key)
                    if v is not None and abs(v - want) > 1e-6:
                        note(f"{key}={v:g} -> {want:g}: no turbo on this car, so flames "
                             f"must not depend on boost", True)
                        if apply:
                            ini.set(S, key, adm.fmt(want, 3))
                            changed.append(key)
                for key in ("DISCHARGE", "FLAT_SHIFT", "DOWN_SHIFT"):
                    v = ini.getf(S, key)
                    if v is not None and v <= 0:
                        note(f"{key} was off: switched on (no turbo, so this is the "
                             f"trigger that works)", True)
                        if apply:
                            ini.set(S, key, "1")
                            changed.append(key)
        if apply and changed:
            _backup_once(str(cfg))
            ini.save(cfg)
    # 5. CSP Particles FX switched off for the user
    user_cfg = os.path.join(os.path.expanduser("~"), "Documents", "Assetto Corsa",
                            "cfg", "extension", "particles_fx.ini")
    if os.path.isfile(user_cfg):
        try:
            with open(user_cfg, "r", encoding="latin-1") as fh:
                txt = fh.read()
            basic_off = re.search(r"(?mis)^\[BASIC\][^\[]*?^ENABLED\s*=\s*0", txt)
            flames_off = re.search(r"(?mis)^\[FLAMES\][^\[]*?^ENABLED\s*=\s*0", txt)
            if basic_off or flames_off:
                note("CSP Particles FX / new flames are switched off in your "
                     "Documents\\...\\particles_fx.ini", True)
                if apply:
                    _backup_once(user_cfg)
                    txt = re.sub(r"(?mis)(^\[BASIC\][^\[]*?^ENABLED\s*=\s*)0", r"\g<1>1", txt)
                    txt = re.sub(r"(?mis)(^\[FLAMES\][^\[]*?^ENABLED\s*=\s*)0", r"\g<1>1", txt)
                    with open(user_cfg, "w", encoding="latin-1", newline="") as fh:
                        fh.write(txt)
        except OSError:
            pass
    for msg, fixed in found:
        log(f"flames[{car.name}]: {'FIXED' if fixed else 'found'} - {msg}",
            "status" if fixed else "warn")
    return found



def _backup_once(path: str, suffix: str = ".before-flames"):
    if os.path.isfile(path) and not os.path.exists(path + suffix):
        shutil.copyfile(path, path + suffix)


def copy_flame_setup(ref_dir: str, car_dir: str, behaviour=True, sizes=True,
                     presets=True, textures=True, log=None) -> list:
    """Make `car_dir`'s exhaust flames behave and look like `ref_dir`'s.
    behaviour: the whole [EXHAUST_FLAMES] block of extension/ext_config.ini
               (when, how often, how long, how big each trigger is)
    sizes:     flames.ini header INTENSITY and every flame's VSIZE/LSIZE
    presets:   data/flame_presets.ini
    textures:  texture/flames/*.dds (originals saved to flames_backup_original)
    Originals get a .before-flames copy the first time."""
    import apply_drift_mod as adm
    from pathlib import Path
    Ini, ensure_data_folder, fmt = adm.Ini, adm.ensure_data_folder, adm.fmt
    log = log or DEBUG.log
    ref_dir, car_dir = Path(ref_dir), Path(car_dir)
    done = []
    ref_data = ref_dir / "data"
    if not (ref_data / "flames.ini").is_file() and (ref_dir / "data.acd").is_file():
        ref_data = Path(ensure_data_folder(ref_dir, log))
    car_data = Path(ensure_data_folder(car_dir, log))

    if behaviour:
        src, dst = ref_dir / "extension" / "ext_config.ini", car_dir / "extension" / "ext_config.ini"
        if not src.is_file():
            log("flames: reference car has no extension/ext_config.ini", "warn")
        else:
            block = Ini(src).section_lines("EXHAUST_FLAMES")
            if not block:
                log("flames: reference car has no [EXHAUST_FLAMES] block", "warn")
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.is_file():
                    _backup_once(str(dst))
                    ini = Ini(dst)
                else:
                    ini = Ini.__new__(Ini)
                    ini.path, ini.bom, ini.nl, ini.lines, ini.changes = dst, False, "\r\n", [], []
                ini.replace_section("EXHAUST_FLAMES", block)
                ini.save(dst)
                done.append("[EXHAUST_FLAMES] behaviour")
    if sizes and (ref_data / "flames.ini").is_file() and (car_data / "flames.ini").is_file():
        r, c = Ini(ref_data / "flames.ini"), Ini(car_data / "flames.ini")
        _backup_once(str(car_data / "flames.ini"))
        vals = {k: [] for k in ("VSIZE_START", "VSIZE_END", "LSIZE")}
        for name, _, _ in r.sections():
            if re.fullmatch(r"FLAME_\d+", name):
                for k in vals:
                    v = r.getf(name, k)
                    if v is not None:
                        vals[k].append(v)
        mean = {k: sum(v) / len(v) for k, v in vals.items() if v}
        n = 0
        for name, _, _ in c.sections():
            if re.fullmatch(r"FLAME_\d+", name):
                for k, v in mean.items():
                    if c.key_index(name, k) is not None:
                        c.set(name, k, fmt(v, 3))
                n += 1
        inten = r.getf("HEADER", "INTENSITY")
        if inten is not None and c.key_index("HEADER", "INTENSITY") is not None:
            c.set("HEADER", "INTENSITY", fmt(inten, 2))
        c.save(car_data / "flames.ini")
        done.append(f"flame sizes ({n} flames)")
    if presets and (ref_data / "flame_presets.ini").is_file():
        _backup_once(str(car_data / "flame_presets.ini"))
        shutil.copyfile(ref_data / "flame_presets.ini", car_data / "flame_presets.ini")
        done.append("flame_presets.ini")
    if textures:
        rt, ct = ref_dir / "texture" / "flames", car_dir / "texture" / "flames"
        files = [f for f in rt.glob("*.dds")] if rt.is_dir() else []
        if files:
            bk = ct.parent / FLAMES_BACKUP
            if ct.is_dir() and not bk.is_dir():
                shutil.copytree(ct, bk)
            ct.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copyfile(f, ct / f.name)
            done.append(f"{len(files)} flame textures")
    try:
        adm._activate_data(car_dir, log)
        fits = fit_flames_to_car(str(car_dir), True, log)
        done += [m for m, ok in fits if ok]
    except Exception:
        traceback.print_exc()
    return done


def create_new_flames_ini(car_dir: str, ref_dir: str = "", length: float = 1.0,
                          size: float = 1.0, log=None) -> list:
    """Write a brand-new data/flames.ini for `car_dir` (no leftover drift-mod
    comments, no stacked scaling, no .before-flamesize copy needed).
    Where the flames sit (POSITION / DIRECTION, IS_LEFT, GROUP) comes from the
    car's own exhausts; the look (VSIZE_START / VSIZE_END / LSIZE, header
    INTENSITY) comes from the reference car if there is one, else the car's
    own un-scaled values, and is multiplied by `length` / `size` once."""
    import apply_drift_mod as adm
    from pathlib import Path
    log = log or DEBUG.log
    car = Path(car_dir)
    data = Path(adm.ensure_data_folder(car, log))
    fl = data / "flames.ini"
    bak = Path(str(fl) + SIZE_BACKUP)
    cur = adm.Ini(fl) if fl.is_file() else None
    base = adm.Ini(bak) if bak.is_file() else None
    src = base or cur        # sizes: the un-scaled originals
    where = cur or base      # positions: where the car's flames sit now

    def flames_of(ini):
        return [n for n, _, _ in ini.sections() if re.fullmatch(r"FLAME_\d+", n)] if ini else []

    own = flames_of(where)
    ref_ini = None
    if ref_dir:
        rd = Path(ref_dir) / "data"
        if not (rd / "flames.ini").is_file() and (Path(ref_dir) / "data.acd").is_file():
            rd = Path(adm.ensure_data_folder(Path(ref_dir), log))
        if (rd / "flames.ini").is_file():
            ref_ini = adm.Ini(rd / "flames.ini")
    look_src = ref_ini or src
    vals = {k: [] for k in ("VSIZE_START", "VSIZE_END", "LSIZE")}
    for n in flames_of(look_src):
        for k in vals:
            v = look_src.getf(n, k)
            if v is not None:
                vals[k].append(v)
    look = {k: (sum(v) / len(v) if v else d)
            for (k, v), d in zip(vals.items(), (0.3, 0.35, 0.4))}
    inten = (look_src.getf("HEADER", "INTENSITY") if look_src else None) or 90.0

    # exhaust spots: the car's own, else (no flames.ini at all) the reference's
    # Without a reference car, each of the car's own flames keeps its own
    # sizes (the flame editor sets them one by one); the average is only the
    # fallback for a value that is missing.
    keep_own_sizes = bool(own) and ref_ini is None
    spots, fallback = [], False
    if own:
        for n in own:
            sz = None
            if keep_own_sizes:
                sized = src if src.find(n) is not None else where
                sz = {k: sized.getf(n, k) for k in look}
            spots.append((where.get(n, "POSITION"), where.get(n, "DIRECTION"),
                          where.get(n, "IS_LEFT"), where.get(n, "GROUP"), sz))
    elif ref_ini is not None:
        fallback = True
        for n in flames_of(ref_ini):
            spots.append((ref_ini.get(n, "POSITION"), ref_ini.get(n, "DIRECTION"), None, None, None))
    if not spots:
        return ["new flames.ini: no exhaust positions to build it from"]

    lines = ["[HEADER]", "VERSION=2", "EDIT_MODE=0", f"INTENSITY={adm.fmt(inten, 2)}", ""]
    for i, (pos, dr, left, grp, sz) in enumerate(spots):
        s = dict(look)
        s.update({k: v for k, v in (sz or {}).items() if v is not None})
        lines += [f"[FLAME_{i}]",
                  f"POSITION={pos or '0,0.25,-2'}",
                  f"DIRECTION={dr or '0,0,-1'}",
                  f"VSIZE_START={adm.fmt(s['VSIZE_START'] * size, 4)}",
                  f"VSIZE_END={adm.fmt(s['VSIZE_END'] * size, 4)}",
                  f"LSIZE={adm.fmt(s['LSIZE'] * length, 4)}"]
        if left is not None:
            lines.append(f"IS_LEFT={left}")
        if grp is not None:
            lines.append(f"GROUP={grp}")
        lines.append("")
    _backup_once(str(fl))
    fl.write_bytes(("\r\n".join(lines)).encode("latin-1"))
    if bak.is_file():
        bak.unlink()      # sizes are final now: nothing left to re-scale from
    note = (f"new flames.ini: {len(spots)} flame(s), length x{length:g}, width x{size:g}"
            + (" (positions from the reference - this car had none)" if fallback else ""))
    log(f"flames: {note}", "warn" if fallback else "status")
    return [note]


def _flame_txt(v: float) -> str:
    """Short field text: 0.05, 1.5, -2 (never 0.0500000001)."""
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


class FlameEditor(ttk.Frame):
    """FLAME EDITOR page of the FLAMES tab.  Edits the loaded car's
    data\\flames.ini one flame at a time (position, direction, width, length),
    adds more flames (duplicate, mirror, a row or a fan of copies) and sketches
    them from above and from the side.

    Save writes flames.ini; the Widebody 3D view reads that file and redraws
    within about a second.  The saved sizes are kept in step with the Flame
    length / size sliders on the FLAMES page (see save), so a later
    Apply to ALL flames scales these same flames and keeps the edits."""

    FIELDS = ("x", "y", "z", "dx", "dy", "dz", "w0", "w1", "length")
    SIZES = ("w0", "w1", "length")
    LABELS = {"x": "Position X  (+ left)", "y": "Position Y  (up)",
              "z": "Position Z  (+ nose, - rear)", "dx": "Direction X",
              "dy": "Direction Y", "dz": "Direction Z",
              "w0": "Width at the exit", "w1": "Width at the tip", "length": "Length"}

    def __init__(self, master, panel):
        super().__init__(master)
        self.panel = panel              # the FLAMES page: its length / size sliders
        self.car_path = ""
        self.flames = []                # the working list; edits live here until Save
        self.dirty = False
        self._shown = None              # index of the flame whose values are in the fields
        self._txt = {}                  # the field text as last shown, to see what was typed
        self._header, self._tail = list(fe.DEFAULT_HEADER), []
        self._bom, self._nl = False, "\r\n"
        self._loaded = False
        self.v = {k: tk.StringVar() for k in self.FIELDS}
        self.v_step = tk.StringVar(value="0.05")
        self.v_copies = tk.StringVar(value="3")
        self.v_spacing = tk.StringVar(value="0.15")
        self.v_axis = tk.StringVar(value="X")
        self.v_spread = tk.StringVar(value="30")
        self.v_vary = tk.StringVar(value="0")
        self.v_file = tk.StringVar(value="")
        self.v_state = tk.StringVar(value="")
        self.v_msg = tk.StringVar(value="")
        self._build()

    # --- layout -------------------------------------------------------------
    def _build(self):
        style = ttk.Style(self)
        style.configure("Fe.Treeview", background=BG2, fieldbackground=BG2,
                        foreground=FG, borderwidth=0, rowheight=22)
        style.map("Fe.Treeview", background=[("selected", "#2d4663")],
                  foreground=[("selected", FG)])
        style.configure("Fe.Treeview.Heading", background=BG3, foreground=FG_DIM,
                        borderwidth=0)

        head = ttk.Frame(self)
        head.pack(fill="x")
        ttk.Label(head, textvariable=self.v_file, foreground=FG_DIM).pack(side="left")
        ttk.Label(head, textvariable=self.v_state, foreground=WARN_C).pack(side="right")

        ttk.Label(self, text="The selected car's flames load here. Edits show on the Widebody "
                  "3D view straight away; press Export to selected car to write them.",
                  style="Dim.TLabel", wraplength=640).pack(anchor="w", pady=(6, 0))

        body = ttk.Frame(self)
        body.pack(fill="x", pady=(8, 0))
        left = ttk.Frame(body)
        left.pack(side="left", anchor="n")
        self.tree = ttk.Treeview(left, style="Fe.Treeview", show="headings",
                                 selectmode="browse", height=9,
                                 columns=("n", "x", "y", "z", "length", "w0"))
        for col, text, width in (("n", "#", 36), ("x", "X", 74), ("y", "Y", 74),
                                 ("z", "Z", 74), ("length", "Length", 74),
                                 ("w0", "Width", 74)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, stretch=False,
                             anchor="center" if col == "n" else "e")
        self.tree.pack(fill="x")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        lrow = ttk.Frame(left)
        lrow.pack(fill="x", pady=(6, 0))
        for text, cmd in (("Add flame", self.add_flame), ("Duplicate", self.duplicate),
                          ("Mirror to other side", self.mirror), ("Delete", self.delete)):
            ttk.Button(lrow, text=text, command=cmd).pack(side="left", padx=(0, 4))

        right = ttk.Frame(body)
        right.pack(side="left", fill="x", expand=True, padx=(14, 0))
        fields = ttk.LabelFrame(right, text=" Selected flame ", padding=8)
        fields.pack(fill="x")
        fields.columnconfigure(1, weight=1)
        for r, key in enumerate(self.FIELDS):
            ttk.Label(fields, text=self.LABELS[key], style="Dim.TLabel").grid(
                row=r, column=0, sticky="w", pady=1)
            sp = ttk.Spinbox(fields, from_=-100, to=100, increment=0.01, width=11,
                             textvariable=self.v[key], command=self._commit)
            sp.grid(row=r, column=1, sticky="e", pady=1, padx=(10, 0))
            sp.bind("<Return>", self._commit)
            sp.bind("<FocusOut>", self._commit)

        nud = ttk.LabelFrame(left, text=" Move the selected flame ", padding=8)
        nud.pack(fill="x", pady=(8, 0))
        top = ttk.Frame(nud)
        top.pack(fill="x")
        ttk.Label(top, text="Step (m)", style="Dim.TLabel").pack(side="left")
        ttk.Entry(top, textvariable=self.v_step, width=7).pack(side="left", padx=6)
        for axis, text in (("x", "X    -  right     +  left"),
                           ("y", "Y    -  down      +  up"),
                           ("z", "Z    -  rear      +  nose")):
            r = ttk.Frame(nud)
            r.pack(fill="x", pady=1)
            ttk.Label(r, text=text, style="Dim.TLabel", width=26).pack(side="left")
            ttk.Button(r, text="  -  ", command=lambda a=axis: self.nudge(a, -1)).pack(side="left")
            ttk.Button(r, text="  +  ", command=lambda a=axis: self.nudge(a, 1)).pack(
                side="left", padx=4)

        gen = ttk.LabelFrame(right, text=" Make more flames from the selected one ", padding=8)
        gen.pack(fill="x", pady=(8, 0))
        g1 = ttk.Frame(gen)
        g1.pack(fill="x")
        ttk.Label(g1, text="Copies", style="Dim.TLabel").pack(side="left")
        ttk.Spinbox(g1, from_=1, to=24, width=4, textvariable=self.v_copies).pack(
            side="left", padx=(4, 10))
        ttk.Label(g1, text="Spacing (m)", style="Dim.TLabel").pack(side="left")
        ttk.Entry(g1, textvariable=self.v_spacing, width=7).pack(side="left", padx=(4, 6))
        ttk.Label(g1, text="along", style="Dim.TLabel").pack(side="left")
        ttk.Combobox(g1, values=("X", "Y", "Z"), textvariable=self.v_axis, width=3,
                     state="readonly").pack(side="left", padx=(4, 0))
        g2 = ttk.Frame(gen)
        g2.pack(fill="x", pady=(6, 0))
        ttk.Button(g2, text="Make a row", command=self.make_row).pack(side="left")
        ttk.Label(g2, text="   Spread (deg)", style="Dim.TLabel").pack(side="left")
        ttk.Entry(g2, textvariable=self.v_spread, width=6).pack(side="left", padx=4)
        ttk.Button(g2, text="Make a fan", command=self.make_fan).pack(side="left", padx=(6, 0))
        ttk.Label(g2, text="   Variation (+/- %)", style="Dim.TLabel").pack(side="left")
        ttk.Entry(g2, textvariable=self.v_vary, width=5).pack(side="left", padx=4)
        ttk.Label(gen, style="Dim.TLabel", wraplength=560, justify="left", text=(
            "Row: copies one every Spacing metres along the axis, starting next to the "
            "selected flame (a negative spacing runs the other way).  Fan: copies from the "
            "same spot, turned across the spread.  Both make the number of Copies.")).pack(
            anchor="w", pady=(6, 0))

        btns = ttk.Frame(self)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="Export to selected car", style="Accent.TButton",
                   command=self.save).pack(side="left")
        ttk.Button(btns, text="Reload selected car's flames", command=self.reload).pack(
            side="left", padx=6)
        ttk.Label(btns, textvariable=self.v_msg, foreground=FG_DIM, wraplength=620,
                  justify="left").pack(side="left", padx=8)

        views = ttk.Frame(self)
        views.pack(fill="both", expand=True, pady=(8, 0))
        self.cv_top = tk.Canvas(views, bg=BG2, highlightthickness=0, height=170)
        self.cv_top.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.cv_side = tk.Canvas(views, bg=BG2, highlightthickness=0, height=170)
        self.cv_side.pack(side="left", fill="both", expand=True, padx=(4, 0))
        for cv in (self.cv_top, self.cv_side):
            cv.bind("<Configure>", lambda e: self.draw())

    # --- the list and the fields ---------------------------------------------
    def _refresh_tree(self):
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        for i, f in enumerate(self.flames):
            self.tree.insert("", "end", iid=str(i), values=(
                i + 1, f"{f.x:.3f}", f"{f.y:.3f}", f"{f.z:.3f}",
                f"{f.length:.3f}", f"{f.w0:.3f}"))

    def _on_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        i = int(sel[0])
        if i != self._shown:
            self._commit()
            self._show(i)

    def _show(self, i):
        """Put flame i in the fields and select it in the list."""
        self._shown = i
        f = self.flames[i]
        self._txt = {}
        for key in self.FIELDS:
            t = _flame_txt(getattr(f, key))
            self.v[key].set(t)
            self._txt[key] = t
        iid = str(i)
        if self.tree.exists(iid) and self.tree.selection() != (iid,):
            self.tree.selection_set(iid)
            self.tree.see(iid)
        self.draw()

    def _clear_fields(self):
        self._shown = None
        self._txt = {}
        for key in self.FIELDS:
            self.v[key].set("")

    def _commit(self, _event=None):
        """Copy the fields the user typed into onto the flame they show."""
        i = self._shown
        if i is None or i >= len(self.flames):
            return
        f = self.flames[i]
        changed = False
        for key in self.FIELDS:
            t = self.v[key].get()
            if t == self._txt.get(key):
                continue
            try:
                val = round(float(t.replace(",", ".")), 4)
            except ValueError:
                val = None
            if val is None or (key in self.SIZES and val < 0):
                self.v_msg.set(f"{self.LABELS[key]} needs a "
                               + ("size of 0 or more" if key in self.SIZES else "number"))
                self.v[key].set(self._txt.get(key, ""))
                continue
            if getattr(f, key) != val:
                setattr(f, key, val)
                changed = True
            self._txt[key] = _flame_txt(val)
            self.v[key].set(self._txt[key])
        if changed:
            self._changed(select=i)

    def _current(self):
        """The flame to act on: typed values are taken first.  None if no flame is selected."""
        self._commit()
        if self._shown is None or self._shown >= len(self.flames):
            self.v_msg.set("Select a flame in the list first, or press Add flame.")
            return None
        return self._shown

    def _changed(self, select=None):
        """The flame list or a value changed: mark it unsaved and redraw.
        Nothing is written to the car until Export to selected car is pressed."""
        self.dirty = True
        self._refresh_tree()
        if select is None or not self.flames:
            self._clear_fields()
            self.draw()
        else:
            self._show(min(select, len(self.flames) - 1))
        self._push_preview()
        self.panel.update_size_readout()
        self._state()

    def _state(self):
        self.v_state.set("unsaved changes" if self.dirty else "")

    # --- adding and moving flames -------------------------------------------
    def add_flame(self):
        self._commit()
        self.flames.append(fe.Flame())
        self._changed(select=len(self.flames) - 1)
        self.v_msg.set("Added a flame with the default shape: move it or type its values.")

    def duplicate(self):
        i = self._current()
        if i is None:
            return
        self.flames.append(self.flames[i].copy())
        self._changed(select=len(self.flames) - 1)

    def mirror(self):
        i = self._current()
        if i is None:
            return
        self.flames.append(fe.mirrored(self.flames[i]))
        self._changed(select=len(self.flames) - 1)
        self.v_msg.set("Added the mirror image on the other side of the car.")

    def delete(self):
        i = self._current()
        if i is None:
            return
        del self.flames[i]
        self._changed(select=min(i, len(self.flames) - 1))

    def nudge(self, axis, sign):
        i = self._current()
        if i is None:
            return
        try:
            step = float(self.v_step.get().replace(",", "."))
        except ValueError:
            self.v_msg.set("The step must be a number, e.g. 0.05")
            return
        f = self.flames[i]
        setattr(f, axis, round(getattr(f, axis) + sign * step, 4))
        self._changed(select=i)

    def _generator_inputs(self):
        """(copies, variation as a fraction) from the generator boxes, or None."""
        try:
            copies = int(float(self.v_copies.get()))
            vary = float(self.v_vary.get().replace(",", ".")) / 100.0
        except ValueError:
            self.v_msg.set("Copies and variation must be numbers.")
            return None
        if not 1 <= copies <= fe.MAX_COPIES:
            self.v_msg.set(f"Copies must be from 1 to {fe.MAX_COPIES}.")
            return None
        return copies, max(0.0, min(vary, 1.0))

    def make_row(self):
        i = self._current()
        if i is None:
            return
        inp = self._generator_inputs()
        if inp is None:
            return
        try:
            spacing = float(self.v_spacing.get().replace(",", "."))
        except ValueError:
            self.v_msg.set("Spacing must be a number of metres, e.g. 0.15")
            return
        if abs(spacing) < 1e-4:
            self.v_msg.set("Spacing must not be zero.")
            return
        axis = self.v_axis.get().lower()
        new = fe.row(self.flames[i], inp[0], spacing, axis, inp[1])
        self.flames.extend(new)
        self._changed(select=len(self.flames) - 1)
        self.v_msg.set(f"Added {len(new)} flame(s) in a row along {axis.upper()}.")

    def make_fan(self):
        i = self._current()
        if i is None:
            return
        inp = self._generator_inputs()
        if inp is None:
            return
        try:
            spread = float(self.v_spread.get().replace(",", "."))
        except ValueError:
            self.v_msg.set("Spread must be a number of degrees, e.g. 30")
            return
        new = fe.fan(self.flames[i], inp[0], spread, inp[1])
        self.flames.extend(new)
        self._changed(select=len(self.flames) - 1)
        self.v_msg.set(f"Added {len(new)} flame(s) fanned across {spread:g} degrees.")

    # --- car, load, save ----------------------------------------------------
    def set_car(self, car_path):
        """The car picked on the Paint tab changed."""
        if car_path and self.car_path and os.path.normcase(os.path.abspath(car_path)) == \
                os.path.normcase(os.path.abspath(self.car_path)):
            self.refresh_from_disk()
            return
        if self.dirty and self.car_path and messagebox.askyesno(
                "Flame editor", "Save the unsaved flame edits to "
                f"{os.path.basename(self.car_path)} first?\n\nNo throws them away.",
                parent=self):
            self.save()
            if self.dirty and not messagebox.askyesno(
                    "Flame editor", "The flame edits were not saved.  Switch cars and lose them?",
                    parent=self):
                return      # stay on this car's edits
        self.car_path = car_path
        self.load()

    def refresh_from_disk(self):
        """Another button (Apply to ALL flames, copy from a reference car) rewrote flames.ini."""
        if self.dirty:
            self.v_msg.set("flames.ini changed on disk, but you have unsaved edits: "
                           "Save overwrites that change, Reload discards your edits.")
            return
        self.load()

    def load(self):
        """Read the loaded car's flames.ini.  Picking a car writes nothing: a
        packed car (data.acd only) is read from the archive in memory, and
        Save is what unpacks it."""
        self.dirty = False
        self.flames = []
        self._clear_fields()
        self.v_msg.set("")
        self._header, self._tail = list(fe.DEFAULT_HEADER), []
        self._bom, self._nl = False, "\r\n"
        self._loaded = False            # Save refuses until the file was read
        if not self.car_path or not os.path.isdir(self.car_path):
            self.v_file.set("Pick a car on the Paint tab to edit its flames.")
        else:
            try:
                self._read_car()
            except Exception as exc:
                if not isinstance(exc, RuntimeError):      # RuntimeError: a known "no data" case
                    traceback.print_exc()
                self.v_file.set(f"Could not read this car's flames: {exc}")
        self._refresh_tree()
        if self.flames:
            self._show(0)
        else:
            self.v_msg.set("No flames yet: press Add flame to start.")
            self.draw()
        self._push_preview()
        if hasattr(self.panel, "update_size_readout"):
            self.panel.update_size_readout()
        self._state()

    def _flames_of(self, car):
        """(FlamesFile or None, where it came from) for a car.  Read only."""
        folder = os.path.join(car, "data")
        acd = os.path.join(car, "data.acd")
        if os.path.isdir(folder):
            path = os.path.join(folder, "flames.ini")
            return (fe.read(path) if os.path.isfile(path) else None), path
        if os.path.isfile(acd):
            import car_cloner
            files = car_cloner.read_acd(acd, os.path.basename(os.path.normpath(car)))
            raw = next((v for k, v in files.items()
                        if k.replace("\\", "/").lower() == "flames.ini"), None)
            return (fe.parse(raw) if raw is not None else None), \
                acd + "  (packed: Export unpacks it)"
        raise RuntimeError("no data folder or data.acd in this car")

    def _read_car(self):
        ff, where = self._flames_of(self.car_path)
        if ff is not None:
            self._header, self._tail = ff.header, ff.tail
            self._bom, self._nl = ff.bom, ff.nl
            self.flames = [f.copy() for f in ff.flames]
            self.v_file.set(f"{where}  -  {len(self.flames)} flame(s)")
        else:
            self.v_file.set(f"{where}  -  no flames.ini yet, Export creates it")
        self._loaded = True

    def _push_preview(self):
        """Show the editor's flames on the Widebody 3D view, before Export.
        None when no car is loaded, so the view goes back to the car's own file."""
        body = self.panel.get_body() if self.panel.get_body else None
        if body is None or not hasattr(body, "set_flame_preview"):
            return
        if not self._loaded or not self.car_path:
            body.set_flame_preview(None)
            return
        import widebody_lab_obj as wl
        # the Flame size controls (Length / Width %) show before they are applied
        kl, kw = self.panel.size_factors() if hasattr(self.panel, "size_factors") else (1.0, 1.0)
        info = {"flames": [{"pos": (f.x, f.y, f.z), "dir": (f.dx, f.dy, f.dz),
                            "vstart": f.w0 * kw, "vend": f.w1 * kw, "lsize": f.length * kl}
                           for f in self.flames],
                "rgb": self._preview_rgb(wl)}
        body.set_flame_preview(info)     # no flames: the view shows none, not the file's

    def _preview_rgb(self, wl):
        """The flame texture colour for the 3D preview, re-read only when the
        car's texture\\flames files change (dragging a size slider pushes a
        preview many times a second)."""
        folder = os.path.join(self.car_path, "texture", "flames")
        try:
            key = (self.car_path, max((e.stat().st_mtime for e in os.scandir(folder)), default=0.0))
        except OSError:
            key = (self.car_path, 0.0)
        cached = getattr(self, "_rgb_cache", None)
        if cached is None or cached[0] != key:
            self._rgb_cache = (key, wl.flame_colour(self.car_path) or (1.0, 0.55, 0.12))
        return self._rgb_cache[1]

    def reload(self):
        if self.dirty and not messagebox.askyesno(
                "Flame editor", "Throw away the unsaved flame edits and read flames.ini again?",
                parent=self):
            return
        self.load()

    def save(self):
        """Write flames.ini.  Its values are the sizes you see; the copy the
        FLAMES sliders scale from (flames.ini.before-flamesize) is the same
        flames divided by the sliders, so Apply to ALL flames gives these
        sizes back while the sliders stay where they are."""
        self._commit()
        if not self.car_path or not os.path.isdir(self.car_path):
            self.v_msg.set("Pick a car on the Paint tab first.")
            return
        if not self._loaded:
            messagebox.showerror("Flame editor", "This car's flames were not read, so there is "
                                 "nothing safe to save over.  Pick the car again.", parent=self)
            return
        try:
            # the x-multipliers flames.ini is at (100 % on the Flame size controls):
            # a Length / Width change not applied yet stays pending, it is not
            # silently folded into the stored original sizes
            length_mult, width_mult = (float(x) for x in self.panel._dims_applied)
        except (TypeError, ValueError):
            messagebox.showerror("Flame editor", "The Flame length and size sliders "
                                 "on the FLAMES page hold no number.", parent=self)
            return
        if length_mult <= 0 or width_mult <= 0:
            messagebox.showerror("Flame editor", "The Flame length and size sliders must "
                                 "be above zero to save.", parent=self)
            return
        colour = "colour not changed"
        try:    # colour first: writing the textures does not touch flames.ini
            colour = self.panel.write_colour(self.car_path)
        except Exception as exc:
            traceback.print_exc()
            colour = f"colour FAILED: {exc}"
        try:
            import apply_drift_mod as adm
            data = str(adm.ensure_data_folder(self.car_path, DEBUG.log))
            path = os.path.join(data, "flames.ini")
            if os.path.isfile(path):
                _backup_once(path)
            fe.write(path, fe.FlamesFile(self._header, [f.copy() for f in self.flames],
                                         self._tail, self._bom, self._nl))
            base = fe.FlamesFile(self._header,
                                 fe.scaled(self.flames, 1.0 / length_mult, 1.0 / width_mult),
                                 self._tail, self._bom, self._nl)
            fe.write(path + SIZE_BACKUP, base, places=6)
            adm._activate_data(self.car_path, DEBUG.log)   # the game loads this data folder
        except Exception as exc:
            traceback.print_exc()
            messagebox.showerror("Flame editor", f"Save failed:\n{exc}", parent=self)
            return
        self.dirty = False
        self._state()
        self.panel.update_size_readout()
        n = len(self.flames)
        self.v_msg.set(f"Exported {n} flame(s) to {os.path.basename(os.path.normpath(self.car_path))}"
                       f" - {colour}. The Widebody 3D view redraws within about a second.")
        DEBUG.log(f"flame editor: exported {n} flame(s) to {path}", "status")

    # --- sketch ---------------------------------------------------------------
    def draw(self):
        """Top view (nose up) and side view (nose right), in metres, from the
        working list - so edits show before they are saved."""
        for cv, view in ((self.cv_top, "top"), (self.cv_side, "side")):
            cv.delete("all")
            w, h = cv.winfo_width(), cv.winfo_height()
            if w < 60 or h < 60:
                continue

            def proj(x, y, z, view=view):
                return (-x, z) if view == "top" else (z, y)

            spans = [(i, proj(f.x, f.y, f.z), proj(*f.tip()), f.w0)
                     for i, f in enumerate(self.flames)]
            pts = [(0.0, 0.0)] + [p for _, a, b, _ in spans for p in (a, b)]
            u0, u1 = min(p[0] for p in pts), max(p[0] for p in pts)
            v0, v1 = min(p[1] for p in pts), max(p[1] for p in pts)
            scale = min((w - 40) / max(u1 - u0, 1.0), (h - 40) / max(v1 - v0, 1.0))
            cu, cv_mid = (u0 + u1) / 2.0, (v0 + v1) / 2.0

            def scr(p, cu=cu, cv_mid=cv_mid, scale=scale):
                return (w / 2.0 + (p[0] - cu) * scale, h / 2.0 - (p[1] - cv_mid) * scale)

            ox, oy = scr((0.0, 0.0))
            cv.create_line(0, oy, w, oy, fill="#3a3f4a")
            if view == "top":
                cv.create_line(ox, 0, ox, h, fill="#3a3f4a")
            for i, a, b, w0 in spans:
                sa, sb = scr(a), scr(b)
                sel = i == self._shown
                cv.create_line(sa[0], sa[1], sb[0], sb[1],
                               fill=ACCENT if sel else WARN_C,
                               width=max(1, min(12, int(round(w0 * scale)))),
                               capstyle="round")
                cv.create_oval(sa[0] - 3, sa[1] - 3, sa[0] + 3, sa[1] + 3,
                               fill=FG if sel else FG_DIM, outline="")
                cv.create_text(sa[0] + 6, sa[1] - 6, text=str(i + 1), fill=FG_DIM, anchor="sw")
            note = ("top view: nose up, + X (car's left) on the left" if view == "top"
                    else "side view: nose right, up is + Y")
            cv.create_text(8, h - 6, text=note, fill=FG_DIM, anchor="sw")
            if not spans:
                cv.create_text(w / 2.0, h / 2.0, text="no flames", fill=FG_DIM)


class FlamesPanel(ttk.Frame):
    """FLAMES tab: recolour every .dds in <car>/texture/flames at once.
    The first apply copies the originals to texture/flames_backup_original;
    every later apply starts from that backup, so it never stacks."""

    THUMB = 112

    def __init__(self, master, on_full=None, get_body=None):
        super().__init__(master, padding=14)
        self.on_full = on_full
        self.get_body = get_body        # () -> the Widebody 3D view (or None)
        self.v_drift = tk.BooleanVar(value=False)
        self.folder = ""
        self.files = []            # [(name, original RGBA array, mip levels, format)]
        self._thumbs = []
        self._job = None
        self.tint_rgb = (255, 120, 0)
        self.v = {"length": tk.DoubleVar(value=FLAME_DEFAULT_SCALE),
                  "size": tk.DoubleVar(value=FLAME_DEFAULT_SCALE),
                  "hue": tk.DoubleVar(value=0.0), "sat": tk.DoubleVar(value=1.0),
                  "bri": tk.DoubleVar(value=1.0), "opacity": tk.DoubleVar(value=1.0),
                  "tint": tk.DoubleVar(value=0.0)}
        self._dims_applied = (FLAME_DEFAULT_SCALE, FLAME_DEFAULT_SCALE)   # see set_car
        # the size controls the user sees: percent of the flames as they are now
        self.v_pct = {"length": tk.DoubleVar(value=100.0), "size": tk.DoubleVar(value=100.0)}
        self.v_link = tk.BooleanVar(value=False)
        self.v_folder = tk.StringVar()

        ttk.Label(self, text="Flames", style="Title.TLabel").pack(anchor="w")
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, pady=(4, 0))
        page = ttk.Frame(self.nb, padding=10)
        self.nb.add(page, text="  Colours & sizes  ")
        ttk.Label(page, foreground=FG_DIM, justify="left", text=(
            "Edits every .dds in the car's texture\\flames folder at once and writes them back "
            "(same size, format and mipmaps).\nOriginals are kept in texture\\"
            + FLAMES_BACKUP + " and every apply starts from them, so it never stacks."
        )).pack(anchor="w", pady=(2, 8))

        row = ttk.Frame(page)
        row.pack(fill="x")
        ttk.Entry(row, textvariable=self.v_folder).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse…", command=self.browse).pack(side="left", padx=4)
        ttk.Button(row, text="Reload", command=self.load_folder).pack(side="left")
        self.lbl_info = ttk.Label(page, text="no flames folder loaded", foreground=FG_DIM)
        self.lbl_info.pack(anchor="w", pady=(4, 6))

        box = ttk.Frame(page)
        box.pack(fill="x")
        box.columnconfigure(1, weight=1)
        slider_row(box, "Hue shift", self.v["hue"], -180, 180, 0, fmt="{:+.0f}", unit="°",
                   command=self.schedule)
        slider_row(box, "Saturation", self.v["sat"], 0.0, 3.0, 1, fmt="x{:.2f}",
                   command=self.schedule)
        slider_row(box, "Brightness", self.v["bri"], 0.0, 3.0, 2, fmt="x{:.2f}",
                   command=self.schedule)
        slider_row(box, "Opacity", self.v["opacity"], 0.0, 2.0, 3, fmt="x{:.2f}",
                   command=self.schedule)
        slider_row(box, "Tint amount", self.v["tint"], 0.0, 1.0, 4, fmt="{:.2f}",
                   command=self.schedule)
        trow = ttk.Frame(box)
        trow.grid(row=5, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(trow, text="Tint colour:", style="Dim.TLabel").pack(side="left")
        self.sw_tint = Swatch(trow, self.tint_rgb, command=lambda c: self.pick_tint())
        self.sw_tint.pack(side="left", padx=6)
        ttk.Label(trow, text="(Ctrl+click a slider to type an exact value)",
                  foreground=FG_DIM).pack(side="left", padx=8)

        # --- flame size: percent of the flames the car has NOW (100 % = no change).
        # self.v["length"] / ["size"] keep the old x-multiplier of the stored
        # originals underneath (GENERATE, the Flame editor and the size copy use it).
        sz = ttk.LabelFrame(page, text=" Flame size - 100 % = as the flames are now ", padding=8)
        sz.pack(fill="x", pady=(8, 0))
        sz.columnconfigure(1, weight=1)
        self._pct_guard = False
        for i, (key, label) in enumerate((("length", "Length"), ("size", "Width"))):
            slider_row(sz, label, self.v_pct[key], 10.0, 500.0, i, fmt="{:.0f}", unit=" %",
                       command=lambda k=key: self._pct_moved(k))
            qb = ttk.Frame(sz)
            qb.grid(row=i, column=3, sticky="e", padx=(8, 0))
            for text, how in (("-25%", 0.75), ("+25%", 1.25), ("x2", 2.0), ("100%", None)):
                ttk.Button(qb, text=text, width=5,
                           command=lambda k=key, h=how: self.step_pct(k, h)).pack(side="left", padx=1)
            self.v[key].trace_add("write", lambda *_a: self._refresh_pct())
        srow = ttk.Frame(sz)
        srow.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        ttk.Checkbutton(srow, variable=self.v_link, text="Link length and width",
                        command=lambda: self._pct_moved("length")).pack(side="left")
        ttk.Button(srow, text="Apply size only", style="Accent.TButton",
                   command=self.apply_sizes).pack(side="right")
        self.v_size_info = tk.StringVar(value="")
        ttk.Label(sz, textvariable=self.v_size_info, foreground=FG_DIM, justify="left").grid(
            row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))

        btns = ttk.Frame(page)
        btns.pack(fill="x", pady=10)
        ttk.Button(btns, text="Apply to ALL flames", style="Accent.TButton",
                   command=self.apply).pack(side="left")
        ttk.Button(btns, text="Reset sliders", command=self.reset).pack(side="left", padx=6)
        ttk.Button(btns, text="Restore originals", command=self.restore).pack(side="left")
        ttk.Button(btns, text="Auto-detect && fix flames for this car",
                   command=self.autofix).pack(side="left", padx=6)

        frow = ttk.Frame(page)
        frow.pack(fill="x", pady=(0, 8))
        ttk.Checkbutton(frow, variable=self.v_drift,
                        text="GENERATE also applies the drift package").pack(side="left")

        ref = ttk.LabelFrame(page, text=" Copy flame setup from another car ", padding=8)
        ref.pack(fill="x", pady=(0, 8))
        self.car_path = ""
        guess = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "content", "cars", DEFAULT_FLAME_REF)
        self.v_ref = tk.StringVar(value=guess if os.path.isdir(guess) else "")
        r1 = ttk.Frame(ref)
        r1.pack(fill="x")
        ttk.Label(r1, text="Reference car:", style="Dim.TLabel").pack(side="left")
        ent_ref = ttk.Entry(r1, textvariable=self.v_ref)
        ent_ref.pack(side="left", fill="x", expand=True, padx=4)
        ent_ref.bind("<Return>", lambda e: self.load_folder())
        ent_ref.bind("<FocusOut>", lambda e: self.load_folder())
        ttk.Button(r1, text="Browse…", command=self.browse_ref).pack(side="left")
        self.v_cp = {k: tk.BooleanVar(value=True) for k in ("behaviour", "sizes", "presets", "textures")}
        r2 = ttk.Frame(ref)
        r2.pack(fill="x", pady=4)
        for key, text in (("behaviour", "when / how often / how long (ext_config)"),
                          ("sizes", "flame sizes (flames.ini)"),
                          ("presets", "flame_presets.ini"),
                          ("textures", "flame textures (DDS)")):
            ttk.Checkbutton(r2, variable=self.v_cp[key], text=text,
                            command=self.load_folder if key == "textures" else None
                            ).pack(side="left", padx=(0, 10))
        ttk.Button(ref, text="Make this car's flames like the reference", style="Accent.TButton",
                   command=self.copy_from_ref).pack(anchor="w")

        self.canvas = tk.Canvas(page, bg=BG, highlightthickness=0, height=260)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.schedule())

        ed_page = ttk.Frame(self.nb, padding=10)
        self.nb.add(ed_page, text="  Flame editor  ")
        self.editor = FlameEditor(ed_page, panel=self)
        self.editor.pack(fill="both", expand=True)

    # --- folder -----------------------------------------------------------
    def browse_ref(self):
        d = filedialog.askdirectory(parent=self, title="Choose the reference car folder",
                                    initialdir=self.v_ref.get() or None)
        if d:
            self.v_ref.set(os.path.normpath(d))
            self.load_folder()

    def copy_from_ref(self):
        ref = self.v_ref.get().strip().strip('"')
        if not self.car_path or not os.path.isdir(self.car_path):
            messagebox.showinfo("Flames", "Pick a car on the Paint tab first.", parent=self)
            return
        if not os.path.isdir(ref):
            messagebox.showinfo("Flames", "Choose the reference car folder.", parent=self)
            return
        if os.path.normcase(os.path.abspath(ref)) == os.path.normcase(os.path.abspath(self.car_path)):
            messagebox.showinfo("Flames", "The reference is the same car.", parent=self)
            return
        if not messagebox.askyesno(
                "Flames", f"Copy the flame setup of\n{os.path.basename(ref)}\nonto\n"
                f"{os.path.basename(self.car_path)}?\n\nOriginals are kept as *.before-flames "
                f"(and texture\\{FLAMES_BACKUP}).", parent=self):
            return
        try:
            done = copy_flame_setup(ref, self.car_path, **{k: v.get() for k, v in self.v_cp.items()})
        except Exception as exc:
            traceback.print_exc()
            DEBUG.log(f"flames: copy failed: {exc}", "err")
            messagebox.showerror("Flames", f"Copy failed:\n{exc}", parent=self)
            return
        DEBUG.log("flames: copied " + ", ".join(done) + f" from {os.path.basename(ref)}", "status")
        self.lbl_info.configure(text="copied: " + (", ".join(done) or "nothing"))
        self.load_folder()
        self.editor.refresh_from_disk()     # the reference's sizes are in flames.ini now

    def save_full(self):
        if self.on_full is None:
            return
        self.on_full(self.write_into_car, self.v_drift.get())

    def write_into_car(self, dest: str, log=None) -> list:
        """Write the flame edits into a NEW car folder (not the source):
        edited DDS, the in-game CSP flame colour in ext_config.ini, and the
        auto-fixed flame triggers.  Returns notes."""
        from pathlib import Path
        log = log or DEBUG.log
        notes = []
        dest_p = Path(dest)
        if self.editor.dirty:
            log("flames: the flame editor has unsaved edits - they are not in the new car "
                "(press Save flames.ini first)", "warn")
        # Reference car: the new car gets the reference car's flame setup
        # (behaviour, sizes, presets, textures) before the edits below.
        ref = self.v_ref.get().strip().strip('"')
        ref_textures = False
        if ref and os.path.isdir(ref) and os.path.normcase(os.path.abspath(ref)) != \
                os.path.normcase(os.path.abspath(dest)):
            try:
                opts = {k: v.get() for k, v in self.v_cp.items()}
                done = copy_flame_setup(ref, dest, log=log, **opts)
                notes.append(f"copied from reference {os.path.basename(ref)}: "
                             + (", ".join(done) or "nothing"))
                ref_textures = bool(opts.get("textures")) and any("flame textures" in d for d in done)
                # a *.before-flamesize backup inherited from the source car
                # would make the size scaling start from the SOURCE's sizes
                # and throw the reference sizes away
                for rel in (("data", "flames.ini"), ("extension", "ext_config.ini")):
                    stale = dest_p.joinpath(*rel).with_name(rel[1] + SIZE_BACKUP)
                    if stale.is_file():
                        stale.unlink()
            except Exception as exc:
                traceback.print_exc()
                notes.append(f"reference copy FAILED - {exc}")
        elif ref:
            log(f"flames: reference car not found: {ref}", "warn")
        if self.files:     # the reference car's flames (when loaded), edited
            params = self._params()
            folder = dest_p / "texture" / "flames"
            folder.mkdir(parents=True, exist_ok=True)
            for name, arr, levels, fmt in self.files:
                ed = edit_flame_pixels(arr, *params)
                write_dxt_dds(Image.fromarray(ed, "RGBA"), str(folder / name), fmt,
                              max_levels=levels)
            notes.append(f"{len(self.files)} flame textures written")
            value = write_csp_flame_colour(str(dest_p), params)
            notes.append(f"in-game flame colour (CSP COLOR_MULT) = {value}")
        for msg, ok in fit_flames_to_car(dest, True, log):
            notes.append(("fixed: " if ok else "note: ") + msg)
        try:    # sizes scale from the flames the car has now, not an old size copy
            if sync_flame_size_base(str(dest_p), *self._dims_applied, log=log):
                notes.append("size copy re-synced to the car's current flames")
        except Exception as exc:
            traceback.print_exc()
            notes.append(f"size copy re-sync FAILED - {exc}")
        if abs(self.v["length"].get() - 1.0) > 1e-6 or abs(self.v["size"].get() - 1.0) > 1e-6:
            notes += apply_flame_dimensions(dest, self.v["length"].get(), self.v["size"].get(), log)
        # Finally write a fresh flames.ini (sizes baked in once, clean file)
        try:
            use_ref = ref if (ref and os.path.isdir(ref)
                              and self.v_cp["sizes"].get()) else ""
            notes += create_new_flames_ini(dest, use_ref, self.v["length"].get(),
                                           self.v["size"].get(), log)
        except Exception as exc:
            traceback.print_exc()
            notes.append(f"new flames.ini FAILED - {exc}")
        return notes

    def autofix(self):
        if not self.car_path or not os.path.isdir(self.car_path):
            messagebox.showinfo("Flames", "Pick a car on the Paint tab first.", parent=self)
            return
        try:
            found = fit_flames_to_car(self.car_path, True)
        except Exception as exc:
            traceback.print_exc()
            messagebox.showerror("Flames", f"Auto-fix failed:\n{exc}", parent=self)
            return
        if found:
            text = "\n".join(("FIXED: " if ok else "needs you: ") + m for m, ok in found)
        else:
            text = "Nothing to fix - this car's flame setup already looks right."
        self.lbl_info.configure(text=f"{len(found)} thing(s) found")
        messagebox.showinfo("Flames - " + os.path.basename(self.car_path), text, parent=self)

    def set_car(self, car):
        self.car_path = car.path
        # the length / size slider values this car's flames.ini already has, as far
        # as Apply knows: Apply rescales only when the sliders move away from them
        # (a newly picked car starts at 100 % on the Flame size controls).  Set
        # after the editor switches: it may first export the previous car's
        # unsaved edits, which must use that car's sizes.
        self.editor.set_car(car.path)
        self._dims_applied = (self.v["length"].get(), self.v["size"].get())
        self._refresh_pct()
        try:    # detect only: tell the user what is stopping this car's flames
            issues = fit_flames_to_car(car.path, False, log=lambda *a, **k: None)
            self._issues = len(issues)
        except Exception:
            self._issues = 0
        path = os.path.join(car.path, "texture", "flames")
        if os.path.isdir(path) or self._ref_flames_dir():
            self.v_folder.set(path)
            self.load_folder()
        else:
            self.folder, self.files = "", []
            self.v_folder.set("")
            self.lbl_info.configure(text=f"{os.path.basename(car.path)}: no texture\\flames folder")
            self.schedule()

    def browse(self):
        d = filedialog.askdirectory(parent=self, title="Choose the flames folder",
                                    initialdir=self.v_folder.get() or None)
        if d:
            self.v_folder.set(os.path.normpath(d))
            self.load_folder()

    def _ref_flames_dir(self):
        """The reference car's texture\\flames folder when its textures should
        be loaded onto the loaded car, else ''."""
        ref = self.v_ref.get().strip().strip('"')
        if not ref or not self.v_cp["textures"].get() or not self.car_path:
            return ""
        if os.path.normcase(os.path.abspath(ref)) == os.path.normcase(os.path.abspath(self.car_path)):
            return ""
        d = os.path.join(ref, "texture", "flames")
        return d if os.path.isdir(d) and any(
            f.lower().endswith(".dds") for f in os.listdir(d)) else ""

    def _source_dir(self):
        ref = self._ref_flames_dir()
        if ref:
            return ref
        backup = os.path.join(os.path.dirname(self.folder), FLAMES_BACKUP)
        return backup if os.path.isdir(backup) else self.folder

    def load_folder(self):
        folder = self.v_folder.get().strip().strip('"')
        self.folder, self.files = "", []
        if not os.path.isdir(folder):
            # the loaded car has no flames folder yet: it gets the reference's
            if self.car_path and self._ref_flames_dir():
                folder = os.path.join(self.car_path, "texture", "flames")
            else:
                self.lbl_info.configure(text="folder not found")
                self.schedule()
                return
        self.folder = folder
        src = self._source_dir()
        for name in sorted(os.listdir(src), key=str.lower):
            if not name.lower().endswith(".dds"):
                continue
            p = os.path.join(src, name)
            arr = load_rgba_any(p)
            if arr is None:
                DEBUG.log(f"flames: cannot read {name}", "warn")
                continue
            f = dds_format(p)
            self.files.append((name, arr, dds_mip_levels(p),
                               "DXT1" if f.startswith("DXT1") else "DXT5"))
        note = (f" (the reference car's flames, loaded onto this car)"
                if self._ref_flames_dir() else
                " (showing the saved originals)" if src != self.folder else "")
        issues = getattr(self, "_issues", 0)
        warn = f"   -  {issues} flame problem(s) found: press Auto-detect && fix" if issues else ""
        self.lbl_info.configure(text=f"{len(self.files)} DDS file(s) in {self.folder}{note}{warn}")
        DEBUG.log(f"flames: loaded {len(self.files)} DDS from {src}", "status")
        self.schedule()

    # --- editing ----------------------------------------------------------
    def _params(self):
        return (self.v["hue"].get(), self.v["sat"].get(), self.v["bri"].get(),
                self.v["opacity"].get(), self.tint_rgb, self.v["tint"].get())

    def pick_tint(self):
        c = colorchooser.askcolor(color=hex_of(self.tint_rgb), parent=self,
                                  title="Flame tint colour")
        if c and c[0]:
            self.tint_rgb = tuple(int(x) for x in c[0])
            self.sw_tint.set_rgb(self.tint_rgb)
            self.schedule()

    def reset(self):
        for k, val in (("hue", 0.0), ("sat", 1.0), ("bri", 1.0), ("opacity", 1.0), ("tint", 0.0)):
            self.v[k].set(val)
        # sizes back to 100 % = the flames as they are now (not the old x30, which
        # could mean a different size for a car whose flames were already resized)
        self.v["length"].set(self._dims_applied[0])
        self.v["size"].set(self._dims_applied[1])

    # --- flame size controls (percent of the flames as they are now) ----------
    def size_factors(self):
        """(length, width) factors the size sliders would apply to the flames now."""
        try:
            return (self.v["length"].get() / self._dims_applied[0],
                    self.v["size"].get() / self._dims_applied[1])
        except (tk.TclError, ZeroDivisionError):
            return 1.0, 1.0

    def _pct_moved(self, key):
        """A percent slider moved (or a quick button / the link box)."""
        if self._pct_guard:
            return
        self._pct_guard = True
        try:
            pct = max(1.0, float(self.v_pct[key].get()))
            if self.v_link.get():
                other = "size" if key == "length" else "length"
                self.v_pct[other].set(pct)
            for i, k in enumerate(("length", "size")):
                self.v[k].set(self._dims_applied[i] * max(1.0, float(self.v_pct[k].get())) / 100.0)
        except (tk.TclError, ValueError):
            pass
        finally:
            self._pct_guard = False
        self._sizes_moved()

    def _refresh_pct(self):
        """Show the x-multipliers (set by code, Apply, the editor) as percent of now."""
        if self._pct_guard:
            return
        self._pct_guard = True
        try:
            kl, kw = self.size_factors()
            self.v_pct["length"].set(round(kl * 100.0, 1))
            self.v_pct["size"].set(round(kw * 100.0, 1))
        except tk.TclError:
            pass
        finally:
            self._pct_guard = False
        self._sizes_moved()

    def _sizes_moved(self):
        self.update_size_readout()
        ed = getattr(self, "editor", None)
        if ed is not None:
            ed._push_preview()          # the Widebody 3D view shows the new size now

    def step_pct(self, key, factor):
        """Quick buttons: -25 % / +25 % / x2 of the current setting, or back to 100 %."""
        try:
            cur = float(self.v_pct[key].get())
        except (tk.TclError, ValueError):
            cur = 100.0
        self.v_pct[key].set(100.0 if factor is None else round(min(1000.0, cur * factor), 1))

    def sizes_applied(self, dims):
        """flames.ini now holds the flames at these x-multipliers: 100 % from here."""
        self._dims_applied = tuple(dims)
        self._refresh_pct()

    def apply_sizes(self, quiet=False) -> str:
        """Apply size only: scale every flame by the Length / Width percent, from
        the flames as they are now.  With unsaved Flame editor edits, the
        editor's list is scaled instead (Export writes it).  Returns a note."""
        kl, kw = self.size_factors()
        if abs(kl - 1.0) < 1e-6 and abs(kw - 1.0) < 1e-6:
            note = "sizes unchanged (Length / Width at 100 %)"
        elif not self.car_path or not os.path.isdir(self.car_path):
            note = "pick a car on the Paint tab first"
        elif self.editor.dirty:
            ed = self.editor
            ed.flames = fe.scaled(ed.flames, kl, kw)
            self.sizes_applied((self.v["length"].get(), self.v["size"].get()))
            ed._refresh_tree()
            if ed._shown is not None and ed.flames:
                ed._show(min(ed._shown, len(ed.flames) - 1))
            ed._push_preview()
            note = (f"length x{kl:.2f}, width x{kw:.2f} applied to the Flame editor's unsaved "
                    f"flames - press Export to selected car to write them")
        else:
            dims_now = (self.v["length"].get(), self.v["size"].get())
            try:
                # scale from the flames as they are now, not an old size copy
                sync_flame_size_base(self.car_path, *self._dims_applied)
                for n in apply_flame_dimensions(self.car_path, *dims_now):
                    DEBUG.log("flames: " + n, "status")
                self.sizes_applied(dims_now)
                self.editor.refresh_from_disk()
                note = f"length x{kl:.2f}, width x{kw:.2f} written to flames.ini"
            except Exception as exc:
                traceback.print_exc()
                DEBUG.log(f"flames: length/size failed: {exc}", "err")
                note = f"length/size FAILED - {exc}"
        if not quiet:
            self.lbl_info.configure(text="size: " + note)
        DEBUG.log("flames: size: " + note, "status")
        self.update_size_readout()
        return note

    def update_size_readout(self):
        """The real flame sizes (flames.ini LSIZE / VSIZE_START > VSIZE_END): as
        the car has them now (the Flame editor's list) and what Apply to ALL
        flames will make of them."""
        ed = getattr(self, "editor", None)
        if not hasattr(self, "v_size_info"):
            return
        flames = ed.flames if ed is not None else []
        if not flames:
            self.v_size_info.set("no flames loaded")
            return
        try:
            kl = self.v["length"].get() / self._dims_applied[0]
            kw = self.v["size"].get() / self._dims_applied[1]
        except (tk.TclError, ZeroDivisionError):
            return
        n = len(flames)
        L = sum(f.length for f in flames) / n
        w0 = sum(f.w0 for f in flames) / n
        w1 = sum(f.w1 for f in flames) / n
        now = (f"now: length {L:.3g}, width {w0:.3g} > {w1:.3g}  "
               f"(flames.ini LSIZE / VSIZE, average of {n} flame(s))")
        if abs(kl - 1.0) < 1e-6 and abs(kw - 1.0) < 1e-6:
            after = "Apply keeps these sizes (length / size sliders not moved)"
        else:
            after = (f"after Apply: length {L * kl:.3g} (x{kl:.2f} of now), "
                     f"width {w0 * kw:.3g} > {w1 * kw:.3g} (x{kw:.2f} of now)")
        self.v_size_info.set(now + "\n" + after)

    def schedule(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        self._job = self.after(80, self.render)

    def render(self):
        self._job = None
        self.canvas.delete("all")
        self._thumbs = []
        if not self.files:
            self.canvas.create_text(10, 10, anchor="nw", fill=FG_DIM,
                                    text="Pick a car on the Paint tab (or Browse) to load its flames.")
            return
        W = max(self.canvas.winfo_width(), 400)
        t = self.THUMB
        cols = max(1, W // (t + 10))
        params = self._params()
        for i, (name, arr, _lv, _f) in enumerate(self.files):
            ed = edit_flame_pixels(arr, *params)
            img = Image.fromarray(ed, "RGBA")
            side = max(img.size)
            k = t / side
            img = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))),
                             Image.LANCZOS if k < 1 else Image.NEAREST)
            bg = Image.new("RGBA", img.size, (38, 40, 48, 255))
            chk = Image.new("RGBA", img.size, (58, 61, 72, 255))
            m = Image.new("L", img.size, 0)
            for yy in range(0, img.height, 8):
                for xx in range(((yy // 8) % 2) * 8, img.width, 16):
                    m.paste(255, (xx, yy, xx + 8, yy + 8))
            bg.paste(chk, (0, 0), m)
            bg.alpha_composite(img)
            tkimg = ImageTk.PhotoImage(bg.convert("RGB"))
            self._thumbs.append(tkimg)
            x, y = 6 + (i % cols) * (t + 10), 6 + (i // cols) * (t + 26)
            self.canvas.create_image(x, y, anchor="nw", image=tkimg)
            self.canvas.create_text(x, y + t + 2, anchor="nw", fill=FG_DIM, text=name)
        rows = (len(self.files) + cols - 1) // cols
        self.canvas.configure(scrollregion=(0, 0, W, rows * (t + 26) + 12))

    # --- apply / restore ----------------------------------------------------
    def apply(self):
        if not self.files:
            messagebox.showinfo("Flames", "No flames loaded.", parent=self)
            return
        backup = os.path.join(os.path.dirname(self.folder), FLAMES_BACKUP)
        if not os.path.isdir(self.folder):
            os.makedirs(self.folder, exist_ok=True)   # car had no flames folder
        if not os.path.isdir(backup):
            try:
                shutil.copytree(self.folder, backup)
                DEBUG.log(f"flames: originals backed up to {backup}", "status")
            except OSError as exc:
                messagebox.showerror("Flames", f"Could not back up the originals:\n{exc}", parent=self)
                return
        params = self._params()
        done = 0
        for name, arr, levels, fmt in self.files:
            try:
                ed = edit_flame_pixels(arr, *params)
                write_dxt_dds(Image.fromarray(ed, "RGBA"), os.path.join(self.folder, name),
                              fmt, max_levels=levels)
                done += 1
            except Exception:
                traceback.print_exc()
                DEBUG.log(f"flames: failed to write {name}", "err")
        extra = ""
        if self.car_path and os.path.isdir(self.car_path):
            # the in-game colour: CSP draws its own flames and ignores the DDS colour
            try:
                value = write_csp_flame_colour(self.car_path, params)
                extra += f" + in-game colour {value}"
                DEBUG.log(f"flames: in-game flame colour (CSP COLOR_MULT) = {value}", "status")
            except Exception as exc:
                traceback.print_exc()
                DEBUG.log(f"flames: in-game colour failed: {exc}", "err")
            # sizes only when Length / Width are off 100 %: a colour change must
            # not rescale flames
            extra += " + " + self.apply_sizes(quiet=True)
        self.lbl_info.configure(text=f"applied to {done}/{len(self.files)} flame DDS file(s){extra}")
        DEBUG.log(f"flames: wrote {done}/{len(self.files)} DDS in {self.folder}", "status")
        self.editor.refresh_from_disk()     # Apply rewrote flames.ini: show it in the editor
        self.update_size_readout()

    def write_colour(self, car_path: str) -> str:
        """The Colours & sizes colour for car_path: its flame textures and the
        in-game COLOR_MULT.  Skips the length/size step (that rewrites flames.ini,
        which the flame editor owns).  Returns a note for the status line."""
        own = os.path.join(car_path, "texture", "flames")
        if not self.files or not self.folder or \
                os.path.normcase(os.path.abspath(self.folder)) != \
                os.path.normcase(os.path.abspath(own)):
            return "colour not changed (no flame textures loaded for this car)"
        backup = os.path.join(os.path.dirname(self.folder), FLAMES_BACKUP)
        if not os.path.isdir(backup):
            shutil.copytree(self.folder, backup)
        params = self._params()
        for name, arr, levels, fmt in self.files:
            ed = edit_flame_pixels(arr, *params)
            write_dxt_dds(Image.fromarray(ed, "RGBA"), os.path.join(self.folder, name),
                          fmt, max_levels=levels)
        value = write_csp_flame_colour(car_path, params)
        self.lbl_info.configure(text=f"colour written: {len(self.files)} flame texture(s), "
                                     f"in-game COLOR_MULT {value}")
        return f"{len(self.files)} flame texture(s) and in-game colour ({value}) written"

    def restore(self):
        backup = os.path.join(os.path.dirname(self.folder or ""), FLAMES_BACKUP)
        if not self.folder or not os.path.isdir(backup):
            messagebox.showinfo("Flames", "No saved originals to restore.", parent=self)
            return
        n = 0
        for name in os.listdir(backup):
            if os.path.isfile(os.path.join(backup, name)):
                shutil.copyfile(os.path.join(backup, name), os.path.join(self.folder, name))
                n += 1
        self.reset()
        self.lbl_info.configure(text=f"restored {n} original file(s)")
        DEBUG.log(f"flames: restored {n} originals", "status")


class TyrePanel(ttk.Frame):
    """TYRES & GRIP tab: scale tyres.ini grip (forward DX* / sideways DY*) of
    the car picked on the paint side, front and rear separately."""

    def __init__(self, master, on_build=None, body_ready=None):
        super().__init__(master, padding=14)
        self.on_build = on_build
        self.body_ready = body_ready
        self.v_body = tk.BooleanVar(value=True)
        self.car = None
        self.mod = None
        self.v = {k: tk.DoubleVar(value=1.0)
                  for k in ("front_x", "front_y", "rear_x", "rear_y")}
        self.v_link = tk.BooleanVar(value=False)
        self._linking = False

        self.lbl_car = ttk.Label(self, text="no car selected", style="Title.TLabel")
        self.lbl_car.pack(anchor="w")
        ttk.Label(self, foreground=FG_DIM, justify="left", text=(
            "Multipliers on the car's tyres.ini grip. 1.00 = original. Forward = DX "
            "(accel / braking), sideways = DY (cornering / drift).\n"
            "Always scales from the original file, so applying twice never stacks. "
            "Packed cars (data.acd) are unpacked first.")).pack(anchor="w", pady=(2, 10))

        box = ttk.Frame(self)
        box.pack(fill="x")
        box.columnconfigure(1, weight=1)
        rows = (("Front forward grip", "front_x"), ("Front sideways grip", "front_y"),
                ("Rear forward grip", "rear_x"), ("Rear sideways grip", "rear_y"))
        for i, (label, key) in enumerate(rows):
            slider_row(box, label, self.v[key], 0.3, 2.0, i, fmt="x{:.2f}",
                       command=lambda k=key: self._moved(k))
        ttk.Checkbutton(box, variable=self.v_link, text="move all four together").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Separator(box).grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)
        self.vp = {"power": tk.DoubleVar(value=1.0), "speed": tk.DoubleVar(value=1.0)}
        slider_row(box, "Engine power", self.vp["power"], 0.5, 3.0, 6, fmt="x{:.2f}",
                   command=self._power_moved)
        slider_row(box, "Top speed (gearing)", self.vp["speed"], 0.6, 1.8, 7,
                   fmt="x{:.2f}", command=self._power_moved)
        self.lbl_power = ttk.Label(box, text="", foreground=FG_DIM)
        self.lbl_power.grid(row=8, column=0, columnspan=3, sticky="w", pady=(2, 0))

        pre = ttk.Frame(self)
        pre.pack(fill="x", pady=(10, 0))
        ttk.Label(pre, text="Premade grip:").pack(side="left", padx=(0, 8))
        for text, key in (("DRIFT + DRAG  (recommended)", "both"),
                          ("Drift only", "drift"), ("Drag only", "drag")):
            tk.Button(pre, text="  " + text + "  ", command=lambda k=key: self.set_preset(k),
                      bg="#16a34a" if key == "both" else BG3,
                      fg="#ffffff" if key == "both" else FG,
                      activebackground="#22c55e" if key == "both" else BG3,
                      font=("Segoe UI Semibold", 10), relief="flat", padx=8, pady=3,
                      cursor="hand2").pack(side="left", padx=(0, 6))

        btns = ttk.Frame(self)
        btns.pack(fill="x", pady=10)
        ttk.Button(btns, text="Apply to car", style="Accent.TButton",
                   command=self.apply).pack(side="left")
        ttk.Button(btns, text="Reset sliders", command=self.reset).pack(side="left", padx=6)
        ttk.Button(btns, text="Restore original tyres.ini",
                   command=self.restore).pack(side="left")

        self.chk_body = ttk.Checkbutton(
            self, variable=self.v_body,
            text="include Widebody & Body Kit (current Widebody tab settings)")
        self.chk_body.pack(anchor="w", pady=(0, 4))
        # Exhaust-flame fix: on by default and never disabled, so it stays
        # usable when the Widebody options above are greyed out.
        self.v_flames = tk.BooleanVar(value=True)
        self.chk_flames = ttk.Checkbutton(
            self, variable=self.v_flames,
            text="Exhaust flames fix (rear exhaust flames + ext_config) - always available")
        self.chk_flames.pack(anchor="w", pady=(0, 4))
        self.v_ultra = tk.BooleanVar(value=False)
        self.v_rand = tk.BooleanVar(value=False)
        self.chk_ultra = ttk.Checkbutton(
            self, variable=self.v_ultra,
            text="ULTRA WIDE body kit (applies the Ultra Wide preset on the Widebody tab)")
        self.chk_ultra.pack(anchor="w", pady=(0, 4))
        ttk.Checkbutton(
            self, variable=self.v_rand,
            text="RANDOM livery: new random patterns + colours baked into fresh DDS "
                 "skin (needs a texture open on the Paint tab)").pack(anchor="w", pady=(0, 4))
        self.bind("<Map>", lambda e: self._body_state())

        self.tree = ttk.Treeview(self, columns=("sec", "name", "dx", "dy"),
                                 show="headings", height=9)
        for c, t, w in (("sec", "section", 90), ("name", "compound", 160),
                        ("dx", "DX0 / DX1 (original -> new)", 260),
                        ("dy", "DY0 / DY1 (original -> new)", 260)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.lbl_status = ttk.Label(self, text="", foreground=FG_DIM)
        self.lbl_status.pack(anchor="w", pady=(6, 0))

    def _load_mod(self):
        if self.mod is None:
            here = os.path.dirname(os.path.abspath(__file__))
            if here not in sys.path:
                sys.path.append(here)
            import apply_drift_mod
            self.mod = apply_drift_mod
        return self.mod

    def _status(self, text, color=FG_DIM):
        self.lbl_status.configure(text=text, foreground=color)

    def _moved(self, key):
        if self.v_link.get() and not self._linking:
            self._linking = True
            val = self.v[key].get()
            for k, var in self.v.items():
                if k != key:
                    var.set(val)
            self._linking = False
        self.refresh_table()

    # (front_x, front_y, rear_x, rear_y) multipliers.
    GRIP_PRESETS = {
        # front stays stock; rear sideways grip a little lower and rear forward
        # grip not boosted, so the rear steps out as soon as throttle goes on
        "both":  (1.00, 1.00, 1.00, 0.85),
        "drift": (1.00, 1.00, 0.95, 0.80),
        "drag":  (1.00, 1.00, 1.90, 1.30),
    }

    def set_preset(self, name):
        for key, val in zip(("front_x", "front_y", "rear_x", "rear_y"),
                            self.GRIP_PRESETS[name]):
            self.v[key].set(val)
        self.lbl_status.configure(text=f"premade grip '{name}' set - press Apply to car "
                                       "(or use a GENERATE button)")

    def reset(self):
        for var in list(self.v.values()) + list(self.vp.values()):
            var.set(1.0)

    def _power_moved(self):
        if self.car is None:
            return
        try:
            text = self._load_mod().power_info(
                self.car.path, self.vp["power"].get(), self.vp["speed"].get())
        except Exception:
            text = ""
        self.lbl_power.configure(text=text or "(packed car: values show after Apply)")

    def _power_args(self):
        p, s = self.vp["power"].get(), self.vp["speed"].get()
        return (p, s) if abs(p - 1) > 1e-6 or abs(s - 1) > 1e-6 else None

    def set_car(self, car):
        self.car = car
        self.lbl_car.configure(text=f"Tyres: {car_display_name(car)}  ({car.folder})")
        self._status("")
        self.refresh_table()
        self._power_moved()

    def refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        if self.car is None:
            return
        try:
            mod = self._load_mod()
            car_dir = self.car.path
            if not os.path.isfile(mod.grip_source(car_dir)):
                if os.path.isfile(os.path.join(car_dir, "data.acd")):
                    self._status("packed car: tyres will be unpacked on Apply")
                    return
                raise RuntimeError("no tyres.ini found")
            comps = mod.list_compounds(car_dir)
        except Exception as exc:
            self._status(f"cannot read tyres: {exc}", ERR_C)
            return
        f = {k: self.v[k].get() for k in self.v}
        for sec, name, vals in comps:
            sx, sy = (f["front_x"], f["front_y"]) if sec.startswith("FRONT") \
                else (f["rear_x"], f["rear_y"])

            def pair(a, b, s):
                if vals.get(a) is None or vals.get(b) is None:
                    return "-"
                return (f"{vals[a]:.3f} / {vals[b]:.3f}  ->  "
                        f"{vals[a] * s:.3f} / {vals[b] * s:.3f}")
            self.tree.insert("", "end", values=(sec, name, pair("DX0", "DX1", sx),
                                                pair("DY0", "DY1", sy)))

    def _body_ready(self):
        try:
            return bool(self.car is not None and self.body_ready
                        and self.body_ready(self.car.path))
        except Exception:
            return False

    def _ultra_ready(self):
        try:
            return bool(self.car is not None and self.body_ready
                        and self.body_ready(self.car.path, False))
        except Exception:
            return False

    def _body_state(self):
        self.chk_ultra.state(["!disabled"] if self._ultra_ready() else ["disabled"])
        ready = self._body_ready()
        self.chk_body.state(["!disabled"] if ready else ["disabled"])
        if not ready:
            self.chk_body.configure(
                text="include Widebody & Body Kit (open this car's model and change "
                     "settings on the Widebody tab first)")
        else:
            self.chk_body.configure(
                text="include Widebody & Body Kit (current Widebody tab settings)")

    def build(self):
        """One click: copy the car, apply drift package + gearing + grip."""
        if self.car is None or self.on_build is None:
            return
        grip = tuple(self.v[k].get() for k in ("front_x", "front_y", "rear_x", "rear_y"))
        ultra = self.v_ultra.get() and self._ultra_ready()
        use_body = ultra or (self._body_ready() and self.v_body.get())
        rand = self.v_rand.get()
        power = self._power_args()
        if not messagebox.askyesno(
                "Build new drift car",
                f"Create a new copy of {car_display_name(self.car)} with:\n"
                "  - steering / diff / rear ARB drift package\n"
                "  - reference gearing\n"
                + ("  - ULTRA WIDE body kit (replaces current Widebody settings)\n" if ultra
                   else "  - Widebody & Body Kit model edits\n" if use_body else "")
                + ("  - random livery patterns baked to a new DDS skin\n" if rand else "")
                + ("  - exhaust flames fix\n" if self.v_flames.get() else "") +
                f"  - tyre grip  front x{grip[0]:.2f}/x{grip[1]:.2f}, rear x{grip[2]:.2f}/x{grip[3]:.2f}\n"
                + (f"  - engine power x{power[0]:.2f}, top speed x{power[1]:.2f}\n"
                   if power else "") +
                "  - your unsaved paint edits\n\nThe original car is not touched.",
                parent=self):
            return
        self.on_build(grip, use_body, power, ultra, rand, self.v_flames.get())

    def apply(self):
        if self.car is None:
            return
        lines = []
        try:
            mod = self._load_mod()
            mod.apply_tyre_grip(self.car.path, *(self.v[k].get() for k in
                                ("front_x", "front_y", "rear_x", "rear_y")),
                                log=lines.append)
            power = self._power_args()
            if power or any(f.name.endswith(".before-power") for f in
                            os.scandir(os.path.join(self.car.path, "data"))):
                mod.apply_power(self.car.path, *(power or (1.0, 1.0)), log=lines.append)
        except Exception as exc:
            traceback.print_exc()
            messagebox.showerror("Tyres", str(exc), parent=self)
            self._status(f"failed: {exc}", ERR_C)
            return
        self._status("applied - " + "; ".join(lines[-1:]), OK_C)
        self.refresh_table()
        messagebox.showinfo("Tyres", "\n".join(lines), parent=self)

    def restore(self):
        if self.car is None:
            return
        lines = []
        try:
            mod = self._load_mod()
            ok = mod.restore_tyre_grip(self.car.path, log=lines.append)
            ok = mod.restore_power(self.car.path, log=lines.append) or ok
        except Exception as exc:
            messagebox.showerror("Tyres", str(exc), parent=self)
            return
        self.reset()
        self._status(lines[-1] if lines else "", OK_C if ok else WARN_C)
        self.refresh_table()


def ask_ac_root(explicit: str | None = None) -> str | None:
    """The assettocorsa folder: found on its own, or picked by the user."""
    root_dir = find_ac_root(explicit)
    if root_dir is not None:
        return root_dir
    tmp = tk.Tk()
    tmp.withdraw()
    messagebox.showwarning(
        APP_NAME,
        "Could not find the Assetto Corsa folder automatically.\n\n"
        "Pick the 'assettocorsa' folder (the one containing 'content').")
    chosen = filedialog.askdirectory(title="Select the assettocorsa folder")
    tmp.destroy()
    if not chosen or not os.path.isdir(os.path.join(chosen, "content", "cars")):
        print("No valid AC folder selected.", file=sys.stderr)
        return None
    return os.path.abspath(chosen)


def run_standalone(root_dir: str) -> int:
    """The skin studio in a window of its own."""
    win = tk.Tk()
    setup_main_window(win, f"{APP_NAME} {APP_VERSION}")
    app = SkinStudio(win, root_dir)
    app.pack(fill="both", expand=True)
    win.protocol("WM_DELETE_WINDOW", app.on_close)
    win.mainloop()
    return 0


def run_combined(root: str | None = None, tab: str = "paint",
                 model: str = "") -> int:
    """AC Car Studio: the skin studio and the Widebody Lab in one window."""
    root_dir = ask_ac_root(root)
    if root_dir is None:
        return 1
    body_module, problem = load_widebody()
    app = CarStudio(root_dir, tab=tab, model=model, body_module=body_module,
                    body_problem=problem)
    app.mainloop()
    return 0


def main():
    ap = argparse.ArgumentParser(
        description=f"{SUITE_NAME}: {APP_NAME} and the Widebody Lab in one "
                    "window")
    ap.add_argument("--root", help="path to the assettocorsa folder")
    ap.add_argument("--tab", choices=("paint", "body"), default="",
                    help="the side to open on: paint, or body (Widebody Lab)")
    ap.add_argument("--standalone", action="store_true",
                    help="open the skin studio on its own, with no Widebody "
                         "tab")
    ap.add_argument("model", nargs="?", default="",
                    help="a .kn5 or .obj to open on the Widebody side")
    ap.add_argument("--debug", action="store_true",
                    help="open the debug window at start (F12 opens it any time)")
    ap.add_argument("--all-cars", action="store_true",
                    help="generate a skin + duplicate EVERY car with it (ILLEGAL.bat)")
    args = ap.parse_args()
    DEBUG.install()
    if args.all_cars:
        global BATCH_ALL
        BATCH_ALL = True
        # no blocking dialogs in a batch run: log them and answer "yes"
        def _log_box(kind, answer=None):
            def f(title=None, message=None, *a, **k):
                DEBUG.log(f"[dialog:{kind}] {title}: {message}",
                          "err" if kind == "error" else "warn")
                return answer
            return f
        messagebox.showinfo = _log_box("info")
        messagebox.showwarning = _log_box("warning")
        messagebox.showerror = _log_box("error")
        messagebox.askyesno = _log_box("question", True)
        messagebox.askokcancel = _log_box("question", True)

    if args.standalone:
        root_dir = ask_ac_root(args.root)
        return 1 if root_dir is None else run_standalone(root_dir)
    tab = args.tab or ("body" if args.model else "paint")
    return run_combined(args.root, tab=tab, model=args.model)


if __name__ == "__main__":
    sys.exit(main())
