"""The métro as a way to travel: which lines stop at each station of the area, the stations of each line in
order, and where a rider comes up into the street.

Nothing is downloaded for it. OpenStreetMap, as the `osm` step has it, holds all of this:

- the stations of the area (test_area), less any on a strip the outline cuts off (pathcheck);
- a station's lines: its stop positions (`railway=stop`, named as the station, within STOP_NEAR) lie on the
  tracks (`railway=subway`), and a track carries its line's number (`ref`). A station with no named stop
  takes the tracks that pass within TRACK_NEAR of it;
- the order of a line's stations: along its track where one stretch of track passes them all, else along
  the direction the stations themselves lie in;
- the way up: the entrance (metro.py) nearest the station, and the walkable ground at the head of its
  stairs that can be reached from the start (the path check's raster). A station with no mapped stairs
  comes up on the walkable ground nearest its node.

Trains, timetables and the tunnels are not modelled: the viewer moves the walker from one station's
stairs to another's. Lines are known by their number only.

Output: <out>/metro.json, {lines: [{ref, stations: [name, ...]}], stations: [{name, x, y, lines: [ref, ...],
at: [x, y, yaw], doors: [[x, y], ...]}]} in local metres; yaw as the viewer takes it (degrees, 0 = north,
positive towards the west).
"""
from __future__ import annotations

import json
import re

import numpy as np
import shapely
from shapely.geometry import MultiLineString, Point
from shapely.ops import linemerge

from . import issues, metro, osm, pathcheck, test_area
from .common import OUT, load_origin

RESULT = OUT / "metro.json"
STOP_NEAR, TRACK_NEAR, ON_TRACK = 300.0, 60.0, 3.0
DOOR_NEAR = 220.0      # an entrance belongs to the nearest station within this
OUT_OF_STAIRS = 2.5    # m past the head of the stairs


def _key(ref: str):
    m = re.match(r"(\d+)(.*)", ref)
    return (int(m.group(1)), m.group(2)) if m else (999, ref)


def run() -> dict:
    if RESULT.exists():
        return json.loads(RESULT.read_text())
    issues.clear("transit")
    ox, oy = load_origin()
    gone = pathcheck.left_out()
    stations = [s for s in test_area.facts().get("stations", []) if s["name"] not in gone]
    if not stations:
        out = {"lines": [], "stations": []}
        RESULT.write_text(json.dumps(out))
        return out
    tracks = osm.ways(lambda t: t.get("railway") == "subway" and t.get("ref"))
    stops = osm.nodes(lambda t: t.get("railway") == "stop" and t.get("name") and (t.get("subway") == "yes" or t.get("station") == "subway"))
    by_ref: dict[str, list] = {}
    for w in tracks.itertuples():
        for ref in str(w.tags["ref"]).split(";"):
            by_ref.setdefault(ref.strip(), []).append(w.geometry)
    union = {ref: shapely.union_all(g) for ref, g in by_ref.items()}

    # ---- the lines of each station
    lines_of: dict[str, set] = {}
    place: dict[tuple[str, str], Point] = {}                 # (station, line) -> where it stops, for the order
    for s in stations:
        p = Point(s["x"], s["y"])
        mine = [n.geometry for n in stops.itertuples() if n.tags["name"] == s["name"] and n.geometry.distance(p) < STOP_NEAR]
        found = set()
        for q in mine:
            for ref, g in union.items():
                if g.distance(q) < ON_TRACK:
                    found.add(ref)
                    place[(s["name"], ref)] = q
        if not found:
            found = {ref for ref, g in union.items() if g.distance(p) < TRACK_NEAR}
            for ref in found:
                place[(s["name"], ref)] = p
        if not found:
            issues.found("station_without_line", f"{s['name']}: no métro track of OpenStreetMap passes it in the area's extract", where=(s["x"], s["y"]), step="transit")
        lines_of[s["name"]] = found

    # ---- the stations of each line, in order
    lines = []
    for ref in sorted({r for v in lines_of.values() for r in v}, key=_key):
        names = [n for n, v in lines_of.items() if ref in v]
        pts = np.array([[place[(n, ref)].x, place[(n, ref)].y] for n in names])
        merged = linemerge(MultiLineString([g for g in by_ref[ref]]))
        along = None
        for line in sorted(getattr(merged, "geoms", [merged]), key=lambda g: -g.length):
            if all(line.distance(Point(*q)) < TRACK_NEAR for q in pts):
                along = [line.project(Point(*q)) for q in pts]
            break
        if along is None and len(names) > 1:                   # the track comes in pieces: the way the stations lie
            c = pts - pts.mean(axis=0)
            along = list(c @ np.linalg.svd(c, full_matrices=False)[2][0])
        order = np.argsort(along) if along is not None else [0]
        lines.append({"ref": ref, "stations": [names[i] for i in order]})

    # ---- the way up into the street
    col = json.loads((OUT / "collision.json").read_text())
    ra = pathcheck.Raster(col)
    walked = json.loads(pathcheck.RESULT.read_text()) if pathcheck.RESULT.exists() else {}
    sx, sy = walked.get("from", [0.0, 0.0])
    reach = np.isfinite(ra.distances(ra.nearest(sx, sy)[0])) & ra.walk
    doors: dict[str, list] = {s["name"]: [] for s in stations}
    for e in metro.load():
        top = Point(e["top"])
        near = min(stations, key=lambda s: top.distance(Point(s["x"], s["y"])))
        if top.distance(Point(near["x"], near["y"])) < DOOR_NEAR:
            doors[near["name"]].append(e)
    out_st = []
    for s in stations:
        p = np.array([s["x"], s["y"]])
        mine = sorted(doors[s["name"]], key=lambda e: float(np.hypot(*(np.array(e["top"]) - p))))
        spot, yaw = None, 0.0
        for e in mine:                                         # the nearest stairs whose head stands on reachable ground
            top, bottom = np.array(e["top"]), np.array(e["bottom"])
            d = (top - bottom) / max(float(np.hypot(*(top - bottom))), 1e-6)
            q = top + d * OUT_OF_STAIRS
            cell, far = ra.nearest(q[0] - ox, q[1] - oy, reach)
            if cell is not None and far < 6.0:
                spot, yaw = ra.xy(*cell), float(np.degrees(np.arctan2(-d[0], d[1])))
                break
        if spot is None:
            cell, far = ra.nearest(p[0] - ox, p[1] - oy, reach)
            if cell is None:
                issues.found("station_out_of_reach", f"{s['name']}: no ground near it can be reached on foot", where=(s["x"], s["y"]), step="transit",
                             todo="look at what closes the streets round it (the path check's map)")
                continue
            spot = ra.xy(*cell)
            issues.found("station_without_stairs", f"{s['name']}: no stairs of it are mapped where they can be walked to", where=(s["x"], s["y"]), step="transit",
                         fixed=f"the rider comes up on the nearest walkable ground, {far:.0f} m from the station's point")
        out_st.append({"name": s["name"], "x": round(s["x"] - ox, 1), "y": round(s["y"] - oy, 1), "lines": sorted(lines_of[s["name"]], key=_key),
                       "at": [round(spot[0], 2), round(spot[1], 2), round(yaw, 1)],
                       "doors": [[round(e["top"][0] - ox, 1), round(e["top"][1] - oy, 1)] for e in mine]})
    kept = {s["name"] for s in out_st}
    out = {"lines": [{"ref": ln["ref"], "stations": [n for n in ln["stations"] if n in kept]} for ln in lines], "stations": out_st}
    RESULT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    return out


if __name__ == "__main__":
    o = run()
    for ln in o["lines"]:
        print(f"line {ln['ref']:4s} {' - '.join(ln['stations'])}")
    for s in o["stations"]:
        print(f"{s['name']:28s} lines {', '.join(s['lines']) or '-':12s} comes up at ({s['at'][0]:.0f}, {s['at'][1]:.0f}) facing {s['at'][2]:.0f}; {len(s['doors'])} stairs")
