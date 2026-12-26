"""M3 check: RL can be walked to SA, to rue Amelot and to rue Sedaine without passing through a building.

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

from . import osm, test_area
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
        if walk[r, c]:
            return idx[r, c], 0.0
        ys, xs = np.nonzero(walk[max(0, r - 60):r + 60, max(0, c - 60):c + 60])
        dd = np.hypot(ys - min(r, 60), xs - min(c, 60))
        k = dd.argmin()
        return idx[max(0, r - 60) + ys[k], max(0, c - 60) + xs[k]], float(dd[k] * RES)

    f = test_area.facts()
    start, snap = nearest_walkable(0.0, 0.0)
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

    sa, sa_snap = nearest_walkable(f["sa_l93"][0] - ox, f["sa_l93"][1] - oy)
    res = {"resolution_m": RES, "player_radius_m": RADIUS, "walkable_cells": n,
           "rl_snap_m": snap, "sa_snap_m": sa_snap,
           "reachable_fraction_of_walkable": float(np.isfinite(dist).mean()),
           "rl_to_sa_m": float(dist[sa]),
           "rl_to_rue_amelot_m": float(dist[street_cells("Rue Amelot")].min()),
           "rl_to_rue_sedaine_m": float(dist[street_cells("Rue Sedaine")].min()),
           "straight_line_rl_sa_m": f["rl_sa_distance_m"]}
    res["ok"] = all(np.isfinite(res[k]) for k in ("rl_to_sa_m", "rl_to_rue_amelot_m", "rl_to_rue_sedaine_m"))
    RESULT.write_text(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
