"""Data for the viewer's mini map: roadway polygons, open water, named street centrelines and the métro stations,
in local coordinates (x east, y north, metres from the origin). Buildings come from collision.json."""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, Polygon
from shapely.ops import linemerge

from . import grid, osm, pathcheck, railway, test_area
from .common import OUT, load_origin

FILE = OUT / "minimap.json"
STREETS = {"primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian"}


def run() -> dict:
    ox, oy = load_origin()
    area = grid.build_area()
    loc = lambda coords: [[round(x - ox, 1), round(y - oy, 1)] for x, y in coords]
    g = gpd.read_file(OUT / "ground_classes.gpkg")
    road = g[g.cls == "roadway"].geometry.iloc[0].simplify(0.4)
    roadway = [[loc(p.exterior.coords)] + [loc(r.coords) for r in p.interiors]
               for p in getattr(road, "geoms", [road]) if p.area > 4]
    ways = osm.ways(lambda t: "name" in t and t.get("highway") in STREETS)
    ways = ways[ways.intersects(area)]
    streets = []
    for name, grp in ways.groupby([t["name"] for t in ways.tags]):
        m = linemerge(MultiLineString(list(grp.geometry))).intersection(area).simplify(0.8)
        for line in getattr(m, "geoms", [m]):
            if line.geom_type == "LineString" and line.length > 8:
                streets.append({"name": name, "pts": loc(line.coords)})
    f = test_area.facts()
    col = json.loads((OUT / "collision.json").read_text())
    rw = railway.load()
    # railway land: the closed land that is not a river's lower quay (those are ground like any other on the map)
    quays = shapely.union_all([Polygon(r[0], r[1:]).buffer(0) for r in col.get("quays", [])] or [Polygon()]).buffer(0.5)
    land = [r for r in col.get("closed", []) if not quays.contains(Polygon(r[0], r[1:]).buffer(0).representative_point())]
    out = {"roadway": roadway, "streets": streets, "water": col.get("water", []),
           "rail": {"land": land,
                    "tracks": [loc(LineString(t).simplify(0.8).coords) for t in rw["tracks"]]} if land else None,
           "stations": [{"name": st["name"], "x": round(st["x"] - ox, 1), "y": round(st["y"] - oy, 1)} for st in f["stations"]
                        if st["name"] not in pathcheck.left_out()]}
    FILE.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    return out


if __name__ == "__main__":
    o = run()
    print(len(o["roadway"]), "roadway polygons;", len(o["streets"]), "street lines;", FILE.stat().st_size, "bytes")
