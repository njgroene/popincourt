"""Each front read from street photographs: is it brick, how warm is its wall, how wide are its bays.

The fronts are drawn by rule, one rule per period (eras.py, web/src/look.ts), and each rule has a few variants
(brick or stone, four washes, four bay widths) that a building used to draw by lot. This step looks at the building
itself and picks the variant that is like it:

  1. the catalogue's metadata for the area (panoramax.py: where each photograph was taken, when, with what);
  2. with no download, the photographs to fetch (`choose`): only those taken all round, standing 4 to 30 m in front
     of a street front and near enough square to it, with nothing built in the way; leafless months first, few
     tree crowns across the view, and no more photographs than the area's allowance (PER_KM2, or `fronts.photos`);
  3. those photographs in the 2048-pixel size, from the photograph hosts only (consent.PHOTO_HOSTS);
  4. each front set square: the footprint says where the wall stands and the roof profile how high, so every
     point of the wall has a place in the photograph;
  5. read by plain image arithmetic (`read`): the wall's colour is the commonest tone between the windows, leaves
     left out; the bays are the beat of dark and light along the wall;
  6. the readings of a building's views are put together and turned into the variant to draw (`run`).

A front that cannot be read (no photograph, leaves, a wall the footprint misplaces) keeps the variant it drew by
lot: the period's skin is always the fallback, and a wrong reading can only pick another skin of the same period.

What goes into the model is those few choices. No photograph, no crop of one and no colour sampled from one is
shipped: the colours stay the drawn washes of look.ts. The photographs stay under data/raw and are never committed.

`fronts: false` in the area's config leaves the step out; `fronts: {photos: N}` sets the allowance.
"""
from __future__ import annotations

import json
import os
import zlib
from collections import Counter, defaultdict

import numpy as np
import shapely
from shapely.geometry.polygon import orient

from . import area as area_cfg, consent, eras, heights, issues, roofs, shared
from .common import INTERIM, RAW, RAW_AREA

DIR = RAW_AREA / "fronts"
KEPT = "fronts/photos"                   # under data/raw: a photograph is the same file whichever area reads it (shared.py)
CHOICE = DIR / "choice.json"
GONE = DIR / "gone.json"                 # photographs the catalogue lists and the host no longer has: not asked for twice
SHEET = DIR / "sheet"
RESULT = INTERIM / "fronts.json"
STATS = INTERIM / "fronts_stats.json"
TAG = consent.FRONTS_TAG
# where each instance keeps its 2048-pixel files; the rest of the address follows from the photograph's id
STORE = {"ign": "https://panoramax-storage-public-fast.s3.gra.perf.cloud.ovh.net", "osm-fr": "https://panoramax.openstreetmap.fr"}
PER_KM2, PHOTO_MB = 900, 0.45            # photographs allowed per square kilometre; what one weighs, about
SEAM = 0.1                               # where other areas' photographs are on disk: this share of them again may be fetched new
MIN_FRONT, NEAR, FAR, SLANT = 5.0, 4.0, 30.0, 0.7        # a front's least length; how far in front of it; how far off square (tan)
VIEWS, TOP = 2, 4                        # views wanted per building; candidates kept per building
CAMERA, PXM = 2.2, 8                     # the camera's height above the street; pixels per metre on the wall
GROUND_FLOOR = 3.7
BAY = (1.7, 4.8)                         # the widths a bay may have
SEASON = {12: 1.0, 1: 1.0, 2: 1.0, 3: 0.95, 11: 0.85, 4: 0.75, 10: 0.7}       # leaves: the other months count 0.6


def wanted() -> bool:
    return area_cfg.get("fronts", True) is not False and area_cfg.get("eras", True) is not False


def photo_dir():
    """The folder of the photographs, shared between areas."""
    return shared.folder(KEPT)


def _outline(ground=None):
    """The area's outline; before it is made, what the config alone gives of it, else `ground` (what the plan knows
    of the area: the plan must not build the outline, which may need a download)."""
    from . import rebuild, test_area
    if test_area.OUT_FILE.exists() and not rebuild.stale():
        return test_area.polygon()
    o = test_area.outline_geometry()
    return o if o is not None else ground if ground is not None else test_area.polygon()


ON_DISK = "on_disk"   # `fronts: {photos: on_disk}`: only the photographs other areas have fetched on this ground; none is fetched


def allowance(ground=None) -> int:
    """The most photographs this area may fetch where no other area has fetched any. `ground`: see _outline."""
    f = area_cfg.get("fronts")
    if isinstance(f, dict) and f.get("photos") and f["photos"] != ON_DISK:
        return int(f["photos"])
    return int(round(PER_KM2 * _outline(ground).area / 1e6))


def elsewhere(outline):
    """What other areas have fetched here already: the ground whose fronts they chose photographs for (their
    outlines), and the photographs of theirs on disk that were taken on this area's ground, {id: file}."""
    import geopandas as gpd
    d = photo_dir()
    have = {e.name[:-4] for e in os.scandir(d) if e.name.endswith(".jpg")}
    grounds, at = [], {}
    for f in sorted(RAW.glob("areas/*/fronts/choice.json")):
        o = area_cfg.ROOT / "data" / "areas" / f.parent.parent.name / "out" / "test_area.geojson"
        if f == CHOICE or not o.exists():
            continue
        chosen = json.loads(f.read_text())["photos"]
        got = {pid: (p["x"], p["y"]) for pid, p in chosen.items() if pid in have}
        if len(got) < 0.9 * len(chosen):                 # its photographs are not on this disk: its ground is still to do
            continue
        at.update(got)
        grounds.append(gpd.read_file(o).to_crs(2154).geometry.iloc[0])
    if not at:
        return shapely.Polygon(), {}
    ids = list(at)
    here = shapely.contains(shapely.buffer(outline, 100.0), shapely.points(np.array([at[i] for i in ids])))
    return shapely.union_all(grounds), {i: d / f"{i}.jpg" for i, k in zip(ids, here) if k}


def to_fetch(ground=None) -> tuple[int, int, int]:
    """(the most photographs this area may still fetch, how many taken on its ground are on disk from other areas,
    their bytes). A photograph on disk costs nothing, so the allowance is on the new ones only: PER_KM2 over the
    ground no other area has photographed, and SEAM of what is on disk again, for the fronts along the seams and
    those only a photograph taken since can show."""
    cap = allowance(ground)
    o = _outline(ground)
    done, held = elsewhere(o)
    f = area_cfg.get("fronts")
    if isinstance(f, dict) and f.get("photos") == ON_DISK:    # an area cut from ground already photographed: it reads what is there
        return 0, len(held), sum(p.stat().st_size for p in held.values())
    if not held or (isinstance(f, dict) and f.get("photos")):
        return cap, len(held), sum(p.stat().st_size for p in held.values())
    new = PER_KM2 * o.difference(done).area / 1e6 + SEAM * len(held)
    return min(cap, int(round(new))), len(held), sum(p.stat().st_size for p in held.values())


def on_disk() -> tuple[int, int]:
    """Of the photographs chosen for this area: how many are on disk, and their bytes."""
    d = photo_dir()
    fs = [d / f"{p}.jpg" for p in json.loads(CHOICE.read_text())["photos"]] if CHOICE.exists() else []
    fs = [f for f in fs if f.exists()]
    return len(fs), sum(f.stat().st_size for f in fs)


def address(pid: str, instance: str) -> str | None:
    base = STORE.get(instance)
    return f"{base}/derivates/{pid[0:2]}/{pid[2:4]}/{pid[4:6]}/{pid[6:8]}/{pid[9:]}/sd.jpg" if base else None


def pending() -> int | None:
    """How many chosen photographs are still to fetch; None while nothing has been chosen."""
    if not CHOICE.exists():
        return None
    gone = set(json.loads(GONE.read_text())) if GONE.exists() else set()
    d = photo_dir()
    return sum(1 for p in json.loads(CHOICE.read_text())["photos"] if p not in gone and not (d / f"{p}.jpg").exists())


# ---------------------------------------------------------------------------------------------- which photographs

def _walls(b, era_of, prof):
    """The street fronts: every straight wall of a dated building at least MIN_FRONT long with open ground before it."""
    geoms = b.geometry.values
    tree = shapely.STRtree(geoms)
    rows = []
    for r in b.itertuples():
        if not era_of.get(r.bid) or r.bid.startswith("landmark:"):
            continue
        g = r.geometry if r.geometry.geom_type == "Polygon" else max(r.geometry.geoms, key=lambda q: q.area)
        ring = np.asarray(orient(g.simplify(0.4), 1.0).exterior.coords)
        wall = float(prof[r.bid][0] if r.bid in prof else r.height)
        if wall < 6.0:
            continue
        for a, c in zip(ring[:-1], ring[1:]):
            L = float(np.hypot(*(c - a)))
            if L >= MIN_FRONT:
                t = (c - a) / L
                rows.append((r.bid, a, c, L, t, np.array([t[1], -t[0]]), wall))
    if not rows:
        return [], tree
    out = shapely.points(np.array([(a + c) / 2 + 2.0 * n for _, a, c, _, _, n, _ in rows]))
    built = set(tree.query(out, predicate="within")[0].tolist())
    return [w for i, w in enumerate(rows) if i not in built], tree


def choose() -> dict:
    """Which photographs to read, and which front each is for. Nothing is downloaded but the metadata.

    Photographs already on disk (another area fetched them) are chosen from first, as far as they serve; new ones
    are then chosen only for the buildings still short of a view, and never more of them than `to_fetch` allows."""
    if CHOICE.exists():
        return json.loads(CHOICE.read_text())
    from scipy.spatial import cKDTree
    from . import panoramax, trees
    era_of, prof, b = eras.load(), roofs.load(), heights.load()
    items = panoramax.items()
    items = items[(items.field_of_view == 360) & items.source_instance.isin(list(STORE)) & items.azimuth.notna()].reset_index(drop=True)
    walls, built = _walls(b, era_of, prof)
    cap, _, _ = to_fetch()
    empty = {"allowance": cap, "fronts": len(walls), "photos": {}, "views": []}
    if not len(items) or not walls:
        DIR.mkdir(parents=True, exist_ok=True)
        CHOICE.write_text(json.dumps(empty))
        return empty
    px, py = items.x.to_numpy(), items.y.to_numpy()
    month, year = items.datetime.dt.month.to_numpy(), items.datetime.dt.year.to_numpy()
    season = np.array([SEASON.get(int(m), 0.6) for m in month]) * np.where(year >= 2023, 1.0, 0.85)
    kd = cKDTree(np.c_[px, py])
    t = trees.load()
    crowns = shapely.STRtree(shapely.buffer(t.geometry.values, np.maximum(t.crown_r.to_numpy(), 1.0))) if len(t) else None

    cand = []                                            # (wall, photo, score before sight lines)
    for wi, (bid, a, c, L, tt, n, wall) in enumerate(walls):
        mid = (a + c) / 2
        near = np.array(kd.query_ball_point(mid, FAR + 4.0), dtype=int)
        if not len(near):
            continue
        dx, dy = px[near] - mid[0], py[near] - mid[1]
        ahead, along = dx * n[0] + dy * n[1], np.abs(dx * tt[0] + dy * tt[1])
        ok = (ahead >= NEAR) & (ahead <= FAR) & (along <= SLANT * ahead)
        near, ahead, along = near[ok], ahead[ok], along[ok]
        if not len(near):
            continue
        steep = np.degrees(np.arctan2(wall - CAMERA, ahead))
        s = (ahead / np.hypot(ahead, along)) * np.where((ahead >= 6) & (ahead <= 20), 1.0, 0.75) * np.where(steep > 62, 0.6, 1.0) * season[near]
        for k in np.argsort(-s)[:16]:
            cand.append((wi, int(near[k]), float(s[k])))
    # sight lines: to the middle of the wall and to its quarter points, from just in front of it
    lines, owner = [], []
    for ci, (wi, pi, _) in enumerate(cand):
        _, a, c, _, _, n, _ = walls[wi]
        for f in (0.5, 0.25, 0.75):
            q = a + f * (c - a) + 0.4 * n
            lines.append(shapely.LineString([(px[pi], py[pi]), (q[0], q[1])]))
            owner.append((ci, f))
    lines = np.array(lines, dtype=object)
    hit = set(built.query(lines, predicate="intersects")[0].tolist()) if len(lines) else set()
    leafy = Counter(crowns.query(lines, predicate="intersects")[0].tolist()) if crowns is not None and len(lines) else Counter()
    per = defaultdict(list)                              # building -> its views, best first
    for ci, (wi, pi, s) in enumerate(cand):
        mid_i = 3 * ci
        if mid_i in hit:
            continue
        clear = 1 + (mid_i + 1 not in hit) + (mid_i + 2 not in hit)
        if clear < 2:
            continue
        bare = SEASON.get(int(month[pi]), 0.6) >= 0.95
        s *= (1.0 if clear == 3 else 0.7) * (0.85 if bare else 0.55) ** min(leafy.get(mid_i, 0), 3)
        bid, a, c, L, *_ , wall = walls[wi]
        per[bid].append((s * min(L, 14.0) / 14.0, wi, pi))
    for bid in per:
        best, seen = [], set()
        for v in sorted(per[bid], reverse=True):
            if v[2] not in seen:
                best.append(v)
                seen.add(v[2])
        per[bid] = best[:TOP]
    # as few photographs as will do: the one that serves most buildings still short of views, again and again
    by_photo = defaultdict(list)
    for bid, vs in per.items():
        for s, wi, pi in vs:
            by_photo[pi].append((bid, s, wi))
    need = {bid: VIEWS for bid in per}
    gain = lambda pi: sum(s for bid, s, _ in by_photo[pi] if need[bid] > 0)
    import heapq
    photos, views = {}, []

    def take(pool, most):
        heap = [(-gain(pi), pi) for pi in pool]
        heapq.heapify(heap)
        taken = 0
        while heap and taken < most:
            g, pi = heapq.heappop(heap)
            now = gain(pi)
            if now < 0.3:
                if -g < 0.3:
                    break
                continue
            if now < -g - 1e-9:                          # others were chosen since: its worth has gone down
                heapq.heappush(heap, (-now, pi))
                continue
            r = items.iloc[pi]
            taken += 1
            photos[r.id] = {"instance": r.source_instance, "when": str(r.datetime)[:10], "camera": r.camera_model, "licence": r.licence,
                            "x": round(float(px[pi]), 2), "y": round(float(py[pi]), 2), "azimuth": round(float(r.azimuth), 1)}
            for bid, s, wi in by_photo[pi]:
                if need[bid] > 0:
                    need[bid] -= 1
                    _, a, c, L, _, _, wall = walls[wi]
                    views.append({"bid": bid, "photo": r.id, "a": [round(float(a[0]), 2), round(float(a[1]), 2)],
                                  "c": [round(float(c[0]), 2), round(float(c[1]), 2)], "wall": round(wall, 2), "score": round(s, 3)})
        return taken, any(gain(pi) >= 0.3 for _, pi in heap)

    kept_ids = {e.name[:-4] for e in os.scandir(photo_dir())}
    ids = items.id.to_numpy()
    kept, _ = take([pi for pi in by_photo if ids[pi] in kept_ids], len(by_photo))     # on disk: they cost nothing
    new, more = take([pi for pi in by_photo if ids[pi] not in kept_ids], cap)
    out = {"allowance": cap, "on_disk_already": kept, "new": new, "allowance_used_up": bool(more),
           "fronts": len(walls), "round_photographs_in_the_catalogue": int(len(items)),
           "buildings_before_a_camera": len({walls[wi][0] for wi, _, _ in cand}),
           "buildings_with_a_view": len({v["bid"] for v in views}), "buildings_with_a_front": len({w[0] for w in walls}),
           "photos": photos, "views": views}
    DIR.mkdir(parents=True, exist_ok=True)
    CHOICE.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False))
    return out


def fetch(choice: dict) -> tuple[int, int]:
    """The chosen photographs not yet on disk. Returns (on disk, gone from their host)."""
    from .reference import _fetch
    d = photo_dir()
    gone = json.loads(GONE.read_text()) if GONE.exists() else {}
    for pid, p in choice["photos"].items():
        dest = d / f"{pid}.jpg"
        if dest.exists() or pid in gone:
            continue
        why = _fetch(address(pid, p["instance"]), dest, TAG)
        if why:
            gone[pid] = why
            GONE.write_text(json.dumps(gone, indent=1))
    return sum((d / f"{p}.jpg").exists() for p in choice["photos"]), sum(p in gone for p in choice["photos"])


# ---------------------------------------------------------------------------------------------- reading a front

def square(im: np.ndarray, p: dict, v: dict) -> np.ndarray:
    """The wall of one view set square: PXM pixels a metre, from 1 m above the wall's top down to the pavement."""
    H, W = im.shape[:2]
    a, c = np.array(v["a"]), np.array(v["c"])
    cam = np.array([p["x"], p["y"]])
    L = float(np.hypot(*(c - a)))
    t = (c - a) / L
    if (cam - a)[0] * t[1] - (cam - a)[1] * t[0] < 0:    # run the wall left to right as the camera sees it
        a, t = c, -t
    U, V = np.meshgrid(np.arange(0, L, 1 / PXM), np.arange(v["wall"] + 1.0, 0.0, -1 / PXM))
    X, Y, Z = a[0] + U * t[0] - cam[0], a[1] + U * t[1] - cam[1], V - CAMERA
    az = np.degrees(np.arctan2(X, Y)) - p["azimuth"]
    el = np.degrees(np.arctan2(Z, np.hypot(X, Y)))
    col = ((az / 360.0 + 0.5) % 1.0 * W).astype(int) % W
    row = np.clip(((0.5 - el / 180.0) * H).astype(int), 0, H - 1)
    return im[row, col]


def _beat(profile: np.ndarray, lo: float, hi: float) -> tuple[float, float]:
    """The length (m) at which a profile repeats, and how strongly (0 to 1); (0, 0) when it does not."""
    n = len(profile)
    if n < int(2.2 * lo * PXM):
        return 0.0, 0.0
    k = max(3, int(1.3 * hi * PXM) | 1)
    pad = np.pad(profile, k // 2, mode="edge")
    x = profile - np.convolve(pad, np.ones(k) / k, mode="valid")[:n]
    x = x - x.mean()
    if x.std() < 1e-4:
        return 0.0, 0.0
    ac = np.correlate(x, x, mode="full")[n - 1:] / (np.arange(n, 0, -1) * x.var())
    i0, i1 = int(lo * PXM), min(int(hi * PXM), n // 2)
    if i1 <= i0 + 2:
        return 0.0, 0.0
    seg = ac[i0:i1]
    peaks = [i for i in range(1, len(seg) - 1) if seg[i] >= seg[i - 1] and seg[i] >= seg[i + 1]]
    if not peaks:
        return 0.0, 0.0
    top = max(seg[i] for i in peaks)
    if top <= 0:
        return 0.0, 0.0
    first = next(i for i in peaks if seg[i] >= 0.8 * top)     # the shortest beat, not twice it
    return (i0 + first) / PXM, float(seg[first])


def read(sq: np.ndarray, wall: float) -> dict | None:
    """What one squared view says: quality (the share of the wall that is not leaves or sky), the wall's colour, and
    the bays' width with how sure it is. None when too little of the wall shows."""
    rgb = sq.astype(np.float32) / 255.0
    top, low = int(1.4 * PXM), int((wall + 1.0 - GROUND_FLOOR - 0.5) * PXM)      # rows: just under the cornice to above the shops
    if low - top < 3 * PXM or rgb.shape[1] < MIN_FRONT * PXM - 2:
        return None
    body = rgb[top:low]
    r, g, bl = body[..., 0], body[..., 1], body[..., 2]
    mx, mn = body.max(-1), body.min(-1)
    lum = 0.299 * r + 0.587 * g + 0.114 * bl
    sat = (mx - mn) / (mx + 1e-4)
    leaf = ((g > r * 1.04) & (g > bl * 1.06) & (sat > 0.12)) | ((g > r * 0.94) & (g > bl * 1.25) & (sat > 0.20) & (lum < 0.5))   # and olive, in shade
    # sky: blue, or the flat white of an overcast day (bright, colourless, nothing in it)
    rough = np.abs(np.diff(lum, axis=0, prepend=lum[:1])) + np.abs(np.diff(lum, axis=1, prepend=lum[:, :1]))
    sky = ((bl > r * 1.12) & (bl > g * 1.02) & (lum > 0.55)) | ((lum > 0.80) & (sat < 0.10) & (rough < 0.012))
    use = ~(leaf | sky)
    w = body.shape[1]
    core = np.zeros_like(use)
    core[:, int(0.12 * w):int(0.88 * w)] = True
    q = float(use[core].mean())
    # a wall that is where the footprint says shows little sky and is not lost in leaves; at night nothing can be told
    if q < 0.6 or float(sky[core].mean()) > SKY or float(np.median(lum[core])) < NIGHT:
        return None
    # the wall is the largest plain surface: the commonest brightness, and the middle colour of the pixels that have it
    pick = use & core
    hist, edges = np.histogram(lum[pick], bins=32, range=(0, 1))
    hist = np.convolve(hist, [0.25, 0.5, 0.25], mode="same")
    m = (edges[hist.argmax()] + edges[hist.argmax() + 1]) / 2
    tone = pick & (np.abs(lum - m) < 0.07)
    colour = np.median(body[tone], axis=0)
    flat = float(tone.sum() / max(pick.sum(), 1))                               # how much of what shows is that one tone
    dark = np.where(use, 1.0 - lum, np.nan)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            cols = np.nanmean(dark, axis=0)
    cols = np.where(np.isfinite(cols), cols, np.nanmean(cols) if np.isfinite(cols).any() else 0.0)
    bay, bay_sure = _beat(cols, *BAY)
    return {"q": round(q, 3), "colour": [round(float(x), 4) for x in colour], "flat": round(flat, 3),
            "bay": round(bay, 2), "bay_sure": round(bay_sure, 3),
            "length": round(w / PXM, 2)}


def _hsv(c) -> tuple[float, float, float]:
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*[float(x) for x in c])
    return h * 360.0, s, v


def _lab(c: np.ndarray) -> np.ndarray:
    c = np.asarray(c, dtype=float)
    lin = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = lin @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


# the washes of look.ts (eraWall), per period, for the four values of k: read here only to know which is warmer, greyer, paler
WASH = {1: [(0.958, 0.948, 0.918), (0.948, 0.928, 0.878), (0.920, 0.914, 0.892), (0.942, 0.902, 0.826)],
        2: [(0.950, 0.932, 0.878), (0.950, 0.932, 0.878), (0.945, 0.920, 0.852), (0.928, 0.918, 0.882)],
        3: [(0.950, 0.932, 0.878), (0.912, 0.902, 0.870), (0.954, 0.942, 0.905), (0.942, 0.912, 0.836)],
        6: [(0.920, 0.920, 0.905), (0.865, 0.870, 0.865), (0.905, 0.885, 0.835), (0.880, 0.890, 0.900)],
        7: [(0.945, 0.942, 0.930), (0.915, 0.885, 0.825), (0.910, 0.855, 0.815), (0.880, 0.880, 0.870)],
        8: [(0.950, 0.950, 0.945), (0.830, 0.710, 0.570), (0.640, 0.670, 0.710), (0.900, 0.880, 0.840)]}
BRICK_ERAS = (4, 5)
RED = (0, 1, 3)                           # the values of k that are red brick in look.ts (2 is yellow brick)


def brick(colour) -> str | None:
    """'red' or None, from a wall's colour: red brick is redder than any stone or render, and more coloured."""
    h, s, v = _hsv(colour)
    if v < DARK:                              # a soffit, a wall in deep shade: whatever its cast, not told
        return None
    if (s >= 0.27 and (h <= 27.0 or h >= 340.0)) or (s >= 0.15 and (h <= 14.0 or h >= 340.0)):
        return "red"
    return None                               # yellow brick has the colour of stone in sun: it is not told apart, and reads as stone


def _washes(readings: dict, era_of: dict) -> dict:
    """{bid: k}: for each period with several washes, each measured wall takes the wash that stands among the washes
    where its colour stands among the period's measured walls (warmer, greyer, paler), so no camera's cast matters."""
    out = {}
    for era, wash in WASH.items():
        bids = [b for b in readings if era_of.get(b) == era and readings[b].get("colour")]
        if len(bids) < 12:
            continue
        z = lambda x: (x - x.mean(0)) / (x.std(0) + 1e-6)
        seen = z(_lab(np.array([readings[b]["colour"] for b in bids]))) * np.array([0.3, 1.0, 1.0])
        want = z(_lab(np.array(wash))) * np.array([0.3, 1.0, 1.0])
        d = ((seen[:, None, :] - want[None, :, :]) ** 2).sum(-1)
        for b, row in zip(bids, d):
            ks = [k for k in range(4) if row[k] <= row.min() + 1e-9 or wash[k] == wash[int(row.argmin())]]
            out[b] = ks[zlib.crc32(b.encode()) % len(ks)]
    return out


def load() -> dict:
    """{bid: {"brick": bool, "k": 0-3, "bay": 0-3}} with only the keys that were read."""
    if not RESULT.exists() or not wanted():
        return {}
    return json.loads(RESULT.read_text())


SHARE_FROM = 30                           # fronts of a period that must have been read before their share of brick is believed


def brick_shares() -> dict:
    """{period: share of brick among the fronts read}, for the periods with enough read."""
    if not STATS.exists() or not wanted():
        return {}
    return {int(e): y / n for e, (y, n) in json.loads(STATS.read_text()).get("brick_share", {}).items() if n >= SHARE_FROM}


def by_share(h: int, second: int, share: float) -> dict:
    """For a front that was not read: brick or not by lot, with the share of brick the read fronts of its period have."""
    return {"brick": ((h * 251 + second * 13) % 1000) / 1000.0 < share}


def first_byte(h: int, era: int, f: dict) -> int:
    """The building's first hash byte with what was read put in: look.ts takes the bay width from h % 4, the wash from
    (h // 4) % 4 and brick from h % 3, so the byte is made again from those three, the rest left to the old hash."""
    a = f.get("bay", h % 4)
    k = f.get("k", (h // 4) % 4)
    res = [h % 3]
    if "brick" in f and era in BRICK_ERAS:
        is_brick = (lambda m: m == 2) if era == 4 else (lambda m: m < 2)
        res = [m for m in range(3) if is_brick(m) == f["brick"]]
    js = [j for j in range(16) if (a + 4 * k + 16 * j) % 3 in res]
    return a + 4 * k + 16 * js[(h >> 4) % len(js)]


def _bay_index(era: int, length: float, bay: float) -> int:
    """Which of the period's four bay widths gives this front the number of bays that was counted."""
    from .export import BAY_MARGIN, BAY_WIDTH
    w0, dw = BAY_WIDTH[era]
    span = length - 2 * BAY_MARGIN
    counted = span / bay
    return int(np.argmin([abs(max(np.floor(span / (w0 + k * dw)), 1) - counted) + 0.01 * k for k in range(4)]))


def run() -> dict | None:
    issues.clear("fronts")
    if not wanted():
        for f in (RESULT, STATS):
            f.unlink(missing_ok=True)
        print("fronts: left out by the area's config")
        return None
    from PIL import Image
    choice = choose()
    have, gone = fetch(choice)
    PHOTOS = photo_dir()
    era_of = eras.load()
    cache = DIR / "readings.json"                         # one reading per view; kept, so a second run reads nothing twice
    done = json.loads(cache.read_text()) if cache.exists() else {}
    by_photo = defaultdict(list)
    for v in choice["views"]:
        key = f"{v['bid']}|{v['photo']}"
        if key not in done and (PHOTOS / f"{v['photo']}.jpg").exists():
            by_photo[v["photo"]].append((key, v))
    for pid, vs in by_photo.items():
        try:
            im = np.asarray(Image.open(PHOTOS / f"{pid}.jpg").convert("RGB"))
        except Exception as e:                            # a file cut short
            for key, _ in vs:
                done[key] = {"unread": f"the photograph could not be opened ({type(e).__name__})"}
            continue
        for key, v in vs:
            done[key] = read(square(im, choice["photos"][pid], v), v["wall"]) or {"unread": "too little of the wall shows"}
    if by_photo:
        cache.write_text(json.dumps(done, separators=(",", ":")))
    # a building's views put together
    views = defaultdict(list)
    for v in choice["views"]:
        r = done.get(f"{v['bid']}|{v['photo']}")
        if r and "unread" not in r:
            views[v["bid"]].append(r | {"wall": v["wall"]})
    from .export import BAY_WIDTH
    readings, result = {}, {}
    for bid, rs in views.items():
        wts = np.array([r["q"] * r["flat"] for r in rs])
        colour = (np.array([r["colour"] for r in rs]) * wts[:, None]).sum(0) / wts.sum()
        readings[bid] = {"colour": colour.tolist()}
        era, out = era_of.get(bid, 0), {}
        if era in BRICK_ERAS:
            kind = brick(colour)
            out["brick"] = kind is not None
            if kind:
                out["k"] = RED[zlib.crc32(bid.encode()) % len(RED)]
        best = max(rs, key=lambda r: r["bay_sure"])
        w0, dw = BAY_WIDTH[era]                           # a beat far from the bays of the period is something else: not believed
        if best["bay_sure"] >= BAY_SURE and best["length"] >= 2.5 * best["bay"] and 0.75 * w0 <= best["bay"] <= 1.2 * (w0 + 3 * dw):
            out["bay"] = _bay_index(era, best["length"], best["bay"])
        result[bid] = out
    for bid, k in _washes(readings, era_of).items():
        result[bid].setdefault("k", k) if era_of.get(bid) not in BRICK_ERAS else None
    result = {b: f for b, f in sorted(result.items()) if f}
    unread = Counter(r["unread"] for r in done.values() if "unread" in r)
    with_view = {v["bid"] for v in choice["views"]}
    stats = {"buildings_with_a_front": choice.get("buildings_with_a_front", 0),
             "buildings_before_a_camera": choice.get("buildings_before_a_camera", 0), "buildings_with_a_view": len(with_view),
             "buildings_read": len(result), "photographs": have, "photographs_gone": gone, "allowance": choice["allowance"],
             "round_photographs_in_the_catalogue": choice.get("round_photographs_in_the_catalogue", 0),
             "megabytes": round(on_disk()[1] / 1024 ** 2, 1), "on_disk_already": choice.get("on_disk_already", 0),
             "allowance_used_up": choice.get("allowance_used_up", False),
             "views": len(choice["views"]), "views_unread": dict(unread),
             "read": {k: sum(k in f for f in result.values()) for k in ("brick", "k", "bay")},
             "brick": {"yes": sum(f.get("brick") is True for f in result.values()), "no": sum(f.get("brick") is False for f in result.values())}}
    # the share of brick among the fronts read, per brick period: the export gives the fronts not read the same share
    stats["brick_share"] = {str(e): [sum(f.get("brick") is True for b, f in result.items() if era_of.get(b) == e),
                                     sum("brick" in f for b, f in result.items() if era_of.get(b) == e)] for e in BRICK_ERAS}
    for f, text in ((RESULT, json.dumps(result, separators=(",", ":"))), (STATS, json.dumps(stats, indent=1))):
        if not f.exists() or f.read_text() != text:       # the export is made again when this is newer than its cells
            f.write_text(text)
    if stats["allowance_used_up"]:
        issues.found("fronts_allowance", f"the allowance of {choice['allowance']} new photographs was used up with buildings still short of a view",
                     todo=f"`fronts: {{photos: N}}` in {area_cfg.FILE.name} allows N new ones; then move {CHOICE.relative_to(area_cfg.ROOT)} aside, so that the step chooses again, and plan",
                     step="fronts")
    without = stats["buildings_with_a_front"] - len(result)
    if without:
        issues.found("fronts_not_read", f"{without} of {stats['buildings_with_a_front']} buildings with an open wall were not read from a photograph: "
                     f"{stats['buildings_with_a_front'] - stats['buildings_before_a_camera']} stand on no photographed street (courtyards mostly), "
                     f"{stats['buildings_before_a_camera'] - stats['buildings_with_a_view']} are hidden from every camera, "
                     f"{stats['buildings_with_a_view'] - len(result)} showed too little wall (leaves, sky, night, a wall the footprint misplaces); they keep the variant of their period drawn by lot",
                     step="fronts", n=without)
    if gone:
        issues.found("fronts_photographs_gone", f"{gone} photograph(s) the catalogue lists are no longer on their host", step="fronts", n=gone)
    print(f"fronts: {have} photograph(s), {stats['megabytes']} MB; {len(result)} buildings read of {stats['buildings_before_a_camera']} standing before a camera "
          f"(brick or not {stats['read']['brick']}, of them brick {stats['brick']['yes']}; wash {stats['read']['k']}; bays {stats['read']['bay']})")
    return stats


DARK = 0.25                              # the least light a wall may have for its brick to be told
SKY, NIGHT = 0.10, 0.22                   # the most sky a wall's view may hold; the least light
BAY_SURE = 0.40         # how strongly a beat must repeat to be believed


if __name__ == "__main__":
    import sys
    if "--choose" in sys.argv:
        c = choose()
        print(f"{len(c['photos'])} photograph(s) of {c.get('round_photographs_in_the_catalogue', 0)} taken all round, allowance {c['allowance']}; "
              f"{c.get('buildings_with_a_view', 0)} of {c.get('buildings_with_a_front', 0)} buildings with a front get a view; {len(c['views'])} views")
    else:
        run()
