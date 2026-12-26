"""OpenStreetMap for the district buffered by 100 m: two Overpass queries (streets and places; shops),
each made once per set of arrondissements and cached for good. Every area in the same arrondissement
reads the same two files."""
from __future__ import annotations

import json

import geopandas as gpd
from shapely.geometry import LineString, Point, Polygon

from . import area, district
from .common import RAW, TO_L93, TO_WGS, http_get

OVERPASS = "https://overpass-api.de/api/interpreter"
# the 11th was fetched before areas existed and keeps its file names
_KEY = "district" if area.ARRONDISSEMENTS == [11] else "district_" + "-".join(str(a) for a in sorted(area.ARRONDISSEMENTS))
CACHE = RAW / "osm" / f"{_KEY}_buffer100.json"
SHOPS = RAW / "osm" / f"{_KEY}_buffer100_shops.json"


def _query() -> str:
    poly = district.polygon().buffer(100).simplify(5)
    poly = max(getattr(poly, "geoms", [poly]), key=lambda g: g.area)
    coords = " ".join(f"{lat:.6f} {lon:.6f}" for lon, lat in (TO_WGS.transform(x, y) for x, y in poly.exterior.coords))
    p = f'(poly:"{coords}")'
    return f"""[out:json][timeout:300][maxsize:1073741824];
(
  way{p}[highway];
  way{p}["area:highway"];
  way{p}[railway];
  way{p}[leisure];
  way{p}[landuse];
  way{p}[natural];
  way{p}[waterway];
  way{p}[man_made];
  way{p}[barrier];
  way{p}[amenity];
  node{p}[railway];
  node{p}[highway];
  node{p}[natural];
  node{p}[amenity];
  node{p}[barrier];
  node{p}[man_made];
  relation{p}[public_transport];
  relation{p}[type=multipolygon][highway];
  relation{p}[type=multipolygon][leisure];
  relation{p}[type=multipolygon][landuse];
);
out body geom;"""


def raw() -> dict:
    if not CACHE.exists():  # never re-query if the cache file exists
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        r = http_get(OVERPASS, method="POST", data={"data": _query()}, tag="overpass", timeout=600)
        r.raise_for_status()
        j = r.json()
        if "elements" not in j or not j["elements"]:
            raise RuntimeError("empty Overpass response: " + r.text[:300])
        CACHE.write_bytes(r.content)
    return json.loads(CACHE.read_text())


def _area() -> str:
    poly = district.polygon().buffer(100).simplify(5)
    poly = max(getattr(poly, "geoms", [poly]), key=lambda g: g.area)
    coords = " ".join(f"{lat:.6f} {lon:.6f}" for lon, lat in (TO_WGS.transform(x, y) for x, y in poly.exterior.coords))
    return f'(poly:"{coords}")'


def shops_raw() -> dict:
    """Shops, crafts and offices, which the first query left out. One query, cached, never repeated."""
    if not SHOPS.exists():
        p = _area()
        q = f"""[out:json][timeout:300];
(
  node{p}[shop]; way{p}[shop];
  node{p}[craft]; way{p}[craft];
  node{p}[office]; way{p}[office];
);
out body center;"""
        r = http_get(OVERPASS, method="POST", data={"data": q}, tag="overpass-shops", timeout=600)
        r.raise_for_status()
        j = r.json()
        if "elements" not in j or not j["elements"]:
            raise RuntimeError("empty Overpass response: " + r.text[:300])
        SHOPS.write_bytes(r.content)
    return json.loads(SHOPS.read_text())


def pois() -> gpd.GeoDataFrame:
    """Every shop, craft, office and amenity as a point (EPSG:2154), from both cached queries."""
    rows, seen = [], set()
    def add(e, lon, lat):
        k = (e["type"], e["id"])
        if k in seen:
            return
        seen.add(k)
        rows.append({"osm_type": e["type"], "osm_id": e["id"], "tags": e.get("tags", {}),
                     "geometry": Point(TO_L93.transform(lon, lat))})
    for e in shops_raw()["elements"]:
        if e["type"] == "node":
            add(e, e["lon"], e["lat"])
        elif "center" in e:
            add(e, e["center"]["lon"], e["center"]["lat"])
    for e in raw()["elements"]:
        t = e.get("tags", {})
        if "amenity" not in t:
            continue
        if e["type"] == "node":
            add(e, e["lon"], e["lat"])
        elif e["type"] == "way" and e.get("geometry"):
            g = e["geometry"]
            add(e, sum(p["lon"] for p in g) / len(g), sum(p["lat"] for p in g) / len(g))
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=2154)


def ways(pred=None) -> gpd.GeoDataFrame:
    """All ways (as lines, EPSG:2154) with their tags; optionally filtered by pred(tags)."""
    rows = []
    for e in raw()["elements"]:
        if e["type"] != "way" or "geometry" not in e:
            continue
        t = e.get("tags", {})
        if pred and not pred(t):
            continue
        pts = [TO_L93.transform(p["lon"], p["lat"]) for p in e["geometry"]]
        if len(pts) < 2:
            continue
        rows.append({"osm_id": e["id"], "tags": t, "closed": e["nodes"][0] == e["nodes"][-1], "geometry": LineString(pts)})
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=2154)


def nodes(pred=None) -> gpd.GeoDataFrame:
    rows = []
    for e in raw()["elements"]:
        if e["type"] != "node":
            continue
        t = e.get("tags", {})
        if pred and not pred(t):
            continue
        rows.append({"osm_id": e["id"], "tags": t, "geometry": Point(TO_L93.transform(e["lon"], e["lat"]))})
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=2154)


if __name__ == "__main__":
    j = raw()
    from collections import Counter
    print(j.get("osm3s"), Counter(e["type"] for e in j["elements"]))
