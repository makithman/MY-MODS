"""
Flame editor core for AC Car Studio.

Reads, edits, generates and writes a car's data\\flames.ini.  Nothing in here
needs tkinter, so the FLAMES tab and the tests share one implementation.

Units are the car's own: +X is the car's left, +Y is up, -Z is the rear.  That
is the convention the drift mod and the Widebody 3D view (flame_triangles in
widebody_lab_obj.py) already use.

Writing keeps the file's layout: every line before the first [FLAME_n] section
(the [HEADER] and its comments) and every other section after the flames comes
back exactly as it was read.  Flame sections are rewritten and numbered
FLAME_0 .. FLAME_n-1 in list order.
"""
from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]")
FLAME_NAME = re.compile(r"FLAME_\d+")
KNOWN_KEYS = ("POSITION", "DIRECTION", "VSIZE_START", "VSIZE_END", "LSIZE")

# What the 3D view assumes for a missing key (widebody_lab_obj._read_flames_ini).
DEFAULT_POS = (0.0, 0.3, -2.5)
DEFAULT_DIR = (0.0, 0.1, -1.0)
DEFAULT_W0, DEFAULT_W1, DEFAULT_LEN = 0.15, 0.05, 0.3
# The 3D view draws a flame LSIZE * LENGTH_FACTOR long (flame_triangles).
LENGTH_FACTOR = 2.5
DEFAULT_HEADER = ["[HEADER]", "VERSION=2", "EDIT_MODE=0", "INTENSITY=90"]
MAX_COPIES = 24


@dataclass
class Flame:
    x: float = DEFAULT_POS[0]
    y: float = DEFAULT_POS[1]
    z: float = DEFAULT_POS[2]
    dx: float = DEFAULT_DIR[0]
    dy: float = DEFAULT_DIR[1]
    dz: float = DEFAULT_DIR[2]
    w0: float = DEFAULT_W0        # VSIZE_START: width where the flame leaves the exhaust
    w1: float = DEFAULT_W1        # VSIZE_END: width at the tip
    length: float = DEFAULT_LEN   # LSIZE
    extra: dict = field(default_factory=dict)   # IS_LEFT, GROUP, ... kept as written
    text: dict = field(default_factory=dict)    # the file's own text of the known keys

    def copy(self) -> "Flame":
        return replace(self, extra=dict(self.extra), text=dict(self.text))

    def unit_dir(self) -> tuple:
        n = math.sqrt(self.dx * self.dx + self.dy * self.dy + self.dz * self.dz)
        if n < 1e-9:
            return (0.0, 0.0, -1.0)
        return (self.dx / n, self.dy / n, self.dz / n)

    def tip(self) -> tuple:
        """Where the flame ends, in car units, as the 3D view draws it."""
        d = self.unit_dir()
        k = self.length * LENGTH_FACTOR
        return (self.x + d[0] * k, self.y + d[1] * k, self.z + d[2] * k)


@dataclass
class FlamesFile:
    header: list                 # lines before the first flame, kept as written
    flames: list                 # [Flame], in file order
    tail: list = field(default_factory=list)   # other sections after the flames
    bom: bool = False
    nl: str = "\r\n"


# ----------------------------------------------------------------- reading ----
def _floats(text: str, n: int):
    try:
        v = [float(s) for s in text.split(",")]
    except ValueError:
        return None
    return tuple(v[:n]) if len(v) >= n else None


def _flame_from_lines(lines) -> Flame:
    keys = {}
    for raw in lines:
        st = raw.split(";")[0].split("//")[0].strip()
        if "=" not in st:
            continue
        k, v = (s.strip() for s in st.split("=", 1))
        keys[k.upper()] = v

    def num(key, default):
        try:
            return float(keys[key])
        except (KeyError, ValueError):
            return default

    pos = _floats(keys.get("POSITION", ""), 3) or DEFAULT_POS
    dirn = _floats(keys.get("DIRECTION", ""), 3) or DEFAULT_DIR
    return Flame(pos[0], pos[1], pos[2], dirn[0], dirn[1], dirn[2],
                 num("VSIZE_START", DEFAULT_W0), num("VSIZE_END", DEFAULT_W1),
                 num("LSIZE", DEFAULT_LEN),
                 {k: v for k, v in keys.items() if k not in KNOWN_KEYS},
                 {k: keys[k] for k in KNOWN_KEYS if k in keys})


def read(path) -> FlamesFile:
    return parse(Path(path).read_bytes())


def parse(raw: bytes) -> FlamesFile:
    """A flames.ini from its bytes (read(path) is this on a file)."""
    bom = raw.startswith(b"\xef\xbb\xbf")
    if bom:
        raw = raw[3:]
    nl = "\r\n" if b"\r\n" in raw else "\n"
    # split into blocks: (section name or None, its lines; the header line comes first)
    blocks, name, cur = [], None, []
    for line in raw.decode("latin-1").splitlines():
        m = SECTION_RE.match(line)
        if m:
            blocks.append((name, cur))
            name, cur = m.group(1).strip().upper(), [line]
        else:
            cur.append(line)
    blocks.append((name, cur))

    header, tail, flames, seen = [], [], [], False
    for name, lines in blocks:
        if name is not None and FLAME_NAME.fullmatch(name):
            seen = True
            flames.append(_flame_from_lines(lines[1:]))
        elif seen:
            tail += lines
        else:
            header += lines
    return FlamesFile(header=header, flames=flames, tail=tail, bom=bom, nl=nl)


# ----------------------------------------------------------------- writing ----
def _num(x: float, places: int = 4) -> str:
    s = f"{x:.{places}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _kept(f: Flame, key: str, now: tuple, fresh: str) -> str:
    """The file's own text for `key` while its value is unchanged, so untouched
    flames are written back byte for byte; `fresh` once the value was edited."""
    old = f.text.get(key)
    if old is not None:
        try:
            if tuple(float(s) for s in old.split(",")) == now:
                return old
        except ValueError:
            pass
    return fresh


def serialise(ff: FlamesFile, places: int = 4) -> bytes:
    """`places` is the decimals for the sizes.  Positions and directions are
    always written to 4 decimals, so the game file and a sizes-copy agree on them."""
    out = list(ff.header)
    while out and not out[-1].strip():
        out.pop()
    if out:
        out.append("")
    for i, f in enumerate(ff.flames):
        pos = (f.x, f.y, f.z)
        dirn = (f.dx, f.dy, f.dz)
        out += [f"[FLAME_{i}]",
                "POSITION=" + _kept(f, "POSITION", pos, ",".join(_num(v) for v in pos)),
                "DIRECTION=" + _kept(f, "DIRECTION", dirn, ",".join(_num(v) for v in dirn)),
                "VSIZE_START=" + _kept(f, "VSIZE_START", (f.w0,), _num(f.w0, places)),
                "VSIZE_END=" + _kept(f, "VSIZE_END", (f.w1,), _num(f.w1, places)),
                "LSIZE=" + _kept(f, "LSIZE", (f.length,), _num(f.length, places))]
        out += [f"{k}={v}" for k, v in f.extra.items()]
        out.append("")
    out += ff.tail
    while out and not out[-1].strip():
        out.pop()
    text = ff.nl.join(out) + ff.nl
    return (b"\xef\xbb\xbf" if ff.bom else b"") + text.encode("latin-1")


def write(path, ff: FlamesFile, places: int = 4) -> None:
    Path(path).write_bytes(serialise(ff, places))


# ------------------------------------------------------------ size scaling ----
def scaled(flames, length_mult: float = 1.0, width_mult: float = 1.0) -> list:
    """Copies of the flames with LSIZE x length_mult and VSIZE x width_mult."""
    out = []
    for f in flames:
        g = f.copy()
        g.length = f.length * length_mult
        g.w0 = f.w0 * width_mult
        g.w1 = f.w1 * width_mult
        out.append(g)
    return out


# --------------------------------------------------------------- generators ----
def mirrored(f: Flame) -> Flame:
    """The same flame on the other side of the car."""
    g = f.copy()
    g.x = -f.x
    g.dx = -f.dx
    side = g.extra.get("IS_LEFT")
    if side in ("0", "1"):
        g.extra["IS_LEFT"] = "0" if side == "1" else "1"
    return g


def _vary(g: Flame, amount: float, rng: random.Random) -> Flame:
    """Random length and width change of up to +/- amount (0.2 = 20%)."""
    if amount > 0:
        g.length = round(g.length * (1.0 + rng.uniform(-amount, amount)), 4)
        k = 1.0 + rng.uniform(-amount, amount)
        g.w0 = round(g.w0 * k, 4)
        g.w1 = round(g.w1 * k, 4)
    return g


def row(f: Flame, count: int, spacing: float, axis: str, variation: float = 0.0,
        rng: random.Random | None = None) -> list:
    """`count` new copies of f, one every `spacing` metres along `axis`
    ('x', 'y' or 'z'), starting next to f.  A negative spacing runs the other way."""
    rng = rng or random.Random()
    out = []
    for i in range(1, max(0, min(count, MAX_COPIES)) + 1):
        g = f.copy()
        setattr(g, axis, round(getattr(f, axis) + i * spacing, 4))
        out.append(_vary(g, variation, rng))
    return out


def fan(f: Flame, count: int, spread_deg: float, variation: float = 0.0,
        rng: random.Random | None = None) -> list:
    """`count` new copies of f from the same spot, their directions fanned out
    across `spread_deg`, turned about the car's up axis."""
    rng = rng or random.Random()
    count = max(0, min(count, MAX_COPIES))
    if count == 1:
        angles = [0.0]
    else:
        angles = [-spread_deg / 2.0 + i * spread_deg / (count - 1) for i in range(count)]
    out = []
    for a in angles[:count]:
        g = f.copy()
        r = math.radians(a)
        c, s = math.cos(r), math.sin(r)
        g.dx = round(f.dx * c + f.dz * s, 4)
        g.dz = round(-f.dx * s + f.dz * c, 4)
        out.append(_vary(g, variation, rng))
    return out
