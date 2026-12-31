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
Two rules keep that honest on a church of our time. A gable end gets its rose only where the wall is tall
enough to hold one. And a flat roof whose returns the survey classes as vegetation, lying on the roof and
not above it, is a roof garden (`_planted`): it is drawn planted, and a church under one keeps plain walls.

Hand models (optional). A fitted model gives the bulk and nothing finer, and a thin monument is hard
to fit at all. A file `config/landmarks/<any name>.yaml` replaces or adds to the fitted model of the
landmark whose IGN name it gives under `match`; or, for one IGN does not list, it gives `place: [x, y]`
(Lambert-93) and a `name`, and the landmark is added where it says (skipped in an area that does not
reach there). It is a short list of solids in the landmark's own frame, in metres: `spindle` (a round or
many-sided solid given as radius against height), `box` (a rectangle or outline between two heights,
with a flat, pyramid or gable top, or a roof that climbs to a smaller outline: `taper`, `hip`), `limb` (a tapering round bar between two points: an arm, a pole, the
body of an animal), `ribbon` (a strip that follows a line of heights `along: [[a, z], ...]`, straight or as a `curve`, `c: [c0, c1]` wide and
`dz: [below, above]` thick: a deck, an arch, a handrail; `up_to: z` gives it a level top instead, the wall over an arch), `stairs` (treads `from: [a, z]` `to: [a, z]`, `c` wide; `down_to` makes the flight a solid
block), `railing` (a top rail, a foot rail, posts and crossed bars on a line of heights, at `c`) and `truss` (the same figure as high as a girder: `height`, a panel `every` so many metres, `chord`, `post` and `bar` thick, `fill: zigzag` for one bar a panel); these four run across the frame with `across: true`
(heights against c, `a` for the width). Then `figure` (a plain stand-in for a person, a rider or a lion: a pose, a height, where it
stands and which way it faces; statues.py draws it) and `group` (some of these, repeated turned about the
axis by each angle of `about_deg`). `places: [[x, y], ...]` stands the same model at several points (a pair
of columns), `name` beside `match` names a monument IGN leaves unnamed, and `stone: cream | ochre | white | grey | rose` picks the wash
of its walls (by lot otherwise). Sizes and positions are meant
to be read off the fit and the LiDAR returns:

    uv run python -m pipeline.landmarks draft "Colonne de Juillet"     # the fit, written as a hand file to edit
    uv run python -m pipeline.landmarks profile "Colonne de Juillet"   # measured radius at each height
    uv run python -m pipeline.landmarks profile 653332,6863241         # the same round a point
    uv run python -m pipeline.landmarks plan "<name>" [axis_deg]       # a building: its heights as a picture with a metre grid

A rule goes with them: an area's town hall gets a hand model (HAND_WANTED). The fit gives a town hall its
bulk and nothing of its front, and it is the one public building every arrondissement has. The step names
a town hall that still stands on its fit, in its output and under `hand_model_wanted` in the stats; it
does not stop for it. A building's hand file has more to say than a monument's: a `box` takes
`walls: civic` or `arcade` (the two tall floors of a town hall, drawn by the viewer), a roof that climbs to
a `cap` (`roof: taper`) or by `steps` in from every side (`roof: hip`), a `roof_material`, and may be a roof
alone (both heights of `z` the same); `ground` in the file is the altitude its heights are measured from.

Saint-Ambroise has an older hand model written as code (church.py) and keeps it.

Statues, busts and Wallace fountains (statues.py: positions from Wikidata and the City's fountain
register, shapes by rule) are stood through the same path as a placed hand file, except where a monument
with a model of its own already stands: that model has its own figures.

Output: data/.../interim/landmarks.json, one entry per landmark with its fitted parts.
"""
from __future__ import annotations

import json
import re
import unicodedata

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient

from . import area, church, grid, heights, infill, issues, lidar, memo, statues
from .common import CONFIG, INTERIM, RAW, RAW_AREA, http_get

OUT = INTERIM / "landmarks.json"
WFS = "https://data.geopf.fr/wfs/ows"
LAYERS = {"zones": "BDTOPO_V3:zone_d_activite_ou_d_interet", "points": "BDTOPO_V3:construction_ponctuelle"}

# nature of the zone -> (kind of model, least importance accepted: IGN's 1 is the most important, 6 the least)
NATURES = {"Culte chrétien": ("worship", 5), "Culte israélite": ("worship", 5), "Culte musulman": ("worship", 5), "Culte divers": ("worship", 5),
           "Mairie": ("hall", 5), "Musée": ("hall", 5), "Salle de spectacle ou conférence": ("hall", 4), "Monument": ("monument", 5)}
CHURCHES = {"Eglise", "Basilique", "Chapelle", "Cathédrale"}
MIN_ZONE = 150.0            # m2: smaller than this the zone is IGN's square round a point, not an outline
BAYS, GABLE, TOWER, BLIND, FRONT = 110, 120, 130, 100, 255   # wall codes in COLOR_0 alpha (see church.py, look.ts)
ARCADE, CIVIC = 142, 144    # a town hall's walls: round arches under tall arched windows; a window on each of two tall floors
FAN, GLAZED = 148, 150      # a railway station's: a great half-round window over an arcade of doors; tall round-headed bays of glass in iron
CURTAIN = 152               # a wall that is all glass in a light frame, from the ground to its top: a modern hall
WALLS = {"bays": BAYS, "gable": GABLE, "tower": TOWER, "front": FRONT, "blind": BLIND, "arcade": ARCADE, "civic": CIVIC, "fan": FAN, "glazed": GLAZED, "curtain": CURTAIN}
TOWER_AREA, ROUND = 220.0, 0.80     # a tower is smaller than this; a round part is at least this compact (4 pi A / P^2)
MONUMENT_R, MONUMENT_MIN = 9.0, 4.0  # points within this of a monument's point; it must stand this high to be modelled
MIN_PTS = 40
HAND = CONFIG / "landmarks"
STATUE_CLEAR = 12.0         # m: a register statue this close to a landmark model is left to that model
SAME_MONUMENT = 3.0         # m: an unnamed monument of IGN's fitted this close to a model placed by hand is the same one
HAND_WANTED = {"Mairie"}    # the rule: an area's town hall gets a hand model; a fit has its bulk and nothing of its front
STATION = "Gare"            # the nature of a railway station's model: the same rule holds for it (stations(), below)
# None: a wall or roof colour; a number: the prop colour code in COLOR_0 alpha
MATERIALS = {"stone": None, "roof": None, "bronze": 28, "metal": 40, "patina": 52, "glass": 64, "tile": 71, "wood": 80, "green": 103, "yellow": 111,
             "pale": 120, "lamp": 133, "planted": 146, "red": 160, "gilt": 200}      # lamp: glass that is lit at night
STONES = ["cream", "ochre", "white", "grey", "rose"]     # `stone:` in a hand file: the washes of look.ts (wallColour), in its order
SKIN_CREASE = 32.0          # degrees: where a skin's outline turns by more than this from one side to the next, it is a crease
UNDER = 1.5                 # m: a hand box whose foot is this far off the ground gets an underside
PLANTED = 2.0               # a flat roof is a garden when this many times more returns on it are classed vegetation than anything else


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


def stations() -> list[dict]:
    """The mainline railway stations of the area that stand above ground, from OpenStreetMap. IGN keeps stations
    in a table of their own, so none is among the zones above, and a station is built of several footprints: left
    to itself it is drawn as so many houses. One entry a name; `place` is the station's point (Lambert-93)."""
    from . import osm

    def above(t):
        try:
            return min(float(t.get("layer", 0)), float(t.get("level", 0))) >= 0
        except ValueError:
            return True
    ba = grid.build_area()
    g = osm.nodes(lambda t: t.get("railway") == "station" and t.get("train") == "yes" and t.get("name")
                  and t.get("station") != "subway" and t.get("subway") != "yes" and above(t))
    out = {}
    for r in g.itertuples():
        if r.geometry.within(ba):
            out.setdefault(r.tags["name"], {"name": r.tags["name"], "place": [round(r.geometry.x, 1), round(r.geometry.y, 1)], "osm": int(r.osm_id)})
    return list(out.values())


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
    model = _spindle(s[:, :2], s[:, 2] - g, topc)
    r0 = model["profile"][0][1]
    ring = orient(Point(*model["centre"]).buffer(max(r0, 0.6), 3), 1.0)
    return {"ground": g, "parts": [{"ring": [[float(x), float(y)] for x, y in ring.exterior.coords[:-1]], "role": "monument", "model": model, "points": int(len(s))}], "bids": []}


def _axis(xy, h, c):
    """The vertical axis of a monument: the middle of its upper part."""
    c = np.asarray(c, float)
    for _ in range(3):
        d = np.hypot(*(xy - c).T)
        near = d < 3.0
        if near.sum() < 8:
            break
        up = near & (h > 0.6 * h[near].max())
        if up.sum() < 5:
            break
        c = xy[up].mean(axis=0)
    return c


def _radii(xy, h, c, n=26):
    """Measured radius (the 90th percentile of the distance from the axis) in n bands of height."""
    d = np.hypot(*(xy - c).T)
    top = float(h[d < 4.0].max()) if (d < 4.0).any() else float(h.max())
    edges = np.linspace(0.0, top, n + 1)
    out = []
    for z0, z1 in zip(edges[:-1], edges[1:]):
        m = (h >= z0) & (h < z1) & (d < MONUMENT_R)
        if m.sum() >= 4:
            out.append(((z0 + z1) / 2, float(np.percentile(d[m], 90)), int(m.sum())))
    return top, out


def _spindle(xy, h, c):
    """A monument as radius against height round its axis: plinth, shaft and whatever tops it."""
    c = _axis(xy, h, c)
    top, rows = _radii(xy, h, c)
    if not rows:
        return {"type": "spindle", "centre": [float(c[0]), float(c[1])], "sides": 12, "turn": 0.0, "material": "stone", "profile": [[0.0, 1.0], [top, 0.0]], "top": top}
    z = np.array([0.0] + [r[0] for r in rows] + [top])
    r = np.array([rows[0][1]] + [r[1] for r in rows] + [0.0])
    k = _dp(z, r, 0.25)
    return {"type": "spindle", "centre": [float(c[0]), float(c[1])], "sides": 12, "turn": 0.0, "material": "stone",
            "profile": [[float(z[i]), float(r[i])] for i in k], "top": top}


def _planted(part: dict, veg, g: float) -> bool:
    """Is this part's roof a garden? A flat roof whose returns are mostly classed vegetation and lie on it, not
    above it as the crown of a tree would: the survey has no class for a planted roof, and the fit, which
    leaves vegetation out, sees only the edge of one."""
    model = part["model"]
    if part["role"] != "body" or model["type"] not in ("ridge", "offset", "flat"):
        return False
    z = model.get("z") or [model["top"]]
    if max(z) - min(z) > 1.0:
        return False
    poly = _poly(part["ring"])
    v = _points_in(veg, poly)[:, 2] - g
    on = int(((v > max(z) - 1.0) & (v < max(z) + 2.0)).sum())
    return on >= PLANTED * part["points"] and on >= 3.0 * poly.area


def _fit_building(lm: dict, b: gpd.GeoDataFrame, towers) -> dict | None:
    zone = lm["geometry"]
    inter = b.geometry.intersection(zone).area
    sel = b[(inter > 0.5 * b.geometry.area) | ((inter > 40) & (inter > 0.25 * b.geometry.area))]
    if not len(sel) or sel.geometry.area.sum() < 60:
        return None
    g = float(sel.ground_z.median())
    x0, y0, x1, y1 = sel.total_bounds
    q = _returns(x0 - 1, y0 - 1, x1 + 1, y1 + 1)
    veg = q[np.isin(q[:, 3], [3, 4, 5]) & (q[:, 2] > g + 2.0)]
    veg = veg[np.argsort(veg[:, 0], kind="stable")][:, :3]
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
        fitted = _fit_part(poly, xy, h, any(poly.buffer(2.0).contains(t) for t in towers), body)
        for p in fitted:
            if _planted(p, veg, g):
                p["cover"] = "planted"
        parts += fitted
    return {"ground": g, "parts": parts, "bids": [str(v) for v in sel.bid]}


def _fit_all():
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
    return out, skipped


def load() -> list[dict]:
    if OUT.exists():
        return json.loads(OUT.read_text())
    out, skipped = _fit_all()
    used, stat = _apply_hand(out)
    placed = {lm["name"] for lm in out if lm.get("hand_file")}
    skipped = [s for s in skipped if s["name"] not in placed]      # a hand file stands it where it is: it has its model
    OUT.write_text(json.dumps(out, ensure_ascii=False))
    (INTERIM / "landmarks_stats.json").write_text(json.dumps({
        "modelled": [{"name": v["name"], "nature": v["nature"], "detail": v["detail"], "kind": v["kind"],
                      "hand_file": v.get("hand_file"),
                      "parts": {k: sum(p["role"] == k for p in v["parts"]) for k in ("body", "tower", "round", "monument")},
                      "roofs": {k: sum(p["model"]["type"] == k for p in v["parts"]) for k in ("ridge", "offset", "lathe", "spindle", "flat")},
                      "top_m": round(top(v), 1)} for v in out],
        "skipped": skipped, "hand_files_used": used, "hand_model_wanted": wanted(out), "statues": stat,
        "stations": [s["name"] for s in stations()], "station_model_wanted": [s["name"] for s in stations_wanted(out)],
        "roof_gardens": [v["name"] for v in out if any(p.get("cover") == "planted" for p in v["parts"])],
        "hand_model": ["Église Saint-Ambroise"] if _hand_church() else []}, indent=1, ensure_ascii=False))
    issues.clear("landmarks")
    if stat.get("doubled"):
        issues.found("monument_listed_twice", f"{len(stat['doubled'])} unnamed monument(s) of IGN's were fitted within {SAME_MONUMENT:g} m of a model placed by hand",
                     n=len(stat["doubled"]), fixed="taken out: each is the monument its neighbour models", step="landmarks")
    for v in out:
        if v["name"] in wanted(out):
            c = shapely.union_all([Polygon(p["ring"]) for p in v["parts"] if len(p.get("ring", [])) >= 3] or [Polygon()]).centroid
            issues.found("town_hall_wants_model", f"{v['name']} stands on its fitted model", where=None if c.is_empty else (c.x, c.y),
                         todo=f"the town hall rule: a hand file in config/landmarks/ with `match: {v['name']}` (python -m pipeline.landmarks plan \"{v['name']}\" draws what to measure)", step="landmarks")
    for s in stations_wanted(out):
        issues.found("station_wants_model", f"{s['name']} is a railway station drawn as ordinary buildings", where=tuple(s["place"]),
                     todo=f"the station rule: a hand file in config/landmarks/ with `station: {s['name']}`, a `place` and a `site` (docs/PIPELINE.md, hand models)", step="landmarks")
        print(f"landmarks: {s['name']} is a railway station with no hand model: it is drawn as ordinary buildings. The rule is a hand file for it "
              f"in config/landmarks/ (`station: {s['name']}`; docs/PIPELINE.md, hand models).", flush=True)
    for s in skipped:
        issues.found("landmark_skipped", f"{s['name']} ({s['nature']}) got no model: {s['why']}", step="landmarks")
    for name in wanted(out):
        print(f"landmarks: {name} is a town hall with only a fitted model. The rule is a hand file for it in config/landmarks/ "
              f"(python -m pipeline.landmarks plan \"{name}\" draws what to measure; docs/PIPELINE.md, hand models).", flush=True)
    return out


def wanted(out: list[dict]) -> list[str]:
    """The landmarks the rule gives a hand model that have none yet."""
    return [v["name"] for v in out if v["nature"] in HAND_WANTED and not v.get("hand_file")]


def stations_wanted(out: list[dict]) -> list[dict]:
    """The railway stations of the area that no hand file models."""
    have = {v.get("station") for v in out}
    return [s for s in stations() if s["name"] not in have]


def _hand_files() -> list[dict]:
    out = []
    for f in sorted(HAND.glob("*.yaml")) if HAND.exists() else []:
        d = memo.yaml(f) or {}
        if d.get("places"):                               # the same model in several places: a pair of columns
            for k, xy in enumerate(d["places"]):
                out.append({**d, "place": xy, "name": (d.get("names") or [d.get("name", f.stem)] * (k + 1))[k], "file": f.name, "stem": f"{f.stem}_{k + 1}"})
        elif d.get("match") or d.get("place") or d.get("bridge") is not None:
            out.append({**d, "file": f.name})
    return out


def _skin_rings(q: dict, file: str = "") -> list[list[list[float]]]:
    """The sections of a `skin` as rings of points in the file's frame (a, c, z): a sculpted body, a limb, a fall
    of cloth. Each section is `{at: [a, c, z], r: [ra, rc]}`: a rounded outline round `at`, `ra` its half-width
    along a and `rc` along c (one number: a circle). It lies level, or square to the line through the sections'
    middles when the skin says `path: free` (an arm, a tail). A section may also carry
      turn: deg                       its outline turned about its middle
      power: p                        2 is an ellipse; more is squarer (4: a rounded slab), less is a lozenge
      folds: [n, depth, phase_deg]    n soft waves round it, each `depth` of the radius deep: a wreath, a flame
      pleats: [n, depth, phase_deg]   n folds with round ridges and sharp valleys: drapery, a mane. The valleys are
                                      creases, which the viewer draws as ink lines; `sides` should be a multiple of n
      bulge: [[deg, amount, width_deg], ...]   the outline pushed out (or in, amount < 0) towards `deg`, anticlockwise
                                      from the section's a: a knee under a robe, a nose, a hollow back.
      ridge: [[deg, amount, width_deg], ...]   the same with a sharp top (or, amount < 0, a sharp groove): a shin, a
                                      brow, a spine, the edge of a fold. An edge is a crease, and the viewer inks it.
    The mesher runs a smooth surface through the rings (`between` more of them from one section to the next)."""
    n, free = int(q.get("sides", 14)), q.get("path", "level") == "free"
    sec = q["sections"]
    if len(sec) < 2:
        raise ValueError(f"{file}: a skin has two sections or more")
    at = np.array([[float(v) for v in s_["at"]] for s_ in sec])
    th = 2 * np.pi * np.arange(n) / n
    rings, u_prev = [], None
    for k, s_ in enumerate(sec):
        r = s_.get("r", 0.2)
        ra, rc = (float(r[0]), float(r[1])) if isinstance(r, (list, tuple)) else (float(r), float(r))
        pw = float(s_.get("power", 2.0))
        rad = 1.0 / np.maximum((np.abs(np.cos(th)) / max(ra, 1e-4)) ** pw + (np.abs(np.sin(th)) / max(rc, 1e-4)) ** pw, 1e-12) ** (1.0 / pw)
        for deg, amount, width in s_.get("bulge", []):
            d = (th - np.radians(float(deg)) + np.pi) % (2 * np.pi) - np.pi
            rad = rad * (1.0 + float(amount) * np.exp(-(d / np.radians(float(width))) ** 2))
        for deg, amount, width in s_.get("ridge", []):     # a tent, its top on a point of the outline: an edge the ink draws
            mid = np.round(np.radians(float(deg)) / (2 * np.pi / n)) * (2 * np.pi / n)
            d = (th - mid + np.pi) % (2 * np.pi) - np.pi
            rad = rad * (1.0 + float(amount) * np.clip(1.0 - np.abs(d) / np.radians(float(width)), 0.0, 1.0))
        if s_.get("folds"):
            fn, depth, phase = (list(s_["folds"]) + [0.0])[:3]
            rad = rad * (1.0 + float(depth) * np.cos(float(fn) * th + np.radians(float(phase))))
        if s_.get("pleats"):                               # round ridges and sharp valleys; a valley falls on a point of the outline
            fn, depth, phase = (list(s_["pleats"]) + [0.0])[:3]
            ph = np.round(np.radians(float(phase)) / (2 * np.pi / n)) * (2 * np.pi / n)
            rad = rad * (1.0 + float(depth) * (2.0 * np.abs(np.sin(float(fn) * (th - ph) / 2.0)) - 1.0))
        tt = th + np.radians(float(s_.get("turn", 0.0)))
        if free:
            t = at[min(k + 1, len(at) - 1)] - at[max(k - 1, 0)]
            t = t / max(np.linalg.norm(t), 1e-9)
            ref = u_prev if u_prev is not None else (np.array([1.0, 0.0, 0.0]) if abs(t[0]) < 0.9 else np.array([0.0, 1.0, 0.0]))
            u = ref - (ref @ t) * t                        # carried from section to section, so the outline does not spin
            u = u / max(np.linalg.norm(u), 1e-9)
            v = np.cross(t, u)
            u_prev = u
        else:
            u, v = np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])
        ring = at[k] + np.outer(rad * np.cos(tt), u) + np.outer(rad * np.sin(tt), v)
        rings.append([[float(x) for x in pnt] for pnt in ring])
    return rings


def _sprig(q: dict) -> list[dict]:
    """A `sprig` as plain parts in the file's frame: a stem (`from`, `to`, `r`) and `leaves` leaves along it, each
    `leaf: [length, width]`, standing `out_deg` off the stem and turning round it leaf after leaf (or, with
    `flat: [a, c, z]`, to the left and the right by turns in the plane that faces that way: a palm, a spray laid
    on a wall). `first` is how far up the stem the leaves begin (0 to 1); the last leaf ends the stem."""
    p0, p1 = np.array(q["from"], float), np.array(q["to"], float)
    t = p1 - p0
    length = max(float(np.linalg.norm(t)), 1e-6)
    t = t / length
    r = q.get("r", 0.02)
    r0, r1 = r if isinstance(r, list) else (r, r * 0.6)
    mat, n = q.get("material", "stone"), int(q.get("leaves", 8))
    ll, lw = (float(v) for v in q.get("leaf", [0.3, 0.1]))
    out_ = np.radians(float(q.get("out_deg", 50.0)))
    first, thick = float(q.get("first", 0.3)), float(q.get("thick", 0.012))
    if q.get("flat"):
        f = np.array(q["flat"], float)
        u = np.cross(f, t)
    else:
        u = np.cross(t, [0.0, 0.0, 1.0]) if abs(t[2]) < 0.95 else np.array([1.0, 0.0, 0.0])
    u = u / max(float(np.linalg.norm(u)), 1e-9)
    v = np.cross(t, u)
    parts = [{"limb": {"from": p0.tolist(), "to": p1.tolist(), "r": [float(r0), float(r1)], "sides": int(q.get("sides", 5)), "material": mat}}]
    for k in range(n):
        f_ = first + (1.0 - first) * k / max(n - 1, 1)
        base = p0 + t * length * f_
        if k == n - 1:
            d = t
        else:
            ang = (np.pi * k) if q.get("flat") else np.radians(137.5 * k + float(q.get("turn_deg", 0.0)))
            side = u * np.cos(ang) + v * np.sin(ang)
            d = t * np.cos(out_) + side * np.sin(out_)
        size = 1.0 - float(q.get("taper", 0.25)) * f_         # the leaves smaller towards the tip
        mid, tip = base + d * ll * 0.5 * size, base + d * ll * size
        w = np.cross(f, d) if q.get("flat") else np.cross(t, d)   # the blade's width: in the spray's plane, or round the stem
        if np.linalg.norm(w) < 1e-6:
            w = u
        ref = np.array([1.0, 0.0, 0.0]) if abs(d[0]) < 0.9 else np.array([0.0, 1.0, 0.0])     # the frame `_skin_rings` gives this leaf
        lu = ref - (ref @ d) * d
        lu = lu / np.linalg.norm(lu)
        turn = float(np.degrees(np.arctan2(w @ np.cross(d, lu), w @ lu)))
        parts.append({"skin": {"path": "free", "sides": 4, "between": 1, "material": mat, "sections": [
            {"at": base.tolist(), "r": 0.01, "turn": turn}, {"at": mid.tolist(), "r": [lw * 0.5 * size, thick], "turn": turn},
            {"at": tip.tolist(), "r": 0.006, "turn": turn}]}})
    return parts


def _resolve(hand: dict, lm: dict) -> list[dict]:
    """The solids of a hand file in world coordinates. Its frame: the origin is the middle of the fitted
    landmark (a monument's axis) unless `origin: [x, y]` (Lambert-93) is given; `axis_deg` turns the frame,
    in degrees anticlockwise from east."""
    if hand.get("origin"):
        o = np.array(hand["origin"], float)
    elif lm["parts"] and lm["parts"][0]["model"].get("centre"):
        o = np.array(lm["parts"][0]["model"]["centre"], float)
    else:
        o = np.array(footprint(lm).centroid.coords[0])
    t = np.radians(float(hand.get("axis_deg", 0.0)))
    e, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
    W = lambda a, c: [float(v) for v in o + e * a + n * c]
    out = []

    def solids(parts, rot, off=(0.0, 0.0), flip=1.0):
        cr, sr = np.cos(np.radians(rot)), np.sin(np.radians(rot))
        # a point of the part: mirrored and moved as the rows and mirrors it lies in say (a mirror inside a row mirrors
        # about the row's own place, a row inside a mirror is stood on both sides), then turned about the axis
        R = lambda a, c: W((a + off[0]) * cr - (flip * c + off[1]) * sr, (a + off[0]) * sr + (flip * c + off[1]) * cr)
        for part in parts:
            (kind, q), = part.items()
            if kind == "group":
                turns = q.get("about_deg", 0.0)
                for t_ in turns if isinstance(turns, list) else [turns]:
                    solids(q["parts"], rot + float(t_), off, flip)
                continue
            if kind == "ring":                            # the parts stood n times round the axis, evenly: dentils, rosettes, the swags of a garland
                n_ = int(q["n"])
                for k in range(n_):
                    solids(q["parts"], rot + float(q.get("start_deg", 0.0)) + 360.0 * k / n_, off, flip)
                continue
            if kind == "sprig":                           # a stem with leaves along it: a branch, a palm, an ear of wheat
                solids(_sprig(q), rot, off, flip)
                continue
            if kind == "mirror":                          # the parts, and the same again on the other side of the axis (c to -c)
                solids(q["parts"], rot, off, flip)
                solids(q["parts"], rot, off, -flip)
                continue
            if kind == "row":                             # the parts stood n times, evenly from one point to another: a colonnade, a line of posts
                (a0, c0), (a1, c1), n_ = q["from"], q["to"], int(q["n"])
                for k in range(n_):
                    f = k / (n_ - 1) if n_ > 1 else 0.0
                    solids(q["parts"], rot, (off[0] + a0 + (a1 - a0) * f, off[1] + flip * (c0 + (c1 - c0) * f)), flip)
                continue
            if kind == "figure":                          # a plain stand-in figure, the same the statues step uses
                solids(statues.figure(q), rot, off, flip)
                continue
            mat = q.get("material", "stone")
            if mat not in MATERIALS:
                raise ValueError(f"{hand['file']}: unknown material {mat!r}; one of {sorted(MATERIALS)}")
            if kind == "spindle":
                a, c = q.get("at", [0, 0])
                prof = [[float(z), float(r)] for z, r in q["profile"]]
                out.append({"type": "spindle", "centre": R(a, c), "sides": int(q.get("sides", 12)), "turn": float(q.get("turn_deg", 0.0)) + float(hand.get("axis_deg", 0.0)) + rot,
                            "material": mat, "profile": prof, "top": max(z for z, _ in prof)})
                if flip < 0:
                    out[-1]["turn"] = -float(q.get("turn_deg", 0.0)) + float(hand.get("axis_deg", 0.0)) + rot
            elif kind == "box":
                if "rect" in q:
                    a0, c0, a1, c1 = q["rect"]
                    ring = [(a0, c0), (a1, c0), (a1, c1), (a0, c1)]
                else:
                    ring = q["ring"]
                z0, z1 = q["z"]
                b = {"type": "box", "ring": [R(a, c) for a, c in ring], "z": [float(z0), float(z1)], "roof": q.get("roof", "flat"), "top": float(q.get("top", z1)),
                     "material": mat, "walls": q.get("walls", "blind")}
                if b["walls"] not in WALLS or q.get("roof_material", mat) not in MATERIALS:
                    raise ValueError(f"{hand['file']}: unknown walls {b['walls']!r} (one of {sorted(WALLS)}) or roof_material {q.get('roof_material')!r}")
                if "roof_material" in q:
                    b["roof_material"] = q["roof_material"]
                if b["roof"] == "taper":                  # up to a smaller outline: a mansard, a hipped roof
                    if "cap_rect" in q:
                        a0, c0, a1, c1 = q["cap_rect"]
                        cap = [(a0, c0), (a1, c0), (a1, c1), (a0, c1)]
                    else:
                        cap = q["cap"]
                    if len(cap) != len(ring):
                        raise ValueError(f"{hand['file']}: a taper roof's cap has as many corners as its box, in the same order")
                    b["cap"] = [R(a, c) for a, c in cap]
                elif b["roof"] == "hip":                  # the same slope in from every side, step after step
                    b["steps"] = [[float(d), float(z)] for d, z in q["steps"]]
                    b["top"] = max(z for _, z in b["steps"])
                out.append(b)
            elif kind == "limb":
                (a0, c0, z0), (a1, c1, z1) = q["from"], q["to"]
                r = q.get("r", 0.2)
                r0, r1 = (r if isinstance(r, list) else [r, r])
                out.append({"type": "limb", "p0": [*R(a0, c0), float(z0)], "p1": [*R(a1, c1), float(z1)], "r": [float(r0), float(r1)], "sides": int(q.get("sides", 6)),
                            "material": mat, "top": float(max(z0 + r0, z1 + r1))})
            elif kind == "skin":
                rings = _skin_rings(q, hand["file"])
                out.append({"type": "skin", "rings": [[[*R(a, c), float(z)] for a, c, z in ring] for ring in rings], "between": int(q.get("between", 2)),
                            "caps": bool(q.get("caps", True)), "material": mat, "top": float(max(z for ring in rings for _, _, z in ring))})
            elif kind in ("ribbon", "stairs", "railing", "truss"):
                # these three run along the frame's a axis, or across it (`across: true`: heights against c, `a` gives the width)
                P = (lambda s_, t_: R(t_, s_)) if q.get("across") else R
                wide = q.get("a" if q.get("across") else "c")
                if kind == "ribbon":                      # a strip that follows a line of heights: a deck, an arch, a handrail
                    a, z = _along(q["along"], q.get("curve", False), float(q.get("every", 0.8)))
                    c0, c1 = wide
                    d0, d1 = q.get("dz", [-0.2, 0.0])
                    out.append({"type": "ribbon", "left": [[*P(ai, c1), float(zi)] for ai, zi in zip(a, z)], "right": [[*P(ai, c0), float(zi)] for ai, zi in zip(a, z)],
                                "dz": [float(d0), float(d1)], "material": mat, "top": float(max(z) + d1),
                                **({"up_to": float(q["up_to"]), "top": float(q["up_to"])} if q.get("up_to") is not None else {})})
                elif kind == "stairs":                    # a flight of treads between two heights; `down_to` makes it a solid block
                    (a0, z0), (a1, z1) = q["from"], q["to"]
                    c0, c1 = wide
                    n = max(1, int(round(abs(z1 - z0) / float(q.get("rise", 0.17)))))
                    da, dz = (a1 - a0) / n, (z1 - z0) / n
                    for i in range(n):
                        top_ = z0 + dz * (i + 1) if dz > 0 else z0 + dz * i
                        ring = [(a0 + da * i, c0), (a0 + da * (i + 1), c0), (a0 + da * (i + 1), c1), (a0 + da * i, c1)]
                        foot = float(q["down_to"]) if q.get("down_to") is not None else float(top_ - max(abs(dz), float(q.get("thick", 0.0))))
                        out.append({"type": "box", "ring": [P(a_, c_) for a_, c_ in ring], "z": [foot, float(top_)], "roof": "flat", "top": float(top_),
                                    "material": mat, "walls": "blind"})
                else:                                     # a railing on a line of heights: a top rail, a foot rail, posts, and crossed bars between them
                    # a truss is the same figure at the size of a girder: chords, posts and crossed bars one walks beside
                    big = kind == "truss"
                    h_, every = float(q.get("height", 6.0 if big else 1.0)), float(q.get("every", q.get("height", 6.0) if big else 1.5))
                    rail, post, bar = (float(q.get(k_, d_)) for k_, d_ in (("chord", 0.5 if big else 0.07), ("post", 0.18 if big else 0.035), ("bar", 0.14 if big else 0.016)))
                    a, z = _along(q["along"], q.get("curve", False), every, always=True)
                    c_ = float(wide if not isinstance(wide, list) else wide[0])
                    for d0, d1 in ((h_ - rail, h_), ((0.0, rail) if big else (0.08, 0.13))):
                        out.append({"type": "ribbon", "left": [[*P(ai, c_ + rail / 2), float(zi)] for ai, zi in zip(a, z)], "right": [[*P(ai, c_ - rail / 2), float(zi)] for ai, zi in zip(a, z)],
                                    "dz": [d0, d1], "material": mat, "top": float(max(z) + h_)})
                    low = rail if big else 0.13
                    fill = q.get("fill", "cross")             # cross: posts and crossed bars; zigzag: one bar a panel, up then down, posts at the ends only
                    for i, (ai, zi) in enumerate(zip(a, z)):
                        if fill != "zigzag" or i in (0, len(a) - 1):
                            out.append({"type": "limb", "p0": [*P(ai, c_), float(zi)], "p1": [*P(ai, c_), float(zi + h_)], "r": [post, post], "sides": 4, "material": mat, "top": float(zi + h_)})
                        if i and fill in ("cross", "zigzag"):
                            for za, zb in ((low, h_ - rail), (h_ - rail, low)) if fill == "cross" else (((low, h_ - rail),) if i % 2 else ((h_ - rail, low),)):
                                out.append({"type": "limb", "p0": [*P(a[i - 1], c_), float(z[i - 1] + za)], "p1": [*P(ai, c_), float(zi + zb)], "r": [bar, bar], "sides": 4 if big else 3,
                                            "material": mat, "top": float(max(z[i - 1], zi) + h_)})
            else:
                raise ValueError(f"{hand['file']}: unknown solid {kind!r}; spindle, box, limb, skin, sprig, ribbon, stairs, railing, truss, figure, group, ring, mirror or row")

    solids(hand.get("parts", []), 0.0)
    return out


def _along(knots, curve: bool, every: float, always: bool = False):
    """A line of heights [[a, z], ...] as samples: the knots themselves, or a smooth curve through them. `always`
    samples a straight line too, evenly between its knots (a railing's posts)."""
    k = np.asarray(knots, float)
    if k[0, 0] > k[-1, 0]:
        k = k[::-1]
    smooth = curve and len(k) >= 3
    if not smooth and not always:
        return k[:, 0], k[:, 1]
    if smooth:
        a = np.unique(np.concatenate([k[:, 0], np.arange(k[0, 0], k[-1, 0], every)]))
        from scipy.interpolate import PchipInterpolator
        return a, PchipInterpolator(k[:, 0], k[:, 1])(a)
    a = np.unique(np.concatenate([np.linspace(k[i, 0], k[i + 1, 0], max(2, int(np.ceil((k[i + 1, 0] - k[i, 0]) / every)) + 1)) for i in range(len(k) - 1)]))
    return a, np.interp(a, k[:, 0], k[:, 1])


WALK_OPEN = 0.45      # a walked surface's edge is open where it comes this close to the height of the ground beside it


def _walk(hand: dict, o: np.ndarray, e: np.ndarray, ground: float) -> dict | None:
    """The surfaces a bridge is walked on, from the `walk` of its hand file: a list of rectangles in the bridge's
    frame, each with a line of heights along the bridge (`along: [[a, z], ...]`, `c: [c0, c1]` wide) or across it
    (`across: [[c, z], ...]`, `a: [a0, a1]` wide): a deck, a flight of steps, a landing, steps down its side.
    Where the edge of them all stands off the ground there is a wall line (the railing); where it meets the ground
    it is open, and that is how the walker gets on."""
    w = hand.get("walk")
    if not w:
        return None
    n_ = np.array([-e[1], e[0]])
    pieces = []
    for q in w if isinstance(w, list) else [w]:
        across = "across" in q
        s_, z = _along(q["across"] if across else q["along"], q.get("curve", False), 0.5)
        t0, t1 = q["a"] if across else q["c"]
        u, v = (n_, e) if across else (e, n_)
        P = lambda a_, b_: [float(x) for x in o + u * a_ + v * b_]
        pieces.append({"ring": [P(s_[0], t0), P(s_[-1], t0), P(s_[-1], t1), P(s_[0], t1)], "o": [float(o[0]), float(o[1])], "u": [float(u[0]), float(u[1])],
                       "profile": [[round(float(a_), 2), round(float(z_), 3)] for a_, z_ in zip(s_, z)]})
        if q.get("solid"):                                # filled down to the ground: a ramp on its own bank, not a span
            pieces[-1]["solid"] = True
    shapes = [Polygon(p["ring"]) for p in pieces]
    whole = shapely.union_all([g.buffer(0.02, join_style="mitre") for g in shapes]).buffer(-0.02, join_style="mitre").simplify(0.01)

    def height(x, y):
        for p, g in zip(pieces, shapes):
            if g.buffer(0.15).contains(Point(x, y)):
                pr = np.array(p["profile"])
                return float(np.interp((x - p["o"][0]) * p["u"][0] + (y - p["o"][1]) * p["u"][1], pr[:, 0], pr[:, 1]))
        return None

    dtm, walls = lidar.dtm(), []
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
                shut = []
                for i in range(k):
                    m = p0 + d * (i + 0.5) / k
                    zs = height(*(m - nrm * 0.05))
                    zg = float(lidar.sample_dtm(dtm, [m[0] + nrm[0] * 0.6], [m[1] + nrm[1] * 0.6])[0]) - ground
                    shut.append(zs is None or not abs(zs - zg) < WALK_OPEN)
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
    out = {"pieces": pieces, "walls": walls, "ring": [[float(x), float(y)] for x, y in max(getattr(whole, "geoms", [whole]), key=lambda g: g.area).exterior.coords[:-1]]}
    solid = [g for p, g in zip(pieces, shapes) if p.get("solid")]
    if solid:
        # a piece filled down to the ground (`solid: true`) is a wall on every level: its sides are walls to who walks
        # by on a lower quay too, who would otherwise step up onto it or walk under it; and where it meets a piece
        # that spans (the deck of a footbridge landing on its ramp) the end of the fill is a wall to who passes under
        S = shapely.union_all([g.buffer(0.02, join_style="mitre") for g in solid]).buffer(-0.02, join_style="mitre")
        out["walls_both"] = [k for k, w_ in enumerate(walls) if S.buffer(0.3).contains(LineString(w_).centroid)]
        inner = S.boundary.difference(whole.boundary.buffer(0.05))
        out["walls_under"] = [[[float(v) for v in a_], [float(v) for v in b_]] for ln in getattr(inner, "geoms", [inner]) if ln.geom_type == "LineString"
                              for a_, b_ in zip(ln.coords[:-1], ln.coords[1:])]
    return out


def _place_bridge(hand: dict, out: list[dict]) -> bool:
    """Stand a bridge's hand model on its bridge (bridges.py). The file's frame: `a` runs along the bridge from
    its western end (`from: east` turns it round), `c` across it to the left, heights above the bank at a = 0
    (or above `ground`, an altitude). `walk` in the file is what the walker crosses on (_walk)."""
    from . import bridges
    found = bridges.load()
    b = next((x for x in found if str(hand["bridge"]) == str(x["id"])), None) or next((x for x in found if str(hand["bridge"]) == x["name"]), None)
    if b is None:
        return False
    o, e, length = bridges.frame(b, hand.get("from", "west"))
    g = float(hand["ground"]) if hand.get("ground") is not None else float(lidar.sample_dtm(lidar.dtm(), [o[0] - e[0]], [o[1] - e[1]])[0])
    deg = float(np.degrees(np.arctan2(e[1], e[0])))
    lm = {"id": f"bridge:{b['id']}", "name": b["name"], "nature": "Pont", "detail": b.get("structure", ""), "kind": "bridge", "ground": g, "parts": [], "bids": [],
          "at": [float(o[0] + e[0] * length / 2), float(o[1] + e[1] * length / 2)], "length": float(length)}
    lm["hand"] = _resolve({**hand, "origin": [float(o[0]), float(o[1])], "axis_deg": deg}, lm)
    lm["hand_file"] = hand["file"]
    if hand.get("stone"):
        lm["stone"] = hand["stone"]
    if hand.get("lit") is not None:
        lm["lit"] = bool(hand["lit"])
    w = _walk(hand, o, e, g)
    if w:
        lm["walk"] = w
    out.append(lm)
    return True


def _site_bids(hand: dict, x: float, y: float) -> list[str]:
    """The footprints a hand file's `site` takes. A landmark made of several buildings (a station: its front, its
    halls, its platform roofs; a town hall with the strips IGN draws along its walls): `site` is its ground in the
    file's frame, one ring or several, and every footprint that lies mostly on it gives way to the model."""
    if not hand.get("site"):
        return []
    t = np.radians(float(hand.get("axis_deg", 0.0)))
    e, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
    rings = hand["site"] if isinstance(hand["site"][0][0], (list, tuple)) else [hand["site"]]
    site = shapely.union_all([Polygon([np.array([x, y]) + e * a + n * c for a, c in ring]).buffer(0) for ring in rings])
    built = gpd.GeoDataFrame(__import__("pandas").concat([heights.load()[infill.COLS], infill.load()], ignore_index=True), geometry="geometry", crs=2154)
    near = built[built.intersects(site)]
    return [str(v) for v in near[near.geometry.buffer(0).intersection(site).area > 0.5 * near.geometry.area].bid]


def _place(hand: dict, out: list[dict], id_: str, nature: str = "Monument") -> bool:
    """Stand a set of solids where it says: on the ground measured round the spot. False when the spot is
    outside the area."""
    x, y = (float(v) for v in hand["place"])
    if not grid.build_area().contains(Point(x, y)):
        return False
    ring = Point(x, y).buffer(float(hand.get("ground_ring", 12.0)), 8).exterior.coords[:-1]
    g = float(np.median(lidar.sample_dtm(lidar.dtm(), np.array([p[0] for p in ring]), np.array([p[1] for p in ring]))))
    bids, clear = [], float(hand.get("clear", 2.0))
    if clear > 0:
        # IGN may draw a monument's pedestal as a building: whatever stands on the axis gives way to the model
        built = gpd.GeoDataFrame(__import__("pandas").concat([heights.load()[infill.COLS], infill.load()], ignore_index=True), geometry="geometry", crs=2154)
        bids = [str(v) for v in built[built.intersects(Point(x, y).buffer(clear))].bid]
    bids += [v for v in _site_bids(hand, x, y) if v not in bids]
    if hand.get("ground") is not None:                    # the altitude the file's heights are measured from
        g = float(hand["ground"])
    lm = {"id": id_, "name": hand.get("name", hand["file"]), "nature": nature, "detail": "", "kind": "monument", "ground": g, "parts": [], "bids": bids}
    if hand.get("station"):
        lm["station"] = hand["station"]
    lm["hand"] = _resolve({**hand, "origin": [x, y]}, lm)
    lm["hand_file"] = hand["file"]
    if hand.get("stone"):
        lm["stone"] = hand["stone"]
    if hand.get("lit") is not None:                       # floodlit after dark, or not: lit()
        lm["lit"] = bool(hand["lit"])
    if hand.get("galleries"):
        lm["galleries"] = _galleries(hand, x, y)
    out.append(lm)
    return True


def _galleries(hand: dict, x: float, y: float) -> list[dict]:
    """The arcades of a hand model the public walks under (`galleries` in its file): each the line of its arches,
    in the file's frame, with the gallery on the left of the line as it is given, and its depth to the wall at the
    back. The export stands the tables of a café or a restaurant under them (streetlife.place): the City's register
    of terraces stops at the arches, the ground behind them being the houses' own."""
    t = np.radians(float(hand.get("axis_deg", 0.0)))
    e, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
    return [{"line": [[float(v) for v in np.array([x, y]) + e * a + n * c] for a, c in g["line"]], "depth": float(g.get("depth", 4.0)), "arches": int(g.get("arches", 0)),
             # the shop fronts on the wall at its back (export.add_arcade): `house`, how many arches one house takes (each house
             # is a front of its own, with its door); `clear`, how high the wall stands under the vault
             "house": int(g.get("house", 0)), "clear": float(g.get("clear", 4.2)), "fronts": bool(g.get("fronts", True))}
            for g in hand["galleries"]]


def galleries() -> list[dict]:
    return [{**g, "ground": lm["ground"], "of": lm["id"]} for lm in load() for g in lm.get("galleries", [])]


def _apply_hand(out: list[dict]) -> tuple[list[str], dict]:
    used = []
    for hand in _hand_files():
        if hand.get("bridge") is not None:                # a bridge's model stands on its bridge, where the area has it
            if _place_bridge(hand, out):
                used.append(hand["file"])
            continue
        if hand.get("place"):
            # a landmark IGN does not list: it stands where the file says
            if _place(hand, out, "hand:" + hand.get("stem", hand["file"].rsplit(".", 1)[0]), STATION if hand.get("station") else "Monument") and hand["file"] not in used:
                used.append(hand["file"])
            continue
        for lm in out:
            if lm["name"] == hand["match"] or lm["id"] == hand["match"]:
                lm["hand"] = _resolve(hand, lm)
                lm["hand_file"] = hand["file"]
                if hand.get("stone"):
                    lm["stone"] = hand["stone"]
                if hand.get("lit") is not None:
                    lm["lit"] = bool(hand["lit"])
                if hand.get("name"):                      # IGN leaves some monuments unnamed
                    lm["name"] = hand["name"]
                if hand.get("ground") is not None:        # the altitude the file's heights are measured from
                    lm["ground"] = float(hand["ground"])
                if hand.get("replace", True):
                    lm["fitted"], lm["parts"] = lm["parts"], []
                if hand.get("site") and hand.get("origin"):       # what else of IGN's stands on its ground
                    lm["bids"] = list(lm["bids"]) + [v for v in _site_bids(hand, *(float(v) for v in hand["origin"])) if v not in lm["bids"]]
                used.append(hand["file"])
    # IGN lists some monuments twice over, or beside themselves: an unnamed one fitted within a few metres of a
    # model placed by hand is that model's monument, read off whatever stood next to it, and gives way
    placed_by_hand = [footprint(lm).buffer(SAME_MONUMENT) for lm in out if lm["id"].startswith("hand:")]
    doubled = [lm for lm in out if not lm.get("hand") and lm["kind"] == "monument" and not lm["name"] and lm["parts"]
               and any(fp.intersects(footprint(lm)) for fp in placed_by_hand)]
    for lm in doubled:
        out.remove(lm)
    # statues and Wallace fountains from the registers (statues.py), except where a landmark already stands:
    # its model has its own figures
    taken = [(footprint(lm).buffer(STATUE_CLEAR), lm["name"]) for lm in out if lm["kind"] == "monument"]
    placed, left = 0, []
    for st in statues.load() if area.get("statues", True) else []:
        near = next((name for fp, name in taken if fp.contains(Point(*st["place"]))), None)
        if near is not None:
            left.append({"name": st["name"], "why": f"part of, or next to, the landmark model {near or 'of a monument'}"})
        elif _place({**st, "file": st["source"]}, out, st["id"], st["nature"]):
            placed += 1
    return used, {"placed": placed, "left_to_a_landmark": left, "doubled": [lm["id"] for lm in doubled]}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()).strip("_")


def plan(name: str, axis_deg: float | None = None, reach: float | None = None) -> str:
    """Draw the LiDAR returns over a landmark as a picture of heights in a frame of its own, with a metre
    grid, to read the sizes of a hand file off: wings, eaves, ridges, chimneys. Prints the origin, the
    axis and the ground level to copy into the file. Heights are the highest return in each 0.25 m cell
    (0.5 m for a picture more than 180 m across), above the ground round the landmark; a is up the picture,
    c to the left. `name` is a landmark of IGN's, a railway station of OpenStreetMap's (stations()) or a
    point `x,y` in Lambert-93; for the last two the picture reaches `reach` metres from the point (120)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    lm = next((v for v in selection() if v["name"] == name), None)
    at = re.fullmatch(r"\s*([\d.]+)\s*,\s*([\d.]+)\s*", name)
    st = next((v for v in stations() if v["name"] == name), None)
    if lm is None and not at and st is None:
        raise SystemExit(f"no landmark or station named {name!r} in area {area.NAME}")
    if lm is None:
        x, y = (float(at[1]), float(at[2])) if at else st["place"]
        r = float(reach or 120.0) / np.sqrt(2)
        poly = shapely.box(x - r, y - r, x + r, y + r)
        axis_deg = 0.0 if axis_deg is None else axis_deg
        poly = __import__("shapely.affinity").affinity.rotate(poly, axis_deg, origin=(x, y))
    else:
        poly = lm["geometry"]
    if axis_deg is None:                                  # across the longer side of the outline's tightest rectangle
        r = np.array(poly.minimum_rotated_rectangle.exterior.coords)
        d = max((r[1] - r[0], r[2] - r[1]), key=lambda v: float(np.hypot(*v)))
        axis_deg = float(np.degrees(np.arctan2(d[1], d[0]))) - 90.0
    o = np.array(poly.centroid.coords[0])
    t = np.radians(axis_deg)
    e, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
    half = float(np.hypot(*(np.array(poly.bounds[2:]) - poly.bounds[:2]))) / 2 + 8.0
    q = _returns(o[0] - half, o[1] - half, o[0] + half, o[1] + half)
    g = float(np.median(q[q[:, 3] == 2][:, 2]))
    q = q[~np.isin(q[:, 3], [3, 4, 5, 9, 65, 66])]
    d = q[:, :2] - o
    a, c, z = d @ e, d @ n, q[:, 2] - g
    res = 0.25 if half < 90 else 0.5
    size = int(2 * half / res)
    H = np.full((size, size), np.nan)
    keep = (np.abs(a) < half) & (np.abs(c) < half)
    i, j = ((a[keep] + half) / res).astype(int).clip(0, size - 1), ((half - c[keep]) / res).astype(int).clip(0, size - 1)
    order = np.argsort(z[keep])                           # the highest return of a cell is written last
    H[i[order], j[order]] = z[keep][order]
    fig, ax = plt.subplots(figsize=(13, 12))
    im = ax.imshow(H, origin="lower", extent=[half, -half, -half, half], cmap="turbo", vmin=0, vmax=float(np.nanpercentile(H, 99.5)), interpolation="nearest")
    step = 2 if half < 45 else 5 if half < 110 else 10
    ax.set_xticks(np.arange(-np.floor(half / step) * step, half, step)); ax.set_yticks(np.arange(-np.floor(half / step) * step, half, step))
    ax.grid(alpha=0.35); ax.tick_params(labelsize=7); ax.set_xlabel("c (m)"); ax.set_ylabel("a (m)")
    ax.set_title(f"{name}: origin [{o[0]:.2f}, {o[1]:.2f}], axis_deg {axis_deg:.1f}, ground {g:.2f} m, top {float(np.nanmax(H)):.1f} m above it")
    plt.colorbar(im, shrink=0.7, label="m above the ground")
    f = INTERIM / f"plan_{_slug(name)}.png"
    fig.savefig(f, dpi=90); plt.close(fig)
    print(f"{name}: origin: [{o[0]:.2f}, {o[1]:.2f}]   axis_deg: {axis_deg:.1f}   ground: {g:.2f}   top {float(np.nanmax(H)):.1f} m above it")
    return str(f)


def draft(name: str) -> str:
    """Write the fitted model of one landmark as a hand file to edit. Only spindles carry over as solids;
    the body of a building is kept as fitted (`replace: false`) and solids are added to it."""
    import yaml
    lm = next((v for v in _fit_all()[0] if v["name"] == name), None)
    if lm is None:
        raise SystemExit(f"no landmark named {name!r} in area {area.NAME}; see landmarks_stats.json")
    parts = [{"spindle": {"at": [0, 0], "sides": p["model"]["sides"], "material": "stone", "profile": [[round(z, 1), round(r, 2)] for z, r in p["model"]["profile"]]}}
             for p in lm["parts"] if p["model"]["type"] == "spindle"]
    doc = {"match": name, "note": f"Drafted from the fit of area {area.NAME}. Heights in metres above the ground, radii in metres.",
           "replace": lm["kind"] == "monument", "axis_deg": 0, "parts": parts}
    HAND.mkdir(parents=True, exist_ok=True)
    f = HAND / (_slug(name) + ".yaml")
    if f.exists():
        raise SystemExit(f"{f} exists; delete it first to draft again")
    f.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, default_flow_style=None, width=120))
    return str(f)


def profile(name: str) -> None:
    """Print the measured radius of a monument at each height, to write a hand file from."""
    at = re.fullmatch(r"\s*([\d.]+)\s*,\s*([\d.]+)\s*", name)
    lm = next((v for v in selection() if v["name"] == name), None)
    if lm is None and not at:
        raise SystemExit(f"no landmark named {name!r} in area {area.NAME}")
    p = Point(float(at[1]), float(at[2])) if at else lm["geometry"].centroid
    q = _monument_points(p)
    g = float(np.median(q[q[:, 3] == 2][:, 2]))
    q = q[~np.isin(q[:, 3], [2, 3, 4, 5, 9, 65, 66]) & (q[:, 2] > g + 0.3)]
    c = _axis(q[:, :2], q[:, 2] - g, [p.x, p.y])
    top_, rows = _radii(q[:, :2], q[:, 2] - g, c, 40)
    print(f"{name}: axis {c[0]:.2f}, {c[1]:.2f}; ground {g:.2f} m; top {top_:.1f} m above it")
    for z, r, n in rows:
        print(f"  {z:5.1f} m   radius {r:5.2f} m   ({n} returns)")


def _top(model) -> float:
    return float(model["top"]) if "top" in model else float(max(model["z"]) if model["type"] == "ridge" else 0.0)


def _poly(ring) -> Polygon:
    return Polygon(ring["outer"], ring["holes"]) if isinstance(ring, dict) else Polygon(ring)


def top(lm: dict) -> float:
    return max([_top(p["model"]) for p in lm["parts"]] + [float(h["top"]) for h in lm.get("hand", [])] + [0.0])


def _solid_outline(h: dict) -> Polygon:
    if h["type"] == "box":
        return Polygon(h["ring"])
    if h["type"] != "spindle":
        return Polygon()
    low = [r for z, r in h["profile"] if z <= 0.6]
    return Point(*h["centre"]).buffer(max(low), max(h["sides"] // 4, 2)) if low and max(low) > 0 else Polygon()


def footprint(lm: dict) -> Polygon:
    """The ground the landmark stands on: its fitted parts and the hand solids that reach the ground."""
    polys = [_poly(p["ring"]).buffer(0) for p in lm["parts"]]
    # a hand ring may touch or cross itself (a wall drawn on the skew of its neighbour): made valid before the union
    polys += [g for g in (_solid_outline(h).buffer(0) for h in lm.get("hand", []) if h["type"] in ("box", "spindle") and (h["z"][0] if h["type"] == "box" else h["profile"][0][0]) <= 0.6) if not g.is_empty]
    return shapely.union_all(polys).buffer(0.05).buffer(-0.05)


def lit(lm: dict) -> bool:
    """Whether the landmark is floodlit after dark. A hand file says so itself (`lit: true` or `false`); else by
    rule: the churches, the town halls, the railway stations, the opera, and the monuments that are not a statue
    on a pedestal or a fountain (a column, a city gate, a great group like the Monument à la République). The
    City lights some 300 such sites; which ones exactly is not in any register this pipeline reads."""
    if lm.get("lit") is not None:
        return bool(lm["lit"])
    if lm["kind"] == "bridge" or lm["id"].startswith(("statue:", "wallace:")) or not lm.get("name"):
        return False
    return lm["kind"] in ("church", "monument") or lm.get("nature") in ("Mairie", STATION) or lm["name"].startswith(("Opéra", "Hôtel de Ville"))


def lit_rings(lm: dict) -> list:
    """The ground a floodlit landmark's light is on: the outer rings of its footprint; of a bridge, its deck
    (what stands in the water under it is lit with it, and the water beside it takes the glow)."""
    if lm["kind"] == "bridge":
        from . import bridges
        b = next((x for x in bridges.load() if lm["id"] == f"bridge:{x['id']}"), None)
        return [[list(p) for p in lm["walk"]["ring"]]] if lm.get("walk") else [[list(p) for p in b["ring"]]] if b else []
    g = footprint(lm)
    return [list(p.exterior.simplify(0.3).coords) for p in (g.geoms if hasattr(g, "geoms") else [g]) if not p.is_empty and p.area > 1.0]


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


def anchor(h: dict) -> list[float]:
    """Where a hand solid stands, as one point: the export sorts the solids of a wide model into its cells by it."""
    if h["type"] == "spindle":
        return [float(v) for v in h["centre"]]
    if h["type"] == "skin":
        return [float(v) for v in np.mean(np.asarray(h["rings"], float).reshape(-1, 3)[:, :2], axis=0)]
    pts = h["ring"] if h["type"] == "box" else [h["p0"][:2], h["p1"][:2]] if h["type"] == "limb" else [p[:2] for p in h["left"] + h["right"]]
    return [float(v) for v in np.mean(np.asarray(pts, float), axis=0)]


def add(m, lm: dict, ground: float, base: float, cls_wall: int, cls_roof: int, triangulate, runs, hsh, cls_prop: int = 6, only=None):
    """Mesh one landmark. `ground` is its ground level in the mesh's z, `base` how far down its walls go.
    `only`: the numbers of the hand solids to mesh (a model spread over several cells), and nothing else of it."""
    church_like = lm["kind"] == "church"
    if lm.get("stone") in STONES:                         # the hand file names its stone: the viewer picks the wall's wash by this byte
        hsh = (hsh[0] - hsh[0] % 5 + STONES.index(lm["stone"]) if hsh[0] < 250 else STONES.index(lm["stone"]), *hsh[1:])
    stone = lambda code: (cls_wall, hsh[0], hsh[1], code)
    slate = (cls_roof, hsh[0], hsh[1], 255)
    whole = footprint(lm).boundary if lm["parts"] else shapely.LineString()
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

    def away(t, point, col):
        """A triangle, turned to face away from a point inside the solid."""
        t = np.asarray(t, float)
        if np.cross(t[1] - t[0], t[2] - t[0]) @ (t.mean(axis=0) - point) < 0:
            t = t[::-1]
        tri3(t, col)

    def stepped(poly, dk, zk, col):
        """A roof that rises with the distance in from the outline: zk[k] at dk[k] metres in, flat beyond the last."""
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
                    tri3(p3[t], col, flip_up=True)
            if nxt.is_empty:
                break
            prev = nxt

    def paint(mat, roofish=False):
        code = MATERIALS.get(mat)
        return (cls_prop, hsh[0], hsh[1], code) if code is not None else (slate if mat == "roof" else stone(BLIND))   # a stone ledge is still stone

    def spindle(h):
        c, n = np.array(h["centre"]), int(h["sides"])
        ang = np.radians(h.get("turn", 0.0)) + np.pi / n + 2 * np.pi * np.arange(n) / n
        unit = np.column_stack([np.cos(ang), np.sin(ang)]) / np.cos(np.pi / n)     # the sides, not the corners, are at the radius
        prof, mat = h["profile"], h.get("material", "stone")
        for (z0, r0), (z1, r1) in zip(prof[:-1], prof[1:]):
            a, b = c + unit * r0, c + unit * r1
            col = paint(mat, roofish=abs(z1 - z0) < 0.25 * abs(r1 - r0))      # a ledge is a top, not a side
            for i in range(n):
                j = (i + 1) % n
                q = [(*a[i], ground + z0), (*a[j], ground + z0), (*b[j], ground + z1), (*b[i], ground + z1)]
                if r0 > 1e-4:
                    tri3(q[:3], col)
                if r1 > 1e-4:
                    tri3([q[0], q[2], q[3]], col)
        if prof[-1][1] > 1e-4:
            ring = c + unit * prof[-1][1]
            for i in range(1, n - 1):
                tri3([(*ring[0], ground + prof[-1][0]), (*ring[i], ground + prof[-1][0]), (*ring[i + 1], ground + prof[-1][0])], paint(mat, roofish=True))

    def box(h):
        poly = orient(Polygon(h["ring"]).buffer(0), 1.0)
        since = len(m.pos)
        v = np.asarray(poly.exterior.coords)[:-1]
        z0, z1 = h["z"]
        mat = h.get("material", "stone")
        col, lid = paint(mat), paint(h.get("roof_material", mat), roofish=True)
        code = WALLS[h.get("walls", "blind")]
        if z1 - z0 < 1e-6:
            pass                                          # a roof on its own: no walls under it
        elif MATERIALS.get(mat) is None:
            walls(v, np.full(len(v), z1), lambda i, a, b, L, U, H: (code, z1 - max(z0, 0.0)), None if z0 <= 0.01 else z0)
        else:
            for i in range(len(v)):
                a, b = v[i], v[(i + 1) % len(v)]
                tri3([(*a, ground + z0), (*b, ground + z0), (*b, ground + z1)], col)
                tri3([(*a, ground + z0), (*b, ground + z1), (*a, ground + z1)], col)
        if z1 - z0 >= 1e-6 and z0 >= UNDER:               # a box that hangs in the air has an underside: a balcony, a canopy, an eave
            verts, tri = triangulate(poly)
            if len(tri):
                m.add(np.column_stack([verts, np.full(len(verts), ground + z0)]), (0, 0, -1), col, np.zeros((len(verts), 2)), (0, 0), np.asarray(tri).reshape(-1, 3)[:, ::-1].ravel())
        apex = float(h.get("top", z1))
        if h.get("roof") == "pyramid" and apex > z1:
            c = poly.centroid.coords[0]
            for i in range(len(v)):
                tri3([(*v[i], ground + z1), (*v[(i + 1) % len(v)], ground + z1), (*c, ground + apex)], lid)
        elif h.get("roof") == "gable" and apex > z1 and len(v) == 4:
            k = 0 if np.hypot(*(v[1] - v[0])) >= np.hypot(*(v[2] - v[1])) else 1      # the ridge runs along the long sides
            q = [v[(k + i) % 4] for i in range(4)]
            r0, r1 = (q[0] + q[3]) / 2, (q[1] + q[2]) / 2
            P = lambda xy, z: (*xy, ground + z)
            tri3([P(q[0], z1), P(q[1], z1), P(r1, apex)], lid); tri3([P(q[0], z1), P(r1, apex), P(r0, apex)], lid)
            tri3([P(q[2], z1), P(q[3], z1), P(r0, apex)], lid); tri3([P(q[2], z1), P(r0, apex), P(r1, apex)], lid)
            tri3([P(q[1], z1), P(q[2], z1), P(r1, apex)], col); tri3([P(q[3], z1), P(q[0], z1), P(r0, apex)], col)
        elif h.get("roof") == "taper" and h.get("cap"):
            r, cap = np.asarray(h["ring"], float), np.asarray(h["cap"], float)
            mid = np.array([*poly.centroid.coords[0], ground + (z1 + apex) / 2])
            for i in range(len(r)):
                j = (i + 1) % len(r)
                q = [(*r[i], ground + z1), (*r[j], ground + z1), (*cap[j], ground + apex), (*cap[i], ground + apex)]
                away(q[:3], mid, lid); away([q[0], q[2], q[3]], mid, lid)
            top_ = Polygon(cap).buffer(0)
            if top_.geom_type == "Polygon" and top_.area > 0.01:      # a cap drawn as a line is a ridge
                verts, tri = triangulate(orient(top_, 1.0))
                if len(tri):
                    m.add(np.column_stack([verts, np.full(len(verts), ground + apex)]), (0, 0, 1), lid, np.zeros((len(verts), 2)), (0, 0), tri)
        elif h.get("roof") == "hip" and h.get("steps"):
            stepped(poly, [0.0] + [d for d, _ in h["steps"]], [z1] + [z for _, z in h["steps"]], lid)
        else:
            verts, tri = triangulate(poly)
            if len(tri):
                m.add(np.column_stack([verts, np.full(len(verts), ground + z1)]), (0, 0, 1), lid, np.zeros((len(verts), 2)), (0, 0), tri)
        if z1 - z0 < 1e-6 and z0 >= UNDER:                # a roof on its own is seen from under it: the same faces, turned over
            base = m.n - sum(len(q) for q in m.pos[since:])
            lit = 1.0 if h.get("roof_material", mat) == "glass" else -1.0     # glass lets the day through: lit below as it is above
            for k in range(since, len(m.pos)):
                pos_, idx_ = m.pos[k], m.idx[k] - base
                m.add(pos_, lit * m.nrm[k], m.col[k], m.uv0[k], m.uv1[k], idx_.reshape(-1, 3)[:, ::-1].ravel())
                base += len(pos_)

    def limb(h):
        p0, p1, (r0, r1), n = np.array(h["p0"], float), np.array(h["p1"], float), h["r"], int(h["sides"])
        p0[2] += ground; p1[2] += ground
        d = p1 - p0
        d /= max(np.linalg.norm(d), 1e-9)
        u = np.cross(d, [0.0, 0.0, 1.0] if abs(d[2]) < 0.9 else [1.0, 0.0, 0.0])
        u /= np.linalg.norm(u)
        v = np.cross(d, u)
        ang = 2 * np.pi * np.arange(n) / n
        rim = np.outer(np.cos(ang), u) + np.outer(np.sin(ang), v)
        a, b, col = p0 + rim * r0, p1 + rim * r1, paint(h.get("material", "stone"))

        def out(t, away):                              # a triangle, turned to face away from a point
            t = np.asarray(t, float)
            if np.cross(t[1] - t[0], t[2] - t[0]) @ (t.mean(axis=0) - away) < 0:
                t = t[::-1]
            tri3(t, col)

        mid = (p0 + p1) / 2
        for i in range(n):
            j = (i + 1) % n
            out([a[i], a[j], b[j]], mid); out([a[i], b[j], b[i]], mid)
            if r0 > 1e-4:
                out([p0, a[i], a[j]], mid)
            if r1 > 1e-4:
                out([p1, b[i], b[j]], mid)

    def ribbon(h):
        L, Rr, (d0, d1), col = np.array(h["left"], float), np.array(h["right"], float), h["dz"], paint(h.get("material", "stone"))
        up = np.array([0.0, 0.0, 1.0])
        flat = h.get("up_to")                             # a level top: the wall over an arch, not a strip of one thickness
        over = (lambda p: np.array([p[0], p[1], ground + flat])) if flat is not None else (lambda p: p + up * (ground + d1))
        for i in range(len(L) - 1):
            c = [L[i] + up * (ground + d0), Rr[i] + up * (ground + d0), Rr[i + 1] + up * (ground + d0), L[i + 1] + up * (ground + d0),
                 over(L[i]), over(Rr[i]), over(Rr[i + 1]), over(L[i + 1])]
            mid = np.mean(c, axis=0)
            faces = [(4, 5, 6, 7), (0, 1, 2, 3), (0, 3, 7, 4), (1, 2, 6, 5)] + ([(0, 1, 5, 4)] if i == 0 else []) + ([(3, 2, 6, 7)] if i == len(L) - 2 else [])
            for f in faces:
                for t in ((f[0], f[1], f[2]), (f[0], f[2], f[3])):
                    q = np.array([c[t[0]], c[t[1]], c[t[2]]])
                    nrm = np.cross(q[1] - q[0], q[2] - q[0])
                    if np.linalg.norm(nrm) < 1e-9:
                        continue
                    tri3(q if nrm @ (q.mean(axis=0) - mid) > 0 else q[::-1], col)

    def skin(h):
        """A smooth surface through rings of points: a curve through each ring's k-th point, and normals that turn
        with the surface, so that a body or a fall of cloth is shaded as one form and not as facets."""
        K = np.asarray(h["rings"], float)                  # (sections, sides, 3)
        K[..., 2] += ground
        nb, (S, N, _) = max(int(h.get("between", 2)), 0), K.shape
        rows = []
        for i in range(S - 1):                             # Catmull-Rom from one section to the next
            p0, p1, p2, p3 = K[max(i - 1, 0)], K[i], K[i + 1], K[min(i + 2, S - 1)]
            for t in np.arange(nb + 1) / (nb + 1.0):
                rows.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
        rows.append(K[-1])
        P = np.asarray(rows)                               # (M, N, 3)
        M = len(P)
        up = np.empty_like(P)
        up[1:-1], up[0], up[-1] = P[2:] - P[:-2], P[1] - P[0], P[-1] - P[-2]
        mid = P.mean(axis=1, keepdims=True)

        def normal(along):
            nrm = np.cross(along, up)
            nrm *= np.where(np.einsum("ijk,ijk->ij", nrm, P - mid) < 0, -1.0, 1.0)[..., None]
            ln = np.linalg.norm(nrm, axis=2, keepdims=True)
            return np.where(ln > 1e-9, nrm / np.maximum(ln, 1e-9), (P - mid) / np.maximum(np.linalg.norm(P - mid, axis=2, keepdims=True), 1e-9))

        # the surface turns smoothly from point to point round a ring, except at a crease (a pleat's valley, a slab's
        # corner): there each side keeps its own normal, and the viewer's ink finds the line
        ahead, behind = np.roll(P, -1, axis=1) - P, P - np.roll(P, 1, axis=1)
        n_a, n_b, n_s = normal(ahead), normal(behind), normal(ahead + behind)
        crease = np.einsum("ijk,ijk->ij", n_a, n_b) < np.cos(np.radians(SKIN_CREASE))
        n_a, n_b = np.where(crease[..., None], n_a, n_s), np.where(crease[..., None], n_b, n_s)
        col = paint(h.get("material", "stone"))
        # each strip between two points of the rings carries its own points: (row, j) with the normal of its side
        # ahead, then (row, j + 1) with the normal of its side behind
        pos = np.concatenate([P, np.roll(P, -1, axis=1)], axis=0).reshape(-1, 3)
        nrm = np.concatenate([n_a, np.roll(n_b, -1, axis=1)], axis=0).reshape(-1, 3)
        a = (np.arange(M - 1)[:, None] * N + np.arange(N)[None, :]).ravel()
        b = a + M * N
        quads = np.column_stack([a, b, b + N, a, b + N, a + N]).reshape(-1, 3)
        # every triangle turned to face away from the middle of its own stretch of the skin
        tn = np.cross(pos[quads[:, 1]] - pos[quads[:, 0]], pos[quads[:, 2]] - pos[quads[:, 0]])
        out_ = np.einsum("ij,ij->i", tn, pos[quads].mean(axis=1) - np.repeat(mid[:, 0], N, axis=0)[quads[:, 0]]) < 0
        quads[out_] = quads[out_][:, ::-1]
        m.add(pos, nrm, col, np.zeros((len(pos), 2)), (1, 1), quads.ravel())
        if h.get("caps", True):
            for ring, other in ((P[0], P[1]), (P[-1], P[-2])):
                c = ring.mean(axis=0)
                if np.linalg.norm(ring - c, axis=1).max() < 1e-3:
                    continue
                away_ = c + (c - other.mean(axis=0))
                for i in range(N):
                    t_ = np.array([c, ring[i], ring[(i + 1) % N]])
                    if np.cross(t_[1] - t_[0], t_[2] - t_[0]) @ (away_ - c) < 0:
                        t_ = t_[::-1]
                    tri3(t_, col)

    for k, h in enumerate(lm.get("hand", [])):
        if only is None or k in only:
            {"spindle": spindle, "box": box, "limb": limb, "ribbon": ribbon, "skin": skin}[h["type"]](h)
    if only is not None:
        return

    for part in lm["parts"]:
        if part["model"]["type"] == "spindle":
            spindle(part["model"])
            continue
        poly = orient(_poly(part["ring"]).buffer(0), 1.0)
        if poly.geom_type != "Polygon":
            continue
        model, role = part["model"], part["role"]

        garden = part.get("cover") == "planted"
        roof = paint("planted") if garden else slate

        def code_of(i, a, b, L, U, H, role=role, garden=garden):
            outside = Point((a + b) / 2).distance(whole) < 0.35
            if not church_like:
                return (FRONT if outside and role != "monument" else BLIND), float(np.floor(max(H, 0.0) * 8) / 8)
            if role == "tower":
                return TOWER, H
            if not outside or U < 4.0 or garden:           # a church under a roof garden is of our time: no round-headed windows
                return BLIND, H
            # a gable end gets the rose only where the wall is tall enough to hold it (look.ts draws it min(0.22 U, 3.2) m in radius)
            if main is not None and role == "body" and abs((b - a) @ np.array(main)) / L < 0.5 and U >= 7.0 and U == L and H >= 2 * min(0.22 * U, 3.2) + 1.5:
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
            stepped(poly, dk, zk, roof)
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
                tri3(p3[t], roof, flip_up=True)


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "draft":
        print("wrote", draft(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "profile":
        profile(sys.argv[2])
    elif len(sys.argv) in (3, 4, 5) and sys.argv[1] == "plan":
        print("wrote", plan(sys.argv[2], float(sys.argv[3]) if len(sys.argv) >= 4 else None, float(sys.argv[4]) if len(sys.argv) == 5 else None))
    elif len(sys.argv) == 2 and sys.argv[1] == "stations":
        have = {v.get("station"): v.get("hand_file") for v in load()}
        for s_ in stations():
            print(f"{s_['name']:40s} at {s_['place'][0]:.1f},{s_['place'][1]:.1f}   {have.get(s_['name']) or 'no hand model'}")
    else:
        for v in load():
            print(f"{v['kind']:9s} {v['name'][:44]:44s} top {top(v):5.1f} m  {v.get('hand_file') or [p['role'] + ':' + p['model']['type'] for p in v['parts']]}")
