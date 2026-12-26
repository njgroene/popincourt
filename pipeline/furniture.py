"""Street furniture from the City's street plan ("plan de voirie") and public-lighting register.

The street-plan layers are CAD linework: each object is a few strokes of its plan symbol, tagged only
with a broad layer (BORNE, BARRIERE, ENVIRONNEMENT, CONCESSIONS, TRANSPORT). There is no object type,
so the type is read from the size of the symbol. Strokes that touch are joined into one object, and
the object's smallest enclosing rectangle (long side L, short side S, metres) decides:

  BORNE          L < 0.6                      bollard (thin post if L < 0.25)
                 0.6 <= L < 1.5, S >= 0.3     low block
  BARRIERE       L < 0.6                      one dash of a barrier: dashes within 0.75 m are chained into a
                                              railing, a lone dash is a post
                 L >= 0.6                     railing along the strokes
  ENVIRONNEMENT  0.5 <= L < 1.1               litter bin
                 1.5 <= L < 2.6, S < 1.0      bench
                 L >= 2.6 or S >= 1.0         planter
  CONCESSIONS    L, S >= 1.2, round, L < 2.2  advertising column
                 L, S >= 1.2 otherwise        kiosk (newsstand, public toilet: not told apart)
                 0.9 <= L < 1.7, S < 0.3      advertising panel
  TRANSPORT      L >= 3, S >= 1.2             bus shelter
                 L < 0.3                      bus stop pole
Anything else is left out and counted in the stats as "unclassified". These rules are guesses from the
size distributions, not from a legend; heights are typical values, not measured.

Street lamps come from the lighting register ("Candélabre" rows), with the register's mast height when
it has one. Wall-mounted lights ("Console", "Applique") and ground lights are not drawn.
Objects inside a building footprint are dropped.
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

from . import grid, heights, infill, osm, test_area
from .common import INTERIM, RAW_AREA, TO_WGS, download

API = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{}/exports/geojson"
PLAN = {
    "env": "plan-de-voirie-mobiliers-urbains-jardinieres-bancs-corbeilles-de-rue",
    "bornes": "plan-de-voirie-mobiliers-urbains-bornes-barrieres-potelets",
    "concessions": "plan-de-voirie-mobiliers-urbains-kiosques-toilettes-publiques-panneaux-publicita",
    "transport": "plan-de-voirie-mobiliers-urbains-abris-voyageurs-points-darrets-bus",
}
LIGHTING = "eclairage-public"
OUT = INTERIM / "furniture.gpkg"
STATS = INTERIM / "furniture_stats.json"
JOIN = 0.05           # strokes closer than 2 * JOIN belong to one object
CHAIN = 0.75          # barrier strokes this close are one railing
LAMP_DEFAULT = 6.0    # mast height when the register has none
# kind -> (height, radius for round things or None)
SPEC = {"bollard": (1.05, 0.06), "post": (1.05, 0.04), "block": (0.5, None), "barrier_post": (1.0, 0.04),
        "stud": (0.45, None), "marker": (0.75, 0.035),
        "railing": (1.0, None), "bin": (0.95, 0.24), "bench": (0.85, None), "planter": (0.6, None),
        "column": (4.2, None), "kiosk": (3.0, None), "panel": (2.7, None), "shelter": (2.6, None),
        "stop_pole": (2.8, 0.04), "lamp": (LAMP_DEFAULT, 0.08)}


def _fetch(key: str, dataset: str, geo: str):
    x0, y0, x1, y1 = grid.build_area().buffer(20).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    f = download(API.format(dataset), RAW_AREA / "paris" / f"furniture_{key}.geojson", tag="paris-opendata", timeout=900,
                 params={"where": f"in_bbox({geo}, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    g = gpd.read_file(f).to_crs(2154)
    return g[g.intersects(grid.build_area())]


def _objects(lines):
    """Join touching strokes; yield (strokes of one object, rectangle, long side, short side, drawn as a circle)."""
    merged = shapely.union_all(list(lines))
    blobs = shapely.union_all([g.buffer(JOIN) for g in getattr(merged, "geoms", [merged])])
    blobs = list(getattr(blobs, "geoms", [blobs]))
    tree = shapely.STRtree(blobs)
    parts = [g for g in getattr(merged, "geoms", [merged]) if not g.is_empty]
    owner = tree.nearest(shapely.points([p.representative_point().coords[0] for p in parts]))
    groups: dict[int, list] = {}
    for p, o in zip(parts, owner):
        groups.setdefault(int(o), []).append(p)
    for strokes in groups.values():
        u = shapely.union_all(strokes)
        parts = list(getattr(u, "geoms", [u]))
        circle = all(p.is_ring for p in parts) and sum(len(p.coords) - 1 for p in parts) > 6
        rect = u.minimum_rotated_rectangle
        if rect.geom_type != "Polygon":  # a single straight stroke
            L = u.length
            yield u, None, L, 0.0, False
            continue
        c = np.asarray(rect.exterior.coords)
        a, b = float(np.hypot(*(c[1] - c[0]))), float(np.hypot(*(c[2] - c[1])))
        yield u, rect, max(a, b), min(a, b), circle


def _classify(level: str, L: float, S: float, circle: bool = True) -> str | None:
    if level == "BORNE":
        # The plan draws this level with several symbols, told apart by their shape. A circle about
        # 0.3 m across is the ordinary pavement post (99.5 % of them stand on a surveyed pavement). A
        # circle 0.2 m across stands on the carriageway nine times in ten, in rows beside cycle lanes:
        # a lane marker post. A 0.3 m square comes in tight rows 0.7 m apart, as often just off the
        # kerb as on the pavement: a low stud, not a metre-high post. A thin bar half a metre long lies
        # on the carriageway only and is a piece of a lane separator, which the kerb survey supplies.
        if L < 0.6:
            if not circle:
                return "stud" if S >= 0.25 else None if L >= 0.45 else "post"
            return "post" if L < 0.15 else "marker" if L < 0.25 else "bollard"
        return "block" if L < 1.5 and S >= 0.3 else None
    if level == "BARRIERE":
        return "barrier_post" if L < 0.6 else "railing"
    if level == "ENVIRONNEMENT":
        if 0.5 <= L < 1.1:
            return "bin"
        if 1.5 <= L < 2.6 and S < 1.0:
            return "bench"
        return "planter" if L >= 2.6 or S >= 1.0 else None
    if level == "CONCESSIONS":
        if L >= 1.2 and S >= 1.2:
            return "column" if L < 2.2 and L / S < 1.25 else "kiosk"
        return "panel" if 0.9 <= L < 1.7 and S < 0.3 else None
    if level == "TRANSPORT":
        return "shelter" if L >= 3 and S >= 1.2 else "stop_pole" if L < 0.3 else None
    return None


def _chain_barriers(rows):
    """A barrier is drawn as a dashed line: short strokes about 0.4 m apart. Strokes within CHAIN of each
    other are joined into one railing; a stroke with no neighbour stays a post."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    idx = [i for i, r in enumerate(rows) if r[0] == "barrier_post"]
    if len(idx) < 2:
        return rows
    xy = np.array([rows[i][3].coords[0] for i in idx])
    pairs = cKDTree(xy).query_pairs(CHAIN, output_type="ndarray")
    n, lab = connected_components(coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(xy), len(xy))))
    drop, out = set(), []
    for k in range(n):
        m = np.where(lab == k)[0]
        if len(m) < 2:
            continue
        p = xy[m]
        axis = np.linalg.svd(p - p.mean(0))[2][0]  # order the strokes along the run
        p = p[np.argsort((p - p.mean(0)) @ axis)]
        out.append(("railing", SPEC["railing"][0], 0.0, LineString(p).simplify(0.08)))
        drop.update(idx[j] for j in m)
    return [r for i, r in enumerate(rows) if i not in drop] + out


def load() -> gpd.GeoDataFrame:
    if OUT.exists():
        return gpd.read_file(OUT)
    rows, skipped = [], {}
    for key, ds in PLAN.items():
        g = _fetch(key, ds, "geo_point_2d")
        for level, part in g.groupby("lib_level"):
            for u, rect, L, S, circle in _objects(part.geometry.values):
                kind = _classify(level, L, S, circle)
                if kind is None:
                    skipped[level] = skipped.get(level, 0) + 1
                    continue
                h, r = SPEC[kind]
                if r is not None:
                    geom = u.centroid if rect is None else rect.centroid
                elif kind == "railing":
                    geom = shapely.line_merge(u) if u.geom_type != "LineString" else u
                else:
                    geom = rect if rect is not None else u.buffer(0.1, cap_style="flat")
                rows.append((kind, h, r or 0.0, geom))
    rows = _chain_barriers(rows)
    meta = download(API.format(LIGHTING).rsplit("/exports", 1)[0], RAW_AREA / "paris" / "eclairage_meta.json", tag="paris-opendata")
    geo = next(f["name"] for f in json.loads(meta.read_text())["fields"] if f["type"] in ("geo_point_2d", "geo_shape"))
    lamps = _fetch("eclairage", LIGHTING, geo)
    lamps = lamps[lamps.lib_ouvrag == "Candélabre"]
    lamps = lamps[~lamps.geometry.duplicated()]  # one mast can carry several lights, one row each
    for r in lamps.itertuples():
        try:
            h = float(r.support_hauteur)
        except (TypeError, ValueError):
            h = 0.0
        rows.append(("lamp", h if 2.5 <= h <= 14 else LAMP_DEFAULT, SPEC["lamp"][1], r.geometry))
    f = gpd.GeoDataFrame(rows, columns=["kind", "height", "radius", "geometry"], geometry="geometry", crs=2154)
    built = shapely.union_all(list(heights.load().geometry.values) + list(infill.load().geometry.values))
    f = f[~f.geometry.representative_point().within(built)].reset_index(drop=True)
    # which way a bench-like thing faces is not in the data: note the bearing to the nearest carriageway
    roads = shapely.union_all(osm.ways(lambda t: t.get("highway") in (
        "primary", "secondary", "tertiary", "residential", "unclassified", "living_street", "pedestrian", "service")).geometry.values)
    c = f.geometry.representative_point()
    near = shapely.shortest_line(c.values, roads)
    xy = shapely.get_coordinates(near).reshape(-1, 2, 2)
    f["road_dx"], f["road_dy"] = xy[:, 1, 0] - xy[:, 0, 0], xy[:, 1, 1] - xy[:, 0, 1]
    f["in_test_area"] = f.intersects(test_area.polygon()).values
    f["fid"] = np.arange(len(f))
    t = f[f.in_test_area]
    STATS.write_text(json.dumps({"build_area": f.kind.value_counts().to_dict(), "test_area": t.kind.value_counts().to_dict(),
                                 "unclassified_objects": skipped,
                                 "lamps_with_register_height": int(((f.kind == "lamp") & (f.height != LAMP_DEFAULT)).sum())}, indent=1))
    f.to_file(OUT, driver="GPKG")
    return f


if __name__ == "__main__":
    load()
    print(STATS.read_text())
