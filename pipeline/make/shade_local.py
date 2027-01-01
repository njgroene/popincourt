"""The shadow picture (shade.py's out/shade.png) made again over a window only: what stands in a window, drawn into
the picture the present `shade` step made, with its scale (z0, step) kept.

shade.py draws the whole area in one picture, 2 m a pixel, heights above `z0` in steps of `step` (both from the
area's lowest and highest points). A swapped model changes the heights of a few hundred pixels. `block` works the
heights out over the window and a margin (what stands in the margin is needed: the blocks of roofs are cut round
the buildings there), as shade.run does, with the landmarks it is given and the meshes from other makers, and returns
the grey levels of the window's pixels; `patch` writes them into a copy of the picture.

If a new height is out of the picture's range (above z0 + 255 steps) it is clipped, and `patch` says so: the
present step must then be run again for the whole area (its scale changes every pixel).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import shapely
from PIL import Image

from .. import grid, heights, infill, landmarks, roofs, shade, water as water_step
from ..common import OUT, ground_altitude, load_origin

MARGIN = 40.0       # m round the window: the blocks of roofs and what else a pixel of the window is made from


def _casters_of_mesh(pos: np.ndarray, idx: np.ndarray) -> list:
    """A mesh from another maker as shade.py's casters: each triangle's outline at the height of its highest corner."""
    out = []
    for t in idx.reshape(-1, 3):
        p = pos[t]
        poly = shapely.Polygon(p[:, :2]).buffer(0)
        if poly.area > 0.01:
            out.append((poly, float(p[:, 2].max())))
    return out


def block(win, marks: list, meshes: list = (), facts: dict | None = None) -> tuple[np.ndarray, tuple, bool]:
    """(grey levels of the window's pixels, (row0, col0) of the window in the picture, clipped?). `win` in Lambert-93;
    `marks`: the landmarks (landmarks.load()'s records, the variant's among them); `meshes`: [(pos in Lambert-93 with
    altitudes, idx)] for parts from another maker."""
    facts = facts or json.loads(shade.FACTS.read_text())
    ox, oy = load_origin()
    RES = facts["res"]
    X0, Y1 = facts["x0"] + ox, facts["y1"] + oy                # the picture's top-left corner
    wx0, wy0, wx1, wy1 = win
    c0, c1 = max(0, int(np.floor((wx0 - X0) / RES))), min(facts["nx"], int(np.ceil((wx1 - X0) / RES)))
    r0, r1 = max(0, int(np.floor((Y1 - wy1) / RES))), min(facts["ny"], int(np.ceil((Y1 - wy0) / RES)))
    m = int(np.ceil(MARGIN / RES))                              # the window and its margin, on the picture's grid
    C0, C1, R0, R1 = max(0, c0 - m), min(facts["nx"], c1 + m), max(0, r0 - m), min(facts["ny"], r1 + m)
    x0, x1, y1, y0 = X0 + C0 * RES, X0 + C1 * RES, Y1 - R0 * RES, Y1 - R1 * RES
    nx, ny = C1 - C0, R1 - R0
    to_px = lambda c: np.column_stack([(c[:, 0] - x0) / RES, (y1 - c[:, 1]) / RES])
    box = shapely.box(x0, y0, x1, y1)

    b = pd.concat([heights.load()[infill.COLS], infill.load()], ignore_index=True)
    b = b[~b.bid.isin([i for lm in marks for i in lm["bids"]])]
    b = b[b.geometry.intersects(box)].reset_index(drop=True)
    prof = roofs.load()
    polys = list(b.geometry.values)
    lv = np.array([[r.ground_z + v for v in prof[r.bid]] if r.bid in prof else [r.ground_z + r.height] * 3 for r in b.itertuples()]).reshape(-1, 3)
    eave, z1, z2 = (shade._fill(polys, lv[:, k], nx, ny, to_px) for k in range(3))
    if len(b):
        blk = roofs.blocks(b)
        in1 = np.isfinite(shade._fill([blk.buffer(-roofs.D1, join_style="mitre", mitre_limit=2.0)], [1.0], nx, ny, to_px))
        in2 = np.isfinite(shade._fill([blk.buffer(-roofs.D2, join_style="mitre", mitre_limit=2.0)], [1.0], nx, ny, to_px))
        roof = np.where(in2, z2, np.where(in1, z1, eave))
    else:
        roof = eave
    casters = [c for lm in marks for c in shade._landmark(lm) if c[0].intersects(box)]
    for pos, idx in meshes:
        casters += _casters_of_mesh(pos, idx)
    if casters:
        roof = np.maximum(roof, shade._fill([c[0] for c in casters], np.array([c[1] for c in casters]), nx, ny, to_px))
    gx, gy = np.meshgrid(x0 + (np.arange(nx) + 0.5) * RES, y1 - (np.arange(ny) + 0.5) * RES)
    from .. import lidar, terrain
    datum = ground_altitude() or float(lidar.sample_dtm(lidar.dtm(), [ox], [oy])[0])
    ground = terrain.level(gx.ravel(), gy.ravel()).reshape(ny, nx)
    ground = np.where(np.isfinite(ground), ground, datum)
    wet = [(water_step.shape(o), float(o["level"])) for o in water_step.load()]
    if wet:
        level = -shade._fill([p for p, _ in wet], np.array([-v for _, v in wet]), nx, ny, to_px)
        ground = np.where(np.isfinite(level), np.minimum(ground, level), ground)
    top = np.maximum(ground, roof) - datum
    q = np.rint((top - facts["z0"]) / facts["step"])
    clipped = bool((q > 255).any() or (q < 0).any())
    g = np.clip(q, 0, 255).astype(np.uint8)
    return g[r0 - R0:r1 - R0, c0 - C0:c1 - C0], (r0, c0), clipped


def patch(picture_bytes: bytes, blocks: list) -> bytes:
    """The picture with each (grey levels, (row0, col0)) block written into it, saved as shade.py saves it."""
    import io
    img = np.array(Image.open(io.BytesIO(picture_bytes)))
    for g, (r0, c0) in blocks:
        img[r0:r0 + g.shape[0], c0:c0 + g.shape[1]] = g
    buf = io.BytesIO()
    Image.fromarray(img, "L").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


if __name__ == "__main__":                                 # a check: the window made again with nothing changed
    import sys
    import time
    from . import store
    store.arrondissement()                                # reads the arrondissement's shadow picture and landmarks
    t = time.time()
    x, y, r = (float(v) for v in sys.argv[1:4])
    g, (r0, c0), cl = block((x - r, y - r, x + r, y + r), landmarks.load())
    img = np.array(Image.open(shade.PICTURE))
    have = img[r0:r0 + g.shape[0], c0:c0 + g.shape[1]]
    print(f"{g.shape} pixels in {time.time() - t:.2f} s; differ from the present picture: {int((have != g).sum())}; clipped {cl}")
