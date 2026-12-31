"""What the walls offer the layer of what is painted on them (graffiti_rule.py), as the export knows the walls.

The rule: what is *of* the city (a wall, its windows and its door, the ground under it) is the cell's, made by the
export; what is *on* the walls (graffiti, the hand-drawn mosaics and murals) is a layer of its own, made by the
`graffiti_rule` step from what the export leaves here, so that a change to the drawing never makes a cell again.

The export writes, when it changed:
  out/art_walls.json   the walls where graffiti goes by rule: bare ground floors of street fronts (their free spans,
                       between the rule's windows and its door bay, as look.ts lays them out), party walls bare over a
                       lower neighbour, quay walls, the railway's retaining walls, the walls of the water; each with its
                       frame (a, t, n), its spans, its street and the ground at its two ends
  out/art_edges.npy    every edge of the first ring of every building but the landmarks, with what the layer needs to
                       find the wall a spot or a hand work stands on and keep it off the rule's windows and door

Also here: which shops' shutters carry a tag (drawn by the viewer, so read by the export into the hours rows), from
config/shutters.yaml and the City's reports.
"""
from __future__ import annotations

import json
import zlib

import numpy as np
import shapely
from shapely.geometry import Point

from . import area, memo

WALLS = area.OUT / "art_walls.json"
EDGES = area.OUT / "art_edges.npy"
REPORTS = area.INTERIM / "graffiti.json"
SHUTTERS = area.ROOT / "config" / "shutters.yaml"
EDGE_COLS = ("ax", "ay", "bx", "by", "bldg", "ix", "iy", "foot0", "foot1", "tot", "off", "H", "gf", "first", "second", "era", "skip", "nowhere")


def chance(*seed) -> float:
    return zlib.crc32("|".join(map(str, seed)).encode()) / 2 ** 32


def openings(U: float, nb: int, w: float, era: int, dbi: int, gf: float, H: float) -> list:
    """Where the rule's front (look.ts) has glass or a door, as (s0, s1, z0, z1) along the front's run: the door's bay
    over the ground floor, each ground-floor window, and the windows of the floors over it."""
    margin = 0.55
    out = []
    if nb < 1:
        return out
    ww = window_half(era, w)
    for k in range(nb):
        uc = margin + (k + 0.5) * w
        if k == dbi:
            out.append((margin + k * w, margin + (k + 1) * w, -1.0, gf))
            continue
        out.append((uc - ww - 0.06, uc + ww + 0.06, 1.0, gf - 0.55))
        if H > gf:
            out.append((uc - ww - 0.06, uc + ww + 0.06, gf - 0.1, H))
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
        out.append((uc - ww, uc + ww, 0.25, 0.88, ("tag", "throwup", "stencil", "buff")))
    edges.append(U)
    door = (margin + dbi * w + 0.05, margin + (dbi + 1) * w - 0.05) if 0 <= dbi < nb else (-9.0, -9.0)
    for p, q in zip(edges[0::2], edges[1::2]):
        if q - p > 0.32:
            jamb = ("jamb_end",) if abs(q - door[0]) < 0.01 else ("jamb_start",) if abs(p - door[1]) < 0.01 else ()
            out.append((p + 0.04, q - 0.04, 0.9, min(1.95, gf - 0.25), ("tag", "stencil", "pasteup", "buff") + jamb))
    return out


def shutter_tags(points: list, ox: float, oy: float) -> set:
    """Which shops' rolled-down shutters carry a tag: [index into `points`, each the shop's place in Lambert-93]. A
    shop's likelihood follows the City's `shutter` reports within `reach_m` of it (config/shutters.yaml):
    `floor` with none, rising to `ceiling` at `full_at` reports; its lot, by its place, decides. With no reports, the
    floor everywhere (and `fallback` where set). The viewer draws the tag (trades.ts `shutterTag`) while the shutter
    is down."""
    m = ((memo.yaml(SHUTTERS) or {}) if SHUTTERS.exists() else {}).get("shutters") or {}
    lo, hi, full = float(m.get("floor", 0.02)), float(m.get("ceiling", 0.6)), float(m.get("full_at", 6))
    reach = float(m.get("reach_m", 15.0))
    tree = pts = None
    if REPORTS.exists():
        d = json.loads(REPORTS.read_text())
        P = [(p_["at_m"][0] + ox, p_["at_m"][1] + oy, float(p_.get("shutter", 0))) for p_ in d.get("points", []) if p_.get("shutter")]
        if P:
            pts = np.array(P)
            tree = shapely.STRtree([Point(x, y) for x, y, _ in P])
    else:
        lo = float(m.get("fallback", lo))
    out = set()
    for i, (x, y) in enumerate(points):
        r = 0.0
        if tree is not None:
            idx = tree.query(Point(x, y).buffer(reach), predicate="intersects")
            r = float(pts[idx, 2].sum()) if len(idx) else 0.0
        p = lo + (hi - lo) * min(1.0, r / max(full, 1e-6))
        if chance("shutter", round(x, 1), round(y, 1)) < p:
            out.add(i)
    return out


