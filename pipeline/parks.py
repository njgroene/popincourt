"""Parks and gardens: the fence round each, the hedge behind it, its gates, and the hours it is open.

In Paris a park is railed in, with shrubs behind the railing, and its gates are locked at night. OpenStreetMap gives the
outline of each park and garden, some of the fences, most of the gates and the paths that lead in; it gives hours for a
handful only. So:

  which parks   every public park or garden of FENCED_FROM m2 or more that the City's register of green spaces says is
                fenced (greens.py: `presence_cloture`), or, where the register is silent, whose outline carries a mapped
                fence, wall or hedge along a quarter of its open length, or that is called a square, a garden or a park. One
                the register says has no fence is left open unless OpenStreetMap maps the fence. One that is open day and
                night (the register's `ouvert_ferme`, or OpenStreetMap's hours) keeps its railing and its gates stand open.
  the outline   OpenStreetMap's, where it maps the garden as one ground. Where it maps only the planted beds inside (the
                squares down the middle of the boulevard Richard-Lenoir), the register's outline is the railing, and the
                beds are the garden's own.
  the railing   the City's usual one, 1.7 m; round a promenade or a mall (the register's `categorie`) the low one, LOW m,
                with the shrubs standing above it. By rule, from the photographs of one boulevard: not surveyed.
  the fence     along the whole outline, except where a building stands on it. (Surveyed: the outline. By rule: that the
                railing runs all along it.)
  the gates     where OpenStreetMap maps a gate on the outline, and where a mapped path crosses it. A park with neither
                gets, by rule, a gate where a pedestrian crossing comes up to its railing (two crossings that come up to
                the two corners of one end make one gate, in the middle of that end), moved to the nearest break in the
                shrubbery the LiDAR sees behind the railing; with no crossing either, one gate on the side nearest a street.
  the hedge     a strip behind the fence, broken at the gates and where a path runs along the fence. Behind a low railing
                it is the shrubbery itself, measured: where the LiDAR has vegetation between half a metre and two and a
                half above the ground, within SHRUB_DEPTH m of the railing (so a side with no shrubs has none drawn).
  corrections   config/parks.yaml, by OpenStreetMap id: a garden mapped as public that is a house's own is left out
                (`leave`, with the reason), and a garden whose ways in are doors of a hand model gets its gates where
                they really are (`gates`, Lambert-93), in place of the ones found by rule; `railing: low` or `high`
                says which railing stands round one, against the rule.
  the hours     the ones the City posts, where its register of the season's hours has the garden (greens.hours: each day
                of the week, for the months it says); outside that season, and for the other gardens, by rule, the
                City's usual ones: from 8 on weekdays and 9 at the weekend, until an hour that follows the sun through
                the year (CLOSE, by month).
  the check     every garden is set against the City's register, and what the two disagree on is written down (`audit`
                in parks_stats.json, and the report): a garden the register has and the model does not, one the model
                fences that the register does not know, the gardens fenced or opened on the register's word, those
                whose gates were set by rule and want looking at. `python -m pipeline.parks look "<name>"` sets the
                street photographs taken along one garden's railing on a sheet (kept under data/raw, never shipped),
                to find its real gates, which then go into config/parks.yaml.

Writes interim/parks.json (Lambert-93); the export draws the fences, the hedges and the gate piers, closes the fence to
the walker, and hands the gates and the hours to the viewer (out/parks.json), which swings the leaves.

  AREA=<name> uv run python -m pipeline.parks
"""
from __future__ import annotations

import json
import re

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring

from . import greens, grid, heights, issues, lidar, osm
from .common import INTERIM, TO_L93

RESULT, STATS = INTERIM / "parks.json", INTERIM / "parks_stats.json"
BARE = INTERIM / "parks_open.json"     # the gardens that get no railing, and why
FENCED_FROM = 250.0     # m2: a smaller patch of green is a planted corner, not a garden with a gate
EVIDENCE = 0.25         # share of the open outline along which a barrier is mapped, from which the park counts as fenced
ALONG = 2.5             # m: a mapped barrier or gate this near the outline belongs to it
GATE_W = 2.8            # m: the opening of a gate, two leaves
GATES_APART = 6.0       # m: two entrances nearer than this are one gate
GATE_ROOM = 2.0         # m: a gate moved off a corner looks onto this much open ground at least
STRAIGHT, GATE_SLIDE = 0.93, 4.0   # a gate's opening is this share of GATE_W from pier to pier at least; one on a corner slides this far at most
WALL = 0.6              # m: no fence where a building stands this near the outline
HEDGE = (0.35, 1.25)    # m behind the fence: where the hedge begins and ends
LOW = 1.2               # m: the railing round the gardens of a promenade
SHRUBS = (0.3, 2.3)     # m behind a low railing: the shrubbery, deeper and taller than a square's clipped hedge
SHRUB_DEPTH, SHRUB_CELL, SHRUB_PIECE = 6.0, 0.5, 8.0   # m: how far behind a low railing shrubs are looked for, the grid they are read on, the length of one drawn mass
CROSSING, ONE_END = 14.0, 26.0   # m: a pedestrian crossing that ends this near a railing with no gate mapped leads to one; two this near along the railing share it
TRUNK = 2.2             # m: a gate set by rule keeps this far from a tree's trunk
BREAK = (3, 10.0)       # a break in the shrubbery of this many metres at least, within this many metres of a gate set by rule, is where the gate stands
PUBLIC = "promenades ouvertes"   # the register's type of the gardens one walks into: only these are fenced from its outline alone
OPEN = (8 * 60, 9 * 60)                                                  # weekdays, weekends: minutes after midnight
CLOSE = [17 * 60 + 30, 18 * 60, 19 * 60, 20 * 60 + 30, 21 * 60 + 30, 21 * 60 + 30, 21 * 60 + 30, 21 * 60 + 30, 20 * 60 + 30, 19 * 60 + 30, 17 * 60 + 30, 17 * 60]
NAMED = re.compile(r"^(square|jardin|parc)\b", re.I)


def _lines(g):
    return [q for q in getattr(g, "geoms", [g]) if q.geom_type == "LineString" and q.length > 0]


def _low_vegetation(g, veg, dtm):
    """The LiDAR's vegetation returns between 0.5 and 2.5 m above the ground, over a garden: its shrubs (x, y)."""
    x0, y0, x1, y1 = g.buffer(2).bounds
    v = veg[(veg[:, 0] > x0) & (veg[:, 0] < x1) & (veg[:, 1] > y0) & (veg[:, 1] < y1)]
    if not len(v):
        return v[:, :2]
    h = v[:, 2] - lidar.sample_dtm(dtm, v[:, 0], v[:, 1])
    return v[(h > 0.5) & (h < 2.5)][:, :2]


def _shrub_breaks(g, low):
    """Along the outline, metre by metre: whether shrubs stand behind the railing there; and the middles of the breaks."""
    ring, n = g.exterior, int(g.exterior.length) + 1
    pts = shapely.points(low[:, 0], low[:, 1])
    band = shapely.contains(g.buffer(0.5), pts) & ~shapely.contains(g.buffer(-3.5), pts)
    cnt = np.bincount(np.array([ring.project(q) for q in pts[band]], int), minlength=n)[:n]
    has = np.convolve(np.concatenate([cnt[-1:], cnt, cnt[:1]]), np.ones(3), "valid") >= 6
    breaks, i = [], 0
    while i < n:
        j = i
        while j < n and not has[j]:
            j += 1
        if j - i >= BREAK[0]:
            breaks.append((i + j) / 2)
        i = max(j, i + 1)
    return has, breaks


def _shrubbery(g, low) -> list:
    """The masses of shrubs behind a railing, as the LiDAR has them: cells of SHRUB_CELL m that hold low vegetation,
    closed, cleared of specks (a trunk, a bin), rounded, and cut into masses of SHRUB_PIECE m."""
    from scipy import ndimage
    x0, y0, x1, y1 = g.bounds
    nx, ny = int(np.ceil((x1 - x0) / SHRUB_CELL)), int(np.ceil((y1 - y0) / SHRUB_CELL))
    if not len(low) or nx < 2 or ny < 2:
        return []
    H = np.histogram2d(low[:, 0], low[:, 1], bins=[nx, ny], range=[[x0, x0 + nx * SHRUB_CELL], [y0, y0 + ny * SHRUB_CELL]])[0]
    m = ndimage.binary_opening(ndimage.binary_closing(np.pad(H >= 1, 2), iterations=2)[2:-2, 2:-2], structure=np.ones((2, 2)))
    lab, k = ndimage.label(m)
    if not k:
        return []
    big = 1 + np.flatnonzero(ndimage.sum(m, lab, range(1, k + 1)) >= 3.0 / SHRUB_CELL ** 2)
    ij = np.argwhere(np.isin(lab, big))
    cells = shapely.box(x0 + ij[:, 0] * SHRUB_CELL, y0 + ij[:, 1] * SHRUB_CELL, x0 + (ij[:, 0] + 1) * SHRUB_CELL, y0 + (ij[:, 1] + 1) * SHRUB_CELL)
    mass = shapely.union_all(cells).buffer(0.4, quad_segs=2).buffer(-0.3, quad_segs=2)
    mass = mass.intersection(g.buffer(-SHRUBS[0])).intersection(g.exterior.buffer(SHRUB_DEPTH))
    out = []
    for bx in np.arange(x0, x1, SHRUB_PIECE):
        for by in np.arange(y0, y1, SHRUB_PIECE):
            q = mass.intersection(shapely.box(bx, by, bx + SHRUB_PIECE, by + SHRUB_PIECE))
            out += [w for w in getattr(q, "geoms", [q]) if w.geom_type == "Polygon" and w.area > 1.0]
    return out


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
    found = [f for f in found if f[0].geom_type == "Polygon" and f[0].area >= FENCED_FROM]
    # what the City's register says of each: fenced or not, shut at night or not; and the gardens it alone outlines
    said, register, posted, audit = {}, None, {}, None
    if greens.wanted():
        reg = greens.load()
        posted = greens.hours()
        rg = [q.intersection(here) for q in reg.geometry.values]
        tree = shapely.STRtree(rg) if rg else None
        stood_for = set()
        for g, t, i in found:
            over = sorted(((g.intersection(rg[int(k)]).area, int(k)) for k in tree.query(g)), reverse=True) if tree is not None else []
            if over and over[0][0] > 0.5 * g.area:                     # the garden lies in that record's ground
                r = reg.iloc[over[0][1]]
                said[i] = {"fenced": r.fenced, "always": r.always, "name": r["name"], "low": r.category.lower() in ("promenade", "mail"), "id": int(r.id)}
            stood_for |= {k for a, k in over if a > 0.5 * rg[k].area}  # and stands for it, when it covers most of it
        spoken = {w_["id"] for w_ in said.values()}
        alone = []
        for k, r in enumerate(reg.itertuples()):
            if k in stood_for or r.fenced is not True or r.type.lower() != PUBLIC or rg[k].is_empty:
                continue
            q = max(getattr(rg[k], "geoms", [rg[k]]), key=lambda q_: q_.area)
            if q.geom_type == "Polygon" and q.area >= FENCED_FROM:
                i = f"green {r.id}"
                found.append((Polygon(q.exterior).simplify(0.05), {"name": r.name}, i))
                said[i] = {"fenced": True, "always": r.always, "name": r.name, "low": r.category.lower() in ("promenade", "mail"), "id": int(r.id)}
                alone.append(r.name)
        # the check's first half: the public gardens of the register that the map has no garden for
        unmapped = [r.name for k, r in enumerate(reg.itertuples()) if r.type.lower() == PUBLIC and not rg[k].is_empty and rg[k].area >= FENCED_FROM
                    and k not in stood_for and int(r.id) not in spoken and f"green {r.id}" not in said]
        audit = {"register_gardens": int(sum(r.type.lower() == PUBLIC and rg[k].area >= FENCED_FROM for k, r in enumerate(reg.itertuples()))),
                 "not_on_the_map": unmapped}
        register = {"records": len(reg), "gardens_it_speaks_of": len(said) - len(alone), "outlined_by_it_alone": alone}
    found = sorted(found, key=lambda f: -f[0].area)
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
    crossings = list(ways[ways.tags.map(lambda t: t["highway"] in ("footway", "path", "cycleway") and "crossing" in (t.get("footway"), t.get("path"), t.get("cycleway")))].geometry.values)
    cross_tree = shapely.STRtree(crossings) if crossings else None
    trunks_file = INTERIM / "trees.gpkg"
    trunks = list(gpd.read_file(trunks_file).geometry.values) if trunks_file.exists() else []
    trunk_tree = shapely.STRtree(trunks) if trunks else None
    veg_file = INTERIM / "lidar_vegetation.npz"
    veg, dtm = (np.load(veg_file)["veg"], lidar.dtm()) if veg_file.exists() else (None, None)
    street_tree = shapely.STRtree(streets) if streets else None

    import yaml
    from . import area
    f = area.ROOT / "config" / "parks.yaml"
    fixes = (yaml.safe_load(f.read_text()) or {}) if f.exists() else {}
    out, left, pend, bare = [], [], [], []
    for g, t, ident in kept:
        name = t.get("name", "")
        ring = g.exterior
        fix = fixes.get(ident) or {}
        bare.append((ident, name, g, len(left)))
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
        word = said.get(ident) or {}
        hours_from = "open day and night (OpenStreetMap)" if always else "the City's usual hours, by rule"
        if word.get("always") and not always:
            always, hours_from = True, "open day and night (the City's register of green spaces)"
        if t.get("fenced") == "no":
            left.append((name or ident, "open ground: OpenStreetMap says it has no fence"))
            continue
        if word.get("fenced") is False and share < EVIDENCE:
            left.append((name or ident, "open ground: the City's register says no fence stands round it" + (", open day and night" if always else "")))
            continue
        if word.get("fenced") is not True and share < EVIDENCE and (always or not NAMED.match(name)):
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
        low = bool(word.get("low")) if fix.get("railing") not in ("low", "high") else fix["railing"] == "low"
        shrubs = _low_vegetation(g, veg, dtm) if low and veg is not None else None
        if by_rule and cross_tree is not None:               # none mapped: where a pedestrian crossing comes up to the railing
            near = []
            for k in cross_tree.query(ring.buffer(CROSSING)):
                ends = sorted((Point(q) for q in (crossings[int(k)].coords[0], crossings[int(k)].coords[-1])), key=ring.distance)
                if ends[0].distance(ring) <= CROSSING and not g.contains(ends[0]) and ends[1].distance(ring) > ends[0].distance(ring) + 3.0:
                    near.append(ring.project(ends[0]))
            near.sort()
            groups = []
            for s in near:
                if groups and s - groups[-1][-1] <= ONE_END:
                    groups[-1].append(s)
                else:
                    groups.append([s])
            if len(groups) > 1 and groups[0][0] + ring.length - groups[-1][-1] <= ONE_END:
                groups[0] = [s - ring.length for s in groups.pop()] + groups[0]
            gates = [float(np.mean(q)) % ring.length for q in groups]
            if gates and shrubs is not None and len(shrubs):  # and, near it, where the shrubbery behind the railing breaks
                has, breaks = _shrub_breaks(g, shrubs)
                away = lambda a, c: min(abs(a - c), ring.length - abs(a - c))
                for i, s in enumerate(gates):
                    if has[int(s) % len(has)] and breaks:
                        to = min(breaks, key=lambda q: away(q, s))
                        if away(to, s) <= BREAK[1]:
                            gates[i] = to
            if trunk_tree is not None:                       # not where a tree stands in the gateway: a few steps along
                def treed(s):
                    q = ring.interpolate(s % ring.length)
                    return any(trunks[int(k)].distance(q) < TRUNK for k in trunk_tree.query(q.buffer(TRUNK)))
                gates = [next((s + d for d in (0.0, 1.5, -1.5, 3.0, -3.0, 4.5, -4.5) if not treed(s + d)), s) % ring.length for s in gates]
            gates = sorted(s for s in gates if any(ln.distance(ring.interpolate(s)) < 0.3 for ln in free))
        def chord(s):
            a, c = ring.interpolate((s - GATE_W / 2) % ring.length), ring.interpolate((s + GATE_W / 2) % ring.length)
            return a, c, np.array([c.x - a.x, c.y - a.y])
        if not gates and street_tree is not None:            # and no crossing either: one, on the side nearest a street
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
        given = posted.get(word.get("id")) if not always else None
        if given:
            hours_from = f"the hours the City posts for {given['from']} to {given['to']}; outside them the City's usual hours, by rule"
        pend.append((name, ident, g, free, cut, walked, built, rows, by_rule, share, always, hours_from, word, low, shrubs, given))
    # a gate is an opening in every fence that runs there: two gardens side by side share the line between them
    gaps = shapely.union_all([q[4] for q in pend]) if pend else Polygon()
    for name, ident, g, free, cut, walked, built, rows, by_rule, share, always, hours_from, word, low, shrubs, given in pend:
        ring = g.exterior
        fence = [q for ln in free for q in _lines(ln.difference(gaps)) if q.length > 0.4]
        # the hedge: behind the fence, not across a gate, not on a path
        deep = SHRUBS if low else HEDGE
        strip = g.buffer(-deep[0]).difference(g.buffer(-deep[1]))
        hedge, measured = [], shrubs is not None and len(shrubs) > 0
        if measured:                                         # the shrubbery as the LiDAR has it
            clear = shapely.union_all([gaps.buffer(1.2), walked, built])
            for q in _shrubbery(g, shrubs):
                h = q.difference(clear)
                hedge += [w for w in getattr(h, "geoms", [h]) if w.geom_type == "Polygon" and w.area > 1.0]
        for ln in ([] if measured else fence):
            h = ln.buffer(deep[1] + 0.1, cap_style="flat").intersection(strip).difference(shapely.union_all([gaps.buffer(1.2), walked, built]))
            hedge += [q for q in getattr(h, "geoms", [h]) if q.geom_type == "Polygon" and q.area > 1.0]
        out.append({"name": name, "osm": ident, "area_m2": round(g.area), "ring": [[round(x, 2), round(y, 2)] for x, y in ring.coords],
                    "fence": [[[round(x, 2), round(y, 2)] for x, y in ln.coords] for ln in fence],
                    "hedge": [[[round(x, 2), round(y, 2)] for x, y in q.exterior.coords] for q in hedge],
                    "gates": rows, "gate_by_rule": by_rule, "mapped_share": round(share, 2), "always": always, "low": low, "shrubs": "measured" if measured else "by rule",
                    "fenced_by": "the City's register" if word.get("fenced") else "OpenStreetMap's mapped fence" if share >= EVIDENCE else "its name, by rule",
                    "open": list(OPEN), "close": CLOSE, "hours_from": hours_from, **({"posted": given} if given else {}),
                    "in_register": bool(word)})
    text = json.dumps(out)
    if not RESULT.exists() or RESULT.read_text() != text:    # the export is made again only when something changed
        RESULT.write_text(text)
    # the gardens that get no railing (open ground, walled in, left out by hand), with their outlines: nothing is drawn from
    # them, they are for the elements' records (make/records.py)
    drawn_ = {p["osm"] for p in out}
    ends = [*(k for *_, k in bare[1:]), len(left)]
    text = json.dumps([{"osm": i_, "name": n_, "area_m2": round(g_.area), "ring": [[round(x, 2), round(y, 2)] for x, y in g_.exterior.coords], "why": left[k][1]}
                       for (i_, n_, g_, k), e_ in zip(bare, ends) if e_ > k and i_ not in drawn_])
    if not BARE.exists() or BARE.read_text() != text:
        BARE.write_text(text)
    stats = {"parks": len(out), "fence_m": round(sum(LineString(f).length for p in out for f in p["fence"])), "gates": sum(len(p["gates"]) for p in out),
             "gate_by_rule": [p["name"] or p["osm"] for p in out if p["gate_by_rule"]], "hedge_m2": round(sum(Polygon(h).area for p in out for h in p["hedge"])),
             "always": [p["name"] or p["osm"] for p in out if p["always"]], "no_gate": [p["name"] or p["osm"] for p in out if not p["gates"]],
             "left_open": [{"name": n, "why": w_} for n, w_ in left], "names": [p["name"] or p["osm"] for p in out],
             "audit": audit and {**audit, "not_in_the_register": [p["name"] or p["osm"] for p in out if not p["in_register"]],
                                 "fenced_on_its_word": [p["name"] or p["osm"] for p in out if p["fenced_by"] == "the City's register" and p["mapped_share"] < EVIDENCE],
                                 "left_open_on_its_word": [n for n, w_ in left if "register says" in w_],
                                 "hours_posted": sum("posted" in p for p in out), "hours_by_rule": sum("posted" not in p and not p["always"] for p in out),
                                 "gates_to_look_at": [p["name"] or p["osm"] for p in out if p["gate_by_rule"]]},
             "register": register and {**register, "outlined_by_it_alone": [p["name"] for p in out if p["osm"].startswith("green ")], "fenced_by_its_word": sum(p["fenced_by"] == "the City's register" for p in out),
                                       "low_railings": sum(p["low"] for p in out)}}
    text = json.dumps(stats)
    if not STATS.exists() or STATS.read_text() != text:      # written only when it changed: the export is made again after it
        STATS.write_text(text)
    issues.clear("parks")
    if stats["gate_by_rule"]:
        issues.found("park_gate_by_rule", f"{len(stats['gate_by_rule'])} park(s) have no gate or path mapped on their outline: " + ", ".join(stats["gate_by_rule"][:6]),
                     fixed="gates set by rule: where a pedestrian crossing comes up to the railing, or on the side nearest a street. They are likely "
                           "places, not surveyed ones: `python -m pipeline.parks look \"<name>\"` shows the street photographs along the railing, and the "
                           "real gates go into config/parks.yaml", n=len(stats["gate_by_rule"]), step="parks")
    if audit and audit["not_on_the_map"]:
        issues.found("register_garden_not_mapped", f"{len(audit['not_on_the_map'])} public garden(s) of the City's register have no garden on the map and no fence by the "
                     "register: open ground, drawn as the street plan and the aerial photograph have it: " + ", ".join(audit["not_on_the_map"][:8]),
                     n=len(audit["not_on_the_map"]), step="parks")
    if stats["audit"] and stats["audit"]["fenced_on_its_word"]:
        a_ = stats["audit"]["fenced_on_its_word"]
        issues.found("park_fenced_by_register", f"{len(a_)} garden(s) OpenStreetMap maps with no fence, or only as planted beds, are fenced by the City's register: " + ", ".join(a_[:8]),
                     fixed="railed in, along the register's outline where the map has none", n=len(a_), step="parks")
    for n in stats["no_gate"]:
        issues.found("park_no_gate", f"{n} is fenced with no gate: its gate fell on a corner of the outline", todo="look at it in the viewer; a gate mapped in OpenStreetMap would open it", step="parks")
    return out


def look(which: str) -> None:
    """The street photographs taken along one garden's railing, on a sheet: at each gate set by rule, and every 40 m
    of fence, the view from the nearest photograph towards the railing. Reference only: the sheet is kept under
    data/raw and never shipped. Prints where each view looks, in Lambert-93, for config/parks.yaml."""
    import glob
    from PIL import Image, ImageDraw
    from . import fronts
    from .common import RAW, RAW_AREA
    p = next((q for q in load() if which.lower() in (q["name"] or q["osm"]).lower() or which == q["osm"]), None)
    if p is None:
        raise SystemExit(f"no garden called {which!r}; `python -m pipeline.parks` lists them")
    ph = {}
    for f in glob.glob(str(RAW / "areas" / "*" / "fronts" / "choice.json")):
        ph.update(json.loads(open(f).read()).get("photos") or {})
    D = fronts.photo_dir()
    ring = Polygon(p["ring"]).exterior
    spots = [("gate", (np.array(g["a"]) + np.array(g["b"])) / 2) for g in p["gates"]]
    spots += [("fence", np.array(ring.interpolate(s).coords[0])) for s in np.arange(20.0, ring.length, 40.0)]
    tiles, used = [], set()
    for what, at in spots:
        near = sorted((float(np.hypot(v["x"] - at[0], v["y"] - at[1])), k) for k, v in ph.items() if abs(v["x"] - at[0]) < 25 and abs(v["y"] - at[1]) < 25)
        near = [(d, k) for d, k in near if 3.0 < d < 25.0 and k not in used and (D / f"{k}.jpg").exists()]
        if not near:
            print(f"{what:5s} at {at[0]:.1f}, {at[1]:.1f}: no photograph within 25 m")
            continue
        d, k = near[0]
        used.add(k)
        v = ph[k]
        im = np.asarray(Image.open(D / f"{k}.jpg").convert("RGB"))
        H, W = im.shape[:2]
        bearing = np.degrees(np.arctan2(at[0] - v["x"], at[1] - v["y"])) % 360
        c = int((0.5 + ((bearing - v["azimuth"]) % 360) / 360) % 1 * W)
        half = int(W * 70 / 360)
        crop = Image.fromarray(im[int(H * 0.30):int(H * 0.72)][:, np.arange(c - half, c + half) % W]).resize((900, 480))
        ImageDraw.Draw(crop).text((8, 6), f"{what} at {at[0]:.1f}, {at[1]:.1f}   {d:.0f} m away   {v.get('when', '')}", fill="white", stroke_width=2, stroke_fill="black")
        tiles.append(crop)
        print(f"{what:5s} at {at[0]:.1f}, {at[1]:.1f}: photograph {k} ({v.get('when', '')}), {d:.0f} m away, looking {bearing:.0f} degrees")
    if not tiles:
        return
    cols = 2
    sheet = Image.new("RGB", (cols * 900, -(-len(tiles) // cols) * 480), "white")
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * 900, (i // cols) * 480))
    out = RAW_AREA / "parks" / "look" / (re.sub(r"[^a-z0-9]+", "_", (p["name"] or p["osm"]).lower()).strip("_") + ".jpg")
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=82)
    print("the sheet:", out)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "look":
        look(" ".join(sys.argv[2:]))
        raise SystemExit
    for p in run():
        print(f"{(p['name'] or p['osm'])[:44]:44s} {p['area_m2']:6d} m2  fence {sum(LineString(f).length for f in p['fence']):5.0f} m  {len(p['gates'])} gate(s){' (by rule)' if p['gate_by_rule'] else ''}  mapped {p['mapped_share']:.0%}{'  open day and night' if p['always'] else ''}")
    s = json.loads(STATS.read_text())
    print(len(s["left_open"]), "left open:", "; ".join(f"{x['name']} ({x['why']})" for x in s["left_open"][:12]))
