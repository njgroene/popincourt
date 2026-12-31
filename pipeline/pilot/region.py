"""The pilot's region: the cells of paris11 that the convex hull of five métro stations, grown by 120 m, touches.

    AREA=paris11 uv run python -m pipeline.pilot.region      writes pipeline/pilot/region.json and prints the cells
"""
from __future__ import annotations

import json
from pathlib import Path

import shapely

STATIONS = ["Oberkampf", "Saint-Ambroise", "Richard Lenoir", "Bréguet-Sabin", "Bastille"]
GROW = 120.0
FILE = Path(__file__).with_name("region.json")


def cells() -> list[tuple[int, int]]:
    """The region's cells, as (ix, iy), from region.json."""
    return [tuple(int(v) for v in n.replace("cell_", "").split("_")) for n in json.loads(FILE.read_text())["cells"]]


def make() -> dict:
    from .. import area, grid
    from ..common import load_origin
    ox, oy = load_origin()
    m = json.loads((area.ROOT / "data" / "areas" / "paris" / "out" / "metro.json").read_text())
    at = {s["name"]: (s["x"] + ox, s["y"] + oy) for s in m["stations"] if s["name"] in STATIONS}
    assert len(at) == len(STATIONS), sorted(set(STATIONS) - set(at))
    hull = shapely.MultiPoint(list(at.values())).convex_hull.buffer(GROW)
    sel = sorted(k for k, b in grid.cells().items() if b.intersection(hull).area > 0)
    out = {"area": area.NAME, "stations": {k: [round(x - ox, 1), round(y - oy, 1)] for k, (x, y) in at.items()}, "grow_m": GROW,
           "cells": [grid.cell_name(*k) for k in sel], "hull_wkt": shapely.to_wkt(hull, rounding_precision=2)}
    FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


if __name__ == "__main__":
    r = make()
    print(len(r["cells"]), "cells:", " ".join(r["cells"]))
