"""Path check: from where the player starts (the export's start point; the origin when there is none), every target of the area (`walk_to` in its config, else its métro stations and its three
longest named streets)
can be walked to without passing through a building, and more than half the walkable ground is reachable.

Path search over the shipped collision polygons (data/out/collision.json): the walkable set is the
test-area boundary minus every building footprint grown by the player radius, rasterised at 0.5 m and
searched with Dijkstra on the 8-connected grid.
"""
from __future__ import annotations

import json

import numpy as np
from PIL import Image, ImageDraw
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from shapely.geometry import Polygon

from . import area, osm, test_area
from .common import OUT, load_origin

RES = 0.5
RADIUS = 0.30  # player collision radius used by the viewer
RESULT = OUT / "pathcheck.json"


def run() -> dict:
    if RESULT.exists():
        return json.loads(RESULT.read_text())
    col = json.loads((OUT / "collision.json").read_text())
    ox, oy = load_origin()
    bounds = [Polygon(r[0], r[1:]) for r in col["bounds"]]
    x0 = min(p.bounds[0] for p in bounds) - 2; y0 = min(p.bounds[1] for p in bounds) - 2
    x1 = max(p.bounds[2] for p in bounds) + 2; y1 = max(p.bounds[3] for p in bounds) + 2
    W, H = int((x1 - x0) / RES) + 1, int((y1 - y0) / RES) + 1
    px = lambda ring: [((x - x0) / RES, (y - y0) / RES) for x, y in ring]
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    for p in bounds:
        q = p.buffer(-RADIUS)
        for g in getattr(q, "geoms", [q]):
            d.polygon(px(g.exterior.coords), fill=1)
    for b in col["buildings"]:
        p = Polygon(b["rings"][0], b["rings"][1:]).buffer(RADIUS, join_style="mitre")
        for g in getattr(p, "geoms", [p]):
            d.polygon(px(g.exterior.coords), fill=0, outline=0)
            for h in g.interiors:
                d.polygon(px(h.coords), fill=1)
    # trees and street furniture, grown by the player's radius like the buildings
    from shapely.geometry import Point
    for x, y, r, *_ in col.get("trees", []) + col.get("posts", []):
        d.polygon(px(Point(x, y).buffer(max(r, 0.15) + RADIUS, quad_segs=3).exterior.coords), fill=0, outline=0)
    for ring in col.get("solids", []):
        g = Polygon(ring).buffer(RADIUS, join_style="mitre")
        if g.geom_type == "Polygon" and not g.is_empty:
            d.polygon(px(g.exterior.coords), fill=0, outline=0)
    for poly in col.get("water", []):                     # open water is not walked on; the bridges are cut out of it
        g = Polygon(poly[0], poly[1:]).buffer(RADIUS, join_style="mitre")
        for q in getattr(g, "geoms", [g]):
            d.polygon(px(q.exterior.coords), fill=0, outline=0)
            for h in q.interiors:
                d.polygon(px(h.coords), fill=1)
    walk = np.array(img, dtype=bool)  # [row=y, col=x]

    idx = -np.ones(walk.shape, np.int64)
    idx[walk] = np.arange(walk.sum())
    rows, cols, w = [], [], []
    for dy, dx, cost in ((0, 1, 1.0), (1, 0, 1.0), (1, 1, 2 ** .5), (1, -1, 2 ** .5)):
        a = idx[max(0, -dy):H - max(0, dy), max(0, -dx):W - max(0, dx)]
        b = idx[max(0, dy):H + min(0, dy) or H, max(0, dx):W + min(0, dx) or W]
        m = (a >= 0) & (b >= 0)
        if dx and dy:  # no corner cutting
            c1 = idx[max(0, -dy):H - max(0, dy), max(0, dx):W + min(0, dx) or W]
            c2 = idx[max(0, dy):H + min(0, dy) or H, max(0, -dx):W - max(0, dx)]
            m &= (c1 >= 0) & (c2 >= 0)
        rows.append(a[m]); cols.append(b[m]); w.append(np.full(m.sum(), cost * RES))
    n = int(walk.sum())
    g = coo_matrix((np.concatenate(w), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()

    def cell(x, y):
        return int(round((y - y0) / RES)), int(round((x - x0) / RES))

    def nearest_walkable(x, y):
        r, c = cell(x, y)
        r, c = min(max(r, 0), H - 1), min(max(c, 0), W - 1)
        if walk[r, c]:
            return idx[r, c], 0.0
        ys, xs = np.nonzero(walk[max(0, r - 60):r + 60, max(0, c - 60):c + 60])
        if not len(ys):   # deep inside a large building or a park: the nearest walkable cell anywhere
            ys, xs = np.nonzero(walk)
            k = np.hypot(ys - r, xs - c).argmin()
            return idx[ys[k], xs[k]], float(np.hypot(ys[k] - r, xs[k] - c) * RES)
        dd = np.hypot(ys - min(r, 60), xs - min(c, 60))
        k = dd.argmin()
        return idx[max(0, r - 60) + ys[k], max(0, c - 60) + xs[k]], float(dd[k] * RES)

    f = test_area.facts()
    # from where the player first stands: the origin itself can be in a courtyard that leads nowhere
    index = OUT / "cells" / "index.json"
    st = json.loads(index.read_text()).get("start") if index.exists() else None
    sx, sy = (st["x"], st["y"]) if st else (0.0, 0.0)
    start, snap = nearest_walkable(sx, sy)
    dist = dijkstra(g, directed=False, indices=start)

    def street_cells(name):
        ways = osm.ways(lambda t: t.get("name") == name and "highway" in t)
        out = []
        for line in ways.geometry:
            for s in np.arange(0, line.length, RES):
                p = line.interpolate(s)
                r, c = cell(p.x - ox, p.y - oy)
                if 0 <= r < H and 0 <= c < W and walk[r, c]:
                    out.append(idx[r, c])
        return np.array(out)

    # what must be reachable from the start: `walk_to` in the area config, else every métro station of the area
    targets = area.get("walk_to")
    if not targets:   # every métro station of the area and its three longest named streets
        named = osm.ways(lambda t: "name" in t and t.get("highway") in ("primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian"))
        named = named[named.intersects(test_area.polygon())]
        length = named.geometry.intersection(test_area.polygon()).length.groupby([t["name"] for t in named.tags]).sum()
        targets = [{"station": s["name"]} for s in f["stations"]] + [{"street": n} for n in length.sort_values(ascending=False).index[:3]]
    by_name = {s["name"]: s for s in f["stations"]}
    res = {"resolution_m": RES, "player_radius_m": RADIUS, "walkable_cells": n, "from": [sx, sy], "origin_snap_m": snap,
           "reachable_fraction_of_walkable": float(np.isfinite(dist).mean()), "walk_m": {}}
    for t in targets:
        if "station" in t:
            s = by_name.get(t["station"])
            if s is None:   # a station named in the config that is not one of the outline's: look it up
                from .test_area import _station
                from . import district
                _, p = _station(t["station"], district.polygon())
                s = {"x": p.x, "y": p.y}
            k, _ = nearest_walkable(s["x"] - ox, s["y"] - oy)
            res["walk_m"]["station " + t["station"]] = float(dist[k])
        else:
            c = street_cells(t["street"])
            res["walk_m"]["street " + t["street"]] = float(dist[c].min()) if len(c) else float("inf")
    res["ok"] = all(np.isfinite(v) for v in res["walk_m"].values()) and res["reachable_fraction_of_walkable"] > 0.5
    RESULT.write_text(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
