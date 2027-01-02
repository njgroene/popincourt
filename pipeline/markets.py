"""Open-air markets: where each one stands, on which days and at what hours, and the stalls drawn there.

The City publishes "Marchés découverts": one record per market with the ground it takes up (the outline of
its pitch on the 1:200 street plan), the days it is held, its hours on weekdays, on Saturday and on Sunday,
what it sells, and the length of stall front it has (`lineaire`, metres). The stalls themselves are not in
the register, so they are laid out by rule:

- a pitch is cut across into stretches of about CHUNK metres, with a passage between two stretches;
- in each stretch the stalls stand in rows along it, two rows facing each other across an aisle. How many
  such pairs: what the register's length of stall front asks for, as far as the width allows;
- where the rows lie across the width is chosen so that the most stalls fit between what already stands
  there: trees, lamps, benches, kiosks, parked cars, métro stairs, lawns, water. A stall that would stand
  on any of those is left out, and the row goes on after it;
- when more fits than the register's length, bays are taken off the ends of the rows until it matches.

A stall is a bay BAY metres long under a canvas roof on four posts, with a table of crates on the aisle
side. Neighbouring bays share an awning and a kind of goods, one to three at a time. They are plain
stand-ins: no trader's name, no lettering, nobody behind the table.

A market is there on some days only, so its stalls are not part of the cells. This step runs after the
export and writes, for the viewer to add and take away:

  <out>/markets.json          {markets: [{id, name, what, where, hours, rings, at, box, file, bytes, triangles,
                              bays, front_m, register_m, solids}]} in local metres. `hours` has seven
                              entries, Monday first: [start, end] in minutes after midnight, or null on a
                              day the market is not held. `solids` are the outlines the walker cannot cross
                              while the market stands.
  <out>/markets/<id>.glb      the stalls of one market, in the same frame and vertex format as a cell.

An area can switch the step off with `markets: false` in its config; nothing is downloaded then.
"""
from __future__ import annotations

import json
import re
import zlib

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import Point, Polygon

from . import area, bridges, grid, groundcover, issues, lidar, test_area
from .common import OUT, RAW_AREA, TO_WGS, download, ground_altitude, load_origin
from .furniture import API

DATASET = "marches-decouverts"
RAW_FILE = RAW_AREA / "markets" / "marches_decouverts.geojson"
TAG = "paris-markets"          # a source of its own in the plan: an agreement to the other registers does not cover it
RESULT = OUT / "markets.json"
DIR = OUT / "markets"
STATS = OUT / "markets_stats.json"   # beside the result: a file under interim would count as something the export is made from

BAY, DEPTH = 3.0, 2.6          # one bay of a stall: along the row, and from its back to the aisle
AISLE = (2.8, 4.6)             # between two rows that face each other
BACK = 0.4                     # between two rows back to back
CHUNK, CROSS = 40.0, 3.0       # a stretch of rows, and the passage between two stretches
STEP_S, STEP_T = 0.5, 0.25     # how finely places are tried along a row and across the pitch
INSIDE = 0.5                   # a pitch outline is a drawing on a plan: a stall may pass it by this much
MIN_INSIDE = 0.5               # a market with less than this share of its pitch in the walkable area is not drawn
DEFAULT_HOURS = (7 * 60, 14 * 60 + 30)
DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
SMALL = {"de", "du", "des", "la", "le", "les", "et", "au", "aux", "sur", "en"}
WHAT = {"alimentaire": "food", "alimentaire bio": "organic food", "fleurs": "flowers", "oiseaux": "birds", "timbres": "stamps",
        "puces": "flea market", "brocante": "flea market", "création artistique": "art", "creation artistique": "art", "habillement": "clothes"}

# COLOR_0 alpha of class 6, as the viewer paints it (look.ts)
METAL, TILE, WOOD, GREEN, YELLOW, PALE, LEAF, RED = 40, 72, 80, 104, 112, 120, 146, 160
AWNINGS = [(PALE, RED), (PALE, GREEN), (PALE, YELLOW), (PALE, PALE), (GREEN, GREEN), (PALE, RED), (PALE, GREEN)]
GOODS = {"food": (LEAF, RED, YELLOW, TILE, LEAF, WOOD, PALE, GREEN), "flowers": (LEAF, RED, YELLOW, PALE, LEAF, GREEN),
         "goods": (PALE, WOOD, METAL, TILE, PALE, WOOD)}


def fetch() -> gpd.GeoDataFrame:
    """The markets whose footprint touches the build area (EPSG:2154). One request, kept for good."""
    x0, y0, x1, y1 = grid.build_area().buffer(20).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    f = download(API.format(DATASET), RAW_FILE, tag=TAG, timeout=300,
                 params={"where": f"in_bbox(geo_point_2d, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    g = gpd.read_file(f).to_crs(2154)
    return g[g.intersects(grid.build_area())]


# ---------------------------------------------------------------- what the register says

def _name(short: str) -> str:
    words = [w if i and w in SMALL else w[:1].upper() + w[1:] for i, w in enumerate(str(short).lower().split())]
    return "Marché " + " ".join(w[:2] + w[2:3].upper() + w[3:] if w[:2] in ("d'", "l'", "D'", "L'") else w for w in words)


def _minutes(v) -> int | None:
    t = re.match(r"(\d{1,2}):(\d{2})", str(v)) if v is not None else None      # a string or a time of day, as the file is read
    return int(t.group(1)) * 60 + int(t.group(2)) if t else None


def _hours(r) -> tuple[list, bool]:
    """Seven entries, Monday first: [start, end] in minutes, or None when the market is not held that day.
    The second value says whether an hour had to be assumed."""
    span = lambda a, b: (_minutes(getattr(r, a, None)), _minutes(getattr(r, b, None)))
    week, sat, sun = span("h_deb_sem_1", "h_fin_sem_1"), span("h_deb_sam", "h_fin_sam"), span("h_deb_dim", "h_fin_dim")
    given = [h for h in (week, sat, sun) if None not in h]
    out, assumed = [], False
    for d, col in enumerate(DAYS):
        if not int(getattr(r, col, 0) or 0):
            out.append(None)
            continue
        h = sun if d == 6 else sat if d == 5 else week
        if None in h:      # held that day, with no hours of its own: the hours of its other days, or the City's usual ones
            h = given[0] if given else DEFAULT_HOURS
            assumed = True
        out.append([int(h[0]), int(h[1])])
    return out, assumed


def _kind(what: str) -> str:
    return "food" if "food" in what else "flowers" if what == "flowers" else "goods"


# ---------------------------------------------------------------- where the stalls can stand

class _Street:
    """What already stands in the drawn street, read from the export's own files."""

    def __init__(self, ox, oy):
        col = json.loads((OUT / "collision.json").read_text())
        here = lambda ring: Polygon([(x + ox, y + oy) for x, y in ring])
        things = [here(b["rings"][0]) for b in col["buildings"] if len(b["rings"][0]) >= 3]
        things += [Point(x + ox, y + oy).buffer(max(r, 0.15) + 0.25, quad_segs=2) for x, y, r, *_ in col.get("trees", [])]
        things += [Point(x + ox, y + oy).buffer(r + 0.15, quad_segs=2) for x, y, r in col.get("posts", [])]
        things += [here(s).buffer(0.1) for s in col.get("solids", []) if len(s) >= 3]
        things += [here(rings[0]) for rings in col.get("water", []) if len(rings[0]) >= 3]
        gc = groundcover.load()
        things += [g for g in gc[gc.cover.isin(["water", "play", "pitch", "bed", "grass"])].geometry.values if not g.is_empty]
        decks = bridges.decks()
        things += [] if decks.is_empty else [decks]
        self.things = shapely.STRtree(things)
        cls = gpd.read_file(OUT / "ground_classes.gpkg")
        self.roadway = cls[cls.cls == "roadway"].geometry.iloc[0]
        shapely.prepare(self.roadway)
        self.walkable = test_area.polygon()
        shapely.prepare(self.walkable)
        from . import kept                                # its ground model alone: the index moves with every cell
        index = kept.read_json_keys(OUT / "cells" / "index.json", ["ground_model"])
        if index.get("ground_model") == "lidar-hd":
            from . import terrain
            from .export import _facets
            tg = terrain.ground()                            # the streets' sheet, as the export draws it
            z0 = ground_altitude() or float(lidar.sample_dtm(tg["raw"], [ox], [oy])[0])
            self.z = _facets(lambda x, y: lidar.sample_dtm(tg["street"], x, y) - z0, ox, oy)
        else:
            self.z = lambda x, y: np.zeros(np.shape(x))

    def free(self, rects: np.ndarray) -> np.ndarray:
        hit = np.zeros(len(rects), bool)
        hit[np.unique(self.things.query(rects, predicate="intersects")[0])] = True
        return ~hit & shapely.covers(self.walkable, rects)


def _stretches(piece: Polygon):
    """Cut a pitch across its length into stretches. Yields (shape, origin, u, v, s0, s1, t0, t1, first, last):
    the stretch in its own frame, u along it and v across."""
    q = np.asarray(piece.minimum_rotated_rectangle.exterior.coords)[:4]
    e0, e1 = q[1] - q[0], q[2] - q[1]
    if np.hypot(*e0) < np.hypot(*e1):
        e0, e1 = e1, e0
    U = e0 / np.hypot(*e0)
    V = np.array([-U[1], U[0]])
    o = q.mean(0)
    pts = np.asarray(piece.exterior.coords) - o
    s, t = pts @ U, pts @ V
    n = max(1, int(round((s.max() - s.min()) / CHUNK)))
    edges = np.linspace(s.min(), s.max(), n + 1)
    reach = float(np.abs(t).max()) + 5.0
    for k in range(n):
        band = Polygon([o + U * edges[k] - V * reach, o + U * edges[k + 1] - V * reach, o + U * edges[k + 1] + V * reach, o + U * edges[k] + V * reach])
        parts = [g for g in getattr(piece.intersection(band), "geoms", [piece.intersection(band)]) if g.geom_type == "Polygon" and g.area > 20]
        for part in parts:
            # the stretch's own direction: a boulevard bends, and its pitch with it
            r = np.asarray(part.minimum_rotated_rectangle.exterior.coords)[:4]
            best = max((r[1] - r[0], r[2] - r[1]), key=lambda e: abs(e @ U) / max(np.hypot(*e), 1e-9))
            u = best / max(np.hypot(*best), 1e-9)
            u = u if u @ U > 0 else -u
            if u @ U < np.cos(np.radians(25)):
                u = U
            v = np.array([-u[1], u[0]])
            p = np.asarray(part.exterior.coords) - o
            ps, pt = p @ u, p @ v
            yield part, o, u, v, float(ps.min()), float(ps.max()), float(pt.min()), float(pt.max()), k == 0, k == n - 1


def _rows(count: np.ndarray, pairs: int):
    """Choose `pairs` pairs of rows among the places across the pitch (STEP_T apart) so that the most stalls
    fit: the two rows of a pair an aisle apart, two pairs a back-to-back gap apart. Returns [(lower, upper), ...]."""
    n = len(count)
    lo, hi = int(np.ceil((DEPTH + AISLE[0]) / STEP_T)), int(np.floor((DEPTH + AISLE[1]) / STEP_T))
    gap = int(np.ceil((DEPTH + BACK) / STEP_T))
    NEG = -1e9
    ideal = (DEPTH + (AISLE[0] + AISLE[1]) / 2) / STEP_T
    best_pair = np.full(n, NEG)                 # the best pair whose upper row is at j, and its lower row
    lower = np.zeros(n, int)
    for j in range(n):
        for i in range(max(0, j - hi), j - lo + 1):
            if count[i] > 0 and count[j] > 0:
                sc = count[i] + count[j] - 0.02 * abs((j - i) - ideal)
                if sc > best_pair[j]:
                    best_pair[j], lower[j] = sc, i
    tables = []                                 # tables[p][j]: (score, upper row of the last pair) using p + 1 pairs at or below j
    for p in range(pairs):
        tab = np.full(n, NEG)
        top = np.full(n, -1)
        for j in range(n):
            sc = best_pair[j]
            if p and sc > NEG:
                k = lower[j] - gap
                sc = sc + tables[p - 1][0][k] if k >= 0 else NEG
            if j and tab[j - 1] >= sc:
                tab[j], top[j] = tab[j - 1], top[j - 1]
            elif sc > NEG / 2:
                tab[j], top[j] = sc, j
        tables.append((tab, top))
    for p in range(pairs - 1, -1, -1):
        if tables[p][0][n - 1] > NEG / 2:
            out, j = [], n - 1
            for q in range(p, -1, -1):
                j = int(tables[q][1][j])
                out.append((int(lower[j]), j))
                j = lower[j] - gap
            return out[::-1]
    return []


def _lay(piece: Polygon, per_metre: float, street: _Street):
    """The bays of one pitch: [(centre, u along the row, n towards the aisle, row id, place along the row), ...]."""
    bays = []
    shapely.prepare(piece)
    roomy = piece.buffer(INSIDE)
    shapely.prepare(roomy)
    for part, o, u, v, s0, s1, t0, t1, first, last in _stretches(piece):
        s0 += 0.3 if first else CROSS / 2
        s1 -= 0.3 if last else CROSS / 2
        ss = np.arange(s0, s1 - BAY + 1e-6, STEP_S)
        tt = np.arange(t0 + DEPTH / 2, t1 - DEPTH / 2 + 1e-6, STEP_T)
        if not len(ss) or not len(tt):
            continue
        S, T = np.meshgrid(ss + BAY / 2, tt, indexing="ij")
        c = o + S[..., None] * u + T[..., None] * v
        corners = np.stack([c - u * BAY / 2 - v * DEPTH / 2, c + u * BAY / 2 - v * DEPTH / 2, c + u * BAY / 2 + v * DEPTH / 2, c - u * BAY / 2 + v * DEPTH / 2], axis=-2)
        rects = shapely.polygons(corners.reshape(-1, 4, 2))
        ok = (street.free(rects) & shapely.covers(roomy, rects)).reshape(S.shape)
        hop = int(round(BAY / STEP_S))

        def row(j):
            i, took = 0, []
            while i < len(ss):
                if ok[i, j]:
                    took.append(i)
                    i += hop
                else:
                    i += 1
            return took
        placed = [row(j) for j in range(len(tt))]
        count = np.array([len(p) for p in placed], float)
        width = t1 - t0
        fit = int((width + BACK) // (2 * DEPTH + AISLE[0] + BACK))
        want = int(np.clip(round(per_metre / 2), 1, max(1, fit))) if np.isfinite(per_metre) else int(np.clip(fit, 1, 2))
        pairs = _rows(count, want)
        if pairs:
            rows = [(j, 1.0 if k == 0 else -1.0) for lo, hi in pairs for k, j in enumerate((lo, hi))]
        elif count.max() > 0:      # no room for two rows and an aisle: one row, its back to the nearer edge
            j = int(np.argmax(count))
            rows = [(j, 1.0 if tt[j] < (t0 + t1) / 2 else -1.0)]
        else:
            rows = []
        for j, face in rows:
            rid = (round(float(o[0] + u[0] * s0), 1), round(float(o[1] + u[1] * s0), 1), j)
            for i in placed[j]:
                bays.append((o + u * (ss[i] + BAY / 2) + v * tt[j], u, v * face, rid, float(ss[i])))
    return bays


def _trim(bays: list, limit: float) -> list:
    """Take bays off the ends of the longest runs until the stall front is no more than the register's."""
    extra = int(round((len(bays) * BAY - limit) / BAY))
    if extra <= 0:
        return bays
    runs = _runs(bays)
    gone = set()
    while extra > 0:
        runs.sort(key=lambda r: -len(r))
        if len(runs[0]) <= 1:
            break
        gone.add(runs[0].pop())
        extra -= 1
    return [b for k, b in enumerate(bays) if k not in gone]


def _runs(bays: list) -> list[list[int]]:
    """Bays that stand side by side in one row, as lists of indices in order along the row."""
    by_row: dict = {}
    for k, b in enumerate(bays):
        by_row.setdefault(b[3], []).append(k)
    runs = []
    for ks in by_row.values():
        ks.sort(key=lambda k: bays[k][4])
        cur = [ks[0]]
        for k in ks[1:]:
            if bays[k][4] - bays[cur[-1]][4] < BAY + 0.05:
                cur.append(k)
            else:
                runs.append(cur)
                cur = [k]
        runs.append(cur)
    return runs


# ---------------------------------------------------------------- a stall

def _sheet(m, pts, col):
    """A flat piece of cloth seen from both sides."""
    p = np.asarray(pts, float)
    n = np.cross(p[1] - p[0], p[2] - p[0])
    n = n / max(np.linalg.norm(n), 1e-9)
    m.add(p, n, col, np.zeros((4, 2)), (0, 0), [0, 1, 2, 0, 2, 3])
    m.add(p, -n, col, np.zeros((4, 2)), (0, 0), [0, 2, 1, 0, 3, 2])


def add_bay(m, c, u, n, z, hsh, awning, goods, begins, ends, back, skirt, salt):
    """One bay on ground altitude z: c its centre, u along the row, n towards the aisle."""
    from .export import _rect, add_prism, add_slab
    col = lambda mat: (6, hsh[0], hsh[1], mat)
    at = lambda a, b, h: (c[0] + u[0] * a + n[0] * b, c[1] + u[1] * a + n[1] * b, z + h)
    front, rear = DEPTH / 2 - 0.1, -DEPTH / 2 + 0.1
    h_front, h_rear = 2.45, 2.10
    slope = (h_front - h_rear) / (front - rear)
    for a in ([-BAY / 2] if begins else []) + [BAY / 2]:
        if a > 0 and not ends:
            continue                                  # the next bay stands its own posts here
        for b, h in ((front, h_front), (rear, h_rear)):
            p = at(a, b, 0)
            add_prism(m, p[0], p[1], 0.03, z - 0.08, z + h, 4, col(METAL))
    # the canvas: a roof that falls to the back and reaches out over the aisle, with a hanging edge
    b0, b1 = rear - 0.2, front + 0.5
    z0, z1 = h_rear - 0.2 * slope + 0.02, h_front + 0.5 * slope + 0.02
    strips = 6 if awning[0] != awning[1] else 1
    w = BAY / strips
    for k in range(strips):
        a0, a1 = -BAY / 2 + k * w, -BAY / 2 + (k + 1) * w
        mat = col(awning[(k + salt) % 2])
        _sheet(m, [at(a0, b0, z0), at(a1, b0, z0), at(a1, b1, z1), at(a0, b1, z1)], mat)
        _sheet(m, [at(a0, b1, z1), at(a1, b1, z1), at(a1, b1, z1 - 0.26), at(a0, b1, z1 - 0.26)], mat)
    if back:
        _sheet(m, [at(-BAY / 2, rear, 0.1), at(BAY / 2, rear, 0.1), at(BAY / 2, rear, h_rear), at(-BAY / 2, rear, h_rear)], col(PALE))
    # the table on the aisle side: trestles or a cloth to the ground, crates in two steps
    t0, t1, top = front - 1.25, front - 0.2, 0.8
    mid = (t0 + t1) / 2
    cc = np.asarray(c, float)
    if skirt is None:
        for a in (-BAY / 2 + 0.3, BAY / 2 - 0.3):
            add_slab(m, _rect(cc, u, n, 0.05, t1 - t0 - 0.2, (a, mid)), z - 0.05, z + top - 0.04, col(WOOD))
    else:
        add_slab(m, _rect(cc, u, n, BAY - 0.04, t1 - t0 - 0.04, (0.0, mid)), z + 0.08, z + top - 0.04, col(skirt))
    add_slab(m, _rect(cc, u, n, BAY, t1 - t0, (0.0, mid)), z + top - 0.04, z + top, col(WOOD), bottom=skirt is None)
    for k in range(4):                                # the front step: four crates
        a = (k - 1.5) * 0.72
        add_slab(m, _rect(cc, u, n, 0.62, 0.44, (a, t1 - 0.27)), z + top, z + top + 0.14, col(WOOD))
        add_slab(m, _rect(cc, u, n, 0.54, 0.36, (a, t1 - 0.27)), z + top + 0.14, z + top + 0.2, col(goods[(k * 3 + salt) % len(goods)]))
    for k in range(2):                                # the back step, raised: two long ones
        a = (k - 0.5) * 1.44
        add_slab(m, _rect(cc, u, n, 1.3, 0.46, (a, t0 + 0.26)), z + top, z + top + 0.36, col(WOOD))
        add_slab(m, _rect(cc, u, n, 1.2, 0.38, (a, t0 + 0.26)), z + top + 0.36, z + top + 0.43, col(goods[(k * 5 + salt + 1) % len(goods)]))


# ---------------------------------------------------------------- the step

def run() -> dict:
    if RESULT.exists():
        return json.loads(RESULT.read_text())
    issues.clear("markets")
    DIR.mkdir(parents=True, exist_ok=True)
    for f in DIR.glob("*.glb"):
        f.unlink()
    if not area.get("markets", True):
        out = {"markets": [], "note": "switched off in the area's config"}
        RESULT.write_text(json.dumps(out))
        STATS.write_text(json.dumps({"listed": 0, "drawn": [], "left_out": []}))
        return out
    from .export import Mesh, meshopt, write_glb
    ox, oy = load_origin()
    reg = fetch()
    street = _Street(ox, oy)
    walk = test_area.polygon()
    markets, left_out = [], []
    tmp = DIR / "_tmp.glb"
    for r in sorted(reg.itertuples(), key=lambda r: int(r.id_marche)):
        name = _name(r.nom_court)
        pieces = sorted([g for g in getattr(r.geometry, "geoms", [r.geometry]) if g.geom_type == "Polygon" and g.area > 20], key=lambda g: -g.area)
        ground = shapely.union_all(pieces) if pieces else Polygon()
        inside = ground.intersection(walk).area / ground.area if ground.area else 0.0
        if inside < MIN_INSIDE:
            left_out.append({"name": name, "why": f"{inside:.0%} of its pitch lies in the walkable area"})
            continue
        hours, assumed = _hours(r)
        if not any(hours):
            left_out.append({"name": name, "why": "the register gives it no day"})
            issues.found("market_without_days", f"{name}: the register gives no day on which it is held", todo="check the City's record; it is not drawn", where=(ground.centroid.x, ground.centroid.y), step="markets")
            continue
        if assumed:
            issues.found("market_hours_assumed", f"{name}: a day it is held on has no hours in the register", fixed="given the hours of its other days, or 7:00 to 14:30",
                         where=(ground.centroid.x, ground.centroid.y), step="markets")
        what = WHAT.get(str(r.produit).strip().lower(), str(r.produit).strip().lower())
        register = float(r.lineaire) if r.lineaire == r.lineaire and r.lineaire else float("nan")
        length = sum(float(max(np.hypot(*(np.diff(np.asarray(g.minimum_rotated_rectangle.exterior.coords)[:3], axis=0)).T))) for g in pieces)
        bays = [b for g in pieces for b in _lay(g, register / length if length else float("nan"), street)]
        fitted = len(bays)
        if np.isfinite(register):
            bays = _trim(bays, register)
        if not bays:
            left_out.append({"name": name, "why": "no stall fits on its pitch as the street is drawn"})
            issues.found("market_no_room", f"{name}: no stall fits on its pitch as the street is drawn", todo="look at what stands on its pitch in the viewer",
                         where=(ground.centroid.x, ground.centroid.y), step="markets")
            continue
        front_m = len(bays) * BAY
        if np.isfinite(register) and front_m < 0.6 * register:
            issues.found("market_short_of_stalls", f"{name}: {front_m:.0f} m of stall front fits on its pitch, of {register:.0f} m in the register",
                         where=(ground.centroid.x, ground.centroid.y), step="markets")
        # the stalls: one to three bays share an awning and a kind of goods
        rng = np.random.default_rng(zlib.crc32(f"market{r.id_marche}".encode()))
        m = Mesh()
        cs = np.array([b[0] for b in bays])
        on_road = shapely.contains_xy(street.roadway, cs[:, 0], cs[:, 1])
        zs = street.z(cs[:, 0], cs[:, 1]) + np.where(on_road, 0.0, 0.12)      # 0.12: the kerb, as the export has it
        palette = GOODS[_kind(what)]
        solids = []
        for run_ in _runs(bays):
            k = 0
            while k < len(run_):
                size = min(int(rng.integers(1, 4)), len(run_) - k)
                h = int(rng.integers(0, 65536))
                awning = AWNINGS[int(rng.integers(0, len(AWNINGS)))]
                back, salt = rng.random() < 0.45, int(rng.integers(0, 64))
                skirt = None if rng.random() < 0.5 else (PALE, PALE, PALE, GREEN, GREEN, GREEN, PALE, RED)[int(rng.integers(0, 8))]
                for q in range(size):
                    i = run_[k + q]
                    c, u, n = bays[i][0], bays[i][1], bays[i][2]
                    add_bay(m, c, u, n, float(zs[i]), (h & 255, h >> 8), awning, palette, k + q == 0, k + q == len(run_) - 1, back, skirt, salt + q)
                k += size
            a, b = bays[run_[0]], bays[run_[-1]]
            u, n = a[1], a[2]
            p0, p1 = a[0] - u * BAY / 2, b[0] + u * BAY / 2
            ring = [p0 - n * DEPTH / 2, p1 - n * DEPTH / 2, p1 + n * (DEPTH / 2 - 0.15), p0 + n * (DEPTH / 2 - 0.15)]
            solids.append([[round(float(x - ox), 2), round(float(y - oy), 2)] for x, y in ring])
        pos, nrm, col, uv0, uv1, idx = m.arrays()
        col = col.copy(); col[:, 0] = col[:, 0] * 40                      # the class, as the cells store it
        gl_pos = np.column_stack([pos[:, 0] - ox, pos[:, 2], -(pos[:, 1] - oy)])
        gl_nrm = np.column_stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]])
        write_glb(tmp, gl_pos, gl_nrm, col, uv0, uv1, idx, {"name": f"market_{int(r.id_marche)}"})
        out_file = DIR / f"{int(r.id_marche)}.glb"
        meshopt(tmp, out_file)
        x0, y0, x1, y1 = ground.bounds
        at = max(pieces, key=lambda g: g.area).representative_point()
        markets.append({
            "id": int(r.id_marche), "name": name, "what": what, "where": " ".join(str(r.localisation or "").split()),
            "hours": hours, "at": [round(at.x - ox, 1), round(at.y - oy, 1)],
            "box": [round(x0 - ox, 1), round(y0 - oy, 1), round(x1 - ox, 1), round(y1 - oy, 1)],
            "rings": [[[round(x - ox, 1), round(y - oy, 1)] for x, y in np.asarray(g.simplify(0.4).exterior.coords)[:-1]] for g in pieces],
            "file": f"markets/{out_file.name}", "bytes": out_file.stat().st_size, "triangles": int(len(idx) // 3),
            "bays": len(bays), "front_m": round(front_m), "register_m": round(register) if np.isfinite(register) else None,
            "fitted_bays": fitted, "solids": solids})
    tmp.unlink(missing_ok=True)
    out = {"markets": markets,
           "note": "hours: seven entries, Monday first, [start, end] in minutes after midnight (Paris time) or null; metres in the area's local frame"}
    STATS.write_text(json.dumps({"listed": int(len(reg)), "drawn": [{k: m_[k] for k in ("name", "bays", "front_m", "register_m", "fitted_bays", "triangles", "bytes")} for m_ in markets],
                                 "left_out": left_out}, indent=1, ensure_ascii=False))
    RESULT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    return out


if __name__ == "__main__":
    day = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    hm = lambda v: f"{v // 60}:{v % 60:02d}"
    for m_ in run()["markets"]:
        when = ", ".join(f"{day[d]} {hm(h[0])}-{hm(h[1])}" for d, h in enumerate(m_["hours"]) if h)
        print(f"{m_['name']:34s} {m_['what']:13s} {m_['bays']:4d} bays, {m_['front_m']:5d} m of {m_['register_m']} m  {m_['triangles']:7,d} tri  {m_['bytes'] / 1e3:6.0f} kB  {when}")
