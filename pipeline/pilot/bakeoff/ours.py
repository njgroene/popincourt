"""The bake-off rule on the pilot's own core (pipeline/pilot/core.py)."""
from __future__ import annotations

import functools

from pipeline.pilot import core
from pipeline.pilot.bakeoff import common as C

_T = {}


@core.source("table")
def _table():
    """The whole table, read once per build (its file's hash is the read's digest)."""
    return C.file_hash()


@core.source("trees_of")
def _trees_of(ix, iy):
    """One cell's rows: only what the rule reads."""
    h = C.file_hash()
    if _T.get("h") != h:
        _T.update(h=h, t=C.read_table())
    return C.cut(_T["t"], (ix, iy))


@core.rule("bake_trees", version=C.VERSION, raw=True)
def bake_trees(ctx, key):
    return C.trees_part(ctx.read("trees_of", *key))


@core.rule("bake_cell", version=1, raw=True)
def bake_cell(ctx, key):
    return C.cell_bytes(key, ctx.need("bake_trees", key))


def build(keys=None):
    store = core.Store(C.DIR / "ours")
    b = core.Build(store)
    b.build("bake_cell", keys or C.region())
    return {"made": [(r, k) for r, k, _ in b.made], "same": [(r, k) for r, k, _ in b.same]}


def status(keys=None):
    return core.Build(core.Store(C.DIR / "ours")).status("bake_cell", keys or C.region())
