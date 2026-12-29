"""Parks and gardens: the fence round each, the hedge behind it, its gates, and the hours it is open.

In Paris a park is railed in, with shrubs behind the railing, and its gates are locked at night. OpenStreetMap gives the
outline of each park and garden, some of the fences, most of the gates and the paths that lead in; it gives hours for a
handful only. So:

  which parks   every public park or garden of FENCED_FROM m2 or more whose outline carries a mapped fence, wall or hedge
                along a quarter of its open length, or that is called a square, a garden or a park. One that OpenStreetMap
                says is open day and night is left open (no gates to shut), and fenced only where the fence is mapped.
  the fence     along the whole outline, except where a building stands on it. (Surveyed: the outline. By rule: that the
                railing runs all along it.)
  the gates     where OpenStreetMap maps a gate on the outline, and where a mapped path crosses it; a park with neither gets
                one gate, on the side nearest a street.
  the hedge     a strip behind the fence, broken at the gates and where a path runs along the fence.
  corrections   config/parks.yaml, by OpenStreetMap id: a garden mapped as public that is a house's own is left out
                (`leave`, with the reason), and a garden whose ways in are doors of a hand model gets its gates where
                they really are (`gates`, Lambert-93), in place of the ones found by rule.
  the hours     by rule, the City's usual ones: from 8 on weekdays and 9 at the weekend, until an hour that follows the sun
                through the year (CLOSE, by month). Not surveyed: the City posts each garden's hours at its gate and on
                paris.fr, in no register this pipeline reads.

Writes interim/parks.json (Lambert-93); the export draws the fences, the hedges and the gate piers, closes the fence to
the walker, and hands the gates and the hours to the viewer (out/parks.json), which swings the leaves.

  AREA=<name> uv run python -m pipeline.parks
"""
from __future__ import annotations

import json
import re

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring

from . import grid, heights, issues, osm
from .common import INTERIM, TO_L93

RESULT, STATS = INTERIM / "parks.json", INTERIM / "parks_stats.json"
FENCED_FROM = 250.0     # m2: a smaller patch of green is a planted corner, not a garden with a gate
EVIDENCE = 0.25         # share of the open outline along which a barrier is mapped, from which the park counts as fenced
ALONG = 2.5             # m: a mapped barrier or gate this near the outline belongs to it
GATE_W = 2.8            # m: the opening of a gate, two leaves
GATES_APART = 6.0       # m: two entrances nearer than this are one gate
GATE_ROOM = 2.0         # m: a gate moved off a corner looks onto this much open ground at least
STRAIGHT, GATE_SLIDE = 0.93, 4.0   # a gate's opening is this share of GATE_W from pier to pier at least; one on a corner slides this far at most
WALL = 0.6              # m: no fence where a building stands this near the outline
HEDGE = (0.35, 1.25)    # m behind the fence: where the hedge begins and ends
OPEN = (8 * 60, 9 * 60)                                                  # weekdays, weekends: minutes after midnight
CLOSE = [17 * 60 + 30, 18 * 60, 19 * 60, 20 * 60 + 30, 21 * 60 + 30, 21 * 60 + 30, 21 * 60 + 30, 21 * 60 + 30, 20 * 60 + 30, 19 * 60 + 30, 17 * 60 + 30, 17 * 60]
NAMED = re.compile(r"^(square|jardin|parc)\b", re.I)


def _lines(g):
    return [q for q in getattr(g, "geoms", [g]) if q.geom_type == "LineString" and q.length > 0]


def load() -> list[dict]:
    return json.loads(RESULT.read_text()) if RESULT.exists() else []


def run() -> list[dict]:
    here = grid.build_area()
    green = lambda t: t.get("leisure") in ("park", "garden") and t.get("access") not in ("private", "no", "customers") and t.get("garden:type") != "residential"
    found = []
    w = osm.ways(green)
    for r in w[w.closed].itertuples():
        if len(r.geometry.coords) >= 4:
            found.append((Polygon(r.geometry.coords).buffer(0), r.tags, f"way {r.osm_id}"))
    for r in osm.relations(green).itertuples():
        found.append((r.geometry, r.tags, f"relation {getattr(r, 'osm_id', '')}"))
    found = [(g.intersection(here), t, i) for g, t, i in found if g.is_valid and not g.is_empty]
    found = [(max(getattr(g, "geoms", [g]), key=lambda q: q.area), t, i) for g, t, i in found if not g.is_empty]
    found = sorted([f for f in found if f[0].geom_type == "Polygon" and f[0].area >= FENCED_FROM], key=lambda f: -f[0].area)
    kept = []
    for g, t, i in found:                                   # a garden mapped inside a park is the park's
        if not any(g.intersection(k[0]).area > 0.8 * g.area for k in kept):
            kept.append((g, t, i))

    b = heights.load()
    walls = shapely.STRtree(list(b.geometry.values))
    barriers = [g for g in osm.ways(lambda t: t.get("barrier") in ("fence", "wall", "hedge", "retaining_wall", "guard_rail")).geometry.values]
    barrier_tree = shapely.STRtree(barriers) if barriers else None
    gate_nodes = [p for p in osm.nodes(lambda t: t.get("barrier") in ("gate", "entrance", "swing_gate", "kissing_gate", "turnstile") or t.get("entrance") in ("yes", "main")).geometry.values]
    gate_tree = shapely.STRtree(gate_nodes) if gate_nodes else None
    ways = osm.ways(lambda t: "highway" in t)
    is_path = ways.tags.map(lambda t: t["highway"] in ("footway", "path", "pedestrian", "steps", "cycleway") and t.get("tunnel") != "yes" and t.get("indoor") != "yes" and t.get("level", "0") in ("0", ""))
    paths, streets = list(ways[is_path].geometry.values), list(ways[~is_path].geometry.values)
    path_tree = shapely.STRtree(paths) if paths else None
    street_tree = shapely.STRtree(streets) if streets else None

    import yaml
    from . import area
    f = area.ROOT / "config" / "parks.yaml"
    fixes = (yaml.safe_load(f.read_text()) or {}) if f.exists() else {}
    out, left, pend = [], [], []
    for g, t, ident in kept:
        name = t.get("name", "")
        ring = g.exterior
        fix = fixes.get(ident) or {}
        if fix.get("leave"):
            left.append((name or ident, "left out by config/parks.yaml: " + str(fix["leave"])))
            continue
        built = shapely.union_all([b.geometry.values[int(k)] for k in walls.query(ring.buffer(WALL + 0.5))] or [Polygon()]).buffer(WALL)
        free = _lines(ring.difference(built))
        free = [ln for ln in free if ln.length >= 1.5]
        free_len = sum(ln.length for ln in free)
        if free_len < 6:
            left.append((name or ident, "walled in by buildings on every side"))
            continue
        mapped = shapely.union_all([barriers[int(k)] for k in barrier_tree.query(ring.buffer(ALONG))]).buffer(ALONG) if barrier_tree is not None else Polygon()
        share = sum(ln.intersection(mapped).length for ln in free) / free_len
        always = str(t.get("opening_hours", "")).replace(" ", "") == "24/7"
        if t.get("fenced") == "no" or (share < EVIDENCE and (always or not NAMED.match(name))):
            left.append((name or ident, "open ground: no fence mapped round it" + (", open day and night" if always else "")))
            continue
        # the gates: mapped on the outline, or where a path comes in
        at = []
        if gate_tree is not None:
            at += [ring.project(gate_nodes[int(k)]) for k in gate_tree.query(ring.buffer(ALONG)) if gate_nodes[int(k)].distance(ring) <= ALONG]
        if path_tree is not None:
            for k in path_tree.query(ring):
                x = paths[int(k)].intersection(ring)
                at += [ring.project(p) for p in getattr(x, "geoms", [x]) if p.geom_type == "Point"]
        at = sorted(s for s in at if any(ln.distance(ring.interpolate(s)) < 0.3 for ln in free))
        gates = []
        for s in at:
            if not gates or min(abs(s - gates[-1]), ring.length - abs(s - gates[-1])) > GATES_APART:
                gates.append(s)
        if len(gates) > 1 and ring.length - (gates[-1] - gates[0]) < GATES_APART:
            gates.pop()
        given = [ring.project(Point(*q)) for q in fix.get("gates") or []]       # where they really are: no other, and none moved
        if given:
            gates = sorted(given)
        by_rule = not gates
        def chord(s):
            a, c = ring.interpolate((s - GATE_W / 2) % ring.length), ring.interpolate((s + GATE_W / 2) % ring.length)
            return a, c, np.array([c.x - a.x, c.y - a.y])
        if by_rule and street_tree is not None:              # none mapped: one, on the side nearest a street
            cand = [ln.interpolate(f, normalized=True) for ln in free for f in np.linspace(0.1, 0.9, max(2, int(ln.length / 4)))]
            straight = [p for p in cand if np.hypot(*chord(ring.project(p))[2]) > GATE_W * STRAIGHT]
            best = min(straight or cand, key=lambda p: streets[int(street_tree.nearest(p))].distance(p))
            gates = [ring.project(best)]
        rows, holes = [], []
        inside = g.buffer(-0.6)
        for s in gates:
            # a gate stands in a straight stretch of railing: one that falls on a corner of the outline, where its two
            # piers would stand too close for anyone to pass, slides along to the nearest straight stretch
            # (of the stretches either side of the corner, the one that looks onto the street)
            fits = lambda d: np.hypot(*chord(s + d)[2]) > GATE_W * STRAIGHT and any(ln.distance(ring.interpolate((s + d) % ring.length)) < 0.3 for ln in free)
            if not given and not fits(0.0):
                def to_street(d):
                    a, c, u = chord(s + d)
                    mid, n = np.array([(a.x + c.x) / 2, (a.y + c.y) / 2]), np.array([-u[1], u[0]]) / np.hypot(*u)
                    out_ = Point(*(mid - n * 2.0)) if inside.contains(Point(*(mid + n * 1.5))) else Point(*(mid + n * 2.0))
                    return round(streets[int(street_tree.nearest(out_))].distance(out_)) if street_tree is not None else 0
                def clear(d):                                    # room to come up to the gate: no wall a step outside it
                    a, c, u = chord(s + d)
                    mid, n = np.array([(a.x + c.x) / 2, (a.y + c.y) / 2]), np.array([-u[1], u[0]]) / np.hypot(*u)
                    out_ = Point(*(mid - n * 2.0)) if inside.contains(Point(*(mid + n * 1.5))) else Point(*(mid + n * 2.0))
                    k = walls.query(out_.buffer(GATE_ROOM))
                    return not len(k) or min(b.geometry.values[int(i)].distance(out_) for i in k) >= GATE_ROOM
                slid = [d for d in np.arange(-GATE_SLIDE, GATE_SLIDE + 0.01, 0.5) if fits(d)]
                slid = [d for d in slid if clear(d)] or slid
                if slid:
                    s = (s + min(slid, key=lambda d: (to_street(d), abs(d)))) % ring.length
            a, c, u = chord(s)
            if np.hypot(*u) < GATE_W * 0.6:                  # a gate on a sharp corner: not there
                continue
            mid = np.array([(a.x + c.x) / 2, (a.y + c.y) / 2])
            n = np.array([-u[1], u[0]]) / np.hypot(*u)
            if not inside.contains(Point(*(mid + n * 1.5))):
                n = -n
            rows.append({"a": [round(a.x, 2), round(a.y, 2)], "b": [round(c.x, 2), round(c.y, 2)], "in": [round(float(n[0]), 4), round(float(n[1]), 4)]})
            holes.append(LineString([a, c]).buffer(0.25).union(ring.interpolate(s).buffer(GATE_W / 2 + 0.05)))
        cut = shapely.union_all(holes) if holes else Polygon()
        walked = shapely.union_all([paths[int(k)] for k in path_tree.query(g)]).buffer(1.3) if path_tree is not None else Polygon()
        pend.append((name, ident, g, free, cut, walked, built, rows, by_rule, share, always))
    # a gate is an opening in every fence that runs there: two gardens side by side share the line between them
    gaps = shapely.union_all([q[4] for q in pend]) if pend else Polygon()
    for name, ident, g, free, cut, walked, built, rows, by_rule, share, always in pend:
        ring = g.exterior
        fence = [q for ln in free for q in _lines(ln.difference(gaps)) if q.length > 0.4]
        # the hedge: behind the fence, not across a gate, not on a path
        strip = g.buffer(-HEDGE[0]).difference(g.buffer(-HEDGE[1]))
        hedge = []
        for ln in fence:
            h = ln.buffer(HEDGE[1] + 0.1, cap_style="flat").intersection(strip).difference(shapely.union_all([gaps.buffer(1.2), walked, built]))
            hedge += [q for q in getattr(h, "geoms", [h]) if q.geom_type == "Polygon" and q.area > 1.0]
        out.append({"name": name, "osm": ident, "area_m2": round(g.area), "ring": [[round(x, 2), round(y, 2)] for x, y in ring.coords],
                    "fence": [[[round(x, 2), round(y, 2)] for x, y in ln.coords] for ln in fence],
                    "hedge": [[[round(x, 2), round(y, 2)] for x, y in q.exterior.coords] for q in hedge],
                    "gates": rows, "gate_by_rule": by_rule, "mapped_share": round(share, 2), "always": always,
                    "open": list(OPEN), "close": CLOSE, "hours_from": "open day and night (OpenStreetMap)" if always else "the City's usual hours, by rule"})
    text = json.dumps(out)
    if not RESULT.exists() or RESULT.read_text() != text:    # the export is made again only when something changed
        RESULT.write_text(text)
    stats = {"parks": len(out), "fence_m": round(sum(LineString(f).length for p in out for f in p["fence"])), "gates": sum(len(p["gates"]) for p in out),
             "gate_by_rule": [p["name"] or p["osm"] for p in out if p["gate_by_rule"]], "hedge_m2": round(sum(Polygon(h).area for p in out for h in p["hedge"])),
             "always": [p["name"] or p["osm"] for p in out if p["always"]], "no_gate": [p["name"] or p["osm"] for p in out if not p["gates"]],
             "left_open": [{"name": n, "why": w_} for n, w_ in left], "names": [p["name"] or p["osm"] for p in out]}
    text = json.dumps(stats)
    if not STATS.exists() or STATS.read_text() != text:      # written only when it changed: the export is made again after it
        STATS.write_text(text)
    issues.clear("parks")
    if stats["gate_by_rule"]:
        issues.found("park_gate_by_rule", f"{len(stats['gate_by_rule'])} park(s) have no gate or path mapped on their outline: " + ", ".join(stats["gate_by_rule"][:6]),
                     fixed="one gate set on the side nearest a street", n=len(stats["gate_by_rule"]), step="parks")
    for n in stats["no_gate"]:
        issues.found("park_no_gate", f"{n} is fenced with no gate: its gate fell on a corner of the outline", todo="look at it in the viewer; a gate mapped in OpenStreetMap would open it", step="parks")
    return out


if __name__ == "__main__":
    for p in run():
        print(f"{(p['name'] or p['osm'])[:44]:44s} {p['area_m2']:6d} m2  fence {sum(LineString(f).length for f in p['fence']):5.0f} m  {len(p['gates'])} gate(s){' (by rule)' if p['gate_by_rule'] else ''}  mapped {p['mapped_share']:.0%}{'  open day and night' if p['always'] else ''}")
    s = json.loads(STATS.read_text())
    print(len(s["left_open"]), "left open:", "; ".join(f"{x['name']} ({x['why']})" for x in s["left_open"][:12]))
