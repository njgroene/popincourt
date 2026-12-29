"""Skate grounds: the low stone furniture skaters ride.

OpenStreetMap maps the ground (`sport=skateboard`), never what stands on it. Two ways to fill one:

  by hand   `config/skate.yaml` lists the pieces of a ground somebody has looked at, each by what it is, where it
            stands in the ground's own frame and how it is turned (place de la République is the example: its
            pieces were taken from photographs, which are looked at and never shipped);
  by rule   any other ground gets a flat pad, two ledges, a tilted slab and, from 300 m2, a stepped platform, at
            places drawn by lot from its OpenStreetMap id.

Every piece is a plain block of stone or timber, to the measure of the real kind of thing, not a survey of one:

  diamond   a faceted pyramid on a kite-shaped foot, knee-high at its peak
  star      a six-sided pad whose top is cut in three tilted wedges round a level star
  arc       a curved ledge, a third of a metre high (`dark: true` for the dark granite one)
  bench     the same curve as a slab on three feet
  pad       a low flat pad to ride up onto
  steps     a long platform in three steps, each with its edge
  deck      a timber deck
  slab      a tilted slab, its high edge a ledge
  block     a short ledge

The playgrounds step calls `pieces` for each skate ground; its rows are drawn by `add` and closed to the walker
by `solids`, as the play equipment is.
"""
from __future__ import annotations

import zlib

import numpy as np
import yaml
from shapely.geometry import Point, Polygon

from .common import ROOT

CONFIG = ROOT / "config" / "skate.yaml"
RUBBER, METAL, WOOD, PALE = 28, 40, 80, 120       # COLOR_0 alpha of class 6 (export.CLASS_6)
SIZE = {"diamond": 3.4, "star": 3.1, "arc": 2.4, "bench": 2.4, "pad": 1.8, "steps": 4.8, "deck": 3.3, "slab": 1.4, "block": 0.8}   # m: the room a piece takes, as a radius


def config() -> dict:
    return (yaml.safe_load(CONFIG.read_text()) or {}) if CONFIG.exists() else {}


def pieces(ident: int, g, c, u, L: float, W: float) -> list[dict]:
    """The pieces of the skate ground `g` (OpenStreetMap way `ident`; its middle c, its long axis u, L by W m)."""
    c, u = np.array(c, float), np.array(u, float)
    hand = config().get(f"way {ident}")
    out = []

    def piece(kind, at, turn, **more):
        v = np.array([-u[1], u[0]])
        p = c + u * at[0] + v * at[1]
        a = np.arctan2(u[1], u[0]) + np.radians(turn)
        h = zlib.crc32(f"skate{ident},{len(out)}".encode())
        out.append({"kind": "skate", "is": kind, "c": [round(float(p[0]), 2), round(float(p[1]), 2)],
                    "u": [round(float(np.cos(a)), 4), round(float(np.sin(a)), 4)], "r": SIZE[kind], "h": [h & 255, (h >> 8) & 255], "of": ident, **more})

    if hand:
        if hand.get("away_from"):                            # the long axis runs away from this point (a statue, a street)
            if float(np.dot(u, c - np.array(hand["away_from"], float))) < 0:
                u = -u
        for e in hand.get("pieces") or []:
            piece(e["is"], e["at"], float(e.get("turn", 0.0)), **({"dark": True} if e.get("dark") else {}))
        return out
    rng = np.random.default_rng(zlib.crc32(f"skate{ident}".encode()))
    wanted = ["pad", "block", "block", "slab"] + (["steps"] if g.area >= 300 else []) + (["arc"] if g.area >= 500 else [])
    placed, free = [], g.buffer(-0.8)
    x0, y0, x1, y1 = g.bounds
    for kind in wanted:
        for _ in range(80):
            p = np.array([rng.uniform(x0, x1), rng.uniform(y0, y1)])
            if all(np.hypot(*(p - q)) >= SIZE[kind] + rq + 1.5 for q, rq in placed) and free.contains(Point(*p).buffer(SIZE[kind] * 0.8)):
                d = p - c
                piece(kind, (float(np.dot(d, u)), float(np.dot(d, [-u[1], u[0]]))), float(rng.choice([0, 90])))
                placed.append((p, SIZE[kind]))
                break
    return out


def _outline(o) -> list[Polygon]:
    """The foot of a piece (Lambert-93)."""
    c, u = np.array(o["c"]), np.array(o["u"])
    v = np.array([-u[1], u[0]])
    P = lambda pts: Polygon([c + u * a + v * b for a, b in pts])
    rect = lambda la, lb, a=0.0, b=0.0: P([(a - la / 2, b - lb / 2), (a + la / 2, b - lb / 2), (a + la / 2, b + lb / 2), (a - la / 2, b + lb / 2)])
    k = o["is"]
    if k == "diamond":
        return [P(DIAMOND)]
    if k == "star":
        return [P([(3.0 * np.cos(i * np.pi / 3), 3.0 * np.sin(i * np.pi / 3)) for i in range(6)])]
    if k in ("arc", "bench"):
        return [P(_arc(6.0, 4.6, 0.45))]
    if k == "pad":
        return [rect(2.6, 2.2)]
    if k == "steps":
        return [rect(9.0, 3.0)]
    if k == "deck":
        return [rect(6.0, 2.5)]
    if k == "slab":
        return [rect(2.4, 1.1)]
    if k == "block":
        return [rect(1.4, 0.45)]
    return []


DIAMOND = [(3.2, 0.0), (-0.3, 1.9), (-2.7, 0.8), (-2.7, -0.8), (-0.3, -1.9)]   # the kite's foot: its point, its two shoulders, its blunt tail


def _arc(R: float, length: float, wide: float, n: int = 8) -> list[tuple[float, float]]:
    """A curved band `length` long round a centre R m behind it, in the piece's frame (a along its chord)."""
    half = length / (2 * R)
    t = np.linspace(-half, half, n + 1)
    outer = [(R * np.sin(a), R * np.cos(a) - R) for a in t]
    inner = [((R - wide) * np.sin(a), (R - wide) * np.cos(a) - R) for a in t[::-1]]
    return outer + inner


def solids(o) -> list:
    """What of a piece the walker cannot cross: all of it, low as it is (the walker goes round, as round a bench)."""
    return _outline(o)


def add(m, o, z):
    """Draw one piece on ground altitude z (export.Mesh). Its frame: u along it, v to its left."""
    from .export import add_slab
    c, u, h = np.array(o["c"]), np.array(o["u"]), o["h"]
    v = np.array([-u[1], u[0]])
    col = lambda mat, d=0: (6, h[0], (h[1] + d) % 256, mat)
    stone = RUBBER if o.get("dark") or o["is"] == "diamond" else PALE     # the dark granite: the diamond, and a ledge so marked
    P3 = lambda a, b, zz: (*(c + u * a + v * b), z + zz)
    P = lambda pts: Polygon([c + u * a + v * b for a, b in pts])
    rect = lambda la, lb, a=0.0, b=0.0: P([(a - la / 2, b - lb / 2), (a + la / 2, b - lb / 2), (a + la / 2, b + lb / 2), (a - la / 2, b + lb / 2)])

    def face(pts, mat=stone, d=0):
        """A flat facet, wound to face up or outwards (away from the piece's middle at its own height)."""
        q = np.array(pts, float)
        nrm = np.cross(q[1] - q[0], q[2] - q[0])
        nrm = nrm / max(1e-9, float(np.linalg.norm(nrm)))
        out = q.mean(axis=0) - np.array([*c, z])
        if nrm[2] < -1e-6 or (abs(nrm[2]) <= 1e-6 and float(np.dot(nrm[:2], out[:2])) < 0):
            q, nrm = q[::-1], -nrm
        m.add(q, nrm, col(mat, d), np.zeros((len(q), 2)), (0, 0), [0, 1, 2] if len(q) == 3 else [0, 1, 2, 0, 2, 3])

    k = o["is"]
    if k == "diamond":                                       # five facets from the foot up to a peak over the shoulders
        apex = P3(-0.6, 0.0, 0.8)
        for i in range(5):
            a, b = DIAMOND[i], DIAMOND[(i + 1) % 5]
            face([P3(*a, 0.0), P3(*b, 0.0), apex], d=i * 9)
    elif k == "star":                                        # six wedges round the middle: three level, three tilted up to the rim
        rim = [(3.0 * np.cos(i * np.pi / 3), 3.0 * np.sin(i * np.pi / 3)) for i in range(6)]
        low, high = 0.14, 0.46
        for i in range(6):
            a, b = rim[i], rim[(i + 1) % 6]
            up = high if i % 2 == 0 else low
            face([P3(0, 0, low), P3(*a, up), P3(*b, up)], d=i * 7)
            face([P3(*a, -0.05), P3(*b, -0.05), P3(*b, up), P3(*a, up)], d=3)
            if i % 2 == 0:                                   # the two cheeks of a tilted wedge, over its level neighbours
                for q_ in (a, b):
                    q3 = np.array([[*(c), z + low], P3(*q_, low), P3(*q_, high)], float)
                    for pts in (q3, q3[::-1]):               # seen from either side
                        n_ = np.cross(pts[1] - pts[0], pts[2] - pts[0])
                        m.add(pts, n_ / max(1e-9, float(np.linalg.norm(n_))), col(stone, 5), np.zeros((3, 2)), (0, 0), [0, 1, 2])
    elif k == "arc":
        add_slab(m, P(_arc(6.0, 4.6, 0.45)), z - 0.05, z + 0.38, col(stone))
    elif k == "bench":                                       # the curve as a slab, on three feet
        add_slab(m, P(_arc(6.0, 4.6, 0.45)), z + 0.33, z + 0.45, col(stone), bottom=True)
        for a in (-0.30, 0.0, 0.30):
            q = (5.78 * np.sin(a), 5.78 * np.cos(a) - 6.0)
            add_slab(m, rect(0.14, 0.36, *q), z - 0.05, z + 0.33, col(stone, 6))
    elif k == "pad":
        add_slab(m, rect(2.6, 2.2), z - 0.05, z + 0.20, col(stone))
    elif k == "steps":                                       # three steps down one long side, an iron edge on each
        for i, (lb, top) in enumerate(((3.0, 0.22), (2.0, 0.44), (1.0, 0.66))):
            add_slab(m, rect(9.0 - i * 1.6, lb, 0.0, (3.0 - lb) / 2), z - 0.05, z + top, col(stone, i * 11))
            add_slab(m, rect(9.0 - i * 1.6, 0.05, 0.0, 1.5 - lb + 0.025), z + top - 0.05, z + top + 0.004, col(METAL), bottom=True)
    elif k == "deck":
        add_slab(m, rect(6.0, 2.5), z - 0.05, z + 0.30, col(WOOD))
        for i in range(1, 6):                                # the joints between its boards
            add_slab(m, rect(6.0, 0.03, 0.0, -1.25 + i * 2.5 / 6), z + 0.30, z + 0.304, col(RUBBER))
    elif k == "slab":                                        # tilted: low along one long edge, a ledge along the other
        lo, hi, la, lb = 0.06, 0.52, 1.2, 0.55
        A, B, C, D = P3(-la, -lb, lo), P3(la, -lb, lo), P3(la, lb, hi), P3(-la, lb, hi)
        face([A, B, C, D])
        face([P3(la, lb, -0.05), P3(-la, lb, -0.05), D, C], d=4)
        face([P3(-la, -lb, -0.05), P3(la, -lb, -0.05), B, A], d=4)
        face([P3(la, -lb, -0.05), P3(la, lb, -0.05), C, B], d=8)
        face([P3(-la, lb, -0.05), P3(-la, -lb, -0.05), A, D], d=8)
    elif k == "block":
        add_slab(m, rect(1.4, 0.45), z - 0.05, z + 0.40, col(stone))
