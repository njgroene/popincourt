"""Église Saint-Ambroise as a church, not as extruded building parts.

Plan: the OpenStreetMap outline of the church (way 63638108) gives the axis and the low parts round the
choir. Sizes and heights were read off the IGN LiDAR HD points over the western two thirds of the building
(the eastern end lies outside the area the points were kept for) and are written below as constants, in
metres, in the church's own frame: `a` runs along the axis from the west front towards the apse, `c`
across it, heights are above the ground at the front. The east end is completed by symmetry and by the
outline. Nothing is taken from photographs or drawings; windows, the rose and the portals are laid out by
rule in the viewer (walls carry a code in COLOR_0 alpha: 110 bays of arched windows, 120 a gable with a
rose, 130 a tower face, 140 the porch).
"""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import Polygon, box

from . import osm

NAME = "Église Saint-Ambroise"
BID = "church:saint-ambroise"
HASH = (0, 37)                       # one stone colour and one surface id for the whole church
BAYS, GABLE, TOWER, PORCH_CODE, BLIND = 110, 120, 130, 140, 100

NAVE = 6.0                           # half width of the nave and choir
EAVE, RIDGE = 22.0, 28.0             # nave, choir and transept
AISLE, AISLE_LOW, AISLE_TOP = 12.5, 11.0, 14.0   # outer wall of the aisles, its height, top of the lean-to roof
FRONT, TOWERS_END = 6.5, 15.0        # the porch ends and the towers begin at FRONT; the towers end at TOWERS_END
PORCH = 11.0                         # half width of the porch
TOWER_IN, TOWER_OUT, TOWER_TOP = 11.0, 19.5, 37.0
SPIRE_TOP = 68.0                     # set by the user (the published height); the highest LiDAR return is at 59 m
TRANSEPT = (43.0, 55.0, 19.0)        # from, to, half width
CHOIR_END = 78.0                     # the apse is a half circle of the nave's width beyond this
LOW = 11.0                           # chapels and ambulatory round the choir


def outline() -> Polygon:
    w = osm.ways(lambda t: t.get("name") == NAME and t.get("amenity") == "place_of_worship")
    return Polygon(w.geometry.iloc[0].coords)


def frame():
    """Origin at the middle of the west front, unit vector along the axis (towards the apse), and across."""
    r = np.array(outline().minimum_rotated_rectangle.exterior.coords)[:4]
    d = [np.hypot(*(r[(i + 1) % 4] - r[i])) for i in range(4)]
    i = int(np.argmin(d))                       # a short side
    m0, m1 = (r[i] + r[(i + 1) % 4]) / 2, (r[(i + 2) % 4] + r[(i + 3) % 4]) / 2
    if m0[0] > m1[0]:                           # the front is the western end (boulevard Voltaire)
        m0, m1 = m1, m0
    e = (m1 - m0) / np.hypot(*(m1 - m0))
    return m0, e, np.array([-e[1], e[0]])


def _local(poly, o, e, n):
    return shapely.transform(poly, lambda p: np.column_stack([(p - o) @ e, (p - o) @ n]))


def _world(poly, o, e, n):
    return shapely.transform(poly, lambda p: o + np.outer(p[:, 0], e) + np.outer(p[:, 1], n))


def _plan():
    """The explicit parts of the plan, in the church frame."""
    t0, t1, tw = TRANSEPT
    apse = shapely.Point(CHOIR_END, 0).buffer(NAVE, 16)
    return shapely.union_all([box(0, -PORCH, FRONT, PORCH), box(FRONT, -AISLE, t0, AISLE), box(FRONT, -TOWER_OUT, TOWERS_END, -TOWER_IN),
                              box(FRONT, TOWER_IN, TOWERS_END, TOWER_OUT), box(t0, -tw, t1, tw), box(t1, -NAVE, CHOIR_END, NAVE), apse])


def footprint() -> Polygon:
    """Ground the church stands on (world): its outline together with the modelled plan."""
    o, e, n = frame()
    return shapely.union_all([outline(), _world(_plan(), o, e, n)]).buffer(0)


def add(m, ground: float, base: float, cls_wall: int, cls_roof: int, triangulate, runs):
    o, e, n = frame()
    g = ground
    W = lambda a, c, z: (*(o + e * a + n * c), g + z)
    stone = lambda code: (cls_wall, HASH[0], HASH[1], code)
    slate = (cls_roof, HASH[0], HASH[1], 255)

    def wall(a0, c0, a1, c1, z0, z1, code=BLIND, u=None):
        """A wall from (a0, c0) to (a1, c1); it faces the right of that direction."""
        d = np.array([a1 - a0, c1 - c0]); L = float(np.hypot(*d)); d = d / L
        nw = e * d[1] - n * d[0]
        zb = base - g if z0 <= 0 else z0
        u0, U = (0.0, L) if u is None else u
        m.add([W(a0, c0, zb), W(a1, c1, zb), W(a1, c1, z1), W(a0, c0, z1)], (nw[0], nw[1], 0), stone(code),
              [(u0, zb - max(z0, 0)), (u0 + L, zb - max(z0, 0)), (u0 + L, z1 - max(z0, 0)), (u0, z1 - max(z0, 0))], (U, z1 - max(z0, 0)), [0, 1, 2, 0, 2, 3])

    def face(pts, col, uv=None):
        """A flat polygon given as (a, c, z) corners in order; its normal follows the order (counter-clockwise from outside)."""
        p = np.array([W(*q) for q in pts])
        nrm = np.cross(p[1] - p[0], p[2] - p[0]); nrm = nrm / np.linalg.norm(nrm)
        tri = [k for i in range(1, len(p) - 1) for k in (0, i, i + 1)]
        m.add(p, nrm, col, np.zeros((len(p), 2)) if uv is None else uv, (1, 1), tri)

    def roof(pts):
        p = np.array([W(*q) for q in pts])
        if np.cross(p[1] - p[0], p[2] - p[0])[2] < 0:
            pts = pts[::-1]
        face(pts, slate)

    def ring(pts, z0, z1, code=BLIND):
        for i in range(len(pts)):
            (a0, c0), (a1, c1) = pts[i], pts[(i + 1) % len(pts)]
            wall(a0, c0, a1, c1, z0, z1, code)

    def rect(a0, c0, a1, c1):          # counter-clockwise, so each wall faces out
        return [(a0, c0), (a1, c0), (a1, c1), (a0, c1)]

    t0, t1, tw = TRANSEPT
    for s in (1, -1):                  # the two sides of the axis
        lo, hi = (NAVE, AISLE) if s > 0 else (-AISLE, -NAVE)
        # aisle: outer wall with a window in each bay, lean-to roof against the nave, clerestory above it
        if s > 0:
            wall(t0, AISLE, TOWERS_END, AISLE, 0, AISLE_LOW, BAYS)
            wall(t0, NAVE, FRONT, NAVE, AISLE_TOP, EAVE, BAYS)
            wall(CHOIR_END, NAVE, t1, NAVE, LOW, EAVE, BAYS)
        else:
            wall(TOWERS_END, -AISLE, t0, -AISLE, 0, AISLE_LOW, BAYS)
            wall(FRONT, -NAVE, t0, -NAVE, AISLE_TOP, EAVE, BAYS)
            wall(t1, -NAVE, CHOIR_END, -NAVE, LOW, EAVE, BAYS)
        roof([(FRONT, s * AISLE, AISLE_LOW), (t0, s * AISLE, AISLE_LOW), (t0, s * NAVE, AISLE_TOP), (FRONT, s * NAVE, AISLE_TOP)])
        # buttresses between the bays of the aisle
        bay = (t0 - TOWERS_END) / 5
        for k in range(1, 5):
            a = TOWERS_END + k * bay
            c0, c1 = (AISLE, AISLE + 1.1) if s > 0 else (-AISLE - 1.1, -AISLE)
            ring(rect(a - 0.45, c0, a + 0.45, c1), 0, 9.5)
            roof([(a - 0.45, c0, 9.5), (a + 0.45, c0, 9.5), (a + 0.45, c1, 9.5), (a - 0.45, c1, 9.5)])
        # nave and choir roof
        roof([(FRONT, s * NAVE, EAVE), (CHOIR_END, s * NAVE, EAVE), (CHOIR_END, 0, RIDGE), (FRONT, 0, RIDGE)])
        # transept arm: side walls, gable end with a rose, roof
        c0, c1 = (AISLE, tw) if s > 0 else (-tw, -AISLE)
        if s > 0:
            wall(t0, tw, t0, AISLE, 0, EAVE, BAYS); wall(t0, AISLE, t0, NAVE, AISLE_TOP, EAVE)
            wall(t1, NAVE, t1, tw, LOW, EAVE, BAYS)
            wall(t1, tw, t0, tw, 0, EAVE, GABLE)
            face([(t1, tw, EAVE), (t0, tw, EAVE), ((t0 + t1) / 2, tw, RIDGE)], stone(BLIND))
        else:
            wall(t0, -AISLE, t0, -tw, 0, EAVE, BAYS); wall(t0, -NAVE, t0, -AISLE, AISLE_TOP, EAVE)
            wall(t1, -tw, t1, -NAVE, LOW, EAVE, BAYS)
            wall(t0, -tw, t1, -tw, 0, EAVE, GABLE)
            face([(t0, -tw, EAVE), (t1, -tw, EAVE), ((t0 + t1) / 2, -tw, RIDGE)], stone(BLIND))
        mid = (t0 + t1) / 2
        roof([(t0, 0, EAVE), (t0, s * tw, EAVE), (mid, s * tw, RIDGE), (mid, 0, RIDGE)])
        roof([(t1, 0, EAVE), (t1, s * tw, EAVE), (mid, s * tw, RIDGE), (mid, 0, RIDGE)])
        # tower: four faces, a flat top, four pinnacles and an eight-sided stone spire
        ta0, ta1, tc0, tc1 = FRONT, TOWERS_END, (TOWER_IN if s > 0 else -TOWER_OUT), (TOWER_OUT if s > 0 else -TOWER_IN)
        ring(rect(ta0, tc0, ta1, tc1), 0, TOWER_TOP, TOWER)
        face([(ta0, tc0, TOWER_TOP), (ta1, tc0, TOWER_TOP), (ta1, tc1, TOWER_TOP), (ta0, tc1, TOWER_TOP)], stone(BLIND))
        ca, cc, r = (ta0 + ta1) / 2, (tc0 + tc1) / 2, (ta1 - ta0) / 2 - 0.35
        ang = [np.pi / 8 + k * np.pi / 4 for k in range(8)]
        for k in range(8):
            p0 = (ca + r * np.cos(ang[k]), cc + r * np.sin(ang[k]), TOWER_TOP)
            p1 = (ca + r * np.cos(ang[(k + 1) % 8]), cc + r * np.sin(ang[(k + 1) % 8]), TOWER_TOP)
            face([p0, p1, (ca, cc, SPIRE_TOP)], stone(BLIND))
        for pa in (ta0 + 0.75, ta1 - 0.75):
            for pc in (tc0 + 0.75, tc1 - 0.75):
                q = rect(pa - 0.6, pc - 0.6, pa + 0.6, pc + 0.6)
                ring(q, TOWER_TOP, TOWER_TOP + 1.6)
                for i in range(4):
                    face([(*q[i], TOWER_TOP + 1.6), (*q[(i + 1) % 4], TOWER_TOP + 1.6), (pa, pc, TOWER_TOP + 5.5)], stone(BLIND))
    # west front: the porch with its three arches, and the nave gable with the rose above it
    wall(0, PORCH, 0, -PORCH, 0, AISLE_LOW, PORCH_CODE)
    wall(0, -PORCH, FRONT, -PORCH, 0, AISLE_LOW); wall(FRONT, PORCH, 0, PORCH, 0, AISLE_LOW)
    roof([(0, -PORCH, AISLE_LOW), (0, PORCH, AISLE_LOW), (FRONT, PORCH, AISLE_TOP), (FRONT, -PORCH, AISLE_TOP)])
    wall(FRONT, NAVE, FRONT, -NAVE, AISLE_TOP, EAVE, GABLE)
    wall(FRONT, TOWER_IN, FRONT, NAVE, AISLE_TOP, EAVE); wall(FRONT, -NAVE, FRONT, -TOWER_IN, AISLE_TOP, EAVE)
    face([(FRONT, NAVE, EAVE), (FRONT, -NAVE, EAVE), (FRONT, 0, RIDGE)], stone(BLIND))
    # apse: a half circle of windows under a half cone
    k = 8
    rim = [(CHOIR_END + NAVE * np.sin(np.pi * i / k), -NAVE * np.cos(np.pi * i / k)) for i in range(k + 1)]
    for i in range(k):
        wall(*rim[i], *rim[i + 1], 0, EAVE, BAYS)
        roof([(*rim[i], EAVE), (*rim[i + 1], EAVE), (CHOIR_END, 0, RIDGE)])
    # the low parts the outline shows and the plan above does not: chapels and ambulatory round the choir
    low = _local(outline(), o, e, n).difference(_plan().buffer(0.05)).buffer(-0.3).buffer(0.3)
    for part in getattr(low, "geoms", [low]):
        if part.is_empty or part.geom_type != "Polygon" or part.area < 6:
            continue
        part = shapely.geometry.polygon.orient(part.simplify(0.4), 1.0)
        v = np.asarray(part.exterior.coords)[:-1]
        L, off, tot, rid = runs(v)
        for i in range(len(v)):
            if L[i] > 1e-3:
                wall(*v[i], *v[(i + 1) % len(v)], 0, LOW, BAYS, (off[i], tot[i]))
        verts, tri = triangulate(part)
        if len(tri):
            m.add(np.array([W(a, c, LOW) for a, c in verts]), (0, 0, 1), slate, verts, (0, 0), tri)

