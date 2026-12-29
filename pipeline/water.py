"""Open water at its own level: canals, basins, lock chambers, ponds.

LiDAR's ground class stops at the bank, so the ground model runs flat across the water at about the height
of the quays. The water is lower: half a metre in a canal basin, four metres in an empty lock chamber.
The same survey does measure it: returns off the water are classed as water (class 9). So each stretch
of open water (ground cover's `water`, one polygon as OpenStreetMap draws it: a basin, a chamber) gets
one level, in this order:

    water      the median of at least ten water returns inside it
    chamber    the median of at least ten ground returns inside it, if that lies below the bank:
               the survey classes the still water of a lock chamber, or its floor, as ground
    neighbours the mean of the levels of the stretches it touches, when those are known
    bank       0.15 m under the bank, when nothing was measured: a garden pond, a fountain's basin or a
               water mirror lies at the ground's level, and a canal is always measured

and never higher than 0.15 m under its bank. The export draws the water flat at that level, a quay wall
from the water up to the ground round it, and a lock gate where two stretches at different levels meet.

Output: <interim>/water.json, [{name, level, bank, source, returns, area_m2, ring}] (Lambert-93, altitudes
NGF). The raw tiles are read once for this; nothing is downloaded.
"""
from __future__ import annotations

import json

import numpy as np
import shapely
from shapely.geometry import Polygon

from . import grid, groundcover, issues, lidar
from .common import INTERIM, RAW, load_origin

OUT = INTERIM / "water.json"
WATER, GROUND = 9, 2
MIN_RETURNS = 10
UNDER_BANK, FREEBOARD = 0.15, 0.15
INSET = 1.5           # m in from the outline: returns at the very edge are the quay's


def shape(o: dict) -> Polygon:
    """A stretch of water as its polygon, islands cut out."""
    return Polygon(o["ring"], o.get("holes") or []).buffer(0)


def _returns(polys) -> np.ndarray:
    """x, y, z, class of the water and ground returns over the polygons and 4 m round them."""
    import laspy
    box = shapely.union_all(polys).buffer(5.0)
    x0, y0, x1, y1 = box.bounds
    acc = []
    for t in lidar.tiles() or []:
        f = RAW / "lidar" / t["url_npl"].rsplit("/", 1)[1]
        if not f.exists():
            continue
        with laspy.open(f) as rd:
            h = rd.header
            if h.maxs[0] < x0 or h.mins[0] > x1 or h.maxs[1] < y0 or h.mins[1] > y1:
                continue
            for ch in rd.chunk_iterator(4_000_000):
                x, y, c = np.asarray(ch.x), np.asarray(ch.y), np.asarray(ch.classification)
                m = ((c == WATER) | (c == GROUND)) & (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
                if m.any():
                    acc.append(np.column_stack([x[m], y[m], np.asarray(ch.z)[m], c[m]]))
    return np.concatenate(acc) if acc else np.zeros((0, 4))


def load() -> list[dict]:
    if OUT.exists():
        return json.loads(OUT.read_text())
    issues.clear("water")
    gc = groundcover.load()
    w = gc[(gc.cover == "water") & gc.intersects(grid.build_area())]
    polys = [p for g in w.geometry for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 4]
    names = [n for g, n in zip(w.geometry, w.name) for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 4]
    out: list[dict] = []
    if polys:
        P = _returns(polys)
        everything = shapely.union_all(polys)
        for p, name in zip(polys, names):
            inner = p.buffer(-INSET)
            inside = P[shapely.contains_xy(inner if not inner.is_empty else p, P[:, 0], P[:, 1])] if len(P) else P
            ring = p.buffer(4.0).difference(p.buffer(1.0)).difference(everything.buffer(1.0))
            on_bank = P[shapely.contains_xy(ring, P[:, 0], P[:, 1]) & (P[:, 3] == GROUND)] if len(P) and not ring.is_empty else P[:0]
            bank = float(np.median(on_bank[:, 2])) if len(on_bank) >= MIN_RETURNS else None
            if bank is None:                                   # no ground return round it: the ground model at its edge
                c = np.asarray(p.exterior.coords)
                bank = float(np.median(lidar.sample_dtm(lidar.dtm(), c[:, 0], c[:, 1])))
            wet, dry = inside[inside[:, 3] == WATER], inside[inside[:, 3] == GROUND]
            level, source, n = None, None, 0
            if len(wet) >= MIN_RETURNS:
                level, source, n = float(np.median(wet[:, 2])), "water", len(wet)
            elif len(dry) >= MIN_RETURNS and float(np.median(dry[:, 2])) < bank - 0.3:
                level, source, n = float(np.median(dry[:, 2])), "chamber", len(dry)
            out.append({"name": name if isinstance(name, str) and name else "", "level": level, "bank": round(bank, 2), "source": source, "returns": int(n),
                        "area_m2": round(p.area, 0), "ring": [[round(x, 2), round(y, 2)] for x, y in p.exterior.coords[:-1]],
                        # a river's islands: without them everything on an island lies "in" the river and takes its level
                        "holes": [[[round(x, 2), round(y, 2)] for x, y in h.coords[:-1]] for h in p.interiors if Polygon(h).area > 4]})
        shapes = [shape(o) for o in out]
        for _ in range(3):                                     # a chamber between two measured stretches; then the one beside it
            for o, s in zip(out, shapes):
                if o["level"] is None:
                    near = [q["level"] for q, t in zip(out, shapes) if q is not o and q["level"] is not None and t.distance(s) < 1.5]
                    if near:
                        o["level"], o["source"] = float(np.mean(near)), "neighbours"
        ox, oy = load_origin()
        for o, s in zip(out, shapes):
            if o["level"] is None:
                o["level"], o["source"] = o["bank"] - UNDER_BANK, "bank"
            o["level"] = round(min(o["level"], o["bank"] - FREEBOARD), 2)
            if o["source"] in ("neighbours", "bank") and o["area_m2"] >= 50:
                issues.found("water_level_not_measured", f"{o['name'] or 'a stretch of water'} ({o['area_m2']:.0f} m2): the survey has no return off its water",
                             fixed="set between the stretches it touches" if o["source"] == "neighbours" else f"set {UNDER_BANK} m under its bank",
                             where=(s.centroid.x, s.centroid.y), step="water")
    OUT.write_text(json.dumps(out, ensure_ascii=False))
    (INTERIM / "water_stats.json").write_text(json.dumps(
        {"stretches": [{k: v for k, v in o.items() if k not in ("ring", "holes")} | {"under_bank_m": round(o["bank"] - o["level"], 2)} for o in out]}, indent=1, ensure_ascii=False))
    return out


if __name__ == "__main__":
    for o in load():
        print(f"{o['name'] or '-':26s} {o['area_m2']:7.0f} m2  level {o['level']:6.2f}  bank {o['bank']:6.2f}  ({o['bank'] - o['level']:.2f} m under)  {o['source']}, {o['returns']} returns")
