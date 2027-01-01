"""The booksellers' boxes on the parapets of the Seine (les bouquinistes).

Nobody maps them one by one: OpenStreetMap has two of some nine hundred. What is published is the rule and the
ground: the City grants each bookseller eight metres of parapet for up to four boxes, each 2 m long and 0.75 m deep,
0.35 m high on the pavement's side and 0.60 m on the river's when shut, its lid never more than 2.10 m over the
pavement when open, painted the dark green of the City's street furniture; and they line the quays named in
`config/bookstalls.yaml`. So the boxes are set out by rule along the parapets the export draws beside those
streets (`place`), a stand at a time, and drawn as plain stand-ins (`add`): no title, no print, no lettering.

Given up: which stand is whose, which is open today (a stand is open or shut by lot, at every hour), and the
stretches the booksellers have left.
"""
from __future__ import annotations

import zlib

import numpy as np
import shapely
import shapely.ops
import yaml
from shapely.geometry import LineString

from .common import ROOT

CONFIG = ROOT / "config" / "bookstalls.yaml"
BOX_L, BOX_W, BOX_FRONT, BOX_BACK = 2.0, 0.75, 0.35, 0.60   # m: the City's rule for a box (its length, its depth, its height on the pavement's side and on the river's)
LID_TOP = 2.10          # m over the pavement: the highest an open lid may stand
RISE = 1.05             # m: the parapet the boxes stand on (export.RIM_H)
STAND = 4               # boxes to a bookseller: eight metres of parapet
JOINT = 0.06            # m between two boxes of a stand
REACH = 22.0            # m from a quay street's line to its parapet
ENDS = 2.5              # m of parapet left free at each end of a stretch (a bridge's head, the top of a stairway)
BEND = 0.12             # a box stands where the parapet runs straight: the most its line may turn along one (sine)
OVER = 0.10             # m: how far a box hangs over the pavement's side of the parapet
RUBBER, METAL, WOOD, GREEN, PALE, RED, PAINT, YELLOW = 28, 40, 80, 103, 120, 160, 186, 200   # COLOR_0 alpha of class 6 (export.CLASS_6)


def quays() -> list[str]:
    """The streets whose parapets carry boxes, as OpenStreetMap names them."""
    if not CONFIG.exists():
        return []
    return list((yaml.safe_load(CONFIG.read_text()) or {}).get("quays") or [])


def streets():
    """The lines of those streets in the area's OpenStreetMap data (Lambert-93)."""
    from . import osm
    names = set(quays())
    if not names:
        return LineString()
    ways = osm.ways(lambda t: "highway" in t and t.get("name") in names)
    return shapely.union_all(list(ways.geometry.values)) if len(ways) else LineString()


def _lot(x: float, y: float, salt: str = "") -> int:
    return zlib.crc32(f"books{round(x)},{round(y)}{salt}".encode())


def footprint(o):
    """The plan of a box (Lambert-93)."""
    c, u, n = np.asarray(o["p"], float), np.asarray(o["u"], float), np.asarray(o["n"], float)
    c = c + n * OVER
    return shapely.Polygon([c + u * a * BOX_L / 2 + n * b * BOX_W / 2 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def place(parapets, along=None, avoid=None) -> list[dict]:
    """The boxes on `parapets` (lines, Lambert-93) beside the booksellers' quays: stand after stand, with a few
    metres between two and here and there a stand's length of bare stone. Each: its middle `p`, the parapet's
    direction `u`, the side of the pavement `n`, whether it is `open`, and its lot `h`. No box is set where its plan
    meets `avoid` (a bridge, the head of a stairway): the stand goes on without it."""
    if avoid is not None:
        shapely.prepare(avoid)
    along = streets() if along is None else along
    if along.is_empty or parapets.is_empty:
        return []
    near = along.buffer(REACH)
    out = []
    # each parapet cut by itself and the pieces joined end to end, each then turned its own way round: a box stands
    # where it stood whatever was changed on another stretch of the river
    near_ = [q for ln in getattr(parapets, "geoms", [parapets]) for q in getattr(ln.intersection(near), "geoms", [ln.intersection(near)])
             if q.geom_type == "LineString" and not q.is_empty]
    lines = shapely.line_merge(shapely.MultiLineString(near_)) if near_ else LineString()
    lines = sorted((shapely.normalize(q) for q in getattr(lines, "geoms", [lines]) if q.geom_type == "LineString"), key=lambda q: q.coords[0])
    for ln in lines:
        if ln.geom_type != "LineString" or ln.length < 2 * ENDS + BOX_L:
            continue
        s = ENDS
        while s + BOX_L <= ln.length - ENDS:
            a = ln.interpolate(s)
            lot = _lot(a.x, a.y)
            n_box = STAND if lot % 5 else 3 if lot % 2 else 2
            if (lot >> 4) % 7 == 0:                           # a stretch nobody holds
                s += STAND * (BOX_L + JOINT) + 1.0
                continue
            opened = (lot >> 8) % 100 < 58
            for k in range(n_box):
                s0 = s + k * (BOX_L + JOINT)
                if s0 + BOX_L > ln.length - ENDS:
                    break
                p0, pm, p1 = (np.array(ln.interpolate(t).coords[0][:2]) for t in (s0, s0 + BOX_L / 2, s0 + BOX_L))
                u = (p1 - p0) / max(1e-6, float(np.hypot(*(p1 - p0))))
                if abs(float(u[0] * (pm - p0)[1] - u[1] * (pm - p0)[0])) > BEND * BOX_L / 2:      # the parapet turns under it
                    continue
                q = shapely.ops.nearest_points(shapely.Point(*pm), along)[1]
                n = np.array([-u[1], u[0]])
                if float(np.dot(n, np.array([q.x, q.y]) - pm)) < 0:
                    n = -n
                h = _lot(pm[0], pm[1], "b")
                o = {"p": [round(float(pm[0]), 2), round(float(pm[1]), 2)], "u": [round(float(u[0]), 4), round(float(u[1]), 4)],
                     "n": [round(float(n[0]), 4), round(float(n[1]), 4)]}
                if avoid is not None and avoid.intersects(footprint(o)):
                    continue
                out.append({"p": [round(float(pm[0]), 2), round(float(pm[1]), 2)], "u": [round(float(u[0]), 4), round(float(u[1]), 4)],
                            "n": [round(float(n[0]), 4), round(float(n[1]), 4)], "open": bool(opened), "h": [h & 255, (h >> 8) & 255]})
            s += n_box * (BOX_L + JOINT) + 0.8 + (lot >> 16) % 40 / 10.0
    return out


def add(m, o, z):
    """Draw one box on a parapet whose top is at altitude z (export.Mesh). Its frame: u along the parapet, n towards
    the pavement. Shut: the box under its sloping lid. Open: the lid raised into a roof on two stays, prints hung
    under its edge, and the books in three ranks, spines up."""
    from .export import _rect, add_slab
    c, u, n, h = np.array(o["p"], float), np.array(o["u"], float), np.array(o["n"], float), o["h"]
    c = c + n * OVER
    col = lambda mat, d=0: (6, h[0], (h[1] + d) % 256, mat)
    box = lambda a, b_, la, lb, z0, z1, mat, d=0, bottom=False: add_slab(m, _rect(c + u * a + n * b_, u, n, la, lb), z + z0, z + z1, col(mat, d), bottom=bottom)
    box(0, 0, BOX_L + 0.04, 0.42, -0.02, 0.03, METAL, 1, bottom=True)                       # the irons it rests on
    if not o["open"]:
        box(0, 0, BOX_L, BOX_W, 0.03, BOX_FRONT, METAL)
        # the lid: a wedge up to the river's side, a hand's breadth proud of the box all round
        L2, W2, z0, z1 = BOX_L / 2 + 0.03, BOX_W / 2 + 0.03, z + BOX_FRONT, z + BOX_BACK
        P = lambda a, b_, zz: (*(c + u * a + n * b_), zz)
        front, back = [P(-L2, W2, z0), P(L2, W2, z0)], [P(L2, -W2, z1), P(-L2, -W2, z1)]
        slope = np.array([*(n * (z1 - z0)), 2 * W2]); slope /= np.linalg.norm(slope)

        def quad(pts, nrm, d=2):                              # wound to face the way its normal says, whichever side the pavement is
            q = np.array(pts, float)
            if float(np.dot(np.cross(q[1] - q[0], q[2] - q[0]), np.array(nrm, float))) < 0:
                q = q[::-1]
            m.add(q, nrm, col(METAL, d), np.zeros((len(q), 2)), (0, 0), [0, 1, 2, 0, 2, 3] if len(q) == 4 else [0, 1, 2])
        quad([*front, *back], slope)
        quad([P(-L2, -W2, z0), P(L2, -W2, z0), back[0], back[1]], (*(-n), 0))
        quad([P(L2, W2, z0), P(L2, -W2, z0), back[0]], (*u, 0))
        quad([P(-L2, -W2, z0), P(-L2, W2, z0), back[1]], (*(-u), 0))
        box(0, BOX_W / 2 + 0.035, 0.10, 0.03, 0.20, 0.30, RUBBER, 4, bottom=True)            # the padlock's hasp
        return
    wall = 0.035
    box(0, 0, BOX_L, BOX_W, 0.03, 0.08, METAL)                                              # the floor, and the four sides round the books
    for b_, lb in ((BOX_W / 2 - wall / 2, wall), (-BOX_W / 2 + wall / 2, wall)):
        box(0, b_, BOX_L, lb, 0.08, BOX_FRONT - 0.04 if b_ > 0 else BOX_FRONT, METAL)
    for a in (-BOX_L / 2 + wall / 2, BOX_L / 2 - wall / 2):
        box(a, 0, wall, BOX_W, 0.08, BOX_FRONT, METAL)
    # the lid raised on its hinges along the river's side into a roof over the books and the bookseller's side of the
    # pavement, its front edge as high as the City allows, on a stay at each end
    front = LID_TOP - RISE
    L2 = BOX_L / 2 + 0.03
    P = lambda a_, b_, zz: (*(c + u * a_ + n * b_), z + zz)
    back_b, front_b = -BOX_W / 2 - 0.03, BOX_W / 2 + 0.30
    slope = np.array([*(-n * (front - BOX_BACK)), front_b - back_b]); slope /= np.linalg.norm(slope)

    def quad(pts, nrm, mat=METAL, d=2):                       # wound to face the way its normal says, whichever side the pavement is
        q = np.array(pts, float)
        if float(np.dot(np.cross(q[1] - q[0], q[2] - q[0]), np.array(nrm, float))) < 0:
            q = q[::-1]
        m.add(q, nrm, col(mat, d), np.zeros((len(q), 2)), (0, 0), [0, 1, 2, 0, 2, 3])
    roof = [P(-L2, back_b, BOX_BACK), P(L2, back_b, BOX_BACK), P(L2, front_b, front), P(-L2, front_b, front)]
    quad(roof, slope)
    quad([(x, y, zz - 0.035) for x, y, zz in roof], -slope, d=6)
    quad([P(-L2, front_b, front - 0.035), P(L2, front_b, front - 0.035), P(L2, front_b, front), P(-L2, front_b, front)], (*n, 0))
    box(0, -BOX_W / 2 + wall / 2, BOX_L, wall, BOX_FRONT, BOX_BACK, METAL)                 # the back, up to the hinges
    for a_ in (-BOX_L / 2 + 0.03, BOX_L / 2 - 0.03):                                       # the two stays
        box(a_, BOX_W / 2 - 0.03, 0.025, 0.025, BOX_FRONT - 0.04, BOX_BACK + (front - BOX_BACK) * BOX_W / (front_b - back_b), METAL, 3)
    lot = (h[0] << 8) | h[1]
    hues = (WOOD, RED, PALE, YELLOW, PAINT, GREEN, PALE, WOOD)
    for r, b_ in enumerate((0.21, 0.0, -0.21)):                                             # three ranks of books, the tallest at the back
        a = -BOX_L / 2 + wall + 0.02
        k = 0
        while a < BOX_L / 2 - wall - 0.1:
            w = 0.10 + ((lot >> (k % 9)) + r * 3 + k) % 5 * 0.045
            w = min(w, BOX_L / 2 - wall - 0.02 - a)
            tall = 0.17 + r * 0.035 + ((lot >> (k % 7)) + k) % 4 * 0.012
            if ((lot >> (k % 11)) + r + k) % 9:                                             # a gap where one was sold
                box(a + w / 2, b_, w - 0.012, 0.17, 0.08, 0.08 + tall, hues[(lot + k * 3 + r * 5) % 8], k * 7 + r * 31)
            a += w
            k += 1
    k = 0
    a = -BOX_L / 2 + 0.12
    while a < BOX_L / 2 - 0.2:                                                              # prints hung in a row under the roof's edge
        w = 0.20 + ((lot >> (k % 8)) + k) % 3 * 0.07
        tall = 0.26 + ((lot >> (k % 5)) + k * 2) % 3 * 0.07
        if a + w > BOX_L / 2 - 0.06:
            break
        if ((lot >> (k % 6)) + k) % 4:
            box(a + w / 2, front_b - 0.05, w, 0.015, front - 0.07 - tall, front - 0.07, (PALE, WOOD, PALE, YELLOW)[(lot + k) % 4], 40 + k * 9, bottom=True)
        a += w + 0.06
        k += 1
    if lot % 3 == 0:                                                                        # a frame or two stood against the parapet
        for j, a_ in enumerate((-0.55, 0.35)[:1 + lot % 2]):
            box(a_, 0.15 - OVER + 0.05, 0.62, 0.04, -RISE + 0.02, -RISE + 0.80, (WOOD, PALE)[(lot >> 3) + j & 1], 60 + j * 13)
