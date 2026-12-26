"""The 150 m cell grid and the build area (where M2 geometry is produced)."""
from __future__ import annotations

import math

import shapely

from . import test_area
from .common import CELL, load_origin

BUILD_MARGIN = 100.0  # geometry is built this far beyond the test area so its edge is not a cliff


def cell_name(ix: int, iy: int) -> str:
    return f"cell_{ix}_{iy}"


def cell_box(ix: int, iy: int):
    ox, oy = load_origin()
    return shapely.box(ox + ix * CELL, oy + iy * CELL, ox + (ix + 1) * CELL, oy + (iy + 1) * CELL)


def cells() -> dict[tuple[int, int], shapely.Polygon]:
    """Every cell that intersects the test area, keyed by (ix, iy), in EPSG:2154."""
    ox, oy = load_origin()
    area = test_area.polygon()
    x0, y0, x1, y1 = area.bounds
    out = {}
    for ix in range(math.floor((x0 - ox) / CELL), math.floor((x1 - ox) / CELL) + 1):
        for iy in range(math.floor((y0 - oy) / CELL), math.floor((y1 - oy) / CELL) + 1):
            b = cell_box(ix, iy)
            if b.intersects(area) and b.intersection(area).area > 0:
                out[(ix, iy)] = b
    return out


def build_area():
    """Union of the cells, limited to the test area buffered by BUILD_MARGIN (OSM data only reaches
    100 m beyond the district)."""
    return shapely.union_all(list(cells().values())).intersection(test_area.polygon().buffer(BUILD_MARGIN))


if __name__ == "__main__":
    c = cells()
    print(len(c), "cells; build area", build_area().area / 1e6, "km2; bounds", build_area().bounds)
