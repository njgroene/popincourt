"""The ground the export draws, designed from the survey rather than copied from it.

The ground model (lidar.py) is one smooth sheet. Where two levels meet it cannot hold a wall: beside a railway
cutting it blends the street with the tracks 6 to 10 m below, beside a raised garden, a slab or a quay it tilts
the pavement, so the street sags and wobbles and a deck over the tracks is a hump. A walker does not forgive that,
and a truer survey would not help: the returns on the street's own axis are smooth already. So the ground is drawn
as two sheets, and what plays well wins over what the smoothing measured:

  - the street sheet (`streets`, `sheet`), over the whole map: every street is a ribbon that takes its level from
    the ground returns on its own axis (the median within AXIS_R, smoothed along the street; no reading where the
    returns lie on TWO_LEVELS or one is STRAY from its neighbours). A reading the survey does not give is carried
    straight across: within ROUND of railway land however long the gap (a deck, a viaduct overhead, an opening in
    a slab), elsewhere across GAP at most, so that water, bridges and covered ways keep the ground model. Where
    the ground model is not to be trusted (on railway land and BAND round it, and SPREAD round any stretch of
    street it draws more than OFF away from its ribbon) it is drawn again as the smooth surface that passes
    through the ribbons and meets the trusted ground round it. Railway land is spanned as if there were no
    cutting, so a street runs level to the very edge of it;
  - the bed sheet (railway.Bed): the level of the tracks.

`zone` says where the bed sheet is the ground: the railway land that the survey shows nearer the bed than the
street (half-way up the smoothed slope is the wall's place), all of it where the two are within FLAT of each
other, under every bridge that has a model, and what the survey shows of the cutting beyond the land the map
gives the railway (it grows by BAND at a time, the sheet being drawn again over it). Not a public street or
square, not a bridge left a plain deck, not a slab: those stay on the street sheet. The export lays the railway on
the bed sheet inside the zone and everything else on the street sheet, and stands a retaining wall where the two
meet. An area with no railway above ground has the street sheet alone.
"""
from __future__ import annotations

import numpy as np
import shapely
import shapely.affinity
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from shapely.geometry import Polygon

from . import lidar, railway

ROUND = 200.0      # m round railway land within which a street is carried across any gap in its returns
BAND = 12.0        # m outside railway land, and round a deck, where the ground model is not trusted
OFF = 0.3          # m: a street drawn this far from the returns on its axis is drawn again
SPREAD = 15.0      # m either side of such a stretch that is drawn again with it
BLEND = 10.0       # m over which the new ground runs out into the old
AXIS_STEP = 2.0    # m between two readings along a street's axis
AXIS_R = 2.5       # m round a reading within which the ground returns are taken
AXIS_MIN = 5       # returns a reading needs
RIBBON = 4.0       # m: a ribbon is at most this wide either side of the axis
ON_BED = 1.0       # m over the bed: a street's reading on railway land that low is of the bed (a yard road, an opening in a slab)
FLAT = 1.5         # m between street and bed under which railway land is all the bed's: there is no wall to place
EDGE = 2.5         # m: the zone's edge is rounded to this, and a strip of it narrower than twice this is dropped
MIN_ZONE = 150.0   # m2: a smaller pocket at the bed's level is not drawn (a pit in a pavement)
TWO_LEVELS = 1.5   # m between the high and the low returns round a reading over which it is not taken
STRAY = 1.0        # m: a reading this far from the middle one of the readings 10 m either side of it is not the street's
GAP = 6.0          # m: away from the railway a street is carried across no more than this without a return of its own
GROW = 4           # times the zone may grow by BAND beyond the land the map gives the railway, where the survey shows the cutting wider


def _window(d: dict, geom):
    """Rows and columns of the ground model that cover `geom`, and their cell centres."""
    z, res = d["z"], d["res"]
    x0, y0, x1, y1 = geom.bounds
    c0, c1 = max(0, int(np.floor((x0 - d["x0"]) / res))), min(z.shape[1] - 1, int(np.ceil((x1 - d["x0"]) / res)))
    r0, r1 = max(0, int(np.floor((y0 - d["y0"]) / res))), min(z.shape[0] - 1, int(np.ceil((y1 - d["y0"]) / res)))
    gx, gy = np.meshgrid(d["x0"] + np.arange(c0, c1 + 1) * res, d["y0"] + np.arange(r0, r1 + 1) * res)
    return (slice(r0, r1 + 1), slice(c0, c1 + 1)), gx, gy


def ribbons(d: dict, zone, ways, ground: np.ndarray, not_street=None, span=None):
    """The streets of `zone` as ribbons: readings (x, y, level, half-width) every AXIS_STEP along each axis.
    `ways` are (line, half-width) in Lambert-93, `ground` the survey's ground returns (n, 3); `not_street(x, y,
    level)` says which readings are of something else than the street (the bed seen through an opening). A
    reading the survey does not give is carried straight across from its neighbours; inside `span` (round the
    railway) it counts however long the gap, elsewhere only across GAP: over water, under a building or on a
    bridge the street has no ground of its own to draw."""
    x0, y0, x1, y1 = zone.bounds
    g = ground[(ground[:, 0] > x0 - 5) & (ground[:, 0] < x1 + 5) & (ground[:, 1] > y0 - 5) & (ground[:, 1] < y1 + 5)]
    if not len(g):
        return np.zeros((0, 4))
    tree, out = cKDTree(g[:, :2]), []
    for geom, half in ways:
        part = geom.intersection(zone)
        for ln in getattr(part, "geoms", [part]):
            if ln.geom_type != "LineString" or ln.length < 3 * AXIS_STEP:
                continue
            s = np.linspace(0.0, ln.length, int(np.ceil(ln.length / AXIS_STEP)) + 1)
            p = shapely.get_coordinates(shapely.line_interpolate_point(ln, s))
            near = tree.query_ball_point(p, min(AXIS_R, max(half, 1.0)))
            # no reading where the returns round the axis lie on two levels (the edge of a stair well, of a pit)
            raw = np.array([np.median(g[i, 2]) if len(i) >= AXIS_MIN and np.subtract(*np.percentile(g[i, 2], (90, 10))) < TWO_LEVELS else np.nan for i in near])
            ok = np.isfinite(raw)
            if not_street is not None and ok.any():
                ok[ok] = ~not_street(p[ok, 0], p[ok, 1], raw[ok])
            if ok.sum() < 3:
                continue
            raw = np.interp(s, s[ok], raw[ok])               # straight across a deck, and under what stands over the street
            # a reading STRAY from the street either side of it is of something else (a stair well down to a station,
            # a planter): it is carried across like a gap
            stray = ok & (np.abs(raw - ndimage.median_filter(raw, 11, mode="nearest")) > STRAY)
            if stray.any() and (ok & ~stray).sum() >= 3:
                ok &= ~stray
                raw = np.interp(s, s[ok], raw[ok])
            level = ndimage.gaussian_filter1d(ndimage.median_filter(raw, 5, mode="nearest"), 2.0, mode="nearest")
            # how far each reading is from one the survey gave
            given = s[ok]
            j = np.clip(np.searchsorted(given, s), 1, len(given) - 1)
            far = np.minimum(np.abs(s - given[j - 1]), np.abs(given[j] - s))
            keep = far <= GAP / 2
            if span is not None:
                keep |= shapely.contains_xy(span, p[:, 0], p[:, 1])
            if keep.any():
                out.append(np.column_stack([p, level, np.full(len(s), min(half, RIBBON))])[keep])
    return np.vstack(out) if out else np.zeros((0, 4))


def streets(d: dict, out: dict, ways, ground: np.ndarray, bed=None) -> dict:
    """The streets' ribbons laid on the ground model's grid: {'ribbon': the cells a ribbon covers, 'level': its
    level there, 'n': the readings}."""
    land = railway.land(out)
    zone = shapely.box(d["x0"], d["y0"], d["x0"] + d["z"].shape[1] * d["res"], d["y0"] + d["z"].shape[0] * d["res"])
    # a reading on railway land at the bed's level is not a street's: a yard road, or the bed seen through an opening
    low = (lambda x, y, z: shapely.contains_xy(land, x, y) & (z - bed(x, y) < ON_BED)) if bed is not None and bed.n else None
    rb = ribbons(d, zone, ways, ground, low, None if land.is_empty else land.buffer(ROUND, quad_segs=3))
    res, shape = d["res"], d["z"].shape
    ribbon, level = np.zeros(shape, bool), np.zeros(shape, np.float64)
    if len(rb):
        # only the cells round a reading are asked which ribbon they lie on
        near = np.zeros(shape, bool)
        c, r = np.rint((rb[:, 0] - d["x0"]) / res).astype(int), np.rint((rb[:, 1] - d["y0"]) / res).astype(int)
        ok = (c >= 0) & (c < shape[1]) & (r >= 0) & (r < shape[0])
        near[r[ok], c[ok]] = True
        near = ndimage.binary_dilation(near, iterations=int(np.ceil(RIBBON / res)) + 1)
        rr, cc = np.nonzero(near)
        dist, i = cKDTree(rb[:, :2]).query(np.column_stack([d["x0"] + cc * res, d["y0"] + rr * res]), distance_upper_bound=RIBBON + res)
        hit = np.isfinite(dist) & (dist <= np.maximum(rb[np.minimum(i, len(rb) - 1), 3], res * 0.75))
        ribbon[rr[hit], cc[hit]] = True
        level[rr[hit], cc[hit]] = rb[i[hit], 2]
    return {"ribbon": ribbon, "level": level, "n": len(rb)}


def sheet(d: dict, out: dict, rib: dict, wide=None):
    """The street sheet: the ground model drawn again where it is not to be trusted (see the module's text).
    `rib`: the streets' ribbons (`streets`); `wide`: the railway land with what the survey shows of the cutting
    beyond it. Returns the sheet with what was done: {'streets_m', 'off_m2', 'redrawn_m2', 'worst_m'}."""
    land = railway.land(out)
    wide = land if wide is None else wide
    z, res = d["z"].astype(np.float64), d["res"]
    ribbon, level = rib["ribbon"], rib["level"]
    off = ribbon & (np.abs(z - level) > OFF)
    core = np.zeros(z.shape, bool)
    if not wide.is_empty:
        band = wide.buffer(BAND, quad_segs=3)
        win, gx, gy = _window(d, band)
        core[win] = shapely.contains_xy(band, gx, gy)
    if off.any():
        core |= ndimage.distance_transform_edt(~off) * res <= SPREAD
    stats = {"streets_m": int(rib["n"] * AXIS_STEP), "off_m2": int(off.sum() * res * res), "redrawn_m2": int(core.sum() * res * res),
             "worst_m": round(float(np.abs(z - level)[off].max()), 1) if off.any() else 0.0}
    if not core.any():
        return d, stats
    reach = ndimage.distance_transform_edt(~core) * res
    redo = reach <= BLEND
    # the work is done on the rows and columns that hold it
    rows_, cols_ = np.flatnonzero(redo.any(axis=1)), np.flatnonzero(redo.any(axis=0))
    win = (slice(max(0, rows_[0] - 1), rows_[-1] + 2), slice(max(0, cols_[0] - 1), cols_[-1] + 2))
    z, reach, redo, ribbon, level = z[win], reach[win], redo[win], ribbon[win], level[win]
    fixed, unknown = redo & ribbon, redo & ~ribbon
    znew = z.copy()
    znew[fixed] = level[fixed]
    n = int(unknown.sum())
    if n:
        # the smooth surface through the ribbons that meets the kept ground round it: every unknown cell the mean
        # of its four neighbours
        num = -np.ones(z.shape, np.int64)
        num[unknown] = np.arange(n)
        rows, cols, vals, rhs, deg = [], [], [], np.zeros(n), np.zeros(n)
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a = (slice(max(0, -dr), z.shape[0] - max(0, dr)), slice(max(0, -dc), z.shape[1] - max(0, dc)))
            b = (slice(max(0, dr), z.shape[0] - max(0, -dr)), slice(max(0, dc), z.shape[1] - max(0, -dc)))
            me, nb, zn = num[a], num[b], znew[b]
            m = me >= 0
            np.add.at(deg, me[m], 1.0)
            inner = m & (nb >= 0)
            rows.append(me[inner]); cols.append(nb[inner]); vals.append(-np.ones(int(inner.sum())))
            edge = m & (nb < 0)
            np.add.at(rhs, me[edge], zn[edge])
        A = sparse.csr_matrix((np.concatenate(vals + [deg]), (np.concatenate(rows + [np.arange(n)]), np.concatenate(cols + [np.arange(n)]))), shape=(n, n))
        znew[unknown] = spsolve(A.tocsc(), rhs)
    w = np.clip(1.0 - reach / BLEND, 0.0, 1.0)
    full = d["z"].copy()
    full[win] = (z + w * (znew - z)).astype(full.dtype)
    return {**d, "z": full}, stats


def beside(spans) -> Polygon:
    """The ground under the decks of the bridges that have a model and SMEAR either side of them: where the ground
    model carries their hump. Not beyond their ends, where the street comes onto them."""
    out = []
    for lm in spans:
        for pc in (lm.get("walk") or {}).get("pieces", []):
            ring, u = Polygon(pc["ring"]).buffer(0), np.asarray(pc["u"], float)
            out += [shapely.affinity.translate(ring, -u[1] * s, u[0] * s) for s in np.linspace(-railway.SMEAR, railway.SMEAR, 13)]
    return shapely.union_all(out).buffer(0.7).buffer(-0.7) if out else Polygon()


def zone(d: dict, street: dict, bed: "railway.Bed", out: dict, under, plain, streets, reach=None):
    """Where the ground is the track bed (see the module's text). `under`: the railway land under the bridges that
    have a model, `plain`: the bridges left a plain deck, `streets`: the public streets round the railway, with
    their pavements, `reach`: how far beyond the land the survey may show the cutting."""
    land = railway.land(out)
    if land.is_empty or not bed.n:
        return Polygon()
    reach = land if reach is None else shapely.union_all([reach, land])
    win, gx, gy = _window(d, reach)
    res = d["res"]
    zb = bed(gx, gy)
    h = street["z"][win] - zb
    low, on = d["z"][win] - zb < 0.5 * h, shapely.contains_xy(land, gx, gy)
    # on the land: nearer the bed than the street, or no wall to place; beyond it: plainly down in the cutting
    down = (on & ((h <= FLAT) | low)) | (~on & shapely.contains_xy(reach, gx, gy) & (h > FLAT) & low)
    cells = []
    for r in np.where(down.any(axis=1))[0]:                    # a box for each run of cells along a row
        e = np.flatnonzero(np.diff(np.r_[0, down[r].astype(np.int8), 0]))
        cells += [shapely.box(gx[r, a] - res / 2, gy[r, a] - res / 2, gx[r, b - 1] + res / 2, gy[r, a] + res / 2) for a, b in zip(e[::2], e[1::2])]
    z = shapely.union_all(cells) if cells else Polygon()
    z = shapely.union_all([z, under])                         # the hump under a deck is not ground
    z = z.difference(plain.difference(under)).difference(streets.difference(under))
    z = z.buffer(EDGE, quad_segs=3).buffer(-2 * EDGE, quad_segs=3).buffer(EDGE, quad_segs=3).intersection(reach)
    z = shapely.union_all([p for p in getattr(z, "geoms", [z]) if p.geom_type == "Polygon" and p.area > MIN_ZONE and p.intersects(land)] or [Polygon()])
    return z.simplify(0.3).buffer(0)


BIG_WATER = 20000.0   # m2: a stretch of water this large (a river, a dock) may have banks on two levels
BANK_REACH = 70.0     # m from its edge within which lower quays are looked for
BANK_STEP = 1.2       # m under the streets' level from which ground that reaches the water is a lower quay,
BANK_SHARE = 0.75     # and no higher than this share of the way from the water up to the streets
BANK_RES = 1.0        # m: the grid the returns are sorted on
BANK_MIN = 80.0       # m2: a smaller pocket is not a quay
BANK_FIX = 12.0       # m round a lower quay and the water where the street sheet is drawn again from the returns
BANK_RIM = 3.0        # m into the water a lower quay's zone reaches, so that its wall stands in the water's edge
BANK_CALM = 4.0       # m round a point of a lower quay whose middle height is the quay's there
BANK_AROUND, BANK_LINE = 50.0, 2.0    # m round a point within which the streets' level is taken (the 85th centile of the returns)


def _raster(poly, x0, y0, res, nx, ny) -> np.ndarray:
    """The cells (centres at x0 + (i + 0.5) res) that lie in `poly`."""
    from PIL import Image, ImageDraw
    img = Image.new("1", (nx, ny), 0)
    dr = ImageDraw.Draw(img)
    px = lambda ring: [((x - x0) / res - 0.5, (y - y0) / res - 0.5) for x, y in ring.coords]
    for p in sorted((p for p in getattr(poly, "geoms", [poly]) if p.geom_type == "Polygon" and not p.is_empty), key=lambda p: -p.area):
        dr.polygon(px(p.exterior), fill=1)
        for h in p.interiors:
            dr.polygon(px(h), fill=0)
    return np.asarray(img, bool)


def _nearest(values: np.ndarray, known: np.ndarray) -> np.ndarray:
    """`values` with every cell that is not `known` taking the nearest known one."""
    if known.all() or not known.any():
        return values
    idx = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
    return values[tuple(idx)]


def banks(d: dict, street: dict, returns):
    """The two levels of a river's banks. The ground model smears a quay wall over ten metres, and the ground's
    triangles over more: the street slides down to the water. The survey's own returns are crisp: the street, a
    wall, a lower quay three metres over the water, a wall, the water. So round every large stretch of water
    (BIG_WATER) the returns are sorted on a fine grid, and the ground that reaches the water's edge and lies well
    under the streets' level round it (BANK_STEP, BANK_SHARE) is a lower quay: a zone with a sheet of its own, as
    the railway's bed is. The street sheet is drawn again from the returns beside it (BANK_FIX) and carried level
    across the quay and the water, so that a wall can stand where the two meet. A ramp down to the quay leaves
    the street sheet where it is BANK_STEP down: both sheets hold the ramp's own level there, and no wall stands
    across it. Returns (street sheet, the lower quays' sheet or None, their zone, figures)."""
    from . import water as water_step
    big = [(water_step.shape(o), float(o["level"])) for o in water_step.load() if o["area_m2"] >= BIG_WATER]
    if not big or returns is None or not len(returns):
        return street, None, Polygon(), {}
    R = float(d["res"])
    k = max(1, int(round(R / BANK_RES)))
    res = R / k
    reach = shapely.union_all([p for p, _ in big]).buffer(BANK_REACH + BANK_FIX + 8.0)
    win, gx, gy = _window(d, reach)
    nr, nc = gx.shape
    fx0, fy0, ny, nx = gx[0, 0] - R / 2, gy[0, 0] - R / 2, nr * k, nc * k     # fine cell (j, i): centre at fx0 + (i + 0.5) res
    g = returns[(returns[:, 0] >= fx0) & (returns[:, 0] < fx0 + nx * res) & (returns[:, 1] >= fy0) & (returns[:, 1] < fy0 + ny * res)]
    if not len(g):
        return street, None, Polygon(), {}
    key = ((g[:, 1] - fy0) / res).astype(np.int64) * nx + ((g[:, 0] - fx0) / res).astype(np.int64)
    order = np.lexsort((g[:, 2], key))
    key, zs = key[order], g[order, 2]
    first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    count = np.diff(np.r_[first, len(key)])
    H = np.full(ny * nx, np.nan, np.float32)
    H[key[first]] = zs[first + count // 2]                  # the middle return of each cell
    H = H.reshape(ny, nx)
    valid = np.isfinite(H)
    wet_all = _raster(shapely.union_all([p for p, _ in big]), fx0, fy0, res, nx, ny)
    # the streets' level round each point: the 85th centile of the returns within BANK_AROUND, on a coarse grid
    cb = 5
    cy, cx = ny // cb, nx // cb
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            Hc = np.nanmedian(np.where(wet_all, np.nan, H)[:cy * cb, :cx * cb].reshape(cy, cb, cx, cb).transpose(0, 2, 1, 3).reshape(cy, cx, cb * cb), axis=2)
            w = int(round(BANK_AROUND / (cb * res)))
            pad = np.pad(Hc, w, constant_values=np.nan)
            near_c = ndimage.binary_dilation(_raster(reach.buffer(-BANK_FIX - 8.0), fx0, fy0, res * cb, cx, cy), iterations=1)
            jj, ii = np.nonzero(near_c)
            view = np.lib.stride_tricks.sliding_window_view(pad, (2 * w + 1, 2 * w + 1))
            loc = np.full((cy, cx), np.nan, np.float32)
            for a in range(0, len(jj), 4000):                # in slices: a window is 441 numbers
                loc[jj[a:a + 4000], ii[a:a + 4000]] = np.nanpercentile(view[jj[a:a + 4000], ii[a:a + 4000]].reshape(-1, (2 * w + 1) ** 2), 85, axis=1)
    Hloc = np.full((ny, nx), np.nan, np.float32)
    Hloc[:cy * cb, :cx * cb] = np.kron(loc, np.ones((cb, cb), np.float32))
    low = np.zeros((ny, nx), bool)
    deep = np.zeros((ny, nx), bool)                         # returns as low as a quay's, whether or not a quay was found there
    gap, nearest = ndimage.distance_transform_edt(~valid, return_indices=True)
    for poly, level in big:
        wet = _raster(poly, fx0, fy0, res, nx, ny)
        off = ndimage.distance_transform_edt(~wet) * res
        with np.errstate(invalid="ignore"):
            low0 = valid & (H < Hloc - BANK_STEP) & (H - level < BANK_SHARE * (Hloc - level))
        deep |= low0 & (off <= BANK_REACH)
        cand = low0[tuple(nearest)] & (off <= BANK_REACH)    # a cell with no return (under a bridge, in the water's edge) goes with its neighbour
        land = cand & ~wet_all & (gap * res <= 8.0)          # not where the survey ends
        cand = land | (cand & wet_all & (ndimage.distance_transform_edt(~land) * res <= BANK_RIM))
        lab, n = ndimage.label(cand, structure=np.ones((3, 3)))
        if n:
            touch = np.unique(lab[ndimage.binary_dilation(wet, iterations=2) & (lab > 0)])
            low |= np.isin(lab, touch[touch > 0])
    low = ndimage.binary_closing(ndimage.binary_opening(low, structure=np.ones((3, 3))), structure=np.ones((3, 3)))
    cells = []
    for r in np.flatnonzero(low.any(axis=1)):                # a box for each run of cells along a row
        e = np.flatnonzero(np.diff(np.r_[0, low[r].astype(np.int8), 0]))
        cells += [shapely.box(fx0 + a * res, fy0 + r * res, fx0 + b * res, fy0 + (r + 1) * res) for a, b in zip(e[::2], e[1::2])]
    z = shapely.union_all(cells) if cells else Polygon()
    z = z.buffer(0.8, quad_segs=2).buffer(-1.6, quad_segs=2).buffer(0.8, quad_segs=2)
    z = shapely.union_all([p for p in getattr(z, "geoms", [z]) if p.geom_type == "Polygon" and p.area > BANK_MIN] or [Polygon()]).simplify(BANK_LINE).buffer(0)   # a quay wall is a straight line, not the grid's staircase
    if z.is_empty:
        return street, None, Polygon(), {}
    low = _raster(z, fx0, fy0, res, nx, ny)
    # the lower quays' sheet: their own returns, carried level under what stands round them
    onq = low & valid & ~wet_all
    # A quay is level across and slopes gently along. Read point by point its sheet holds the foot of its wall, a flight
    # of steps along it, the bank's slope into the water, a moored boat: dents and humps of a metre in the ground's
    # large triangles. So each point takes the middle of what lies within BANK_CALM of it
    lowz = _nearest(np.where(onq, H, 0.0).astype(np.float32), onq)
    lowz = ndimage.gaussian_filter(ndimage.median_filter(lowz, size=2 * int(round(BANK_CALM / res)) + 1, mode="nearest"), 1.5)
    lowd = {"z": lowz, "x0": float(fx0 + res / 2), "y0": float(fy0 + res / 2), "res": float(res)}
    # the street sheet beside them: the returns that are not the quay's, carried level across the quay and the water.
    # Not those as low as a quay's that the zone left out (a strip of quay too narrow for it, the foot of a bridgehead,
    # the far side of its edge, which is straightened), and of the rest the upper quartile of each square, as on the
    # quays drawn flat: a square half street and half quay took their mean, and the street dipped towards the water at
    # every bridgehead of the Cité, a storey in places, and the walker who stepped off a deck's end went down with it
    high = valid & ~low & ~wet_all & ~deep
    blk = lambda a: a.reshape(nr, k, nc, k).transpose(0, 2, 1, 3).reshape(nr, nc, k * k)
    n_hi = blk(high).sum(axis=2)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        up = np.where(n_hi > 0, np.nanpercentile(blk(np.where(high, H, np.nan)), 75, axis=2), 0.0)
    up = _nearest(up, n_hi > 0)
    dist = ndimage.distance_transform_edt(~blk(low | wet_all).any(axis=2)) * R
    wgt = np.clip(1.0 - (dist - BANK_FIX) / 6.0, 0.0, 1.0)
    full = street["z"].copy()
    full[win] = (full[win] + wgt * (up - full[win])).astype(full.dtype)
    figures = {"lower_quays_m2": int(z.area), "street_redrawn_m2": int((wgt > 0).sum() * R * R)}
    return {**street, "z": full}, lowd, z, figures


_GROUND = {}


def ground() -> dict:
    """The area's ground as the export draws it: {'raw': the ground model, 'street': the street sheet, 'bed': the
    track bed (None where no railway runs above ground), 'zone': where the bed is the ground, 'streets': the public
    streets on railway land, 'stats'}. Made once a run; the steps that stand things on the ground read the same."""
    if "g" in _GROUND:
        return _GROUND["g"]
    from . import bridges, landmarks, osm
    from .export import RAIL_PAVEMENT, ROAD_WIDTH, road_width
    out = railway.load()
    d = lidar.dtm() if lidar.points() is not None else None
    g = {"raw": d, "street": d, "bed": None, "zone": Polygon(), "streets": Polygon(), "stats": {}, "low": Polygon(), "lowz": None}
    land = railway.land(out) if out["tracks"] else Polygon()
    hw = osm.ways(lambda t: (t.get("highway") in ROAD_WIDTH or t.get("highway") == "pedestrian") and t.get("highway") != "cycleway"
                  and not railway.below_ground(t))
    half = lambda t: (road_width(t) if t["highway"] in ROAD_WIDTH else 6.0) / 2
    # a street's ribbon: not a service road (a ramp down to a car park is no street's level), not the outline of a
    # square, not a covered passage or a tunnel
    axes = [(g_, half(t)) for g_, t in zip(hw.geometry, hw.tags) if t["highway"] != "service" and t.get("area") != "yes"
            and t.get("tunnel") in (None, "no") and t.get("covered") in (None, "no")]
    returns = lidar.points()["ground"] if d is not None else None
    bed, under, plain = None, Polygon(), Polygon()
    if out["tracks"]:
        spans = [lm for lm in landmarks.load() if lm["kind"] == "bridge"]
        models = shapely.union_all([Polygon(pc["ring"]).buffer(0) for lm in spans if lm.get("walk") for pc in lm["walk"]["pieces"]] or [Polygon()])
        rings = bridges.load()
        plain = shapely.union_all([Polygon(x["ring"]).buffer(0) for x in rings
                                   if (x["outline"] or x["over"]) and not any(lm["id"] == f"bridge:{x['id']}" for lm in spans)] or [Polygon()])
        near = hw[hw.intersects(land.buffer(ROUND))]
        # a public street keeps its carriageway and a pavement, a square all its ground; a yard road (a service road
        # that lies mostly on the land, or one marked private) goes with the land
        public = [(g_, t) for g_, t in zip(near.geometry, near.tags) if t.get("access") not in ("no", "private")
                  and (t["highway"] != "service" or (g_.intersects(land) and g_.intersection(land).length < 0.5 * g_.length))]
        g["streets"] = shapely.union_all([(Polygon(g_.coords).buffer(0) if t.get("area") == "yes" and g_.is_ring and len(g_.coords) >= 4 else g_)
                                          .buffer(half(t) + RAIL_PAVEMENT, cap_style="flat") for g_, t in public] or [Polygon()])
        under = land.intersection(beside(spans))
        if d is None:                                        # no survey: the land is flat, and all of it the railway's
            g["zone"] = land.difference(plain.difference(under)).difference(g["streets"].difference(under)).buffer(0)
        else:
            b_ = railway.Bed(d, out, shapely.union_all([Polygon(x["ring"]).buffer(0) for x in rings] + [models]))
            bed = b_ if b_.n else None
    if d is not None:
        rib = streets(d, out, axes, returns, bed)
        street, stats = sheet(d, out, rib)
        if bed is not None:
            z = zone(d, street, bed, out, under, plain, g["streets"])
            for _ in range(GROW):                            # the cutting is where the ground is down, the map's land or not
                wide = shapely.union_all([land, z])
                street, stats = sheet(d, out, rib, wide)
                z2 = zone(d, street, bed, out, under, plain, g["streets"], wide.buffer(BAND, quad_segs=3))
                grown, z = z2.area - z.area, z2
                if grown < 50.0:
                    break
            stats["beyond_land_m2"] = int(z.difference(land).area)
            g.update(bed=bed, zone=z)
        street0 = street
        street, lowz, low, figures = banks(d, street, returns)          # a river's banks: the lower quays (see banks)
        from . import quays                                  # and where config/quays.yaml says so, flat pieces by hand instead
        street, lowz, low, figures = quays.apply(d, street0, street, lowz, low, figures, returns, g["zone"])
        if figures:
            stats = {**stats, "banks": figures}
        g.update(street=street, stats=stats, low=low.difference(g["zone"]) if not low.is_empty else low, lowz=lowz)
    _GROUND["g"] = g
    return g


def level(x, y) -> np.ndarray:
    """The drawn ground's altitude at Lambert-93 points: the bed inside the zone, the street sheet elsewhere."""
    g = ground()
    x, y = np.asarray(x, float), np.asarray(y, float)
    z = lidar.sample_dtm(g["street"], x, y)
    if g["lowz"] is not None and not g["low"].is_empty:
        on_quay = shapely.contains_xy(g["low"], x, y)
        z = np.where(on_quay, lidar.sample_dtm(g["lowz"], x, y), z) if on_quay.any() else z
    if g["zone"].is_empty or g["bed"] is None:
        return z
    inside = shapely.contains_xy(g["zone"], x, y)
    return np.where(inside, g["bed"](x, y), z) if inside.any() else z
