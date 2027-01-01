"""A map made of areas built by themselves: each cell is taken from the area that owns it.

The city is built an arrondissement at a time. Each arrondissement is an area of its own (`grid: city`): it
has its plan, its agreement, its hand models, its report, and it is built on the one origin and the one grid
of the whole city (config/city.json), so a cell has the same name and the same square whichever area made it.
The map is an area too (`parts: [paris3, paris10, ...]`), but it measures and draws nothing. This step:

  - gives every cell to one part. An arrondissement is built 100 m past its outline, so the cells along a
    border are made twice, once by each side, each with everything that stands in the cell. The cell goes to the
    part whose ground covers most of it; when both cover it whole, to the one whose outline holds its middle;
  - takes the cell's mesh from that part under a second name (a hard link, no copy) and gathers the map's own
    files from the owners' side files (gather.py): index, collision, hours, lamps, parks;
  - puts together what is not a cell's: the heightfield, the ground classes, the open water and the closed
    railway land, the markets, the shadow picture, the bridges and the railway for the mini map;
  - measures the seams: where two parts meet, how far their two grounds differ along the edge, and how much of
    a cell its owner did not build. Both are in the report.

After it the steps that look at the whole map run as for any area (path check, mini map, métro, traffic,
quarters, review). Adding an arrondissement to the map is: build it by itself, add its name to `parts`.
Changing a hand model is: build its arrondissement again (its export makes again only the cells the change
reaches); the map takes the cells that changed. A part whose neighbour's ground changed is exported again the
same way: only its cells along that neighbour are made again.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np
import shapely
import shapely.affinity
from PIL import Image
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from . import area, gather, issues, test_area
from .common import CELL, INTERIM, OUT, load_origin, own_origin

AREAS = area.ROOT / "data" / "areas"
RECORD = INTERIM / "compose.json"
SEAM = 0.05      # m: two parts' grounds further apart than this along an edge they share are reported


def _poly(rings):
    return Polygon(rings[0], rings[1:]).buffer(0)


def _rings(p):
    p = orient(p, 1.0)
    return [[[round(x, 2), round(y, 2)] for x, y in np.asarray(r.coords)[:-1]] for r in [p.exterior, *p.interiors]]


def _polys(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]


def _link(src, dst) -> bool:
    """`src` under the name `dst`; True when `dst` was not that file already."""
    if dst.exists():
        if os.path.samefile(src, dst):
            return False
        dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)
    return True


class Part:
    def __init__(self, name: str, frame: dict):
        self.name, self.out, self.interim = name, AREAS / name / "out", AREAS / name / "interim"
        top = self.out / "sides" / "_area.json"
        if not top.exists():
            raise SystemExit(f"{area.FILE}: the part {name} has not been built on the city's grid (no {top.relative_to(area.ROOT)}): "
                             f"give it `grid: city` and run `python -m pipeline.run --area {name}` first")
        self.top = json.loads(top.read_text())
        o = self.top["origin"]
        if abs(o["x"] - frame["x"]) > 1e-6 or abs(o["y"] - frame["y"]) > 1e-6 or abs(o["ground_altitude_ign69"] - frame["ground_altitude_ign69"]) > 1e-6:
            raise SystemExit(f"{area.FILE}: the part {name} was not built on the city's origin ({area.FRAME.name}): build it again")
        self.outline, self.ground = shapely.from_wkt(self.top["outline"]), shapely.from_wkt(self.top["built_on"])
        self.sides = {f.stem: f for f in (self.out / "sides").glob("cell_*.json")}
        ai = self.out / "art" / "index.json"
        self.art = json.loads(ai.read_text()).get("cells", {}) if ai.exists() else {}
        g = self.top["ground"]
        self.field = np.frombuffer((self.out / "cells" / g["file"]).read_bytes(), "<i2").reshape(g["ny"], g["nx"])
        self.gx0, self.gy0, self.res = g["x0"], g["y0"], g["res"]
        # a river's lower quays have a second field, on a lattice of its own: the corners of the ground's squares
        self.low, lg = None, g.get("low_grid")
        if g.get("low") and lg:
            self.low = np.frombuffer((self.out / "cells" / g["low"]).read_bytes(), "<i2").reshape(lg["ny"], lg["nx"])
            self.lx0, self.ly0, self.lres = lg["x0"], lg["y0"], lg["res"]

    def height(self, i, j, low=False):
        """The part's heightfield at the points (i, j) of the city's lattice of `res` metres, or that of its lower
        quays on theirs; and where it has one."""
        f, x0, y0, res = (self.low, self.lx0, self.ly0, self.lres) if low else (self.field, self.gx0, self.gy0, self.res)
        a, b = i - int(round(x0 / res)), j - int(round(y0 / res))
        ok = (a >= 0) & (a < f.shape[1]) & (b >= 0) & (b < f.shape[0])
        return f[np.clip(b, 0, f.shape[0] - 1), np.clip(a, 0, f.shape[1] - 1)], ok


def stale(parts: list[Part]) -> list[str]:
    """The parts that drew their margin before a neighbour's ground was written, or on an older state of it
    (export._one_ground): their cells along that neighbour would step against its own. They are exported again."""
    out = []
    for p in parts:
        for q in parts:
            f = q.out / "sides" / "_ground.npz"
            if q is not p and f.exists() and q.ground.intersects(p.ground) and p.top.get("ground_from", {}).get(q.name) != str(np.load(f)["state"]):
                out.append(p.name)
                break
    return out


def owners(parts: list[Part], ox: float, oy: float) -> dict[tuple[int, int], int]:
    """Which part each cell is taken from: the one whose ground covers most of it; of two that cover it alike,
    the one whose outline holds its middle, then the one with more of its outline in it, then the first named."""
    out = {}
    names = sorted({n for p in parts for n in p.sides})
    for n in names:
        ix, iy = (int(v) for v in n.split("_")[1:])
        box = shapely.box(ox + ix * CELL, oy + iy * CELL, ox + (ix + 1) * CELL, oy + (iy + 1) * CELL)
        best = None
        for k, p in enumerate(parts):
            if n in p.sides:
                score = (round(p.ground.intersection(box).area), p.outline.contains(box.centroid), round(p.outline.intersection(box).area), -k)
                if best is None or score > best[0]:
                    best = (score, k)
        out[(ix, iy)] = best[1]
    return out


def _tally(tops: list[dict], key: str) -> dict:
    """The parts' counts under `key`, added up; a mean and a maximum are the largest part's."""
    out: dict = {}
    for t in tops:
        gather.add(out, {k: v for k, v in (t.get(key) or {}).items() if not k.endswith(("_mean_m", "_max_m"))})
        for k, v in (t.get(key) or {}).items():
            if k.endswith(("_mean_m", "_max_m")):
                out[k] = max(out.get(k, 0), v)
    return out


def _heights(parts, own, ox, oy):
    """The map's heightfield: every owned cell from its owner, the rest from whichever part reaches there. And the
    seams: along each edge two owners share, how far their grounds are apart."""
    def joined(low):
        some = [p for p in parts if not low or p.low is not None]
        res = some[0].lres if low else some[0].res
        n = int(round(CELL / res))
        fields = [(p, (p.low, p.lx0, p.ly0) if low else (p.field, p.gx0, p.gy0)) for p in some]
        i0 = min(int(round(x0 / res)) for _, (f, x0, y0) in fields)
        j0 = min(int(round(y0 / res)) for _, (f, x0, y0) in fields)
        i1 = max(int(round(x0 / res)) + f.shape[1] for _, (f, x0, y0) in fields)
        j1 = max(int(round(y0 / res)) + f.shape[0] for _, (f, x0, y0) in fields)
        ii, jj = np.meshgrid(np.arange(i0, i1), np.arange(j0, j1))
        field, done = np.zeros(ii.shape, "<i2"), np.zeros(ii.shape, bool)
        for p in some:                                    # beyond the owned cells: the first part that reaches
            z, ok = p.height(ii, jj, low)
            take = ok & ~done
            field[take], done[take] = z[take], True
        for (ix, iy), k in own.items():
            if low and parts[k].low is None:
                continue
            a, b = ix * n - i0, iy * n - j0
            sl = (slice(max(b, 0), max(b + n + 1, 0)), slice(max(a, 0), max(a + n + 1, 0)))
            if not ii[sl].size:
                continue
            z, ok = parts[k].height(ii[sl], jj[sl], low)
            field[sl] = np.where(ok, z, field[sl])
        return field, {"x0": round(i0 * res, 3), "y0": round(j0 * res, 3), "res": res, "nx": int(field.shape[1]), "ny": int(field.shape[0])}
    res = parts[0].res
    n = int(round(CELL / res))
    field, at = joined(False)
    lower, low_at = joined(True) if any(p.low is not None for p in parts) else (None, None)
    seams = []
    for (ix, iy), k in own.items():
        for dx, dy in ((1, 0), (0, 1)):
            other = own.get((ix + dx, iy + dy))
            if other is None or other == k:
                continue
            t = np.arange(n + 1)
            i, j = ((ix + 1) * n + 0 * t, iy * n + t) if dx else (ix * n + t, (iy + 1) * n + 0 * t)
            (za, oka), (zb, okb) = parts[k].height(i, j), parts[other].height(i, j)
            # only where both built the ground: inside both parts' ground
            x, y = ox + i * res, oy + j * res
            both = oka & okb & shapely.contains_xy(parts[k].ground, x, y) & shapely.contains_xy(parts[other].ground, x, y)
            if both.any():
                d = np.abs(za[both].astype(float) - zb[both]) / 100
                w = int(np.argmax(d))
                seams.append({"cells": [gather_name(ix, iy), gather_name(ix + dx, iy + dy)], "parts": [parts[k].name, parts[other].name],
                              "max_m": round(float(d.max()), 2), "mean_m": round(float(d.mean()), 3),
                              "at": [round(float(i[both][w] * res), 1), round(float(j[both][w] * res), 1)]})
    return field, {"file": "ground.bin", "format": "int16 little-endian, centimetres, row-major from south-west",
                   **at, **({"low": "low.bin", "low_grid": low_at} if lower is not None else {})}, seams, lower


def gather_name(ix, iy) -> str:
    return f"cell_{ix}_{iy}"


def _shade(parts, own, ox, oy) -> None:
    """The shadow picture: each owned cell's heights from its owner's picture, the trees of each cell from its owner."""
    facts = []
    for p in parts:
        f, pic = p.out / "shade.json", p.out / "shade.png"
        if not (f.exists() and pic.exists()):
            return
        j = json.loads(f.read_text())
        facts.append((j, np.asarray(Image.open(pic), float) * j["step"] + j["z0"]))
    res = facts[0][0]["res"]
    c0 = min(int(round(j["x0"] / res)) for j, _ in facts)
    c1 = max(int(round(j["x0"] / res)) + j["nx"] for j, _ in facts)
    r1 = max(int(round(j["y1"] / res)) for j, _ in facts)                 # the top row's north edge, in pixels north of the origin
    r0 = min(int(round(j["y1"] / res)) - j["ny"] for j, _ in facts)
    top, done = np.zeros((r1 - r0, c1 - c0)), np.zeros((r1 - r0, c1 - c0), bool)
    where = lambda j: (slice(r1 - int(round(j["y1"] / res)), r1 - int(round(j["y1"] / res)) + j["ny"]), slice(int(round(j["x0"] / res)) - c0, int(round(j["x0"] / res)) - c0 + j["nx"]))
    for j, z in facts:
        sl = where(j)
        take = ~done[sl]
        top[sl][take], done[sl][take] = z[take], True
    n = int(round(CELL / res))
    trees = []
    for k, (j, z) in enumerate(facts):
        full = np.full(top.shape, np.nan)
        full[where(j)] = z
        for (ix, iy), o in own.items():
            if o == k:
                sl = (slice(max(r1 - (iy + 1) * n, 0), max(r1 - iy * n, 0)), slice(max(ix * n - c0, 0), max((ix + 1) * n - c0, 0)))
                top[sl] = np.where(np.isfinite(full[sl]), full[sl], top[sl])
        # a tree is its cell's: decimetres from the origin
        trees += [t for t in j["trees"] if own.get((int(np.floor(t[0] / 10 / CELL)), int(np.floor(t[1] / 10 / CELL)))) == k]
    lo = float(np.floor(top.min()))
    step = max(min(j["step"] for j, _ in facts), float(np.ceil((top.max() - lo) / 255 * 20) / 20))
    Image.fromarray(np.clip(np.rint((top - lo) / step), 0, 255).astype(np.uint8), "L").save(OUT / "shade.png", optimize=True)
    (OUT / "shade.json").write_text(json.dumps({"x0": round(c0 * res, 2), "y1": round(r1 * res, 2), "res": res, "nx": int(top.shape[1]), "ny": int(top.shape[0]),
                                                "z0": lo, "step": step, "note": facts[0][0]["note"], "trees": trees}, separators=(",", ":")))


def _markets(parts, own) -> int:
    """Each market once, from the part that owns the cell it stands in (else the first part that has it)."""
    seen, rows, note = {}, [], ""
    for k, p in enumerate(parts):
        f = p.out / "markets.json"
        if not f.exists():
            continue
        j = json.loads(f.read_text())
        note = note or j.get("note", "")
        for m in j["markets"]:
            mine = own.get((int(np.floor(m["at"][0] / CELL)), int(np.floor(m["at"][1] / CELL)))) == k
            if m["id"] not in seen or mine:
                seen[m["id"]] = (k, m)
    (OUT / "markets").mkdir(exist_ok=True)
    kept = set()
    for k, m in seen.values():
        rows.append(m)
        if m.get("file"):
            _link(parts[k].out / m["file"], OUT / m["file"])
            kept.add((OUT / m["file"]).name)
    for f in (OUT / "markets").iterdir():
        if f.name not in kept:
            f.unlink()
    (OUT / "markets.json").write_text(json.dumps({"markets": rows, "note": note}, separators=(",", ":")))
    return len(rows)


def run() -> dict:
    """The compose step: by default through the parts' stores (pipeline/make/map.py); with the switch `OLD_EXPORT=1`,
    the whole-map path below (`run_whole`), which gives the same files."""
    if not area.PARTS:
        raise SystemExit(f"{area.FILE} names no `parts`: it is an area built by itself (python -m pipeline.run)")
    if os.environ.get("OLD_EXPORT", "") not in ("", "0"):
        return run_whole()
    from .make import map as make_map
    return make_map.step()


def run_whole() -> dict:
    import geopandas as gpd
    if not area.PARTS:
        raise SystemExit(f"{area.FILE} names no `parts`: it is an area built by itself (python -m pipeline.run)")
    index_file = OUT / "cells" / "index.json"
    made_from = [AREAS / n / "out" / f for n in area.PARTS for f in ("cells/index.json", "markets.json", "shade.json")]
    newest = max((f.stat().st_mtime for f in [*made_from, area.FILE] if f.exists()), default=0)
    if index_file.exists() and RECORD.exists() and index_file.stat().st_mtime > newest:
        return json.loads(RECORD.read_text())
    t0 = time.time()
    frame = json.loads(area.FRAME.read_text())
    ox, oy = load_origin()
    parts = [Part(n, frame) for n in area.PARTS]
    again = stale(parts)
    for n in again:                                       # a part is another area: its export runs as its own process
        print(f"compose: {n} drew its margin before a neighbour's ground was there: exporting again the cells that changed", flush=True)
        subprocess.run([sys.executable, "-m", "pipeline.export"], cwd=area.ROOT, env={**os.environ, "AREA": n}, check=True)
    if again:
        parts = [Part(n, frame) for n in area.PARTS]
        if stale(parts):
            raise SystemExit(f"compose: {stale(parts)} still draw their margin on another ground than their neighbours': run the pipeline for each of them")
    own = owners(parts, ox, oy)
    walk = test_area.polygon()

    # A new shop kind moves the two trailing hours kinds (terrace, display). Parts
    # built before it still carry the old numbers. Only hours rows need remapping.
    kinds = max((p.top["kinds"] for p in parts), key=len)
    kind_ids = [[kinds.index(kind) for kind in p.top["kinds"]] for p in parts]

    # the cells: each mesh under a second name, each side file as its owner wrote it
    (OUT / "cells").mkdir(parents=True, exist_ok=True)
    sides, fresh, kept, built, holes, digests, side_digests = [], 0, set(), {p.name: 0 for p in parts}, [], {}, {}
    before = json.loads(RECORD.read_text()).get("digests", {}) if RECORD.exists() else {}   # what each mesh was when the map was last put together
    for (ix, iy), k in sorted(own.items()):
        p, name = parts[k], gather_name(ix, iy)
        s = json.loads(p.sides[name].read_text())
        if p.top["kinds"] != kinds:
            for row in s["hours"]["rows"]:
                row[2] = kind_ids[k][row[2]]
        if s.get("entry"):
            _link(p.out / "cells" / s["entry"]["file"], OUT / "cells" / s["entry"]["file"])
            digests[name] = hashlib.sha1((OUT / "cells" / s["entry"]["file"]).read_bytes()).hexdigest()[:16]
            fresh += before.get(name) != digests[name]
            kept.add(s["entry"]["file"])
            s["entry"]["from"] = p.name
            built[p.name] += 1
        sides.append(s)
        side_digests[name] = hashlib.sha1(json.dumps(s, separators=(",", ":")).encode()).hexdigest()[:16]   # what review.py goes by
        box = shapely.box(ox + ix * CELL, oy + iy * CELL, ox + (ix + 1) * CELL, oy + (iy + 1) * CELL)
        bare = box.intersection(walk).difference(p.ground.buffer(0.5)).area
        if bare > 1.0:
            holes.append({"cell": name, "part": p.name, "m2": round(bare), "at": [round(box.centroid.x - ox), round(box.centroid.y - oy)]})
    for f in (OUT / "cells").glob("*.glb"):
        if f.name not in kept:
            f.unlink()
    # the layer of what is painted on the walls (graffiti_rule.py), each cell's from the part that owns the cell, as
    # the cells are: linked, so that only a file that changed is copied
    art_index, art_new = {}, 0
    for (ix, iy), k in sorted(own.items()):
        p, name = parts[k], gather_name(ix, iy)
        ai = p.art.get(name)
        if ai:
            art_new += _link(p.out / "art" / ai["file"], OUT / "art" / ai["file"])
            art_index[name] = {**ai, "from": p.name}
    for f in (OUT / "art").glob("*.glb") if (OUT / "art").exists() else []:
        if f.stem not in art_index:
            f.unlink()
    if art_index or (OUT / "art").exists():
        (OUT / "art").mkdir(parents=True, exist_ok=True)
        (OUT / "art" / "index.json").write_text(json.dumps({"about": "the layer of what is painted on the walls, each cell's from the part that owns it",
                                                            "cells": art_index}, indent=1, sort_keys=True))

    field, ground, seams, lower = _heights(parts, own, ox, oy)
    (OUT / "cells" / "ground.bin").write_bytes(field.astype("<i2").tobytes())
    if lower is not None:
        (OUT / "cells" / "low.bin").write_bytes(lower.astype("<i2").tobytes())

    tops = [p.top for p in parts]
    st = area.get("start") or {}
    here = shapely.Point(*own_origin())
    if "x" in st:
        start = {"x": float(st["x"]), "y": float(st["y"]), "yaw": float(st.get("yaw", 0.0)), "note": "set in the area config"}
    else:                                                 # the start of the part that starts nearest the map's own origin
        start = min((t["start"] for t in tops), key=lambda s: np.hypot(s["x"] + ox - here.x, s["y"] + oy - here.y))
    cells_of = [shapely.union_all([shapely.box(ix * CELL, iy * CELL, (ix + 1) * CELL, (iy + 1) * CELL) for (ix, iy), o in own.items() if o == k] or [Polygon()]) for k in range(len(parts))]
    # open water and closed railway land: each part's, as far as its own cells go
    flat = lambda key: [q for k, t in enumerate(tops) for r in t.get(key, []) for q in _polys(_poly(r).intersection(cells_of[k]))]
    joined = lambda key: [_rings(q) for q in _polys(shapely.union_all(flat(key) or [Polygon()])) if q.area > 4.0]
    top = {
        "area": area.NAME, "title": area.TITLE, "origin": {"x": ox, "y": oy, "ground_altitude_ign69": frame["ground_altitude_ign69"]},
        "cell_size": CELL, "ground_model": tops[0]["ground_model"], "class_6": tops[0]["class_6"], "kinds": kinds,
        "start": start, "ground": ground, "railway": _tally(tops, "railway"), "streets_sheet": _tally(tops, "streets_sheet"),
        "gate_leaf": tops[0]["gate_leaf"], "flyover": area.get("flyover") or [],
        "shops": _tally(tops, "shops"), "life_rows": _tally(tops, "life_rows"),
        "bounds": [_rings(shapely.affinity.translate(q, -ox, -oy)) for q in _polys(walk)],
        "water": joined("water"), "closed": joined("closed"), "quays": joined("quays"), "low": joined("low"), "banks": _tally(tops, "banks"),
        "parts": {p.name: built[p.name] for p in parts},
    }
    index = gather.write(OUT, INTERIM, sides, top)
    os.utime(index_file)                                  # written only if it changed, but made now

    # the ground classes, for the path check, the mini map and the quarters: each part's, as far as its own cells go
    classes = {}
    for k, p in enumerate(parts):
        mine = shapely.affinity.translate(cells_of[k], ox, oy)
        for r in gpd.read_file(p.out / "ground_classes.gpkg").itertuples():
            classes.setdefault(r.cls, []).append(r.geometry.intersection(mine))
    gpd.GeoDataFrame({"cls": list(classes)}, geometry=[shapely.union_all(v) for v in classes.values()], crs=2154).to_file(OUT / "ground_classes.gpkg", driver="GPKG")
    for p in parts:                                       # one leaf of a park gate and the stroke alphabet are the same in every part
        if (p.out / "parks" / "leaf.glb").exists():
            _link(p.out / "parks" / "leaf.glb", OUT / "parks" / "leaf.glb")
        if (p.out / "lettering.json").exists():
            _link(p.out / "lettering.json", OUT / "lettering.json")
    markets = _markets(parts, own)
    _shade(parts, own, ox, oy)
    # what the steps after this one read of the steps before it: the bridges (path check) and the railway (mini map)
    bridges, seen = [], set()
    for p in parts:
        f = p.interim / "bridges.json"
        for b in json.loads(f.read_text()) if f.exists() else []:
            if b["id"] not in seen:
                seen.add(b["id"])
                bridges.append(b)
    (INTERIM / "bridges.json").write_text(json.dumps(bridges))
    rail: dict = {}
    for p in parts:
        f = p.interim / "railway.json"
        for key, rows in (json.loads(f.read_text()) if f.exists() else {}).items():
            had = {json.dumps(r) for r in rail.setdefault(key, [])}
            rail[key] += [r for r in rows if json.dumps(r) not in had]
    (INTERIM / "railway.json").write_text(json.dumps(rail))

    issues.clear("compose")
    wide = sorted((s for s in seams if s["max_m"] > SEAM), key=lambda s: -s["max_m"])
    if wide:
        w = wide[0]
        issues.found("seam_step", f"along {len(wide)} of the {len(seams)} cell edges where two arrondissements meet, their grounds are more than {SEAM * 100:.0f} cm apart "
                     f"(at most {w['max_m']} m, between {w['parts'][0]} and {w['parts'][1]})", n=len(wide), where=(w["at"][0] + ox, w["at"][1] + oy), step="compose")
    if holes:
        h = max(holes, key=lambda h: h["m2"])
        issues.found("cell_not_whole", f"{len(holes)} cell(s) reach past the ground their arrondissement was built on, {sum(h['m2'] for h in holes)} m2 of the map in all "
                     f"(most in {h['cell']}, of {h['part']})", n=len(holes), where=(h["at"][0] + ox, h["at"][1] + oy), step="compose")
    record = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(time.time() - t0, 1), "parts": {p.name: {"cells_made": len(p.sides), "cells_taken": built[p.name]} for p in parts},
              "cells": len(index["cells"]), "new_or_changed": fresh, "triangles": sum(c["triangles"] for c in index["cells"]), "bytes": sum(c["bytes"] for c in index["cells"]),
              "exported_again": again, "markets": markets, "art": {"cells": len(art_index), "copied": art_new, "triangles": sum(c["triangles"] for c in art_index.values())}, "seams": {"edges": len(seams), "over_5cm": len(wide), "max_m": max((s["max_m"] for s in seams), default=0.0),
                                            "mean_m": round(float(np.mean([s["mean_m"] for s in seams])), 3) if seams else 0.0, "widest": wide[:20]},
              "holes": holes, "digests": digests, "side_digests": side_digests}
    RECORD.write_text(json.dumps(record, indent=1))
    return record


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k not in ("holes", "digests", "side_digests")}, indent=1)[:3000])
    print(len(r["holes"]), "cells not whole")
