"""The stairways of a river's lower quays: each one by hand.

The lower quays (terrain.banks) lie some five metres under the streets, and one gets down to them by a ramp or
by a flight of stone steps along the quay wall. A ramp is in the ground itself: both sheets hold its level. A
stairway is not: the ground model smears it into a slope with a wall across it. OpenStreetMap maps every one as
a line (`highway=steps`), which says where it is and nothing of its width, its landings, or which of its sides
is the quay wall and which a parapet over the drop. So each stairway that touches a lower quay gets an entry in
config/stairs.yaml, as a bridge gets a hand file:

  way 268049157:                 # as OpenStreetMap numbers it
    line: [[x, y], [x, y]]       # the middle of the flight, Lambert-93, the top first
    width: 2.4                   # m between its sides
    landings: [[8.7, 10.7]]      # level stretches, in metres from the top along the line (a bend is one by itself)
    sides: [wall, parapet]       # its left and its right going down: `wall` (the quay wall or the street stands
                                 # there: nothing is drawn, the bank rule draws the wall), `parapet` (a stone
                                 # parapet over a drop), `rail` (an iron handrail over a drop), `open`
    enter: left                  # optional: the flight runs along the quay wall and is entered from that side at
                                 # its top, through a gap in the parapet (the usual stairway of a Paris quay);
                                 # without it the top is entered along the line
    top: street                  # optional: its top is on the street's sheet, whatever the banks' zone says there
    head: 6                      # optional, with `top: street`: so many metres before its top are the street's too
    draft: true                  # measured, not yet looked at

  leave:
    way 123: "why"               # a stairway that is not drawn, with its reason

`draft` writes a first entry from the LiDAR returns: the flight is where the heights along the mapped line run
steep, its landings where they run level between two steep stretches, its width where the returns across it lie
on the flight's own slope, and a side is a wall when the returns beyond it stand above the steps. What is not
measured: the steps themselves (their number comes from the rise at 16 cm each) and every thickness. The two
levels are not in the file: the export reads them off the drawn ground at the top and at the foot, so that a
stairway always meets both. A draft is then looked at in the viewer from the street, from the quay and on foot,
corrected, and its `draft: true` taken out. A stairway with no entry is not drawn (the quay wall stands unbroken
there) and the report says so.

Left out by rule, with the reason in the report: a stairway in a tunnel or indoors, one closed to the public,
one whose two ends the drawn ground has at the same level.

Writes interim/stairs.json (Lambert-93). The export draws each flight, opens the parapet at its top, and gives
the viewer its treads as a walked surface with a wall along each side.

  AREA=<name> uv run python -m pipeline.stairs                       # every stairway, and what it stands as
  AREA=<name> uv run python -m pipeline.stairs draft [<way id> ...]  # first entries: all that have none, or those named
  AREA=<name> uv run python -m pipeline.stairs plan <way id> ...     # the returns round each, in plan and in section, as pictures
"""
from __future__ import annotations

import json
import sys

import numpy as np
import shapely
import yaml
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring

from . import grid, issues, osm
from .common import CONFIG, INTERIM

FILE = CONFIG / "stairs.yaml"
RESULT, STATS = INTERIM / "stairs.json", INTERIM / "stairs_stats.json"
NEAR = 3.0                       # m: a stairway this close to a lower quay is one of its stairways
RISER = 0.16                     # m: the height of a step
MIN_RISE = 0.8                   # m between the drawn ground at its two ends under which a stairway is not drawn
PARAPET_H, PARAPET_T = 0.95, 0.30
MIN_WIDTH = 1.2                  # m: a flight is drawn no narrower (the walker is 0.6 m wide)
RAIL_H = 0.95
HEAD_MAX = 2.0                   # m: and no longer than this, however wide the flight
HEAD_MIN = 1.3                   # m: the landing at the top of a flight entered from a side, and the gap in the parapet
BESIDE = 1.6                     # m beyond a `wall` side that is the wall's, whatever the quays' outline says
EXT, BIN, STEEP, LEVEL_MAX = 6.0, 0.5, 0.22, 4.0   # the draft: how far past the mapped ends it reads, its step along the line,
                                                   # the slope from which the heights are a flight's, the longest landing
PAST, WALL = 3.5, 1.7                              # how far past a mapped end a flight may run; the slope from which it is a wall's face
SIDES = ("wall", "parapet", "rail", "open")


def load() -> list[dict]:
    return json.loads(RESULT.read_text()) if RESULT.exists() else []


def config() -> dict:
    return (yaml.safe_load(FILE.read_text()) or {}) if FILE.exists() else {}


def candidates() -> tuple[list[tuple[int, LineString, dict]], list[tuple[int, str]]]:
    """The stairways of the area's lower quays as OpenStreetMap maps them, and those the rule leaves out (id, why)."""
    from . import terrain
    low = terrain.ground()["low"]
    if low.is_empty:
        return [], []
    ground = grid.build_area()
    ways = osm.ways(lambda t: t.get("highway") == "steps")
    keep, out = [], []
    for geom, tags, wid in zip(ways.geometry, ways.tags, ways.osm_id):
        if geom.distance(low) > NEAR or not geom.intersects(ground):
            continue
        if tags.get("tunnel") not in (None, "no") or tags.get("indoor") == "yes":
            out.append((int(wid), "in a tunnel or indoors"))
        elif tags.get("access") in ("no", "private"):
            out.append((int(wid), "closed to the public"))
        else:
            keep.append((int(wid), geom, tags))
    return sorted(keep, key=lambda r: r[0]), sorted(out)


# ---------------------------------------------------------------- the shape of a flight

def _unit(v):
    return v / max(float(np.hypot(*v)), 1e-9)


def shape(row: dict) -> dict:
    """The plan of a stairway: its straight pieces (each a rectangle, run on by half a width at a bend so that the
    corner is filled), its outline, the edges at its top and at its foot, and the ground beside its `wall` sides."""
    c = np.asarray(row["line"], float)
    w = float(row["width"])
    seg, s = [], 0.0
    for k in range(len(c) - 1):
        ln = float(np.hypot(*(c[k + 1] - c[k])))
        if ln < 0.05:
            continue
        u = _unit(c[k + 1] - c[k])
        seg.append({"p": c[k], "u": u, "v": np.array([-u[1], u[0]]), "len": ln, "s": s, "a0": 0.0, "a1": ln})
        s += ln
    for k, g in enumerate(seg):                           # a bend: both pieces reach half a width past the corner
        if k:
            g["a0"] = -w / 2
        if k < len(seg) - 1:
            g["a1"] = g["len"] + w / 2
    rect = lambda g, a0, a1, c0, c1: Polygon([g["p"] + g["u"] * a0 + g["v"] * c0, g["p"] + g["u"] * a1 + g["v"] * c0,
                                              g["p"] + g["u"] * a1 + g["v"] * c1, g["p"] + g["u"] * a0 + g["v"] * c1])
    for g in seg:
        g["ring"] = rect(g, g["a0"], g["a1"], -w / 2, w / 2)
    whole = shapely.union_all([g["ring"].buffer(0.01, join_style="mitre") for g in seg]).buffer(-0.01, join_style="mitre")
    first, last = seg[0], seg[-1]
    edge = lambda g, a: LineString([g["p"] + g["u"] * a - g["v"] * w / 2, g["p"] + g["u"] * a + g["v"] * w / 2])
    left, right = (list(row.get("sides") or ["parapet", "parapet"]) + ["parapet"])[:2]
    beside = [rect(g, g["a0"], min(g["a1"], g["len"]) - (0.3 if g is last else 0.0), *((w / 2, w / 2 + BESIDE) if side > 0 else (-w / 2 - BESIDE, -w / 2)))
              for g in seg for side, kind in ((1, left), (-1, right)) if kind == "wall"]
    # the head: the ground at the street's level by which one comes onto the top. Along the line, a step before the
    # top; for a flight entered from a side (`enter`), a landing at its top and the gap beside it
    sgn = {"left": 1, "right": -1}.get(row.get("enter"), 0)
    hl = min(max(HEAD_MIN, w), HEAD_MAX) if sgn else 0.0
    back = max(BESIDE, float(row.get("head") or 0.0))      # how far before its top the ground is the street's (`head`, with `top: street`)
    if sgn:
        gap = LineString([first["p"] + first["v"] * sgn * w / 2, first["p"] + first["u"] * hl + first["v"] * sgn * w / 2])
        head = rect(first, 0.0, hl, *sorted((sgn * w / 2, sgn * (w / 2 + BESIDE))))
        at = first["p"] + first["u"] * hl / 2 + first["v"] * sgn * (w / 2 + 0.8)
    else:
        gap = edge(first, 0.0)
        head = rect(first, -back, 0.0, -w / 2 - 0.3, w / 2 + 0.3)
        at = first["p"] - first["u"] * 0.5
    return {"seg": seg, "length": s, "whole": whole, "top": gap, "foot": edge(last, last["len"]), "sides": (left, right),
            "beside": shapely.union_all(beside).difference(whole.buffer(0.02)) if beside else Polygon(),
            "enter": sgn, "head_len": hl, "head": head.difference(whole.buffer(0.02)), "at": at, "end": edge(first, 0.0),
            "street": bool(sgn) or row.get("top") == "street"}


def knots(row: dict, sh: dict, ztop: float, zfoot: float) -> np.ndarray:
    """The line of heights down the flight, [[s, z], ...] from the top: level on every landing and round every
    bend, falling evenly over the rest."""
    L, w = sh["length"], float(row["width"])
    flat = [[max(0.0, float(a)), min(L, float(b))] for a, b in row.get("landings") or []]
    if sh.get("head_len"):                                # entered from a side: level at its top for the width of the gap
        flat.append([0.0, min(L, sh["head_len"])])
    flat += [[max(0.0, g["s"] - w / 2), min(L, g["s"] + w / 2)] for g in sh["seg"][1:]]
    flat = sorted(f for f in flat if f[1] - f[0] > 0.05)
    merged = []
    for a, b in flat:
        if merged and a <= merged[-1][1] + 0.05:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    s = sorted({0.0, L, *(v for f in merged for v in f)})
    steep = lambda a, b: not any(f[0] - 1e-6 <= a and b <= f[1] + 1e-6 for f in merged)
    run = sum(b - a for a, b in zip(s[:-1], s[1:]) if steep(a, b)) or 1e-6
    z, out = ztop, [[0.0, ztop]]
    for a, b in zip(s[:-1], s[1:]):
        if steep(a, b):
            z -= (ztop - zfoot) * (b - a) / run
        out.append([b, z])
    return np.array(out)


def decks(row: dict, ztop: float, zfoot: float) -> tuple[list[dict], list[list[list[float]]]]:
    """What the viewer walks on: each piece of the flight (`ring`, heights along `u` from `o`), and its sides as
    wall lines. The top and the foot are open; so is a side marked `open`."""
    sh = shape(row)
    k = knots(row, sh, ztop, zfoot)
    pieces = []
    for g in sh["seg"]:
        a = sorted({g["a0"], g["a1"], *(float(v) - g["s"] for v in k[:, 0] if g["a0"] < v - g["s"] < g["a1"])})
        pieces.append({"ring": [[float(x), float(y)] for x, y in g["ring"].exterior.coords[:-1]], "o": [float(g["p"][0]), float(g["p"][1])],
                       "u": [float(g["u"][0]), float(g["u"][1])],
                       "profile": [[round(v, 2), round(float(np.interp(v + g["s"], k[:, 0], k[:, 1])), 3)] for v in a]})
    w = float(row["width"])
    side = sh["whole"].exterior.difference(sh["top"].buffer(0.12, cap_style="flat")).difference(sh["foot"].buffer(0.12, cap_style="flat"))   # `top` is the gap in a side when the flight is entered from it: its end then stays a wall
    for g in sh["seg"]:
        for sgn, kind in ((1, sh["sides"][0]), (-1, sh["sides"][1])):
            if kind == "open":
                side = side.difference(LineString([g["p"] + g["u"] * g["a0"] + g["v"] * sgn * w / 2, g["p"] + g["u"] * g["a1"] + g["v"] * sgn * w / 2]).buffer(0.12, cap_style="flat"))
    walls = [[[float(x), float(y)] for x, y in ln.coords] for ln in getattr(side, "geoms", [side]) if ln.geom_type == "LineString" and ln.length > 0.2]
    return pieces, walls


def add(m, row: dict, ztop: float, zfoot: float, base: float, hsh) -> int:
    """Draw a stairway (export.Mesh): its treads as one block of stone down to `base`, each landing, and along a
    side that stands over a drop its parapet or its handrail. Heights as the export's own. Returns its steps."""
    from .export import CLASS_TREE, METAL, PALE, add_prism, add_slab
    from .streetlife import _plate
    sh = shape(row)
    k = knots(row, sh, ztop, zfoot)
    w = float(row["width"])
    stone, iron = (CLASS_TREE, hsh[0], hsh[1], PALE), (CLASS_TREE, hsh[0], hsh[1], METAL)
    n = max(2, int(round((ztop - zfoot) / RISER)))
    for g in sh["seg"]:
        cuts = sorted({g["a0"], g["a1"], *(float(v) - g["s"] for v in k[:, 0] if g["a0"] < v - g["s"] < g["a1"])})
        for a, b in zip(cuts[:-1], cuts[1:]):
            za, zb = (float(np.interp(v + g["s"], k[:, 0], k[:, 1])) for v in (a, b))
            box = lambda a_, b_: Polygon([g["p"] + g["u"] * a_ - g["v"] * w / 2, g["p"] + g["u"] * b_ - g["v"] * w / 2,
                                          g["p"] + g["u"] * b_ + g["v"] * w / 2, g["p"] + g["u"] * a_ + g["v"] * w / 2])
            if za - zb < 0.02:                             # a landing, or the level run round a bend
                add_slab(m, box(a, b), base, za, stone)
                continue
            steps = max(1, int(round((za - zb) / ((ztop - zfoot) / n))))
            for i in range(steps):                         # the tread of each step: the top one a riser under the level above
                top = za - (za - zb) * (i + 1) / steps
                if top - base > 0.03:
                    add_slab(m, box(a + (b - a) * i / steps, a + (b - a) * (i + 1) / steps), base, top, stone)
        if sh["enter"] and g is sh["seg"][0]:              # entered from a side: a parapet across its end, over the quay
            add_slab(m, Polygon([g["p"] - g["u"] * PARAPET_T - g["v"] * (w / 2 + PARAPET_T), g["p"] - g["u"] * PARAPET_T + g["v"] * (w / 2 + PARAPET_T),
                                 g["p"] + g["v"] * (w / 2 + PARAPET_T), g["p"] - g["v"] * (w / 2 + PARAPET_T)]), base, ztop + PARAPET_H, stone)
        for sgn, kind in ((1, sh["sides"][0]), (-1, sh["sides"][1])):
            if kind not in ("parapet", "rail"):
                continue
            prof = [(v, float(np.interp(v + g["s"], k[:, 0], k[:, 1]))) for v in cuts]
            if kind == "parapet":                          # a wall of stone from the foot of the block to a parapet's height over each tread
                outline = [(prof[0][0], base), (prof[-1][0], base), *[(v, z + PARAPET_H) for v, z in reversed(prof)]]
                _plate(m, g["p"], g["u"], outline, *sorted((sgn * w / 2, sgn * (w / 2 + PARAPET_T))), 0.0, stone)
            else:                                          # a handrail on posts
                outline = [*[(v, z + RAIL_H - 0.05) for v, z in prof], *[(v, z + RAIL_H) for v, z in reversed(prof)]]
                _plate(m, g["p"], g["u"], outline, *sorted((sgn * (w / 2 - 0.02), sgn * (w / 2 + 0.03))), 0.0, iron)
                for v in np.arange(cuts[0], cuts[-1] + 0.01, 1.4):
                    z = float(np.interp(v + g["s"], k[:, 0], k[:, 1]))
                    q = g["p"] + g["u"] * v + g["v"] * sgn * w / 2
                    add_prism(m, q[0], q[1], 0.025, z - 0.1, z + RAIL_H - 0.03, 4, iron)
    return n


# ---------------------------------------------------------------- a first entry, from the returns

def _meet(a, b):
    """Where two straight pieces meet when run on (their shared corner, moved with them)."""
    d0, d1 = a[1] - a[0], b[1] - b[0]
    den = d0[0] * d1[1] - d0[1] * d1[0]
    if abs(den) < 1e-6:
        return a[1]
    return a[0] + d0 * ((b[0][0] - a[0][0]) * d1[1] - (b[0][1] - a[0][1]) * d1[0]) / den


def _survey(geom: LineString):
    """Every return that is not vegetation round a stairway's line, as (x, y, z), with its distance along the line
    (0 at the first node; the line is run on by EXT at both ends) and its distance to the left of it."""
    from . import landmarks
    c = np.asarray(geom.coords)[:, :2]
    ext = LineString([c[0] + _unit(c[0] - c[1]) * EXT, *c, c[-1] + _unit(c[-1] - c[-2]) * EXT])
    q = landmarks._returns(*ext.buffer(8.0).bounds)
    q = q[~np.isin(q[:, 3], (3, 4, 5, 7, 18))]
    pts = shapely.points(q[:, 0], q[:, 1])
    s = shapely.line_locate_point(ext, pts)
    at = lambda v: shapely.get_coordinates(shapely.line_interpolate_point(ext, np.clip(v, 0.0, ext.length)))
    near, u = at(s), at(s + 0.2) - at(s - 0.2)
    u /= np.maximum(np.hypot(u[:, 0], u[:, 1]), 1e-9)[:, None]
    t = (q[:, 0] - near[:, 0]) * -u[:, 1] + (q[:, 1] - near[:, 1]) * u[:, 0]
    inside = (s > 0.05) & (s < ext.length - 0.05)        # a return past an end projects onto the end itself
    return q[inside, :3], s[inside] - EXT, t[inside], ext


def measure(geom: LineString) -> dict | None:
    """A stairway as the returns have it: its line (the top first), its width, its landings, its sides, and the two
    heights it runs between (for the entry's comment). None when no flight shows along the line (it is under
    something)."""
    q, s, t, ext = _survey(geom)
    L = float(geom.length)
    centres = np.arange(-EXT + BIN, L + EXT - BIN + 1e-6, BIN)
    on = np.abs(t) < 0.6
    z = np.full(len(centres), np.nan)
    for i, c in enumerate(centres):
        m = on & (np.abs(s - c) < BIN / 2)
        if m.sum() >= 3:
            z[i] = np.percentile(q[m, 2], 30)             # the treads, not the heads of those who stand on them
    ok = np.isfinite(z)
    if ok.sum() < 6:
        return None
    z = np.interp(centres, centres[ok], z[ok])
    slope = np.gradient(np.convolve(np.pad(z, 1, mode="edge"), np.ones(3) / 3, mode="valid"), BIN)
    reach = min(PAST, max(1.5, 0.3 * L))                  # a short flight is not looked for far past its mapped ends
    steep = (np.abs(slope) > STEEP) & (np.abs(slope) < WALL) & (centres > -reach) & (centres < L + reach)
    runs, i = [], 0
    while i < len(steep):                                 # runs of steep readings
        if not steep[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(steep) and steep[j + 1]:
            j += 1
        if centres[j] > -0.75 and centres[i] < L + 0.75:   # a flight wholly past a mapped end is the next stairway's
            runs.append([i, j, float(np.sign(np.median(slope[i:j + 1])))])
        i = j + 1
    flights = []
    for r in runs:                                        # joined across a landing: a level stretch between two that fall the same way
        if flights and flights[-1][-1][2] == r[2] and (r[0] - flights[-1][-1][1]) * BIN <= LEVEL_MAX:
            flights[-1].append(r)
        else:
            flights.append([r])
    over = lambda f: min(centres[f[-1][1]], L) - max(centres[f[0][0]], 0.0)
    flights = [f for f in flights if abs(z[f[-1][1]] - z[f[0][0]]) >= MIN_RISE]
    if not flights:
        return None
    f = max(flights, key=over)
    s0, s1 = float(centres[f[0][0]] - BIN / 2), float(centres[f[-1][1]] + BIN / 2)
    z0, z1 = float(z[max(f[0][0] - 1, 0)]), float(z[min(f[-1][1] + 1, len(z) - 1)])
    level = [[float(centres[a[1]] + BIN / 2), float(centres[b[0]] - BIN / 2)] for a, b in zip(f[:-1], f[1:])]
    level = [v for v in level if v[1] - v[0] >= 0.8]
    # across: the returns that lie on the flight's own line of heights, counted by their distance to the left
    dz = q[:, 2] - np.interp(s, centres, z)
    inrun = (s > s0 + 0.5) & (s < s1 - 0.5) & ~np.any([(s > a - 0.3) & (s < b + 0.3) for a, b in level] or [np.zeros(len(s), bool)], axis=0)
    zs = np.interp(s, centres, z)                         # near its top and its foot the ground beside a flight is at the flight's own height
    clear = inrun & (zs > min(z0, z1) + min(1.0, 0.3 * abs(z1 - z0))) & (zs < max(z0, z1) - min(1.0, 0.3 * abs(z1 - z0)))
    inrun = clear if (clear & (np.abs(t) < 0.6)).sum() >= 10 else inrun
    tb = np.arange(-6.0, 6.0 + 1e-6, 0.2)
    count = np.histogram(t[inrun & (np.abs(dz) < 0.3)], bins=tb)[0].astype(float)
    mid = len(count) // 2
    if count[mid - 3:mid + 3].max() < 3:
        return None
    k0 = mid - 3 + int(np.argmax(count[mid - 3:mid + 3]))
    floor = 0.3 * np.median(np.sort(count[max(k0 - 4, 0):k0 + 5])[-5:])
    a = b = k0
    while a - 1 >= 0 and count[a - 1] >= floor:
        a -= 1
    while b + 1 < len(count) and count[b + 1] >= floor:
        b += 1
    right, left = float(tb[a]), float(tb[b + 1])
    width, off = round(left - right, 1), (left + right) / 2
    lower = inrun & (np.interp(s, centres, z) < min(z0, z1) + 0.6 * abs(z1 - z0))     # where a wall stands well clear of the steps
    sides = []
    for band in ((t > left + 0.4) & (t < left + 2.6), (t < right - 0.4) & (t > right - 2.6)):
        m = band & lower
        sides.append("wall" if m.sum() >= 8 and np.median(dz[m]) > 1.0 else "parapet")
    c = np.asarray(shapely.simplify(substring(ext, s0 + EXT, s1 + EXT), 0.05).coords)[:, :2]
    if abs(off) > 0.05:                                   # the mapped line is not the middle: each piece moved sideways, the corners found again
        mv = [(c[k] + n_ * off, c[k + 1] + n_ * off) for k in range(len(c) - 1) for n_ in [np.array([-1, 1]) * _unit(c[k + 1] - c[k])[::-1]]]
        c = np.array([mv[0][0], *[_meet(mv[k], mv[k + 1]) for k in range(len(mv) - 1)], mv[-1][1]])
    down = z0 > z1                                        # the first node is the top
    if not down:
        c, sides, level, z0, z1 = c[::-1], sides[::-1], [[(s1 - s0) - v[1], (s1 - s0) - v[0]] for v in level[::-1]], z1, z0
    else:
        level = [[v[0] - s0, v[1] - s0] for v in level]
    return {"line": [[round(float(x), 2), round(float(y), 2)] for x, y in c], "width": max(width, MIN_WIDTH),
            "landings": [[round(v[0], 1), round(v[1], 1)] for v in level], "sides": sides,
            "from": round(z0, 1), "to": round(z1, 1), "length": round(s1 - s0, 1)}


def draft(ids: list[int]) -> None:
    """Write a first entry for each stairway named (or for each that has none) at the end of config/stairs.yaml."""
    cfg = config()
    keep, _ = candidates()
    leave = cfg.get("leave") or {}
    todo = [r for r in keep if (r[0] in ids if ids else f"way {r[0]}" not in cfg and f"way {r[0]}" not in leave)]
    text = []
    for wid, geom, tags in todo:
        if f"way {wid}" in cfg:
            print(f"way {wid}: has an entry already; take it out of {FILE.name} to draft it again")
            continue
        r = measure(geom)
        said = ", ".join(f"{k} {tags[k]}" for k in ("step_count", "name") if tags.get(k))
        if r is None:                                     # nothing to measure: the mapped line, a width by rule
            c = np.asarray(geom.coords)[:, :2]
            if tags.get("incline") == "up":
                c = c[::-1]
            text.append(f"\nway {wid}:{' ' * max(1, 22 - len(str(wid)))}# NOT MEASURED: no flight shows in the returns along the mapped line ({geom.length:.1f} m"
                        f"{', ' + said if said else ''}); the line is OpenStreetMap's, its top by the `incline` tag, the width by rule\n"
                        f"  line: {json.dumps([[round(float(x), 2), round(float(y), 2)] for x, y in c])}\n  width: 2.0\n  sides: [parapet, parapet]\n  draft: true\n")
            print(f"way {wid}: not measured (no flight in the returns)")
            continue
        text.append(f"\nway {wid}:{' ' * max(1, 22 - len(str(wid)))}# measured: {r['length']} m long, from {r['from']} down to {r['to']} m"
                    f"{' (OpenStreetMap: ' + said + ')' if said else ''}\n"
                    f"  line: {json.dumps(r['line'])}\n  width: {r['width']}\n"
                    + (f"  landings: {json.dumps(r['landings'])}\n" if r["landings"] else "")
                    + f"  sides: [{r['sides'][0]}, {r['sides'][1]}]\n  draft: true\n")
        print(f"way {wid}: {r['length']} m, {r['from']} -> {r['to']}, width {r['width']}, landings {r['landings']}, sides {r['sides']}")
    if text:
        head = "" if FILE.exists() else HEAD
        FILE.write_text((FILE.read_text() if FILE.exists() else head) + "".join(text))
        print(f"{len(text)} draft(s) written to {FILE.relative_to(CONFIG.parent)}")


HEAD = """# The stairways of the river's lower quays, each by hand (pipeline/stairs.py, docs/PIPELINE.md "The river's banks").
# One entry per stairway as OpenStreetMap numbers it. Lambert-93; lengths in metres.
#
#   line: [[x, y], ...]       the middle of the flight, the top first
#   width: 2.4                between its sides
#   landings: [[a, b], ...]   level stretches, in metres from the top along the line (a bend is one by itself)
#   sides: [left, right]      going down: wall (the quay wall stands there), parapet (stone, over a drop),
#                             rail (an iron handrail over a drop), open
#   draft: true               measured in the LiDAR returns by `python -m pipeline.stairs draft`, not yet looked at
#
# The two levels are not here: the export reads them off the drawn ground at the top and at the foot.
# leave: {way 123: "why"} names a stairway that is not drawn.
"""


def plan(ids: list[int]) -> None:
    """A picture of the returns round each stairway named: in plan, along its line and across it."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from . import terrain
    from .common import RAW_AREA
    low, cfg = terrain.ground()["low"], config()
    keep, _ = candidates()
    out = RAW_AREA / "stairs"
    out.mkdir(parents=True, exist_ok=True)
    for wid, geom, tags in keep:
        if wid not in ids:
            continue
        q, s, t, _ = _survey(geom)
        c = np.asarray(geom.coords)[:, :2]
        mid, L = c.mean(axis=0), float(geom.length)
        R = max(14.0, L * 0.8)
        fig, ax = plt.subplots(1, 3, figsize=(21, 7.5), gridspec_kw={"width_ratios": [1.25, 1, 1]})
        lo, hi = np.percentile(q[:, 2], [2, 98])
        sc = ax[0].scatter(q[:, 0] - mid[0], q[:, 1] - mid[1], c=q[:, 2], s=1.5, cmap="turbo", vmin=lo, vmax=hi)
        plt.colorbar(sc, ax=ax[0], fraction=0.04)
        for p in getattr(low, "geoms", [low]):
            if p.distance(Point(*mid)) < R * 1.5:
                for ring in [p.exterior, *p.interiors]:
                    rc = np.asarray(ring.coords)
                    ax[0].plot(rc[:, 0] - mid[0], rc[:, 1] - mid[1], "k-", lw=1.0)
        ax[0].plot(c[:, 0] - mid[0], c[:, 1] - mid[1], "m-", lw=1.5)
        ax[0].plot(c[0, 0] - mid[0], c[0, 1] - mid[1], "mo", ms=7)
        e = cfg.get(f"way {wid}")
        if e:
            sh = shape(e)
            rc = np.asarray(sh["whole"].exterior.coords)
            ax[0].plot(rc[:, 0] - mid[0], rc[:, 1] - mid[1], "w-", lw=2.5)
            ax[0].plot(rc[:, 0] - mid[0], rc[:, 1] - mid[1], "k--", lw=1.2)
            ax[0].plot(e["line"][0][0] - mid[0], e["line"][0][1] - mid[1], "k^", ms=9)
        ax[0].set_xlim(-R, R); ax[0].set_ylim(-R, R); ax[0].set_aspect("equal"); ax[0].grid(alpha=0.3)
        ax[0].set_title(f"way {wid}: {L:.1f} m, {tags.get('step_count', '?')} steps; Lambert-93 ({mid[0]:.1f}, {mid[1]:.1f}) in the middle; dot = first node, triangle = the entry's top")
        m = np.abs(t) < 0.6
        ax[1].scatter(s[m], q[m, 2], s=3, c="tab:brown")
        ax[1].axvline(0, color="m"); ax[1].axvline(L, color="m"); ax[1].grid(alpha=0.3)
        ax[1].set_title("heights along the mapped line (m from its first node)")
        for f_, colr in ((0.2, "tab:blue"), (0.5, "tab:green"), (0.8, "tab:red")):
            m = (np.abs(s - f_ * L) < 0.5) & (np.abs(t) < 8)
            ax[2].scatter(t[m], q[m, 2], c=colr, s=3, label=f"at {f_ * L:.1f} m")
        ax[2].legend(); ax[2].grid(alpha=0.3); ax[2].set_xticks(np.arange(-8, 9, 1))
        ax[2].set_title("heights across it (m to the left of the line, first node to last)")
        fig.tight_layout(); fig.savefig(out / f"{wid}.png", dpi=62); plt.close(fig)
        print(out / f"{wid}.png")


# ---------------------------------------------------------------- the step

def run() -> list[dict]:
    from . import quays
    quays.stamp()                                         # the quays drawn flat by hand (quays.py): a change makes the export again
    cfg = config()
    leave = {str(k): v for k, v in (cfg.get("leave") or {}).items()}
    keep, ruled = candidates()
    rows, missing, drafts, left = [], [], [], []
    for wid, geom, tags in keep:
        key = f"way {wid}"
        if key in leave:
            left.append([wid, leave[key]])
            continue
        e = cfg.get(key)
        if not e:
            missing.append(wid)
            continue
        sides = [str(v) for v in (e.get("sides") or ["parapet", "parapet"])]
        if len(e.get("line") or []) < 2 or float(e.get("width", 0)) < 0.5 or len(sides) != 2 or any(v not in SIDES for v in sides):
            raise SystemExit(f"{FILE.name}: {key}: an entry needs a line of two points or more, a width, and sides: two of {', '.join(SIDES)}")
        rows.append({"id": wid, "line": [[float(x), float(y)] for x, y in e["line"]], "width": max(float(e["width"]), MIN_WIDTH),
                     "landings": [[float(a), float(b)] for a, b in e.get("landings") or []], "sides": sides, "draft": bool(e.get("draft")),
                     **{k: e[k] for k in ("enter", "top") if e.get(k) in ("left", "right", "street")}, **({"head": float(e["head"])} if e.get("head") else {})})
        if e.get("draft"):
            drafts.append(wid)
    text = json.dumps(rows)
    if not RESULT.exists() or RESULT.read_text() != text:  # the export is made again only when a stairway changed
        RESULT.write_text(text)
    where = {wid: geom.interpolate(0.5, normalized=True).coords[0] for wid, geom, _ in keep}
    stats = {"stairways": len(rows), "drafts": drafts, "missing": missing, "left": left, "ruled_out": [[w, why] for w, why in ruled]}
    text = json.dumps(stats)
    if not STATS.exists() or STATS.read_text() != text:
        STATS.write_text(text)
    issues.clear("stairs")
    if missing:
        issues.found("stairs_missing", f"{len(missing)} stairway(s) of the lower quays have no entry in {FILE.name} and are not drawn: " + ", ".join(f"way {w}" for w in missing[:8])
                     + (" ..." if len(missing) > 8 else ""), todo="write them: `python -m pipeline.stairs draft`, then look at each (AGENTS.md, \"A river\")",
                     where=where[missing[0]], n=len(missing), step="stairs")
    if drafts:
        issues.found("stairs_draft", f"{len(drafts)} stairway(s) stand as measured drafts, not yet looked at: " + ", ".join(f"way {w}" for w in drafts[:8]) + (" ..." if len(drafts) > 8 else ""),
                     todo=f"look at each in the viewer, correct its entry in {FILE.name}, take `draft: true` out", where=where[drafts[0]], n=len(drafts), step="stairs")
    if left or ruled:
        issues.found("stairs_left", f"{len(left) + len(ruled)} stairway(s) not drawn: " + "; ".join([f"way {w} ({why})" for w, why in [*left, *ruled]][:8]), n=len(left) + len(ruled), step="stairs")
    return rows


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "draft":
        draft([int(v) for v in sys.argv[2:]])
    elif len(sys.argv) > 1 and sys.argv[1] == "plan":
        plan([int(v) for v in sys.argv[2:]])
    else:
        rows = run()
        st = json.loads(STATS.read_text())
        print(f"stairs: {len(rows)} stairway(s) of the lower quays, {len(st['drafts'])} still drafts, {len(st['missing'])} with no entry, "
              f"{len(st['left'])} left out by hand, {len(st['ruled_out'])} by rule")
        for r in rows:
            sh = shape(r)
            print(f"  way {r['id']}: {sh['length']:.1f} m, {r['width']} m wide, {len(r['landings'])} landing(s), sides {r['sides'][0]}/{r['sides'][1]}{' (draft)' if r['draft'] else ''}")
        for w in st["missing"]:
            print(f"  way {w}: NO ENTRY")
