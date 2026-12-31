"""Graffiti, drawn by rule: tags, throw-ups, pieces, stencils and paste-ups on the city's walls, as terraces and doors
are drawn, never surveyed.

OpenStreetMap maps almost no graffiti, and what is on a wall changes week by week; what is known is where it comes
back. So the export (export.py `_graffiti`) lists the walls where graffiti goes in the real city and this module
decides, by lot from the wall's own seed, what stands on each, and draws it.

The vocabulary (all of it invented for this project: no writer's real tag or piece is copied, the letterforms are drawn
at random from strokes on a small grid and do not spell a word, nothing is a brand):
  tag       one quick line of joined strokes with a flourish, 30 to 90 cm long, one colour
  throwup   two or three bubble letters, an outline and a flat fill, 1 to 2 m
  piece     a block of interlocking letterforms in three or four colours, an outline, a drop shadow, a few highlights,
            2 to 5 m, sometimes over a rolled ground
  stencil   a single-colour figure cut clean with small bridges, 20 to 70 cm: a bird, a cat, a rat, a hand, a bicycle,
            a heart, a crown, an umbrella, a balloon, a face that is nobody's, marching figures, a fish, a star, a key
  pasteup   paper posters and stickers in a cluster: plain rectangles and discs, an abstract print on some

Where (the export's `kind` of wall, each with its multiplier in the config):
  front     the ground floor of a street front with no shop and no door or front drawn by hand, between the rule's
            windows and its door bay (look.ts lays them out; `free_spans` follows it): tags, stencils and paste-ups on
            the piers at 0.9 to 1.9 m, low tags and throw-ups under the window sills
  gable     a party wall bare over a lower neighbour: throw-ups and pieces, from just over the neighbour's roof
  quay      the quay walls of a river's lower quays and the walls under bridges, seen from the quay
  railway   the retaining walls along the railway's cutting, seen from the tracks
  canal     the walls of a canal or a basin, from the water up to the street
  spot      a place known for graffiti (`spots:` in config/graffiti.yaml): a wall covered edge to edge, layer over layer
Never on a landmark's model, a door, house or shop front drawn by hand, a school, nor across a window, a door or a
shop front the rule draws: a building with a shop keeps its ground floor clean.

How much: config/graffiti.yaml (its header explains every word): rates a hundred metres of each kind of wall, a
multiplier by arrondissement, by zone and by street, and `volume` over all. Where interim/graffiti.json exists (the
City's reports of graffiti cleaned off, by address: the `wall` counts within `reports.reach_m` of a place) they
take the place of the arrondissement and street multipliers, through a mapping with a firm ceiling (`reports:` in the
config): reports say where graffiti comes back, not what is on a wall today, so they are read as a likelihood, never
as a census, and never one work per report. Throw-ups and pieces stand on fronts and gables only at the busiest
places. The zones count either way. A tag on a rolled-down shop shutter is drawn by the viewer (trades.ts
`shutterTag`), so that it goes up with the shutter.

Drawn as flat shapes a centimetre or two proud of the wall, in the hand washes (shopfronts.WASH, look.ts HAND; the
spray colours are its last eight), with no outline of the engine's own: an outline is a shape of its own, behind.
"""
from __future__ import annotations

import json
import math
import zlib

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box as rect

from . import area, memo
from .shopfronts import WASH

FILE = area.ROOT / "config" / "graffiti.yaml"
REPORTS = area.INTERIM / "graffiti.json"
PLACED = area.OUT / "graffiti_placed.json"
KINDS = ("tag", "throwup", "piece", "stencil", "pasteup")
WALLS = ("front", "gable", "quay", "railway", "canal", "spot")
PAINT = 165                       # COLOR_0.a of a hand wash (shopfronts.PAINT)
REPORT_REACH = 15.0               # m: the reports that count for a place on a wall
PROUD = 0.012                     # m: the first layer's distance from the wall; each layer over it 3 mm more
STEP = 1.6                        # m: the slots along a wall where the lot is drawn

INK = ["black", "white", "silver", "red", "sky", "blue", "magenta", "turquoise", "yellow", "orange", "violet", "spray-green"]
TAG_INK = ["black", "black", "black", "white", "silver", "red", "sky", "blue"]
FILL = ["silver", "white", "yellow", "sky", "turquoise", "magenta", "orange", "spray-green", "violet", "red", "pale-yellow", "blossom"]
LINE = ["black", "black", "navy", "red", "violet", "anthracite", "blue"]
GROUND = ["blue", "navy", "black", "anthracite", "turquoise", "violet", "slate", "dark-red", "spray-green"]
PAPER = ["white", "cream", "pale-yellow", "pale-grey", "rose", "pale-green", "sand", "salmon"]
STENCIL_INK = ["black", "black", "black", "white", "red", "sky", "anthracite"]


def wash(name: str) -> tuple:
    return (6, WASH.index(name), 0, PAINT)


def config() -> dict:
    return (memo.yaml(FILE) or {}) if FILE.exists() else {}


# ---------------------------------------------------------------- lots

class Lot:
    """A seeded draw: the same seed, the same graffiti, at every export."""

    def __init__(self, *seed):
        self.r = np.random.default_rng(zlib.crc32("|".join(map(str, seed)).encode()))

    def u(self, a=0.0, b=1.0):
        return float(self.r.uniform(a, b))

    def i(self, n):
        return int(self.r.integers(0, n))

    def pick(self, seq):
        return seq[self.i(len(seq))]


def chance(*seed) -> float:
    """A number in [0, 1) that is the same for the same seed (the lot of one slot)."""
    return zlib.crc32("|".join(map(str, seed)).encode()) / 2 ** 32


# ---------------------------------------------------------------- letterforms (invented, on a 3 by 4 grid)

# the points of the grid a stroke may join: x 0..2, y 0..3 (y up)
_EDGES = [((0, 0), (0, 3)), ((2, 0), (2, 3)), ((0, 3), (2, 3)), ((0, 0), (2, 0)), ((0, 1.5), (2, 1.5)), ((1, 0), (1, 3)),
          ((0, 3), (2, 0)), ((0, 0), (2, 3)), ((0, 3), (1, 1.5)), ((1, 1.5), (2, 3)), ((0, 1.5), (2, 0)), ((0, 1.5), (2, 3)),
          ((1, 3), (2, 1.5)), ((0, 0), (1, 3)), ((1, 3), (2, 0)), ((0, 2), (2, 2))]


def glyph(lot: Lot) -> list:
    """The skeleton of one letterform: a stem and two or three strokes more, so that it reads as a letter and is none."""
    stem = lot.pick([0, 1, 5])
    rest = [k for k in range(len(_EDGES)) if k != stem]
    ks = [stem] + [rest[j] for j in lot.r.choice(len(rest), size=lot.i(2) + 2, replace=False)]
    return [_EDGES[k] for k in ks]


def _skeleton_lines(n: int, lot: Lot, h: float, gap: float, slant: float, jitter: float):
    """n letterforms side by side, each a MultiLineString, h high, overlapping by `gap` (negative: apart)."""
    out, x = [], 0.0
    for k in range(n):
        g = glyph(lot)
        sc = h / 3.0
        w = 2 * sc * lot.u(0.8, 1.15)
        dy = lot.u(-jitter, jitter) * h
        lines = [LineString([(x + p[0] / 2 * w + p[1] * sc * slant, p[1] * sc + dy) for p in seg]) for seg in g]
        rot = lot.u(-9, 9)
        ml = affinity.rotate(shapely.MultiLineString(lines), rot, origin=(x + w / 2, h / 2))
        out.append(ml)
        x += w - gap
    return out


# ---------------------------------------------------------------- the vocabulary: each returns [(polygon in (s, z), wash, layer)]
# (s across, z up, both in metres from the item's bottom-left; a tag returns strokes instead, as ("strokes", [...]))

_STROKE = {   # one letter of a tag as a path in a 1 by 1 box: loops, arches, stems with a return (no letter of an alphabet)
    "loop": [(0.9, 0.7), (0.5, 1.0), (0.05, 0.6), (0.3, 0.05), (0.85, 0.3), (0.95, 0.0)],
    "arch": [(0.0, 0.0), (0.05, 0.85), (0.5, 1.0), (0.85, 0.6), (0.9, 0.0)],
    "cup": [(0.0, 1.0), (0.1, 0.15), (0.5, 0.0), (0.85, 0.3), (0.95, 1.0), (1.0, 0.0)],
    "stem": [(0.2, 0.0), (0.35, 1.45), (0.55, 0.9), (0.15, 0.5), (0.9, 0.0)],
    "zig": [(0.0, 1.0), (0.9, 1.0), (0.05, 0.0), (1.0, 0.05)],
    "hook": [(0.1, 1.2), (0.3, 0.0), (0.8, 0.4), (0.4, 0.6), (1.0, 0.0)],
    "wave": [(0.0, 0.3), (0.3, 0.9), (0.6, 0.1), (1.0, 0.8)],
}


def _chaikin(pts, n=2):
    P = np.asarray(pts, float)
    for _ in range(n):
        Q = [P[0]]
        for p, q in zip(P[:-1], P[1:]):
            Q += [0.75 * p + 0.25 * q, 0.25 * p + 0.75 * q]
        Q.append(P[-1])
        P = np.array(Q)
    return P


def make_tag(lot: Lot, width: float):
    """One quick line: three to six letters of loops, arches and stems run together in one stroke, slanted, smoothed
    as a hand at speed smooths them, and a flourish back under the word."""
    n = lot.i(4) + 3
    lw = width / (n + 0.6)
    h = min(lot.u(0.16, 0.30), lw * 1.6)
    slant = lot.u(0.2, 0.5)
    pts = []
    for k in range(n):
        st = _STROKE[lot.pick(list(_STROKE))]
        sx, sy = lw * lot.u(0.8, 1.15), h * lot.u(0.8, 1.2)
        pts += [(k * lw + x * sx + y * sy * slant, y * sy) for x, y in st]
    if lot.u() < 0.75:                                      # the flourish: back under the word, ending in a hook
        y = -h * lot.u(0.25, 0.45)
        e = pts[-1]
        pts += [(e[0] + lw * 0.4, y * 0.5), (e[0], y), (lw * lot.u(0.0, 1.0), y + lot.u(-0.03, 0.03)), (lw * lot.u(-0.4, 0.0), y + h * 0.3)]
    P = _chaikin(pts, 1)
    P[:, 1] += h * 0.5
    strokes = [P.tolist()]
    if lot.u() < 0.4:                                       # a crown, a halo or a dash over it
        cx, top = lot.u(0.1, 0.7) * width, P[:, 1].max() + 0.04
        strokes.append(lot.pick([[(cx, top), (cx + 0.04, top + 0.07), (cx + 0.08, top + 0.01), (cx + 0.12, top + 0.07), (cx + 0.16, top)],
                                 _chaikin([(cx, top), (cx + 0.1, top + 0.05), (cx + 0.2, top)], 2).tolist(),
                                 [(cx, top), (cx + 0.18, top + 0.02)]]))
    th = lot.u(0.016, 0.03)
    return ("strokes", strokes, th, lot.pick(TAG_INK))


def make_throwup(lot: Lot, width: float, height: float = 2.0):
    """Two or three bubble letters: an outline, a flat fill, sometimes a second outline."""
    n = lot.i(2) + 2
    h = min(width / (n * 0.62), lot.u(0.55, 1.0), height / 1.3)
    sk = _skeleton_lines(n, lot, h * 0.7, -h * 0.08, lot.u(0.0, 0.25), 0.06)
    r = h * lot.u(0.11, 0.14)
    body = shapely.union_all([s.buffer(r, quad_segs=3) for s in sk]).simplify(0.015)
    body = affinity.translate(body, -body.bounds[0], -body.bounds[1])
    fill, line = lot.pick(FILL), lot.pick(LINE)
    while line == fill:
        line = lot.pick(LINE)
    out = []
    if lot.u() < 0.4:
        out.append((body.buffer(h * 0.09, quad_segs=2).simplify(0.02), lot.pick(["white", "silver", "yellow"]), 0))
    out.append((body.buffer(h * 0.045, quad_segs=2).simplify(0.02), line, 1))
    out.append((body, fill, 2))
    if lot.u() < 0.5:                                       # a shine on each letter
        x0, y0, x1, y1 = body.bounds
        for k in range(n):
            c = Point(x0 + (k + 0.3) * (x1 - x0) / n, y1 - h * 0.18)
            out.append((c.buffer(h * 0.045, quad_segs=1).intersection(body), "white", 3))
    return out


def make_piece(lot: Lot, width: float, height: float):
    """A block of interlocking letterforms: a rolled ground, a drop shadow, an outline, a fill in two colours split
    by a wave, highlights."""
    n = lot.i(3) + 3
    h = min(height, width / (n * 0.62)) * 0.78
    sk = _skeleton_lines(n, lot, h, h * lot.u(0.05, 0.18), lot.u(0.05, 0.3), 0.08)
    r = h * lot.u(0.11, 0.15)
    style = lot.pick(["round", "mitre", "mitre"])
    parts = [s.buffer(r, quad_segs=2, cap_style="round" if style == "round" else "square",
                      join_style="round" if style == "round" else "mitre") for s in sk]
    if lot.u() < 0.6:                                       # arrows off some stroke ends
        for s in sk:
            for ln in s.geoms:
                if lot.u() < 0.18:
                    a, b = np.asarray(ln.coords[-2]), np.asarray(ln.coords[-1])
                    d = (b - a) / max(np.hypot(*(b - a)), 1e-6)
                    nn = np.array([-d[1], d[0]])
                    tip = b + d * r * 2.6
                    parts.append(Polygon([b + nn * r * 1.7, tip, b - nn * r * 1.7]))
    body = shapely.union_all(parts).simplify(0.02)
    body = affinity.translate(body, -body.bounds[0] + 0.1, -body.bounds[1] + 0.12)
    x0, y0, x1, y1 = body.bounds
    out = []
    if lot.u() < 0.5:                                       # a ground rolled on first
        g = rect(0, 0, x1 + 0.12, y1 + 0.14)
        if lot.u() < 0.5:
            g = g.buffer(-0.2).buffer(0.2, quad_segs=2)
        out.append((g, lot.pick(GROUND), 0))
        if lot.u() < 0.6:                                   # with splashes or bubbles round the letters
            for k in range(lot.i(6) + 3):
                c = Point(lot.u(0, x1), lot.u(0, y1))
                out.append((c.buffer(lot.u(0.04, 0.16) * h, quad_segs=2), lot.pick(INK), 1))
    line = lot.pick(["black", "black", "navy", "anthracite", "white"])
    shadow = lot.pick(["black", "anthracite", "navy", "violet", "dark-red"])
    sx, sy = h * 0.06, -h * 0.06
    out.append((affinity.translate(body.buffer(h * 0.05, join_style="mitre"), sx, sy).simplify(0.02), shadow, 2))
    out.append((body.buffer(h * 0.05, join_style="mitre").simplify(0.02), line, 3))
    f1, f2 = lot.pick(FILL), lot.pick(FILL)
    while f2 == f1:
        f2 = lot.pick(FILL)
    out.append((body, f1, 4))
    yw = y0 + (y1 - y0) * lot.u(0.35, 0.6)
    amp, per = (y1 - y0) * 0.07, lot.u(0.4, 0.9)
    wave = Polygon([(x0 - 1, y0 - 1)] + [(x, yw + amp * math.sin(x / per * 2 * math.pi)) for x in np.linspace(x0 - 1, x1 + 1, 24)] + [(x1 + 1, y0 - 1)])
    out.append((body.intersection(wave).simplify(0.02), f2, 5))
    for k in range(lot.i(4) + 3):                           # highlights: small bars and four-point stars
        c = np.array([lot.u(x0, x1), lot.u(yw, y1)])
        if not body.contains(Point(*c)):
            continue
        if lot.u() < 0.5:
            s_ = lot.u(0.04, 0.09) * h * 2
            star = Polygon([(c[0], c[1] + s_), (c[0] + s_ * 0.2, c[1] + s_ * 0.2), (c[0] + s_, c[1]), (c[0] + s_ * 0.2, c[1] - s_ * 0.2),
                            (c[0], c[1] - s_), (c[0] - s_ * 0.2, c[1] - s_ * 0.2), (c[0] - s_, c[1]), (c[0] - s_ * 0.2, c[1] + s_ * 0.2)])
            out.append((star, "white", 6))
        else:
            out.append((affinity.rotate(rect(c[0], c[1], c[0] + h * 0.18, c[1] + h * 0.035), 30, origin=tuple(c)), "white", 6))
    return out


def _circle(x, y, r, n=2):
    return Point(x, y).buffer(r, quad_segs=n)


def _stencil_shape(motif: str, lot: Lot) -> Polygon:
    """A motif in a 1 m box, as one polygon with its bridges cut (thin gaps where a stencil's card holds)."""
    C, U = _circle, shapely.union_all
    if motif == "bird":
        s = U([affinity.scale(C(0.45, 0.45, 0.22, 3), 1.5, 1.0),
               C(0.78, 0.6, 0.1, 3), Polygon([(0.86, 0.62), (1.0, 0.58), (0.86, 0.56)]), Polygon([(0.15, 0.5), (0.0, 0.62), (0.05, 0.4)]),
               Polygon([(0.35, 0.55), (0.55, 0.95), (0.6, 0.5)]), rect(0.4, 0.1, 0.43, 0.3), rect(0.52, 0.1, 0.55, 0.3)])
        s = s.difference(C(0.8, 0.63, 0.025, 1))
    elif motif == "cat":
        s = U([affinity.scale(C(0.45, 0.35, 0.25, 3), 1.0, 1.25), C(0.5, 0.78, 0.16, 3),
               Polygon([(0.36, 0.86), (0.38, 1.0), (0.47, 0.9)]), Polygon([(0.53, 0.9), (0.62, 1.0), (0.64, 0.86)]),
               LineString([(0.7, 0.1), (0.9, 0.2), (0.92, 0.45)]).buffer(0.04)])
        s = s.difference(U([C(0.45, 0.8, 0.03, 1), C(0.56, 0.8, 0.03, 1)]))
    elif motif == "rat":
        s = U([affinity.scale(C(0.45, 0.3, 0.2, 3), 1.6, 1.0), C(0.78, 0.36, 0.11, 3), Polygon([(0.86, 0.4), (1.0, 0.3), (0.86, 0.28)]),
               C(0.74, 0.5, 0.06, 2), LineString([(0.15, 0.25), (0.0, 0.15), (0.05, 0.02)]).buffer(0.02),
               rect(0.3, 0.05, 0.34, 0.15), rect(0.58, 0.05, 0.62, 0.15)])
        s = s.difference(C(0.82, 0.38, 0.02, 1))
    elif motif == "hand":
        palm = rect(0.3, 0.1, 0.7, 0.55).buffer(0.04, quad_segs=2)
        fingers = [rect(0.3 + k * 0.105, 0.55, 0.38 + k * 0.105, 0.55 + L) for k, L in enumerate((0.3, 0.38, 0.36, 0.28))]
        thumb = affinity.rotate(rect(0.12, 0.3, 0.32, 0.38), 35, origin=(0.32, 0.34))
        s = U([palm, *fingers, thumb])
    elif motif == "bicycle":
        ring = lambda x: C(x, 0.25, 0.22, 4).difference(C(x, 0.25, 0.18, 4))
        frame = U([LineString(p).buffer(0.025) for p in ([(0.22, 0.25), (0.45, 0.25), (0.65, 0.55), (0.35, 0.55), (0.22, 0.25)],
                                                         [(0.45, 0.25), (0.33, 0.62)], [(0.65, 0.55), (0.78, 0.25)], [(0.65, 0.55), (0.62, 0.68), (0.7, 0.7)])])
        s = U([ring(0.22), ring(0.78), frame, rect(0.27, 0.62, 0.4, 0.66)])
    elif motif == "heart":
        s = U([C(0.32, 0.62, 0.2, 4), C(0.68, 0.62, 0.2, 4), Polygon([(0.13, 0.57), (0.5, 0.08), (0.87, 0.57), (0.5, 0.62)])])
    elif motif == "crown":
        s = Polygon([(0.1, 0.2), (0.9, 0.2), (0.95, 0.75), (0.75, 0.5), (0.5, 0.85), (0.25, 0.5), (0.05, 0.75)])
        s = U([s, C(0.05, 0.78, 0.05, 2), C(0.5, 0.88, 0.05, 2), C(0.95, 0.78, 0.05, 2)])
    elif motif == "umbrella":
        dome = C(0.5, 0.55, 0.42, 4).intersection(rect(0, 0.55, 1, 1)).difference(U([C(x, 0.55, 0.1, 2) for x in (0.17, 0.39, 0.61, 0.83)]))
        s = U([dome, rect(0.48, 0.12, 0.52, 0.6), LineString([(0.5, 0.14), (0.5, 0.06), (0.4, 0.06), (0.4, 0.12)]).buffer(0.02)])
    elif motif == "balloon":
        s = U([affinity.scale(C(0.6, 0.7, 0.2, 4), 1.0, 1.2), Polygon([(0.57, 0.46), (0.63, 0.46), (0.6, 0.5)]),
               LineString([(0.6, 0.46), (0.55, 0.3), (0.62, 0.18), (0.5, 0.0)]).buffer(0.012), C(0.3, 0.12, 0.08, 2)])
    elif motif == "face":                                   # nobody's: a round face with a grin
        s = C(0.5, 0.5, 0.42, 4).difference(U([C(0.36, 0.6, 0.07, 2), C(0.64, 0.6, 0.07, 2),
                                                C(0.5, 0.34, 0.2, 3).intersection(rect(0, 0, 1, 0.34))]))
    elif motif == "march":                                  # a short row of marching figures
        figs = []
        for k in range(4):
            x = 0.12 + k * 0.25
            figs += [C(x, 0.82, 0.06, 2), rect(x - 0.04, 0.45, x + 0.04, 0.74),
                     LineString([(x, 0.47), (x - 0.07, 0.05)]).buffer(0.025), LineString([(x, 0.47), (x + 0.07, 0.05)]).buffer(0.025),
                     LineString([(x, 0.7), (x + 0.1, 0.55)]).buffer(0.02)]
        s = U(figs)
    elif motif == "fish":
        s = U([affinity.scale(C(0.42, 0.5, 0.25, 3), 1.4, 0.8), Polygon([(0.75, 0.5), (1.0, 0.75), (1.0, 0.25)])]).difference(C(0.2, 0.55, 0.035, 1))
    elif motif == "star":
        s = Polygon([(0.5 + 0.48 * math.cos(math.pi / 2 + k * math.pi / 5) * (1 if k % 2 == 0 else 0.42),
                      0.5 + 0.48 * math.sin(math.pi / 2 + k * math.pi / 5) * (1 if k % 2 == 0 else 0.42)) for k in range(10)])
    else:                                                   # key
        s = U([C(0.25, 0.5, 0.18, 3).difference(C(0.25, 0.5, 0.08, 2)), rect(0.4, 0.47, 0.95, 0.53), rect(0.8, 0.35, 0.85, 0.47), rect(0.68, 0.38, 0.73, 0.47)])
    # the bridges: two or three thin cuts across the figure, as the card leaves them
    x0, y0, x1, y1 = s.bounds
    for k in range(lot.i(2) + 1):
        y = y0 + (y1 - y0) * lot.u(0.3, 0.7)
        s = s.difference(affinity.rotate(rect(x0 - 0.1, y - 0.007, x1 + 0.1, y + 0.007), lot.u(-30, 30), origin=((x0 + x1) / 2, y)))
    return s


MOTIFS = ("bird", "cat", "rat", "hand", "bicycle", "heart", "crown", "umbrella", "balloon", "face", "march", "fish", "star", "key")


def make_stencil(lot: Lot, size: float, motif: str | None = None):
    m = motif or lot.pick(MOTIFS)
    s = _stencil_shape(m, lot)
    if lot.u() < 0.5:
        s = affinity.scale(s, -1, 1, origin=(0.5, 0.5))
    s = affinity.scale(s, size, size, origin=(0, 0)).simplify(0.006)
    s = affinity.translate(s, -s.bounds[0], -s.bounds[1])
    return [(s, lot.pick(STENCIL_INK), 0)]


def make_pasteup(lot: Lot, width: float):
    """Posters and stickers: plain sheets, some with an abstract print, a sticker or two."""
    out = []
    x = 0.0
    for k in range(lot.i(4) + 2):
        w, h = lot.u(0.12, 0.42), lot.u(0.12, 0.55)
        if x + w > width:
            break
        y = lot.u(0.0, 0.25)
        sheet = affinity.rotate(rect(x, y, x + w, y + h), lot.u(-6, 6))
        out.append((sheet, lot.pick(PAPER), k % 2))
        if lot.u() < 0.6:                                   # a printed image: a block or a disc of one ink
            c = sheet.centroid
            mark = _circle(c.x, c.y, min(w, h) * 0.28, 2) if lot.u() < 0.5 else rect(c.x - w * 0.3, c.y - h * 0.15, c.x + w * 0.3, c.y + h * 0.25)
            out.append((mark.intersection(sheet), lot.pick(["black", "red", "blue", "anthracite", "magenta"]), 2 + k % 2))
        x += w * lot.u(0.6, 1.1)
    for k in range(lot.i(3)):                               # stickers
        out.append((_circle(lot.u(0, max(width - 0.1, 0.1)), lot.u(0.3, 0.7), lot.u(0.03, 0.05), 2), lot.pick(INK), 4))
    if not out:
        out.append((rect(0, 0, min(width, 0.2), 0.28), lot.pick(PAPER), 0))
    return out


def make(kind: str, seed, width: float, height: float = 1.0, motif=None):
    lot = Lot(kind, seed)
    if kind == "tag":
        return make_tag(lot, width)
    if kind == "throwup":
        return make_throwup(lot, width, height)
    if kind == "piece":
        return make_piece(lot, width, height)
    if kind == "stencil":
        return make_stencil(lot, min(width, height), motif)
    return make_pasteup(lot, width)


# ---------------------------------------------------------------- drawing

def _tri(poly):
    from .export import _triangulate
    return _triangulate(poly)


def shapes_size(shapes) -> tuple[float, float]:
    """(width, height) of what `make` returned."""
    if shapes and shapes[0] == "strokes":
        pts = np.array([p for s in shapes[1] for p in s])
        return float(pts[:, 0].max() - pts[:, 0].min()), float(pts[:, 1].max() - pts[:, 1].min())
    b = shapely.union_all([g for g, _, _ in shapes]).bounds
    return b[2] - b[0], b[3] - b[1]


def draw(m, item: dict) -> int:
    """One item on its wall: `a` the wall point (Lambert-93) where s = 0, `t` along the wall, `n` out of it, `z` the
    foot (the scene's height), `s` where it starts along the wall. Returns the triangles drawn."""
    shapes = make(item["kind"], item["seed"], item["w"], item.get("h", 1.0), item.get("motif"))
    a, t, n = np.asarray(item["a"], float), np.asarray(item["t"], float), np.asarray(item["n"], float)
    s0, z0, lift = item["s"], item["z"], item.get("lift", 0.0)
    nrm = (float(n[0]), float(n[1]), 0.0)
    tris = 0

    def put(verts, tri, col, d):
        nonlocal tris
        V = np.asarray(verts, float)
        pos = np.column_stack([a[0] + t[0] * (s0 + V[:, 0]) + n[0] * d, a[1] + t[1] * (s0 + V[:, 0]) + n[1] * d, z0 + V[:, 1]])
        T = np.asarray(tri, np.int64).reshape(-1, 3)
        A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
        ccw = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0]) >= 0
        T = np.where(ccw[:, None], T, T[:, ::-1])
        m.add(pos, nrm, col, V, (0, 0), T.ravel())
        tris += len(T)

    base = PROUD + lift
    if shapes and shapes[0] == "strokes":
        _, strokes, th, ink = shapes
        col = wash(ink)
        V, T = [], []
        for st in strokes:
            for p, q in zip(st[:-1], st[1:]):
                p, q = np.asarray(p, float), np.asarray(q, float)
                L = float(np.hypot(*(q - p)))
                if L < 1e-3:
                    continue
                d = (q - p) / L
                e = np.array([-d[1], d[0]]) * th / 2
                p, q = p - d * th / 2, q + d * th / 2         # each stroke runs on half its width: the joints close
                k = len(V)
                V += [p - e, q - e, q + e, p + e]
                T += [k, k + 1, k + 2, k, k + 2, k + 3]
        if V:
            put(V, T, col, base)
        return tris
    for g, ink, layer in shapes:
        for p in getattr(g, "geoms", [g]):
            if p.geom_type != "Polygon" or p.is_empty or p.area < 1e-5:
                continue
            verts, tri = _tri(p)
            if len(tri):
                put(np.asarray(verts)[:, :2], tri, wash(ink), base + 0.003 * layer)
    return tris


# ---------------------------------------------------------------- how much, where

class Density:
    """The multiplier for a place: the City's reports where they exist, else the config's table."""

    def __init__(self, cfg: dict, ox: float, oy: float, arrondissements: list):
        self.cfg = cfg
        self.volume = float(cfg.get("volume", 1.0))
        self.ox, self.oy = ox, oy
        self.reports = None
        if REPORTS.exists():
            d = json.loads(REPORTS.read_text())
            pts = [(p["at_m"][0] + ox, p["at_m"][1] + oy, float(p.get("wall", 0)), float(p.get("shutter", 0))) for p in d.get("points", [])]
            if pts:
                self.reports = np.array(pts)
                self.tree = shapely.STRtree([Point(x, y) for x, y, _, _ in pts])
                self.years = d.get("years", [])
        arr = cfg.get("arrondissements") or {}
        self.arr = float(np.mean([float(arr.get(a, arr.get(str(a), 1.0))) for a in arrondissements])) if arrondissements else 1.0
        from .common import TO_L93
        self.zones = []
        for z in cfg.get("zones") or []:
            X, Y = TO_L93.transform(*z["at"][:2])
            self.zones.append((Point(X, Y).buffer(float(z.get("radius_m", 200))), float(z["factor"])))
        self.streets = {str(k).lower(): float(v) for k, v in (cfg.get("streets") or {}).items()}
        self.floor = {str(k): float(v) for k, v in (cfg.get("floor") or {}).items()}

    def reported(self, x: float, y: float) -> float:
        reach = float((self.cfg.get("reports") or {}).get("reach_m", REPORT_REACH))
        idx = self.tree.query(Point(x, y).buffer(reach), predicate="intersects")
        return float(self.reports[idx, 2].sum()) if len(idx) else 0.0

    def zone(self, x: float, y: float) -> float:
        """The quarters' multipliers (with the reports or without): an island kept clean, the canal's banks."""
        f, p = 1.0, Point(x, y)
        for g, k in self.zones:
            if g.contains(p):
                f *= k
        return f

    def factor(self, x: float, y: float, street: str | None) -> tuple:
        """(likelihood, big): the share of a wall's slots that carry something, at the config's rates, and whether
        throw-ups and pieces may stand here. With the City's reports: wall reports within `reach_m`, mapped through
        `reports` (none below `none_below`, rising to 1 at `full_at`, never above); throw-ups and pieces only from
        `big_at`. Without them: the table's arrondissement, quarters and streets, and big walls everywhere."""
        if self.reports is not None:
            m = self.cfg.get("reports") or {}
            r = self.reported(x, y)
            lo, hi = float(m.get("none_below", 2)), float(m.get("full_at", 30))
            g = min(1.0, max(0.0, (r - lo) / max(hi - lo, 1e-6))) ** float(m.get("curve", 1.0))
            z = self.zone(x, y)
            return self.volume * g * z, r >= float(m.get("big_at", 25)) and z >= 1.0
        f = self.volume * self.arr * self.zone(x, y)
        if street:
            f *= self.streets.get(street.lower(), 1.0)
        return f, True


def rates(cfg: dict) -> dict:
    r = {w: {k: 0.0 for k in KINDS} for w in WALLS}
    for w, row in (cfg.get("rates") or {}).items():
        for k, v in (row or {}).items():
            r[w][k] = float(v)
    return r


SIZE = {"tag": (0.3, 0.9), "throwup": (1.0, 2.0), "piece": (2.0, 5.0), "stencil": (0.2, 0.7), "pasteup": (0.3, 0.9)}


def fill_wall(wall: dict, dens: Density, rate: dict, counts: dict) -> list:
    """The items along one wall: `wall` has `id`, `kind`, `a`, `t`, `n` (Lambert-93), `spans` [(s0, s1, z0, z1, which)]
    where graffiti may stand (z from the foot), `foot` (a function of s: the scene height of the ground under it),
    `street`. A slot every STEP m draws its lot; an item takes the room it needs and the next slot comes after it."""
    out = []
    a, t = np.asarray(wall["a"]), np.asarray(wall["t"])
    for k_, (s0, s1, z0, z1, which) in enumerate(wall["spans"]):
        s = s0 + STEP * chance(wall["id"], k_, "start")
        while s < s1 - 0.2:
            x, y = a + t * s
            f, big = dens.factor(float(x), float(y), wall.get("street"))
            f = max(f, dens.floor.get(wall["kind"], 0.0) * dens.volume * dens.zone(float(x), float(y)))
            room, tall = s1 - s, z1 - z0
            cand = [(k, rate[wall["kind"]][k] * f * STEP / 100.0) for k in KINDS
                    if k in which and (big or k not in ("throwup", "piece") or wall["kind"] in ("canal", "quay", "railway"))]
            total = sum(p for _, p in cand)
            u = chance(wall["id"], k_, round(s, 2))
            if total <= 0 or u >= min(total, 0.95):
                s += STEP
                continue
            acc, kind = 0.0, cand[-1][0]
            for k, p in cand:
                acc += p
                if u < acc * min(total, 0.95) / total:
                    kind = k
                    break
            lo, hi = SIZE[kind]
            seed = f"{wall['id']}:{round(s, 1)}"
            lot = Lot("size", seed)
            w = min(lot.u(lo, hi), room - 0.1)
            if w < lo * 0.8:
                s += STEP
                continue
            h = min(tall, w * 0.55) if kind in ("piece",) else tall
            item = {"kind": kind, "seed": seed, "w": round(w, 3), "h": round(h, 3)}
            shapes = make(kind, seed, w, h)
            sw, sh = shapes_size(shapes)
            if sh > tall + 0.05 or sw > room:
                if kind != "tag":
                    s += STEP
                    continue
            zf = z0 + max(0.0, (tall - sh)) * lot.u(0.1, 0.7) if kind != "tag" else z0 + lot.u(0.0, max(tall - sh, 0.0))
            sm = s + max(0.0, room - sw) * 0.0
            foot = wall["foot"](sm, sm + sw)
            out.append({**item, "a": [round(float(a[0]), 3), round(float(a[1]), 3)], "t": [round(float(t[0]), 5), round(float(t[1]), 5)],
                        "n": [round(float(wall["n"][0]), 5), round(float(wall["n"][1]), 5)], "s": round(float(sm), 3), "z": round(float(foot + zf), 3),
                        "wall": wall["kind"]})
            counts[wall["kind"]][kind] = counts[wall["kind"]].get(kind, 0) + 1
            s += sw + STEP * 0.6
    return out


def fill_spot(spot: dict, wall: dict, counts: dict) -> list:
    """A known wall covered edge to edge: pieces along it, throw-ups and stencils between and over, paste-ups, tags
    on top, layered (each layer a few millimetres further out)."""
    name = spot["name"]
    L, H = float(spot.get("length_m", 8.0)), float(spot.get("height_m", 2.5))
    full = float(spot.get("fill", 0.9))
    if "len" in wall:                                       # on the wall, never past its corners
        L = min(L, wall["len"] - 0.4)
        s0 = min(max(wall["s"] - L / 2, 0.2), wall["len"] - 0.2 - L)
    else:
        s0 = wall["s"] - L / 2
    zf = float(spot.get("foot_m", 0.3))
    a, t, n = wall["a"], wall["t"], wall["n"]
    foot = wall["foot"](s0, s0 + L)
    out = []

    def add(kind, s, z, w, h, layer, seed):
        out.append({"kind": kind, "seed": f"spot:{name}:{seed}", "w": round(w, 3), "h": round(h, 3), "a": a, "t": t, "n": n,
                    "s": round(s, 3), "z": round(foot + z, 3), "lift": round(0.025 * layer, 3), "wall": "spot"})
        counts["spot"][kind] = counts["spot"].get(kind, 0) + 1
    lot = Lot("spot", name)
    s = s0
    k = 0
    while H - zf >= 1.6 and s < s0 + L - 1.5:               # a run of pieces, the wall's height (a low band has none)
        w = min(lot.u(2.4, 4.5), s0 + L - s)
        if lot.u() < full:
            add("piece", s, zf, w, H - zf - 0.1, 0, k)
        s += w * lot.u(0.85, 1.0)
        k += 1
    for j in range(int(L * full * 1.2)):                    # throw-ups and stencils over and between
        kind = lot.pick(["throwup", "throwup", "stencil", "pasteup"])
        w = lot.u(*SIZE[kind])
        h = min(1.0, H - zf - 0.05)
        add(kind, s0 + lot.u(0, max(L - w, 0.1)), zf + lot.u(0, max(H - zf - h, 0.0)), w, h, 1, f"o{j}")
    for j in range(int(L * full * 2.0)):                    # tags on top of everything
        add("tag", s0 + lot.u(0, max(L - 0.9, 0.1)), lot.u(0.3, H - 0.4), lot.u(0.3, 0.9), 1.0, 2, f"t{j}")
    return out


# ---------------------------------------------------------------- the free stretches of a ground floor (look.ts)

def window_half(era: float, w: float) -> float:
    """Half the width of a ground-floor window of the rule's front (look.ts: ww, and its own for after 1940)."""
    if era > 5.5:
        return w * 0.5 - 0.22
    return (min(1.25, w * 0.48) * 0.5 if era < 0.5 else min(0.50, w * 0.27) if era < 1.5 else min(0.60, w * 0.25) if era < 3.5
            else min(0.58, w * 0.24) if era < 4.5 else min(1.05, w * 0.36))


def free_spans(U: float, nb: int, w: float, era: int, dbi: int, gf: float) -> list:
    """Where a ground floor of the rule (no shop) is bare wall, as (s0, s1, z0, z1, kinds): the piers between its
    windows from 0.9 to 1.9 m, the band under the sills from 0.25 to 0.9 m; never the door's bay."""
    margin = 0.55
    out = []
    if nb < 1:
        return [(0.3, U - 0.3, 0.6, min(1.9, gf - 0.3), ("tag", "stencil", "pasteup", "throwup"))] if U > 1.5 else []
    ww = window_half(era, w)
    edges = [0.0]
    for k in range(nb):
        uc = margin + (k + 0.5) * w
        if k == dbi:
            lo, hi = margin + k * w + 0.05, margin + (k + 1) * w - 0.05
            edges += [lo, hi]
            continue
        edges += [uc - ww - 0.14, uc + ww + 0.14]
        out.append((uc - ww, uc + ww, 0.25, 0.88, ("tag", "throwup", "stencil")))
    edges.append(U)
    for p, q in zip(edges[0::2], edges[1::2]):
        if q - p > 0.32:
            out.append((p + 0.04, q - 0.04, 0.9, min(1.95, gf - 0.25), ("tag", "stencil", "pasteup")))
    return out


# ---------------------------------------------------------------- the step: what the export placed

STATS = area.OUT / "graffiti_stats.json"


def table(s: dict) -> str:
    """How many of each kind on each kind of wall, and the triangles they cost."""
    rows = [f"{'wall':9}" + "".join(f"{k:>9}" for k in KINDS) + f"{'triangles':>11}"]
    for w in WALLS:
        c = s["counts"].get(w, {})
        if sum(c.values()) or s["walls"].get(w):
            rows.append(f"{w:9}" + "".join(f"{c.get(k, 0):>9}" for k in KINDS) + f"{s['triangles'].get(w, 0):>11}")
    tot = {k: sum(s["counts"].get(w, {}).get(k, 0) for w in WALLS) for k in KINDS}
    rows.append(f"{'all':9}" + "".join(f"{tot[k]:>9}" for k in KINDS) + f"{sum(s['triangles'].values()):>11}")
    return "\n".join(rows)


def run() -> dict:
    """The graffiti the export placed (out/graffiti_placed.json): how many of each kind, where, and what they cost.
    The placing is the export's; this step only counts it, and names a spot that found no wall."""
    from . import issues
    if not PLACED.exists():
        raise SystemExit("no out/graffiti_placed.json: run the export first")
    s = json.loads(PLACED.read_text())
    s["arrondissements"] = list(area.ARRONDISSEMENTS) if hasattr(area, "ARRONDISSEMENTS") else []
    s["kinds"] = {k: sum(s["counts"].get(w, {}).get(k, 0) for w in WALLS) for k in KINDS}
    print(f"graffiti by rule, density from {s['density']}, volume {s['volume']}")
    print(table(s))
    for sp in s.get("spots", []):
        print(f"  spot {sp['name']}: " + (f"{sp['items']} works at {sp['at_m']}, facing {sp['faces']}°" if sp.get("placed") else "no wall found"))
    issues.clear("graffiti_rule")
    lost = [sp["name"] for sp in s.get("spots", []) if not sp.get("placed")]
    if lost:
        issues.found("graffiti_spot_without_wall", f"{len(lost)} spot(s) of {FILE.name} found no wall within 25 m: " + ", ".join(lost),
                     step="graffiti_rule", n=len(lost), todo="check `at` and `faces` in the entry")
    STATS.write_text(json.dumps(s, indent=1))
    return s


if __name__ == "__main__":
    run()
