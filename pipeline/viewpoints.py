"""M3 step 8: the six fixed viewpoints for the look screenshots, derived from OSM (no coordinates by hand).

Each viewpoint is a position in local coordinates (x east, y north, metres from RL) and a yaw in degrees
(0 = north, positive = turning towards the west), matching the viewer's ?x=&y=&yaw= parameters.
"""
from __future__ import annotations

import json
import math

from shapely.geometry import MultiLineString, Point
from shapely.ops import linemerge

from . import osm, test_area
from .common import OUT, load_origin

FILE = OUT / "viewpoints.json"


def _street(name, area):
    w = osm.ways(lambda t: t.get("name") == name and t.get("highway") in (
        "primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian"))
    m = linemerge(MultiLineString([g for g in w.geometry])).intersection(area)
    lines = [g for g in getattr(m, "geoms", [m]) if g.geom_type == "LineString"]
    return max(lines, key=lambda g: g.length)


def _yaw(a, b):
    """Yaw in degrees for looking from a to b."""
    return round(math.degrees(math.atan2(-(b[0] - a[0]), b[1] - a[1])), 1)


def _along(line, s, look_ahead=30.0, reverse=False):
    p = line.interpolate(s)
    q = line.interpolate(s - look_ahead if reverse else s + look_ahead)
    return p, q


def run() -> list[dict]:
    ox, oy = load_origin()
    area = test_area.polygon()
    f = test_area.facts()
    rl, sa = Point(f["rl_l93"]), Point(f["sa_l93"])
    amelot, sedaine = _street("Rue Amelot", area), _street("Rue Sedaine", area)
    lenoir, voltaire = _street("Boulevard Richard-Lenoir", area), _street("Boulevard Voltaire", area)
    north_first = amelot.coords[0][1] > amelot.coords[-1][1]
    views = []

    def add(key, title, p, q):
        views.append({"key": key, "title": title, "x": round(p.x - ox, 2), "y": round(p.y - oy, 2),
                      "yaw": _yaw((p.x, p.y), (q.x, q.y)), "pitch": 4})

    add("1_rl", "At RL (Richard-Lenoir), looking towards SA", rl, sa)
    p, q = _along(amelot, amelot.length * 0.5, reverse=north_first)
    add("2_amelot_mid", "Midway along rue Amelot, looking north", p, q)
    s = 18.0 if north_first else amelot.length - 18.0
    p, q = _along(amelot, s, reverse=not north_first)
    add("3_amelot_north", "North end of rue Amelot, looking back south along it", p, q)
    p, q = _along(sedaine, sedaine.length * 0.5)
    add("4_sedaine", "On rue Sedaine, midway through its part of the test area", p, q)
    s = voltaire.project(sa)
    p, q = _along(voltaire, s, reverse=s > voltaire.length / 2)
    add("5_sa", "At SA (Saint-Ambroise), looking along boulevard Voltaire", sa, Point(sa.x + q.x - p.x, sa.y + q.y - p.y))
    s = lenoir.project(rl)
    back = s > lenoir.length / 2
    p, q = _along(lenoir, s + (120 if back else -120) if 0 < s + (120 if back else -120) < lenoir.length else s, reverse=back)
    add("6_lenoir", "Looking along boulevard Richard-Lenoir", p, q)
    FILE.write_text(json.dumps(views, indent=1))
    return views


if __name__ == "__main__":
    for v in run():
        print(v)
