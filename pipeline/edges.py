"""What stops the walker at an edge, against what is drawn there: the rule of the bridges and the quays.

Where the walker is stopped at the edge of a bridge's deck or of a quay street something is drawn there (a parapet, a
railing, a girder, a wall), and where a parapet or a railing is drawn on such an edge the walker is stopped. The export
stands two kinds of line for the first: the walls of a deck (`export._deck_walls`, the sides of each walked piece shut
where the ground beside falls away) and the quay walls (the edge of the lower quays, `bank_walls`); and draws two
kinds of thing for the second: a bridge's hand model (config/landmarks/), and the stone parapet the banks rule stands on
the quay wall and along the water (`bank_parapets`). `audit` sets each against the other, every half metre:

    a wall with nothing drawn within NEAR of it, at the height one would bump into (BAND over the level walked on);
    a parapet (the quays') or a piece of a hand model that rises through that band at a deck's edge, with no wall,
    water, railway land or building within STOP of it: the walker goes through it.

Stretches shorter than MIN_RUN are not counted (a parapet's end a step short of a wall's). What it finds goes into the
report (export's line `water`) and `out/edges.json`, which `web/scripts/bridges.mjs` prints with the holes.
"""
from __future__ import annotations

import numpy as np
import shapely
import shapely.ops
from shapely.geometry import LineString, Point, Polygon

STEP = 0.5          # m between two samples along an edge
NEAR = 0.45         # m from a wall within which what is drawn counts as standing on it
STOP = 0.6          # m from a parapet within which a wall, the water or a building stops the walker before it
BAND = (0.2, 1.2)   # m over the level walked on: what rises through some of this is in the walker's way
MIN_RUN = 1.0       # m: a shorter stretch is not counted


def _solids(spans, z0):
    """Every solid of the bridges' hand models as a plan and its range of heights (the area's frame of heights)."""
    geoms, lo, hi, whose = [], [], [], []

    def add(g, a, b, name):
        if g is not None and not g.is_empty:
            geoms.append(g); lo.append(a); hi.append(b); whose.append(name)

    for lm in spans:
        g0 = float(lm["ground"]) - z0
        for h in lm.get("hand", []):
            t = h["type"]
            if t == "box":
                add(Polygon(h["ring"]).buffer(0), h["z"][0] + g0, h["z"][1] + g0, lm["name"])
            elif t == "ribbon":
                L, R = h["left"], h["right"]
                d0, d1 = h["dz"]
                for k in range(len(L) - 1):
                    q = Polygon([L[k][:2], L[k + 1][:2], R[k + 1][:2], R[k][:2]]).buffer(0)
                    zs = (L[k][2], L[k + 1][2], R[k][2], R[k + 1][2])
                    add(q, min(zs) + d0 + g0, (h["up_to"] if "up_to" in h else max(zs) + d1) + g0, lm["name"])
            elif t == "limb":
                p0, p1, r = h["p0"], h["p1"], max(h["r"])
                g = LineString([p0[:2], p1[:2]]).buffer(r) if np.hypot(p0[0] - p1[0], p0[1] - p1[1]) > 1e-3 else Point(p0[:2]).buffer(r)
                add(g, min(p0[2], p1[2]) - r + g0, max(p0[2], p1[2]) + r + g0, lm["name"])
            elif t == "spindle":
                prof = h["profile"]
                add(Point(h["centre"]).buffer(max(r for _, r in prof)), min(z for z, _ in prof) + g0, max(z for z, _ in prof) + g0, lm["name"])
            elif t == "skin":
                pts = [p for ring in h["rings"] for p in ring]
                add(shapely.MultiPoint([p[:2] for p in pts]).convex_hull, min(p[2] for p in pts) + g0, max(p[2] for p in pts) + g0, lm["name"])
    return geoms, np.array(lo), np.array(hi), whose


def _deck_height(lm, z0):
    """The level of a bridge's walk at a point (the area's frame), or None off it."""
    pieces = lm["walk"]["pieces"]
    shapes = [Polygon(p["ring"]).buffer(0.2) for p in pieces]
    g0 = float(lm["ground"]) - z0

    def at(x, y):
        for p, g in zip(pieces, shapes):
            if g.contains(Point(x, y)):
                pr = np.asarray(p["profile"])
                return float(np.interp((x - p["o"][0]) * p["u"][0] + (y - p["o"][1]) * p["u"][1], pr[:, 0], pr[:, 1])) + g0
        return None
    return at


def _samples(line):
    """Points every STEP m along each straight bit of a line, at the middle of each step, and the step each stands for."""
    c = np.asarray(line.coords)[:, :2]
    out, bits = [], []
    for a, b in zip(c[:-1], c[1:]):
        L = float(np.hypot(*(b - a)))
        if L < 1e-6:
            continue
        k = max(1, int(np.ceil(L / STEP)))
        out += [a + (b - a) * (i + 0.5) / k for i in range(k)]
        bits += [(a + (b - a) * i / k, a + (b - a) * (i + 1) / k) for i in range(k)]
    return out, line.length, bits


def _bare(flags, bits):
    """The flagged steps of a line, joined where they meet: lines."""
    out, run = [], []
    for f, (a, b) in zip(flags, bits):
        if f and run and np.allclose(run[-1], a):
            run.append(b)
        elif f:
            if len(run) > 1:
                out.append(LineString(run))
            run = [a, b]
        else:
            if len(run) > 1:
                out.append(LineString(run))
            run = []
    if len(run) > 1:
        out.append(LineString(run))
    return out


def _runs(flags, pts, length, step):
    """The stretches of consecutive flagged samples, each as (middle point, length)."""
    out, i, n = [], 0, len(flags)
    while i < n:
        if not flags[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and flags[j + 1]:
            j += 1
        out.append((pts[(i + j) // 2], min(length, (j - i + 1) * step)))
        i = j + 1
    return out


def audit(decks, bank_walls, bank_parapets, stair_walls, standing, closed, railings, spans, z0, zbank, extra=()):
    """Set what stops the walker against what is drawn. `decks`: the bridges as the export walks them (each with its
    walk's walls after _deck_walls); `bank_walls`, `bank_parapets`: lines; `stair_walls`: lines; `standing`: the
    buildings; `closed`: the water and railway land the walker cannot enter; `railings`: lines drawn as railings on the
    quays; `spans`: the bridges' hand models; `zbank(x, y)`: the street's level by the quays; `extra`: lines drawn as
    parapets besides. Returns the figures, the stretches that break the rule, each {what, on, bridge, at: [x, y]
    (Lambert-93), length_m}, and the bare walls themselves: {"deck": [(bridge id, line, material of its parapets)],
    "quay": [line], "hand": [(bridge id, line)]}, the last the deck's edge beside a piece of its model that the walker
    goes through, to be shut."""
    geoms, lo, hi, whose = _solids(spans, z0)
    tree = shapely.STRtree(geoms) if geoms else None
    walls = shapely.union_all([LineString(w) for d in decks for w in d["walk"]["walls"]] + list(shapely.get_parts(bank_walls))
                              + [LineString(w) for w in stair_walls] or [LineString()])
    drawn_lines = shapely.union_all(list(shapely.get_parts(bank_parapets)) + list(railings) + list(extra) or [LineString()])
    for g in (walls, drawn_lines, standing, closed):
        shapely.prepare(g)

    def drawn(x, y, zw):
        p = Point(x, y)
        if drawn_lines.dwithin(p, NEAR) or standing.dwithin(p, NEAR):
            return True
        if tree is None or zw is None:
            return False
        idx = tree.query(p, predicate="dwithin", distance=NEAR)
        return bool(len(idx)) and bool(np.any((lo[idx] < zw + BAND[1]) & (hi[idx] > zw + BAND[0])))

    posts = {}                                              # the posts and bars of each bridge's railings
    for lm in spans:
        for h in lm.get("hand", []):
            if h["type"] == "limb" and h["material"] == "metal":
                posts.setdefault(lm["id"], []).append(LineString([h["p0"][:2], h["p1"][:2]]) if np.hypot(h["p0"][0] - h["p1"][0], h["p0"][1] - h["p1"][1]) > 1e-3 else Point(h["p0"][:2]))

    def material(lid, ln):
        """What the bridge's own sides are near a line: a railing (iron posts and bars within 3 m) or stone."""
        return "metal" if sum(g.dwithin(ln, 3.0) for g in posts.get(lid, [])) >= 3 else "stone"

    def stopped(x, y):
        p = Point(x, y)
        return walls.dwithin(p, STOP) or closed.dwithin(p, STOP) or standing.dwithin(p, STOP)

    bare = {"deck": [], "quay": [], "hand": []}
    found, figures = [], {"deck_walls_m": 0.0, "deck_walls_bare_m": 0.0, "quay_walls_m": 0.0, "quay_walls_bare_m": 0.0,
                          "parapets_m": 0.0, "parapets_open_m": 0.0, "hand_edge_m": 0.0, "hand_edge_open_m": 0.0}
    # the walls of each deck: something of its model (or a quay's parapet, a building) along each
    for d in decks:
        at = _deck_height(d, z0)
        for w in d["walk"]["walls"]:
            ln = LineString(w)
            pts, L, bits = _samples(ln)
            if not pts:
                continue
            flags = [not drawn(p[0], p[1], at(*p)) for p in pts]
            figures["deck_walls_m"] += L
            bare["deck"] += [(d["id"], b_, material(d["id"], b_)) for b_ in _bare(flags, bits)]
            for mid, l_ in _runs(flags, pts, L, L / len(pts)):
                figures["deck_walls_bare_m"] += l_
                if l_ >= MIN_RUN:
                    found.append({"what": "a wall with nothing drawn on it", "on": "deck", "bridge": d["name"], "at": [float(mid[0]), float(mid[1])], "length_m": round(l_, 1)})
    # the quay walls: the parapet on them
    for ln in shapely.get_parts(bank_walls):
        pts, L, bits = _samples(ln)
        if not pts:
            continue
        zs = np.asarray(zbank(np.array([p[0] for p in pts]), np.array([p[1] for p in pts])), float)
        flags = [not drawn(p[0], p[1], float(z_)) for p, z_ in zip(pts, zs)]
        figures["quay_walls_m"] += L
        bare["quay"] += _bare(flags, bits)
        for mid, l_ in _runs(flags, pts, L, L / len(pts)):
            figures["quay_walls_bare_m"] += l_
            if l_ >= MIN_RUN:
                found.append({"what": "a wall with nothing drawn on it", "on": "quay", "bridge": None, "at": [float(mid[0]), float(mid[1])], "length_m": round(l_, 1)})
    # the quays' parapets: a wall, the water, a building behind each
    for ln in list(shapely.get_parts(bank_parapets)) + list(extra):
        pts, L, _ = _samples(ln)
        if not pts:
            continue
        flags = [not stopped(*p) for p in pts]
        figures["parapets_m"] += L
        for mid, l_ in _runs(flags, pts, L, L / len(pts)):
            figures["parapets_open_m"] += l_
            if l_ >= MIN_RUN:
                found.append({"what": "a parapet the walker goes through", "on": "quay", "bridge": None, "at": [float(mid[0]), float(mid[1])], "length_m": round(l_, 1)})
    # what a hand model stands at a deck's edge, in the walker's way: a wall along it
    for d in decks:
        at = _deck_height(d, z0)
        whole = shapely.union_all([Polygon(p["ring"]).buffer(0.02) for p in d["walk"]["pieces"]]).buffer(-0.02)
        edge = whole.boundary
        lm = next((s for s in spans if s["id"] == d["id"]), None)
        if lm is None:
            continue
        g0 = float(lm["ground"]) - z0
        bits = []
        for h in lm.get("hand", []):
            if h["type"] != "ribbon":                       # the parapets, rails and girders run along the deck as ribbons
                continue
            L, R = h["left"], h["right"]
            d0, d1 = h["dz"]
            for k in range(len(L) - 1):
                c = (np.asarray(L[k][:2]) + L[k + 1][:2] + R[k][:2] + R[k + 1][:2]) / 4
                lng = float(np.hypot(L[k + 1][0] - L[k][0], L[k + 1][1] - L[k][1]))
                if edge.distance(Point(*c)) > 0.8 or lng < 1e-3:
                    continue
                q = shapely.ops.nearest_points(edge, Point(*c))[0]
                zw = at(q.x, q.y)
                zs = (L[k][2], L[k + 1][2], R[k][2], R[k + 1][2])
                a, b = min(zs) + d0 + g0, (h["up_to"] if "up_to" in h else max(zs) + d1) + g0
                if zw is None or not (a < zw + 0.5 and b > zw + 0.8):
                    continue
                open_ = not stopped(*c)
                bits.append((c, lng, open_))
                if open_:                                   # the deck's edge beside it, where it runs the same way
                    quad = Polygon([L[k][:2], L[k + 1][:2], R[k + 1][:2], R[k][:2]]).buffer(0.35)
                    u = np.asarray(L[k + 1][:2]) - L[k][:2]
                    u = u / max(float(np.hypot(*u)), 1e-9)
                    for piece in shapely.get_parts(shapely.line_merge(edge.intersection(quad))):
                        cc = np.asarray(piece.coords)[:, :2] if piece.geom_type == "LineString" else np.zeros((0, 2))
                        for a_, b_ in zip(cc[:-1], cc[1:]):
                            v = b_ - a_
                            lv = float(np.hypot(*v))
                            if lv > 0.05 and abs(float(v @ u)) / lv > 0.8:
                                bare["hand"].append((d["id"], LineString([a_, b_])))
        figures["hand_edge_m"] += sum(l_ for _, l_, _ in bits)
        bad = [(c, l_) for c, l_, f in bits if f]
        figures["hand_edge_open_m"] += sum(l_ for _, l_ in bad)
        groups = []                                         # neighbouring bits, one stretch
        for c, l_ in bad:
            g = next((g for g in groups if any(np.hypot(*(c - o)) < 1.5 for o, _ in g)), None)
            (g.append((c, l_)) if g else groups.append([(c, l_)]))
        for g in groups:
            l_ = sum(x for _, x in g)
            if l_ >= MIN_RUN:
                mid = g[len(g) // 2][0]
                found.append({"what": "a parapet the walker goes through", "on": "deck", "bridge": d["name"], "at": [float(mid[0]), float(mid[1])], "length_m": round(l_, 1)})
    return {k: round(v, 1) for k, v in figures.items()}, found, bare
