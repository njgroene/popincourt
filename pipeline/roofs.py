"""Roof shapes from LiDAR HD.

A Paris block is a ring of buildings sharing party walls, and its roofs slope back from the street
front and from the courtyard side, not from the party walls. So a roof is described by how its height
changes with distance from the outline of the *block* (touching buildings merged, courtyards kept as
holes), measured from the building-class points over each footprint:
    eave    height at the outline (where the wall stops and the roof starts)
    z1      height D1 metres in from the outline (top of the steep lower slope of a mansard)
    z2      height D2 metres in and beyond (the upper roof)
Each is the median of the points in a band of distances; the eave is extrapolated from the first two
bands, because points right at the outline are a mix of cornice, gutter and facade.
The values are forced to rise inwards (eave <= z1 <= z2). A roof that rises less than FLAT_BELOW between
eave and z2 is flat. No chimneys, dormers or ridges that fall away again: a roof whose middle is lower
than its edge comes out flat at its edge height.
Output: data/interim/roofs.json, building id -> [eave, z1, z2] in metres above the building's ground.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import shapely

from . import heights, infill, lidar
from .common import INTERIM

OUT = INTERIM / "roofs.json"
D1, D2 = 2.0, 5.0
FLAT_BELOW, MIN_PTS, MAX_RISE = 1.0, 40, 9.0


def blocks(b) -> shapely.Geometry:
    """Touching buildings merged; gaps under 0.6 m closed; courtyards stay open."""
    u = shapely.union_all(b.geometry.values)
    return u.buffer(0.3, join_style="mitre").buffer(-0.3, join_style="mitre")


def load() -> dict:
    if OUT.exists():
        return json.loads(OUT.read_text())
    out: dict[str, list[float]] = {}
    pts = lidar.points()
    if pts is not None:
        b = pd.concat([heights.load()[infill.COLS], infill.load()], ignore_index=True)
        outline = blocks(b).boundary
        p = pts["building"]
        p = p[np.argsort(p[:, 0], kind="stable")]
        for r in b.itertuples():
            x0, y0, x1, y1 = r.geometry.bounds
            c = p[np.searchsorted(p[:, 0], x0):np.searchsorted(p[:, 0], x1, side="right")]
            c = c[(c[:, 1] >= y0) & (c[:, 1] <= y1)]
            c = c[shapely.contains_xy(r.geometry, c[:, 0], c[:, 1])] if len(c) else c
            if len(c) < MIN_PTS:
                continue
            h = c[:, 2] - r.ground_z
            keep = h > r.height - 12.0  # drop hits on facades, low annexes and courtyard clutter
            c, h = c[keep], h[keep]
            near = outline.intersection(r.geometry.buffer(D2 + 3))
            if near.is_empty or len(c) < MIN_PTS:
                continue
            d = shapely.distance(shapely.points(c[:, :2]), near)
            band = lambda lo, hi: h[(d >= lo) & (d < hi)]
            a, m1, m2, deep = band(0.3, 1.2), band(1.2, 2.8), band(2.8, 5.0), band(5.0, 1e9)
            if len(a) < 8 or len(m1) < 8:
                continue
            za, z1 = float(np.median(a)), float(np.median(m1))
            eave = za - 0.75 * max(z1 - za, 0.0) * (0.75 / 1.25)  # back from the band's middle (0.75 m) to the outline
            top = float(np.median(deep)) if len(deep) >= 8 else float(np.median(m2)) if len(m2) >= 8 else z1
            z1 = max(z1, eave)
            z2 = max(top, z1)
            if z2 - eave < FLAT_BELOW:
                continue
            eave = max(eave, z2 - MAX_RISE, 2.5)
            out[r.bid] = [round(eave, 2), round(max(z1, eave), 2), round(max(z2, eave), 2)]
    OUT.write_text(json.dumps(out))
    return out


if __name__ == "__main__":
    r = load()
    a = np.array(list(r.values()))
    b = pd.concat([heights.load()[infill.COLS], infill.load()], ignore_index=True)
    print(len(r), "of", len(b), "buildings get a shaped roof; the rest stay flat")
    print("eave p10/50/90:", np.percentile(a[:, 0], [10, 50, 90]).round(1), "rise to z1:", np.percentile(a[:, 1] - a[:, 0], [10, 50, 90]).round(1),
          "rise to z2:", np.percentile(a[:, 2] - a[:, 0], [10, 50, 90]).round(1))
