"""Railways above ground: the tracks, the land they lie on and the platforms beside them.

Everything is OpenStreetMap, already on disk in the `base` bundle (nothing is downloaded here):
  - the tracks: `railway=rail` ways that are not in a tunnel and not below ground (a level or a layer under -1; a
    layer of -1 alone is how a track in a cutting under a street bridge is often mapped, and counts as above ground).
    The métro is not taken: it runs under the streets but for its viaducts, which are bridges of their own;
  - the land: what OpenStreetMap maps as `landuse=railway`, kept within LAND_REACH of a track above ground (so that
    a forecourt or an office yard mapped into it stays open), and a strip of TRACK_SIDE either side of every such
    track where no land is mapped;
  - the platforms: `railway=platform` areas above ground that are not the métro's;
  - the walls: `barrier=wall` and `retaining_wall` ways within WALL_NEAR of the land's edge. The export closes the
    land to the walker and stands a wall along its edge where one is mapped, a fence everywhere else.

Output: <interim>/railway.json, in Lambert-93, written only when its content changed; railway_stats.json for the report.
"""
from __future__ import annotations

import json

import shapely
from shapely.geometry import LineString, Polygon

from . import grid, osm
from .common import INTERIM

OUT = INTERIM / "railway.json"
STATS = INTERIM / "railway_stats.json"
LAND_REACH = 30.0     # m from a track above ground that mapped railway land is kept
TRACK_SIDE = 2.6      # m either side of a track that is railway land whatever is mapped
CLOSE = 5.0           # m: gaps between two strips of land narrower than twice this are land too (a platform between two tracks)
WALL_NEAR = 5.0       # m from the land's edge that a mapped wall is taken for the land's own wall
MIN_LAND = 60.0       # m2: a smaller piece of land is a mapping crumb


def _first_number(v) -> float | None:
    try:
        return float(str(v).split(";")[0])
    except (TypeError, ValueError):
        return None


def below_ground(t: dict) -> bool:
    """Whether a way lies under the ground: in a tunnel, marked underground, or on a level or a layer under -1."""
    if t.get("tunnel") in ("yes", "building_passage", "culvert") or t.get("location") == "underground":
        return True
    level, layer = _first_number(t.get("level")), _first_number(t.get("layer"))
    return (level is not None and level < 0) or (layer is not None and layer < -1)


def _polys(g) -> list[Polygon]:
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]


def _lines(g) -> list[LineString]:
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "LineString" and p.length > 0.5]


def compute() -> dict:
    area = grid.build_area()
    ways = osm.ways(lambda t: t.get("railway") in ("rail", "platform") or t.get("landuse") == "railway"
                    or t.get("barrier") in ("wall", "retaining_wall", "city_wall"))
    ways = ways[ways.intersects(area)]
    is_track = [t.get("railway") == "rail" and not below_ground(t) for t in ways.tags]
    tracks = [ln for g in ways.geometry[is_track] for ln in _lines(g.intersection(area))]
    if not tracks:
        return {"tracks": [], "land": [], "platforms": [], "walls": []}
    lines = shapely.union_all(tracks)
    mapped = [Polygon(g.coords).buffer(0) for g, c, t in zip(ways.geometry, ways.closed, ways.tags) if c and t.get("landuse") == "railway" and len(g.coords) >= 4]
    rel = osm.relations(lambda t: t.get("landuse") == "railway")
    mapped += [g for g in rel.geometry if g.intersects(area)]
    land = shapely.union_all([lines.buffer(TRACK_SIDE, quad_segs=2)]
                             + [shapely.union_all(mapped).intersection(lines.buffer(LAND_REACH, quad_segs=3))] if mapped else [lines.buffer(TRACK_SIDE, quad_segs=2)])
    land = land.buffer(CLOSE, quad_segs=2).buffer(-CLOSE, quad_segs=2).intersection(area).simplify(0.3)
    land = shapely.union_all([Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area > 400]) for p in _polys(land) if p.area >= MIN_LAND] or [Polygon()])
    near = land.buffer(4.0)
    platforms = []
    for g, c, t in zip(ways.geometry, ways.closed, ways.tags):
        if t.get("railway") != "platform" or not c or len(g.coords) < 4 or below_ground(t):
            continue
        if t.get("subway") == "yes" or t.get("station") == "subway" or t.get("tram") == "yes":
            continue
        p = Polygon(g.coords).buffer(0).intersection(area)
        platforms += [q for q in _polys(p) if q.area > 8 and q.intersects(near)]
    edge = land.boundary.buffer(WALL_NEAR)
    walls = [ln for g, t in zip(ways.geometry, ways.tags) if t.get("barrier") in ("wall", "retaining_wall", "city_wall")
             for ln in _lines(g.intersection(edge))]
    r = lambda cs: [[round(x, 2), round(y, 2)] for x, y in cs]
    return {"tracks": [r(ln.coords) for ln in tracks],
            "land": [[r(p.exterior.coords[:-1])] + [r(h.coords[:-1]) for h in p.interiors] for p in _polys(land)],
            "platforms": [r(p.exterior.coords[:-1]) for p in platforms],
            "walls": [r(ln.coords) for ln in walls]}


def load() -> dict:
    out = compute()
    stats = {"tracks_m": round(sum(LineString(t).length for t in out["tracks"])), "land_m2": round(sum(Polygon(p[0], p[1:]).area for p in out["land"])),
             "platforms": len(out["platforms"]), "walls_m": round(sum(LineString(w).length for w in out["walls"]))}
    for f, text in ((OUT, json.dumps(out, separators=(",", ":"))), (STATS, json.dumps(stats, indent=1))):
        if not f.exists() or f.read_text() != text:        # the export is made again when this is newer than its cells
            f.write_text(text)
    return out


def land(out: dict | None = None):
    """The railway land as one shape (empty where the area has no track above ground)."""
    out = load() if out is None else out
    return shapely.union_all([Polygon(p[0], p[1:]).buffer(0) for p in out["land"]] or [Polygon()])


if __name__ == "__main__":
    load()
    print(STATS.read_text())
