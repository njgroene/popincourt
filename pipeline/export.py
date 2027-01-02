"""M2 steps 5-8: grey-box geometry per cell, exported as meshopt-compressed GLB, plus index.json,
collision.json and the ground heightfield used by the viewer.

Local frame: x = east, y = north (metres from config/origin.json), z = up relative to the ground
altitude at the origin. glTF frame: X = east, Y = up, Z = south (so glTF = (x, z, -y)).

One mesh per cell. Every vertex carries:
  POSITION, NORMAL
  COLOR_0     r = surface class (CLASS_* / 255), g and b = two hash bytes of the building id, a = 255
  TEXCOORD_0  walls: (metres along the facade run, metres above the building's ground); else local (x, y)
  TEXCOORD_1  walls: (facade run length, wall height) in metres; else (0, 0)
A facade run is a chain of consecutive footprint edges that turn by less than 20 degrees.
"""
from __future__ import annotations

import json
import multiprocessing
import os
import struct
import subprocess
import time
import zlib
from pathlib import Path

import yaml

import geopandas as gpd
import mapbox_earcut as earcut
import numpy as np
import pandas as pd
import shapely
import shapely.affinity
import shapely.ops
from shapely.geometry import LineString, Polygon, Point as Point
from shapely.geometry.polygon import orient

from . import area as area_cfg, boats, bookstalls, bridges, doors as door_list, edges, gather, houses, memo, playgrounds, shopfronts, stairs, church, district, eras, fronts, hours, issues, water, furniture, kerbs, grid, landmarks, groundcover, heights, parks as parks_step, infill, lettering, lidar, metro, osm, railway, roofs, shops, streetlife, terrain, test_area, trees, trades
from .common import CELL, OUT, ROOT, ground_altitude, load_origin
from . import quays as quays_hand
from . import wallspans

CELLS_DIR = OUT / "cells"
SIDES = OUT / "sides"       # beside each cell's mesh, what else the viewer is told of that cell (gather.py)
NOWHERE = 10 ** 6           # the cell of what stands in no cell of this area
CLASS_6 = "trees and street furniture, told apart by COLOR_0.a: 0 trunk, 255 foliage, 28 dark rubber, 40 metal, 80 wood, 120 pale, 132 lamp glass (pale by day, lit at night), 160 red glass, 176 red lamp (lit at night), 186 car paint (picked by COLOR_0.g), 200 yellow enamel, 204 enamel sign (lit at night), 212 and 222 lettering"
CLASS_WALL, CLASS_ROOF, CLASS_ROAD, CLASS_PAVEMENT, CLASS_GROUND, CLASS_KERB, CLASS_TREE = 0, 1, 2, 3, 4, 5, 6
TRUNK_SIDES = 6
KERB = 0.12
SUB = 7.5           # the ground is a mesh of flat triangles: squares of this size cut along one diagonal (see _facets)
RUN_ANGLE = 20.0
GROUND_RES = 5.0    # heightfield shipped to the viewer

ROAD_WIDTH = {"primary": 10.5, "secondary": 9.0, "tertiary": 7.0, "unclassified": 5.5, "residential": 5.0,
              "living_street": 4.5, "service": 3.0, "primary_link": 5.0, "secondary_link": 5.0, "tertiary_link": 4.5,
              "busway": 3.5, "cycleway": 1.8}
ONEWAY_WIDTH = {"primary": 7.0, "secondary": 6.0, "tertiary": 5.0}
PASSAGE_WIDTH, PASSAGE_OVERRUN, PASSAGE_CLEARANCE = 3.5, 2.0, 3.8  # metres; OSM gives none of them
KERB_REACH = {"primary": 17.0, "secondary": 13.0, "primary_link": 9.0, "secondary_link": 9.0}  # how far from a road's line its carriageway can reach
ROAD_TRACK, ROAD_PAINT = 120, 200   # COLOR_0 alpha on the carriageway: cycle track, white paint
CHURCH = landmarks._hand_church()   # the one landmark with a model written by hand; the others are fitted (landmarks.py)
CHURCH_APRON = 22.0   # ground drawn this far round the church
KERB_NEAR = 14.0       # the survey is trusted this close to a surveyed pavement
PAVEMENT_REACH = 14.0  # street space this close to any OSM highway way counts as pavement


# ---------------------------------------------------------------- ground classes

def _num(s):
    try:
        return float(str(s).replace(",", ".").split()[0])
    except (ValueError, IndexError):
        return None


def road_width(t: dict) -> float:
    w = _num(t.get("width")) if t.get("width") else None
    if w and 1.5 <= w <= 30:
        return w
    lanes = _num(t.get("lanes")) if t.get("lanes") else None
    hw = t["highway"]
    if lanes and hw in ("primary", "secondary", "tertiary", "unclassified", "residential"):
        return max(3.0, lanes * 3.0)
    if t.get("oneway") == "yes" and hw in ONEWAY_WIDTH:
        return ONEWAY_WIDTH[hw]
    return ROAD_WIDTH[hw]


def _public(t: dict) -> bool:
    return t.get("access", "yes") in ("yes", "permissive", "designated") and t.get("foot", "yes") != "no"


def passages():
    """Public ways that OSM maps as running through a building (porte cochère, covered passage), as one
    corridor geometry. Private and no-access passages stay closed: their gates are shut in the street.
    With them the ways of a gate that config/doors.yaml says stands open (doors.open_gates): OSM often maps such a
    passage only as `covered` or `tunnel=yes`. Each is cut as wide as the gate's opening, and run on past the mouth
    the gate stands at (past both ends if OSM calls it a building passage); a way OSM closes to the public is not cut.
    Returns the corridor and [(the part cut for a gate, how high its vault is over the ground)]."""
    hand = {}
    for gate in door_list.open_gates():
        for wid in gate["ways"]:
            hand.setdefault(wid, []).append(gate)
    w = osm.ways(lambda t: "highway" in t and ("building_passage" in (t.get("tunnel"), t.get("covered")) or t.get("covered") == "yes" or t.get("tunnel") == "yes"))
    w = w[w.apply(lambda r: _public(r.tags) and ("building_passage" in (r.tags.get("tunnel"), r.tags.get("covered")) or int(r.osm_id) in hand), axis=1)] if len(w) else w
    extra = osm.ways(lambda t: "highway" in t)
    extra = extra[extra.osm_id.isin([k for k in hand if k not in set(w.osm_id)]) & extra.tags.apply(_public)] if len(extra) else extra
    w = pd.concat([w, extra], ignore_index=True) if len(extra) else w
    w = w[w.intersects(grid.build_area())] if len(w) else w
    to = __import__("pyproj").Transformer.from_crs(4326, 2154, always_xy=True)
    out, own = [], []
    for wid, tags, g in zip(w.osm_id, w.tags, w.geometry):
        c = np.asarray(g.coords)
        gates = hand.get(int(wid), [])
        through = "building_passage" in (tags.get("tunnel"), tags.get("covered")) or any(gt["through"] for gt in gates)
        mouths = [np.array(to.transform(*gt["at"])) for gt in gates]
        for end, nxt in ((0, 1), (-1, -2)):  # run on past both mouths so the cut goes clean through the facades
            if not through and not any(np.hypot(*(c[end] - m_)) < 8.0 and np.hypot(*(c[end] - m_)) <= np.hypot(*(c[-1 - end] - m_)) for m_ in mouths):
                continue                     # a gate's way runs on past the mouth its gate stands at, not into a court
            d = c[end] - c[nxt]
            c[end] = c[end] + d / max(np.hypot(*d), 1e-6) * PASSAGE_OVERRUN
        width = min(gt["width"] for gt in gates) if gates else PASSAGE_WIDTH
        p = LineString(c).buffer(width / 2, cap_style="flat", join_style="mitre")
        out.append(p)
        if gates:
            own.append((p, min(gt["clear"] for gt in gates)))
    return (shapely.union_all(out) if out else Polygon()), own


START_REACH, START_INSET, START_CLEAR = 40.0, 2.0, 2.5   # how far the start may step aside to a pavement, how far in from its edge, how far from anything standing on it


def start_point(ox, oy, pavement=None, avoid=None, here=None) -> dict:
    """Where the player first stands. With `start: {street, cross, inset_m}` in the area config: on
    `street`, `inset_m` in from where its OSM centre line meets `cross` (so on the pavement, not in the
    carriageway), looking along it. With `start: {x, y, yaw}`: there, in local metres. Otherwise, or if
    the corner is not found: beside the named street nearest the origin, on the nearest pavement clear of
    `avoid` (trees, posts, stairs, anything else that stands there), looking along the street. `here` is the
    area's own origin where the frame's is another (an area on the city's grid starts by its own station)."""
    hx, hy = here or (ox, oy)
    st = area_cfg.get("start") or {}
    if "x" in st:
        return {"x": float(st["x"]), "y": float(st["y"]), "yaw": float(st.get("yaw", 0.0)), "note": "set in the area config"}
    walk = ("primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian")
    best = None
    if "street" in st:
        inset = float(st.get("inset_m", 9.0))
        a = shapely.line_merge(shapely.union_all(osm.ways(lambda t: t.get("name") == st["street"] and "highway" in t).geometry.values))
        b = shapely.union_all(osm.ways(lambda t: t.get("name") == st["cross"] and t.get("highway") not in (None, "cycleway", "footway")).geometry.values)
        for line in getattr(a, "geoms", [a]):
            if line.is_empty or line.geom_type != "LineString":
                continue
            c = np.asarray(line.coords)
            for c in (c, c[::-1]):
                if b.distance(shapely.Point(c[0])) < 0.5 and LineString(c).length > inset + 5:
                    best = LineString(c)
        if best is not None:
            p, q = best.interpolate(inset), best.interpolate(inset + 5)
            note = f"corner of {st['street']} and {st['cross']}, looking into {st['street']}"
    if best is None:
        o = shapely.Point(hx, hy)
        w = osm.ways(lambda t: "name" in t and t.get("highway") in walk)
        w = w[w.distance(o) < 150]
        if not len(w):
            return {"x": round(hx - ox, 2), "y": round(hy - oy, 2), "yaw": 0.0, "note": "the origin (no named street within 150 m)"}
        r = w.iloc[int(np.argmin(w.distance(o).values))]
        s = r.geometry.project(o)
        s = min(max(s, 0.0), max(r.geometry.length - 5.0, 0.0))
        p, q = r.geometry.interpolate(s), r.geometry.interpolate(s + 5)
        note = f"on {r.tags['name']}, the named street nearest the origin"
        if pavement is not None:   # a street's centre line is in the carriageway: step aside onto the pavement
            near = pavement.intersection(p.buffer(START_REACH)).buffer(-START_INSET)
            if avoid is not None:
                near = near.difference(avoid.intersection(p.buffer(START_REACH + 5)).buffer(START_CLEAR))
            if not near.is_empty:
                on = shapely.ops.nearest_points(near, p)[0]
                p, q = on, shapely.Point(q.x + on.x - p.x, q.y + on.y - p.y)
                note = f"on the pavement of {r.tags['name']}, the named street nearest the origin"
    yaw = float(np.degrees(np.arctan2(-(q.x - p.x), q.y - p.y)))  # 0 = north, positive = towards west
    return {"x": round(p.x - ox, 2), "y": round(p.y - oy, 2), "yaw": round(yaw, 1), "note": note}


def ground_classes(buildings: gpd.GeoDataFrame, cut=None):
    """(roadway, pavement, ground) polygons over the build area, mutually disjoint.
    `cut` is ground that lies under buildings but is open to walk through; it becomes pavement."""
    # the church of Saint-Ambroise stands half outside the build area: the ground is drawn a little
    # further there so that it stands on something. No building, tree or furniture data reaches that far.
    area = grid.build_area()
    if CHURCH:
        area = area.union(church.footprint().buffer(CHURCH_APRON).intersection(shapely.union_all(list(grid.cells().values()))))
    roads = osm.ways(lambda t: t.get("highway") in ROAD_WIDTH and t.get("tunnel") not in ("yes", "building_passage")
                     and t.get("area") != "yes")
    roads = roads[roads.intersects(area)]
    ways = osm.ways(lambda t: "highway" in t)
    ways = ways[ways.intersects(area)]
    # the slowest piece of the export's preparation (some 20 s for an arrondissement), and the same as last time unless
    # the streets, the kerbs or the buildings changed: kept under the fingerprint of all it is made from (memo.py)
    import sys
    # (by the functions of this file it runs and the constants they name, not the whole file: a comment or a change to
    # another rule used to make it again, some 30 s; and the last few kept, so that an edit taken back finds its own)
    key = memo.digest(memo.reached(sys.modules[__name__], "_ground_classes"), memo.source(kerbs), area, buildings.geometry.values, cut,
                      roads.geometry.values, json.dumps(list(roads.tags), default=str), ways.geometry.values, list(ways.closed),
                      json.dumps(list(ways.tags), default=str),
                      [(k, f.read_bytes() if f.exists() else b"") for k in sorted(kerbs.LAYERS) for f in [kerbs.RAW_AREA / "paris" / f"kerbs_{k}.geojson"]])
    return memo.kept("ground_classes", key, lambda: _ground_classes(area, roads, ways, buildings, cut), keep=4)


def _ground_classes(area, roads, ways, buildings, cut):
    roadway = shapely.union_all([g.buffer(road_width(t) / 2, cap_style="flat", join_style="round", quad_segs=3)
                                 for g, t in zip(roads.geometry, roads.tags)])
    # junction fill: round caps only where ways meet, by closing small gaps
    roadway = roadway.buffer(1.0, quad_segs=2).buffer(-1.0, quad_segs=2)
    blocks_raw = shapely.union_all(buildings.geometry.values)
    closed = blocks_raw.buffer(1.5, join_style="mitre").buffer(-1.5, join_style="mitre")
    blocks = shapely.union_all([Polygon(p.exterior) for p in _polys(closed)])  # courtyards belong to the block
    roadway = roadway.difference(blocks).intersection(area)
    estimate = roadway
    areas = [Polygon(g.coords) for g, c, t in zip(ways.geometry, ways.closed, ways.tags)
             if c and len(g.coords) >= 4 and (t.get("area") == "yes" or t.get("highway") == "pedestrian")]
    near = shapely.union_all([shapely.union_all(ways.geometry.values).buffer(PAVEMENT_REACH, quad_segs=2)]
                             + [a.buffer(0) for a in areas])
    street = area.difference(blocks)
    if cut is not None and not cut.is_empty:
        street = street.union(cut.intersection(blocks_raw).intersection(area))
    # surveyed kerbs: the carriageway is the street space the City's plan leaves between pavements,
    # reservations and islands, kept within reach of a road OpenStreetMap maps for vehicles. The widths
    # above are a guess from road class and stand only where the plan has no pavement nearby.
    raised = kerbs.raised()
    drive = roads[[t["highway"] not in ("cycleway", "service") for t in roads.tags]]
    axes = shapely.union_all(drive.geometry.values)
    corridor = shapely.union_all([g.buffer(KERB_REACH.get(t["highway"], 9.0), cap_style="flat", join_style="round", quad_segs=3)
                                  for g, t in zip(drive.geometry, drive.tags)])
    corridor = corridor.buffer(1.0, quad_segs=2).buffer(-1.0, quad_segs=2)
    known = raised.buffer(KERB_NEAR, quad_segs=2)
    between = street.intersection(corridor).intersection(known).difference(raised).difference(kerbs.mixed())
    between = between.buffer(-0.4, join_style="mitre").buffer(0.4, join_style="mitre")      # slivers between outlines
    between = shapely.union_all([p for p in _polys(between) if p.intersects(axes)] or [Polygon()])
    service = roads[[t["highway"] == "service" for t in roads.tags]]
    lanes = shapely.union_all([g.buffer(road_width(t) / 2, cap_style="flat") for g, t in zip(service.geometry, service.tags)] or [Polygon()])
    roadway = shapely.union_all([between, estimate.difference(known), lanes.intersection(street).difference(raised)])
    roadway = roadway.difference(blocks).intersection(area)
    pavement = street.intersection(near).difference(roadway)
    ground = area.difference(roadway).difference(pavement).difference(blocks_raw.buffer(-0.5))
    clean = lambda g: shapely.union_all([p for p in _polys(g.buffer(0)) if p.area > 0.5])
    return clean(roadway), clean(pavement), clean(ground)


RAILWAY = {}          # what the export made of the railway, for the index and the report
COURT_MIN = 30.0     # m2: a hole in a landmark's footprint larger than this is a courtyard
LAWN_POSTS, LAWN_EDGE_H = 3.2, 0.38   # m: the posts of a lawn's border stand this near one another at most; the border's height
BANKS = {}            # and of a river's lower quays
PARK_TREES = {}       # the street plan's symbols in gardens that were trees, not litter bins


def _each_line(g):
    """The lines of a shape, one by one (a cut can leave points and collections behind)."""
    return [q for q in getattr(g, "geoms", [g]) if q.geom_type in ("LineString", "LinearRing") and q.length > 0.3]


def _polys(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]


# ---------------------------------------------------------------- mesh building

class Mesh:
    def __init__(self):
        self.pos, self.nrm, self.col, self.uv0, self.uv1, self.idx = [], [], [], [], [], []
        self.n = 0

    def add(self, pos, nrm, col, uv0, uv1, tri):
        pos = np.asarray(pos, np.float64)
        k = len(pos)
        self.pos.append(pos)
        self.nrm.append(np.broadcast_to(np.asarray(nrm, np.float32), (k, 3)))
        self.col.append(np.broadcast_to(np.asarray(col, np.uint8), (k, 4)))
        self.uv0.append(np.asarray(uv0, np.float32).reshape(k, 2))
        self.uv1.append(np.broadcast_to(np.asarray(uv1, np.float32), (k, 2)))
        self.idx.append(np.asarray(tri, np.uint32).reshape(-1) + self.n)
        self.n += k

    def stamp(self, since, uv1):
        """Give everything added since block `since` (len(self.uv1) at the time) this TEXCOORD_1."""
        for k in range(since, len(self.uv1)):
            self.uv1[k] = np.broadcast_to(np.asarray(uv1, np.float32), self.uv1[k].shape)

    def arrays(self):
        c = np.concatenate
        return c(self.pos), c(self.nrm), c(self.col), c(self.uv0), c(self.uv1), c(self.idx)


def _triangulate(poly: Polygon):
    poly = orient(poly, 1.0)
    rings = [np.asarray(poly.exterior.coords)[:-1]] + [np.asarray(r.coords)[:-1] for r in poly.interiors]
    rings = [r for r in rings if len(r) >= 3]
    if not rings:
        return np.zeros((0, 2)), np.zeros(0, np.uint32)
    verts = np.concatenate(rings)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    tri = earcut.triangulate_float64(verts, ends)
    return verts, tri


def _runs(ring: np.ndarray):
    """For a closed ring (n vertices, edge i = v[i] -> v[i+1]), per-edge (offset along run, run length)."""
    n = len(ring)
    d = np.roll(ring, -1, axis=0) - ring
    L = np.hypot(d[:, 0], d[:, 1])
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0]))
    turn = np.abs((ang - np.roll(ang, 1) + 180) % 360 - 180)  # turn at the start vertex of edge i
    breaks = np.where(turn >= RUN_ANGLE)[0]
    off, tot, rid = np.zeros(n), np.zeros(n), np.zeros(n, int)
    if len(breaks) == 0:
        off[:] = np.concatenate([[0], np.cumsum(L)[:-1]]); tot[:] = L.sum()
        return L, off, tot, rid
    for a, b in zip(breaks, np.roll(breaks, -1)):
        ids = np.arange(a, b if b > a else b + n) % n
        off[ids] = np.concatenate([[0], np.cumsum(L[ids])[:-1]])
        tot[ids] = L[ids].sum()
        rid[ids] = a
    return L, off, tot, rid


def add_roof(m: Mesh, poly: Polygon, eave, z1, z2, shape, hsh):
    """A roof that rises with distance from the block outline: from the eave at the outline to z1 at
    roofs.D1 metres in, to z2 at roofs.D2 and beyond. `shape` = (block inset by D1, by D2, block outline).
    Where the footprint's own edge is a party wall, the roof ends in a gable closed down to the eave."""
    x0, y0, x1, y1 = poly.bounds
    r1 = shapely.clip_by_rect(shape[0], x0 - 1, y0 - 1, x1 + 1, y1 + 1)
    r2 = shapely.clip_by_rect(shape[1], x0 - 1, y0 - 1, x1 + 1, y1 + 1)
    ol = shapely.clip_by_rect(shape[2], x0 - 9, y0 - 9, x1 + 9, y1 + 9)
    edge = lambda g: shapely.union_all([q.boundary for q in _polys(g)]) if _polys(g) else LineString()
    r1b, r2b, pb = edge(r1), edge(r2), poly.boundary
    ol = ol if ol is not None and ol.geom_type in ("LineString", "MultiLineString") else shapely.union_all(
        [q for q in getattr(ol, "geoms", []) if q.geom_type in ("LineString", "MultiLineString")] or [LineString()])
    dist = lambda pts, g: np.full(len(pts), 99.0) if g.is_empty else shapely.distance(pts, g)

    def heights_of(v, band):
        if band == 2:
            return np.full(len(v), z2)
        pts = shapely.points(v)
        d = dist(pts, ol)
        if band == 0:
            z = eave + (z1 - eave) * np.clip(d / roofs.D1, 0, 1)
        else:
            z = z1 + (z2 - z1) * np.clip((d - roofs.D1) / (roofs.D2 - roofs.D1), 0, 1)
            z[dist(pts, r2b) < 0.02] = z2
        z[dist(pts, r1b) < 0.02] = z1
        return z

    col = (CLASS_ROOF + 8 * _era(hsh), hsh[0], hsh[1], 255)
    wall = (CLASS_WALL + 8 * _era(hsh), hsh[0], hsh[1], BLIND)
    for band, geom in enumerate((poly.difference(r1), poly.intersection(r1).difference(r2), poly.intersection(r2))):
        for p in _polys(geom):
            if p.area < 0.05:
                continue
            # short edges on the slopes, so that no triangle spans from one side of a roof to another
            p = orient(p.segmentize(3.0) if band < 2 else p, 1.0)
            verts, tri = _triangulate(p)
            if not len(tri):
                continue
            T = np.column_stack([verts, heights_of(verts, band)])[np.asarray(tri).reshape(-1, 3)]
            n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
            n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
            m.add(T.reshape(-1, 3), np.repeat(n, 3, axis=0), col, T[:, :, :2].reshape(-1, 2), (0, 0), np.arange(len(T) * 3))
            if band == 2:
                continue
            for ring in [p.exterior, *p.interiors]:  # gables: roof edges that run along a party wall
                v = np.asarray(ring.coords)[:-1]
                z = heights_of(v, band)
                on = dist(shapely.points(v), pb) < 0.01
                for i in range(len(v)):
                    j = (i + 1) % len(v)
                    if not (on[i] and on[j]) or (z[i] <= eave + 0.02 and z[j] <= eave + 0.02):
                        continue
                    mid = shapely.Point((v[i] + v[j]) / 2)
                    L = float(np.hypot(*(v[j] - v[i])))
                    if L < 1e-3 or mid.distance(pb) > 0.01 or (not ol.is_empty and mid.distance(ol) < 0.05):
                        continue
                    a, b = v[i], v[j]
                    m.add([(a[0], a[1], eave), (b[0], b[1], eave), (b[0], b[1], z[j]), (a[0], a[1], z[i])],
                          ((b[1] - a[1]) / L, -(b[0] - a[0]) / L, 0), wall, np.full((4, 2), 3.0), (6, 6), [0, 1, 2, 0, 2, 3])


BLIND = 100
DORMER_MIN = 1.5      # a lower roof slope at least this high takes dormers (a mansard)
ROOF_DETAIL = {"dormers": 0, "chimneys": 0}


def add_roof_detail(m: Mesh, poly, rings, prof, ol, hof, hsh):
    """Dormers and chimney stacks, by rule: nothing here is read from the building.
    A dormer stands in the steep lower slope over every second window bay of a street front, where that
    slope is at least DORMER_MIN high. A chimney stack stands on a party wall, at most two per building,
    at least 2.5 m back from the block's outline, with a row of pots."""
    eave, z1, z2 = prof
    roofc, wallc = (CLASS_ROOF + 8 * _era(hsh), hsh[0], hsh[1], 255), (CLASS_WALL + 8 * _era(hsh), hsh[0], hsh[1], BLIND)
    rise = z1 - eave
    stacks = 0
    for ri, (v, L, off, tot, rid, front, street) in enumerate(rings):
        for i in range(len(v)):
            a, b = v[i], v[(i + 1) % len(v)]
            if L[i] < 1e-3:
                continue
            t = (b - a) / L[i]
            inward = np.array([-t[1], t[0]])
            if street[i] and rise >= DORMER_MIN:
                nb, w = _bays(tot[i], hof(ri, rid[i]), hsh)
                ht = min(1.55, rise - 0.15)
                back = roofs.D1 * ht / rise + 0.12
                for j in range(nb):
                    u = BAY_MARGIN + (j + 0.5) * w - off[i]
                    if (j + hsh[1]) % 2 or not 0.75 < u < L[i] - 0.75:
                        continue
                    p = a + t * u
                    add_slab(m, _rect(p, t, inward, 1.05, back, (0, 0.16 + back / 2)), eave + 0.05, eave + ht, roofc)
                    q0, q1 = p + inward * 0.14 - t * 0.36, p + inward * 0.14 + t * 0.36
                    m.add([(q0[0], q0[1], eave + 0.32), (q1[0], q1[1], eave + 0.32), (q1[0], q1[1], eave + ht - 0.2), (q0[0], q0[1], eave + ht - 0.2)],
                          (-inward[0], -inward[1], 0), (CLASS_TREE, hsh[0], hsh[1], PALE), np.zeros((4, 2)), (0, 0), [0, 1, 2, 0, 2, 3])
                    ROOF_DETAIL["dormers"] += 1
            elif not front[i] and L[i] >= 4.0 and stacks < 2 and z2 - eave < 9:
                f = 0.25 + 0.5 * (((hsh[0] * 31 + hsh[1] * 17 + i * 53) % 97) / 96)
                c = a + t * (L[i] * f) + inward * 0.28
                pt = shapely.Point(c)
                d = 99.0 if ol is None or ol.is_empty else pt.distance(ol)
                if d < 2.5 or not poly.contains(pt):
                    continue
                top = (z2 if d >= roofs.D2 else z1 + (z2 - z1) * max(d - roofs.D1, 0) / (roofs.D2 - roofs.D1)) + 1.25
                add_slab(m, _rect(c, t, inward, 1.25, 0.46), eave, top, wallc)
                add_slab(m, _rect(c, t, inward, 0.95, 0.22), top, top + 0.32, (CLASS_TREE, hsh[0], hsh[1], RED))
                stacks += 1
                ROOF_DETAIL["chimneys"] += 1


def _lines(g):
    """The line parts of a geometry (clipping an outline can return a mixed collection or nothing)."""
    if g is None or g.is_empty:
        return LineString()
    if g.geom_type in ("LineString", "MultiLineString"):
        return g
    return shapely.union_all([q for q in getattr(g, "geoms", []) if q.geom_type in ("LineString", "MultiLineString")] or [LineString()])


# Real shops. The viewer lays a facade out in bays from the run length, the wall height and the building's
# hash; _bays repeats that rule so a shop can be given whole bays. A shop's bays carry its kind in COLOR_0
# alpha (184 + 6 * kind) and, added to the wall height in TEXCOORD_1.y, 128 * (first bay + 128 * bays).
# The last kind, gallery, uses 250. Leave 255 for plain walls.
# Corner marks: +1 or +2 says that the shop's left or right end (seen from the
# street) is a street corner of its building, which the viewer's table-drawn fronts (bakeries and galleries) put the door at.
# A place whose hours are known (hours.py) also carries its row there, so that the viewer can open and shut
# it by the clock: the low 11 bits as 512 * row added to the run's length in TEXCOORD_1.x (the length is
# under 512 m and kept to 1/16 m, so both stay exact in a float), the next 3 as 128 * 2048 * row in
# TEXCOORD_1.y. Row 0 is a place with no hours: open at all hours, as every place was before.
# What comes and goes with a place carries the row in TEXCOORD_1 as (row, mark): the tables of its terrace
# and its pavement display (TIMED_OUT: not drawn while it is shut), the letters of its name (TIMED_SIGN: not
# lit at night while it is shut).
SHOP_CODE = {k: 184 + 6 * i for i, k in enumerate(shops.KINDS)}
HAND_LOW = 5.5        # m: the lowest wall a front drawn by hand stands on (the rule's shops want 7)
HAND_CODE = 253       # the bays of a front drawn by hand (shopfronts.py): the viewer leaves their ground floor bare, the front drawing it
ROW_LOW, ROW_STEP, RUN_STEP = 2048, 512.0, 16.0
TIMED_OUT, TIMED_SIGN = 7.0, 8.0
TERRACE_REACH = 15.0  # a terrace belongs to the nearest café, bar or restaurant within this of its first table
FRONTS: list = []     # (row, x, y, nx, ny) of every front drawn for a place with hours
SHOP_REACH = 14.0     # a place further than this from any front of its building is not drawn
SHOP_SIDE = 2         # a shop takes at most this many bays either side of the one it stands in
COURT_PENALTY = 6.0   # a street front is preferred to a courtyard front this much nearer
BAY_MARGIN = 0.55
FURNITURE_ON_ROAD: dict = {}
POST_NUDGE, POST_INSET = 1.0, 0.3   # a pavement post up to this far onto the carriageway is stood this far behind the kerb
FOOT_LIMIT = 4.0      # a front is not moved further than this from the building's ground altitude (bad ground under a bridge or a wall)
FOOT = {"runs": 0, "moved_over_30cm": 0, "sloping": 0, "sloping_followed": 0}
STEEP: list = []      # (how far the ground leaves the level, a point 10 m in front, yaw to face the wall, followed, on a street)
FOOT_SLOPE = 0.3      # a run whose ground leaves its one level by more than this somewhere is a sloping front
FOOT_FOLLOW = 0.1     # from this much the ground floor follows the ground along the run
FOOT_STRETCH = 1.2    # the ground floor is stretched or squeezed by at most this much to reach the ground
GROUND_FLOOR = 3.7    # the viewer's ground-floor height for a front of 7 m or more (look.ts)


def _knots(U, Z, tol=0.05):
    """Indices of the points that keep the profile (U, Z) within tol: Douglas-Peucker."""
    keep, stack = {0, len(U) - 1}, [(0, len(U) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        d = np.abs(Z[a + 1:b] - np.interp(U[a + 1:b], [U[a], U[b]], [Z[a], Z[b]]))
        k = int(np.argmax(d))
        if d[k] > tol:
            keep.add(a + 1 + k); stack += [(a, a + 1 + k), (a + 1 + k, b)]
    return sorted(keep)
SHOP_PLACED = {"placed": 0, "by_hand": 0, "trade_osm": 0, "trade_bdcom": 0, "no_front": 0, "low_or_short": 0, "same_bay": 0, "at_a_door": 0, "arcade_houses": 0, "under_arcades": 0}
SHOP_AT: list = []     # (x, y, kind, name, why not): every place put to a building's fronts, "" where it got one (make/records.py)
SIGN_TWO = 0.235                  # a name smaller than this on one line is set on two, at most this high
SIGN_CAP, SIGN_MIN = 0.32, 0.17   # height of a capital on a fascia, and the least it may shrink to
SIGN_LIGHT, SIGN_DARK, SIGN_GILT = 212, 222, 217  # COLOR_0 alpha of lettering (class 6): pale, dark and gilt letters
SIGN_ALPHA = {False: SIGN_LIGHT, True: SIGN_DARK, 2: SIGN_GILT}
# Bakeries are drawn from the viewer's table of twenty fronts (look.ts: BK_A, BK_B, BK_C). Which one: a row of
# twelve for each period of building, 0 to 8, read at the shop's hash (the same table as look.ts: BK_PICK).
BAKERY_PICK = [
    [0, 1, 3, 5, 7, 9, 10, 12, 14, 15, 16, 19],
    [0, 0, 1, 1, 3, 3, 7, 7, 12, 16, 18, 18],
    [0, 0, 1, 3, 3, 5, 6, 7, 7, 12, 16, 18],
    [0, 2, 3, 4, 4, 5, 6, 6, 7, 15, 18, 18],
    [2, 2, 4, 4, 5, 6, 6, 7, 8, 9, 17, 18],
    [2, 4, 6, 8, 8, 8, 9, 9, 10, 13, 15, 19],
    [9, 10, 10, 11, 11, 12, 12, 13, 14, 15, 16, 19],
    [10, 11, 12, 13, 13, 14, 14, 15, 16, 17, 19, 19],
    [1, 5, 13, 14, 15, 15, 16, 16, 17, 17, 19, 19],
]
BAKERY_LETTERS = [2, False, True, False, True, True, 2, False, True, False, True, True, False, False, False, False, True, True, False, True]   # per design: pale, dark or gilt (2)
# Galleries follow the same rule (look.ts: GA_PICK), with a flush fascia and no blind.
GALLERY_PICK = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 14],
    [1, 2, 3, 4, 6, 7, 8, 0, 10, 11, 13, 14],
    [1, 0, 2, 3, 4, 6, 7, 8, 9, 10, 12, 15],
    [0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 13, 14],
    [1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 13, 15],
    [0, 2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14],
    [0, 2, 3, 4, 5, 9, 10, 11, 12, 13, 14, 15],
    [0, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14, 15],
    [0, 1, 3, 4, 5, 8, 9, 10, 11, 12, 14, 15],
]
GALLERY_LETTERS = [True, 2, False, True, False, False, 2, 2, 2, True, False, True, True, False, True, False]
TRADE_WORD = {**trades.WORD, "bakery": "BOULANGERIE", "gallery": "GALERIE"}   # lettered on the fascia of a place OpenStreetMap has no name for
SIGNS = {"lettered": 0, "no_name": 0, "no_room": 0, "shortened": 0, "two_lines": 0}
SIGN_LINKS = {"DE", "DU", "DES", "D'", "LA", "LE", "LES", "L'", "ET", "&", "A", "AU", "AUX", "EN", "-", "+", "/", "THE", "OF", "AND"}
PALE_PAINT = {3}
SIGN_MARK = 0.27                  # share of a one-bay fascia kept for the disc or the cross                  # of the viewer's six shop paints, the ochre one takes dark letters


def _sign(kind, first, n, hsh):
    """(first bay, bays, dark letters?) for a shop's name, or None. Repeats the viewer's choice of front.
    Dark letters is True, False or 2 for gilt (SIGN_ALPHA).
    The first bay can be fractional: a one-bay front with a disc or a cross has the mark at its left end."""
    sh = (hsh[0] * 3 + first * 7 + hsh[1]) % 60
    pick = sh // 4
    k = pick % 6
    jp = kind == "japanese" or (kind in ("restaurant", "shop") and sh % 4 < 1)
    if kind == "vacant":
        return None
    if kind == "bakery":                          # every bakery front keeps its whole fascia for the name
        return first, n, BAKERY_LETTERS[BAKERY_PICK[min(_era(hsh), 8)][sh % 12]]
    if kind == "gallery":
        return first, n, GALLERY_LETTERS[GALLERY_PICK[min(_era(hsh), 8)][sh % 12]]
    if jp:
        dark = pick % 3 == 1                      # pale cypress
    elif kind == "food_shop":
        dark = k < 3
    elif kind == "pharmacy":
        dark = True
    elif kind == "fast_food":
        dark = k in (2, 3)                        # the yellow fascia
    elif kind in ("service", "bar"):
        dark = False
    else:
        dark = k in PALE_PAINT
    if jp or kind == "pharmacy":                  # the disc or the cross has the fascia over the entrance
        return (first + 1, n - 1, dark) if n >= 2 else (first + SIGN_MARK, 1 - SIGN_MARK, dark)
    return first, n, dark



# The period a building is of (eras.py) rides in the class byte: the cells store class * 40 + period, which the
# viewer still reads as the class. A building's hash is passed about as (byte, byte, period); the period sets
# the width of a window bay here and in the viewer (look.ts: bayWidth), and how the front is drawn there.
BAY_WIDTH = [(2.30, 0.22), (1.90, 0.12), (2.45, 0.12), (2.35, 0.14), (2.50, 0.16), (3.00, 0.24), (3.40, 0.34), (3.00, 0.28), (3.20, 0.36)]
_era = lambda hsh: hsh[2] if len(hsh) > 2 else 0

# Floors. IGN gives most buildings a number of levels (`nombre_d_etages`: the ground floor counts, and so do the
# floors in the roof). Less the ground floor and the levels the roof profile makes room for, that is the number of
# upper floors on the wall, and it is kept where it gives floors of a believable height against the measured
# wall. It rides in the high half of the building's second hash byte (0 = not known: the viewer divides the wall
# by the rule of the period), and only for a building that has a period, so older cells read as before.
GROUND_FLOOR, CORNICE, STOREY = 3.7, 0.25, (2.45, 3.75)
STOREYS = {"from_the_register": 0, "by_rule": 0}
READ_FRONTS = {"read": 0, "brick_by_share": 0}     # buildings whose variant the fronts step chose from photographs


def _storeys(levels, wall, rise) -> int:
    """Upper floors on a wall `wall` metres high under a roof rising `rise` metres, from IGN's count of levels; 0 = unknown."""
    if levels is None or levels != levels or levels < 2 or wall < 7.0:
        return 0
    attic = 0 if rise < 2.0 else 1 if rise < 5.2 else 2
    for a in (attic, attic - 1, attic + 1):                # the roof profile can be a level out either way
        n = int(levels) - 1 - a
        if 0 <= a <= 2 and 1 <= n <= 15 and STOREY[0] <= (wall - GROUND_FLOOR - CORNICE) / n <= STOREY[1]:
            return n
    return 0


def _bays(U, H, hsh, low=7.0):
    w0, dw = BAY_WIDTH[_era(hsh)]
    w = w0 + (hsh[0] % 4) * dw
    nb = int(np.floor((U - 2 * BAY_MARGIN) / w))
    if nb < 1 or H < low:  # under 7 m the viewer draws a low ground floor that cannot take a shopfront by rule
        return 0, 0.0
    return nb, (U - 2 * BAY_MARGIN) / nb


def _street_corner(ring, r):
    """(start, end): does run r of a ring begin, and end, where another street front of the building meets it?"""
    v, L, off, tot, rid, front, street = ring[:7]
    ids = [i for i in range(len(v)) if rid[i] == r and L[i] > 1e-3]
    if not ids:
        return False, False
    a, b = min(ids, key=lambda i: off[i]), max(ids, key=lambda i: off[i])
    p, q = (a - 1) % len(v), (b + 1) % len(v)
    return bool(street[a] and street[p] and rid[p] != r), bool(street[b] and street[q] and rid[q] != r)


def _shop_bays(rings, pois, hq, hsh, doors=(), hand=None):
    """{(ring, run): per-bay (alpha, segment code) or None} for the places of one building. `doors`: the doors drawn
    by hand that stand in its walls, (x, y, half width): no shop takes a bay that one of them, with its frame, stands in.
    `hand`: {(x, y) of a place: its entry in config/shopfronts.yaml}: such a place takes the bays its entry asks for,
    and its front, sign and blind are not the rule's but its own (shopfronts.draw), listed in the fifth list returned."""
    found, shut = {}, {}
    for dx, dy, half in doors:
        for ri, (v, L, off, tot, rid, front, street) in enumerate(rings):
            for i in np.where(front)[0]:
                a, b = v[i], v[(i + 1) % len(v)]
                t = ((dx - a[0]) * (b[0] - a[0]) + (dy - a[1]) * (b[1] - a[1])) / L[i] ** 2
                if -0.02 <= t <= 1.02 and np.hypot(a[0] + t * (b[0] - a[0]) - dx, a[1] + t * (b[1] - a[1]) - dy) < 0.5:
                    u = off[i] + t * L[i]
                    shut.setdefault((ri, int(rid[i])), []).append((u - half - door_list.ROOM, u + half + door_list.ROOM))
    free = lambda key, k, w: not any(lo < BAY_MARGIN + (k + 1) * w - 0.2 and hi > BAY_MARGIN + k * w + 0.2 for lo, hi in shut.get(key, ()))
    hand = hand or {}
    # a front drawn by hand chooses its bays before the rule's shops: they make room for it, not it for them
    for x, y, kind, name, row, trade, source in sorted(pois, key=lambda p: (p[0], p[1]) not in hand):
        ent = hand.get((x, y))
        cand = []
        for ri, (v, L, off, tot, rid, front, street) in enumerate(rings):
            for i in np.where(front)[0]:
                a, b = v[i], v[(i + 1) % len(v)]
                t = float(np.clip(((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / L[i] ** 2, 0, 1))
                d = float(np.hypot(a[0] + t * (b[0] - a[0]) - x, a[1] + t * (b[1] - a[1]) - y))
                if d < SHOP_REACH:
                    cand.append((d + (0 if street[i] else COURT_PENALTY), ri, i, off[i] + t * L[i]))
        if not cand:
            SHOP_PLACED["no_front"] += 1
            SHOP_AT.append((x, y, kind, name, "no front of its building within reach"))
            if ent:
                shopfronts.MISS.append((str(ent["id"]), "no front of its building within reach"))
            continue
        # the rule's shop takes the nearest front; a front drawn by hand the nearest that has room for it (a cut corner
        # one bay short, the bay the house's door has, a bay another listed front holds: it tries the next)
        cand.sort()
        if ent:                                           # of walls about as near, the one long enough for all its bays
            want_ = max(int(ent.get("bays", 2)), 1)
            cand.sort(key=lambda c: c[0] + (0.0 if _bays(rings[c[1]][3][c[2]], hq(c[1], rings[c[1]][4][c[2]]), hsh, HAND_LOW)[0] >= min(want_, 3) else 4.0))
        why = ""
        for _, ri, i, u in (cand if ent else cand[:1]):
            # a front drawn by hand draws its own case: a low house of two storeys (3.0 m ground floor) can take one
            nb, w = _bays(rings[ri][3][i], hq(ri, rings[ri][4][i]), hsh, HAND_LOW if ent else 7.0)
            if nb == 0:
                why = why or "its wall is too low or too short for one bay"
                continue
            bay = int(np.clip(np.floor((u - BAY_MARGIN) / w), 0, min(nb - 1, 127)))
            door = hsh[1] % nb  # the bay the viewer gives to the building's own door; a shop stays on one side of it
            if bay == door and not (ent and ent.get("over_door") and nb == 1):   # a front by hand over the door may take a wall of one bay
                bay = door + 1 if door + 1 < nb and (door == 0 or u > BAY_MARGIN + (door + 0.5) * w) else door - 1
            if bay < 0 or bay > 127:
                why = why or "its wall is too low or too short for one bay"
                continue
            if not free((ri, int(rings[ri][4][i])), bay, w):   # a door drawn by hand stands there: the nearest bay clear of it
                clear = [k for k in range(min(nb, 128)) if k != door and free((ri, int(rings[ri][4][i])), k, w)]
                if not clear:
                    why = why or "a door drawn by hand takes every bay"
                    continue
                bay = min(clear, key=lambda k: (abs(k - bay), k))
            slot = found.setdefault((ri, int(rings[ri][4][i])), {})
            if bay in slot:
                why = why or "another place holds its bay"
                continue
            slot[bay] = (kind, name, row, trade, source, ent)
            why = ""
            break
        SHOP_AT.append((x, y, kind, name, why))
        if why:
            SHOP_PLACED["at_a_door" if "door drawn" in why else "same_bay" if "another" in why else "low_or_short"] += 1
            if ent:
                shopfronts.MISS.append((str(ent["id"]), why))
    out, signs, fronts, blinds, own = {}, [], [], [], []
    for key, slot in found.items():
        ri, r = key
        i = int(np.where(rings[ri][4] == r)[0][0])
        nb, w = _bays(rings[ri][3][i], hq(ri, r), hsh, HAND_LOW if any(sl[5] for sl in slot.values()) else 7.0)
        arr, bays, door = [None] * nb, sorted(slot), hsh[1] % nb
        at_start, at_end = _street_corner(rings[ri], r)
        for j, bay in enumerate(bays):
            ent = slot[bay][5]
            side = SHOP_SIDE if w < 3.0 else 1         # on a front of wide bays a shop takes fewer of them
            if ent:                                    # a front drawn by hand: as many bays as its entry asks, round the one it stands in
                side = max(int(ent.get("bays", 2)), 1)
            lo = max(bay - side, 0 if j == 0 else (bays[j - 1] + bay) // 2 + 1)
            hi = min(bay + side, nb - 1 if j == len(bays) - 1 else (bay + bays[j + 1]) // 2)
            if not (ent and ent.get("over_door")):     # a front drawn by hand may say that it stands where the rule put the house's door
                lo, hi = (max(lo, door + 1), hi) if bay > door else (lo, min(hi, door - 1))
            lo = next((k + 1 for k in range(bay - 1, lo - 1, -1) if not free(key, k, w)), lo)   # and stops short of a door drawn by hand
            hi = next((k - 1 for k in range(bay + 1, hi + 1) if not free(key, k, w)), hi)
            if ent:                                    # of the room there is, the bays nearest its own, as evenly either side as it allows
                want = min(max(int(ent.get("bays", 2)), 1), hi - lo + 1)
                a_ = int(np.clip(bay - (want - 1) // 2, lo, hi - want + 1))
                lo, hi = a_, a_ + want - 1
            n = min(hi - lo + 1, 15)
            for k in range(lo, lo + n):
                arr[k] = ((HAND_CODE, lo + 128 * n, 0) if ent else
                          (SHOP_CODE[slot[bay][0]] + (1 if at_start and lo == 0 else 2 if at_end and lo + n == nb else 0), lo + 128 * n, slot[bay][2]))
            SHOP_PLACED["placed"] += 1
            if slot[bay][2] and not (ent and ent.get("with")):   # a place's second front does not move where its hours are shown
                fronts.append((slot[bay][2], ri, r, BAY_MARGIN + (lo + n / 2) * w))
            if ent:
                own.append((ri, r, BAY_MARGIN + lo * w, BAY_MARGIN + (lo + n) * w, ent, slot[bay][2], slot[bay][1] or "",
                            (bool(at_start and lo == 0), bool(at_end and lo + n == nb))))
                SHOP_PLACED["by_hand"] += 1
                continue
            kind_, sh = slot[bay][0], (hsh[0] * 3 + lo * 7 + hsh[1]) % 60
            jp = kind_ == "japanese" or (kind_ in ("restaurant", "shop") and sh % 4 < 1)      # as _sign has it: those fronts hang a noren
            if not jp and kind_ in BLIND_SHARE and (hsh[0] * 7 + hsh[1] * 13 + lo * 29) % 100 < BLIND_SHARE[kind_] * 100:
                blinds.append((ri, r, BAY_MARGIN + lo * w, BAY_MARGIN + (lo + n) * w, kind_, slot[bay][2], (hsh[0] * 5 + hsh[1] * 3 + lo * 11) % 251,
                               -1 if at_start and lo == 0 else 1 if at_end and lo + n == nb else 0, lettering.clean(slot[bay][1] or "")))
            trade, source = slot[bay][3:5]
            if trade:
                SHOP_PLACED["trade_" + source] += 1
            # All three paints of each trade take pale lettering across the full width.
            s = (lo, n, False) if trade else _sign(kind_, lo, n, hsh)
            text = lettering.clean(slot[bay][1] or "") or TRADE_WORD.get(trade or kind_, "")
            if len(text.replace(" ", "")) < 2:
                SIGNS["no_name"] += 1
            elif s is None or s[1] <= 0:
                SIGNS["no_room"] += 1
            else:
                signs.append((ri, r, BAY_MARGIN + s[0] * w, BAY_MARGIN + (s[0] + s[1]) * w, text, s[2], slot[bay][2]))
        out[key] = (arr, w)
    return out, signs, fronts, blinds, own


# Fronts under an arcade. The houses round a square with arcades are hand models, and a hand model has no fronts of its own:
# the shops, galleries and restaurants under its vaults were drawn nowhere. The wall at the back of each gallery of a hand
# model (`galleries` in its file) is drawn as a ground floor of the oldest period, a front to each house (`house` arches
# wide, or the whole gallery), and the places that stand behind it take their bays there as on any front. Only the ground
# floor is made, up to the vault (`clear`): the viewer lays it out as the foot of a wall of ARCADE_WALL metres.
ARCADE_WALL = 7.5      # under 7 m the viewer draws a low ground floor that takes no shop
ARCADE_BEHIND = 9.0    # a place this far behind that wall is still a place of the house
ARCADE_OUT = 0.05      # the front stands this far before the model's own wall
ARCADE_ERA = 1


def arcade_runs(galleries) -> list[dict]:
    """One stretch of wall per house of each gallery: {a, b (the wall, the arches on its right), depth, ground, clear, hsh}."""
    from . import fronts
    out = []
    for gal in galleries:
        if not gal.get("fronts", True):
            continue
        p0, p1 = (np.array(q, float) for q in gal["line"])
        length = float(np.hypot(*(p1 - p0)))
        n_arch, per = int(gal.get("arches") or 0), int(gal.get("house") or 0)
        if length < 6.0:
            continue
        t = (p1 - p0) / length
        inn = np.array([-t[1], t[0]])
        houses = max(1, int(round(n_arch / per))) if n_arch and per else 1
        back = p0 + inn * (gal["depth"] - ARCADE_OUT)
        wash = 3                                                           # the warm plaster of the period's four washes: nearest the stone of the piers
        for k in range(houses):
            a, b = back + t * (length * k / houses), back + t * (length * (k + 1) / houses)
            h = zlib.crc32(f"arcade:{gal.get('of', '')}:{a[0]:.1f}:{a[1]:.1f}".encode())
            arch = length / n_arch if n_arch else 3.9
            first = fronts.first_byte(h & 255, ARCADE_ERA, {"bay": fronts._bay_index(ARCADE_ERA, length / houses, arch / 2), "k": wash, "brick": False})
            out.append({"a": a, "b": b, "depth": float(gal["depth"]), "ground": float(gal["ground"]), "clear": float(gal.get("clear", 4.2)),
                        "hsh": (first, (h >> 8) & 15, ARCADE_ERA)})
    return out


def arcade_places(runs, places) -> dict:
    """{run index: [(x, y, kind, name, row)]}: each place (x, y, kind, name, row) that stands under or behind a gallery, set
    just before the wall of the nearest."""
    out = {}
    for x, y, kind, name, row in places:
        best = None
        for k, r in enumerate(runs):
            L = float(np.hypot(*(r["b"] - r["a"])))
            t = (r["b"] - r["a"]) / L
            s, d = float((np.array([x, y]) - r["a"]) @ t), float((np.array([x, y]) - r["a"]) @ np.array([-t[1], t[0]]))     # d: behind the wall
            if -0.5 <= s <= L + 0.5 and -(r["depth"] + 1.5) <= d <= ARCADE_BEHIND and (best is None or abs(d) < best[0]):
                best = (abs(d), k, r["a"] + t * float(np.clip(s, 0.3, L - 0.3)) + np.array([t[1], -t[0]]) * 0.3)
        if best:
            out.setdefault(best[1], []).append((float(best[2][0]), float(best[2][1]), kind, name, row))
    return out


def add_arcade(m: Mesh, run, pois, z0=0.0):
    a, b, hsh = run["a"], run["b"], run["hsh"]
    g, L = run["ground"] - z0, float(np.hypot(*(run["b"] - run["a"])))
    tot = float(np.floor(L * RUN_STEP) / RUN_STEP)
    ring = (np.array([a, b]), np.array([L, L]), np.zeros(2), np.array([tot, tot]), np.zeros(2, int), np.array([True, False]), np.array([True, False]))
    coded, signs, fronts_, _, _ = _shop_bays([ring], pois, lambda ri, r: ARCADE_WALL, hsh) if pois else ({}, [], [], [], [])
    d = (b - a) / L
    n = (float(d[1]), float(-d[0]))
    for row, ri, r, uc in fronts_:
        at = a + d * uc
        FRONTS.append((row, float(at[0]), float(at[1]), n[0], n[1]))
    arr, w = coded.get((0, 0), (None, 0.0))
    cuts = [0.0, L]
    if arr:
        cuts += [c for c in (BAY_MARGIN + k * w for k in range(1, len(arr)) if arr[k - 1] != arr[k]) if 0.01 < c < L - 0.01]
        cuts.sort()
    for s0, s1 in zip(cuts[:-1], cuts[1:]):
        alpha, seg, row = 255, 0, 0
        if arr:
            code = arr[int(np.clip(np.floor(((s0 + s1) / 2 - BAY_MARGIN) / w), 0, len(arr) - 1))]
            alpha, seg, row = code if code else (alpha, seg, 0)
        p0, p1 = a + d * s0, a + d * s1
        pos = [(p0[0], p0[1], g), (p1[0], p1[1], g), (p1[0], p1[1], g + run["clear"]), (p0[0], p0[1], g + run["clear"])]
        m.add(pos, (n[0], n[1], 0), (CLASS_WALL + 8 * ARCADE_ERA, hsh[0], hsh[1], alpha), [(s0, 0.0), (s1, 0.0), (s1, run["clear"]), (s0, run["clear"])],
              (tot + ROW_STEP * (row % ROW_LOW), ARCADE_WALL + 128.0 * (seg + 2048 * (row // ROW_LOW))), [0, 1, 2, 0, 2, 3])
    for ri, r, u0, u1, text, dark, row in signs:
        add_sign(m, (*ring, 0), u0, u1, text, dark, g + GROUND_FLOOR - 0.47 - SIGN_CAP / 2, hsh, row)
    SHOP_PLACED["arcade_houses"] += 1
    SHOP_PLACED["under_arcades"] += sum(len({c[1] for c in arr if c}) for arr, _ in coded.values())


def add_sign(m: Mesh, ring, u0, u1, text, dark, z, hsh, row=0):
    """One quad per letter, 3 cm proud of the fascia, centred in [u0, u1] along a facade run."""
    v, L, off, tot, rid, front, street = ring[:7]
    run = ring[7]
    um = (u0 + u1) / 2
    ids = [i for i in range(len(v)) if rid[i] == run and L[i] > 1e-3 and front[i] and off[i] <= um <= off[i] + L[i]]
    if not ids:
        SIGNS["no_room"] += 1
        return
    i = ids[0]
    u0, u1 = max(u0, off[i]), min(u1, off[i] + L[i])  # keep to the straight piece of wall the middle is on
    room = u1 - u0 - (0.5 if u1 - u0 > 2.4 else 0.3)
    words = text.split()
    fit = lambda t: min(SIGN_CAP, room / lettering.width(t)) if room > 0 else 0
    cap, lines = fit(text), [text]
    if cap < SIGN_TWO and len(words) > 1:              # small on one line: set it on two, split where the lines are most even
        k = min(range(1, len(words)), key=lambda k: max(lettering.width(" ".join(words[:k])), lettering.width(" ".join(words[k:]))))
        two = [" ".join(words[:k]), " ".join(words[k:])]
        cap2 = min(SIGN_TWO, min(fit(t) for t in two))
        if cap2 >= SIGN_MIN and cap2 > cap * 1.15:
            cap, lines = cap2, two
            SIGNS["two_lines"] += 1
    while cap < SIGN_MIN and len(words) > 1:           # still too long: drop words from the end, and any link word left dangling
        words = words[:-1]
        while len(words) > 1 and words[-1] in SIGN_LINKS:
            words = words[:-1]
        cap, lines = fit(" ".join(words)), [" ".join(words)]
    if cap < SIGN_MIN:
        SIGNS["no_room"] += 1
        return
    if len(lines) == 1 and len(words) < len(text.split()):
        SIGNS["shortened"] += 1
    a, b = v[i], v[(i + 1) % len(v)]
    d = (b - a) / L[i]
    nrm = (d[1], -d[0], 0.0)
    col = (CLASS_TREE, hsh[0], hsh[1], SIGN_ALPHA[dark])
    g, c, org = lettering.GRID, lettering.CELL, lettering.ORIGIN
    mid = z + SIGN_CAP / 2                              # the middle of the fascia
    foots = [mid - cap / 2] if len(lines) == 1 else [mid + 0.045, mid - 0.045 - cap]
    for text, z in zip(lines, foots):
        o = a + d * ((u0 + u1) / 2 - off[i] - lettering.width(text) * cap / 2) + np.array(nrm[:2]) * 0.03
        for gi, x in lettering.layout(text):
            x0, x1, z0, z1 = (x - org) * cap, (x - org + c) * cap, z - org * cap, z + (c - org) * cap
            p0, p1 = o + d * x0, o + d * x1
            cx, cy = gi % g, gi // g
            m.add([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], nrm, col,
                  [(cx / g, cy / g), ((cx + 1) / g, cy / g), ((cx + 1) / g, (cy + 1) / g), (cx / g, (cy + 1) / g)], (row, TIMED_SIGN) if row else (0, 0), [0, 1, 2, 0, 2, 3])
    SIGNS["lettered"] += 1


# ---- Blinds: the canvas awning (store banne) of a Paris café, rolled out over the pavement while the place is
# open and rolled up when it shuts. Nothing of them is surveyed: which places have one, how deep it is and what
# colour is by lot, and a café at a street corner carries its blind round the corner.
BLUE = 94                                                   # COLOR_0 alpha (class 6): enamel blue, a street plaque's and a navy blind's
BLIND_SHARE = {"cafe": 0.9, "bar": 0.65, "restaurant": 0.75, "bakery": 0.5, "food_shop": 0.6, "fast_food": 0.35}
BLIND_DEEP = {"cafe": 2.4, "bar": 2.1, "restaurant": 2.4}   # m out from the wall, over where the tables stand; a shop's is short
BLIND_SHORT = 1.25
BLIND_CLOTH = [(103, 120, 0), (160, 120, 0), (28, 120, 0), (103, 120, 0), (BLUE, 120, 0), (160, 160, 0), (103, 103, 0),
               (160, 120, 1), (103, 120, 1), (BLUE, 120, 1), (BLUE, BLUE, 0), (160, 120, 0), (120, 120, 0)]     # canvas, valance, striped?
BLIND_TOP, BLIND_FALL, BLIND_VALANCE, BLIND_WRAP = 3.06, 0.27, 0.31, 5.5   # the roller's height, the fall a metre out, the valance, how far round a corner
BLIND_CAP, BLIND_CAP_MIN = 0.17, 0.095                      # the name on the valance: a capital's height, and the least it may shrink to
BLINDS = {"out": 0, "round_a_corner": 0, "no_room": 0, "named": 0}
ROADWAY = None                                              # the carriageway (run sets it): a blind stops short of it
BLIND_AT: list = []                                         # where each stands and which way it faces: for the checks and the pictures
PLAQUE_AT: list = []


_x2 = lambda a, b: float(a[0] * b[1] - a[1] * b[0])     # the cross product of two vectors of the plan


def _room(p, n, want):
    """How far a blind may reach out from p along n: short of the carriageway."""
    if ROADWAY is None or ROADWAY.is_empty:
        return want
    return min(want, float(ROADWAY.distance(Point(p[0] + n[0] * 0.1, p[1] + n[1] * 0.1))) - 0.35)


def add_blind(m: Mesh, ring, u0, u1, z, kind, row, lot, hsh, corner=0, text=""):
    """A blind over [u0, u1] of a facade run: the roller in its box on the wall (always there), and the canvas with
    its valance, front bar and arms (out while the place is open). `corner`: -1 or 1 when the place is at the
    start or the end of a run that meets another street front there; a café's blind then goes on round it.
    `text`: the place's name, lettered on the valance of each piece long enough for it."""
    from .streetlife import _plate
    v, L, off, tot, rid, front, street = ring[:7]
    run, nv = ring[7], len(v)
    um = (u0 + u1) / 2
    ids = [i for i in range(nv) if rid[i] == run and L[i] > 1e-3 and front[i] and street[i] and off[i] <= um <= off[i] + L[i]]
    if not ids:
        return
    i = ids[0]
    lo, hi = max(u0, off[i]), min(u1, off[i] + L[i])
    if corner < 0 and lo - off[i] < BAY_MARGIN + 0.1:                   # at a corner the blind runs to the end of the wall
        lo = off[i]
    if corner > 0 and off[i] + L[i] - hi < BAY_MARGIN + 0.1:
        hi = off[i] + L[i]
    at_a, at_b = lo - off[i] < 0.05, off[i] + L[i] - hi < 0.05          # does it reach the ends of this straight piece of wall?
    edge = lambda k: (v[k], v[(k + 1) % nv], (v[(k + 1) % nv] - v[k]) / L[k], np.array([(v[(k + 1) % nv] - v[k])[1], -(v[(k + 1) % nv] - v[k])[0]]) / L[k])
    a, b, d, n = edge(i)
    pieces = [(a + d * (lo - off[i]), a + d * (hi - off[i]), d, n)]       # (from, to, along, outward), in the ring's order
    if kind in BLIND_DEEP and corner:
        # round the corner: the street fronts that follow, up to BLIND_WRAP metres of them
        k, left, step = i, BLIND_WRAP, (1 if corner > 0 else -1)
        if (corner > 0 and at_b) or (corner < 0 and at_a):
            while left > 1.0:
                k = (k + step) % nv
                if k == i or L[k] < 1e-3 or not (front[k] and street[k]):
                    break
                a2, b2, d2, n2 = edge(k)
                if float(pieces[-1 if step > 0 else 0][3] @ n2) < -0.2 or _x2(pieces[-1 if step > 0 else 0][2], d2) < -0.05:
                    break                                  # a re-entrant corner, or a wall that turns back
                take = min(L[k], left)
                piece = (a2, a2 + d2 * take, d2, n2) if step > 0 else (b2 - d2 * take, b2, d2, n2)
                pieces = pieces + [piece] if step > 0 else [piece] + pieces
                left -= take
                if take < L[k] - 1e-6:
                    break
    # trim the two free ends a little, and find the room
    f0, t0, d0, n0 = pieces[0]
    f1, t1, d1, n1 = pieces[-1]
    pieces[0] = (f0 + d0 * 0.2, t0, d0, n0) if len(pieces) > 1 else (f0 + d0 * 0.2, t0 - d0 * 0.2, d0, n0)
    if len(pieces) > 1:
        pieces[-1] = (f1, t1 - d1 * 0.2, d1, n1)
    if sum(float(np.hypot(*(t - f))) for f, t, _, _ in pieces) < 1.8:
        BLINDS["no_room"] += 1
        return
    want = (BLIND_DEEP[kind] if kind in BLIND_DEEP else BLIND_SHORT) + (lot % 5) * 0.1 - 0.2
    for f, t, _, n_ in pieces:
        for q in (f, (f + t) / 2, t):
            want = _room(q, n_, want)
    if want < 0.8:
        BLINDS["no_room"] += 1
        return
    cloth, val, striped = BLIND_CLOTH[lot % len(BLIND_CLOTH)]
    col = lambda mat: (CLASS_TREE, hsh[0], hsh[1], mat)
    zt, zo = z + BLIND_TOP, z + BLIND_TOP - BLIND_FALL * want
    for f, t, d_, n_ in pieces:                              # the box the canvas rolls into
        add_slab(m, Polygon([f, t, t + n_ * 0.15, f + n_ * 0.15]), zt - 0.02, zt + 0.13, col(120 if cloth != 120 else 40), bottom=True)
    since = len(m.uv1)
    Z2 = np.zeros((4, 2))

    def sheet(pos, up, mat):
        """A piece of canvas seen from both sides: `pos` runs along the wall, then back along the outer edge."""
        k = len(pos)
        fan = np.column_stack([np.zeros(k - 2, int), np.arange(1, k - 1), np.arange(2, k)])
        m.add(pos, -up, col(mat), np.zeros((k, 2)), (0, 0), fan.ravel())
        m.add(pos, up, col(mat), np.zeros((k, 2)), (0, 0), fan[:, ::-1].ravel())

    def name(f, t, d_, n_):
        """The place's name on the valance, in the middle of one piece; words are dropped from the end until it fits."""
        ln, words = float(np.hypot(*(t - f))), text.split()
        fit = lambda w: min(BLIND_CAP, (ln - 0.5) / max(lettering.width(" ".join(w)), 1e-6))
        while len(words) > 1 and fit(words) < BLIND_CAP_MIN:
            words = words[:-1]
            while len(words) > 1 and words[-1] in SIGN_LINKS:
                words = words[:-1]
        line = " ".join(words)
        cap = fit(words)
        if len(line.replace(" ", "")) < 2 or ln < 1.6 or cap < BLIND_CAP_MIN:
            return False
        g, c, org = lettering.GRID, lettering.CELL, lettering.ORIGIN
        lcol = (CLASS_TREE, hsh[0], hsh[1], SIGN_ALPHA[val in (120, 111)])
        o = (f + t) / 2 - d_ * (lettering.width(line) * cap / 2) + n_ * (want + 0.015)
        zl = zo - BLIND_VALANCE / 2 - cap / 2
        for gi, x in lettering.layout(line):
            x0, x1, z0, z1 = (x - org) * cap, (x - org + c) * cap, zl - org * cap, zl + (c - org) * cap
            p0, p1 = o + d_ * x0, o + d_ * x1
            cx, cy = gi % g, gi // g
            m.add([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], (n_[0], n_[1], 0.0), lcol,
                  [(cx / g, cy / g), ((cx + 1) / g, cy / g), ((cx + 1) / g, (cy + 1) / g), (cx / g, (cy + 1) / g)], (0, 0), [0, 1, 2, 0, 2, 3])
        return True

    stripe, named = 0, False
    for j, (f, t, d_, n_) in enumerate(pieces):
        ln = float(np.hypot(*(t - f)))
        up = np.array([n_[0] * BLIND_FALL, n_[1] * BLIND_FALL, 1.0]); up /= np.linalg.norm(up)
        k = max(1, int(round(ln / 0.42))) if striped else 1
        for q in range(k):
            q0, q1 = f + (t - f) * q / k, f + (t - f) * (q + 1) / k
            mat = cloth if stripe % 2 == 0 else val
            stripe += 1
            sheet([(*(q0 + n_ * 0.13), zt), (*(q1 + n_ * 0.13), zt), (*(q1 + n_ * want), zo), (*(q0 + n_ * want), zo)], up, mat)
        sheet([(*(f + n_ * want), zo - BLIND_VALANCE), (*(t + n_ * want), zo - BLIND_VALANCE), (*(t + n_ * want), zo), (*(f + n_ * want), zo)], np.array([-n_[0], -n_[1], 0.0]), val)
        if text:
            named = name(f, t, d_, n_) or named
        add_slab(m, Polygon([f + n_ * (want - 0.03), t + n_ * (want - 0.03), t + n_ * (want + 0.02), f + n_ * (want + 0.02)]), zo - 0.05, zo, col(40), bottom=True)
        for s_ in ([0.35, ln - 0.35] if ln > 1.6 else [ln / 2]):                 # the arms under the canvas
            _plate(m, f + d_ * s_, n_, [(0.13, BLIND_TOP - 0.1), (want, BLIND_TOP - BLIND_FALL * want - 0.03), (want, BLIND_TOP - BLIND_FALL * want - 0.08), (0.13, BLIND_TOP - 0.16)], -0.02, 0.02, z, col(40))
        if j + 1 < len(pieces):                              # the hip over the corner, and its valance
            c_, n2 = t, pieces[j + 1][3]
            o1, o2 = c_ + n_ * want, c_ + n2 * want
            mid = n_ + n2
            mid = c_ + mid / max(np.linalg.norm(mid), 1e-6) * want * 1.02
            hip = np.array([*(mid - c_), zo - zt]); side = np.array([*(o2 - o1), 0.0])
            up = np.cross(side, hip); up = up / max(np.linalg.norm(up), 1e-9) * (1 if np.cross(side, hip)[2] > 0 else -1)
            sheet([(*(c_ + (n_ + n2) * 0.07), zt), (*o1, zo), (*mid, zo), (*o2, zo)], up, cloth)
            for e0, e1 in ((o1, mid), (mid, o2)):
                dd = e1 - e0
                nn = np.array([dd[1], -dd[0], 0.0]) / max(np.hypot(*dd), 1e-6)
                sheet([(*e0, zo - BLIND_VALANCE), (*e1, zo - BLIND_VALANCE), (*e1, zo), (*e0, zo)], -nn, val)
    if row:
        m.stamp(since, (row, TIMED_OUT))
    BLINDS["out"] += 1
    BLINDS["named"] += named
    BLINDS["round_a_corner"] += len(pieces) > 1
    f, t, _, n_ = pieces[len(pieces) // 2]
    BLIND_AT.append((float((f[0] + t[0]) / 2), float((f[1] + t[1]) / 2), float(n_[0]), float(n_[1]), len(pieces), kind, int(row)))


# ---- Street plaques: the blue enamel plate in a green frame, the arrondissement in a cap over it, on the wall at
# a street corner, one for each of the two streets. The streets' names are OpenStreetMap's; which corners have
# one, where on the wall it sits and its size are by rule (the real ones are 0.7 to 1 m wide and hang anywhere
# between a shop's fascia and the first floor's sill).
PLAQUE_W, PLAQUE_H, PLAQUE_Z, PLAQUE_IN = 0.92, 0.5, 3.86, 0.78      # the plate, its foot above the pavement, its middle from the corner
PLAQUE_RUN, PLAQUE_CHAMFER = 4.5, 6.5                               # a street front this long takes one; a cut corner is shorter than this
PLAQUES = {"placed": 0, "corners": 0, "no_name": 0, "same_street": 0}
STREET_WORDS = {"RUE", "BOULEVARD", "AVENUE", "PLACE", "PASSAGE", "IMPASSE", "QUAI", "COUR", "CITE", "VILLA", "SQUARE", "ALLEE", "GALERIE", "PONT", "PORT", "ROND-POINT", "CARREFOUR", "ESPLANADE", "PARVIS", "SENTIER", "CHEMIN", "VOIE", "ROUTE", "COURS", "FAUBOURG", "HAMEAU", "PASSERELLE", "PROMENADE"}
_NAMED: list = []


def _named_streets():
    """(tree, lines, names) of the streets that carry a name: what a plaque can say."""
    if not _NAMED:
        w = osm.ways(lambda t: t.get("name") and t.get("highway") in ("primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian", "trunk", "primary_link", "secondary_link", "tertiary_link", "service", "footway")
                     and (t.get("highway") not in ("service", "footway") or t.get("name", "").split(" ")[0].upper() in ("PASSAGE", "COUR", "CITÉ", "IMPASSE", "VILLA", "GALERIE", "RUE", "ALLÉE", "SQUARE")))
        lines = list(w.geometry.values)
        arr = district.load()
        _NAMED.extend([shapely.STRtree(lines) if lines else None, lines, [t["name"] for t in w.tags], [(g, int(n)) for g, n in zip(arr.geometry.values, arr.c_ar.values)]])
    return _NAMED


def _street_of(p, n, d):
    """The named street a wall at p (outward n, along d) stands on: the nearest one that runs along the wall."""
    tree, lines, names, _ = _named_streets()
    if tree is None:
        return None
    q = Point(p[0] + n[0] * 3.0, p[1] + n[1] * 3.0)
    best = None
    for k in tree.query(q.buffer(38.0)):
        ln = lines[int(k)]
        dist = ln.distance(q)
        if dist > 38.0 or (best is not None and dist >= best[0]):
            continue
        s_ = ln.project(q)
        a_, b_ = ln.interpolate(max(s_ - 2.0, 0.0)), ln.interpolate(min(s_ + 2.0, ln.length))
        t = np.array([b_.x - a_.x, b_.y - a_.y])
        if np.hypot(*t) < 1e-6 or abs(float(t @ d)) / float(np.hypot(*t)) < 0.8:
            continue                                       # it crosses the wall's line: the other street of the corner
        best = (dist, names[int(k)])
    return best[1] if best else None


def add_plaque(m: Mesh, c, d, n, z, name, hsh):
    """One plaque with its middle at c on a wall that runs along d and faces n, its foot at z."""
    from .streetlife import _plate
    _, _, _, arr = _named_streets()
    here = Point(*c)
    num = next((k for g, k in arr if g.contains(here)), None) or (min(arr, key=lambda gk: gk[0].distance(here))[1] if arr else None)
    col = lambda mat: (CLASS_TREE, hsh[0], hsh[1], mat)
    W, H = PLAQUE_W / 2, PLAQUE_H
    cap = lambda k, z0: [(-0.23 * k, z0), (0.23 * k, z0), (0.21 * k, z0 + 0.085 * k), (0.13 * k, z0 + 0.155 * k), (0.0, z0 + 0.18 * k), (-0.13 * k, z0 + 0.155 * k), (-0.21 * k, z0 + 0.085 * k)]
    _plate(m, c, d, [(-W, 0), (W, 0), (W, H), (-W, H)], -0.03, 0.0, z, col(103))
    _plate(m, c, d, [(-W + 0.04, 0.04), (W - 0.04, 0.04), (W - 0.04, H - 0.04), (-W + 0.04, H - 0.04)], -0.04, -0.03, z, col(BLUE))
    if num:
        _plate(m, c, d, cap(1.0, H - 0.005), -0.03, 0.0, z, col(103))
        _plate(m, c, d, cap(0.8, H), -0.04, -0.03, z, col(BLUE))
    words = lettering.clean(name).split()
    lines = []
    if len(words) > 1 and words[0] in STREET_WORDS:
        lines.append((words[0], 0.062))
        words = words[1:]
    room = PLAQUE_W - 0.2
    rest = " ".join(words)
    if lettering.width(rest) * 0.085 > room and len(words) > 1:      # a long name on two lines, as evenly as it splits
        k = min(range(1, len(words)), key=lambda k: max(lettering.width(" ".join(words[:k])), lettering.width(" ".join(words[k:]))))
        lines += [(" ".join(words[:k]), 0.1), (" ".join(words[k:]), 0.1)]
    else:
        lines.append((rest, 0.125))
    lines = [(t, min(cap_, room / max(lettering.width(t), 1e-6))) for t, cap_ in lines if t]
    gap = 0.04
    tall = sum(cap_ for _, cap_ in lines) + gap * (len(lines) - 1)
    y = z + H / 2 + tall / 2
    g, cell, org = lettering.GRID, lettering.CELL, lettering.ORIGIN
    ink = (CLASS_TREE, hsh[0], hsh[1], SIGN_LIGHT)

    def write(text, cap_, foot):
        o = np.asarray(c, float) - d * (lettering.width(text) * cap_ / 2) + n * 0.047
        for gi, x in lettering.layout(text):
            x0, x1, z0, z1 = (x - org) * cap_, (x - org + cell) * cap_, foot - org * cap_, foot + (cell - org) * cap_
            p0, p1 = o + d * x0, o + d * x1
            cx, cy = gi % g, gi // g
            m.add([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], (n[0], n[1], 0.0), ink,
                  [(cx / g, cy / g), ((cx + 1) / g, cy / g), ((cx + 1) / g, (cy + 1) / g), (cx / g, (cy + 1) / g)], (0, 0), [0, 1, 2, 0, 2, 3])

    for text, cap_ in lines:
        y -= cap_
        write(text, cap_, y)
        y -= gap
    if num:
        write(f"{num}E ARR", 0.05, z + H + 0.035)
    PLAQUES["placed"] += 1
    PLAQUE_AT.append((float(c[0]), float(c[1]), float(n[0]), float(n[1]), name))


def add_plaques(m: Mesh, rings, gof, hof, hsh):
    """The plaques of one building: at each corner where two of its street fronts meet (straight on, or across a
    cut corner), one on each front, if the two fronts stand on streets of different names."""
    for ri, (v, L, off, tot, rid, front, street) in enumerate(rings):
        nv = len(v)
        seq = []                                          # the runs in the ring's order: [run id, edges]
        for i in range(nv):
            if L[i] < 1e-3:
                continue
            if seq and seq[-1][0] == rid[i]:
                seq[-1][1].append(i)
            else:
                seq.append([int(rid[i]), [i]])
        if len(seq) > 1 and seq[0][0] == seq[-1][0]:
            seq[0][1] = seq.pop()[1] + seq[0][1]
        if len(seq) < 2:
            continue
        long_ = lambda r: all(front[i] and street[i] for i in r[1]) and sum(L[i] for i in r[1]) >= PLAQUE_RUN
        cut = lambda r: all(front[i] and street[i] for i in r[1]) and sum(L[i] for i in r[1]) < PLAQUE_CHAMFER
        for k, A in enumerate(seq):
            if not long_(A):
                continue
            B = seq[(k + 1) % len(seq)]
            if not long_(B) and cut(B) and len(seq) > 2:
                B = seq[(k + 2) % len(seq)]
            if B is A or not long_(B):
                continue
            ia, ib = A[1][-1], B[1][0]
            da, db = (v[(ia + 1) % nv] - v[ia]) / L[ia], (v[(ib + 1) % nv] - v[ib]) / L[ib]
            turn = float(np.degrees(np.arctan2(_x2(da, db), da @ db)))
            if not 40.0 <= turn <= 140.0 or L[ia] < 1.7 or L[ib] < 1.7:      # a convex corner, and room on both walls
                continue
            if min(hof(ri, A[0]), hof(ri, B[0])) < PLAQUE_Z + PLAQUE_H + 0.6:
                continue
            na, nb_ = np.array([da[1], -da[0]]), np.array([db[1], -db[0]])
            ca = v[(ia + 1) % nv] - da * min(PLAQUE_IN, L[ia] / 2)
            cb = v[ib] + db * min(PLAQUE_IN, L[ib] / 2)
            name_a, name_b = _street_of(ca, na, da), _street_of(cb, nb_, db)
            PLAQUES["corners"] += 1
            if not name_a or not name_b:
                PLAQUES["no_name"] += 1
                continue
            if name_a == name_b:
                PLAQUES["same_street"] += 1
                continue
            add_plaque(m, ca, da, na, gof(ri, A[0]) + PLAQUE_Z, name_a, hsh)
            add_plaque(m, cb, db, nb_, gof(ri, B[0]) + PLAQUE_Z, name_b, hsh)


def add_building(m: Mesh, poly: Polygon, base, ground, roof, hsh, soffit=False, prof=None, shape=None, pois=None, zfun=None, doors=(), hand=None):
    """Extrude a footprint from `base` to `roof`. With `soffit`, also close it underneath (a part that
    bridges a passage). With `prof` = (eave, z1, z2) the walls stop at the eave and the roof is shaped."""
    poly = orient(poly.simplify(0.05), 1.0)
    if poly.is_empty or poly.area < 1.0:
        return
    top, roof = roof, (prof[0] if prof else roof)
    h = roof - ground
    # a wall on the outline of its block faces a street or a courtyard and gets windows (COLOR_0 alpha 255);
    # any other wall is a party wall, blind where it shows above a lower neighbour (alpha BLIND)
    ol = _lines(shapely.clip_by_rect(shape[2], *(np.array(poly.bounds) + [-1, -1, 1, 1]))) if shape else None
    st = _lines(shapely.clip_by_rect(shape[3], *(np.array(poly.bounds) + [-1, -1, 1, 1]))) if shape else None
    hq = float(np.floor(h * 8) / 8)  # the height the viewer lays the facade out with: exact in a float next to the shop code
    rings = []
    for ring in [poly.exterior, *poly.interiors]:
        v = np.asarray(ring.coords)[:-1]
        if len(v) < 3:
            continue
        L, off, tot, rid = _runs(v)
        if pois and any(q[4] for q in pois):   # a front that carries a row keeps its length to 1/16 m (see SHOP_CODE)
            tot = np.floor(np.asarray(tot, float) * RUN_STEP) / RUN_STEP
        mid = [shapely.Point((v[i] + v[(i + 1) % len(v)]) / 2) for i in range(len(v))]
        front = np.array([L[i] >= 1e-3 and (ol is None or (not ol.is_empty and mid[i].distance(ol) < 0.35)) for i in range(len(v))])
        street = np.array([bool(front[i]) and st is not None and not st.is_empty and mid[i].distance(st) < 0.35 for i in range(len(v))])
        rings.append((v, L, off, tot, rid, front, street))
    # a front stands on the ground in front of it, not on the building's one ground altitude: on a sloping
    # street, or where the courtyard is lower than the street, that altitude buried the ground floor.
    # One level per run of wall (the median of the ground 1 m out); a long run on a slope is still one level.
    # On a sloping street one level still buried one end of a long front and left the other end in the
    # air. The upper floors keep that level, as built; the ground floor is stretched or squeezed along
    # the run so that doors and shop windows meet the ground everywhere (`slope`: the ground along the run).
    foot, slope = {}, {}
    if zfun is not None and not soffit:
        for ri, (v, L, off, tot, rid, front, street) in enumerate(rings):
            for k in np.unique(rid[front]):
                pts, us = [], []
                for i in np.where((rid == k) & front)[0]:
                    a, b = v[i], v[(i + 1) % len(v)]
                    n = np.array([(b[1] - a[1]), -(b[0] - a[0])]) / L[i]
                    ts = np.linspace(0.0, 1.0, max(2, int(L[i] // 2) + 1))
                    pts += [a + (b - a) * t + n for t in ts]
                    us += [off[i] + t * L[i] for t in ts]
                zs = zfun(*np.array(pts).T) + KERB
                z = float(np.median(zs))
                if abs(z - ground) < FOOT_LIMIT and roof - z > 2.5:
                    foot[(ri, int(k))] = z
                    FOOT["runs"] += 1; FOOT["moved_over_30cm"] += abs(z - ground) > 0.3
                    o = np.argsort(us, kind="stable")
                    U, Z = np.array(us)[o], zs[o]
                    if len(Z) >= 3:   # one bad sample of the ground model is not a slope
                        Z = np.concatenate([[Z[0]], np.median(np.column_stack([Z[:-2], Z[1:-1], Z[2:]]), axis=1), [Z[-1]]])
                    dev = float(np.abs(Z - z).max())
                    FOOT["sloping"] += dev > FOOT_SLOPE
                    if dev > FOOT_SLOPE:
                        c, o = np.mean(pts, axis=0), n
                        STEEP.append((round(dev, 2), float(c[0] + o[0] * 9), float(c[1] + o[1] * 9), float(np.degrees(np.arctan2(o[0], -o[1]))), bool(np.floor((roof - z) * 8) / 8 >= 7.0), bool(street[rid == k].any())))
                    if dev > FOOT_FOLLOW and np.floor((roof - z) * 8) / 8 >= 7.0:
                        Z = np.clip(Z, z - FOOT_STRETCH, z + FOOT_STRETCH)
                        kn = _knots(U, Z)
                        slope[(ri, int(k))] = (U[kn], Z[kn])
                        FOOT["sloping_followed"] += dev > FOOT_SLOPE
    gof = lambda ri, k: foot.get((ri, int(k)), ground)
    hof = lambda ri, k: float(np.floor((roof - gof(ri, k)) * 8) / 8)
    coded, signs, fronts, blinds, own = _shop_bays(rings, pois, hof, hsh, doors, hand) if pois and not soffit else ({}, [], [], [], [])
    for row, ri, r, uc in fronts:            # where each numbered front stands, and which way it faces
        v, L, off, tot, rid, front, street = rings[ri]
        for i in range(len(v)):
            if rid[i] == r and L[i] > 1e-3 and off[i] <= uc <= off[i] + L[i]:
                d = (v[(i + 1) % len(v)] - v[i]) / L[i]
                at = v[i] + d * (uc - off[i])
                FRONTS.append((row, float(at[0]), float(at[1]), float(d[1]), float(-d[0])))
                break
    for ri, (v, L, off, tot, rid, front, street) in enumerate(rings):
        for i in range(len(v)):
            a, b = v[i], v[(i + 1) % len(v)]
            if L[i] < 1e-3:
                continue
            nx, ny = (b[1] - a[1]) / L[i], -(b[0] - a[0]) / L[i]  # right of travel = outward for CCW exterior
            arr, w = coded.get((ri, int(rid[i])), (None, 0.0)) if front[i] else (None, 0.0)
            cuts = [0.0, L[i]]
            if arr:  # cut the wall where one shop ends and the next front begins
                cuts += [c for c in (BAY_MARGIN + k * w - off[i] for k in range(1, len(arr)) if arr[k - 1] != arr[k]) if 0.01 < c < L[i] - 0.01]
                cuts.sort()
            for s0, s1 in zip(cuts[:-1], cuts[1:]):
                alpha, seg, row = 255 if front[i] else BLIND, 0, 0
                if arr:
                    code = arr[int(np.clip(np.floor((off[i] + (s0 + s1) / 2 - BAY_MARGIN) / w), 0, len(arr) - 1))]
                    alpha, seg, row = code if code else (alpha, seg, 0)
                    row = row if tot[i] < ROW_STEP else 0
                gr = gof(ri, rid[i]) if front[i] else ground
                uv1 = (tot[i] + ROW_STEP * (row % ROW_LOW), (hof(ri, rid[i]) if front[i] else hq) + 128.0 * (seg + 2048 * (row // ROW_LOW)))
                colr = (CLASS_WALL + 8 * _era(hsh), hsh[0], hsh[1], alpha)
                prof_run = slope.get((ri, int(rid[i]))) if front[i] else None
                if prof_run is None:
                    p0, p1 = a + (b - a) * (s0 / L[i]), a + (b - a) * (s1 / L[i])
                    pos = [(p0[0], p0[1], base), (p1[0], p1[1], base), (p1[0], p1[1], roof), (p0[0], p0[1], roof)]
                    uv0 = [(off[i] + s0, base - gr), (off[i] + s1, base - gr), (off[i] + s1, roof - gr), (off[i] + s0, roof - gr)]
                    m.add(pos, (nx, ny, 0), colr, uv0, uv1, [0, 1, 2, 0, 2, 3])
                    continue
                # three bands: below the ground, the ground floor from the ground up to its level top, the floors above
                PU, PZ = prof_run
                ks = [s0, *[float(x - off[i]) for x in PU if s0 + 0.05 < x - off[i] < s1 - 0.05], s1]
                zt = gr + GROUND_FLOOR
                for t0, t1 in zip(ks[:-1], ks[1:]):
                    p0, p1 = a + (b - a) * (t0 / L[i]), a + (b - a) * (t1 / L[i])
                    g0, g1 = float(np.interp(off[i] + t0, PU, PZ)), float(np.interp(off[i] + t1, PU, PZ))
                    x0, x1 = off[i] + t0, off[i] + t1
                    for (za0, za1, va0, va1), (zb0, zb1, vb0, vb1) in (
                            ((base, base, base - g0, base - g1), (g0, g1, 0.0, 0.0)),
                            ((g0, g1, 0.0, 0.0), (zt, zt, GROUND_FLOOR, GROUND_FLOOR)),
                            ((zt, zt, GROUND_FLOOR, GROUND_FLOOR), (roof, roof, roof - gr, roof - gr))):
                        pos = [(p0[0], p0[1], za0), (p1[0], p1[1], za1), (p1[0], p1[1], zb1), (p0[0], p0[1], zb0)]
                        m.add(pos, (nx, ny, 0), colr, [(x0, va0), (x1, va1), (x1, vb1), (x0, vb0)], uv1, [0, 1, 2, 0, 2, 3])
    for ri, run, u0, u1, text, dark, row in signs:  # the fascia is centred 0.47 m under a 3.7 m ground floor
        zf = GROUND_FLOOR - 0.47
        if (ri, int(run)) in slope:   # a stretched ground floor carries its fascia with it
            zf += (float(np.interp((u0 + u1) / 2, *slope[(ri, int(run))])) - gof(ri, run)) * (1 - zf / GROUND_FLOOR)
        add_sign(m, (*rings[ri], run), u0, u1, text, dark, gof(ri, run) + zf - SIGN_CAP / 2, hsh, row)
    for ri, run, u0, u1, kind_, row, lot, corner, text in blinds:
        add_blind(m, (*rings[ri], run), u0, u1, gof(ri, run), kind_, row, lot, hsh, corner, text)
    def bays_of(ri):                                     # the bays of each run of a ring, as the viewer lays them out
        return lambda k: _bays(max((rings[ri][3][i] for i in range(len(rings[ri][0])) if rings[ri][4][i] == k), default=0.0), hof(ri, k), hsh, HAND_LOW)
    for ri, run, u0, u1, ent, row, name, corner in own:     # the fronts drawn by hand (config/shopfronts.yaml)
        shopfronts.draw(m, rings[ri], run, u0, u1, ent, gof(ri, run), name, row, corner, bays=bays_of(ri))
    if not soffit and zfun is not None:
        add_plaques(m, rings, gof, hof, hsh)
    verts, tri = _triangulate(poly)
    if len(tri):
        if prof:
            add_roof(m, poly, prof[0], prof[1], prof[2], shape, hsh)
            if not soffit:
                add_roof_detail(m, poly, rings, prof, ol, hof, hsh)
        else:
            pos = np.column_stack([verts, np.full(len(verts), roof)])
            m.add(pos, (0, 0, 1), (CLASS_ROOF + 8 * _era(hsh), hsh[0], hsh[1], 255), verts, (0, 0), tri)
        if soffit:
            pos = np.column_stack([verts, np.full(len(verts), base)])
            m.add(pos, (0, 0, -1), (CLASS_WALL + 8 * _era(hsh), hsh[0], hsh[1], BLIND), verts * 0.0, (1, 1),
                  np.asarray(tri).reshape(-1, 3)[:, ::-1].ravel())


GABLE_DEPTH, GABLE_EAVES, GABLE_VERGE = 5.0, 0.25, 0.30   # m: how far a gable's roof runs back, how far it overhangs the sides and the front


def add_gable(m: Mesh, gable, eave, ground, hsh, zfun=None):
    """A gable to the street on a timber-framed house (houses.py): a triangle of wall standing on the eave of the front,
    its peak `rise` over it, and its two slopes of roof running GABLE_DEPTH back into the roof behind. The triangle
    is a front like the wall under it (the viewer draws the timbers on it by the house's entry); the slopes are roof."""
    (cx, cy), (nx, ny), hw, rise = gable
    n, t = np.array([nx, ny]), np.array([-ny, nx])        # outward, and along the wall as add_building runs it
    c = np.array([cx, cy])
    gr = ground
    if zfun is not None:                                   # the front's ground, as add_building takes it (the median 1 m out)
        z = float(zfun(*(c + n))) + KERB
        gr = z if abs(z - ground) < FOOT_LIMIT else ground
    hq = float(np.floor((eave - gr) * 8) / 8)
    colw = (CLASS_WALL + 8 * _era(hsh), hsh[0], hsh[1], 255)
    colr = (CLASS_ROOF + 8 * _era(hsh), hsh[0], hsh[1], 255)
    a, b, top = c - t * hw, c + t * hw, eave + rise
    m.add([(*a, eave), (*b, eave), (*c, top)], (nx, ny, 0), colw, [(0.0, eave - gr), (2 * hw, eave - gr), (hw, top - gr)], (2 * hw, hq), [0, 1, 2])
    back = c - n * GABLE_DEPTH
    m.add([(*(b - n * GABLE_DEPTH), eave), (*(a - n * GABLE_DEPTH), eave), (*back, top)], (-nx, -ny, 0), (*colw[:3], BLIND),
          [(0.0, eave - gr), (2 * hw, eave - gr), (hw, top - gr)], (2 * hw, hq), [0, 1, 2])
    drop = rise / hw * GABLE_EAVES
    for side in (-1.0, 1.0):
        e = c + side * t * (hw + GABLE_EAVES)
        quad = [np.array([*(e + n * GABLE_VERGE), eave - drop]), np.array([*(c + n * GABLE_VERGE), top]),
                np.array([*(back), top]), np.array([*(e - n * GABLE_DEPTH), eave - drop])]
        nrm = np.cross(quad[1] - quad[0], quad[2] - quad[0])
        nrm = nrm / np.linalg.norm(nrm)
        if nrm[2] < 0:
            quad, nrm = quad[::-1], -nrm
        m.add(quad, tuple(nrm), colr, [q[:2] for q in quad], (0, 0), [0, 1, 2, 0, 2, 3])


def _icosphere():
    """Unit sphere, one subdivision of an icosahedron: 42 vertices, 80 triangles."""
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    v = [np.array(p, float) / np.linalg.norm(p) for p in v]
    mid, out = {}, []
    def m(a, b):
        k = (min(a, b), max(a, b))
        if k not in mid:
            p = v[a] + v[b]
            v.append(p / np.linalg.norm(p)); mid[k] = len(v) - 1
        return mid[k]
    for a, b, c in f:
        ab, bc, ca = m(a, b), m(b, c), m(c, a)
        out += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
    return np.array(v), np.array(out, np.uint32)


ICO_V, ICO_F = _icosphere()


# ---- Trees on two levels. Beside a river the ground is two sheets, the streets' and the lower quays' (terrain.banks,
# quays.py), with a wall between them. A tree whose trunk stands on the lower quay and whose crown reaches over the
# wall had the part of its crown under the street's level buried in the quay wall: from the street the crown was cut
# off flat at the pavement, all along the quai d'Anjou, the quai de Bourbon, the port des Célestins and round the
# square Barye. Its crown now begins over the parapet; a tree too short for that keeps its crown on the quay, narrowed
# to stop short of the wall. A tree that cannot stand where the register puts it (in open water, on a stairway, on a
# bridge deck, astride a quay wall) is left out.
TREE_PARAPET = 1.3        # m over the street's level that a crown reaching over the wall from the quay below begins at
TREE_MIN_CROWN = 3.0      # m: a crown shorter than this over the parapet stays on the quay, narrowed
TREE_TALLY: dict = {}


def _fit_trees(tr, quays, zstreet, zfun, wet, decks, over_quay, flights):
    """The trees as the cells draw them (see above). Returns the rows kept, with `crown_base` and `crown_r` fitted.
    `decks`: the rule's bridge decks, which no trunk stands on; `over_quay`: what stands over a lower quay at the
    streets' level besides the street itself (the decks and the bridges' hand models)."""
    TREE_TALLY.clear()
    if not len(tr):
        return tr
    x, y = tr.geometry.x.values, tr.geometry.y.values
    gone = np.zeros(len(tr), bool)
    why = {"water": wet, "stairway": flights, "deck": decks}
    for k, g_ in why.items():
        if g_ is not None and not g_.is_empty:
            shapely.prepare(g_)
            hit = shapely.contains_xy(g_, x, y) & ~gone
            TREE_TALLY[k] = int(hit.sum())
            gone |= hit
    tr = tr.copy()
    if quays is not None and not quays.is_empty:
        wall = quays.boundary.difference(wet.buffer(1.5)) if not wet.is_empty else quays.boundary
        on_low = shapely.contains_xy(quays, x, y)
        near = shapely.dwithin(wall, shapely.points(x, y), tr.crown_r.values + 0.5)
        astride = shapely.dwithin(wall, shapely.points(x, y), tr.trunk_r.values + 0.15) & ~gone
        TREE_TALLY["wall"] = int(astride.sum())
        gone |= astride
        # what lies over the wall from the quay: the streets' ground, and a bridge's deck
        up = over_quay if over_quay is not None else Polygon()
        cb, cr = tr.crown_base.values.astype(float).copy(), tr.crown_r.values.astype(float).copy()
        raised = narrowed = 0
        for i in np.flatnonzero(on_low & near & ~gone):
            p = shapely.Point(x[i], y[i])
            disk = p.buffer(cr[i], 12)
            over = disk.difference(quays).difference(wet).union(disk.intersection(up))
            if over.area < 0.02 * disk.area:
                continue
            c = np.asarray(over.buffer(0).exterior.coords if over.geom_type == "Polygon" else
                           [q for g_ in _polys(over) for q in g_.exterior.coords])
            g = float(zfun(np.array([x[i]]), np.array([y[i]]))[0])
            level = float(np.max(zstreet(c[:, 0], c[:, 1]))) + TREE_PARAPET - g
            if cb[i] >= level:
                continue
            if tr.height.values[i] - level >= TREE_MIN_CROWN:
                cb[i] = level
                raised += 1
            else:
                cr[i] = max(0.8, float(over.distance(p)) - 0.2)
                narrowed += 1
        tr["crown_base"], tr["crown_r"] = cb, cr
        TREE_TALLY.update(raised=raised, narrowed=narrowed)
    return tr[~gone].copy()


def add_tree(m: Mesh, x, y, ground, height, crown_r, crown_base, trunk_r, hsh):
    """A tapering trunk and a crown of overlapping blobs. COLOR_0 alpha tells them apart: 255 crown, 0 trunk.
    The lumps are a fixed function of the tree's hash, so a tree keeps its shape between runs."""
    rng = np.random.default_rng(hsh[0] + 256 * hsh[1])
    cz, rz = ground + (crown_base + height) / 2, (height - crown_base) / 2
    # trunk: up to the middle of the crown, where the crown hides its end
    a = np.arange(TRUNK_SIDES) / TRUNK_SIDES * 2 * np.pi + rng.uniform(0, 1)
    ring = np.column_stack([np.cos(a), np.sin(a)])
    pos = np.concatenate([np.column_stack([x + ring[:, 0] * trunk_r, y + ring[:, 1] * trunk_r, np.full(TRUNK_SIDES, ground - 0.3)]),
                          np.column_stack([x + ring[:, 0] * trunk_r * 0.6, y + ring[:, 1] * trunk_r * 0.6, np.full(TRUNK_SIDES, cz)])])
    nrm = np.column_stack([np.tile(ring[:, 0], 2), np.tile(ring[:, 1], 2), np.zeros(2 * TRUNK_SIDES)])
    i = np.arange(TRUNK_SIDES); j = (i + 1) % TRUNK_SIDES
    tri = np.column_stack([i, j, j + TRUNK_SIDES, i, j + TRUNK_SIDES, i + TRUNK_SIDES]).ravel()
    m.add(pos, nrm, (CLASS_TREE, hsh[0], hsh[1], 0), np.zeros((len(pos), 2)), (0, 0), tri)
    # crown: a few overlapping lumpy blobs, a middle one and smaller ones set around it, more for wider trees.
    # Together they reach crown_r from the trunk and fill the height between crown base and tree top.
    n_side = 1 if crown_r < 2.0 else 2 if crown_r < 3.5 else 3
    turn = rng.uniform(0, 2 * np.pi)
    blobs = [(0.0, 0.0, rng.uniform(0.05, 0.2), 0.78, 0.88)]  # dx, dy, dz, horizontal and vertical size (fractions)
    for k in range(n_side):
        a = turn + (k + rng.uniform(-0.2, 0.2)) * 2 * np.pi / n_side
        size = rng.uniform(0.52, 0.64)
        off = 1.0 - size  # the outside of the blob touches the measured crown radius
        blobs.append((np.cos(a) * off, np.sin(a) * off, rng.uniform(-0.38, 0.05), size, rng.uniform(0.5, 0.62)))
    for dx, dy, dz, sh, sv in blobs:
        s = np.ones(len(ICO_V))
        for _ in range(3):
            d = rng.normal(size=3); d /= np.linalg.norm(d)
            s += 0.07 * np.sin(rng.uniform(2.0, 3.2) * (ICO_V @ d) + rng.uniform(0, 6.28))
        rad = np.array([crown_r * sh, crown_r * sh, rz * sv])
        p = ICO_V * s[:, None] * rad
        nrm = ICO_V / rad  # ellipsoid normals: smooth, so no facet edges get inked
        nrm /= np.linalg.norm(nrm, axis=1)[:, None]
        m.add(p + np.array([x + dx * crown_r, y + dy * crown_r, cz + dz * rz]), nrm, (CLASS_TREE, hsh[0], hsh[1], 255),
              np.zeros((len(p), 2)), (crown_r, rz), ICO_F.ravel())


ICO_TOP = ICO_F[ICO_V[ICO_F].mean(axis=1)[:, 2] > -0.45]     # a shrub is the sphere's upper part: what lies under the ground is not drawn


def add_shrub(m: Mesh, x, y, ground, r, h, col, rng):
    """One clump of a shrubbery: a lumpy mound `r` wide and `h` high, in the paint of the plantings."""
    s = np.ones(len(ICO_V))
    for _ in range(3):
        d = rng.normal(size=3); d /= np.linalg.norm(d)
        s += 0.09 * np.sin(rng.uniform(2.0, 3.4) * (ICO_V @ d) + rng.uniform(0, 6.28))
    rad = np.array([r, r, 0.6 * h])
    nrm = ICO_V / rad
    nrm /= np.linalg.norm(nrm, axis=1)[:, None]
    m.add(ICO_V * s[:, None] * rad + np.array([x, y, ground + 0.4 * h]), nrm, col, np.zeros((len(ICO_V), 2)), (0, 0), ICO_TOP.ravel())


METAL, WOOD, PALE, RED, YELLOW = 40, 80, 120, 160, 200  # COLOR_0 alpha of street furniture: its material
LAMP = 132    # the glass of a street lamp: drawn as PALE by day, lit at night
RED_LAMP, SIGN = 176, 204   # a red lamp and an enamel sign that are lit at night: RED and YELLOW by day
LIGHTS = []   # [x, y, height] of every light, for the viewer's night (lamps.json)
# COLOR_0 alpha of CLASS_GROUND: what the ground is covered with (255 = plain courtyard ground)
COVER = {"grass": 40, "bed": 80, "gravel": 120, "water": 160, "play": 200, "rail": 224}


def add_prism(m: Mesh, x, y, r, z0, z1, sides, col, taper=1.0, turn=0.0):
    """Upright prism with a top cap; `taper` scales the top radius."""
    a = np.arange(sides) / sides * 2 * np.pi + turn
    ring = np.column_stack([np.cos(a), np.sin(a)])
    pos = np.concatenate([np.column_stack([x + ring[:, 0] * r, y + ring[:, 1] * r, np.full(sides, z0)]),
                          np.column_stack([x + ring[:, 0] * r * taper, y + ring[:, 1] * r * taper, np.full(sides, z1)])])
    nrm = np.column_stack([np.tile(ring[:, 0], 2), np.tile(ring[:, 1], 2), np.zeros(2 * sides)])
    i = np.arange(sides); j = (i + 1) % sides
    m.add(pos, nrm, col, np.zeros((2 * sides, 2)), (0, 0), np.column_stack([i, j, j + sides, i, j + sides, i + sides]).ravel())
    fan = np.column_stack([np.zeros(sides - 2, int), np.arange(1, sides - 1), np.arange(2, sides)]).ravel()
    m.add(pos[sides:], (0, 0, 1), col, np.zeros((sides, 2)), (0, 0), fan)


def add_slab(m: Mesh, poly, z0, z1, col, bottom=False):
    """Extrude a small polygon between two heights: sides, top and, if it hangs in the air, underside."""
    for p in _polys(poly):
        p = orient(p, 1.0)
        v = np.asarray(p.exterior.coords)[:-1]
        for i in range(len(v)):
            a, b = v[i], v[(i + 1) % len(v)]
            L = float(np.hypot(*(b - a)))
            if L < 1e-3:
                continue
            m.add([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)],
                  ((b[1] - a[1]) / L, -(b[0] - a[0]) / L, 0), col, np.zeros((4, 2)), (0, 0), [0, 1, 2, 0, 2, 3])
        verts, tri = _triangulate(Polygon(v))
        if len(tri):
            m.add(np.column_stack([verts, np.full(len(verts), z1)]), (0, 0, 1), col, verts * 0.0, (0, 0), tri)
            if bottom:
                m.add(np.column_stack([verts, np.full(len(verts), z0)]), (0, 0, -1), col, verts * 0.0, (0, 0),
                      np.asarray(tri).reshape(-1, 3)[:, ::-1].ravel())


RAIL_GAUGE, RAIL_W, RAIL_H = 1.435, 0.07, 0.17     # between the rails' inner faces; a rail's head; its height over the ballast
SLEEPER_EVERY, SLEEPER_L, SLEEPER_W = 1.2, 2.4, 0.26  # one sleeper in two is drawn: a line of them reads from a bridge, and costs half
FENCE_H, FENCE_PANEL, FENCE_BARS = 2.0, 2.5, 5        # a railway fence: a post every panel, two rails, upright bars between
PARAPET_H, PARAPET_T = 1.5, 0.4                       # where a wall is mapped along the railway's edge
PLATFORM_H, PLATFORM_PIECE = 0.75, 15.0               # a platform's height over the ballast; it follows the ground in pieces this long
RIM_H = 1.05                                          # the parapet on a retaining wall: low enough to look over at the tracks
FACE_FROM, PARAPET_FROM = 0.15, 1.0                   # m between street and bed from which the wall's face is drawn, and from which it gets a parapet (a fence under that)
WALL_FROM = 0.6                                       # m between street and lower quay from which the walker cannot step from one to the other
MOUTH_FROM, MOUTH_W, MOUTH_H = 3.2, 5.0, 5.4          # a track that runs in under a street that high gets a dark mouth this wide and (at most) this high
PIER_EVERY, PIER_FROM, PIER_W = 12.0, 2.0, 0.8        # a pier along a retaining wall that high
OPEN_SHARE = 0.2                                      # railway land at street level is open when public streets cover this share of it (a slab under a junction)
RAIL_PAVEMENT = 3.5                                   # m of pavement kept either side of a public street that runs on railway land


def add_track(m: Mesh, line, zfun, hsh):
    """A railway track along its centre line: two rails, and sleepers across them, on the ballast."""
    c = np.asarray(shapely.segmentize(line, 5.0).coords)[:, :2]
    if len(c) < 2:
        return
    d = np.gradient(c, axis=0)
    d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
    left = np.column_stack([-d[:, 1], d[:, 0]])
    z = zfun(c[:, 0], c[:, 1]) + KERB
    steel, quad, flat = (CLASS_TREE, hsh[0], hsh[1], DARK), [0, 1, 2, 0, 2, 3], np.zeros((4, 2))
    for side in (-1.0, 1.0):
        mid = c + left * side * (RAIL_GAUGE + RAIL_W) / 2
        r, l = mid - left * RAIL_W / 2, mid + left * RAIL_W / 2
        for i in range(len(c) - 1):
            j = i + 1
            m.add([(*r[i], z[i] + RAIL_H), (*r[j], z[j] + RAIL_H), (*l[j], z[j] + RAIL_H), (*l[i], z[i] + RAIL_H)], (0, 0, 1), steel, flat, (0, 0), quad)
            m.add([(*r[i], z[i]), (*r[j], z[j]), (*r[j], z[j] + RAIL_H), (*r[i], z[i] + RAIL_H)], (*(-left[i]), 0), steel, flat, (0, 0), quad)
            m.add([(*l[j], z[j]), (*l[i], z[i]), (*l[i], z[i] + RAIL_H), (*l[j], z[j] + RAIL_H)], (*left[i], 0), steel, flat, (0, 0), quad)
    wood = (CLASS_TREE, hsh[0], hsh[1], WOOD)
    for s in np.arange(SLEEPER_EVERY / 2, line.length, SLEEPER_EVERY):
        a, b = np.array(line.interpolate(s - 0.2).coords[0][:2]), np.array(line.interpolate(s + 0.2).coords[0][:2])
        u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
        v, o = np.array([-u[1], u[0]]), (a + b) / 2
        q = np.array([o - u * SLEEPER_W / 2 - v * SLEEPER_L / 2, o + u * SLEEPER_W / 2 - v * SLEEPER_L / 2,
                      o + u * SLEEPER_W / 2 + v * SLEEPER_L / 2, o - u * SLEEPER_W / 2 + v * SLEEPER_L / 2])
        zq = zfun(q[:, 0], q[:, 1]) + KERB + 0.04
        m.add(np.column_stack([q, zq]), (0, 0, 1), wood, flat, (0, 0), quad)


def add_fence(m: Mesh, line, zfun, hsh, wall=False, high=PARAPET_H):
    """The edge of railway land: a fence of posts, two rails and upright bars, or a stone parapet (`high` over the
    ground) where a wall is mapped or the ground drops to the tracks."""
    n = max(1, int(round(line.length / FENCE_PANEL)))
    c = np.array([line.interpolate(k / n, normalized=True).coords[0][:2] for k in range(n + 1)])
    z = zfun(c[:, 0], c[:, 1]) + KERB
    col = (CLASS_TREE, hsh[0], hsh[1], PALE if wall else METAL)
    for i in range(n):
        a, b = c[i], c[i + 1]
        if np.hypot(*(b - a)) < 0.05:
            continue
        seg, lo, zm = LineString([a, b]), float(min(z[i], z[i + 1])), float((z[i] + z[i + 1]) / 2)
        if wall:
            add_slab(m, seg.buffer(PARAPET_T / 2, cap_style="flat"), lo - 0.4, float(max(z[i], z[i + 1])) + high, col)
            continue
        add_prism(m, a[0], a[1], 0.05, lo - 0.3, zm + FENCE_H + 0.08, 4, col)
        for z0_, z1_ in ((0.12, 0.18), (FENCE_H - 0.10, FENCE_H - 0.04)):
            add_slab(m, seg.buffer(0.025, cap_style="flat"), zm + z0_, zm + z1_, col, bottom=True)
        for k in range(1, FENCE_BARS + 1):
            q = a + (b - a) * k / (FENCE_BARS + 1)
            add_prism(m, q[0], q[1], 0.018, zm + 0.18, zm + FENCE_H - 0.10, 4, col)
    if not wall:
        add_prism(m, c[-1][0], c[-1][1], 0.05, float(z[-1]) - 0.3, float(z[-1]) + FENCE_H + 0.08, 4, col)


RAIL_H, RAIL_PANEL, RAIL_BAR = 1.05, 1.5, 0.14              # a railing drawn on a deck's wall (edges.py): its height, a post every panel, a bar every so far


def add_deck_rail(m: Mesh, line, zfun, hsh):
    """An iron railing on the edge of a deck, where the bridge's model has none and the walker is stopped: a post every
    panel, a top rail and a foot rail, upright bars between, at the deck's level (`zfun`)."""
    n = max(1, int(round(line.length / RAIL_PANEL)))
    c = np.array([line.interpolate(k / n, normalized=True).coords[0][:2] for k in range(n + 1)])
    z = zfun(c[:, 0], c[:, 1]) + KERB
    col = (CLASS_TREE, hsh[0], hsh[1], METAL)
    for i in range(n):
        a, b = c[i], c[i + 1]
        if np.hypot(*(b - a)) < 0.05:
            continue
        seg, zm = LineString([a, b]), float((z[i] + z[i + 1]) / 2)
        add_prism(m, a[0], a[1], 0.035, zm - 0.1, zm + RAIL_H, 4, col)
        for z0_, z1_ in ((0.08, 0.13), (RAIL_H - 0.06, RAIL_H)):
            add_slab(m, seg.buffer(0.03, cap_style="flat"), zm + z0_, zm + z1_, col, bottom=True)
        for k in range(1, max(1, int(np.hypot(*(b - a)) / RAIL_BAR))):
            q = a + (b - a) * k * RAIL_BAR / np.hypot(*(b - a))
            add_prism(m, q[0], q[1], 0.012, zm + 0.13, zm + RAIL_H - 0.06, 3, col)
    add_prism(m, c[-1][0], c[-1][1], 0.035, float(z[-1]) - 0.1, float(z[-1]) + RAIL_H, 4, col)


PARK_H, PARK_PANEL, PARK_BARS, PARK_PLINTH, HEDGE_H, PIER_H = 1.7, 2.0, 8, 0.22, 1.15, 2.15   # a park's railing on its stone foot, the hedge behind, a gate pier
PARK_GREEN, PLANTING = 103, 146
PARK_LOW, LOW_PLINTH, SHRUB_STEP, LOW_POST = 1.15, 0.08, 1.6, 1.3   # the low railing of a promenade's gardens on its kerb, how far apart the clumps of its shrubbery stand, its gate post


def add_park_fence(m: Mesh, line, zfun, hsh, low=False):
    """A park's railing: a low stone foot, a post every panel, two rails and upright bars with their points, in the green
    of the City's gardens. The low one of a promenade: plain bars under a top rail, on a kerb, to the waist."""
    if low:
        return _add_low_fence(m, line, zfun, hsh)
    n = max(1, int(round(line.length / PARK_PANEL)))
    c = np.array([line.interpolate(k / n, normalized=True).coords[0][:2] for k in range(n + 1)])
    z = zfun(c[:, 0], c[:, 1]) + KERB
    iron, stone = (CLASS_TREE, hsh[0], hsh[1], PARK_GREEN), (CLASS_TREE, hsh[0], hsh[1], PALE)
    for i in range(n):
        a, b = c[i], c[i + 1]
        if np.hypot(*(b - a)) < 0.05:
            continue
        seg, lo, zm = LineString([a, b]), float(min(z[i], z[i + 1])), float((z[i] + z[i + 1]) / 2)
        add_slab(m, seg.buffer(0.11, cap_style="flat"), lo - 0.3, zm + PARK_PLINTH, stone)
        add_prism(m, a[0], a[1], 0.045, zm + PARK_PLINTH, zm + PARK_H + 0.12, 4, iron)
        for z0_, z1_ in ((PARK_PLINTH + 0.10, PARK_PLINTH + 0.15), (PARK_H - 0.16, PARK_H - 0.11)):
            add_slab(m, seg.buffer(0.022, cap_style="flat"), zm + z0_, zm + z1_, iron, bottom=True)
        for k in range(1, PARK_BARS + 1):
            q = a + (b - a) * k / (PARK_BARS + 1)
            add_prism(m, q[0], q[1], 0.014, zm + PARK_PLINTH, zm + PARK_H, 4, iron, taper=0.3 if k % 2 else 1.0)
    add_prism(m, c[-1][0], c[-1][1], 0.045, float(z[-1]) + PARK_PLINTH, float(z[-1]) + PARK_H + 0.12, 4, iron)


def _add_low_fence(m: Mesh, line, zfun, hsh):
    n = max(1, int(round(line.length / PARK_PANEL)))
    c = np.array([line.interpolate(k / n, normalized=True).coords[0][:2] for k in range(n + 1)])
    z = zfun(c[:, 0], c[:, 1]) + KERB
    iron, stone = (CLASS_TREE, hsh[0], hsh[1], PARK_GREEN), (CLASS_TREE, hsh[0], hsh[1], PALE)
    for i in range(n):
        a, b = c[i], c[i + 1]
        if np.hypot(*(b - a)) < 0.05:
            continue
        seg, lo, zm = LineString([a, b]), float(min(z[i], z[i + 1])), float((z[i] + z[i + 1]) / 2)
        add_slab(m, seg.buffer(0.08, cap_style="flat"), lo - 0.3, zm + LOW_PLINTH, stone)
        add_prism(m, a[0], a[1], 0.032, zm + LOW_PLINTH, zm + PARK_LOW + 0.03, 4, iron)
        for z0_, z1_ in ((LOW_PLINTH + 0.08, LOW_PLINTH + 0.12), (PARK_LOW - 0.05, PARK_LOW)):
            add_slab(m, seg.buffer(0.02, cap_style="flat"), zm + z0_, zm + z1_, iron, bottom=True)
        for k in range(1, PARK_BARS + 5):
            q = a + (b - a) * k / (PARK_BARS + 5)
            add_prism(m, q[0], q[1], 0.011, zm + LOW_PLINTH, zm + PARK_LOW - 0.02, 4, iron)
    add_prism(m, c[-1][0], c[-1][1], 0.032, float(z[-1]) + LOW_PLINTH, float(z[-1]) + PARK_LOW + 0.03, 4, iron)


def park_gate_leaf() -> Mesh:
    """One leaf of a park gate, 1.35 m wide: hinged at the origin, lying along +x, z up. The viewer swings it."""
    m, iron = Mesh(), (CLASS_TREE, 3, 7, PARK_GREEN)
    w, h = GATE_LEAF, PARK_H + 0.1
    for x in (0.03, w - 0.03):
        add_prism(m, x, 0.0, 0.035, 0.06, h + (0.14 if x < 0.1 else 0.0), 4, iron)
    for z0, z1 in ((0.10, 0.16), (0.62, 0.66), (h - 0.14, h - 0.08)):
        add_slab(m, LineString([(0.03, 0), (w - 0.03, 0)]).buffer(0.022, cap_style="flat"), z0, z1, iron, bottom=True)
    for k in range(1, 9):
        add_prism(m, 0.03 + (w - 0.06) * k / 9, 0.0, 0.013, 0.16, h + 0.05, 4, iron, taper=0.3)
    return m


GATE_LEAF = 1.35


def add_retaining(m: Mesh, line, zlow, zhigh, x0, y0, hsh):
    """The face of a retaining wall along `line`, between the two grounds that meet there (functions of Lambert-93
    points): cut where the line crosses the ground's triangles, so that it meets both exactly. Seen from both sides."""
    c = np.asarray(line.coords)[:, :2]
    col = (CLASS_TREE, hsh[0], hsh[1], PALE)
    for a, b in zip(c[:-1], c[1:]):
        L = float(np.hypot(*(b - a)))
        if L < 0.02:
            continue
        p = a + (b - a) * np.array(_facet_cuts(a, b, x0, y0))[:, None]
        za, zb = zlow(p[:, 0], p[:, 1]) + KERB, zhigh(p[:, 0], p[:, 1]) + KERB
        lo, hi = np.minimum(za, zb) - 0.25, np.maximum(za, zb)
        n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L, 0.0)
        for k in range(len(p) - 1):
            if max(hi[k] - lo[k], hi[k + 1] - lo[k + 1]) < 0.25 + FACE_FROM:
                continue
            q = [(p[k][0], p[k][1], lo[k]), (p[k + 1][0], p[k + 1][1], lo[k + 1]), (p[k + 1][0], p[k + 1][1], hi[k + 1]), (p[k][0], p[k][1], hi[k])]
            m.add(q, n, col, np.zeros((4, 2)), (0, 0), [0, 1, 2, 0, 2, 3])
            m.add(q, (-n[0], -n[1], 0.0), col, np.zeros((4, 2)), (0, 0), [0, 2, 1, 0, 3, 2])


def add_mouth(m: Mesh, line, zlow, zhigh, inside, hsh):
    """Where a track runs in under a street: a dark mouth on the wall's face, a hand's breadth out on the bed's side."""
    c = np.asarray(line.coords)[:, :2]
    col = (CLASS_TREE, hsh[0], hsh[1], DARK)
    for a, b in zip(c[:-1], c[1:]):
        L = float(np.hypot(*(b - a)))
        if L < 0.3:
            continue
        n = np.array([(b[1] - a[1]) / L, -(b[0] - a[0]) / L])
        if not inside.contains(shapely.Point(*((a + b) / 2 + n * 0.5))):
            n = -n
        a2, b2 = a + n * 0.07, b + n * 0.07
        xs, ys = np.array([a[0], b[0]]), np.array([a[1], b[1]])
        z = float(zlow(xs, ys).max()) + KERB
        top = z + min(MOUTH_H, float((zhigh(xs, ys) - zlow(xs, ys)).min()) - 0.7)
        if top - z < 2.2:
            continue
        q = [(a2[0], a2[1], z), (b2[0], b2[1], z), (b2[0], b2[1], top), (a2[0], a2[1], top)]
        m.add(q, (n[0], n[1], 0.0), col, np.zeros((4, 2)), (0, 0), [0, 1, 2, 0, 2, 3])
        m.add(q, (n[0], n[1], 0.0), col, np.zeros((4, 2)), (0, 0), [0, 2, 1, 0, 3, 2])


def add_platform(m: Mesh, poly, box, zfun, hsh):
    """A station platform: a low slab beside the track, in pieces that each stand on their own ground."""
    part = poly.intersection(box)
    if part.is_empty:
        return
    x0, y0, x1, y1 = part.bounds
    for xa in np.arange(np.floor(x0 / PLATFORM_PIECE) * PLATFORM_PIECE, x1, PLATFORM_PIECE):
        for ya in np.arange(np.floor(y0 / PLATFORM_PIECE) * PLATFORM_PIECE, y1, PLATFORM_PIECE):
            for p in _polys(part.intersection(shapely.box(xa, ya, xa + PLATFORM_PIECE, ya + PLATFORM_PIECE))):
                if p.area < 0.5:
                    continue
                v = np.asarray(p.exterior.coords)
                g = float(np.median(zfun(v[:, 0], v[:, 1]))) + KERB
                add_slab(m, p, g - 0.4, g + PLATFORM_H, (CLASS_TREE, hsh[0], hsh[1], PALE))


def _rect(c, u, v, a, b, off=(0.0, 0.0)):
    """Rectangle centred on c + off (in the u, v frame), a long along u and b across."""
    c = c + u * off[0] + v * off[1]
    return Polygon([c - u * a / 2 - v * b / 2, c + u * a / 2 - v * b / 2, c + u * a / 2 + v * b / 2, c - u * a / 2 + v * b / 2])


def _frame(rect: Polygon, away):
    """Centre, long axis u, short axis v (pointing away from the carriageway), long and short sides."""
    q = np.asarray(rect.exterior.coords)[:4]
    e0, e1 = q[1] - q[0], q[2] - q[1]
    if np.hypot(*e0) < np.hypot(*e1):
        e0, e1 = e1, e0
    L, S = float(np.hypot(*e0)), float(np.hypot(*e1))
    u = e0 / max(L, 1e-6)
    v = np.array([-u[1], u[0]])
    if v @ away < 0:
        v = -v
    return q.mean(0), u, v, L, S


def add_furniture(m: Mesh, kind, geom, z, height, radius, to_road, hsh, seat=None):
    """One piece of street furniture standing on ground altitude z. Shapes are typical, not surveyed."""
    col = lambda mat: (CLASS_TREE, hsh[0], hsh[1], mat)
    away = -np.asarray(to_road, float)
    away = away / max(np.hypot(*away), 1e-6)
    if geom.geom_type == "Point":
        x, y = geom.x, geom.y
        if kind in ("bollard", "post", "barrier_post"):
            add_prism(m, x, y, radius, z - 0.1, z + height, 5 if kind == "bollard" else 4, col(METAL))
        elif kind == "marker":   # a slim pale lane post
            add_prism(m, x, y, radius, z - 0.1, z + height, 4, col(PALE))
        elif kind == "bin":
            add_prism(m, x, y, radius, z + 0.12, z + height, 6, col(METAL), taper=1.12)
            add_prism(m, x, y, 0.04, z - 0.1, z + 0.12, 4, col(METAL))
        elif kind == "stop_pole":
            add_prism(m, x, y, radius, z - 0.1, z + height, 4, col(METAL))
            add_slab(m, _rect(np.array([x, y]), np.array([away[1], -away[0]]), away, 0.4, 0.05), z + height - 0.45, z + height, col(PALE), bottom=True)
        elif kind == "lamp":
            add_prism(m, x, y, radius, z - 0.1, z + height, 5, col(METAL), taper=0.6)
            if height <= 5.0:   # cast-iron street lantern: the light sits on the mast
                add_prism(m, x, y, 0.13, z + height, z + height + 0.5, 6, col(LAMP), taper=1.8)
                add_prism(m, x, y, 0.27, z + height + 0.5, z + height + 0.62, 6, col(METAL), taper=0.3)
            else:               # tall steel mast: a short arm over the carriageway and the light at its end
                c, u = np.array([x, y]), -away
                add_slab(m, _rect(c, u, np.array([-u[1], u[0]]), 1.3, 0.07, (0.6, 0)), z + height - 0.08, z + height, col(METAL), bottom=True)
                add_slab(m, _rect(c, u, np.array([-u[1], u[0]]), 0.6, 0.24, (1.3, 0)), z + height - 0.14, z + height, col(LAMP), bottom=True)
        return
    if kind == "railing":
        for line in getattr(geom, "geoms", [geom]):
            add_slab(m, line.simplify(0.05).buffer(0.03, cap_style="flat", join_style="mitre"), z + 0.2, z + height, col(METAL), bottom=True)
        return
    if kind == "lawn_edge":         # the low border of a lawn: a thin rail a hand above the ground, on the posts the plan gives
        for line in getattr(geom, "geoms", [geom]):
            add_slab(m, line.simplify(0.05).buffer(0.025, cap_style="flat", join_style="mitre"), z + height - 0.06, z + height, col(METAL), bottom=True)
            for x_, y_ in line.coords:
                add_prism(m, x_, y_, 0.03, z, z + height, 4, col(METAL))
        return
    c, u, v, L, S = _frame(geom.minimum_rotated_rectangle if kind != "column" else geom, away)
    if kind in ("block", "stud"):
        add_slab(m, geom, z - 0.1, z + height, col(PALE))
    elif kind == "planter":
        add_slab(m, geom, z - 0.1, z + height, col(PALE))
        add_slab(m, geom.buffer(-0.12), z + height, z + height + 0.35, (CLASS_TREE, hsh[0], hsh[1], 255))  # planting
    elif kind == "bench":
        if seat and L >= 1.2:
            side = np.array([v[1], -v[0]])
            for sign in (-1, 1):
                seat(c + sign * .32 * side, -v, z + .49, -1, False, -sign)
        for o in (-L / 2 + 0.25, L / 2 - 0.25):
            add_slab(m, _rect(c, u, v, 0.07, 0.42, (o, 0)), z - 0.1, z + 0.42, col(METAL))
        add_slab(m, _rect(c, u, v, L, 0.48), z + 0.42, z + 0.49, col(WOOD), bottom=True)
        add_slab(m, _rect(c, u, v, L, 0.06, (0, 0.24)), z + 0.49, z + height, col(WOOD))
    elif kind == "column":
        r = L / 2
        add_prism(m, c[0], c[1], r, z - 0.1, z + height - 0.7, 10, col(METAL))
        add_prism(m, c[0], c[1], r * 1.18, z + height - 0.7, z + height - 0.45, 10, col(METAL), taper=0.9)
        add_prism(m, c[0], c[1], r * 0.8, z + height - 0.45, z + height, 10, col(METAL), taper=0.15)
    elif kind == "kiosk":
        add_slab(m, geom, z - 0.1, z + height - 0.35, col(METAL))
        add_slab(m, geom.buffer(0.3, join_style="mitre"), z + height - 0.35, z + height - 0.2, col(METAL), bottom=True)
        add_slab(m, geom.buffer(-0.25), z + height - 0.2, z + height, col(METAL))
    elif kind == "panel":
        add_prism(m, c[0], c[1], 0.07, z - 0.1, z + 0.55, 4, col(METAL))
        add_slab(m, _rect(c, u, v, L, 0.16), z + 0.55, z + height, col(PALE), bottom=True)
    elif kind == "shelter":
        add_slab(m, _rect(c, u, v, L, S), z + height - 0.12, z + height, col(METAL), bottom=True)
        add_slab(m, _rect(c, u, v, L - 0.2, 0.04, (0, S / 2 - 0.1)), z + 0.12, z + height - 0.12, col(PALE), bottom=True)
        for o in (-L / 2 + 0.1, L / 2 - 0.1):
            add_prism(m, *(c + u * o + v * (S / 2 - 0.1)), 0.05, z - 0.1, z + height - 0.12, 4, col(METAL))


def metro_well(e):
    """Frame and outline of an entrance: street end T, unit vector u down the stairs, v across, run, well polygon."""
    T, B = np.asarray(e["top"]), np.asarray(e["bottom"])
    run = float(np.hypot(*(B - T)))
    u = (B - T) / max(run, 1e-6)
    v = np.array([-u[1], u[0]])
    L = run + metro.LANDING
    return T, u, v, run, L, _rect(T, u, v, L, metro.WIDTH, (L / 2, 0))


def add_plate(m: Mesh, shape, origin, u, z, thick, col):
    """A flat cut-out standing upright: `shape` is a polygon (holes allowed) drawn in a vertical plane,
    x along the unit vector u from `origin`, y up from altitude z. Both faces and the cut edges."""
    u = np.asarray(u, float)
    n = np.array([u[1], -u[0]])
    lift = lambda p, side: np.column_stack([origin[0] + u[0] * p[:, 0] + n[0] * side * thick / 2,
                                            origin[1] + u[1] * p[:, 0] + n[1] * side * thick / 2, z + p[:, 1]])
    for poly in _polys(shape):
        poly = orient(poly, 1.0)
        verts, tri = _triangulate(poly)
        if not len(tri):
            continue
        tri = np.asarray(tri).reshape(-1, 3)
        zero = np.zeros((len(verts), 2))
        m.add(lift(verts, 1), (n[0], n[1], 0), col, zero, (0, 0), tri.ravel())
        m.add(lift(verts, -1), (-n[0], -n[1], 0), col, zero, (0, 0), tri[:, ::-1].ravel())
        for ring in [poly.exterior, *poly.interiors]:
            r = np.asarray(ring.coords)[:-1]
            d = np.roll(r, -1, axis=0) - r
            L = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)
            e2 = np.column_stack([d[:, 1] / L, -d[:, 0] / L])           # outward in the plane of the drawing
            nrm = np.column_stack([u[0] * e2[:, 0], u[1] * e2[:, 0], e2[:, 1]])
            a, b2 = lift(r, 1), lift(r, -1)
            k = len(r); i = np.arange(k); j = (i + 1) % k
            pos = np.concatenate([a[i], a[j], b2[j], b2[i]]).reshape(4, k, 3).transpose(1, 0, 2).reshape(-1, 3)
            quad = (np.arange(k)[:, None] * 4 + np.array([0, 3, 2, 0, 2, 1])).ravel()
            m.add(pos, np.repeat(nrm, 4, axis=0), col, np.zeros((4 * k, 2)), (0, 0), quad)


def _bezier(p, n=14):
    from math import comb
    p = np.asarray(p, float)
    k = len(p) - 1
    t = np.linspace(0, 1, n)[:, None]
    return sum(comb(k, i) * (1 - t) ** (k - i) * t ** i * p[i] for i in range(k + 1))


def _stem(ctrl, w0, w1, n=14):
    """A curved stem as a polygon: a Bézier centre line that thins from w0 to w1."""
    c = _bezier(ctrl, n)
    d = np.gradient(c, axis=0)
    d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
    nrm = np.column_stack([-d[:, 1], d[:, 0]]) * np.linspace(w0, w1, n)[:, None] / 2
    return Polygon(np.concatenate([c + nrm, (c - nrm)[::-1]])).buffer(0)


def _bud(cx, cy, a, b, n=14, point=0.0):
    """An egg: half-width a, half-height b, drawn out to a tip at the top (point > 0) or bottom (point < 0)."""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    y = np.sin(t)
    x = np.cos(t) * (1 - 0.35 * np.abs(point) * (np.sign(point) * y + 1) / 2 * 2)
    return Polygon(np.column_stack([cx + a * x, cy + b * y]))


DARK = 28  # COLOR_0 alpha: dark paint


def _plain_surround(m: Mesh, e, z, col):
    """The ordinary entrance: a railing of upright bars on three sides and, beside the open end, a mast
    carrying a yellow disc with an M. Drawn from scratch as a type, not a survey of any one entrance."""
    T, u, v, run, L, _ = metro_well(e)
    e_off, zb = metro.WIDTH / 2 + 0.075, z + 0.14
    box = shapely.geometry.box
    for o, d, length in [(T + v * e_off, u, L + 0.15), (T - v * e_off, u, L + 0.15), (T + u * (L + 0.075) - v * e_off, v, 2 * e_off)]:
        bays = max(1, int(round(length / 1.3)))
        for k in range(bays + 1):
            p = o + d * k * length / bays
            add_prism(m, p[0], p[1], 0.04, zb, zb + 1.1, 5, col(METAL))
        n = max(2, int(round(length / 0.16)))
        bars = [box(0, 0.08, length, 0.13), box(0, 0.95, length, 1.02)] + [box(x - 0.012, 0.1, x + 0.012, 1.0) for x in np.linspace(0, length, n + 1)[1:-1]]
        add_plate(m, shapely.union_all(bars), o, d, zb, 0.03, col(METAL))
    p = T - u * 0.35 + v * (e_off + 0.05)
    add_prism(m, p[0], p[1], 0.07, z, z + 3.1, 6, col(METAL), taper=0.8)
    disc = shapely.geometry.Point(0, 3.5).buffer(0.46, 10)
    letter = Polygon([(-.24, -.2), (-.24, .2), (-.12, .2), (0, 0), (.12, .2), (.24, .2), (.24, -.2), (.14, -.2), (.14, .04), (0, -.16), (-.14, .04), (-.14, -.2)])
    add_plate(m, disc.buffer(0.06).difference(disc), p, v, z, 0.07, col(METAL))
    add_plate(m, disc, p, v, z, 0.05, col(SIGN))
    add_plate(m, shapely.affinity.translate(letter, 0, 3.5), p, v, z, 0.08, col(DARK))


def add_metro(m: Mesh, e, z, hsh):
    """An entrance in the manner of the Art Nouveau cast-iron surrounds of the Paris métro: a railing of
    leaf-shaped shields in arched frames, and two tall plant stems at the open end that bend over to carry
    red lamps and hold an enamel sign between them. Built from flat cut-out plates, like paper silhouettes.
    It is an evocation drawn from scratch, not a survey of any real entrance, and the sign has no lettering."""
    T, u, v, run, L, _ = metro_well(e)
    W, D = metro.WIDTH, e["depth"]
    col = lambda mat: (CLASS_TREE, hsh[0], hsh[1], mat)
    n = max(6, int(round(D / 0.3)))
    for i in range(n):  # each tread is a block standing on the bottom of the well
        add_slab(m, _rect(T, u, v, run / n, W, ((i + 0.5) * run / n, 0)), z - D - 0.3, z - (i + 1) * D / n, col(PALE))
    add_slab(m, _rect(T, u, v, L - run, W, (run + (L - run) / 2, 0)), z - D - 0.3, z - D, col(PALE))
    # the sides of the well are blocks set just outside it; their inner faces are what is seen, and their
    # tops stand a little proud of the pavement as the stone base of the railing
    e_off = W / 2 + 0.075
    for p in [_rect(T, u, v, L + 0.3, 0.15, (L / 2 + 0.15, s * e_off)) for s in (-1, 1)] + [_rect(T, u, v, 0.15, W, (L + 0.075, 0))]:
        add_slab(m, p, z - D - 0.3, z + 0.14, col(PALE))
    if not e.get("guimard"):
        return _plain_surround(m, e, z, col)
    # railing: along each of the three closed sides, posts with a shield in an arched frame between them
    zb = z + 0.14
    shield = _bud(0, 0.50, 0.25, 0.36, 16, point=0.9)
    frame = _bud(0, 0.50, 0.36, 0.47, 18, point=0.6)
    frame = frame.difference(shapely.affinity.scale(frame, 0.84, 0.88, origin=(0, 0.50)))
    runs = [(T + v * e_off, u, L + 0.15), (T - v * e_off, u, L + 0.15), (T + u * (L + 0.075) - v * e_off, v, 2 * e_off)]
    for o, d, length in runs:
        bays = max(1, int(round(length / 0.85)))
        w = length / bays
        for k in range(bays + 1):
            p = o + d * k * w
            add_prism(m, p[0], p[1], 0.045, zb, zb + 1.08, 5, col(METAL), taper=0.7)
            add_prism(m, p[0], p[1], 0.03, zb + 1.08, zb + 1.2, 5, col(METAL), taper=2.0)
        sx = min(1.0, (w - 0.12) / 0.72)
        for k in range(bays):
            c = o + d * (k + 0.5) * w
            add_plate(m, shapely.affinity.scale(frame, sx, 1, origin=(0, 0)), c, d, zb, 0.035, col(METAL))
            add_plate(m, shapely.affinity.scale(shield, sx, 1, origin=(0, 0)), c, d, zb, 0.05, col(METAL))
        add_slab(m, _rect(o + d * length / 2, d, np.array([-d[1], d[0]]), length, 0.05), zb + 0.02, zb + 0.07, col(METAL), bottom=True)
    # the portal at the open end, drawn in the plane across the stairs (x = across, from the centre line)
    h = e_off
    parts, lamps = [], []
    for s in (-1, 1):
        flip = lambda g: shapely.affinity.scale(g, s, 1, origin=(0, 0))
        parts.append(flip(_stem([(h, 0.0), (h + 0.42, 1.5), (h + 0.38, 3.1), (h - 0.05, 3.95), (h - 0.62, 3.9), (h - 0.60, 3.45)], 0.20, 0.06, 18)))
        parts.append(flip(_stem([(h + 0.02, 0.1), (h - 0.30, 1.4), (h - 0.05, 2.5), (h - 0.50, 2.95)], 0.10, 0.05, 12)))  # inner tendril to the sign
        parts.append(flip(_bud(h - 0.60, 3.47, 0.15, 0.10, 10)))                                               # the calyx over the lamp
        lamps.append(flip(_bud(h - 0.60, 3.27, 0.12, 0.17, 12, point=-0.9)))
    sign = _bud(0, 2.95, h - 0.42, 0.26, 20)
    parts.append(sign.buffer(0.07).difference(sign.buffer(-0.01)))
    add_plate(m, shapely.union_all(parts), T, v, zb - 0.14, 0.07, col(METAL))
    add_plate(m, sign, T, v, zb - 0.14, 0.05, col(SIGN))
    for g in lamps:
        add_plate(m, g, T, v, zb - 0.14, 0.16, col(RED_LAMP))


def furniture_solids(kind, geom, radius, to_road):
    """What the player walks into: ('post', x, y, r) or ('ring', polygon)."""
    if geom.geom_type == "Point":
        return [("post", geom.x, geom.y, radius)]
    if kind == "lawn_edge":         # stepped over
        return []
    if kind == "railing":
        return [("ring", p) for line in getattr(geom, "geoms", [geom]) for p in _polys(line.simplify(0.05).buffer(0.04, cap_style="flat"))]
    if kind == "column":
        c = geom.centroid
        return [("post", c.x, c.y, float(np.sqrt(geom.area / np.pi)))]
    if kind == "shelter":  # the roof is walked under; only the back wall stops the player
        away = -np.asarray(to_road, float)
        c, u, v, L, S = _frame(geom.minimum_rotated_rectangle, away / max(np.hypot(*away), 1e-6))
        return [("ring", _rect(c, u, v, L - 0.2, 0.08, (0, S / 2 - 0.1)))]
    return [("ring", geom.minimum_rotated_rectangle if kind in ("bench", "panel") else geom)]


def _facets(smooth, ox, oy):
    """The ground everything stands on: the smooth ground model read at the corners of SUB squares, each
    square two flat triangles. Road, pavement, kerbs and whatever stands on them are cut on the same
    triangles, so they meet exactly. Draped on the smooth model instead, a large triangle of road cut
    under the pavement beside it wherever the ground curves, and the wall showed through the gap."""
    def z(x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        u, v = (x - ox) / SUB, (y - oy) / SUB
        i, j = np.floor(u), np.floor(v)
        fx, fy, X, Y = u - i, v - j, ox + i * SUB, oy + j * SUB
        z00, z10, z01, z11 = smooth(X, Y), smooth(X + SUB, Y), smooth(X, Y + SUB), smooth(X + SUB, Y + SUB)
        return np.where(fx + fy <= 1.0, z00 + fx * (z10 - z00) + fy * (z01 - z00), z11 + (1 - fx) * (z01 - z11) + (1 - fy) * (z10 - z11))
    return z


GROUND = SIDES / "_ground.npz"


def _is_map(name: str) -> bool:
    """Whether the area `name` is a map of parts (its config names `parts`)."""
    f = area_cfg.AREAS / f"{name}.yaml"
    return f.exists() and bool((yaml.safe_load(f.read_text()) or {}).get("parts"))


def _one_ground(own, outline, ox, oy):
    """The street sheet at the corners of the ground's squares, the same for every area on the city's grid.

    An arrondissement is built 100 m past its outline, and so is its neighbour: where they overlap each has its
    own sheet, measured from its own share of the survey, and the two differ by centimetres in the open and by
    decimetres near the end of either's ground. A map takes each cell from one of them, so along the cell edges
    where the owner changes the ground would step. So the city has one sheet: inside an arrondissement's
    outline, that arrondissement's. Each area writes its own sheet beside its cells (_ground.npz: the corners
    of the SUB squares, which are the city's, which of them lie inside its outline and which on its ground), and
    draws its margin on the sheets its neighbours have written; past every outline built so far, on the sheet of
    the first area, by name, that reaches there. Returns (the sheet at such corners, {neighbour: the state of
    its sheet that was read}): a neighbour built or changed since is a reason to export this area again, and
    the map says so (compose.py)."""
    import hashlib
    x0, y0, x1, y1 = grid.build_area().bounds
    i0, j0 = int(np.floor((x0 - ox) / SUB)) - 2, int(np.floor((y0 - oy) / SUB)) - 2
    ni, nj = int(np.ceil((x1 - ox) / SUB)) + 3 - i0, int(np.ceil((y1 - oy) / SUB)) + 3 - j0
    gx, gy = np.meshgrid(ox + (i0 + np.arange(ni)) * SUB, oy + (j0 + np.arange(nj)) * SUB)
    z = np.asarray(own(gx, gy), np.float32)               # as it is written: every area reads the same numbers
    inside, within = shapely.contains_xy(outline, gx, gy), shapely.contains_xy(grid.build_area(), gx, gy)
    state = hashlib.sha1(np.array([i0, j0, ni, nj]).tobytes() + np.packbits(inside).tobytes() + np.packbits(within).tobytes() + z[inside | within].tobytes()).hexdigest()[:16]
    SIDES.mkdir(parents=True, exist_ok=True)
    if not GROUND.exists() or str(np.load(GROUND)["state"]) != state:
        np.savez(GROUND, i0=i0, j0=j0, z=z, inside=inside, within=within, state=state)
    z, used, taken = z.astype(float), {}, inside.copy()
    others = []
    for f in sorted(OUT.parent.parent.glob("*/out/sides/_ground.npz")):   # in the order of their names
        name = f.parent.parent.parent.name
        if _is_map(name):                                 # a map is never exported: a sheet in its folder is a stray (E20)
            continue
        d = np.load(f)
        a0, b0 = int(d["i0"]), int(d["j0"])
        ia, ib = max(i0, a0), min(i0 + ni, a0 + d["z"].shape[1])
        ja, jb = max(j0, b0), min(j0 + nj, b0 + d["z"].shape[0])
        if name != area_cfg.NAME and ia < ib and ja < jb and "within" in d:
            others.append((name, d, (slice(ja - j0, jb - j0), slice(ia - i0, ib - i0)), (slice(ja - b0, jb - b0), slice(ia - a0, ib - a0))))

    def read(name, d, mine, their, take):
        if take.any():
            z[mine] = np.where(take, d["z"][their], z[mine])
            used[name] = str(d["state"])
    for name, d, mine, their in others:
        # a corner inside their outline is theirs; one that both outlines claim goes by the names' order
        take = d["inside"][their] & (~taken[mine] | (inside[mine] & (name < area_cfg.NAME)))
        read(name, d, mine, their, take)
        taken[mine] |= take
    # a corner inside no outline built so far (the ground past the edge of the map): the first area, by name, that reaches it
    for name, d, mine, their in others:
        take = ~taken[mine] & d["within"][their] & ~(within[mine] & (area_cfg.NAME < name))
        read(name, d, mine, their, take)
        taken[mine] |= take

    def at(X, Y):
        i = np.rint((np.asarray(X, float) - ox) / SUB).astype(int) - i0
        j = np.rint((np.asarray(Y, float) - oy) / SUB).astype(int) - j0
        ok = (i >= 0) & (i < ni) & (j >= 0) & (j < nj)
        return np.where(ok, z[np.clip(j, 0, nj - 1), np.clip(i, 0, ni - 1)], own(X, Y))
    return at, used


def _each_poly(g, op):
    """`op` applied to each polygon of `g` by itself; the results kept side by side, as one shape, without a union."""
    out = [q for p in _polys(g) for q in _polys(op(p))]
    return shapely.MultiPolygon(out) if len(out) > 1 else out[0] if out else Polygon()


def _joined(polys):
    """The polygons with those that overlap or touch made one, each group by itself (a union of all would node every
    quay of a river against every other)."""
    polys = [p for p in polys if not p.is_empty]
    if not polys:
        return Polygon()
    tree = shapely.STRtree(polys)
    seen, out = set(), []
    for i in range(len(polys)):
        if i in seen:
            continue
        group, todo = {i}, [i]
        while todo:
            j = todo.pop()
            for k in tree.query(polys[j], predicate="intersects"):
                if int(k) not in group:
                    group.add(int(k)); todo.append(int(k))
        seen |= group
        out += _polys(polys[i] if len(group) == 1 else shapely.union_all([polys[k] for k in sorted(group)]))
    return shapely.MultiPolygon(out) if len(out) > 1 else out[0]


def _closed(g, r):
    """`g` closed by `r` (out and back in, mitred): each group of its polygons that lie within 2r of one another by
    itself, and each corner given back where it was. Buffered all at once, a river's quays came back some microns off
    everywhere whenever one of them changed, and every cell along the river was made again a float's last bit
    differently; so did a long quay's corners whenever its own other end changed."""
    from scipy.spatial import cKDTree
    parts = _polys(g)
    if not parts:
        return g
    up = list(range(len(parts)))

    def top(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    a_, b_ = shapely.STRtree(parts).query(parts, predicate="dwithin", distance=2 * r)
    for i, j in zip(a_, b_):
        up[top(i)] = top(j)
    groups = {}
    for i in range(len(parts)):
        groups.setdefault(top(i), []).append(parts[i])
    old = shapely.get_coordinates(g)
    tree = cKDTree(old)

    def put(c):                                           # a corner within 0.1 mm of one of `g` is that corner, to the bit
        d, i = tree.query(c, distance_upper_bound=1e-4)
        hit, c = np.isfinite(d), c.copy()
        c[hit] = old[i[hit]]
        return c
    out = [shapely.transform(shapely.union_all(grp).buffer(r, join_style="mitre").buffer(-r, join_style="mitre"), put) for grp in groups.values()]
    return shapely.union_all(out)


def _on_corners(fn, geom, ox, oy):
    """`fn` read once at the corners of the ground's squares over `geom`, for _facets, which asks for nothing else."""
    x0, y0, x1, y1 = geom.bounds
    i0, j0 = int(np.floor((x0 - ox) / SUB)) - 1, int(np.floor((y0 - oy) / SUB)) - 1
    ni, nj = int(np.ceil((x1 - ox) / SUB)) + 2 - i0, int(np.ceil((y1 - oy) / SUB)) + 2 - j0
    gx, gy = np.meshgrid(ox + (i0 + np.arange(ni)) * SUB, oy + (j0 + np.arange(nj)) * SUB)
    z = np.asarray(fn(gx, gy), float)

    def at(X, Y):
        i = np.clip(np.rint((np.asarray(X, float) - ox) / SUB).astype(int) - i0, 0, ni - 1)
        j = np.clip(np.rint((np.asarray(Y, float) - oy) / SUB).astype(int) - j0, 0, nj - 1)
        return z[j, i]
    return at


def _where_each(lines, test, step=2.0, normals=False):
    """`_where` read segment by segment: each straight segment of each line sampled from its own two ends, so that
    where a stretch is cut depends on that segment alone. Read along the whole line, the samples sat where the line's
    start and length put them: a river's quay is one ring kilometres long, and a change at one end of it moved every
    cut of its faces and walls by up to a stride at the other. With `normals`, `test` is also given the unit normal of
    each sample's segment (its right-hand side)."""
    out = []
    for ln in _each_line(lines):
        c = np.asarray(ln.coords)[:, :2]
        if len(c) < 2:
            continue
        d = c[1:] - c[:-1]
        L = np.hypot(d[:, 0], d[:, 1])
        n = np.maximum(2, np.ceil(L / step).astype(int) + 1)
        t = np.concatenate([np.linspace(0.0, 1.0, k) for k in n])
        seg = np.repeat(np.arange(len(L)), n)
        p = c[seg] + d[seg] * t[:, None]
        if normals:
            u = d / np.maximum(L, 1e-9)[:, None]
            ok_all = np.asarray(test(p[:, 0], p[:, 1], u[seg, 1], -u[seg, 0]), bool)
        else:
            ok_all = np.asarray(test(p[:, 0], p[:, 1]), bool)
        run, o = [], 0
        for i, k in enumerate(n):
            ok, a_, b_ = ok_all[o:o + k], c[i], c[i + 1]
            o += k
            s = np.linspace(0.0, L[i], k)
            at = lambda u, a_=a_, i=i: tuple(c[i]) if u <= 0.0 else tuple(c[i + 1]) if u >= L[i] else tuple(a_ + d[i] * (u / L[i]))
            q = 0
            while q < k:
                j = q
                while ok[q] and j + 1 < k and ok[j + 1]:
                    j += 1
                if ok[q]:
                    a = (s[q] + s[q - 1]) / 2 if q else 0.0
                    b = (s[j] + s[j + 1]) / 2 if j + 1 < k else L[i]
                    if q == 0 and run and run[-1] == at(0.0):       # going on from the segment before, through its end
                        run.append(at(b))
                    else:
                        if len(run) > 1:
                            out.append(run)
                        run = [at(a), at(b)]
                    if j + 1 < k:                                   # stops inside the segment
                        out.append(run)
                        run = []
                q = j + 1
        if len(run) > 1:
            out.append(run)
    out = [LineString(r) for r in out if LineString(r).length > 0.05]
    return shapely.MultiLineString(out) if out else LineString()


def _where(lines, test, step=2.0, dissolve=True):
    """The stretches of `lines` where `test` (of Lambert-93 points) holds, read every `step` m."""
    out = []
    for ln in _each_line(lines):
        n = max(2, int(np.ceil(ln.length / step)) + 1)
        s = np.linspace(0.0, ln.length, n)
        p = shapely.get_coordinates(shapely.line_interpolate_point(ln, s))
        ok, k = np.asarray(test(p[:, 0], p[:, 1]), bool), 0
        while k < n:
            j = k
            while ok[k] and j + 1 < n and ok[j + 1]:
                j += 1
            if ok[k]:
                a, b = ((s[k] + s[k - 1]) / 2 if k else 0.0), ((s[j] + s[j + 1]) / 2 if j + 1 < n else ln.length)
                if b - a > 0.05:
                    out.append(shapely.ops.substring(ln, a, b))
            k = j + 1
    if not dissolve:
        return shapely.MultiLineString([q for o in out for q in _each_line(o)]) if out else LineString()
    return shapely.union_all(out) if out else LineString()


def _lines_each(g, op):
    """`op` applied to each line of `g` by itself, the results kept as so many lines: no union of them, which would node
    every line of a river against every other and give back a wall a kilometre off cut and turned a hair differently."""
    out = [q for ln in _each_line(g) for q in _each_line(op(ln))]
    return shapely.MultiLineString(out) if out else LineString()


def _deck_walls(walk: dict, ground: float, z0: float, closed, zfun) -> dict:
    """A bridge's walk (landmarks._walk) with its sides shut wherever the drawn ground beside them falls away. The
    landmarks step opens an edge where the survey's ground model beside it comes within WALK_OPEN of the deck, and that
    model runs across a river at about the height of its bridges: so the sides of a span over the water, or over a lower
    quay, were left open, and so was a deck that stands higher than the drawn street beside it (a bridgehead, a landing
    beside its steps), and the walker who pushed at one stood a storey down, in the river or on the quay. Here an edge
    is shut too where what lies 0.6 m beyond it is `closed` (the water, the railway's land) or drawn more than WALL_FROM
    under the deck (`zfun`: the drawn ground, the lower quays' sheet over them), each such stretch run on half a metre
    either way along its edge; an edge the landmarks step shut stays shut, and nothing is opened."""
    pieces = walk["pieces"]
    shapes = [Polygon(p["ring"]) for p in pieces]
    whole = shapely.union_all([g.buffer(0.02, join_style="mitre") for g in shapes]).buffer(-0.02, join_style="mitre").simplify(0.01)
    old = shapely.union_all([LineString(w) for w in walk["walls"]] or [LineString()]).buffer(0.05)
    shapely.prepare(old)
    shapely.prepare(closed)

    def height(x, y):
        for p, g in zip(pieces, shapes):
            if g.buffer(0.15).contains(Point(x, y)):
                pr = np.array(p["profile"])
                return float(np.interp((x - p["o"][0]) * p["u"][0] + (y - p["o"][1]) * p["u"][1], pr[:, 0], pr[:, 1]))
        return None

    walls = []
    for poly in getattr(whole, "geoms", [whole]):
        for ring in [poly.exterior, *poly.interiors]:
            c = np.asarray(ring.coords)
            for p0, p1 in zip(c[:-1], c[1:]):
                d = p1 - p0
                ln = float(np.hypot(*d))
                if ln < 1e-6:
                    continue
                nrm = np.array([d[1], -d[0]]) / ln
                if whole.contains(Point(*(p0 + d / 2 + nrm * 0.1))):
                    nrm = -nrm
                k = max(1, int(np.ceil(ln / 0.5)))
                mids = [p0 + d * (i + 0.5) / k for i in range(k)]
                was = [old.contains(Point(*m)) for m in mids]
                falls = []
                for m in mids:
                    zs, out = height(*(m - nrm * 0.05)), m + nrm * 0.6
                    falls.append(shapely.contains_xy(closed, *out) or
                                 (zs is not None and zs + ground - z0 - float(zfun(np.array([out[0]]), np.array([out[1]]))[0]) > WALL_FROM))
                shut = [was[i] or any(falls[max(0, i - 1):i + 2]) for i in range(k)]
                i = 0
                while i < k:                               # runs of shut bits, each one wall line
                    if not shut[i]:
                        i += 1
                        continue
                    j = i
                    while j < k and shut[j]:
                        j += 1
                    walls.append([[float(v) for v in p0 + d * i / k], [float(v) for v in p0 + d * j / k]])
                    i = j
    out = {**walk, "walls": walls}
    solid = [g for p, g in zip(pieces, shapes) if p.get("solid")]
    if solid:                                             # as landmarks._walk: the sides of a filled ramp are walls on both levels
        S = shapely.union_all([g.buffer(0.02, join_style="mitre") for g in solid]).buffer(-0.02, join_style="mitre")
        out["walls_both"] = [k for k, w_ in enumerate(walls) if S.buffer(0.3).contains(LineString(w_).centroid)]
    return out


def _low_walk(quays, joins_, heads_, flights, top_ends):
    """Where the walker stands on the lower quays' level (`low` in collision.json): the quays and the joins, 5 cm past
    the wall, drawn to 5 cm (the walker who leans on the wall from the street stands 0.3 m off it, collision.ts, and
    the wall is drawn to 0.15 m of the quay's edge; 0.2 m past it, drawn to 0.15 m, the outline took in the walker
    against the parapet, who stood on the quay a storey down for as long as they leaned there); not beside a flight,
    whose sides are walls of its own, and the hand's breadth past them would let the walker who brushes one from the
    street drop onto the quay; nor before the top of a stairway: one steps from the street straight onto its treads."""
    q = shapely.union_all([quays, joins_])
    return (q.buffer(0.05, join_style="mitre").simplify(0.05).difference(heads_)
            .difference(flights.buffer(0.6, join_style="mitre").difference(q)).difference(top_ends.difference(flights)))


def _local(g, step_min=1.5):
    """Lines joined where they meet end to end, the bits shorter than `step_min` left out, each turned its own way
    round (normalized) and the lot in a fixed order: a line drawn from it depends on that line alone."""
    lines = [ln for ln in _each_line(shapely.line_merge(shapely.MultiLineString(_each_line(g)))) if ln.length > step_min] if _each_line(g) else []
    lines = sorted((shapely.normalize(ln) for ln in lines), key=lambda ln: ln.coords[0])
    return shapely.MultiLineString(lines) if lines else LineString()


FOOTING = 2.5         # m under its lowest deck level: a bridge model's solid that reaches this far down stands on the ground below


def _footings(lm, zground=None, z0=0.0) -> list:
    """The plan of what a bridge's hand model stands on the ground below its deck with (Lambert-93): its abutments, piers
    and wing walls, every box, and every stretch of a ribbon, whose foot reaches FOOTING under the lowest level of its deck
    (its ground's level when it has no deck to walk). Not the whole plan of an arch: under its crown the quay runs on, and
    the quay's face there is the only wall between it and the street's sheet."""
    deck = min((z_ for pc in (lm.get("walk") or {}).get("pieces", []) for _, z_ in pc["profile"]), default=0.0)
    out = []
    for h in lm.get("hand", []):
        if h["type"] == "box" and h["z"][0] <= deck - FOOTING:
            out.append(Polygon(h["ring"]).buffer(0))
        elif h["type"] == "ribbon":                       # only its stretches that are that low and stand on the ground
            L, R = h["left"], h["right"]                  # (`zground`, the drawn ground's level): an arch stands on it at
            for k in range(len(L) - 1):                   # its springings, and is open under the rest of its curve
                foot = min(L[k][2], L[k + 1][2], R[k][2], R[k + 1][2]) + h["dz"][0]
                if foot > deck - FOOTING:
                    continue
                q = Polygon([L[k][:2], L[k + 1][:2], R[k + 1][:2], R[k][:2]]).buffer(0)
                if zground is not None and not q.is_empty:
                    c = q.centroid
                    if foot + lm["ground"] - z0 > float(zground(c.x, c.y)) + 0.5:
                        continue
                out.append(q)
    return [g_ for g_ in out if not g_.is_empty]


def _facet_cuts(a, b, x0, y0):
    """Where the segment a-b crosses the edges of the ground triangles (a grid anchored at x0, y0): fractions of its length."""
    ts = [0.0, 1.0]
    for pa, pb in ((a[0] - x0, b[0] - x0), (a[1] - y0, b[1] - y0), (a[0] - x0 + a[1] - y0, b[0] - x0 + b[1] - y0)):
        lo, hi = sorted((pa, pb))
        if hi - lo > 1e-9:
            ts += [(k * SUB - pa) / (pb - pa) for k in range(int(np.ceil(lo / SUB)), int(np.floor(hi / SUB)) + 1)]
    ts = sorted(t for t in ts if 0.0 <= t <= 1.0)
    return [t for k, t in enumerate(ts) if k == 0 or t - ts[k - 1] > 1e-6]


def add_surface(m: Mesh, geom, box, cls, dz, zfun, alpha=255, hb=(0, 0)):
    """Lay a flat polygon class on the ground: cut on the ground's triangles, triangulate, lift by dz. `hb`: the colour's
    two middle bytes (a hand-laid paving's code and the angle of its joints, quays.marks)."""
    x0, y0, _, _ = box.bounds
    part = geom.intersection(box)
    if part.is_empty:
        return
    k = int(round(CELL / SUB))
    for i in range(k):
        strip = part.intersection(shapely.box(x0 + i * SUB, y0, x0 + (i + 1) * SUB, y0 + CELL))
        if strip.is_empty:
            continue
        for j in range(k):
            xa, ya, xb, yb = x0 + i * SUB, y0 + j * SUB, x0 + (i + 1) * SUB, y0 + (j + 1) * SUB
            square = strip.intersection(shapely.box(xa, ya, xb, yb))
            if square.is_empty:
                continue
            halves = [square.intersection(Polygon(t)) for t in (((xa, ya), (xb, ya), (xa, yb)), ((xb, ya), (xb, yb), (xa, yb)))]
            for p in (q for h in halves for q in _polys(h)):
                if p.area < 0.01:
                    continue
                verts, tri = _triangulate(p)
                if not len(tri):
                    continue
                pos = np.column_stack([verts, zfun(verts[:, 0], verts[:, 1]) + dz])
                m.add(pos, (0, 0, 1), (cls, hb[0], hb[1], alpha), verts, (0, 0), tri)


GATE_OVER = 0.9       # a lock gate stands this far above the upper water
QUAY_STEP = 2.0       # the top of a quay wall follows the ground every so many metres


def add_quay(m: Mesh, geom, box, level, zfun, water_all):
    """The wall from a stretch of water up to the ground round it, facing the water. No wall where the
    stretch meets more water (a gate stands there) or where the ground is not above it."""
    col = (CLASS_GROUND, 0, 0, 255)
    for p in _polys(geom):
        p = orient(p, 1.0)                                # water on the left of every ring
        for ring in [p.exterior, *p.interiors]:
            line = ring.intersection(box)
            ln = _lines(line)
            for part in getattr(ln, "geoms", [ln]):
                if part.is_empty or part.length < 0.05:
                    continue
                n = max(1, int(np.ceil(part.length / QUAY_STEP)))
                c = np.array([part.interpolate(t, normalized=True).coords[0] for t in np.linspace(0, 1, n + 1)])
                top = zfun(c[:, 0], c[:, 1]) + KERB
                for i in range(n):
                    a, b = c[i], c[i + 1]
                    L = float(np.hypot(*(b - a)))
                    if L < 1e-3 or max(top[i], top[i + 1]) <= level + 0.03:
                        continue
                    mid = shapely.Point((a + b) / 2)
                    out = np.array([(b[1] - a[1]) / L, -(b[0] - a[0]) / L])         # away from the water
                    if water_all.contains(shapely.Point(mid.x + out[0] * 0.6, mid.y + out[1] * 0.6)):
                        continue
                    m.add([(b[0], b[1], level), (a[0], a[1], level), (a[0], a[1], max(top[i], level)), (b[0], b[1], max(top[i + 1], level))],
                          (-out[0], -out[1], 0), col, np.zeros((4, 2)), (0, 0), [0, 1, 2, 0, 2, 3])


SHEET_JUMP = 0.5      # m: within one ground triangle, more than this between a segment's ends is a step from one sheet to another


def _sheet_cuts(a, b, ts, zfun):
    """The spans between `ts` (cuts of the segment a-b on the ground's triangles), each cut again where the drawn ground
    steps from one sheet to another (a lower quay's to the street's, the track bed's to the street's). Inside one
    triangle a sheet is flat, so a span whose two ends differ by more than SHEET_JUMP holds such a step: it is found
    by halving. Drawn across it, a kerb rose from the quay to the street in a long pale ribbon, up the wall's face."""
    out = []
    for t0, t1 in zip(ts[:-1], ts[1:]):
        za, zb = (float(zfun(*(a + (b - a) * t))) for t in (t0, t1))
        if abs(za - zb) <= SHEET_JUMP or (t1 - t0) * float(np.hypot(*(b - a))) < 0.02:
            out.append((t0, t1))
            continue
        lo, hi = t0, t1
        for _ in range(30):                               # to a millimetre on any segment
            mid = (lo + hi) / 2
            if abs(float(zfun(*(a + (b - a) * mid))) - za) <= SHEET_JUMP:
                lo = mid
            else:
                hi = mid
        out += [(t0, lo), (hi, t1)] if lo - t0 > 1e-6 and t1 - hi > 1e-6 else [(t0, t1)]
    return out


def _on_side(zfun, a, b, t0, t1):
    """The ground at the two ends of a span of a-b, each read a hair inside the span: a span that ends at a step between
    two sheets keeps its own sheet's height at that end."""
    eps = min(1e-4, (t1 - t0) / 4)
    c, e = a + (b - a) * (t0 + eps), a + (b - a) * (t1 - eps)
    d0, d1 = a + (b - a) * t0, a + (b - a) * t1
    zc, ze = float(zfun(*c)), float(zfun(*e))
    # the sheet is flat inside a triangle: carry each read back to the very end of the span
    zm0, zm1 = float(zfun(*d0)), float(zfun(*d1))
    return (zm0 if abs(zm0 - zc) <= SHEET_JUMP else zc), (zm1 if abs(zm1 - ze) <= SHEET_JUMP else ze)


def add_kerbs(m: Mesh, roadway, box, zfun):
    """Vertical kerb faces along the roadway outline, facing the roadway."""
    part = roadway.intersection(box)
    x0, y0 = box.bounds[:2]
    edge = box.boundary.buffer(0.01)
    for p in _polys(part):
        p = orient(p, 1.0)
        for ring in [p.exterior, *p.interiors]:
            v = np.asarray(ring.coords)
            for a, b in zip(v[:-1], v[1:]):
                L = float(np.hypot(*(b - a)))
                if L < 0.05 or shapely.LineString([a, b]).within(edge):
                    continue  # the cell border is a cut, not a kerb
                nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L  # left of travel = into the roadway
                ts = _facet_cuts(a, b, x0, y0)                  # the kerb bends where the ground does
                for t0, t1 in _sheet_cuts(a, b, ts, zfun):
                    c, e = a + (b - a) * t0, a + (b - a) * t1
                    zc, ze = _on_side(zfun, a, b, t0, t1)
                    pos = [(e[0], e[1], ze), (c[0], c[1], zc), (c[0], c[1], zc + KERB), (e[0], e[1], ze + KERB)]
                    m.add(pos, (nx, ny, 0), (CLASS_KERB, 0, 0, 255), [(L * (1 - t1), 0), (L * (1 - t0), 0), (L * (1 - t0), KERB), (L * (1 - t1), KERB)], (L, KERB),
                          [0, 1, 2, 0, 2, 3])


# ---------------------------------------------------------------- GLB

def write_glb(path, pos, nrm, col, uv0, uv1, idx, extras):
    """Minimal GLB 2.0 writer: one mesh, one primitive. `pos` is already in the glTF frame."""
    pos = pos.astype(np.float32); nrm = nrm.astype(np.float32)
    uv0 = np.ascontiguousarray(uv0, np.float32); uv1 = np.ascontiguousarray(uv1, np.float32)
    col = np.ascontiguousarray(col, np.uint8)
    blobs, views, accs = [], [], []

    def push(arr, target, ctype, typ, normalized=False, minmax=False):
        raw = arr.tobytes()
        off = sum(len(b) for b in blobs)
        blobs.append(raw + b"\0" * (-len(raw) % 4))
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(raw), "target": target})
        a = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(arr), "type": typ}
        if normalized:
            a["normalized"] = True
        if minmax:
            a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        accs.append(a)
        return len(accs) - 1

    attrs = {"POSITION": push(pos, 34962, 5126, "VEC3", minmax=True), "NORMAL": push(nrm, 34962, 5126, "VEC3"),
             "COLOR_0": push(col, 34962, 5121, "VEC4", normalized=True),
             "TEXCOORD_0": push(uv0, 34962, 5126, "VEC2"), "TEXCOORD_1": push(uv1, 34962, 5126, "VEC2")}
    ind = push(idx.astype(np.uint32), 34963, 5125, "SCALAR")
    binary = b"".join(blobs)
    doc = {"asset": {"version": "2.0", "generator": "popincourt-pipeline"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"mesh": 0, "name": extras["name"]}],
           "meshes": [{"name": extras["name"], "primitives": [{"attributes": attrs, "indices": ind, "mode": 4}]}],
           "buffers": [{"byteLength": len(binary)}], "bufferViews": views, "accessors": accs, "extras": extras}
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binary)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(binary), 0x004E4942)); f.write(binary)


def meshopt(src, dst):
    """EXT_meshopt_compression through gltfpack (from web/node_modules). Attributes are kept as floats."""
    exe = ROOT / "web" / "node_modules" / ".bin" / "gltfpack"
    # written beside it and moved into place, never over it: a map holds the parts' meshes as hard links (compose.py),
    # and a file written in place would change the map's mesh under it before the map is put together again
    dst = Path(dst)
    tmp = dst.with_name(f"{dst.stem}.{os.getpid()}.tmp.glb")
    subprocess.run([str(exe), "-i", str(src), "-o", str(tmp), "-cc", "-noq", "-kn", "-ke", "-kv"], check=True,
                   capture_output=True)
    os.replace(tmp, dst)


# ---------------------------------------------------------------- driver

# what the export counts and lists while it draws: a cell's share of each goes into its side file
TALLY = {"storeys": STOREYS, "fronts": READ_FRONTS, "shops": SHOP_PLACED, "signs": SIGNS, "blinds": BLINDS, "plaques": PLAQUES, "foot": FOOT, "roof": ROOF_DETAIL,
         "hand": shopfronts.DRAWN}
LISTS = {"shops": SHOP_AT, "lights": LIGHTS, "fronts": FRONTS, "steep": STEEP, "blind": BLIND_AT, "plaque": PLAQUE_AT, "hand": shopfronts.AT, "hand_miss": shopfronts.MISS}
_ONE = None


def _one(key):
    return _ONE(key)


def _each(one, keys: list) -> list:
    """`one` of every cell, in the order of `keys`. The cells are made side by side, each in a copy of this process
    that has the whole area ready in it (EXPORT_WORKERS=1: one after the other, in this one)."""
    n = int(os.environ.get("EXPORT_WORKERS", 0)) or max(1, min(len(keys), (os.cpu_count() or 2) - 2))
    if n <= 1 or len(keys) < 2:
        return [one(k) for k in keys]
    global _ONE
    _ONE = one
    try:
        with multiprocessing.get_context("fork").Pool(n) as pool:
            return pool.map(_one, keys, chunksize=1)
    finally:
        _ONE = None


def _keep(f, text: str) -> None:
    """Write a file only when what it holds has changed: what is made from it then stands."""
    if not f.exists() or f.read_text() != text:
        gather.whole(f, text)                            # moved into place: never a half-written file, never through a map's link


def _keep_bytes(f, data: bytes) -> None:
    if not f.exists() or f.read_bytes() != data:
        gather.whole(f, data)


def _art_walls(b, shape, skip, era_of, read_fronts, brick_share, levels, profiles, zfun, zstreet, zlow, zbed, quays, zone,
               bank_faces, rail_faces, stretches, home, ox, oy, z0):
    """The walls as the layer of what is painted on them needs them (wallspans.py, graffiti_rule.py): the walls where
    graffiti goes by rule, each with its free spans, and every edge of every building's first ring with what is
    needed to set a spot or a hand work on it clear of the rule's windows and door. Nothing here is drawn: the layer
    is made by the `graffiti_rule` step, and a change to it never makes a cell again. `skip` holds the buildings that
    keep clean (a shop, a door, a front or a house drawn by hand, a school)."""
    from . import wallspans as ws
    rings_of = lambda g_: [orient(p, 1.0) for p in _polys(g_.simplify(0.05))]
    eave = lambda r: float(profiles[r.bid][0]) if r.bid in profiles else float(r.height)
    near_eave = {}
    for i_, r in enumerate(b.itertuples()):
        if not r.bid.startswith("landmark:"):
            near_eave[i_] = eave(r)

    def hs_of(r):
        """The bytes of a building's front, as `one` makes them (look.ts reads its bays and its door from them)."""
        hsh = zlib.crc32(r.bid.encode())
        era, second, first = era_of.get(r.bid, 0), (hsh >> 8) & 255, hsh & 255
        if era:
            pr = profiles.get(r.bid)
            st = _storeys(levels.get(r.bid), pr[0] if pr else r.height, pr[2] - pr[0] if pr else 0.0)
            second = (second & 15) | (st << 4)
        if era and r.bid in read_fronts:
            first = fronts.first_byte(first, era, read_fronts[r.bid])
        elif era in brick_share:
            first = fronts.first_byte(first, era, fronts.by_share(first, second, brick_share[era]))
        return (first, second, era)
    R = lambda v, k=3: round(float(v), k)
    walls, edges = [], []

    def wall(id_, kind, a_, t_, n_, L_, f0, f1, spans, cell_, street=None):
        walls.append({"id": id_, "kind": kind, "a": [R(a_[0]), R(a_[1])], "t": [R(t_[0], 5), R(t_[1], 5)], "n": [R(n_[0], 5), R(n_[1], 5)],
                      "len": R(L_), "foot": [R(f0), R(f1)], "spans": [[R(p) for p in sp[:4]] + [list(sp[4])] for sp in spans],
                      "street": street, "cell": [int(cell_[0]), int(cell_[1])]})
    # the foot of every edge, read off the ground in one call and not one point at a time (some 170 000 calls of `zfun` on
    # the 11th were most of this function's time): the same points in the same order as the loop below takes them
    rings, qx, qy = {}, [], []
    for i_, r in enumerate(b.itertuples()):
        if r.bid.startswith("landmark:"):
            continue
        rings[i_] = rings_of(r.geometry)[:1]
        for poly in rings[i_]:
            v = np.asarray(poly.exterior.coords)[:-1]
            if len(v) < 3:
                continue
            L = _runs(v)[0]
            for i in range(len(v)):
                if L[i] < 1.0:
                    continue
                a_, b_ = v[i], v[(i + 1) % len(v)]
                t_ = (b_ - a_) / L[i]
                n_ = np.array([t_[1], -t_[0]])
                for p_ in (a_ + n_ * 1.0, b_ + n_ * 1.0):
                    qx.append(p_[0])
                    qy.append(p_[1])
    feet = iter(np.asarray(zfun(np.array(qx, float), np.array(qy, float)), float).tolist()) if qx else iter(())
    for i_, r in enumerate(b.itertuples()):
        if r.bid.startswith("landmark:"):
            continue
        cell_ = (int(r.ix), int(r.iy))
        g = r.ground_z - z0
        E = near_eave[i_]
        hs = hs_of(r)
        first, second, era = hs
        church_ = CHURCH and r.bid == church.BID
        nowhere = r.ix == NOWHERE
        ol = _lines(shapely.clip_by_rect(shape[2], *(np.array(r.geometry.bounds) + [-1, -1, 1, 1])))
        stl = _lines(shapely.clip_by_rect(shape[3], *(np.array(r.geometry.bounds) + [-1, -1, 1, 1])))
        for ri, poly in enumerate(rings[i_]):
            v = np.asarray(poly.exterior.coords)[:-1]
            if len(v) < 3:
                continue
            L, off, tot, rid = _runs(v)
            H = float(np.floor(E * 8) / 8)
            gf = 3.7 if H >= 7.0 else min(H, 3.0)
            for i in range(len(v)):
                if L[i] < 1.0:
                    continue
                a_, b_ = v[i], v[(i + 1) % len(v)]
                t_ = (b_ - a_) / L[i]
                n_ = np.array([t_[1], -t_[0]])
                f0, f1 = next(feet) + KERB, next(feet) + KERB
                edges.append([a_[0], a_[1], b_[0], b_[1], i_, r.ix, r.iy, f0, f1, tot[i], off[i], H, gf, first, second, era,
                              1.0 if (r.bid in skip or church_) else 0.0, 1.0 if nowhere else 0.0])
                if church_ or nowhere:
                    continue
                mid = Point(*((a_ + b_) / 2))
                front = not ol.is_empty and mid.distance(ol) < 0.35
                street = front and not stl.is_empty and mid.distance(stl) < 0.35
                wid = f"{r.bid}:{ri}:{i}"
                if street and r.bid not in skip:
                    nb, w = _bays(float(tot[i]), H, hs, 3.2)
                    spans = []
                    for s0, s1, za, zb, which in ws.free_spans(float(tot[i]), nb, w, era, int(second % nb) if nb else -1, gf):
                        p0, p1 = max(s0, off[i]) - off[i], min(s1, off[i] + L[i]) - off[i]
                        if p1 - p0 > 0.3 and zb - za > 0.3:
                            spans.append((p0, p1, za, zb, which))
                    if spans:
                        wall(wid, "front", a_, t_, n_, L[i], f0, f1, spans, cell_, _street_of(np.array([mid.x, mid.y]), n_, t_))
                elif not front and L[i] >= 3.0 and E > 7.0:
                    # a party wall: bare where it stands over a lower neighbour
                    q = Point(mid.x + n_[0] * 0.6, mid.y + n_[1] * 0.6)
                    nbr = [int(k) for k in b.sindex.query(q.buffer(0.4)) if int(k) != i_]
                    if not nbr or any(k not in near_eave for k in nbr):
                        continue
                    ne = max(near_eave[k] for k in nbr) + float(max(b.ground_z.iloc[k] for k in nbr) - r.ground_z)
                    if E - ne >= 3.5 and ne <= 12.0:
                        wall(wid, "gable", a_, t_, n_, L[i], g, g, [(0.4, L[i] - 0.4, ne + 0.4, min(E - 0.5, ne + 5.5),
                                                                     ("throwup", "piece", "tag", "roller", "character"))], cell_)

    def faces(lines, zlo, zhi, side, kind, which, tag):
        for ln in _each_line(lines):
            c = np.asarray(ln.coords)[:, :2]
            for a_, b_ in zip(c[:-1], c[1:]):
                Ls = float(np.hypot(*(b_ - a_)))
                if Ls < 2.5:
                    continue
                t_ = (b_ - a_) / Ls
                n_ = np.array([t_[1], -t_[0]])
                m_ = (a_ + b_) / 2
                if not side.contains(Point(*(m_ + n_ * 0.8))):
                    if not side.contains(Point(*(m_ - n_ * 0.8))):
                        continue
                    a_, b_, t_, n_ = b_, a_, -t_, -n_
                lo_ = float(zlo(*(m_ + n_ * 0.8))) + KERB
                tall = float(zhi(*(m_ - n_ * 0.8))) + KERB - lo_
                if tall < 1.3:
                    continue
                k_ = home(int(np.floor((m_[0] - ox) / CELL)), int(np.floor((m_[1] - oy) / CELL)))
                if k_:
                    wall(f"{tag}:{a_[0]:.1f}:{a_[1]:.1f}", kind, a_, t_, n_, Ls, lo_, lo_, [(0.3, Ls - 0.3, 0.3, min(tall - 0.3, 4.5), which)], k_)
    if not quays.is_empty:
        faces(bank_faces, zlow, zstreet, quays, "quay", ("tag", "throwup", "piece", "stencil", "roller", "character", "buff"), "q")
    if not zone.is_empty:
        faces(rail_faces, zbed, zstreet, zone, "railway", ("tag", "throwup", "piece", "roller"), "r")
    # the walls of the water, seen from it: from its level up to the ground (the canal, the basins, the river where the
    # street stands straight over it); where a lower quay lies between, the drop is small and the quay's face takes it
    # (a fountain's basin or a chamber is no wall of the water; the river's walls are quay walls and keep their rates)
    river_ = shapely.union_all([water.shape(o) for o in water.load() if "seine" in str(o.get("name", "")).lower()] or [Polygon()]).buffer(30.0)
    for gw, lvl, wk in [(water.shape(o).simplify(0.4), float(o["level"]) - z0, "quay" if "seine" in str(o.get("name", "")).lower() else "canal")
                        for o in water.load() if o["area_m2"] >= 2000.0] + [(g_, l_, "quay" if river_.intersects(g_) else "canal") for g_, l_, _ in stretches]:
        for p in _polys(gw):
            ring = np.asarray(orient(p, 1.0).exterior.coords)
            for a_, b_ in zip(ring[:-1], ring[1:]):
                Ls = float(np.hypot(*(b_ - a_)))
                if Ls < 3.0:
                    continue
                t_ = (a_ - b_) / Ls                       # walked with the water on the right: the wall faces it
                n_ = np.array([t_[1], -t_[0]])
                m_ = (a_ + b_) / 2
                top = float(zfun(*(m_ - n_ * 0.6))) + KERB
                if top - lvl < 1.1:
                    continue
                k_ = home(int(np.floor((m_[0] - ox) / CELL)), int(np.floor((m_[1] - oy) / CELL)))
                if k_:
                    wall(f"c:{b_[0]:.1f}:{b_[1]:.1f}", wk, b_, t_, n_, Ls, lvl, lvl, [(0.3, Ls - 0.3, 0.25, min(top - lvl - 0.15, 3.5),
                                                                                       ("tag", "throwup", "piece", "roller", "character"))], k_)
    import io
    _keep(ws.WALLS, json.dumps({"origin": [ox, oy], "walls": walls}, separators=(",", ":")))
    buf = io.BytesIO()
    np.save(buf, np.asarray(edges, np.float64).reshape(-1, len(ws.EDGE_COLS)))
    _keep_bytes(ws.EDGES, buf.getvalue())
    return len(walls), len(edges)


# ---------------------------------------------------------------- what each cell is made from
#
# A cell is made from what the steps before the export left, through the preparation in `run`. Its fingerprint
# (`made_from` in `run`) is that of every value its own `one` reads, cut to the cell as `one` cuts it: the buildings,
# trees, furniture and places that are the cell's, every shape it draws clipped to its square, the ground's heights
# at the corners of its squares, and so on. A cell whose fingerprint is the one on record is not made again: what
# it would draw is what it drew. The record is out/sides/_made_from.json, beside the side files.
#
# The record also holds what every cell is made BY: the source of this module and of every module of the pipeline
# it may import, the libraries' versions, the area's config and frame. When any of those differs, or there is no
# record, or the last run stopped while writing, or `one` reads a value that `made_from` does not know of, every
# cell is made again. The slowest pieces of the preparation are kept on disk under the fingerprint of what they
# are made from (memo.py): the streets' ground classes, the parsed hand files.
#
# What it costs, on the 11th (242 cells, twelve cores): a full export 65 s, of which 45 getting the area ready
# (20 of them the ground classes) and 20 the cells; a gate, a door or a landmark changed, 22 s: 20 getting ready
# (what is left is mostly terrain.ground, the street life and the crossings), 2 to fingerprint every cell and
# make the few whose fingerprint changed.

MADE_FROM = SIDES / "_made_from.json"
# what `one` reads from the preparation: `made_from` covers each of these (a name `one` closes over that is not
# here means the fingerprint does not know of it, and every cell is made again until it does)
COVERED = {"alone", "arc", "arc_at", "arc_pois", "area", "b", "bands", "bank_faces", "deck_parapets", "deck_z", "bank_low", "bank_near", "bank_parapets", "bank_shore",
           "bank_under", "bank_walls", "boat_rows", "book_rows", "brick_share", "cells", "covers", "cut", "deck_at", "entrances", "era_of", "fu",
           "gables", "gates", "shutter_tagged", "ground", "hand_doors", "hand_fronts", "levelled", "levels", "life", "lit_at", "marks", "ox", "oy", "park_at", "park_rows", "pavement",
           "passage_clear", "pitches", "plain_road", "play_rows", "pois", "profiles", "quay_marks", "quays", "rail_faces", "rail_fences", "rail_mouths", "rail_near",
           "rail_parapets", "rail_piers", "rail_platforms", "rail_tracks", "rail_walls", "read_fronts", "roadway", "rows", "sh", "shape",
           "span_wet", "spans", "spread", "spread_low", "stair_at", "stair_shapes", "stair_z", "stock", "stood", "stretches", "tables", "tr",
           "tracks", "z0", "zbank", "zbed", "zfun", "zlow", "zmax", "zone", "zrim", "zstreet",
           "rings", "wall_bits"}             # these two are helpers of `run`, code and the origin


def _record() -> dict:
    try:
        return json.loads(MADE_FROM.read_text())
    except Exception:
        return {}


def _code() -> dict:
    """{module: fingerprint of its source} for this module and every module of the pipeline it may import, at the
    head of a file or inside a function, and so on down (read from the sources, not from what this process loaded)."""
    import ast
    seen, todo = set(), ["export"]
    while todo:
        m = todo.pop()
        f = ROOT / "pipeline" / f"{m}.py"
        if m in seen or not f.exists():
            continue
        seen.add(m)
        for n in ast.walk(ast.parse(f.read_bytes())):
            if isinstance(n, ast.ImportFrom) and n.level == 1:
                todo += [n.module.split(".")[0]] if n.module else [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom) and (n.module or "").startswith("pipeline."):
                todo.append(n.module.split(".")[1])
    return {f"pipeline.{m}": memo.digest((ROOT / "pipeline" / f"{m}.py").read_bytes()) for m in sorted(seen)}


def _settings(ox, oy, z0) -> str:
    """What every cell is made under besides the code: the libraries, the area's config, its frame."""
    files = [area_cfg.FILE, area_cfg.ORIGIN] + ([area_cfg.FRAME] if grid.CITY else [])
    return memo.digest(memo.versions(), [(f.name, f.read_bytes() if f.exists() else b"") for f in files], ox, oy, z0, CELL, SUB, bool(CHURCH))


def _why_all(rec: dict, settings: str) -> str:
    """Why every cell must be made again, or '' when the record can be trusted."""
    if not rec.get("cells"):
        return "no record of what the cells were made from"
    if rec.get("writing"):
        return "the last export stopped while it wrote its cells"
    if rec.get("settings") != settings:
        return "the libraries, the area's config or its frame changed"
    now, had = _code(), rec.get("code", {})
    for n in sorted(set(now) | set(had)):
        if now.get(n) != had.get(n):
            return f"the code changed ({n})"
    return ""


def cells_at(x: float, y: float, r: float = 20.0) -> list[tuple[int, int]]:
    """The cells within `r` m of the viewer's point (x, y): for `--at`."""
    ox, oy = load_origin()
    p = shapely.Point(ox + x, oy + y)
    return sorted(k for k, bx in grid.cells().items() if bx.distance(p) <= r)


OLD = os.environ.get("OLD_EXPORT", "") not in ("", "0")   # the switch back to the whole-cell path (below), off by default
PARTS_TAIL = False                                        # set while the parts' build runs the end of run_whole (make/capture.py)


def run(force: bool = False, check: bool = False, only=None) -> dict:
    """The export step: the cells, their side files and what the viewer reads of the area. Returns the index.

    By default the cells are made from their parts through the store (pipeline/make/cells.py): a part is made again
    only when what it reads or the code it reaches changed, and a cell file is written only when its bytes did.
    `OLD_EXPORT=1` in the environment throws the switch back to the whole-cell path of `run_whole` (kept until phase 1
    of docs/plan is done): it gives the same files. Either way a map of parts is never exported (compose.py puts it
    together), and the area must have been named (AREA or pipeline.run --area)."""
    if not os.environ.get("AREA"):
        raise SystemExit(f"say which area: AREA=<name> (or pipeline.run --area <name>); the export does not take the default area ({area_cfg.NAME})")
    if area_cfg.PARTS:
        raise SystemExit(f"{area_cfg.NAME} is a map of parts ({', '.join(area_cfg.PARTS)}): it is put together by the compose step, never exported")
    if OLD:
        return run_whole(force=force, check=check, only=only)
    from .make import cells as make_cells
    return make_cells.export_step(force=force, check=check, only=only)


def _keep_classes(g: gpd.GeoDataFrame) -> None:
    """out/ground_classes.gpkg written only when its classes changed: the file holds the time it was written, and the
    steps that read it (the path check, the mini map, the markets, the quarters) would be made again for that alone."""
    f = OUT / "ground_classes.gpkg"
    try:
        old = gpd.read_file(f)
        if list(old.cls) == list(g.cls) and all(a.equals_exact(b, 0) for a, b in zip(old.geometry, g.geometry)):
            return
    except Exception:
        pass
    g.to_file(f, driver="GPKG")


def run_whole(force: bool = False, check: bool = False, only=None) -> dict:
    """The whole-cell path (the switch, OLD_EXPORT=1; and the preparation the parts are made from, make/capture.py).
    The cells, their side files and what the viewer reads of the area. Returns the index.

    Without `force`, a cell whose fingerprint is on record is kept as it is (see "what each cell is made from"
    above); `force` makes every cell. `check` runs even when the index is there (the runner removes the index when
    a file the export reads is newer: rebuild.py). `only`, a list of cells, makes those whatever their
    fingerprint and leaves the others unchecked until the next export."""
    index_file = CELLS_DIR / "index.json"
    rec0 = _record()
    # the index stands for itself only when the record says what the cells were made by and that is this code: cells
    # made by older code, or with no record (made before there was one), are checked, as after a change of a source
    if (index_file.exists() and not force and not check and not only and not rec0.get("unchecked") and rec0.get("cells")
            and not rec0.get("writing") and rec0.get("code") == _code()):
        return json.loads(index_file.read_text())
    t_run = time.time()
    CELLS_DIR.mkdir(parents=True, exist_ok=True)
    ox, oy = load_origin()
    b = pd.concat([heights.load()[infill.COLS], infill.load()], ignore_index=True)
    # the church of Saint-Ambroise is modelled as a church: its building parts give way to one footprint
    cf = church.footprint() if CHURCH else Polygon()
    parts = b.geometry.representative_point().within(cf.buffer(1.0)).values
    if parts.any():
        row = {"bid": church.BID, "height": church.EAVE, "ground_z": float(b.ground_z[parts].median()), "height_source": "church",
               "in_test_area": bool(b.in_test_area[parts].any()), "geometry": cf}
        b = pd.concat([b[~parts], gpd.GeoDataFrame([row], geometry="geometry", crs=b.crs)], ignore_index=True)
    # every other landmark: the building parts it is made of give way to its footprint, and its model is
    # meshed in their place (a free-standing monument has no parts to replace and only adds its footprint)
    marks = {}
    spans = [lm for lm in landmarks.load() if lm["kind"] == "bridge"]   # a bridge's model stands over the water, not on a footprint
    for lm in landmarks.load():
        if lm["kind"] == "bridge":
            continue
        fp = landmarks.footprint(lm)
        pieces = sorted(_polys(fp), key=lambda g: -g.area)
        if not pieces:
            continue
        gone = b.bid.isin(lm["bids"]).values
        rows = [{"bid": f"landmark:{lm['id']}:{k}", "height": landmarks.top(lm), "ground_z": lm["ground"], "height_source": "landmark",
                 "in_test_area": bool(b.in_test_area[gone].any()) if gone.any() else True,
                 # a court its wings close in is open ground, drawn and walked on as any courtyard; a slit between two solids is not
                 "geometry": Polygon(g.exterior, [r for r in g.interiors if Polygon(r).area > COURT_MIN])} for k, g in enumerate(pieces)]
        marks[rows[0]["bid"]] = lm
        b = pd.concat([b[~gone], gpd.GeoDataFrame(rows, geometry="geometry", crs=b.crs)], ignore_index=True)
    cut, gate_cuts = passages()
    # the vault of a passage cut for an open gate is as high as the gate's head springs (doors.py: open_gates); elsewhere PASSAGE_CLEARANCE
    passage_clear = {}
    for p_, c_ in gate_cuts:
        for bid_ in b.bid[b.intersects(p_)]:
            passage_clear[bid_] = min(c_, passage_clear.get(bid_, c_))
    # the gables of the timber houses that have one to the street (houses.py): a triangle of wall on the eave
    gables = houses.gables(list(b.geometry), list(b.bid), (ox, oy))
    profiles = roofs.load()
    blk = roofs.blocks(b)
    shape = (blk.buffer(-roofs.D1, join_style="mitre", mitre_limit=2.0), blk.buffer(-roofs.D2, join_style="mitre", mitre_limit=2.0), blk.boundary,
             shapely.MultiLineString([p.exterior for p in _polys(blk)]))
    cells = grid.cells()
    area = test_area.polygon()
    pts = lidar.points()
    # the ground (terrain.py): one sheet at the streets' level (`zstreet`) and, inside the railway's zone, the track
    # bed (`zbed`); `zfun` is the drawn ground at a point, whichever it stands on
    rw, tg = railway.load(), terrain.ground()
    zone = tg["zone"]
    if pts is not None:
        z0 = ground_altitude() or float(lidar.sample_dtm(tg["raw"], [ox], [oy])[0])
        smooth, ground_from = lambda x, y: lidar.sample_dtm(tg["street"], x, y) - z0, {}
        if grid.CITY:                                     # one ground for the city: see _one_ground
            smooth, ground_from = _one_ground(smooth, area, ox, oy)
        zstreet = _facets(smooth, ox, oy)
        zbed = zfun = zstreet
        if not zone.is_empty:
            zbed = _facets(_on_corners(lambda x, y: tg["bed"](x, y) - z0, zone, ox, oy), ox, oy)
            shapely.prepare(zone)
            zfun = lambda x, y: np.where(shapely.contains_xy(zone, x, y), zbed(x, y), zstreet(x, y))
        # a river's lower quays (terrain.banks): a second sheet under the streets', inside their zone
        quays, zlow = tg["low"], zstreet
        heads_ = Polygon()
        stair_rows = stairs.load() if not quays.is_empty else []
        stair_shapes = {r["id"]: stairs.shape(r) for r in stair_rows}
        if not quays.is_empty:
            low_fn = lambda x, y: lidar.sample_dtm(tg["lowz"], x, y) - z0
            if stair_rows:
                # a stairway (stairs.py) is the quays' from top to foot, and the ground beside a side of it that is the
                # quay wall is the street's: the wall then stands along the flight, not across it. The quays' sheet
                # holds the flight's own returns as a slope: round one that comes down from the street it is the
                # level of the quay at its foot
                feet, heads_ = [], []
                for r in stair_rows:
                    sh, g_ = stair_shapes[r["id"]], stair_shapes[r["id"]]["seg"]
                    top_, foot_ = sh["at"], g_[-1]["p"] + g_[-1]["u"] * (g_[-1]["len"] + 1.0)
                    if sh["street"] or not quays.contains(shapely.Point(*top_)):
                        feet.append((sh["whole"].buffer(4.0, quad_segs=2), float(low_fn(np.array([foot_[0]]), np.array([foot_[1]]))[0])))
                        heads_.append(sh["top"].buffer(0.6, cap_style="flat").difference(sh["whole"]))
                # where one steps onto such a flight the ground is the street's to the very edge of the top tread: a sliver
                # of quay left there by the closing below is a hole in the street, and the walker's fall
                heads_ = shapely.union_all(heads_ or [Polygon()])
                # (each quay by itself, with the flights that reach it: cut or joined all at once, every quay of the river came
                # back noded a hair differently whenever one of them changed, and a sliver of pavement at a stairway's top a
                # kilometre off came or went with it)
                cutters_ = [sh["beside"] for sh in stair_shapes.values()] + [sh["head"] for sh in stair_shapes.values() if sh["street"]]
                cutters_ = [c_ for c_ in cutters_ if not c_.is_empty]
                quays = _each_poly(quays, lambda p_: p_.difference(shapely.union_all(near_)) if (near_ := [c_ for c_ in cutters_ if c_.intersects(p_)]) else p_)
                quays = _joined(_polys(quays) + [sh["whole"].buffer(0.05, join_style="mitre") for sh in stair_shapes.values()])
                heads_l = _polys(heads_)
                quays = _each_poly(_closed(quays, 0.3), lambda p_: p_.difference(shapely.union_all(near_)) if (near_ := [h_ for h_ in heads_l if h_.intersects(p_)]) else p_)
                quays = shapely.normalize(_each_poly(quays, lambda p_: p_ if p_.area > 3.0 else Polygon()))   # each ring from its own lowest corner: a change at one bank leaves the walls of the others where they were

                def low_fn(x, y, raw=low_fn, feet=feet):
                    x, y = np.asarray(x, float), np.asarray(y, float)
                    z_ = np.array(raw(x, y), float)
                    for g_, level_ in feet:
                        z_ = np.where(shapely.contains_xy(g_, x, y), level_, z_)
                    return z_
            low_corners = _on_corners(low_fn, quays, ox, oy)
            zlow = _facets(low_corners, ox, oy)
            shapely.prepare(quays)
            zfun = (lambda up: lambda x, y: np.where(shapely.contains_xy(quays, x, y), zlow(x, y), up(x, y)))(zfun)
        ground_model = "lidar-hd"
    else:
        z0 = ground_altitude() or float(b.ground_z.mean())
        zstreet = zbed = zfun = zlow = lambda x, y: np.zeros(np.shape(x))
        quays, stair_rows, stair_shapes = Polygon(), [], {}
        heads_ = Polygon()
        ground_from = {}
        ground_model = "flat"
    joins_ = quays_hand.joins() if not quays.is_empty else Polygon()    # config/quays.yaml: walked as a quay, drawn on the street's sheet
    # and what is laid and set on the pieces: their paving, the coping along a kerb line, the mooring bollards on it
    quay_marks = quays_hand.marks() if not quays.is_empty else {"paving": [], "coping": [], "bollards": [], "railing": []}
    roadway, pavement, ground = ground_classes(b, cut)
    tr = trees.load()
    tr = tr[~tr.intersects(zone)] if not zone.is_empty else tr          # nothing of the street stands on the bed
    # a statue on its pedestal is a tree to the survey: what the LiDAR alone took for one on a small monument's own
    # ground (a statue, a column, a fountain: under 150 m2) is the monument, and its model stands there already
    small = shapely.union_all([g for g in b[(b.height_source == "landmark").values & (b.area < 150.0).values].geometry.values] or [Polygon()])
    if not small.is_empty and len(tr):
        tr = tr[~((tr.source == "lidar-only").values & tr.intersects(small.buffer(1.0)).values)].copy()
    # and what it alone found out on the water is a boat's mast or a bridge's lamp
    afloat = shapely.union_all([water.shape(o) for o in water.load()] or [Polygon()]).buffer(-1.0)
    if not afloat.is_empty and len(tr):
        tr = tr[~((tr.source == "lidar-only").values & tr.within(afloat).values)].copy()
    # nor is a mast of thirty metres with no crown to speak of a tree: a crane on a building site, a flagpole
    if len(tr):
        tr = tr[~((tr.source == "lidar-only").values & (tr.height > 30.0).values & (tr.crown_r < 3.0).values)].copy()
    # on two levels by a river: the crown over the wall, and what cannot stand where it is mapped (_fit_trees)
    tr = _fit_trees(tr, quays, zstreet, zfun, shapely.union_all([quays_hand.kerbed(water.shape(o)) for o in water.load()] or [Polygon()]),
                    bridges.decks(), shapely.union_all([bridges.decks(), *[landmarks.footprint(lm) for lm in spans]]),
                    shapely.union_all([sh["whole"] for sh in stair_shapes.values()] or [Polygon()]))
    tr["ix"] = np.floor((tr.geometry.x - ox) / CELL).astype(int)
    tr["iy"] = np.floor((tr.geometry.y - oy) / CELL).astype(int)
    fu = furniture.load()
    # each object's own name, which seeds its two hash bytes: its row in the furniture step's file, not its place in
    # what is left after the cuts below, so that a cut in one garden does not repaint the bins of the whole area
    fu["fid"] = [str(i) for i in fu.index]
    fu["src"] = fu.geometry                               # where the survey has it, before the cuts below: the key of its record (make/records.py)
    fu = fu[~fu.geometry.representative_point().within(zone)].copy() if not zone.is_empty else fu
    fc = fu.geometry.representative_point()
    fu["ix"] = np.floor((fc.x - ox) / CELL).astype(int)
    fu["iy"] = np.floor((fc.y - oy) / CELL).astype(int)
    fu["z"] = zfun(fc.x.values, fc.y.values) + KERB
    posts, solids = [], []
    # the parks: their railing and their hedge are not walked through; the gates are the viewer's, by the hour
    park_rows = parks_step.load()
    # in a garden the street plan's small round symbol, read as a litter bin in a street, comes in rows two metres
    # apart that run round every lawn and bed: the posts of its low border (the Square Louis-XIII has 340 of them
    # round its four lawns; the aerial photograph shows the lawns, and no tree, along them). Each row is drawn as
    # that border, a low hoop the walker steps over, and not as a line of bins
    PARK_TREES.clear()
    gardens = shapely.union_all([Polygon(p_["ring"]).buffer(0) for p_ in park_rows if len(p_["ring"]) >= 4] or [Polygon()])
    if not gardens.is_empty and len(fu):
        sym = fu[(fu.kind == "bin") & fu.geometry.representative_point().within(gardens)]
        if len(sym) >= 3:
            from scipy.spatial import cKDTree
            xy = np.column_stack([sym.geometry.x, sym.geometry.y])
            kd = cKDTree(xy)
            rows_ = np.array([len(v) for v in kd.query_ball_point(xy, LAWN_POSTS)]) >= 3          # itself and two more
            pairs = sorted(((a_, b_) for a_, b_ in kd.query_pairs(LAWN_POSTS) if rows_[a_] and rows_[b_]),
                           key=lambda p_: float(np.hypot(*(xy[p_[0]] - xy[p_[1]]))))
            # two rows nearer one another than that reach would be laced together in a zigzag: a post is joined to its
            # nearest first, and a further join is kept only where it closes a ring of six posts or more (round a lawn)
            lead, near_ = list(range(len(xy))), {}
            def top_(k):
                while lead[k] != k: lead[k] = lead[lead[k]]; k = lead[k]
                return k
            def apart_(a_, b_, most=5):          # joins between two posts along what is kept, counted up to `most`
                seen, rim = {a_}, [a_]
                for n_ in range(1, most + 1):
                    rim = [c for k in rim for c in near_.get(k, ()) if c not in seen]
                    if b_ in rim: return n_
                    seen.update(rim)
                return most + 1
            kept = []
            for a_, b_ in pairs:
                if top_(a_) != top_(b_): lead[top_(a_)] = top_(b_)
                elif apart_(a_, b_) <= 5: continue
                kept.append((a_, b_)); near_.setdefault(a_, []).append(b_); near_.setdefault(b_, []).append(a_)
            pairs = kept
            edge_ = shapely.line_merge(shapely.union_all([LineString([xy[a_], xy[b_]]) for a_, b_ in pairs])) if pairs else LineString()
            lines_ = [ln for ln in getattr(edge_, "geoms", [edge_]) if ln.geom_type == "LineString" and ln.length > 1.0]
            # in stretches of a dozen posts: each stands at the height of its own ground, in its own cell
            lines_ = [LineString(ln.coords[k:k + 13]) for ln in lines_ for k in range(0, len(ln.coords) - 1, 12)]
            fu = fu.drop(index=sym.index[rows_])
            if lines_:
                add = gpd.GeoDataFrame({"kind": "lawn_edge", "height": LAWN_EDGE_H, "radius": 0.0, "road_dx": 0.0, "road_dy": 0.0, "in_test_area": True,
                                        "fid": [f"lawn{ln.coords[0][0]:.1f},{ln.coords[0][1]:.1f}" for ln in lines_]},
                                       index=range(len(lines_)), geometry=lines_, crs=fu.crs)
                ac = add.geometry.representative_point()
                add["ix"], add["iy"] = np.floor((ac.x - ox) / CELL).astype(int), np.floor((ac.y - oy) / CELL).astype(int)
                add["z"] = zfun(ac.x.values, ac.y.values)
                fu = pd.concat([fu, add], ignore_index=True)
            PARK_TREES.update(symbols=int(rows_.sum()), border_m=int(sum(ln.length for ln in lines_)))
    # a garden railed in keeps none of the street's own furniture: the plan may be older than the garden (a square laid
    # out on a former street keeps its bollards and posts in the registers), it draws hatchings that are filed as
    # railings, and nothing of it may stand in a gateway, where it would shut the garden
    if len(fu) and park_rows:
        gateways = shapely.union_all([LineString([g_["a"], g_["b"]]).buffer(1.7) for p_ in park_rows for g_ in p_["gates"]] or [Polygon()])
        railed = shapely.union_all([Polygon(p_["ring"]).buffer(0).buffer(-1.5) for p_ in park_rows if p_["fence"] and len(p_["ring"]) >= 4] or [Polygon()])
        rp_, line_ = fu.geometry.representative_point(), (fu.geom_type != "Point").values
        b_ = fu.geometry.bounds
        hatching = line_ & (fu.kind == "railing").values & (fu.geometry.length.values > 6.0 * (np.hypot(b_.maxx - b_.minx, b_.maxy - b_.miny).values + 0.5))
        streets_own = fu.kind.isin(["bollard", "post", "barrier_post", "stud", "block", "stop_pole", "shelter", "panel"]).values & rp_.within(railed).values
        in_gate = ~line_ & fu.intersects(gateways).values
        across_gate = line_ & ~hatching & fu.intersects(gateways).values
        if across_gate.any():
            fu.loc[across_gate, "geometry"] = fu[across_gate].geometry.difference(gateways)
        fu = fu[~(hatching | streets_own | in_gate) & ~fu.geometry.is_empty.values].copy()
        near_gate = tr.intersects(gateways.buffer(-0.7)).values if len(tr) else np.zeros(0, bool)      # a trunk in the gateway itself
        tr = tr[~near_gate].copy() if near_gate.any() else tr
        PARK_TREES.update(hatchings=int(hatching.sum()), streets_own=int(streets_own.sum()), in_gateways=int(in_gate.sum() + across_gate.sum() + near_gate.sum()))
    play_rows = playgrounds.load()                    # what stands on the playgrounds and the games grounds
    boat_rows = boats.load()                          # and what lies moored on the water
    for o_ in play_rows:
        solids += playgrounds.solids(o_)
    for p_ in park_rows:
        solids += [LineString(f).buffer(0.1, cap_style="flat") for f in p_["fence"] if len(f) >= 2]
        solids += [Polygon(h).buffer(0) for h in p_["hedge"] if len(h) >= 4]
        for g_ in p_["gates"]:
            solids += [shapely.Point(g_[e]).buffer(0.24, quad_segs=1) for e in ("a", "b")]
    entrances = metro.load()
    wells = shapely.union_all([metro_well(e)[5].buffer(0.15, join_style="mitre") for e in entrances]) if entrances else Polygon()
    roadway, pavement, ground = roadway.difference(wells), pavement.difference(wells), ground.difference(wells)
    street_plan = roadway                             # the carriageway as the mini map and the checks read it, bridges included
    global ROADWAY
    ROADWAY = roadway
    solids += [metro_well(e)[5].buffer(0.15, join_style="mitre") for e in entrances]  # the stairs are not walkable
    # ground covers, clipped to open ground and applied in priority order; each takes its patch out of
    # the pavement and the plain ground. Sand read from the photographs counts on public ground only.
    gc = groundcover.load()
    open_ground = shapely.union_all([pavement, ground])
    parks = shapely.union_all(list(gc[gc.cover == "park"].geometry.values)) if (gc.cover == "park").any() else Polygon()
    public = shapely.union_all([pavement, parks])
    covers, taken, pitches = {}, Polygon(), []
    bridge_decks = bridges.decks()                    # every bridge's deck: nothing of the street plan stands on it, and it is crossed
    modelled = shapely.union_all([Polygon(pc["ring"]).buffer(0.3) for lm in spans if lm.get("walk") for pc in lm["walk"]["pieces"]] or [Polygon()])
    # (the decks as the viewer stands the walker on them, World.decksAt: the water is cut out of the walker's way to them
    # alone, so that no strip of the river's level is left along a deck's walled side for the walker to slip down)
    walked = shapely.union_all([Polygon(pc["ring"]).buffer(0.04) for lm in spans if lm.get("walk") for pc in lm["walk"]["pieces"]] or [Polygon()])
    plain_decks = shapely.union_all([Polygon(x["ring"]) for x in bridges.load()
                                     if (x["outline"] or x["over"]) and not any(lm["id"] == f"bridge:{x['id']}" for lm in spans)] or [Polygon()])
    bridge_decks = shapely.union_all([bridge_decks, modelled])
    # a quay piece of config/quays.yaml says what it is paved with, read off photographs: what the aerial photograph took
    # for grass or planting there (the crowns over it, a bridge's planters above) is not drawn on it
    hard_quays = shapely.union_all([p_["poly"] for e_ in quays_hand.entries() for p_ in e_["pieces"] + e_["joins"]
                                    if p_["spec"].get("paving") and not p_["poly"].is_empty] or [Polygon()])
    for name in groundcover.ORDER:
        sel = gc[gc.cover == name]
        if not len(sel):
            continue
        geom = shapely.union_all(list(sel.geometry.values))
        if name != "water" and not hard_quays.is_empty and (sel.source == "ortho").any():
            geom = shapely.union_all(list(sel[sel.source != "ortho"].geometry.values)
                                     + [shapely.union_all(list(sel[sel.source == "ortho"].geometry.values)).difference(hard_quays)])
        if name == "gravel":
            photo = shapely.union_all(list(sel[sel.source == "ortho"].geometry.values) or [Polygon()]).difference(hard_quays)
            geom = shapely.union_all(list(sel[sel.source != "ortho"].geometry.values) + [photo.intersection(public)])
        geom = geom.intersection(open_ground).difference(taken)
        if name == "water":                               # a plain deck is ground, not water; a modelled bridge has water under it (bridges.py)
            geom = geom.difference(plain_decks)
        geom = shapely.union_all([p for p in _polys(geom.buffer(0)) if p.area > 1.0] or [Polygon()])
        if name == "water":                               # where config/quays.yaml draws a kerb line the water's edge is that line:
            # cut last, and only on the polygons the kerbs reach, so that no other water moves by a micrometre
            geom = quays_hand.kerbed(geom, clip=lambda g_: g_.intersection(open_ground).difference(taken).difference(plain_decks))
        taken = taken.union(geom)
        key = {"pitch": "gravel", "park": "gravel"}.get(name, name)
        covers[key] = covers[key].union(geom) if key in covers else geom
        if name == "pitch":
            pitches += _polys(geom)
    pavement, ground = pavement.difference(taken), ground.difference(taken)
    # the railway (railway.py, terrain.py). Inside its zone the ground is the track bed: ballast, with the rails and
    # the platforms on it. Where the bed meets the streets' level stands a retaining wall, with a parapet one can
    # look over, and where a track runs in under a street the wall has a dark mouth. The zone is closed to the
    # walker, who crosses it by the bridges; so is railway land at street level that no public street runs on (a
    # deck over the tracks, a yard), behind a fence. A slab that carries a junction is the street's, and open.
    rail_tracks, rail_closed, rail_fences, rail_walls, rail_platforms, rail_near = Polygon(), Polygon(), Polygon(), Polygon(), [], Polygon()
    rail_faces, rail_parapets, rail_mouths, rail_piers = LineString(), LineString(), LineString(), []
    zrim = zmax = zstreet
    RAILWAY.clear()
    if rw["tracks"]:
        standing = shapely.union_all(b.geometry.values)
        lines = shapely.union_all([LineString(t) for t in rw["tracks"]])
        land_all = railway.land(rw)
        # the public's ground on the land: its streets, and a bridge left a plain deck that is not private
        common = shapely.union_all([tg["streets"]] + [Polygon(x["ring"]).buffer(0.5) for x in bridges.load() if (x["outline"] or x["over"]) and not x.get("private")])
        shut = []
        for p in _polys(land_all.difference(zone)):
            if p.intersection(common).area < OPEN_SHARE * p.area:
                shut += [q for q in _polys(p.difference(common).buffer(-2.0).buffer(2.0)) if q.area > 60.0]
        rail_closed = shapely.union_all([zone] + shut).difference(modelled)      # a bridge that has a model is walked across
        rail_closed = shapely.union_all([p for p in _polys(rail_closed.buffer(-0.4, join_style="mitre").buffer(0.4, join_style="mitre"))
                                         if p.area > 20.0] or [Polygon()]).simplify(0.2).buffer(0)
        ballast = zone.difference(standing)
        covers = {k: g_.difference(zone) for k, g_ in covers.items()}
        covers["rail"] = ballast
        taken = taken.union(zone)
        roadway, pavement, ground = roadway.difference(zone), pavement.difference(zone), ground.difference(zone)
        # the zone's edge: the wall's face wherever the two levels differ; on top of it a parapet where the drop is
        # more than a step, and piers along it where it is high. Not at the end of the build
        build_edge = grid.build_area().boundary.buffer(1.5)
        rail_faces = zone.boundary.difference(build_edge)
        rim = zone.boundary.buffer(1.0, quad_segs=2)
        shapely.prepare(rim)
        zmax = lambda x, y: np.maximum(zstreet(x, y), zbed(x, y))
        zrim = lambda x, y: np.where(shapely.contains_xy(rim, x, y), zmax(x, y), zstreet(x, y))
        drop = lambda x, y: np.abs(zstreet(x, y) - zbed(x, y))
        # no parapet or fence against a building, nor along a modelled bridge (which has its own sides)
        clear = lambda g_: g_.difference(standing.buffer(0.8)).difference(modelled.buffer(1.2))
        merged = lambda g_: shapely.union_all([ln for ln in getattr(shapely.line_merge(g_), "geoms", [shapely.line_merge(g_)])
                                               if ln.geom_type == "LineString" and ln.length > 1.5] or [LineString()])
        rail_parapets = merged(clear(_where(rail_faces, lambda x, y: drop(x, y) > PARAPET_FROM)))
        for ln in _each_line(_where(rail_parapets, lambda x, y: drop(x, y) > PIER_FROM)):
            for s_ in np.arange(PIER_EVERY / 2, ln.length, PIER_EVERY):
                q, q2 = ln.interpolate(s_), ln.interpolate(min(s_ + 0.5, ln.length))
                rail_piers.append((q.x, q.y, float(np.degrees(np.arctan2(q2.y - q.y, q2.x - q.x)))))
        edge = merged(clear(rail_closed.boundary.difference(build_edge)).difference(rail_parapets.buffer(0.8)))
        mapped = shapely.union_all([LineString(w) for w in rw["walls"]] or [LineString()]).buffer(2.5)
        rail_walls, rail_fences = edge.intersection(mapped), edge.difference(mapped)
        rail_tracks = lines.intersection(zone).difference(standing)
        rail_platforms = [q for p in rw["platforms"] for q in _polys(Polygon(p).buffer(0).intersection(zone).difference(standing))]
        # a drawn track that leaves the zone under a street: its mouth in the wall
        cross = lines.intersection(rail_faces)
        roofed = standing.buffer(0.5)
        cross = [q.centroid for q in getattr(cross, "geoms", [cross]) if not q.is_empty and not roofed.contains(q.centroid)]
        if cross:
            mouths = rail_faces.intersection(shapely.union_all([q.buffer(MOUTH_W / 2, quad_segs=2) for q in cross]))
            rail_mouths = _where(mouths, lambda x, y: zstreet(x, y) - zbed(x, y) > MOUTH_FROM, 1.0)
        rail_near = shapely.union_all([rail_closed, zone, lines]).buffer(10.0, quad_segs=2)
        hs_ = np.concatenate([drop(*shapely.get_coordinates(shapely.line_interpolate_point(ln, np.arange(0.0, ln.length, 2.0))).T)
                              for ln in _each_line(rail_parapets)] or [np.zeros(1)])
        RAILWAY.update(closed_m2=round(rail_closed.area), ballast_m2=round(ballast.area), fence_m=round(rail_fences.length), wall_m=round(rail_walls.length),
                       tracks_drawn_m=round(rail_tracks.length), platforms=len(rail_platforms),
                       under_streets_m=round(lines.length - lines.intersection(zone).length), zone_m2=round(zone.area),
                       shut_m2=round(sum(q.area for q in shut)), retaining_m=round(rail_parapets.length), retaining_mean_m=round(float(hs_.mean()), 1),
                       retaining_max_m=round(float(hs_.max()), 1), piers=len(rail_piers), mouths=len(_each_line(rail_mouths)), ground=tg["stats"])
    # a river's banks (terrain.banks). The lower quays lie on a sheet of their own: where it meets the streets'
    # level stands the quay wall, a stone parapet on it wherever the drop is more than a step. The walker gets down
    # by a ramp (both sheets hold its level: no wall stands across it) or by a stairway (stairs.py), at whose top
    # the parapet is open. The wall is a wall to the walker on both levels; under a bridge it is one only to who
    # stands on the quay, and the sides of a bridge over a quay only to who stands on the bridge.
    bank_faces, bank_parapets, bank_walls, bank_under, bank_low, bank_near = LineString(), LineString(), LineString(), LineString(), Polygon(), Polygon()
    bank_shore = LineString()
    stair_z, stair_at, stair_why, book_rows = {}, {}, {}, []
    drawn_stairs = []
    flights = top_ends = low_walk = Polygon()
    zbank = zstreet
    BANKS.clear()
    if not quays.is_empty:
        standing = shapely.union_all(b.geometry.values)
        wet_ = covers.get("water", Polygon())
        build_edge = grid.build_area().boundary.buffer(1.5)
        zbank = lambda x, y: np.maximum(zstreet(x, y), zlow(x, y))
        fall = lambda x, y: zstreet(x, y) - zlow(x, y)
        # (the parapet stops half a metre from a bridge's deck, where the bridge's own parapet stands: the wall the walker
        # meets runs on to it, and is drawn)
        standing_b, modelled_b = standing.buffer(0.8), modelled.buffer(0.2)
        shapely.prepare(standing_b); shapely.prepare(modelled_b)
        clear = lambda g_: g_.difference(standing_b).difference(modelled_b)
        # (inside a region of config/quays.yaml, the water under a modelled bridge is water too: a piece's rim runs out
        # into a lock under the bridges, and its edge there is no wall)
        regions_ = shapely.union_all([e_["region"] for e_ in quays_hand.entries()] or [Polygon()])
        under_ = shapely.union_all([water.shape(o) for o in water.load()]).intersection(modelled).intersection(regions_) if not regions_.is_empty else Polygon()
        wet_b = shapely.union_all([wet_, under_]).buffer(0.3)
        edge = shapely.normalize(_lines_each(quays.boundary, lambda ln: ln.difference(build_edge).difference(wet_b)))
        bank_faces = _where_each(edge, lambda x, y: fall(x, y) > FACE_FROM)
        if not regions_.is_empty:                         # a bridge's hand model is its own abutment there: no face before it
            # (before its abutments, not under the whole of its deck: under a deck with no abutment of its own drawn across a
            # quay's edge, the Voie Mazas over the Arsenal's passage, the face is the only wall between the quay and the
            # street's sheet, and without it one saw from the passage through under the street into the paper)
            cut_ = shapely.union_all([g_ for lm in spans for g_ in _footings(lm, zlow, z0)] or [Polygon()]).buffer(1.2).intersection(regions_.buffer(2.0))
            bank_faces = _lines_each(bank_faces, lambda ln: ln.difference(cut_))
        # merged, and the bits shorter than a stride left out, as the parapets are: the union of every face on the river
        # leaves or takes such a bit at a stairway's top by a hair of rounding, depending on faces a kilometre away
        bank_faces = _local(bank_faces)
        for r in stair_rows:                              # a stairway runs between the drawn ground at its top and at its foot
            g_ = stair_shapes[r["id"]]["seg"]
            top_, foot_ = stair_shapes[r["id"]]["at"], g_[-1]["p"] + g_[-1]["u"] * (g_[-1]["len"] + 0.6)
            zt, zf = float((zstreet if stair_shapes[r["id"]]["street"] else zfun)(*top_)) + KERB, float(zfun(*foot_)) + KERB
            if tg["low"].distance(shapely.Point(*foot_)) < 2.5:    # the foot a step off the zone's edge (on the water's, under a bridge): the quay's level all the same
                zf = min(zf, float(zlow(*foot_)) + KERB)
            stair_why[r["id"]] = f"{zt - zf:.1f} m between the drawn ground at its top and at its foot"
            if zt - zf >= stairs.MIN_RISE and grid.build_area().contains(shapely.Point(*g_[0]["p"])):
                stair_z[r["id"]] = (zt, zf)
        drawn = [stair_shapes[i] for i in stair_z]
        drawn_stairs = drawn
        tops = shapely.union_all([sh["top"].buffer(0.5, cap_style="flat") for sh in drawn] or [Polygon()])
        # the two ends of each top: the parapet stops there and the flight's sides begin, and the quays' outline slipped
        # between them; the walker who passed the head along the parapet stepped into it and stood on the quay
        top_ends = shapely.union_all([shapely.Point(c_).buffer(0.5) for sh in drawn for c_ in (sh["top"].coords[0], sh["top"].coords[-1])] or [Polygon()])
        flights = shapely.union_all([sh["whole"] for sh in drawn] or [Polygon()])
        # (each line by itself, never the union of all: see _lines_each)
        keep_ = lambda g_: _lines_each(g_, lambda ln: clear(ln).difference(tops))
        # (wherever the wall stops the walker, WALL_FROM, as the parapet is what one sees stop them: from PARAPET_FROM, as
        # it was, 300 m of quay wall between 0.6 and 1 m high stopped the walker at an edge with nothing drawn on it)
        bank_parapets = _local(keep_(_where_each(edge, lambda x, y: fall(x, y) > WALL_FROM)))
        # and where no lower quay lies between: the street stands straight over the river, behind the same parapet
        shores = []
        river = [(water.shape(o), float(o["level"]) - z0) for o in water.load() if o["area_m2"] >= terrain.BIG_WATER]
        wet_big = shapely.union_all([g_ for g_, _ in river] or [Polygon()])
        wet_shore = wet_.buffer(0.6)
        shapely.prepare(wet_shore)
        for g_, lvl in river:
            # (only where the drawn water lies beside it: under a bridge's deck the mapped river runs on to the deck's
            # mapped outline, and a parapet stood there across the walker's way from the street onto the bridge)
            shore = (g_.boundary.intersection(wet_big.boundary.buffer(0.05)).intersection(grid.build_area()).difference(quays.buffer(1.0))
                     .difference(build_edge).intersection(wet_shore))
            shores.append(_where_each(shore, lambda x, y, lvl=lvl: zstreet(x, y) - lvl > PARAPET_FROM))
        bank_shore = _local(keep_(shapely.MultiLineString([q for s_ in shores for q in _each_line(s_)]) if shores else LineString()))
        bank_parapets = _local(shapely.MultiLineString(_each_line(bank_parapets) + _each_line(bank_shore)))
        # (clear of the bridges, their models and their decks, and of the head of every stairway drawn)
        book_rows = bookstalls.place(bank_parapets, avoid=shapely.union_all(
            edges._solids(spans, z0)[0] + [walked.buffer(0.3)] + [sh["top"].buffer(1.0) for sh in drawn] + [sh["head"].buffer(0.3) for sh in drawn]))
        bank_low = quays.difference(wet_)
        bank_low = shapely.union_all([p for p in _polys(bank_low.buffer(-0.4, join_style="mitre").buffer(0.4, join_style="mitre"))
                                      if p.area > 20.0] or [Polygon()]).simplify(0.2).buffer(0).difference(heads_)
        # the wall for the walker: wherever the drop is more than a high step, but for the top of a stairway; a
        # stairway's own sides are walls of its own
        # (each line by itself, read segment by segment: see _where_each and _lines_each)
        flights_b = flights.buffer(0.15)
        walls_ = _lines_each(_where_each(edge, lambda x, y: fall(x, y) > WALL_FROM), lambda ln: ln.difference(tops).difference(flights_b))
        # (the wall stands on to a hand's breadth from the deck, for both levels: stopped 0.4 m further off, as it was, it
        # left a gap of 0.7 m beside each bridgehead, and the walker went through it onto the quay)
        over_ = modelled.buffer(-0.2)
        bank_walls = _lines_each(walls_, lambda ln: ln.difference(over_).simplify(0.15))
        # under a bridge: the wall, and the water's edge (the bridge is cut out of the water, which is closed)
        bank_under = shapely.union_all([_lines_each(walls_, lambda ln: ln.intersection(over_)), wet_.intersection(modelled).boundary.intersection(quays.buffer(1.0))]).simplify(0.15)
        # a deck the walker on the quay steps straight onto (a footbridge over a lock, between two lower quays): the
        # walls under it are none, or they would stand across it to who walks it from the quay (collision.ts: on such
        # a deck one is still on the quays' level)
        def low_deck(lm):                                 # its highest point within 1.5 m of the quays where it lands on them
            top_ = max(z_ for pc in lm["walk"]["pieces"] for _, z_ in pc["profile"]) + lm["ground"] - z0
            ends_ = [p_ for p_ in lm["walk"]["ring"] if quays.distance(shapely.Point(*p_)) < 0.6]
            return bool(ends_) and top_ - max(float(zlow(*p_)) for p_ in ends_) < 1.5
        low_decks = [Polygon(pc["ring"]).buffer(0) for lm in spans if lm.get("walk") and low_deck(lm) for pc in lm["walk"]["pieces"]]
        if low_decks:
            bank_under = bank_under.difference(shapely.union_all(low_decks).buffer(0.1))
        BANKS["low_decks"] = sum(1 for lm in spans if lm.get("walk") and low_deck(lm))
        if not joins_.is_empty:
            # round a join (quays.py) the street's sheet is down at the quays' level, and no wall stands where the
            # quays' edge meets it: the walker on the quays keeps to them and to the join all the same
            reach_ = joins_.buffer(quays_hand.JOIN_REACH)
            kept_ = shapely.union_all([quays, joins_]).boundary.intersection(reach_).difference(wet_.buffer(0.3))
            bank_under = shapely.union_all([bank_under, kept_.simplify(0.15)])
        # the net under all of the above. The viewer stands the walker on the quays' sheet inside one outline (`low` in
        # collision.json), and the rules above stand the wall on another, the quays' edge less what lies by the water, a
        # stairway's top, a bridge: where the two part, or the drawn street dips beside a corner of the quay, the walker
        # crossed the outline from the street with no wall there and stood a storey down (at a stairway's top beside its
        # flight, where the river's outline runs over the quay along its wall, past a bridgehead's end). So wherever that
        # outline is crossed from the street more than a metre down and nothing else stops the walker (the water, the
        # railway's land, a deck, a building, a flight's own sides, the way onto a stairway's top, a join), a wall stands,
        # and the quay's face and parapet are drawn on it
        # (from a drop of a metre, which is a fall, `bridges.mjs`: from WALL_FROM it walled the way over the head of the pont
        # Louis-Philippe, where the street comes down to the quay's sheet by 0.7 m on the ground's squares)
        low_walk = _low_walk(quays, joins_, heads_, flights, top_ends)
        NET_FROM = 1.0
        stop_ = shapely.union_all([covers.get("water", Polygon()).difference(walked), rail_closed, walked, standing.buffer(0.3)])
        skip_ = shapely.union_all([build_edge, flights.buffer(0.3), joins_.buffer(quays_hand.JOIN_REACH) if not joins_.is_empty else Polygon()]
                                  + [stair_shapes[i]["top"].buffer(0.6, cap_style="flat") for i in stair_z])
        walled_ = bank_walls.buffer(0.25) if not bank_walls.is_empty else Polygon()
        built_ = grid.build_area()
        for g_ in (low_walk, stop_, skip_, walled_, built_):
            shapely.prepare(g_)

        def gap_(x, y, nx, ny):
            inside = shapely.contains_xy(low_walk, x + nx * 0.1, y + ny * 0.1)
            nx, ny = np.where(inside, -nx, nx), np.where(inside, -ny, ny)
            sx_, sy_, lx_, ly_ = x + nx * 0.35, y + ny * 0.35, x - nx * 0.35, y - ny * 0.35   # standing on the street, landing on the quay
            ok = shapely.contains_xy(built_, x, y) & ~shapely.contains_xy(stop_, sx_, sy_) & ~shapely.contains_xy(skip_, x, y) & ~shapely.contains_xy(walled_, x, y)
            return ok & (np.asarray(zstreet(sx_, sy_)) - np.asarray(zlow(lx_, ly_)) > NET_FROM)
        # (simplified: the outline's round ends at a stairway's top come in steps of 5 cm, which the viewer's walls leave out)
        gaps_ = [shapely.normalize(ln.simplify(0.03)) for ln in _each_line(_where_each(low_walk.boundary, gap_, step=0.5, normals=True)) if ln.length > 0.1]
        gaps_ = shapely.MultiLineString(sorted(gaps_, key=lambda ln: ln.coords[0])) if gaps_ else LineString()
        if not gaps_.is_empty:
            bank_walls = shapely.MultiLineString(_each_line(bank_walls) + _each_line(gaps_))
            bank_parapets = shapely.MultiLineString(_each_line(bank_parapets) + _each_line(gaps_))
            bank_faces = shapely.MultiLineString(_each_line(bank_faces) + _each_line(gaps_))
        BANKS["gaps_walled"] = len(_each_line(gaps_))
        BANKS["gaps_walled_m"] = round(gaps_.length, 1)
        # what a bridge's model stands on a lower quay, from the quay up past the walker's head (a wing wall, an
        # abutment, a pier on the quay), is a wall to who walks the quay: the Voie Mazas's shore wing stood across the end
        # of the port Henri IV and the walker went through it into the hollow under the road's approach. Not under a
        # walked piece (the steps of a bridge), and not low enough to step over
        hand_g, hand_lo, hand_hi, _ = edges._solids(spans, z0)
        low_in = low_walk.buffer(0.3)
        shapely.prepare(low_in)
        walked_near = walked.buffer(0.3)
        hand_walls = []
        for g_, a_, b_ in zip(hand_g, hand_lo, hand_hi):
            if g_.geom_type != "Polygon" or not low_in.intersects(g_) or g_.within(walked_near):
                continue
            q_ = g_.representative_point()
            zq_ = float(zlow(np.array([q_.x]), np.array([q_.y]))[0])
            if a_ <= zq_ + 0.3 and b_ >= zq_ + 1.5:
                hand_walls.append(g_.boundary.intersection(low_in).difference(walked_near))
        hand_walls = shapely.union_all([h_ for h_ in hand_walls if not h_.is_empty] or [LineString()])
        hand_walls = shapely.MultiLineString(sorted((shapely.normalize(ln.simplify(0.03)) for ln in _each_line(shapely.line_merge(hand_walls)) if ln.length > 0.2),
                                                    key=lambda ln: ln.coords[0])) if not hand_walls.is_empty else LineString()
        if not hand_walls.is_empty:
            bank_under = shapely.union_all([bank_under, hand_walls])
        BANKS["hand_walls_on_quays_m"] = round(hand_walls.length, 1)
        bank_near = quays.buffer(6.0, quad_segs=2)
        hs_ = np.concatenate([fall(*shapely.get_coordinates(shapely.line_interpolate_point(ln, np.arange(0.0, ln.length, 2.0))).T)
                              for ln in _each_line(bank_parapets)] or [np.zeros(1)])
        BANKS.update(lower_quays_m2=round(quays.difference(wet_).area), walked_m2=round(bank_low.area), wall_m=round(bank_parapets.length),
                     shore_m=round(bank_shore.length), bookstalls=len(book_rows), bookstalls_open=sum(o_["open"] for o_ in book_rows),
                     wall_mean_m=round(float(hs_.mean()), 1), wall_max_m=round(float(hs_.max()), 1), stairways=len(stair_z),
                     stairways_level={str(r["id"]): stair_why.get(r["id"], "") for r in stair_rows
                                      if r["id"] not in stair_z and grid.build_area().contains(shapely.Point(*r["line"][0]))})
        try:                                              # for looking at: the lines the banks were drawn from
            gpd.GeoDataFrame({"what": ["parapet", "shore", "face", "wall", "under"]},
                             geometry=[bank_parapets, bank_shore, bank_faces, bank_walls, bank_under], crs=2154).to_file(OUT.parent / "banks.gpkg", driver="GPKG")
        except Exception:
            pass
    # the street plan draws the railings of the same entrances; keep one set
    fu = fu[~fu.intersects(wells.buffer(0.6))] if not wells.is_empty else fu
    # nor does anything stand on the way onto a stairway of the quays: a bench of the street plan stood across the
    # head of the quai de Bourbon's flight (way 55463173), and left the walker half a metre to squeeze by
    if drawn_stairs:
        heads_way = shapely.union_all([sh["head"].buffer(0.6) for sh in drawn_stairs] + [sh["top"].buffer(1.0, cap_style="flat") for sh in drawn_stairs])
        on_head = (fu.kind != "railing").values & fu.intersects(heads_way).values
        FURNITURE_ON_ROAD["taken_off_stairway_heads"] = int(on_head.sum())
        fu = fu[~on_head].copy()
    # a bridge that is still a plain deck (bridges.py): the plan's railings there follow the stairs and the arch the
    # deck does not have, and close the flat deck off; they go, and the water either side keeps the walker on it
    if not bridge_decks.is_empty:
        on_deck = fu.geometry.intersection(bridge_decks.buffer(0.6)).length >= 0.5 * fu.geometry.length.clip(lower=0.01)
        # the barriers that close a swing bridge stand across the road a step before the deck
        on_deck |= (fu.kind == "railing") & (fu.geometry.intersection(bridge_decks.buffer(3.0)).length >= 0.5 * fu.geometry.length.clip(lower=0.01))
        on_deck |= (fu.geom_type == "Point") & fu.intersects(bridge_decks)
        FURNITURE_ON_ROAD["taken_off_bridge_decks"] = int(on_deck.sum())
        fu = fu[~on_deck].copy()
        # a long railing along a quay runs on across the foot of a modelled bridge's steps: it is opened there, the rest stays
        across = (fu.kind == "railing").values & fu.intersects(modelled).values if not modelled.is_empty else np.zeros(len(fu), bool)
        if across.any():
            fu.loc[across, "geometry"] = fu[across].geometry.difference(modelled.buffer(0.7))
            fu = fu[~fu.geometry.is_empty]
        FURNITURE_ON_ROAD["railings_opened_at_bridge_steps"] = int(across.sum())
    # nothing of the street plan stands in open water (a post the two surveys put a step past the quay's edge)
    wet = covers.get("water", Polygon())
    if not wet.is_empty:
        in_water = fu.geometry.representative_point().within(wet.buffer(-0.3))
        FURNITURE_ON_ROAD["taken_out_of_water"] = int(in_water.sum())
        fu = fu[~in_water]
    # the water at its own level (water.py): each stretch flat, a quay wall up to the ground round it, a gate between two levels
    stretches = []
    # under a bridge that has a model the water runs on: the street plan's carriageway is the deck's, which the model
    # draws; drawn on the street sheet it would hang down to the river and fill the arches
    span_wet = Polygon()
    if not wet.is_empty and not modelled.is_empty:
        span_wet = shapely.union_all([quays_hand.kerbed(water.shape(o)) for o in water.load()]).intersection(modelled).intersection(grid.build_area()).difference(wet)
        span_wet = shapely.union_all([p for p in _polys(span_wet.buffer(0)) if p.area > 1.0] or [Polygon()])
    wet_all = shapely.union_all([wet, span_wet])
    for o in water.load() if not wet.is_empty else []:
        g = quays_hand.kerbed(water.shape(o)).intersection(wet_all)
        if not g.is_empty:
            stretches.append((g, float(o["level"]) - z0, o))
    levelled = shapely.union_all([g for g, _, _ in stretches] or [Polygon()])
    gates = []
    for i, (ga, la, _) in enumerate(stretches):
        for gb, lb, _ in stretches[i + 1:]:
            if abs(la - lb) > 0.3 and ga.distance(gb) < 1.0:
                leaf = ga.buffer(0.45).intersection(gb.buffer(0.45))
                gates += [(q, min(la, lb), max(la, lb) + GATE_OVER) for q in _polys(leaf) if q.area > 0.5]
    # furniture against the surveyed kerbs: what stands on the carriageway stands at its level. The plan's
    # low blocks out on the carriageway come in tight rows inside bicycle bays: they are its symbol for
    # cycle hoops, which the parking register already supplies, so they are not drawn twice.
    # A pavement post that the two surveys put just off the kerb (one in a hundred) is stood back on the
    # pavement. Lane markers and studs belong on the carriageway where the plan has them and stay.
    shapely.prepare(roadway)
    built_all = shapely.union_all(b.geometry.values)
    shapely.prepare(built_all)
    fu = fu.reset_index(drop=True)
    fc = fu.geometry.representative_point()
    on_road = np.array([roadway.contains(p) for p in fc])
    kerb_line, moved = roadway.boundary, 0
    for i in np.where(on_road & fu.kind.isin(["bollard", "post", "barrier_post", "lamp", "bin", "stop_pole"]).values & (fu.geom_type == "Point").values)[0]:
        p = fc.iloc[i]
        q = shapely.ops.nearest_points(kerb_line, p)[0]
        dq = p.distance(q)
        if not 1e-3 < dq <= POST_NUDGE:
            continue
        t = shapely.Point(q.x + (q.x - p.x) / dq * POST_INSET, q.y + (q.y - p.y) / dq * POST_INSET)
        if not roadway.contains(t) and not built_all.contains(t):
            fu.at[i, "geometry"] = t
            fu.at[i, "z"] = float(zfun(t.x, t.y)) + KERB
            on_road[i] = False
            moved += 1
    fu.loc[on_road, "z"] -= KERB
    left = fu[on_road & (fu.kind != "block").values].kind.value_counts().to_dict()
    FURNITURE_ON_ROAD.update({"on_carriageway": int(on_road.sum()), "blocks_dropped": int((on_road & (fu.kind == "block").values).sum()),
                              "posts_stood_back_on_pavement": moved, "left_on_carriageway": {k: int(v) for k, v in left.items()}})
    fu = fu[~(on_road & (fu.kind == "block").values)]

    # paint and cycle tracks on the carriageway, from the same street plan as the kerbs
    drive = osm.ways(lambda t: t.get("highway") in ROAD_WIDTH and t.get("highway") not in ("cycleway", "service") and t.get("area") != "yes")
    drive = shapely.union_all(drive[drive.intersects(grid.build_area())].geometry.values)
    tracks = kerbs.cycle_tracks().intersection(roadway)
    tracks = shapely.union_all([p for p in _polys(tracks.buffer(-0.3).buffer(0.3)) if p.area > 4] or [Polygon()]).intersection(roadway)
    bands = kerbs.zebra(roadway, drive)
    plain_road = roadway.difference(tracks)

    # street life: terraces, bicycles and cars, laid out on the drawn street around what already stands there
    soft = shapely.union_all([g for k, g in covers.items() if k != "gravel"] or [Polygon()])
    blockers = [g.buffer(0.25) for g in fu.geometry.values] + [r.geometry.buffer(r.trunk_r + 0.35) for r in tr.itertuples()]
    sh = shops.load()
    hand_rows = shopfronts.config()
    life, life_stats = streetlife.place(streetlife.load(), roadway, open_ground.difference(soft).difference(wells.buffer(0.5)),
                                        shapely.union_all(b.geometry.values), blockers, shape[3], trees=tr.geometry.values, shops=sh,
                                        galleries=landmarks.galleries(),
                                        seated=[g for g, t_ in zip(*(lambda p_: (p_.geometry.values, p_.tags.values))(osm.pois()))
                                                if t_.get("outdoor_seating") == "yes" and t_.get("amenity") in ("restaurant", "cafe", "bar", "pub")],
                                        lanes=roadway.union(shapely.union_all([g.buffer(0.05) for g in kerbs.layer("separators").geometry.values])),
                                        chairs=shopfronts.chairs(sh, hand_rows), hand=hand_rows)
    life = [o for o in life if not zone.contains(shapely.Point(o["c"][0], o["c"][1]))]
    for o in life:
        o["ix"], o["iy"] = int(np.floor((o["c"][0] - ox) / CELL)), int(np.floor((o["c"][1] - oy) / CELL))
        o["z"] = float(zfun(o["c"][0], o["c"][1])) + (0.0 if o["road"] else KERB)
        solids += streetlife.solids(o) + o.get("fixed", [])      # a terrace laid out by hand: its screens and planted boxes stay
    life_stats["furniture"] = FURNITURE_ON_ROAD
    issues.clear("export")
    f_ = FURNITURE_ON_ROAD
    if f_.get("railings_opened_at_bridge_steps"):
        issues.found("railings_across_steps", f"{f_['railings_opened_at_bridge_steps']} railings of the street plan ran across the steps of a modelled bridge",
                     n=f_["railings_opened_at_bridge_steps"], fixed="opened where the steps come down; the rest of each railing stays", step="export")
    if f_.get("taken_off_bridge_decks"):
        issues.found("railings_across_decks", f"{f_['taken_off_bridge_decks']} railings and posts of the street plan stood on or across bridge decks", n=f_["taken_off_bridge_decks"],
                     fixed="taken off: they follow stairs and arches the plan knows and would close the deck", step="export")
    if PARK_TREES.get("streets_own") or PARK_TREES.get("in_gateways") or PARK_TREES.get("hatchings"):
        issues.found("street_furniture_in_gardens", f"{PARK_TREES.get('streets_own', 0)} bollards, posts and the like of the street plan stood inside railed-in gardens, "
                     f"{PARK_TREES.get('in_gateways', 0)} objects in a gateway, and {PARK_TREES.get('hatchings', 0)} hatchings were filed as railings",
                     n=PARK_TREES.get("streets_own", 0) + PARK_TREES.get("in_gateways", 0) + PARK_TREES.get("hatchings", 0),
                     fixed="taken out: the plan is older than the garden, or the object would shut its gate", step="export")
    t_ = TREE_TALLY
    if t_.get("raised") or t_.get("narrowed"):
        issues.found("tree_crowns_over_quay_walls", f"{t_.get('raised', 0) + t_.get('narrowed', 0)} trees of a lower quay reached over its wall with a crown under the street's level",
                     n=t_.get("raised", 0) + t_.get("narrowed", 0), step="export",
                     fixed=f"{t_.get('raised', 0)} crowns begin over the parapet, {t_.get('narrowed', 0)} trees too short for that keep their crown on the quay, narrowed")
    if left_ := sum(t_.get(k, 0) for k in ("water", "stairway", "deck", "wall")):
        issues.found("trees_that_cannot_stand", f"{left_} trees stood where nothing grows: " + ", ".join(f"{t_[k]} {w}" for k, w in
                     (("water", "in open water"), ("stairway", "on a stairway"), ("deck", "on a bridge deck"), ("wall", "astride a quay wall")) if t_.get(k)),
                     n=left_, fixed="left out", step="export")
    if PARK_TREES.get("symbols"):
        issues.found("garden_symbols_were_borders", f"{PARK_TREES['symbols']} small round symbols of the street plan stood in rows round the lawns of gardens", n=PARK_TREES["symbols"],
                     fixed=f"drawn as the lawns' low borders ({PARK_TREES.get('border_m', 0)} m), not as litter bins", step="export")
    if f_.get("taken_out_of_water"):
        issues.found("furniture_in_water", f"{f_['taken_out_of_water']} objects of the street plan stood in open water", n=f_["taken_out_of_water"], fixed="left out", step="export")
    if f_.get("posts_stood_back_on_pavement"):
        issues.found("posts_off_the_kerb", f"{f_['posts_stood_back_on_pavement']} pavement posts stood just off the kerb, on the carriageway", n=f_["posts_stood_back_on_pavement"],
                     fixed="stood back on the pavement", step="export")
    left_ = sum(v for k, v in f_.get("left_on_carriageway", {}).items() if k in ("bollard", "post", "lamp", "bin"))
    if left_:
        issues.found("posts_on_carriageway", f"{left_} posts, lamps and bins stand on the carriageway: the two street surveys disagree there by more than a step", n=left_, step="export")
    streetlife.PLACED.write_text(json.dumps(life_stats, indent=1))
    (streetlife.PLACED.parent / "streetlife_objects.json").write_text(json.dumps(
        [[o["kind"], round(o["c"][0] - ox, 1), round(o["c"][1] - oy, 1), round(float(o["u"][0]), 3), round(float(o["u"][1]), 3),
          len(o.get("units", o.get("bikes", [])))] for o in life]))

    # real shops: each place goes to the nearest building within 8 m
    near = b.sindex.nearest(sh.geometry.values, max_distance=8.0, return_all=False)
    # hours: each place that has a weekly table is numbered with its row in shops.gpkg + 1 (hours.py)
    hrs = hours.load()
    tables = list(hrs["tables"]) if hrs else []
    rows = [(rw if si < hours.MAX_ROWS else None) for si, rw in enumerate(hrs["rows"])] if hrs and len(hrs["rows"]) == len(sh) else []
    if hrs and not rows:
        issues.found("hours_not_of_these_places", "the hours on disk are of another list of places than the shops step now gives: run the hours step again; every place is drawn open meanwhile", step="export")
    with_hours = bool(rows)
    # With hours switched off only traded fronts need a texel. Keep them open, without
    # assigning hours to any terrace or pavement display.
    if not with_hours:
        tables = [[[[0, 1440]] for _ in range(7)]]
        rows = [[0, 1] if t and i < hours.MAX_ROWS else None for i, t in enumerate(sh.trade)]
    stock = {i: (t, src) for i, (t, src) in enumerate(zip(sh.trade, sh.trade_source), 1) if t}
    row_of = lambda si: si + 1 if si < len(rows) and rows[si] else 0
    # the doors drawn by hand (doors.py), by the building each stands in: the shops of that building keep clear of them
    hand_doors = {}
    if door_list.FOOTING.exists():
        polys = [g for g in b.geometry]
        set_, _, _, which = door_list.place(door_list.config(), [np.asarray(g.simplify(0.05).exterior.coords) - (ox, oy) for g in polys])
        for d_, k in zip(set_, which):
            hand_doors.setdefault(b.bid.iloc[k], []).append((d_["x"] + ox, d_["y"] + oy, d_["s"][0]))
    pois = {}
    for si, bi in zip(*near):
        pois.setdefault(b.bid.iloc[bi], []).append((sh.geometry.iloc[si].x, sh.geometry.iloc[si].y, sh.kind.iloc[si], sh["name"].iloc[si] if isinstance(sh["name"].iloc[si], str) else "", row_of(si)))
    # the fronts drawn by hand (shopfronts.py), by the building of their place: {bid: {(x, y) of the place: entry}}
    hand_fronts, by_shop = {}, {str(e_["shop"]): e_ for e_ in hand_rows if e_.get("shop")}
    def open_wall(pt, bi):
        """The building within 8 m of a listed front's place whose open wall (not shared with a neighbour) is nearest:
        a place mapped inside a building that stands behind another (a café behind its own glazed annex) goes to that one."""
        cand_ = [int(k) for k in b.sindex.query(pt.buffer(8.0)) if not str(b.bid.iloc[int(k)]).startswith("landmark:")]
        dist_ = {}
        for k in set(cand_) | {int(bi)}:
            g_ = b.geometry.iloc[k]
            others = [b.geometry.iloc[j] for j in b.sindex.query(g_.buffer(0.3)) if int(j) != k]
            edge = g_.exterior.difference(shapely.union_all(others).buffer(0.3)) if others else g_.exterior
            dist_[k] = edge.distance(pt) if not edge.is_empty else float("inf")
        k_ = min(dist_, key=dist_.get)
        return k_ if dist_[int(bi)] > 3.0 and dist_[k_] < dist_[int(bi)] - 1.5 else int(bi)

    for si, bi in zip(*near):
        e_ = by_shop.get(shopfronts.handle(sh.osm_type.iloc[si], sh.osm_id.iloc[si]))
        if e_ and not str(b.bid.iloc[bi]).startswith("landmark:"):
            xy_ = (sh.geometry.iloc[si].x, sh.geometry.iloc[si].y)
            bj = open_wall(sh.geometry.iloc[si], bi)
            if bj != bi:                                  # the place moves to the building with the open wall
                pois[b.bid.iloc[bi]] = [q for q in pois.get(b.bid.iloc[bi], []) if (q[0], q[1]) != xy_]
                pois.setdefault(b.bid.iloc[bj], []).append((*xy_, sh.kind.iloc[si], sh["name"].iloc[si] if isinstance(sh["name"].iloc[si], str) else "", row_of(si)))
            hand_fronts.setdefault(b.bid.iloc[bj], {})[xy_] = e_
    # a front tied to its wall (`wall: true`): no row of the shops is surely it, so it stands at its own `at`, on the
    # nearest building within 8 m, as a place of no name and no hours (nothing lettered; its glass never lit)
    # a second front of a place (`with: <id>`), on another building (a café that runs on under the next house): it stands
    # at its own `at` in the same way, but takes the name and the hours of the place of the entry it names
    of_id = {str(e_["id"]): e_ for e_ in hand_rows}
    si_of = {shopfronts.handle(t_, n_): k for k, (t_, n_) in enumerate(zip(sh.osm_type, sh.osm_id))}
    for e_ in hand_rows:
        if (e_.get("wall") or e_.get("with")) and not e_.get("shop"):
            from .common import TO_L93
            X_, Y_ = TO_L93.transform(*e_["at"][:2])
            dd_ = b.geometry.distance(shapely.Point(X_, Y_)).to_numpy()
            bi = int(np.argmin(dd_)) if len(dd_) else -1
            if bi >= 0 and dd_[bi] < 8.0 and not str(b.bid.iloc[bi]).startswith("landmark:"):
                parent = of_id.get(str(e_.get("with")), {})
                si = si_of.get(str(parent.get("shop")))
                place_ = ((X_, Y_, sh.kind.iloc[si], sh["name"].iloc[si] if isinstance(sh["name"].iloc[si], str) else "", row_of(si))
                          if e_.get("with") and si is not None else (X_, Y_, "shop", "", 0))
                pois.setdefault(b.bid.iloc[bi], []).insert(0, place_)
                hand_fronts.setdefault(b.bid.iloc[bi], {})[(X_, Y_)] = e_
    # under the arcades of a hand model: the places whose building is the model, or none, on the wall at the back of the gallery
    drawn = {int(si) for si, bi in zip(*near) if not str(b.bid.iloc[bi]).startswith("landmark:")}
    arc = arcade_runs(landmarks.galleries())
    arc_pois = arcade_places(arc, [(sh.geometry.iloc[si].x, sh.geometry.iloc[si].y, sh.kind.iloc[si], sh["name"].iloc[si] if isinstance(sh["name"].iloc[si], str) else "", row_of(si))
                                   for si in range(len(sh)) if si not in drawn]) if arc else {}
    # a terrace is out while its café is open, a pavement display while its shop is: each goes with the nearest
    # such place; one with none near takes a typical table of its own, in a row after the places
    FRONTS.clear()
    alone, timed_solids, life_rows = [], {}, {"terraces_with_a_place": 0, "terraces_alone": 0, "displays_with_a_place": 0, "displays_alone": 0}
    if with_hours:
        xy = np.array([[g.x, g.y] for g in sh.geometry.values])
        drinks = np.array([k in ("restaurant", "japanese", "cafe", "bar", "fast_food") for k in sh.kind.values])
        numbered = np.array([bool(rw) for rw in rows])
        for o in life:
            if o["kind"] not in ("terrace", "deck", "stall"):
                continue
            what = "displays" if o["kind"] == "stall" else "terraces"
            far = np.hypot(xy[:, 0] - o["c"][0], xy[:, 1] - o["c"][1])
            far[~numbered | (drinks if what == "displays" else ~drinks)] = 1e9
            si = int(np.argmin(far)) if len(far) else -1
            if o.get("place") is not None and numbered[o["place"]]:   # a terrace laid out by hand is its own place's
                si, far[o["place"]] = o["place"], 0.0
            if si >= 0 and far[si] < TERRACE_REACH:
                o["row"] = si + 1
                life_rows[what + "_with_a_place"] += 1
            elif len(sh) + len(alone) < hours.MAX_ROWS:
                week = hours.TYPICAL["terrace" if what == "terraces" else "shop"]
                if week not in tables:
                    tables.append(week)
                alone.append([tables.index(week), 1, len(shops.KINDS) + (what == "displays"), round(float(o["c"][0] - ox), 1), round(float(o["c"][1] - oy), 1), 0, 0])
                o["row"] = len(sh) + len(alone)
                life_rows[what + "_alone"] += 1
            if o.get("row") and o["kind"] != "deck":     # the deck itself stays where it is; its tables go
                for g in streetlife.solids(o):
                    timed_solids[id(g)] = o["row"]
    for k in SHOP_PLACED:
        SHOP_PLACED[k] = 0
    for k in SIGNS:
        SIGNS[k] = 0
    for d_ in (BLINDS, PLAQUES):
        for k in d_:
            d_[k] = 0
    BLIND_AT.clear(); PLAQUE_AT.clear(); SHOP_AT.clear()
    shopfronts.DRAWN.clear(); shopfronts.AT.clear(); shopfronts.MISS.clear()
    FOOT.update(runs=0, moved_over_30cm=0, sloping=0, sloping_followed=0)
    STEEP.clear()
    ROOF_DETAIL.update(dormers=0, chimneys=0)
    lettering.write()
    SHOP_PLACED["places"], SHOP_PLACED["no_building"] = len(sh), len(sh) - len(near[0])

    cent = b.geometry.representative_point()
    b["ix"] = np.floor((cent.x - ox) / CELL).astype(int)
    b["iy"] = np.floor((cent.y - oy) / CELL).astype(int)
    # what stands beyond the cells goes into the nearest one; on the city's grid it is left out, and the map takes
    # that cell from the area that has it (compose.py)
    keys = np.array(list(cells.keys()))

    def home(ix, iy):
        if (ix, iy) in cells:
            return int(ix), int(iy)
        if grid.CITY:
            return None
        k = keys[np.argmin(np.abs(keys[:, 0] - ix) + np.abs(keys[:, 1] - iy))]
        return int(k[0]), int(k[1])
    cell_at = lambda x, y: home(int(np.floor((x - ox) / CELL)), int(np.floor((y - oy) / CELL)))
    for i in b.index[[(ix, iy) not in cells for ix, iy in zip(b.ix, b.iy)]]:
        b.at[i, "ix"], b.at[i, "iy"] = home(b.at[i, "ix"], b.at[i, "iy"]) or (NOWHERE, NOWHERE)
    arc_at = {}
    for k_, r_ in enumerate(arc):
        c_ = cell_at(*((r_["a"] + r_["b"]) / 2))
        if c_:
            arc_at.setdefault(c_, []).append(k_)
    # a hand model wider than a cell (a railway station with its platform roofs) is not put whole into the cell of its
    # largest footprint, which the viewer loads only from 300 m: each of its solids goes into the cell it stands in
    spread, spread_low = {}, {}
    for bid, lm in marks.items():
        at = np.array([landmarks.anchor(h) for h in lm.get("hand", [])]).reshape(-1, 2)
        if len(at) and np.hypot(*(at.max(axis=0) - at.min(axis=0))) > CELL:
            ks = np.column_stack([np.floor((at[:, 0] - ox) / CELL), np.floor((at[:, 1] - oy) / CELL)]).astype(int)
            by_cell = {}
            for i, k in enumerate(ks):
                k = home(int(k[0]), int(k[1]))
                if k:
                    by_cell.setdefault(k, []).append(i)
            spread[bid] = {k: set(v) for k, v in by_cell.items()}
            ring = np.array([q for g_ in _polys(landmarks.footprint(lm)) for q in g_.exterior.coords])      # its walls go down to the lowest ground it stands on
            spread_low[bid] = float(min(zfun(ring[:, 0], ring[:, 1]).min(), lm["ground"] - z0)) - 0.5 if len(ring) else lm["ground"] - z0 - 0.5

    # the floodlit monuments: each one's ground, in the cell its middle lies in (the viewer lights what stands on it)
    lit_at = {}
    for rings_ in [*(landmarks.lit_rings(lm) for lm in landmarks.load() if landmarks.lit(lm)), *([[list(p.exterior.coords) for p in _polys(cf)]] if CHURCH else [])]:
        for ring in rings_:
            c_ = Polygon(ring).representative_point()
            k_ = home(int(np.floor((c_.x - ox) / CELL)), int(np.floor((c_.y - oy) / CELL)))
            if k_:
                lit_at.setdefault(k_, []).append([[round(x - ox, 1), round(y - oy, 1)] for x, y in ring])
    era_of = eras.load()
    read_fronts = fronts.load()
    brick_share = fronts.brick_shares()
    READ_FRONTS.update(read=0, brick_by_share=0)
    levels = dict(zip(*(lambda t: (t.bid, pd.to_numeric(t.nombre_d_etages, errors="coerce")))(heights.load())))
    STOREYS.update(from_the_register=0, by_rule=0)
    # what stood before the furniture (a park's railing, the stairs of a métro entrance, the tables of a terrace),
    # by the cell it stands in, with the row it goes by when it comes and goes with a place
    stood = {}
    for p in solids:
        if not p.is_empty:
            q = p.representative_point()
            k = cell_at(q.x, q.y)
            if k:
                stood.setdefault(k, []).append((p, timed_solids.get(id(p), 0)))
    loc_ = lambda q: [round(q[0] - ox, 2), round(q[1] - oy, 2)]
    park_at, deck_at = {}, {}
    for p_ in park_rows:                                  # a park is its cell's: the one its middle lies in
        q = Polygon(p_["ring"]).buffer(0)
        q = q.representative_point() if not q.is_empty else shapely.Point(p_["ring"][0])
        k = cell_at(q.x, q.y)
        if k:
            park_at.setdefault(k, []).append({"name": p_["name"], "ring": [loc_(q) for q in p_["ring"]],
                                              "gates": [{"a": loc_(g_["a"]), "b": loc_(g_["b"]), "in": g_["in"]} for g_ in p_["gates"]],
                                              "always": p_["always"], "open": p_["open"], "close": p_["close"], **({"low": True} if p_.get("low") else {}),
                                              **({"posted": p_["posted"]} if p_.get("posted") else {})})
    for r in stair_rows:                                  # so is a stairway of the quays: the cell of its top
        k = cell_at(*r["line"][0]) if r["id"] in stair_z else None
        if k:
            pieces_, walls_s = stairs.decks(r, *stair_z[r["id"]])
            stair_at.setdefault(k, []).append({"row": r, "pieces": pieces_, "walls": walls_s})
    # so is a bridge that is walked on: its deck and its two sides, shut wherever the drawn ground beside them falls away
    shut_beside = shapely.union_all([covers.get("water", Polygon()), rail_closed])
    for lm in spans:
        k = cell_at(*lm["at"]) if lm.get("walk") else None
        if k:
            deck_at.setdefault(k, []).append({**lm, "walk": _deck_walls(lm["walk"], lm["ground"], z0, shut_beside, zfun)})
    # what stops the walker at the edge of a deck or a quay street, against what is drawn there (edges.py). Where a wall
    # of a deck has nothing of the bridge's model on it (its ends, past the model's own parapet, where the ground beside
    # still falls away) a parapet is drawn on it at the deck's level: a railing beside a bridge whose sides are iron, else
    # a plain stone parapet like the quay's; where a quay wall has none (beside a building, a bridge), the quay's parapet
    edge_args = ([lm for v in deck_at.values() for lm in v], bank_walls)
    edge_rest = ([w_ for v in stair_at.values() for st in v for w_ in st["walls"]], shapely.union_all(b.geometry.values),
                 shapely.union_all([covers.get("water", Polygon()).difference(walked), rail_closed]),
                 [ln for rl_, _ in quay_marks["railing"] for ln in _each_line(rl_)], spans, z0, zbank)
    _, _, bare_ = edges.audit(*edge_args, bank_parapets, *edge_rest)
    shut_more = {}                                        # the deck's edge beside its own parapet, where nothing stopped the walker
    for lid_, ln in bare_["hand"]:
        shut_more.setdefault(lid_, []).append(ln)
    for v in deck_at.values():
        for lm in v:
            if lm["id"] in shut_more:
                more_ = shapely.line_merge(shapely.union_all(shut_more[lm["id"]]))
                add_ = sorted((shapely.normalize(g_).coords[:] for g_ in shapely.get_parts(more_) if g_.length > 0.3), key=lambda c_: c_[0])
                lm["walk"] = {**lm["walk"], "walls": list(lm["walk"]["walls"]) + [[list(p_) for p_ in c_] for c_ in add_]}
    deck_z = {lm["id"]: edges._deck_height(lm, z0) for v in deck_at.values() for lm in v}
    deck_parapets = sorted(((shapely.normalize(ln.simplify(0.02)), kind_, lid_) for lid_, ln, kind_ in bare_["deck"] if ln.length > 0.3),
                           key=lambda t: t[0].coords[0])
    quay_more = [shapely.normalize(ln.simplify(0.02)) for ln in bare_["quay"] if ln.length > 0.3]
    if quay_more:
        bank_parapets = shapely.MultiLineString(_each_line(bank_parapets) + quay_more)
    edge_figures, edge_found, _ = edges.audit(*edge_args, bank_parapets, *edge_rest, extra=[ln for ln, _, _ in deck_parapets])
    BANKS["edges"] = {**edge_figures, "deck_parapets_drawn_m": round(sum(ln.length for ln, _, _ in deck_parapets), 1),
                      "quay_parapets_added_m": round(sum(ln.length for ln in quay_more), 1)}
    # the booksellers' boxes: none against a bridge's sides or on its deck, none across the head of a stairway
    if book_rows:
        geoms_, _, _, _ = edges._solids(spans, z0)
        against = shapely.union_all(geoms_ + [walked] + [ln.buffer(0.2) for ln, _, _ in deck_parapets] or [Polygon()])
        # (a flight that runs down along the quay wall lies under the parapet, and a box over it is no harm: its top and
        # the street's ground before it are)
        heads_ = shapely.union_all([sh["top"].buffer(1.0) for sh in drawn_stairs] + [sh["head"].buffer(0.3) for sh in drawn_stairs] or [Polygon()])
        shapely.prepare(against); shapely.prepare(heads_)
        for o_ in book_rows:
            fp_ = bookstalls.footprint(o_)
            what_ = "against a bridge" if against.intersects(fp_) else "across a stairway's head" if heads_.intersects(fp_) else None
            if what_:
                edge_found.append({"what": f"a bookseller's box {what_}", "on": "quay", "bridge": None, "at": [float(o_["p"][0]), float(o_["p"][1])], "length_m": bookstalls.BOX_L})
        BANKS["edges"]["bookstalls_misplaced"] = sum(f_["what"].startswith("a bookseller") for f_ in edge_found)
    _keep(OUT / "edges.json", json.dumps({"figures": BANKS["edges"], "found": [{**f_, "at": [round(f_["at"][0] - ox, 1), round(f_["at"][1] - oy, 1)]}
                                                                              for f_ in edge_found]}, indent=1, ensure_ascii=False))
    for f_ in edge_found[:40]:
        issues.found("edge_rule", f"{f_['bridge'] or 'a quay street'}: {f_['what']}, {f_['length_m']} m ({f_['on']})", where=tuple(f_["at"]), step="export",
                     todo="draw what stops the walker there (the bridge's parapet, the quay's) or take the wall away: see out/edges.json")
    if len(edge_found) > 40:
        issues.found("edge_rule", f"and {len(edge_found) - 40} more stretches of edge where what stops the walker and what is drawn part", step="export",
                     todo="see out/edges.json")

    def wall_bits(g_):
        """Lines as walls for the viewer: each straight stretch by itself, two points in the area's frame."""
        out_ = []
        for ln in ([q_ for q__ in g_ for q_ in _each_line(q__)] if not hasattr(g_, "geom_type") else _each_line(g_)):
            c_ = np.asarray(ln.coords)[:, :2]
            out_ += [[[round(float(a_[0] - ox), 2), round(float(a_[1] - oy), 2)], [round(float(b_[0] - ox), 2), round(float(b_[1] - oy), 2)]] for a_, b_ in zip(c_[:-1], c_[1:])
                     if np.hypot(*(b_ - a_)) > 0.05]
        return out_

    def rings(p):
        p = orient(p, 1.0)
        return [[[round(x - ox, 2), round(y - oy, 2)] for x, y in np.asarray(r.coords)[:-1]]
                for r in [p.exterior, *p.interiors]]

    shops_top = {"places": len(sh), "no_building": len(sh) - len(near[0])}
    # the walls as the layer of what is painted on them needs them (wallspans.py; the layer is graffiti_rule.py's)
    clean_ = set(pois) | set(hand_doors) | set(hand_fronts) | set(gables)
    schools_ = osm.ways(lambda t: t.get("amenity") in ("school", "kindergarten", "college"))
    schools_ = shapely.union_all([Polygon(g_.coords).buffer(1.0) for g_ in schools_.geometry.values if g_.is_closed and len(g_.coords) > 3] or [Polygon()])
    if not schools_.is_empty:
        clean_ |= set(b.bid[b.geometry.representative_point().within(schools_).values])
    _art_walls(b, shape, clean_, era_of, read_fronts, brick_share, levels, profiles, zfun, zstreet, zlow, zbed, quays, zone,
               bank_faces, rail_faces, stretches, home, ox, oy, z0)
    # the shops whose rolled-down shutter carries a tag, by their row (g: index + 1 into the shops), for the side files
    shutter_tagged = {i + 1 for i in wallspans.shutter_tags([(g_.x, g_.y) for g_ in sh.geometry.values], ox, oy)}

    def one(key):
        """One cell, whole without its neighbours: its mesh, written and packed, and what its side file holds (gather.py)."""
        ix, iy = key
        box = cells[key]
        was = {k: dict(v) for k, v in TALLY.items()}, {k: len(v) for k, v in LISTS.items()}
        mine = [o for o in life if (o["ix"], o["iy"]) == key]
        here = stood.get(key, [])
        # the places of this cell are numbered in it, from 1: those of its fronts, of its terraces, and of the tables that stand in it
        own = {q[4] for bid in b.bid[(b.ix == ix) & (b.iy == iy)] for q in pois.get(bid, ()) if q[4]}
        own |= {q[4] for k in arc_at.get(key, ()) for q in arc_pois.get(k, ()) if q[4]}
        used = sorted(own | {o["row"] for o in mine if o.get("row")} | {row for _, row in here if row})
        loc = {g: k + 1 for k, g in enumerate(used)}
        def local_places(points):
            return [(x, y, kind, name, loc.get(row, 0), *stock.get(row, ("", ""))) for x, y, kind, name, row in points]

        placed = lambda bid: local_places(pois[bid]) if bid in pois else None
        c_posts, c_solids = [], [p for p, _ in here]
        m = Mesh()
        sel = b[(b.ix == ix) & (b.iy == iy)]
        for r in sel.itertuples():
            ring = np.asarray(r.geometry.exterior.coords)
            zs = zfun(ring[:, 0], ring[:, 1])
            g = r.ground_z - z0
            hsh = zlib.crc32(r.bid.encode())
            era, second = era_of.get(r.bid, 0), (hsh >> 8) & 255
            if era and not r.bid.startswith("landmark:"):
                pr = profiles.get(r.bid)
                st = _storeys(levels.get(r.bid), pr[0] if pr else r.height, pr[2] - pr[0] if pr else 0.0)
                second = (second & 15) | (st << 4)
                STOREYS["from_the_register" if st else "by_rule"] += 1
            first = hsh & 255
            if era and r.bid in read_fronts:          # what the fronts step read from photographs picks the period's variant
                seen = read_fronts[r.bid]
                first = fronts.first_byte(first, era, seen)
                READ_FRONTS["read"] += 1
            elif era in brick_share and not r.bid.startswith("landmark:"):   # not read: brick as often as the read fronts of its period
                first = fronts.first_byte(first, era, fronts.by_share(first, second, brick_share[era]))
                READ_FRONTS["brick_by_share"] += 1
            hs, low = (first, second, era), float(min(zs.min(), g)) - 0.5
            if CHURCH and r.bid == church.BID:
                church.add(m, g, low, CLASS_WALL, CLASS_ROOF, _triangulate, _runs)
                # its east end lies beyond the last cell: a plain apron of paving goes with the church itself
                apron = church.footprint().buffer(CHURCH_APRON).difference(shapely.union_all(list(cells.values()))).difference(church.footprint().buffer(-0.5))
                if not apron.is_empty:
                    ax, ay = apron.bounds[:2]
                    add_surface(m, apron, shapely.box(ax, ay, ax + CELL, ay + CELL), CLASS_PAVEMENT, KERB, zfun)
                continue
            if r.bid.startswith("landmark:"):
                if r.bid in marks and r.bid not in spread:
                    landmarks.add(m, marks[r.bid], g, low, CLASS_WALL, CLASS_ROOF, _triangulate, _runs, hs[:2])
                continue
            prof = [g + v for v in profiles[r.bid]] if r.bid in profiles else None
            for gb in gables.get(r.bid, ()):
                add_gable(m, gb, prof[0] if prof else g + r.height, g, hs, zfun)
            if not r.geometry.intersects(cut):
                add_building(m, r.geometry, low, g, g + r.height, hs, prof=prof, shape=shape, pois=placed(r.bid), zfun=zfun, doors=hand_doors.get(r.bid, ()),
                             hand=hand_fronts.get(r.bid))
                continue
            # a passage runs through: the building stands either side of it and bridges it above head height
            for p in _polys(r.geometry.difference(cut)):
                add_building(m, p, low, g, g + r.height, hs, prof=prof, shape=shape, pois=placed(r.bid), zfun=zfun, doors=hand_doors.get(r.bid, ()),
                             hand=hand_fronts.get(r.bid))
            clear = float(zs.max()) + passage_clear.get(r.bid, PASSAGE_CLEARANCE)
            if (prof[0] if prof else g + r.height) > clear + 0.5:
                for p in _polys(r.geometry.intersection(cut)):
                    add_building(m, p, clear, g, g + r.height, hs, soffit=True, prof=prof, shape=shape)
        c_solids += shopfronts.SOLIDS                     # an enclosed terrace of a front drawn by hand
        shopfronts.SOLIDS.clear()
        for k in arc_at.get(key, ()):                     # the fronts under the arcades of a hand model
            add_arcade(m, arc[k], local_places(arc_pois.get(k, ())), z0)
        for bid, by_cell in spread.items():               # a landmark wider than a cell: each cell holds the solids that stand in it
            if (ix, iy) in by_cell:
                lm, hsh = marks[bid], zlib.crc32(bid.encode())
                g = lm["ground"] - z0
                landmarks.add(m, lm, g, spread_low[bid], CLASS_WALL, CLASS_ROOF, _triangulate, _runs, (hsh & 255, (hsh >> 8) & 255), only=by_cell[(ix, iy)])
        tsel = tr[(tr.ix == ix) & (tr.iy == iy)]
        for r in tsel.itertuples():
            hsh = zlib.crc32(str(r.idbase).encode())
            add_tree(m, r.geometry.x, r.geometry.y, float(zfun(r.geometry.x, r.geometry.y)) + KERB, r.height, r.crown_r, r.crown_base, r.trunk_r,
                     (hsh & 255, (hsh >> 8) & 255))
        seats = []

        def seat(p, face, height, row, covered, toward):
            # Centre of the seat (including raised decks and high stools), facing, local hours row
            # (-1 for a bench), shelter, and which side the table or companion is on (+1 left).
            seats.append([round(p[0] - ox, 2), round(p[1] - oy, 2), round(height, 2),
                          round(np.degrees(np.arctan2(face[1], face[0])), 1), row, int(covered), toward])

        fsel = fu[(fu.ix == ix) & (fu.iy == iy)]
        for r in fsel.itertuples():
            hsh = zlib.crc32(f"f{r.fid}".encode())
            add_furniture(m, r.kind, r.geometry, float(r.z), r.height, r.radius, (r.road_dx, r.road_dy),
                          (hsh & 255, (hsh >> 8) & 255), seat)
            if r.kind == "lamp":   # a tall mast holds its light 1.3 m out over the carriageway
                arm = np.array([r.road_dx, r.road_dy], float)
                arm = arm / max(np.hypot(*arm), 1e-6) * (1.3 if r.height > 5.0 else 0.0)
                LIGHTS.append([r.geometry.x + arm[0], r.geometry.y + arm[1], r.height])
            for sol in furniture_solids(r.kind, r.geometry, r.radius, (r.road_dx, r.road_dy)):
                if sol[0] == "post":
                    c_posts.append([round(sol[1] - ox, 2), round(sol[2] - oy, 2), round(sol[3], 2)])
                elif not sol[1].is_empty:
                    c_solids.append(sol[1])
        for o in mine:
            streetlife.add(m, o, o["z"], (loc[o["row"]], TIMED_OUT) if o.get("row") else None, seat)
        for k, e in enumerate(entrances):
            if box.contains(shapely.Point(e["top"])):
                hsh = zlib.crc32(f"m{k}".encode())
                add_metro(m, e, float(zfun(*e["top"])) + KERB, (hsh & 255, (hsh >> 8) & 255))
        for o_ in play_rows:
            if box.contains(shapely.Point(o_["c"])):
                playgrounds.add(m, o_, float(zfun(*o_["c"])) + KERB)
        for o_ in boat_rows:
            if box.contains(shapely.Point(o_["c"])):
                boats.add(m, o_, o_["level"] - z0)
        for st in stair_at.get(key, []):
            sh_ = zlib.crc32(f"stairs{st['row']['id']}".encode())
            zt, zf = stair_z[st["row"]["id"]]
            under_ = np.asarray(stair_shapes[st["row"]["id"]]["whole"].exterior.coords)
            stairs.add(m, st["row"], zt, zf, min(zf, float(zlow(under_[:, 0], under_[:, 1]).min()) + KERB) - 0.4, (sh_ & 255, (sh_ >> 8) & 255))
        for k_, p_ in enumerate(park_rows):
            ph = zlib.crc32(f"park{k_}".encode())
            ph = (ph & 255, (ph >> 8) & 255)
            for f in p_["fence"]:
                # a garden on a quay wall's top (the square Barye) has its railing over the wall's foot, in plan where the
                # lower quay's sheet begins: it stands on the street's sheet unless the garden's own ground beside it is quay
                # (decided part by part, each part of the railing over the quays as a whole, whatever cells it crosses: a
                # railing that only touches the quays keeps the ground it stands on)
                fl_ = LineString(f)
                parts_ = [(ln_, zfun) for ln_ in _each_line(fl_.intersection(box))]
                if not quays.is_empty and fl_.intersects(quays):
                    ring_ = Polygon(p_["ring"]).buffer(0)
                    up_ = [q_ for q_ in _each_line(fl_.intersection(quays))
                           if (in_ := q_.buffer(1.5).intersection(ring_)).area > 0 and in_.intersection(quays).area < 0.5 * in_.area]
                    if up_:
                        up_ = shapely.union_all(up_)
                        parts_ = [(q_, zfun) for q_ in _each_line(fl_.difference(up_).intersection(box))] \
                                 + [(q_, zstreet) for q_ in _each_line(up_.intersection(box))]
                for ln, zf_ in parts_:
                    if ln.length > 0.2:
                        add_park_fence(m, ln, zf_, ph, low=p_.get("low", False))
            for j_, h in enumerate(p_["hedge"]):
                hp = Polygon(h).buffer(0)
                c_ = hp.representative_point()
                if box.contains(c_) and not hp.is_empty:
                    hz = float(zfun(c_.x, c_.y)) + KERB
                    if p_.get("low"):      # shrubs, not a clipped hedge: clumps of their own size, most of them above the railing
                        rng_ = np.random.default_rng(zlib.crc32(f"shrub{k_},{j_}".encode()))
                        add_slab(m, hp.simplify(0.08), hz - 0.3, hz + 0.45, (CLASS_TREE, ph[0], ph[1], PLANTING))
                        edge_, x0_, y0_, x1_, y1_ = LineString(p_["ring"]), *hp.bounds
                        for iy_, gy_ in enumerate(np.arange(y0_ + 0.5, y1_, SHRUB_STEP * 0.87)):
                            for gx_ in np.arange(x0_ + 0.5 + (SHRUB_STEP / 2 if iy_ % 2 else 0.0), x1_, SHRUB_STEP):
                                q_ = shapely.Point(gx_ + rng_.uniform(-0.3, 0.3), gy_ + rng_.uniform(-0.3, 0.3))
                                if hp.contains(q_):
                                    r_ = min(rng_.uniform(0.95, 1.45), max(0.5, edge_.distance(q_) - 0.08))
                                    add_shrub(m, q_.x, q_.y, float(zfun(q_.x, q_.y)) + KERB, r_, rng_.uniform(1.25, 2.3) * min(1.0, 0.55 + r_ / 2.0),
                                              (CLASS_TREE, ph[0], (ph[1] + int(rng_.integers(0, 110))) % 256, PLANTING), rng_)
                        continue
                    add_slab(m, hp.buffer(-0.12).simplify(0.05), hz - 0.3, hz + HEDGE_H - 0.12, (CLASS_TREE, ph[0], (ph[1] + 40) % 256, PLANTING))
                    add_slab(m, hp.simplify(0.05), hz - 0.3, hz + HEDGE_H - 0.3, (CLASS_TREE, ph[0], ph[1], PLANTING))
            for g_ in p_["gates"]:
                for e in ("a", "b"):
                    if box.contains(shapely.Point(g_[e])):
                        gz = float(zfun(*g_[e])) + KERB
                        if p_.get("low"):  # a low railing's gate hangs on an iron post, not between stone piers
                            add_prism(m, g_[e][0], g_[e][1], 0.05, gz - 0.2, gz + LOW_POST, 4, (CLASS_TREE, ph[0], ph[1], PARK_GREEN))
                            continue
                        add_slab(m, shapely.Point(g_[e]).buffer(0.2, quad_segs=1), gz - 0.3, gz + PIER_H, (CLASS_TREE, ph[0], ph[1], PALE))
                        add_slab(m, shapely.Point(g_[e]).buffer(0.26, quad_segs=1), gz + PIER_H, gz + PIER_H + 0.1, (CLASS_TREE, ph[0], ph[1], PALE), bottom=True)
        if box.intersects(rail_near):
            rh = zlib.crc32(f"rail{ix},{iy}".encode())
            rh = (rh & 255, (rh >> 8) & 255)
            for ln in _each_line(rail_tracks.intersection(box)):
                add_track(m, ln, zbed, rh)
            for ln in _each_line(rail_fences.intersection(box)):
                add_fence(m, ln, zrim, rh)
            for ln in _each_line(rail_walls.intersection(box)):
                add_fence(m, ln, zrim, rh, wall=True)
            for ln in _each_line(rail_parapets.intersection(box)):
                add_fence(m, ln, zmax, rh, wall=True, high=RIM_H)
            for ln in _each_line(rail_faces.intersection(box)):
                add_retaining(m, ln, zbed, zstreet, ox, oy, rh)
            for ln in _each_line(rail_mouths.intersection(box)):
                add_mouth(m, ln, zbed, zstreet, zone, rh)
            for px, py, turn in rail_piers:
                if box.contains(shapely.Point(px, py)):
                    pier = shapely.affinity.rotate(shapely.box(px - PIER_W / 2, py - PIER_W / 2, px + PIER_W / 2, py + PIER_W / 2), turn, origin=(px, py))
                    add_slab(m, pier, float(zbed(px, py)) - 0.25, float(zmax(px, py)) + KERB + RIM_H + 0.15, (CLASS_TREE, rh[0], rh[1], PALE))
            for p in rail_platforms:
                add_platform(m, p, box, zbed, rh)
        low_here = quays.intersection(box) if not quays.is_empty and box.intersects(bank_near) else Polygon()
        span_here = span_wet.intersection(box) if not span_wet.is_empty and box.intersects(span_wet) else Polygon()

        pav_here = [(p_.intersection(box), code, ang) for p_, code, ang in quay_marks["paving"] if p_.intersects(box)]

        def put(geom, cls, dz, on, alpha):
            """A class of ground, and on a piece of config/quays.yaml that names its paving, its hard ground in that paving."""
            # (gravel too: on a quay it is the aerial picture's guess, and the hand file says what the ground is)
            if pav_here and cls in (CLASS_ROAD, CLASS_PAVEMENT, CLASS_GROUND) and alpha in (255, COVER["gravel"]):
                geom = geom.intersection(box)
                for p_, code, ang in pav_here:
                    add_surface(m, geom.intersection(p_), box, cls, dz, on, 255, (code, ang))
                    geom = geom.difference(p_)
            add_surface(m, geom, box, cls, dz, on, alpha)

        def lay(geom, cls, dz, alpha=255, on=zstreet):
            """A class of ground on its sheet: on a lower quay, the quay's."""
            if on is zstreet and not span_here.is_empty:  # nothing of the street's under a modelled bridge, over its water
                geom = geom.intersection(box).difference(span_here)
            if low_here.is_empty or on is not zstreet:
                return put(geom, cls, dz, on, alpha)
            part = geom.intersection(box)
            put(part.difference(low_here), cls, dz, zstreet, alpha)
            put(part.intersection(low_here), cls, dz, zlow, alpha)
        # the stone coping along a kerb line, a hand's breadth proud of the quay, and the bollards on it (quays.marks)
        for strip, fn_ in quay_marks["coping"]:
            for p_ in _polys(strip.intersection(box)):
                for q_ in _polys(shapely.intersection(p_, shapely.MultiPolygon([shapely.box(x_, y_, x_ + 2.0, y_ + 2.0)
                                                                             for x_ in np.arange(p_.bounds[0], p_.bounds[2], 2.0)
                                                                             for y_ in np.arange(p_.bounds[1], p_.bounds[3], 2.0)]))):
                    c_ = q_.representative_point()
                    zc = float(fn_(np.array([c_.x]), np.array([c_.y]))[0]) - z0 + KERB
                    add_slab(m, q_, zc - 0.3, zc + 0.06, (CLASS_KERB, 0, 0, 255))
        for bx_, by_, fn_, kind_ in quay_marks["bollards"]:
            if box.contains(shapely.Point(bx_, by_)):
                zc = float(fn_(np.array([bx_]), np.array([by_]))[0]) - z0 + KERB + 0.06
                if kind_ == "bollard":                    # cast iron, black: a waisted post and its cap
                    add_prism(m, bx_, by_, 0.11, zc, zc + 0.42, 8, (CLASS_TREE, 9, 9, DARK), taper=0.8)
                    add_prism(m, bx_, by_, 0.15, zc + 0.42, zc + 0.48, 8, (CLASS_TREE, 9, 9, DARK))
                else:                                     # a service post, painted pale green, with a darker cap
                    add_prism(m, bx_, by_, 0.13, zc, zc + 1.05, 8, (CLASS_TREE, 9, 9, METAL))
                    add_prism(m, bx_, by_, 0.16, zc + 1.05, zc + 1.15, 8, (CLASS_TREE, 9, 9, DARK))
        for rl_, fn_ in quay_marks["railing"]:           # an iron railing on the coping (quays.marks)
            for ln in _each_line(rl_.intersection(box)):
                add_fence(m, ln, lambda x, y, fn_=fn_: fn_(x, y) - z0 + 0.06, (7, 7))
        if not bank_parapets.is_empty and box.intersects(bank_parapets):
            bh = zlib.crc32(f"bank{ix},{iy}".encode())
            shore_here = bank_shore.intersection(box.buffer(1.0)).buffer(0.1)
            bh = (bh & 255, (bh >> 8) & 255)
            # (each line as it lies in this cell, turned its own way round: its panels then depend on nothing beyond the
            # cell, and a wall changed a kilometre down the river does not shift them here)
            for ln in _each_line(shapely.normalize(_lines_each(bank_parapets, lambda l_: l_.intersection(box).difference(shore_here)))):
                add_fence(m, ln, zbank, bh, wall=True, high=RIM_H)
            for ln in _each_line(shapely.normalize(_lines_each(bank_shore, lambda l_: l_.intersection(box)))):       # straight over the water: the street's own level
                add_fence(m, ln, zstreet, bh, wall=True, high=RIM_H)
            for ln in _each_line(shapely.normalize(_lines_each(bank_faces, lambda l_: l_.intersection(box)))):
                add_retaining(m, ln, zlow, zstreet, ox, oy, bh)
            for o_ in book_rows:                          # the booksellers' boxes on it (bookstalls.py)
                if box.contains(shapely.Point(o_["p"])):
                    zb_ = zstreet if shore_here.contains(shapely.Point(o_["p"])) else zbank
                    bookstalls.add(m, o_, float(zb_(*o_["p"])) + KERB + RIM_H)
        for ln_, kind_, lid_ in deck_parapets:            # on a deck's wall that has nothing of its model on it (see edges)
            if box.intersects(ln_):
                zd_ = (lambda f_: lambda x, y: np.array([f_(a_, b_) if f_(a_, b_) is not None else float(zfun(a_, b_)) for a_, b_ in zip(np.atleast_1d(x), np.atleast_1d(y))]) - KERB)(deck_z[lid_])
                dh_ = zlib.crc32(f"deck{ix},{iy}".encode())
                for q_ in _each_line(shapely.normalize(ln_.intersection(box))):
                    if kind_ == "stone":
                        add_fence(m, q_, zd_, (dh_ & 255, (dh_ >> 8) & 255), wall=True, high=RIM_H)
                    else:
                        add_deck_rail(m, q_, zd_, (dh_ & 255, (dh_ >> 8) & 255))
        lay(plain_road, CLASS_ROAD, 0.0)
        lay(tracks, CLASS_ROAD, 0.0, ROAD_TRACK)
        lay(bands, CLASS_ROAD, 0.035, ROAD_PAINT)
        lay(pavement, CLASS_PAVEMENT, KERB)
        lay(ground, CLASS_GROUND, KERB)
        for name, geom in covers.items():
            if name == "water":
                geom = geom.difference(levelled)          # what has no measured level stays painted on the ground
            lay(geom, CLASS_GROUND, KERB - (0.1 if name == "water" else 0.0), COVER[name], zbed if name == "rail" else zstreet)
        for geom, lvl, _ in stretches:
            add_surface(m, geom, box, CLASS_GROUND, 0.0, lambda x, y, lvl=lvl: np.full(np.shape(x), lvl), COVER["water"])
            add_quay(m, geom, box, lvl, zfun if not low_here.is_empty else zstreet, levelled)
        for k, (leaf, lo, hi) in enumerate(gates):
            if box.contains(leaf.representative_point()):
                add_slab(m, leaf, lo - 0.3, hi, (CLASS_TREE, k, 77, WOOD))
        for lm in spans:                                  # a bridge's hand model, on the bank's level
            if box.contains(shapely.Point(lm["at"])):
                hsh = zlib.crc32(lm["id"].encode())
                gz = lm["ground"] - z0 + KERB
                landmarks.add(m, lm, gz, gz, CLASS_WALL, CLASS_ROOF, _triangulate, _runs, (hsh & 255, (hsh >> 8) & 255))
        for k, p in enumerate(pitches):  # a boules pitch has a low timber edge
            if box.contains(p.representative_point()):
                c = np.asarray(p.exterior.simplify(0.2).coords)
                zp = float(zfun(c[0, 0], c[0, 1])) + KERB
                for a2, b2 in zip(c[:-1], c[1:]):
                    add_slab(m, LineString([a2, b2]).buffer(0.06, cap_style="square"), zp - 0.05, zp + 0.12, (CLASS_TREE, k, 77, WOOD))
        add_kerbs(m, roadway if span_here.is_empty else roadway.intersection(box.buffer(1.0)).difference(span_here.buffer(0.3)), box, zfun if not low_here.is_empty else zstreet)
        name = grid.cell_name(ix, iy)
        entry = None
        if m.n:
            tmp = CELLS_DIR / f"_raw_{name}.glb"
            pos, nrm, col, uv0, uv1, idx = m.arrays()
            uv0 = uv0.astype(np.float64)  # flat surfaces carry Lambert-93 here; shift to local before float32
            cls = col[:, 0] & 7
            flat = (cls != CLASS_WALL) & (cls != CLASS_KERB) & (cls != CLASS_TREE)
            uv0[flat, 0] -= ox; uv0[flat, 1] -= oy
            # col r holds the class as an integer 0..6, and 8 * the building's period on walls and roofs: the class
            # is spread over the byte range for a robust decode, and the period (under 20) rides in what is left over
            col = col.copy(); col[:, 0] = cls * 40 + (col[:, 0] >> 3)
            gl_pos = np.column_stack([pos[:, 0] - ox, pos[:, 2], -(pos[:, 1] - oy)])
            gl_nrm = np.column_stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]])
            write_glb(tmp, gl_pos, gl_nrm, col, uv0, uv1, idx, {"name": name, "ix": ix, "iy": iy})
            out = CELLS_DIR / f"{name}.glb"
            meshopt(tmp, out)
            lx, ly = box.bounds[0] - ox, box.bounds[1] - oy
            entry = {"name": name, "ix": ix, "iy": iy, "file": out.name, "bytes": out.stat().st_size,
                     "bytes_uncompressed": tmp.stat().st_size,
                     "bounds": [round(lx, 3), round(ly, 3), round(lx + CELL, 3), round(ly + CELL, 3)],
                     "height": [round(float(gl_pos[:, 1].min()), 2), round(float(gl_pos[:, 1].max()), 2)],
                     "triangles": int(len(idx) // 3), "vertices": int(m.n), "buildings": int(len(sel)), "trees": int(len(tsel)), "furniture": int(len(fsel)),
                     "in_test_area_fraction": round(box.intersection(area).area / box.area, 4)}
            tmp.unlink(missing_ok=True)
        since = lambda k: LISTS[k][was[1][k]:]
        front_of = {f[0]: f[1:] for f in since("fronts")}
        beside = {o["row"]: o["kind"] for o in mine if o.get("row")}
        tabs, hrows = [], []
        for g in used:
            if g <= len(sh):
                rw, pt = rows[g - 1], sh.geometry.iloc[g - 1]
                week, assumed, x, y = tables[rw[0]], rw[1], pt.x, pt.y
                # the tables of a terrace whose café stands in the next cell: a row of their own here, with the café's table
                kind = shops.KINDS.index(sh.kind.iloc[g - 1]) if g in own else len(shops.KINDS) + (beside.get(g) == "stall")
            else:
                a = alone[g - len(sh) - 1]
                week, assumed, kind, x, y = tables[a[0]], a[1], a[2], a[3] + ox, a[4] + oy
            x, y, nx, ny = front_of.get(loc[g]) or (x, y, 0, 0)
            if week not in tabs:
                tabs.append(week)
            hrows.append([tabs.index(week), assumed, kind, round(x - ox, 1), round(y - oy, 1), round(nx, 2), round(ny, 2)])
            if g in own and g in stock:
                hrows[-1].append(trades.ID[stock[g][0]])
            if g in own and g in shutter_tagged:          # its shutter, when down, carries a tag (wallspans.shutter_tags)
                hrows[-1] += [0] * (8 - len(hrows[-1])) + [1]
        mouths = [e for e in entrances if box.contains(shapely.Point(e["top"]))]
        return {
            "cell": [ix, iy], "entry": entry,
            "buildings": [{"id": r.bid, "rings": rings(p.simplify(0.05))} for r in sel.itertuples()
                          for p in (_polys(r.geometry.difference(cut)) if r.geometry.intersects(cut) else [r.geometry])],
            # x, y, trunk and crown radius; then the crown's base and the tree's top over its ground, for the sun's shadows (shade.py)
            "trees": [[round(r.geometry.x - ox, 2), round(r.geometry.y - oy, 2), round(r.trunk_r, 2), round(r.crown_r, 1), round(r.crown_base, 1), round(r.height, 1)]
                      for r in tsel.itertuples()],
            "seats": seats,
            "posts": c_posts,
            "solids": [rings(p)[0] for p in c_solids],
            # [which of `solids`, the place's number in this cell]: the tables of a terrace, which stand there only while the place is open
            "timed": [[k, loc[row]] for k, (_, row) in enumerate(here) if row],
            # the two sides of each bridge that is walked on, as walls: it is entered at its ends. With them the walls
            # of the river's quays and the sides of their stairways. `over`: the sides of a bridge that passes over a
            # lower quay, walls only to who is on the bridge; `under`: the quay wall and the water's edge under a
            # bridge, walls only to who is on the quay
            "walls": [[[round(x - ox, 2), round(y - oy, 2)] for x, y in side] for lm in deck_at.get(key, []) for k_, side in enumerate(lm["walk"]["walls"])
                      if not LineString(side).intersects(bank_low) or k_ in lm["walk"].get("walls_both", ())]
                     + wall_bits(bank_walls.intersection(box)) + [w_ for st in stair_at.get(key, []) for w_ in wall_bits(LineString(w__) for w__ in st["walls"])],
            "over": [[[round(x - ox, 2), round(y - oy, 2)] for x, y in side] for lm in deck_at.get(key, []) for k_, side in enumerate(lm["walk"]["walls"])
                     if LineString(side).intersects(bank_low) and k_ not in lm["walk"].get("walls_both", ())],
            "under": wall_bits(bank_under.intersection(box))
                     + [[[round(x - ox, 2), round(y - oy, 2)] for x, y in side] for lm in deck_at.get(key, []) for side in lm["walk"].get("walls_under", [])],
            "metro": [[round(e["top"][0] - ox, 2), round(e["top"][1] - oy, 2), e["name"]] for e in mouths],
            # every light, in decimetres from the origin: street lamps, and one over the mouth of each métro entrance
            "lamps": [[round((x - ox) * 10), round((y - oy) * 10), round(h * 10)] for x, y, h in [*since("lights"), *([e["top"][0], e["top"][1], 3.4] for e in mouths)]],
            "hours": {"tables": tabs, "rows": hrows},
            "parks": park_at.get(key, []),
            "lit": lit_at.get(key, []),
            "decks": [{"name": lm["name"], "ring": [[round(x - ox, 2), round(y - oy, 2)] for x, y in pc["ring"]],
                       "o": [round(pc["o"][0] - ox, 2), round(pc["o"][1] - oy, 2)], "u": [round(v, 5) for v in pc["u"]],
                       "profile": [[a, round(zz + lm["ground"] - z0 + KERB, 3)] for a, zz in pc["profile"]]} for lm in deck_at.get(key, []) for pc in lm["walk"]["pieces"]]
                     + [{"name": f"stairs {st['row']['id']}", "ring": [[round(x - ox, 2), round(y - oy, 2)] for x, y in pc["ring"]],
                         "o": [round(pc["o"][0] - ox, 2), round(pc["o"][1] - oy, 2)], "u": [round(v, 5) for v in pc["u"]], "profile": pc["profile"]}
                        | ({"from": [round(float(stair_shapes[st["row"]["id"]]["at"][0]) - ox, 2), round(float(stair_shapes[st["row"]["id"]]["at"][1]) - oy, 2)]} if pc is st["pieces"][0] else {})
                        for st in stair_at.get(key, []) for pc in st["pieces"]],
            # a tally keyed by what was drawn (the hand fronts, by entry) holds in a worker every key an earlier cell of the
            # same worker drew: its zeros are left out, or a cell's side file would change with the cells made before it
            "counts": {k: {kk: d for kk in v if (d := int(v[kk]) - int(was[0][k].get(kk, 0))) or k != "hand"} for k, v in TALLY.items()},
            "at": {"blind": [[round(x - ox, 1), round(y - oy, 1), round(nx, 2), round(ny, 2), k, kind, row] for x, y, nx, ny, k, kind, row in since("blind")],
                   "plaque": [[round(x - ox, 1), round(y - oy, 1), round(nx, 2), round(ny, 2), name_] for x, y, nx, ny, name_ in since("plaque")],
                   "steep": [[d, round(x - ox, 1), round(y - oy, 1), yaw, f, st] for d, x, y, yaw, f, st in since("steep")],
                   "hand": [[k_, round(x0 - ox, 1), round(y0 - oy, 1), round(x1 - ox, 1), round(y1 - oy, 1), round(nx, 2), round(ny, 2)]
                            for k_, x0, y0, x1, y1, nx, ny in since("hand")],
                   "hand_miss": [list(t) for t in since("hand_miss")]},
        }

    def made_from(key):
        """The fingerprint of everything `one(key)` reads, cut to the cell as `one` cuts it (memo.Digest: exact to
        the bit). When `one` is changed to read something more, this must read it too: COVERED is checked."""
        ix, iy = key
        box = cells[key]
        d = memo.Digest()
        d("cell", key, box.bounds, ox, oy, z0, brick_share)
        mine = [o for o in life if (o["ix"], o["iy"]) == key]
        here = stood.get(key, [])
        own = {q[4] for bid in b.bid[(b.ix == ix) & (b.iy == iy)] for q in pois.get(bid, ()) if q[4]}
        own |= {q[4] for k in arc_at.get(key, ()) for q in arc_pois.get(k, ()) if q[4]}
        used = sorted(own | {o["row"] for o in mine if o.get("row")} | {row for _, row in here if row})
        loc = {g: k + 1 for k, g in enumerate(used)}
        places = lambda points: [(x, y, kind, name, loc.get(row, 0), *stock.get(row, ("", ""))) for x, y, kind, name, row in points]
        # the street life, the solids that stood before the furniture, and the places of the cell, by their number in it
        d("life", [{**o, "row": loc.get(o["row"], 0)} if o.get("row") else o for o in mine])
        d("stood", [(p, loc.get(row, 0) if row else 0) for p, row in here])
        beside = {o["row"]: o["kind"] for o in mine if o.get("row")}
        for g in used:
            if g <= len(sh):
                rw = rows[g - 1] if g - 1 < len(rows) else None
                d("place", rw, tables[rw[0]] if rw else None, sh.geometry.iloc[g - 1], sh.kind.iloc[g - 1], g in own, beside.get(g), stock.get(g))
            else:
                a = alone[g - len(sh) - 1]
                d("alone", a, tables[a[0]], beside.get(g))
        # the buildings: each with all the export knows of it
        sel = b[(b.ix == ix) & (b.iy == iy)]
        x0, y0, x1, y1 = box.bounds
        for r in sel.itertuples():
            d("building", r.bid, r.geometry, float(r.ground_z), float(r.height), era_of.get(r.bid, 0), profiles.get(r.bid), levels.get(r.bid),
              read_fronts.get(r.bid), hand_doors.get(r.bid, ()), places(pois[r.bid]) if r.bid in pois else None, hand_fronts.get(r.bid),
              marks.get(r.bid), r.bid in spread, bool(CHURCH) and r.bid == church.BID, passage_clear.get(r.bid), gables.get(r.bid, ()))
            if CHURCH and r.bid == church.BID:
                d("church", sorted(cells))
            bx = r.geometry.bounds
            x0, y0, x1, y1 = min(x0, bx[0] - 10), min(y0, bx[1] - 10), max(x1, bx[2] + 10), max(y1, bx[3] + 10)
        for k in arc_at.get(key, ()):
            d("arcade", k, arc[k], places(arc_pois.get(k, ())))
        for bid, by_cell in spread.items():
            if key in by_cell:
                d("spread", bid, marks[bid], spread_low[bid], sorted(by_cell[key]))
        tsel = tr[(tr.ix == ix) & (tr.iy == iy)]
        d("trees", [(r.idbase, r.geometry, r.height, r.crown_r, r.crown_base, r.trunk_r) for r in tsel.itertuples()])
        fsel = fu[(fu.ix == ix) & (fu.iy == iy)]
        d("furniture", [(r.fid, r.kind, r.geometry, r.z, r.height, r.radius, r.road_dx, r.road_dy) for r in fsel.itertuples()])
        d("metro", [(k, e) for k, e in enumerate(entrances) if box.contains(shapely.Point(e["top"]))])
        d("play", [o_ for o_ in play_rows if box.contains(shapely.Point(o_["c"]))])
        d("boats", [o_ for o_ in boat_rows if box.contains(shapely.Point(o_["c"]))])
        for st in stair_at.get(key, []):
            sid = st["row"]["id"]
            d("stairs", st, stair_z[sid], stair_shapes[sid])
            sx0, sy0, sx1, sy1 = stair_shapes[sid]["whole"].bounds
            x0, y0, x1, y1 = min(x0, sx0 - 2), min(y0, sy0 - 2), max(x1, sx1 + 2), max(y1, sy1 + 2)
        for k_, p_ in enumerate(park_rows):
            fence = [LineString(f).intersection(box) for f in p_["fence"]]
            hedge = [(j_, h) for j_, h in enumerate(p_["hedge"]) if box.contains(Polygon(h).buffer(0).representative_point())]
            gate = [(g_[e], e) for g_ in p_["gates"] for e in ("a", "b") if box.contains(shapely.Point(g_[e]))]
            if any(not f.is_empty for f in fence) or hedge or gate:
                d("park", k_, bool(p_.get("low", False)), fence, hedge, gate)
                for _, h in hedge:
                    hx0, hy0, hx1, hy1 = Polygon(h).bounds
                    x0, y0, x1, y1 = min(x0, hx0 - 2), min(y0, hy0 - 2), max(x1, hx1 + 2), max(y1, hy1 + 2)
        if box.intersects(rail_near):
            d("rail", [g_.intersection(box) for g_ in (rail_tracks, rail_fences, rail_walls, rail_parapets, rail_faces, rail_mouths)],
              [q for q in rail_piers if box.contains(shapely.Point(q[0], q[1]))], [p.intersection(box) for p in rail_platforms])
        near_quays = not quays.is_empty and box.intersects(bank_near)
        d("low", quays.intersection(box) if near_quays else None, span_wet.intersection(box) if not span_wet.is_empty and box.intersects(span_wet) else None)
        if not bank_parapets.is_empty and box.intersects(bank_parapets):
            d("deck_parapets", [(ln_.intersection(box), kind_) for ln_, kind_, _ in deck_parapets if box.intersects(ln_)])
            d("bank", bank_parapets.intersection(box), bank_shore.intersection(box.buffer(1.0)), bank_shore.intersection(box), bank_faces.intersection(box),
              [o_ for o_ in book_rows if box.contains(shapely.Point(o_["p"]))])
        d("ground", [g_.intersection(box) for g_ in (plain_road, tracks, bands, pavement, ground)], [(k, g_.intersection(box)) for k, g_ in covers.items()],
          levelled.intersection(box.buffer(1.0)))
        d("water", [(geom, lvl) for geom, lvl, _ in stretches if geom.intersects(box.buffer(1.0))])
        d("quay_marks", [(p_.intersection(box), c_, a_) for p_, c_, a_ in quay_marks["paving"] if p_.intersects(box)],
          [(st_.intersection(box), [float(v_) for v_ in fn_(np.array(st_.bounds)[[0, 2, 0, 2]], np.array(st_.bounds)[[1, 1, 3, 3]])])
           for st_, fn_ in quay_marks["coping"] if st_.intersects(box)],
          [(bx_, by_, float(fn_(np.array([bx_]), np.array([by_]))[0]), k_) for bx_, by_, fn_, k_ in quay_marks["bollards"] if box.contains(shapely.Point(bx_, by_))],
          [(rl_.intersection(box), [float(v_) for v_ in fn_(np.array(rl_.bounds)[[0, 2]], np.array(rl_.bounds)[[1, 3]])])
           for rl_, fn_ in quay_marks["railing"] if rl_.intersects(box)])
        d("locks", [(k, leaf, lo, hi) for k, (leaf, lo, hi) in enumerate(gates) if box.contains(leaf.representative_point())])
        d("spans", [lm for lm in spans if box.contains(shapely.Point(lm["at"]))])
        d("pitches", [(k, p) for k, p in enumerate(pitches) if box.contains(p.representative_point())])
        d("shutter_tags", sorted(q for q in own if q in shutter_tagged))
        for p in pitches:
            if box.contains(p.representative_point()):
                px0, py0, px1, py1 = p.bounds
                x0, y0, x1, y1 = min(x0, px0 - 2), min(y0, py0 - 2), max(x1, px1 + 2), max(y1, py1 + 2)
        d("kerbs", roadway.intersection(box), roadway.intersection(box.buffer(1.0)))
        d("decks", deck_at.get(key, []), lit_at.get(key, []), park_at.get(key, []), box.intersection(area), bank_walls.intersection(box), bank_under.intersection(box))
        for lm in deck_at.get(key, []):
            for side in lm["walk"]["walls"]:
                wx0, wy0, wx1, wy1 = LineString(side).bounds
                x0, y0, x1, y1 = min(x0, wx0 - 2), min(y0, wy0 - 2), max(x1, wx1 + 2), max(y1, wy1 + 2)
        # and what is read anywhere over the ground the cell's things stand on: the shape of the blocks (roofs), the
        # passages, the carriageway (a blind stops short of it), the lower quays' wall, and the drawn ground itself,
        # the heights at the corners of its squares on each sheet and where each sheet is the one walked on
        x0, y0, x1, y1 = x0 - 4, y0 - 4, x1 + 4, y1 + 4
        clip = lambda g_: shapely.clip_by_rect(g_, x0, y0, x1, y1)
        d("reach", [clip(g_) for g_ in shape], clip(cut), clip(roadway), clip(bank_low), clip(zone), clip(quays), clip(levelled))
        st_tree, st_lines, st_names, st_arr = _named_streets()          # what a street plaque on a wall says (add_plaques)
        if st_tree is not None:
            d("streets", [(st_lines[int(k)], st_names[int(k)]) for k in sorted(st_tree.query(shapely.box(x0 - 45, y0 - 45, x1 + 45, y1 + 45)))])
        d("districts", st_arr)                            # whole: a plaque outside them all takes the nearest
        i0, i1 = int(np.floor((x0 - ox) / SUB)) - 1, int(np.ceil((x1 - ox) / SUB)) + 1
        j0, j1 = int(np.floor((y0 - oy) / SUB)) - 1, int(np.ceil((y1 - oy) / SUB)) + 1
        gx, gy = np.meshgrid(ox + np.arange(i0, i1 + 1) * SUB, oy + np.arange(j0, j1 + 1) * SUB)
        gx, gy = gx.ravel(), gy.ravel()
        d("heights", *[np.asarray(f_(gx, gy), float) for f_ in (zstreet, zbed, zlow, zfun, zrim, zmax, zbank)])
        return d.hex()

    t_cells = time.time()
    # every cell is made when the record cannot be trusted; else those whose fingerprint changed, and those asked for
    rec = {} if force else _record()
    settings = _settings(ox, oy, z0)
    why = "asked for (--force)" if force else _why_all(rec, settings)
    unknown = sorted(set(one.__code__.co_freevars) - COVERED)
    if unknown and not why:
        why = f"a cell reads {', '.join(unknown)}, which its fingerprint does not cover (export.COVERED)"
    had = {} if why else rec["cells"]
    asked = {tuple(k) for k in (only or []) if tuple(k) in cells}
    keys = sorted(cells)
    if only and not why:                                  # those asked for, and any the area lacks
        keys = [k for k in keys if k in asked or grid.cell_name(*k) not in had or not (SIDES / f"{grid.cell_name(*k)}.json").exists()]
    SIDES.mkdir(parents=True, exist_ok=True)
    MADE_FROM.write_text(json.dumps({**rec, "writing": True}))     # a run that stops from here on leaves a record not to trust

    def cell(key):
        try:
            fp = made_from(key)
        except Exception as e:                            # a value with no fingerprint: the cell is made, now and every time
            fp = f"none: {type(e).__name__}: {str(e)[:120]}"
        name = grid.cell_name(*key)
        side = SIDES / f"{name}.json"
        if key not in asked and not fp.startswith("none") and had.get(name) == fp and side.exists() and ((CELLS_DIR / f"{name}.glb").exists() or '"entry":null' in side.read_text()):
            return fp, None
        return fp, one(key)
    done = dict(zip(keys, _each(cell, keys)))
    fps = {**had, **{grid.cell_name(*k): fp for k, (fp, _) in done.items()}}
    fresh = {k: s_ for k, (_, s_) in done.items() if s_ is not None}
    blind = sorted({fp for fp, _ in done.values() if fp.startswith("none")})
    if blind:
        print(f"export: {sum(fp.startswith('none') for fp, _ in done.values())} cells have no fingerprint and are made every time ({blind[0]}): "
              "make `made_from` read that value", flush=True)
    # each side as its file will give it back: what the map's files are made from here is what a map of several areas reads;
    # a cell kept is read back from its file
    made = [json.loads(json.dumps(fresh[k], default=lambda v: v.item())) if k in fresh else json.loads((SIDES / f"{grid.cell_name(*k)}.json").read_text())
            for k in sorted(cells)]
    if not PARTS_TAIL:                                    # the parts' build says what it made itself (make/cells.py)
        print(f"export: {len(fresh)} of {len(cells)} cells made" + (f" ({why})" if why else f", {len(keys) - len(fresh)} kept by their fingerprint" + (f", {len(asked)} asked for" if asked else ""))
              + f", in {time.time() - t_cells:.0f} s, after {t_cells - t_run:.0f} s of getting the area ready", flush=True)
    names = {grid.cell_name(*s["cell"]): s for s in made}
    for f_ in [*SIDES.glob("cell_*.json"), *CELLS_DIR.glob("*.glb")]:   # a cell the area no longer has
        if f_.stem not in names or (f_.suffix == ".glb" and not names[f_.stem]["entry"]):
            f_.unlink()
    for name, s in names.items():
        _keep(SIDES / f"{name}.json", json.dumps(s, separators=(",", ":")))

    # ground heightfield for the viewer (int16 centimetres above the origin's ground altitude); on the city's grid
    # it is read on the grid's own points, so that the fields of two areas lie on each other
    bx0, by0, bx1, by1 = grid.build_area().bounds
    if grid.CITY:
        bx0, by0 = ox + np.floor((bx0 - ox) / GROUND_RES) * GROUND_RES, oy + np.floor((by0 - oy) / GROUND_RES) * GROUND_RES
    nx, ny = int(np.ceil((bx1 - bx0) / GROUND_RES)) + 1, int(np.ceil((by1 - by0) / GROUND_RES)) + 1
    gx, gy = np.meshgrid(bx0 + np.arange(nx) * GROUND_RES, by0 + np.arange(ny) * GROUND_RES)
    # the walker never stands on the track bed: the heightfield is the streets' sheet throughout, level to the parapet
    hf = np.clip(np.rint((zstreet(gx.ravel(), gy.ravel()) + KERB) * 100), -32768, 32767).astype("<i2")
    _keep_bytes(CELLS_DIR / "ground.bin", hf.tobytes())
    # a river's lower quays: the level one stands at inside `quays`, on the same points (the streets' where there are none)
    if not quays.is_empty:
        # on the corners of the ground's own squares (SUB), and the viewer reads it on the same two triangles a square:
        # a quay's sheet is rough beside its walls, and read between the heightfield's points instead the walker
        # stood half a metre over the drawn quay at the foot of a stairway, or in it
        qx0, qy0, qx1, qy1 = quays.bounds
        li0, lj0 = int(np.floor((qx0 - ox) / SUB)) - 1, int(np.floor((qy0 - oy) / SUB)) - 1
        lnx, lny = int(np.ceil((qx1 - ox) / SUB)) + 2 - li0, int(np.ceil((qy1 - oy) / SUB)) + 2 - lj0
        lx, ly = np.meshgrid(ox + (li0 + np.arange(lnx)) * SUB, oy + (lj0 + np.arange(lny)) * SUB)
        lf = np.clip(np.rint((low_corners(lx.ravel(), ly.ravel()) + KERB) * 100), -32768, 32767).astype("<i2")
        _keep_bytes(CELLS_DIR / "low.bin", lf.tobytes())
        low_grid = {"x0": round(li0 * SUB, 3), "y0": round(lj0 * SUB, 3), "res": SUB, "nx": lnx, "ny": lny}
    else:
        (CELLS_DIR / "low.bin").unlink(missing_ok=True)

    # where the player first stands: by the area's own station, clear of what stands there
    sx, sy = grid.own_origin()
    here = shapely.Point(sx, sy)
    clear_of = [shapely.affinity.translate(Polygon(r), ox, oy) for s in made for r in s["solids"] if len(r) >= 3 and np.hypot(r[0][0] + ox - sx, r[0][1] + oy - sy) < 250]
    clear_of += [shapely.Point(x + ox, y + oy).buffer(r) for s in made for x, y, r in s["posts"] if np.hypot(x + ox - sx, y + oy - sy) < 200]
    top = {
        "area": area_cfg.NAME, "title": area_cfg.TITLE, "origin": {"x": ox, "y": oy, "ground_altitude_ign69": round(z0, 3)},
        "cell_size": CELL, "ground_model": ground_model, "class_6": CLASS_6, "kinds": [*shops.KINDS, "terrace", "display"],
        "start": start_point(ox, oy, pavement, shapely.union_all([p for p in clear_of if p.distance(here) < 200] + [g.buffer(0.5) for g in tr.geometry[tr.distance(here) < 200]]), here=(sx, sy)),
        "ground": {"file": "ground.bin", "format": "int16 little-endian, centimetres, row-major from south-west",
                   "x0": round(bx0 - ox, 3), "y0": round(by0 - oy, 3), "res": GROUND_RES, "nx": nx, "ny": ny,
                   **({"low": "low.bin", "low_grid": low_grid} if not quays.is_empty else {})},
        "railway": dict(RAILWAY), "banks": dict(BANKS), "streets_sheet": dict(tg["stats"]), "gate_leaf": GATE_LEAF, "flyover": area_cfg.get("flyover") or [],
        "shops": shops_top, "life_rows": life_rows,
        # the walkable boundary; open water, closed to the walker, who crosses by the bridges cut out of it; and railway
        # land, closed like the water
        "bounds": [rings(p) for p in _polys(area)],
        "water": [rings(p.simplify(0.2)) for p in _polys(covers.get("water", Polygon()).difference(walked)) if p.area > 4.0],
        "closed": [rings(p) for p in _polys(rail_closed) if p.area > 4.0],
        # the lower quays of a river: inside them the walker stands on the second heightfield (`ground.low`), unless on
        # a deck or a stairway
        # (and the joins of config/quays.yaml: drawn on the street's sheet at a quay's level, between two quays that are kept apart)
        "quays": [rings(p) for p in _polys(shapely.union_all([bank_low, joins_]) if not joins_.is_empty else bank_low) if p.area > 4.0],
        # where the ground has that second level: the quays with their rim in the water (_low_walk)
        "low": [rings(p) for p in _polys(low_walk) if p.area > 4.0],
        # for a map that takes cells from this area (compose.py): its outline and the ground it was built on
        "outline": shapely.to_wkt(area, rounding_precision=2), "built_on": shapely.to_wkt(grid.build_area(), rounding_precision=2),
        # whose ground this area drew in its margin, and which state of it (see _one_ground)
        "ground_from": ground_from,
    }
    _keep(SIDES / "_area.json", json.dumps(top, separators=(",", ":")))
    index = gather.write(OUT, shops.STATS.parent, made, top)
    os.utime(index_file)                                  # written only if it changed, but made now: what the runner goes by
    if park_rows:
        (OUT / "parks").mkdir(exist_ok=True)
        pos, nrm, col_, uv0, uv1, idx = park_gate_leaf().arrays()
        col_ = col_.copy(); col_[:, 0] = col_[:, 0] * 40
        write_glb(OUT / "parks" / "_leaf.glb", np.column_stack([pos[:, 0], pos[:, 2], -pos[:, 1]]), np.column_stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]]), col_, uv0, uv1, idx, {"name": "park gate leaf"})
        meshopt(OUT / "parks" / "_leaf.glb", OUT / "parks" / "leaf.glb")
        (OUT / "parks" / "_leaf.glb").unlink(missing_ok=True)
    _keep_classes(gpd.GeoDataFrame({"cls": ["roadway", "pavement", "ground"]}, geometry=[street_plan, pavement, ground], crs=2154))
    # what each cell was made from, and by: read by the next export (and by review.py, through the cells it keeps)
    MADE_FROM.write_text(json.dumps({"settings": settings, "code": _code(), "cells": {n: fps[n] for n in sorted(names)},
                                     "unchecked": bool(only) and not why, "made": len(fresh), "why": why, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=0))
    return index


if __name__ == "__main__":
    # python -m pipeline.export                       the cells whose fingerprint changed (every cell when it cannot be trusted)
    # python -m pipeline.export --force               every cell
    # python -m pipeline.export --cells 3_-2,4_-2     these cells, whatever their fingerprint; the others at the next export
    # python -m pipeline.export --at X,Y [--radius R] the cells within R m (20) of the viewer's point X,Y, the same way
    import sys
    a = sys.argv[1:]
    want = None
    if "--cells" in a:
        want = [tuple(int(v) for v in c.replace("cell_", "").split("_")) for c in a[a.index("--cells") + 1].split(",") if c]
    if "--at" in a:
        x_, y_ = (float(v) for v in a[a.index("--at") + 1].split(","))
        want = (want or []) + cells_at(x_, y_, float(a[a.index("--radius") + 1]) if "--radius" in a else 20.0)
        print("export: the cells asked for:", ", ".join(grid.cell_name(*k) for k in want), flush=True)
    idx = run(force="--force" in a, check=True, only=want)
    c = idx["cells"]
    print(len(c), "cells;", sum(x["triangles"] for x in c), "triangles;", sum(x["bytes"] for x in c), "bytes;",
          "largest", max(c, key=lambda x: x["bytes"])["name"], max(x["bytes"] for x in c))
