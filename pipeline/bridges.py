"""Bridges, and the rule that goes with them: every bridge gets a hand model.

A bridge cannot be read off the data the way a house can. The ground model has no deck (LiDAR's ground
class stops at the abutments), the footprints have no arch, and every bridge is its own design: an iron
footbridge with stairs, a swing bridge, a stone arch. So the pipeline does not generate one. It finds
the bridges of the area, gives each the least that keeps the walk whole, and names those that still want
a model made by hand.

Found in OpenStreetMap (the `base` bundle carries them): the outlines mapped as `man_made=bridge`, and
the roads and paths tagged `bridge` that no such outline covers, widened to a deck. A bridge takes its
name from its outline, else from the path that crosses it.

Until it has a hand model a bridge is a plain deck: the ground at the level of the banks, walkable and
bare. The railings the City's street plan draws there follow the stairs and the arch the deck does not
have, and the barriers of a swing bridge stand across its road: the export takes both off, or the deck
could not be crossed. Open water is cut away under the deck, and open water is otherwise closed to the
walker (export.py), so a bridge is the only way across.

The rule: a bridge has its hand model when a file in config/landmarks/ names it with `bridge: <name>`
(or `bridge: <OpenStreetMap way id>`). The step lists the others under `hand_model_wanted` in
`bridges_stats.json` and says so when it runs; it does not stop for them. The rule holds for a bridge
that has an outline of its own or crosses open water or open railway. A stretch of street that is only
tagged `bridge` (over a covered canal, over the métro) is listed and left as the street it looks like.

Output: <interim>/bridges.json, [{id, name, structure, outline, over, over_water, length_m, width_m,
hand_file, ring}] (Lambert-93; `over` is water, railway or empty), and bridges_stats.json.
"""
from __future__ import annotations

import json

import numpy as np
import shapely
from shapely.geometry import Polygon

from . import grid, groundcover, issues, osm
from .common import INTERIM, ROOT, load_origin

OUT = INTERIM / "bridges.json"
STATS = INTERIM / "bridges_stats.json"
HAND = ROOT / "config" / "landmarks"
HALF = {"footway": 1.5, "path": 1.5, "pedestrian": 2.5, "cycleway": 1.5, "steps": 1.5}   # m, half the deck of a bridge mapped as a line
HALF_ROAD = 4.0
COVERED = 0.5     # share of a bridge line inside an outline for the outline to stand for it


def _hand() -> dict:
    """{name or id a hand file gives as `bridge`: the file's name}"""
    import yaml
    out = {}
    for f in sorted(HAND.glob("*.yaml")) if HAND.exists() else []:
        d = yaml.safe_load(f.read_text()) or {}
        if d.get("bridge") is not None:
            out[str(d["bridge"])] = f.name
    return out


def water():
    """Open water of the area, as the ground cover step has it."""
    gc = groundcover.load()
    w = gc[gc.cover == "water"]
    return shapely.union_all(list(w.geometry.values)) if len(w) else Polygon()


def load() -> list[dict]:
    """The area's bridges. Where they are is found once; which of them have a hand file is looked up every time,
    so that a file written since counts at once."""
    fresh = not OUT.exists()
    out = _find() if fresh else json.loads(OUT.read_text())
    hand, was = _hand(), [b.get("hand_file") for b in out]
    for b in out:
        b["hand_file"] = hand.get(b["name"]) or hand.get(str(b["id"]))
    if fresh or not STATS.exists() or was != [b["hand_file"] for b in out]:
        _write(out)
    return out


def _find() -> list[dict]:
    area = grid.build_area()
    yes = lambda v: v not in (None, "no")
    outlines = osm.ways(lambda t: t.get("man_made") == "bridge")
    outlines = outlines[outlines.closed & outlines.intersects(area)]
    lines = osm.ways(lambda t: yes(t.get("bridge")) and "highway" in t)
    lines = lines[~lines.closed & lines.intersects(area)]
    found = [{"id": int(r.osm_id), "tags": r.tags, "geometry": Polygon(r.geometry.coords).buffer(0), "names": [], "outline": True} for r in outlines.itertuples()]
    for r in lines.itertuples():
        inside = [b for b in found if r.geometry.intersection(b["geometry"]).length >= COVERED * r.geometry.length]
        if inside:
            if r.tags.get("name"):
                max(inside, key=lambda b: r.geometry.intersection(b["geometry"]).length)["names"].append((r.geometry.length, r.tags["name"]))
        elif r.tags.get("highway") != "steps":           # steps alone are the way up to a bridge, not one
            half = HALF.get(r.tags.get("highway"), HALF_ROAD)
            found.append({"id": int(r.osm_id), "tags": r.tags, "geometry": r.geometry.buffer(half, cap_style="flat"), "names": [], "outline": False})
    rails = osm.ways(lambda t: t.get("railway") in ("rail", "light_rail", "tram") and not yes(t.get("tunnel")) and not yes(t.get("bridge"))
                     and not str(t.get("layer", "0")).startswith("-"))
    rails = shapely.union_all(list(rails[rails.intersects(area)].geometry.values)) if len(rails) else Polygon()
    wet, out = water(), []
    for b in sorted(found, key=lambda b: b["id"]):
        g = b["geometry"]
        if g.is_empty or g.geom_type != "Polygon":
            continue
        t = b["tags"]
        name = t.get("name") or (max(b["names"])[1] if b["names"] else f"Bridge (OpenStreetMap way {b['id']})")
        c = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
        sides = sorted([float(np.hypot(*(c[1] - c[0]))), float(np.hypot(*(c[2] - c[1])))])
        out.append({"id": b["id"], "name": name,
                    "structure": t.get("bridge:movable") or t.get("bridge:structure") or ("movable" if t.get("bridge") == "movable" else ""),
                    "outline": b["outline"],
                    "over": "water" if not wet.is_empty and g.intersects(wet) else "railway" if not rails.is_empty and g.intersects(rails) else "",
                    "over_water": bool(not wet.is_empty and g.intersects(wet)),
                    "length_m": round(sides[1], 1), "width_m": round(sides[0], 1),
                    "ring": [[round(x, 2), round(y, 2)] for x, y in g.exterior.coords[:-1]]})
    return out


def _write(out: list[dict]) -> None:
    OUT.write_text(json.dumps(out, ensure_ascii=False))
    ox, oy = load_origin()
    want = wanted(out)
    STATS.write_text(json.dumps({
        "bridges": [{**{k: v for k, v in b.items() if k != "ring"},
                     "x": round(Polygon(b["ring"]).centroid.x - ox, 1), "y": round(Polygon(b["ring"]).centroid.y - oy, 1)} for b in out],
        "hand_model_wanted": want}, indent=1, ensure_ascii=False))
    issues.clear("bridges")
    for b in out:
        if b["name"] in want:
            c = Polygon(b["ring"]).centroid
            issues.found("bridge_wants_model", f"{b['name']} ({b['structure'] or 'bridge'}, {b['length_m']:.0f} m) stands as a plain deck", where=(c.x, c.y),
                         todo=f"the bridge rule: a hand file in config/landmarks/ with `bridge: {b['name']}` (docs/PIPELINE.md, bridges)", step="bridges")
    if want:
        print(f"bridges: {len(want)} of {len(out)} want a hand model and stand as a plain deck: {', '.join(want)}. The rule is a hand file for each in "
              f"config/landmarks/ with `bridge: <name>` (docs/PIPELINE.md, bridges).", flush=True)


def frame(b: dict, start: str = "west"):
    """(origin, unit vector along, length) of a bridge's own frame: from the middle of its western end
    (`start: east` for the other) along its long axis. A hand file measures from here (landmarks.py)."""
    c = np.asarray(Polygon(b["ring"]).minimum_rotated_rectangle.exterior.coords)
    ends = [(c[0] + c[1]) / 2, (c[2] + c[3]) / 2] if np.hypot(*(c[1] - c[0])) < np.hypot(*(c[2] - c[1])) else [(c[1] + c[2]) / 2, (c[3] + c[0]) / 2]
    ends.sort(key=lambda p: (p[0], p[1]))
    if start == "east":
        ends.reverse()
    d = ends[1] - ends[0]
    L = float(np.hypot(*d))
    return ends[0], d / L, L


def wanted(out: list[dict] | None = None) -> list[str]:
    """The bridges the rule gives a hand model that have none yet."""
    return [b["name"] for b in (load() if out is None else out) if not b.get("hand_file") and (b["outline"] or b["over"])]


def decks():
    """The decks of the bridges the rule holds for, as one shape (Lambert-93). A stretch of street only tagged
    as a bridge is not among them: the export draws it as the street it is."""
    return shapely.union_all([Polygon(b["ring"]) for b in load() if b["outline"] or b["over"]] or [Polygon()])


if __name__ == "__main__":
    for b in load():
        print(f"{b['name']:42s} {b['structure'] or '-':10s} {b['length_m']:5.1f} x {b['width_m']:4.1f} m  "
              f"{'over ' + b['over'] if b['over'] else 'on land':12s} "
              f"{b['hand_file'] or ('plain deck: hand model wanted' if b['outline'] or b['over'] else 'a stretch of street tagged as a bridge: left as it is')}")
