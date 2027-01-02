"""Path check: can the area be walked? From where the player starts, every target of the area (`walk_to` in
its config, else its métro stations and its three longest named streets) must be reached without passing
through a building, a railing or open water, and more than half the open ground must be reachable.

It is also where the pipeline looks for the faults that only show on the finished ground, and puts right
those it can (each goes to issues.json and into the report):

- **The start is shut in** (a courtyard, a strip between railings): the start moves to the nearest
  pavement of the largest piece of walkable ground, and the cells' index is rewritten with it.
- **A stretch of street the outline cuts off.** An edge drawn along a boulevard leaves a strip of it
  inside the area that no street inside the area leads to. The strip is found as open ground with
  carriageway on it, out of reach, touching the edge. It stays in the picture and is left out of the
  walk: a station on it is not a target, the map does not name it and no review viewpoint stands there.
- **A street that is closed off away from the edge** (gated, railed across) is reported, not repaired.
- **A bridge that cannot be crossed**: both ends of each deck must be joined along the deck.
- **Open water that can be walked on** would be a fault of the export; it is counted.

Path search over the shipped collision polygons (out/collision.json): the walkable set is the outline
minus every building footprint grown by the player radius, minus trees, posts, railings and open water,
rasterised at 0.5 m and searched with Dijkstra on the 8-connected grid.
"""
from __future__ import annotations

import json

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
import shapely
from shapely.geometry import Point, Polygon, LineString
from shapely.affinity import translate as translate_

from . import area, issues, osm, test_area
from .common import INTERIM, OUT, load_origin

RES = 0.5
RADIUS = 0.30  # player collision radius used by the viewer
RESULT = OUT / "pathcheck.json"
POCKET_MIN = 150.0     # m2: smallest piece of unreachable open ground worth a word
POCKET_ROAD = 30.0     # m2 of carriageway on it that makes it a street and not a courtyard
EDGE_NEAR = 2.5        # m from the outline's edge that counts as touching it


class Raster:
    """The walkable ground of the shipped collision, as cells of RES."""

    def __init__(self, col: dict):
        bounds = [Polygon(r[0], r[1:]) for r in col["bounds"]]
        self.x0 = min(p.bounds[0] for p in bounds) - 2
        self.y0 = min(p.bounds[1] for p in bounds) - 2
        x1 = max(p.bounds[2] for p in bounds) + 2
        y1 = max(p.bounds[3] for p in bounds) + 2
        self.W, self.H = int((x1 - self.x0) / RES) + 1, int((y1 - self.y0) / RES) + 1
        img = Image.new("1", (self.W, self.H), 0)
        d = ImageDraw.Draw(img)
        for p in bounds:
            q = p.buffer(-RADIUS)
            for g in getattr(q, "geoms", [q]):
                d.polygon(self.px(g.exterior.coords), fill=1)
        self.inside = np.array(img, dtype=bool)                 # the outline, before anything stands in it
        for b in col["buildings"]:
            self._block(d, Polygon(b["rings"][0], b["rings"][1:]).buffer(RADIUS, join_style="mitre"))
        # trees and street furniture, grown by the player's radius like the buildings
        for x, y, r, *_ in col.get("trees", []) + col.get("posts", []):
            d.polygon(self.px(Point(x, y).buffer(max(r, 0.15) + RADIUS, quad_segs=3).exterior.coords), fill=0, outline=0)
        # (with the sides of a bridge over a river's lower quay: on this one sheet the quay is cut at each bridge)
        for ring in col.get("solids", []) + col.get("over", []):
            if len(ring) < 3:                                   # a wall given as a line: the sides of a bridge
                from shapely.geometry import LineString
                self._block(d, LineString(ring).buffer(RADIUS, cap_style="flat"))
                continue
            g = Polygon(ring).buffer(RADIUS, join_style="mitre")
            if g.geom_type == "Polygon" and not g.is_empty:
                d.polygon(self.px(g.exterior.coords), fill=0, outline=0)
        for poly in col.get("water", []):                       # open water is not walked on; the bridges are cut out of it
            self._block(d, Polygon(poly[0], poly[1:]).buffer(RADIUS, join_style="mitre"))
        for poly in col.get("closed", []):                      # nor is railway land: a fence stands along its edge
            self._block(d, Polygon(poly[0], poly[1:]).buffer(RADIUS, join_style="mitre"))
        self.walk = np.array(img, dtype=bool)                   # [row = y, col = x]
        self.label, self.n = ndimage.label(self.walk, structure=np.ones((3, 3)))
        self.size = ndimage.sum(self.walk, self.label, range(1, self.n + 1)) if self.n else np.zeros(0)

    def px(self, ring):
        return [((x - self.x0) / RES, (y - self.y0) / RES) for x, y in ring]

    def _block(self, d, g):
        for q in getattr(g, "geoms", [g]):
            if q.is_empty or q.geom_type != "Polygon":
                continue
            d.polygon(self.px(q.exterior.coords), fill=0, outline=0)
            for h in q.interiors:
                d.polygon(self.px(h.coords), fill=1)

    def mask(self, geom) -> np.ndarray:
        """The cells a shape (local metres) covers."""
        img = Image.new("1", (self.W, self.H), 0)
        d = ImageDraw.Draw(img)
        for q in getattr(geom, "geoms", [geom]):
            if q.is_empty or q.geom_type != "Polygon":
                continue
            d.polygon(self.px(q.exterior.coords), fill=1)
            for h in q.interiors:
                d.polygon(self.px(h.coords), fill=0)
        return np.array(img, dtype=bool)

    def cell(self, x, y):
        r, c = int(round((y - self.y0) / RES)), int(round((x - self.x0) / RES))
        return min(max(r, 0), self.H - 1), min(max(c, 0), self.W - 1)

    def xy(self, r, c):
        return self.x0 + c * RES, self.y0 + r * RES

    def nearest(self, x, y, among=None):
        """((row, col), metres) of the walkable cell nearest (x, y); `among` limits it to some cells."""
        ok = self.walk if among is None else among
        r, c = self.cell(x, y)
        if ok[r, c]:
            return (r, c), 0.0
        r0, c0 = max(0, r - 60), max(0, c - 60)
        ys, xs = np.nonzero(ok[r0:r + 60, c0:c + 60])
        if not len(ys):   # deep inside a large building or a park: the nearest walkable cell anywhere
            ys, xs = np.nonzero(ok)
            r0 = c0 = 0
            if not len(ys):
                return None, float("inf")
        dd = np.hypot(ys + r0 - r, xs + c0 - c)
        k = dd.argmin()
        return (int(ys[k] + r0), int(xs[k] + c0)), float(dd[k] * RES)

    def distances(self, start):
        """Walking distance in metres from a cell to every walkable cell (inf where there is no way)."""
        walk, H, W = self.walk, self.H, self.W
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
        d = dijkstra(g, directed=False, indices=idx[start])
        out = np.full(walk.shape, np.inf)
        out[walk] = d
        return out


def _move_start(ra: Raster, index: dict, index_file) -> tuple[float, float, dict | None]:
    """Where the player starts; moved onto the largest piece of walkable ground if it is shut in."""
    st = index.get("start") if index else None
    sx, sy = (st["x"], st["y"]) if st else (0.0, 0.0)
    (r, c), _ = ra.nearest(sx, sy)
    main = int(ra.size.argmax()) + 1
    if ra.label[r, c] == main:
        return sx, sy, None
    here = float(ra.size[ra.label[r, c] - 1]) * RES * RES
    among = ra.label == main
    gc = OUT / "ground_classes.gpkg"
    if gc.exists():                                             # a pavement of it, not the middle of a carriageway
        import geopandas as gpd
        ox, oy = load_origin()
        g = gpd.read_file(gc)
        pav = g[g.cls == "pavement"].geometry.union_all()
        from shapely.affinity import translate
        on_pav = among & ra.mask(translate(pav, -ox, -oy).buffer(-1.0))
        among = on_pav if on_pav.any() else among
    (r2, c2), moved = ra.nearest(sx, sy, among)
    nx, ny = ra.xy(r2, c2)
    fix = {"from": [round(sx, 2), round(sy, 2)], "to": [round(nx, 2), round(ny, 2)], "moved_m": round(moved, 1), "shut_in_m2": round(here, 0)}
    if st and index_file is not None:
        index["start"] = {**st, "x": round(nx, 2), "y": round(ny, 2),
                          "note": f"{st.get('note', '')}; moved {moved:.0f} m by the path check, off ground that led nowhere".strip("; ")}
        index_file.write_text(json.dumps(index, indent=1, ensure_ascii=False) if "\n" in index_file.read_text()[:200] else json.dumps(index, ensure_ascii=False))
    return nx, ny, fix


def run() -> dict:
    if RESULT.exists():
        return json.loads(RESULT.read_text())
    issues.clear("pathcheck")
    col = json.loads((OUT / "collision.json").read_text())
    ox, oy = load_origin()
    ra = Raster(col)
    f = test_area.facts()
    index_file = OUT / "cells" / "index.json"
    from . import kept                                    # the start and the decks alone: the index moves with every cell
    index = kept.read_json_keys(index_file, ["start", "decks"]) if index_file.exists() else {}

    # ---- the start: on ground that leads somewhere
    sx, sy, moved = _move_start(ra, index, index_file if index else None)
    if moved:
        issues.found("start_shut_in", f"the start stood on {moved['shut_in_m2']:.0f} m2 of ground that led nowhere",
                     fixed=f"moved {moved['moved_m']:.0f} m to the nearest pavement of the main walkable ground", where=(sx + ox, sy + oy), step="pathcheck")
    start, snap = ra.nearest(sx, sy)
    dist = ra.distances(start)
    reach = np.isfinite(dist)

    # ---- open ground out of reach: a street the outline cuts off, or a street closed off
    road = None
    gc = OUT / "ground_classes.gpkg"
    if gc.exists():
        import geopandas as gpd
        from shapely.affinity import translate
        g = gpd.read_file(gc)
        road = ra.mask(translate(g[g.cls == "roadway"].geometry.union_all(), -ox, -oy))
    edge = ndimage.binary_dilation(~ra.inside, iterations=int(EDGE_NEAR / RES) + 1)
    cut_off, closed = [], []
    rails_ = osm.ways(lambda t: t.get("landuse") == "railway")
    rails_ = [Polygon(g_.coords) for g_, c_ in zip(rails_.geometry, rails_.closed) if c_ and len(g_.coords) > 3] if len(rails_) else []
    rail_land = ra.mask(translate_(shapely.union_all(rails_).buffer(0), -ox, -oy)) if rails_ else None
    lost, shut = np.zeros(ra.walk.shape, bool), np.zeros(ra.walk.shape, bool)
    # a river's lower quay (a road along it, as the voie Georges-Pompidou is) is not a street closed off: on this one
    # sheet the quays are cut at each bridge, and a stretch reached only under one is counted with the quays, below
    quay_pockets = []
    low_ = ra.mask(shapely.union_all([Polygon(q[0], q[1:]).buffer(0) for q in col.get("quays", [])])) if col.get("quays") else None
    for k in np.nonzero(ra.size * RES * RES >= POCKET_MIN)[0] + 1 if road is not None else []:
        m = ra.label == k
        if reach[m].any() or (m & road).sum() * RES * RES < POCKET_ROAD:
            continue
        if low_ is not None and not (m & edge).any() and (m & low_).sum() > 0.6 * m.sum() and not (rail_land is not None and (m & rail_land).sum() > 0.6 * m.sum()):
            ys, xs = np.nonzero(m)
            j = np.hypot(ys - ys.mean(), xs - xs.mean()).argmin()
            quay_pockets.append([round(v) for v in ra.xy(ys[j], xs[j])] + [round(float(m.sum()) * RES * RES)])
            continue
        ys, xs = np.nonzero(m)
        j = np.hypot(ys - ys.mean(), xs - xs.mean()).argmin()
        x, y = ra.xy(ys[j], xs[j])
        names = osm.ways(lambda t: "name" in t and "highway" in t)
        near = names[names.distance(Point(x + ox, y + oy)) < 25] if len(names) else names
        pocket = {"x": round(x, 1), "y": round(y, 1), "area_m2": round(float(m.sum()) * RES * RES, 0),
                  "streets": sorted({t["name"] for t in near.tags})[:3]}
        if (m & edge).any():
            cut_off.append(pocket)
            lost |= m
        else:
            # railway land (a métro line climbing out onto its viaduct between retaining walls) is shut on purpose
            on_rail = rail_land is not None and (m & rail_land).sum() > 0.6 * m.sum()
            pocket["railway"] = bool(on_rail)
            closed.append(pocket)
            shut |= m
    cut = lost.copy()
    lost = ndimage.binary_dilation(lost, iterations=int(6 / RES))   # a station's node sits on the building line of its strip

    def street_cells(name):
        ways = osm.ways(lambda t: t.get("name") == name and "highway" in t)
        out = []
        for line in ways.geometry:
            for s in np.arange(0, line.length, RES):
                p = line.interpolate(s)
                r, c = ra.cell(p.x - ox, p.y - oy)
                if ra.walk[r, c]:
                    out.append((r, c))
        return out

    # ---- what must be reachable from the start: `walk_to` in the area config, else every métro station of the area
    targets = area.get("walk_to")
    given = bool(targets)
    if not targets:   # every métro station of the area and its three longest named streets
        named = osm.ways(lambda t: "name" in t and t.get("highway") in ("primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian"))
        named = named[named.intersects(test_area.polygon())]
        length = named.geometry.intersection(test_area.polygon()).length.groupby([t["name"] for t in named.tags]).sum()
        targets = [{"station": s["name"]} for s in f["stations"]] + [{"street": n} for n in length.sort_values(ascending=False).index[:3]]
    by_name = {s["name"]: s for s in f["stations"]}
    res = {"resolution_m": RES, "player_radius_m": RADIUS, "walkable_cells": int(ra.walk.sum()), "from": [round(sx, 2), round(sy, 2)],
           "origin_snap_m": snap, "reachable_fraction_of_walkable": float(reach[ra.walk].mean()), "walk_m": {}}
    left_out = []
    for t in targets:
        if "station" in t:
            s = by_name.get(t["station"])
            if s is None:   # a station named in the config that is not one of the outline's: look it up
                from .test_area import _station
                from . import district
                _, p = _station(t["station"], district.polygon())
                s = {"x": p.x, "y": p.y}
            (r, c), _ = ra.nearest(s["x"] - ox, s["y"] - oy)
            if not given and lost[r, c] and not np.isfinite(dist[r, c]):   # on a strip the outline cuts off: not part of the walk
                left_out.append(t["station"])
                continue
            res["walk_m"]["station " + t["station"]] = float(dist[r, c])
        else:
            cells = street_cells(t["street"])
            res["walk_m"]["street " + t["street"]] = float(min(dist[r, c] for r, c in cells)) if cells else float("inf")
    for p in cut_off:
        here = [n for n in left_out if Point(by_name[n]["x"] - ox, by_name[n]["y"] - oy).distance(Point(p["x"], p["y"])) < 150]
        p["stations"] = here
        issues.found("cut_off_street", f"{p['area_m2']:.0f} m2 of street ({', '.join(p['streets']) or 'unnamed'}) lies inside the outline and no street inside it leads there: the outline cuts it off",
                     fixed="left out of the walk" + (f"; the station {', '.join(here)} with it" if here else "") + ". Moving the outline's edge off that street would be cleaner",
                     where=(p["x"] + ox, p["y"] + oy), step="pathcheck")
    for p in closed:
        if p.get("railway"):
            issues.found("closed_railway", f"{p['area_m2']:.0f} m2 of ground ({', '.join(p['streets']) or 'unnamed'}) cannot be reached: it is railway land "
                         "OpenStreetMap maps (`landuse=railway`), shut between its walls", where=(p["x"] + ox, p["y"] + oy), step="pathcheck")
            continue
        issues.found("closed_street", f"{p['area_m2']:.0f} m2 of street ({', '.join(p['streets']) or 'unnamed'}) cannot be reached: something closes it off",
                     todo="look at it in the viewer: a gate or railing drawn across it, or a passage through a building that OpenStreetMap does not tag `tunnel=building_passage`",
                     where=(p["x"] + ox, p["y"] + oy), step="pathcheck")

    # ---- bridges: each deck is crossed from end to end
    bridges_file = INTERIM / "bridges.json"
    res["bridges"] = {}
    # what is walked over a bridge: a way of the street plan that is itself on a bridge (a street under a viaduct is not)
    on_foot = osm.ways(lambda t: "highway" in t and t.get("bridge", "no") != "no")
    for b in json.loads(bridges_file.read_text()) if bridges_file.exists() else []:
        if not (b.get("outline") or b.get("over")):
            continue
        deck = Polygon([(x - ox, y - oy) for x, y in b["ring"]])
        if not deck.intersects(Polygon(col["bounds"][0][0], col["bounds"][0][1:])):
            continue
        c = np.asarray(deck.minimum_rotated_rectangle.exterior.coords)
        e = [(c[0] + c[1]) / 2, (c[2] + c[3]) / 2] if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])) else [(c[1] + c[2]) / 2, (c[3] + c[0]) / 2]
        inner = deck.buffer(-0.6)                               # the deck itself: ground beside it or under a girder's foot is not a crossing
        on = ra.walk & ra.mask(inner if not inner.is_empty else deck)
        lab, _ = ndimage.label(on, structure=np.ones((3, 3)))
        # each end is the whole short side of the deck, not its middle point: a wide bridge may be walked on one half
        # only (the outline runs along its axis), and under a girder's foot lies ground that is not the deck
        ax = (e[1] - e[0]) / max(float(np.hypot(*(e[1] - e[0]))), 1e-6)
        across = np.array([-ax[1], ax[0]]) * (min(np.hypot(*(c[1] - c[0])), np.hypot(*(c[2] - c[1]))) / 2 + 2.5)
        zones = [on & ra.mask(LineString([p - across, p + across]).buffer(8.0)) for p in e]
        # a bridge that leaves the area (the outline runs down the middle of the river): the far bank is another
        # area's, and the crossing owed here ends where the deck meets the outline
        edge = Polygon(col["bounds"][0][0], col["bounds"][0][1:])
        for i, p in enumerate(e):
            if not edge.contains(Point(*p)) and not deck.exterior.intersection(edge).is_empty and not deck.intersection(edge.exterior).is_empty:
                zones[i] = on & ra.mask(deck.intersection(edge.exterior).buffer(8.0))
        near = all(z_.any() for z_ in zones)
        through = (set(np.unique(lab[zones[0]])) & set(np.unique(lab[zones[1]]))) - {0} if near else set()
        joined = bool(through)
        ok = bool(joined and any(np.isfinite(dist[lab == i]).any() for i in through))
        key = b["name"] if b["name"] not in res["bridges"] else f"{b['name']} ({b['id']})"      # several bridges may carry one street's name
        res["bridges"][key] = ok
        at = (deck.centroid.x + ox, deck.centroid.y + oy)
        if ok:
            continue
        if not any(Polygon(b["ring"]).intersection(g_).length > 3.0 for g_ in on_foot.geometry):
            # a bridge no way on foot goes over (a métro viaduct): the walker is owed no crossing of it. It used to be
            # counted crossed where the ground under it was walked from end to end, and not where a lower quay ran under it
            res["bridges"].pop(key)
            res.setdefault("bridges_not_walked", []).append(key)
        elif b.get("left"):
            # a bridge the rule leaves out is a plain deck and is owed no crossing: said, not handed to anyone
            issues.found("bridge_left_not_crossed", f"{b['name']} is not crossed on foot; it is left a plain deck ({b['left'][:80]})", where=at, step="pathcheck")
        elif not any(z_.any() for z_ in zones):
            # no walkable ground at either end: railway land, a station's own footbridge, a deck inside a building. Not a
            # crossing the walker is owed. (A footway over a lock, from one lower quay to the other, is owed one: the
            # quays are walked, and a lock's footbridge is often the way from one to the next.)
            res["bridges"].pop(key)
            res.setdefault("bridges_out_of_reach", []).append(key)
            issues.found("bridge_out_of_reach", f"{b['name']} has no ground that can be walked on at either end: it stands where the walker "
                         "cannot go (railway land, a private deck, the river's lower quays)", where=at, step="pathcheck")
        elif joined:
            issues.found("bridge_not_crossed", f"{b['name']} can be walked across, and no way leads to it from the streets", where=at,
                         todo="the ground at its ends is closed off: look for a railing or a wall between it and the nearest pavement", step="pathcheck")
        elif not near:
            issues.found("bridge_not_crossed", f"{b['name']} cannot be walked across: no ground that can be walked on lies at one of its ends", where=at,
                         todo="its deck is missing or lies off the ground at that end: look at it in the viewer; a hand file's `walk` gives a bridge its deck and steps", step="pathcheck")
        else:
            issues.found("bridge_not_crossed", f"{b['name']} cannot be walked across: its two ends are not joined", where=at,
                         todo="something stands across its deck or closes its ends: look at the railings round it (collision.json: solids, posts)", step="pathcheck")

    # ---- open water is never walked on
    wet = 0
    for poly in col.get("water", []):
        wet += int((ra.walk & ra.mask(Polygon(poly[0], poly[1:]).buffer(-1.0))).sum())
    if wet:
        issues.found("water_walked", f"{wet * RES * RES:.0f} m2 of open water can be walked on", todo="a fault of the export: collision.json `water`", step="pathcheck")

    # ---- a river's lower quays: every stairway is walked from its top to its foot, and the quays are reached
    flights: dict = {}
    for d in index.get("decks", []):
        if str(d.get("name", "")).startswith("stairs "):
            flights.setdefault(d["name"], []).append(d)
    if flights:
        res["stairs"] = {}
        for name, pieces in flights.items():
            whole = shapely.union_all([Polygon(pc["ring"]).buffer(0.05) for pc in pieces])
            end = lambda pc, a: Point(pc["o"][0] + pc["u"][0] * a, pc["o"][1] + pc["u"][1] * a)
            top, foot = end(pieces[0], pieces[0]["profile"][0][0]), end(pieces[-1], pieces[-1]["profile"][-1][0])
            if not all(ra.inside[ra.cell(q.x, q.y)] for q in (top, foot)):   # beyond the outline, in the ground drawn round the area: not this check's
                continue
            on = ra.walk & ra.mask(whole.buffer(1.5))
            lab, _ = ndimage.label(on, structure=np.ones((3, 3)))
            zones = [on & ra.mask(q.buffer(1.6)) for q in (top, foot)]
            through = (set(np.unique(lab[zones[0]])) & set(np.unique(lab[zones[1]]))) - {0}
            ok = bool(through and any((reach & (lab == i)).any() for i in through))
            res["stairs"][name.split(" ")[1]] = ok
            if not ok:
                issues.found("stairs_not_walked", f"the stairway way {name.split(' ')[1]} of the lower quays is not walked from its top to its foot"
                             + ("" if through else ": something stands across it, or it is too narrow between its sides"), where=(top.x + ox, top.y + oy),
                             todo="look at it in the viewer and correct its entry in config/stairs.yaml (its line, its width, its sides)", step="pathcheck")
    if col.get("quays"):
        res["quays"] = {"m2": 0, "reached_m2": 0, "out_of_reach": []}
        for q in col["quays"]:
            g = Polygon(q[0], q[1:]).buffer(0)
            m = ra.walk & ra.mask(g)
            if rail_land is not None and (m & rail_land).sum() > 0.6 * m.sum():
                continue                      # railway land under the street (a métro line climbing out): not a quay anyone walks
            if m.sum() * RES * RES < 40:
                continue
            got = float((m & reach).sum()) * RES * RES
            res["quays"]["m2"] += round(float(m.sum()) * RES * RES)
            res["quays"]["reached_m2"] += round(got)
            if got < 0.3 * m.sum() * RES * RES:
                c = g.representative_point()
                res["quays"]["out_of_reach"].append([round(c.x), round(c.y), round(float(m.sum()) * RES * RES)])
        res["quays"]["out_of_reach"] += quay_pockets
        if res["quays"]["out_of_reach"]:
            far = res["quays"]["out_of_reach"]
            issues.found("quay_not_reached", f"{len(far)} stretch(es) of lower quay ({sum(v[2] for v in far)} m2) are not reached on this check, which cuts the quays at each "
                         "bridge: no ramp or stairway of their own comes down to them (one may still walk there under a bridge)",
                         where=(far[0][0] + ox, far[0][1] + oy), n=len(far), step="pathcheck")

    # ---- every park behind a fence is walked into through one of its gates
    pk = OUT / "parks.json"
    if pk.exists():
        res["parks"] = {}
        # (a map put together from arrondissements reads what each of them made)
        made = [INTERIM / "parks.json"] + [INTERIM.parent.parent / part / "interim" / "parks.json" for part in area.PARTS]
        by_rule = {p_["name"] for f in made if f.exists() for p_ in json.loads(f.read_text()) if p_.get("gate_by_rule") and p_["name"]}
        for i, park in enumerate(json.loads(pk.read_text())["parks"]):
            m = ra.walk & ra.mask(Polygon(park["ring"]))
            if m.sum() * RES * RES < 40:
                continue                      # all planting and pond: nothing to stand on
            share = float((m & reach).sum()) / float(m.sum())
            name = park["name"] or f"a garden ({i})"
            res["parks"][name if name not in res["parks"] else f"{name} ({i})"] = round(share, 2)
            c = Polygon(park["ring"]).representative_point()
            if share < 0.3 and not (reach & ra.mask(Polygon(park["ring"]).buffer(8.0))).any():
                # nothing round it is reached either: it lies in a courtyard, behind the buildings
                issues.found("park_in_a_courtyard", f"{name} lies in a courtyard the walker does not get into", where=(c.x + ox, c.y + oy), step="pathcheck")
            elif share < 0.3 and park["name"] in by_rule:
                # no gate and no path is mapped on its outline, and the one set by rule looks onto a wall: a garden behind
                # the houses, entered through a porch the maps do not draw
                issues.found("park_behind_houses", f"{name} lies behind the houses: no gate or path into it is mapped, and none could be set that leads in",
                             where=(c.x + ox, c.y + oy), step="pathcheck")
            elif share < 0.3:
                issues.found("park_not_entered", f"{name}: {share:.0%} of its ground can be walked to from the street", where=(c.x + ox, c.y + oy),
                             todo="its gates do not lead in: look at them in the viewer, and at what stands behind each (interim/parks.json: gates)", step="pathcheck")

    res["cut_off"] = cut_off
    res["closed_off"] = closed
    res["stations_left_out"] = left_out
    res["start_moved"] = moved
    unreached = [k for k, v in res["walk_m"].items() if not np.isfinite(v)]
    res["ok"] = not unreached and res["reachable_fraction_of_walkable"] > 0.5
    for k in unreached:
        issues.found("target_not_reached", f"{k} cannot be walked to from the start",
                     todo="see the closed-off streets above; or name what must be reached under `walk_to` in the area config", step="pathcheck")
    if res["reachable_fraction_of_walkable"] <= 0.5:
        issues.found("mostly_unreachable", f"only {res['reachable_fraction_of_walkable']:.0%} of the open ground can be reached from the start",
                     todo="look at the start point and at what closes the streets off", step="pathcheck")
    RESULT.write_text(json.dumps(res, indent=2, ensure_ascii=False))
    _picture(ra, col, reach, cut, shut, start)
    return res


PICTURE = INTERIM / "walk.png"      # for the report: where one can walk, and where not
COLOURS = {"outside": (250, 248, 243), "stands": (214, 208, 198), "water": (169, 198, 214), "reached": (176, 214, 168),
           "apart": (240, 220, 160), "cut_off": (176, 170, 208), "closed_off": (222, 110, 92), "start": (40, 40, 40)}


def _picture(ra: Raster, col: dict, reach, cut, shut, start, most: int = 1500) -> None:
    """The path check as a picture, north up: ground reached on foot from the start, open ground apart from it
    (courtyards, gardens), strips the outline cuts off, streets closed off, water, and what stands in the way."""
    img = np.empty((ra.H, ra.W, 3), np.uint8)
    img[:] = COLOURS["outside"]
    img[ra.inside] = COLOURS["stands"]
    wet = np.zeros(ra.walk.shape, bool)
    for poly in col.get("water", []):
        wet |= ra.mask(Polygon(poly[0], poly[1:]))
    img[wet & ~ra.walk] = COLOURS["water"]
    img[ra.walk] = COLOURS["apart"]
    img[ra.walk & reach] = COLOURS["reached"]
    img[cut] = COLOURS["cut_off"]
    img[shut] = COLOURS["closed_off"]
    r, c = start
    yy, xx = np.ogrid[:ra.H, :ra.W]
    img[(yy - r) ** 2 + (xx - c) ** 2 <= max(4, ra.W // 220) ** 2] = COLOURS["start"]
    pic = Image.fromarray(img[::-1])
    if max(pic.size) > most:
        k = most / max(pic.size)
        pic = pic.resize((int(pic.width * k), int(pic.height * k)), Image.BOX)
    pic.save(PICTURE, optimize=True)


def left_out() -> set[str]:
    """Stations on a strip the outline cuts off: not part of the walk (the map and the viewpoints leave them out)."""
    return set(json.loads(RESULT.read_text()).get("stations_left_out", [])) if RESULT.exists() else set()


if __name__ == "__main__":
    RESULT.unlink(missing_ok=True)      # run by hand it checks again; the pipeline keeps a result that is newer than its sources
    print(json.dumps(run(), indent=1, ensure_ascii=False))
