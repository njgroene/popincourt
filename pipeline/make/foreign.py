"""Exam 10c: a part from another maker. A mesh that comes neither from a rule nor from a hand file stands in for a
building's part (here the Cirque d'Hiver's), through the same interface a rule's part has.

    AREA=paris11 uv run python -m pipeline.make.foreign make <file.glb>     a stand-in made "elsewhere": a twenty-sided drum
                                                                              with a cone, plain glTF 2.0, metres, Y up, origin
                                                                              at the middle of its foot
    data/store/<area>/foreign.json: {"<bid>": {"glb": "<path>", "yaw_deg": 0}}  which part it stands in for

What a foreign part has to bring, or be given, to stand where a rule's part stood (each is a read of the `imported`
rule, so a change to any of them remakes it):
  - its anchor: where its origin stands (the building's footprint's centre) and at what height (the building's ground),
    and which way it faces: given by the building's row, not by the file;
  - its ground: which footprints give way to it. Here the landmark's footprint stays the one the landmarks step made, so
    nothing else moves. A mesh whose footprint is not that one needs the footprint changed upstream (see notes);
  - what the viewer's material reads off each vertex: COLOR_0 (class in r, the building's two hash bytes in g and b, a
    material code in a) and TEXCOORD_1. A plain mesh has none of it: walls and roofs are told apart here by the slope;
  - its collision: the side file's `buildings` entry is still the footprint's rings, from the row;
  - nothing it is not given: no shop, no door, no lit outline, no graffiti (those stay with their own parts and lists).
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np


def write_plain_glb(path: Path, pos: np.ndarray, idx: np.ndarray) -> None:
    """A minimal glTF 2.0 binary: one mesh, POSITION and indices, nothing else."""
    pos = np.ascontiguousarray(pos, np.float32)
    idx = np.ascontiguousarray(idx, np.uint32)
    bin_ = pos.tobytes() + idx.tobytes()
    gltf = {"asset": {"version": "2.0", "generator": "stand-in"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
            "buffers": [{"byteLength": len(bin_)}],
            "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": pos.nbytes}, {"buffer": 0, "byteOffset": pos.nbytes, "byteLength": idx.nbytes}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3", "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
                          {"bufferView": 1, "componentType": 5125, "count": len(idx), "type": "SCALAR"}]}
    js = json.dumps(gltf).encode()
    js += b" " * (-len(js) % 4)
    bin_ += b"\0" * (-len(bin_) % 4)
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(bin_), 0x004E4942) + bin_
    path.write_bytes(out)


def read_plain_glb(data: bytes) -> tuple[np.ndarray, np.ndarray]:
    """POSITION and indices of the first primitive of a GLB without compression."""
    magic, ver, n = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67, "not a GLB"
    off, js, bin_ = 12, None, None
    while off < n:
        ln, kind = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + ln]
        js, bin_ = (json.loads(chunk), bin_) if kind == 0x4E4F534A else (js, chunk)
        off += 8 + ln
    prim = js["meshes"][0]["primitives"][0]

    def acc(i):
        a = js["accessors"][i]
        bv = js["bufferViews"][a["bufferView"]]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
        k = {"VEC3": 3, "SCALAR": 1}[a["type"]]
        return np.frombuffer(bin_, dt, a["count"] * k, bv.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k) if k > 1 else \
            np.frombuffer(bin_, dt, a["count"], bv.get("byteOffset", 0) + a.get("byteOffset", 0))
    return acc(prim["attributes"]["POSITION"]).astype(np.float64), acc(prim["indices"]).astype(np.uint32)


def drum(sides=20, r=21.0, wall=16.0, top=30.0):
    """A stand-in a modeller might send: a drum and a cone (local metres, Y up), not from any rule of ours."""
    a = np.arange(sides) / sides * 2 * np.pi
    ring = np.column_stack([np.cos(a) * r, np.sin(a) * r])
    pos, idx = [], []
    for k in range(sides):                                # walls: a quad per side, its own four vertices (flat normals)
        p, q = ring[k], ring[(k + 1) % sides]
        base = len(pos)
        pos += [[p[0], 0, -p[1]], [q[0], 0, -q[1]], [q[0], wall, -q[1]], [p[0], wall, -p[1]]]
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    for k in range(sides):                                # the cone
        p, q = ring[k], ring[(k + 1) % sides]
        base = len(pos)
        pos += [[p[0], wall, -p[1]], [q[0], wall, -q[1]], [0, top, 0]]
        idx += [base, base + 1, base + 2]
    return np.array(pos), np.array(idx)


if __name__ == "__main__":
    if sys.argv[1] == "make":
        dest = Path(sys.argv[2]).resolve()               # it reads no area: it writes the one file named, never into an area's folders
        if any(part in ("areas", "store") and dest.parts[k - 1] == "data" for k, part in enumerate(dest.parts) if k):
            raise SystemExit(f"{dest}: a stand-in is written outside data/areas and data/store (variants.py new --mesh copies it in)")
        p, i = drum()
        write_plain_glb(Path(sys.argv[2]), p, i)
        print(f"wrote {sys.argv[2]}: {len(p)} vertices, {len(i) // 3} triangles")
