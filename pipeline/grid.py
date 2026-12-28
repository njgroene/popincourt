"""The 150 m cell grid and the build area (where M2 geometry is produced)."""
from __future__ import annotations

import math

import shapely

import functools
import json

from . import area, test_area
from .common import CELL, load_origin, own_origin  # noqa: F401  (own_origin is read through this module by the export)

BUILD_MARGIN = 100.0  # geometry is built this far beyond the test area so its edge is not a cliff
CITY = area.CITY      # the area stands on the city's grid: its cells are the city's, and a map takes each from one area


def cell_name(ix: int, iy: int) -> str:
    return f"cell_{ix}_{iy}"


def cell_box(ix: int, iy: int):
    ox, oy = load_origin()
    return shapely.box(ox + ix * CELL, oy + iy * CELL, ox + (ix + 1) * CELL, oy + (iy + 1) * CELL)


def on_disk():
    """The ground the downloads of every area cover between them (each area's `extent.json`, and those of the
    files an area set aside when it grew), or None."""
    held = [*(area.RAW / "areas").glob("*/extent.json"), *(area.RAW / "areas").glob("*/superseded_*/extent.json")]
    return shapely.union_all([shapely.from_wkt(json.loads(f.read_text())["wkt"]) for f in held]) if held else None


def ground_of(outline):
    """The ground an area of this outline is built on: the outline and BUILD_MARGIN round it. On the city's grid,
    an outline whose ground is on disk already (an arrondissement that was built as part of a larger area, or
    before it stood on the grid) is cut from that ground: its margin stops where the ground on disk stops, and
    nothing is fetched again. An outline on new ground has its whole margin, and a plan to fetch it."""
    want = outline.buffer(BUILD_MARGIN)
    have = on_disk() if CITY else None
    if have is not None and have.buffer(1.0).covers(outline):
        return shapely.union_all([p for p in getattr(want.intersection(have), "geoms", [want.intersection(have)]) if p.geom_type == "Polygon" and p.area > 1.0])
    return want


@functools.lru_cache(maxsize=1)
def _ground():
    """On the city's grid: the area's ground, as far as its own downloads reach (the plan cut them to `ground_of`
    its outline and wrote that down)."""
    g = test_area.polygon().buffer(BUILD_MARGIN)
    f = area.RAW_AREA / "extent.json"
    return g.intersection(shapely.from_wkt(json.loads(f.read_text())["wkt"])) if f.exists() else ground_of(test_area.polygon())


def cells() -> dict[tuple[int, int], shapely.Polygon]:
    """The area's cells, keyed by (ix, iy), in EPSG:2154: every cell that intersects the test area. On the city's
    grid, every cell its ground reaches, the margin included: what stands in the margin is drawn in its own cell,
    and a map takes that cell from the area that owns it."""
    ox, oy = load_origin()
    area_ = _ground() if CITY else test_area.polygon()
    x0, y0, x1, y1 = area_.bounds
    out = {}
    for ix in range(math.floor((x0 - ox) / CELL), math.floor((x1 - ox) / CELL) + 1):
        for iy in range(math.floor((y0 - oy) / CELL), math.floor((y1 - oy) / CELL) + 1):
            b = cell_box(ix, iy)
            if b.intersects(area_) and b.intersection(area_).area > 0:
                out[(ix, iy)] = b
    return out


def build_area():
    """Union of the cells, limited to the test area buffered by BUILD_MARGIN (OSM data only reaches
    100 m beyond the district)."""
    if CITY:
        return _ground()
    return shapely.union_all(list(cells().values())).intersection(test_area.polygon().buffer(BUILD_MARGIN))


if __name__ == "__main__":
    c = cells()
    print(len(c), "cells; build area", build_area().area / 1e6, "km2; bounds", build_area().bounds)
