"""
KN5 Binary Format Handler
=========================

Reads and writes the ``.kn5`` files Assetto Corsa itself uses (they start with
``sc6969``), following the community reverse-engineering of the format
(AcTools / kn5-converter).

Pure Python, no Blender needed: the Blender add-on (kn5_importer.py,
kn5_exporter.py) uses it, and so does widebody_lab_obj.py outside Blender.
numpy is used for the bulk vertex paths when it is installed.

Everything that is read is kept, so a file read and written back without
changes comes out byte for byte the same: embedded textures, every material
property, the node tree, tangents, bounding spheres and skinned meshes.

Layout (little-endian; a string is a uint32 byte length then UTF-8 bytes)::

    header     "sc6969", int32 version, [int32 extra when version > 5]
    textures   uint32 count, each: int32 active, string name,
               uint32 size, size bytes (the DDS/PNG file)
    materials  uint32 count, each: string name, string shader,
               uint8 blend mode, uint8 alpha tested,
               [int32 depth mode when version > 4],
               uint32 count of properties, each: string name,
                   float A, float[2] B, float[3] C, float[4] D,
               uint32 count of texture mappings, each: string slot name,
                   int32 slot, string texture name
    node tree  one root node, depth first; each node is
               int32 class, string name, uint32 child count, uint8 active,
               then by class:
               1 Base     float[16] matrix (row-vector layout, translation
                          in elements 12..14)
               2 Mesh     uint8 cast shadows, uint8 visible, uint8 transparent,
                          uint32 vertex count, 44 bytes each (float[3] pos,
                          float[3] normal, float[2] uv, float[3] tangent),
                          uint32 index count, uint16 each,
                          uint32 material id, uint32 layer, float lod in,
                          float lod out, float[3] sphere centre,
                          float sphere radius, uint8 renderable
               3 Skinned  uint8 cast shadows, uint8 visible, uint8 transparent,
                          uint32 bone count, each: string name, float[16],
                          uint32 vertex count, 76 bytes each (the 44 above,
                          float[4] weights, float[4] bone indices),
                          uint32 index count, uint16 each,
                          uint32 material id, uint32 layer, 8 bytes
               then its children.

Mesh vertices are in the space of the nearest Base node above them; a Mesh
node has no transform of its own.

Blender 5.1.2+ compatible.
"""

from __future__ import annotations

import io
import math
import os
import struct
import sys
from array import array
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

try:
    import numpy as _np
except Exception:  # pragma: no cover - numpy is optional
    _np = None


MAGIC = b"sc6969"
_BIG_ENDIAN = sys.byteorder == "big"

VERTEX_SIZE = 44
SKINNED_VERTEX_SIZE = 76
_DEFAULT_SKIN = struct.pack("<8f", 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
_ZERO_VECTORS = (0.0,) * 9


class KN5Error(Exception):
    """The file is not a KN5 this module can read, or the data cannot be
    written as one."""


class NodeType(Enum):
    """Node classes, numbered as the file stores them."""
    Base = 1
    Mesh = 2
    SkinnedMesh = 3


@dataclass
class Vector3:
    """3D Vector"""
    x: float
    y: float
    z: float

    def to_tuple(self) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z)

    def __mul__(self, scalar: float) -> 'Vector3':
        """Scalar multiplication"""
        return Vector3(self.x * scalar, self.y * scalar, self.z * scalar)

    def __rmul__(self, scalar: float) -> 'Vector3':
        return self.__mul__(scalar)

    @classmethod
    def from_tuple(cls, t: Tuple[float, float, float]) -> 'Vector3':
        return cls(t[0], t[1], t[2])


class Matrix44:
    """4x4 transform in column-vector convention, the one Blender's mathutils
    uses: translation sits in m[0][3], m[1][3] and m[2][3].

    KN5 stores the transpose of this (DirectX row-vector layout); the reader
    and writer convert, so code using this class never sees that."""

    def __init__(self, m: Optional[List[List[float]]] = None):
        if m is None:
            self.m = [
                [1.0, 0.0, 0.0, 0.0],
                [0.0, 1.0, 0.0, 0.0],
                [0.0, 0.0, 1.0, 0.0],
                [0.0, 0.0, 0.0, 1.0],
            ]
        else:
            self.m = [[float(value) for value in row] for row in m]

    @classmethod
    def from_list(cls, values: List[float]) -> 'Matrix44':
        """Create from 16 floats, row by row."""
        m = cls()
        for i in range(4):
            for j in range(4):
                m.m[i][j] = float(values[i * 4 + j])
        return m

    def to_list(self) -> List[float]:
        """The 16 floats, row by row."""
        result = []
        for row in self.m:
            result.extend(row)
        return result

    @classmethod
    def from_file_list(cls, values) -> 'Matrix44':
        """Create from the 16 floats as a KN5 file stores them."""
        m = cls()
        for i in range(4):
            for j in range(4):
                m.m[i][j] = values[j * 4 + i]
        return m

    def to_file_list(self) -> List[float]:
        """The 16 floats in the order a KN5 file stores them."""
        return [self.m[c][r] for r in range(4) for c in range(4)]

    def is_identity(self) -> bool:
        for i in range(4):
            for j in range(4):
                if self.m[i][j] != (1.0 if i == j else 0.0):
                    return False
        return True

    def copy(self) -> 'Matrix44':
        return Matrix44(self.m)

    def scale(self, scalar: float) -> 'Matrix44':
        """Copy with the translation scaled."""
        scaled = self.copy()
        scaled.m[0][3] *= scalar
        scaled.m[1][3] *= scalar
        scaled.m[2][3] *= scalar
        return scaled

    def __eq__(self, other) -> bool:
        return isinstance(other, Matrix44) and self.m == other.m

    def __repr__(self) -> str:
        return "Matrix44(%r)" % (self.m,)


@dataclass
class Vertex:
    """Mesh vertex with attributes"""
    position: Vector3
    normal: Vector3
    uv: Tuple[float, float]
    tangent: Optional[Vector3] = None
    color: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)


@dataclass
class TextureMapping:
    """One texture slot of a material, e.g. ("txDiffuse", 0, "body.dds")."""
    name: str
    slot: int
    texture: str


@dataclass
class Texture:
    """A texture embedded in the KN5 (the bytes of a DDS or PNG file).

    ``stub`` marks an entry that is only an inactive flag with no name or
    data: some protected cars pad their texture table with these, and the
    game skips them.  They are written back as they were."""
    name: str
    data: bytes
    active: int = 1
    stub: bool = False


_LEGACY_SLOTS = (("txDiffuse", "texture_diffuse", 0),
                 ("txNormal", "texture_normal", 1),
                 ("txMaps", "texture_specular", 2))


@dataclass
class Material:
    """KN5 material.

    ``properties`` maps each shader property to its first value (ValueA);
    ``property_vectors`` keeps the other nine floats (ValueB, C and D) for
    each, so nothing is lost on the way back out."""
    name: str
    shader_name: str = "ksPerPixel"
    texture_diffuse: Optional[str] = None
    texture_normal: Optional[str] = None
    texture_specular: Optional[str] = None
    properties: Dict[str, float] = field(default_factory=dict)
    blend_mode: int = 0
    alpha_tested: bool = False
    depth_mode: int = 0
    property_vectors: Dict[str, Tuple[float, ...]] = field(default_factory=dict)
    texture_mappings: List[TextureMapping] = field(default_factory=list)

    def mappings_for_writing(self) -> List[TextureMapping]:
        if self.texture_mappings:
            return self.texture_mappings
        out = []
        for slot_name, attr, slot in _LEGACY_SLOTS:
            texture = getattr(self, attr)
            if texture:
                out.append(TextureMapping(slot_name, slot, texture))
        return out


def _vertex_dtype(skinned: bool):
    fields = [("position", "<f4", (3,)), ("normal", "<f4", (3,)),
              ("uv", "<f4", (2,)), ("tangent", "<f4", (3,))]
    if skinned:
        fields += [("weights", "<f4", (4,)), ("bone_indices", "<f4", (4,))]
    return _np.dtype(fields)


def _xyz(value) -> Tuple[float, float, float]:
    if value is None:
        return (0.0, 0.0, 0.0)
    if hasattr(value, "x"):
        return (float(value.x), float(value.y), float(value.z))
    return (float(value[0]), float(value[1]), float(value[2]))


def _fallback_tangent(normal) -> Tuple[float, float, float]:
    """Any unit vector at right angles to the normal, for vertices that come
    without a tangent."""
    nx, ny, nz = _xyz(normal)
    ax, ay, az = (0.0, 1.0, 0.0) if abs(ny) < 0.9 else (1.0, 0.0, 0.0)
    tx, ty, tz = ay * nz - az * ny, az * nx - ax * nz, ax * ny - ay * nx
    length = math.sqrt(tx * tx + ty * ty + tz * tz)
    if length < 1e-12:
        return (1.0, 0.0, 0.0)
    return (tx / length, ty / length, tz / length)


class Mesh:
    """KN5 mesh data.

    Vertices read from a file stay as the packed bytes they were stored as
    until something asks for ``vertices``; ``vertex_arrays`` and
    ``set_vertex_arrays`` work on them with numpy without unpacking each one.
    ``bones`` is None for a plain mesh and a list of (name, Matrix44) for a
    skinned one."""

    def __init__(self, name: str = "", vertices=None, indices=None,
                 material_id: int = 0, layer_id: int = 0,
                 lod_in: float = 0.0, lod_out: float = 0.0,
                 bounding_center: Optional[Vector3] = None,
                 bounding_radius: Optional[float] = None,
                 renderable: bool = True, bones=None,
                 skin_tail: Optional[bytes] = None):
        self.name = name
        self.material_id = material_id
        self.layer_id = layer_id
        self.lod_in = lod_in
        self.lod_out = lod_out
        self.bounding_center = bounding_center
        self.bounding_radius = bounding_radius
        self.renderable = renderable
        self.bones = bones
        self.skin_tail = skin_tail if skin_tail is not None else bytes(8)
        self.indices = indices if indices is not None else []
        self._vertices = list(vertices) if vertices is not None else []
        self._blob = None

    @classmethod
    def from_packed(cls, name: str, blob, indices, **kw) -> 'Mesh':
        mesh = cls(name, None, indices, **kw)
        mesh._vertices = None
        mesh._blob = blob
        return mesh

    @property
    def skinned(self) -> bool:
        return self.bones is not None

    @property
    def stride(self) -> int:
        return SKINNED_VERTEX_SIZE if self.skinned else VERTEX_SIZE

    @property
    def vertex_count(self) -> int:
        if self._vertices is not None:
            return len(self._vertices)
        if self._blob is not None:
            return len(self._blob) // self.stride
        return 0

    @property
    def vertices(self) -> List[Vertex]:
        if self._vertices is None:
            self._vertices = self._decode()
        return self._vertices

    @vertices.setter
    def vertices(self, value) -> None:
        self._vertices = list(value)

    def copy(self) -> 'Mesh':
        """A copy that can be edited without touching this one."""
        dup = Mesh.__new__(Mesh)
        dup.__dict__.update(self.__dict__)
        if self._vertices is not None:
            dup._vertices = list(self._vertices)
        if self.bones is not None:
            dup.bones = list(self.bones)
        return dup

    def _decode(self) -> List[Vertex]:
        blob = self._blob
        if blob is None:
            return []
        fmt = "<11f32x" if self.skinned else "<11f"
        out = []
        for v in struct.iter_unpack(fmt, blob):
            out.append(Vertex(position=Vector3(v[0], v[1], v[2]),
                              normal=Vector3(v[3], v[4], v[5]),
                              uv=(v[6], v[7]),
                              tangent=Vector3(v[8], v[9], v[10])))
        return out

    def vertex_bytes(self):
        """The vertices exactly as the file stores them."""
        if self._vertices is None:
            return self._blob if self._blob is not None else b""
        pack = struct.Struct("<11f").pack
        skin = self._blob if self.skinned else None
        stride = self.stride
        chunks = []
        for i, vertex in enumerate(self._vertices):
            px, py, pz = _xyz(vertex.position)
            nx, ny, nz = _xyz(vertex.normal)
            if vertex.tangent is not None:
                tx, ty, tz = _xyz(vertex.tangent)
            else:
                tx, ty, tz = _fallback_tangent(vertex.normal)
            uv = vertex.uv if vertex.uv is not None else (0.0, 0.0)
            chunks.append(pack(px, py, pz, nx, ny, nz, float(uv[0]),
                               float(uv[1]), tx, ty, tz))
            if self.skinned:
                if skin is not None and (i + 1) * stride <= len(skin):
                    chunks.append(bytes(skin[i * stride + VERTEX_SIZE:
                                             (i + 1) * stride]))
                else:
                    chunks.append(_DEFAULT_SKIN)
        return b"".join(chunks)

    def vertex_arrays(self) -> dict:
        """numpy float32 copies: position, normal, uv and tangent (plus
        weights and bone_indices for a skinned mesh)."""
        if _np is None:
            raise RuntimeError("numpy is needed for Mesh.vertex_arrays()")
        rec = _np.frombuffer(self.vertex_bytes(),
                             dtype=_vertex_dtype(self.skinned),
                             count=self.vertex_count)
        return {name: rec[name].astype(_np.float32)
                for name in rec.dtype.names}

    def set_vertex_arrays(self, position=None, normal=None, uv=None,
                          tangent=None) -> None:
        """Replace any of the vertex attributes; the rest stay as they are."""
        if _np is None:
            raise RuntimeError("numpy is needed for Mesh.set_vertex_arrays()")
        rec = _np.frombuffer(self.vertex_bytes(),
                             dtype=_vertex_dtype(self.skinned),
                             count=self.vertex_count).copy()
        for name, value in (("position", position), ("normal", normal),
                            ("uv", uv), ("tangent", tangent)):
            if value is None:
                continue
            value = _np.asarray(value, dtype=_np.float32)
            if value.shape != rec[name].shape:
                raise ValueError("%s has shape %s, the mesh needs %s"
                                 % (name, value.shape, rec[name].shape))
            rec[name] = value
        self._blob = rec.tobytes()
        self._vertices = None

    def update_bounds(self, grow_only: bool = False) -> None:
        """Work out the bounding sphere again.  With grow_only the sphere the
        file had is kept and only made bigger when a vertex now lies outside
        it."""
        if self.skinned:
            return
        if _np is not None:
            points = self.vertex_arrays()["position"].astype(_np.float64)
        else:
            points = [_xyz(v.position) for v in self.vertices]
        if len(points) == 0:
            if self.bounding_center is None or self.bounding_radius is None:
                self.bounding_center = Vector3(0.0, 0.0, 0.0)
                self.bounding_radius = 0.0
            return

        if (grow_only and self.bounding_center is not None
                and self.bounding_radius is not None):
            cx, cy, cz = _xyz(self.bounding_center)
            need = _max_distance(points, (cx, cy, cz))
            if need > self.bounding_radius:
                self.bounding_radius = need * (1.0 + 1e-6) + 1e-6
            return

        if _np is not None:
            lo, hi = points.min(axis=0), points.max(axis=0)
            centre = tuple(float(c) for c in (lo + hi) * 0.5)
        else:
            lo = [min(p[k] for p in points) for k in range(3)]
            hi = [max(p[k] for p in points) for k in range(3)]
            centre = tuple((lo[k] + hi[k]) * 0.5 for k in range(3))
        self.bounding_center = Vector3(*centre)
        self.bounding_radius = _max_distance(points, centre) * (1.0 + 1e-6)


def _max_distance(points, centre) -> float:
    if _np is not None and not isinstance(points, list):
        diff = points - _np.asarray(centre, dtype=_np.float64)
        return float(_np.sqrt((diff * diff).sum(axis=1).max()))
    cx, cy, cz = centre
    return max(math.sqrt((p[0] - cx) ** 2 + (p[1] - cy) ** 2 + (p[2] - cz) ** 2)
               for p in points)


@dataclass(eq=False)
class Node:
    """KN5 scene node.  ``transform`` is only stored for Base nodes; a Mesh
    node given one is written as a Base node holding the mesh."""
    name: str
    node_type: NodeType = NodeType.Base
    transform: Matrix44 = field(default_factory=Matrix44)
    active: bool = True
    cast_shadow: bool = True
    visible: bool = True
    children: List['Node'] = field(default_factory=list)
    mesh: Optional[Mesh] = None
    transparent: bool = False


class KN5File:
    """KN5 file structure container"""

    MAGIC = MAGIC
    VERSIONS = (4, 5, 6)

    def __init__(self):
        self.version: int = 6
        self.header_extra: int = 0
        self.textures: List[Texture] = []
        self.materials: List[Material] = []
        self.root_node: Node = Node("root", NodeType.Base, Matrix44())
        self.trailing: bytes = b""

    @classmethod
    def read(cls, filepath) -> 'KN5File':
        return KN5Reader(filepath).read_file()

    def write(self, filepath) -> None:
        KN5Writer().write_file(self, filepath)

    def add_material(self, material: Material) -> int:
        """Add material and return its ID"""
        self.materials.append(material)
        return len(self.materials) - 1

    def add_node(self, node: Node, parent: Optional[Node] = None) -> None:
        """Add node to hierarchy"""
        if parent is None:
            parent = self.root_node
        parent.children.append(node)

    def iter_nodes(self) -> Iterator[Tuple[Node, Tuple[Node, ...]]]:
        """Every node, depth first, with the nodes above it (root first)."""
        stack = [(self.root_node, ())]
        while stack:
            node, parents = stack.pop()
            yield node, parents
            below = parents + (node,)
            for child in reversed(node.children):
                stack.append((child, below))


def read_materials(filepath) -> Tuple[List[Material], Dict[str, Tuple[int, int]]]:
    """The materials of a KN5 file and where each embedded texture sits in it
    ({name: (byte offset, size)}), without loading texture data or meshes, so
    it is quick even on a 100 MB car.  read_embedded_texture() fetches one
    texture's bytes."""
    import mmap
    with open(filepath, "rb") as handle:
        if os.fstat(handle.fileno()).st_size < 6:
            raise KN5Error("not an Assetto Corsa KN5 (the file is empty)")
        with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
            reader = KN5Reader(filepath)
            view = memoryview(mapped)
            try:
                return reader.parse_materials(view)
            finally:
                reader._view = None
                view.release()


def read_embedded_texture(filepath, offset: int, size: int) -> bytes:
    """The bytes of one embedded texture, as located by read_materials()."""
    with open(filepath, "rb") as handle:
        handle.seek(offset)
        data = handle.read(size)
    if len(data) != size:
        raise KN5Error("the file ends inside an embedded texture")
    return data


def encrypted_mesh_names(kn5: KN5File) -> set:
    """Names of the meshes whose real vertex data is kept encrypted after the
    node tree.  Custom Shaders Patch's protected KN5s do this: CSP swaps the
    encrypted originals in when the car loads, so the meshes in the tree are
    stand-ins and editing them does not change what the game shows.  Only
    the entry names are read here; nothing is decrypted."""
    tail = kn5.trailing or b""
    names = set()
    pos = 0
    while pos + 4 <= len(tail):
        length = struct.unpack_from("<I", tail, pos)[0]
        if length > 4096 or pos + 8 + length > len(tail):
            break
        key = bytes(tail[pos + 4:pos + 4 + length])
        pos += 4 + length
        size = struct.unpack_from("<I", tail, pos)[0]
        pos += 4 + size
        if pos > len(tail):
            break
        if key.startswith(b"ver.") and key.endswith(b".x"):
            names.add(key[4:-2].decode("utf-8", "surrogateescape"))
    return names


class KN5Reader:
    """Reads Assetto Corsa KN5 files."""

    def __init__(self, filepath: str):
        self.filepath = Path(filepath)
        self.data: Optional[bytes] = None
        self.pos: int = 0
        self.format_variant: str = "unknown"
        self._view = None

    def read_file(self) -> KN5File:
        """Read and parse the file."""
        with open(self.filepath, "rb") as handle:
            self.data = handle.read()
        return self.parse(self.data)

    def _header(self, view, kn5: KN5File) -> None:
        """Check the magic and read the version (and extra) into `kn5`."""
        self._view = view
        self.pos = 0
        head = bytes(view[:6])
        if head != MAGIC:
            if head[:4] == b"KN5\x00":
                raise KN5Error("this file was written by an old version of "
                               "this add-on in a layout Assetto Corsa cannot "
                               "read; export it again")
            raise KN5Error("not an Assetto Corsa KN5 (it should start with "
                           "'sc6969', this one starts with %r)" % head)
        self.pos = 6
        kn5.version = self._i32()
        if kn5.version > 5:
            kn5.header_extra = self._i32()
        if kn5.version not in KN5File.VERSIONS:
            raise KN5Error("KN5 version %d is not supported (4 to 6 are)"
                           % kn5.version)
        self.format_variant = "KN5 v%d" % kn5.version

    def parse_materials(self, view) -> Tuple[List[Material], Dict[str, Tuple[int, int]]]:
        """Only the materials, and where each embedded texture sits:
        {name: (byte offset, size)}.  Texture data and the node tree are
        skipped, so nothing big is touched."""
        kn5 = KN5File()
        self._header(view, kn5)
        where: Dict[str, Tuple[int, int]] = {}
        for _ in range(self._count("texture", 4)):
            active = self._i32()
            if active == 0 and not self._whole_texture_follows():
                continue
            name = self._string()
            size = self._u32()
            self._need(size)
            where.setdefault(name, (self.pos, size))
            self.pos += size
        materials = [self._read_material(kn5.version)
                     for _ in range(self._count("material", 18))]
        return materials, where

    def parse(self, data) -> KN5File:
        view = memoryview(data)
        kn5 = KN5File()
        self._header(view, kn5)

        for _ in range(self._count("texture", 4)):
            kn5.textures.append(self._read_texture())

        for _ in range(self._count("material", 18)):
            kn5.materials.append(self._read_material(kn5.version))

        kn5.root_node = self._read_node(0)
        if self.pos < len(view):
            kn5.trailing = bytes(view[self.pos:])
        return kn5

    # -- primitives -------------------------------------------------------

    def _need(self, count: int) -> None:
        if count < 0 or self.pos + count > len(self._view):
            raise KN5Error("the file ends early at byte %d (needed %d more)"
                           % (self.pos, count))

    def _unpack(self, fmt: str, size: int):
        self._need(size)
        values = struct.unpack_from(fmt, self._view, self.pos)
        self.pos += size
        return values

    def _i32(self) -> int:
        return self._unpack("<i", 4)[0]

    def _u32(self) -> int:
        return self._unpack("<I", 4)[0]

    def _u8(self) -> int:
        return self._unpack("<B", 1)[0]

    def _floats(self, count: int) -> Tuple[float, ...]:
        return self._unpack("<%df" % count, 4 * count)

    def _slice(self, count: int):
        self._need(count)
        piece = self._view[self.pos:self.pos + count]
        self.pos += count
        return piece

    def _string(self) -> str:
        length = self._u32()
        if length > 1 << 20:
            raise KN5Error("bad string length %d at byte %d"
                           % (length, self.pos - 4))
        return bytes(self._slice(length)).decode("utf-8", "surrogateescape")

    def _count(self, what: str, smallest: int) -> int:
        count = self._u32()
        if count * smallest > len(self._view) - self.pos:
            raise KN5Error("bad %s count %d at byte %d"
                           % (what, count, self.pos - 4))
        return count

    # -- structures -------------------------------------------------------

    def _read_texture(self) -> Texture:
        active = self._i32()
        if active == 0 and not self._whole_texture_follows():
            return Texture("", b"", 0, stub=True)
        name = self._string()
        size = self._u32()
        return Texture(name, self._slice(size), active)

    def _whole_texture_follows(self) -> bool:
        """After an active flag of 0: is there a name and data behind it, or
        is the flag the whole entry?"""
        view, pos = self._view, self.pos
        if pos + 8 > len(view):
            return False
        length = struct.unpack_from("<I", view, pos)[0]
        if not 0 < length <= 1024 or pos + 8 + length > len(view):
            return False
        try:
            name = bytes(view[pos + 4:pos + 4 + length]).decode("utf-8")
        except UnicodeDecodeError:
            return False
        if not name.isprintable():
            return False
        size = struct.unpack_from("<I", view, pos + 4 + length)[0]
        return pos + 8 + length + size <= len(view)

    def _read_material(self, version: int) -> Material:
        name = self._string()
        shader = self._string()
        blend = self._u8()
        alpha_tested = self._u8()
        depth = self._i32() if version > 4 else 0
        material = Material(name, shader, blend_mode=blend,
                            alpha_tested=bool(alpha_tested), depth_mode=depth)
        for _ in range(self._count("material property", 44)):
            prop = self._string()
            values = self._floats(10)
            material.properties[prop] = values[0]
            material.property_vectors[prop] = values[1:]
        for _ in range(self._count("texture mapping", 12)):
            slot_name = self._string()
            slot = self._i32()
            texture = self._string()
            material.texture_mappings.append(
                TextureMapping(slot_name, slot, texture))
            for legacy_name, attr, _slot in _LEGACY_SLOTS:
                if slot_name == legacy_name:
                    setattr(material, attr, texture)
        return material

    def _read_node(self, depth: int) -> Node:
        if depth > 512:
            raise KN5Error("the node tree is nested too deep")
        class_id = self._i32()
        name = self._string()
        child_count = self._count("child node", 13)
        active = bool(self._u8())
        try:
            node_type = NodeType(class_id)
        except ValueError:
            raise KN5Error("unknown node class %d for %r at byte %d"
                           % (class_id, name, self.pos)) from None
        node = Node(name, node_type, Matrix44(), active=active)

        if node_type is NodeType.Base:
            node.transform = Matrix44.from_file_list(self._floats(16))
        else:
            node.cast_shadow = bool(self._u8())
            node.visible = bool(self._u8())
            node.transparent = bool(self._u8())
            bones = None
            if node_type is NodeType.SkinnedMesh:
                bones = []
                for _ in range(self._count("bone", 68)):
                    bone_name = self._string()
                    bones.append((bone_name,
                                  Matrix44.from_file_list(self._floats(16))))
            stride = SKINNED_VERTEX_SIZE if bones is not None else VERTEX_SIZE
            vertex_count = self._count("vertex", stride)
            blob = self._slice(vertex_count * stride)
            index_count = self._count("index", 2)
            indices = array("H")
            indices.frombytes(self._slice(index_count * 2))
            if _BIG_ENDIAN:
                indices.byteswap()
            material_id = self._u32()
            layer = self._u32()
            if bones is not None:
                node.mesh = Mesh.from_packed(
                    name, blob, indices, material_id=material_id,
                    layer_id=layer, bones=bones,
                    skin_tail=bytes(self._slice(8)))
            else:
                lod_in, lod_out, cx, cy, cz, radius = self._floats(6)
                renderable = bool(self._u8())
                node.mesh = Mesh.from_packed(
                    name, blob, indices, material_id=material_id,
                    layer_id=layer, lod_in=lod_in, lod_out=lod_out,
                    bounding_center=Vector3(cx, cy, cz),
                    bounding_radius=radius, renderable=renderable)

        for _ in range(child_count):
            node.children.append(self._read_node(depth + 1))
        return node


class KN5Writer:
    """Writes Assetto Corsa KN5 files."""

    def __init__(self):
        self._out = None

    def write_file(self, kn5: KN5File, filepath: str) -> None:
        """Write the file.  It goes to a temporary file first and replaces
        the target only once it is complete, so a failed write never leaves
        a broken car behind - even when writing over the file it was read
        from."""
        target = Path(filepath)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(target.name + ".tmp")
        try:
            with open(temp, "wb") as handle:
                self._out = handle
                self._write_all(kn5)
            os.replace(temp, target)
        except BaseException:
            try:
                os.remove(temp)
            except OSError:
                pass
            raise
        finally:
            self._out = None

    def to_bytes(self, kn5: KN5File) -> bytes:
        buffer = io.BytesIO()
        self._out = buffer
        try:
            self._write_all(kn5)
        finally:
            self._out = None
        return buffer.getvalue()

    # -- primitives -------------------------------------------------------

    def _write(self, data) -> None:
        self._out.write(data)

    def _pack(self, fmt: str, *values) -> None:
        self._out.write(struct.pack(fmt, *values))

    def _write_string(self, value: str) -> None:
        encoded = (value or "").encode("utf-8", "surrogateescape")
        self._pack("<I", len(encoded))
        self._write(encoded)

    # -- structures -------------------------------------------------------

    def _write_all(self, kn5: KN5File) -> None:
        version = int(kn5.version)
        if version not in KN5File.VERSIONS:
            raise KN5Error("cannot write KN5 version %d (4 to 6 are known)"
                           % version)
        self._write(MAGIC)
        self._pack("<i", version)
        if version > 5:
            self._pack("<i", int(getattr(kn5, "header_extra", 0)))

        self._pack("<I", len(kn5.textures))
        for texture in kn5.textures:
            self._pack("<i", int(texture.active))
            if getattr(texture, "stub", False):
                continue
            self._write_string(texture.name)
            self._pack("<I", len(texture.data))
            self._write(texture.data)

        materials = list(kn5.materials)
        if not materials:
            materials = [Material("default", "ksPerPixel")]
        self._pack("<I", len(materials))
        for material in materials:
            self._write_material(material, version)

        self._write_node(kn5.root_node, len(materials))
        if getattr(kn5, "trailing", b""):
            self._write(kn5.trailing)

    def _write_material(self, material: Material, version: int) -> None:
        self._write_string(material.name)
        self._write_string(material.shader_name or "ksPerPixel")
        self._pack("<BB", int(material.blend_mode) & 0xFF,
                   1 if material.alpha_tested else 0)
        if version > 4:
            self._pack("<i", int(material.depth_mode))
        self._pack("<I", len(material.properties))
        for name, value in material.properties.items():
            rest = tuple(material.property_vectors.get(name, _ZERO_VECTORS))
            rest = (rest + _ZERO_VECTORS)[:9]
            self._write_string(name)
            self._pack("<10f", float(value), *rest)
        mappings = material.mappings_for_writing()
        self._pack("<I", len(mappings))
        for mapping in mappings:
            self._write_string(mapping.name)
            self._pack("<i", int(mapping.slot))
            self._write_string(mapping.texture)

    def _write_node(self, node: Node, material_count: int) -> None:
        mesh = node.mesh
        if mesh is not None and not node.transform.is_identity():
            inner = Node(node.name, node.node_type, Matrix44(), node.active,
                         node.cast_shadow, node.visible, [], mesh,
                         node.transparent)
            wrapper = Node(node.name, NodeType.Base, node.transform,
                           node.active, children=[inner] + list(node.children))
            self._write_node(wrapper, material_count)
            return

        if mesh is None:
            class_id = NodeType.Base.value
        elif mesh.skinned:
            class_id = NodeType.SkinnedMesh.value
        else:
            class_id = NodeType.Mesh.value
        self._pack("<i", class_id)
        self._write_string(node.name)
        self._pack("<I", len(node.children))
        self._pack("<B", 1 if node.active else 0)

        if mesh is None:
            self._pack("<16f", *node.transform.to_file_list())
        else:
            self._write_mesh(node, mesh, material_count)

        for child in node.children:
            self._write_node(child, material_count)

    def _write_mesh(self, node: Node, mesh: Mesh, material_count: int) -> None:
        self._pack("<BBB", 1 if node.cast_shadow else 0,
                   1 if node.visible else 0, 1 if node.transparent else 0)
        if mesh.skinned:
            self._pack("<I", len(mesh.bones))
            for bone_name, matrix in mesh.bones:
                self._write_string(bone_name)
                self._pack("<16f", *matrix.to_file_list())

        vertex_count = mesh.vertex_count
        self._pack("<I", vertex_count)
        self._write(mesh.vertex_bytes())

        indices = mesh.indices
        if not (isinstance(indices, array) and indices.typecode == "H"):
            try:
                indices = array("H", indices)
            except OverflowError:
                raise KN5Error(
                    "mesh %r has more than 65,536 vertices; KN5 meshes use "
                    "16-bit indices, so split it into smaller meshes"
                    % node.name) from None
        if len(indices) and max(indices) >= vertex_count:
            raise KN5Error("mesh %r uses vertex %d but has only %d"
                           % (node.name, max(indices), vertex_count))
        if not 0 <= int(mesh.material_id) < material_count:
            raise KN5Error("mesh %r uses material %d but there are only %d"
                           % (node.name, mesh.material_id, material_count))
        if _BIG_ENDIAN:
            indices = array("H", indices)
            indices.byteswap()
        self._pack("<I", len(indices))
        self._write(indices.tobytes())

        self._pack("<II", int(mesh.material_id), int(mesh.layer_id))
        if mesh.skinned:
            self._write((bytes(mesh.skin_tail) + bytes(8))[:8])
            return
        if mesh.bounding_center is None or mesh.bounding_radius is None:
            mesh.update_bounds()
        cx, cy, cz = _xyz(mesh.bounding_center)
        self._pack("<6f", float(mesh.lod_in), float(mesh.lod_out),
                   cx, cy, cz, float(mesh.bounding_radius))
        self._pack("<B", 1 if mesh.renderable else 0)
