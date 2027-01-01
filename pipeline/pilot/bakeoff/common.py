"""What the three bake-off builds share: the input table, the rule itself, the edits.

The rule is the export's own `add_tree` for the trees of one cell of the pilot region, on a flat ground (the
bake-off is about the build core, not the geometry); its input is a copy of the trees step's table cut to the
region (data/pilot/bakeoff/trees.parquet), so that the edits are made on the copy. A second rule, `cell`, makes the
cell's bytes from the trees part: the place where an identical output must stop the wave.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DIR = ROOT / "data" / "pilot" / "bakeoff"
TABLE = DIR / "trees.parquet"
ORIG = DIR / "trees.orig.parquet"
VERSION = os.environ.get("BAKE_VERSION", "1")      # the trees rule's version, for the bump that changes nothing
COLS = ["idbase", "x", "y", "height", "crown_r", "crown_base", "trunk_r", "ground_z"]   # what the rule reads
CELL = 150.0


def region():
    from pipeline.pilot import region
    return region.cells()


def make_table() -> None:
    """The input: the trees step's table, cut to the region's cells, as a plain table."""
    os.environ.setdefault("AREA", "paris11")
    from pipeline import trees
    from pipeline.common import load_origin
    ox, oy = load_origin()
    t = trees.load()
    t = pd.DataFrame({"idbase": t.idbase.astype(str), "x": t.geometry.x - ox, "y": t.geometry.y - oy, "height": t.height, "crown_r": t.crown_r,
                      "crown_base": t.crown_base, "trunk_r": t.trunk_r, "ground_z": t.ground_z, "espece": t.espece.astype(str)})
    t["ix"], t["iy"] = np.floor(t.x / CELL).astype(int), np.floor(t.y / CELL).astype(int)
    keep = set(region())
    t = t[[(a, b) in keep for a, b in zip(t.ix, t.iy)]].reset_index(drop=True)
    DIR.mkdir(parents=True, exist_ok=True)
    t.to_parquet(TABLE)
    t.to_parquet(ORIG)


def read_table() -> pd.DataFrame:
    return pd.read_parquet(TABLE)


def cut(t: pd.DataFrame, key) -> list:
    """The rows of one cell, only the columns the rule reads."""
    s = t[(t.ix == key[0]) & (t.iy == key[1])]
    return [tuple(r) for r in s[COLS].itertuples(index=False)]


def trees_part(rows) -> bytes:
    """The rule: each tree of the cell as the export draws it, on flat ground."""
    import zlib
    from pipeline.export import Mesh, add_tree, KERB
    m = Mesh()
    for idb, x, y, hgt, cr, cb, tr_, gz in rows:
        hsh = zlib.crc32(str(idb).encode())
        add_tree(m, x, y, KERB, hgt, cr, cb, tr_, (hsh & 255, (hsh >> 8) & 255))
    if not m.n:
        return b""
    return b"".join(np.ascontiguousarray(a).tobytes() for a in m.arrays())


def cell_bytes(key, part: bytes) -> bytes:
    """The rule downstream: the cell's bytes, made of the part (a header and the part)."""
    return f"cell {key[0]} {key[1]} {len(part)}\n".encode() + part


def edit(kind: str) -> str:
    """Make one edit on the copy; returns which cell it is in. `height`: one tree a metre taller; `unread`: a column
    the rule does not read; `undo`: back to the table as made."""
    if kind == "undo":
        import shutil
        shutil.copyfile(ORIG, TABLE)
        return ""
    t = read_table()
    i = int(np.flatnonzero((t.ix == 3) & (t.iy == -7))[0])
    if kind == "height":
        t.loc[i, "height"] += 1.0
    elif kind == "unread":
        t.loc[i, "espece"] = t.loc[i, "espece"] + "?"
    t.to_parquet(TABLE)
    return f"cell_{t.ix[i]}_{t.iy[i]}"


def file_hash() -> str:
    return hashlib.blake2b(TABLE.read_bytes(), digest_size=16).hexdigest()
