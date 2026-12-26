"""M2 step 1 (second half): the City's "Volumes bâtis" and the test of whether they align with BD TOPO.

Alignment metric: the outline of the built mass in each dataset (boundary of the union of all polygons)
is compared by sampling a point every 2 m along the BD TOPO outline and measuring its distance to the
Volumes bâtis outline. The datasets "align within 1 m" if the 90th percentile of that distance is at
most 1 m. Only then are BD TOPO footprints split into volumes.
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import shapely

from . import bdtopo, grid, test_area
from .common import INTERIM, RAW_AREA, TO_WGS, download

URL = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/volumesbatisparis/exports/geojson"
OUT = INTERIM / "volumes_batis.gpkg"
ALIGN = INTERIM / "volumes_alignment.json"
TOLERANCE = 1.0


def load() -> gpd.GeoDataFrame:
    if OUT.exists():
        return gpd.read_file(OUT)
    area = grid.build_area()
    x0, y0, x1, y1 = area.buffer(20).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    raw = download(URL, RAW_AREA / "paris" / "volumes_batis.geojson", tag="paris-opendata", timeout=900,
                   params={"where": f"in_bbox(geom, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    g = gpd.read_file(raw).to_crs(2154)
    g = g[g.intersects(area)][["n_sq_vb", "c_nat_b", "l_nat_b", "nb_pl", "h_et_max", "l_plan_h", "l_plan_h_i", "geometry"]]
    g = g.reset_index(drop=True)
    g.to_file(OUT, driver="GPKG")
    return g


def alignment() -> dict:
    if ALIGN.exists():
        return json.loads(ALIGN.read_text())
    area = test_area.polygon()
    b = bdtopo.load()
    v = load()
    bo = shapely.union_all(b.geometry.values).intersection(area).boundary
    vo = shapely.union_all(v.geometry.make_valid().values).boundary
    d = np.arange(0, bo.length, 2.0)
    pts = shapely.line_interpolate_point(bo, d)
    # ignore samples on the clipping edge of the test area itself
    keep = shapely.distance(pts, area.boundary) > 2.0
    dist = shapely.distance(pts[keep], vo)
    out = {"samples": int(keep.sum()), "median_m": float(np.median(dist)), "p90_m": float(np.percentile(dist, 90)),
           "p95_m": float(np.percentile(dist, 95)), "share_within_1m": float((dist <= 1.0).mean()),
           "bdtopo_polygons": int(len(b)), "volumes": int(len(v)),
           "volume_kinds": {str(k): int(n) for k, n in v.l_nat_b.value_counts().items()},
           "tolerance_m": TOLERANCE}
    out["aligned"] = out["p90_m"] <= TOLERANCE
    ALIGN.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return out


if __name__ == "__main__":
    print(json.dumps(alignment(), indent=1, ensure_ascii=False))
