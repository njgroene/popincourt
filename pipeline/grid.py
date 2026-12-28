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


@functools.lru_cache(maxsize=1)
def _ground():
    """On the city's grid: the area's ground, its outline and BUILD_MARGIN round it, as far as its own downloads
    reach (an area built before it stood on the grid keeps the ground they were cut to: nothing is fetched again)."""
    g = test_area.polygon().buffer(BUILD_MARGIN)
    f = area.RAW_AREA / "extent.json"
    if f.exists():
        g = g.intersection(shapely.from_wkt(json.loads(f.read_text())["wkt"]))
    return g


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
