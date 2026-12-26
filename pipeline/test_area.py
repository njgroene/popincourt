"""M1 step 3: build the test area by rule from OSM data, run its checks, set the local origin."""
from __future__ import annotations

import json
import re

import geopandas as gpd
from shapely.geometry import MultiPoint, Point, mapping
from shapely.ops import unary_union

from . import district, osm
from .common import CONFIG, OUT, StopAndReport, TO_WGS

OUT_FILE = OUT / "test_area.geojson"
FACTS = OUT / "test_area_facts.json"


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("-", " ")).strip().casefold()


def _station(name: str, dist) -> tuple[int, Point]:
    st = osm.nodes(lambda t: t.get("railway") == "station" and (t.get("station") == "subway" or t.get("subway") == "yes"))
    hit = st[[_norm(t.get("name", "")) == _norm(name) for t in st.tags]]
    hit = hit[hit.within(dist)]
    if len(hit) != 1:
        raise StopAndReport(f"station {name!r}: {len(hit)} OSM station nodes inside the district (need exactly 1): "
                            f"{list(hit.osm_id)}")
    return int(hit.osm_id.iloc[0]), hit.geometry.iloc[0]


def build() -> dict:
    dist = district.polygon()
    rl_id, rl = _station("Richard-Lenoir", dist)
    sa_id, sa = _station("Saint-Ambroise", dist)
    named = osm.ways(lambda t: "name" in t)
    amelot = named[[t["name"] == "Rue Amelot" for t in named.tags]]
    sedaine = named[[t["name"] == "Rue Sedaine" for t in named.tags]]
    amelot_pts = [Point(c) for g in amelot.geometry for c in g.coords]
    sedaine_all = [Point(c) for g in sedaine.geometry for c in g.coords]
    sedaine_pts = [p for p in sedaine_all if p.distance(rl) <= 500]

    facts = {
        "rl_node": rl_id, "sa_node": sa_id,
        "rl_l93": [rl.x, rl.y], "sa_l93": [sa.x, sa.y],
        "rl_wgs84": list(TO_WGS.transform(rl.x, rl.y)), "sa_wgs84": list(TO_WGS.transform(sa.x, sa.y)),
        "rl_sa_distance_m": rl.distance(sa),
        "amelot_ways": len(amelot), "amelot_vertices": len(amelot_pts), "amelot_length_m": float(amelot.length.sum()),
        "sedaine_ways": len(sedaine), "sedaine_vertices_total": len(sedaine_all),
        "sedaine_vertices_within_500m": len(sedaine_pts),
    }
    if not amelot_pts:
        raise StopAndReport("no OSM way named 'Rue Amelot'")
    if len(sedaine_pts) < 2:
        raise StopAndReport(f"rue Sedaine has {len(sedaine_pts)} vertices within 500 m of RL: {facts}")
    if not 150 <= facts["rl_sa_distance_m"] <= 400:
        raise StopAndReport(f"RL-SA distance {facts['rl_sa_distance_m']:.1f} m is outside 150-400 m: {facts}")

    hull = MultiPoint([rl, sa, *amelot_pts, *sedaine_pts]).convex_hull
    area = hull.buffer(50).intersection(dist)
    facts["hull_km2"] = hull.area / 1e6
    facts["area_km2"] = area.area / 1e6
    if not 0.20 <= facts["area_km2"] <= 0.80:
        raise StopAndReport(f"test area {facts['area_km2']:.4f} km2 is outside 0.20-0.80 km2: {facts}")

    gpd.GeoDataFrame([{"name": "test area", **{k: v for k, v in facts.items() if not isinstance(v, list)}}],
                     geometry=[area], crs=2154).to_crs(4326).to_file(OUT_FILE, driver="GeoJSON")
    (CONFIG / "origin.json").write_text(json.dumps({
        "crs": "EPSG:2154", "x": round(rl.x, 3), "y": round(rl.y, 3),
        "wgs84": {"lon": round(facts["rl_wgs84"][0], 7), "lat": round(facts["rl_wgs84"][1], 7)},
        "note": f"Local origin = OSM subway station node Richard-Lenoir (node {rl_id}). Set by pipeline/test_area.py.",
    }, indent=2) + "\n")
    FACTS.write_text(json.dumps(facts, indent=2))
    return facts


def polygon():
    if not OUT_FILE.exists():
        build()
    return gpd.read_file(OUT_FILE).to_crs(2154).geometry.iloc[0]


def facts() -> dict:
    if not FACTS.exists():
        build()
    return json.loads(FACTS.read_text())


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
