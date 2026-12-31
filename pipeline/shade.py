"""What throws a shadow, seen from above: the height of the ground and of every roof on a 2 m grid, and
the trees. The viewer works out from it where the sun reaches (web/src/sun.ts); nothing here knows
the hour.

    out/shade.png    one grey level per 2 m: height above the lowest ground, in steps of `step` metres; north up
    out/shade.json   where the picture lies, its scale, and the trees as [x, y, crown radius, crown middle, crown half-height] in decimetres

Heights are the model's own (heights, infill, roofs, landmarks), so a shadow ends where the drawn roof
says it should: the eave at the block outline, the roof's two levels further in; a landmark model as a
stack of its outlines, each at its height (its limbs are left out, and nothing is thinner than a pixel).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import shapely
from PIL import Image, ImageDraw
from shapely.affinity import scale
from shapely.geometry import Point, Polygon

from . import grid, heights, infill, landmarks, lidar, roofs, test_area, trees
from .common import OUT, ground_altitude, load_origin

PICTURE, FACTS = OUT / "shade.png", OUT / "shade.json"
RES = 2.0        # metres per pixel
MARGIN = 80.0    # beyond the walkable area: what stands there still throws its shadow in
MIN_STEP = 0.5   # metres per grey level, more only where the relief needs it
THIN = 1.3       # metres: a column or a spire throws a shadow at least this wide each side, or it would miss the grid


def _fill(polys, values, nx, ny, to_px) -> np.ndarray:
    """The highest value of the polygons covering each pixel, -inf where there is none. Values in metres."""
    order = np.argsort(values, kind="stable")
    img = Image.new("I", (nx, ny), -(10 ** 6))
    draw = ImageDraw.Draw(img)
    holed = []
    for i in order:
        for p in getattr(polys[i], "geoms", [polys[i]]):
            if p.is_empty or p.geom_type != "Polygon":
                continue
            if len(p.interiors):
                holed.append((p, values[i]))
                continue
            draw.polygon([tuple(q) for q in to_px(np.asarray(p.exterior.coords))], fill=int(round(values[i] * 100)))
    out = np.asarray(img, dtype=np.float64) / 100.0
    out[out < -9000] = -np.inf
    for p, v in holed:   # a ring of building round a courtyard: the courtyard keeps what it had
        x0, y0, x1, y1 = p.bounds
        (c0, r1), (c1, r0) = to_px(np.array([[x0, y0], [x1, y1]]))
        c0, r0, c1, r1 = max(int(c0) - 1, 0), max(int(r0) - 1, 0), min(int(c1) + 2, nx), min(int(r1) + 2, ny)
        if c1 <= c0 or r1 <= r0:
            continue
        m = Image.new("L", (c1 - c0, r1 - r0), 0)
        d = ImageDraw.Draw(m)
        d.polygon([tuple(q) for q in to_px(np.asarray(p.exterior.coords)) - [c0, r0]], fill=1)
        for ring in p.interiors:
            d.polygon([tuple(q) for q in to_px(np.asarray(ring.coords)) - [c0, r0]], fill=0)
        part = out[r0:r1, c0:c1]
        part[np.asarray(m) > 0] = np.maximum(part[np.asarray(m) > 0], v)
    return out


def _landmark(lm: dict) -> list[tuple]:
    """What a landmark model throws a shadow with: (outline, height above the datum of the heights) pairs."""
    g, out = lm["ground"], []
    for p in lm["parts"]:
        poly, m = landmarks._poly(p["ring"]).buffer(0), p["model"]
        if m["type"] == "lathe":   # a tower or a spire: its outline, shrinking with height
            out += [(scale(poly, k, k, origin=tuple(m["centre"])), g + z) for z, k in m["profile"] if k > 0]
        else:
            out.append((poly, g + landmarks._top(m)))
    for h in lm.get("hand", []):
        if h["type"] == "box":
            out.append((Polygon(h["ring"]).buffer(0), g + float(h.get("top", h["z"][1]))))
        elif h["type"] == "spindle":
            out += [(Point(*h["centre"]).buffer(max(r, THIN), 6), g + z) for z, r in h["profile"] if r > 0]
    thick = lambda q: q if min(q.bounds[2] - q.bounds[0], q.bounds[3] - q.bounds[1]) >= 2 * THIN else q.centroid.buffer(THIN, 6)
    return [(thick(q), z) for q, z in out if not q.is_empty]


def run() -> dict:
    if PICTURE.exists() and FACTS.exists():
        return json.loads(FACTS.read_text())
    ox, oy = load_origin()
    x0, y0, x1, y1 = test_area.polygon().buffer(MARGIN).bounds
    if grid.CITY:                                         # on the city's grid the picture's points are the grid's: two areas' pictures lie on each other
        x0, y0 = ox + np.floor((x0 - ox) / RES) * RES, oy + np.floor((y0 - oy) / RES) * RES
        x1, y1 = ox + np.ceil((x1 - ox) / RES) * RES, oy + np.ceil((y1 - oy) / RES) * RES
    nx, ny = int(np.ceil((x1 - x0) / RES)), int(np.ceil((y1 - y0) / RES))
    to_px = lambda c: np.column_stack([(c[:, 0] - x0) / RES, (y1 - c[:, 1]) / RES])   # north up

    b = pd.concat([heights.load()[infill.COLS], infill.load()], ignore_index=True)
    marks = landmarks.load()
    b = b[~b.bid.isin([i for lm in marks for i in lm["bids"]])]   # the buildings a landmark model stands in for
    b = b[b.geometry.intersects(shapely.box(x0, y0, x1, y1))].reset_index(drop=True)
    prof = roofs.load()
    polys = list(b.geometry.values)
    # a shaped roof: the eave at the block outline, then its two levels; a flat one is its height throughout
    lv = np.array([[r.ground_z + v for v in prof[r.bid]] if r.bid in prof else [r.ground_z + r.height] * 3 for r in b.itertuples()])
    lv = lv.reshape(-1, 3)
    eave, z1, z2 = (_fill(polys, lv[:, k], nx, ny, to_px) for k in range(3))
    blk = roofs.blocks(b)
    in1 = np.isfinite(_fill([blk.buffer(-roofs.D1, join_style="mitre", mitre_limit=2.0)], [1.0], nx, ny, to_px))
    in2 = np.isfinite(_fill([blk.buffer(-roofs.D2, join_style="mitre", mitre_limit=2.0)], [1.0], nx, ny, to_px))
    roof = np.where(in2, z2, np.where(in1, z1, eave))
    casters = [c for lm in marks for c in _landmark(lm)]
    if casters:
        roof = np.maximum(roof, _fill([c[0] for c in casters], np.array([c[1] for c in casters]), nx, ny, to_px))

    gx, gy = np.meshgrid(x0 + (np.arange(nx) + 0.5) * RES, y1 - (np.arange(ny) + 0.5) * RES)
    if lidar.points() is not None:
        from . import terrain
        datum = ground_altitude() or float(lidar.sample_dtm(lidar.dtm(), [ox], [oy])[0])   # the viewer's zero: the ground at the origin, as in export
        ground = terrain.level(gx.ravel(), gy.ravel()).reshape(ny, nx)   # the drawn ground: the streets' sheet, the track bed in its zone
    else:
        datum = ground_altitude() or float(b.ground_z.mean())
        ground = np.full((ny, nx), datum)
    ground = np.where(np.isfinite(ground), ground, datum)
    # open water lies under its banks: its own level, not the streets' sheet, which is carried level across it. Left
    # at the sheet's height the whole river would lie under the ground, and in shadow at every hour
    from . import water as water_step
    wet = [(water_step.shape(o), float(o["level"])) for o in water_step.load()]
    if wet:
        level = -_fill([p for p, _ in wet], np.array([-v for _, v in wet]), nx, ny, to_px)      # the lowest where two overlap
        ground = np.where(np.isfinite(level), np.minimum(ground, level), ground)
    top = np.maximum(ground, roof) - datum
    lo = float(np.floor(top.min()))
    step = max(MIN_STEP, float(np.ceil((top.max() - lo) / 255 * 20) / 20))
    Image.fromarray(np.clip(np.rint((top - lo) / step), 0, 255).astype(np.uint8), "L").save(PICTURE, optimize=True)

    dm = lambda v: [int(round(float(q) * 10)) for q in v]
    # the trees as the export drew them (collision.json: x, y, trunk and crown radius, crown base, top), so that no shadow
    # falls from a tree it left out or from a crown it fitted over a quay wall (export._fit_trees); the register's else
    drawn = json.loads((OUT / "collision.json").read_text()).get("trees", []) if (OUT / "collision.json").exists() else []
    if drawn and all(len(t_) >= 6 for t_ in drawn):
        rows = [(x_, y_, cr_, (cb_ + h_) / 2, (h_ - cb_) / 2) for x_, y_, _, cr_, cb_, h_, *_ in drawn]
    else:
        rows = [(r.geometry.x - ox, r.geometry.y - oy, r.crown_r, (r.crown_base + r.height) / 2, (r.height - r.crown_base) / 2) for r in trees.load().itertuples()]
    facts = {
        "x0": round(x0 - ox, 2), "y1": round(y1 - oy, 2), "res": RES, "nx": nx, "ny": ny, "z0": lo, "step": step,
        "note": "shade.png: north up, one grey level per `step` metres above z0 (metres above the ground at the origin). trees: x, y, crown radius, height of the crown's middle above its ground, crown half-height, in decimetres",
        "trees": [dm(r) for r in rows],
    }
    FACTS.write_text(json.dumps(facts, separators=(",", ":")))
    return facts


if __name__ == "__main__":
    f = run()
    print(f["nx"], "x", f["ny"], "pixels of", f["res"], "m; step", f["step"], "m from", f["z0"], "m;", len(f["trees"]), "trees;", PICTURE.stat().st_size, "bytes")
