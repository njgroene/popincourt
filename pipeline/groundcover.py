"""What the open ground is made of: lawns, planting, gravel and sand, water, play surfaces.

Three sources, combined on a COVER_RES grid over the build area and turned into polygons:
  - OpenStreetMap (cached): mapped lawns, flowerbeds and shrub beds, gravel, water, playgrounds, boules
    pitches, and the outlines of parks and gardens;
  - LiDAR HD: cells with vegetation points between 0.4 and 3 m and nothing higher are shrubs or hedges;
  - IGN orthophotos, true colour and infrared (pipeline/ortho.py), classified per pixel and voted per cell:
      grass: NDVI = (NIR - R) / (NIR + R) above NDVI_MIN, and no LiDAR vegetation above 0.4 m (a tree crown
             is also green from above; under a crown the ground cannot be seen and is left alone);
      sand:  bright, warm and not green in true colour (stabilised sand, gravel, bare earth), no canopy.
The photographs are leaf-on and not corrected for building lean, and courtyards are mostly in shadow, so:
ground under tree crowns is unknown; a roof or facade leaning over a courtyard can be misread. To limit
that, photo-derived sand is used only on public ground (pavements and parks), never in courtyards, and
everything is clipped to open ground (not buildings, not carriageway) in pipeline/export.py.
Output: data/interim/groundcover.gpkg, one row per patch: cover (water, play, pitch, bed, grass, gravel,
park), source, geometry. Where patches overlap, export.py applies them in that order.
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import Polygon

from . import grid, ortho, osm, test_area, trees
from .common import INTERIM

OUT = INTERIM / "groundcover.gpkg"
STATS = INTERIM / "groundcover_stats.json"
COVER_RES = 1.0
NDVI_MIN, VOTE = 0.18, 0.6
MIN_CELLS = {"grass": 6, "bed": 4, "gravel": 12}
ORDER = ["water", "play", "pitch", "bed", "grass", "gravel", "park"]


def _osm() -> list[tuple]:
    def cover(t):
        if t.get("tunnel") or t.get("location") == "underground" or str(t.get("layer", "0")).startswith("-"):
            return None  # e.g. the canal in its vault under boulevard Richard-Lenoir
        if t.get("natural") == "water":
            return "water"
        if t.get("leisure") == "playground":
            return "play"
        if t.get("leisure") == "pitch" and t.get("sport") == "boules":
            return "pitch"
        if t.get("landuse") == "flowerbed" or t.get("natural") == "scrub":
            return "bed"
        if t.get("landuse") == "grass":
            return "grass"
        if t.get("landuse") == "gravel":
            return "gravel"
        if t.get("leisure") in ("park", "garden"):
            return "park"
        return None
    w = osm.ways(lambda t: cover(t) is not None)
    w = w[w.closed & w.intersects(grid.build_area())]
    rows = []
    for g, t in zip(w.geometry, w.tags):
        p = Polygon(g.coords).buffer(0)
        if not p.is_empty:
            rows.append((cover(t), "osm", t.get("name", ""), p))
    # water mapped as a relation: a canal or a basin with islands or locks (the `water` bundle, see osm.py)
    rel = osm.relations(lambda t: cover(t) == "water")
    for g, t in zip(rel.geometry, rel.tags):
        if g.intersects(grid.build_area()):
            rows += [("water", "osm", t.get("name", ""), p) for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"]
    return rows


def _patches(mask: np.ndarray, x0: float, y0: float, min_cells: int) -> list:
    """Connected groups of cells as smoothed polygons."""
    mask = ndimage.binary_opening(mask, np.ones((2, 2)))
    lab, n = ndimage.label(mask)
    if not n:
        return []
    size = ndimage.sum(mask, lab, np.arange(1, n + 1))
    keep = np.isin(lab, np.nonzero(size >= min_cells)[0] + 1)
    iy, ix = np.nonzero(keep)
    boxes = shapely.box(x0 + ix * COVER_RES, y0 + iy * COVER_RES, x0 + (ix + 1) * COVER_RES, y0 + (iy + 1) * COVER_RES)
    u = shapely.union_all(boxes)
    u = u.buffer(0.7, quad_segs=3).buffer(-0.7, quad_segs=3).simplify(0.35)  # round the staircase edges
    return [p for p in getattr(u, "geoms", [u]) if p.geom_type == "Polygon" and p.area >= min_cells * COVER_RES ** 2 * 0.5]


def load() -> gpd.GeoDataFrame:
    if OUT.exists():
        return gpd.read_file(OUT)
    rows = _osm()
    c = trees.canopy()
    if c is not None:
        gx0, gy0 = c["x0"], c["y0"]
        ny, nx = c["top"].shape
        veg, sand, seen = np.zeros((ny, nx), np.float32), np.zeros((ny, nx), np.float32), np.zeros((ny, nx), np.float32)
        k = int(round(COVER_RES / ortho.RES))
        for tx, ty in ortho.tiles():
            rgb, irc = ortho.tile("rgb", tx, ty).astype(np.float32), ortho.tile("irc", tx, ty).astype(np.float32)
            ndvi = (irc[..., 0] - irc[..., 1]) / (irc[..., 0] + irc[..., 1] + 1.0)
            r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
            is_veg = ndvi > NDVI_MIN
            is_sand = (ndvi < 0.05) & (r > 150) & (r - b > 28) & (r >= g) & (g > b)
            # pixel centres -> cover cells (the tile grid and the cover grid are not aligned)
            n = rgb.shape[0]
            px = tx + (np.arange(n) + 0.5) * ortho.RES
            py = ty + ortho.TILE - (np.arange(n) + 0.5) * ortho.RES
            ix = ((px - gx0) / COVER_RES).astype(int)
            iy = ((py - gy0) / COVER_RES).astype(int)
            okx, oky = (ix >= 0) & (ix < nx), (iy >= 0) & (iy < ny)
            II, JJ = np.meshgrid(iy[oky], ix[okx], indexing="ij")
            for acc, img in ((veg, is_veg), (sand, is_sand), (seen, np.ones_like(is_veg))):
                np.add.at(acc, (II, JJ), img[np.ix_(oky, okx)].astype(np.float32))
        seen = np.maximum(seen, 1)
        veg, sand = veg / seen, sand / seen
        top = c["top"]
        masks = {
            "grass": (veg > VOTE) & (top < 0.4),
            "bed": (c["low"] >= 3) & (top < 3.0) & (top > 0.4),
            "gravel": (sand > VOTE) & (top < 1.5),
        }
        for cover, mask in masks.items():
            src = "lidar" if cover == "bed" else "ortho"
            rows += [(cover, src, "", p) for p in _patches(mask, gx0, gy0, MIN_CELLS[cover])]
    g = gpd.GeoDataFrame(rows, columns=["cover", "source", "name", "geometry"], geometry="geometry", crs=2154)
    g = g[g.intersects(grid.build_area())].reset_index(drop=True)
    ta = test_area.polygon()
    t = g[g.intersects(ta)]
    STATS.write_text(json.dumps({"patches_test_area": {f"{a} ({b})": int(n) for (a, b), n in t.groupby(["cover", "source"]).size().items()},
                                 "area_m2_test_area_before_clipping": {f"{a} ({b})": round(float(v)) for (a, b), v in
                                                                       t.geometry.intersection(ta).area.groupby([t.cover, t.source]).sum().items()}}, indent=1))
    g.to_file(OUT, driver="GPKG")
    return g


if __name__ == "__main__":
    load()
    print(STATS.read_text())
