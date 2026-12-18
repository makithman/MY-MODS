#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Widebody Lab OBJ (144 Hz GPU Edition)
=====================================

Loads one ``.obj`` car body - or an Assetto Corsa ``.kn5`` straight from the
game's content/cars folder - and lets you flare front/rear arches
independently, roll arch lips, pull doors in, drop side skirts, extend front
splitters, tuck rear diffusers, chop the roof, camber/track wheels, and paint
panels at 144 Hz on the GPU.

A ``.kn5`` is edited in place through kn5_format.py (keep it next to this
file): only the vertices the edit moves are rewritten, and the textures,
shaders, materials and node tree go back out exactly as they came in.

The window is the Widebody tab of AC Car Studio, shared with the skin studio
(ac_skin_studio.py) when that file sits next to this one: the car picked on
its Paint & Livery tab is the car opened here.  --standalone opens the lab in
a window of its own.

    python widebody_lab_obj.py                          # window
    python widebody_lab_obj.py car_BODY.obj              # window, file loaded
    python widebody_lab_obj.py --standalone              # the lab on its own
    python widebody_lab_obj.py car_BODY.obj --preset drift --export out.obj
    python widebody_lab_obj.py ks_car.kn5 --preset widebody --auto-fenders --export ks_car_wide.kn5
"""

from __future__ import annotations

import argparse
import math
import os
import queue
import re
import shutil
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field, replace

try:
    import numpy as np
except Exception:
    np = None

try:
    from PIL import Image as _Image, ImageDraw as _ImageDraw, ImageTk as _ImageTk
except Exception:
    _Image = _ImageDraw = _ImageTk = None

try:
    import moderngl as _mgl
    from pyopengltk import OpenGLFrame as _OpenGLFrame
except Exception:
    _mgl = None
    _OpenGLFrame = None

# kn5_format.py lives next to this file (it is the Blender add-on's format
# module, and needs no Blender itself).
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.append(_HERE)
try:
    import kn5_format as _kn5
    _KN5_PROBLEM = ""
except Exception as _exc:
    _kn5 = None
    _KN5_PROBLEM = str(_exc)


APP_NAME = "Widebody Lab OBJ"
APP_VER = "1.2 GPU"

BG = "#14161a"
BG2 = "#1c1f26"
BG3 = "#262a34"
FG = "#edf0f5"
FG_DIM = "#8c94a3"
ACCENT = "#3b9eff"
OK_C = "#47c978"
WARN_C = "#f0a83a"
ERR_C = "#f05c4d"
GEAR_C = "#c58bd9"


# --------------------------------------------------------------------------
# telling wheels from bodywork
# --------------------------------------------------------------------------

_WHEEL_WORDS = ("wheel", "tyre", "tire", "gomma", "battistrada", "cerchi",
                "pneu", "reifen")
_BRAKE_WORDS = ("brake", "caliper", "calliper", "pinza", "freni", "freno")
_SUSP_WORDS = ("susp", "spring", "damper", "shock", "knuckle", "upright",
               "wishbone", "driveshaft", "halfshaft", "axle")
_WHEEL_PREFIX = ("rim", "hub", "cerchio", "cerchione")
_BRAKE_PREFIX = ("disc", "disk", "rotor")
_SUSP_PREFIX = ("arb", "arm", "strut", "swaybar")
_BODY_WORDS = ("arch", "well", "house", "flare", "fender", "guard", "liner",
               "cover", "arco", "parafango", "light", "lamp", "led", "glass",
               "vetro", "window", "mirror", "specchio", "door", "bumper",
               "skirt", "spoiler", "wing", "hood", "bonnet", "trunk", "boot",
               "seat", "dash", "steer", "pedal", "handbrake", "lever", "body",
               "panel", "plate", "badge", "logo", "decal", "livrea", "carbon",
               "interior", "cockpit", "carpet", "trim", "chassis", "fuel",
               "exhaust", "engine", "roll", "cage", "bar", "belt", "driver")
_BODY_EXACT = ("int", "ext", "lod")
_CORNERS = frozenset(("lf", "rf", "lr", "rr", "fl", "fr", "rl",
                      "lb", "rb", "bl", "br"))
_FRONT_CORNERS = frozenset(("lf", "rf", "fl", "fr"))

_TOKEN_SPLIT = re.compile(r"[^A-Za-z0-9]+")
_CAMEL_SPLIT = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def name_words(name: str) -> list:
    words = []
    for chunk in _TOKEN_SPLIT.split(name or ""):
        if chunk:
            words.extend(part.lower() for part in _CAMEL_SPLIT.split(chunk)
                         if part)
    return words


def corner_of(words) -> str:
    for word in words:
        bare = word.rstrip("0123456789")
        if word in _CORNERS:
            return word
        if bare in _CORNERS:
            return bare
    return ""


def part_corner(part) -> str:
    names = part.node.split("/")[1:] if part.node else []
    names += [part.group, part.object_name, part.name]
    for name in names:
        corner = corner_of(name_words(name))
        if corner:
            return corner
    return ""


def _word_hit(words, inside=(), prefixes=()) -> bool:
    for word in words:
        if any(needle in word for needle in inside):
            return True
        if any(word.startswith(prefix) for prefix in prefixes):
            return True
    return False


_MAT_WHEEL = ("tyre", "tire", "battistrada", "pneu", "reifen", "tread")
_MAT_WHEEL_PREFIX = ("rim", "cerchi", "cerchio", "gomma")
_MAT_BRAKE = ("caliper", "calliper", "pinza", "freni", "freno")
_MAT_BRAKE_PREFIX = ("disc", "disk", "rotor")

_GROUP_RANK = {"wheel": 0, "brake": 1, "susp": 2}
GUARDED_KINDS = ("wheel", "brake")


def material_group(material: str) -> str:
    words = name_words(material or "")
    if not words:
        return ""
    if _word_hit(words, _BODY_WORDS) or any(w in _BODY_EXACT for w in words):
        return ""
    if _word_hit(words, _MAT_WHEEL, _MAT_WHEEL_PREFIX):
        return "wheel"
    if _word_hit(words, _MAT_BRAKE, _MAT_BRAKE_PREFIX):
        return "brake"
    return ""


def part_group(*names) -> str:
    best = ""
    rank = _GROUP_RANK
    for name in names:
        words = name_words(name or "")
        if not words:
            continue
        if _word_hit(words, _BODY_WORDS) or any(w in _BODY_EXACT for w in words):
            continue
        if not corner_of(words):
            continue
        if _word_hit(words, _WHEEL_WORDS, _WHEEL_PREFIX):
            group = "wheel"
        elif _word_hit(words, _BRAKE_WORDS, _BRAKE_PREFIX):
            group = "brake"
        elif _word_hit(words, _SUSP_WORDS, _SUSP_PREFIX):
            group = "susp"
        else:
            continue
        if best == "" or rank[group] < rank[best]:
            best = group
    return best


ARCH_TOKENS = ("arch", "flare", "overfender", "over_fender", "blister",
               "haunch", "widebody", "wide_body", "fender_ext", "guard")
FENDER_TOKENS = ("fender", "quarter", "qtr", "wing_f", "wing_r", "parafango",
                 "aile")
BODY_TOKENS = ("body", "shell", "paint", "exterior", "ext_", "panel",
               "carrozzeria", "skin", "livrea")
BUMPER_TOKENS = ("bumper", "paraurti", "valance", "front_end", "rear_end")
SKIRT_TOKENS = ("skirt", "sill", "rocker", "minigonne")
DOOR_TOKENS = ("door", "porta", "portiera")
SKIP_TOKENS = ("glass", "window", "windscreen", "windshield", "vetro",
               "light", "lamp", "lens", "interior", "cockpit", "seat", "dash",
               "driver", "wheel", "tyre", "tire", "rim", "brake", "disc",
               "caliper", "suspension", "damper", "engine", "exhaust",
               "shadow", "collider", "damage")
WHEEL_TOKENS = ("wheel", "tyre", "tire", "rim", "brake", "disc", "caliper",
                "hub")
MIRROR_SUBS = (("_l", "_r"), ("_r", "_l"), ("lf", "rf"), ("rf", "lf"),
               ("lr", "rr"), ("rr", "lr"), ("left", "right"),
               ("right", "left"), (".l", ".r"), (".r", ".l"))


def has_token(text: str, tokens) -> bool:
    low = (text or "").lower()
    return any(token in low for token in tokens)


_INSIDE_EXACT = ("int", "inner", "cockpit", "interior")


def is_skirt(part) -> bool:
    """A side skirt / sill / rocker part: the fender flares leave it alone."""
    return any(has_token(text, SKIRT_TOKENS)
               for text in (part.name, part.group, part.material,
                            part.object_name))


def not_body(part) -> bool:
    text = "%s %s %s" % (part.name, part.material, part.group)
    if has_token(text, ARCH_TOKENS):
        return False
    if has_token(text, SKIP_TOKENS):
        return True
    words = name_words(text)
    return any(word in _INSIDE_EXACT for word in words)


# --------------------------------------------------------------------------
# the curve
# --------------------------------------------------------------------------

def smooth5(t):
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


# --------------------------------------------------------------------------
# .obj in, .obj out
# --------------------------------------------------------------------------

@dataclass
class ObjPart:
    name: str
    group: str = ""
    object_name: str = ""
    material: str = ""
    node: str = ""
    tri_v: "np.ndarray" = None
    tri_t: "np.ndarray" = None
    tri_n: "np.ndarray" = None
    polys: list = field(default_factory=list)
    kind: str = ""
    selected: bool = True
    locked: bool = False      # CSP-protected .kn5 mesh: edits will not show

    @property
    def triangles(self) -> int:
        count = 0 if self.tri_v is None else len(self.tri_v)
        return count + sum(max(0, len(p) - 2) for p in self.polys)

    def vertex_indices(self):
        chunks = []
        if self.tri_v is not None and len(self.tri_v):
            chunks.append(self.tri_v.reshape(-1))
        for poly in self.polys:
            chunks.append(np.array([c[0] for c in poly], dtype=np.int32))
        if not chunks:
            return np.zeros(0, dtype=np.int32)
        return np.unique(np.concatenate(chunks))


class ObjError(Exception):
    pass


class ObjModel:
    def __init__(self, path: str):
        self.path = path
        self.pos = None
        self.uv = None
        self.nrm = None
        self.parts: list = []
        self.mtllib = ""
        self.materials: dict = {}
        self.mtl_path = ""
        self.header: list = []
        self.shared_vertices = 0

    @classmethod
    def load(cls, path: str, log=None) -> "ObjModel":
        if np is None:
            raise ObjError("numpy is needed to load a model. Install it with: "
                           "python -m pip install numpy")
        say = log or (lambda *_a, **_k: None)
        model = cls(path)
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        say("reading %s (%s)" % (os.path.basename(path),
                                 _size_text(len(text))))

        pos, uv, nrm = [], [], []
        parts: list = []
        tri_v, tri_t, tri_n, polys = [], [], [], []
        cur_group, cur_object, cur_material, cur_node = "", "", "", ""
        pending_node = ""
        started = False
        header = []
        face_warn = 0

        def flush():
            if not (tri_v or polys):
                return
            name = cur_group or cur_object or cur_material or "part"
            part = ObjPart(
                name=name, group=cur_group, object_name=cur_object,
                material=cur_material, node=cur_node,
                tri_v=np.array(tri_v, dtype=np.int32).reshape(-1, 3),
                tri_t=np.array(tri_t, dtype=np.int32).reshape(-1, 3),
                tri_n=np.array(tri_n, dtype=np.int32).reshape(-1, 3),
                polys=list(polys))
            part.kind = part_group(part.name, part.group, part.object_name,
                                   *part.node.split("/")) \
                or material_group(part.material)
            parts.append(part)
            del tri_v[:], tri_t[:], tri_n[:], polys[:]

        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            head, _, rest = line.partition(" ")
            if head == "v":
                bits = rest.split()
                pos.append((float(bits[0]), float(bits[1]), float(bits[2])))
            elif head == "vt":
                bits = rest.split()
                uv.append((float(bits[0]),
                           float(bits[1]) if len(bits) > 1 else 0.0))
            elif head == "vn":
                bits = rest.split()
                nrm.append((float(bits[0]), float(bits[1]), float(bits[2])))
            elif head == "f":
                corners = []
                for token in rest.split():
                    bits = token.split("/")
                    try:
                        vi = int(bits[0])
                    except ValueError:
                        continue
                    ti = int(bits[1]) if len(bits) > 1 and bits[1] else 0
                    ni = int(bits[2]) if len(bits) > 2 and bits[2] else 0
                    vi = vi - 1 if vi > 0 else len(pos) + vi
                    ti = (ti - 1 if ti > 0 else (len(uv) + ti if ti else -1))
                    ni = (ni - 1 if ni > 0 else (len(nrm) + ni if ni else -1))
                    corners.append((vi, ti, ni))
                if len(corners) == 3:
                    for c in corners:
                        tri_v.append(c[0])
                        tri_t.append(c[1])
                        tri_n.append(c[2])
                elif len(corners) > 3:
                    polys.append(corners)
                else:
                    face_warn += 1
            elif head in ("g", "o", "usemtl"):
                flush()
                if head == "g":
                    cur_group = rest.strip()
                elif head == "o":
                    cur_object = rest.strip()
                    cur_group = ""
                else:
                    cur_material = rest.strip()
                if pending_node:
                    cur_node, pending_node = pending_node, ""
                started = True
            elif head == "mtllib":
                model.mtllib = rest.strip()
            elif head in ("s", "usemap"):
                pass
            elif head == "#" or line.startswith("#"):
                low = line.lstrip("# ").lower()
                if low.startswith("node "):
                    pending_node = line.lstrip("# ")[5:].strip()
                elif not started and len(header) < 12:
                    header.append(line)

        flush()
        if face_warn:
            say("  %d face line(s) had fewer than three corners and were "
                "skipped" % face_warn, "warn")
        if not pos:
            raise ObjError("no vertices in %s" % os.path.basename(path))
        if not parts:
            raise ObjError("no faces in %s" % os.path.basename(path))

        model.pos = np.array(pos, dtype=np.float64)
        model.uv = np.array(uv, dtype=np.float64).reshape(-1, 2) if uv \
            else np.zeros((0, 2))
        model.nrm = np.array(nrm, dtype=np.float64).reshape(-1, 3) if nrm \
            else np.zeros((0, 3))
        model.parts = parts
        model.header = header

        owner = np.full(len(model.pos), -1, dtype=np.int32)
        shared = 0
        for index, part in enumerate(parts):
            idx = part.vertex_indices()
            if len(idx) == 0:
                continue
            taken = owner[idx]
            shared += int(np.count_nonzero((taken >= 0) & (taken != index)))
            owner[idx] = index
        model.shared_vertices = shared

        model.load_mtl(say)
        say("loaded %s - %s vertices, %s triangles, %d part%s, %d material%s"
            % (os.path.basename(path), "{:,}".format(len(model.pos)),
               "{:,}".format(model.triangle_count), len(parts),
               "" if len(parts) == 1 else "s", len(model.materials),
               "" if len(model.materials) == 1 else "s"), "ok")
        if shared:
            say("  %s vertices are shared between parts, so those parts shape "
                "together whichever of them is ticked" % "{:,}".format(shared),
                "dim")
        return model

    def load_mtl(self, say=None) -> None:
        say = say or (lambda *_a, **_k: None)
        if not self.mtllib:
            return
        path = os.path.join(os.path.dirname(self.path), self.mtllib)
        if not os.path.isfile(path):
            say("  %s not found next to the model, so materials are the "
                "names only" % self.mtllib, "dim")
            return
        self.mtl_path = path
        current = None
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                for raw in handle:
                    line = raw.rstrip("\n")
                    stripped = line.strip()
                    if stripped.lower().startswith("newmtl "):
                        current = stripped[7:].strip()
                        self.materials[current] = {"name": current,
                                                   "lines": [], "map_Kd": ""}
                    elif current is not None:
                        self.materials[current]["lines"].append(line)
                        if stripped.lower().startswith("map_kd "):
                            self.materials[current]["map_Kd"] = \
                                stripped[7:].strip()
        except OSError as exc:
            say("  could not read %s: %s" % (self.mtllib, exc), "warn")

    @property
    def triangle_count(self) -> int:
        return sum(part.triangles for part in self.parts)

    def bounds(self):
        return self.pos.min(axis=0), self.pos.max(axis=0)

    def selected_parts(self):
        return [part for part in self.parts if part.selected]

    def vertex_mask(self, parts) -> "np.ndarray":
        mask = np.zeros(len(self.pos), dtype=bool)
        for part in parts:
            idx = part.vertex_indices()
            if len(idx):
                mask[idx] = True
        return mask

    def save(self, path: str, pos, nrm, paint=None, log=None) -> dict:
        say = log or (lambda *_a, **_k: None)
        folder = os.path.dirname(os.path.abspath(path))
        if folder:
            os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(os.path.basename(path))[0]
        mtl_name = stem + ".mtl"

        has_uv = self.uv is not None and len(self.uv) > 0
        has_nrm = nrm is not None and len(nrm) > 0

        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# %s %s\n" % (APP_NAME, APP_VER))
            handle.write("# from %s\n" % os.path.basename(self.path))
            for line in self.header:
                if line.startswith("# %s" % APP_NAME):
                    continue
                handle.write("%s\n" % line)
            if self.materials or paint:
                handle.write("mtllib %s\n" % mtl_name)

            fmt = "v %.6f %.6f %.6f\n"
            write = handle.write
            for x, y, z in pos:
                write(fmt % (x, y, z))
            if has_uv:
                for u, v in self.uv:
                    write("vt %.6f %.6f\n" % (u, v))
            if has_nrm:
                for x, y, z in nrm:
                    write("vn %.6f %.6f %.6f\n" % (x, y, z))

            last_object = None
            last_material = None
            for part in self.parts:
                if part.object_name and part.object_name != last_object:
                    write("o %s\n" % part.object_name)
                    last_object = part.object_name
                if part.group:
                    write("g %s\n" % part.group)
                material = part.material
                if material and material != last_material:
                    write("usemtl %s\n" % material)
                    last_material = material
                write("s 1\n")
                self._write_faces(write, part, has_uv, has_nrm)

        written = {"obj": path}
        if self.materials or paint:
            mtl_full = os.path.join(folder, mtl_name)
            self._write_mtl(mtl_full, paint or {})
            written["mtl"] = mtl_full
        say("wrote %s" % path, "ok")
        return written

    @staticmethod
    def _write_faces(write, part, has_uv, has_nrm) -> None:
        tri_v, tri_t, tri_n = part.tri_v, part.tri_t, part.tri_n
        if tri_v is not None and len(tri_v):
            if has_uv and has_nrm:
                for (a, b, c), (ta, tb, tc), (na, nb, nc) in zip(tri_v, tri_t,
                                                                 tri_n):
                    write("f %d/%d/%d %d/%d/%d %d/%d/%d\n"
                          % (a + 1, ta + 1, na + 1, b + 1, tb + 1, nb + 1,
                             c + 1, tc + 1, nc + 1))
            elif has_nrm:
                for (a, b, c), (na, nb, nc) in zip(tri_v, tri_n):
                    write("f %d//%d %d//%d %d//%d\n"
                          % (a + 1, na + 1, b + 1, nb + 1, c + 1, nc + 1))
            elif has_uv:
                for (a, b, c), (ta, tb, tc) in zip(tri_v, tri_t):
                    write("f %d/%d %d/%d %d/%d\n"
                          % (a + 1, ta + 1, b + 1, tb + 1, c + 1, tc + 1))
            else:
                for a, b, c in tri_v:
                    write("f %d %d %d\n" % (a + 1, b + 1, c + 1))
        for poly in part.polys:
            bits = []
            for vi, ti, ni in poly:
                if has_uv and has_nrm and ti >= 0 and ni >= 0:
                    bits.append("%d/%d/%d" % (vi + 1, ti + 1, ni + 1))
                elif has_nrm and ni >= 0:
                    bits.append("%d//%d" % (vi + 1, ni + 1))
                elif has_uv and ti >= 0:
                    bits.append("%d/%d" % (vi + 1, ti + 1))
                else:
                    bits.append("%d" % (vi + 1))
            write("f %s\n" % " ".join(bits))

    def _write_mtl(self, path: str, paint: dict) -> None:
        names = list(self.materials.keys())
        for name in paint:
            if name not in names:
                names.append(name)
        source = os.path.dirname(os.path.abspath(self.path))
        target = os.path.dirname(os.path.abspath(path))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# %s %s - materials\n\n" % (APP_NAME, APP_VER))
            for name in names:
                handle.write("newmtl %s\n" % name)
                if name in paint:
                    for line in paint[name]:
                        handle.write("%s\n" % line)
                else:
                    for line in self.materials.get(name, {}).get("lines", []):
                        handle.write("%s\n" % _repoint(line, source, target))
                handle.write("\n")


_MAP_HEADS = ("map_", "bump", "refl", "disp", "decal")


def _repoint(line: str, source: str, target: str) -> str:
    if source == target:
        return line
    head, _, rest = line.strip().partition(" ")
    if not head.lower().startswith(_MAP_HEADS) or not rest.strip():
        return line
    bits = rest.split()
    name = bits[-1]
    if os.path.isabs(name) or name.startswith(("http:", "https:")):
        return line
    full = os.path.normpath(os.path.join(source, name))
    try:
        fixed = os.path.relpath(full, target)
    except ValueError:
        fixed = full
    bits[-1] = fixed.replace("\\", "/")
    return "%s %s" % (head, " ".join(bits))


def _size_text(count: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if count < 1024 or unit == "GB":
            return "%.1f %s" % (count, unit)
        count /= 1024.0
    return "%d B" % count


# --------------------------------------------------------------------------
# .kn5 in, .kn5 out: Assetto Corsa cars, edited in place via kn5_format.py
# --------------------------------------------------------------------------

def _clean_text(text: str) -> str:
    """KN5 names keep bytes that are not UTF-8 as surrogates so they write
    back exactly; the window cannot show those, so it gets a cleaned copy."""
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8", "surrogateescape").decode("utf-8",
                                                              "replace")


@dataclass
class Kn5Mesh:
    node: object          # the kn5_format.Node holding the mesh
    start: int            # where its vertices begin in Kn5Model.pos
    count: int
    world: "np.ndarray"   # 4x4, the mesh's space to car space


class Kn5Model(ObjModel):
    """An Assetto Corsa .kn5, opened directly.

    Every mesh node becomes a part.  Its vertices are taken into car space
    (through the transforms of the nodes above it) so the field works on the
    whole car at once; on export only the vertices that moved are taken back
    into their node's space and rewritten.  Everything else in the file -
    embedded textures, materials, shaders, the node tree, untouched meshes -
    is written back byte for byte."""

    normals_per_vertex = True

    def __init__(self, path: str):
        super().__init__(path)
        self.kn5 = None
        self.meshes: list = []
        self.skipped_skinned = 0
        self.encrypted = set()   # mesh names CSP keeps encrypted copies of

    @classmethod
    def load(cls, path: str, log=None) -> "Kn5Model":
        if np is None:
            raise ObjError("numpy is needed to load a model. Install it with: "
                           "python -m pip install numpy")
        if _kn5 is None:
            raise ObjError("kn5_format.py could not be loaded (%s). Keep it "
                           "in the same folder as widebody_lab_obj.py."
                           % _KN5_PROBLEM)
        say = log or (lambda *_a, **_k: None)
        name = os.path.basename(path)
        say("reading %s (%s)" % (name, _size_text(os.path.getsize(path))))
        try:
            kn5 = _kn5.KN5Reader(path).read_file()
        except _kn5.KN5Error as exc:
            raise ObjError("%s: %s" % (name, exc)) from None

        model = cls(path)
        model.kn5 = kn5
        pos, nrm, uv, parts = [], [], [], []
        state = {"start": 0, "bad": 0}
        base_type = _kn5.NodeType.Base

        def add(node, world, chain):
            mesh = node.mesh
            count = mesh.vertex_count
            if count == 0 or len(mesh.indices) < 3:
                return
            tri = np.array(mesh.indices, dtype=np.int32)
            tri = tri[:len(tri) // 3 * 3].reshape(-1, 3)
            good = (tri < count).all(axis=1)
            if not good.all():
                state["bad"] += int((~good).sum())
                tri = tri[good]
            if not len(tri):
                return
            arrays = mesh.vertex_arrays()
            rot, move = world[:3, :3], world[:3, 3]
            try:
                inv = np.linalg.inv(rot)
            except np.linalg.LinAlgError:
                inv = np.eye(3)
            pos.append(arrays["position"].astype(np.float64) @ rot.T + move)
            normals = arrays["normal"].astype(np.float64) @ inv
            length = np.linalg.norm(normals, axis=1)
            ok = length > 1e-12
            normals[ok] /= length[ok, None]
            nrm.append(normals)
            tex = arrays["uv"].astype(np.float64)
            tex[:, 1] = 1.0 - tex[:, 1]        # DirectX v runs downwards
            uv.append(tex)

            start = state["start"]
            tri += start
            material = kn5.materials[mesh.material_id].name \
                if 0 <= mesh.material_id < len(kn5.materials) \
                else "material_%d" % mesh.material_id
            part = ObjPart(
                name=_clean_text(node.name) or "mesh",
                group=_clean_text(chain[-1].name) if len(chain) > 1 else "",
                material=_clean_text(material),
                node="/".join(_clean_text(n.name) for n in chain + (node,)),
                tri_v=tri, tri_t=tri, tri_n=tri)
            part.kind = part_group(part.name, part.group, part.object_name,
                                   *part.node.split("/")) \
                or material_group(part.material)
            parts.append(part)
            model.meshes.append(Kn5Mesh(node, start, count, world))
            state["start"] = start + count

        def walk(node, parent_world, chain):
            world = parent_world
            if node.node_type is base_type and node.mesh is None:
                world = parent_world @ np.array(node.transform.m,
                                                dtype=np.float64)
            if node.mesh is not None:
                if node.mesh.skinned:
                    model.skipped_skinned += 1
                else:
                    add(node, world, chain)
            for child in node.children:
                walk(child, world, chain + (node,))

        walk(kn5.root_node, np.eye(4), ())
        if not parts:
            raise ObjError("no meshes in %s" % name)

        model.pos = np.concatenate(pos)
        model.nrm = np.concatenate(nrm)
        model.uv = np.concatenate(uv)
        model.parts = parts
        for material in kn5.materials:
            model.materials[_clean_text(material.name)] = {
                "name": _clean_text(material.name), "lines": [],
                "map_Kd": material.texture_diffuse or ""}
        model.header = ["# Assetto Corsa %s (KN5 v%d)" % (name, kn5.version)]

        textures = [t for t in kn5.textures if not getattr(t, "stub", False)]
        texture_bytes = sum(len(t.data) for t in textures)
        say("loaded %s - %s vertices, %s triangles, %d mesh%s, %d material%s, "
            "%d texture%s (%s) kept as they are"
            % (name, "{:,}".format(len(model.pos)),
               "{:,}".format(model.triangle_count), len(parts),
               "" if len(parts) == 1 else "es", len(kn5.materials),
               "" if len(kn5.materials) == 1 else "s", len(textures),
               "" if len(textures) == 1 else "s",
               _size_text(texture_bytes)), "ok")
        stubs = len(kn5.textures) - len(textures)
        if stubs:
            say("  %d empty texture entr%s (a protection trick some cars use) "
                "kept as %s" % (stubs, "y" if stubs == 1 else "ies",
                                "it is" if stubs == 1 else "they are"), "dim")
        if model.skipped_skinned:
            say("  %d skinned mesh%s (driver / animated parts) left out of "
                "the editor; written back untouched"
                % (model.skipped_skinned,
                   "" if model.skipped_skinned == 1 else "es"), "dim")
        if hasattr(_kn5, "encrypted_mesh_names"):
            model.encrypted = _kn5.encrypted_mesh_names(kn5)
        for rec, part in zip(model.meshes, model.parts):
            part.locked = rec.node.name in model.encrypted
            if part.locked:
                part.selected = False
        locked = sum(1 for part in model.parts if part.locked)
        if locked:
            say("  PROTECTED CAR: %d of %d meshes have their real shape stored "
                "encrypted at the end of this file (Custom Shaders Patch "
                "protection). CSP swaps those originals in when the car "
                "loads, so edits to them will most likely not show in game."
                % (locked, len(model.meshes)), "warn")
        if state["bad"]:
            say("  %d triangle(s) point past their mesh's vertices and are "
                "not shown" % state["bad"], "warn")
        return model

    def save_kn5(self, path: str, pos, nrm, log=None) -> dict:
        """Write the car with ``pos``/``nrm`` (car space, the same layout as
        self.pos/self.nrm) as a .kn5.  Writing over the file it came from
        keeps the original as <name>.kn5.bak the first time."""
        say = log or (lambda *_a, **_k: None)
        swapped = []
        edited = moved_total = locked_edits = 0
        try:
            for rec in self.meshes:
                lo, hi = rec.start, rec.start + rec.count
                moved = np.any(pos[lo:hi] != self.pos[lo:hi], axis=1)
                turned = np.any(nrm[lo:hi] != self.nrm[lo:hi], axis=1) \
                    if nrm is not None and len(nrm) else \
                    np.zeros(rec.count, dtype=bool)
                if not (moved.any() or turned.any()):
                    continue
                original = rec.node.mesh
                arrays = original.vertex_arrays()
                rot, move = rec.world[:3, :3], rec.world[:3, 3]
                try:
                    inv = np.linalg.inv(rot)
                except np.linalg.LinAlgError:
                    inv = np.eye(3)
                local_pos = arrays["position"]
                local_nrm = arrays["normal"]
                local_tan = arrays["tangent"]
                if moved.any():
                    local_pos[moved] = ((pos[lo:hi][moved] - move)
                                        @ inv.T).astype(np.float32)
                if turned.any():
                    n = nrm[lo:hi][turned] @ rot
                    length = np.linalg.norm(n, axis=1)
                    ok = length > 1e-12
                    n[ok] /= length[ok, None]
                    local_nrm[turned] = n.astype(np.float32)
                    # keep the tangents at right angles to the new normals
                    old_tan = local_tan[turned].astype(np.float64)
                    tan = old_tan - n * (old_tan * n).sum(axis=1)[:, None]
                    length = np.linalg.norm(tan, axis=1)
                    ok = length > 1e-9
                    tan[ok] /= length[ok, None]
                    tan[~ok] = old_tan[~ok]
                    local_tan[turned] = tan.astype(np.float32)
                mesh = original.copy()
                mesh.set_vertex_arrays(position=local_pos, normal=local_nrm,
                                       tangent=local_tan)
                mesh.update_bounds(grow_only=True)
                rec.node.mesh = mesh
                swapped.append((rec.node, original))
                edited += 1
                moved_total += int(moved.sum())
                if rec.node.name in self.encrypted:
                    locked_edits += 1

            if os.path.isfile(path) and os.path.isfile(self.path) \
                    and os.path.samefile(path, self.path):
                backup = self.path + ".bak"
                if not os.path.exists(backup):
                    shutil.copy2(self.path, backup)
                    say("  kept the original as %s"
                        % os.path.basename(backup), "dim")
            _kn5.KN5Writer().write_file(self.kn5, path)
        finally:
            for node, original in swapped:
                node.mesh = original
        say("  rewrote %d of %d mesh%s (%s vertices moved); everything else "
            "is as it was" % (edited, len(self.meshes),
                              "" if len(self.meshes) == 1 else "es",
                              "{:,}".format(moved_total)))
        if locked_edits:
            say("  %d of the edited meshes are CSP-protected: in game, Custom "
                "Shaders Patch loads their encrypted originals instead, so "
                "this edit will most likely not show there." % locked_edits,
                "warn")
        say("wrote %s" % path, "ok")
        return {"kn5": path}


def load_model(path: str, log=None) -> ObjModel:
    """A .kn5 (Assetto Corsa) or a .obj, told apart by what is in the file."""
    with open(path, "rb") as handle:
        head = handle.read(6)
    if head == b"sc6969" or path.lower().endswith(".kn5"):
        return Kn5Model.load(path, log)
    return ObjModel.load(path, log)


def _norm_dir(path: str) -> str:
    """A folder path in one spelling, for comparing two of them."""
    return os.path.normcase(os.path.abspath(path)) if path else ""


def car_model_kn5(car_dir: str) -> str:
    """The main model (LOD A) in an Assetto Corsa car folder, or "".

    data/lods.ini names it when the car's data folder is unpacked; otherwise
    it is the biggest .kn5 in the folder, leaving out the collider and the
    files this lab writes (<name>_wide.kn5)."""
    if not car_dir or not os.path.isdir(car_dir):
        return ""
    try:
        with open(os.path.join(car_dir, "data", "lods.ini"), "r",
                  encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        found = re.search(r"\[LOD_0\][^\[]*?^\s*FILE\s*=\s*([^\r\n;]+)",
                          text, re.I | re.M)
        if found:
            named = os.path.join(car_dir, found.group(1).strip())
            if os.path.isfile(named):
                return named
    except OSError:
        pass
    best, best_size = "", -1
    try:
        entries = sorted(os.scandir(car_dir), key=lambda e: e.name.lower())
    except OSError:
        return ""
    for entry in entries:
        low = entry.name.lower()
        if not low.endswith(".kn5") or low == "collider.kn5" \
                or low.endswith("_wide.kn5"):
            continue
        try:
            if not entry.is_file():
                continue
            size = entry.stat().st_size
        except OSError:
            continue
        if size > best_size:
            best, best_size = entry.path, size
    return best


def ac_cars_folder() -> str:
    """content/cars of the Assetto Corsa install, if one can be found."""
    steam_roots = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Valve\Steam") as key:
            steam_roots.append(winreg.QueryValueEx(key, "SteamPath")[0])
    except Exception:
        pass
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(env):
            steam_roots.append(os.path.join(os.environ[env], "Steam"))
    libraries = []
    for steam in steam_roots:
        libraries.append(steam)
        vdf = os.path.join(steam, "steamapps", "libraryfolders.vdf")
        try:
            with open(vdf, "r", encoding="utf-8", errors="replace") as handle:
                for found in re.findall(r'"path"\s+"([^"]+)"', handle.read()):
                    libraries.append(found.replace("\\\\", "\\"))
        except OSError:
            pass
    for library in libraries:
        cars = os.path.join(library, "steamapps", "common", "assettocorsa",
                            "content", "cars")
        if os.path.isdir(cars):
            return os.path.normpath(cars)
    return ""


# --------------------------------------------------------------------------
# the car's own frame
# --------------------------------------------------------------------------

WHEELBASE_FRACTION = 0.590
AXLE_MID_OFFSET = -0.008
HUB_HEIGHT_OVER_FLOOR = 0.224
HUB_INSET = 0.104
TYPICAL_CAR_LENGTH = 4.30


@dataclass
class CarFrame:
    lat: int = 0
    up: int = 1
    fore: int = 2
    lat_sign: float = 1.0
    fore_sign: float = 1.0
    centre_lat: float = 0.0
    hub_fore_front: float = 0.0
    hub_fore_rear: float = 0.0
    hub_up: float = 0.0
    hub_lat: float = 0.0
    floor_up: float = 0.0
    roof_up: float = 1.4
    nose_fore: float = 2.0
    tail_fore: float = -2.0
    from_wheels: bool = False
    note: str = ""

    def axes_text(self) -> str:
        names = "XYZ"
        return "lateral %s, up %s, length %s" % (names[self.lat],
                                                 names[self.up],
                                                 names[self.fore])

    def hubs(self):
        """Returns (lat, up, fore, side, is_front) for RF, LF, RR, LR."""
        out = []
        for fore in (self.hub_fore_front, self.hub_fore_rear):
            for side in (1.0, -1.0):
                out.append((self.centre_lat + side * self.hub_lat,
                            self.hub_up, fore, side,
                            fore == self.hub_fore_front))
        return out


def detect_frame(model: ObjModel) -> CarFrame:
    lo, hi = model.bounds()
    size = hi - lo
    order = list(np.argsort(size))
    fore = int(order[-1])

    candidates = [a for a in (0, 1, 2) if a != fore]
    best_axis, best_score = candidates[0], -1.0
    for axis in candidates:
        values = model.pos[:, axis]
        centre = (lo[axis] + hi[axis]) * 0.5
        span = max(1e-6, size[axis])
        hist, _ = np.histogram((values - centre) / span, bins=33,
                               range=(-0.5, 0.5))
        total = hist.sum()
        if total <= 0:
            continue
        hist = hist / total
        score = 1.0 - 0.5 * np.abs(hist - hist[::-1]).sum()
        if score > best_score:
            best_axis, best_score = axis, float(score)
    lat = int(best_axis)
    up = int([a for a in (0, 1, 2) if a not in (lat, fore)][0])

    frame = CarFrame(lat=lat, up=up, fore=fore)
    frame.centre_lat = float((lo[lat] + hi[lat]) * 0.5)
    frame.floor_up = float(lo[up])
    frame.roof_up = float(hi[up])
    frame.nose_fore = float(hi[fore])
    frame.tail_fore = float(lo[fore])

    wheels = [part for part in model.parts if part.kind == "wheel"]
    centres = []
    for part in wheels:
        idx = part.vertex_indices()
        if len(idx) < 8:
            continue
        points = model.pos[idx]
        centre = (points.min(axis=0) + points.max(axis=0)) * 0.5
        centres.append((centre, part_corner(part)))

    if len(centres) >= 2:
        fores = np.array([c[0][fore] for c in centres])
        lats = np.array([c[0][lat] for c in centres])
        ups = np.array([c[0][up] for c in centres])
        mid = float(fores.mean())
        front_mask = fores >= mid
        if front_mask.any() and (~front_mask).any():
            frame.hub_fore_front = float(fores[front_mask].mean())
            frame.hub_fore_rear = float(fores[~front_mask].mean())
        else:
            frame.hub_fore_front = float(fores.max())
            frame.hub_fore_rear = float(fores.min())
        frame.hub_up = float(ups.mean())
        frame.hub_lat = float(np.abs(lats - frame.centre_lat).mean())
        frame.from_wheels = True
        frame.note = "hubs measured from %d wheel part%s in the model" \
            % (len(centres), "" if len(centres) == 1 else "s")

        front_named = [c for c in centres if c[1] in _FRONT_CORNERS]
        if front_named:
            named_fore = float(np.mean([c[0][fore] for c in front_named]))
            frame.fore_sign = 1.0 if named_fore >= mid else -1.0
            if frame.fore_sign < 0:
                frame.hub_fore_front, frame.hub_fore_rear = \
                    frame.hub_fore_rear, frame.hub_fore_front
    else:
        guess_hubs(model, frame)
        frame.note = ("no wheels in this model, so the hubs come from the "
                      "body's proportions - %.2f m apart, %.2f m up. Usually "
                      "within 0.1 m; nudge them onto the arches in the preview."
                      % (abs(frame.hub_fore_front - frame.hub_fore_rear),
                         frame.hub_up))

    if frame.fore_sign < 0:
        frame.nose_fore, frame.tail_fore = float(lo[fore]), float(hi[fore])
    else:
        frame.nose_fore, frame.tail_fore = float(hi[fore]), float(lo[fore])
    return frame


def guess_hubs(model: ObjModel, frame: CarFrame, mask=None) -> None:
    pos = model.pos if mask is None else model.pos[mask]
    lo, hi = pos.min(axis=0), pos.max(axis=0)
    length = float(hi[frame.fore] - lo[frame.fore])
    height = float(hi[frame.up] - lo[frame.up])
    unit = max(1e-6, length / TYPICAL_CAR_LENGTH)

    centre = float((lo[frame.fore] + hi[frame.fore]) * 0.5) \
        + length * AXLE_MID_OFFSET
    half = length * WHEELBASE_FRACTION * 0.5
    frame.hub_fore_front = centre + half
    frame.hub_fore_rear = centre - half
    frame.hub_up = float(lo[frame.up]) + HUB_HEIGHT_OVER_FLOOR * unit

    lat = np.abs(pos[:, frame.lat] - frame.centre_lat)
    low = pos[:, frame.up] < lo[frame.up] + height * 0.55
    widest = float(np.percentile(lat[low], 98)) if int(low.sum()) > 50 \
        else float(lat.max())
    frame.hub_lat = float(max(0.10 * unit, widest - HUB_INSET * unit))


# --------------------------------------------------------------------------
# the field (fenders + aero/body customizations)
# --------------------------------------------------------------------------

@dataclass
class Shape:
    on: bool = True
    link_axles: bool = True
    # Front & Rear Fender Arches
    region: float = 0.700
    region_rear: float = 0.700
    curve_x: float = 0.000
    curve_y: float = 0.000
    curve_z: float = 0.000
    rear_x: float = 0.000
    rear_y: float = 0.000
    rear_z: float = 0.000
    lip_roll: float = 0.000       # pulls inner arch lip inward/upward
    arch_crown: float = 0.000     # 0 = full sphere, 1 = upper arch crown bias
    # Door Shrink
    shrink: float = 0.000
    shrink_guard: float = 0.250
    # Body / Aero Mods
    skirt_out: float = 0.000      # side skirt outboard flare
    skirt_drop: float = 0.000     # side skirt downward drop
    lip_ext: float = 0.000        # front bumper/splitter forward extension
    lip_drop: float = 0.000       # front bumper/splitter downward drop
    diffuser_tuck: float = 0.000  # rear bumper lower inward tuck & rake
    roof_chop: float = 0.000      # cabin roofline drop
    # Wheel Stance
    track_front: float = 0.000
    track_rear: float = 0.000
    camber_front: float = 0.000   # degrees
    camber_rear: float = 0.000    # degrees
    # Options
    guard_wheels: bool = True
    recalc_normals: bool = True
    rigid_parts: bool = False
    guard_skirts: bool = True     # fender flares leave the side skirts alone
    scale: float = 1.0
    # Car size (the fenders keep their size) and wheel size
    size_length: float = 1.0
    size_width: float = 1.0
    size_height: float = 1.0
    wheel_scale: float = 1.0
    body_lift: float = 0.000      # whole car up (m); wheels & brakes stay put


PRESETS = (
    {"key": "subtle", "name": "Subtle", "region": 0.520, "x": 0.020,
     "y": 0.000, "z": 0.000,
     "blurb": "20 mm OEM+ arch lip over a tight radius."},
    {"key": "street", "name": "Street", "region": 0.680, "x": 0.045,
     "y": 0.010, "z": 0.000, "skirt_out": 0.015, "lip_ext": 0.020,
     "blurb": "45 mm arch flare with a subtle front lip and side skirt."},
    {"key": "widebody", "name": "Wide body", "region": 0.860, "x": 0.090,
     "y": 0.022, "z": 0.000, "skirt_out": 0.035, "skirt_drop": 0.015,
     "lip_ext": 0.035, "lip_drop": 0.015,
     "blurb": "90 mm blister flare with matching skirts and front aero."},
    {"key": "drift", "name": "Drift Stagger", "link": False,
     "region": 0.720, "region_rear": 0.880,
     "x": 0.055, "y": 0.015, "z": 0.010,
     "rear_x": 0.110, "rear_y": 0.025, "rear_z": -0.015,
     "arch_crown": 0.35, "skirt_out": 0.030, "diffuser_tuck": 0.045,
     "camber_front": -5.5, "camber_rear": -1.5,
     "blurb": "55 mm front / 110 mm rear staggered flares, tucked rear bumper, -5.5° front camber."},
    {"key": "timeattack", "name": "Time Attack", "link": False,
     "region": 0.850, "region_rear": 0.900,
     "x": 0.125, "y": 0.030, "z": 0.000,
     "rear_x": 0.135, "rear_y": 0.030, "rear_z": 0.000,
     "arch_crown": 0.45, "skirt_out": 0.065, "skirt_drop": 0.025,
     "lip_ext": 0.085, "lip_drop": 0.030, "diffuser_tuck": 0.060,
     "camber_front": -3.8, "camber_rear": -2.8,
     "blurb": "130 mm squared box-flares, deep front splitter, wide bargeboard skirts."},
    {"key": "ultrawide", "name": "Ultra Wide", "link": False,
     "region": 0.920, "region_rear": 0.950,
     "x": 0.190, "y": 0.040, "z": 0.010,
     "rear_x": 0.230, "rear_y": 0.045, "rear_z": -0.010,
     "arch_crown": 0.55, "skirt_out": 0.095, "skirt_drop": 0.035,
     "lip_ext": 0.110, "lip_drop": 0.040, "diffuser_tuck": 0.070,
     "camber_front": -4.5, "camber_rear": -3.0,
     "blurb": "190 mm front / 230 mm rear box flares, wide skirts, big splitter."},
    {"key": "vip", "name": "VIP / Stance", "link": True,
     "region": 0.640, "x": 0.035, "y": -0.015, "z": 0.000,
     "lip_roll": 0.025, "skirt_drop": 0.025, "lip_drop": 0.020,
     "roof_chop": 0.025, "camber_front": -7.5, "camber_rear": -9.5,
     "blurb": "Rolled/pulled fenders, dropped sills, subtle roof chop, heavy negative camber."},
)


class Field:
    def __init__(self, shape: Shape, frame: CarFrame):
        self.shape = shape
        self.frame = frame
        unit = max(1e-9, shape.scale)
        self.unit = unit

        rad_f = max(0.05, shape.region) * unit
        rad_r = max(0.05, shape.region if shape.link_axles else shape.region_rear) * unit
        self.radius_front = rad_f
        self.radius_rear = rad_r
        self.radius = rad_f  # primary reference for door zone & preview

        self.curve_front = (shape.curve_x * unit, shape.curve_y * unit, shape.curve_z * unit)
        if shape.link_axles:
            self.curve_rear = self.curve_front
        else:
            self.curve_rear = (shape.rear_x * unit, shape.rear_y * unit, shape.rear_z * unit)

        self.lip_roll = shape.lip_roll * unit
        self.arch_crown = max(0.0, min(1.0, shape.arch_crown))

        self.skirt_out = shape.skirt_out * unit
        self.skirt_drop = shape.skirt_drop * unit
        self.lip_ext = shape.lip_ext * unit
        self.lip_drop = shape.lip_drop * unit
        self.diffuser_tuck = shape.diffuser_tuck * unit
        self.roof_chop = shape.roof_chop * unit

        self.hubs = frame.hubs()
        self.door = self._door_zone(unit)

    def _door_zone(self, unit):
        fz = self.frame.hub_fore_front
        rz = self.frame.hub_fore_rear
        if fz >= rz:
            lo = rz + self.radius_rear * 0.85
            hi = fz - self.radius_front * 0.85
        else:
            lo = fz + self.radius_front * 0.85
            hi = rz - self.radius_rear * 0.85
        if hi - lo < 0.02 * unit:
            return None
        return {
            "lo": lo,
            "hi": hi,
            "span_inv": 1.0 / (hi - lo),
            "amount": self.shape.shrink * unit,
            "guard_inv": 1.0 / max(0.02 * unit, self.shape.shrink_guard * unit),
        }

    @property
    def active(self) -> bool:
        if not self.shape.on:
            return False
        return (any(c != 0.0 for c in self.curve_front)
                or any(c != 0.0 for c in self.curve_rear)
                or self.lip_roll != 0.0
                or self.shape.shrink != 0.0
                or self.skirt_out != 0.0
                or self.skirt_drop != 0.0
                or self.lip_ext != 0.0
                or self.lip_drop != 0.0
                or self.diffuser_tuck != 0.0
                or self.roof_chop != 0.0)

    def skirt_zone(self, points):
        """0..1 per point: how far it is into the side-skirt strip - the low
        bodywork between the front and rear wheels, below the sill line.
        The fender flares are faded out there (Shape.guard_skirts)."""
        out = np.zeros(len(points))
        if not self.shape.guard_skirts:
            return out
        fr = self.frame
        unit = self.unit
        wheel_r = max(0.10 * unit, fr.hub_up - fr.floor_up)
        lo_f = min(fr.hub_fore_front, fr.hub_fore_rear) + wheel_r * 1.05
        hi_f = max(fr.hub_fore_front, fr.hub_fore_rear) - wheel_r * 1.05
        if hi_f <= lo_f:
            return out
        ramp = 0.15 * unit
        fore = points[:, 2]
        fw = smooth5(np.clip((fore - lo_f) / ramp, 0.0, 1.0)) * \
            smooth5(np.clip((hi_f - fore) / ramp, 0.0, 1.0))
        top = fr.floor_up + wheel_r          # the sill line, at hub height
        hw = smooth5(np.clip((top - points[:, 1]) / (0.05 * unit), 0.0, 1.0))
        return fw * hw

    def delta(self, points, arches=True):
        """points is (N, 3) in car space (lat, up, fore). Returns (N, 3).
        arches=False leaves out the fender flares (for the side skirts)."""
        out = np.zeros_like(points)
        if not self.active:
            return out

        lat = points[:, 0]
        up = points[:, 1]
        fore = points[:, 2]
        unit = self.unit

        keep = 1.0 - self.skirt_zone(points)    # flares fade out on the skirts

        # 1. Four Wheel Arch Spheres (Front & Rear independent + Lip Roll + Crown Bias)
        for hub_lat, hub_up, hub_fore, side, is_front in (self.hubs if arches else ()):
            rad = self.radius_front if is_front else self.radius_rear
            core = rad * 0.5
            span_inv = 1.0 / max(1e-9, rad - core)
            cx, cy, cz = self.curve_front if is_front else self.curve_rear

            if cx == 0.0 and cy == 0.0 and cz == 0.0 and self.lip_roll == 0.0:
                continue

            near = ((np.abs(lat - hub_lat) < rad)
                    & (np.abs(up - hub_up) < rad)
                    & (np.abs(fore - hub_fore) < rad))
            if not near.any():
                continue
            idx = np.flatnonzero(near)
            dx = lat[idx] - hub_lat
            dy = up[idx] - hub_up
            dz = fore[idx] - hub_fore
            r = np.sqrt(dx * dx + dy * dy + dz * dz)
            inside = r < rad
            if not inside.any():
                continue
            idx = idx[inside]
            r = r[inside]
            dy = dy[inside]

            w = np.ones_like(r)
            rim = r > core
            if rim.any():
                w[rim] = smooth5(np.clip(1.0 - (r[rim] - core) * span_inv, 0.0, 1.0))

            # Upper arch crown bias: tapers flare below hub centerline
            if self.arch_crown > 0.0:
                crown_t = np.clip((dy + rad * 0.25) / (rad * 0.75), 0.0, 1.0)
                crown_w = (1.0 - self.arch_crown) + self.arch_crown * smooth5(crown_t)
                w = w * crown_w
            w = w * keep[idx]

            out[idx, 0] += side * cx * w
            out[idx, 1] += cy * w
            out[idx, 2] += cz * w

            # Inner arch lip roll/tuck: tight band right around wheel opening
            if self.lip_roll != 0.0:
                lip_band = (r > rad * 0.35) & (r < rad * 0.78) & (dy > -rad * 0.15)
                if lip_band.any():
                    u_lip = np.clip((r[lip_band] - rad * 0.35) / (rad * 0.43), 0.0, 1.0)
                    w_lip = 4.0 * smooth5(u_lip) * smooth5(1.0 - u_lip)
                    l_idx = idx[lip_band]
                    out[l_idx, 0] -= side * self.lip_roll * w_lip
                    out[l_idx, 1] += abs(self.lip_roll) * 0.65 * w_lip

        # 2. Door Shrink & Side Skirts (between axles)
        door = self.door
        if door is not None and (door["amount"] != 0.0 or self.skirt_out != 0.0 or self.skirt_drop != 0.0):
            band = (fore > door["lo"]) & (fore < door["hi"])
            if band.any():
                idx = np.flatnonzero(band)
                u = (fore[idx] - door["lo"]) * door["span_inv"]
                wz = 4.0 * smooth5(u) * smooth5(1.0 - u)
                lx = lat[idx] - self.frame.centre_lat
                sgn = np.where(lx >= 0.0, 1.0, -1.0)

                if door["amount"] != 0.0:
                    guard = np.clip(np.abs(lx) * door["guard_inv"], 0.0, 1.0)
                    guard = np.where(guard >= 1.0, 1.0, smooth5(guard))
                    out[idx, 0] -= sgn * door["amount"] * wz * guard

                if self.skirt_out != 0.0 or self.skirt_drop != 0.0:
                    # Low rocker sill band (from floor up to hub_up * 0.95)
                    sill_top = max(self.frame.floor_up + 0.05 * unit, self.frame.hub_up * 0.95)
                    sill_span = max(0.05 * unit, sill_top - self.frame.floor_up)
                    low_t = np.clip(1.0 - (up[idx] - self.frame.floor_up) / sill_span, 0.0, 1.0)
                    side_t = np.clip((np.abs(lx) - 0.35 * unit) / (0.40 * unit), 0.0, 1.0)
                    w_skirt = wz * smooth5(low_t) * smooth5(side_t)
                    out[idx, 0] += sgn * self.skirt_out * w_skirt
                    out[idx, 1] -= self.skirt_drop * w_skirt

        # 3. Front Splitter / Bumper Lip Extension & Drop
        if self.lip_ext != 0.0 or self.lip_drop != 0.0:
            fsign = 1.0 if self.frame.nose_fore >= self.frame.tail_fore else -1.0
            nose_dist = (self.frame.nose_fore - fore) * fsign
            lip_len = 0.55 * unit
            lip_top = max(self.frame.floor_up + 0.05 * unit, self.frame.hub_up * 0.85)
            lip_h = max(0.05 * unit, lip_top - self.frame.floor_up)

            front_mask = (nose_dist >= -0.05 * unit) & (nose_dist < lip_len) & (up < lip_top)
            if front_mask.any():
                idx = np.flatnonzero(front_mask)
                wf = smooth5(np.clip(1.0 - np.maximum(0.0, nose_dist[idx]) / lip_len, 0.0, 1.0))
                wh = smooth5(np.clip(1.0 - (up[idx] - self.frame.floor_up) / lip_h, 0.0, 1.0))
                w_lip = wf * wh
                out[idx, 2] += fsign * self.lip_ext * w_lip
                out[idx, 1] -= self.lip_drop * w_lip

        # 4. Rear Diffuser / Bumper Tuck & Rake
        if self.diffuser_tuck != 0.0:
            fsign = 1.0 if self.frame.nose_fore >= self.frame.tail_fore else -1.0
            tail_dist = (fore - self.frame.tail_fore) * fsign
            diff_len = 0.60 * unit
            diff_top = max(self.frame.floor_up + 0.08 * unit, self.frame.hub_up * 1.15)
            diff_h = max(0.08 * unit, diff_top - self.frame.floor_up)

            rear_mask = (tail_dist >= -0.05 * unit) & (tail_dist < diff_len) & (up < diff_top)
            if rear_mask.any():
                idx = np.flatnonzero(rear_mask)
                wr = smooth5(np.clip(1.0 - np.maximum(0.0, tail_dist[idx]) / diff_len, 0.0, 1.0))
                wh = smooth5(np.clip(1.0 - (up[idx] - self.frame.floor_up) / diff_h, 0.0, 1.0))
                w_diff = wr * wh
                # Tuck forward into the car + rake upward
                out[idx, 2] += fsign * self.diffuser_tuck * w_diff
                out[idx, 1] += abs(self.diffuser_tuck) * 0.55 * w_diff

        # 5. Roof Chop / Cabin Taper
        if self.roof_chop != 0.0:
            beltline = self.frame.floor_up + (self.frame.roof_up - self.frame.floor_up) * 0.58
            cabin_h = max(0.10 * unit, self.frame.roof_up - beltline)
            roof_mask = up > beltline
            if roof_mask.any():
                idx = np.flatnonzero(roof_mask)
                wu = smooth5(np.clip((up[idx] - beltline) / cabin_h, 0.0, 1.0))
                out[idx, 1] -= self.roof_chop * wu

        return out

    def delta_for_box(self, lo, hi):
        best, bside, bfront = 0.0, 1.0, True
        for hub_lat, hub_up, hub_fore, side, is_front in self.hubs:
            rad = self.radius_front if is_front else self.radius_rear
            core = rad * 0.5
            span_inv = 1.0 / max(1e-9, rad - core)
            q = np.clip(np.array([hub_lat, hub_up, hub_fore]), lo, hi)
            r = float(np.linalg.norm(q - np.array([hub_lat, hub_up, hub_fore])))
            if r < rad:
                w = 1.0
                if r > core:
                    w = float(smooth5(max(0.0, min(1.0, 1.0 - (r - core) * span_inv))))
                if w > best:
                    best, bside, bfront = w, side, is_front
        if best > 0.0:
            cx, cy, cz = self.curve_front if bfront else self.curve_rear
            return np.array([bside * cx * best, cy * best, cz * best])

        door = self.door
        centre = (lo + hi) * 0.5
        if door is not None and door["lo"] < centre[2] < door["hi"]:
            u = (centre[2] - door["lo"]) * door["span_inv"]
            wz = 4.0 * smooth5(u) * smooth5(1.0 - u)
            lx = centre[0] - self.frame.centre_lat
            sgn = 1.0 if lx >= 0.0 else -1.0
            guard = min(1.0, abs(lx) * door["guard_inv"])
            guard = 1.0 if guard >= 1.0 else float(smooth5(guard))
            return np.array([-sgn * door["amount"] * wz * guard, 0.0, 0.0])
        return np.zeros(3)

    def normals(self, points, normals, arches=True):
        h = 0.004 * max(1e-9, self.shape.scale)
        inv2h = 1.0 / (2.0 * h)
        grad = np.zeros((len(points), 3, 3))
        for axis in range(3):
            step = np.zeros(3)
            step[axis] = h
            plus = self.delta(points + step, arches)
            minus = self.delta(points - step, arches)
            grad[:, :, axis] = (plus - minus) * inv2h
        grad[:, 0, 0] += 1.0
        grad[:, 1, 1] += 1.0
        grad[:, 2, 2] += 1.0

        f = grad
        cof = np.empty_like(f)
        cof[:, 0, 0] = f[:, 1, 1] * f[:, 2, 2] - f[:, 1, 2] * f[:, 2, 1]
        cof[:, 0, 1] = f[:, 1, 2] * f[:, 2, 0] - f[:, 1, 0] * f[:, 2, 2]
        cof[:, 0, 2] = f[:, 1, 0] * f[:, 2, 1] - f[:, 1, 1] * f[:, 2, 0]
        cof[:, 1, 0] = f[:, 0, 2] * f[:, 2, 1] - f[:, 0, 1] * f[:, 2, 2]
        cof[:, 1, 1] = f[:, 0, 0] * f[:, 2, 2] - f[:, 0, 2] * f[:, 2, 0]
        cof[:, 1, 2] = f[:, 0, 1] * f[:, 2, 0] - f[:, 0, 0] * f[:, 2, 1]
        cof[:, 2, 0] = f[:, 0, 1] * f[:, 1, 2] - f[:, 0, 2] * f[:, 1, 1]
        cof[:, 2, 1] = f[:, 0, 2] * f[:, 1, 0] - f[:, 0, 0] * f[:, 1, 2]
        cof[:, 2, 2] = f[:, 0, 0] * f[:, 1, 1] - f[:, 0, 1] * f[:, 1, 0]

        out = np.einsum("nij,nj->ni", cof, normals)
        length = np.linalg.norm(out, axis=1)
        good = length > 1e-9
        out[good] /= length[good, None]
        out[~good] = normals[~good]
        return out


# --------------------------------------------------------------------------
# applying it to a model
# --------------------------------------------------------------------------

@dataclass
class EditResult:
    pos: "np.ndarray" = None
    nrm: "np.ndarray" = None
    moved_mask: "np.ndarray" = None
    moved: int = 0
    moved_parts: int = 0
    guard_skipped: int = 0
    tracked: int = 0
    max_push: float = 0.0
    width_before: float = 0.0
    width_after: float = 0.0
    note: str = ""


def apply_shape(model: ObjModel, frame: CarFrame, shape: Shape,
                parts=None) -> EditResult:
    result = EditResult()
    pos = model.pos.copy()
    nrm = model.nrm.copy() if model.nrm is not None and len(model.nrm) \
        else np.zeros((0, 3))
    result.pos, result.nrm = pos, nrm
    result.moved_mask = np.zeros(len(pos), dtype=bool)

    chosen = [p for p in (parts if parts is not None else model.parts)
              if p.selected]
    if shape.guard_wheels:
        kept = [p for p in chosen if p.kind not in GUARDED_KINDS]
        result.guard_skipped = len(chosen) - len(kept)
        chosen = kept

    axes = (frame.lat, frame.up, frame.fore)
    lo, hi = model.bounds()
    result.width_before = float(hi[frame.lat] - lo[frame.lat])

    field = Field(shape, frame)
    if field.active and chosen:
        if shape.rigid_parts:
            for part in chosen:
                idx = part.vertex_indices()
                if len(idx) == 0:
                    continue
                points = pos[idx][:, axes]
                if shape.guard_skirts and is_skirt(part):
                    delta = field.delta(
                        ((points.min(axis=0) + points.max(axis=0)) * 0.5)
                        [None, :], arches=False)[0]
                else:
                    delta = field.delta_for_box(points.min(axis=0),
                                                points.max(axis=0))
                if not np.any(delta):
                    continue
                for slot, axis in enumerate(axes):
                    pos[idx, axis] += delta[slot]
                result.moved_mask[idx] = True
                result.moved += len(idx)
                result.moved_parts += 1
                result.max_push = max(result.max_push,
                                      float(np.abs(delta).max()))
        else:
            mask = model.vertex_mask(chosen)
            idx = np.flatnonzero(mask)
            if len(idx):
                points = pos[idx][:, axes]
                delta = field.delta(points)
                # side skirts get the skirt sliders, never the fender flares
                skirt_v = model.vertex_mask(
                    [p for p in chosen if shape.guard_skirts and is_skirt(p)])
                skirt_i = skirt_v[idx]
                if skirt_i.any():
                    delta[skirt_i] = field.delta(points[skirt_i],
                                                 arches=False)
                touched = np.any(delta != 0.0, axis=1)
                if touched.any():
                    hit = idx[touched]
                    moved = delta[touched]
                    for slot, axis in enumerate(axes):
                        pos[hit, axis] += moved[:, slot]
                    result.moved_mask[hit] = True
                    result.moved = int(touched.sum())
                    result.moved_parts = len(chosen)
                    result.max_push = float(np.abs(delta).max())

                    if shape.recalc_normals and len(nrm):
                        moved_mask = np.zeros(len(pos), dtype=bool)
                        moved_mask[hit] = True
                        nmask = _normal_indices(model, chosen, moved_mask)
                        if nmask is not None and len(nmask):
                            where, vert = nmask
                            car = pos[vert][:, axes] - delta_at(delta, idx,
                                                                vert)
                            new = field.normals(car, nrm[where][:, axes])
                            sk = skirt_v[vert]
                            if sk.any():
                                new[sk] = field.normals(
                                    car[sk], nrm[where[sk]][:, axes],
                                    arches=False)
                            for slot, axis in enumerate(axes):
                                nrm[where, axis] = new[:, slot]

    # Wheel Track & Camber
    if (shape.track_front != 0.0 or shape.track_rear != 0.0
            or shape.camber_front != 0.0 or shape.camber_rear != 0.0):
        unit = max(1e-9, shape.scale)
        for part in model.parts:
            if part.kind not in GUARDED_KINDS:
                continue
            idx = part.vertex_indices()
            if len(idx) == 0:
                continue
            centre_lat = float(pos[idx][:, frame.lat].mean())
            side = 1.0 if centre_lat >= frame.centre_lat else -1.0
            fore = float(pos[idx][:, frame.fore].mean())
            is_front = abs(fore - frame.hub_fore_front) <= \
                abs(fore - frame.hub_fore_rear)
            push = (shape.track_front if is_front else shape.track_rear) * unit
            camber_deg = shape.camber_front if is_front else shape.camber_rear

            if camber_deg != 0.0:
                # Negative camber tilts top of wheel inward toward centreline
                ang = math.radians(camber_deg) * side
                ca, sa = math.cos(ang), math.sin(ang)
                hub_l = frame.centre_lat + side * frame.hub_lat
                hub_u = frame.hub_up
                dl = pos[idx, frame.lat] - hub_l
                du = pos[idx, frame.up] - hub_u
                pos[idx, frame.lat] = hub_l + dl * ca + du * sa
                pos[idx, frame.up] = hub_u - dl * sa + du * ca
                if getattr(model, "normals_per_vertex", False) and len(nrm):
                    # one normal per vertex (.kn5): turn them with the wheel
                    nl = nrm[idx, frame.lat].copy()
                    nu = nrm[idx, frame.up].copy()
                    nrm[idx, frame.lat] = nl * ca + nu * sa
                    nrm[idx, frame.up] = -nl * sa + nu * ca

            if push != 0.0:
                pos[idx, frame.lat] += side * push

            if push != 0.0 or camber_deg != 0.0:
                result.tracked += 1

    if size_active(shape):
        _apply_size(model, frame, shape, pos, nrm)

    # Overall body lift: everything except the wheels and brakes moves up
    if shape.body_lift != 0.0:
        lift = shape.body_lift * max(1e-9, shape.scale)
        body = np.ones(len(pos), dtype=bool)
        for part in model.parts:
            if part.kind in GUARDED_KINDS:
                body[part.vertex_indices()] = False
        pos[body, frame.up] += lift

    lo2, hi2 = pos.min(axis=0), pos.max(axis=0)
    result.width_after = float(hi2[frame.lat] - lo2[frame.lat])
    return result


def size_active(shape: Shape) -> bool:
    return any(abs(v - 1.0) > 1e-4 for v in (
        shape.size_length, shape.size_width, shape.size_height,
        shape.wheel_scale))


def size_pivot(frame: CarFrame):
    """Car-space point the car is resized about: its centreline, the floor
    (so it stays on the ground) and midway between the axles."""
    return np.array([frame.centre_lat, frame.floor_up,
                     (frame.hub_fore_front + frame.hub_fore_rear) * 0.5])


def size_point(frame: CarFrame, shape: Shape, lat, up, fore):
    """Where a car-space point goes when the car is resized."""
    piv = size_pivot(frame)
    s = (shape.size_width, shape.size_height, shape.size_length)
    return tuple(piv[k] + (v - piv[k]) * s[k]
                 for k, v in enumerate((lat, up, fore)))


def _apply_size(model, frame, shape, pos, nrm) -> None:
    """Resize the car's body, and - separately - the wheels.

    Everything away from the wheels is scaled about size_pivot.  The wheels
    and brakes are not touched by the car's size, and neither are the
    fenders around them: inside each fender region the bodywork stays put,
    blending into the scaled body at the region's edge.  wheel_scale alone
    resizes the wheels (rims and tyres) about their hubs."""
    axes = [frame.lat, frame.up, frame.fore]
    car = pos[:, axes]
    s = np.array([shape.size_width, shape.size_height, shape.size_length])
    piv = size_pivot(frame)
    scaled = piv + (car - piv) * s
    field = Field(shape, frame)
    hubs = np.array([h[:3] for h in field.hubs])
    radii = np.array([field.radius_front if h[4] else field.radius_rear
                      for h in field.hubs])
    # The wheels stay where they are whatever the car's size, and the
    # fenders stay with them; only the rest of the body is resized.
    moves = np.zeros_like(hubs)

    gear = np.zeros(len(pos), dtype=bool)
    for part in model.parts:
        if part.kind in GUARDED_KINDS:
            gear[part.vertex_indices()] = True

    # body: scaled, except inside the fender regions
    dist = np.linalg.norm(car[:, None, :] - hubs[None, :, :], axis=2)
    near = np.argmin(dist / radii[None, :], axis=1)
    r = dist[np.arange(len(car)), near] / radii[near]
    w = np.clip((1.0 - r) / 0.3, 0.0, 1.0)              # 1 inside 70 %
    w = w * w * (3.0 - 2.0 * w)
    body = ~gear
    new = car.copy()
    new[body] = (scaled[body] * (1.0 - w[body, None])
                 + (car[body] + moves[near[body]]) * w[body, None])

    # running gear: rigid with its hub, wheels resized about it
    for part in model.parts:
        if part.kind not in GUARDED_KINDS:
            continue
        idx = part.vertex_indices()
        if len(idx) == 0:
            continue
        c = car[idx].mean(axis=0)
        k = int(np.argmin(np.linalg.norm(hubs - c, axis=1)))
        hub = hubs[k]
        if part.kind == "wheel" and abs(shape.wheel_scale - 1.0) > 1e-4:
            new[idx] = hub + (car[idx] - hub) * shape.wheel_scale + moves[k]
        else:
            new[idx] = car[idx] + moves[k]

    for slot, axis in enumerate(axes):
        pos[:, axis] = new[:, slot]

    # normals of the stretched body tilt with the stretch
    if np.allclose(s, 1.0) or nrm is None or not len(nrm):
        return
    if getattr(model, "normals_per_vertex", False) and len(nrm) == len(pos):
        n = nrm[:, axes]
        bent = n / s
        n2 = n * w[:, None] + bent * (1.0 - w[:, None])
        n2[gear] = n[gear]
    else:                       # .obj: normals are shared, stretch them all
        n2 = nrm[:, axes] / s
    length = np.linalg.norm(n2, axis=1)
    ok = length > 1e-12
    n2[ok] /= length[ok, None]
    for slot, axis in enumerate(axes):
        nrm[:, axis] = n2[:, slot]


def delta_at(delta, idx, want):
    order = np.searchsorted(idx, want)
    order = np.clip(order, 0, len(idx) - 1)
    found = idx[order] == want
    out = np.zeros((len(want), 3))
    out[found] = delta[order[found]]
    return out


def _normal_indices(model: ObjModel, parts, vertex_mask):
    pairs_n, pairs_v = [], []
    for part in parts:
        if part.tri_n is None or not len(part.tri_n):
            continue
        flat_n = part.tri_n.reshape(-1)
        flat_v = part.tri_v.reshape(-1)
        good = (flat_n >= 0) & vertex_mask[flat_v]
        if good.any():
            pairs_n.append(flat_n[good])
            pairs_v.append(flat_v[good])
        for poly in part.polys:
            for vi, _ti, ni in poly:
                if ni >= 0 and vertex_mask[vi]:
                    pairs_n.append(np.array([ni], dtype=np.int32))
                    pairs_v.append(np.array([vi], dtype=np.int32))
    if not pairs_n:
        return None
    flat_n = np.concatenate(pairs_n)
    flat_v = np.concatenate(pairs_v)
    uniq, first = np.unique(flat_n, return_index=True)
    return uniq, flat_v[first]


# --------------------------------------------------------------------------
# paint: colour, pattern and finish
# --------------------------------------------------------------------------

PATTERNS = ("Solid", "Carbon", "Speckle", "Diagonal", "Hex",
            "Checker", "Argyle", "Diamond", "Grid", "Ribs",
            "Forged", "Camo", "Dots", "Waves", "Chevron", "Scales",
            "Stripes", "Tiger")
PATTERN_SIZE = 512

FINISHES = (
    {"key": "matte", "name": "Matte carbon", "color": (0.09, 0.09, 0.11),
     "pattern": 1, "contrast": 0.30, "gloss": 0.25, "metal": 0.15},
    {"key": "gloss", "name": "Gloss carbon", "color": (0.10, 0.10, 0.12),
     "pattern": 1, "contrast": 0.42, "gloss": 0.95, "metal": 0.45},
    {"key": "brushed", "name": "Brushed", "color": (0.55, 0.57, 0.60),
     "pattern": 3, "contrast": 0.22, "gloss": 0.60, "metal": 0.90},
)

SWATCHES = (("Black", (0.05, 0.05, 0.06)), ("Carbon", (0.11, 0.11, 0.13)),
            ("Silver", (0.62, 0.64, 0.67)), ("Red", (0.62, 0.05, 0.06)),
            ("Blue", (0.06, 0.16, 0.55)), ("Gold", (0.72, 0.56, 0.14)),
            ("Primer", (0.38, 0.33, 0.30)), ("White", (0.90, 0.90, 0.92)))


@dataclass
class Paint:
    on: bool = False
    color: tuple = (0.10, 0.10, 0.11)
    pattern: int = 0
    scale: float = 0.00
    contrast: float = 0.35
    gloss: float = 0.45
    metal: float = 0.20
    glow: float = 0.00


def finish_numbers(paint: Paint) -> dict:
    g = min(1.0, max(0.0, paint.gloss))
    m = min(1.0, max(0.0, paint.metal))
    specular = 0.05 + 1.60 * g * (0.40 + 0.60 * m)
    exponent = 2.0 + 248.0 * g * g
    ambient = 0.45 * (1.0 - m * 0.80)
    diffuse = 0.75 * (1.0 - m * 0.75)
    return {"Ka": ambient, "Kd": diffuse, "Ks": min(1.0, specular),
            "Ns": exponent}


def material_lines(paint: Paint, texture: str = "") -> list:
    nums = finish_numbers(paint)
    r, g, b = paint.color
    lines = ["# %s %s - painted" % (APP_NAME, APP_VER),
             "Ka %.3f %.3f %.3f" % (nums["Ka"] * r, nums["Ka"] * g,
                                    nums["Ka"] * b),
             "Kd %.3f %.3f %.3f" % (r, g, b),
             "Ks %.3f %.3f %.3f" % (nums["Ks"], nums["Ks"], nums["Ks"]),
             "Ns %.3f" % max(1.0, min(1000.0, nums["Ns"])),
             "illum 2"]
    if paint.glow > 0.0:
        lines.append("Ke %.3f %.3f %.3f" % (r * paint.glow, g * paint.glow,
                                            b * paint.glow))
    if texture:
        lines.append("map_Kd %s" % texture)
    return lines


def pattern_image(paint: Paint, size: int = PATTERN_SIZE):
    if _Image is None or paint.pattern <= 0 or paint.contrast <= 0.0001:
        return None
    sc = max(0.25, min(8.0, 1.0 + paint.scale))
    ct = max(0.0, min(1.0, paint.contrast))
    r, g, b = paint.color

    def mix(channel, amount):
        return int(round(255 * min(1.0, max(0.0, channel + amount))))

    base = (mix(r, 0), mix(g, 0), mix(b, 0))
    high = (int(round(255 * min(1.0, r + (1.0 - r) * ct))),
            int(round(255 * min(1.0, g + (1.0 - g) * ct))),
            int(round(255 * min(1.0, b + (1.0 - b) * ct))))
    low = (int(round(255 * max(0.0, r * (1.0 - min(0.95, ct))))),
           int(round(255 * max(0.0, g * (1.0 - min(0.95, ct))))),
           int(round(255 * max(0.0, b * (1.0 - min(0.95, ct))))))

    image = _Image.new("RGB", (size, size), base)
    draw = _ImageDraw.Draw(image)
    step = max(4, int(32 / sc))
    mode = paint.pattern

    if mode == 1:
        for y in range(0, size + step, step):
            for x in range(0, size + step, step):
                alt = ((x // step) + (y // step)) % 2 == 0
                draw.rectangle([x, y, x + step // 2, y + step],
                               fill=high if alt else low)
                draw.rectangle([x + step // 2, y, x + step, y + step],
                               fill=low if alt else high)
    elif mode == 2:
        for y in range(0, size + step, step):
            for x in range(0, size + step, step):
                h = math.fmod(abs(math.sin(x * 12.9898 + y * 78.233)
                                  * 43758.5453), 1.0)
                col = high if h > 0.55 else (low if h < 0.35 else base)
                draw.rectangle([x, y, x + int(step * 0.9),
                                y + int(step * 0.7)], fill=col)
    elif mode == 3:
        band = max(4, step)
        for i in range(-size, size * 2, band * 2):
            draw.line([(i, 0), (i + size, size)], fill=high,
                      width=max(1, int(band * 0.75)))
            draw.line([(i + band, 0), (i + band + size, size)], fill=low,
                      width=max(1, int(band * 0.45)))
    elif mode == 4:
        rad = max(4, step * 0.65)
        dx = rad * 1.5
        dy = rad * 1.732
        row = 0
        y = 0.0
        while y <= size + dy:
            off = (row % 2) * (dx * 0.5)
            x = -dx
            while x <= size + dx:
                draw.regular_polygon((x + off, y, rad * 0.85), 6,
                                     outline=high, fill=None)
                draw.regular_polygon((x + off, y, max(2.0, rad * 0.35)), 6,
                                     fill=low)
                x += dx
            y += dy
            row += 1
    elif mode == 5:
        for y in range(0, size + step, step):
            for x in range(0, size + step, step):
                even = ((x // step) + (y // step)) % 2 == 0
                draw.rectangle([x, y, x + step, y + step],
                               fill=high if even else low)
    elif mode == 6:
        band = max(4, step)
        for i in range(-size, size * 2, band * 2):
            draw.line([(i, 0), (i + size, size)], fill=high,
                      width=max(1, int(band * 0.55)))
            draw.line([(i + size, 0), (i, size)], fill=low,
                      width=max(1, int(band * 0.55)))
    elif mode == 7:
        half = max(6, step)
        for y in range(-half, size + half, half * 2):
            for x in range(-half, size + half, half * 2):
                draw.polygon([(x, y - half), (x + half, y), (x, y + half),
                              (x - half, y)], outline=high)
                draw.ellipse([x - half * 0.22, y - half * 0.22,
                              x + half * 0.22, y + half * 0.22], fill=low)
    elif mode == 8:
        cell = max(6, step)
        for p in range(0, size + cell, cell):
            draw.line([(p, 0), (p, size)], fill=high, width=2)
            draw.line([(0, p), (size, p)], fill=low, width=2)
    elif mode >= 10:
        _new_pattern(draw, mode, size, step, base, high, low)
    else:
        row_step = max(8, step)
        for y in range(0, size + row_step, row_step):
            for x in range(0, size + row_step, row_step):
                amp = math.sin((x / size) * math.pi * 6 + y * 0.05)
                draw.rectangle([x, y, x + row_step,
                                y + int(row_step * 0.65)],
                               fill=high if amp >= 0 else low)
    return image


def _new_pattern(draw, mode, size, step, base, high, low):
    """Patterns 10 and up: Forged, Camo, Dots, Waves, Chevron, Scales,
    Stripes, Tiger.  Fixed seeds, so a pattern looks the same every time."""
    import random as _random
    rng = _random.Random(1000 + mode)

    def mid(a, b, t=0.5):
        return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

    if mode == 10:                      # Forged carbon: chopped flakes
        for _ in range(int((size / max(4, step)) ** 2 * 3)):
            cx, cy = rng.uniform(0, size), rng.uniform(0, size)
            r = rng.uniform(step * 0.6, step * 1.8)
            pts = [(cx + r * math.cos(a) * rng.uniform(0.5, 1.2),
                    cy + r * math.sin(a) * rng.uniform(0.3, 1.0))
                   for a in [i * 2 * math.pi / 5 + rng.uniform(0, 0.8)
                             for i in range(5)]]
            draw.polygon(pts, fill=mid(low, high, rng.random()))
    elif mode == 11:                    # Camo: three-tone blobs
        tones = (low, mid(base, high, 0.5), mid(low, base, 0.5))
        for _ in range(int((size / max(4, step)) ** 2 * 0.6) + 12):
            cx, cy = rng.uniform(0, size), rng.uniform(0, size)
            rx, ry = rng.uniform(step, step * 3), rng.uniform(step * 0.7, step * 2)
            draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry],
                         fill=rng.choice(tones))
    elif mode == 12:                    # Polka dots, staggered rows
        cell = max(8, step * 1.5)
        row = 0
        y = 0.0
        while y <= size + cell:
            off = (row % 2) * cell * 0.5
            x = -cell + off
            while x <= size + cell:
                r = cell * 0.3
                draw.ellipse([x - r, y - r, x + r, y + r], fill=high)
                x += cell
            y += cell
            row += 1
    elif mode == 13:                    # Waves
        band = max(6, step)
        for y0 in range(-band, size + band, band):
            pts = [(x, y0 + math.sin(x / size * math.pi * 4) * band * 0.6)
                   for x in range(0, size + 8, 8)]
            draw.line(pts, fill=high if (y0 // band) % 2 else low,
                      width=max(2, band // 2))
    elif mode == 14:                    # Chevron zigzags
        band = max(6, step)
        for y0 in range(-band * 2, size + band * 2, band):
            pts = [(x, y0 + (band if (x // band) % 2 else 0))
                   for x in range(0, size + band, band)]
            draw.line(pts, fill=high if (y0 // band) % 2 else low,
                      width=max(2, band // 3))
    elif mode == 15:                    # Scales: overlapping half-rings
        r = max(6, step)
        rows = list(range(-r, size + r, r))
        for i, y in enumerate(rows):
            off = (i % 2) * r
            for x in range(-2 * r + off, size + 2 * r, 2 * r):
                draw.ellipse([x - r, y - r, x + r, y + r], fill=base,
                             outline=high, width=max(1, r // 6))
                draw.arc([x - r * 0.7, y - r * 0.7, x + r * 0.7, y + r * 0.7],
                         200, 340, fill=low, width=max(1, r // 8))
    elif mode == 16:                    # Racing stripes
        w = size * 0.14
        for cx in (size * 0.38, size * 0.62):
            draw.rectangle([cx - w / 2, 0, cx + w / 2, size], fill=high)
            for edge in (cx - w / 2 - w * 0.12, cx + w / 2 + w * 0.12):
                draw.line([(edge, 0), (edge, size)], fill=low,
                          width=max(2, int(w * 0.06)))
    else:                               # Tiger stripes
        for _ in range(int(size / max(4, step)) * 2):
            x0 = rng.uniform(-size * 0.1, size * 1.1)
            y0 = rng.uniform(0, size)
            length = rng.uniform(step * 3, step * 8)
            ang = rng.uniform(-0.5, 0.5) + math.pi / 2
            pts = []
            for k in range(12):
                t = k / 11.0
                wob = math.sin(t * math.pi * 2 + rng.random()) * step * 0.6
                pts.append((x0 + math.cos(ang) * length * t + wob,
                            y0 + math.sin(ang) * length * t))
            draw.line(pts, fill=low, width=max(2, int(step * 0.5)))


def build_paint(model: ObjModel, paint: Paint, parts,
                texture_name: str = "") -> dict:
    if not paint.on:
        return {}
    out = {}
    for part in parts:
        if not part.selected or not part.material:
            continue
        out[part.material] = material_lines(paint, texture_name)
    return out


# --------------------------------------------------------------------------
# 144 Hz GPU Mesh Deformation & Shaded Viewport (ModernGL)
# --------------------------------------------------------------------------

_DEFORM_TF_VERT = """
#version 330
in vec3 in_pos;
in vec3 in_nrm;
in float in_kind;    // 0.0 = unselected, 1.0 = selected body, 2.0 = wheel/brake

uniform ivec3 u_axes;         // (lat, up, fore)
uniform float u_active;       // 1.0 if field active else 0.0
uniform vec2 u_radius;        // (rad_front, rad_rear)
uniform vec3 u_curve_f;       // (cx, cy, cz) front scaled
uniform vec3 u_curve_r;       // (cx, cy, cz) rear scaled
uniform float u_lip_roll;     // arch lip roll scaled
uniform float u_arch_crown;   // 0..1 upper crown bias
uniform vec4 u_hubs[4];       // (lat, up, fore, side) [0,1=front; 2,3=rear]

uniform int u_door_on;
uniform vec4 u_door;          // (lo, hi, span_inv, amount)
uniform float u_door_guard_inv;

uniform vec2 u_skirt;         // (skirt_out, skirt_drop) scaled
uniform vec2 u_lip;           // (lip_ext, lip_drop) scaled
uniform float u_diffuser;     // diffuser_tuck scaled
uniform float u_roof_chop;    // roof_chop scaled
uniform vec4 u_bounds;        // (floor_up, roof_up, nose_fore, tail_fore)
uniform float u_unit;         // scale (units per metre)

uniform float u_centre_lat;
uniform vec2 u_track;         // (track_front, track_rear) scaled
uniform vec2 u_camber;        // (camber_front_rad, camber_rear_rad)
uniform float u_hub_lat;
uniform float u_hub_up;
uniform float u_hub_fore_front;
uniform float u_hub_fore_rear;
uniform float u_recalc_nrm;
uniform float u_eps;
uniform float u_skirt_guard;

out vec3 out_pos;
out vec3 out_nrm;
out float out_kind;

float smooth5(float t) {
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0);
}

float skirt_zone(vec3 car) {
    // the side-skirt strip: low bodywork between the wheels (Field.skirt_zone)
    if (u_skirt_guard < 0.5) return 0.0;
    float wheel_r = max(0.10 * u_unit, u_hub_up - u_bounds.x);
    float lo_f = min(u_hub_fore_front, u_hub_fore_rear) + wheel_r * 1.05;
    float hi_f = max(u_hub_fore_front, u_hub_fore_rear) - wheel_r * 1.05;
    if (hi_f <= lo_f) return 0.0;
    float ramp = 0.15 * u_unit;
    float fw = smooth5(clamp((car.z - lo_f) / ramp, 0.0, 1.0))
             * smooth5(clamp((hi_f - car.z) / ramp, 0.0, 1.0));
    float top = u_bounds.x + wheel_r;
    float hw = smooth5(clamp((top - car.y) / (0.05 * u_unit), 0.0, 1.0));
    return fw * hw;
}

vec3 eval_delta(vec3 car, bool arches) {
    vec3 d = vec3(0.0);
    if (u_active < 0.5) return d;
    float keep = 1.0 - skirt_zone(car);

    // 1. Wheel arches (front & rear) - not on the side skirts
    for (int i = 0; i < (arches ? 4 : 0); ++i) {
        bool is_front = (i < 2);
        float rad = is_front ? u_radius.x : u_radius.y;
        float core = rad * 0.5;
        float span_inv = 1.0 / max(1e-6, rad - core);
        vec3 curve = is_front ? u_curve_f : u_curve_r;

        vec3 diff = car - u_hubs[i].xyz;
        if (abs(diff.x) < rad && abs(diff.y) < rad && abs(diff.z) < rad) {
            float r = length(diff);
            if (r < rad) {
                float w = 1.0;
                if (r > core) {
                    float t = clamp(1.0 - (r - core) * span_inv, 0.0, 1.0);
                    w = smooth5(t);
                }
                if (u_arch_crown > 0.0) {
                    float ct = clamp((diff.y + rad * 0.25) / (rad * 0.75), 0.0, 1.0);
                    float cw = (1.0 - u_arch_crown) + u_arch_crown * smooth5(ct);
                    w *= cw;
                }
                w *= keep;
                d.x += u_hubs[i].w * curve.x * w;
                d.y += curve.y * w;
                d.z += curve.z * w;

                if (u_lip_roll != 0.0 && r > rad * 0.35 && r < rad * 0.78 && diff.y > -rad * 0.15) {
                    float ul = clamp((r - rad * 0.35) / (rad * 0.43), 0.0, 1.0);
                    float wl = 4.0 * smooth5(ul) * smooth5(1.0 - ul);
                    d.x -= u_hubs[i].w * u_lip_roll * wl;
                    d.y += abs(u_lip_roll) * 0.65 * wl;
                }
            }
        }
    }

    // 2. Door shrink & side skirts
    if (u_door_on == 1 && car.z > u_door.x && car.z < u_door.y) {
        float u = (car.z - u_door.x) * u_door.z;
        float wz = 4.0 * smooth5(u) * smooth5(1.0 - u);
        float lx = car.x - u_centre_lat;
        float sgn = (lx >= 0.0) ? 1.0 : -1.0;

        if (u_door.w != 0.0) {
            float g = clamp(abs(lx) * u_door_guard_inv, 0.0, 1.0);
            g = (g >= 1.0) ? 1.0 : smooth5(g);
            d.x -= sgn * u_door.w * wz * g;
        }

        if (u_skirt.x != 0.0 || u_skirt.y != 0.0) {
            float sill_top = max(u_bounds.x + 0.05 * u_unit, u_hub_up * 0.95);
            float sill_span = max(0.05 * u_unit, sill_top - u_bounds.x);
            float low_t = clamp(1.0 - (car.y - u_bounds.x) / sill_span, 0.0, 1.0);
            float side_t = clamp((abs(lx) - 0.35 * u_unit) / (0.40 * u_unit), 0.0, 1.0);
            float w_skirt = wz * smooth5(low_t) * smooth5(side_t);
            d.x += sgn * u_skirt.x * w_skirt;
            d.y -= u_skirt.y * w_skirt;
        }
    }

    float fsign = (u_bounds.z >= u_bounds.w) ? 1.0 : -1.0;

    // 3. Front splitter / lip
    if (u_lip.x != 0.0 || u_lip.y != 0.0) {
        float nose_dist = (u_bounds.z - car.z) * fsign;
        float lip_len = 0.55 * u_unit;
        float lip_top = max(u_bounds.x + 0.05 * u_unit, u_hub_up * 0.85);
        float lip_h = max(0.05 * u_unit, lip_top - u_bounds.x);
        if (nose_dist >= -0.05 * u_unit && nose_dist < lip_len && car.y < lip_top) {
            float wf = smooth5(clamp(1.0 - max(0.0, nose_dist) / lip_len, 0.0, 1.0));
            float wh = smooth5(clamp(1.0 - (car.y - u_bounds.x) / lip_h, 0.0, 1.0));
            float w_lip = wf * wh;
            d.z += fsign * u_lip.x * w_lip;
            d.y -= u_lip.y * w_lip;
        }
    }

    // 4. Rear diffuser / bumper tuck
    if (u_diffuser != 0.0) {
        float tail_dist = (car.z - u_bounds.w) * fsign;
        float diff_len = 0.60 * u_unit;
        float diff_top = max(u_bounds.x + 0.08 * u_unit, u_hub_up * 1.15);
        float diff_h = max(0.08 * u_unit, diff_top - u_bounds.x);
        if (tail_dist >= -0.05 * u_unit && tail_dist < diff_len && car.y < diff_top) {
            float wr = smooth5(clamp(1.0 - max(0.0, tail_dist) / diff_len, 0.0, 1.0));
            float wh = smooth5(clamp(1.0 - (car.y - u_bounds.x) / diff_h, 0.0, 1.0));
            float w_diff = wr * wh;
            d.z += fsign * u_diffuser * w_diff;
            d.y += abs(u_diffuser) * 0.55 * w_diff;
        }
    }

    // 5. Roof chop
    if (u_roof_chop != 0.0) {
        float beltline = u_bounds.x + (u_bounds.y - u_bounds.x) * 0.58;
        float cabin_h = max(0.10 * u_unit, u_bounds.y - beltline);
        if (car.y > beltline) {
            float wu = smooth5(clamp((car.y - beltline) / cabin_h, 0.0, 1.0));
            d.y -= u_roof_chop * wu;
        }
    }

    return d;
}

float get_axis(vec3 v, int a) {
    return (a == 0) ? v.x : ((a == 1) ? v.y : v.z);
}

vec3 set_axis(vec3 v, int a, float val) {
    if (a == 0) v.x = val;
    else if (a == 1) v.y = val;
    else v.z = val;
    return v;
}

void main() {
    vec3 car = vec3(
        get_axis(in_pos, u_axes.x),
        get_axis(in_pos, u_axes.y),
        get_axis(in_pos, u_axes.z)
    );
    vec3 car_nrm = vec3(
        get_axis(in_nrm, u_axes.x),
        get_axis(in_nrm, u_axes.y),
        get_axis(in_nrm, u_axes.z)
    );

    vec3 moved_car = car;
    vec3 final_nrm = car_nrm;
    float kind = in_kind;

    if (in_kind > 1.5) {
        // Running gear (wheels/brakes): camber + track
        float side = (car.x >= u_centre_lat) ? 1.0 : -1.0;
        bool is_front = abs(car.z - u_hub_fore_front) <= abs(car.z - u_hub_fore_rear);
        float push = is_front ? u_track.x : u_track.y;
        float camb = is_front ? u_camber.x : u_camber.y;

        if (camb != 0.0) {
            float ang = camb * side;
            float ca = cos(ang);
            float sa = sin(ang);
            float hub_l = u_centre_lat + side * u_hub_lat;
            float dl = moved_car.x - hub_l;
            float du = moved_car.y - u_hub_up;
            moved_car.x = hub_l + dl * ca + du * sa;
            moved_car.y = u_hub_up - dl * sa + du * ca;

            float nl = final_nrm.x;
            float nu = final_nrm.y;
            final_nrm.x = nl * ca + nu * sa;
            final_nrm.y = -nl * sa + nu * ca;
        }
        moved_car.x += side * push;
    } else if (in_kind > 0.5) {
        // Selected bodywork (kind 1.1 = side skirt: no fender flares)
        bool arches = abs(in_kind - 1.1) > 0.05;
        vec3 d = eval_delta(car, arches);
        moved_car += d;
        if (any(notEqual(d, vec3(0.0)))) {
            kind = 1.5;
            if (u_recalc_nrm > 0.5) {
                float inv2h = 0.5 / u_eps;
                vec3 col0 = (eval_delta(car + vec3(u_eps, 0.0, 0.0), arches) - eval_delta(car - vec3(u_eps, 0.0, 0.0), arches)) * inv2h + vec3(1.0, 0.0, 0.0);
                vec3 col1 = (eval_delta(car + vec3(0.0, u_eps, 0.0), arches) - eval_delta(car - vec3(0.0, u_eps, 0.0), arches)) * inv2h + vec3(0.0, 1.0, 0.0);
                vec3 col2 = (eval_delta(car + vec3(0.0, 0.0, u_eps), arches) - eval_delta(car - vec3(0.0, 0.0, u_eps), arches)) * inv2h + vec3(0.0, 0.0, 1.0);

                mat3 cof;
                cof[0] = cross(col1, col2);
                cof[1] = cross(col2, col0);
                cof[2] = cross(col0, col1);
                vec3 nn = cof * car_nrm;
                float len = length(nn);
                if (len > 1e-7) final_nrm = nn / len;
            }
        } else {
            kind = in_kind; // ticked but not moved (still takes the paint)
        }
    }

    vec3 res_pos = in_pos;
    res_pos = set_axis(res_pos, u_axes.x, moved_car.x);
    res_pos = set_axis(res_pos, u_axes.y, moved_car.y);
    res_pos = set_axis(res_pos, u_axes.z, moved_car.z);

    vec3 res_nrm = in_nrm;
    res_nrm = set_axis(res_nrm, u_axes.x, final_nrm.x);
    res_nrm = set_axis(res_nrm, u_axes.y, final_nrm.y);
    res_nrm = set_axis(res_nrm, u_axes.z, final_nrm.z);

    out_pos = res_pos;
    out_nrm = res_nrm;
    out_kind = kind;
}
"""

_RENDER_VERT = """
#version 330
in vec3 in_pos;
in vec3 in_nrm;
in float in_kind;
in vec2 in_uv;

uniform mat4 u_mvp;
uniform mat3 u_view_nrm;
uniform ivec3 u_axes;         // (lat, up, fore)
uniform vec4 u_hubs[4];       // (lat, up, fore, side); 0,1 front, 2,3 rear
uniform vec2 u_radius;        // fender region radius (front, rear)

out vec3 v_nrm;
out float v_kind;
out vec2 v_uv;
out float v_arch;             // 1 inside a fender region, fading to 0

float axis_of(vec3 v, int a) {
    return (a == 0) ? v.x : ((a == 1) ? v.y : v.z);
}

void main() {
    gl_Position = u_mvp * vec4(in_pos, 1.0);
    v_nrm = u_view_nrm * in_nrm;
    v_kind = in_kind;
    v_uv = in_uv;
    vec3 car = vec3(axis_of(in_pos, u_axes.x), axis_of(in_pos, u_axes.y),
                    axis_of(in_pos, u_axes.z));
    float arch = 0.0;
    for (int i = 0; i < 4; ++i) {
        float rad = (i < 2) ? u_radius.x : u_radius.y;
        float r = length(car - u_hubs[i].xyz);
        arch = max(arch, 1.0 - smoothstep(rad * 0.8, rad, r));
    }
    v_arch = arch;
}
"""

_RENDER_FRAG = """
#version 330
in vec3 v_nrm;
in float v_kind;
in vec2 v_uv;
in float v_arch;

uniform vec3 u_light;
uniform int u_is_ghost;

uniform int u_paint_on;       // paint the ticked bodywork
uniform vec3 u_paint_col;
uniform int u_pat_on;         // pattern texture in use
uniform sampler2D u_pat;
uniform vec4 u_finish;        // (ambient, diffuse, specular, exponent)
uniform float u_glow;

out vec4 f_color;

void main() {
    if (u_is_ghost == 1) {
        f_color = vec4(0.24, 0.27, 0.34, 0.25);
        return;
    }
    vec3 n = normalize(v_nrm);
    float ndotl = max(dot(n, u_light), 0.0);
    float rim = max(dot(-n, u_light), 0.0) * 0.22;
    float shade = 0.22 + 0.78 * ndotl + rim;

    vec3 base = vec3(0.69, 0.71, 0.75);          // bodywork
    if (v_kind > 1.8) {
        base = vec3(0.59, 0.47, 0.67);           // running gear
    } else if (v_kind > 1.2) {
        base = vec3(0.38, 0.67, 0.96);           // displaced bodywork
    }
    vec3 plain = base * shade;

    if (u_paint_on == 1 && v_kind > 0.5 && v_kind < 1.8 && v_arch > 0.0) {
        // painted fenders: colour or pattern, with the paint's finish,
        // only inside the fender regions and faded at their edge
        vec3 col = u_paint_col;
        if (u_pat_on == 1) col = texture(u_pat, v_uv).rgb;
        vec3 h = normalize(u_light + vec3(0.0, 0.0, 1.0));
        float spec = pow(max(dot(n, h), 0.0), u_finish.w) * u_finish.z;
        vec3 lit = col * (u_finish.x + u_finish.y * 1.3 * ndotl + rim)
                 + vec3(spec) + col * u_glow;
        f_color = vec4(mix(plain, lit, v_arch), 1.0);
        return;
    }
    f_color = vec4(plain, 1.0);
}
"""

_LINE_VERT = """
#version 330
in vec3 in_pos;
uniform mat4 u_mvp;
void main() {
    gl_Position = u_mvp * vec4(in_pos, 1.0);
}
"""

_LINE_FRAG = """
#version 330
uniform vec3 u_color;
out vec4 f_color;
void main() {
    f_color = vec4(u_color, 1.0);
}
"""


# --------------------------------------------------------------------------
# exhaust flames in the 3D view
# --------------------------------------------------------------------------

_FLAME_VERT = """
#version 330
in vec3 in_pos;
in vec4 in_col;
uniform mat4 u_mvp;
out vec4 v_col;
void main() {
    gl_Position = u_mvp * vec4(in_pos, 1.0);
    v_col = in_col;
}
"""

_FLAME_FRAG = """
#version 330
in vec4 v_col;
out vec4 f_color;
void main() {
    f_color = v_col;
}
"""


def _read_flames_ini(path: str) -> list:
    """[{pos, dir, vstart, vend, lsize}] from an AC flames.ini (car units)."""
    try:
        with open(path, "r", encoding="latin-1") as fh:
            return _parse_flames_text(fh.read())
    except OSError:
        return []


def _flames_text_of_car(car_dir: str):
    """Text of the car's flames.ini: from data\\ when unpacked, else read
    in memory from data.acd (packed cars, nothing is written).  None if absent."""
    path = os.path.join(car_dir, "data", "flames.ini")
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="latin-1") as fh:
                return fh.read()
        except OSError:
            return None
    acd = os.path.join(car_dir, "data.acd")
    if not os.path.isfile(acd):
        return None
    try:
        import car_cloner
        files = car_cloner.read_acd(acd, os.path.basename(os.path.normpath(car_dir)))
    except Exception:
        return None
    raw = next((v for k, v in files.items()
                if k.replace("\\", "/").lower() == "flames.ini"), None)
    if raw is None:
        return None
    return raw.decode("latin-1") if isinstance(raw, bytes) else str(raw)


def _parse_flames_text(text: str) -> list:
    out, cur = [], None
    for raw in text.splitlines():
        line = raw.split(";")[0].split("//")[0].strip()
        if not line:
            continue
        if line.startswith("["):
            name = line.strip("[] ").upper()
            cur = ({"pos": (0.0, 0.3, -2.5), "dir": (0.0, 0.1, -1.0),
                    "vstart": 0.15, "vend": 0.05, "lsize": 0.3}
                   if re.fullmatch(r"FLAME_\d+", name) else None)
            if cur is not None:
                out.append(cur)
            continue
        if cur is None or "=" not in line:
            continue
        key, val = (s.strip() for s in line.split("=", 1))
        key = key.upper()
        try:
            if key in ("POSITION", "DIRECTION"):
                v = tuple(float(x) for x in val.split(","))[:3]
                if len(v) == 3:
                    cur["pos" if key == "POSITION" else "dir"] = v
            elif key == "VSIZE_START":
                cur["vstart"] = float(val)
            elif key == "VSIZE_END":
                cur["vend"] = float(val)
            elif key == "LSIZE":
                cur["lsize"] = float(val)
        except ValueError:
            pass
    return out


def flame_colour(car_dir: str):
    """The colour of the car's flame textures (texture/flames/*.dds): the
    alpha-weighted average, scaled so its brightest channel is full. This is
    what the studio's Flames tab writes, so the 3D view matches generated
    flames. None when there are no readable textures."""
    if _Image is None or np is None:
        return None
    folder = os.path.join(car_dir, "texture", "flames")
    total, weight = np.zeros(3), 0.0
    try:
        names = [n for n in os.listdir(folder) if n.lower().endswith(".dds")]
    except OSError:
        return None
    for n in names:
        try:
            with _Image.open(os.path.join(folder, n)) as im:
                a = np.asarray(im.convert("RGBA"), dtype=np.float64)
        except Exception:
            continue
        w = a[..., 3] / 255.0
        total += (a[..., :3] * w[..., None]).sum(axis=(0, 1))
        weight += float(w.sum())
    if weight <= 0:
        return None
    rgb = total / weight / 255.0
    return tuple(float(c) for c in rgb / max(1e-6, rgb.max()))


def load_flame_info(car_dir: str):
    """Flame positions / sizes and colour for a car, or None."""
    if not car_dir:
        return None
    text = _flames_text_of_car(car_dir)
    flames = _parse_flames_text(text) if text else []
    if not flames:
        return None
    return {"flames": flames,
            "rgb": flame_colour(car_dir) or (1.0, 0.55, 0.12)}


def flame_triangles(info: dict, frame, shape, unit: float, t: float,
                    axes_out=None):
    """Triangles (N,3 positions, N,4 colours) for every exhaust flame, in
    object space, so the flames follow the car's size, ride height and wheel
    stance edits: each flame's exit point goes through the same resize as the
    body, is lifted with it, and the flame's own width/length scale with the
    average car size and the model's unit scale."""
    s_fore = 1.0 if frame.nose_fore >= frame.tail_fore else -1.0

    def to_car(v):
        return (frame.centre_lat + frame.lat_sign * v[0], v[1], s_fore * v[2])

    size = (shape.size_width + shape.size_height + shape.size_length) / 3.0
    base_rgb = np.array(info["rgb"], dtype=np.float32)
    core_rgb = base_rgb * 0.4 + 0.6
    pos_out, col_out = [], []
    for i, f in enumerate(info["flames"]):
        lat, up, fore = to_car(f["pos"])
        lat, up, fore = size_point(frame, shape, lat * 1.0, up, fore)
        up += shape.body_lift * unit
        d = np.array([frame.lat_sign * f["dir"][0], f["dir"][1], s_fore * f["dir"][2]],
                     dtype=np.float64)
        n = np.linalg.norm(d)
        d = d / n if n > 1e-9 else np.array([0.0, 0.0, -s_fore])
        helper = np.array([0.0, 1.0, 0.0]) if abs(d[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        u = np.cross(d, helper)
        u /= np.linalg.norm(u)
        v = np.cross(d, u)
        flick = 0.82 + 0.18 * math.sin(t * 31.0 + i * 1.7) + 0.08 * math.sin(t * 77.0 + i)
        k = size * unit
        length = max(0.05, f["lsize"] * 2.5) * k * flick
        r0 = max(0.01, f["vstart"] * 0.5) * k
        r1 = max(0.005, f["vend"] * 0.5) * k * 1.6
        origin = np.array([lat, up, fore], dtype=np.float64)
        seg = 14
        for layer_len, layer_r, rgb, a0 in ((1.0, 1.0, base_rgb, 0.40),
                                            (0.62, 0.45, core_rgb, 0.85)):
            L = length * layer_len
            tip = origin + d * L
            ang = np.linspace(0.0, 2.0 * math.pi, seg + 1)
            ring0 = [origin + (u * math.cos(a) + v * math.sin(a)) * r0 * layer_r for a in ang]
            ring1 = [tip + (u * math.cos(a) + v * math.sin(a)) * r1 * layer_r * 0.3 for a in ang]
            mid = origin + d * (L * 0.45)
            ringm = [mid + (u * math.cos(a) + v * math.sin(a)) * (r0 + r1) * 0.5 * layer_r * 1.15
                     for a in ang]
            c0 = (rgb[0], rgb[1], rgb[2], a0)
            cm = (rgb[0], rgb[1], rgb[2], a0 * 0.55)
            c1 = (rgb[0], rgb[1], rgb[2], 0.0)
            for j in range(seg):
                for (pa, ca), (pb, cb), (pc, cc) in (
                        ((ring0[j], c0), (ring0[j + 1], c0), (ringm[j], cm)),
                        ((ring0[j + 1], c0), (ringm[j + 1], cm), (ringm[j], cm)),
                        ((ringm[j], cm), (ringm[j + 1], cm), (ring1[j], c1)),
                        ((ringm[j + 1], cm), (ring1[j + 1], c1), (ring1[j], c1))):
                    pos_out += [pa, pb, pc]
                    col_out += [ca, cb, cc]
    if not pos_out:
        return None, None
    pos = np.array(pos_out, dtype=np.float32)
    # car space (lat, up, fore) -> object axes
    axes = axes_out or (frame.lat, frame.up, frame.fore)
    obj = np.zeros_like(pos)
    obj[:, axes[0]] = pos[:, 0]
    obj[:, axes[1]] = pos[:, 1]
    obj[:, axes[2]] = pos[:, 2]
    return obj, np.array(col_out, dtype=np.float32)


class GpuViewport(_OpenGLFrame if _OpenGLFrame is not None else object):
    """Hardware-accelerated 144 Hz OpenGL viewport with GPU vertex deformation."""

    def __init__(self, master, app, **kw):
        super().__init__(master, **kw)
        self.app = app
        self.ctx = None
        self.tf_prog = None
        self.prog = None
        self.line_prog = None

        self.vbo_src = None
        self.vbo_dst = None
        self.ibo = None
        self.vbo_uv = None
        self.pat_tex = None
        self._pat_key = None

        self.tf_vao = None
        self.vao = None
        self.ghost_vao = None
        self.src_data = None
        self.vertex_count = 0
        self.index_count = 0
        self.animate = 0

    def initgl(self):
        if self.ctx is None:
            self.ctx = _mgl.create_context()
            self.tf_prog = self.ctx.program(
                vertex_shader=_DEFORM_TF_VERT,
                varyings=["out_pos", "out_nrm", "out_kind"]
            )
            self.prog = self.ctx.program(
                vertex_shader=_RENDER_VERT,
                fragment_shader=_RENDER_FRAG
            )
            self.line_prog = self.ctx.program(
                vertex_shader=_LINE_VERT,
                fragment_shader=_LINE_FRAG
            )
            self.flame_prog = self.ctx.program(
                vertex_shader=_FLAME_VERT,
                fragment_shader=_FLAME_FRAG
            )
            self.ctx.enable(_mgl.DEPTH_TEST)
            self.ctx.enable(_mgl.BLEND)
            self.ctx.blend_func = _mgl.SRC_ALPHA, _mgl.ONE_MINUS_SRC_ALPHA
            if self.app.model is not None:
                self.upload_model(self.app.model)
                self.deform_gpu()

    def upload_model(self, model: ObjModel):
        if self.ctx is None:
            return
        chunks = []
        for part in model.parts:
            if part.tri_v is not None and len(part.tri_v):
                chunks.append(part.tri_v)
            for poly in part.polys:
                for i in range(1, len(poly) - 1):
                    chunks.append(np.array([[poly[0][0], poly[i][0],
                                             poly[i + 1][0]]], dtype=np.int32))
        if not chunks:
            self.index_count = 0
            return

        tri_v = np.ascontiguousarray(np.concatenate(chunks), dtype=np.int32)
        self.index_count = tri_v.size
        self.vertex_count = len(model.pos)

        pos_f32 = np.ascontiguousarray(model.pos, dtype=np.float32)
        nrm_f32 = np.ascontiguousarray(
            _vertex_normals(model, model.nrm)
            if (model.nrm is not None and len(model.nrm))
            else self._compute_smooth_normals(pos_f32, tri_v),
            dtype=np.float32
        )
        kind_f32 = self._build_kind_array(model).reshape(-1, 1)

        self.src_data = np.ascontiguousarray(
            np.hstack([pos_f32, nrm_f32, kind_f32]), dtype=np.float32
        )

        for buf in (self.vbo_src, self.vbo_dst, self.ibo, self.vbo_uv,
                    self.tf_vao, self.vao, self.ghost_vao):
            if buf is not None:
                buf.release()

        raw_bytes = self.src_data.tobytes()
        self.vbo_src = self.ctx.buffer(raw_bytes)
        self.vbo_dst = self.ctx.buffer(raw_bytes)
        self.ibo = self.ctx.buffer(tri_v.tobytes())
        self.vbo_uv = self.ctx.buffer(_vertex_uvs(model).tobytes())

        self.tf_vao = self.ctx.vertex_array(
            self.tf_prog,
            [(self.vbo_src, "3f 3f 1f", "in_pos", "in_nrm", "in_kind")]
        )
        self.vao = self.ctx.vertex_array(
            self.prog,
            [(self.vbo_dst, "3f 3f 1f", "in_pos", "in_nrm", "in_kind"),
             (self.vbo_uv, "2f", "in_uv")],
            index_buffer=self.ibo
        )
        self.ghost_vao = self.ctx.vertex_array(
            self.prog,
            [(self.vbo_src, "3f 3f 1f", "in_pos", "in_nrm", "in_kind"),
             (self.vbo_uv, "2f", "in_uv")],
            index_buffer=self.ibo
        )

    def update_paint(self):
        """Send the Paint tab's colour, finish and pattern to the shader."""
        if self.ctx is None or self.prog is None:
            return
        paint = self.app.paint
        p = self.prog
        frame = self.app.frame
        field = Field(self.app.shape, frame)
        p["u_axes"].value = (frame.lat, frame.up, frame.fore)
        p["u_radius"].value = (float(field.radius_front),
                               float(field.radius_rear))
        hubs = np.zeros((4, 4), dtype=np.float32)
        for i, (hl, hu, hf, side, _front) in enumerate(field.hubs[:4]):
            hubs[i] = (hl, hu, hf, side)
        p["u_hubs"].write(hubs.tobytes())
        p["u_paint_on"].value = 1 if paint.on else 0
        p["u_paint_col"].value = tuple(float(c) for c in paint.color[:3])
        nums = finish_numbers(paint)
        p["u_finish"].value = (float(nums["Ka"]), float(nums["Kd"]),
                               float(min(1.0, nums["Ks"])),
                               float(max(1.0, nums["Ns"])))
        p["u_glow"].value = float(max(0.0, paint.glow))
        key = (paint.pattern, round(paint.scale, 3), round(paint.contrast, 3),
               tuple(round(c, 3) for c in paint.color[:3]))
        if paint.on and key != self._pat_key:
            self._pat_key = key
            image = pattern_image(paint)
            if self.pat_tex is not None:
                self.pat_tex.release()
                self.pat_tex = None
            if image is not None:
                data = image.convert("RGB").transpose(
                    _Image.FLIP_TOP_BOTTOM).tobytes()
                self.pat_tex = self.ctx.texture(image.size, 3, data)
                self.pat_tex.build_mipmaps()
                self.pat_tex.repeat_x = True
                self.pat_tex.repeat_y = True
        use_pat = paint.on and self.pat_tex is not None and paint.pattern > 0
        p["u_pat_on"].value = 1 if use_pat else 0
        if use_pat:
            self.pat_tex.use(location=0)
            p["u_pat"].value = 0

    def _build_kind_array(self, model: ObjModel):
        kind = np.zeros(len(model.pos), dtype=np.float32)
        for part in model.parts:
            idx = part.vertex_indices()
            if len(idx) == 0:
                continue
            if part.kind in GUARDED_KINDS and self.app.shape.guard_wheels:
                kind[idx] = 2.0
            elif part.selected:
                # 1.1 marks a side skirt: the shader skips the fender flares
                skirt = self.app.shape.guard_skirts and is_skirt(part)
                kind[idx] = np.maximum(kind[idx], 1.1 if skirt else 1.0)
        return np.ascontiguousarray(kind, dtype=np.float32)

    def update_selection_mask(self):
        if self.ctx is None or self.app.model is None or self.src_data is None:
            return
        self.src_data[:, 6] = self._build_kind_array(self.app.model)
        self.vbo_src.write(self.src_data.tobytes())

    def _compute_smooth_normals(self, pos_f32, tri_v):
        v0 = pos_f32[tri_v[:, 0]]
        v1 = pos_f32[tri_v[:, 1]]
        v2 = pos_f32[tri_v[:, 2]]
        fn = np.cross(v1 - v0, v2 - v0)
        vn = np.zeros_like(pos_f32)
        np.add.at(vn, tri_v[:, 0], fn)
        np.add.at(vn, tri_v[:, 1], fn)
        np.add.at(vn, tri_v[:, 2], fn)
        lens = np.linalg.norm(vn, axis=1, keepdims=True)
        np.divide(vn, np.maximum(lens, 1e-9), out=vn)
        return vn

    def deform_gpu(self):
        if self.ctx is None or self.vertex_count == 0 or self.app.model is None:
            return
        shape = self.app.shape
        frame = self.app.frame
        field = Field(shape, frame)

        if shape.rigid_parts or size_active(shape) or shape.body_lift != 0.0:
            # resizing, body lift and whole-part moves run on the CPU
            res = apply_shape(self.app.model, frame, shape)
            self.app.result = res
            dst = self.src_data.copy()
            dst[:, 0:3] = res.pos.astype(np.float32)
            if res.nrm is not None and len(res.nrm) == len(dst):
                dst[:, 3:6] = res.nrm.astype(np.float32)
            kind = dst[:, 6]
            kind[(res.moved_mask) & (kind < 1.8)] = 1.5
            self.vbo_dst.write(np.ascontiguousarray(dst, dtype=np.float32).tobytes())
            return

        p = self.tf_prog
        p["u_axes"].value = (frame.lat, frame.up, frame.fore)
        p["u_active"].value = 1.0 if field.active else 0.0
        p["u_radius"].value = (float(field.radius_front), float(field.radius_rear))
        p["u_curve_f"].value = tuple(float(c) for c in field.curve_front)
        p["u_curve_r"].value = tuple(float(c) for c in field.curve_rear)
        p["u_lip_roll"].value = float(field.lip_roll)
        p["u_arch_crown"].value = float(field.arch_crown)

        hubs_arr = np.zeros((4, 4), dtype=np.float32)
        for i, (hl, hu, hf, side, _fr) in enumerate(field.hubs[:4]):
            hubs_arr[i] = (hl, hu, hf, side)
        p["u_hubs"].write(hubs_arr.tobytes())

        if field.door is not None:
            p["u_door_on"].value = 1
            p["u_door"].value = (
                float(field.door["lo"]),
                float(field.door["hi"]),
                float(field.door["span_inv"]),
                float(field.door["amount"])
            )
            p["u_door_guard_inv"].value = float(field.door["guard_inv"])
        else:
            p["u_door_on"].value = 0
            p["u_door"].value = (0.0, 0.0, 0.0, 0.0)
            p["u_door_guard_inv"].value = 1.0

        unit = max(1e-9, shape.scale)
        p["u_skirt"].value = (float(field.skirt_out), float(field.skirt_drop))
        p["u_lip"].value = (float(field.lip_ext), float(field.lip_drop))
        p["u_diffuser"].value = float(field.diffuser_tuck)
        p["u_roof_chop"].value = float(field.roof_chop)
        p["u_bounds"].value = (float(frame.floor_up), float(frame.roof_up),
                               float(frame.nose_fore), float(frame.tail_fore))
        p["u_unit"].value = float(unit)

        p["u_centre_lat"].value = float(frame.centre_lat)
        p["u_track"].value = (float(shape.track_front * unit),
                              float(shape.track_rear * unit))
        p["u_camber"].value = (float(math.radians(shape.camber_front)),
                               float(math.radians(shape.camber_rear)))
        p["u_hub_lat"].value = float(frame.hub_lat)
        p["u_hub_up"].value = float(frame.hub_up)
        p["u_hub_fore_front"].value = float(frame.hub_fore_front)
        p["u_hub_fore_rear"].value = float(frame.hub_fore_rear)
        p["u_recalc_nrm"].value = 1.0 if shape.recalc_normals else 0.0
        p["u_eps"].value = float(0.004 * unit)
        p["u_skirt_guard"].value = 1.0 if shape.guard_skirts else 0.0

        self.ctx.enable(_mgl.RASTERIZER_DISCARD)
        self.tf_vao.transform(
            self.vbo_dst,
            mode=_mgl.POINTS,
            vertices=self.vertex_count
        )
        self.ctx.disable(_mgl.RASTERIZER_DISCARD)

    def redraw(self):
        if self.ctx is None:
            return
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        self.ctx.viewport = (0, 0, w, h)
        self.ctx.clear(0.078, 0.086, 0.102, 1.0)

        if self.index_count == 0 or self.app.model is None:
            return

        frame = self.app.frame
        prev = self.app.preview
        pos = self.app.model.pos
        axes = (frame.lat, frame.up, frame.fore)

        centre_car = np.array([
            frame.centre_lat,
            (pos[:, frame.up].min() + pos[:, frame.up].max()) * 0.5,
            (frame.hub_fore_front + frame.hub_fore_rear) * 0.5
        ], dtype=np.float32)
        centre_obj = np.zeros(3, dtype=np.float32)
        centre_obj[axes[0]] = centre_car[0]
        centre_obj[axes[1]] = centre_car[1]
        centre_obj[axes[2]] = centre_car[2]

        span = float(max(pos[:, axes].max(axis=0) - pos[:, axes].min(axis=0)).max())
        span = max(1e-6, span)

        perm = np.zeros((3, 3), dtype=np.float32)
        perm[0, axes[0]] = 1.0
        perm[1, axes[1]] = 1.0
        perm[2, axes[2]] = 1.0

        view3 = prev.view_matrix().astype(np.float32) @ perm
        scale = (min(w, h) * 0.82 / span) * prev.zoom
        sx = (2.0 * scale) / w
        sy = (2.0 * scale) / h
        sz = 1.0 / (span * 4.0)

        mvp = np.eye(4, dtype=np.float32)
        mvp[0, :3] = view3[0] * sx
        mvp[1, :3] = view3[1] * sy
        mvp[2, :3] = -view3[2] * sz
        t = -view3 @ centre_obj
        mvp[0, 3] = t[0] * sx + (2.0 * prev.pan[0]) / w
        mvp[1, 3] = t[1] * sy - (2.0 * prev.pan[1]) / h
        mvp[2, 3] = -t[2] * sz

        light = np.array([-0.35, 0.62, 0.70], dtype=np.float32)
        light /= np.linalg.norm(light)

        self.prog["u_mvp"].write(mvp.T.tobytes())
        self.prog["u_view_nrm"].write(view3.T.tobytes())
        self.prog["u_light"].write(light.tobytes())
        self.update_paint()

        self.prog["u_is_ghost"].value = 0
        self.vao.render(_mgl.TRIANGLES)

        if prev.ghost:
            self.ctx.depth_mask = False
            self.prog["u_is_ghost"].value = 1
            self.ghost_vao.render(_mgl.TRIANGLES)
            self.ctx.depth_mask = True

        if prev.show_region:
            self._draw_regions(mvp, axes, span)

        if getattr(self.app, "flames_on", False):
            try:
                self._draw_flames(mvp)
            except Exception:
                traceback.print_exc()
                self.app.flames_on = False

    def _draw_flames(self, mvp):
        info = self.app.current_flame_info()
        if not info or getattr(self, "flame_prog", None) is None:
            return
        shape = self.app.shape
        pos, col = flame_triangles(info, self.app.frame, shape,
                                   max(1e-9, shape.scale), time.perf_counter())
        if pos is None:
            return
        data = np.hstack([pos, col]).astype(np.float32)
        vbo = self.ctx.buffer(data.tobytes())
        vao = self.ctx.vertex_array(self.flame_prog, [(vbo, "3f 4f", "in_pos", "in_col")])
        self.flame_prog["u_mvp"].write(mvp.T.tobytes())
        self.ctx.depth_mask = False
        self.ctx.blend_func = _mgl.SRC_ALPHA, _mgl.ONE
        vao.render(_mgl.TRIANGLES)
        self.ctx.blend_func = _mgl.SRC_ALPHA, _mgl.ONE_MINUS_SRC_ALPHA
        self.ctx.depth_mask = True
        vao.release()
        vbo.release()

    def _draw_regions(self, mvp, axes, span):
        field = Field(self.app.shape, self.app.frame)
        if not field.hubs:
            return
        seg = 48
        ang = np.linspace(0.0, 2.0 * np.pi, seg, endpoint=False, dtype=np.float32)
        ca, sa = np.cos(ang), np.sin(ang)
        self.line_prog["u_mvp"].write(mvp.T.tobytes())

        for hub_lat, hub_up, hub_fore, _side, is_front in field.hubs:
            col = (0.27, 0.59, 0.78) if is_front else (0.75, 0.51, 0.27)
            base_rad = field.radius_front if is_front else field.radius_rear
            for rad, mul in ((base_rad, 1.0), (base_rad * 0.5, 0.55)):
                self.line_prog["u_color"].value = (col[0] * mul, col[1] * mul, col[2] * mul)
                for plane in (0, 1):
                    ring = np.zeros((seg, 3), dtype=np.float32)
                    ring[:, axes[0]] = hub_lat + (ca * rad if plane == 1 else 0.0)
                    ring[:, axes[1]] = hub_up + (ca * rad if plane == 0 else 0.0)
                    ring[:, axes[2]] = hub_fore + sa * rad
                    vbo = self.ctx.buffer(ring.tobytes())
                    vao = self.ctx.simple_vertex_array(self.line_prog, vbo, "in_pos")
                    vao.render(_mgl.LINE_LOOP)
                    vao.release()
                    vbo.release()

        if field.door is not None:
            self.line_prog["u_color"].value = (0.94, 0.78, 0.35)
            for z in (field.door["lo"], field.door["hi"]):
                seg_pts = np.zeros((2, 3), dtype=np.float32)
                seg_pts[0, axes[0]] = self.app.frame.centre_lat - span * 0.1
                seg_pts[1, axes[0]] = self.app.frame.centre_lat + span * 0.1
                seg_pts[:, axes[1]] = self.app.frame.hub_up
                seg_pts[:, axes[2]] = z
                vbo = self.ctx.buffer(seg_pts.tobytes())
                vao = self.ctx.simple_vertex_array(self.line_prog, vbo, "in_pos")
                vao.render(_mgl.LINES)
                vao.release()
                vbo.release()


# --------------------------------------------------------------------------
# CPU fallback preview
# --------------------------------------------------------------------------

class Preview:
    def __init__(self, points: int = 150000):
        self.budget = points
        self.tri = None
        self.bary = None
        self.kind = None
        self.yaw = 40.0
        self.pitch = 12.0
        self.zoom = 1.0
        self.pan = [0.0, 0.0]
        self.ghost = True
        self.show_region = True

    def rebuild(self, model: ObjModel):
        if _mgl is not None:
            return
        chunks, kinds = [], []
        for part in model.parts:
            if part.tri_v is None or not len(part.tri_v):
                continue
            chunks.append(part.tri_v)
            kinds.append(np.full(len(part.tri_v),
                                 2 if part.kind in GUARDED_KINDS else 0,
                                 dtype=np.uint8))
        if not chunks:
            self.tri = self.bary = self.kind = None
            return
        tris = np.concatenate(chunks)
        tri_kind = np.concatenate(kinds)

        a = model.pos[tris[:, 0]]
        area = 0.5 * np.linalg.norm(
            np.cross(model.pos[tris[:, 1]] - a, model.pos[tris[:, 2]] - a),
            axis=1)
        total = float(area.sum())
        if total <= 0:
            pick = np.arange(len(tris))
        else:
            cumulative = np.cumsum(area) / total
            rng = np.random.default_rng(7)
            count = int(min(self.budget, max(40000, len(tris) * 2)))
            pick = np.searchsorted(cumulative, rng.random(count))
            pick = np.clip(pick, 0, len(tris) - 1)
            pick = np.concatenate([pick, np.arange(len(tris))])

        rng = np.random.default_rng(11)
        u = rng.random(len(pick))
        v = rng.random(len(pick))
        over = u + v > 1.0
        u[over] = 1.0 - u[over]
        v[over] = 1.0 - v[over]
        self.tri = tris[pick]
        self.bary = np.stack([1.0 - u - v, u, v], axis=1)
        self.kind = tri_kind[pick]

    def refresh_kinds(self, model: ObjModel):
        self.rebuild(model)

    def points(self, pos):
        return (pos[self.tri[:, 0]] * self.bary[:, 0, None]
                + pos[self.tri[:, 1]] * self.bary[:, 1, None]
                + pos[self.tri[:, 2]] * self.bary[:, 2, None])

    def face_normals(self, pos):
        a = pos[self.tri[:, 0]]
        out = np.cross(pos[self.tri[:, 1]] - a, pos[self.tri[:, 2]] - a)
        length = np.linalg.norm(out, axis=1)
        good = length > 1e-12
        out[good] /= length[good, None]
        return out

    def view_matrix(self):
        yaw = math.radians(self.yaw)
        pitch = math.radians(self.pitch)
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        return np.array([
            [cy, 0.0, -sy],
            [-sp * sy, cp, -sp * cy],
            [cp * sy, sp, cp * cy],
        ])

    def render(self, model, frame, pos, nrm, width, height, field=None,
               base_pos=None, moved=None, supersample=2):
        """Draw the car. Everything inside is done at supersample times the
        asked-for size and averaged down at the end: points land between
        pixels instead of on them, which is what stops the car looking like
        television snow."""
        if _Image is None or self.tri is None:
            return None
        want = (width, height)
        scale_up = max(1, int(supersample))
        width, height = width * scale_up, height * scale_up
        axes = (frame.lat, frame.up, frame.fore)
        pts = self.points(pos)[:, axes]
        normals = self.face_normals(pos)[:, axes]
        centre = np.array([frame.centre_lat,
                           (pos[:, frame.up].min() + pos[:, frame.up].max())
                           * 0.5,
                           (frame.hub_fore_front + frame.hub_fore_rear) * 0.5])
        span = float(max(pos[:, axes].max(axis=0)
                         - pos[:, axes].min(axis=0)).max())
        span = max(1e-6, span)

        view = self.view_matrix()
        scale = (min(width, height) * 0.82 / span) * self.zoom
        half = np.array([width * 0.5 + self.pan[0],
                         height * 0.5 + self.pan[1]])

        def project(points):
            local = (points - centre) @ view.T
            sx = half[0] + local[:, 0] * scale
            sy = half[1] - local[:, 1] * scale
            return sx, sy, local[:, 2]

        image = np.zeros((height, width, 3), dtype=np.uint8)
        image[:, :] = (20, 22, 26)

        if self.ghost and base_pos is not None:
            gx, gy, _gz = project(self.points(base_pos)[:, axes])
            on = (gx >= 0) & (gx < width) & (gy >= 0) & (gy < height)
            image[gy[on].astype(np.int32), gx[on].astype(np.int32)] = (46, 50, 60)

        sx, sy, sz = project(pts)
        on = (sx >= 0) & (sx < width) & (sy >= 0) & (sy < height)
        vn = normals @ view.T
        on &= vn[:, 2] > 0.0
        if not on.any():
            return _Image.fromarray(image).resize(want, _Image.BILINEAR)

        px = sx[on].astype(np.int32)
        py = sy[on].astype(np.int32)
        pz = sz[on]
        kinds = self.kind[on].astype(np.int64)
        if moved is not None:
            hot = moved[self.tri].any(axis=1)[on]
            kinds = np.where(hot & (kinds != 2), 1, kinds)

        light = np.array([-0.35, 0.62, 0.70])
        light /= np.linalg.norm(light)
        shade = 0.34 + 0.66 * np.clip(vn[on] @ light, 0.0, 1.0)

        palette = np.array([[176, 182, 192], [96, 172, 245], [150, 120, 170]],
                           dtype=np.float64)
        colour = (palette[kinds] * shade[:, None]).astype(np.uint8)

        order = np.argsort(pz)
        px, py, colour = px[order], py[order], colour[order]
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            image[np.clip(py + dy, 0, height - 1),
                  np.clip(px + dx, 0, width - 1)] = colour

        picture = _Image.fromarray(image)
        if picture.size != want:
            picture = picture.resize(want, _Image.BILINEAR)
        return picture


_NORMAL_CACHE = {}


def _vertex_uvs(model) -> "np.ndarray":
    """One UV per vertex (float32, N x 2) for texturing the preview.  A .kn5
    already has them; a .obj indexes UVs per face corner, so each vertex
    takes the UV of a corner that uses it."""
    out = np.zeros((len(model.pos), 2), dtype=np.float32)
    uv = model.uv
    if uv is None or not len(uv):
        return out
    if getattr(model, "normals_per_vertex", False) and len(uv) == len(out):
        out[:] = uv
        return out
    for part in model.parts:
        if part.tri_t is not None and len(part.tri_t):
            flat_v = part.tri_v.reshape(-1)
            flat_t = part.tri_t.reshape(-1)
            good = (flat_t >= 0) & (flat_t < len(uv))
            out[flat_v[good]] = uv[flat_t[good]]
        for poly in part.polys:
            for vi, ti, _ni in poly:
                if 0 <= ti < len(uv):
                    out[vi] = uv[ti]
    return out


def _vertex_normals(model: ObjModel, nrm):
    cached = _NORMAL_CACHE.get(id(model))
    if cached is not None and len(cached) == len(model.pos):
        return cached
    out = np.zeros((len(model.pos), 3))
    if getattr(model, "normals_per_vertex", False) and len(nrm) == len(out):
        out[:] = nrm
        parts = ()
    else:
        parts = model.parts
    for part in parts:
        if part.tri_n is None or not len(part.tri_n):
            continue
        flat_v = part.tri_v.reshape(-1)
        flat_n = part.tri_n.reshape(-1)
        good = flat_n >= 0
        np.add.at(out, flat_v[good], nrm[flat_n[good]])
    length = np.linalg.norm(out, axis=1)
    good = length > 1e-9
    out[good] /= length[good, None]
    out[~good] = (0.0, 1.0, 0.0)
    _NORMAL_CACHE.clear()
    _NORMAL_CACHE[id(model)] = out
    return out


# --------------------------------------------------------------------------
# window (144 Hz loop)
# --------------------------------------------------------------------------

def build_gui(parent, preload: str = "", standalone: bool = True):
    """Build the lab into `parent` and return the app object.

    `parent` is the Tk root when the lab has a window of its own, or a frame
    - the Widebody tab of the AC Car Studio window - when it runs inside the
    skin studio.  Every ttk style the lab sets starts with "Wb.", so sharing
    a window never restyles the paint side, nor the paint side this one."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    CHECKED = "☑"
    UNCHECKED = "☐"

    def _button(master, **kw):
        kw.setdefault("style", "Wb.TButton")
        return ttk.Button(master, **kw)

    def _check(master, **kw):
        kw.setdefault("style", "Wb.TCheckbutton")
        return ttk.Checkbutton(master, **kw)

    def _scale(master, **kw):
        kw.setdefault("style", "Wb.Horizontal.TScale")
        return ttk.Scale(master, **kw)

    def _sep(master, **kw):
        kw.setdefault("style", "Wb.TSeparator")
        return ttk.Separator(master, **kw)

    class App:
        def __init__(self, root, standalone=True):
            self.root = root
            self.standalone = standalone
            self.model = None
            self.frame = CarFrame()
            self.shape = Shape()
            self.paint = Paint()
            self.preview = Preview()
            self.result = None
            self.photo = None
            self.queue = queue.Queue()
            self.worker = None
            self.mesh_dirty = False
            self.selection_dirty = False
            self.view_dirty = False
            self.stats_dirty = False
            self.flames_on = True
            self._flame_cache = (0.0, None, None)   # (checked at, key, info)
            self._flame_anim = 0.0
            self.drag = None
            self.item_to_part = {}
            self.part_to_item = {}
            self.use_gpu = False
            self._fps_ema = 144.0
            self._last_tick = time.perf_counter()
            # the car picked on the paint side of AC Car Studio
            self.car_dir = ""
            self.car_label = ""
            self._auto_car = None       # car folder the loaded model belongs to
            self._load_car = None       # ... and the one being loaded
            self._failed_car = None     # a car whose model would not load
            self._loading = False
            self._exporting = False
            self._was_visible = False

            if standalone:
                root.title("%s %s" % (APP_NAME, APP_VER))
                root.geometry("1400x960")
                root.minsize(1100, 700)
                root.configure(bg=BG)
            self._build_style()
            self._build_widgets()
            self.root.after(6, self._tick_144hz)
            if preload:
                self.root.after(80, lambda: self.load(preload))

        def _build_style(self):
            style = ttk.Style(self.root)
            if self.standalone:
                # The window is the lab's own, so it sets the theme and the
                # defaults every widget starts from.  Inside AC Car Studio
                # the skin studio has already done that for the window.
                try:
                    style.theme_use("clam")
                except Exception:
                    pass
                style.configure(".", background=BG, foreground=FG,
                                fieldbackground=BG2, bordercolor=BG3,
                                lightcolor=BG3, darkcolor=BG)
                style.configure("TFrame", background=BG)
                style.configure("TLabel", background=BG, foreground=FG)
                style.configure("TEntry", fieldbackground=BG2, foreground=FG,
                                insertcolor=FG, borderwidth=0)
                style.configure("TCombobox", fieldbackground=BG2,
                                foreground=FG, background=BG3, arrowcolor=FG)

            # The lab's own looks, all named "Wb.*".
            edges = {"bordercolor": BG3, "lightcolor": BG3, "darkcolor": BG}
            style.configure("Wb.Dim.TLabel", background=BG, foreground=FG_DIM)
            style.configure("Wb.Head.TLabel", background=BG, foreground=FG,
                            font=("Segoe UI Semibold", 11))
            style.configure("Wb.Title.TLabel", background=BG,
                            foreground=ACCENT,
                            font=("Segoe UI Semibold", 15))
            style.configure("Wb.Good.TLabel", background=BG, foreground=OK_C)
            style.configure("Wb.Warn.TLabel", background=BG,
                            foreground=WARN_C)
            style.configure("Wb.TButton", background=BG3, foreground=FG,
                            borderwidth=0, focusthickness=0, padding=(10, 5),
                            **edges)
            style.map("Wb.TButton",
                      background=[("active", "#323744"), ("disabled", BG2)],
                      foreground=[("disabled", FG_DIM)])
            style.configure("Wb.Accent.TButton", background=ACCENT,
                            foreground="#06121f", borderwidth=0,
                            focusthickness=0,
                            font=("Segoe UI Semibold", 10), padding=(14, 7),
                            **edges)
            style.map("Wb.Accent.TButton",
                      background=[("active", "#66b6ff"), ("disabled", BG3)],
                      foreground=[("disabled", FG_DIM)])
            style.configure("Wb.Yellow.TButton", background="#f5cc0d",
                            foreground="#1b1500", borderwidth=0,
                            focusthickness=0,
                            font=("Segoe UI Semibold", 10), padding=(12, 6),
                            **edges)
            style.map("Wb.Yellow.TButton",
                      background=[("active", "#ffe34d"), ("disabled", BG3)],
                      foreground=[("disabled", FG_DIM)])
            style.configure("Wb.Treeview", background=BG2,
                            fieldbackground=BG2, foreground=FG,
                            borderwidth=0, rowheight=21)
            style.configure("Wb.Treeview.Heading", background=BG3,
                            foreground=FG_DIM, borderwidth=0,
                            font=("Segoe UI", 9))
            style.map("Wb.Treeview", background=[("selected", "#2d4663")],
                      foreground=[("selected", FG)])
            style.configure("Wb.TCheckbutton", background=BG, foreground=FG)
            style.map("Wb.TCheckbutton", background=[("active", BG)],
                      foreground=[("disabled", FG_DIM)])
            style.configure("Wb.TNotebook", background=BG, borderwidth=0)
            style.configure("Wb.TNotebook.Tab", background=BG2,
                            foreground=FG_DIM, padding=(10, 6), borderwidth=0)
            style.map("Wb.TNotebook.Tab",
                      background=[("selected", BG3)],
                      foreground=[("selected", FG)])
            style.configure("Wb.Horizontal.TScale", background=BG,
                            troughcolor=BG2, borderwidth=0, **edges)
            style.configure("Wb.Horizontal.TProgressbar", background=ACCENT,
                            troughcolor=BG2, borderwidth=0, thickness=6)
            style.configure("Wb.TSeparator", background=BG3)

        def dim(self, parent, text, **kw):
            label = ttk.Label(parent, text=text, style="Wb.Dim.TLabel",
                              wraplength=kw.pop("wrap", 320),
                              justify="left")
            label.pack(anchor="w", **kw)
            return label

        def slider(self, parent, label, lo, hi, getter, setter, fmt,
                   default=0.0, tip=""):
            holder = ttk.Frame(parent)
            holder.pack(fill="x", pady=(2, 0))
            text = ttk.Label(holder, text=fmt % getter(), style="Wb.Dim.TLabel")
            text.pack(anchor="w")
            var = tk.DoubleVar(value=getter())

            def changed(_value=None):
                setter(float(var.get()))
                if self.shape.link_axles:
                    self.shape.region_rear = self.shape.region
                    self.shape.rear_x = self.shape.curve_x
                    self.shape.rear_y = self.shape.curve_y
                    self.shape.rear_z = self.shape.curve_z
                text.configure(text=fmt % getter())
                self.schedule_redraw()

            def on_release(_event=None):
                if self.shape.link_axles:
                    self.refresh_sliders()
                self.stats_dirty = True

            scale = _scale(holder, from_=lo, to=hi, variable=var,
                              command=changed)
            scale.pack(fill="x")
            scale.bind("<ButtonRelease-1>", on_release, add="+")

            def reset(_event=None):
                var.set(default)
                changed()
                self.refresh_sliders()
                self.stats_dirty = True
                return "break"

            scale.bind("<Button-3>", reset)
            text.bind("<Button-3>", reset)
            entry = {"var": var, "text": text, "fmt": fmt, "getter": getter, "scale": scale}
            self.sliders.append(entry)
            if tip:
                self.tip(scale, tip)
            return entry

        def tip(self, widget, text):
            state = {"win": None}

            def enter(_event=None):
                if state["win"] is not None:
                    return
                x = widget.winfo_rootx() + 12
                y = widget.winfo_rooty() + widget.winfo_height() + 6
                win = tk.Toplevel(widget)
                win.wm_overrideredirect(True)
                win.wm_geometry("+%d+%d" % (x, y))
                tk.Label(win, text=text, bg=BG3, fg=FG, justify="left",
                         wraplength=320, padx=8, pady=6,
                         font=("Segoe UI", 9)).pack()
                state["win"] = win

            def leave(_event=None):
                if state["win"] is not None:
                    state["win"].destroy()
                    state["win"] = None

            widget.bind("<Enter>", enter)
            widget.bind("<Leave>", leave)

        def refresh_sliders(self):
            for entry in self.sliders:
                value = entry["getter"]()
                entry["var"].set(value)
                entry["text"].configure(text=entry["fmt"] % value)

        def _make_scrollable_tab(self, notebook, title):
            outer = ttk.Frame(notebook)
            notebook.add(outer, text=title)
            canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, borderwidth=0, width=335)
            sb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
            inner = ttk.Frame(canvas, padding=(10, 8))
            inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")
            canvas.configure(yscrollcommand=sb.set)
            canvas.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")

            def _on_configure(_e):
                canvas.configure(scrollregion=canvas.bbox("all"))

            def _on_canvas_cfg(e):
                canvas.itemconfigure(inner_id, width=e.width)

            inner.bind("<Configure>", _on_configure)
            canvas.bind("<Configure>", _on_canvas_cfg)

            def _on_wheel(e):
                canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

            canvas.bind("<Enter>", lambda _e: canvas.bind_all("<MouseWheel>", _on_wheel))
            canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))
            return inner

        def _build_widgets(self):
            root = self.root
            self.sliders = []

            top = ttk.Frame(root, padding=(14, 12, 14, 6))
            top.pack(fill="x")
            ttk.Label(top, text="Widebody Lab OBJ",
                      style="Wb.Title.TLabel").pack(side="left")
            self.car_info = None
            self.car_btn = None
            if self.standalone:
                ttk.Label(top, text="   144 Hz GPU fender, aero, stance & paint studio",
                          style="Wb.Dim.TLabel").pack(side="left", pady=(6, 0))
            else:
                # inside AC Car Studio: the car comes from the paint side
                self.car_info = ttk.Label(
                    top, text="   pick a car on the Paint & Livery tab",
                    style="Wb.Dim.TLabel")
                self.car_info.pack(side="left", pady=(6, 0))
            _button(top, text="Load .obj / .kn5",
                       command=self.browse_load).pack(side="right")
            if not self.standalone:
                self.car_btn = _button(top, text="Open the picked car",
                                       command=self.load_selected_car,
                                       state="disabled")
                self.car_btn.pack(side="right", padx=(0, 6))
            self.file_label = ttk.Label(top, text="no model loaded",
                                        style="Wb.Dim.TLabel")
            self.file_label.pack(side="right", padx=10)

            body = ttk.Frame(root)
            body.pack(fill="both", expand=True, padx=14)

            # left: the parts
            left = ttk.Frame(body)
            left.pack(side="left", fill="both", expand=False)
            left.configure(width=325)
            head = ttk.Frame(left)
            head.pack(fill="x")
            ttk.Label(head, text="Parts", style="Wb.Head.TLabel").pack(side="left")
            self.sel_label = ttk.Label(head, text="", style="Wb.Dim.TLabel")
            self.sel_label.pack(side="right")

            picks = ttk.Frame(left)
            picks.pack(fill="x", pady=(6, 4))
            _button(picks, text="Auto-pick the fenders",
                       style="Wb.Yellow.TButton",
                       command=self.auto_pick).pack(fill="x")
            row = ttk.Frame(left)
            row.pack(fill="x", pady=(4, 0))
            for text, command in (("All", lambda: self.set_all(True)),
                                  ("None", lambda: self.set_all(False)),
                                  ("Body", self.pick_body),
                                  ("Other side", self.mirror_pick)):
                _button(row, text=text, command=command,
                           width=9).pack(side="left", padx=(0, 3))
            row2 = ttk.Frame(left)
            row2.pack(fill="x", pady=(3, 6))
            for text, command in (("Front", lambda: self.pick_end(True)),
                                  ("Rear", lambda: self.pick_end(False)),
                                  ("Doors",
                                   lambda: self.pick_tokens(DOOR_TOKENS)),
                                  ("Bumpers",
                                   lambda: self.pick_tokens(BUMPER_TOKENS))):
                _button(row2, text=text, command=command,
                           width=9).pack(side="left", padx=(0, 3))

            tree_wrap = ttk.Frame(left)
            tree_wrap.pack(fill="both", expand=True)
            self.tree = ttk.Treeview(tree_wrap, style="Wb.Treeview",
                                     columns=("tris", "material",
                                                         "flags"),
                                     show="tree headings",
                                     selectmode="extended", height=18)
            self.tree.heading("#0", text="part")
            self.tree.heading("tris", text="tris")
            self.tree.heading("material", text="material")
            self.tree.heading("flags", text="")
            self.tree.column("#0", width=145, stretch=True)
            self.tree.column("tris", width=55, anchor="e", stretch=False)
            self.tree.column("material", width=105, stretch=False)
            self.tree.column("flags", width=42, stretch=False)
            self.tree.tag_configure("gear", foreground=GEAR_C)
            self.tree.tag_configure("locked", foreground="#6b7280")
            self.tree.pack(side="left", fill="both", expand=True)
            bar = ttk.Scrollbar(tree_wrap, orient="vertical",
                                command=self.tree.yview)
            bar.pack(side="right", fill="y")
            self.tree.configure(yscrollcommand=bar.set)
            self.tree.bind("<Button-1>", self.on_tree_click)
            self.tree.bind("<space>", self.on_tree_space)

            self.pick_label = ttk.Label(left, text="", style="Wb.Dim.TLabel",
                                        wraplength=315, justify="left")
            self.pick_label.pack(anchor="w", pady=(6, 0))

            # centre: the GPU preview
            centre = ttk.Frame(body, padding=(12, 0, 12, 0))
            centre.pack(side="left", fill="both", expand=True)
            view_row = ttk.Frame(centre)
            view_row.pack(fill="x")
            ttk.Label(view_row, text="Preview",
                      style="Wb.Head.TLabel").pack(side="left")
            for text, (yaw, pitch) in (("Side", (90, 2)),
                                       ("3/4", (40, 10)),
                                       ("Arch", (70, -2)),
                                       ("Front", (180, 8)),
                                       ("Top", (0, 82))):
                _button(view_row, text=text, width=6,
                           command=lambda y=yaw, p=pitch:
                           self.set_view(y, p)).pack(side="left", padx=(4, 0))
            self.ghost_var = tk.BooleanVar(value=True)
            _check(view_row, text="stock ghost",
                            variable=self.ghost_var,
                            command=self.toggle_ghost).pack(side="right")
            self.flames_var = tk.BooleanVar(value=True)
            _check(view_row, text="flames",
                   variable=self.flames_var,
                   command=self.toggle_flames).pack(side="right", padx=(0, 10))
            self.region_var = tk.BooleanVar(value=True)
            _check(view_row, text="region",
                            variable=self.region_var,
                            command=self.toggle_region).pack(side="right",
                                                             padx=(0, 10))

            if _mgl is not None and _OpenGLFrame is not None:
                self.canvas = GpuViewport(centre, self, bg="#14161a",
                                          highlightthickness=0, borderwidth=0)
                self.use_gpu = True
            else:
                self.canvas = tk.Canvas(centre, bg="#14161a",
                                        highlightthickness=0, borderwidth=0)
                self.use_gpu = False
            self.canvas.pack(fill="both", expand=True, pady=(6, 6))
            self.canvas.bind("<Configure>", lambda _e: self.schedule_view())
            self.canvas.bind("<ButtonPress-1>", self.on_drag_start)
            self.canvas.bind("<B1-Motion>", self.on_drag)
            self.canvas.bind("<ButtonPress-3>", self.on_pan_start)
            self.canvas.bind("<B3-Motion>", self.on_pan)
            self.canvas.bind("<MouseWheel>", self.on_wheel)
            self.canvas.bind("<Double-Button-1>", lambda _e: self.fit_view())

            self.read_label = ttk.Label(centre, text="", style="Wb.Good.TLabel",
                                        wraplength=560, justify="left")
            self.read_label.pack(anchor="w")

            # right: scrollable customization tabs
            right = ttk.Frame(body)
            right.pack(side="left", fill="y")
            right.configure(width=355)
            self.tabs = ttk.Notebook(right, style="Wb.TNotebook")
            self.tabs.pack(fill="both", expand=True)
            self.tab_shape = self._make_scrollable_tab(self.tabs, "Fenders")
            self.tab_aero = self._make_scrollable_tab(self.tabs, "Aero / Body")
            self.tab_paint = self._make_scrollable_tab(self.tabs, "Paint")
            self.tab_frame = self._make_scrollable_tab(self.tabs, "Hubs")
            self._build_shape_tab()
            self._build_aero_tab()
            self._build_paint_tab()
            self._build_frame_tab()

            # bottom: act and report
            action = ttk.Frame(root, padding=(14, 6, 14, 4))
            action.pack(fill="x")
            self.export_btn = _button(action, text="Export .obj",
                                         style="Wb.Accent.TButton",
                                         command=self.export)
            self.export_btn.pack(side="left")
            _button(action, text="Back to stock",
                       command=self.reset_all).pack(side="left", padx=8)
            self.progress = ttk.Progressbar(
                action, mode="determinate",
                style="Wb.Horizontal.TProgressbar")
            self.progress.pack(side="left", fill="x", expand=True,
                               padx=(10, 0))

            log_wrap = ttk.Frame(root, padding=(14, 0, 14, 10))
            log_wrap.pack(fill="x")
            self.log_box = tk.Text(log_wrap, height=5, bg=BG2, fg=FG,
                                   insertbackground=FG, highlightthickness=0,
                                   borderwidth=0, wrap="word",
                                   font=("Consolas", 9))
            self.log_box.pack(side="left", fill="both", expand=True)
            scroll = ttk.Scrollbar(log_wrap, orient="vertical",
                                   command=self.log_box.yview)
            scroll.pack(side="right", fill="y")
            self.log_box.configure(yscrollcommand=scroll.set, state="disabled")
            for tag, colour in (("ok", OK_C), ("warn", WARN_C),
                                ("err", ERR_C), ("dim", FG_DIM)):
                self.log_box.tag_configure(tag, foreground=colour)

            self.log("%s %s ready. Renderer: %s, numpy %s, Pillow %s."
                     % (APP_NAME, APP_VER,
                        "GPU OpenGL 144 Hz" if self.use_gpu else "CPU fallback (install moderngl pyopengltk for GPU)",
                        "available" if np is not None else "MISSING",
                        "available" if _Image is not None
                        else "missing"), "ok" if self.use_gpu else "warn")

        def _build_shape_tab(self):
            tab = self.tab_shape
            self.on_var = tk.BooleanVar(value=True)
            _check(tab, text="Fender & body edit on", variable=self.on_var,
                            command=self.toggle_on).pack(anchor="w")
            self.link_var = tk.BooleanVar(value=True)
            _check(tab, text="Link front & rear arches",
                            variable=self.link_var,
                            command=self.toggle_link).pack(anchor="w")
            self.guard_var = tk.BooleanVar(value=True)
            _check(tab, text="Leave wheels alone",
                            variable=self.guard_var,
                            command=self.toggle_guard).pack(anchor="w")
            self.normals_var = tk.BooleanVar(value=True)
            _check(tab, text="Recompute normals on moved vertices",
                            variable=self.normals_var,
                            command=self.toggle_normals).pack(anchor="w")
            self.rigid_var = tk.BooleanVar(value=False)
            _check(tab, text="Move whole parts instead of shaping",
                            variable=self.rigid_var,
                            command=self.toggle_rigid).pack(anchor="w")
            self.skirt_guard_var = tk.BooleanVar(value=True)
            skirt_box = _check(tab, text="Fenders leave the side skirts alone",
                               variable=self.skirt_guard_var,
                               command=self.toggle_skirt_guard)
            skirt_box.pack(anchor="w")
            self.tip(skirt_box, "The fender flares fade out on the low strip "
                                "between the wheels and on parts named "
                                "skirt / sill / rocker. The skirt sliders "
                                "on the Aero / Body tab still move them.")

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Presets")
            grid = ttk.Frame(tab)
            grid.pack(fill="x", pady=(2, 0))
            for index, preset in enumerate(PRESETS):
                _button(grid, text=preset["name"], width=14,
                           command=lambda p=preset: self.apply_preset(p)
                           ).grid(row=index // 2, column=index % 2, padx=2,
                                  pady=2, sticky="ew")
            grid.columnconfigure(0, weight=1)
            grid.columnconfigure(1, weight=1)
            self.preset_label = ttk.Label(tab, text="", style="Wb.Dim.TLabel",
                                          wraplength=310, justify="left")
            self.preset_label.pack(anchor="w", pady=(4, 0))

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Front Arches (or Both when linked)")
            self.slider(tab, "region", 0.150, 2.000,
                        lambda: self.shape.region,
                        self._set("region"), "Front region radius: %.3f m",
                        0.700)
            self.slider(tab, "x", -0.300, 0.600, lambda: self.shape.curve_x,
                        self._set("curve_x"), "Front X out / in: %+.3f m", 0.0)
            self.slider(tab, "y", -0.300, 0.400, lambda: self.shape.curve_y,
                        self._set("curve_y"), "Front Y up / down: %+.3f m", 0.0)
            self.slider(tab, "z", -0.400, 0.400, lambda: self.shape.curve_z,
                        self._set("curve_z"), "Front Z fore / aft: %+.3f m", 0.0)

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Rear Arches (uncheck Link above for staggered)")
            self.slider(tab, "region_rear", 0.150, 2.000,
                        lambda: self.shape.region_rear,
                        self._set_rear("region_rear"),
                        "Rear region radius: %.3f m", 0.700)
            self.slider(tab, "rear_x", -0.300, 0.600, lambda: self.shape.rear_x,
                        self._set_rear("rear_x"), "Rear X out / in: %+.3f m", 0.0)
            self.slider(tab, "rear_y", -0.300, 0.400, lambda: self.shape.rear_y,
                        self._set_rear("rear_y"), "Rear Y up / down: %+.3f m", 0.0)
            self.slider(tab, "rear_z", -0.400, 0.400, lambda: self.shape.rear_z,
                        self._set_rear("rear_z"), "Rear Z fore / aft: %+.3f m", 0.0)

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Arch Profile & Lip")
            self.slider(tab, "lip_roll", -0.050, 0.100,
                        lambda: self.shape.lip_roll,
                        self._set("lip_roll"), "Arch lip roll / tuck: %+.3f m", 0.0,
                        "Tucks the inner wheel-arch edge inward and upward for tyre clearance.")
            self.slider(tab, "arch_crown", 0.000, 1.000,
                        lambda: self.shape.arch_crown,
                        self._set("arch_crown"), "Upper arch crown bias: %.2f", 0.0,
                        "Concentrates flare on the top half of the arch rather than the lower bumper.")
            _button(tab, text="Zero all fender curves",
                       command=self.zero_curves).pack(fill="x", pady=(6, 0))

        def _build_aero_tab(self):
            tab = self.tab_aero
            self.dim(tab, "Door Waistline Tuck")
            self.slider(tab, "shrink", 0.000, 0.300, lambda: self.shape.shrink,
                        self._set("shrink"), "Pull doors inward: %.3f m", 0.0,
                        "Pulls flanks inward between the front and rear wheel arches.")
            self.slider(tab, "guard", 0.020, 0.600,
                        lambda: self.shape.shrink_guard,
                        self._set("shrink_guard"),
                        "Spare centreline: %.3f m", 0.250)
            self.door_label = ttk.Label(tab, text="", style="Wb.Dim.TLabel",
                                        wraplength=310, justify="left")
            self.door_label.pack(anchor="w", pady=(2, 0))

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Side Skirts & Rocker Sills")
            self.slider(tab, "skirt_out", -0.050, 0.200,
                        lambda: self.shape.skirt_out,
                        self._set("skirt_out"), "Skirt flare out: %+.3f m", 0.0)
            self.slider(tab, "skirt_drop", -0.050, 0.150,
                        lambda: self.shape.skirt_drop,
                        self._set("skirt_drop"), "Skirt drop down: %+.3f m", 0.0)

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Front Splitter & Rear Diffuser")
            self.slider(tab, "lip_ext", -0.050, 0.250,
                        lambda: self.shape.lip_ext,
                        self._set("lip_ext"), "Front lip forward: %+.3f m", 0.0)
            self.slider(tab, "lip_drop", -0.050, 0.150,
                        lambda: self.shape.lip_drop,
                        self._set("lip_drop"), "Front lip drop: %+.3f m", 0.0)
            self.slider(tab, "diffuser_tuck", -0.050, 0.200,
                        lambda: self.shape.diffuser_tuck,
                        self._set("diffuser_tuck"), "Rear diffuser tuck/rake: %+.3f m", 0.0)

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Roofline")
            self.slider(tab, "roof_chop", -0.050, 0.150,
                        lambda: self.shape.roof_chop,
                        self._set("roof_chop"), "Roof chop drop: %+.3f m", 0.0)

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Car Size (wheels and fenders stay as they are)")
            self.slider(tab, "size_length", 0.80, 1.25,
                        lambda: self.shape.size_length,
                        self._set("size_length"), "Length: %.3f x", 1.0)
            self.slider(tab, "size_width", 0.80, 1.25,
                        lambda: self.shape.size_width,
                        self._set("size_width"), "Width:  %.3f x", 1.0)
            self.slider(tab, "size_height", 0.80, 1.25,
                        lambda: self.shape.size_height,
                        self._set("size_height"), "Height: %.3f x", 1.0)
            self.dim(tab, "Right-click a slider to put it back to 1.000.",
                     pady=(0, 4))

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Body Lift (wheels and brakes stay where they are)")
            self.slider(tab, "body_lift", -0.100, 0.200,
                        lambda: self.shape.body_lift,
                        self._set("body_lift"), "Body lift: %+.3f m", 0.0,
                        "Raises the whole car body above the wheels. Visual "
                        "only: ride height in game comes from the car's "
                        "data/suspensions.ini.")
            self.dim(tab, "Right-click the slider to put it back to 0.000.",
                     pady=(0, 4))

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Wheel Size")
            self.slider(tab, "wheel_scale", 0.80, 1.30,
                        lambda: self.shape.wheel_scale,
                        self._set("wheel_scale"), "Wheel size: %.3f x", 1.0,
                        "Scales rims and tyres about their hubs. Visual "
                        "only: the tyre radius the physics uses is in the "
                        "car's data/tyres.ini.")
            self.dim(tab, "Right-click a slider to put it back to 1.000.",
                     pady=(0, 4))

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Wheel Track & Camber (for wheels in this model)")
            self.slider(tab, "trackf", -0.100, 0.300,
                        lambda: self.shape.track_front,
                        self._set("track_front"),
                        "Front track: %+.3f m per side", 0.0)
            self.slider(tab, "trackr", -0.100, 0.300,
                        lambda: self.shape.track_rear,
                        self._set("track_rear"),
                        "Rear track:  %+.3f m per side", 0.0)
            self.slider(tab, "camberf", -15.0, 5.0,
                        lambda: self.shape.camber_front,
                        self._set("camber_front"),
                        "Front camber: %+.1f deg", 0.0)
            self.slider(tab, "camberr", -15.0, 5.0,
                        lambda: self.shape.camber_rear,
                        self._set("camber_rear"),
                        "Rear camber:  %+.1f deg", 0.0)
            _button(tab, text="Match wheel track to arches",
                       command=self.match_arches).pack(fill="x", pady=(6, 0))

        def _build_paint_tab(self):
            tab = self.tab_paint
            self.paint_var = tk.BooleanVar(value=False)
            _check(tab, text="Paint the ticked parts",
                            variable=self.paint_var,
                            command=self.toggle_paint).pack(anchor="w")
            self.dim(tab, "A material covers a whole part, so this paints what "
                          "is ticked rather than only the arch region the "
                          "curves reach.", pady=(2, 6))

            self.swatch_canvas = tk.Canvas(tab, height=26, bg=BG,
                                           highlightthickness=0)
            self.swatch_canvas.pack(fill="x")
            self.swatch_boxes = []
            for index, (name, colour) in enumerate(SWATCHES):
                x = index * 36
                box = self.swatch_canvas.create_rectangle(
                    x, 2, x + 32, 24, fill=_hex(colour), outline=BG3)
                self.swatch_boxes.append((box, colour, name))
            self.swatch_canvas.bind("<Button-1>", self.on_swatch)

            self.colour_label = ttk.Label(tab, text="", style="Wb.Dim.TLabel")
            self.colour_label.pack(anchor="w", pady=(4, 0))
            rgb_row = ttk.Frame(tab)
            rgb_row.pack(fill="x")
            self.rgb_vars = []
            for index, name in enumerate(("R", "G", "B")):
                ttk.Label(rgb_row, text=name, style="Wb.Dim.TLabel").pack(
                    side="left")
                var = tk.DoubleVar(value=self.paint.color[index])
                scale = _scale(rgb_row, from_=0.0, to=1.0, variable=var,
                                  command=lambda _v: self.on_rgb())
                scale.pack(side="left", fill="x", expand=True, padx=(2, 8))
                self.rgb_vars.append(var)

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Pattern")
            self.pattern_var = tk.StringVar(value=PATTERNS[0])
            combo = ttk.Combobox(tab, textvariable=self.pattern_var,
                                 state="readonly", values=list(PATTERNS))
            combo.pack(fill="x", pady=(2, 0))
            combo.bind("<<ComboboxSelected>>", lambda _e: self.on_pattern())
            self.slider(tab, "patscale", -0.75, 7.00,
                        lambda: self.paint.scale, self._setp("scale"),
                        "Pattern scale: %+.2f", 0.0)
            self.slider(tab, "patcontrast", 0.00, 1.00,
                        lambda: self.paint.contrast, self._setp("contrast"),
                        "Pattern contrast: %.2f", 0.35)
            self.pattern_preview = tk.Canvas(tab, height=64, bg=BG2,
                                             highlightthickness=0)
            self.pattern_preview.pack(fill="x", pady=(6, 0))

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Finish")
            self.slider(tab, "gloss", 0.00, 1.00, lambda: self.paint.gloss,
                        self._setp("gloss"), "Gloss: %.2f", 0.45)
            self.slider(tab, "metal", 0.00, 1.00, lambda: self.paint.metal,
                        self._setp("metal"), "Metallic: %.2f", 0.20)
            self.slider(tab, "glow", 0.00, 3.00, lambda: self.paint.glow,
                        self._setp("glow"), "Glow: %.2f", 0.0)
            row = ttk.Frame(tab)
            row.pack(fill="x", pady=(6, 0))
            for finish in FINISHES:
                _button(row, text=finish["name"], width=11,
                           command=lambda f=finish: self.apply_finish(f)
                           ).pack(side="left", padx=(0, 3))

        def _build_frame_tab(self):
            tab = self.tab_frame
            self.dim(tab, "Where the wheels are. Taken from the wheel meshes "
                          "when the model still has them, and guessed from "
                          "the body's proportions when it does not.")
            self.frame_label = ttk.Label(tab, text="", style="Wb.Warn.TLabel",
                                         wraplength=310, justify="left")
            self.frame_label.pack(anchor="w", pady=(6, 6))

            self.slider(tab, "hublat", 0.30, 1.40,
                        lambda: self.frame.hub_lat,
                        self._setf("hub_lat"),
                        "Hub out from the centreline: %.3f m", 0.80)
            self.slider(tab, "hubup", -0.50, 1.50,
                        lambda: self.frame.hub_up, self._setf("hub_up"),
                        "Hub height: %.3f m", 0.32)
            self.slider(tab, "hubfront", -4.00, 4.00,
                        lambda: self.frame.hub_fore_front,
                        self._setf("hub_fore_front"),
                        "Front hub along the car: %+.3f m", 1.3)
            self.slider(tab, "hubrear", -4.00, 4.00,
                        lambda: self.frame.hub_fore_rear,
                        self._setf("hub_fore_rear"),
                        "Rear hub along the car:  %+.3f m", -1.3)
            self.slider(tab, "centre", -2.00, 2.00,
                        lambda: self.frame.centre_lat,
                        self._setf("centre_lat"),
                        "Centreline: %+.3f m", 0.0)

            _button(tab, text="Work it out again",
                       command=self.redetect).pack(fill="x", pady=(8, 0))
            _button(tab, text="Swap front and rear",
                       command=self.swap_ends).pack(fill="x", pady=(4, 0))

            _sep(tab).pack(fill="x", pady=8)
            self.dim(tab, "Scale: how many model units make a metre.")
            self.slider(tab, "scale", 0.01, 100.0, lambda: self.shape.scale,
                        self._set("scale"), "Units per metre: %.2f", 1.0)
            self.axes_label = ttk.Label(tab, text="", style="Wb.Dim.TLabel",
                                        wraplength=310, justify="left")
            self.axes_label.pack(anchor="w", pady=(6, 0))

        def _set(self, name):
            def setter(value):
                setattr(self.shape, name, value)
            return setter

        def _set_rear(self, name):
            def setter(value):
                if self.shape.link_axles:
                    self.shape.link_axles = False
                    self.link_var.set(False)
                setattr(self.shape, name, value)
            return setter

        def _setp(self, name):
            def setter(value):
                setattr(self.paint, name, value)
            return setter

        def _setf(self, name):
            def setter(value):
                setattr(self.frame, name, value)
            return setter

        def log(self, message, tag=""):
            self.log_box.configure(state="normal")
            self.log_box.insert("end", message + "\n", tag or ())
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        # --------------------------------------------------------------
        # inside AC Car Studio: follow the car picked on the paint side
        # --------------------------------------------------------------
        def set_car(self, folder, label=""):
            """The paint side picked a car: remember it and its model."""
            self.car_dir = folder or ""
            self.car_label = (label or os.path.basename(self.car_dir)).strip()
            model = car_model_kn5(self.car_dir)
            if self.car_info is not None:
                name = self.car_label
                if len(name) > 44:
                    name = name[:43] + "…"
                if not self.car_dir:
                    text = "   pick a car on the Paint & Livery tab"
                elif model:
                    text = "   car: %s  ·  %s, %s" % (
                        name, os.path.basename(model),
                        _size_text(os.path.getsize(model)))
                else:
                    text = "   car: %s  ·  no .kn5 model in its folder" % name
                self.car_info.configure(text=text)
            if self.car_btn is not None:
                self.car_btn.configure(state="normal" if model else "disabled")

        def load_selected_car(self):
            """Open the main .kn5 of the car picked on the paint side."""
            if not self.car_dir:
                self.log("pick a car on the Paint & Livery tab first", "warn")
                return
            path = car_model_kn5(self.car_dir)
            if not path:
                self.log("%s has no .kn5 model in its folder"
                         % self.car_label, "warn")
                return
            if self._loading:
                return
            self.log("opening %s - the car picked on the Paint & Livery tab"
                     % self.car_label)
            self.load(path, from_car=True)

        def on_shown(self):
            """The Widebody tab came to the front: redraw, and open the
            picked car when nothing is loaded yet or the model on screen
            belongs to a car that is no longer the picked one."""
            self.view_dirty = True
            if not self.car_dir or self._loading or self._exporting:
                return
            car = _norm_dir(self.car_dir)
            if car == self._failed_car or not car_model_kn5(self.car_dir):
                return
            if self.model is None or (self._auto_car is not None
                                      and self._auto_car != car):
                self.load_selected_car()

        def confirm_close(self):
            """True when the window may close."""
            if self._exporting:
                return messagebox.askyesno(
                    APP_NAME, "The edited model is still being written.\n\n"
                              "Quit anyway? The export will not finish.",
                    parent=self.root)
            return True

        def browse_load(self):
            start = self.car_dir if self.car_dir and os.path.isdir(
                self.car_dir) else ""
            if not start and self.model is not None:
                start = os.path.dirname(self.model.path)
            if not start:
                start = ac_cars_folder()
            path = filedialog.askopenfilename(
                title="Open a car (.kn5 from Assetto Corsa, or .obj)",
                initialdir=start or None,
                filetypes=[("Car models", "*.kn5 *.obj"),
                           ("Assetto Corsa KN5", "*.kn5"),
                           ("Wavefront OBJ", "*.obj"), ("All files", "*.*")])
            if path:
                self.load(path)

        def load(self, path, from_car=False):
            if np is None:
                messagebox.showerror(APP_NAME, "numpy is needed to load a "
                                               "model.")
                return
            if not os.path.isfile(path):
                self.log("no such file: %s" % path, "err")
                return
            # A model from the picked car's folder follows the car picker:
            # pick another car and the Widebody tab opens that one instead.
            # A model from anywhere else stays until another is loaded.
            same = bool(self.car_dir) and \
                _norm_dir(os.path.dirname(path)) == _norm_dir(self.car_dir)
            self._load_car = _norm_dir(self.car_dir) if (from_car or same) \
                else None
            self._loading = True
            self.export_btn.state(["disabled"])
            self.log("loading %s ..." % os.path.basename(path))

            def work():
                try:
                    model = load_model(
                        path, lambda m, t="": self.queue.put(("log", m, t)))
                    self.queue.put(("loaded", model, path))
                except ObjError as exc:
                    self.queue.put(("log", str(exc), "err"))
                    self.queue.put(("loaded", None, path))
                except Exception:
                    self.queue.put(("log", traceback.format_exc(), "err"))
                    self.queue.put(("loaded", None, path))

            self.worker = threading.Thread(target=work, daemon=True)
            self.worker.start()

        def on_loaded(self, model, path):
            self._loading = False
            self.export_btn.state(["!disabled"])
            if model is None:
                self.file_label.configure(text="load failed")
                if self._load_car is not None:
                    self._failed_car = self._load_car
                return
            self._auto_car = self._load_car
            self._failed_car = None
            self.model = model
            self.frame = detect_frame(model)
            self.result = None
            self.file_label.configure(text=os.path.basename(path))
            self.export_btn.configure(
                text="Export .kn5" if isinstance(model, Kn5Model)
                else "Export .obj")
            if self.use_gpu:
                self.canvas.tkMakeCurrent()
                self.canvas.upload_model(model)
            else:
                self.preview.rebuild(model)
            self.fill_tree()
            self.redetect(quiet=True)
            self.refresh_sliders()
            self.selection_dirty = True
            self.mesh_dirty = True
            self.view_dirty = True
            self.stats_dirty = True
            self.log(self.frame.note,
                     "ok" if self.frame.from_wheels else "warn")
            if isinstance(model, Kn5Model):
                self.log("KN5: wheel track only moves the wheel meshes (the "
                         "physics track lives in data/suspensions.ini), and "
                         "camber is preview-only for a .kn5.", "dim")

        def fill_tree(self):
            self.tree.delete(*self.tree.get_children(""))
            self.item_to_part, self.part_to_item = {}, {}
            if self.model is None:
                return
            for part in self.model.parts:
                item = self.tree.insert(
                    "", "end",
                    text="%s %s" % (CHECKED if part.selected else UNCHECKED,
                                    part.name),
                    values=("{:,}".format(part.triangles), part.material,
                            "locked" if part.locked else part.kind),
                    tags=("locked",) if part.locked
                    else (("gear",) if part.kind else ()))
                self.item_to_part[item] = part
                self.part_to_item[id(part)] = item
            self.update_counts()

        def refresh_ticks(self):
            for part in self.model.parts if self.model else []:
                item = self.part_to_item.get(id(part))
                if item:
                    self.tree.item(item, text="%s %s"
                                   % (CHECKED if part.selected else UNCHECKED,
                                      part.name))
            self.update_counts()

        def update_counts(self):
            if self.model is None:
                self.sel_label.configure(text="")
                return
            chosen = self.model.selected_parts()
            gear = [p for p in chosen if p.kind]
            tris = sum(p.triangles for p in chosen)
            self.sel_label.configure(
                text="%d / %d ticked - %s tris"
                     % (len(chosen), len(self.model.parts),
                        "{:,}".format(tris)))
            if gear and self.shape.guard_wheels:
                self.pick_label.configure(
                    text="%d ticked part%s %s running gear and will be left "
                         "alone." % (len(gear), "" if len(gear) == 1 else "s",
                                     "is" if len(gear) == 1 else "are"))
            elif self.model.shared_vertices:
                self.pick_label.configure(
                    text="%s vertices are shared between parts, so those parts "
                         "shape together." % "{:,}".format(
                             self.model.shared_vertices))
            else:
                self.pick_label.configure(text="")

        def on_tree_click(self, event):
            if self.tree.identify_region(event.x, event.y) != "tree":
                return
            item = self.tree.identify_row(event.y)
            part = self.item_to_part.get(item)
            if part is None:
                return
            part.selected = not part.selected
            self.after_selection()

        def on_tree_space(self, _event):
            for item in self.tree.selection():
                part = self.item_to_part.get(item)
                if part is not None:
                    part.selected = not part.selected
            self.after_selection()
            return "break"

        def after_selection(self):
            self.refresh_ticks()
            self.selection_dirty = True
            self.mesh_dirty = True
            self.view_dirty = True
            self.stats_dirty = True

        def set_all(self, state):
            if self.model is None:
                return
            for part in self.model.parts:
                part.selected = state
            self.after_selection()

        def pick_tokens(self, tokens, want=None, allow_non_body=False,
                        replace_selection=False):
            if self.model is None:
                return 0
            if replace_selection:
                for part in self.model.parts:
                    part.selected = False
            added = 0
            for part in self.model.parts:
                hit = (has_token(part.name, tokens)
                       or has_token(part.material, tokens)
                       or has_token(part.group, tokens))
                if hit and not allow_non_body and self._not_body(part):
                    hit = False
                if hit and want is not None:
                    hit = self._is_front(part) == want
                if hit and not part.selected:
                    part.selected = True
                    added += 1
            self.after_selection()
            return added

        def _not_body(self, part):
            # protected meshes are left out of every picker: editing them
            # cannot show in game
            return part.locked or not_body(part)

        def _is_front(self, part):
            idx = part.vertex_indices()
            if len(idx) == 0 or self.model is None:
                return False
            centre = float(self.model.pos[idx][:, self.frame.fore].mean())
            mid = (self.frame.hub_fore_front + self.frame.hub_fore_rear) * 0.5
            return (centre >= mid) == (self.frame.hub_fore_front >= mid)

        def pick_end(self, front):
            if self.model is None:
                return
            for part in self.model.parts:
                part.selected = (not self._not_body(part)
                                 and self._is_front(part) == front)
            self.after_selection()
            self.pick_label.configure(
                text="Ticked the %s end." % ("front" if front else "rear"))

        def pick_body(self):
            if self.model is None:
                return
            for part in self.model.parts:
                part.selected = not self._not_body(part)
            self.after_selection()
            self.pick_label.configure(text="Ticked everything that looks like "
                                           "bodywork.")

        def mirror_pick(self):
            if self.model is None:
                return
            by_name = {}
            for part in self.model.parts:
                by_name.setdefault(part.name.lower(), part)
            added = 0
            for part in list(self.model.selected_parts()):
                low = part.name.lower()
                for want, swap in MIRROR_SUBS:
                    at = low.find(want)
                    if at < 0:
                        continue
                    other = by_name.get(low[:at] + swap + low[at + len(want):])
                    if other is not None and not other.selected:
                        other.selected = True
                        added += 1
            self.after_selection()
            self.pick_label.configure(text="Added %d matching part%s from the "
                                           "other side." % (added, "" if added == 1
                                                            else "s"))

        def auto_pick(self):
            if self.model is None:
                self.log("load a model first", "warn")
                return
            for part in self.model.parts:
                part.selected = False
            for tokens, label in ((ARCH_TOKENS, "arch and flare parts"),
                                  (FENDER_TOKENS, "fender and quarter panels"),
                                  (BODY_TOKENS, "body panels")):
                found = self.pick_tokens(tokens)
                if found:
                    self.pick_label.configure(
                        text="Picked %d %s by name." % (found, label))
                    self.log("auto-pick: %d %s" % (found, label), "ok")
                    return
            best, best_volume = None, 0.0
            for part in self.model.parts:
                if self._not_body(part):
                    continue
                idx = part.vertex_indices()
                if len(idx) == 0:
                    continue
                points = self.model.pos[idx]
                size = points.max(axis=0) - points.min(axis=0)
                volume = float(size[0] * size[1] * size[2])
                if volume > best_volume:
                    best, best_volume = part, volume
            if best is None:
                if any(p.locked for p in self.model.parts):
                    self.pick_label.configure(
                        text="Every bodywork mesh of this car is protected by "
                             "Custom Shaders Patch, so a widebody edit cannot "
                             "show in game. An unprotected version of the car "
                             "from its author would work.")
                else:
                    self.pick_label.configure(
                        text="Nothing here looks like bodywork. Tick it by hand.")
                return
            count = 0
            for part in self.model.parts:
                if part.material and part.material == best.material \
                        and not part.locked:
                    part.selected = True
                    count += 1
            if count == 0:
                best.selected = True
                count = 1
            self.after_selection()
            self.pick_label.configure(
                text="Nothing was named like an arch, so picked the biggest "
                     "body material instead (%d part%s)." % (count, "" if count == 1
                                                             else "s"))

        def toggle_on(self):
            self.shape.on = bool(self.on_var.get())
            self.schedule_redraw()
            self.stats_dirty = True

        def toggle_link(self):
            self.shape.link_axles = bool(self.link_var.get())
            if self.shape.link_axles:
                self.shape.region_rear = self.shape.region
                self.shape.rear_x = self.shape.curve_x
                self.shape.rear_y = self.shape.curve_y
                self.shape.rear_z = self.shape.curve_z
                self.refresh_sliders()
            self.schedule_redraw()
            self.stats_dirty = True

        def toggle_guard(self):
            self.shape.guard_wheels = bool(self.guard_var.get())
            self.update_counts()
            self.selection_dirty = True
            self.schedule_redraw()
            self.stats_dirty = True

        def toggle_normals(self):
            self.shape.recalc_normals = bool(self.normals_var.get())
            self.schedule_redraw()

        def toggle_skirt_guard(self):
            self.shape.guard_skirts = bool(self.skirt_guard_var.get())
            self.selection_dirty = True
            self.schedule_redraw()
            self.stats_dirty = True

        def toggle_rigid(self):
            self.shape.rigid_parts = bool(self.rigid_var.get())
            self.schedule_redraw()
            self.stats_dirty = True

        def toggle_paint(self):
            self.paint.on = bool(self.paint_var.get())
            self.draw_pattern()

        def toggle_ghost(self):
            self.preview.ghost = bool(self.ghost_var.get())
            self.schedule_view()

        def toggle_flames(self):
            self.flames_on = bool(self.flames_var.get())
            self.schedule_view()

        def set_flame_preview(self, info):
            """The studio's Flame editor sets its unsaved flames here, so the view
            shows them before they are exported.  None hands the view back to the
            car's own flames.ini."""
            self.flame_preview = None if info is None else {"info": info}
            self.view_dirty = True

        def current_flame_info(self):
            """Flame data of the car on screen, re-read when its flames.ini or
            flame textures change (checked at most once a second)."""
            preview = getattr(self, "flame_preview", None)
            if preview is not None:
                return preview["info"]
            now = time.perf_counter()
            checked, key, info = self._flame_cache
            if now - checked < 1.0 and key is not None:
                return info
            car = self.car_dir
            if not car and isinstance(self.model, Kn5Model):
                car = os.path.dirname(self.model.path)
            stamp = []
            for p in (os.path.join(car, "data", "flames.ini"),
                      os.path.join(car, "data.acd"),
                      os.path.join(car, "texture", "flames")):
                try:
                    stamp.append(os.path.getmtime(p))
                    if os.path.isdir(p):
                        stamp += [os.path.getmtime(os.path.join(p, n)) for n in os.listdir(p)]
                except OSError:
                    stamp.append(0)
            new_key = (car, tuple(stamp))
            if new_key != key:
                info = load_flame_info(car)
                self.view_dirty = True
            self._flame_cache = (now, new_key, info)
            return info

        def toggle_region(self):
            self.preview.show_region = bool(self.region_var.get())
            self.schedule_view()

        def apply_preset(self, preset):
            link = preset.get("link", True)
            self.shape.link_axles = link
            self.link_var.set(link)

            self.shape.region = preset["region"]
            self.shape.curve_x = preset["x"]
            self.shape.curve_y = preset["y"]
            self.shape.curve_z = preset["z"]

            self.shape.region_rear = preset.get("region_rear", preset["region"])
            self.shape.rear_x = preset.get("rear_x", preset["x"])
            self.shape.rear_y = preset.get("rear_y", preset["y"])
            self.shape.rear_z = preset.get("rear_z", preset["z"])

            self.shape.lip_roll = preset.get("lip_roll", 0.0)
            self.shape.arch_crown = preset.get("arch_crown", 0.0)
            self.shape.shrink = preset.get("shrink", 0.0)
            self.shape.skirt_out = preset.get("skirt_out", 0.0)
            self.shape.skirt_drop = preset.get("skirt_drop", 0.0)
            self.shape.lip_ext = preset.get("lip_ext", 0.0)
            self.shape.lip_drop = preset.get("lip_drop", 0.0)
            self.shape.diffuser_tuck = preset.get("diffuser_tuck", 0.0)
            self.shape.roof_chop = preset.get("roof_chop", 0.0)
            self.shape.camber_front = preset.get("camber_front", 0.0)
            self.shape.camber_rear = preset.get("camber_rear", 0.0)

            self.shape.on = True
            self.on_var.set(True)
            self.refresh_sliders()
            self.preset_label.configure(
                text="%s - %s" % (preset["name"], preset["blurb"]))
            self.log("applied preset: %s" % preset["name"], "ok")
            self.schedule_redraw()
            self.stats_dirty = True

        def apply_finish(self, finish):
            self.paint.color = finish["color"]
            self.paint.pattern = finish["pattern"]
            self.paint.contrast = finish["contrast"]
            self.paint.gloss = finish["gloss"]
            self.paint.metal = finish["metal"]
            self.paint.on = True
            self.paint_var.set(True)
            self.pattern_var.set(PATTERNS[finish["pattern"]])
            for index, var in enumerate(self.rgb_vars):
                var.set(finish["color"][index])
            self.refresh_sliders()
            self.draw_pattern()

        def zero_curves(self):
            self.shape.curve_x = 0.0
            self.shape.curve_y = 0.0
            self.shape.curve_z = 0.0
            self.shape.rear_x = 0.0
            self.shape.rear_y = 0.0
            self.shape.rear_z = 0.0
            self.shape.lip_roll = 0.0
            self.shape.arch_crown = 0.0
            self.shape.shrink = 0.0
            self.refresh_sliders()
            self.preset_label.configure(text="")
            self.schedule_redraw()
            self.stats_dirty = True

        def match_arches(self):
            out_f = max(0.0, self.shape.curve_x)
            out_r = out_f if self.shape.link_axles else max(0.0, self.shape.rear_x)
            self.shape.track_front = out_f * 0.65
            self.shape.track_rear = out_r * 0.65
            self.refresh_sliders()
            self.schedule_redraw()
            self.stats_dirty = True

        def reset_all(self):
            self.shape = Shape(scale=self.shape.scale)
            self.paint = Paint()
            self.on_var.set(True)
            self.link_var.set(True)
            self.guard_var.set(True)
            self.normals_var.set(True)
            self.rigid_var.set(False)
            self.skirt_guard_var.set(True)
            self.paint_var.set(False)
            self.pattern_var.set(PATTERNS[0])
            for index, var in enumerate(self.rgb_vars):
                var.set(self.paint.color[index])
            self.refresh_sliders()
            self.preset_label.configure(text="")
            self.log("back to stock - every slider at zero", "dim")
            self.selection_dirty = True
            self.schedule_redraw()
            self.stats_dirty = True

        def redetect(self, quiet=False):
            if self.model is None:
                return
            if not quiet:
                self.frame = detect_frame(self.model)
                self.log(self.frame.note,
                         "ok" if self.frame.from_wheels else "warn")
            self.axes_label.configure(
                text="Axes: %s. %s" % (self.frame.axes_text(),
                                       "Front is +%s."
                                       % "XYZ"[self.frame.fore]
                                       if self.frame.fore_sign > 0
                                       else "Front is -%s."
                                       % "XYZ"[self.frame.fore]))
            self.frame_label.configure(
                text=self.frame.note,
                style="Wb.Good.TLabel" if self.frame.from_wheels
                else "Wb.Warn.TLabel")
            self.refresh_sliders()
            self.schedule_redraw()
            self.stats_dirty = True

        def swap_ends(self):
            self.frame.hub_fore_front, self.frame.hub_fore_rear = \
                self.frame.hub_fore_rear, self.frame.hub_fore_front
            self.frame.nose_fore, self.frame.tail_fore = \
                self.frame.tail_fore, self.frame.nose_fore
            self.frame.fore_sign = -self.frame.fore_sign
            self.refresh_sliders()
            self.schedule_redraw()
            self.stats_dirty = True

        def on_swatch(self, event):
            index = int(event.x // 36)
            if 0 <= index < len(SWATCHES):
                self.paint.color = SWATCHES[index][1]
                for slot, var in enumerate(self.rgb_vars):
                    var.set(self.paint.color[slot])
                self.draw_pattern()

        def on_rgb(self):
            self.paint.color = tuple(float(v.get()) for v in self.rgb_vars)
            self.draw_pattern()

        def on_pattern(self):
            name = self.pattern_var.get()
            self.paint.pattern = PATTERNS.index(name) if name in PATTERNS else 0
            self.draw_pattern()

        def draw_pattern(self):
            self.view_dirty = True      # the 3D preview shows the paint too
            self.colour_label.configure(
                text="Colour %s   %s"
                     % (_hex(self.paint.color),
                        "painting %d part(s)"
                        % len([p for p in (self.model.selected_parts()
                                           if self.model else [])
                               if not (p.kind and self.shape.guard_wheels)])
                        if self.paint.on else "paint off"))
            canvas = self.pattern_preview
            canvas.delete("all")
            if _Image is None:
                return
            image = pattern_image(self.paint, 64)
            if image is None:
                canvas.configure(bg=_hex(self.paint.color))
                self._pattern_photo = None
                return
            canvas.configure(bg=BG2)
            tiled = _Image.new("RGB", (max(1, canvas.winfo_width()), 64))
            for x in range(0, tiled.width, 64):
                tiled.paste(image, (x, 0))
            self._pattern_photo = _ImageTk.PhotoImage(tiled)
            canvas.create_image(0, 0, anchor="nw", image=self._pattern_photo)

        def set_view(self, yaw, pitch):
            self.preview.yaw = float(yaw)
            self.preview.pitch = float(pitch)
            self.schedule_view()

        def fit_view(self):
            self.preview.zoom = 1.0
            self.preview.pan = [0.0, 0.0]
            self.schedule_view()

        def on_drag_start(self, event):
            self.drag = ("orbit", event.x, event.y)

        def on_drag(self, event):
            if self.drag is None or self.drag[0] != "orbit":
                return
            _kind, x, y = self.drag
            self.preview.yaw += (event.x - x) * 0.4
            self.preview.pitch = max(-89.0, min(89.0, self.preview.pitch
                                                - (event.y - y) * 0.3))
            self.drag = ("orbit", event.x, event.y)
            self.schedule_view()

        def on_pan_start(self, event):
            self.drag = ("pan", event.x, event.y)

        def on_pan(self, event):
            if self.drag is None or self.drag[0] != "pan":
                return
            _kind, x, y = self.drag
            self.preview.pan[0] += event.x - x
            self.preview.pan[1] += event.y - y
            self.drag = ("pan", event.x, event.y)
            self.schedule_view()

        def on_wheel(self, event):
            step = 1.12 if event.delta > 0 else 1.0 / 1.12
            self.preview.zoom = max(0.2, min(8.0, self.preview.zoom * step))
            self.schedule_view()

        def schedule_view(self):
            self.view_dirty = True

        def schedule_redraw(self, fast=False):
            self.mesh_dirty = True
            self.view_dirty = True

        def _tick_144hz(self):
            now = time.perf_counter()
            dt = max(1e-6, now - self._last_tick)
            self._last_tick = now
            self._fps_ema = self._fps_ema * 0.90 + (1.0 / dt) * 0.10

            try:
                while True:
                    message = self.queue.get_nowait()
                    kind = message[0]
                    if kind == "log":
                        self.log(message[1], message[2])
                    elif kind == "loaded":
                        self.on_loaded(message[1], message[2])
                    elif kind == "exported":
                        self._exporting = False
                        self.export_btn.state(["!disabled"])
                        if message[1]:
                            self.progress.configure(value=100, maximum=100)
            except queue.Empty:
                pass

            # Nothing is drawn while the lab is out of sight (the other tab
            # of AC Car Studio is in front, or the window is minimised); it
            # catches up the moment it is back.
            try:
                visible = bool(self.root.winfo_viewable())
            except tk.TclError:
                return
            if visible and not self._was_visible:
                self.view_dirty = True
            self._was_visible = visible

            # flames flicker, so keep redrawing (about 30 times a second)
            if visible and self.use_gpu and self.flames_on and self.model is not None \
                    and now - self._flame_anim > 0.033:
                self._flame_anim = now
                self.view_dirty = True

            if visible and self.model is not None and (self.mesh_dirty or self.view_dirty or self.stats_dirty):
                started = time.perf_counter()
                if self.use_gpu:
                    self.canvas.tkMakeCurrent()
                    if self.selection_dirty:
                        self.canvas.update_selection_mask()
                        self.selection_dirty = False
                        self.update_counts()
                        self.draw_pattern()
                    if self.mesh_dirty:
                        self.canvas.deform_gpu()
                        self.mesh_dirty = False
                    if self.view_dirty:
                        self.canvas.redraw()
                        self.canvas.tkSwapBuffers()
                        self.view_dirty = False
                    if self.stats_dirty:
                        self.result = apply_shape(self.model, self.frame, self.shape)
                        self.stats_dirty = False
                else:
                    if self.mesh_dirty:
                        self.result = apply_shape(self.model, self.frame, self.shape)
                        self.mesh_dirty = False
                        self.update_counts()
                        self.draw_pattern()
                    width = max(80, self.canvas.winfo_width())
                    height = max(80, self.canvas.winfo_height())
                    field = Field(self.shape, self.frame)
                    picture = self.preview.render(
                        self.model, self.frame, self.result.pos,
                        self.result.nrm, width, height, field,
                        self.model.pos, self.result.moved_mask)
                    if picture is not None:
                        self.photo = _ImageTk.PhotoImage(picture)
                        self.canvas.delete("all")
                        self.canvas.create_image(0, 0, anchor="nw",
                                                 image=self.photo)
                    self.view_dirty = False
                    self.stats_dirty = False

                elapsed = time.perf_counter() - started
                self.report(self.result, elapsed)

            spent_ms = (time.perf_counter() - now) * 1000.0
            if visible:
                delay_ms = max(1, int(round(6.94 - spent_ms)))
            else:
                delay_ms = 40       # hidden tab or minimised: just keep watch
            self.root.after(delay_ms, self._tick_144hz)

        def report(self, result, seconds):
            unit = max(1e-9, self.shape.scale)
            bits = []
            if result is not None:
                if result.moved:
                    bits.append("%s vertices moved, up to %.0f mm"
                                % ("{:,}".format(result.moved),
                                   result.max_push * 1000.0 / unit))
                if result.moved_parts and self.shape.rigid_parts:
                    bits.append("%d part(s) moved whole" % result.moved_parts)
                if result.tracked:
                    bits.append("%d wheel part(s) adjusted" % result.tracked)
                if result.guard_skipped:
                    bits.append("%d left alone as running gear"
                                % result.guard_skipped)
                change = (result.width_after - result.width_before) / unit
                if abs(change) > 0.0005:
                    bits.append("width %+0.0f mm, now %.3f m"
                                % (change * 1000.0,
                                   result.width_after / unit))
            bits.append("%.2f ms (%.0f FPS)" % (seconds * 1000.0, min(144.0, self._fps_ema)))
            self.read_label.configure(text="   ".join(bits))

            field = Field(self.shape, self.frame)
            if self.shape.shrink > 0.0:
                if field.door is None:
                    self.door_label.configure(
                        text="The two wheel regions meet, so there is no door "
                             "left between them to shrink.", style="Wb.Warn.TLabel")
                else:
                    self.door_label.configure(
                        text="Shrinking a %.2f m stretch of door, fullest in "
                             "the middle at %.0f mm a side."
                             % ((field.door["hi"] - field.door["lo"]) / unit,
                                self.shape.shrink * 1000.0),
                        style="Wb.Good.TLabel")
            else:
                self.door_label.configure(text="", style="Wb.Dim.TLabel")

        def apply_ultrawide(self):
            """Ultra Wide preset plus matching wheel track."""
            preset = next(p for p in PRESETS if p["key"] == "ultrawide")
            self.apply_preset(preset)
            self.match_arches()

        def apply_stagger(self, front_mm=None, rear_mm=None,
                          track_front_mm=None, track_rear_mm=None):
            """Drift Stagger preset (rear fender flares bigger than the front)
            plus matching wheel track, with the REAR track wider than the front.
            The optional mm values override the preset's flare / track sizes."""
            preset = next(p for p in PRESETS if p["key"] == "drift")
            self.apply_preset(preset)
            if front_mm is not None:
                self.shape.curve_x = max(0.0, front_mm / 1000.0)
            if rear_mm is not None:
                self.shape.rear_x = max(0.0, rear_mm / 1000.0)
            self.match_arches()                      # track follows each axle's flare
            if track_front_mm is not None:
                self.shape.track_front = max(0.0, track_front_mm / 1000.0)
            if track_rear_mm is not None:
                self.shape.track_rear = max(0.0, track_rear_mm / 1000.0)
            if self.shape.track_rear <= self.shape.track_front:
                self.shape.track_rear = self.shape.track_front * 2.0 + 0.01
            self.refresh_sliders()
            self.schedule_redraw()
            self.stats_dirty = True
            self.log("stagger: rear fenders %.0f mm / front %.0f mm, rear track %.0f mm / "
                     "front %.0f mm" % (self.shape.rear_x * 1000, self.shape.curve_x * 1000,
                                        self.shape.track_rear * 1000,
                                        self.shape.track_front * 1000), "ok")

        def apply_fenders_track(self, front_out_mm, rear_out_mm,
                                front_size_mm, rear_size_mm,
                                track_front_mm, track_rear_mm):
            """A widebody from stock with ONLY the fenders and the wheel
            track: fender width (how far each arch flares out, X), fender
            size (the arch region's radius) and the wheel track per side,
            front and rear on their own.  Every other body, aero, camber and
            car-size setting goes back to stock; the options stay."""
            s = self.shape
            s.on = True
            s.link_axles = False
            s.region = max(0.15, float(front_size_mm) / 1000.0)
            s.region_rear = max(0.15, float(rear_size_mm) / 1000.0)
            s.curve_x = max(0.0, float(front_out_mm) / 1000.0)
            s.rear_x = max(0.0, float(rear_out_mm) / 1000.0)
            s.track_front = max(-0.1, float(track_front_mm) / 1000.0)
            s.track_rear = max(-0.1, float(track_rear_mm) / 1000.0)
            for name in ("curve_y", "curve_z", "rear_y", "rear_z", "lip_roll",
                         "arch_crown", "shrink", "skirt_out", "skirt_drop",
                         "lip_ext", "lip_drop", "diffuser_tuck", "roof_chop",
                         "camber_front", "camber_rear", "body_lift"):
                setattr(s, name, 0.0)
            for name in ("size_length", "size_width", "size_height", "wheel_scale"):
                setattr(s, name, 1.0)
            self.link_var.set(False)
            self.on_var.set(True)
            self.refresh_sliders()
            self.preset_label.configure(text="Fenders + wheel track only")
            self.schedule_redraw()
            self.stats_dirty = True
            self.log("fenders only: front %.0f mm out / %.0f mm size, rear %.0f mm out / "
                     "%.0f mm size; track front %.0f mm, rear %.0f mm per side"
                     % (s.curve_x * 1000, s.region * 1000, s.rear_x * 1000,
                        s.region_rear * 1000, s.track_front * 1000,
                        s.track_rear * 1000), "ok")

        def widebody_ready(self, car_dir, need_edit=True):
            """True when a .kn5 of this car is loaded here (and, with
            need_edit, its settings differ from the untouched shape, so there
            is something to bake)."""
            if self.model is None or not isinstance(self.model, Kn5Model) \
                    or self._exporting or self._loading:
                return False
            if _norm_dir(os.path.dirname(self.model.path)) != _norm_dir(car_dir):
                return False
            if not need_edit:
                return True
            try:
                return replace(self.shape) != Shape(scale=self.shape.scale)
            except Exception:
                return True

        def export_for_car(self, dest_dir, log=None):
            """Bake the current Widebody settings into the same-named .kn5 in
            dest_dir (a fresh copy of the loaded car). Runs on the caller's
            thread. Returns the written path."""
            if self.model is None or not isinstance(self.model, Kn5Model):
                raise ObjError("load the car's .kn5 on the Widebody tab first")
            target = os.path.join(dest_dir, os.path.basename(self.model.path))
            export_model(self.model, self.frame, replace(self.shape),
                         replace(self.paint), target, log)
            self.view_dirty = True
            return target

        def export(self):
            if self.model is None:
                messagebox.showinfo(APP_NAME, "Load a .obj or .kn5 first.")
                return
            ticked = self.model.selected_parts()
            locked = [p for p in ticked if p.locked]
            if locked:
                every = len(locked) == len(ticked)
                if not messagebox.askyesno(
                        APP_NAME,
                        "%d of the %d ticked part(s) are protected by Custom "
                        "Shaders Patch. CSP loads their encrypted originals "
                        "in game, so edits to them will not show there%s.\n\n"
                        "Export anyway?"
                        % (len(locked), len(ticked),
                           " - and that is every ticked part" if every
                           else ""), parent=self.root):
                    return
            stem = os.path.splitext(os.path.basename(self.model.path))[0]
            if isinstance(self.model, Kn5Model):
                ext = ".kn5"
                types = [("Assetto Corsa KN5", "*.kn5"),
                         ("Wavefront OBJ", "*.obj")]
            else:
                ext = ".obj"
                types = [("Wavefront OBJ", "*.obj")]
            path = filedialog.asksaveasfilename(
                title="Write the edited model",
                initialfile=stem + "_wide" + ext, defaultextension=ext,
                initialdir=os.path.dirname(self.model.path),
                filetypes=types)
            if not path:
                return
            self.export_btn.state(["disabled"])
            self._exporting = True
            model, frame, shape, paint = (self.model, replace(self.frame),
                                          replace(self.shape),
                                          replace(self.paint))

            def work():
                try:
                    files = export_model(model, frame, shape, paint, path,
                                         lambda m, t="":
                                         self.queue.put(("log", m, t)))
                    self.queue.put(("exported", files, path))
                except ObjError as exc:
                    self.queue.put(("log", str(exc), "err"))
                    self.queue.put(("exported", None, path))
                except Exception:
                    self.queue.put(("log", traceback.format_exc(), "err"))
                    self.queue.put(("exported", None, path))

            self.worker = threading.Thread(target=work, daemon=True)
            self.worker.start()

    return App(parent, standalone)


def run_gui(preload: str = "") -> int:
    """The lab in a window of its own."""
    import tkinter as tk

    root = tk.Tk()
    build_gui(root, preload, standalone=True)
    root.mainloop()
    return 0


def run_combined(preload: str = "") -> int:
    """AC Car Studio - the skin studio with this lab as its Widebody tab -
    when ac_skin_studio.py is next to this file; the lab alone when not."""
    try:
        import ac_skin_studio
    except (Exception, SystemExit):
        return run_gui(preload)
    return ac_skin_studio.run_combined(tab="body", model=preload)


def _hex(colour) -> str:
    return "#%02x%02x%02x" % tuple(
        max(0, min(255, int(round(c * 255)))) for c in colour[:3])


# --------------------------------------------------------------------------
# export, with no window
# --------------------------------------------------------------------------

def export_model(model: ObjModel, frame: CarFrame, shape: Shape, paint: Paint,
                 path: str, log=None) -> dict:
    say = log or (lambda *_a, **_k: None)
    want_kn5 = path.lower().endswith(".kn5")
    if want_kn5 and not isinstance(model, Kn5Model):
        raise ObjError("a .kn5 can only be written for a car loaded from a "
                       ".kn5: it is edited in place, so its textures, shaders "
                       "and node tree stay the way Assetto Corsa expects")
    if want_kn5 and (shape.camber_front != 0.0 or shape.camber_rear != 0.0):
        say("  camber is not baked into a .kn5: Assetto Corsa spins each "
            "wheel about its own axle, so a tilted wheel mesh would wobble. "
            "Set STATIC_CAMBER in the car's data/suspensions.ini instead.",
            "warn")
        shape = replace(shape, camber_front=0.0, camber_rear=0.0)
    result = apply_shape(model, frame, shape)
    say("shaped %s vertices, up to %.0f mm"
        % ("{:,}".format(result.moved),
           result.max_push * 1000.0 / max(1e-9, shape.scale)))
    if result.guard_skipped:
        say("  %d ticked part(s) left alone as running gear"
            % result.guard_skipped)
    if result.tracked:
        say("  adjusted %d wheel part(s)" % result.tracked)

    if want_kn5:
        if paint.on:
            say("  paint is not written into a .kn5 - Assetto Corsa takes the "
                "paint from the car's skin textures", "warn")
        files = model.save_kn5(path, result.pos, result.nrm, say)
        say("width now %.3f m (%+.0f mm on stock)"
            % (result.width_after / max(1e-9, shape.scale),
               (result.width_after - result.width_before) * 1000.0
               / max(1e-9, shape.scale)), "ok")
        return files

    texture_name = ""
    stem = os.path.splitext(os.path.basename(path))[0]
    folder = os.path.dirname(os.path.abspath(path))
    if paint.on:
        image = pattern_image(paint)
        if image is not None:
            texture_name = stem + "_pattern.png"
            os.makedirs(folder, exist_ok=True)
            image.save(os.path.join(folder, texture_name))
            say("  pattern: %s" % texture_name)
    chosen = [p for p in model.selected_parts()
              if not (shape.guard_wheels and p.kind)]
    painted = build_paint(model, paint, chosen, texture_name)
    if painted:
        say("  painting %d material(s): %s"
            % (len(painted), ", ".join(sorted(painted))))

    files = model.save(path, result.pos, result.nrm, painted, say)
    if texture_name:
        files["png"] = os.path.join(folder, texture_name)
    width = result.width_after / max(1e-9, shape.scale)
    say("width now %.3f m (%+.0f mm on stock)"
        % (width, (result.width_after - result.width_before) * 1000.0
           / max(1e-9, shape.scale)), "ok")
    return files


# --------------------------------------------------------------------------
# command line
# --------------------------------------------------------------------------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Flare, shrink, aero-mod, re-track and paint one car "
                    "body: a .obj, or an Assetto Corsa .kn5 edited in place.")
    parser.add_argument("obj", nargs="?", default="",
                        help="the .obj or .kn5 to load")
    parser.add_argument("--export", default="",
                        help="write the result here (.kn5 or .obj) and close, "
                             "no window")
    parser.add_argument("--standalone", action="store_true",
                        help="open the lab in a window of its own instead of "
                             "as the Widebody tab of AC Car Studio")
    parser.add_argument("--preset", default="",
                        choices=[p["key"] for p in PRESETS],
                        help="start from one of the presets")
    parser.add_argument("--region", type=float, default=None)
    parser.add_argument("--curve-x", type=float, default=None)
    parser.add_argument("--curve-y", type=float, default=None)
    parser.add_argument("--curve-z", type=float, default=None)
    parser.add_argument("--rear-x", type=float, default=None)
    parser.add_argument("--rear-y", type=float, default=None)
    parser.add_argument("--rear-z", type=float, default=None)
    parser.add_argument("--lip-roll", type=float, default=None)
    parser.add_argument("--arch-crown", type=float, default=None)
    parser.add_argument("--shrink", type=float, default=None)
    parser.add_argument("--shrink-guard", type=float, default=None)
    parser.add_argument("--skirt-out", type=float, default=None)
    parser.add_argument("--skirt-drop", type=float, default=None)
    parser.add_argument("--lip-ext", type=float, default=None)
    parser.add_argument("--lip-drop", type=float, default=None)
    parser.add_argument("--diffuser-tuck", type=float, default=None)
    parser.add_argument("--roof-chop", type=float, default=None)
    parser.add_argument("--track-front", type=float, default=None)
    parser.add_argument("--track-rear", type=float, default=None)
    parser.add_argument("--camber-front", type=float, default=None)
    parser.add_argument("--camber-rear", type=float, default=None)
    parser.add_argument("--size-length", type=float, default=None)
    parser.add_argument("--size-width", type=float, default=None)
    parser.add_argument("--size-height", type=float, default=None)
    parser.add_argument("--wheel-scale", type=float, default=None)
    parser.add_argument("--body-lift", type=float, default=None,
                        help="raise the body (m), wheels and brakes stay put")
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--parts", default="")
    parser.add_argument("--auto-fenders", action="store_true")
    parser.add_argument("--keep-wheels", action="store_true")
    parser.add_argument("--no-normals", action="store_true")
    parser.add_argument("--rigid", action="store_true")
    parser.add_argument("--paint", default="")
    parser.add_argument("--pattern", default="", choices=[""] + [
        p.lower() for p in PATTERNS])
    parser.add_argument("--gloss", type=float, default=None)
    parser.add_argument("--metal", type=float, default=None)
    parser.add_argument("--finish", default="",
                        choices=[""] + [f["key"] for f in FINISHES])
    parser.add_argument("--hubs", default="")
    args = parser.parse_args(argv)

    if not args.export:
        if args.standalone:
            return run_gui(args.obj)
        return run_combined(args.obj)

    if np is None:
        print("numpy is needed. python -m pip install numpy")
        return 1
    if not args.obj or not os.path.isfile(args.obj):
        print("--export needs a .obj or .kn5 to read")
        return 1

    def log(message, tag=""):
        print(message)

    try:
        model = load_model(args.obj, log)
    except ObjError as exc:
        print(exc)
        return 1
    if args.export.lower().endswith(".kn5") and \
            not isinstance(model, Kn5Model):
        print("a .kn5 can only be written for a car loaded from a .kn5")
        return 1
    frame = detect_frame(model)
    print(frame.note)
    if args.hubs:
        bits = [float(b) for b in args.hubs.replace(" ", "").split(",")]
        if len(bits) == 4:
            frame.hub_lat, frame.hub_up = bits[0], bits[1]
            frame.hub_fore_front, frame.hub_fore_rear = bits[2], bits[3]
            print("hubs overridden: %s" % args.hubs)

    shape = Shape(scale=args.scale)
    if args.preset:
        preset = next(p for p in PRESETS if p["key"] == args.preset)
        shape.link_axles = preset.get("link", True)
        shape.region, shape.curve_x = preset["region"], preset["x"]
        shape.curve_y, shape.curve_z = preset["y"], preset["z"]
        shape.region_rear = preset.get("region_rear", preset["region"])
        shape.rear_x = preset.get("rear_x", preset["x"])
        shape.rear_y = preset.get("rear_y", preset["y"])
        shape.rear_z = preset.get("rear_z", preset["z"])
        shape.lip_roll = preset.get("lip_roll", 0.0)
        shape.arch_crown = preset.get("arch_crown", 0.0)
        shape.shrink = preset.get("shrink", 0.0)
        shape.skirt_out = preset.get("skirt_out", 0.0)
        shape.skirt_drop = preset.get("skirt_drop", 0.0)
        shape.lip_ext = preset.get("lip_ext", 0.0)
        shape.lip_drop = preset.get("lip_drop", 0.0)
        shape.diffuser_tuck = preset.get("diffuser_tuck", 0.0)
        shape.roof_chop = preset.get("roof_chop", 0.0)
        shape.camber_front = preset.get("camber_front", 0.0)
        shape.camber_rear = preset.get("camber_rear", 0.0)
        print("%s - %s" % (preset["name"], preset["blurb"]))

    for name, value in (("region", args.region), ("curve_x", args.curve_x),
                        ("curve_y", args.curve_y), ("curve_z", args.curve_z),
                        ("rear_x", args.rear_x), ("rear_y", args.rear_y),
                        ("rear_z", args.rear_z), ("lip_roll", args.lip_roll),
                        ("arch_crown", args.arch_crown), ("shrink", args.shrink),
                        ("shrink_guard", args.shrink_guard),
                        ("skirt_out", args.skirt_out), ("skirt_drop", args.skirt_drop),
                        ("lip_ext", args.lip_ext), ("lip_drop", args.lip_drop),
                        ("diffuser_tuck", args.diffuser_tuck),
                        ("roof_chop", args.roof_chop),
                        ("track_front", args.track_front),
                        ("track_rear", args.track_rear),
                        ("camber_front", args.camber_front),
                        ("camber_rear", args.camber_rear),
                        ("size_length", args.size_length),
                        ("size_width", args.size_width),
                        ("size_height", args.size_height),
                        ("wheel_scale", args.wheel_scale),
                        ("body_lift", args.body_lift)):
        if value is not None:
            if name in ("rear_x", "rear_y", "rear_z"):
                shape.link_axles = False
            setattr(shape, name, value)

    shape.guard_wheels = not args.keep_wheels
    shape.recalc_normals = not args.no_normals
    shape.rigid_parts = args.rigid

    if args.parts:
        want = args.parts.lower()
        for part in model.parts:
            part.selected = (want in part.name.lower()
                             or want in part.material.lower()
                             or want in part.group.lower())
        print("ticked %d part(s) matching %r"
              % (len(model.selected_parts()), args.parts))
    elif args.auto_fenders:
        picked = 0
        for tokens, label in ((ARCH_TOKENS, "arch and flare parts"),
                              (FENDER_TOKENS, "fender and quarter panels"),
                              (BODY_TOKENS, "body panels")):
            for part in model.parts:
                part.selected = False
            for part in model.parts:
                text = "%s %s %s" % (part.name, part.material, part.group)
                if has_token(text, tokens) and not not_body(part):
                    part.selected = True
                    picked += 1
            if picked:
                print("picked %d %s by name" % (picked, label))
                break
        if not picked:
            for part in model.parts:
                part.selected = True
            print("nothing was named like an arch, so every part is ticked")

    paint = Paint()
    if args.finish:
        finish = next(f for f in FINISHES if f["key"] == args.finish)
        paint.on = True
        paint.color = finish["color"]
        paint.pattern = finish["pattern"]
        paint.contrast = finish["contrast"]
        paint.gloss, paint.metal = finish["gloss"], finish["metal"]
    if args.paint:
        paint.on = True
        paint.color = _parse_colour(args.paint, paint.color)
    if args.pattern:
        paint.on = True
        paint.pattern = [p.lower() for p in PATTERNS].index(args.pattern)
    if args.gloss is not None:
        paint.gloss = args.gloss
    if args.metal is not None:
        paint.metal = args.metal

    export_model(model, frame, shape, paint, args.export, log)
    return 0


def _parse_colour(text: str, fallback):
    named = {name.lower(): colour for name, colour in SWATCHES}
    low = text.strip().lower()
    if low in named:
        return named[low]
    hexed = low.lstrip("#")
    if len(hexed) == 6:
        try:
            return tuple(int(hexed[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
        except ValueError:
            pass
    bits = low.replace(" ", "").split(",")
    if len(bits) == 3:
        try:
            return tuple(max(0.0, min(1.0, float(b))) for b in bits)
        except ValueError:
            pass
    print("could not read the colour %r, using the default" % text)
    return fallback


if __name__ == "__main__":
    # Run as a script, this module is "__main__"; register it under its own
    # name too, so the skin studio's "import widebody_lab_obj" gets this copy
    # rather than loading a second one.
    sys.modules.setdefault("widebody_lab_obj", sys.modules[__name__])
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
