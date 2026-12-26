"""Métro entrances: the stairs down from the street, from OpenStreetMap.

An entrance is an OSM node `railway=subway_entrance` with a `highway=steps` way ending on it. The way
gives where the stairs are and which way they run; its `incline` tag (up/down along the way) tells the
street end from the bottom end. Without the tag the entrance node is taken as the bottom, which is how
every tagged entrance in the area is mapped. Entrance nodes with no steps way are left out.
OSM gives no width and no depth: WIDTH is assumed, and the depth is STEP_RISE per step of `step_count`,
or DEPTH when there is no count.
"""
from __future__ import annotations

import numpy as np

from . import grid, osm, test_area

WIDTH, LANDING, DEPTH, STEP_RISE = 2.6, 1.2, 3.0, 0.16


def load() -> list[dict]:
    area, ta = grid.build_area(), test_area.polygon()
    nodes = osm.nodes(lambda t: t.get("railway") == "subway_entrance")
    nodes = nodes[nodes.within(area)]
    steps = osm.ways(lambda t: t.get("highway") == "steps")
    out, missing = [], 0
    for n in nodes.itertuples():
        near = steps[steps.distance(n.geometry) < 0.5]
        if not len(near):
            missing += 1
            continue
        w = near.iloc[0]
        c = np.asarray(w.geometry.coords)
        inc = w.tags.get("incline")
        if inc in ("up", "down"):
            top, bottom = (c[-1], c[0]) if inc == "up" else (c[0], c[-1])
        else:
            at_start = np.hypot(*(c[0] - [n.geometry.x, n.geometry.y])) < 0.5
            top, bottom = (c[-1], c[0]) if at_start else (c[0], c[-1])
        try:
            depth = float(w.tags["step_count"]) * STEP_RISE
        except (KeyError, ValueError):
            depth = DEPTH
        out.append({"name": n.tags.get("name", ""), "ref": n.tags.get("ref", ""), "top": top.tolist(), "bottom": bottom.tolist(),
                    "depth": float(np.clip(depth, 2.4, 4.0)), "in_test_area": bool(n.geometry.within(ta))})
    load.missing = missing
    return out


if __name__ == "__main__":
    e = load()
    print(len(e), "entrances with stairs in the build area;", sum(x["in_test_area"] for x in e), "in the test area;",
          load.missing, "entrance nodes without a steps way")
