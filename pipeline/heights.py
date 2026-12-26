"""M2 steps 2-4: a height for every building footprint.

First choice: LiDAR HD. height = 90th percentile of building-class points inside the footprint minus
the 10th percentile of ground-class points within 5 m outside it.
Fallbacks, per building, recorded in `height_source`:
  - no ground point within 5 m outside (footprint enclosed by other buildings): the ground model (DTM)
    under the footprint is used as the ground altitude ("lidar+dtm");
  - fewer than MIN_PTS building-class points inside: BD TOPO `hauteur` ("bdtopo");
  - neither available: DEFAULT_HEIGHT, or SMALL_DEFAULT_HEIGHT for footprints under SMALL_AREA ("default").
If no LiDAR HD tile covers the area at all, every building uses BD TOPO `hauteur`.
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import shapely

from . import bdtopo, grid, lidar, test_area
from .common import INTERIM, StopAndReport

OUT = INTERIM / "buildings.gpkg"
STATS = INTERIM / "heights_stats.json"
MIN_PTS = 10
DEFAULT_HEIGHT = 15.0
SMALL_AREA, SMALL_DEFAULT_HEIGHT = 20.0, 3.0


class _Strips:
    """Points sorted by x, so a footprint's candidates are one contiguous slice plus a y filter."""

    def __init__(self, xyz: np.ndarray):
        self.p = xyz[np.argsort(xyz[:, 0], kind="stable")]
        self.x = self.p[:, 0]

    def within(self, poly) -> np.ndarray:
        x0, y0, x1, y1 = poly.bounds
        c = self.p[np.searchsorted(self.x, x0):np.searchsorted(self.x, x1, side="right")]
        c = c[(c[:, 1] >= y0) & (c[:, 1] <= y1)]
        if not len(c):
            return c[:, 2]
        return c[shapely.contains_xy(poly, c[:, 0], c[:, 1]), 2]


def load() -> gpd.GeoDataFrame:
    if OUT.exists():
        return gpd.read_file(OUT)
    b = bdtopo.load()
    pts = lidar.points()
    area = test_area.polygon()
    rows = []
    if pts is None:
        mean_ground = float(np.nanmean(b.altitude_minimale_sol))
        for r in b.itertuples():
            h = r.hauteur if r.hauteur and r.hauteur > 0 else DEFAULT_HEIGHT
            g = r.altitude_minimale_sol if r.altitude_minimale_sol == r.altitude_minimale_sol else mean_ground
            rows.append((h, g, "bdtopo" if r.hauteur and r.hauteur > 0 else "default", 0, 0))
    else:
        d = lidar.dtm()
        bs, gs = _Strips(pts["building"]), _Strips(pts["ground"])
        for r in b.itertuples():
            zb = bs.within(r.geometry)
            zg = gs.within(r.geometry.buffer(5).difference(r.geometry))
            c = r.geometry.representative_point()
            ring = np.array(r.geometry.exterior.coords)
            dtm_g = float(np.percentile(lidar.sample_dtm(d, ring[:, 0], ring[:, 1]), 10))
            if len(zg) >= MIN_PTS:
                ground, src = float(np.percentile(zg, 10)), "lidar"
            else:
                ground, src = dtm_g, "lidar+dtm"
            if len(zb) >= MIN_PTS:
                h = float(np.percentile(zb, 90)) - ground
            elif r.hauteur and r.hauteur > 0:
                h, src = float(r.hauteur), "bdtopo"
            else:
                # no data at all: a tiny footprint is a kiosk or column, not a 15 m building
                h, src = (SMALL_DEFAULT_HEIGHT if r.geometry.area < SMALL_AREA else DEFAULT_HEIGHT), "default"
            if h < 2.0:  # LiDAR sees no volume here (demolished, or a canopy): keep a low stub, flagged
                h, src = max(h, 2.0), src + "+min2m"
            rows.append((h, ground, src, len(zb), len(zg)))
    b["height"], b["ground_z"], b["height_source"], b["n_building_pts"], b["n_ground_pts"] = zip(*rows)
    b["in_test_area"] = b.intersects(area).values
    t = b[b.in_test_area]
    stats = {"buildings_build_area": int(len(b)), "buildings_test_area": int(len(t)),
             "median_height_test_area": float(t.height.median()), "mean_height_test_area": float(t.height.mean()),
             "p10": float(t.height.quantile(.1)), "p90": float(t.height.quantile(.9)), "max": float(t.height.max()),
             "sources_test_area": {k: int(v) for k, v in t.height_source.value_counts().items()},
             "lidar_available": pts is not None}
    both = t[(t.hauteur > 0) & t.height_source.str.startswith("lidar")]
    if len(both):
        diff = both.height - both.hauteur
        stats["lidar_minus_bdtopo"] = {"n": int(len(both)), "median": float(diff.median()),
                                       "mean_abs": float(diff.abs().mean()), "p90_abs": float(diff.abs().quantile(.9))}
    STATS.write_text(json.dumps(stats, indent=2))
    if not 12 <= stats["median_height_test_area"] <= 30:
        raise StopAndReport(f"median building height {stats['median_height_test_area']:.2f} m is outside 12-30 m")
    b.to_file(OUT, driver="GPKG")
    return b


def stats() -> dict:
    load()
    return json.loads(STATS.read_text())


if __name__ == "__main__":
    print(json.dumps(stats(), indent=1))
