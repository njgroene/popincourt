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

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Polygon
from shapely.ops import substring

from . import grid, osm
from .common import INTERIM

OUT = INTERIM / "railway.json"
STATS = INTERIM / "railway_stats.json"
LAND_REACH = 30.0     # m from a track above ground that mapped railway land is kept
TRACK_SIDE = 2.6      # m either side of a track that is railway land whatever is mapped
CLOSE = 5.0           # m: gaps between two strips of land narrower than twice this are land too (a platform between two tracks)
WALL_NEAR = 5.0       # m from the land's edge that a mapped wall is taken for the land's own wall
MIN_LAND = 60.0       # m2: a smaller piece of land is a mapping crumb
SMEAR = 8.0           # m beyond a deck that the ground model still carries the deck's hump
BED_STEP = 3.0        # m between two readings of the bed along a track
BED_ROUND = 120.0     # m round a reading within which the tracks are taken to lie on one level
OVER = 1.0            # m over the lower quarter of the tracks round it: a reading that high is not of the bed (a slab, the foot of a slope)
LID = 2.0             # m over the bed: a track's line whose ground is that high lies under a street, not on its bed
ON_BED = 0.6          # m over the bed that rails are still laid (the ground model's noise, and the foot of a slope)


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


class Bed:
    """The level of the track bed, read from the ground model where the tracks lie open.

    The ground model takes what crosses over a railway for ground: under a bridge it carries a hump as high as the
    street, and where a street lies on a slab over the tracks it is the street. Neither is the bed, and rails laid
    on that ground climbed through the bridge's deck and onto the street. The bed is read under the tracks that no
    bridge covers (nor the SMEAR its hump spreads) and that do not stand OVER above the lower quarter of the tracks
    within BED_ROUND (a slab no map calls a bridge, the slope the ground model makes of a cutting's wall); anywhere
    else it is the bed of the nearest such tracks."""

    def __init__(self, d: dict, out: dict, over):
        from . import lidar
        pts = np.array([ln.interpolate(s).coords[0][:2] for t in out["tracks"] for ln in [LineString(t)]
                        for s in np.arange(0.0, ln.length, BED_STEP)] or np.zeros((0, 2)))
        if len(pts) and not over.is_empty:
            pts = pts[~shapely.contains_xy(over.buffer(SMEAR + 2.0), pts[:, 0], pts[:, 1])]
        z = lidar.sample_dtm(d, pts[:, 0], pts[:, 1]) if len(pts) else np.zeros(0)
        if len(pts) > 8:
            near = cKDTree(pts).query_ball_point(pts, BED_ROUND)
            low = np.array([np.percentile(z[i], 25) for i in near])
            pts, z = pts[z - low < OVER], z[z - low < OVER]
        self.n, self.z, self.tree = len(pts), z, (cKDTree(pts) if len(pts) else None)

    def __call__(self, x, y) -> np.ndarray:
        """The bed's altitude at Lambert-93 points."""
        q = np.column_stack([np.asarray(x, float).ravel(), np.asarray(y, float).ravel()])
        k = min(12, self.n)
        dist, i = self.tree.query(q, k=k)
        dist, i = dist.reshape(len(q), k), i.reshape(len(q), k)
        w = 1.0 / (dist * dist + 4.0)
        return ((w * self.z[i]).sum(axis=1) / w.sum(axis=1)).reshape(np.shape(x))

    def under(self, d: dict, zone) -> dict:
        """The ground model with the bed carried through `zone`: the railway land under a bridge that has a model
        of its own, where the deck is the model's and the ground is the tracks' again."""
        if not self.n or zone.is_empty:
            return d
        z, res = d["z"].copy(), d["res"]
        x0, y0, x1, y1 = zone.bounds
        c0, c1 = max(0, int((x0 - d["x0"]) / res)), min(z.shape[1] - 1, int((x1 - d["x0"]) / res) + 1)
        r0, r1 = max(0, int((y0 - d["y0"]) / res)), min(z.shape[0] - 1, int((y1 - d["y0"]) / res) + 1)
        gx, gy = np.meshgrid(d["x0"] + np.arange(c0, c1 + 1) * res, d["y0"] + np.arange(r0, r1 + 1) * res)
        inside = shapely.contains_xy(zone, gx, gy)
        if inside.any():
            part = z[r0:r1 + 1, c0:c1 + 1]
            part[inside] = self(gx[inside], gy[inside])
        return {**d, "z": z}

    def where(self, lines, ground, above: float):
        """The stretches of `lines` where the ground (a function of Lambert-93 points) lies less than `above`
        over the bed: the tracks in the open, not the ones a street lies over."""
        if not self.n:
            return lines
        out = []
        for ln in _lines(lines):
            s = np.linspace(0.0, ln.length, max(2, int(np.ceil(ln.length / 2.0)) + 1))
            p = shapely.get_coordinates(shapely.line_interpolate_point(ln, s))
            ok = ground(p[:, 0], p[:, 1]) - self(p[:, 0], p[:, 1]) < above
            k = 0
            while k < len(s):
                if not ok[k]:
                    k += 1
                    continue
                j = k
                while j + 1 < len(s) and ok[j + 1]:
                    j += 1
                if s[j] - s[k] > 0.5:
                    out.append(substring(ln, s[k], s[j]))
                k = j + 1
        return shapely.union_all(out) if out else LineString()

    def holds(self, poly, d: dict) -> bool:
        """Whether a piece of ground reaches down to the bed anywhere: a piece of mapped railway land that stands
        LID over it throughout is the top of a slab, and the street's."""
        from . import lidar
        if not self.n:
            return True
        x0, y0, x1, y1 = poly.bounds
        gx, gy = np.meshgrid(np.arange(x0, x1 + 3.0, 3.0), np.arange(y0, y1 + 3.0, 3.0))
        inside = shapely.contains_xy(poly, gx, gy)
        c = poly.representative_point()
        x, y = np.append(gx[inside], c.x), np.append(gy[inside], c.y)
        return bool((lidar.sample_dtm(d, x, y) - self(x, y)).min() < LID)


if __name__ == "__main__":
    load()
    print(STATS.read_text())
