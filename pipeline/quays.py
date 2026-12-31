"""The flat rule for a river's lower quays: each surface flat and neatly bordered, by hand (config/quays.yaml).

terrain.banks draws a lower quay from the survey: the returns sorted on a 1 m grid, the quay's own read from
them, its sheet the middle of what lies within 4 m of each point. On a narrow quay that sheet climbs the wall
(the window takes in the wall's top), and the zone's outline follows the grid: a wall that steps, a quay that
tilts towards it. The returns themselves are not rough: on the Arsenal's west quay half of them lie within 6 cm
of one height over 520 m. So where config/quays.yaml names a stretch of water, its quays are drawn from that
file instead, under the assumption that a quay's surfaces are flat and neatly bordered:

  - each piece is a ring with straight (or gently bent) borders, written by hand from what is mapped (the quay
    wall, the edge of a lawn, a retaining wall) and from the returns only to place a line. The water's edge is
    the water's own outline (water.py): a ring may run out into the water, which is cut off it;
  - each piece has one level (`level`), or two for an inclined plane between two levels (`ramp`: the level is
    the first at the first point and the second at the second, straight between and level beyond). A level is
    the middle of the returns on the piece, measured once and written into the file;
  - an entry is named after its stretch of water, or names it (`water: La Seine`), so that a long river is drawn in
    several entries, one stretch between two bridges each, every one with its own region;
  - the pieces of a stretch of water are the lower quays inside its `region`; outside it the bank rule holds as
    before. Inside it the street sheet is drawn again from the returns that are not on a piece, as the bank rule
    does beside its own quays. Where a piece meets the street the export stands the quay wall, as it does on the
    bank rule's outline; where two pieces meet there is no wall, so pieces that touch should meet at one level;
  - a piece marked `join: true` lies outside the region, on the street's sheet: the way from the region's quays
    onto a quay the bank rule draws (the port Henri IV beyond the Arsenal's lock). The street's sheet takes its level
    within JOIN_REACH of it, the walker counts it among the quays (collision.json, `low`), and the quays' edge round
    it stands as a wall seen from below. It keeps the region off the bank rule's quay: a region that touches one
    makes the export draw that whole quay again, and its parapets and walls shift a hair all along it;
  - what a piece is laid with and what stands on its edge is drawn by rule from a few words of the file, read off
    photographs: `paving` (setts, flags, asphalt, concrete, gravel: a code in the ground's colour that look.ts draws
    as a wash with its joints along the piece's long side), `kerb` (the water's edge as a straight line, with a
    stone coping along it: the water is cut on that line inside the ring, `kerbed`), `bollards` and `posts` (a
    mooring bollard, a service post, every so many metres along the kerb line), `railing: true` (an iron railing on
    the coping, where the quay has no boats along it: the Parc Rives de Seine). No photograph is drawn from;
  - `walks` names routes on the quays, each a line of points, that web/scripts/quays.mjs walks there and back;
  - what is on a piece is written beside it in words (`surface`, `edges`), read off photographs. The drawing
    takes its ground classes from the street plan as everywhere; the words are the record a person checks.

The export reads the low sheet on the corners of the ground's 7.5 m squares: a step between two pieces is drawn
as a slope across one square, and a piece narrower than that is level only because the ground round it takes
the level of the nearest piece.

  AREA=<name> uv run python -m pipeline.quays              # every piece: its level, the returns on it, the words
  AREA=<name> uv run python -m pipeline.quays plan [name]  # the returns round each stretch, with the pieces drawn on
"""
from __future__ import annotations

import json
import sys

import numpy as np
import shapely
import yaml
from scipy import ndimage
from shapely.geometry import LineString, Polygon

from .common import CONFIG, INTERIM

FILE = CONFIG / "quays.yaml"
STAMP = INTERIM / "quays.json"
RIM = 3.0          # m into the water a piece's zone reaches, so that the water's wall stands in its edge (terrain.BANK_RIM)
TAPER = 5.0        # m inside a region's edge over which its street sheet runs out into the bank rule's
INSET = 1.0        # m in from a piece's border: the returns it is measured on
OFF = 0.3          # m: a return this far from its piece's level is one the rule gives up
FACE = 2.0         # m round the quays whose returns are the wall's face, not the street's
OVER_WATER = 1.5   # m over the water's level under which a return in a region is the water's edge, not the street's
SHEET_REACH = 11.0 # m round a piece over which the quays' sheet is the nearest piece's level: a square's diagonal and more
JOIN_REACH = 8.0   # m round a join over which the street's sheet is the join's level: every corner of the ground's squares it touches


def config() -> dict:
    return (yaml.safe_load(FILE.read_text()) or {}) if FILE.exists() else {}


def stamp() -> None:
    """The hand file as read, in interim/: written only when it changed, so that a change makes the export again."""
    text = json.dumps(config(), sort_keys=True, default=str)
    if config() and (not STAMP.exists() or STAMP.read_text() != text):
        STAMP.write_text(text)
    elif not config() and STAMP.exists():
        STAMP.unlink()


def level_fn(spec: dict):
    """The level of a piece at Lambert-93 points: flat, or an inclined plane between two levels."""
    if "ramp" in spec:
        (x0, y0), (x1, y1) = [tuple(map(float, p)) for p in spec["ramp"]]
        z0, z1 = map(float, spec["levels"])
        ex, ey, L2 = x1 - x0, y1 - y0, max((x1 - x0) ** 2 + (y1 - y0) ** 2, 1e-9)
        return lambda x, y: z0 + (z1 - z0) * np.clip(((np.asarray(x, float) - x0) * ex + (np.asarray(y, float) - y0) * ey) / L2, 0.0, 1.0)
    z = float(spec["level"])
    return lambda x, y: np.full(np.shape(x), z)


def entries() -> list[dict]:
    """Each stretch of water the file names: {'name', 'water' (its polygon), 'region', 'pieces': [{'name', 'poly' (land
    only, inside the region), 'fn', 'spec'}], 'zone' (the pieces with their rim in the water)}."""
    from . import water
    cfg, out = config(), []
    if not cfg:
        return out
    stretches = water.load()
    for name, e in cfg.items():
        wname = e.get("water", name)                      # a long river is drawn in several entries, one per stretch
        region = Polygon(e["region"]).buffer(0)
        wet = [water.shape(o) for o in stretches if o.get("name") == wname]
        if not wet:
            print(f"quays: {FILE.name}: no stretch of water called {wname!r} in this area; left to the bank rule")
            continue
        wet = [w for w in wet if w.distance(region) < 50.0] or wet
        # and every other stretch of water the region reaches (a lock's chambers beside a basin): no piece covers water
        wet = shapely.union_all(wet + [water.shape(o) for o in stretches if o.get("name") != wname and water.shape(o).intersects(region)])
        wet = kerbed(wet, e)
        pieces, joins, taken = [], [], Polygon()
        for pname, spec in (e.get("pieces") or {}).items():
            if len(spec.get("ring") or []) < 3 or not (("level" in spec) ^ ("ramp" in spec and "levels" in spec)):
                raise SystemExit(f"{FILE.name}: {name}: {pname}: a piece needs a ring of three points or more and either a level or a ramp with its two levels")
            if spec.get("join"):                          # on the street's sheet, beyond the region (see joins)
                poly = Polygon(spec["ring"]).buffer(0).difference(wet)
                joins.append({"name": pname, "poly": poly, "fn": level_fn(spec), "spec": spec})
                continue
            poly = Polygon(spec["ring"]).buffer(0).intersection(region).difference(wet).difference(taken)   # the first piece written keeps what two share
            poly = shapely.union_all([p for p in getattr(poly, "geoms", [poly]) if p.geom_type == "Polygon" and p.area > 1.0] or [Polygon()])
            taken = taken.union(poly)
            pieces.append({"name": pname, "poly": poly, "fn": level_fn(spec), "spec": spec})
        land = shapely.union_all([p["poly"] for p in pieces] or [Polygon()])
        rim = land.buffer(RIM, join_style="mitre").intersection(wet).intersection(region)
        out.append({"name": name, "water": wet, "region": region, "pieces": pieces, "joins": joins,
                    "zone": shapely.union_all([land, rim]).intersection(region).buffer(0)})
    return out


PAVING = {"setts": 1, "flags": 2, "asphalt": 3, "concrete": 4, "gravel": 5}   # a piece's hard ground: its code in the ground's colour (look.ts)
COPING = 0.45      # m: the width of the stone coping along a kerb line
BOLLARD_IN = 0.35  # m in from the kerb line: where a mooring bollard stands
RAIL_IN = 0.2      # m in from the kerb line: where a railing stands on the coping
WET_OUT = 12.0     # m: inside its piece's ring, what lies this far right of a kerb line is water (the mapped water may stop short)


def _kerbs(e: dict):
    """The kerb lines of a stretch's pieces (raw config entry): [(line, ring, spec)]. A line has the land on its left."""
    out = []
    for spec in (e.get("pieces") or {}).values():
        k = spec.get("kerb") or []
        for line in (k if k and isinstance(k[0][0], list) else [k] if k else []):     # one line, or several
            if len(line) >= 2:
                out.append((LineString(line), Polygon(spec["ring"]).buffer(0), spec))
    return out


def _run_on(ln: LineString, ring, by: float = 40.0, near: float = 0.5) -> LineString:
    """`ln` run on straight by `by` metres past each of its ends that lies on `ring`'s border."""
    c = [np.asarray(p, float) for p in ln.coords]
    for i, j in ((0, 1), (-1, -2)):
        if ring.exterior.distance(shapely.Point(c[i])) < near:
            u = c[i] - c[j]
            c[i] = c[i] + u / max(float(np.hypot(*u)), 1e-9) * by
    return LineString(c)


def kerbed(geom, e: dict | None = None, clip=None):
    """Water with its edge on the kerb lines: inside a piece's ring, what lies left of its kerb line is land and what
    lies within WET_OUT right of it is water, so that the water's edge runs straight along the coping instead of on the
    mapped outline, even where the mapped water stops a few metres short of the coping (the Île Saint-Louis). `e`: one
    stretch's config entry; all of them if None. `clip`: applied to what was cut, alone."""
    ks = [k for e_ in ([e] if e is not None else config().values()) for k in _kerbs(e_)]
    if not ks or geom.is_empty:
        return geom
    # a kerb line that ends on its ring's border (where two pieces meet, on a cut across the quay) is run on straight past
    # that end: the buffers' ends are square to the line, and the corner of the ring between such an end and an oblique
    # border would be neither land nor water, but a sliver of quay standing out into the river
    ks = [(_run_on(ln, ring), ring, spec) for ln, ring, spec in ks]
    land = shapely.union_all([ring.intersection(ln.buffer(40.0, single_sided=True)) for ln, ring, _ in ks])
    wets = [ring.intersection(ln.buffer(-WET_OUT, single_sided=True)).difference(land) for ln, ring, _ in ks]
    wet = shapely.union_all(wets)
    # only the polygons the kerbs reach are cut, and in their place: the others are handed back as they came, so that
    # nothing of the water elsewhere (the river, a fountain) moves by a micrometre
    near = shapely.union_all([land, wet]).buffer(1.0)
    parts = list(getattr(geom, "geoms", [geom]))
    hit = [i for i, p in enumerate(parts) if p.intersects(near)]
    if not hit:
        return geom
    out = shapely.union_all([parts[i] for i in hit]).difference(land)
    # a kerb's strip of water goes to the water it borders, and to no other: the water beyond the kerb line (12 m of
    # it, inside its piece's ring) must be mostly this water's. Else a basin a lock away, cut by its own kerbs, takes
    # the river's strips as well, at its own level, and stands them a metre over the river along every flat quay.
    mine = [w for (ln, ring, _), w in zip(ks, wets)
            if (pr := ring.intersection(ln.buffer(-WET_OUT, single_sided=True))).area > 0 and pr.intersection(out).area > 0.5 * pr.area]
    if mine and out.intersects(shapely.union_all(mine).buffer(0.5)):
        # `clip` on what is added alone: the water it is added to was clipped already, and clipped again the whole
        # of a river would come back noded a hair differently far from any kerb
        add = shapely.union_all(mine)
        out = shapely.union_all([out, clip(add) if clip is not None else add])
    out = out if out.is_valid else out.buffer(0)
    new = [q for q in getattr(out, "geoms", [out]) if q.geom_type == "Polygon" and q.area > 1.0]
    new = [_like(q, [parts[i] for i in hit]) for q in new]
    res = [p for i, p in enumerate(parts) if i < hit[0] and i not in hit] + new + [p for i, p in enumerate(parts) if i > hit[0] and i not in hit]
    return (shapely.MultiPolygon(res) if len(res) != 1 else res[0]) if res else Polygon()


def _ring_like(ring, old):
    """`ring` (coordinates) started where `old` starts, or at the first of old's vertices it still has, and turned
    the same way round."""
    c = [tuple(v) for v in np.asarray(ring)[:-1]]
    o = [tuple(v) for v in np.asarray(old)[:-1]]
    if shapely.LinearRing(c).is_ccw != shapely.LinearRing(o).is_ccw:
        c = c[::-1]
    at = {v: i for i, v in enumerate(c)}
    k = next((at[v] for v in o if v in at), 0)
    c = c[k:] + c[:k]
    return c + [c[0]]


def _like(q, olds):
    """A polygon of water the kerbs cut, written as the polygon it was cut from: its outline and each of its islands
    starting at the same vertex and turned the same way, the islands in the same order. Far from the kerbs its
    vertices are the old ones; written so, the walls, parapets and booksellers' boxes along the rest of a river are
    drawn from the same lines as before, and do not move."""
    old = max(olds, key=lambda p: p.intersection(q).area)
    ext = _ring_like(q.exterior.coords, old.exterior.coords)
    holes, left = [], list(q.interiors)
    for oi in old.interiors:
        ov = set(map(tuple, np.asarray(oi.coords)))
        m = next((h for h in left if ov & set(map(tuple, np.asarray(h.coords)))), None)
        if m is not None:
            left.remove(m)
            holes.append(_ring_like(m.coords, oi.coords))
    holes += [list(h.coords) for h in left]
    return Polygon(ext, holes)


def marks() -> dict:
    """What the export draws on the pieces (Lambert-93): 'paving' [(polygon, code, angle byte)], the hard ground of a
    piece laid in its `paving`, its joints along the piece's long side; 'coping' [(strip, fn)], the stone along each
    kerb line; 'bollards' [(x, y, fn, kind)]: a mooring bollard every `bollards` metres along it, a service post (water
    and power for the boats) every `posts` metres; 'railing' [(line, fn)]: an iron railing on the coping (`railing: true`)."""
    out = {"paving": [], "coping": [], "bollards": [], "railing": []}
    cfg = config()
    for e in entries():
        for p in e["pieces"] + e["joins"]:
            kind = p["spec"].get("paving")
            if kind is None:
                continue
            if kind not in PAVING:
                raise SystemExit(f"{FILE.name}: {e['name']}: {p['name']}: paving {kind!r} is not one of {', '.join(PAVING)}")
            r = np.asarray(p["poly"].minimum_rotated_rectangle.exterior.coords) if not p["poly"].is_empty else np.zeros((5, 2))
            a, b = r[1] - r[0], r[2] - r[1]
            u = a if np.hypot(*a) >= np.hypot(*b) else b
            ang = float(np.degrees(np.arctan2(u[1], u[0]))) % 180.0
            out["paving"].append((p["poly"], PAVING[kind], int(round(ang / 180.0 * 254.0)) + 1))
        for ln, ring, spec in _kerbs(cfg.get(e["name"], {})):
            fn = level_fn(spec)
            strip = ln.buffer(COPING, single_sided=True, cap_style="flat").intersection(ring)
            out["coping"].append((strip, fn))
            if spec.get("railing"):                       # an iron railing on the coping, along the whole kerb line
                rail = ln.offset_curve(RAIL_IN).intersection(ring)
                if not rail.is_empty:
                    out["railing"].append((rail, fn))
            inner = ln.offset_curve(BOLLARD_IN)
            for key, kind, first in (("bollards", "bollard", 0.5), ("posts", "post", 0.0)):
                step = float(spec.get(key) or 0.0)
                for s_ in np.arange(step * first + (2.0 if kind == "post" else 0.0), inner.length, step) if step > 0 else []:
                    q = inner.interpolate(s_)
                    out["bollards"].append((q.x, q.y, fn, kind))
    return out


def joins():
    """The joins of every stretch the file names, as one shape (Lambert-93): the export counts them in the quays the
    walker stands on (collision.json, `low`), though they are drawn on the street's sheet."""
    return shapely.union_all([j["poly"] for e in entries() for j in e["joins"]] or [Polygon()])


def _grid_mask(poly, X, Y):
    return shapely.contains_xy(poly, X, Y) if not poly.is_empty else np.zeros(X.shape, bool)


def apply(d: dict, street0: dict, street: dict, lowd, low, figures: dict, returns, shut=None):
    """The flat rule over what terrain.banks drew (see the module's text). `street0`: the street sheet before the bank
    rule; `street`, `lowd`, `low`: the bank rule's street sheet, quays' sheet and zone; `shut`: the railway's zone,
    which the quays lose afterwards (terrain.ground). Returns them changed inside each region, and the figures."""
    es = entries()
    if not es or returns is None or not len(returns):
        return street, lowd, low, figures
    from . import terrain, water
    R = float(d["res"])
    bigs = [(water.shape(o), float(o["level"])) for o in water.load() if o["area_m2"] >= terrain.BIG_WATER]
    big = shapely.union_all([g_ for g_, _ in bigs] or [Polygon()])
    for e in es:
        region, zone = e["region"], e["zone"]
        low = _swap(low, region, zone)
        # the quays' sheet: each piece its own level, and round the pieces the level of the nearest (the export reads
        # the sheet on the corners of 7.5 m squares, some of which lie beyond a narrow quay)
        if lowd is None:
            x0, y0, x1, y1 = region.bounds
            r_ = 1.0
            nx_, ny_ = int(np.ceil((x1 - x0) / r_)) + 3, int(np.ceil((y1 - y0) / r_)) + 3
            lowd = {"z": np.zeros((ny_, nx_), np.float32), "x0": float(x0 - r_), "y0": float(y0 - r_), "res": r_}
        z, lr = lowd["z"].copy(), float(lowd["res"])
        joined = shapely.union_all([region] + [j["poly"] for j in e["joins"]])
        # and round the pieces, as far as a corner of the ground's squares can lie from them, wherever no other quay
        # lies: past the region's edge the bank rule's sheet would pull the ground at a piece's border down or up (a
        # landing open onto the street at its level got a wall along its edge)
        pieces_ = shapely.union_all([p["poly"] for p in e["pieces"]] or [Polygon()])
        # (not the railway's zone, which is no quay once terrain.ground has taken it out: the bank rule drew line 5's cutting
        # beside the Arsenal's lock side as a quay of its own, its corners kept its level, and the lock side's setts rose
        # up to it in a hump across the ground's last square)
        others_ = low.difference(region.buffer(0.5))
        if shut is not None and not shut.is_empty:
            others_ = others_.difference(shut)
        joined = shapely.union_all([joined, pieces_.buffer(SHEET_REACH, join_style="mitre").difference(others_.buffer(1.0))])
        x0, y0, x1, y1 = joined.bounds
        c0, c1 = max(0, int(np.floor((x0 - lowd["x0"]) / lr))), min(z.shape[1] - 1, int(np.ceil((x1 - lowd["x0"]) / lr)))
        r0, r1 = max(0, int(np.floor((y0 - lowd["y0"]) / lr))), min(z.shape[0] - 1, int(np.ceil((y1 - lowd["y0"]) / lr)))
        X, Y = np.meshgrid(lowd["x0"] + np.arange(c0, c1 + 1) * lr, lowd["y0"] + np.arange(r0, r1 + 1) * lr)
        val, known = np.zeros(X.shape), np.zeros(X.shape, bool)
        for p in e["pieces"] + e["joins"]:
            m = _grid_mask(p["poly"], X, Y) & ~known
            val[m], known = p["fn"](X[m], Y[m]), known | m
        if known.any():
            val = val[tuple(ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True))]
            inside = _grid_mask(joined, X, Y)
            sub = z[r0:r1 + 1, c0:c1 + 1]
            sub[inside] = val[inside]
            lowd = {**lowd, "z": z}
        near_ = [lv for g_, lv in bigs if g_.intersects(region.buffer(50.0))]
        street = _street(d, street0, street, region, low, big, returns, R, min(near_) + OVER_WATER if near_ else None)
        for j in e["joins"]:                              # a join: the street's sheet at the quays' level round it
            win, gx, gy = terrain._window(d, j["poly"].buffer(JOIN_REACH))
            m = shapely.contains_xy(j["poly"].buffer(JOIN_REACH), gx, gy)
            full = street["z"].copy()
            full[win] = np.where(m, j["fn"](gx, gy), full[win]).astype(full.dtype)
            street = {**street, "z": full}
    figures = {**figures, "lower_quays_m2": int(low.area), "flat": {e["name"]: len(e["pieces"]) for e in es}}
    return street, lowd, low, figures


def _swap(low, region, zone):
    """The bank rule's zone with what lies in `region` replaced by `zone`. The polygons that do not reach the region are
    kept as they are, in their place: rebuilt by an overlay, their rings start elsewhere, and every quay on the river
    is drawn again a hair differently."""
    parts = [p for p in getattr(low, "geoms", [low]) if not p.is_empty]
    hit = [i for i, p in enumerate(parts) if p.intersects(region)]
    new = shapely.union_all([*(parts[i].difference(region) for i in hit), zone]).buffer(0)
    new = [p for p in getattr(new, "geoms", [new]) if p.geom_type == "Polygon" and not p.is_empty]
    at = hit[0] if hit else len(parts)
    out = [p for i, p in enumerate(parts) if i < at and i not in hit] + new + [p for i, p in enumerate(parts) if i >= at and i not in hit]
    return shapely.MultiPolygon(out) if len(out) != 1 else out[0]


def _street(d, street0, street, region, low, big, returns, R, floor=None):
    """The street sheet inside `region` drawn again from the returns that are on no quay and not in the water (the bank
    rule's way, terrain.banks), blended into the bank rule's own over TAPER inside the region's edge. A block takes
    the upper quartile of its returns, not their mean, and none within FACE of a quay, so that the face of a quay wall
    does not pull the street down; nor any under `floor` (OVER_WATER over the water): where OpenStreetMap's water stops
    short of the wall the returns of the water's edge were taken for the street's, and in a region with no pieces (the
    Cité's south face) the street sank to the river beside the pont de l'Archevêché and the pont au Double."""
    from . import terrain
    win, gx, gy = terrain._window(d, region.buffer(terrain.BANK_FIX + 8.0))
    nr, nc = gx.shape
    k = max(1, int(round(R / terrain.BANK_RES)))
    res = R / k
    fx0, fy0, ny, nx = gx[0, 0] - R / 2, gy[0, 0] - R / 2, nr * k, nc * k
    g = returns[(returns[:, 0] >= fx0) & (returns[:, 0] < fx0 + nx * res) & (returns[:, 1] >= fy0) & (returns[:, 1] < fy0 + ny * res)]
    if not len(g):
        return street
    key = ((g[:, 1] - fy0) / res).astype(np.int64) * nx + ((g[:, 0] - fx0) / res).astype(np.int64)
    order = np.lexsort((g[:, 2], key))
    key, zs = key[order], g[order, 2]
    first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    count = np.diff(np.r_[first, len(key)])
    H = np.full(ny * nx, np.nan, np.float32)
    H[key[first]] = zs[first + count // 2]
    H = H.reshape(ny, nx)
    lowm = terrain._raster(low, fx0, fy0, res, nx, ny)
    wet = terrain._raster(big, fx0, fy0, res, nx, ny)
    # not the returns on a quay or in the water, nor those within FACE of a quay: the face of its wall, the top of its slope
    high = np.isfinite(H) & ~ndimage.binary_dilation(lowm, iterations=max(1, int(round(FACE / res)))) & ~wet
    if floor is not None:
        with np.errstate(invalid="ignore"):
            high &= H > floor
    blk = lambda a: a.reshape(nr, k, nc, k).transpose(0, 2, 1, 3).reshape(nr, nc, k * k)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            up = np.nanpercentile(blk(np.where(high, H, np.nan)), 75, axis=2)
    have = np.isfinite(up)
    if not have.any():
        return street
    up = terrain._nearest(np.where(have, up, 0.0), have)
    dist = ndimage.distance_transform_edt(~blk(lowm | wet).any(axis=2)) * R
    wgt = np.clip(1.0 - (dist - terrain.BANK_FIX) / 6.0, 0.0, 1.0)
    base = street0["z"][win].astype(np.float64)
    new = base + wgt * (up - base)
    inside = shapely.contains_xy(region, gx, gy)
    edge = np.asarray(shapely.distance(region.boundary, shapely.points(gx.ravel(), gy.ravel()))).reshape(gx.shape)
    tw = np.where(inside, np.clip(edge / TAPER, 0.0, 1.0), 0.0)
    full = street["z"].copy()
    full[win] = (full[win] + tw * (new - full[win])).astype(full.dtype)
    return {**street, "z": full}


# ---------------------------------------------------------------- looking at it

def measure(poly, fn, returns) -> dict:
    """The returns on a piece (INSET in from its borders) against its drawn level."""
    inner = poly.buffer(-INSET, join_style="mitre")
    if inner.is_empty:
        inner = poly
    x0, y0, x1, y1 = inner.bounds
    g = returns[(returns[:, 0] >= x0) & (returns[:, 0] <= x1) & (returns[:, 1] >= y0) & (returns[:, 1] <= y1)]
    g = g[shapely.contains_xy(inner, g[:, 0], g[:, 1])] if len(g) else g
    if len(g) < 10:
        return {"n": int(len(g))}
    dz = g[:, 2] - fn(g[:, 0], g[:, 1])
    q1, q2, q3 = np.percentile(g[:, 2], (25, 50, 75))
    return {"n": int(len(g)), "median": round(float(q2), 2), "iqr": round(float(q3 - q1), 2), "off_median": round(float(np.median(dz)), 2),
            "off_share": round(float(np.mean(np.abs(dz) > OFF)), 3), "g": g, "dz": dz}


def ramp_fit(spec: dict, g) -> tuple[float, float]:
    """The two levels a ramp's returns give: a straight line along its axis, read at its two ends."""
    (x0, y0), (x1, y1) = [tuple(map(float, p)) for p in spec["ramp"]]
    ex, ey = x1 - x0, y1 - y0
    f = np.clip(((g[:, 0] - x0) * ex + (g[:, 1] - y0) * ey) / max(ex * ex + ey * ey, 1e-9), 0.0, 1.0)
    A = np.column_stack([1.0 - f, f])
    sol, *_ = np.linalg.lstsq(A, g[:, 2], rcond=None)
    return round(float(sol[0]), 2), round(float(sol[1]), 2)


def show() -> None:
    from . import lidar
    pts = lidar.points()
    returns = pts["ground"] if pts is not None else None
    es = entries()
    if not es:
        print(f"quays: {FILE.name} names no stretch of water in this area: every quay is the bank rule's")
        return
    for e in es:
        print(f"{e['name']}: {len(e['pieces'])} piece(s), {e['zone'].difference(e['water']).area:.0f} m2 of quay inside a region of {e['region'].area:.0f} m2")
        for p in e["pieces"] + e["joins"]:
            spec, m = p["spec"], measure(p["poly"], p["fn"], returns) if returns is not None else {"n": 0}
            kind = f"level {float(spec['level']):.2f}" if "level" in spec else f"ramp {float(spec['levels'][0]):.2f} to {float(spec['levels'][1]):.2f}"
            line = f"  {p['name']}: {p['poly'].area:.0f} m2, {kind}" + (" (a join: on the street's sheet)" if spec.get("join") else "")
            if m.get("median") is not None:
                line += f"; {m['n']} returns on it, middle {m['median']:.2f}, half of them within {m['iqr']:.2f} m"
                line += f"; drawn {-m['off_median']:+.2f} m from their middle, {m['off_share']:.0%} of them more than {OFF} m off"
                if "ramp" in spec:
                    a, b = ramp_fit(spec, m["g"])
                    line += f"; the returns give {a:.2f} to {b:.2f}"
            else:
                line += f"; {m['n']} returns on it: not measured"
            print(line)
            for k in ("surface", "edges"):
                if spec.get(k):
                    print(f"      {k}: {spec[k]}")


def plan(names: list[str]) -> None:
    """A picture of the returns round each stretch named (all if none), with the pieces drawn on and their levels."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from . import lidar
    from .common import RAW_AREA
    returns = lidar.points()["ground"]
    out = RAW_AREA / "quays"
    out.mkdir(parents=True, exist_ok=True)
    for e in entries():
        if names and e["name"] not in names:
            continue
        x0, y0, x1, y1 = e["region"].bounds
        g = returns[(returns[:, 0] >= x0) & (returns[:, 0] <= x1) & (returns[:, 1] >= y0) & (returns[:, 1] <= y1)]
        g = g[shapely.contains_xy(e["region"], g[:, 0], g[:, 1])]
        lo = min(float(p["fn"](np.array([0.0]), np.array([0.0]))[0]) for p in e["pieces"]) - 0.5 if e["pieces"] else float(np.percentile(g[:, 2], 2))
        h = max(6.0, (y1 - y0) / (x1 - x0) * 6.0)
        fig, ax = plt.subplots(figsize=(10, min(h + 1, 40)))
        sc = ax.scatter(g[:, 0] - x0, g[:, 1] - y0, c=g[:, 2], s=0.4, cmap="turbo", vmin=lo, vmax=lo + 8.0)
        plt.colorbar(sc, ax=ax, fraction=0.03)
        for ring in [e["water"].exterior] if e["water"].geom_type == "Polygon" else [p.exterior for p in e["water"].geoms]:
            c = np.asarray(ring.coords)
            ax.plot(c[:, 0] - x0, c[:, 1] - y0, "w-", lw=1.2)
        for p in e["pieces"]:
            for q in getattr(p["poly"], "geoms", [p["poly"]]):
                c = np.asarray(q.exterior.coords)
                ax.plot(c[:, 0] - x0, c[:, 1] - y0, "k-", lw=1.4)
            pt = p["poly"].representative_point()
            ax.text(pt.x - x0, pt.y - y0, f"{p['name']}\n{float(p['fn'](np.array([pt.x]), np.array([pt.y]))[0]):.2f}", fontsize=7, ha="center")
        c = np.asarray(e["region"].exterior.coords)
        ax.plot(c[:, 0] - x0, c[:, 1] - y0, "m--", lw=1.0)
        ax.set_aspect("equal"); ax.grid(alpha=0.3)
        ax.set_title(f"{e['name']}: returns (m NGF), the pieces (black), the region (magenta); Lambert-93 from ({x0:.0f}, {y0:.0f})")
        f = out / f"{''.join(ch if ch.isalnum() else '_' for ch in e['name'])}.png"
        fig.tight_layout(); fig.savefig(f, dpi=70); plt.close(fig)
        print(f)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "plan":
        plan(sys.argv[2:])
    else:
        show()
