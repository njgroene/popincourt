"""Fixed viewpoints for the look screenshots, derived from OpenStreetMap (no coordinates by hand).

One at each métro station of the area (at most two), looking along the nearest named street, and one
midway along each of the longest named streets inside the area, until there are six.
Each viewpoint is a position in local coordinates (x east, y north, metres from the origin) and a yaw in
degrees (0 = north, positive = turning towards the west), matching the viewer's ?x=&y=&yaw= parameters.
"""
from __future__ import annotations

import json
import math
import re

from shapely.geometry import MultiLineString, Point
from shapely.ops import linemerge

from . import osm, pathcheck, test_area
from .common import OUT, load_origin

FILE = OUT / "viewpoints.json"
N = 6
CLASSES = ("primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian")


def _yaw(a, b):
    """Yaw in degrees for looking from a to b."""
    return round(math.degrees(math.atan2(-(b[0] - a[0]), b[1] - a[1])), 1)


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:24]


def run() -> list[dict]:
    ox, oy = load_origin()
    area = test_area.polygon()
    ways = osm.ways(lambda t: "name" in t and t.get("highway") in CLASSES)
    ways = ways[ways.intersects(area)]
    streets = {}
    for name, grp in ways.groupby([t["name"] for t in ways.tags]):
        m = linemerge(MultiLineString(list(grp.geometry))).intersection(area)
        lines = [g for g in getattr(m, "geoms", [m]) if g.geom_type == "LineString" and g.length > 40]
        if lines:
            streets[name] = max(lines, key=lambda g: g.length)
    views = []

    def add(key, title, p, q):
        views.append({"key": f"{len(views) + 1}_{key}", "title": title, "x": round(p.x - ox, 2), "y": round(p.y - oy, 2),
                      "yaw": _yaw((p.x, p.y), (q.x, q.y)), "pitch": 4})

    used = set()
    for st in [s for s in test_area.facts()["stations"] if s["name"] not in pathcheck.left_out()][:2]:
        p = Point(st["x"], st["y"])
        if not streets:
            break
        name = min(streets, key=lambda n: streets[n].distance(p))
        line = streets[name]
        s = line.project(p)
        back = s > line.length / 2      # look down the longer part of the street
        q = line.interpolate(max(s - 30, 0) if back else min(s + 30, line.length))
        a = line.interpolate(s)
        add(_slug(st["name"]), f"At {st['name']}, looking along {name}", a, q)
        used.add(name)
    for name in sorted(streets, key=lambda n: -streets[n].length):
        if len(views) >= N:
            break
        if name in used and len(streets) - len(used) >= N - len(views):
            continue
        line = streets[name]
        add(_slug(name), f"Midway along {name}", line.interpolate(line.length * 0.5), line.interpolate(line.length * 0.5 + 30))
    FILE.write_text(json.dumps(views, indent=1, ensure_ascii=False))
    return views


if __name__ == "__main__":
    for v in run():
        print(v)
