"""OpenStreetMap, asked for in bundles: each bundle is one Overpass query for one set of tags, made once
and kept for good. An identical query is never sent twice; a bundle an area needs and does not have
yet is one more query, not a new download of everything.

  base    streets, rails, green, water drawn as ways, barriers, amenities, stations (what every step reads)
  shops   shops, galleries, crafts and offices
  water   water mapped as relations (a canal or a basin with islands or locks), lock gates, waterway nodes
  art     public artworks (tourism=artwork): murals, graffiti walls, mosaics, sculptures; read by artworks.py alone
  extra   whatever `osm.extra` in the area config lists, e.g. ["way[bridge]", "relation[type=bridge]"]

`base` and `shops` are always needed; an area adds others with `osm.bundles: [water, art]` (plan.py suggests
water from what IGN maps there). Where the query reaches (`osm.scope`):
  area            the neighbourhood's outline and 200 m round it: small, and light on the Overpass server.
                  The default when the outline can be drawn without OpenStreetMap (a disc round a lon/lat,
                  a polygon file, the whole arrondissement).
  arrondissement  the whole arrondissement(s) and 100 m round them, shared by every area in them. Used when
                  the outline is given by station or street names (they have to be looked up first), and
                  whenever such an extract is already on disk.
"""
from __future__ import annotations

import functools
import hashlib
import json
import re

import geopandas as gpd
import shapely
from shapely.geometry import LineString, Point, Polygon

from . import area, district
from .common import RAW, RAW_AREA, TO_L93, TO_WGS, http_get

OVERPASS = "https://overpass-api.de/api/interpreter"
REACH = 200.0     # m: how far past the neighbourhood's outline an area-scoped query reaches (the build area ends at 100 m)
# the 11th was fetched before areas existed and keeps its file names
_KEY = "district" if area.ARRONDISSEMENTS == [11] else "district_" + "-".join(str(a) for a in sorted(area.ARRONDISSEMENTS))
CACHE = RAW / "osm" / f"{_KEY}_buffer100.json"            # the arrondissement-wide `base` and `shops`, where they exist
SHOPS = RAW / "osm" / f"{_KEY}_buffer100_shops.json"
REACH_FILE = RAW_AREA / "osm" / "reach.json"              # the shape an area's own queries were asked for (Lambert-93)
SPARE = 150.0     # m past the outline that shape must still cover for its answers to be used again (the build area and 50 m)

# bundle -> (selectors, how to write the answer out, ledger tag). {p} is the polygon filter.
_GALLERIES = " node{p}[tourism=gallery]; way{p}[tourism=gallery];"
BUNDLES = {
    "base": ("""way{p}[highway]; way{p}["area:highway"]; way{p}[railway]; way{p}[leisure]; way{p}[landuse]; way{p}[natural];
  way{p}[waterway]; way{p}[man_made]; way{p}[barrier]; way{p}[amenity];
  node{p}[railway]; node{p}[highway]; node{p}[natural]; node{p}[amenity]; node{p}[barrier]; node{p}[man_made];
  relation{p}[public_transport]; relation{p}[type=multipolygon][highway]; relation{p}[type=multipolygon][leisure];
  relation{p}[type=multipolygon][landuse];""", "out body geom;", "overpass"),
    "shops": ("node{p}[shop]; way{p}[shop]; node{p}[craft]; way{p}[craft]; node{p}[office]; way{p}[office];" + _GALLERIES, "out body center;", "overpass-shops"),
    "water": ("relation{p}[natural=water]; relation{p}[waterway]; node{p}[waterway]; way{p}[water]; way{p}[lock]; node{p}[lock];", "out body geom;", "overpass"),
    "art": ("node{p}[tourism=artwork]; way{p}[tourism=artwork]; relation{p}[tourism=artwork];", "out body geom;", "overpass-art"),
}
OWN = ("shops", "art")    # bundles read by their own steps only, never mixed into ways(), nodes() and relations()
_SELECTOR = re.compile(r"^(node|way|relation)(\[[\w:\"=~^$|.* -]+\])+$")


def _selectors(bundle: str) -> tuple[str, str, str]:
    if bundle == "extra":
        extra = area.get("osm.extra") or []
        bad = [x for x in extra if not _SELECTOR.match(x)]
        if bad:
            raise SystemExit(f"{area.FILE}: osm.extra takes selectors such as way[bridge] or relation[type=bridge], not {bad}")
        return " ".join(x.split("[", 1)[0] + "{p}[" + x.split("[", 1)[1] + ";" for x in extra), "out body geom;", "overpass"
    if bundle not in BUNDLES:
        raise SystemExit(f"{area.FILE}: no OpenStreetMap bundle {bundle!r}; there are {sorted(BUNDLES)} and `osm.extra`")
    return BUNDLES[bundle]


def needed() -> list[str]:
    """The bundles this area asks for."""
    out = ["base", "shops"] + [b for b in (area.get("osm.bundles") or []) if b not in ("base", "shops")]
    return out + (["extra"] if area.get("osm.extra") else [])


def _main(poly):
    return max(getattr(poly, "geoms", [poly]), key=lambda g: g.area)


def _filter(poly) -> str:
    coords = " ".join(f"{lat:.6f} {lon:.6f}" for lon, lat in (TO_WGS.transform(x, y) for x, y in poly.exterior.coords))
    return f'(poly:"{coords}")'


def query(bundle: str, poly) -> str:
    sel, out, _ = _selectors(bundle)
    head = "[out:json][timeout:300][maxsize:1073741824];" if bundle == "base" else "[out:json][timeout:300];"
    return f"{head}\n(\n  {sel.replace('{p}', _filter(poly))}\n);\n{out}"


def reach():
    """(scope, polygon) the queries of this area cover."""
    from . import test_area
    wide = RAW / "osm" / f"{_KEY}_buffer100.json"
    want = area.get("osm.scope")
    if want not in (None, "area", "arrondissement"):
        raise SystemExit(f"{area.FILE}: osm.scope is area or arrondissement, not {want!r}")
    outline = None if want == "arrondissement" or (want is None and wide.exists()) else test_area.outline_geometry()
    if outline is None:
        if want == "area":
            raise SystemExit(f"{area.FILE}: osm.scope area needs an outline that can be drawn without OpenStreetMap "
                             f"(a disc round a lon/lat, a polygon file); this one names stations or streets")
        return "arrondissement", _main(district.polygon().buffer(100).simplify(5))
    if REACH_FILE.exists():   # asked before: the same answers serve while they cover the build area with room to spare
        had = Polygon(json.loads(REACH_FILE.read_text())["ring"])
        if had.covers(outline.buffer(SPARE)):
            return "area", had
    return "area", _main(outline.buffer(REACH).simplify(2))


def where(bundle: str):
    """(file the bundle's answer is kept in, the query that fills it). The file's name carries the query's
    fingerprint when it is cut to the area. The shape asked for is kept (reach.json): an outline redrawn inside it,
    with 150 m to spare, reads the same answers; one that reaches further is a new question."""
    wide = RAW / "osm" / (f"{_KEY}_buffer100.json" if bundle == "base" else f"{_KEY}_buffer100_{bundle}.json")
    scope, poly = reach()
    if scope == "arrondissement" and bundle != "extra":
        return wide, query(bundle, poly)
    q = query(bundle, poly)
    def path(request):
        return (RAW if scope == "arrondissement" else RAW_AREA) / "osm" / f"{bundle}_{hashlib.sha1(request.encode()).hexdigest()[:8]}.json"
    # Keep using an existing area's shop extract. It still has shop=art and shop=frame.
    if bundle == "shops" and not path(q).exists():
        old = q.replace(_GALLERIES.format(p=_filter(poly)), "")
        if path(old).exists():
            return path(old), old
    return path(q), q


@functools.lru_cache(maxsize=None)
def bundle(name: str) -> dict:
    """The answer for one bundle, asked for once and never again while its file exists."""
    f, q = where(name)
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        r = http_get(OVERPASS, method="POST", data={"data": q}, tag=_selectors(name)[2], timeout=600)
        r.raise_for_status()
        j = r.json()
        if "elements" not in j or "error" in str(j.get("remark", "")).lower() or (name == "base" and not j["elements"]):
            raise RuntimeError(f"Overpass did not answer the {name} query: " + r.text[:300])
        f.write_bytes(r.content)
        scope, poly = reach()
        if scope == "area":                               # remember the shape, so a redrawn outline inside it asks nothing new
            REACH_FILE.write_text(json.dumps({"ring": [list(c) for c in poly.exterior.coords], "crs": "EPSG:2154",
                                              "note": "the shape this area's Overpass queries were asked for"}))
    return json.loads(f.read_text())


def raw() -> dict:
    return bundle("base")


def shops_raw() -> dict:
    """Shops, galleries, crafts and offices, which the base query leaves out."""
    return bundle("shops")


@functools.lru_cache(maxsize=None)
def _elements() -> list[dict]:
    """Everything but the shops and the artworks: the base bundle and whatever else the area asked for, each element once."""
    out, seen = [], set()
    for b in needed():
        if b in OWN:
            continue
        for e in bundle(b)["elements"]:
            k = (e["type"], e["id"])
            if k not in seen:
                seen.add(k)
                out.append(e)
    return out


def pois() -> gpd.GeoDataFrame:
    """Every shop, gallery, craft, office and amenity as a point (EPSG:2154), from both cached queries."""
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
        if "amenity" not in t and t.get("tourism") != "gallery":
            continue
        if e["type"] == "node":
            add(e, e["lon"], e["lat"])
        elif e["type"] == "way" and e.get("geometry"):
            g = e["geometry"]
            add(e, sum(p["lon"] for p in g) / len(g), sum(p["lat"] for p in g) / len(g))
    return _frame(rows, "osm_type", "osm_id", "tags")


def _frame(rows: list[dict], *columns: str) -> gpd.GeoDataFrame:
    """The rows as a frame, with its columns even when nothing matched (an area can have no Guimard railing)."""
    if rows:
        return gpd.GeoDataFrame(rows, geometry="geometry", crs=2154)
    return gpd.GeoDataFrame({c: [] for c in (*columns, "geometry")}, geometry="geometry", crs=2154)


def ways(pred=None) -> gpd.GeoDataFrame:
    """All ways (as lines, EPSG:2154) with their tags; optionally filtered by pred(tags)."""
    rows = []
    for e in _elements():
        if e["type"] != "way" or "geometry" not in e:
            continue
        t = e.get("tags", {})
        if pred and not pred(t):
            continue
        pts = [TO_L93.transform(p["lon"], p["lat"]) for p in e["geometry"]]
        if len(pts) < 2:
            continue
        rows.append({"osm_id": e["id"], "tags": t, "closed": e["nodes"][0] == e["nodes"][-1], "geometry": LineString(pts)})
    return _frame(rows, "osm_id", "tags", "closed")


def nodes(pred=None) -> gpd.GeoDataFrame:
    rows = []
    for e in _elements():
        if e["type"] != "node":
            continue
        t = e.get("tags", {})
        if pred and not pred(t):
            continue
        rows.append({"osm_id": e["id"], "tags": t, "geometry": Point(TO_L93.transform(e["lon"], e["lat"]))})
    return _frame(rows, "osm_id", "tags")


def relations(pred=None) -> gpd.GeoDataFrame:
    """Multipolygon relations as polygons (EPSG:2154) with their tags: outer rings less inner ones."""
    rows = []
    for e in _elements():
        t = e.get("tags", {})
        if e["type"] != "relation" or t.get("type") != "multipolygon" or (pred and not pred(t)):
            continue
        rings = {"outer": [], "inner": []}
        for m in e.get("members", []):
            if m.get("type") == "way" and len(m.get("geometry") or []) >= 2:
                rings["inner" if m.get("role") == "inner" else "outer"].append(LineString([TO_L93.transform(p["lon"], p["lat"]) for p in m["geometry"]]))
        outer = shapely.union_all(list(shapely.polygonize(rings["outer"]).geoms)) if rings["outer"] else Polygon()
        inner = shapely.union_all(list(shapely.polygonize(rings["inner"]).geoms)) if rings["inner"] else Polygon()
        g = outer.difference(inner).buffer(0)
        if not g.is_empty:
            rows.append({"osm_id": e["id"], "tags": t, "geometry": g})
    return _frame(rows, "osm_id", "tags")


if __name__ == "__main__":
    from collections import Counter
    print("reach:", reach()[0])
    for b in needed():
        f, _ = where(b)
        print(f"{b:6s} {'on disk' if f.exists() else 'not fetched':12s} {f}", Counter(e["type"] for e in bundle(b)["elements"]) if f.exists() else "")
