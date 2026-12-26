"""Buildings that BD TOPO leaves out, taken from Paris "Volumes bâtis" where LiDAR HD confirms them.

BD TOPO stays the footprint source. It misses some low buildings (single-storey workshops, lodges),
and each one missing shows up as a false opening in a street front. A Volumes bâtis polygon, or the
part of one, is added only if all of these hold:
  - it lies outside every BD TOPO footprint and is still at least MIN_AREA after removing anything
    narrower than 2 * SLIVER (the two sources disagree by up to about 1.5 m, which makes slivers);
  - LiDAR building-class points cover it at DENSITY points per square metre or more;
  - those points stand at least MIN_HEIGHT above the ground model.
Slits narrower than 2 * SEAL between an added piece and its BD TOPO neighbours are closed.
The height is the same measure as for BD TOPO footprints: 90th percentile of the building points
minus the ground. Without LiDAR HD nothing is added.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import shapely

from . import heights, lidar, test_area, volumes
from .common import INTERIM

OUT = INTERIM / "infill.gpkg"
SLIVER, MIN_AREA, DENSITY, MIN_HEIGHT, SEAL = 0.75, 12.0, 2.0, 2.5, 1.0
COLS = ["bid", "height", "ground_z", "height_source", "in_test_area", "geometry"]


def load() -> gpd.GeoDataFrame:
    if OUT.exists():
        return gpd.read_file(OUT)
    pts = lidar.points()
    rows = []
    if pts is not None:
        b = heights.load()
        built = shapely.union_all(b.geometry.values)
        d = lidar.dtm()
        strips = heights._Strips(pts["building"])
        area = test_area.polygon()
        v = volumes.load()
        for r in v[~v.within(built)].itertuples():
            rest = r.geometry.buffer(0).difference(built)
            core = rest.buffer(-SLIVER, join_style="mitre").buffer(SLIVER, join_style="mitre").intersection(rest)
            for k, p in enumerate(g for g in getattr(core, "geoms", [core]) if g.geom_type == "Polygon"):
                if p.area < MIN_AREA:
                    continue
                z = strips.within(p)
                if len(z) < DENSITY * p.area:
                    continue
                ring = np.asarray(p.exterior.coords)
                ground = float(np.percentile(lidar.sample_dtm(d, ring[:, 0], ring[:, 1]), 10))
                if float(np.median(z)) - ground < MIN_HEIGHT:
                    continue
                # the two sources do not meet exactly: close any slit narrower than 2 * SEAL against the neighbours
                near = built.intersection(p.buffer(5))
                # snapped to a millimetre grid: near-coincident edges of the two sources otherwise break the overlay
                near, p = shapely.set_precision(near, 0.001), shapely.set_precision(p, 0.001)
                sealed = shapely.set_precision(near.union(p).buffer(SEAL, join_style="mitre").buffer(-SEAL, join_style="mitre"), 0.001).difference(near)
                p = max((g for g in getattr(sealed, "geoms", [sealed]) if g.geom_type == "Polygon" and g.intersects(p)),
                        key=lambda g: g.area, default=p)
                rows.append((f"VB{int(r.n_sq_vb)}_{k}", float(np.percentile(z, 90)) - ground, ground,
                             "lidar-infill", bool(p.intersects(area)), p))
    g = gpd.GeoDataFrame(rows, columns=COLS, geometry="geometry", crs=2154)
    g.to_file(OUT, driver="GPKG")
    return g


if __name__ == "__main__":
    g = load()
    t = g[g.in_test_area]
    print(len(g), "added;", len(t), "in the test area;", round(t.geometry.area.sum()), "m2; median height",
          round(float(t.height.median()), 1))
