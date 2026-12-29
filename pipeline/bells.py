"""One ringing point per church. Read only the models and extracts already used to build the map."""
import json
import math
import zlib

import yaml
from shapely.geometry import Point, Polygon

from . import area, church, landmarks, osm


def towers(ox, oy):
    # Towers on the far pavement or just over a boundary can still be heard.
    index = json.loads((area.OUT / "cells" / "index.json").read_text())
    cells = {(c["ix"], c["iy"]) for c in index["cells"]}
    size = index["cell_size"]
    # A composed map has the same Lambert frame as its parts, but no landmarks.json of its own.
    roots = [area.ROOT / "data" / "areas" / p for p in area.PARTS] or [area.INTERIM.parent]
    raw = [area.RAW / "areas" / p for p in area.PARTS] or [area.RAW_AREA]
    found, seen = [], set()

    def add(name, p, cathedral=False, deepest=False):
        x, y = round(p.x - ox, 1), round(p.y - oy, 1)
        if (math.floor(x / size), math.floor(y / size)) not in cells or any(math.hypot(x - b["x"], y - b["y"]) < 30 for b in found):
            return
        h = zlib.crc32(f"{name}:{p.x:.0f},{p.y:.0f}".encode()) / 2**32
        hz = 88 if deepest else 120 + 32 * h if cathedral or name.startswith("Cathédrale") else 186 + 104 * h
        found.append(dict(name=name, x=x, y=y, hz=round(hz, 3)))

    # Read a bell-cote in the same frame as the hand model, even on a church IGN calls a monument.
    fitted = []
    for root in roots:
        file = root / "interim" / "landmarks.json"
        if not file.exists():
            continue
        for lm in json.loads(file.read_text()):
            hand = lm.get("hand_file")
            if hand:
                if hand in seen:
                    continue
                seen.add(hand)
                path = landmarks.HAND / hand
                if not path.is_file():
                    continue
                spec = yaml.safe_load(path.read_text())
                if not spec or "bell" not in spec:
                    continue
                a, c = spec["bell"]
                x, y = spec.get("origin") or spec["place"]
                t = math.radians(spec.get("axis_deg", 0))
                add(lm["name"], Point(x + a * math.cos(t) - c * math.sin(t), y + a * math.sin(t) + c * math.cos(t)),
                    deepest=hand == "cathedrale_notre_dame.yaml")
            elif lm["kind"] == "church":
                for part in lm["parts"]:
                    if part["role"] == "tower":
                        fitted.append((lm["name"], landmarks._poly(part["ring"]).centroid))
                        break
    for name, p in fitted:
        add(name, p)

    # A place of worship alone says nothing about a bell. Look for an actual tower on the site.
    marks = []
    for folder in raw:
        file = folder / "bdtopo" / "construction_ponctuelle.json"
        if file.exists():
            marks.extend(Point(f["geometry"]["coordinates"][:2]) for f in json.loads(file.read_text())["features"]
                         if f["properties"].get("nature") == "Clocher" and f["geometry"])
    for read in (osm.ways, osm.nodes):
        marks.extend(r.geometry.centroid for r in read(lambda t: t.get("tower:type") == "bell_tower").itertuples())
    for read in (osm.ways, osm.nodes, osm.relations):
        for r in read(lambda t: t.get("amenity") == "place_of_worship" and t.get("religion") == "christian").itertuples():
            tags, site = r.tags, r.geometry
            name = tags.get("name", "")
            if name == church.NAME and read is osm.ways:
                o, axis, across = church.frame()
                add(name, Point(o + axis * (church.FRONT + church.TOWERS_END) / 2 + across * (church.TOWER_IN + church.TOWER_OUT) / 2))
                continue
            if read is osm.ways and r.closed and len(site.coords) >= 4:
                site = Polygon(site).buffer(0)
            if any(site.distance(Point(b["x"] + ox, b["y"] + oy)) < 8 for b in found):
                continue
            p = next((p for p in marks if site.distance(p) < 6), None)
            if p is None and tags.get("bell_tower") == "yes":
                p = site.centroid
            if p is not None:
                add(name, p, tags.get("building") == "cathedral")
    return found
