"""Landmarks: churches, the town hall, the big venues and free-standing monuments get a model fitted
to the LiDAR points over them, in place of the rule-made roof and facade of an ordinary building.

Which buildings are landmarks is not decided here by name. It is read from IGN BD TOPO: the layer
`zone_d_activite_ou_d_interet` names places of worship, town halls, museums, venues and monuments and
gives the ground each one occupies, and `construction_ponctuelle` marks bell towers. A zone counts when
it is a real outline (not the 25 m2 square IGN draws round a point) and important enough (NATURES).

The model is fitted per building part, as BD TOPO cuts the building (it already separates a tower from
a nave from an aisle):

- a tower (small, squarish, and either marked as a bell tower or standing well above the rest), a round
  part, or a monument is a *lathe*: the part's own outline, scaled about its centre by how much of it
  is still there at each height. A square tower gets a pyramid spire, a round hall a cone or a dome;
- every other part is a *ridge* roof: the height across the part's long axis, measured as the median
  of the points in strips along that axis, times how the ridge rises and falls along it. That gives
  gables, lean-to aisles, hipped ends and flat roofs without choosing between them.

What is measured: where each part stands, the height of its walls and the shape of its roof. What is
by rule: everything on the walls. A church (Eglise, Basilique, Chapelle) gets the church walls the
viewer already draws (round-headed windows along the sides, a rose on a gable end, belfry openings on
a tower); every other landmark keeps ordinary windows. Nothing is read from photographs or drawings.

A landmark with a model written by hand (church.py: Saint-Ambroise) keeps it.

Output: data/.../interim/landmarks.json, one entry per landmark with its fitted parts.
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import Point, Polygon
from shapely.geometry.polygon import orient

from . import area, church, grid, heights, infill, lidar
from .common import INTERIM, RAW, RAW_AREA, http_get

OUT = INTERIM / "landmarks.json"
WFS = "https://data.geopf.fr/wfs/ows"
LAYERS = {"zones": "BDTOPO_V3:zone_d_activite_ou_d_interet", "points": "BDTOPO_V3:construction_ponctuelle"}

# nature of the zone -> (kind of model, least importance accepted: IGN's 1 is the most important, 6 the least)
NATURES = {"Culte chrétien": ("worship", 5), "Culte israélite": ("worship", 5), "Culte musulman": ("worship", 5), "Culte divers": ("worship", 5),
           "Mairie": ("hall", 5), "Musée": ("hall", 5), "Salle de spectacle ou conférence": ("hall", 4), "Monument": ("monument", 5)}
CHURCHES = {"Eglise", "Basilique", "Chapelle", "Cathédrale"}
MIN_ZONE = 150.0            # m2: smaller than this the zone is IGN's square round a point, not an outline
BAYS, GABLE, TOWER, BLIND, FRONT = 110, 120, 130, 100, 255   # wall codes in COLOR_0 alpha (see church.py, look.ts)
TOWER_AREA, ROUND = 220.0, 0.80     # a tower is smaller than this; a round part is at least this compact (4 pi A / P^2)
MONUMENT_R, MONUMENT_MIN = 9.0, 4.0  # points within this of a monument's point; it must stand this high to be modelled
MIN_PTS = 40


def _fetch(key: str) -> gpd.GeoDataFrame:
    f = RAW_AREA / "bdtopo" / f"{LAYERS[key].split(':')[1]}.json"
    if not f.exists():
        x0, y0, x1, y1 = grid.build_area().bounds
        r = http_get(WFS, tag="ign-bdtopo", timeout=300, params={
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": LAYERS[key], "SRSNAME": "EPSG:2154",
            "BBOX": f"{x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f},EPSG:2154", "OUTPUTFORMAT": "application/json", "COUNT": 5000})
        r.raise_for_status()
        json.loads(r.content)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(r.content)
    feats = json.loads(f.read_text())["features"]
    if not feats:
        return gpd.GeoDataFrame({"nature": [], "geometry": []}, geometry="geometry", crs=2154)
    g = gpd.GeoDataFrame.from_features(feats, crs=2154)
    g["geometry"] = shapely.force_2d(g.geometry.values)
    return g


def selection() -> list[dict]:
    """The zones that count as landmarks, inside the build area."""
    ba = grid.build_area()
    z = _fetch("zones")
    out = []
    hand = church.footprint().buffer(5) if _hand_church() else Polygon()
    for r in z.itertuples():
        if r.nature not in NATURES or not r.geometry.intersects(ba):
            continue
        kind, least = NATURES[r.nature]
        detail = r.nature_detaillee if isinstance(r.nature_detaillee, str) else ""
        name = r.toponyme if isinstance(r.toponyme, str) else ""
        if int(r.importance or 9) > least or (kind != "monument" and r.geometry.area < MIN_ZONE):
            continue
        if r.geometry.intersects(hand):
            continue
        if kind == "worship":
            kind = "church" if detail in CHURCHES else "hall"
        out.append({"id": r.cleabs, "name": name, "nature": r.nature, "detail": detail, "kind": kind, "geometry": r.geometry})
    return out


def _hand_church() -> bool:
    """Is the church with a hand-written model in this area?"""
    if "saint_ambroise" in area.LANDMARKS:
        return True
    if "auto" not in area.LANDMARKS:
        return False
    try:
        return church.outline().intersects(grid.build_area())
    except Exception:
        return False


# ---------------------------------------------------------------- fitting

def _frame(poly: Polygon):
    """Centre, unit vector along the long side of the smallest rectangle round the part, and across."""
    r = np.array(poly.minimum_rotated_rectangle.exterior.coords)[:4]
    d = [np.hypot(*(r[(i + 1) % 4] - r[i])) for i in range(4)]
    i = int(np.argmax(d))
    e = (r[(i + 1) % 4] - r[i]) / max(d[i], 1e-6)
    if e[0] < 0 or (abs(e[0]) < 1e-9 and e[1] < 0):
        e = -e
    return r.mean(axis=0), e, np.array([-e[1], e[0]]), max(d), min(d)


def _dp(x, y, tol):
    """Indices of the knots of a polyline simplified to within tol (Douglas-Peucker on y)."""
    keep = np.zeros(len(x), bool)
    keep[[0, -1]] = True
    stack = [(0, len(x) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        t = (x[i + 1:j] - x[i]) / max(x[j] - x[i], 1e-9)
        dev = np.abs(y[i + 1:j] - (y[i] + t * (y[j] - y[i])))
        k = int(np.argmax(dev))
        if dev[k] > tol:
            keep[i + 1 + k] = True
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return np.where(keep)[0]


def _strip(v, h, lo, hi, n, q=50):
    """Percentile q of h in n strips of v between lo and hi; empty strips are filled from their neighbours."""
    edges = np.linspace(lo, hi, n + 1)
    mid = (edges[:-1] + edges[1:]) / 2
    idx = np.clip(np.digitize(v, edges) - 1, 0, n - 1)
    out = np.full(n, np.nan)
    for k in range(n):
        s = h[idx == k]
        if len(s) >= 4:
            out[k] = np.percentile(s, q)
    ok = ~np.isnan(out)
    if not ok.any():
        return mid, None
    return mid, np.interp(mid, mid[ok], out[ok])


def _lathe(poly: Polygon, xy, h, floor: float):
    """How much of the part is left at each height: [(height, scale of the outline about its centre)]."""
    hull = poly.convex_hull
    cx, cy = hull.centroid.coords[0]
    res = 0.5
    ix, iy = np.floor((xy[:, 0] - cx) / res).astype(int), np.floor((xy[:, 1] - cy) / res).astype(int)
    top: dict = {}
    for a, b, z in zip(ix, iy, h):
        if z > top.get((a, b), -1e9):
            top[(a, b)] = z
    t = np.array(list(top.values()))
    hi = float(np.percentile(h, 99.7)) if len(h) > 300 else float(h.max())
    lo = float(max(floor, np.percentile(t, 15)))
    if hi - lo < 1.5:
        return {"type": "lathe", "centre": [cx, cy], "profile": [[float(np.median(t)), 1.0]], "top": float(np.median(t))}
    zs = np.linspace(lo, hi, 40)
    n0 = max((t >= lo).sum(), 1)
    s = np.sqrt(np.array([(t >= z).sum() for z in zs]) / n0)
    s = np.minimum.accumulate(s)
    s[-1] = 0.0
    k = _dp(zs, s, 0.05)
    prof = [[float(zs[i]), float(min(s[i], 1.0))] for i in k]
    prof[0][1] = 1.0
    return {"type": "lathe", "centre": [cx, cy], "profile": prof, "top": hi}


def _ridge(poly: Polygon, xy, h):
    """The height across the long axis (knots of c, z) and the rise of the ridge along it (knots of a, t)."""
    o, e, n, L, W = _frame(poly)
    a, c = (xy - o) @ e, (xy - o) @ n
    nc = int(np.clip(round(W / 1.2), 3, 16))
    cm, zc = _strip(c, h, -W / 2, W / 2, nc)
    if zc is None:
        return None
    zc = np.concatenate([[zc[0]], zc, [zc[-1]]])
    cm = np.concatenate([[-W / 2 - 0.5], cm, [W / 2 + 0.5]])
    k = _dp(cm, zc, 0.35)
    ck, zk = cm[k], zc[k]
    eave, ridge = float(zk.min()), float(zk.max())
    ak, tk = np.array([-L / 2 - 0.5, L / 2 + 0.5]), np.array([1.0, 1.0])
    if ridge - eave > 1.5:
        cr = float(ck[int(np.argmax(zk))])
        near = np.abs(c - cr) < max(1.5, W * 0.12)
        na = int(np.clip(round(L / 2.5), 2, 24))
        am, za = _strip(a[near], h[near], -L / 2, L / 2, na, q=70)
        if za is not None:
            t = np.clip((za - eave) / (ridge - eave), 0.0, 1.2)
            am = np.concatenate([[-L / 2 - 0.5], am, [L / 2 + 0.5]])
            t = np.concatenate([[t[0]], t, [t[-1]]])
            k = _dp(am, t, 0.10)
            ak, tk = am[k], t[k]
    return {"type": "ridge", "origin": [float(o[0]), float(o[1])], "axis": [float(e[0]), float(e[1])], "eave": eave,
            "c": [float(v) for v in ck], "z": [float(v) for v in zk], "a": [float(v) for v in ak], "t": [float(v) for v in tk]}


def _points_in(pts, poly: Polygon, inset=0.4):
    x0, y0, x1, y1 = poly.bounds
    c = pts[np.searchsorted(pts[:, 0], x0):np.searchsorted(pts[:, 0], x1, side="right")]
    c = c[(c[:, 1] >= y0) & (c[:, 1] <= y1)]
    inner = poly.buffer(-inset)
    if inner.is_empty or inner.area < 0.3 * poly.area:
        inner = poly
    return c[shapely.contains_xy(inner, c[:, 0], c[:, 1])]


def _returns(x0, y0, x1, y1):
    """Every LiDAR return in the box as rows of x, y, z, class, read from the tiles on disk. The points
    the pipeline keeps for the whole area are only those classified as building, and the classification
    misses whole church roofs and most spires; a landmark is fitted to everything that is not ground,
    vegetation or water."""
    import laspy
    out = []
    for t in lidar.tiles():
        f = RAW / "lidar" / t["url_npl"].rsplit("/", 1)[1]
        if not f.exists():
            continue
        with laspy.CopcReader.open(f) as rd:
            hd = rd.header
            if hd.maxs[0] < x0 or hd.mins[0] > x1 or hd.maxs[1] < y0 or hd.mins[1] > y1:
                continue
            q = rd.query(laspy.copc.Bounds(mins=np.array([x0, y0]), maxs=np.array([x1, y1])))
            out.append(np.column_stack([np.asarray(q.x), np.asarray(q.y), np.asarray(q.z), np.asarray(q.classification)]))
    return np.concatenate(out) if out else np.zeros((0, 4))


def _monument_points(p: Point):
    return _returns(p.x - MONUMENT_R - 3, p.y - MONUMENT_R - 3, p.x + MONUMENT_R + 3, p.y + MONUMENT_R + 3)


def _otsu(v):
    """The height that best parts the values into a low and a high group, and how far apart the groups are."""
    hist, edges = np.histogram(v, bins=64)
    mid = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    s0 = np.cumsum(hist * mid)
    m0, m1 = s0 / np.maximum(w0, 1), (s0[-1] - s0) / np.maximum(w1, 1)
    k = int(np.argmax(w0 * w1 * (m0 - m1) ** 2))
    return float(edges[k + 1]), float(m1[k] - m0[k])


def _raised(poly: Polygon, xy, h):
    """Parts of a part that stand above the rest behind a step: a drum above its annexes, a nave above its
    aisles, a tower BD TOPO did not cut out. Found on a 1 m raster of the highest return per cell: the
    cells above the height that best parts the part in two, kept where the step at their edge is real.
    Returns outlines."""
    from scipy import ndimage
    x0, y0, x1, y1 = poly.bounds
    nx, ny = int(np.ceil(x1 - x0)) + 1, int(np.ceil(y1 - y0)) + 1
    ix, iy = np.clip((xy[:, 0] - x0).astype(int), 0, nx - 1), np.clip((xy[:, 1] - y0).astype(int), 0, ny - 1)
    top = np.full((ny, nx), -1e9)
    np.maximum.at(top, (iy, ix), h)
    empty = top < -1e8
    if empty.all():
        return []
    idx = ndimage.distance_transform_edt(empty, return_distances=False, return_indices=True)
    top = ndimage.median_filter(top[tuple(idx)], 3)
    gx, gy = np.meshgrid(x0 + np.arange(nx) + 0.5, y0 + np.arange(ny) + 0.5)
    inside = shapely.contains_xy(poly, gx, gy)
    if inside.sum() < 30:
        return []
    v = top[inside]
    if np.percentile(v, 97) - np.percentile(v, 10) < 4.0:
        return []
    thr, apart = _otsu(v)
    if apart < 3.0:
        return []
    lab, n = ndimage.label(inside & (top > thr))
    out = []
    for k in range(1, n + 1):
        comp = lab == k
        size = int(comp.sum())
        if size < 6 or size > 0.85 * inside.sum():
            continue
        ring = ndimage.binary_dilation(comp, iterations=2) & inside & ~comp
        rim = comp & ~ndimage.binary_erosion(comp, iterations=2)
        if ring.sum() < 4 or np.median(top[rim]) - np.median(top[ring]) < 2.5:
            continue
        if size < 30 and np.median(top[comp]) < thr + 4.0:      # a small bump is a dormer or a lift housing
            continue
        cells = shapely.union_all([shapely.box(x0 + c, y0 + r, x0 + c + 1, y0 + r + 1) for r, c in np.argwhere(comp)])
        shape = cells.buffer(0.7, join_style="mitre").buffer(-0.7, join_style="mitre")
        shape = max(getattr(shape, "geoms", [shape]), key=lambda g: g.area)
        shape = Polygon(shape.exterior)
        rect, hull = shape.minimum_rotated_rectangle, shape.convex_hull
        if 4 * np.pi * shape.area / shape.length ** 2 > 0.70 and shape.area > 0.88 * hull.area:
            shape = hull.simplify(0.6)                            # round: keep its own outline
        elif shape.area > 0.80 * rect.area:
            shape = rect
        else:
            shape = shape.simplify(1.0)
        shape = shape.intersection(poly)
        shape = max(getattr(shape, "geoms", [shape]), key=lambda g: g.area) if not shape.is_empty else shape
        if shape.is_empty or shape.geom_type != "Polygon" or shape.area < 6:
            continue
        out.append((orient(Polygon(shape.exterior), 1.0), float(np.median(top[ring]))))
    return out


def _offset(poly: Polygon, xy, h):
    """The height as a function of the distance in from the outline (knots of d, z): the roof of a building
    round a courtyard, or of any part too irregular to have one ridge."""
    d = shapely.distance(shapely.points(xy), poly.boundary)
    dmax = float(np.percentile(d, 99.5))
    if dmax < 1.0:
        return None
    n = int(np.clip(round(dmax / 1.0), 2, 14))
    dm, z = _strip(d, h, 0.0, dmax, n)
    if z is None:
        return None
    dm, z = np.concatenate([[0.0], dm]), np.concatenate([[z[0]], z])
    k = _dp(dm, z, 0.35)
    return {"type": "offset", "d": [float(v) for v in dm[k]], "z": [float(v) for v in z[k]], "top": float(z[k].max())}


def _rms(model, poly, xy, h):
    if model is None:
        return 1e9
    if model["type"] == "offset":
        z = np.interp(shapely.distance(shapely.points(xy), poly.boundary), model["d"], model["z"])
    else:
        z = _zfun(model)(xy[:, 0], xy[:, 1])
    return float(np.sqrt(np.mean(np.clip(h - z, -6, 6) ** 2)))


def _fit_part(poly: Polygon, xy, h, marked: bool, body: float, depth: int = 0) -> list[dict]:
    """The fitted pieces of one part: itself, and whatever stands above it behind a step."""
    ring = lambda q: [[float(x), float(y)] for x, y in q.exterior.coords[:-1]] if not q.interiors else \
        {"outer": [[float(x), float(y)] for x, y in q.exterior.coords[:-1]], "holes": [[[float(x), float(y)] for x, y in r.coords[:-1]] for r in q.interiors]}
    info = {"points": int(len(h)), "area": round(poly.area, 1)}
    if len(h) < MIN_PTS:
        return [{"ring": ring(poly), "role": "body", "model": {"type": "flat", "top": float(np.median(h)) if len(h) else body}, **info}]
    _, _, _, L, W = _frame(poly)
    compact = 4 * np.pi * poly.area / poly.length ** 2
    squarish = poly.area < TOWER_AREA and L / max(W, 1e-3) < 1.8
    out, rest = [], np.ones(len(h), bool)
    if depth < 3:
        for shape, level in _raised(poly, xy, h):
            m = shapely.contains_xy(shape, xy[:, 0], xy[:, 1]) & (h > level + 1.0)
            if m.sum() < 12:
                continue
            sub = _fit_part(shape, xy[m], h[m], marked, body, depth + 1)
            for q in sub:
                q.setdefault("found", "above a step")
            out += sub
            rest &= ~shapely.contains_xy(shape.buffer(0.5), xy[:, 0], xy[:, 1])
    if rest.sum() >= MIN_PTS:
        xy, h = xy[rest], h[rest]
    if squarish and (marked or depth > 0 or float(np.percentile(h, 90)) > 1.3 * body + 3.0):
        return out + [{"ring": ring(poly), "role": "tower", "model": _lathe(poly, xy, h, float(np.percentile(h, 10))), **info}]
    if compact > ROUND and poly.area > 60 and not poly.interiors:
        return out + [{"ring": ring(poly), "role": "round", "model": _lathe(poly, xy, h, float(np.percentile(h, 8))), **info}]
    a, b = _ridge(poly, xy, h), _offset(poly, xy, h)
    ra, rb = _rms(a, poly, xy, h), _rms(b, poly, xy, h)
    model = a if (ra <= rb * 1.1 and not poly.interiors) else b
    if model is None:
        model = {"type": "flat", "top": float(np.median(h))}
    return out + [{"ring": ring(poly), "role": "body", "model": model, "rms": round(min(ra, rb), 2), **info}]


def _fit_monument(lm: dict) -> dict | None:
    p = lm["geometry"].centroid
    q = _monument_points(p)
    if len(q) < MIN_PTS:
        return None
    d = np.hypot(q[:, 0] - p.x, q[:, 1] - p.y)
    gr = q[(q[:, 3] == 2) & (d < MONUMENT_R + 3)]
    if len(gr) < 10:
        return None
    g = float(np.median(gr[:, 2]))
    s = q[(d < MONUMENT_R) & ~np.isin(q[:, 3], [2, 3, 4, 5, 9, 65, 66]) & (q[:, 2] > g + 0.6)]
    if len(s) < MIN_PTS or s[:, 2].max() - g < MONUMENT_MIN:
        return None
    # the monument is the mass round the highest returns; a kiosk or a lamp a few metres off is not part of it
    topc = s[s[:, 2] > np.percentile(s[:, 2], 90)][:, :2].mean(axis=0)
    s = s[np.hypot(s[:, 0] - topc[0], s[:, 1] - topc[1]) < MONUMENT_R * 0.8]
    base = shapely.MultiPoint(s[s[:, 2] < g + 3.0][:, :2] if (s[:, 2] < g + 3.0).sum() >= 8 else s[:, :2]).convex_hull
    if base.geom_type != "Polygon" or base.area < 1.0:
        base = Point(*topc).buffer(1.2, 4)
    ring = orient(base.simplify(0.3), 1.0)
    model = _lathe(ring, s[:, :2], s[:, 2] - g, 0.6)
    model["centre"] = [float(topc[0]), float(topc[1])]
    return {"ground": g, "parts": [{"ring": [[float(x), float(y)] for x, y in ring.exterior.coords[:-1]], "role": "monument", "model": model, "points": int(len(s))}], "bids": []}


def _fit_building(lm: dict, b: gpd.GeoDataFrame, towers) -> dict | None:
    zone = lm["geometry"]
    inter = b.geometry.intersection(zone).area
    sel = b[(inter > 0.5 * b.geometry.area) | ((inter > 40) & (inter > 0.25 * b.geometry.area))]
    if not len(sel) or sel.geometry.area.sum() < 60:
        return None
    g = float(sel.ground_z.median())
    x0, y0, x1, y1 = sel.total_bounds
    q = _returns(x0 - 1, y0 - 1, x1 + 1, y1 + 1)
    q = q[~np.isin(q[:, 3], [2, 3, 4, 5, 9, 65, 66]) & (q[:, 2] > g + 2.0)]
    pts = q[np.argsort(q[:, 0], kind="stable")][:, :3]
    raw = []
    for r in sel.itertuples():
        poly = orient(r.geometry.simplify(0.25), 1.0)
        if poly.geom_type != "Polygon" or poly.area < 4:
            continue
        poly = Polygon(poly.exterior, [i for i in poly.interiors if Polygon(i).area > 12])   # a light well is not a courtyard
        p = _points_in(pts, poly)
        raw.append((r, poly, p[:, :2], p[:, 2] - g))
    if not raw:
        return None
    big = [h for _, poly, _, h in raw if poly.area >= TOWER_AREA and len(h) >= MIN_PTS]
    body = float(np.median(np.concatenate(big))) if big else float(np.median(np.concatenate([h for *_, h in raw if len(h)] or [np.array([float(sel.height.median())])])))
    parts = []
    for r, poly, xy, h in raw:
        parts += _fit_part(poly, xy, h, any(poly.buffer(2.0).contains(t) for t in towers), body)
    return {"ground": g, "parts": parts, "bids": [str(v) for v in sel.bid]}


def load() -> list[dict]:
    if OUT.exists():
        return json.loads(OUT.read_text())
    out, skipped = [], []
    if "auto" in area.LANDMARKS:
        b = gpd.GeoDataFrame(__import__("pandas").concat([heights.load()[infill.COLS], infill.load()], ignore_index=True), geometry="geometry", crs=2154)
        built = shapely.STRtree(b.geometry.values)
        pp = _fetch("points")
        towers = [g for g, nat in zip(pp.geometry, pp.nature) if nat == "Clocher"] if len(pp) else []
        taken: set = set()
        for lm in sorted(selection(), key=lambda v: -v["geometry"].area):
            if lm["kind"] == "monument" and len(built.query(lm["geometry"].centroid.buffer(3.0), predicate="intersects")):
                skipped.append({"name": lm["name"], "nature": lm["nature"], "why": "stands on or against a building"})
                continue
            fit = _fit_monument(lm) if lm["kind"] == "monument" else _fit_building(lm, b[~b.bid.isin(taken)], towers)
            if fit is None:
                skipped.append({"name": lm["name"], "nature": lm["nature"], "why": "nothing standing there to fit" if lm["kind"] == "monument" else "no building part mostly inside the zone"})
                continue
            taken |= set(fit["bids"])
            out.append({"id": lm["id"], "name": lm["name"], "nature": lm["nature"], "detail": lm["detail"], "kind": lm["kind"], **fit})
    OUT.write_text(json.dumps(out, ensure_ascii=False))
    (INTERIM / "landmarks_stats.json").write_text(json.dumps({
        "modelled": [{"name": v["name"], "nature": v["nature"], "detail": v["detail"], "kind": v["kind"],
                      "parts": {k: sum(p["role"] == k for p in v["parts"]) for k in ("body", "tower", "round", "monument")},
                      "roofs": {k: sum(p["model"]["type"] == k for p in v["parts"]) for k in ("ridge", "offset", "lathe", "flat")},
                      "top_m": round(max(_top(p["model"]) for p in v["parts"]), 1)} for v in out],
        "skipped": skipped, "hand_model": ["Église Saint-Ambroise"] if _hand_church() else []}, indent=1, ensure_ascii=False))
    return out


def _top(model) -> float:
    return float(model["top"]) if "top" in model else float(max(model["z"]) if model["type"] == "ridge" else 0.0)


def _poly(ring) -> Polygon:
    return Polygon(ring["outer"], ring["holes"]) if isinstance(ring, dict) else Polygon(ring)


def footprint(lm: dict) -> Polygon:
    return shapely.union_all([_poly(p["ring"]).buffer(0) for p in lm["parts"]]).buffer(0.05).buffer(-0.05)


# ---------------------------------------------------------------- meshing

def _zfun(model):
    """Height of the roof above the landmark's ground at (x, y) arrays, for a ridge or flat part."""
    if model["type"] == "flat":
        return lambda x, y: np.full(np.shape(x), float(model["top"]))
    o, e = np.array(model["origin"]), np.array(model["axis"])
    n = np.array([-e[1], e[0]])
    ck, zk, ak, tk = (np.array(model[k]) for k in ("c", "z", "a", "t"))
    eave = model["eave"]

    def z(x, y):
        d = np.column_stack([np.ravel(x), np.ravel(y)]) - o
        return (eave + (np.interp(d @ n, ck, zk) - eave) * np.interp(d @ e, ak, tk)).reshape(np.shape(x))
    return z


def _cells(poly: Polygon, model):
    """The part cut along the knot lines of its roof, so that the roof is flat inside each piece."""
    if model["type"] == "flat":
        return [poly]
    o, e = np.array(model["origin"]), np.array(model["axis"])
    n = np.array([-e[1], e[0]])
    R = poly.length
    out = [poly]
    for knots, along, across in ((model["c"][1:-1], e, n), (model["a"][1:-1], n, e)):
        for k in knots:
            p = o + across * k
            half = Polygon([p - along * R, p + along * R, p + along * R + across * R * 2, p - along * R + across * R * 2])
            nxt = []
            for q in out:
                for piece in (q.intersection(half), q.difference(half)):
                    nxt += [g for g in getattr(piece, "geoms", [piece]) if g.geom_type == "Polygon" and g.area > 0.02]
            out = nxt
    return out


def add(m, lm: dict, ground: float, base: float, cls_wall: int, cls_roof: int, triangulate, runs, hsh):
    """Mesh one landmark. `ground` is its ground level in the mesh's z, `base` how far down its walls go."""
    church_like = lm["kind"] == "church"
    stone = lambda code: (cls_wall, hsh[0], hsh[1], code)
    slate = (cls_roof, hsh[0], hsh[1], 255)
    whole = footprint(lm).boundary
    bodies = [p for p in lm["parts"] if p["role"] == "body" and p["model"]["type"] == "ridge"]
    main = max(bodies, key=lambda p: _poly(p["ring"]).area)["model"]["axis"] if bodies else None

    def tri3(p, col, flip_up=False):
        p = np.asarray(p, float)
        nrm = np.cross(p[1] - p[0], p[2] - p[0])
        ln = np.linalg.norm(nrm)
        if ln < 1e-9:
            return
        if flip_up and nrm[2] < 0:
            p, nrm = p[::-1], -nrm
        m.add(p, nrm / ln, col, np.zeros((3, 2)), (1, 1), [0, 1, 2])

    def walls(v, top, code_of, zlow=None):
        """Walls under a ring of (x, y) with a top height per vertex; the ring runs counter-clockwise."""
        v = np.asarray(v, float)
        L, off, tot, rid = runs(v)
        hrun = {int(k): float(np.median(np.concatenate([top[rid == k], np.roll(top, -1)[rid == k]]))) for k in np.unique(rid)}
        for i in range(len(v)):
            if L[i] < 1e-3:
                continue
            j = (i + 1) % len(v)
            a, b = v[i], v[j]
            nx, ny = (b[1] - a[1]) / L[i], -(b[0] - a[0]) / L[i]
            z0 = base if zlow is None else ground + zlow
            v0 = z0 - ground if zlow is None else 0.0
            code, H = code_of(i, a, b, L[i], tot[i], hrun[int(rid[i])])
            dz = 0.0 if zlow is None else zlow
            m.add([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], ground + top[j]), (a[0], a[1], ground + top[i])], (nx, ny, 0), stone(code),
                  [(off[i], v0), (off[i] + L[i], v0), (off[i] + L[i], top[j] - dz), (off[i], top[i] - dz)], (tot[i], H), [0, 1, 2, 0, 2, 3])

    for part in lm["parts"]:
        poly = orient(_poly(part["ring"]).buffer(0), 1.0)
        if poly.geom_type != "Polygon":
            continue
        model, role = part["model"], part["role"]

        def code_of(i, a, b, L, U, H, role=role):
            outside = Point((a + b) / 2).distance(whole) < 0.35
            if not church_like:
                return (FRONT if outside and role != "monument" else BLIND), float(np.floor(max(H, 0.0) * 8) / 8)
            if role == "tower":
                return TOWER, H
            if not outside or U < 4.0:
                return BLIND, H
            if main is not None and role == "body" and abs((b - a) @ np.array(main)) / L < 0.5 and U >= 7.0 and U == L:
                return GABLE, H
            return BAYS, H

        if model["type"] == "lathe":
            hull = orient(poly.convex_hull.simplify(0.3), 1.0)
            c = np.array(model["centre"])
            v = np.asarray(poly.exterior.coords)[:-1]
            prof = model["profile"]
            walls(v, np.full(len(v), prof[0][0]), code_of)
            hv = np.asarray(hull.exterior.coords)[:-1]
            if len(prof) == 1 or poly.area > hull.area * 1.02 or hull.area > poly.area * 1.02:
                verts, tri = triangulate(poly)       # the lid between the outline and the first ring
                if len(tri):
                    m.add(np.column_stack([verts, np.full(len(verts), ground + prof[0][0])]), (0, 0, 1), slate, verts, (0, 0), tri)
            for (z0, s0), (z1, s1) in zip(prof[:-1], prof[1:]):
                r0, r1 = c + (hv - c) * s0, c + (hv - c) * s1
                steep = (z1 - z0) > 4.0 * max(s0 - s1, 1e-6) * float(np.hypot(*(hv - c).T).mean())
                col = stone(BLIND) if steep and role != "round" else slate
                for i in range(len(hv)):
                    j = (i + 1) % len(hv)
                    q = [(*r0[i], ground + z0), (*r0[j], ground + z0), (*r1[j], ground + z1), (*r1[i], ground + z1)]
                    tri3(q[:3], col)
                    if s1 > 1e-4:
                        tri3([q[0], q[2], q[3]], col)
            if prof[-1][1] > 1e-4:                    # a flat top
                top = c + (hv - c) * prof[-1][1]
                verts, tri = triangulate(Polygon(top))
                if len(tri):
                    m.add(np.column_stack([verts, np.full(len(verts), ground + prof[-1][0])]), (0, 0, 1), slate, verts, (0, 0), tri)
            continue

        if model["type"] == "offset":
            dk, zk = model["d"], model["z"]
            for r in [poly.exterior, *poly.interiors]:
                v = np.asarray(r.coords)[:-1]
                walls(v, np.full(len(v), zk[0]), code_of)
            prev = poly
            for k in range(1, len(dk) + 1):
                nxt = poly.buffer(-dk[k], join_style="mitre", mitre_limit=2.0) if k < len(dk) else Polygon()
                nxt = nxt if nxt.is_empty else shapely.union_all([g for g in getattr(nxt, "geoms", [nxt]) if g.geom_type == "Polygon" and g.area > 1.0] or [Polygon()])
                band = prev.difference(nxt.buffer(-1e-6)) if not nxt.is_empty else prev
                z_in = zk[min(k, len(zk) - 1)]
                for piece in getattr(band, "geoms", [band]):
                    if piece.geom_type != "Polygon" or piece.area < 0.02:
                        continue
                    verts, tri = triangulate(piece)
                    if not len(tri):
                        continue
                    verts = np.asarray(verts, float)
                    inner = (shapely.distance(shapely.points(verts), nxt.boundary) < 1e-3) if not nxt.is_empty else np.zeros(len(verts), bool)
                    p3 = np.column_stack([verts, ground + np.where(inner, z_in, zk[k - 1])])
                    for t in np.asarray(tri).reshape(-1, 3):
                        tri3(p3[t], slate, flip_up=True)
                if nxt.is_empty:
                    break
                prev = nxt
            continue

        zf = _zfun(model)
        pieces = _cells(poly, model)
        # the outline with the corners of the roof pieces on it, so that walls and roof share their top edge
        ring = shapely.union_all([p.buffer(0) for p in pieces]) if len(pieces) > 1 else poly
        pts = np.array([q for p in pieces for q in p.exterior.coords[:-1]])
        for ext in [poly.exterior, *poly.interiors]:
            on = pts[shapely.distance(shapely.points(pts), ext) < 1e-6] if len(pts) else pts
            s = np.unique(np.round(np.concatenate([[ext.project(Point(q)) for q in on], [ext.project(Point(q)) for q in ext.coords[:-1]]]), 5))
            v = np.array([ext.interpolate(float(t)).coords[0] for t in s])
            if len(v) >= 3:
                walls(v, zf(v[:, 0], v[:, 1]), code_of)
        for piece in pieces:
            verts, tri = triangulate(orient(piece, 1.0))
            if not len(tri):
                continue
            verts = np.asarray(verts, float)
            z = zf(verts[:, 0], verts[:, 1])
            p3 = np.column_stack([verts, ground + z])
            for t in np.asarray(tri).reshape(-1, 3):
                tri3(p3[t], slate, flip_up=True)


if __name__ == "__main__":
    for v in load():
        print(f"{v['kind']:9s} {v['name'][:44]:44s} parts {[p['role'] + ':' + p['model']['type'] for p in v['parts']]}")
    print((INTERIM / "landmarks_stats.json").read_text()[-600:])
