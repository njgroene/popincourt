"""Street life: café terraces, parked bicycles and parked cars, placed from two City registers.

Terraces come from "Terrasses et étalages : Autorisations": one point per permit, with the permitted
length and width. The point is the address, not the terrace, so each one is laid out by rule:

  open terrace          against the nearest street front, tables in rows along the wall
  counter-terrace       at the kerb: on a timber deck in the carriageway when the permit says "sur
                        stationnement", otherwise on the pavement beside the kerb; trees can replace parasols
  display (étalage)     a trestle with crates against the front
  closed terrace        not drawn (a glazed room, not street furniture)
Summer-only permits are drawn like the others: the drawing shows the street in season.

Parking comes from "Stationnement sur voie publique - emplacements": one point per bay, with its
regime, length, width, number of places and layout. A bay has no outline in the open data, so it is
snapped to the nearest kerb of the drawn carriageway and laid out along it. Cars stand in a share of
the places that depends on the regime (paid bays are mostly full, delivery bays mostly empty);
bicycle bays get hoops with bicycles on some of them; hire-bicycle stations get docks. Motorcycle
bays stay empty. Which places are taken is drawn by lot from the bay's id, so it is the same on every
run; it is not a survey. Cars are one plain shape in a few muted paints, not models of real cars.

An object is left out when it would not fit the drawn street: off the carriageway, on top of another
object, or leaving too little room to pass. The drawn carriageway is itself an estimate from road
class, so "does not fit" says nothing about the real street.
"""
from __future__ import annotations

import json
import zlib

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import Point, Polygon

from . import grid, terraces, test_area
from .common import INTERIM, RAW_AREA, TO_WGS, download
from .furniture import API

TERRACES = "terrasses-autorisations"
PARKING = "stationnement-voie-publique-emplacements"
OUT = INTERIM / "streetlife.gpkg"
STATS = INTERIM / "streetlife_stats.json"
PLACED = INTERIM / "streetlife_placed.json"

DARK, CAR = 28, 186            # COLOR_0 alpha: tyres and saddles; car paint (the viewer picks the paint from the hash)
SNAP_KERB = 5.0                # a bay further than this from any drawn kerb is not drawn
SNAP_FRONT = 12.0              # a terrace further than this from any street front is not drawn
LANE = 2.6                     # carriageway left free beside a parked car or a deck
PASS = 0.9                     # pavement left free outside a terrace
UNIT = 1.9                     # chair, table, chair along the wall: pitch
ROW = 1.15                     # between rows of tables
GALLERY_TERRACE = 14.0         # along an arcade, the tables of one house: a place des Vosges house is four arches, 14.5 m
GALLERY_BEHIND = 12.0          # a place this far behind the wall at the back of a gallery still opens onto it; further, onto a court
CAR_SIZE = 1.0                 # life size; 0.85 was used while the carriageways were a narrow guess
CAR_W = 1.64 * CAR_SIZE
FILL = {"PAYANT MIXTE": 0.82, "PAYANT ROTATIF": 0.78, "GRATUIT": 0.9, "ELECTRIQUE": 0.6, "GIG/GIC": 0.45,
        "LIVRAISON": 0.12, "LOCATION": 0.5}
BIKE_FILL, DOCK_FILL = 0.3, 0.5


def _fetch(key: str, dataset: str):
    x0, y0, x1, y1 = grid.build_area().buffer(20).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    f = download(API.format(dataset), RAW_AREA / "paris" / f"streetlife_{key}.geojson", tag="paris-opendata", timeout=900,
                 params={"where": f"in_bbox(geo_point_2d, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    g = gpd.read_file(f).to_crs(2154)
    return g[g.intersects(grid.build_area())]


def _terrace_kind(t: str) -> str | None:
    t = t.upper()
    if "TALAGE" in t:
        return None if "CONTRE" in t else "stall"
    if "FERM" in t:
        return None
    if "CONTRE" in t:
        return "deck" if "STATIONNEMENT" in t else "kerbside"
    return "terrace"


def load() -> gpd.GeoDataFrame:
    if OUT.exists():
        return gpd.read_file(OUT)
    rows, skipped = [], {}
    t = _fetch("terraces", TERRACES)
    for r in t.itertuples():
        k = _terrace_kind(r.typologie if isinstance(r.typologie, str) else "")
        if k is None:
            skipped[r.typologie] = skipped.get(r.typologie, 0) + 1
            continue
        rows.append((k, "", float(r.longueur or 0), float(r.largeur or 0), 0, "", r.nom_enseigne or "", r.geometry))
    # one place can hold several permits of a kind (renewals, a summer extension): keep the largest
    rows.sort(key=lambda r: -r[2] * r[3])
    seen, kept = {}, []
    for r in rows:
        key = (r[0], round(r[7].x), round(r[7].y))
        if key not in seen:
            seen[key] = 1
            kept.append(r)
    rows = kept
    p = _fetch("parking", PARKING)
    for r in p.itertuples():
        regime, sub = r.regpri or "", r.regpar or ""
        if sub in ("Vélos", "Vélo-cargo"):
            k = "bikes"
        elif sub == "Vélib'":
            k = "docks"
        elif regime in FILL and r.typsta == "Longitudinal" and sub not in ("Travaux", "Inaccessible", "Station Service", "Trilib'"):
            k = "cars"
        else:
            skipped[f"{regime} / {sub}"] = skipped.get(f"{regime} / {sub}", 0) + 1
            continue
        on_road = "" if (r.locsta or "") in ("Trottoir", "Terre plein", "Place") else "road"
        rows.append((k, regime, float(r.lon or 0), float(r.lar or 0), int(r.placal or 0), f"{r.typsta}|{on_road}", "", r.geometry))
    f = gpd.GeoDataFrame(rows, columns=["kind", "regime", "length", "width", "places", "layout", "name", "geometry"],
                         geometry="geometry", crs=2154)
    f["in_test_area"] = f.intersects(test_area.polygon()).values
    STATS.write_text(json.dumps({"build_area": f.kind.value_counts().to_dict(), "test_area": f[f.in_test_area].kind.value_counts().to_dict(),
                                 "not_drawn": skipped}, indent=1, ensure_ascii=False))
    f.to_file(OUT, driver="GPKG")
    return f


# ---------------------------------------------------------------- placement

class _Line:
    """Closed or open lines with a nearest-point lookup and positions along them."""

    def __init__(self, geom):
        self.rings = [g for g in getattr(geom, "geoms", [geom]) if g.length > 1.0]
        self.tree = shapely.STRtree(self.rings)

    def snap(self, pt, reach):
        i = self.tree.nearest(pt)
        ring = self.rings[int(i)]
        if ring.distance(pt) > reach:
            return None
        return ring, ring.project(pt)

    @staticmethod
    def at(ring, s):
        L = ring.length
        if ring.is_ring:
            s = s % L
            a, b = ring.interpolate((s - 0.4) % L), ring.interpolate((s + 0.4) % L)
        else:
            if not 0.4 <= s <= L - 0.4:
                return None
            a, b = ring.interpolate(s - 0.4), ring.interpolate(s + 0.4)
        c = ring.interpolate(s)
        u = np.array([b.x - a.x, b.y - a.y])
        n = np.hypot(*u)
        if n < 0.5:      # a corner: no clear direction
            return None
        return np.array([c.x, c.y]), u / n


class _Taken:
    def __init__(self):
        self.cells: dict = {}

    def _keys(self, g):
        x0, y0, x1, y1 = g.bounds
        return [(i, j) for i in range(int(x0 // 8), int(x1 // 8) + 1) for j in range(int(y0 // 8), int(y1 // 8) + 1)]

    def hits(self, g):
        return any(g.intersects(o) for k in self._keys(g) for o in self.cells.get(k, ()))

    def add(self, g):
        for k in self._keys(g):
            self.cells.setdefault(k, []).append(g)


def _box(c, u, a, b, off=(0.0, 0.0)):
    v = np.array([-u[1], u[0]])
    c = c + u * off[0] + v * off[1]
    return Polygon([c - u * a / 2 - v * b / 2, c + u * a / 2 - v * b / 2, c + u * a / 2 + v * b / 2, c - u * a / 2 + v * b / 2])


def _plain(s) -> str:
    """A name as the register and OpenStreetMap may both spell it: no accents, capitals, letters and digits only."""
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or ""))
    return "".join(ch for ch in s.upper() if ch.isalnum())


def _hand_places(hand, shops):
    """[(entry, row of the shops table, its point, its plain name)] for the fronts drawn by hand whose terrace is laid out
    by hand (shopfronts.pieces): their register's permits are left out, and their pieces laid out instead."""
    from .shopfronts import handle, pieces
    if not hand or shops is None or not len(shops):
        return []
    rows = {h: i for i, h in enumerate(handle(t, n) for t, n in zip(shops.osm_type, shops.osm_id))}
    out = []
    for e in hand:
        if pieces(e) and str(e.get("shop")) in rows:
            i = rows[str(e["shop"])]
            out.append((e, i, shops.geometry.iloc[i], _plain(shops["name"].iloc[i] if "name" in shops else "")))
    return out


def place(items, roadway, open_ground, built, blockers, fronts, lanes=None, *, trees=(), shops=None, galleries=(), seated=(), chairs=None, hand=None):
    """Lay every item out on the drawn street. Returns (objects, stats); an object is a dict with a kind,
    a centre `c`, a unit direction `u`, whether it stands on the carriageway, and what it needs to be drawn.
    `hand`: the entries of config/shopfronts.yaml; a front whose terrace is laid out by hand has its pieces laid out
    here, before anything else, and the register's permits of its place left out."""
    shapely.prepare(roadway); shapely.prepare(open_ground); shapely.prepare(built)
    lanes = roadway if lanes is None else lanes    # where the free lane beside a parked car may lie: the carriageway and the thin strips in it
    shapely.prepare(lanes)
    # bays are measured from the true kerb, not from a strip standing in the carriageway: a bay beyond a
    # protected cycle track keeps the distance from the kerb that the register gives it
    kerb, front = _Line(lanes.boundary), _Line(fronts)
    block = shapely.STRtree(blockers) if len(blockers) else None
    blocked = lambda g: block is not None and len(block.query(g, predicate="intersects")) > 0
    design = terraces.Designer(trees, shops, chairs)
    taken, out = _Taken(), []
    stats = {k: 0 for k in ("cars", "bicycles", "hoops", "docks", "tables", "terraces", "decks", "stalls", "parasols",
                            "bay_far_from_kerb", "place_does_not_fit", "terrace_far_from_front", "terrace_no_room")}

    def side(c, u, inside, toward=None):
        """Unit normal at c pointing into `inside` (a prepared area), or None. A kerb can have carriageway
        on both sides (a strip between a cycle track and the traffic): `toward`, the register's point,
        says which side is meant."""
        v = np.array([-u[1], u[0]])
        order = (v, -v)
        if toward is not None and (toward - c) @ v < 0:
            order = (-v, v)
        for n in order:
            if inside.contains(Point(*(c + n * 0.6))):
                return n
        return None

    # the terraces laid out by hand (config/shopfronts.yaml): first, so that nothing of the register takes their room
    from .shopfronts import pieces
    by_hand = _hand_places(hand, shops)
    food_xy = None
    if by_hand:
        food = shops[shops.kind.isin(["bar", "cafe", "restaurant", "japanese", "fast_food"])]
        food_xy = (np.array([[g.x, g.y] for g in food.geometry.values]).reshape(-1, 2), food.index.to_numpy())
        for e, si, pt, _ in by_hand:
            for p in pieces(e):
                o = _hand_piece(e, p, si, front, open_ground, side, blocked, taken, stats)
                if o is not None:
                    design.finish(o, "hand")
                    out.append(o)

    def replaced(r):
        """Is this permit of the register one of a place whose terrace is laid out by hand? Its name is the place's, or
        the place is the nearest café, bar or restaurant to it within 15 m (as terraces.Designer finds it)."""
        if not by_hand or r.kind not in ("terrace", "kerbside", "deck"):
            return False
        nm = _plain(r.name)
        if nm and any(nm == n_ for _, _, _, n_ in by_hand if n_):
            return True
        xy, ix = food_xy
        if not len(xy):
            return False
        d = np.hypot(xy[:, 0] - r.geometry.x, xy[:, 1] - r.geometry.y)
        k = int(np.argmin(d))
        return d[k] < 15.0 and any(shops.index.get_loc(ix[k]) == si for _, si, _, _ in by_hand)

    order = {"deck": 0, "cars": 1, "bikes": 2, "docks": 2, "kerbside": 3, "terrace": 4, "stall": 5}
    for r in sorted(items.itertuples(), key=lambda r: order[r.kind]):
        if replaced(r):
            stats["permits_replaced_by_hand"] = stats.get("permits_replaced_by_hand", 0) + 1
            continue
        rng = np.random.default_rng(zlib.crc32(f"{r.kind}{r.geometry.x:.1f}{r.geometry.y:.1f}".encode()))
        h = int(rng.integers(0, 65536))
        hs = (h & 255, h >> 8)
        here = np.array([r.geometry.x, r.geometry.y])
        if r.kind in ("cars", "bikes", "docks", "deck", "kerbside"):
            sn = kerb.snap(r.geometry, SNAP_KERB)
            if sn is None:
                stats["bay_far_from_kerb"] += 1
                continue
            ring, s0 = sn
            out_by = ring.distance(r.geometry)   # the bay's centre line, measured from the kerb
        if r.kind == "cars":
            n = max(1, r.places or int(round(r.length / 5.0)))
            slot = float(np.clip(r.length / n if r.length > 0 else 5.0, 4.6, 6.0))
            for k in range(n):
                take = rng.random() < FILL[r.regime]
                scale, jit, paint = 0.9 + 0.16 * rng.random(), (rng.random() - 0.5) * 0.5, int(rng.integers(0, 65536))
                if not take:
                    continue
                at = kerb.at(ring, s0 + (k - (n - 1) / 2) * slot + jit)
                nrm = at and side(at[0], at[1], lanes, here)
                if nrm is None:
                    stats["place_does_not_fit"] += 1
                    continue
                c, u = at
                L = 3.7 * scale * CAR_SIZE
                c = c + nrm * max(0.22 + CAR_W / 2, out_by)
                body, lane = _box(c, u, L + 0.3, CAR_W), _box(c + nrm * (CAR_W / 2 + LANE / 2), u, L, LANE - 0.1)
                if not roadway.contains(body) or not lanes.contains(lane) or taken.hits(body) or taken.hits(lane):
                    stats["place_does_not_fit"] += 1
                    continue
                taken.add(body)
                out.append({"kind": "car", "c": c, "u": u if rng.random() < 0.5 else -u, "road": True, "h": (paint & 255, paint >> 8),
                            "scale": scale, "solid": _box(c, u, L, CAR_W)})
                stats["cars"] += 1
        elif r.kind in ("bikes", "docks"):
            lay, on_road = r.layout.split("|")
            n = max(2, r.places or 6)
            hoops = n if r.kind == "docks" else (n + 1) // 2
            pitch = float(np.clip(r.length / hoops if r.length > 0 else 0.9, 0.7, 1.4))
            depth = 1.9
            area, level = (roadway, True) if on_road else (open_ground, False)
            for k in range(hoops):
                fill = rng.random(2), rng.random(2), rng.integers(0, 65536, 2)
                at = kerb.at(ring, s0 + (k - (hoops - 1) / 2) * pitch)
                nrm = at and side(at[0], at[1], lanes if on_road else area, here)
                if nrm is None:
                    stats["place_does_not_fit"] += 1
                    continue
                c, t = at
                c = c + nrm * max(0.25 + depth / 2, out_by if on_road else 0.0)
                u = nrm if lay.startswith("Bat") else (nrm + t) / np.sqrt(2) if lay == "Epi" else nrm
                foot = _box(c, u, depth, 0.5)
                # a rack on the carriageway leaves a lane free beyond it, like a car
                if not area.contains(foot) or taken.hits(foot) or (not level and blocked(foot)) or (
                        level and not lanes.contains(_box(c + nrm * (depth / 2 + LANE / 2), t, 0.5, LANE - 0.1))):
                    stats["place_does_not_fit"] += 1
                    continue
                taken.add(_box(c, u, depth, 0.2))
                bikes = []
                if r.kind == "docks":
                    if fill[0][0] < DOCK_FILL:
                        bikes.append((0.0, 0.0, int(fill[2][0])))
                    stats["docks"] += 1
                else:
                    for j, off in enumerate((-0.17, 0.17)):
                        if fill[0][j] < BIKE_FILL:
                            bikes.append((off, (fill[1][j] - 0.5) * 0.3, int(fill[2][j])))
                    stats["hoops"] += 1
                stats["bicycles"] += len(bikes)
                out.append({"kind": "dock" if r.kind == "docks" else "hoop", "c": c, "u": u, "road": level, "h": hs, "bikes": bikes,
                            "solid": _box(c, u, 1.0 if not bikes else depth - 0.2, 0.45 if bikes else 0.12)})
        elif r.kind == "deck":
            at = kerb.at(ring, s0)
            nrm = at and side(at[0], at[1], lanes)
            if nrm is None:
                stats["place_does_not_fit"] += 1
                continue
            c, u = at
            L, W = float(np.clip(r.length, 3.0, 10.0)), float(np.clip(r.width, 1.6, 2.0))
            c = c + nrm * (W / 2 + 0.02)
            foot = _box(c, u, L, W)
            if not roadway.contains(foot.buffer(-0.05)) or not roadway.contains(_box(c + nrm * (W / 2 + LANE / 2), u, L, LANE - 0.1)) or taken.hits(foot):
                stats["place_does_not_fit"] += 1
                continue
            taken.add(foot)
            units = [(c + u * ((k - (m - 1) / 2) * UNIT), u) for m in [max(1, int((L - 0.5) // UNIT))] for k in range(m)]
            out.append({"kind": "deck", "c": c, "u": u, "n": nrm, "road": True, "h": hs, "L": L, "W": W, "units": units, "solid": foot})
            design.finish(out[-1], "deck")
            stats["decks"] += 1; stats["tables"] += len(units); stats["parasols"] += len(out[-1]["shade"])
        else:  # terrace, kerbside, stall
            if r.kind == "kerbside":
                line, lring, ls = kerb, ring, s0
                near = 0.55
            else:
                sn = front.snap(r.geometry, SNAP_FRONT)
                if sn is None:
                    stats["terrace_far_from_front"] += 1
                    continue
                line, (lring, ls) = front, sn
                near = 0.45
            if not (np.isfinite(r.length) and np.isfinite(r.width)):      # a permit with no size in the register: the smallest terrace
                r = r._replace(length=r.length if np.isfinite(r.length) else 1.9, width=r.width if np.isfinite(r.width) else 0.6)
                stats["terrace_size_missing"] = stats.get("terrace_size_missing", 0) + 1
            L = float(np.clip(r.length, 1.9, 14.0))
            if r.kind == "stall":
                at = line.at(lring, ls)
                nrm = at and side(at[0], at[1], open_ground)
                if nrm is None:
                    stats["terrace_no_room"] += 1
                    continue
                c, u = at
                L, W = min(L, 4.0), float(np.clip(r.width, 0.5, 0.9))
                c = c + nrm * (0.08 + W / 2)
                foot = _box(c, u, L, W)
                if not open_ground.contains(foot) or blocked(foot) or taken.hits(foot) or not open_ground.contains(Point(*(c + nrm * (W / 2 + PASS)))):
                    stats["terrace_no_room"] += 1
                    continue
                taken.add(foot)
                out.append({"kind": "stall", "c": c, "u": u, "n": nrm, "road": False, "h": hs, "L": L, "W": W, "solid": foot})
                stats["stalls"] += 1
                continue
            kerbside = r.kind == "kerbside"
            rows = min(3, max(1, int((r.width + 0.25) // ROW)))
            cols = max(1, int(L // UNIT))
            units, feet, aisles, depths = [], [], [], []
            wide = split = False
            # Treat the permitted depth as occupied space, excluding the public aisle.
            # Choose the arrangement once so an adjacent column cannot close that aisle.
            anchor = line.at(lring, ls)
            edge = kerb.snap(lring.interpolate(ls), 7.5) if not kerbside and r.width >= 2.4 else None
            across = False
            if anchor and edge:
                origin = anchor[0]
                normal = side(origin, anchor[1], open_ground)
                dist = edge[0].distance(Point(origin))
                across = normal is not None and dist >= 2.85 and roadway.intersects(Point(origin + normal * (dist + .15)))
            for k in range(cols):
                at = line.at(lring, ls + (k - (cols - 1) / 2) * UNIT)
                nrm = at and side(at[0], at[1], open_ground)
                if nrm is None:
                    continue
                c, _ = at
                u = np.array([nrm[1], -nrm[0]])  # left normal always points away from the support
                space = not kerbside and r.width >= 2.6 and open_ground.contains(_box(c + nrm * 2.8, u, 1.8, 5.4))
                # A deep permit may reach the kerb. Keep its middle open all the way along.
                offsets = [near + j * (1.32 if space else ROW) for j in range(rows)]
                if across:
                    offsets = [near, edge[0].distance(Point(c)) - .55]
                    if offsets[-1] < near + .72 + PASS or not roadway.intersects(Point(c + nrm * (offsets[-1] + .7))):
                        offsets.pop()
                # Try the deepest group first, then fall back to fewer rows.
                while offsets:
                    centres = [c + nrm * d for d in offsets]
                    group = [_box(cc, u, 1.7, 0.72) for cc in centres]
                    start = offsets[0 if across else -1] + 0.36
                    gap = offsets[-1] - .36 - start if across and len(group) > 1 else PASS
                    aisle = _box(c + nrm * (start + gap / 2), u, 1.7, gap)
                    if all(open_ground.contains(g) and not blocked(g) and not taken.hits(g)
                           and not any(g.intersects(f) for f in feet) for g in group + [aisle]) and not any(
                            g.intersects(a) for g in group for a in aisles):
                        units.extend((cc, u) for cc in centres)
                        feet.extend(group)
                        aisles.append(aisle)
                        depths.extend(range(len(group)))
                        split |= across and len(group) > 1
                        wide |= space and len(group) > 1
                        break
                    offsets.pop()
            if not units:
                stats["terrace_no_room"] += 1
                continue
            for g in feet + aisles:
                taken.add(g)
            c, u = units[0]
            corner = any(u @ t < 0.88 for _, t in units)
            plan = ("kerb" if kerbside else "corner" if corner else "passage" if split else
                    "square" if wide else "double" if max(depths) else "front")
            o = {"kind": "terrace", "c": c, "u": u, "road": False, "h": hs,
                 "units": units, "solids": feet, "depths": depths}
            design.finish(o, plan)
            out.append(o)
            stats["terraces"] += 1; stats["tables"] += len(units); stats["parasols"] += len(o["shade"])
    # under an arcade the ground is the houses' own and the City's register stops at the arches: a café or a restaurant
    # that OpenStreetMap gives seats outside (`seated`: its point) and that stands behind a gallery of a hand model has
    # its tables under the vault, a row along the wall at the back and a row behind the piers, the walk between them
    # left free, and a row under parasols outside the arches where the pavement has the room
    for gal in galleries:
        p0, p1 = (np.array(p, float) for p in gal["line"])
        length = float(np.hypot(*(p1 - p0)))
        if length < GALLERY_TERRACE:
            continue
        t = (p1 - p0) / length
        inn = np.array([-t[1], t[0]])                      # into the gallery, towards the wall at its back
        u = np.array([-inn[1], inn[0]])                    # the rows' direction: their chairs look out through the arches
        depth = float(gal["depth"])
        here = sorted((float((np.array([g.x, g.y]) - p0) @ t), g) for g in seated
                      if 0.0 <= (np.array([g.x, g.y]) - p0) @ t <= length and -1.0 <= (np.array([g.x, g.y]) - p0) @ inn <= depth + GALLERY_BEHIND)
        n_arch = int(gal.get("arches") or 0)               # the arches of the gallery, a pier at each end: the tables take whole arches
        bay = length / n_arch if n_arch else 0.0
        last = 0 if n_arch else 1.0
        for k, (s_, g) in enumerate(here):
            if n_arch:
                m_ = min(n_arch, max(2, int(round(GALLERY_TERRACE / bay))))
                a0 = int(np.clip(round(s_ / bay - m_ / 2), last, max(last, n_arch - m_)))
                a1 = min(a0 + m_, n_arch, int((here[k + 1][0] + s_) / 2 / bay) if k + 1 < len(here) else n_arch)
                if a1 - a0 < 2:
                    continue
                lo, hi, last = a0 * bay + 0.5, a1 * bay - 0.5, a1
            else:
                lo = float(np.clip(s_ - GALLERY_TERRACE / 2, last, max(last, length - 1.0 - GALLERY_TERRACE)))
                hi = min(lo + GALLERY_TERRACE, length - 1.0, (here[k + 1][0] + s_) / 2 if k + 1 < len(here) else length)
                last = hi + 0.6
            cols = int((hi - lo) // UNIT)
            if cols < 2:
                continue
            rng = np.random.default_rng(zlib.crc32(f"gallery{g.x:.1f}{g.y:.1f}".encode()))
            h = int(rng.integers(0, 65536))
            units, feet, depths = [], [], []
            for j in range(cols):
                base = p0 + t * (lo + (hi - lo) / 2 + (j - (cols - 1) / 2) * UNIT)
                for row, d in enumerate((depth - 0.62, 1.72, -1.25)):          # at the wall, behind the piers, outside the arches
                    c = base + inn * d
                    foot = _box(c, u, 1.7, 0.72)
                    if taken.hits(foot) or (row == 2 and (not open_ground.contains(_box(c - inn * 0.45, u, 1.7, 1.7)) or blocked(foot))):
                        continue
                    units.append((c, u)); feet.append(foot); depths.append(row)
            if len(units) < 2:
                stats["terrace_no_room"] += 1
                continue
            for f in feet:
                taken.add(f)
            outside = [j for j, d in enumerate(depths) if d == 2]
            out.append({"kind": "terrace", "c": units[0][0], "u": u, "road": False, "h": (h & 255, h >> 8), "units": units, "solids": feet,
                        "depths": depths, "plan": "gallery", "style": "royal", "shade": outside[::2],
                        # what is hung and stood in its arches (terraces.draw): the middle of each on the line of the arches
                        "arches": [p0 + t * (a + 0.5) * bay for a in range(a0, a1)] if n_arch else [], "bay": bay, "inn": inn, "deep": depth})
            stats["terraces"] += 1; stats["tables"] += len(units); stats["parasols"] += len(outside[::2])
            stats["under_galleries"] = stats.get("under_galleries", 0) + 1
    return out, stats


HAND_PITCH = 1.15              # a terrace laid out by hand: between the two rows of a pair
HAND_AISLE = 0.95              # the walk left between two pairs of rows
SCREEN_T = 0.08                # a windscreen's thickness, for the walker


def _hand_piece(e, p, si, front, open_ground, side, blocked, taken, stats):
    """One piece of a terrace laid out by hand (config/shopfronts.yaml, `terrace` with `at`): along the street front
    nearest its `at`, `length` metres of it, `depth` metres out. Its tables stand in pairs of rows, the chairs of each
    side by side with their backs to the wall and the table before them, an aisle between two pairs; a column is left
    free every `passage` columns, a way through to the front. The outer row may give some of its places to planter
    boxes (`planters`) and its middle one to a clipped shrub in a tub (`tub`); windscreens of glass stand across its
    ends (`screens`); square parasols stand over the tables of its outer row (`parasols`), each in a table or, with
    `span` or `back`, on the ground between the tables of a run of them. What does not fit the drawn
    pavement (a tree, a post, the free way along the kerb) is left out, table by table."""
    from .common import TO_L93
    X, Y = TO_L93.transform(*p["at"][:2])
    sn = front.snap(Point(X, Y), SNAP_FRONT)
    if sn is None:
        stats["terrace_far_from_front"] += 1
        return None
    lring, ls = sn
    L, D = float(p.get("length", 6.0)), float(p.get("depth", 2.4))
    cols = max(1, int(L // UNIT))
    every = int(p.get("passage", 4))
    aisle = float(p.get("aisle", HAND_AISLE))
    offs, d, k = [], 0.45, 0
    while d + 0.36 <= D + 1e-6:
        offs.append(d)
        d += HAND_PITCH if k % 2 == 0 else 0.72 + aisle
        k += 1
    offs = offs or [0.45]
    outer = len(offs) - 1
    planters = int(p.get("planters", 0) or 0)
    way = lambda k: every > 1 and (k + 1) % every == 0 and k != cols - 1
    tub_k = next((k for k in (cols // 2, cols // 2 - 1, cols // 2 + 1) if 0 <= k < cols and not way(k)), cols // 2)
    reach = max([float(a.get("reach", 1.8)) for a in (e.get("awning") if isinstance(e.get("awning"), list) else [e.get("awning")] if e.get("awning") else [])] or [0.0])
    cover = float(p.get("sheltered", reach))
    units, feet, depths, offs_of, pots, fixed, col_of = [], [], [], [], [], [], []
    ends = []
    # the columns, numbered from the left as seen from the street (as the front's lights are): u points to the left
    # of one who faces the front, and the street front may run either way
    along = [ls + (k - (cols - 1) / 2) * UNIT for k in range(cols)]
    a0, a1 = front.at(lring, along[0]), front.at(lring, along[-1])
    n0 = a0 and side(a0[0], a0[1], open_ground)
    if a1 and n0 is not None and cols > 1 and (a1[0] - a0[0]) @ np.array([n0[1], -n0[0]]) > 0:
        along = along[::-1]
    for k in range(cols):
        at = front.at(lring, along[k])
        nrm = at and side(at[0], at[1], open_ground)
        if nrm is None:
            continue
        c, _ = at
        u = np.array([nrm[1], -nrm[0]])
        ends.append((k, c, u, nrm))
        if way(k):
            continue                                          # the way through to the front
        for j, off in enumerate(offs):
            cc = c + nrm * off
            pot = None
            if j == outer and planters and (k % planters == 0 or k == cols - 1):
                pot = "planter"
            elif j == outer and p.get("tub") and k == tub_k:
                pot = "tub"
            foot = _box(cc, u, 1.7, 0.72) if pot is None else _box(cc, u, 1.2 if pot == "planter" else 0.7, 0.55 if pot == "planter" else 0.7)
            if not open_ground.contains(foot) or blocked(foot) or taken.hits(foot) or any(foot.intersects(f) for f in feet + fixed):
                continue
            if j == outer and not open_ground.contains(Point(*(c + nrm * (off + 0.36 + PASS)))):
                continue                                      # the free way along the kerb
            if pot:
                pots.append((cc, u, pot))
                fixed.append(foot)
                continue
            units.append((cc, u)); feet.append(foot); depths.append(j); offs_of.append(off); col_of.append(k)
    if not units:
        stats["terrace_no_room"] += 1
        return None
    for g in feet + fixed:
        taken.add(g)
    # the windscreens: across the terrace at an end, from the wall out (`left`, `right` as seen from the street)
    screens = []
    sc = p.get("screens")
    sc = {"at": sc} if isinstance(sc, str) else (sc or {})
    if sc.get("at") and len(ends) >= 1:
        (_, c0, u0, n0), (_, c1, u1, n1) = ends[0], ends[-1]
        first_left = len(ends) == 1 or (c1 - c0) @ u0 < 0     # u points to the left of one who faces the front
        lft, rgt = ((c0, u0, n0), (c1, u1, n1)) if first_left else ((c1, u1, n1), (c0, u0, n0))
        sd = float(sc.get("depth", min(D, cover) if cover else D))
        for name_, (c, u, n), sgn in (("left", lft, 1.0), ("right", rgt, -1.0)):
            if sc["at"] in (name_, "ends"):
                a = c + u * sgn * (UNIT / 2 + 0.05) + n * 0.12
                b = a + n * (sd - 0.12)
                g = Polygon(_bar(a, b, SCREEN_T)).buffer(0)
                if open_ground.contains(g) and not blocked(g):
                    screens.append((a, b))
                    fixed.append(g)
                    taken.add(g)
    # the parasols: over the tables of the outer row, every `every` of them; or (`span`, `back`) one over each run of
    # `span` tables side by side in that row, its mast between them and `back` metres in from them, on the ground
    pa = p.get("parasols")
    shade, masts = [], []
    if pa:
        pa = pa if isinstance(pa, dict) else {}
        row_ = [i for i, j in enumerate(depths) if j == max(depths)]
        span, back = max(1, int(pa.get("span", 1))), float(pa.get("back", 0.0))
        if span == 1 and back == 0:
            shade = row_[::max(1, int(pa.get("every", 2)))]
        else:
            runs = []                                         # tables in consecutive columns: no passage, tub, planter or gap between
            for i in sorted(row_, key=lambda i: col_of[i]):
                if runs and col_of[i] == col_of[runs[-1][-1]] + 1:
                    runs[-1].append(i)
                else:
                    runs.append([i])
            for run in runs:
                for g in (run[q:q + span] for q in range(0, len(run), span)):
                    uu = np.mean([units[i][1] for i in g], axis=0)
                    uu = uu / np.linalg.norm(uu)
                    vv = np.array([-uu[1], uu[0]])            # out to the street
                    tc = np.mean([units[i][0] for i in g], axis=0) + (0.1 - back) * vv
                    masts.append([float(tc[0]), float(tc[1]), float(uu[0]), float(uu[1])])
    h = zlib.crc32(f"hand{X:.1f}{Y:.1f}".encode()) & 0xFFFF
    o = {"kind": "terrace", "c": units[0][0], "u": units[0][1], "road": False, "h": (h & 255, h >> 8), "units": units, "solids": feet,
         "depths": depths, "offs": offs_of, "fixed": fixed, "pots": pots, "screens": screens, "place": si, "hand_shade": shade,
         **({"hand_masts": masts} if masts else {}),           # parasols standing on the ground, between tables
         "hand": {"chairs": p.get("chairs", "cane"), "livery": list(p.get("livery") or []), "frame": p.get("frame"), "top": p.get("top"),
                  "pedestal": p.get("pedestal", "black"), "cover": cover, "screen_height": float(sc.get("height", 1.6)),
                  "parasol": {"wash": (pa or {}).get("wash", "red"), "size": float((pa or {}).get("size", 3.0))} if pa else None,
                  "planter": p.get("planter_wash", "black")}}
    stats["terraces"] += 1; stats["tables"] += len(units); stats["parasols"] += len(shade) + len(masts)
    stats["terraces_by_hand"] = stats.get("terraces_by_hand", 0) + 1
    return o


# ---------------------------------------------------------------- shapes

def _plate(m, c, u, prof, w0, w1, z, col):
    """A flat outline `prof` (distance along u, height above z; any winding) standing in the vertical plane
    through u, given a thickness from w0 to w1 across it."""
    from .export import _triangulate
    prof = np.asarray(prof, float)
    v = np.array([-u[1], u[0]])
    P = lambda w: np.column_stack([c[0] + u[0] * prof[:, 0] + v[0] * w, c[1] + u[1] * prof[:, 0] + v[1] * w, z + prof[:, 1]])
    a, b = P(w0), P(w1)
    verts, tri = _triangulate(Polygon(prof))
    if len(tri):
        # _triangulate reorders the outline counter-clockwise; rebuild the two faces from its vertices
        Q = lambda w: np.column_stack([c[0] + u[0] * verts[:, 0] + v[0] * w, c[1] + u[1] * verts[:, 0] + v[1] * w, z + verts[:, 1]])
        t = np.asarray(tri).reshape(-1, 3)
        m.add(Q(w0), (-v[0], -v[1], 0), col, verts * 0.0, (0, 0), t.ravel())            # seen from -v the outline is counter-clockwise
        m.add(Q(w1), (v[0], v[1], 0), col, verts * 0.0, (0, 0), t[:, ::-1].ravel())
    k = len(prof)
    area = 0.5 * np.sum(prof[:, 0] * np.roll(prof[:, 1], -1) - np.roll(prof[:, 0], -1) * prof[:, 1])
    pos, nrm, idx = [], [], []
    for i in range(k):
        j = (i + 1) % k
        d = prof[j] - prof[i]
        ln = np.hypot(*d)
        if ln < 1e-4:
            continue
        o = np.array([d[1], -d[0]]) / ln * (1 if area > 0 else -1)   # outward, in the outline's plane
        n3 = (u[0] * o[0], u[1] * o[0], o[1])
        q = np.array([a[i], a[j], b[j], b[i]])
        g = np.cross(q[1] - q[0], q[2] - q[0])
        base = len(pos)
        pos += list(q); nrm += [n3] * 4
        idx += [base + x for x in ((0, 1, 2, 0, 2, 3) if g @ np.array(n3) > 0 else (0, 2, 1, 0, 3, 2))]
    if pos:
        m.add(np.array(pos), np.array(nrm), col, np.zeros((len(pos), 2)), (0, 0), idx)


def _disc(r, s, h, sides=8):
    a = np.arange(sides) / sides * 2 * np.pi + np.pi / sides
    return np.column_stack([s + r * np.cos(a), h + r * np.sin(a)])


def _wheel(m, c, u, s, r, z, col, sides=8, rim=0.07, w=0.02):
    """A wheel seen as its tyre: a flat ring either side and the tread, open in the middle."""
    v = np.array([-u[1], u[0]])
    a = np.arange(sides) / sides * 2 * np.pi + np.pi / sides
    ring = lambda rad, off: np.column_stack([c[0] + u[0] * (s + rad * np.cos(a)) + v[0] * off, c[1] + u[1] * (s + rad * np.cos(a)) + v[1] * off,
                                             z + r + rad * np.sin(a)])
    i = np.arange(sides); j = (i + 1) % sides
    for off, sgn in ((-w, -1.0), (w, 1.0)):
        quad = np.column_stack([i, j, j + sides, i, j + sides, i + sides] if sgn < 0 else [i, j + sides, j, i, i + sides, j + sides]).ravel()
        m.add(np.concatenate([ring(r, off), ring(r - rim, off)]), (v[0] * sgn, v[1] * sgn, 0), col, np.zeros((2 * sides, 2)), (0, 0), quad)
    out = np.concatenate([ring(r, -w), ring(r, w)])
    nrm = np.column_stack([u[0] * np.cos(a), u[1] * np.cos(a), np.sin(a)])
    m.add(out, np.concatenate([nrm, nrm]), col, np.zeros((2 * sides, 2)), (0, 0), np.column_stack([i, j + sides, j, i, i + sides, j + sides]).ravel())


def _bar(p, q, t):
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = q - p
    o = np.array([-d[1], d[0]]) / np.hypot(*d) * t / 2
    return np.array([p - o, q - o, q + o, p + o])


CAR_LEN = 3.7
CAR_BODY = np.array([(-1.80, 0.24), (1.80, 0.24), (1.85, 0.56), (1.22, 0.78), (-1.62, 0.82), (-1.85, 0.68)])
CAR_CABIN = np.array([(1.14, 0.76), (0.50, 1.33), (-0.98, 1.33), (-1.56, 0.80)])
CAR_ROOF = np.array([(0.56, 1.31), (0.50, 1.37), (-0.98, 1.37), (-1.04, 1.31)])


def add_car(m, c, u, z, hsh, scale=1.0):
    """One plain small car: a body up to the waistline, a narrower glazed cabin, a painted roof, two axles."""
    k = np.array([scale, 0.97 + 0.06 * (hsh[0] % 5) / 4]) * CAR_SIZE
    paint = (6, hsh[0], hsh[1], CAR)
    _plate(m, c, u, CAR_BODY * k, -CAR_W / 2, CAR_W / 2, z, paint)
    _plate(m, c, u, CAR_CABIN * k, -CAR_W / 2 + 0.14 * CAR_SIZE, CAR_W / 2 - 0.14 * CAR_SIZE, z, (6, hsh[0], hsh[1], 120))
    _plate(m, c, u, CAR_ROOF * k, -CAR_W / 2 + 0.12 * CAR_SIZE, CAR_W / 2 - 0.12 * CAR_SIZE, z, paint)
    for s in (-1.17, 1.15):
        _plate(m, c, u, _disc(0.29 * CAR_SIZE, s * scale * CAR_SIZE, 0.29 * CAR_SIZE), -CAR_W / 2 - 0.015, CAR_W / 2 + 0.015, z, (6, hsh[0], hsh[1], DARK))


def add_bicycle(m, c, u, z, hsh, paint):
    """A bicycle 1.7 m long standing along u: two wheels, a frame of four tubes, saddle and handlebar."""
    col = (6, hsh[0], hsh[1], (40, 160, 120, 200, DARK, 40)[paint % 6])
    dark = (6, hsh[0], hsh[1], DARK)
    for s in (-0.52, 0.52):
        _wheel(m, c, u, s, 0.33, z, dark)
    for p, q in (((-0.52, 0.33), (-0.18, 0.92)), ((-0.2, 0.82), (0.38, 0.84)), ((-0.08, 0.3), (0.38, 0.8)), ((0.52, 0.33), (0.34, 1.02))):
        _plate(m, c, u, _bar(p, q, 0.045), -0.02, 0.02, z, col)
    _plate(m, c, u, [(-0.32, 0.92), (-0.06, 0.92), (-0.06, 0.97), (-0.32, 0.97)], -0.07, 0.07, z, dark)
    _plate(m, c, u, [(0.31, 1.0), (0.37, 1.0), (0.37, 1.05), (0.31, 1.05)], -0.24, 0.24, z, dark)


def add_hoop(m, c, u, z, hsh):
    w, h, t = 0.42, 0.82, 0.05
    _plate(m, c, u, [(-w, -0.1), (-w + t, -0.1), (-w + t, h - t), (w - t, h - t), (w - t, -0.1), (w, -0.1), (w, h), (-w, h)],
           -t / 2, t / 2, z, (6, hsh[0], hsh[1], 40))


def add(m, o, z, timed=None, seat=None):
    """Draw one placed object on ground altitude z. `timed`: the TEXCOORD_1 that marks what is out only while
    the place it belongs to is open (export.py): the tables and parasols of a terrace, a pavement display."""
    from .export import _rect, add_prism, add_slab
    c, u, hsh = o["c"], o["u"], o["h"]
    v = np.array([-u[1], u[0]])
    col = lambda mat: (6, hsh[0], hsh[1], mat)
    if o["kind"] == "car":
        add_car(m, c, u, z, hsh, o["scale"])
    elif o["kind"] in ("hoop", "dock"):
        if o["kind"] == "hoop":
            add_hoop(m, c, u, z, hsh)
        else:
            add_prism(m, *(c + u * 0.55), 0.09, z - 0.05, z + 0.8, 5, col(120), taper=0.8)
        for off, along, paint in o["bikes"]:
            bh = (paint & 255, paint >> 8)
            add_bicycle(m, c + v * off + u * (along - (0.25 if o["kind"] == "dock" else 0.0)), u if paint % 2 or o["kind"] == "dock" else -u, z, bh,
                        5 if o["kind"] == "dock" else paint >> 3)
    elif o["kind"] in ("terrace", "deck"):
        terraces.draw(m, o, z, timed, seat)
    elif o["kind"] == "stall":
        since = len(m.uv1)
        L, W = o["L"], o["W"]
        for s in (-L / 2 + 0.15, L / 2 - 0.15):
            add_slab(m, _rect(c + u * s, u, v, 0.05, W - 0.1), z - 0.05, z + 0.72, col(80))
        add_slab(m, _rect(c, u, v, L, W), z + 0.72, z + 0.76, col(80), bottom=True)
        k = max(1, int(L // 0.62))
        for i in range(k):
            cc = c + u * ((i - (k - 1) / 2) * 0.62)
            add_slab(m, _rect(cc, u, v, 0.54, W - 0.12), z + 0.76, z + 0.92, col(80))
            add_slab(m, _rect(cc, u, v, 0.46, W - 0.2), z + 0.92, z + 0.99, col((255, 160, 200, 255, 120)[(hsh[0] + i * 3) % 5]))
        if timed:
            m.stamp(since, timed)


def solids(o):
    return o["solids"] if "solids" in o else [o["solid"]]
