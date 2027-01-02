"""What a cell draws, cut into parts, each made by a rule that reads through the recording handle. This is the one
place that says what stands in a cell: nothing else in the pipeline draws one.

The drawing code is the export's (`export.add_building`, `add_tree`, ...); a rule calls it with what it reads. The cell
is its parts one after the other, in the order of CELL_PARTS: the order is part of what the file is, to the byte. Who
makes what and from what:

  part                 key            reads (each recorded with the digest of what it gave)
  bldg                 a building     its row (footprint, ground, height, period, profile, storeys, photo reading, doors and
                                      fronts by hand, landmark model, passage), its places numbered in its cell, the frame,
                                      the share of brick, and its cell's reach (the blocks' shape, the passages, the
                                      carriageway, the street names, the ground's heights round the cell's buildings)
  arcades, spread      a cell         the arcade runs / the solids of a landmark wider than a cell that stand in it
  trees, furniture     a cell         its trees / its furniture, the ground's heights in the cell
  life                 a cell         its street life, its places' numbers
  metro, play, boats, stairs, parks, rail, quaymarks, bank, ground, spans, pitches, kerbs
                       a cell         the cell's slice of what each draws, the heights
  deckrails            a cell         the parapets and railings drawn on a deck's bare walls (edges.py), the deck's heights
  (the graffiti are no longer in the cells: since main's 7ece496 they are a layer of their own, out/art/)
  glb                  a cell         every part of the cell: the mesh put together and packed (gltfpack)
  side                 a cell         the glb's entry and the parts' lists, and the cell's slice of what the side file says

`setup(state)` takes what the export's preparation left (export.area_ready, through prepare.py and capture.py).
"""
from __future__ import annotations

import json
import zlib
from types import SimpleNamespace

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

from .. import export as E
from . import core

S: dict = {}                      # the prepared layers, by the name export.area_ready gives them
VARIANT: dict = {"name": "main", "marks": {}, "meshes": {}}   # what the variant being built changes (variants.py)
_C: dict = {}                     # what is worked out once per process from S (indexes, places' numbers)
VERSION = {"bldg": 1, "arcades": 1, "spread": 1, "trees": 1, "furniture": 1, "life": 1, "metro": 1, "play": 1, "boats": 1, "stairs": 1,
           "parks": 1, "rail": 1, "quaymarks": 1, "bank": 1, "ground": 1, "spans": 1, "pitches": 1, "kerbs": 1, "deckrails": 1,
           "glb": 4, "side": 5}             # glb 4: main 7ece496 (no graffiti part, deck rails, shutter tags); side 5: swaps (collision, lit)
# the parts of a cell after its buildings, in the order they are put together
CELL_PARTS = ["arcades", "spread", "trees", "furniture", "life", "metro", "play", "boats", "stairs", "parks", "rail", "quaymarks", "bank",
              "deckrails", "ground", "spans", "pitches", "kerbs"]


def setup(state: dict) -> None:
    S.clear()
    S.update(state)
    _C.clear()


def load_variant(name: str) -> None:
    """What a named variant changes (variants.py): landmark records by id (a hand file of its own), meshes from another
    maker by building. Read by the sources `building` and `foreign`, so that only the parts that read them differ."""
    from . import variants
    VARIANT.clear()
    VARIANT.update({"name": name, "marks": {}, "meshes": {}})
    if name != "main":
        VARIANT.update(variants.overrides(name))


class Read:
    """What a source gives when the value itself has no digest (a function, a layer read by its cut): the value, and
    what stands for it in the record."""

    def __init__(self, value, basis):
        self.value = value
        self.cut_digest = core.digest(basis)


# ---------------------------------------------------------------- what the preparation gives, by place

def _rows() -> dict:
    if "rows" not in _C:
        b = S["b"]
        _C["rows"] = {r.bid: r for r in b.itertuples()}
        _C["by_cell"] = {}
        for r in b.itertuples():
            _C["by_cell"].setdefault((int(r.ix), int(r.iy)), []).append(r.bid)
    return _C["rows"]


def cell_bids(ix, iy) -> list:
    _rows()
    return _C["by_cell"].get((ix, iy), [])


def _loc(key):
    """The places of a cell numbered in it, from 1 (those of its fronts, of its terraces, and of the tables that stand in
    it), and the pieces they are numbered from."""
    if ("loc", key) not in _C:
        ix, iy = key
        pois, arc_at, arc_pois, life, stood = S["pois"], S["arc_at"], S["arc_pois"], S["life"], S["stood"]
        mine = [o for o in life if (o["ix"], o["iy"]) == key]
        here = stood.get(key, [])
        own = {q[4] for bid in cell_bids(ix, iy) for q in pois.get(bid, ()) if q[4]}
        own |= {q[4] for k in arc_at.get(key, ()) for q in arc_pois.get(k, ()) if q[4]}
        used = sorted(own | {o["row"] for o in mine if o.get("row")} | {row for _, row in here if row})
        _C[("loc", key)] = ({g: k + 1 for k, g in enumerate(used)}, used, own, mine, here)
    return _C[("loc", key)]


def _local_places(key, points):
    loc = _loc(key)[0]
    stock = S["stock"]
    return [(x, y, kind, name, loc.get(row, 0), *stock.get(row, ("", ""))) for x, y, kind, name, row in points]


def _heights_basis(x0, y0, x1, y1):
    """The drawn ground over a rectangle: each sheet's heights at the corners of the ground's squares (the ground is
    flat triangles on those squares, so the corners are all of it), and where each sheet is the one walked on."""
    ox, oy, SUB = S["ox"], S["oy"], E.SUB
    i0, i1 = int(np.floor((x0 - ox) / SUB)) - 1, int(np.ceil((x1 - ox) / SUB)) + 1
    j0, j1 = int(np.floor((y0 - oy) / SUB)) - 1, int(np.ceil((y1 - oy) / SUB)) + 1
    gx, gy = np.meshgrid(ox + np.arange(i0, i1 + 1) * SUB, oy + np.arange(j0, j1 + 1) * SUB)
    gx, gy = gx.ravel(), gy.ravel()
    clip = lambda g_: shapely.clip_by_rect(g_, x0, y0, x1, y1)
    return [np.asarray(S[f](gx, gy), float) for f in ("zstreet", "zbed", "zlow", "zfun", "zrim", "zmax", "zbank")] + [clip(S["zone"]), clip(S["quays"])]


@core.source("frame")
def _frame():
    return (S["ox"], S["oy"], S["z0"])


@core.source("brick_share")
def _brick():
    return S["brick_share"]


@core.source("building")
def _building(bid):
    """A building's row and all the export knows of it."""
    r = _rows()[bid]
    g = S
    mark, height = g["marks"].get(bid), float(r.height)
    if bid.startswith("landmark:") and bid.split(":")[1] in VARIANT["marks"]:       # a landmark's hand file of a variant
        lm = VARIANT["marks"][bid.split(":")[1]]
        height = float(E.landmarks.top(lm))
        mark = lm if mark is not None else None
    ns = SimpleNamespace(bid=r.bid, geometry=r.geometry, ground_z=float(r.ground_z), height=height, ix=int(r.ix), iy=int(r.iy),
                         era=g["era_of"].get(bid, 0), profile=g["profiles"].get(bid), levels=g["levels"].get(bid), read=g["read_fronts"].get(bid),
                         doors=g["hand_doors"].get(bid, ()), hand=g["hand_fronts"].get(bid), mark=mark, spread=bid in g["spread"],
                         church=bool(E.CHURCH) and bid == E.church.BID, clear=g["passage_clear"].get(bid), gables=g["gables"].get(bid, ()))
    return Read(ns, [ns.bid, ns.geometry, ns.ground_z, ns.height, ns.ix, ns.iy, ns.era, ns.profile, ns.levels, ns.read, ns.doors, ns.hand, ns.mark,
                     ns.spread, ns.church, ns.clear, ns.gables])


@core.source("places_of")
def _places_of(ix, iy, bid):
    pois = S["pois"]
    return _local_places((ix, iy), pois[bid]) if bid in pois else None


@core.source("cells_all")
def _cells_all():
    return sorted(S["cells"])


@core.source("reach")
def _reach(ix, iy):
    """What the buildings of a cell read round them, cut to the ground they stand on: the blocks' shape, the passages, the
    carriageway, the lower quays, the railway's zone, the levelled water, the street names within 45 m, the districts,
    the ground's heights. The value is the whole layers (the drawing code takes them whole)."""
    if ("reach", ix, iy) not in _C:
        box = S["cells"][(ix, iy)]
        x0, y0, x1, y1 = box.bounds
        rows = _rows()
        for bid in cell_bids(ix, iy):
            bx = rows[bid].geometry.bounds
            x0, y0, x1, y1 = min(x0, bx[0] - 10), min(y0, bx[1] - 10), max(x1, bx[2] + 10), max(y1, bx[3] + 10)
        x0, y0, x1, y1 = x0 - 4, y0 - 4, x1 + 4, y1 + 4
        clip = lambda g_: shapely.clip_by_rect(g_, x0, y0, x1, y1)
        basis = [[clip(g_) for g_ in S["shape"]], clip(S["cut"]), clip(S["roadway"]), clip(S["bank_low"]), clip(S["zone"]), clip(S["quays"]), clip(S["levelled"])]
        st_tree, st_lines, st_names, st_arr = E._named_streets()
        if st_tree is not None:
            basis.append([(st_lines[int(k)], st_names[int(k)]) for k in sorted(st_tree.query(shapely.box(x0 - 45, y0 - 45, x1 + 45, y1 + 45)))])
        basis.append(st_arr)
        basis += _heights_basis(x0, y0, x1, y1)
        _C[("reach", ix, iy)] = core.digest(basis)
    r = Read(None, None)
    r.value, r.cut_digest = SimpleNamespace(shape=S["shape"], cut=S["cut"], zfun=S["zfun"]), _C[("reach", ix, iy)]
    return r


@core.source("heights")
def _heights(x0, y0, x1, y1):
    r = Read(None, None)
    r.value = SimpleNamespace(**{f: S[f] for f in ("zstreet", "zbed", "zlow", "zfun", "zrim", "zmax", "zbank")})
    r.cut_digest = core.digest(_heights_basis(x0, y0, x1, y1))
    return r


def _box(ix, iy):
    return S["cells"][(ix, iy)]


def cell_heights(ctx, ix, iy, margin=4.0):
    x0, y0, x1, y1 = _box(ix, iy).bounds
    return ctx.read("heights", round(x0 - margin, 3), round(y0 - margin, 3), round(x1 + margin, 3), round(y1 + margin, 3)).value


# ---------------------------------------------------------------- a part's output: its mesh and what the side file takes of it

class Capture:
    """What a part adds to the export's tallies and lists, to the hand fronts' solids, and its own seats, posts, solids."""

    def __enter__(self):
        self.was = {k: dict(v) for k, v in E.TALLY.items()}, {k: len(v) for k, v in E.LISTS.items()}
        self.solids0 = len(E.shopfronts.SOLIDS)
        self.seats, self.posts, self.solids = [], [], []
        return self

    def __exit__(self, *a):
        self.tally = {k: {kk: int(v[kk]) - int(self.was[0][k].get(kk, 0)) for kk in v} for k, v in E.TALLY.items()}
        self.lists = {k: [list(x) if isinstance(x, tuple) else x for x in E.LISTS[k][self.was[1][k]:]] for k in E.LISTS}
        self.solids = [*E.shopfronts.SOLIDS[self.solids0:], *self.solids]
        del E.shopfronts.SOLIDS[self.solids0:]


def pack(m, cap: Capture | None = None, extra: dict | None = None) -> dict:
    arrays = m.arrays() if m.n else None
    out = {"n": int(m.n), "arrays": [np.ascontiguousarray(a) for a in arrays] if arrays else None}
    if cap is not None:
        out.update(tally={k: {kk: d for kk, d in v.items() if d} for k, v in cap.tally.items() if any(v.values())},
                   lists={k: v for k, v in cap.lists.items() if v}, seats=cap.seats, posts=cap.posts,
                   solids=[shapely.to_wkb(p) for p in cap.solids])
    if extra:
        out.update(extra)
    return out


def _seat_fn(cap):
    ox, oy = S["ox"], S["oy"]

    def seat(p, face, height, row, covered, toward):
        # centre of the seat (including raised decks and high stools), facing, the place's number in the cell
        # (-1 for a bench), shelter, and which side the table or companion is on (+1 left)
        cap.seats.append([round(p[0] - ox, 2), round(p[1] - oy, 2), round(height, 2), round(np.degrees(np.arctan2(face[1], face[0])), 1), row, int(covered), toward])
    return seat


# ---------------------------------------------------------------- the parts

@core.rule("bldg", version=VERSION["bldg"])
def bldg(ctx, bid):
    """One building (or a landmark's footprint, or the church)."""
    r = ctx.read("building", bid).value
    ox, oy, z0 = ctx.read("frame")
    rc = ctx.read("reach", r.ix, r.iy).value
    zfun, shape, cut = rc.zfun, rc.shape, rc.cut
    placed = ctx.read("places_of", r.ix, r.iy, bid)
    m = E.Mesh()
    with Capture() as cap:
        ring = np.asarray(r.geometry.exterior.coords)
        zs = zfun(ring[:, 0], ring[:, 1])
        g = r.ground_z - z0
        hsh = zlib.crc32(r.bid.encode())
        era, second = r.era, (hsh >> 8) & 255
        if era and not r.bid.startswith("landmark:"):
            pr = r.profile
            st = E._storeys(r.levels, pr[0] if pr else r.height, pr[2] - pr[0] if pr else 0.0)
            second = (second & 15) | (st << 4)
            E.STOREYS["from_the_register" if st else "by_rule"] += 1
        first = hsh & 255
        if era and r.read is not None:                    # what the fronts step read from photographs picks the period's variant
            first = E.fronts.first_byte(first, era, r.read)
            E.READ_FRONTS["read"] += 1
        # not read: brick as often as the read fronts of its period
        elif not r.bid.startswith("landmark:") and era in (bs := ctx.read("brick_share")):
            first = E.fronts.first_byte(first, era, E.fronts.by_share(first, second, bs[era]))
            E.READ_FRONTS["brick_by_share"] += 1
        hs, low = (first, second, era), float(min(zs.min(), g)) - 0.5
        if r.church:
            E.church.add(m, g, low, E.CLASS_WALL, E.CLASS_ROOF, E._triangulate, E._runs)
            cells = S["cells"]
            ctx.read("cells_all")
            # its east end lies beyond the last cell: a plain apron of paving goes with the church itself
            apron = E.church.footprint().buffer(E.CHURCH_APRON).difference(shapely.union_all(list(cells.values()))).difference(E.church.footprint().buffer(-0.5))
            if not apron.is_empty:
                ax, ay = apron.bounds[:2]
                E.add_surface(m, apron, shapely.box(ax, ay, ax + E.CELL, ay + E.CELL), E.CLASS_PAVEMENT, E.KERB, zfun)
        elif r.bid.startswith("landmark:"):
            if r.mark is not None and not r.spread:
                E.landmarks.add(m, r.mark, g, low, E.CLASS_WALL, E.CLASS_ROOF, E._triangulate, E._runs, hs[:2])
        else:
            prof = [g + v for v in r.profile] if r.profile is not None else None
            for gb in r.gables:
                E.add_gable(m, gb, prof[0] if prof else g + r.height, g, hs, zfun)
            if not r.geometry.intersects(cut):
                E.add_building(m, r.geometry, low, g, g + r.height, hs, prof=prof, shape=shape, pois=placed, zfun=zfun, doors=r.doors, hand=r.hand)
            else:                                         # a passage runs through: the building stands either side of it and bridges it above head height
                for p in E._polys(r.geometry.difference(cut)):
                    E.add_building(m, p, low, g, g + r.height, hs, prof=prof, shape=shape, pois=placed, zfun=zfun, doors=r.doors, hand=r.hand)
                clear = float(zs.max()) + (r.clear if r.clear is not None else E.PASSAGE_CLEARANCE)
                if (prof[0] if prof else g + r.height) > clear + 0.5:
                    for p in E._polys(r.geometry.intersection(cut)):
                        E.add_building(m, p, clear, g, g + r.height, hs, soffit=True, prof=prof, shape=shape)
    return pack(m, cap, {"rings": [{"id": r.bid, "rings": _rings(p.simplify(0.05), ox, oy)}
                                   for p in (E._polys(r.geometry.difference(cut)) if r.geometry.intersects(cut) else [r.geometry])]})


def _rings(p, ox, oy):
    p = E.orient(p, 1.0)
    return [[[round(x - ox, 2), round(y - oy, 2)] for x, y in np.asarray(r.coords)[:-1]] for r in [p.exterior, *p.interiors]]


@core.source("arcades_of")
def _arcades_of(ix, iy):
    key = (ix, iy)
    return [(k, S["arc"][k], _local_places(key, S["arc_pois"].get(k, ()))) for k in S["arc_at"].get(key, ())]


@core.rule("arcades", version=VERSION["arcades"])
def arcades(ctx, key):
    """The fronts under the arcades of a hand model."""
    ox, oy, z0 = ctx.read("frame")
    m = E.Mesh()
    with Capture() as cap:
        for k, run, places in ctx.read("arcades_of", *key):
            E.add_arcade(m, run, places, z0)
    return pack(m, cap)


@core.source("spread_of")
def _spread_of(ix, iy):
    return [(bid, S["marks"][bid], S["spread_low"][bid], sorted(by[(ix, iy)])) for bid, by in S["spread"].items() if (ix, iy) in by]


@core.rule("spread", version=VERSION["spread"])
def spread(ctx, key):
    """A landmark wider than a cell: each cell holds the solids that stand in it."""
    ox, oy, z0 = ctx.read("frame")
    m = E.Mesh()
    with Capture() as cap:
        for bid, lm, low, only in ctx.read("spread_of", *key):
            hsh = zlib.crc32(bid.encode())
            E.landmarks.add(m, lm, lm["ground"] - z0, low, E.CLASS_WALL, E.CLASS_ROOF, E._triangulate, E._runs, (hsh & 255, (hsh >> 8) & 255),
                            only=S["spread"][bid][key])
    return pack(m, cap)


@core.source("trees_of")
def _trees_of(ix, iy):
    tr = S["tr"]
    t = tr[(tr.ix == ix) & (tr.iy == iy)]
    return [(r.idbase, r.geometry, r.height, r.crown_r, r.crown_base, r.trunk_r) for r in t.itertuples()]


@core.rule("trees", version=VERSION["trees"])
def trees(ctx, key):
    zfun = cell_heights(ctx, *key).zfun
    ox, oy, z0 = ctx.read("frame")
    rows = ctx.read("trees_of", *key)
    m = E.Mesh()
    with Capture() as cap:
        for idbase, geom, height, crown_r, crown_base, trunk_r in rows:
            hsh = zlib.crc32(str(idbase).encode())
            E.add_tree(m, geom.x, geom.y, float(zfun(geom.x, geom.y)) + E.KERB, height, crown_r, crown_base, trunk_r, (hsh & 255, (hsh >> 8) & 255))
    # x, y, trunk and crown radius; then the crown's base and the tree's top over its ground, for the sun's shadows (shade.py)
    return pack(m, cap, {"trees": [[round(geom.x - ox, 2), round(geom.y - oy, 2), round(trunk_r, 2), round(crown_r, 1), round(crown_base, 1), round(height, 1)]
                                   for _, geom, height, crown_r, crown_base, trunk_r in rows]})


@core.source("furniture_of")
def _furniture_of(ix, iy):
    fu = S["fu"]
    f = fu[(fu.ix == ix) & (fu.iy == iy)]
    return [(r.fid, r.kind, r.geometry, r.z, r.height, r.radius, r.road_dx, r.road_dy) for r in f.itertuples()]


@core.rule("furniture", version=VERSION["furniture"])
def furniture(ctx, key):
    ox, oy, z0 = ctx.read("frame")
    m = E.Mesh()
    with Capture() as cap:
        seat = _seat_fn(cap)
        for fid, kind, geom, z, height, radius, rdx, rdy in ctx.read("furniture_of", *key):
            hsh = zlib.crc32(f"f{fid}".encode())
            E.add_furniture(m, kind, geom, float(z), height, radius, (rdx, rdy), (hsh & 255, (hsh >> 8) & 255), seat)
            if kind == "lamp":                            # a tall mast holds its light 1.3 m out over the carriageway
                arm = np.array([rdx, rdy], float)
                arm = arm / max(np.hypot(*arm), 1e-6) * (1.3 if height > 5.0 else 0.0)
                E.LIGHTS.append([geom.x + arm[0], geom.y + arm[1], height])
            for sol in E.furniture_solids(kind, geom, radius, (rdx, rdy)):
                if sol[0] == "post":
                    cap.posts.append([round(sol[1] - ox, 2), round(sol[2] - oy, 2), round(sol[3], 2)])
                elif not sol[1].is_empty:
                    cap.solids.append(sol[1])
    return pack(m, cap)


@core.source("life_of")
def _life_of(ix, iy):
    loc, used, own, mine, here = _loc((ix, iy))
    return [({**o, "row": loc.get(o["row"], 0)} if o.get("row") else o) for o in mine]


@core.rule("life", version=VERSION["life"])
def life(ctx, key):
    m = E.Mesh()
    with Capture() as cap:
        seat = _seat_fn(cap)
        for o in ctx.read("life_of", *key):           # the row read is already the place's number in the cell
            E.streetlife.add(m, o, o["z"], (o["row"], E.TIMED_OUT) if o.get("row") else None, seat)
    return pack(m, cap)


@core.source("metro_of")
def _metro_of(ix, iy):
    box = _box(ix, iy)
    return [(k, e) for k, e in enumerate(S["entrances"]) if box.contains(shapely.Point(e["top"]))]


@core.rule("metro", version=VERSION["metro"])
def metro(ctx, key):
    zfun = cell_heights(ctx, *key).zfun
    m = E.Mesh()
    with Capture() as cap:
        for k, e in ctx.read("metro_of", *key):
            hsh = zlib.crc32(f"m{k}".encode())
            E.add_metro(m, e, float(zfun(*e["top"])) + E.KERB, (hsh & 255, (hsh >> 8) & 255))
    return pack(m, cap)


@core.source("play_of")
def _play_of(ix, iy):
    box = _box(ix, iy)
    return [o_ for o_ in S["play_rows"] if box.contains(shapely.Point(o_["c"]))]


@core.rule("play", version=VERSION["play"])
def play(ctx, key):
    zfun = cell_heights(ctx, *key).zfun
    m = E.Mesh()
    with Capture() as cap:
        for o_ in ctx.read("play_of", *key):
            E.playgrounds.add(m, o_, float(zfun(*o_["c"])) + E.KERB)
    return pack(m, cap)


@core.source("boats_of")
def _boats_of(ix, iy):
    box = _box(ix, iy)
    return [o_ for o_ in S["boat_rows"] if box.contains(shapely.Point(o_["c"]))]


@core.rule("boats", version=VERSION["boats"])
def boats(ctx, key):
    ox, oy, z0 = ctx.read("frame")
    m = E.Mesh()
    with Capture() as cap:
        for o_ in ctx.read("boats_of", *key):
            E.boats.add(m, o_, o_["level"] - z0)
    return pack(m, cap)


@core.source("stairs_of")
def _stairs_of(ix, iy):
    return [(st, S["stair_z"][st["row"]["id"]], S["stair_shapes"][st["row"]["id"]]) for st in S["stair_at"].get((ix, iy), [])]


@core.rule("stairs", version=VERSION["stairs"])
def stairs(ctx, key):
    rows = ctx.read("stairs_of", *key)
    m = E.Mesh()
    with Capture() as cap:
        for st, (zt, zf), shp in rows:
            hz = ctx.read("heights", *[round(v, 3) for v in shp["whole"].bounds]).value
            sh_ = zlib.crc32(f"stairs{st['row']['id']}".encode())
            under_ = np.asarray(shp["whole"].exterior.coords)
            E.stairs.add(m, st["row"], zt, zf, min(zf, float(hz.zlow(under_[:, 0], under_[:, 1]).min()) + E.KERB) - 0.4, (sh_ & 255, (sh_ >> 8) & 255))
    return pack(m, cap)


@core.source("parks_of")
def _parks_of(ix, iy):
    box, quays = _box(ix, iy), S["quays"]
    out = []
    for k_, p_ in enumerate(S["park_rows"]):
        fence = [LineString(f).intersection(box) for f in p_["fence"]]
        hedge = [(j_, h) for j_, h in enumerate(p_["hedge"]) if box.contains(Polygon(h).buffer(0).representative_point())]
        gate = [(g_[e], e) for g_ in p_["gates"] for e in ("a", "b") if box.contains(shapely.Point(g_[e]))]
        if any(not f.is_empty for f in fence) or hedge or gate:
            # (a railing over a lower quay is decided on the whole park: its ring and its whole fence lines are read then)
            whole = (p_["ring"], p_["fence"], quays.intersection(shapely.union_all([LineString(f) for f in p_["fence"]] or [LineString()]).buffer(2.0))) \
                if not quays.is_empty and any(LineString(f).intersects(quays) for f in p_["fence"]) else None
            out.append((k_, p_, whole))
    return Read(out, [(k_, bool(p_.get("low", False)), [LineString(f).intersection(box) for f in p_["fence"]],
                       [(j_, h) for j_, h in enumerate(p_["hedge"]) if box.contains(Polygon(h).buffer(0).representative_point())],
                       [(g_[e], e) for g_ in p_["gates"] for e in ("a", "b") if box.contains(shapely.Point(g_[e]))], whole) for k_, p_, whole in out])


@core.rule("parks", version=VERSION["parks"])
def parks(ctx, key):
    box = _box(*key)
    hz = cell_heights(ctx, *key, margin=6.0)
    zfun, zstreet = hz.zfun, hz.zstreet
    quays = S["quays"]
    m = E.Mesh()
    with Capture() as cap:
        for k_, p_, _ in ctx.read("parks_of", *key).value:
            ph = zlib.crc32(f"park{k_}".encode())
            ph = (ph & 255, (ph >> 8) & 255)
            for f in p_["fence"]:
                # a garden on a quay wall's top (the square Barye) has its railing over the wall's foot, in plan where the
                # lower quay's sheet begins: it stands on the street's sheet unless the garden's own ground beside it is quay
                # (decided part by part, each part of the railing over the quays as a whole, whatever cells it crosses: a
                # railing that only touches the quays keeps the ground it stands on)
                fl_ = LineString(f)
                parts_ = [(ln_, zfun) for ln_ in E._each_line(fl_.intersection(box))]
                if not quays.is_empty and fl_.intersects(quays):
                    ring_ = Polygon(p_["ring"]).buffer(0)
                    up_ = [q_ for q_ in E._each_line(fl_.intersection(quays))
                           if (in_ := q_.buffer(1.5).intersection(ring_)).area > 0 and in_.intersection(quays).area < 0.5 * in_.area]
                    if up_:
                        up_ = shapely.union_all(up_)
                        parts_ = [(q_, zfun) for q_ in E._each_line(fl_.difference(up_).intersection(box))] \
                                 + [(q_, zstreet) for q_ in E._each_line(up_.intersection(box))]
                for ln, zf_ in parts_:
                    if ln.length > 0.2:
                        E.add_park_fence(m, ln, zf_, ph, low=p_.get("low", False))
            for j_, h in enumerate(p_["hedge"]):
                hp = Polygon(h).buffer(0)
                c_ = hp.representative_point()
                if box.contains(c_) and not hp.is_empty:
                    hzz = float(zfun(c_.x, c_.y)) + E.KERB
                    if p_.get("low"):      # shrubs, not a clipped hedge: clumps of their own size, most of them above the railing
                        rng_ = np.random.default_rng(zlib.crc32(f"shrub{k_},{j_}".encode()))
                        E.add_slab(m, hp.simplify(0.08), hzz - 0.3, hzz + 0.45, (E.CLASS_TREE, ph[0], ph[1], E.PLANTING))
                        edge_, x0_, y0_, x1_, y1_ = LineString(p_["ring"]), *hp.bounds
                        for iy_, gy_ in enumerate(np.arange(y0_ + 0.5, y1_, E.SHRUB_STEP * 0.87)):
                            for gx_ in np.arange(x0_ + 0.5 + (E.SHRUB_STEP / 2 if iy_ % 2 else 0.0), x1_, E.SHRUB_STEP):
                                q_ = shapely.Point(gx_ + rng_.uniform(-0.3, 0.3), gy_ + rng_.uniform(-0.3, 0.3))
                                if hp.contains(q_):
                                    r_ = min(rng_.uniform(0.95, 1.45), max(0.5, edge_.distance(q_) - 0.08))
                                    E.add_shrub(m, q_.x, q_.y, float(zfun(q_.x, q_.y)) + E.KERB, r_, rng_.uniform(1.25, 2.3) * min(1.0, 0.55 + r_ / 2.0),
                                                (E.CLASS_TREE, ph[0], (ph[1] + int(rng_.integers(0, 110))) % 256, E.PLANTING), rng_)
                        continue
                    E.add_slab(m, hp.buffer(-0.12).simplify(0.05), hzz - 0.3, hzz + E.HEDGE_H - 0.12, (E.CLASS_TREE, ph[0], (ph[1] + 40) % 256, E.PLANTING))
                    E.add_slab(m, hp.simplify(0.05), hzz - 0.3, hzz + E.HEDGE_H - 0.3, (E.CLASS_TREE, ph[0], ph[1], E.PLANTING))
            for g_ in p_["gates"]:
                for e in ("a", "b"):
                    if box.contains(shapely.Point(g_[e])):
                        gz = float(zfun(*g_[e])) + E.KERB
                        if p_.get("low"):  # a low railing's gate hangs on an iron post, not between stone piers
                            E.add_prism(m, g_[e][0], g_[e][1], 0.05, gz - 0.2, gz + E.LOW_POST, 4, (E.CLASS_TREE, ph[0], ph[1], E.PARK_GREEN))
                            continue
                        E.add_slab(m, shapely.Point(g_[e]).buffer(0.2, quad_segs=1), gz - 0.3, gz + E.PIER_H, (E.CLASS_TREE, ph[0], ph[1], E.PALE))
                        E.add_slab(m, shapely.Point(g_[e]).buffer(0.26, quad_segs=1), gz + E.PIER_H, gz + E.PIER_H + 0.1, (E.CLASS_TREE, ph[0], ph[1], E.PALE), bottom=True)
    return pack(m, cap)


@core.source("rail_of")
def _rail_of(ix, iy):
    box = _box(ix, iy)
    if not box.intersects(S["rail_near"]):
        return None
    g = S
    return ([g_.intersection(box) for g_ in (g["rail_tracks"], g["rail_fences"], g["rail_walls"], g["rail_parapets"], g["rail_faces"], g["rail_mouths"])],
            [q for q in g["rail_piers"] if box.contains(shapely.Point(q[0], q[1]))], [p.intersection(box) for p in g["rail_platforms"]])


@core.rule("rail", version=VERSION["rail"])
def rail(ctx, key):
    ix, iy = key
    box = _box(ix, iy)
    m = E.Mesh()
    sl = ctx.read("rail_of", ix, iy)
    with Capture() as cap:
        if sl is not None:
            ox, oy, z0 = ctx.read("frame")
            hz = cell_heights(ctx, ix, iy, margin=2.0)
            g = S
            rh = zlib.crc32(f"rail{ix},{iy}".encode())
            rh = (rh & 255, (rh >> 8) & 255)
            for ln in E._each_line(g["rail_tracks"].intersection(box)):
                E.add_track(m, ln, hz.zbed, rh)
            for ln in E._each_line(g["rail_fences"].intersection(box)):
                E.add_fence(m, ln, hz.zrim, rh)
            for ln in E._each_line(g["rail_walls"].intersection(box)):
                E.add_fence(m, ln, hz.zrim, rh, wall=True)
            for ln in E._each_line(g["rail_parapets"].intersection(box)):
                E.add_fence(m, ln, hz.zmax, rh, wall=True, high=E.RIM_H)
            for ln in E._each_line(g["rail_faces"].intersection(box)):
                E.add_retaining(m, ln, hz.zbed, hz.zstreet, ox, oy, rh)
            for ln in E._each_line(g["rail_mouths"].intersection(box)):
                E.add_mouth(m, ln, hz.zbed, hz.zstreet, g["zone"], rh)
            for px, py, turn in g["rail_piers"]:
                if box.contains(shapely.Point(px, py)):
                    pier = shapely.affinity.rotate(shapely.box(px - E.PIER_W / 2, py - E.PIER_W / 2, px + E.PIER_W / 2, py + E.PIER_W / 2), turn, origin=(px, py))
                    E.add_slab(m, pier, float(hz.zbed(px, py)) - 0.25, float(hz.zmax(px, py)) + E.KERB + E.RIM_H + 0.15, (E.CLASS_TREE, rh[0], rh[1], E.PALE))
            for p in g["rail_platforms"]:
                E.add_platform(m, p, box, hz.zbed, rh)
    return pack(m, cap)


@core.source("quaymarks_of")
def _quaymarks_of(ix, iy):
    box, qm = _box(ix, iy), S["quay_marks"]
    basis = ([(st_.intersection(box), [float(v_) for v_ in fn_(np.array(st_.bounds)[[0, 2, 0, 2]], np.array(st_.bounds)[[1, 1, 3, 3]])])
              for st_, fn_ in qm["coping"] if st_.intersects(box)],
             [(bx_, by_, float(fn_(np.array([bx_]), np.array([by_]))[0]), k_) for bx_, by_, fn_, k_ in qm["bollards"] if box.contains(shapely.Point(bx_, by_))],
             [(rl_.intersection(box), [float(v_) for v_ in fn_(np.array(rl_.bounds)[[0, 2]], np.array(rl_.bounds)[[1, 3]])]) for rl_, fn_ in qm["railing"] if rl_.intersects(box)])
    return Read(qm, basis)


@core.rule("quaymarks", version=VERSION["quaymarks"])
def quaymarks(ctx, key):
    """The stone coping along a kerb line, a hand's breadth proud of the quay, the bollards on it and its iron railing
    (quays.marks)."""
    box = _box(*key)
    qm = ctx.read("quaymarks_of", *key).value
    ox, oy, z0 = ctx.read("frame")
    m = E.Mesh()
    with Capture() as cap:
        for strip, fn_ in qm["coping"]:
            for p_ in E._polys(strip.intersection(box)):
                for q_ in E._polys(shapely.intersection(p_, shapely.MultiPolygon([shapely.box(x_, y_, x_ + 2.0, y_ + 2.0)
                                                                               for x_ in np.arange(p_.bounds[0], p_.bounds[2], 2.0)
                                                                               for y_ in np.arange(p_.bounds[1], p_.bounds[3], 2.0)]))):
                    c_ = q_.representative_point()
                    zc = float(fn_(np.array([c_.x]), np.array([c_.y]))[0]) - z0 + E.KERB
                    E.add_slab(m, q_, zc - 0.3, zc + 0.06, (E.CLASS_KERB, 0, 0, 255))
        for bx_, by_, fn_, kind_ in qm["bollards"]:
            if box.contains(shapely.Point(bx_, by_)):
                zc = float(fn_(np.array([bx_]), np.array([by_]))[0]) - z0 + E.KERB + 0.06
                if kind_ == "bollard":                    # cast iron, black: a waisted post and its cap
                    E.add_prism(m, bx_, by_, 0.11, zc, zc + 0.42, 8, (E.CLASS_TREE, 9, 9, E.DARK), taper=0.8)
                    E.add_prism(m, bx_, by_, 0.15, zc + 0.42, zc + 0.48, 8, (E.CLASS_TREE, 9, 9, E.DARK))
                else:                                     # a service post, painted pale green, with a darker cap
                    E.add_prism(m, bx_, by_, 0.13, zc, zc + 1.05, 8, (E.CLASS_TREE, 9, 9, E.METAL))
                    E.add_prism(m, bx_, by_, 0.16, zc + 1.05, zc + 1.15, 8, (E.CLASS_TREE, 9, 9, E.DARK))
        for rl_, fn_ in qm["railing"]:
            for ln in E._each_line(rl_.intersection(box)):
                E.add_fence(m, ln, lambda x, y, fn_=fn_: fn_(x, y) - z0 + 0.06, (7, 7))
    return pack(m, cap)


@core.source("bank_of")
def _bank_of(ix, iy):
    box, g = _box(ix, iy), S
    if g["bank_parapets"].is_empty or not box.intersects(g["bank_parapets"]):
        return None
    return (g["bank_parapets"].intersection(box), g["bank_shore"].intersection(box.buffer(1.0)), g["bank_shore"].intersection(box),
            g["bank_faces"].intersection(box), [o_ for o_ in g["book_rows"] if box.contains(shapely.Point(o_["p"]))])


@core.rule("bank", version=VERSION["bank"])
def bank(ctx, key):
    ix, iy = key
    box = _box(ix, iy)
    sl = ctx.read("bank_of", ix, iy)
    m = E.Mesh()
    with Capture() as cap:
        if sl is not None:
            ox, oy, z0 = ctx.read("frame")
            hz = cell_heights(ctx, ix, iy, margin=2.0)
            g = S
            bh = zlib.crc32(f"bank{ix},{iy}".encode())
            shore_here = g["bank_shore"].intersection(box.buffer(1.0)).buffer(0.1)
            bh = (bh & 255, (bh >> 8) & 255)
            # (each line as it lies in this cell, turned its own way round: its panels then depend on nothing beyond the
            # cell, and a wall changed a kilometre down the river does not shift them here)
            for ln in E._each_line(shapely.normalize(E._lines_each(g["bank_parapets"], lambda l_: l_.intersection(box).difference(shore_here)))):
                E.add_fence(m, ln, hz.zbank, bh, wall=True, high=E.RIM_H)
            for ln in E._each_line(shapely.normalize(E._lines_each(g["bank_shore"], lambda l_: l_.intersection(box)))):   # straight over the water: the street's own level
                E.add_fence(m, ln, hz.zstreet, bh, wall=True, high=E.RIM_H)
            for ln in E._each_line(shapely.normalize(E._lines_each(g["bank_faces"], lambda l_: l_.intersection(box)))):
                E.add_retaining(m, ln, hz.zlow, hz.zstreet, ox, oy, bh)
            for o_ in g["book_rows"]:                     # the booksellers' boxes on it (bookstalls.py)
                if box.contains(shapely.Point(o_["p"])):
                    zb_ = hz.zstreet if shore_here.contains(shapely.Point(o_["p"])) else hz.zbank
                    E.bookstalls.add(m, o_, float(zb_(*o_["p"])) + E.KERB + E.RIM_H)
    return pack(m, cap)


@core.source("deckrails_of")
def _deckrails_of(ix, iy):
    """The deck parapets in the cell, with the heights of their decks along them (edges.py)."""
    box = _box(ix, iy)
    here = [(ln_.intersection(box), kind_, lid_) for ln_, kind_, lid_ in S["deck_parapets"] if box.intersects(ln_)]
    return Read(here, [[(ln_, kind_) for ln_, kind_, _ in here], [S["deck_at"].get((ix, iy), [])], [lid_ for _, _, lid_ in here]])


@core.rule("deckrails", version=VERSION["deckrails"])
def deckrails(ctx, key):
    """On a deck's wall that has nothing of its model on it: a stone parapet or a railing (edges.py)."""
    ix, iy = key
    box = _box(ix, iy)
    ctx.read("deckrails_of", ix, iy)
    m = E.Mesh()
    with Capture() as cap:
        here = [t for t in S["deck_parapets"] if box.intersects(t[0])]
        if here:
            hz = cell_heights(ctx, ix, iy, margin=2.0)
            zfun, deck_z = hz.zfun, S["deck_z"]
            for ln_, kind_, lid_ in here:
                zd_ = (lambda f_: lambda x, y: np.array([f_(a_, b_) if f_(a_, b_) is not None else float(zfun(a_, b_))
                                                         for a_, b_ in zip(np.atleast_1d(x), np.atleast_1d(y))]) - E.KERB)(deck_z[lid_])
                dh_ = zlib.crc32(f"deck{ix},{iy}".encode())
                for q_ in E._each_line(shapely.normalize(ln_.intersection(box))):
                    if kind_ == "stone":
                        E.add_fence(m, q_, zd_, (dh_ & 255, (dh_ >> 8) & 255), wall=True, high=E.RIM_H)
                    else:
                        E.add_deck_rail(m, q_, zd_, (dh_ & 255, (dh_ >> 8) & 255))
    return pack(m, cap)


@core.source("ground_of")
def _ground_of(ix, iy):
    """The cell's ground classes, covers, water and lower quays, cut to the cell."""
    box, g = _box(ix, iy), S
    near_quays = not g["quays"].is_empty and box.intersects(g["bank_near"])
    basis = [[g_.intersection(box) for g_ in (g["plain_road"], g["tracks"], g["bands"], g["pavement"], g["ground"])],
             [(k, g_.intersection(box)) for k, g_ in g["covers"].items()], g["levelled"].intersection(box.buffer(1.0)),
             [(geom, lvl) for geom, lvl, _ in g["stretches"] if geom.intersects(box.buffer(1.0))],
             g["quays"].intersection(box) if near_quays else None,
             g["span_wet"].intersection(box) if not g["span_wet"].is_empty and box.intersects(g["span_wet"]) else None,
             [(p_.intersection(box), c_, a_) for p_, c_, a_ in g["quay_marks"]["paving"] if p_.intersects(box)],
             [(k, leaf, lo, hi) for k, (leaf, lo, hi) in enumerate(g["gates"]) if box.contains(leaf.representative_point())]]
    return Read(None, basis)


@core.rule("ground", version=VERSION["ground"])
def ground(ctx, key):
    """The ground of a cell: carriageway, cycle tracks, paint, pavement, plain ground, the covers, the water at its
    level with its quay walls, the lock gates."""
    ix, iy = key
    box = _box(ix, iy)
    ctx.read("ground_of", ix, iy)
    hz = cell_heights(ctx, ix, iy, margin=2.0)
    zfun, zstreet, zlow, zbed = hz.zfun, hz.zstreet, hz.zlow, hz.zbed
    g = S
    quays, span_wet = g["quays"], g["span_wet"]
    m = E.Mesh()
    with Capture() as cap:
        low_here = quays.intersection(box) if not quays.is_empty and box.intersects(g["bank_near"]) else Polygon()
        span_here = span_wet.intersection(box) if not span_wet.is_empty and box.intersects(span_wet) else Polygon()
        pav_here = [(p_.intersection(box), code, ang) for p_, code, ang in g["quay_marks"]["paving"] if p_.intersects(box)]

        def put(geom, cls, dz, on, alpha):
            """A class of ground, and on a piece of config/quays.yaml that names its paving, its hard ground in that paving."""
            # (gravel too: on a quay it is the aerial picture's guess, and the hand file says what the ground is)
            if pav_here and cls in (E.CLASS_ROAD, E.CLASS_PAVEMENT, E.CLASS_GROUND) and alpha in (255, E.COVER["gravel"]):
                geom = geom.intersection(box)
                for p_, code, ang in pav_here:
                    E.add_surface(m, geom.intersection(p_), box, cls, dz, on, 255, (code, ang))
                    geom = geom.difference(p_)
            E.add_surface(m, geom, box, cls, dz, on, alpha)

        def lay(geom, cls, dz, alpha=255, on=zstreet):
            """A class of ground on its sheet: on a lower quay, the quay's."""
            if on is zstreet and not span_here.is_empty:  # nothing of the street's under a modelled bridge, over its water
                geom = geom.intersection(box).difference(span_here)
            if low_here.is_empty or on is not zstreet:
                return put(geom, cls, dz, on, alpha)
            part = geom.intersection(box)
            put(part.difference(low_here), cls, dz, zstreet, alpha)
            put(part.intersection(low_here), cls, dz, zlow, alpha)
        lay(g["plain_road"], E.CLASS_ROAD, 0.0)
        lay(g["tracks"], E.CLASS_ROAD, 0.0, E.ROAD_TRACK)
        lay(g["bands"], E.CLASS_ROAD, 0.035, E.ROAD_PAINT)
        lay(g["pavement"], E.CLASS_PAVEMENT, E.KERB)
        lay(g["ground"], E.CLASS_GROUND, E.KERB)
        for name, geom in g["covers"].items():
            if name == "water":
                geom = geom.difference(g["levelled"])     # what has no measured level stays painted on the ground
            lay(geom, E.CLASS_GROUND, E.KERB - (0.1 if name == "water" else 0.0), E.COVER[name], zbed if name == "rail" else zstreet)
        for geom, lvl, _ in g["stretches"]:
            E.add_surface(m, geom, box, E.CLASS_GROUND, 0.0, lambda x, y, lvl=lvl: np.full(np.shape(x), lvl), E.COVER["water"])
            E.add_quay(m, geom, box, lvl, zfun if not low_here.is_empty else zstreet, g["levelled"])
        for k, (leaf, lo, hi) in enumerate(g["gates"]):
            if box.contains(leaf.representative_point()):
                E.add_slab(m, leaf, lo - 0.3, hi, (E.CLASS_TREE, k, 77, E.WOOD))
    return pack(m, cap)


@core.source("spans_of")
def _spans_of(ix, iy):
    box = _box(ix, iy)
    return [lm for lm in S["spans"] if box.contains(shapely.Point(lm["at"]))]


@core.rule("spans", version=VERSION["spans"])
def spans(ctx, key):
    """A bridge's hand model, on the bank's level."""
    ox, oy, z0 = ctx.read("frame")
    m = E.Mesh()
    with Capture() as cap:
        for lm in ctx.read("spans_of", *key):
            hsh = zlib.crc32(lm["id"].encode())
            gz = lm["ground"] - z0 + E.KERB
            E.landmarks.add(m, lm, gz, gz, E.CLASS_WALL, E.CLASS_ROOF, E._triangulate, E._runs, (hsh & 255, (hsh >> 8) & 255))
    return pack(m, cap)


@core.source("pitches_of")
def _pitches_of(ix, iy):
    box = _box(ix, iy)
    return [(k, p) for k, p in enumerate(S["pitches"]) if box.contains(p.representative_point())]


@core.rule("pitches", version=VERSION["pitches"])
def pitches(ctx, key):
    """A boules pitch has a low timber edge."""
    pl = ctx.read("pitches_of", *key)
    m = E.Mesh()
    with Capture() as cap:
        for k, p in pl:
            hz = ctx.read("heights", *[round(v, 3) for v in p.buffer(2.0).bounds]).value
            c = np.asarray(p.exterior.simplify(0.2).coords)
            zp = float(hz.zfun(c[0, 0], c[0, 1])) + E.KERB
            for a2, b2 in zip(c[:-1], c[1:]):
                E.add_slab(m, LineString([a2, b2]).buffer(0.06, cap_style="square"), zp - 0.05, zp + 0.12, (E.CLASS_TREE, k, 77, E.WOOD))
    return pack(m, cap)


@core.source("kerbs_of")
def _kerbs_of(ix, iy):
    box, g = _box(ix, iy), S
    near = not g["quays"].is_empty and box.intersects(g["bank_near"])
    sw = g["span_wet"].intersection(box) if not g["span_wet"].is_empty and box.intersects(g["span_wet"]) else None
    return Read(None, [g["roadway"].intersection(box), g["roadway"].intersection(box.buffer(1.0)), near, sw])


@core.rule("kerbs", version=VERSION["kerbs"])
def kerbs(ctx, key):
    ix, iy = key
    box = _box(ix, iy)
    ctx.read("kerbs_of", ix, iy)
    hz = cell_heights(ctx, ix, iy, margin=2.0)
    g = S
    span_wet, quays = g["span_wet"], g["quays"]
    span_here = span_wet.intersection(box) if not span_wet.is_empty and box.intersects(span_wet) else Polygon()
    low_here = quays.intersection(box) if not quays.is_empty and box.intersects(g["bank_near"]) else Polygon()
    roadway = g["roadway"]
    m = E.Mesh()
    with Capture() as cap:
        E.add_kerbs(m, roadway if span_here.is_empty else roadway.intersection(box.buffer(1.0)).difference(span_here.buffer(0.3)), box,
                    hz.zfun if not low_here.is_empty else hz.zstreet)
    return pack(m, cap)


# ---------------------------------------------------------------- the cell put together: its mesh, and its side file

@core.source("bids_of")
def _bids_of(ix, iy):
    return list(cell_bids(ix, iy))


@core.source("entry_of")
def _entry_of(ix, iy):
    """What the index says of a cell besides its mesh: its counts of buildings, trees and furniture, its share of the
    walkable outline."""
    box = _box(ix, iy)
    tr, fu = S["tr"], S["fu"]
    return (len(cell_bids(ix, iy)), int(((tr.ix == ix) & (tr.iy == iy)).sum()), int(((fu.ix == ix) & (fu.iy == iy)).sum()),
            round(box.intersection(S["area"]).area / box.area, 4), box.bounds)


def cell_parts(ctx, key):
    """Every part of a cell, in the order they are put together: [(name, value)]. A building that has a part from another maker
    (foreign.py) takes that one."""
    bids = ctx.read("bids_of", *key)
    fo = ctx.read("foreign_in", *key)
    out = [("bldg:" + bid, ctx.need("imported" if bid in fo else "bldg", bid)) for bid in bids]
    for p in CELL_PARTS:
        out.append((p, ctx.need(p, key)))
    return out


def merge(parts) -> tuple | None:
    """The cell's arrays as one Mesh would hold them: each part's after the last, its indices moved on."""
    arrs = [v["arrays"] for _, v in parts if v["n"]]
    if not arrs:
        return None
    n, idx = 0, []
    for a in arrs:
        idx.append(a[5].astype(np.uint32) + np.uint32(n))
        n += len(a[0])
    return tuple(np.concatenate([a[i] for a in arrs]) for i in range(5)) + (np.concatenate(idx),)


def _foreign_file():
    from . import store
    return store.home() / "foreign.json"


@core.source("foreign")
def _foreign():
    """{bid: entry} of the parts that come from another maker (data/store/<area>/foreign.json)."""
    f = _foreign_file()
    return {**(json.loads(f.read_text()) if f.exists() else {}), **VARIANT["meshes"]}


def _landmark_id(bid):
    return bid.split(":")[1] if bid.startswith("landmark:") else None


@core.source("swapped_near")
def _swapped_near(ix, iy):
    """The landmarks whose part comes from another maker and which have a piece in this cell, or whose floodlit ground
    has its middle in it: {landmark id: [its bids in the cell], its lit rings here as the export rounds them (export.area_ready, `lit_at`)}."""
    out = {}
    for bid in _foreign():
        lid = _landmark_id(bid)
        if lid is None:
            continue
        mine = [b_ for b_ in cell_bids(ix, iy) if _landmark_id(b_) == lid]
        lm = S["marks"].get(f"landmark:{lid}:0")
        lit_here = []
        if lm is not None and E.landmarks.lit(lm):
            for ring in E.landmarks.lit_rings(lm):
                c_ = Polygon(ring).representative_point()
                if (int(np.floor((c_.x - S["ox"]) / E.CELL)), int(np.floor((c_.y - S["oy"]) / E.CELL))) == (ix, iy):
                    lit_here.append([[round(x - S["ox"], 1), round(y - S["oy"], 1)] for x, y in ring])
        if mine or lit_here:
            out[lid] = {"bid": bid, "pieces": mine, "lit": lit_here}
    return out


@core.source("foreign_in")
def _foreign_in(ix, iy):
    """The foreign parts among a cell's buildings: what a cell reads of foreign.json, so that a part placed in one cell
    leaves the others' records alone."""
    fo = _foreign()
    return {b: fo[b] for b in cell_bids(ix, iy) if b in fo}


@core.source("foreign_of")
def _foreign_of(bid):
    return _foreign().get(bid)


@core.source("file_bytes")
def _file_bytes(path):
    """A file's bytes; a path relative to the repository (as variants.py records it) is read from there (E29)."""
    from pathlib import Path
    from .. import area
    p = Path(path)
    return (p if p.is_absolute() else area.ROOT / p).read_bytes()


@core.source("anchor")
def _anchor(bid):
    """Where a mesh from another maker stands (its origin, at its foot): for a landmark, the `origin` of its hand file
    (the axis its maker measured) or else the middle of its whole ground (all its pieces); for a building, the middle of
    its footprint."""
    from .. import landmarks
    lid = _landmark_id(bid)
    if lid is not None:
        for lm in landmarks.load():
            if lm["id"] == lid:
                if lm.get("hand_file"):
                    from .. import memo
                    o = (memo.yaml(E.ROOT / "config" / "landmarks" / lm["hand_file"]) or {}).get("origin")
                    if o:
                        return [float(o[0]), float(o[1])]
                c = landmarks.footprint(lm).centroid
                return [c.x, c.y]
    c = _rows()[bid].geometry.centroid
    return [c.x, c.y]


@core.rule("imported", version=3)             # 2: its ground (collision, floodlight) from the mesh; 3: stood at its anchor
def imported(ctx, bid):
    """A building's part made elsewhere: its mesh read from a plain GLB (foreign.py), stood at the building's anchor."""
    from . import foreign
    ov = ctx.read("foreign_of", bid)
    pos, idx = foreign.read_plain_glb(ctx.read("file_bytes", ov["glb"]))
    r = ctx.read("building", bid).value
    ox, oy, z0 = ctx.read("frame")
    cx, cy = ctx.read("anchor", bid)
    c = SimpleNamespace(x=cx, y=cy)
    ground = r.ground_z - z0
    a = np.radians(float(ov.get("yaw_deg", 0.0)))
    lx, ly, lz = pos[:, 0], -pos[:, 2], pos[:, 1]           # glTF is Y up, -Z north; the export is x east, y north, z up
    X = c.x + lx * np.cos(a) - ly * np.sin(a)
    Y = c.y + lx * np.sin(a) + ly * np.cos(a)
    P = np.column_stack([X, Y, lz + ground])
    hsh = zlib.crc32(bid.encode())
    m = E.Mesh()
    with Capture() as cap:
        for t in idx.reshape(-1, 3):
            p3 = P[t]
            n = np.cross(p3[1] - p3[0], p3[2] - p3[0])
            n = n / max(np.linalg.norm(n), 1e-9)
            cls = E.CLASS_WALL if abs(n[2]) < 0.5 else E.CLASS_ROOF
            m.add(p3, n, (cls, hsh & 255, (hsh >> 8) & 255, 255), np.zeros((3, 2)), (0, 0), [0, 1, 2])
    # what stops the walker is the mesh's own ground: the outline of what it has within 2.5 m of its foot
    # (the hull of its vertices there: its walls stand upright, so their triangles have no area seen from above)
    low = P[P[:, 2] < ground + 2.5][:, :2]
    foot = shapely.concave_hull(shapely.MultiPoint(low), ratio=0.2) if len(low) >= 3 else r.geometry
    foot = foot if foot.geom_type == "Polygon" and foot.area > 1.0 else r.geometry
    return pack(m, cap, {"rings": [{"id": r.bid, "rings": _rings(foot.simplify(0.05), ox, oy)}], "foreign": ov["glb"],
                         "foot_wkb": shapely.to_wkb(foot)})


@core.rule("glb", version=VERSION["glb"])
def glb(ctx, key):
    """The cell's mesh, written and packed, and its line of the index."""
    import tempfile
    from pathlib import Path
    ix, iy = key
    ox, oy, z0 = ctx.read("frame")
    nb, nt, nf, frac, bounds = ctx.read("entry_of", ix, iy)
    arr = merge(cell_parts(ctx, key))
    if arr is None:
        return {"glb": None, "entry": None}
    from .. import grid
    name = grid.cell_name(ix, iy)
    pos, nrm, col, uv0, uv1, idx = arr
    uv0 = uv0.astype(np.float64)                          # flat surfaces carry Lambert-93 here; shifted to local before float32
    cls = col[:, 0] & 7
    flat = (cls != E.CLASS_WALL) & (cls != E.CLASS_KERB) & (cls != E.CLASS_TREE)
    uv0[flat, 0] -= ox; uv0[flat, 1] -= oy
    # col r holds the class as an integer 0..6, and 8 * the building's period on walls and roofs: the class is spread over
    # the byte range for a robust decode, and the period (under 20) rides in what is left over
    col = col.copy(); col[:, 0] = cls * 40 + (col[:, 0] >> 3)
    gl_pos = np.column_stack([pos[:, 0] - ox, pos[:, 2], -(pos[:, 1] - oy)])
    gl_nrm = np.column_stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]])
    with tempfile.TemporaryDirectory() as d:
        tmp, out = Path(d) / f"_raw_{name}.glb", Path(d) / f"{name}.glb"
        E.write_glb(tmp, gl_pos, gl_nrm, col, uv0, uv1, idx, {"name": name, "ix": ix, "iy": iy})
        E.meshopt(tmp, out)
        data, raw = out.read_bytes(), tmp.stat().st_size
    lx, ly = bounds[0] - ox, bounds[1] - oy
    entry = {"name": name, "ix": ix, "iy": iy, "file": f"{name}.glb", "bytes": len(data), "bytes_uncompressed": raw,
             "bounds": [round(lx, 3), round(ly, 3), round(lx + E.CELL, 3), round(ly + E.CELL, 3)],
             "height": [round(float(gl_pos[:, 1].min()), 2), round(float(gl_pos[:, 1].max()), 2)],
             "triangles": int(len(idx) // 3), "vertices": int(len(pos)), "buildings": nb, "trees": nt, "furniture": nf, "in_test_area_fraction": frac}
    return {"glb": data, "entry": entry}


@core.source("side_of")
def _side_of(ix, iy):
    """The cell's slice of what its side file says besides its parts: the solids that stood before the furniture, the
    walls of decks, quays and stairways, the métro mouths, the parks, the lit monuments, the decks, the places' tables."""
    key, g = (ix, iy), S
    box = _box(ix, iy)
    ox, oy, z0 = g["ox"], g["oy"], g["z0"]
    loc, used, own, mine, here = _loc(key)
    sh, rows, tables, alone, stock = g["sh"], g["rows"], g["tables"], g["alone"], g["stock"]
    beside = {o["row"]: o["kind"] for o in mine if o.get("row")}
    places = []
    for gg in used:
        if gg <= len(sh):
            rw, pt = rows[gg - 1], sh.geometry.iloc[gg - 1]
            places.append(("p", gg, loc[gg], tables[rw[0]], rw[1], pt.x, pt.y, shapes_kind(sh, gg, own, beside), gg in own and gg in stock,
                           stock.get(gg), gg in own and gg in g["shutter_tagged"]))
        else:
            a = alone[gg - len(sh) - 1]
            places.append(("a", gg, loc[gg], tables[a[0]], a[1], a[3] + ox, a[4] + oy, a[2], False, None, gg in own and gg in g["shutter_tagged"]))
    deck_at, stair_at = g["deck_at"].get(key, []), g["stair_at"].get(key, [])
    return {"here": [(shapely.to_wkb(p), row) for p, row in here], "timed": [[k, loc[row]] for k, (_, row) in enumerate(here) if row],
            "decks": deck_at, "stairs": [(st, g["stair_shapes"][st["row"]["id"]]["at"]) for st in stair_at],
            "bank_walls": g["bank_walls"].intersection(box), "bank_under": g["bank_under"].intersection(box), "bank_low": g["bank_low"],
            "mouths": [e for e in g["entrances"] if box.contains(shapely.Point(e["top"]))],
            "parks": g["park_at"].get(key, []), "lit": g["lit_at"].get(key, []), "places": places, "loc": loc}


def shapes_kind(sh, gg, own, beside):
    return E.shops.KINDS.index(sh.kind.iloc[gg - 1]) if gg in own else len(E.shops.KINDS) + (beside.get(gg) == "stall")


@core.rule("side", version=VERSION["side"])
def side(ctx, key):
    """The cell's side file: what the viewer is told of the cell besides its mesh (gather.py puts the area's together)."""
    ix, iy = key
    ox, oy, z0 = ctx.read("frame")
    gl = ctx.need("glb", key)
    parts = cell_parts(ctx, key)
    sd = ctx.read("side_of", ix, iy)
    swapped = ctx.read("swapped_near", ix, iy)
    r2 = lambda q: [round(q[0] - ox, 2), round(q[1] - oy, 2)]

    def rings(p):
        p = E.orient(p, 1.0)
        return [[[round(x - ox, 2), round(y - oy, 2)] for x, y in np.asarray(r.coords)[:-1]] for r in [p.exterior, *p.interiors]]

    def wall_bits(g_):
        """Lines as walls for the viewer: each straight stretch by itself, two points in the area's frame."""
        out_ = []
        for ln in ([q_ for q__ in g_ for q_ in E._each_line(q__)] if not hasattr(g_, "geom_type") else E._each_line(g_)):
            c_ = np.asarray(ln.coords)[:, :2]
            out_ += [[r2(a_), r2(b_)] for a_, b_ in zip(c_[:-1], c_[1:]) if np.hypot(*(b_ - a_)) > 0.05]
        return out_
    lists = {k: [x for _, v in parts for x in v.get("lists", {}).get(k, [])] for k in E.LISTS}
    solids = [shapely.from_wkb(w) for w, _ in sd["here"]] + [shapely.from_wkb(w) for n, v in parts if n.startswith("bldg:") for w in v.get("solids", [])] \
        + [shapely.from_wkb(w) for n, v in parts if not n.startswith("bldg:") for w in v.get("solids", [])]
    counts = {}
    for k, v in E.TALLY.items():
        c = {kk: 0 for kk in v} if k != "hand" else {}
        for _, pv in parts:
            for kk, d in pv.get("tally", {}).get(k, {}).items():
                c[kk] = c.get(kk, 0) + d
        counts[k] = {kk: d for kk, d in c.items() if d or k != "hand"}
    front_of = {f[0]: f[1:] for f in lists["fronts"]}
    tabs, hrows = [], []
    for kind_, gg, lg, week, assumed, x, y, kind, traded, st, shut in sd["places"]:
        x, y, nx, ny = front_of.get(lg) or (x, y, 0, 0)
        if week not in tabs:
            tabs.append(week)
        hrows.append([tabs.index(week), assumed, kind, round(x - ox, 1), round(y - oy, 1), round(nx, 2), round(ny, 2)])
        if traded:
            hrows[-1].append(E.trades.ID[st[0]])
        if shut:                                          # its shutter, when down, carries a tag (wallspans.shutter_tags)
            hrows[-1] += [0] * (8 - len(hrows[-1])) + [1]
    bank_low, mouths = sd["bank_low"], sd["mouths"]
    # a landmark whose part comes from another maker: its other pieces give way to it in what stops the walker, and its
    # floodlit ground is the new part's ground
    drop = {b_ for sw in swapped.values() for b_ in sw["pieces"] if b_ != sw["bid"]}
    lit = [ring for ring in sd["lit"] if not any(ring in sw["lit"] for sw in swapped.values())]
    for sw in swapped.values():
        if sw["lit"]:
            foot = shapely.from_wkb(ctx.need("imported", sw["bid"])["foot_wkb"])
            lit.append([[round(x - ox, 1), round(y - oy, 1)] for x, y in foot.exterior.simplify(0.3).coords])
    tree_rows = [t for n, v in parts if n == "trees" for t in v.get("trees", [])]
    out = {
        "cell": [ix, iy], "entry": gl["entry"],
        "buildings": [b_ for n, v in parts if n.startswith("bldg:") for b_ in v.get("rings", []) if b_["id"] not in drop],
        "trees": tree_rows,
        "seats": [s_ for n in ("furniture", "life") for nn, v in parts if nn == n for s_ in v.get("seats", [])],
        "posts": [p_ for n, v in parts if n == "furniture" for p_ in v.get("posts", [])],
        "solids": [rings(p)[0] for p in solids],
        # [which of `solids`, the place's number in this cell]: the tables of a terrace, which stand there only while the place is open
        "timed": sd["timed"],
        # the two sides of each bridge that is walked on, as walls: it is entered at its ends. With them the walls of the
        # river's quays and the sides of their stairways. `over`: the sides of a bridge that passes over a lower quay, walls
        # only to who is on the bridge; `under`: the quay wall and the water's edge under a bridge, walls only to who is on
        # the quay
        "walls": [[r2(q) for q in side_] for lm in sd["decks"] for k_, side_ in enumerate(lm["walk"]["walls"])
                  if not LineString(side_).intersects(bank_low) or k_ in lm["walk"].get("walls_both", ())]
                 + wall_bits(sd["bank_walls"]) + [w_ for st, _ in sd["stairs"] for w_ in wall_bits(LineString(w__) for w__ in st["walls"])],
        "over": [[r2(q) for q in side_] for lm in sd["decks"] for k_, side_ in enumerate(lm["walk"]["walls"])
                 if LineString(side_).intersects(bank_low) and k_ not in lm["walk"].get("walls_both", ())],
        "under": wall_bits(sd["bank_under"]) + [[r2(q) for q in side_] for lm in sd["decks"] for side_ in lm["walk"].get("walls_under", [])],
        "metro": [[round(e["top"][0] - ox, 2), round(e["top"][1] - oy, 2), e["name"]] for e in mouths],
        # every light, in decimetres from the origin: street lamps, and one over the mouth of each métro entrance
        "lamps": [[round((x - ox) * 10), round((y - oy) * 10), round(h * 10)] for x, y, h in [*lists["lights"], *([e["top"][0], e["top"][1], 3.4] for e in mouths)]],
        "hours": {"tables": tabs, "rows": hrows},
        "parks": sd["parks"], "lit": lit,
        "decks": [{"name": lm["name"], "ring": [r2(q) for q in pc["ring"]], "o": r2(pc["o"]), "u": [round(v, 5) for v in pc["u"]],
                   "profile": [[a, round(zz + lm["ground"] - z0 + E.KERB, 3)] for a, zz in pc["profile"]]} for lm in sd["decks"] for pc in lm["walk"]["pieces"]]
                 + [{"name": f"stairs {st['row']['id']}", "ring": [r2(q) for q in pc["ring"]], "o": r2(pc["o"]), "u": [round(v, 5) for v in pc["u"]],
                     "profile": pc["profile"]} | ({"from": [round(float(at_[0]) - ox, 2), round(float(at_[1]) - oy, 2)]} if pc is st["pieces"][0] else {})
                    for st, at_ in sd["stairs"] for pc in st["pieces"]],
        "counts": counts,
        "at": {"blind": [[round(x - ox, 1), round(y - oy, 1), round(nx, 2), round(ny, 2), k, kind, row] for x, y, nx, ny, k, kind, row in lists["blind"]],
               "plaque": [[round(x - ox, 1), round(y - oy, 1), round(nx, 2), round(ny, 2), name_] for x, y, nx, ny, name_ in lists["plaque"]],
               "steep": [[d, round(x - ox, 1), round(y - oy, 1), yaw, f, st] for d, x, y, yaw, f, st in lists["steep"]],
               "hand": [[k_, round(x0 - ox, 1), round(y0 - oy, 1), round(x1 - ox, 1), round(y1 - oy, 1), round(nx, 2), round(ny, 2)]
                        for k_, x0, y0, x1, y1, nx, ny in lists["hand"]],
               "hand_miss": [list(t) for t in lists["hand_miss"]]},
    }
    return json.loads(json.dumps(out, default=lambda v: v.item()))
