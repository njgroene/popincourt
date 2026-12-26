"""The quarters of the area: the City's administrative quarters (four to an arrondissement), each with a
place to start a walk from. The viewer lists them in its menu and names the one the walker is in.

Source: Paris open data, "Quartiers administratifs". A quarter is listed when at least four fifths of it
lie inside the area, so a small area has none. The start is on the pavement nearest the métro station
closest to the middle of the quarter, facing that middle.

Output: data/.../out/quarters.json, [{name, x, y, yaw, ring}] in local metres; yaw as the viewer takes it
(degrees, 0 = north, positive towards the west).
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import shapely
from shapely.ops import nearest_points

from . import area, test_area
from .common import OUT, RAW_AREA, download, load_origin
from .furniture import API

RESULT = OUT / "quarters.json"
SHARE, REACH, INSET = 0.8, 40.0, 1.5


def run() -> list[dict]:
    if RESULT.exists():
        return json.loads(RESULT.read_text())
    ars = ", ".join(str(int(a)) for a in area.ARRONDISSEMENTS)
    f = download(API.format("quartier_paris"), RAW_AREA / "paris" / "quartiers.geojson", tag="paris-opendata", params={"where": f"c_ar in ({ars})"})
    q = gpd.read_file(f).to_crs(2154)
    ta = test_area.polygon()
    ox, oy = load_origin()
    pavement = None
    gc = OUT / "ground_classes.gpkg"
    if gc.exists():
        g = gpd.read_file(gc)
        pavement = g[g.cls == "pavement"].geometry.union_all()
    stations = [shapely.Point(s["x"], s["y"]) for s in test_area.facts().get("stations", [])]
    out = []
    for r in q.sort_values("c_qu").itertuples():
        geom = r.geometry.buffer(0)
        if geom.intersection(ta).area < SHARE * geom.area:
            continue
        mid = geom.representative_point() if not geom.contains(geom.centroid) else geom.centroid
        inside = [s for s in stations if geom.contains(s)]
        p = min(inside, key=lambda s: s.distance(mid)) if inside else mid
        if pavement is not None:
            near = pavement.intersection(p.buffer(REACH)).buffer(-INSET)
            if not near.is_empty:
                p = nearest_points(near, p)[0]
        d = np.array([mid.x - p.x, mid.y - p.y])
        yaw = float(np.degrees(np.arctan2(-d[0], d[1]))) if np.hypot(*d) > 1 else 0.0
        ring = geom.simplify(3.0)
        ring = max(getattr(ring, "geoms", [ring]), key=lambda v: v.area)
        out.append({"name": r.l_qu, "x": round(p.x - ox, 2), "y": round(p.y - oy, 2), "yaw": round(yaw, 1),
                    "ring": [[round(x - ox, 1), round(y - oy, 1)] for x, y in ring.exterior.coords[:-1]]})
    RESULT.write_text(json.dumps(out, ensure_ascii=False))
    return out


if __name__ == "__main__":
    for v in run():
        print(v["name"], v["x"], v["y"], v["yaw"], len(v["ring"]), "points")
