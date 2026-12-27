"""Bridges, and the rule that goes with them: every bridge gets a hand model.

A bridge cannot be read off the data the way a house can. The ground model has no deck (LiDAR's ground
class stops at the abutments), the footprints have no arch, and every bridge is its own design: an iron
footbridge with stairs, a swing bridge, a stone arch. So the pipeline does not generate one. It finds
the bridges of the area, gives each the least that keeps the walk whole, and names those that still want
a model made by hand.

Found in OpenStreetMap (the `base` bundle carries them): the outlines mapped as `man_made=bridge`, and
the roads and paths tagged `bridge` that no such outline covers, widened to a deck. A bridge takes its
name from its outline, else from the path that crosses it.

A bridge the rule leaves out is a plain deck: the ground at the level of the banks, walkable and
bare. The railings the City's street plan draws there follow the stairs and the arch the deck does not
have, and the barriers of a swing bridge stand across its road: the export takes both off, or the deck
could not be crossed. Open water is cut away under the deck, and open water is otherwise closed to the
walker (export.py), so a bridge is the only way across.

The rule, and it is a hard one: every bridge has a hand model, a file in config/landmarks/ that names it
with `bridge: <name>` (or `bridge: <OpenStreetMap way id>`). A bridge mapped in several pieces (a carriageway
each way and a pavement each side) is one bridge: the file names one piece and lists the others under
`with: [<way id>, ...]`. The step fails while a bridge the rule holds for has no file, and the run stops
there: nothing is exported with a bare deck in it. Whoever runs the pipeline writes the model then, starting
from the survey:

    AREA=<name> uv run python -m pipeline.bridges                      # the bridges, and what each stands as
    AREA=<name> uv run python -m pipeline.bridges draft <name or id> [<way id> ...]

`draft` measures the bridge in the LiDAR returns (where the deck starts and ends, its line of heights, its
width, what stands along each edge and how high, how far down the ground under it is) and writes a hand file
with `draft: true` in it. A draft counts as a model, so the build goes on, and it is reported as an open
fault until someone has looked at the bridge in the viewer, corrected the file and taken `draft: true` out.
What cannot be seen from above (piers, arches, the underside) a draft sets by rule and says so in its
comments.

The rule holds for a bridge that has an outline of its own or crosses open water or open railway. It does
not hold, and the step says which case applies, for: a stretch of street only tagged `bridge` (over a
covered canal, over the métro), left as the street it looks like; a bridge OpenStreetMap marks private
(`access=private` or `no`: a station's service deck), and one wholly beyond the area's outline, in the
strip that is built as a backdrop: both stay plain decks; a covered walk between two buildings
(`indoor=yes`), which is part of those buildings and is not a bridge here at all; and a bridge named with a
reason under `leave:` in config/bridges.yaml (`leave: {<way id>: <why>}`), for the rare case no rule covers.

Output: <interim>/bridges.json, [{id, name, structure, outline, over, over_water, length_m, width_m,
hand_file, part_of, draft, left, private, inside, ring}] (Lambert-93; `over` is water, railway or empty; `left`
is why the rule leaves it out, or empty), and bridges_stats.json.
"""
from __future__ import annotations

import json

import numpy as np
import shapely
from shapely.geometry import Polygon

from . import grid, groundcover, issues, osm
from .common import CONFIG, INTERIM, ROOT, load_origin

OUT = INTERIM / "bridges.json"
STATS = INTERIM / "bridges_stats.json"
HAND = ROOT / "config" / "landmarks"
HALF = {"footway": 1.5, "path": 1.5, "pedestrian": 2.5, "cycleway": 1.5, "steps": 1.5}   # m, half the deck of a bridge mapped as a line
HALF_ROAD = 4.0
COVERED = 0.5     # share of a bridge line inside an outline for the outline to stand for it
LEAVE = CONFIG / "bridges.yaml"
BEYOND = 0.05     # a bridge with less than this share of itself inside the outline is beyond it


def _hand() -> dict:
    """{name or id a hand file gives as `bridge` or under `with`: (the file's name, the bridge it is part of or
    None, whether the file is still a draft)}"""
    import yaml
    out = {}
    for f in sorted(HAND.glob("*.yaml")) if HAND.exists() else []:
        d = yaml.safe_load(f.read_text()) or {}
        if d.get("bridge") is not None:
            out[str(d["bridge"])] = (f.name, None, bool(d.get("draft")))
            for other in d.get("with") or []:
                out[str(other)] = (f.name, str(d["bridge"]), bool(d.get("draft")))
    return out


def _leave() -> dict:
    """{way id: why} of config/bridges.yaml: the bridges left without a model for a reason no rule covers."""
    import yaml
    d = (yaml.safe_load(LEAVE.read_text()) or {}) if LEAVE.exists() else {}
    return {str(k): str(v) for k, v in (d.get("leave") or {}).items()}


def water():
    """Open water of the area, as the ground cover step has it."""
    gc = groundcover.load()
    w = gc[gc.cover == "water"]
    return shapely.union_all(list(w.geometry.values)) if len(w) else Polygon()


def load() -> list[dict]:
    """The area's bridges. Where they are is found once; which of them have a hand file, and which the rule
    leaves out, is looked up every time, so that a file written since counts at once."""
    fresh = not OUT.exists() or any("inside" not in b for b in json.loads(OUT.read_text()))
    out = _find() if fresh else json.loads(OUT.read_text())
    hand, leave = _hand(), _leave()
    was = [(b.get("hand_file"), b.get("part_of"), b.get("draft"), b.get("left")) for b in out]
    for b in out:
        f = hand.get(str(b["id"])) or hand.get(b["name"]) or (None, None, False)
        b["hand_file"], b["part_of"], b["draft"] = f
        b["left"] = ("" if b["hand_file"] else
                     leave.get(str(b["id"])) or
                     ("" if b["outline"] or b["over"] else "a stretch of street only tagged as a bridge") or
                     ("private in OpenStreetMap" if b["private"] else "") or
                     ("beyond the outline, in the backdrop" if b["inside"] < BEYOND else ""))
    if fresh or not STATS.exists() or was != [(b["hand_file"], b["part_of"], b["draft"], b["left"]) for b in out]:
        _write(out)
    return out


def step() -> list[dict]:
    """The pipeline's step: the bridges, and the rule. It fails while a bridge wants a model."""
    out = load()
    want = [b for b in out if not b["hand_file"] and not b["left"]]
    if want:
        raise RuntimeError("the bridge rule: " + "; ".join(f"{b['name']} (way {b['id']}, {b['length_m']:.0f} m)" for b in want) + " has no hand model. "
                           "Draft each from the survey with `AREA=<area> uv run python -m pipeline.bridges draft <way id>`, then run again (docs/PIPELINE.md, bridges)")
    return out


def _find() -> list[dict]:
    area = grid.build_area()
    yes = lambda v: v not in (None, "no")
    outlines = osm.ways(lambda t: t.get("man_made") == "bridge")
    outlines = outlines[outlines.closed & outlines.intersects(area)]
    lines = osm.ways(lambda t: yes(t.get("bridge")) and "highway" in t and t.get("indoor") != "yes")   # a covered walk between buildings is theirs
    lines = lines[~lines.closed & lines.intersects(area)]
    found = [{"id": int(r.osm_id), "tags": r.tags, "geometry": Polygon(r.geometry.coords).buffer(0), "names": [], "outline": True} for r in outlines.itertuples()]
    for r in lines.itertuples():
        inside = [b for b in found if r.geometry.intersection(b["geometry"]).length >= COVERED * r.geometry.length]
        if inside:
            if r.tags.get("name"):
                max(inside, key=lambda b: r.geometry.intersection(b["geometry"]).length)["names"].append((r.geometry.length, r.tags["name"]))
        elif r.tags.get("highway") != "steps":           # steps alone are the way up to a bridge, not one
            half = HALF.get(r.tags.get("highway"), HALF_ROAD)
            found.append({"id": int(r.osm_id), "tags": r.tags, "geometry": r.geometry.buffer(half, cap_style="flat"), "names": [], "outline": False})
    rails = osm.ways(lambda t: t.get("railway") in ("rail", "light_rail", "tram") and not yes(t.get("tunnel")) and not yes(t.get("bridge"))
                     and not str(t.get("layer", "0")).startswith("-"))
    rails = shapely.union_all(list(rails[rails.intersects(area)].geometry.values)) if len(rails) else Polygon()
    wet, out = water(), []
    from . import test_area
    inner = test_area.polygon()
    for b in sorted(found, key=lambda b: b["id"]):
        g = b["geometry"]
        if g.is_empty or g.geom_type != "Polygon":
            continue
        t = b["tags"]
        name = t.get("name") or (max(b["names"])[1] if b["names"] else f"Bridge (OpenStreetMap way {b['id']})")
        c = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
        sides = sorted([float(np.hypot(*(c[1] - c[0]))), float(np.hypot(*(c[2] - c[1])))])
        out.append({"id": b["id"], "name": name,
                    "structure": t.get("bridge:movable") or t.get("bridge:structure") or ("movable" if t.get("bridge") == "movable" else ""),
                    "outline": b["outline"],
                    "over": "water" if not wet.is_empty and g.intersects(wet) else "railway" if not rails.is_empty and g.intersects(rails) else "",
                    "over_water": bool(not wet.is_empty and g.intersects(wet)),
                    "length_m": round(sides[1], 1), "width_m": round(sides[0], 1),
                    "private": t.get("access") in ("private", "no"), "inside": round(float(g.intersection(inner).area / max(g.area, 1e-6)), 2),
                    "ring": [[round(x, 2), round(y, 2)] for x, y in g.exterior.coords[:-1]]})
    return out


def _write(out: list[dict]) -> None:
    OUT.write_text(json.dumps(out, ensure_ascii=False))
    ox, oy = load_origin()
    want = wanted(out)
    STATS.write_text(json.dumps({
        "bridges": [{**{k: v for k, v in b.items() if k != "ring"},
                     "x": round(Polygon(b["ring"]).centroid.x - ox, 1), "y": round(Polygon(b["ring"]).centroid.y - oy, 1)} for b in out],
        "hand_model_wanted": want}, indent=1, ensure_ascii=False))
    issues.clear("bridges")
    for b in out:
        c = Polygon(b["ring"]).centroid
        if not b["hand_file"] and not b["left"]:
            issues.found("bridge_wants_model", f"{b['name']} ({b['structure'] or 'bridge'}, {b['length_m']:.0f} m) has no hand model: the bridge rule is broken", where=(c.x, c.y),
                         todo=f"draft it from the survey: `python -m pipeline.bridges draft {b['id']}`, then correct the file (docs/PIPELINE.md, bridges)", step="bridges")
        elif b["draft"] and not b["part_of"]:
            issues.found("bridge_model_is_a_draft", f"{b['name']}: its model ({b['hand_file']}) is still the draft made from the survey", where=(c.x, c.y),
                         todo="look at the bridge in the viewer, correct the file and take `draft: true` out of it", step="bridges")
        elif b["left"] and (b["outline"] or b["over"]):
            issues.found("bridge_left_out", f"{b['name']} ({b['length_m']:.0f} m) is left a plain deck: {b['left']}", where=(c.x, c.y), step="bridges")
    if want:
        print(f"bridges: {len(want)} of {len(out)} have no hand model: {', '.join(want)}. The rule is a hand file for each in "
              f"config/landmarks/ with `bridge: <name or way id>`; `python -m pipeline.bridges draft <way id>` writes a first one from the survey.", flush=True)


def frame(b: dict, start: str = "west"):
    """(origin, unit vector along, length) of a bridge's own frame: from the middle of its western end
    (`start: east` for the other) along its long axis. A hand file measures from here (landmarks.py)."""
    c = np.asarray(Polygon(b["ring"]).minimum_rotated_rectangle.exterior.coords)
    ends = [(c[0] + c[1]) / 2, (c[2] + c[3]) / 2] if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])) else [(c[1] + c[2]) / 2, (c[3] + c[0]) / 2]
    ends.sort(key=lambda p: (p[0], p[1]))
    if start == "east":
        ends.reverse()
    d = ends[1] - ends[0]
    L = float(np.hypot(*d))
    return ends[0], d / L, L


def wanted(out: list[dict] | None = None) -> list[str]:
    """The bridges the rule gives a hand model that have none yet."""
    return [b["name"] for b in (load() if out is None else out) if not b.get("hand_file") and not b.get("left")]


def decks():
    """The decks of the bridges the rule holds for, as one shape (Lambert-93). A stretch of street only tagged
    as a bridge is not among them: the export draws it as the street it is."""
    return shapely.union_all([Polygon(b["ring"]) for b in load() if b["outline"] or b["over"]] or [Polygon()])


# ---- a first model from the survey -----------------------------------------------------------------------------
VEGETATION = (3, 4, 5)
DECK = 17            # the survey's class for a bridge deck
SPAN_SHARE = 0.3     # a stretch of the bridge's line is span where this share of its returns are classed as deck
APPROACH, MEETS = 40.0, 0.2   # m: how far out an approach is followed, and how near the drawn ground counts as meeting it
TALL = 3.0           # m: what stands this high along an edge, on most of the span, is a girder one walks beside
PIER_EVERY = {"arch": 22.0, "": 28.0}   # m between piers, by rule: nothing under a deck is seen from above (80 m under a deck hung between two girders)


def _slug(name: str) -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def measure(b: dict, also: list[dict] = ()) -> dict:
    """What the LiDAR returns show of a bridge, in its own frame (a along from the western end, c to the left):
    the span, the deck's line of heights and its width, what stands along each edge, what stands over the deck,
    and the ground under it. Heights above `ground`, the bank before the western end."""
    from . import landmarks, lidar
    o, e, L = frame(b)
    n = np.array([-e[1], e[0]])
    whole = shapely.union_all([Polygon(x["ring"]) for x in [b, *also]])
    rc = (np.asarray(whole.convex_hull.exterior.coords) - o)
    ra, rcc = rc @ e, rc @ n
    a_lo, a_hi, c_lo, c_hi = float(ra.min()), float(ra.max()), float(rcc.min()), float(rcc.max())
    x0, y0, x1, y1 = whole.buffer(30).bounds
    q = landmarks._returns(x0, y0, x1, y1)
    q = q[~np.isin(q[:, 3], VEGETATION + (65, 66))]
    d = q[:, :2] - o
    a, c, z, k = d @ e, d @ n, q[:, 2], q[:, 3].astype(int)
    on = (c > c_lo + 0.5) & (c < c_hi - 0.5)
    bank = on & (k == 2) & (a > a_lo - 10) & (a < a_lo - 1)
    ground = float(np.median(z[bank])) if bank.sum() > 20 else float(lidar.sample_dtm(lidar.dtm(), [o[0] - e[0] * 2], [o[1] - e[1] * 2])[0])
    z = z - ground
    # the span: where the returns on the bridge's line are classed as deck
    step = 2.0
    bins = np.arange(a_lo - 12, a_hi + 12, step)
    share = np.array([(lambda m: (k[m] == DECK).mean() if m.sum() > 20 else 0.0)(on & (a >= s_) & (a < s_ + step) & (np.abs(z) < 4)) for s_ in bins])
    span = np.nonzero(share >= SPAN_SHARE)[0]
    s0, s1 = (float(bins[span[0]]), float(bins[span[-1]] + step)) if len(span) else (a_lo, a_hi)
    deck = (k == DECK) & (a > s0) & (a < s1) & (c > c_lo - 3) & (c < c_hi + 3) if len(span) else on & (k == 2)
    w0, w1 = (float(v) for v in np.percentile(c[deck], [0.5, 99.5])) if deck.sum() > 50 else (c_lo, c_hi)
    # the deck's line of heights: its own returns on the span, the ground's before and after
    inside = (c > w0 + 0.8) & (c < w1 - 0.8)
    knots = []
    for s_ in [s0 - 8, s0 - 3, *np.linspace(s0, s1, max(3, int(round((s1 - s0) / 12)) + 1)), s1 + 3, s1 + 8]:
        m = inside & (np.abs(a - s_) < 1.5) & np.isin(k, (DECK, 2) if s0 <= s_ <= s1 else (2, DECK)) & (np.abs(z) < 6)
        m17 = m & (k == DECK)
        m = m17 if m17.sum() > 15 and s0 <= s_ <= s1 else m
        if m.sum() > 15:
            zz = z[m]
            knots.append([round(float(s_), 1), round(float(np.median(zz[zz > np.percentile(zz, 60) - 0.6])), 2)])   # the upper level where two are seen
    # the approaches: the drawn ground is smooth (lidar.py) and sags towards a cutting or a quay wall, where the
    # street itself stays level up to the bridge. The street's own level is followed outwards from each end until
    # the drawn ground meets it, so that the deck arrives on ground the walker stands on.
    dtm, mid = lidar.dtm(), (w0 + w1) / 2
    drawn = lambda s_, c_=None: float(lidar.sample_dtm(dtm, [o[0] + e[0] * s_ + n[0] * (mid if c_ is None else c_)], [o[1] + e[1] * s_ + n[1] * (mid if c_ is None else c_)])[0]) - ground
    knots = [p for p in knots if s0 - 3.5 <= p[0] <= s1 + 3.5]
    approach = {}
    for end, sign in ((s0 - 3, -1), (s1 + 3, 1)):
        got, met = [], False
        for r in np.arange(0, APPROACH + 0.1, 4.0):
            s_ = end + sign * r
            m = inside & (np.abs(a - s_) < 2.0) & (k == 2) & (np.abs(z - (got[-1][1] if got else 0.0)) < 2.5 + 6 * (not got))
            if m.sum() < 15:
                break
            t, g = float(np.median(z[m])), drawn(s_)
            if abs(t - g) < MEETS and max(abs(t - drawn(s_, c_)) for c_ in (w0 + 1.0, w1 - 1.0)) < 2 * MEETS:      # across the whole width, not on the axis alone
                got.append([round(float(s_), 1), round(g, 2)])
                met = True
                break
            got.append([round(float(s_), 1), round(t, 2)])
        approach["west" if sign < 0 else "east"] = {"to": got[-1][0] if got else round(float(end), 1), "meets": met, "off": round(float(got[-1][1] - drawn(got[-1][0])), 2) if got else None}
        knots = sorted([p for p in knots if abs(p[0] - end) > 0.5 or not got] + got)
    line = lambda s_: np.interp(s_, [p[0] for p in knots], [p[1] for p in knots])
    above = z - line(a)
    on_span = (a > s0 + 1) & (a < s1 - 1)
    # what stands along each edge
    edges = []
    for w, sign in ((w1, 1), (w0, -1)):
        m = on_span & (np.abs(c - w) < 1.6) & (above > 0.3) & (above < 15)
        tops = [np.percentile(above[m & (a >= s_) & (a < s_ + 4)], 97) for s_ in np.arange(s0 + 1, s1 - 1, 4) if (m & (a >= s_) & (a < s_ + 4)).sum() > 8]
        segs = max(1, len(np.arange(s0 + 1, s1 - 1, 4)))
        tall = [t for t in tops if t > TALL]
        if len(tall) >= 0.6 * segs:
            edges.append({"side": sign, "kind": "girder", "height": round(float(np.median(tall)), 1), "c": round(float(np.median(c[m & (above > TALL)])), 1)})
        elif len(tops) >= 0.5 * segs and np.median(tops) >= 0.6:
            edges.append({"side": sign, "kind": "parapet", "height": round(float(min(np.median(tops), 1.6)), 2), "c": round(float(w), 1), "seen_on": round(len(tops) / segs, 2)})
        else:
            edges.append({"side": sign, "kind": "none seen", "height": 0.0, "c": round(float(w), 1)})
    girders = [g["c"] for g in edges if g["kind"] == "girder"]
    # what stands over the deck between the edges: a viaduct, a gantry
    m = on_span & (c > w0 + 2) & (c < w1 - 2) & (above > 4) & (above < 30) & (np.min([np.abs(c - g) for g in girders], axis=0) > 2 if girders else True)
    over = None
    if m.sum() > 200:
        over = {"c": [round(float(v), 1) for v in np.percentile(c[m], [2, 98])], "z": [round(float(v), 1) for v in np.percentile(above[m], [5, 50, 98])],
                "a": [round(float(v), 1) for v in np.percentile(a[m], [1, 99])], "returns": int(m.sum())}
    # the ground under: beside the deck, on the span
    m = (k == 2) & (a > s0 + 3) & (a < s1 - 3) & (((c > w1 + 2) & (c < w1 + 14)) | ((c < w0 - 2) & (c > w0 - 14)))
    under = round(float(np.median(z[m])), 1) if m.sum() > 30 else None
    return {"ground": round(ground, 2), "length": round(L, 1), "span": [round(s0, 1), round(s1, 1)], "width": [round(w0, 1), round(w1, 1)], "line": knots,
            "edges": edges, "over": over, "under": under, "approach": approach, "axis_deg": round(float(np.degrees(np.arctan2(e[1], e[0]))), 1)}


def draft(key: str, also: list[str] = (), force: bool = False):
    """Write config/landmarks/<name>.yaml for a bridge from what the survey shows (see `measure`), marked
    `draft: true`. Measured: span, heights, width, what stands along the edges. By rule: pavements, the
    thickness of everything, and all that is under the deck."""
    found = load()
    pick = lambda v: next((x for x in found if str(v) == str(x["id"])), None) or next((x for x in found if str(v) == x["name"]), None)
    b, others = pick(key), [pick(v) for v in also]
    if b is None or None in others:
        raise SystemExit(f"no bridge {key!r} (or one of {list(also)}) in this area: `python -m pipeline.bridges` lists them")
    m = measure(b, others)
    named = not b["name"].startswith("Bridge (OpenStreetMap")
    f = HAND / f"{_slug(b['name']) if named and sum(x['name'] == b['name'] for x in found) == 1 else _slug(b['name'].split(' (')[0]) + '_' + str(b['id'])}.yaml"
    if f.exists() and not force:
        raise SystemExit(f"{f} exists: edit it, or pass --force to draft it again")
    (s0, s1), (w0, w1), line, under = m["span"], m["width"], m["line"], m["under"]
    z = lambda s_: float(np.interp(s_, [p[0] for p in line], [p[1] for p in line]))
    girders = sum(g["kind"] == "girder" for g in m["edges"]) == 2      # carried by a girder each side: no arches under it, whatever the map says
    arch = b["structure"] == "arch" and not girders
    on = line
    fmt = lambda pts: "[" + ", ".join(f"[{a_:.1f}, {z_:.2f}]" for a_, z_ in pts) + "]"
    along, pave = fmt(on), float(np.clip((w1 - w0) * 0.15, 1.2, 4.0))
    inner = [g["c"] for g in m["edges"] if g["kind"] == "girder"]
    lo, hi = (min(inner) + 0.6 if any(c_ < 0 for c_ in inner) and len(inner) == 2 else w0 + 0.35), (max(inner) - 0.6 if len(inner) == 2 else w1 - 0.35)
    low = min(p[1] for p in on)
    out = [f"# {b['name']}: a draft made from the survey by `python -m pipeline.bridges draft`. Look at the bridge in the viewer, correct what",
           "# is wrong, say here what the bridge is, and take `draft: true` out.",
           "#",
           f"# Measured in the LiDAR returns: the span (a = {s0:.1f} to {s1:.1f} m), the deck's line of heights, its width (c = {w0:.1f} to {w1:.1f}),",
           "# and along each edge: " + "; ".join(f"{'left' if g['side'] > 0 else 'right'}: {g['kind']}" + (f" {g['height']} m high at c = {g['c']}" if g["height"] else "") for g in m["edges"]) + ".",
           *([f"# Something stands over the deck and is NOT drawn: {m['over']['returns']} returns {m['over']['z'][0]} to {m['over']['z'][2]} m above it, c = {m['over']['c'][0]} to {m['over']['c'][1]},",
              f"# a = {m['over']['a'][0]} to {m['over']['a'][1]} (a viaduct, a gantry, wires)."] if m["over"] else []),
           f"# The ground beside the span lies {abs(under):.1f} m below the bank." if under is not None else "# No ground was seen beside the span (water, or the deck is level with its banks).",
           "# Approaches: " + "; ".join(f"{k_}: the street's level is followed to a = {v['to']}" + (", where the drawn ground meets it" if v["meets"] else f", and the drawn ground is still {v['off']} m off there: LOOK AT THIS END") for k_, v in m["approach"].items()) + ".",
           "# By rule, not measured: the pavements, how thick the deck and its edges are, and everything under the deck"
           + (" (piers every %.0f m" % (80.0 if girders else PIER_EVERY["arch" if arch else ""]) + (", round arches between them" if arch else ", a girder under each edge") + ")." if under is not None and under < -2.5 else " (a girder under each edge)."),
           "#",
           "# Frame: a = along the bridge from its western end, c = to the left of someone crossing eastwards;",
           "# heights above `ground`, the bank at the western end.",
           f"bridge: {b['id'] if not named or sum(x['name'] == b['name'] for x in found) > 1 else b['name']}",
           *([f"with: [{', '.join(str(x['id']) for x in others)}]"] if others else []),
           "draft: true",
           f"ground: {m['ground']}",
           f"stone: {'white' if arch else 'grey'}",
           "walk:",
           f"  - {{along: {along}, c: [{lo:.1f}, {hi:.1f}]}}",
           "parts:",
           f"  - ribbon: {{along: {fmt([p for p in on if s0 - 3.5 <= p[0] <= s1 + 3.5])}, c: [{w0:.1f}, {w1:.1f}], dz: [-0.7, -0.02]}}                    # the deck",
           *[f"  - ribbon: {{along: {fmt(ap)}, c: [{w0:.1f}, {w1:.1f}], dz: [-4.0, -0.02]}}                    # an approach: the street kept level where the drawn ground sags"
             for ap in ([p for p in on if p[0] <= s0 - 2.9], [p for p in on if p[0] >= s1 + 2.9]) if len(ap) > 1 and abs(ap[0][0] - ap[-1][0]) > 4.5],
           f"  - ribbon: {{along: {along}, c: [{hi - pave:.1f}, {hi:.1f}], dz: [-0.02, 0.14], material: pale}}      # pavements, by rule",
           f"  - ribbon: {{along: {along}, c: [{lo:.1f}, {lo + pave:.1f}], dz: [-0.02, 0.14], material: pale}}"]
    sp = fmt([p for p in on if s0 - 0.1 <= p[0] <= s1 + 0.1] or on)
    for g in m["edges"]:
        w = w1 if g["side"] > 0 else w0
        side = "left" if g["side"] > 0 else "right"
        if g["kind"] == "girder":
            out.append(f"  - truss: {{along: {sp}, c: {g['c']:.1f}, height: {g['height']}, every: {g['height']}, chord: 0.7, post: 0.3, bar: 0.28, fill: zigzag}}      # {side}: the girder, as high as measured; its panels by rule")
        elif g["kind"] == "parapet" and (arch or g["height"] < 1.25) and g.get("seen_on", 0) >= 0.8:
            c0, c1 = (w - 0.35, w) if g["side"] > 0 else (w, w + 0.35)
            out.append(f"  - ribbon: {{along: {sp}, c: [{c0:.2f}, {c1:.2f}], dz: [0.0, {g['height']:.2f}]}}                   # {side}: a parapet wall, as high as measured")
        else:
            h_ = g["height"] if g["kind"] == "parapet" else 1.05
            out.append(f"  - railing: {{along: {sp}, c: {w - 0.15 * g['side']:.2f}, every: 2.0, height: {h_:.2f}, material: green}}          # {side}: a railing" + (", as high as measured" if g["kind"] == "parapet" else ", by rule: none was seen"))
    if under is not None and under < -2.5:
        gap = 80.0 if girders else PIER_EVERY["arch" if arch else ""]
        nsp = max(1, int(round((s1 - s0) / gap)))
        cuts = np.linspace(s0, s1, nsp + 1)
        if arch:
            for i in range(nsp):
                p0, p1 = cuts[i] + 0.9, cuts[i + 1] - 0.9
                crown = min(z(p0), z(p1), z((p0 + p1) / 2)) - 0.9
                spring = max(under + 0.5, crown - (p1 - p0) / 2.6)
                pts = [[p0, spring], [p0 + (p1 - p0) * 0.2, spring + (crown - spring) * 0.7], [(p0 + p1) / 2, crown], [p1 - (p1 - p0) * 0.2, spring + (crown - spring) * 0.7], [p1, spring]]
                out.append(f"  - ribbon: {{along: {fmt(pts)}, curve: true, c: [{w0 + 0.1:.1f}, {w1 - 0.1:.1f}], dz: [-0.5, 0.0], up_to: {low - 0.7:.2f}}}      # an arch, by rule")
        else:
            for w in (w0, w1 - 0.5):
                out.append(f"  - ribbon: {{along: {sp}, c: [{w:.1f}, {w + 0.5:.1f}], dz: [-1.8, -0.02], material: metal}}                    # a girder under the edge, by rule")
        for i, s_ in enumerate(cuts):
            t = 1.8 if arch else 1.2
            a0, a1 = (s_ - t, s_ + 0.2) if i == 0 else (s_ - 0.2, s_ + t) if i == nsp else (s_ - t / 2, s_ + t / 2)
            out.append(f"  - box: {{rect: [{a0:.1f}, {w0 + 0.3:.1f}, {a1:.1f}, {w1 - 0.3:.1f}], z: [{under - 0.5:.1f}, {z(s_) - 0.7:.2f}]}}              # {'an abutment' if i in (0, nsp) else 'a pier'}, by rule")
    else:
        for w in (w0 - 0.18, w1):
            out.append(f"  - ribbon: {{along: {sp}, c: [{w:.2f}, {w + 0.18:.2f}], dz: [-0.9, 0.12], material: green}}                    # a girder under the edge, by rule")
    f.write_text("\n".join(out) + "\n")
    load()
    print(f"wrote {f.relative_to(ROOT)}\n" + json.dumps(m, ensure_ascii=False))
    return f


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "draft":
        args = [v for v in sys.argv[2:] if v != "--force"]
        draft(args[0], args[1:], force="--force" in sys.argv)
        sys.exit(0)
    if len(sys.argv) > 2 and sys.argv[1] == "measure":
        found = load()
        print(json.dumps(measure(*[[x for x in found if v in (str(x["id"]), x["name"])][0] for v in sys.argv[2:3]], [x for x in found if str(x["id"]) in sys.argv[3:]]), indent=1, ensure_ascii=False))
        sys.exit(0)
    for b in load():
        print(f"{b['id']:>11d} {b['name']:42s} {b['structure'] or '-':10s} {b['length_m']:5.1f} x {b['width_m']:4.1f} m  "
              f"{'over ' + b['over'] if b['over'] else 'on land':12s} "
              f"{(b['hand_file'] + (' (draft)' if b['draft'] else '') + (' (with ' + b['part_of'] + ')' if b['part_of'] else '')) if b['hand_file'] else ('left a plain deck: ' + b['left']) if b['left'] else 'NO HAND MODEL: the rule is broken'}")
