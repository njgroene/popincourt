"""The walkable area ("test area") of the active neighbourhood, built by rule from its config, and the
local origin.

`outline.kind` in config/areas/<name>.yaml says how the outline is drawn:
  hull     the convex hull of named métro stations and named streets, grown by `buffer_m`
  around   a disc of `radius_m` round `centre` (a métro station, or lon/lat)
  polygon  a GeoJSON file (WGS84), path relative to the repository
The outline is clipped to the district. The origin is `origin` (a station or lon/lat), else the centre
of an `around` outline, else the first station, else the outline's centroid.
"""
from __future__ import annotations

import json
import re

import geopandas as gpd
from shapely.geometry import MultiPoint, Point

from . import area, district, osm
from .common import OUT, ROOT, StopAndReport, TO_L93, TO_WGS

OUT_FILE = OUT / "test_area.geojson"
FACTS = OUT / "test_area_facts.json"


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("-", " ")).strip().casefold()


def _stations():
    return osm.nodes(lambda t: t.get("railway") == "station" and (t.get("station") == "subway" or t.get("subway") == "yes"))


def _station(name: str, dist) -> tuple[int, Point]:
    st = _stations()
    hit = st[[_norm(t.get("name", "")) == _norm(name) for t in st.tags]]
    hit = hit[hit.within(dist)]
    if len(hit) != 1:
        raise StopAndReport(f"station {name!r}: {len(hit)} OSM station nodes inside the district (need exactly 1): "
                            f"{list(hit.osm_id)}")
    return int(hit.osm_id.iloc[0]), hit.geometry.iloc[0]


def _place(spec, dist) -> tuple[str, Point]:
    """A point from {station: name} or {lon:, lat:}."""
    if "station" in spec:
        node, p = _station(spec["station"], dist)
        return f"OSM subway station node {spec['station']} (node {node})", p
    return f"lon {spec['lon']}, lat {spec['lat']}", Point(TO_L93.transform(float(spec["lon"]), float(spec["lat"])))


def outline_geometry():
    """The outline as far as the config alone gives it (clipped to the district), or None when it names
    stations or streets, which OpenStreetMap has to place first. Lets the OpenStreetMap queries and the
    download plan be cut to the neighbourhood before anything about it has been fetched."""
    o = area.get("outline") or {}
    kind, c = o.get("kind"), o.get("centre") or {}
    if kind == "around" and "lon" in c:
        poly = Point(TO_L93.transform(float(c["lon"]), float(c["lat"]))).buffer(float(o["radius_m"]), quad_segs=16)
    elif kind == "district":
        poly = district.polygon()
    elif kind == "polygon":
        poly = gpd.read_file(ROOT / o["file"]).to_crs(2154).geometry.union_all()
    else:
        return None
    poly = poly.intersection(district.polygon())
    return poly if poly.geom_type == "Polygon" else max(poly.geoms, key=lambda g: g.area)


def build() -> dict:
    dist = district.polygon()
    o = area.get("outline") or {}
    kind = o.get("kind")
    facts: dict = {"area": area.NAME, "kind": kind}
    stations, first = [], None
    for name in o.get("stations", []) if kind == "hull" else []:
        node, p = _station(name, dist)
        stations.append({"name": name, "node": node, "x": p.x, "y": p.y})
    if kind == "hull":
        pts = [Point(s["x"], s["y"]) for s in stations]
        if not pts:
            raise StopAndReport("outline.kind hull needs at least one station")
        first = pts[0]
        named = osm.ways(lambda t: "name" in t)
        for st in o.get("streets", []):
            w = named[[t["name"] == st["name"] for t in named.tags]]
            vs = [Point(c) for g in w.geometry for c in g.coords]
            keep = [p for p in vs if "within_m" not in st or p.distance(first) <= st["within_m"]]
            facts[f"street {st['name']}"] = {"ways": len(w), "vertices": len(vs), "vertices_used": len(keep), "length_m": float(w.length.sum())}
            if len(keep) < 2:
                raise StopAndReport(f"street {st['name']!r} has {len(keep)} usable vertices: {facts}")
            pts += keep
        if len(stations) >= 2 and o.get("station_distance_m"):
            d, (lo, hi) = pts[0].distance(pts[1]), o["station_distance_m"]
            if not lo <= d <= hi:
                raise StopAndReport(f"distance between the first two stations {d:.1f} m is outside {lo}-{hi} m")
        hull = MultiPoint(pts).convex_hull
        facts["hull_km2"] = hull.area / 1e6
        poly = hull.buffer(o.get("buffer_m", 50))
    elif kind == "around":
        note, first = _place(o["centre"], dist)
        facts["centre"] = note
        poly = first.buffer(float(o["radius_m"]), quad_segs=16)
    elif kind == "district":          # the whole of the arrondissement(s)
        poly = dist
    elif kind == "polygon":
        poly = gpd.read_file(ROOT / o["file"]).to_crs(2154).geometry.union_all()
    else:
        raise StopAndReport(f"{area.FILE}: outline.kind must be hull, around, district or polygon, not {kind!r}")
    poly = poly.intersection(dist)
    if poly.geom_type != "Polygon":   # clipping can leave slivers: keep the main piece
        poly = max(poly.geoms, key=lambda g: g.area)
    facts["area_km2"] = poly.area / 1e6
    lo, hi = o.get("limits_km2", [0.05, 1.5])
    if not lo <= facts["area_km2"] <= hi:
        raise StopAndReport(f"area {facts['area_km2']:.4f} km2 is outside {lo}-{hi} km2: {facts}")

    if area.get("origin"):
        note, org = _place(area.get("origin"), dist)
    elif first is not None:
        note, org = facts.get("centre", f"first station of the outline ({stations[0]['name']})" if stations else "centre"), first
    else:
        note, org = "centroid of the outline", poly.centroid
    if not stations:   # every métro station inside the area, nearest the origin first
        st = _stations()
        st = st[st.within(poly)]
        seen = set()
        for r in sorted(st.itertuples(), key=lambda r: r.geometry.distance(org)):
            n = r.tags.get("name", "")
            if n and _norm(n) not in seen:
                seen.add(_norm(n))
                stations.append({"name": n, "node": int(r.osm_id), "x": r.geometry.x, "y": r.geometry.y})
    facts["stations"] = stations
    facts["origin_l93"] = [org.x, org.y]
    facts["origin_note"] = note
    if len(stations) >= 2:   # names the photo-coverage audit of the first area still reads
        facts["rl_l93"], facts["sa_l93"] = [stations[0]["x"], stations[0]["y"]], [stations[1]["x"], stations[1]["y"]]
        facts["rl_sa_distance_m"] = Point(facts["rl_l93"]).distance(Point(facts["sa_l93"]))

    OUT_FILE.unlink(missing_ok=True)
    gpd.GeoDataFrame([{"name": f"{area.NAME} test area", "area_km2": facts["area_km2"]}],
                     geometry=[poly], crs=2154).to_crs(4326).to_file(OUT_FILE, driver="GeoJSON")
    lon, lat = TO_WGS.transform(org.x, org.y)
    area.ORIGIN.write_text(json.dumps({
        "crs": "EPSG:2154", "x": round(org.x, 3), "y": round(org.y, 3),
        "wgs84": {"lon": round(lon, 7), "lat": round(lat, 7)},
        "note": f"Local origin of area {area.NAME} = {note}. Set by pipeline/test_area.py.",
    }, indent=2) + "\n")
    FACTS.write_text(json.dumps(facts, indent=2, ensure_ascii=False))
    return facts


def polygon():
    if not OUT_FILE.exists():
        build()
    return gpd.read_file(OUT_FILE).to_crs(2154).geometry.iloc[0]


def facts() -> dict:
    if not FACTS.exists() or "stations" not in json.loads(FACTS.read_text()):
        build()
    return json.loads(FACTS.read_text())


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, ensure_ascii=False))
