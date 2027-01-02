"""Graffiti, drawn by rule, and the works on walls drawn by hand (config/artworks.yaml): the layer of what is painted
on the walls, made apart from the cells.

The rule of the layer: what is *of* the city (a wall, its windows and door, the ground) is the cell's, made by the
export; what is *on* the walls is this layer, made by this step from the walls the export leaves (wallspans.py:
out/art_walls.json, out/art_edges.npy), into out/art/<cell>.glb beside the cells, which the viewer loads and drops with
each cell and draws with its own opacity. A change here, to config/graffiti.yaml or to config/artworks.yaml makes no
cell again and needs no export: `AREA=<name> uv run python -m pipeline.graffiti_rule` makes the whole layer in
seconds and writes only the files whose bytes changed. DRAW_VERSION and PLACE_VERSION, below, are bumped by hand.

OpenStreetMap maps almost no graffiti, and what is on a wall changes week by week; what is known is where it comes
back. So the export lists the walls where graffiti goes in the real city and this module decides, by lot from the
wall's own seed, what stands on each, and draws it.

The vocabulary (all of it invented for this project: no writer's real tag or piece is copied, the letterforms are drawn
at random from strokes on a small grid and do not spell a word, nothing is a brand):
  writers   an invented roster per area (`writers:` in the config, 40 by default): each a name (its letters, the same on
            every wall), a hand, an ink, a marker's width, a size, a mark, a throw-up of their own, a crew, a route the
            length of the area; their tags recur along it, a crew mate's beside it now and then
  tag       a writer's name in one line, in one of six hands: fast (slanted, a flourish), tall, round, angular, chunky (a
            fat marker that drips), hollow (the line drawn as its outline); with the writer's mark: an arrow, a star, a
            halo, quote marks, an underline, a crown, a number
  throwup   two or three bubble letters: a fill in an outline, hollow, chrome (silver in black) or one colour; by lot a
            drop shadow, a shine, drips, a cloud behind
  piece     interlocking letters in a style: blocks, wildstyle (arrows, joins), bubble or 3D (drawn back into depth), over
            a ground of its own (a cloud, bubbles, bars, stars), an outline, a shadow, two fills, highlights, and
            sometimes a character at one end
  roller    tall letters rolled in one colour high on a gable, a quay wall or a railway wall
  character one of five invented figures (blob, ghost, bean, bot, puss): nobody's likeness, no brand's mascot
  stencil   a figure cut clean with small bridges, 20 to 70 cm, of 34 motifs, or a short line in a script of no alphabet;
            one colour or two layers; often the street's own motif, sometimes repeated two or three times
  pasteup   paper: a cluster of posters, a row of the same poster, torn remnants, a cut-out silhouette, stickers (and a
            cluster of stickers at hand height by a street door)
  buff      where graffiti was cleaned: a rectangle or two of paint a shade off the wall's, sometimes a newer tag over it
A newer tag stands over some buff patches, throw-ups and pieces; `opacity` thins them, `aged` thins half of them more.

Where (the export's `kind` of wall, each with its rates in the config):
  front     the ground floor of a street front with no shop and no door or front drawn by hand, between the rule's
            windows and its door bay (look.ts lays them out; wallspans.free_spans follows it): tags, stencils, paste-ups
            and buff patches on the piers at 0.9 to 1.9 m, low tags, throw-ups and buff patches under the window sills
  gable     a party wall bare over a lower neighbour: throw-ups, pieces, rollers, characters
  quay      the quay walls of a river's lower quays and the walls under bridges, seen from the quay
  railway   the retaining walls along the railway's cutting, seen from the tracks
  canal     the walls of a canal or a basin, from the water up to the street
  spot      a place known for graffiti (`spots:` in config/graffiti.yaml): a wall covered edge to edge, layer over layer,
            kept off the rule's door and (but where `cover: all`) its windows
  hand      a work of config/artworks.yaml, on the wall OpenStreetMap's point (or the entry's `at`) lies on
Never on a landmark's model, a door, house or shop front drawn by hand, a school, nor across a window, a door or a
shop front the rule draws: a building with a shop keeps its ground floor clean.

How much: config/graffiti.yaml (its header explains every word): rates a hundred metres of each kind of wall, a
multiplier by arrondissement, by zone and by street, and `volume` over all. Where interim/graffiti.json exists (the
City's reports of graffiti cleaned off, by address: the `wall` counts within `reports.reach_m` of a place) they
take the place of the arrondissement and street multipliers, through a mapping with a firm ceiling (`reports:` in the
config): reports say where graffiti comes back, not what is on a wall today, so they are read as a likelihood, never
as a census, and never one work per report. Throw-ups, pieces, rollers and characters stand on fronts and gables only
at the busiest places. The zones count either way. A tag on a rolled-down shop shutter is the cell's, drawn by the
viewer (trades.ts `shutterTag`, wallspans.shutter_tags), so that it goes up with the shutter.

Drawn as flat shapes a centimetre or two proud of the wall, in the hand washes (shopfronts.WASH, look.ts HAND; the
spray colours are its last eight), with no outline of the engine's own: an outline is a shape of its own, behind.
A specimen sheet of every style: GRAFFITI_SHEET="x,y,bearing" (the viewer's metres) when running this step.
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
KINDS = ("tag", "throwup", "piece", "roller", "character", "stencil", "pasteup", "buff")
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


def wash(name: str, op: float = 1.0) -> tuple:
    """A hand wash for graffiti: COLOR_0.b is 16 + 100 x its opacity (look.ts: `graffiti`), never the 0 to 3 of a
    shop front's ground."""
    return (6, WASH.index(name), 16 + int(round(max(0.0, min(1.0, op)) * 100)), PAINT)


def opacity(cfg: dict, kind: str, seed, spot: dict | None = None) -> float:
    """How strongly a work shows (config/graffiti.yaml `opacity`): the kind's value or `all`, a spot's own if it has
    one; `aged` thins half the works, by their seed, by up to that much more, as older paint washed out."""
    o = cfg.get("opacity", 1.0)
    o = o if isinstance(o, dict) else {"all": o}
    base = float(o.get(kind, o.get("all", 1.0)))
    if spot is not None and "opacity" in spot:
        base = float(spot["opacity"])
    u = chance(seed, "age")
    base *= 1.0 - float(o.get("aged", 0.0)) * max(0.0, (u - 0.5) / 0.5)
    return round(max(0.0, min(1.0, base)), 2)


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


def _skeleton_lines(n: int, lot: Lot, h: float, gap: float, slant: float, jitter: float, rot: float = 9.0):
    """n letterforms side by side, each a MultiLineString, h high, overlapping by `gap` (negative: apart)."""
    out, x = [], 0.0
    for k in range(n):
        g = glyph(lot)
        sc = h / 3.0
        w = 2 * sc * lot.u(0.8, 1.15)
        dy = lot.u(-jitter, jitter) * h
        lines = [LineString([(x + p[0] / 2 * w + p[1] * sc * slant, p[1] * sc + dy) for p in seg]) for seg in g]
        r_ = lot.u(-rot, rot)
        ml = affinity.rotate(shapely.MultiLineString(lines), r_, origin=(x + w / 2, h / 2))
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


HANDS = ("fast", "tall", "round", "angular", "chunky", "hollow")
ORNAMENTS = ("arrow", "star", "halo", "quotes", "underline", "crown", "number")
THROWS = ("classic", "hollow", "chrome", "mono")
PIECES = ("blocks", "wild", "bubble", "3d")
GROUNDS = ("cloud", "bubbles", "bars", "stars", None)
_ROUND = ("loop", "arch", "cup", "wave")
_SHARP = ("zig", "stem", "hook")


def _ornament(kind: str, lot: Lot, P: np.ndarray, h: float) -> list:
    """The writer's mark beside the name, as stroke paths: an arrow off its end, a star, a halo over its first letter,
    quote marks, an underline, a crown, a number (two figures that are no digit of any script but read as one)."""
    x0, x1, top, bot = P[:, 0].min(), P[:, 0].max(), P[:, 1].max(), P[:, 1].min()
    if kind == "arrow":
        e = P[-1]
        tip = e + np.array([h * 0.8, h * 0.25])
        d = (tip - e) / np.hypot(*(tip - e))
        nn = np.array([-d[1], d[0]])
        return [[tuple(e), tuple(tip)], [tuple(tip - d * h * 0.25 + nn * h * 0.18), tuple(tip), tuple(tip - d * h * 0.25 - nn * h * 0.18)]]
    if kind == "star":
        cx, cy, r = x1 + h * 0.35, top - h * 0.1, h * 0.28
        pts = [(cx + r * math.cos(math.pi / 2 + k * 4 * math.pi / 5), cy + r * math.sin(math.pi / 2 + k * 4 * math.pi / 5)) for k in range(6)]
        return [pts]
    if kind == "halo":
        cx, cy = x0 + h * 0.4, top + h * 0.22
        return [[(cx + h * 0.35 * math.cos(a), cy + h * 0.1 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 13)]]
    if kind == "quotes":
        q = x1 + h * 0.15
        return [[(q, top), (q - h * 0.05, top - h * 0.2)], [(q + h * 0.14, top), (q + h * 0.09, top - h * 0.2)]]
    if kind == "underline":
        return [[(x0, bot - h * 0.15), (x1 + h * 0.2, bot - h * 0.1 + lot.u(-0.02, 0.02))]]
    if kind == "crown":
        cx = x0 + (x1 - x0) * lot.u(0.2, 0.6)
        t_ = top + h * 0.1
        return [[(cx, t_), (cx + h * 0.08, t_ + h * 0.3), (cx + h * 0.2, t_ + h * 0.08), (cx + h * 0.32, t_ + h * 0.3), (cx + h * 0.44, t_ + h * 0.08),
                 (cx + h * 0.56, t_ + h * 0.3), (cx + h * 0.64, t_)]]
    q, s = x1 + h * 0.25, h * 0.45                      # number: a stem with a flag, a double bow
    return [[(q, top - s * 0.75), (q + s * 0.15, top), (q + s * 0.15, top - s)],
            _chaikin([(q + s * 0.35, top), (q + s * 0.7, top - s * 0.15), (q + s * 0.45, top - s * 0.5), (q + s * 0.75, top - s * 0.75), (q + s * 0.35, top - s)], 2).tolist()]


def make_tag(lot: Lot, width: float, who: dict | None = None, style: str | None = None):
    """A writer's name in one line, in their hand: `fast` (slanted, smoothed at speed, a flourish under), `tall`
    (narrow and high), `round` (loops only, smoothed again), `angular` (zigs and stems, unsmoothed), `chunky` (a fat
    marker that drips under its low points), `hollow` (the line drawn as its outline). The letters are the writer's
    own (drawn from their name's seed, the same on every wall); the width of the marker, the size and the mark beside
    it are theirs too. Without a writer (a spot), a hand and letters by the work's lot."""
    who = who or {}
    st = style or who.get("hand") or lot.pick(HANDS)
    nl = Lot("name", who["id"]) if who.get("id") else lot
    n = int(who.get("letters", nl.i(4) + 3))
    size = float(who.get("size", lot.u(0.8, 1.2)))
    h = 0.22 * size
    lw = h * 0.85
    slant = {"fast": 0.4, "tall": 0.15, "round": 0.2, "angular": 0.0, "chunky": 0.25, "hollow": 0.2}[st]
    if st == "tall":
        h, lw = h * 1.9, lw * 0.6
    pool = _ROUND if st == "round" else _SHARP if st == "angular" else tuple(_STROKE)
    pts = []
    for k in range(n):
        sk = _STROKE[nl.pick(pool)]
        sx, sy = lw * nl.u(0.8, 1.15), h * nl.u(0.85, 1.15)
        pts += [(k * lw + x * sx + y * sy * slant, y * sy) for x, y in sk]
    if st == "fast" and nl.u() < 0.8:                       # the flourish: back under the word, ending in a hook
        y = -h * nl.u(0.25, 0.45)
        e = pts[-1]
        pts += [(e[0] + lw * 0.4, y * 0.5), (e[0], y), (lw * nl.u(0.0, 1.0), y), (lw * nl.u(-0.4, 0.0), y + h * 0.3)]
    P = _chaikin(pts, {"round": 3, "angular": 0}.get(st, 1))
    P[:, 1] += h * 0.5
    strokes = [P.tolist()]
    if who.get("orn") or (not who and lot.u() < 0.4):
        strokes += _ornament(who.get("orn") or lot.pick(ORNAMENTS), nl, P, h)
    th = float(who.get("th", lot.u(0.014, 0.03))) * (1.8 if st == "chunky" else 1.0)
    ink = who.get("ink") or lot.pick(TAG_INK)
    if st == "chunky":                                       # drips under the fattest, lowest turns
        lows = sorted(range(1, len(P) - 1), key=lambda i: P[i, 1])[:6]
        for i in lows[: nl.i(3) + 2]:
            x, y = P[i]
            strokes.append([(x, y), (x + 0.002, y - nl.u(0.05, 0.16))])
    if st == "hollow":                                       # the line as its outline, a fill of the wall between
        line = shapely.union_all([LineString(s).buffer(th * 2.2, cap_style="round", quad_segs=2) for s in strokes if len(s) > 1]).simplify(0.006)
        ring = line.difference(line.buffer(-th * 0.9)).simplify(0.006)
        return [(ring, ink, 0)]
    return ("strokes", strokes, th, ink)


def _cloud(lot: Lot, x0, y0, x1, y1, pad):
    """A cloud behind letters: discs along its rim, filled."""
    cs = [rect(x0 - pad * 0.3, y0 - pad * 0.3, x1 + pad * 0.3, y1 + pad * 0.3)]
    for x in np.linspace(x0, x1, max(3, int((x1 - x0) / max(pad, 0.05)) + 1)):
        for y in (y0, y1):
            cs.append(Point(x + lot.u(-pad, pad) * 0.3, y).buffer(pad * lot.u(0.7, 1.2), quad_segs=3))
    return shapely.union_all(cs).simplify(0.02)


def _drips(lot: Lot, body, n, length, width, ink, layer):
    x0, y0, x1, y1 = body.bounds
    out = []
    for k in range(n):
        x = lot.u(x0 + (x1 - x0) * 0.1, x1 - (x1 - x0) * 0.1)
        col = shapely.clip_by_rect(body, x - width, y0 - 0.01, x + width, y1)
        if col.is_empty:
            continue
        yb = col.bounds[1]
        L = length * lot.u(0.4, 1.0)
        out.append((rect(x - width / 2, yb - L, x + width / 2, yb + 0.02).union(Point(x, yb - L).buffer(width * 0.7, quad_segs=2)), ink, layer))
    return out


def make_throwup(lot: Lot, width: float, height: float = 2.0, who: dict | None = None, style: str | None = None):
    """Two or three bubble letters, quick: `classic` (a flat fill in an outline), `hollow` (the outline alone),
    `chrome` (silver in black), `mono` (one colour, its outline a shade of it), with by lot a drop shadow, a shine on
    each letter, drips off the fill, a cloud behind. A writer's throw-up is the same letters every time."""
    who = who or {}
    st = style or who.get("throw") or lot.pick(THROWS)
    nl = Lot("throw", who["id"]) if who.get("id") else lot
    n = 2 + (int(who["letters"]) % 2) if who.get("id") else 2 + nl.i(2)
    h = min(width / (n * 0.62), nl.u(0.55, 1.0), height / 1.3)
    sk = _skeleton_lines(n, nl, h * 0.7, -h * 0.08, nl.u(0.0, 0.25), 0.06)
    r = h * nl.u(0.11, 0.14)
    body = shapely.union_all([s.buffer(r, quad_segs=3) for s in sk]).simplify(0.015)
    body = affinity.translate(body, -body.bounds[0] + h * 0.2, -body.bounds[1] + h * 0.2)
    fill = who.get("fill") or nl.pick(FILL)
    line = who.get("line") or nl.pick(LINE)
    if line == fill:
        line = "black" if fill != "black" else "white"
    if st == "chrome":
        fill, line = "silver", "black"
    elif st == "mono":
        line = {"yellow": "orange", "sky": "blue", "turquoise": "blue", "magenta": "violet", "orange": "red", "spray-green": "anthracite",
                "pale-yellow": "yellow", "blossom": "magenta", "white": "silver", "silver": "anthracite", "red": "dark-red", "violet": "navy"}.get(fill, "black")
    out = []
    x0, y0, x1, y1 = body.bounds
    if lot.u() < 0.25:                                       # a cloud behind
        out.append((_cloud(lot, x0, y0, x1, y1, h * 0.25), lot.pick(["white", "sky", "pale-yellow", "blossom", "silver"]), 0))
    ring = body.buffer(h * 0.045, quad_segs=2).difference(body.buffer(-h * 0.01)).simplify(0.015)
    if lot.u() < 0.5:                                        # a drop shadow (of the outline alone, if hollow)
        out.append((affinity.translate(ring if st == "hollow" else body.buffer(h * 0.045, quad_segs=2), h * 0.07, -h * 0.07).simplify(0.02),
                    lot.pick(["black", "anthracite", "navy"]), 1))
    if st == "hollow":
        out.append((ring, line, 2))
        return out
    out.append((body.buffer(h * 0.045, quad_segs=2).simplify(0.02), line, 2))
    out.append((body, fill, 3))
    if lot.u() < 0.35:
        out += _drips(lot, body, lot.i(3) + 2, h * 0.3, h * 0.03, fill, 3)
    if lot.u() < 0.5:                                        # a shine on each letter
        for k in range(n):
            c = Point(x0 + (k + 0.3) * (x1 - x0) / n, y1 - h * 0.18)
            out.append((c.buffer(h * 0.06, quad_segs=1).intersection(body), "white", 4))
    return out


def make_character(lot: Lot, h: float, family: str | None = None):
    """One of a small family of invented figures (nobody's likeness, no mascot of a brand): `blob` (a round body on
    stubby legs, two eyes and a grin), `ghost` (a dome with a wavy hem), `bean` (an oval with one big eye), `bot`
    (a square head on a neck, an aerial), `puss` (a round head with two ears and whiskers). An outline, a fill, eyes."""
    fam = family or lot.pick(("blob", "ghost", "bean", "bot", "puss"))
    C, U = _circle, shapely.union_all
    if fam == "blob":
        body = U([affinity.scale(C(0.5, 0.55, 0.35, 4), 1.0, 1.1), rect(0.3, 0.0, 0.42, 0.25), rect(0.58, 0.0, 0.7, 0.25)])
        eyes = [(0.4, 0.7), (0.6, 0.7)]
        mouth = C(0.5, 0.5, 0.15, 3).intersection(rect(0, 0, 1, 0.5)).difference(C(0.5, 0.56, 0.13, 3))
    elif fam == "ghost":
        hem = [(0.15 + k * 0.1, 0.05 if k % 2 else 0.15) for k in range(8)]
        body = U([C(0.5, 0.65, 0.32, 4), Polygon([(0.18, 0.65), (0.82, 0.65)] + hem[::-1]).convex_hull.difference(
            U([C(0.25 + k * 0.2, 0.05, 0.07, 2) for k in range(4)]))])
        eyes = [(0.4, 0.72), (0.6, 0.72)]
        mouth = affinity.scale(C(0.5, 0.52, 0.05, 2), 1.0, 1.5)
    elif fam == "bean":
        body = affinity.rotate(affinity.scale(C(0.5, 0.5, 0.28, 4), 1.0, 1.6), 12, origin=(0.5, 0.5))
        eyes = [(0.5, 0.65)]
        mouth = rect(0.42, 0.35, 0.6, 0.39)
    elif fam == "bot":
        body = U([rect(0.22, 0.4, 0.78, 0.9), rect(0.45, 0.2, 0.55, 0.4), rect(0.3, 0.0, 0.7, 0.22), rect(0.49, 0.9, 0.51, 1.0), C(0.5, 1.0, 0.04, 2)])
        eyes = [(0.38, 0.7), (0.62, 0.7)]
        mouth = rect(0.36, 0.48, 0.64, 0.54)
    else:
        body = U([C(0.5, 0.5, 0.33, 4), Polygon([(0.2, 0.65), (0.25, 0.98), (0.45, 0.8)]), Polygon([(0.55, 0.8), (0.75, 0.98), (0.8, 0.65)])])
        eyes = [(0.4, 0.57), (0.6, 0.57)]
        mouth = U([LineString(p).buffer(0.012) for p in ([(0.05, 0.45), (0.3, 0.42)], [(0.05, 0.35), (0.3, 0.38)], [(0.7, 0.42), (0.95, 0.45)],
                                                         [(0.7, 0.38), (0.95, 0.35)])] + [Polygon([(0.46, 0.45), (0.54, 0.45), (0.5, 0.4)])])
    sc = lambda g: affinity.scale(g, h, h, origin=(0, 0))
    body = sc(body)
    fill = lot.pick(["yellow", "sky", "magenta", "turquoise", "orange", "spray-green", "blossom", "white", "violet"])
    out = [(body.buffer(h * 0.03, quad_segs=2).simplify(0.01), "black", 0), (body.simplify(0.01), fill, 1)]
    big = 0.11 if fam == "bean" else 0.07
    for ex, ey in eyes:
        out.append((sc(C(ex, ey, big, 3)), "white", 2))
        out.append((sc(C(ex + big * 0.25, ey, big * 0.45, 2)), "black", 3))
    out.append((sc(mouth).intersection(body.buffer(h * 0.2)), "black", 2))
    return out


def make_piece(lot: Lot, width: float, height: float, style: str | None = None):
    """A block of interlocking letterforms, in one of four styles: `blocks` (straight, upright, square), `wild` (slanted,
    arrows off the ends, joins between letters), `bubble` (fat and round), `3d` (blocks drawn out into depth). Over
    a ground of its own, by lot: a cloud, bubbles, bars, stars, or the wall; an outline, a drop shadow, a fill in two
    colours split by a wave, highlights; and sometimes a character standing at one end."""
    st = style or lot.pick(PIECES)
    n = lot.i(3) + 3
    char = lot.u() < 0.3 and width > 2.4
    lw_ = width - (min(height, width) * 0.55 if char else 0.0)
    h = min(height, lw_ / (n * 0.62)) * 0.78
    if st == "blocks":
        sk = _skeleton_lines(n, lot, h, h * 0.05, 0.0, 0.0, rot=1.5)
    elif st == "3d":
        sk = _skeleton_lines(n, lot, h * 0.9, h * 0.04, lot.u(0.0, 0.12), 0.02, rot=3)
    elif st == "bubble":
        sk = _skeleton_lines(n, lot, h * 0.8, h * 0.0, lot.u(0.0, 0.2), 0.06)
    else:
        sk = _skeleton_lines(n, lot, h, h * lot.u(0.1, 0.2), lot.u(0.15, 0.35), 0.1)
    r = h * {"blocks": 0.13, "3d": 0.12, "bubble": 0.18, "wild": lot.u(0.1, 0.13)}[st]
    sq = st in ("blocks", "3d", "wild")
    parts = [s.buffer(r, quad_segs=2 if sq else 3, cap_style="square" if sq else "round", join_style="mitre" if sq else "round") for s in sk]
    if st == "wild":
        for s in sk:                                         # arrows off some ends
            for ln in s.geoms:
                if lot.u() < 0.3:
                    a, b = np.asarray(ln.coords[-2]), np.asarray(ln.coords[-1])
                    d = (b - a) / max(np.hypot(*(b - a)), 1e-6)
                    nn = np.array([-d[1], d[0]])
                    tip = b + d * r * 2.8
                    parts.append(Polygon([b + nn * r * 1.7, tip, b - nn * r * 1.7]))
        for s, s2 in zip(sk[:-1], sk[1:]):                   # joins: a bar from one letter into the next
            if lot.u() < 0.6:
                p = np.asarray(s.geoms[0].coords[-1])
                q = np.asarray(s2.geoms[0].coords[0])
                parts.append(LineString([p, (p + q) / 2 + (0, h * 0.15), q]).buffer(r * 0.6, cap_style="square"))
    body = shapely.union_all(parts).simplify(0.02)
    body = affinity.translate(body, -body.bounds[0] + 0.12, -body.bounds[1] + 0.14)
    x0, y0, x1, y1 = body.bounds
    out = []
    bg = lot.pick(GROUNDS)
    W, Ht = (x1 + 0.12 + (min(height, width) * 0.55 if char else 0.0)), y1 + 0.14
    if bg == "cloud":
        out.append((_cloud(lot, x0, y0, x1, y1, h * 0.3), lot.pick(GROUND + ["sky", "pale-yellow"]), 0))
    elif bg == "bars":
        c1, c2 = lot.pick(GROUND), lot.pick(FILL)
        out.append((rect(0, 0, W, Ht), c1, 0))
        for k in range(lot.i(3) + 2):
            y = Ht * lot.u(0.1, 0.85)
            out.append((rect(0, y, W, y + Ht * lot.u(0.04, 0.1)), c2, 1))
    elif bg == "bubbles":
        for k in range(lot.i(8) + 5):
            out.append((Point(lot.u(0, W), lot.u(0, Ht)).buffer(lot.u(0.05, 0.2) * h * 1.6, quad_segs=3), lot.pick(FILL), 0))
    elif bg == "stars":
        ink = lot.pick(["white", "yellow", "sky"])
        for k in range(lot.i(5) + 4):
            c, s_ = (lot.u(0, W), lot.u(0, Ht)), lot.u(0.08, 0.18) * h * 1.5
            out.append((Polygon([(c[0] + s_ * (1 if j % 2 == 0 else 0.4) * math.cos(math.pi / 2 + j * math.pi / 4),
                                  c[1] + s_ * (1 if j % 2 == 0 else 0.4) * math.sin(math.pi / 2 + j * math.pi / 4)) for j in range(8)]), ink, 0))
    line = lot.pick(["black", "black", "navy", "anthracite", "white"])
    shadow = lot.pick(["black", "anthracite", "navy", "violet", "dark-red"])
    if st == "3d":                                           # the letters drawn back into depth
        dx, dy = h * 0.12, h * 0.1
        depth = shapely.union_all([affinity.translate(body, dx * k / 4, dy * k / 4) for k in range(1, 5)]).simplify(0.02)
        out.append((depth.buffer(h * 0.04, join_style="mitre").simplify(0.02), line, 2))
        out.append((depth, shadow, 2))
    else:
        out.append((affinity.translate(body.buffer(h * 0.05, join_style="mitre"), h * 0.06, -h * 0.06).simplify(0.02), shadow, 2))
    out.append((body.buffer(h * 0.05, join_style="mitre" if sq else "round", quad_segs=2).simplify(0.02), line, 3))
    f1, f2 = lot.pick(FILL), lot.pick(FILL)
    while f2 == f1:
        f2 = lot.pick(FILL)
    out.append((body, f1, 4))
    yw = y0 + (y1 - y0) * lot.u(0.35, 0.6)
    amp, per = (y1 - y0) * 0.07, lot.u(0.4, 0.9)
    wave = Polygon([(x0 - 1, y0 - 1)] + [(x, yw + amp * math.sin(x / per * 2 * math.pi)) for x in np.linspace(x0 - 1, x1 + 1, 24)] + [(x1 + 1, y0 - 1)])
    out.append((body.intersection(wave).simplify(0.02), f2, 5))
    for k in range(lot.i(4) + 3):                            # highlights: small bars and four-point stars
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
    if char:
        ch = min(height, width) * 0.5
        out += [(affinity.translate(g, x1 + 0.1, 0.05), ink, 7 + lay) for g, ink, lay in make_character(lot, ch)]
    return out


def make_roller(lot: Lot, width: float, height: float, who: dict | None = None):
    """Tall letters rolled in one colour high on a blind wall: three to five upright blocks, a thin outline by lot."""
    nl = Lot("roller", who["id"]) if who and who.get("id") else lot
    n = nl.i(3) + 3
    h = min(height, width / (n * 0.55))
    sk = _skeleton_lines(n, nl, h * 0.9, h * 0.02, 0.0, 0.0, rot=1.0)
    body = shapely.union_all([s.buffer(h * 0.09, cap_style="square", join_style="mitre", quad_segs=1) for s in sk]).simplify(0.03)
    body = affinity.translate(body, -body.bounds[0], -body.bounds[1])
    ink = lot.pick(["white", "white", "black", "silver", "red", "sky", "yellow"])
    out = []
    if lot.u() < 0.4:
        out.append((body.buffer(h * 0.025, join_style="mitre").simplify(0.03), lot.pick(["black", "red", "navy"]) if ink != "black" else "white", 0))
    out.append((body, ink, 1))
    return out


BUFF = ["cream", "pale-grey", "sand", "grey-beige", "taupe", "pale-yellow"]


def make_buff(lot: Lot, width: float, height: float):
    """Where graffiti was cleaned: a roller's rectangle or two of paint a shade off the wall's, square to the ground."""
    ink = lot.pick(BUFF)
    out = [(rect(0, 0, width, height * lot.u(0.6, 1.0)), ink, 0)]
    if lot.u() < 0.5:
        x = width * lot.u(0.2, 0.7)
        out.append((rect(x, height * lot.u(0.0, 0.3), min(width * 1.2, x + width * lot.u(0.3, 0.6)), height), lot.pick(BUFF), 1))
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
    elif motif == "skull":
        s = U([C(0.5, 0.6, 0.32, 4), rect(0.32, 0.15, 0.68, 0.4)]).difference(U([C(0.38, 0.6, 0.09, 2), C(0.62, 0.6, 0.09, 2),
                                                                                  Polygon([(0.5, 0.48), (0.45, 0.38), (0.55, 0.38)]),
                                                                                  rect(0.41, 0.15, 0.44, 0.27), rect(0.485, 0.15, 0.515, 0.27), rect(0.56, 0.15, 0.59, 0.27)]))
    elif motif == "eye":
        lens = C(0.5, 0.15, 0.55, 4).intersection(C(0.5, 0.85, 0.55, 4))
        s = lens.difference(C(0.5, 0.5, 0.2, 3)).union(C(0.5, 0.5, 0.1, 3))
    elif motif == "bulb":
        s = U([C(0.5, 0.62, 0.3, 4), Polygon([(0.32, 0.45), (0.68, 0.45), (0.6, 0.25), (0.4, 0.25)]), rect(0.4, 0.08, 0.6, 0.24)])
        s = s.difference(U([rect(0.38, 0.17, 0.62, 0.19), LineString([(0.42, 0.45), (0.46, 0.65), (0.5, 0.55), (0.54, 0.65), (0.58, 0.45)]).buffer(0.015)]))
    elif motif == "rocket":
        s = U([Polygon([(0.5, 1.0), (0.64, 0.75), (0.64, 0.3), (0.36, 0.3), (0.36, 0.75)]), Polygon([(0.36, 0.45), (0.2, 0.2), (0.36, 0.3)]),
               Polygon([(0.64, 0.45), (0.8, 0.2), (0.64, 0.3)]), Polygon([(0.42, 0.3), (0.5, 0.05), (0.58, 0.3)])]).difference(C(0.5, 0.65, 0.06, 2))
    elif motif == "anchor":
        s = U([C(0.5, 0.85, 0.08, 3).difference(C(0.5, 0.85, 0.04, 2)), rect(0.47, 0.15, 0.53, 0.78), rect(0.33, 0.66, 0.67, 0.71),
               C(0.5, 0.35, 0.3, 4).difference(C(0.5, 0.35, 0.25, 4)).intersection(rect(0, 0, 1, 0.35)),
               Polygon([(0.15, 0.35), (0.25, 0.42), (0.27, 0.32)]), Polygon([(0.85, 0.35), (0.75, 0.42), (0.73, 0.32)])])
    elif motif == "bee":
        body = affinity.scale(C(0.5, 0.45, 0.2, 3), 1.4, 1.0)
        s = U([body.difference(U([rect(0.38, 0.2, 0.43, 0.7), rect(0.52, 0.2, 0.57, 0.7)])), C(0.82, 0.5, 0.08, 2),
               affinity.rotate(affinity.scale(C(0.45, 0.75, 0.1, 3), 1.0, 1.6), -20, origin=(0.45, 0.75)),
               affinity.rotate(affinity.scale(C(0.6, 0.75, 0.1, 3), 1.0, 1.6), 20, origin=(0.6, 0.75)), Polygon([(0.2, 0.45), (0.08, 0.42), (0.2, 0.4)])])
    elif motif == "spiral":
        P = [(0.5 + 0.045 * a * math.cos(a), 0.5 + 0.045 * a * math.sin(a)) for a in np.linspace(0.5, 3.4 * math.pi, 60)]
        s = LineString(P).buffer(0.045, quad_segs=2)
    elif motif == "camera":
        s = U([rect(0.1, 0.25, 0.9, 0.7), rect(0.35, 0.7, 0.6, 0.8), rect(0.72, 0.7, 0.85, 0.75)]).difference(
            C(0.5, 0.47, 0.17, 4).difference(C(0.5, 0.47, 0.1, 3)))
    elif motif == "mouse":
        s = U([affinity.scale(C(0.5, 0.35, 0.22, 3), 1.2, 1.0), C(0.5, 0.65, 0.15, 3), C(0.34, 0.8, 0.1, 3), C(0.66, 0.8, 0.1, 3),
               LineString([(0.75, 0.3), (0.95, 0.25), (0.98, 0.1)]).buffer(0.015)]).difference(U([C(0.45, 0.67, 0.025, 1), C(0.55, 0.67, 0.025, 1)]))
    elif motif == "dog":
        s = U([rect(0.25, 0.35, 0.75, 0.55).buffer(0.05, quad_segs=2), C(0.82, 0.68, 0.12, 3), Polygon([(0.88, 0.68), (1.0, 0.62), (0.9, 0.58)]),
               Polygon([(0.76, 0.75), (0.7, 0.9), (0.82, 0.8)]), rect(0.27, 0.05, 0.33, 0.35), rect(0.42, 0.05, 0.48, 0.35), rect(0.6, 0.05, 0.66, 0.35),
               rect(0.67, 0.05, 0.73, 0.35), LineString([(0.25, 0.5), (0.1, 0.7)]).buffer(0.03)])
    elif motif == "tree":
        s = U([rect(0.45, 0.05, 0.55, 0.4), C(0.5, 0.6, 0.25, 4), C(0.32, 0.5, 0.16, 3), C(0.68, 0.5, 0.16, 3), C(0.5, 0.82, 0.15, 3)])
    elif motif == "moon":
        s = C(0.5, 0.5, 0.42, 4).difference(C(0.66, 0.6, 0.36, 4))
    elif motif == "house":
        s = U([rect(0.2, 0.1, 0.8, 0.55), Polygon([(0.1, 0.55), (0.5, 0.92), (0.9, 0.55)]), rect(0.65, 0.7, 0.75, 0.9)]).difference(
            U([rect(0.42, 0.1, 0.58, 0.38), rect(0.27, 0.35, 0.37, 0.47), rect(0.63, 0.35, 0.73, 0.47)]))
    elif motif == "arrow":
        s = Polygon([(0.05, 0.4), (0.6, 0.4), (0.6, 0.2), (0.95, 0.5), (0.6, 0.8), (0.6, 0.6), (0.05, 0.6)])
    elif motif == "lips":
        s = U([affinity.scale(C(0.5, 0.55, 0.4, 4), 1.0, 0.35), affinity.scale(C(0.5, 0.45, 0.38, 4), 1.0, 0.45)]).difference(
            LineString([(0.1, 0.52), (0.5, 0.48), (0.9, 0.52)]).buffer(0.02))
    elif motif == "boot":
        s = Polygon([(0.3, 0.95), (0.55, 0.95), (0.55, 0.35), (0.92, 0.25), (0.92, 0.05), (0.25, 0.05), (0.3, 0.3)])
        s = s.difference(rect(0.2, 0.1, 1.0, 0.12))
    elif motif == "cup":
        s = U([Polygon([(0.2, 0.75), (0.7, 0.75), (0.65, 0.2), (0.25, 0.2)]), C(0.73, 0.5, 0.14, 3).difference(C(0.73, 0.5, 0.08, 2)),
               rect(0.15, 0.12, 0.75, 0.16), LineString([(0.4, 0.82), (0.35, 0.9), (0.42, 0.98)]).buffer(0.02),
               LineString([(0.52, 0.82), (0.47, 0.9), (0.54, 0.98)]).buffer(0.02)])
    elif motif == "glasses":
        s = U([C(0.27, 0.45, 0.18, 4).difference(C(0.27, 0.45, 0.13, 4)), C(0.73, 0.45, 0.18, 4).difference(C(0.73, 0.45, 0.13, 4)),
               C(0.5, 0.47, 0.08, 3).difference(C(0.5, 0.47, 0.05, 3)).intersection(rect(0, 0.47, 1, 1)),
               LineString([(0.1, 0.5), (0.0, 0.62)]).buffer(0.02), LineString([(0.9, 0.5), (1.0, 0.62)]).buffer(0.02)])
    elif motif == "leaf":
        s = C(0.3, 0.3, 0.6, 4).intersection(C(0.7, 0.7, 0.6, 4)).difference(LineString([(0.2, 0.2), (0.8, 0.8)]).buffer(0.015))
        s = U([s, LineString([(0.2, 0.2), (0.05, 0.05)]).buffer(0.02)])
    elif motif == "sun":
        s = U([C(0.5, 0.5, 0.22, 4)] + [affinity.rotate(Polygon([(0.47, 0.76), (0.5, 0.98), (0.53, 0.76)]), k * 30, origin=(0.5, 0.5)) for k in range(12)])
    else:                                                   # key
        s = U([C(0.25, 0.5, 0.18, 3).difference(C(0.25, 0.5, 0.08, 2)), rect(0.4, 0.47, 0.95, 0.53), rect(0.8, 0.35, 0.85, 0.47), rect(0.68, 0.38, 0.73, 0.47)])
    # the bridges: two or three thin cuts across the figure, as the card leaves them
    x0, y0, x1, y1 = s.bounds
    for k in range(lot.i(2) + 1):
        y = y0 + (y1 - y0) * lot.u(0.3, 0.7)
        s = s.difference(affinity.rotate(rect(x0 - 0.1, y - 0.007, x1 + 0.1, y + 0.007), lot.u(-30, 30), origin=((x0 + x1) / 2, y)))
    return s


MOTIFS = ("bird", "cat", "rat", "hand", "bicycle", "heart", "crown", "umbrella", "balloon", "face", "march", "fish", "star", "key",
          "skull", "eye", "bulb", "rocket", "anchor", "bee", "spiral", "camera", "mouse", "dog", "tree", "moon", "house", "arrow",
          "lips", "boot", "cup", "glasses", "leaf", "sun")


def _script_line(lot: Lot, height: float):
    """A short line stencilled in a script of no alphabet: five to eight letterforms of the grid, cut square, bridged."""
    n = lot.i(4) + 5
    sk = _skeleton_lines(n, lot, 1.0, -0.35, 0.0, 0.0, rot=0.5)
    s = shapely.union_all([g.buffer(0.13, cap_style="square", join_style="mitre", quad_segs=1) for g in sk])
    x0, y0, x1, y1 = s.bounds
    for k in range(n):                                       # a bridge across each letter
        x = x0 + (k + 0.5) * (x1 - x0) / n
        s = s.difference(rect(x - 0.025, y0 - 0.1, x + 0.025, y1 + 0.1))
    s = affinity.translate(s, -x0, -y0)
    return affinity.scale(s, height / (y1 - y0), height / (y1 - y0), origin=(0, 0))


def make_stencil(lot: Lot, size: float, motif: str | None = None, repeat: int = 1):
    """A figure cut clean (`MOTIFS`, or `script`: a short line of no alphabet), one colour or two layers (a ground
    sprayed through a looser card first, a shade off), and by lot repeated two or three times side by side."""
    m = motif or lot.pick(MOTIFS)
    if m == "script":
        s = _script_line(lot, size * 0.2)
    else:
        s = _stencil_shape(m, lot)
        if lot.u() < 0.5:
            s = affinity.scale(s, -1, 1, origin=(0.5, 0.5))
        s = affinity.scale(s, size, size, origin=(0, 0)).simplify(0.006)
    s = affinity.translate(s, -s.bounds[0], -s.bounds[1])
    ink = lot.pick(STENCIL_INK)
    two = lot.u() < 0.35 and m != "script"
    under = lot.pick(["red", "sky", "yellow", "magenta", "turquoise", "orange"]) if two else None
    out, dx = [], (s.bounds[2] - s.bounds[0]) * 1.15
    for k in range(max(1, repeat)):
        g = affinity.translate(s, k * dx, 0)
        if two:
            out.append((g.buffer(size * 0.05, quad_segs=2).simplify(0.01), under, 0))
            g = affinity.translate(g, size * 0.03, size * 0.02)
        out.append((g, ink, 1))
    return out


def make_pasteup(lot: Lot, width: float, style: str | None = None, motif: str | None = None):
    """Paper on the wall: `sheets` (a cluster of posters, an abstract print on some, a sticker or two), `row` (the
    same poster three to five times), `torn` (the remnants of posters torn off, pale and ragged), `cutout` (a
    silhouette cut out of paper, a stencil's figure, outlined), `stickers` (a cluster of small ones at hand height)."""
    st = style or lot.pick(("sheets", "sheets", "row", "torn", "cutout", "stickers"))
    out = []
    if st == "row":
        w, h = lot.u(0.18, 0.32), lot.u(0.25, 0.45)
        paper, ink = lot.pick(PAPER), lot.pick(["black", "red", "blue", "anthracite", "magenta"])
        disc = lot.u() < 0.5
        for k in range(min(lot.i(3) + 3, max(1, int(width / (w + 0.02))))):
            x = k * (w + 0.02)
            out.append((rect(x, 0, x + w, h), paper, 0))
            out.append((_circle(x + w / 2, h * 0.55, w * 0.3, 2) if disc else rect(x + w * 0.15, h * 0.4, x + w * 0.85, h * 0.8), ink, 1))
            out.append((rect(x + w * 0.15, h * 0.12, x + w * 0.85, h * 0.18), ink, 1))
        return out
    if st == "torn":
        x = 0.0
        for k in range(lot.i(3) + 2):
            w, h = lot.u(0.15, 0.4), lot.u(0.2, 0.5)
            sheet = rect(x, 0, x + w, h)
            bite = Polygon([(x + lot.u(-0.1, w), lot.u(-0.1, h)) for _ in range(5)]).convex_hull.buffer(0.02)
            for j in range(lot.i(3) + 1):
                sheet = sheet.difference(affinity.rotate(rect(x + lot.u(0, w), lot.u(0, h), x + w * 1.4, h * 1.4), lot.u(-40, 40)))
            sheet = sheet.difference(bite) if not sheet.difference(bite).is_empty else sheet
            if not sheet.is_empty:
                out.append((sheet, lot.pick(["cream", "pale-grey", "sand", "white", "pale-yellow"]), k % 2))
            x += w * lot.u(0.5, 1.0)
        return out or [(rect(0, 0, 0.2, 0.25), "cream", 0)]
    if st == "cutout":
        sz = min(width, lot.u(0.35, 0.7))
        s = _stencil_shape(motif or lot.pick(MOTIFS), lot).buffer(0.03, quad_segs=2)
        s = affinity.scale(s, sz, sz, origin=(0, 0)).simplify(0.006)
        s = affinity.translate(s, -s.bounds[0] + 0.02, -s.bounds[1] + 0.02)
        return [(s.buffer(0.012, quad_segs=1), "black", 0), (s, lot.pick(["white", "cream", "pale-yellow", "rose"]), 1)]
    if st == "stickers":
        for k in range(lot.i(8) + 5):
            x, y = lot.u(0, max(width - 0.08, 0.05)), lot.u(0, 0.3)
            s_ = lot.u(0.04, 0.09)
            g = _circle(x, y, s_ / 2, 2) if lot.u() < 0.4 else affinity.rotate(rect(x, y, x + s_ * lot.u(1.0, 1.8), y + s_), lot.u(-15, 15))
            out.append((g, lot.pick(INK + PAPER), k % 3))
        return out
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


def make(kind: str, seed, width: float, height: float = 1.0, motif=None, who: dict | None = None, style: str | None = None, repeat: int = 1):
    lot = Lot(kind, seed)
    if kind == "tag":
        return make_tag(lot, width, who, style)
    if kind == "throwup":
        return make_throwup(lot, width, height, who, style)
    if kind == "piece":
        return make_piece(lot, width, height, style)
    if kind == "roller":
        return make_roller(lot, width, height, who)
    if kind == "character":
        return make_character(lot, min(height, width), style)
    if kind == "buff":
        return make_buff(lot, width, height)
    if kind == "stencil":
        return make_stencil(lot, min(width, height), motif, repeat)
    return make_pasteup(lot, width, style, motif)


# ---------------------------------------------------------------- the writers

def roster(name: str, n: int, bounds) -> list:
    """The writers of a quarter, invented: each a name (the seed of their letters, the same on every wall), a hand,
    an ink, a marker's width, a size, a mark they add, a throw-up of their own, a crew of two or three, and a route:
    three to five points the length of the area, which they tag along. Nobody's real name or tag."""
    lot = Lot("roster", name)
    x0, y0, x1, y1 = bounds
    out = []
    for i in range(n):
        p = [(lot.u(x0, x1), lot.u(y0, y1))]
        for k in range(lot.i(3) + 2):                       # a walk: legs of 150 to 500 m on the city's axes, more or less
            a = lot.u(0, 2 * math.pi)
            L = lot.u(150, 500)
            p.append((min(max(p[-1][0] + L * math.cos(a), x0), x1), min(max(p[-1][1] + L * math.sin(a), y0), y1)))
        fill = lot.pick(FILL)
        out.append({"id": f"{name}:{i}", "hand": lot.pick(HANDS), "ink": lot.pick(TAG_INK + ["magenta", "turquoise", "orange"]),
                    "th": round(lot.u(0.012, 0.032), 3), "size": round(lot.u(0.7, 1.5), 2), "letters": lot.i(4) + 3,
                    "orn": lot.pick([None, None, None] + list(ORNAMENTS)), "throw": lot.pick(THROWS), "fill": fill,
                    "line": lot.pick([x for x in LINE if x != fill]), "crew": i // 3 if lot.u() < 0.6 else None,
                    "route": LineString(p)})
    return out


class Writers:
    """Who tags where: a writer whose route passes within `near` m of a place, else one of three at home in its
    block of the city; the same name recurs along a route, and a crew's names stand together."""

    def __init__(self, cfg: dict, name: str, bounds):
        w = cfg.get("writers") or {}
        self.n = int(w.get("count", 40))
        self.near = float(w.get("near_m", 40.0))
        self.crew = float(w.get("crew", 0.25))
        self.block = float(w.get("block_m", 150.0))
        self.all = roster(name, self.n, bounds) if self.n else []
        self.tree = shapely.STRtree([r["route"] for r in self.all]) if self.all else None

    @staticmethod
    def card(w: dict) -> dict:
        return {k: v for k, v in w.items() if k not in ("route", "crew")}

    def at(self, x: float, y: float, seed) -> dict | None:
        if not self.all:
            return None
        idx = list(self.tree.query(Point(x, y).buffer(self.near), predicate="intersects"))
        if idx and chance(seed, "route") < 0.7:
            return self.all[int(idx[int(chance(seed, "who") * len(idx))])]
        b = (int(x // self.block), int(y // self.block))
        return self.all[zlib.crc32(f"{b}:{int(chance(seed, 'home') * 3)}".encode()) % self.n]

    def mate(self, w: dict, seed) -> dict | None:
        if w.get("crew") is None or chance(seed, "crew") >= self.crew:
            return None
        mates = [m for m in self.all if m.get("crew") == w["crew"] and m["id"] != w["id"]]
        return mates[int(chance(seed, "mate") * len(mates))] if mates else None


# ---------------------------------------------------------------- the works drawn by hand (config/artworks.yaml)

HAND_FILE = area.ROOT / "config" / "artworks.yaml"


def hand_entries() -> list:
    return list((memo.yaml(HAND_FILE) or {}).get("works") or []) if HAND_FILE.exists() else []


def hand_size(e: dict) -> tuple[float, float]:
    if e.get("tiles"):
        rows = [r for r in str(e["tiles"]).split("\n") if r.strip()]
        t = float(e.get("tile", 0.05))
        return max(len(r) for r in rows) * t, len(rows) * t
    w, h = e.get("size", [1.0, 1.0])
    return float(w), float(h)


def make_hand(e: dict):
    """A work drawn by hand, as shapes [(geometry, wash, layer)] in metres from its lower left corner. A mosaic is its
    tiles: rows of letters, top row first, each letter a wash of its `palette` ('.' or a space: no tile), runs of one
    letter laid as one strip; or, with `shapes` and a `tile` size, the shapes laid in square tiles, each the wash of the
    last shape over its centre (`ground` where none), with a `joint` (a share of the tile) of `grout` between them.
    A mural is a `ground` wash over its `size` and its `shapes` over it, in a frame from 0 to 1 each way (y up): `poly`, `rect` [x0, y0, x1, y1], `circle` [x, y, r] (r a share of the width), `line` with a
    `width`; each with its `wash`, in order, each one over those before."""
    out = []
    W, H = hand_size(e)
    if e.get("tiles"):
        t = float(e.get("tile", 0.05))
        pal = {str(k): v for k, v in (e.get("palette") or {}).items()}
        rows = [r for r in str(e["tiles"]).split("\n") if r.strip()]
        n = len(rows)
        for j, row in enumerate(rows):
            y0 = (n - 1 - j) * t
            i = 0
            while i < len(row):
                c = row[i]
                k = i
                while k < len(row) and row[k] == c:
                    k += 1
                if c in pal:
                    out.append((rect(i * t, y0, k * t, y0 + t), pal[c], 1))
                i = k
        if e.get("ground"):
            out.insert(0, (rect(0, 0, W, H), e["ground"], 0))
        return out
    shapes = []
    for k, sh in enumerate(e.get("shapes") or []):
        lay = 1 + k
        if "poly" in sh:
            g = Polygon([(x * W, y * H) for x, y in sh["poly"]]).buffer(0)
        elif "rect" in sh:
            x0, y0, x1, y1 = sh["rect"]
            g = rect(x0 * W, y0 * H, x1 * W, y1 * H)
        elif "circle" in sh:
            x, y, r = sh["circle"]
            g = Point(x * W, y * H).buffer(r * W, quad_segs=6)
            if "scale" in sh:
                g = affinity.scale(g, 1.0, float(sh["scale"]), origin=(x * W, y * H))
        elif "line" in sh:
            g = LineString([(x * W, y * H) for x, y in sh["line"]]).buffer(float(sh.get("width", 0.01)) * W / 2, cap_style="round", quad_segs=3)
        else:
            continue
        shapes.append((g.intersection(rect(0, 0, W, H)), sh["wash"], lay))
    if e.get("kind") == "mosaic" and e.get("tile"):          # a mosaic drawn as shapes: laid in tiles, each the wash
        t = float(e["tile"])                                 # of the last shape over its centre, a joint between them
        gap = t * float(e.get("joint", 0.12))
        nx, ny = max(1, int(round(W / t))), max(1, int(round(H / t)))
        tw, th = W / nx, H / ny
        if e.get("grout"):
            out.append((rect(0, 0, W, H), e["grout"], 0))
        from shapely import prepared
        prep = [(prepared.prep(g), ink) for g, ink, _ in shapes]
        for j in range(ny):
            for i in range(nx):
                c = Point((i + 0.5) * tw, (j + 0.5) * th)
                ink = e.get("ground")
                for g, w_ in prep:
                    if g.contains(c):
                        ink = w_
                if ink:
                    out.append((rect(i * tw + gap / 2, j * th + gap / 2, (i + 1) * tw - gap / 2, (j + 1) * th - gap / 2), ink, 1))
        return out
    if e.get("ground"):
        out.append((rect(0, 0, W, H), e["ground"], 0))
    return out + shapes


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
    op = float(item.get("op", 1.0))
    if item["kind"] == "hand":
        shapes = make_hand(item["entry"])
    elif item["kind"] == "panel":                         # a spot's painted-over ground
        shapes = [(rect(0, 0, item["w"], item["h"]), item["wash"], 0)]
    else:
        shapes = make(item["kind"], item["seed"], item["w"], item.get("h", 1.0), item.get("motif"), item.get("who"), item.get("style"),
                      item.get("repeat", 1))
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
        col = wash(ink, op)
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
                put(np.asarray(verts)[:, :2], tri, wash(ink, op), base + 0.003 * layer)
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


SIZE = {"tag": (0.3, 0.9), "throwup": (1.0, 2.0), "piece": (2.0, 5.0), "roller": (3.0, 8.0), "character": (0.6, 1.3), "stencil": (0.2, 0.7),
        "pasteup": (0.3, 0.9), "buff": (0.6, 1.8)}


def fill_wall(wall: dict, dens: Density, rate: dict, counts: dict, writers: "Writers | None" = None) -> list:
    """The items along one wall: `wall` has `id`, `kind`, `a`, `t`, `n` (Lambert-93), `spans` [(s0, s1, z0, z1, which)]
    where graffiti may stand (z from the foot), `foot` (a function of s: the scene height of the ground under it),
    `street`. A slot every STEP m draws its lot; an item takes the room it needs and the next slot comes after it.
    A tag, a throw-up or a roller is a writer's (`writers`): their name, in their hand, and now and then a crew mate's
    beside it; a stencil is often the street's own motif, sometimes repeated; a buff patch or a big work sometimes has
    a newer tag over it; a pier beside a street door may carry a cluster of stickers at hand height."""
    out = []
    a, t = np.asarray(wall["a"]), np.asarray(wall["t"])
    nrm = [round(float(wall["n"][0]), 5), round(float(wall["n"][1]), 5)]
    A, T = [round(float(a[0]), 3), round(float(a[1]), 3)], [round(float(t[0]), 5), round(float(t[1]), 5)]

    def put(item, s, zf, sw):
        foot = wall["foot"](s, s + sw)
        out.append({**item, "a": A, "t": T, "n": nrm, "s": round(float(s), 3), "z": round(float(foot + zf), 3), "wall": wall["kind"]})
        counts[wall["kind"]][item["kind"]] = counts[wall["kind"]].get(item["kind"], 0) + 1

    def tag_over(seed, s, zf, sw, sh, layer, x, y):
        """A newer tag over what is there, by its own writer."""
        who = Writers.card(writers.at(x, y, seed + "o")) if writers else None
        it = {"kind": "tag", "seed": seed + ":o", "w": 0.7, "h": 1.0, "lift": layer, **({"who": who} if who else {})}
        tw, th_ = shapes_size(make("tag", it["seed"], 0.7, 1.0, who=who))
        if tw < sw and th_ < sh:
            put(it, s + (sw - tw) * chance(seed, "ox"), zf + (sh - th_) * chance(seed, "oy"), tw)

    for k_, (s0, s1, z0, z1, which) in enumerate(wall["spans"]):
        s = s0 + STEP * chance(wall["id"], k_, "start")
        mx, my = a + t * ((s0 + s1) / 2)
        if writers and ("jamb_start" in which or "jamb_end" in which):      # stickers by the street door
            f, _ = dens.factor(float(mx), float(my), wall.get("street"))
            if chance(wall["id"], k_, "jamb") < min(0.6, rate[wall["kind"]].get("pasteup", 0.0) * f * 0.2) and s1 - s0 > 0.25:
                sd = f"{wall['id']}:{k_}:jamb"
                sj = s0 + 0.03 if "jamb_start" in which else s1 - 0.25
                put({"kind": "pasteup", "seed": sd, "w": 0.22, "h": 0.3, "style": "stickers", "lift": 0.01}, sj, min(1.05, z1 - 0.4), 0.22)
        while s < s1 - 0.2:
            x, y = a + t * s
            f, big = dens.factor(float(x), float(y), wall.get("street"))
            f = max(f, dens.floor.get(wall["kind"], 0.0) * dens.volume * dens.zone(float(x), float(y)))
            room, tall = s1 - s, z1 - z0
            cand = [(k, rate[wall["kind"]][k] * f * STEP / 100.0) for k in KINDS
                    if k in which and (big or k not in ("throwup", "piece", "roller", "character") or wall["kind"] in ("canal", "quay", "railway"))]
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
            h = min(tall, w * 0.55) if kind == "piece" else min(tall, lot.u(1.2, 2.6)) if kind == "roller" else tall
            item = {"kind": kind, "seed": seed, "w": round(w, 3), "h": round(h, 3)}
            who = None
            if kind in ("tag", "throwup", "roller") and writers:
                who = writers.at(float(x), float(y), seed)
                item["who"] = Writers.card(who)
            elif kind == "stencil":
                st_ = wall.get("street") or wall["id"]
                if chance(seed, "motif") < 0.55:                                  # the street's own stencil
                    item["motif"] = MOTIFS[zlib.crc32(str(st_).encode()) % len(MOTIFS)]
                elif chance(seed, "script") < 0.12:
                    item["motif"] = "script"
                if chance(seed, "repeat") < 0.25:
                    item["repeat"] = 2 + int(chance(seed, "n") * 2)
            shapes = make(kind, seed, w, h, item.get("motif"), item.get("who"), None, item.get("repeat", 1))
            sw, sh = shapes_size(shapes)
            if sh > tall + 0.05 or sw > room:
                if kind != "tag":
                    s += STEP
                    continue
            if kind == "roller":
                zf = z0 + max(0.0, tall - sh) * lot.u(0.8, 1.0)                  # high up
            elif kind == "tag":
                zf = z0 + lot.u(0.0, max(tall - sh, 0.0))
            else:
                zf = z0 + max(0.0, (tall - sh)) * lot.u(0.1, 0.7)
            put(item, s, zf, sw)
            if kind in ("buff", "throwup", "piece") and chance(seed, "over") < (0.4 if kind == "buff" else 0.25):
                tag_over(seed, s, zf, sw, sh, 0.015, float(x), float(y))
            s += sw + 0.1
            if kind == "tag" and who is not None:                                 # a crew mate's name beside it
                m_ = writers.mate(who, seed)
                if m_ is not None and s1 - s > 0.5:
                    it2 = {"kind": "tag", "seed": seed + ":m", "w": 0.7, "h": round(tall, 3), "who": Writers.card(m_)}
                    w2, h2 = shapes_size(make("tag", it2["seed"], 0.7, tall, who=it2["who"]))
                    if w2 < s1 - s and h2 < tall + 0.05:
                        put(it2, s, z0 + max(0.0, min(zf - z0 + 0.05, tall - h2)), w2)
                        s += w2 + 0.1
            s += STEP * 0.5
    return out


def shapes_bounds(shapes) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) of what `make` returned, in its own frame."""
    if shapes and shapes[0] == "strokes":
        pts = np.array([p for s in shapes[1] for p in s])
        return float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())
    return shapely.union_all([g for g, _, _ in shapes]).bounds


def fill_spot(spot: dict, wall: dict, counts: dict, holes=()) -> list:
    """A known wall covered edge to edge: pieces along it, throw-ups and stencils between and over, paste-ups, tags
    on top, layered (each layer a few millimetres further out). `holes` are where nothing goes, (s0, s1, z0, z1) on
    the wall, z from the foot: the rule's door and, but where the entry says `cover: all`, its windows. With
    `ground:` a wash is rolled over the whole spot first (but for the holes), as on a wall painted over and over."""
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
    holes = [h for h in holes if h[1] > s0 and h[0] < s0 + L]
    out = []

    def clear(x0, y0, x1, y1):
        return all(x1 <= h0 - 0.04 or x0 >= h1 + 0.04 or y1 <= v0 - 0.04 or y0 >= v1 + 0.04 for h0, h1, v0, v1 in holes)

    def add(kind, s, z, w, h, layer, seed, **more):
        """Placed where it keeps clear of the holes: moved along the wall a little at a time, else left out."""
        it = {"kind": kind, "seed": f"spot:{name}:{seed}", "w": round(w, 3), "h": round(h, 3), "a": a, "t": t, "n": n,
              "lift": round(0.025 * layer, 3), "wall": "spot", **more}
        b = (0.0, 0.0, w, h) if kind == "panel" else shapes_bounds(make(kind, it["seed"], w, h))
        for k in range(12):
            ss = s + 0.3 * (k // 2 + 1) * (1 if k % 2 else -1) if k else s
            if ss + b[0] < s0 - 0.05 or ss + b[2] > s0 + L + 0.05:
                continue
            if clear(ss + b[0], z + b[1], ss + b[2], z + b[3]):
                out.append({**it, "s": round(ss, 3), "z": round(foot + z, 3)})
                counts["spot"][kind] = counts["spot"].get(kind, 0) + 1
                return
    lot = Lot("spot", name)
    if spot.get("ground"):                                  # the rolled ground, cut round the holes along the wall
        cuts = sorted((max(h0, s0), min(h1, s0 + L)) for h0, h1, v0, v1 in holes if v0 < H and v1 > zf)
        x = s0
        for c0, c1 in cuts + [(s0 + L, s0 + L)]:
            if c0 - x > 0.3:
                out.append({"kind": "panel", "seed": f"spot:{name}:g{x:.1f}", "wash": spot["ground"], "w": round(c0 - x - 0.05, 3),
                            "h": round(H - zf, 3), "a": a, "t": t, "n": n, "lift": -0.004, "wall": "spot", "s": round(x, 3), "z": round(foot + zf, 3)})
            x = max(x, c1 + 0.05)
    s = s0
    k = 0
    while H - zf >= 1.6 and s < s0 + L - 1.5:               # a run of pieces, the wall's height (a low band has none)
        w = min(lot.u(2.4, 4.5), s0 + L - s)
        if lot.u() < full:
            add("piece", s, zf, w, H - zf - 0.1, 0, k)
        s += w * lot.u(0.85, 1.0)
        k += 1
    for j in range(int(L * full * 1.2)):                    # throw-ups and stencils over and between
        kind = lot.pick(["throwup", "throwup", "stencil", "pasteup", "character"])
        w = lot.u(*SIZE[kind])
        h = min(1.0, H - zf - 0.05)
        add(kind, s0 + lot.u(0, max(L - w, 0.1)), zf + lot.u(0, max(H - zf - h, 0.0)), w, h, 1, f"o{j}")
    for j in range(int(L * full * 2.0)):                    # tags on top of everything
        add("tag", s0 + lot.u(0, max(L - 0.9, 0.1)), lot.u(zf + 0.1, max(H - 0.4, zf + 0.15)), lot.u(0.3, 0.9), 1.0, 2, f"t{j}")
    return out




# ---------------------------------------------------------------- a specimen sheet, for checking the vocabulary

def specimens(X: float, Y: float, bearing: float, foot) -> list:
    """Every style on boards in a row, for looking at the vocabulary in the viewer: one board 6.4 by 1.9 m a style,
    7 m apart, six to a line, each line 14 m behind the last, from the point at (X, Y) (Lambert-93), facing `bearing` (degrees clockwise from north), each on a
    pale wash of wall. Only drawn when the export runs with GRAFFITI_SHEET="x,y,bearing" (the viewer's metres); never
    in a build that ships."""
    b = math.radians(bearing)
    n = np.array([math.sin(b), math.cos(b)])
    t = np.array([-n[1], n[0]])                            # as the export's walls: n = (t.y, -t.x)
    rows = []
    for h in HANDS:                                          # each hand, five writers, each with a different mark
        rows.append([("tag", {"who": {"id": f"sheet:{h}:{k}", "hand": h, "ink": ["black", "sky", "red", "silver", "magenta"][k],
                                      "th": 0.014 + 0.005 * k, "size": 0.8 + 0.15 * k, "letters": 3 + k % 4, "orn": ([None] + list(ORNAMENTS))[k + (2 if h in ("round", "chunky") else 0)]}},
                      1.1) for k in range(5)])
    rows.append([("throwup", {"style": st}, 1.5) for st in THROWS])
    rows.append([("piece", {"style": "blocks"}, 3.0), ("piece", {"style": "wild"}, 3.0)])
    rows.append([("piece", {"style": "bubble"}, 3.0), ("piece", {"style": "3d"}, 3.0)])
    rows.append([("roller", {}, 3.0), ("roller", {"seed": "r2"}, 3.0)])
    rows.append([("character", {"style": f}, 1.1) for f in ("blob", "ghost", "bean", "bot", "puss")])
    ms = list(MOTIFS) + ["script"]
    for k in range(0, len(ms), 12):
        rows.append([("stencil", {"motif": m}, 0.45) for m in ms[k:k + 12]])
    rows.append([("stencil", {"motif": "rat", "repeat": 3, "seed": "two"}, 0.4), ("stencil", {"motif": "heart", "seed": "two2"}, 0.5),
                 ("stencil", {"motif": "bee", "seed": "two5"}, 0.5), ("stencil", {"motif": "script"}, 1.2)])
    rows.append([("pasteup", {"style": st}, 1.0) for st in ("sheets", "row", "torn", "cutout", "stickers")])
    rows.append([("buff", {}, 1.2), ("buff", {"seed": "b2"}, 1.2), ("buff", {"seed": "b3"}, 1.2), ("buff", {"seed": "b4"}, 1.2)])
    out = []
    for r, row in enumerate(rows):                         # lines of six boards, each 14 m behind the one before
        a, tt, nn = np.array([X, Y]) + t * (7.0 * (r % 6)) + n * (14.0 * (r // 6)), t, n
        z = foot(*a)
        common = {"a": [round(float(a[0]), 3), round(float(a[1]), 3)], "t": [round(float(tt[0]), 5), round(float(tt[1]), 5)],
                  "n": [round(float(nn[0]), 5), round(float(nn[1]), 5)], "wall": "spot"}
        out.append({**common, "kind": "panel", "seed": f"sheet:{r}", "wash": "cream", "w": 6.4, "h": 1.9, "s": 0.0, "z": round(z + 0.2, 3), "lift": -0.004})
        x = 0.2
        gap = (6.0 - sum(w for _, _, w in row)) / max(len(row), 1)
        for k, (kind, more, w) in enumerate(row):
            seed = more.pop("seed", f"sheet:{r}:{k}")
            h = 1.5 if kind in ("piece", "roller") else 1.2 if kind in ("throwup", "character", "buff") else w
            sw, sh = shapes_size(make(kind, seed, w, h, more.get("motif"), more.get("who"), more.get("style"), more.get("repeat", 1)))
            out.append({**common, "kind": kind, "seed": seed, "w": w, "h": h, **more, "s": round(x + gap / 2, 3), "z": round(z + 0.2 + max(0.05, (1.9 - sh) / 2), 3)})
            x += w + gap
    return out


# ---------------------------------------------------------------- the step: the layer of what is on the walls

STATS = area.OUT / "graffiti_rule_stats.json"      # the `graffiti` step (graffiti.py) has graffiti_stats.json
ART = area.OUT / "art"                     # the layer: <cell>.glb beside the cells, index.json, the record
ART_RECORD = ART / "_made_from.json"


# Each rule has a version of its own, bumped by hand when what it makes should change (as an engine's importer is):
# the layer records them beside what it made. The whole layer is drawn at every run (some 5 s an arrondissement), and
# a cell's file is written only when its bytes differ, so that `compose` copies only what changed.
DRAW_VERSION = 3          # how a work looks (make_*, draw): 2 = writers, six hands, rollers, characters, 34 stencils, buff; 3 = a larger shine on throw-ups
PLACE_VERSION = 3         # where works stand (fill_wall, fill_spot, the hand works): 2 = the layer apart from the cells; 3 = a spot painted over everything covers a venue's front too, and a spot's tags stay above its foot


def _walls() -> tuple:
    """The export's walls (wallspans.py): the rule's walls, each with `foot` a function of (s0, s1) read off the ground
    at its two ends, and the edges of the buildings' rings."""
    from . import wallspans as ws
    if not ws.WALLS.exists() or not ws.EDGES.exists():
        raise SystemExit("no out/art_walls.json or out/art_edges.npy: run the export first")
    d = json.loads(ws.WALLS.read_text())
    ws_ = []
    for w in d["walls"]:
        L, (f0, f1) = max(w["len"], 1e-6), w["foot"]
        w = {**w, "a": np.asarray(w["a"]), "t": np.asarray(w["t"]), "n": np.asarray(w["n"]), "spans": [tuple(sp[:4]) + (tuple(sp[4]),) for sp in w["spans"]],
             "foot": (lambda f0, f1, L: lambda s0, s1: max(f0 + (f1 - f0) * min(max(s0 / L, 0), 1), f0 + (f1 - f0) * min(max(s1 / L, 0), 1)))(f0, f1, L)}
        ws_.append(w)
    E = np.load(ws.EDGES)
    return d["origin"], ws_, {c: E[:, k] for k, c in enumerate(ws.EDGE_COLS)}


class Edges:
    """The buildings' edges, to find the wall a spot or a hand work stands on, and the rule's windows and door on it."""

    def __init__(self, E: dict):
        self.E = E
        a = np.column_stack([E["ax"], E["ay"]])
        b = np.column_stack([E["bx"], E["by"]])
        self.a, self.b = a, b
        self.L = np.hypot(*(b - a).T)
        self.tree = shapely.STRtree(shapely.linestrings(np.stack([a, b], axis=1)))

    def at(self, X, Y, faces=None, least=1.0, reach=25.0):
        """The nearest edge to (X, Y) at least `least` m long, turned within 50 degrees of `faces`; None if it is
        another area's (as the export's wall_at was)."""
        best = None
        for k in self.tree.query(Point(X, Y).buffer(reach)):
            k = int(k)
            Ls = self.L[k]
            if Ls < least:
                continue
            t_ = (self.b[k] - self.a[k]) / Ls
            n_ = np.array([t_[1], -t_[0]])
            if faces is not None and abs((np.degrees(np.arctan2(n_[0], n_[1])) - float(faces) + 180) % 360 - 180) > 50:
                continue
            s_ = float(np.clip((np.array([X, Y]) - self.a[k]) @ t_, 0, Ls))
            d_ = float(np.hypot(*(self.a[k] + t_ * s_ - (X, Y))))
            if best is None or d_ < best[0]:
                best = (d_, k, t_, n_, s_)
        if best is None or self.E["nowhere"][best[1]]:
            return None
        _, k, t_, n_, s_ = best
        a_, Ls, f0, f1 = self.a[k], float(self.L[k]), float(self.E["foot0"][k]), float(self.E["foot1"][k])
        foot = lambda s0, s1: max(f0 + (f1 - f0) * min(max(s0 / Ls, 0), 1), f0 + (f1 - f0) * min(max(s1 / Ls, 0), 1))
        return {"a": [round(float(a_[0]), 3), round(float(a_[1]), 3)], "t": [round(float(t_[0]), 5), round(float(t_[1]), 5)],
                "n": [round(float(n_[0]), 5), round(float(n_[1]), 5)], "s": s_, "len": Ls, "foot": foot,
                "cell": (int(self.E["ix"][k]), int(self.E["iy"][k])), "k": k}

    def holes(self, w_, every=True):
        """The rule's door, and its glass if `every`, on the edge, as (s0, s1, z0, z1) from the edge's start; a building
        that keeps clean (a shop's) keeps its whole ground floor, but for a spot painted over everything (`every` off),
        which keeps only its door clear (a venue's walls: Point Éphémère)."""
        from .export import _bays
        from .wallspans import openings
        E, k = self.E, w_["k"]
        gf, H = float(E["gf"][k]), float(E["H"][k])
        if E["skip"][k] and every:
            return [(0.0, float(self.L[k]), -1.0, gf)]
        first, second, era = int(E["first"][k]), int(E["second"][k]), int(E["era"][k])
        nb, w = _bays(float(E["tot"][k]), H, (first, second, era), 3.2)
        out_ = []
        for h0, h1, v0, v1 in openings(float(E["tot"][k]), nb, w, era, int(second % nb) if nb else -1, gf, H):
            if every or v0 < 0:
                out_.append((h0 - float(E["off"][k]), h1 - float(E["off"][k]), v0, v1))
        return out_


def place() -> dict:
    """Every work of the layer, placed whole: {cell: [item]}, and the figures of what was placed."""
    import os
    from .common import TO_L93
    cfg = config()
    (ox, oy), walls, E = _walls()
    dens = Density(cfg, ox, oy, list(getattr(area, "ARRONDISSEMENTS", [])))
    rate = rates(cfg)
    counts = {w: {} for w in WALLS}
    out = {}
    pts_ = np.array([w["a"] for w in walls]) if walls else np.zeros((1, 2))
    writers = Writers(cfg, area.NAME, (*pts_.min(axis=0), *pts_.max(axis=0)))
    for w_ in walls:
        for it in fill_wall(w_, dens, rate, counts, writers):
            it["op"] = opacity(cfg, it["kind"], it["seed"])
            out.setdefault(tuple(w_["cell"]), []).append(it)
    edges = Edges(E)
    spots = []
    for sp in cfg.get("spots") or []:
        X, Y = TO_L93.transform(*sp["at"][:2])
        w_ = edges.at(X, Y, sp.get("faces"), min(float(sp.get("length_m", 8.0)), 4.0))   # a wall long enough, not a cut corner
        if w_ is None:
            continue
        holes = edges.holes(w_, every=sp.get("cover", "wall") != "all")
        its = fill_spot(sp, w_, counts, holes)
        for it in its:
            it["op"] = opacity(cfg, it["kind"], it["seed"], sp)
            it["spot"] = sp["name"]                        # for its record
        out.setdefault(w_["cell"], []).extend(its)
        a_, t_, n_, s_ = np.array(w_["a"]), np.array(w_["t"]), np.array(w_["n"]), w_["s"]
        spots.append({"name": sp["name"], "placed": True, "items": len(its), "holes": len(holes), "at_m": [round(float(a_[0] + t_[0] * s_ - ox), 1), round(float(a_[1] + t_[1] * s_ - oy), 1)],
                      "faces": round(float(np.degrees(np.arctan2(n_[0], n_[1])) % 360), 0)})
    # the works drawn by hand (config/artworks.yaml): on the wall OpenStreetMap's point lies on, centred there
    hand = []
    aw = area.INTERIM / "artworks.json"
    works_ = {w["osm"]: w for w in json.loads(aw.read_text()).get("works", [])} if aw.exists() else {}
    for e in hand_entries():
        if e.get("osm") in works_ and works_[e["osm"]].get("wall") and not e.get("at"):
            X, Y = works_[e["osm"]]["wall"]["at"]
            faces = e.get("faces", works_[e["osm"]]["wall"].get("faces_deg"))
        elif e.get("at"):
            X, Y = TO_L93.transform(*e["at"][:2])
            faces = e.get("faces")
        else:
            continue
        W_, H_ = hand_size(e)
        w_ = edges.at(X, Y, faces, min(W_, 2.0), reach=8.0)
        if w_ is None:
            continue
        s_ = float(np.clip(w_["s"] - W_ / 2 + float(e.get("shift_m", 0.0)), 0.05, max(w_["len"] - W_ - 0.05, 0.05)))
        z_ = w_["foot"](s_, s_ + W_) + float(e.get("foot_m", 1.0))
        item = {"kind": "hand", "seed": e["id"], "entry": {k: v for k, v in e.items()}, "w": round(W_, 3), "h": round(H_, 3),
                "a": w_["a"], "t": w_["t"], "n": w_["n"], "s": round(s_, 3), "z": round(z_, 3), "lift": 0.004, "wall": "hand",
                "op": round(float(e.get("opacity", 1.0)), 2)}
        out.setdefault(w_["cell"], []).append(item)
        a_, t_ = np.array(w_["a"]), np.array(w_["t"])
        hand.append({"id": e["id"], "kind": e.get("kind", "mural"), "at_m": [round(float(a_[0] + t_[0] * (s_ + W_ / 2) - ox), 1), round(float(a_[1] + t_[1] * (s_ + W_ / 2) - oy), 1)],
                     "faces": round(float(np.degrees(np.arctan2(w_["n"][0], w_["n"][1])) % 360), 0), "size": [round(W_, 2), round(H_, 2)], "foot_z": round(z_, 2)})
    if os.environ.get("GRAFFITI_SHEET"):                   # a specimen sheet of every style, to look at (never shipped)
        from .common import CELL
        sx_, sy_, sb_ = map(float, os.environ["GRAFFITI_SHEET"].split(","))
        for it in specimens(sx_ + ox, sy_ + oy, sb_, lambda X, Y: float(E["foot0"][int(edges.tree.nearest(Point(X, Y)))])):
            c_ = (int(np.floor((it["a"][0] + it["t"][0] * it["s"] - ox) / CELL)), int(np.floor((it["a"][1] + it["t"][1] * it["s"] - oy) / CELL)))
            out.setdefault(c_, []).append(it)
    stats = {"density": "the City's reports (interim/graffiti.json)" if dens.reports is not None else "the table of config/graffiti.yaml",
             "volume": dens.volume, "walls": {w: sum(1 for x in walls if x["kind"] == w) for w in WALLS},
             "counts": counts, "items": sum(len(v) for v in out.values()), "spots": spots, "hand": hand,
             "writers": len(writers.all),
             "where": sorted([it["wall"], it["kind"], round(it["a"][0] + it["t"][0] * it["s"] - ox, 1), round(it["a"][1] + it["t"][1] * it["s"] - oy, 1),
                              round(float(np.degrees(np.arctan2(it["n"][0], it["n"][1])) % 360))] for its in out.values() for it in its)}
    return out, stats, (ox, oy)


def _draw_cell(name: str, its: list, ox: float, oy: float) -> tuple:
    """One cell's layer, written and packed as the export writes a cell (export.write_glb, meshopt): the same frame,
    the same colour bytes, so that the cell's material draws it. Returns (triangles by wall, whether the file changed)."""
    import os
    from .export import Mesh, meshopt, write_glb
    m = Mesh()
    tris = {}
    for it in its:
        tris[it["wall"]] = tris.get(it["wall"], 0) + draw(m, it)
    pos, nrm, col, uv0, uv1, idx = m.arrays()
    col = col.copy()
    col[:, 0] = (col[:, 0] & 7) * 40 + (col[:, 0] >> 3)
    gl_pos = np.column_stack([pos[:, 0] - ox, pos[:, 2], -(pos[:, 1] - oy)])
    gl_nrm = np.column_stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]])
    raw, packed, f = ART / f"_raw_{name}.glb", ART / f"_new_{name}.glb", ART / f"{name}.glb"
    write_glb(raw, gl_pos, gl_nrm, col, uv0.astype(np.float64), uv1, idx, {"name": f"{name}.art"})
    meshopt(raw, packed)
    raw.unlink(missing_ok=True)
    changed = not f.exists() or f.read_bytes() != packed.read_bytes()
    if changed:
        os.replace(packed, f)
    else:
        packed.unlink()
    return tris, changed


def records(out: dict, ox: float, oy: float) -> dict:
    """{cell: its file of records}: one for each work of the layer (pipeline/make/records.py has the layout). A work by hand
    is named by its entry; one by rule by its kind and its place on the wall, which is all that tells it from another."""
    from . import grid
    from .records import file_of, number, place_key
    aw = area.INTERIM / "artworks.json"
    known = {w["osm"]: w for w in json.loads(aw.read_text()).get("works", [])} if aw.exists() else {}
    rows = []
    for cell, its in out.items():
        for it in its:
            X, Y = (it["a"][i] + it["t"][i] * (it["s"] + it["w"] / 2) for i in (0, 1))
            d = {"is": it["kind"], "wall": it["wall"], "width_m": round(float(it["w"]), 2), "height_m": round(float(it["h"]), 2), "foot": round(float(it["z"]), 2),
                 "opacity": it["op"]}
            r = {"id": f"art:{it['kind']}{place_key(X, Y, it['z'])}", "kind": "work on a wall", "at": [round(X - ox, 2), round(Y - oy, 2)],
                 "faces": round(float(np.degrees(np.arctan2(it["n"][0], it["n"][1])) % 360), 1), "drawn": d, "cell": list(cell)}
            if it["wall"] == "hand":
                e, hand = it["entry"], f"hand:config/artworks.yaml#{it['entry']['id']}"
                w = known.get(e.get("osm"), {})
                d["is"] = e.get("kind", "mural")
                r["id"] = f"art:{e['id']}"
                r["from"] = {"drawing": hand, "how many": hand, **({"place": "source:osm"} if w and not e.get("at") else {"place": hand})}
                r.update({k: v for k, v in (("name", w.get("name")), ("alt", {"osm": e["osm"]} if e.get("osm") else None)) if v})
                d.update({k: w[k] for k in ("artist", "year") if w.get(k)})
            elif it["wall"] == "spot":
                d["spot"] = it["spot"]
                r["from"] = {"place": "hand:config/graffiti.yaml", "how many": "hand:config/graffiti.yaml"}
            elif it["wall"] in ("front", "gable"):
                r["on"] = it["seed"].split(":")[0]
            rows.append(r)
    rows, clash, _ = number(rows)
    by: dict = {}
    for r in sorted(rows, key=lambda r: r["id"]):
        by.setdefault(tuple(r.pop("cell")), []).append(r)
    return {grid.cell_name(*c): file_of(c, rs) for c, rs in by.items()}, clash


def table(s: dict) -> str:
    """How many of each kind on each kind of wall, and the triangles they cost."""
    rows = [f"{'wall':9}" + "".join(f"{k:>10}" for k in KINDS) + f"{'triangles':>11}"]
    for w in WALLS:
        c = s["counts"].get(w, {})
        if sum(c.values()) or s["walls"].get(w):
            rows.append(f"{w:9}" + "".join(f"{c.get(k, 0):>10}" for k in KINDS) + f"{s['triangles'].get(w, 0):>11}")
    tot = {k: sum(s["counts"].get(w, {}).get(k, 0) for w in WALLS) for k in KINDS}
    rows.append(f"{'all':9}" + "".join(f"{tot[k]:>10}" for k in KINDS) + f"{sum(s['triangles'].values()):>11}")
    return "\n".join(rows)



def run() -> dict:
    """The layer of what is painted on the walls: placed from the walls the export left (wallspans.py), drawn cell by
    cell into out/art/<cell>.glb, the whole of it at every run (seconds), each file written only when its bytes
    changed, with out/art/index.json for the viewer and the rules' versions in out/art/_made_from.json. No cell of the
    export is made again for it, and the export does not read it. Then the figures (out/graffiti_rule_stats.json): how
    many of each kind on each kind of wall, their triangles, a spot that found no wall."""
    import hashlib
    import time
    from . import grid, issues
    t0 = time.time()
    out, s, (ox, oy) = place()
    ART.mkdir(parents=True, exist_ok=True)
    index, made, tris_all = {}, 0, {w: 0 for w in WALLS + ("hand",)}
    for (ix, iy), its in sorted(out.items()):
        name = grid.cell_name(ix, iy)
        tr, changed = _draw_cell(name, its, ox, oy)
        made += changed
        for w, n in tr.items():
            tris_all[w] = tris_all.get(w, 0) + n
        f = ART / f"{name}.glb"
        index[name] = {"file": f.name, "ix": ix, "iy": iy, "triangles": int(sum(tr.values())), "bytes": f.stat().st_size,
                       "sha1": hashlib.sha1(f.read_bytes()).hexdigest()[:16]}
    for f in ART.glob("*.glb"):                          # a cell that no longer has anything on its walls
        if f.stem not in index:
            f.unlink()
    from .export import _keep
    _keep(ART / "index.json", json.dumps({"about": "the layer of what is painted on the walls (graffiti_rule.py): one mesh a cell that has any, "
                                          "loaded and dropped with the cell, drawn with its own opacity (?graffiti=)", "cells": index}, indent=1, sort_keys=True))
    from .records import publish_walls
    recs, clash = records(out, ox, oy)
    publish_walls(area.OUT, recs)
    ART_RECORD.write_text(json.dumps({"draw_version": DRAW_VERSION, "place_version": PLACE_VERSION, "cells": len(index), "changed": made,
                                      "at": time.strftime("%Y-%m-%dT%H:%M:%S")}, sort_keys=True))
    s["triangles"] = tris_all
    s["layer"] = {"cells": len(index)}                  # what was placed, the same for the same walls and config
    _keep(PLACED, json.dumps(s, indent=1))
    s["layer"] = {"cells": len(index), "made": made, "seconds": round(time.time() - t0, 1)}   # this run's figures: the statistics only
    s["arrondissements"] = list(area.ARRONDISSEMENTS) if hasattr(area, "ARRONDISSEMENTS") else []
    s["kinds"] = {k: sum(s["counts"].get(w, {}).get(k, 0) for w in WALLS) for k in KINDS}
    print(f"graffiti by rule, density from {s['density']}, volume {s['volume']}, {s['writers']} writers")
    print(table(s))
    print(f"  layer (draw v{DRAW_VERSION}, place v{PLACE_VERSION}): {len(index)} cells with something on their walls, {made} of their files changed, in {s['layer']['seconds']} s")
    for sp in s.get("spots", []):
        print(f"  spot {sp['name']}: " + (f"{sp['items']} works at {sp['at_m']}, facing {sp['faces']}°" if sp.get("placed") else "no wall found"))
    for h in s.get("hand", []):
        print(f"  hand {h['id']}: {h['kind']} {h['size'][0]} by {h['size'][1]} m at {h['at_m']}, facing {h['faces']}°")
    issues.clear("graffiti_rule")
    if clash:
        issues.found("id_collision", f"{len(clash)} id(s) are shared by two different works on the walls: " + ", ".join(clash[:8]), n=len(clash), step="graffiti_rule",
                     todo="both are in out/records, the second as `<id>~2`: give them a key that tells them apart (graffiti_rule.records)")
    lost = [sp["name"] for sp in s.get("spots", []) if not sp.get("placed")]   # a spot of another area is simply not here
    if lost:
        issues.found("graffiti_spot_without_wall", f"{len(lost)} spot(s) of {FILE.name} found no wall within 25 m: " + ", ".join(lost),
                     step="graffiti_rule", n=len(lost), todo="check `at` and `faces` in the entry")
    STATS.write_text(json.dumps(s, indent=1))
    return s


if __name__ == "__main__":
    run()
