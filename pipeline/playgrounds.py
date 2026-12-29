"""Playgrounds and games grounds: what stands on them.

OpenStreetMap maps the ground of each playground and of each games pitch (boules, basketball, table tennis,
football and the like), and the ground cover step paints it. Nothing says what stands there: the City has no
register of play equipment, and OpenStreetMap maps a swing or a slide one by one in few places only. So the
equipment is set out by rule, and every piece is a plain stand-in:

  a playground   by its size: two spring riders always; a slide from 40 m2; a swing from 80; a climbing frame
                 with its tower and a seesaw from 150; a roundabout, a second swing and more riders from 300.
                 Each stands where there is room for it: inside the ground, clear of trees, of benches and of
                 the other pieces, at a place and a turn drawn by lot from the ground's OpenStreetMap id (so it
                 stays where it is from one run to the next). A sandpit OpenStreetMap maps gets its low border.
  a boules pitch its plank border.
  basketball     a post, a board and a ring at each end of the pitch (one if it is a half court).
  table tennis   a table, along the pitch; one every 5 m if the ground is long.
  football and multi-sport   a small goal at each end.
  a fitness station          two pull-up frames.
  a skate ground             its low stone furniture (skate.py): by hand where `config/skate.yaml` lists the ground's
                             pieces, else a pad, ledges and a tilted slab by lot.

What is by rule and not surveyed: every piece, its place and its colours. No maker's model is copied.

Writes interim/playgrounds.json (Lambert-93): the export draws each piece in its cell and closes it to the walker.

  AREA=<name> uv run python -m pipeline.playgrounds
"""
from __future__ import annotations

import json
import zlib

import numpy as np
import shapely
from shapely.geometry import Point, Polygon

from . import grid, issues, osm, skate
from .common import INTERIM

RESULT, STATS = INTERIM / "playgrounds.json", INTERIM / "playgrounds_stats.json"
RUBBER, METAL, WOOD, GREEN, PALE, RED, YELLOW = 28, 40, 80, 103, 120, 160, 200   # COLOR_0 alpha of class 6 (export.CLASS_6)
EDGE, APART, TREE = 1.0, 0.7, 1.1      # m: what a piece keeps from the ground's edge, from another piece, from a trunk
TRIES = 80
# a piece: the radius of the ground it takes, and from which size of playground it comes (m2)
PIECES = [("rider", 0.75, 0), ("rider", 0.75, 0), ("slide", 2.0, 40), ("swing", 2.3, 80), ("frame", 2.6, 150), ("seesaw", 1.7, 150),
          ("roundabout", 1.4, 300), ("swing", 2.3, 300), ("rider", 0.75, 300), ("rider", 0.75, 300), ("slide", 2.0, 600), ("frame", 2.6, 900)]
PITCH = {"boules": "boules", "basketball": "basket", "streetball": "basket", "table_tennis": "ping", "soccer": "goal", "futsal": "goal",
         "multi": "goal", "handball": "goal", "skateboard": "skate"}


def load() -> list[dict]:
    return json.loads(RESULT.read_text()) if RESULT.exists() else []


def _axis(g) -> tuple[np.ndarray, float, float]:
    """The long axis of a ground (unit vector), its length and its width."""
    q = np.asarray(g.minimum_rotated_rectangle.exterior.coords)[:4]
    a, b = q[1] - q[0], q[2] - q[1]
    if np.hypot(*a) < np.hypot(*b):
        a, b = b, a
    return a / max(np.hypot(*a), 1e-6), float(np.hypot(*a)), float(np.hypot(*b))


def run() -> list[dict]:
    import geopandas as gpd
    here = grid.build_area()
    w = osm.ways(lambda t: t.get("leisure") in ("playground", "pitch", "fitness_station") or "playground" in t)
    w = w[w.closed & w.intersects(here)]
    grounds = []
    for r in w.itertuples():
        if len(r.geometry.coords) < 4 or r.tags.get("access") in ("private", "no") or r.tags.get("indoor") == "yes" or r.tags.get("location") in ("indoor", "roof", "underground"):
            continue
        g = Polygon(r.geometry.coords).buffer(0)
        if not g.is_empty and g.geom_type == "Polygon" and here.contains(g.representative_point()):
            grounds.append((g, r.tags, int(r.osm_id)))
    from . import heights
    b = heights.load()
    built = shapely.union_all(b.geometry.values[shapely.STRtree(list(b.geometry.values)).query(shapely.union_all([g for g, _, _ in grounds]).buffer(2))]) if grounds and len(b) else Polygon()
    f = INTERIM / "trees.gpkg"
    trunks = shapely.union_all([p.buffer(TREE) for p in gpd.read_file(f).geometry.values]) if f.exists() and grounds else Polygon()
    f = INTERIM / "furniture.gpkg"
    fu = gpd.read_file(f) if f.exists() and grounds else None
    things = shapely.union_all([q.buffer(0.6) for q in fu.geometry.values]) if fu is not None and len(fu) else Polygon()
    sandpits = [g for g, t, _ in grounds if t.get("playground") == "sandpit"]
    sand = shapely.union_all(sandpits) if sandpits else Polygon()
    out, none = [], []

    def piece(kind, at, u, r, ident, **more):
        h = zlib.crc32(f"{ident}:{kind}:{len(out)}".encode())
        out.append({"kind": kind, "c": [round(float(at[0]), 2), round(float(at[1]), 2)], "u": [round(float(u[0]), 4), round(float(u[1]), 4)],
                    "r": r, "h": [h & 255, (h >> 8) & 255], "of": ident, **more})

    for g, t, ident in sorted(grounds, key=lambda x: x[2]):
        rng = np.random.default_rng(ident)
        u, L, W = _axis(g)
        v = np.array([-u[1], u[0]])
        c = np.array(g.centroid.coords[0])
        if g.intersection(built).area > 0.5 * g.area:        # under a roof: a hall's, not the street's
            continue
        if t.get("leisure") == "playground" and t.get("playground") != "sandpit":
            free = g.buffer(-EDGE).difference(trunks).difference(things).difference(sand.buffer(0.4)).difference(built.buffer(0.5))
            placed, before = [], len(out)
            x0, y0, x1, y1 = g.bounds
            for kind, r, from_ in PIECES:
                if g.area < from_:
                    continue
                for _ in range(TRIES):
                    p = np.array([rng.uniform(x0, x1), rng.uniform(y0, y1)])
                    if all(np.hypot(*(p - q)) >= r + rq + APART for q, rq in placed) and free.contains(Point(*p).buffer(r * 0.85)):
                        a = np.arctan2(u[1], u[0]) + rng.choice([0.0, np.pi / 2, np.pi, -np.pi / 2]) + rng.uniform(-0.25, 0.25)
                        piece(kind, p, (np.cos(a), np.sin(a)), r, ident)
                        placed.append((p, r))
                        break
            if len(out) == before:
                none.append(t.get("name") or f"way {ident}")
        elif t.get("playground") == "sandpit":
            piece("sandpit", c, u, 0.0, ident, ring=[[round(x, 2), round(y, 2)] for x, y in g.exterior.coords])
        elif t.get("leisure") == "fitness_station":
            for s in (-0.25, 0.25):
                if L > 3:
                    piece("bars", c + u * s * L, v, 1.0, ident)
        else:
            kind = PITCH.get(str(t.get("sport", "")).split(";")[0])
            if kind == "boules":
                piece("boules", c, u, 0.0, ident, ring=[[round(x, 2), round(y, 2)] for x, y in g.simplify(0.1).exterior.coords])
            elif kind == "basket":
                for s in ((-1, 1) if L >= 16 else (1,)):
                    piece("basket", c + u * s * (L / 2 - 0.6), -u * s, 0.5, ident)
            elif kind == "ping":
                n = max(1, int(L // 5))
                for i in range(n):
                    piece("ping", c + u * (i - (n - 1) / 2) * 5.0, u, 1.6, ident)
            elif kind == "skate":                             # skate.py: by hand where config/skate.yaml has the ground, else by rule
                out.extend(skate.pieces(ident, g, c, u, L, W))
            elif kind == "goal" and L >= 10:
                for s in (-1, 1):
                    piece("goal", c + u * s * (L / 2 - 0.5), -u * s, 1.6, ident, wide=round(min(3.0, W * 0.5), 2))
    text = json.dumps(out)
    if not RESULT.exists() or RESULT.read_text() != text:    # the export is made again only when something changed
        RESULT.write_text(text)
    counts = {}
    for o in out:
        counts[o["kind"]] = counts.get(o["kind"], 0) + 1
    stats = {"grounds": len(grounds), "playgrounds": sum(t.get("leisure") == "playground" and t.get("playground") != "sandpit" for _, t, _ in grounds),
             "pieces": counts, "no_room": none}
    text = json.dumps(stats)
    if not STATS.exists() or STATS.read_text() != text:
        STATS.write_text(text)
    issues.clear("playgrounds")
    if none:
        issues.found("playground_no_room", f"{len(none)} playground(s) have no room for a single piece between their trees and benches: " + ", ".join(none[:6]),
                     n=len(none), step="playgrounds")
    return out


# ---------------------------------------------------------------- the pieces

def solids(o) -> list:
    """What of a piece the walker cannot cross (outlines, Lambert-93). A border is stepped over."""
    c, u = np.array(o["c"]), np.array(o["u"])
    v = np.array([-u[1], u[0]])
    rect = lambda a, b_, off=0.0: Polygon([c + u * (off - a / 2) - v * b_ / 2, c + u * (off + a / 2) - v * b_ / 2, c + u * (off + a / 2) + v * b_ / 2, c + u * (off - a / 2) + v * b_ / 2])
    k = o["kind"]
    if k == "skate":
        return skate.solids(o)
    if k in ("sandpit", "boules"):
        return []
    if k == "rider":
        return [Point(*c).buffer(0.3, quad_segs=2)]
    if k == "slide":
        return [rect(3.4, 0.8)]
    if k == "swing":
        return [rect(3.4, 0.25)]
    if k == "frame":
        return [rect(1.6, 1.6, -0.8), rect(2.6, 0.7, 1.2)]
    if k == "seesaw":
        return [rect(2.8, 0.35)]
    if k == "roundabout":
        return [Point(*c).buffer(0.95, quad_segs=3)]
    if k == "basket":
        return [Point(*c).buffer(0.14, quad_segs=1)]
    if k == "ping":
        return [rect(2.74, 1.52)]
    if k == "goal":
        return [rect(0.12, o.get("wide", 3.0))]
    if k == "bars":
        return [Point(*(c + u * s)).buffer(0.1, quad_segs=1) for s in (-0.6, 0.6)]
    return []


def add(m, o, z):
    """Draw one piece on ground altitude z (export.Mesh). Its frame: u along it, v to its left."""
    from .export import _rect, add_prism, add_slab
    from .streetlife import _plate
    if o["kind"] == "skate":
        return skate.add(m, o, z)
    c, u, h = np.array(o["c"]), np.array(o["u"]), o["h"]
    v = np.array([-u[1], u[0]])
    col = lambda mat, d=0: (6, h[0], (h[1] + d) % 256, mat)
    bright = (RED, YELLOW, GREEN)[h[0] % 3]
    other = (YELLOW, GREEN, RED)[h[0] % 3]
    at = lambda a, b_=0.0: c + u * a + v * b_
    post = lambda a, b_, z0, z1, r=0.045, mat=METAL: add_prism(m, *at(a, b_), r, z + z0, z + z1, 5, col(mat))
    k = o["kind"]
    if k == "rider":                                         # a spring, a seat like a small animal's back, two handles
        add_prism(m, *c, 0.07, z - 0.02, z + 0.38, 6, col(METAL))
        _plate(m, c, u, [(-0.42, 0.36), (0.30, 0.36), (0.46, 0.52), (0.46, 0.80), (0.30, 0.86), (0.18, 0.62), (-0.42, 0.58)], -0.07, 0.07, z, col(bright))
        add_slab(m, _rect(at(0.22), v, u, 0.44, 0.04), z + 0.66, z + 0.70, col(RUBBER), bottom=True)
    elif k == "slide":                                       # a ladder, a platform between two posts, the chute
        for b_ in (-0.32, 0.32):
            post(-1.25, b_, 0.0, 2.25, 0.05, WOOD)
            post(-0.55, b_, 0.0, 2.25, 0.05, WOOD)
            _plate(m, at(0.0, b_), u, [(-0.55, 1.36), (-0.45, 1.50), (1.55, 0.26), (1.75, 0.26), (1.75, 0.16), (1.50, 0.12)], -0.02, 0.02, z, col(bright))
        add_slab(m, _rect(at(-0.9), u, v, 0.8, 0.72), z + 1.28, z + 1.34, col(WOOD), bottom=True)
        _plate(m, c, u, [(-0.55, 1.30), (-0.55, 1.36), (1.50, 0.12), (1.75, 0.12), (1.75, 0.06), (1.48, 0.06)], -0.30, 0.30, z, col(METAL))
        for b_ in (-0.3, 0.3):                               # the ladder's two strings
            _plate(m, at(-1.25, b_), u, [(-0.48, 0.0), (-0.42, 0.0), (0.0, 1.30), (0.0, 1.38)], -0.02, 0.02, z, col(WOOD))
        for i in range(4):                                   # the rungs
            add_slab(m, _rect(at(-1.37 - 0.085 * (3 - i)), u, v, 0.05, 0.6), z + 0.28 + 0.27 * i, z + 0.32 + 0.27 * i, col(WOOD), bottom=True)
        add_slab(m, _rect(at(-0.9), u, v, 0.74, 0.74), z + 2.25, z + 2.32, col(other), bottom=True)
    elif k == "swing":                                       # two A-frames, a beam, two seats on their chains
        for a in (-1.6, 1.6):
            for b_ in (-0.9, 0.9):
                _plate(m, at(a), v, [(b_ - 0.05, 0.0), (b_ + 0.05, 0.0), (0.05, 2.3), (-0.05, 2.3)], -0.04, 0.04, z, col(bright))
        add_slab(m, _rect(c, u, v, 3.4, 0.09), z + 2.26, z + 2.36, col(bright), bottom=True)
        for a in (-0.75, 0.75):
            for d in (-0.2, 0.2):
                add_prism(m, *at(a + d), 0.012, z + 0.5, z + 2.28, 4, col(METAL))
            add_slab(m, _rect(at(a), u, v, 0.46, 0.18), z + 0.46, z + 0.5, col(RUBBER), bottom=True)
    elif k == "frame":                                       # a tower with a roof, a bridge of bars, a net
        for a in (-1.5, -0.1):
            for b_ in (-0.7, 0.7):
                post(a, b_, 0.0, 2.7, 0.06, WOOD)
        add_slab(m, _rect(at(-0.8), u, v, 1.5, 1.5), z + 1.2, z + 1.28, col(WOOD), bottom=True)
        for b_ in (-0.72, 0.72):
            add_slab(m, _rect(at(-0.8, b_), u, v, 1.4, 0.04), z + 1.28, z + 1.95, col(bright), bottom=True)
        _plate(m, at(-0.8), v, [(-0.95, 2.6), (0.95, 2.6), (0.0, 3.35)], -0.85, 0.85, z, col(other))
        for b_ in (-0.5, 0.5):                               # the bars that lead away from it, on two posts
            post(2.4, b_, 0.0, 1.9, 0.045, METAL)
            add_slab(m, _rect(at(1.15, b_), u, v, 2.6, 0.05), z + 1.82, z + 1.88, col(METAL), bottom=True)
        for i in range(6):
            add_slab(m, _rect(at(0.25 + 0.4 * i), u, v, 0.04, 1.0), z + 1.83, z + 1.87, col(METAL), bottom=True)
        _plate(m, at(-1.55), u, [(-0.9, 0.0), (-0.82, 0.0), (0.0, 1.2), (0.0, 1.3)], -0.6, 0.6, z, col(RUBBER))
    elif k == "seesaw":
        _plate(m, c, u, [(-0.12, 0.0), (0.12, 0.0), (0.05, 0.5), (-0.05, 0.5)], -0.12, 0.12, z, col(METAL))
        _plate(m, c, u, [(-1.4, 0.72), (-1.4, 0.80), (1.4, 0.30), (1.4, 0.22)], -0.09, 0.09, z, col(bright))
        for s, zz in ((-1.05, 0.74), (1.05, 0.36)):
            add_slab(m, _rect(at(s), v, u, 0.34, 0.03), z + zz + 0.06, z + zz + 0.30, col(RUBBER), bottom=True)
    elif k == "roundabout":
        add_prism(m, *c, 0.9, z + 0.14, z + 0.22, 12, col(bright))
        add_prism(m, *c, 0.06, z, z + 0.95, 6, col(METAL))
        for i in range(4):
            a = np.pi / 2 * i + 0.4
            p = c + u * np.cos(a) * 0.78 + v * np.sin(a) * 0.78
            add_prism(m, *p, 0.02, z + 0.22, z + 0.9, 4, col(other))
            add_slab(m, _rect((c + p) / 2, (p - c) / 0.78, np.array([-(p - c)[1], (p - c)[0]]) / 0.78, 0.78, 0.035), z + 0.86, z + 0.9, col(other), bottom=True)
    elif k == "sandpit" or k == "boules":                    # a low border of planks round it
        ring = shapely.LineString(o["ring"])
        add_slab(m, ring.buffer(0.05, cap_style="flat", join_style="mitre"), z - 0.05, z + (0.25 if k == "sandpit" else 0.12), col(WOOD))
    elif k == "basket":                                      # the post leans out over the pitch; the board; the ring
        _plate(m, c, u, [(-0.08, 0.0), (0.08, 0.0), (0.08, 2.6), (0.95, 3.1), (0.95, 3.25), (-0.08, 2.75)], -0.07, 0.07, z, col(METAL))
        add_slab(m, _rect(at(0.98), u, v, 0.04, 1.2), z + 2.75, z + 3.65, col(PALE), bottom=True)
        for i in range(8):
            a = np.pi / 4 * i
            p, q = at(1.24 + 0.23 * np.cos(a), 0.23 * np.sin(a)), at(1.24 + 0.23 * np.cos(a + np.pi / 4), 0.23 * np.sin(a + np.pi / 4))
            d = (q - p) / np.hypot(*(q - p))
            add_slab(m, _rect((p + q) / 2, d, np.array([-d[1], d[0]]), float(np.hypot(*(q - p))) + 0.02, 0.025), z + 3.03, z + 3.06, col(RED), bottom=True)
    elif k == "ping":                                        # a concrete table and its steel net
        add_slab(m, _rect(c, u, v, 2.74, 1.52), z + 0.70, z + 0.76, col(GREEN), bottom=True)
        for a in (-0.8, 0.8):
            add_slab(m, _rect(at(a), u, v, 0.14, 1.0), z, z + 0.70, col(PALE))
        add_slab(m, _rect(c, u, v, 0.02, 1.62), z + 0.76, z + 0.91, col(METAL))
    elif k == "goal":
        wd = float(o.get("wide", 3.0))
        for b_ in (-wd / 2, wd / 2):
            post(0.0, b_, 0.0, 2.0, 0.05, PALE)
            _plate(m, at(0.0, b_), u, [(-0.9, 0.0), (-0.84, 0.0), (0.0, 1.95), (0.0, 2.0)], -0.02, 0.02, z, col(PALE))
        add_slab(m, _rect(c, u, v, 0.1, wd + 0.1), z + 1.95, z + 2.05, col(PALE), bottom=True)
    elif k == "bars":
        for s in (-0.6, 0.6):
            post(s, 0.0, 0.0, 2.3, 0.05, METAL)
        add_slab(m, _rect(c, u, v, 1.3, 0.04), z + 2.22, z + 2.26, col(METAL), bottom=True)


if __name__ == "__main__":
    run()
    print(STATS.read_text())
