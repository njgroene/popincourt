"""Public artworks: the murals, graffiti walls, mosaics, sculptures and installations OpenStreetMap maps
(`tourism=artwork`), listed and counted. Nothing is drawn yet: this step says what there is, and where, so
that the drawing can be decided on the count.

Where from
  The `art` bundle of the osm step (osm.py): one Overpass query for every node, way and relation tagged
  `tourism=artwork` in the area's query outline, asked once and kept under the area's raw `osm/` folder. An
  area asks for it with `osm: {bundles: [art]}`; one that does not runs as before and this step writes an
  empty list.

What is kept, one entry per work
  its OpenStreetMap id; its kind, normalised from `artwork_type` (mural, graffiti, mosaic, sculpture, statue,
  installation, relief, other) with the raw value beside it; name, artist (`artist_name`), year (the first
  year of `start_date`); the tags worth keeping (wikidata, wikimedia_commons, image, material, height, width,
  direction, artwork_subject, subject:wikidata, artist:wikidata); its place in Lambert-93 and in the viewer's
  metres (east and north of the area's origin). A way's place is the middle of its line, or a point inside
  it when it is closed; a relation's, the middle of its members.

  A wall work (artwork_type mural, graffiti, street_art, mosaic, tilework, painting, stencil, or no type but
  `artwork_subject=street_art`) is also given the nearest building wall within WALL_REACH: the footprint
  (`bid`, as heights.py and infill.py name it), the point on the wall, and the way the wall faces (degrees
  clockwise from north, as config/doors.yaml counts). A wall shared with a neighbour (its outer side lies in
  another footprint) is not a wall one sees and is passed over; where OpenStreetMap gives a `direction`, a
  wall facing more than TURN away from it counts as further off.

Left out, each counted with its reason in the stats: works beyond the build area; the métro entrances and
their Guimard railings, which OpenStreetMap often tags as artworks and the metro step draws; the Wallace
fountains, which the statues step takes from the City's register; works the statues step already places (the same Wikidata id, or for a work in the round a statue or Wallace fountain within SAME m);
works in the round that stand inside a landmark's model (the landmark draws them, landmarks.py).

    AREA=paris10 uv run python -m pipeline.artworks                    the table, from the area's art bundle
    AREA=paris10 uv run python -m pipeline.artworks --answer FILE      the table from another Overpass answer
                                                                       (e.g. the base bundle), writing nothing

Output: <interim>/artworks.json, {"stats": {...}, "works": [...]}, written only when its content changed. The
export does not read it yet.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient

from . import area, issues, osm
from .common import INTERIM, TO_L93

OUT = INTERIM / "artworks.json"
WALL_REACH = 6.0      # m: how far a wall work may lie from the wall it is painted on and still be tied to it
TURN = 90.0           # degrees a wall may face away from the work's `direction` before it counts as further off
TURN_COST = 4.0       # m added to the distance of such a wall
SAME = 4.0            # m: a work in the round this close to a statue the statues step places is that statue
GUIMARD = "Q3579100"   # Wikidata's "Édicule Guimard", which OpenStreetMap puts on the entrances' railings and walls
HIDDEN = 0.7          # m out from a wall where the ground must be open for the wall to be seen
DEEP = 3.0            # m: a painting mapped this far inside a building is its indoor decoration, not a wall one sees
# Invader's mosaics are a project of their own (the owner, 31 December 2026): his name in any spelling, his Wikidata
# id, his site, or one of his codes as the name (PA_732, "Space Invader PA0769")
INVADER = re.compile(r"invader", re.I)
INVADER_CODE = re.compile(r"^\s*(space\s*invaders?\s*)?PA[\s_-]?\d{1,4}\b", re.I)
# painters of the 17th and 18th centuries whose canvases and ceilings OpenStreetMap maps inside the Hôtel de Soubise and
# Notre-Dame-des-Blancs-Manteaux as murals: decoration of a room, not street art
INDOOR = re.compile(r"natoire|boucher|restout|van\s*loo|tr[ée]moli[èe]re|ferdinand elle|sandrart|audran|jobb[ée]-duval|rigaud|schann|eudes de gui", re.I)

# artwork_type -> kind. Anything else (architecture, fountain, a typo) is `other`; no type at all is `other`
# unless artwork_subject says street art.
KINDS = {"mural": "mural", "painting": "mural", "street_art": "mural", "wall_painting": "mural", "fresco": "mural",
         "graffiti": "graffiti", "stencil": "graffiti",
         "mosaic": "mosaic", "tilework": "mosaic", "azulejo": "mosaic",
         "sculpture": "sculpture",
         "statue": "statue", "bust": "statue",
         "installation": "installation",
         "relief": "relief", "bas_relief": "relief", "high_relief": "relief"}
WALL_TYPES = {"mural", "graffiti", "street_art", "mosaic", "tilework", "painting", "stencil", "wall_painting", "fresco", "azulejo"}
KEEP = ("wikidata", "wikimedia_commons", "image", "material", "height", "width", "direction", "artwork_subject",
        "subject:wikidata", "artist:wikidata", "website", "inscription", "support", "man_made")


def _year(v) -> int | None:
    m = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", str(v or ""))
    return int(m.group(1)) if m else None


def _kind(t: dict) -> tuple[str, bool]:
    """(kind, whether it is a wall work) from the tags."""
    raw = [s.strip().lower() for s in str(t.get("artwork_type", "")).split(";") if s.strip()]
    street = "street_art" in str(t.get("artwork_subject", "")).lower()
    artist = str(t.get("artist_name") or t.get("artist:name") or t.get("artist") or "").lower()
    kind = next((KINDS[r] for r in raw if r in KINDS), "mural" if street and not raw else "other")
    wall = any(r in WALL_TYPES for r in raw) or (street and not raw)
    if kind == "mural" and "invader" in artist:           # his pieces are tile mosaics, whatever the type says
        kind = "mosaic"
    return kind, wall


def _direction(v) -> float | None:
    """`direction` in degrees clockwise from north: a number or a compass point."""
    points = {"N": 0, "NNE": 22.5, "NE": 45, "ENE": 67.5, "E": 90, "ESE": 112.5, "SE": 135, "SSE": 157.5, "S": 180,
              "SSW": 202.5, "SW": 225, "WSW": 247.5, "W": 270, "WNW": 292.5, "NW": 315, "NNW": 337.5}
    s = str(v or "").strip().upper()
    if s in points:
        return float(points[s])
    try:
        return float(s) % 360.0
    except ValueError:
        return None


def _place(e: dict):
    """The work's point (Lambert-93) and its shape when it is a way, from an element of an Overpass answer."""
    if e["type"] == "node":
        return Point(TO_L93.transform(e["lon"], e["lat"])), None
    if e["type"] == "way" and e.get("geometry"):
        pts = [TO_L93.transform(p["lon"], p["lat"]) for p in e["geometry"] if p]
        if len(pts) >= 4 and pts[0] == pts[-1]:
            g = Polygon(pts).buffer(0)
            if not g.is_empty:
                return g.representative_point(), g
        if len(pts) >= 2:
            g = LineString(pts)
            return g.interpolate(0.5, normalized=True), g
        if pts:
            return Point(pts[0]), None
    if e.get("center"):                                    # `out center`
        return Point(TO_L93.transform(e["center"]["lon"], e["center"]["lat"])), None
    if e["type"] == "relation":
        pts = [TO_L93.transform(p["lon"], p["lat"]) for m in e.get("members", []) for p in (m.get("geometry") or []) if p]
        pts += [TO_L93.transform(m["lon"], m["lat"]) for m in e.get("members", []) if "lon" in m]
        if pts:
            a = np.array(pts)
            return Point(a[:, 0].mean(), a[:, 1].mean()), None
    if e.get("bounds"):
        b = e["bounds"]
        return Point(TO_L93.transform((b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2)), None
    return None, None


def _bearing(nx: float, ny: float) -> float:
    return math.degrees(math.atan2(nx, ny)) % 360.0


class Walls:
    """The building footprints, and the nearest wall one sees from a point."""

    def __init__(self):
        import pandas as pd
        from . import heights, infill
        b = pd.concat([heights.load()[infill.COLS], infill.load()], ignore_index=True)
        self.bids = list(b.bid.values)
        self.geoms = list(b.geometry.values)
        self.tree = shapely.STRtree(self.geoms)

    def _open(self, p) -> bool:
        return not any(self.geoms[i].contains(p) for i in self.tree.query(p))

    def nearest(self, p: Point, facing: float | None = None):
        best = None
        for i in self.tree.query(p.buffer(WALL_REACH)):
            g = self.geoms[i]
            for poly in getattr(g, "geoms", [g]):
                if poly.geom_type != "Polygon" or poly.is_empty:
                    continue
                poly = orient(poly, 1.0)                    # the building on the left of each ring: outward is to the right
                for ring in [poly.exterior, *poly.interiors]:
                    c = np.asarray(ring.coords)
                    for (x0, y0), (x1, y1) in zip(c[:-1], c[1:]):
                        dx, dy = x1 - x0, y1 - y0
                        L = math.hypot(dx, dy)
                        if L < 0.5:
                            continue
                        t = min(max(((p.x - x0) * dx + (p.y - y0) * dy) / (L * L), 0.0), 1.0)
                        wx, wy = x0 + t * dx, y0 + t * dy
                        d = math.hypot(p.x - wx, p.y - wy)
                        if d > WALL_REACH:
                            continue
                        nx, ny = dy / L, -dx / L
                        faces = _bearing(nx, ny)
                        cost = d
                        if facing is not None and abs((faces - facing + 180.0) % 360.0 - 180.0) > TURN:
                            cost += TURN_COST
                        if best is not None and cost >= best[0]:
                            continue
                        if not self._open(Point(wx + HIDDEN * nx, wy + HIDDEN * ny)):
                            continue                        # a party wall: the other side is a building too
                        best = (cost, {"bid": str(self.bids[i]), "at": [round(wx, 2), round(wy, 2)], "faces_deg": round(faces, 1),
                                       "distance_m": round(d, 2), "wall_m": round(L, 1)})
        return None if best is None else best[1]


_FOOT = []


def _deep_inside(p: Point) -> bool:
    """Whether a point lies more than DEEP inside a building's footprint."""
    if not _FOOT:
        w = Walls()
        _FOOT.extend([w.tree, w.geoms])
    tree, geoms = _FOOT
    return any(geoms[i].contains(p) and geoms[i].boundary.distance(p) > DEEP for i in tree.query(p))


def _statues() -> tuple[list[dict], bool]:
    """What the statues step places (its own file: this step never asks Wikidata), and whether it has run."""
    f = INTERIM / "statues.json"
    return (json.loads(f.read_text()), True) if f.exists() else ([], False)


def _landmark_grounds():
    f = INTERIM / "landmarks.json"
    if not f.exists():
        return []
    from . import landmarks
    out = []
    for lm in json.loads(f.read_text()):
        if lm.get("kind") == "bridge" or str(lm.get("id", "")).startswith(("statue:", "wallace:")):
            continue
        try:
            g = landmarks.footprint(lm)
        except Exception:                                   # a landmark with no ground of its own: nothing stands in it
            continue
        if not g.is_empty:
            out.append((lm.get("name") or lm["id"], g))
    return out


def build(answer: dict | None) -> dict:
    from . import grid
    from .common import load_origin
    ox, oy = load_origin()
    zone = grid.build_area()
    statues, statues_ran = _statues()
    by_qid = {s["id"].split(":", 1)[1]: s for s in statues if s.get("id", "").startswith("statue:")}
    grounds = _landmark_grounds()
    walls = None
    works, dropped = [], []
    elements = [e for e in (answer or {}).get("elements", []) if e.get("tags", {}).get("tourism") == "artwork"]
    for e in elements:
        t = e["tags"]
        oid = f"{e['type']}/{e['id']}"
        p, shape = _place(e)
        kind, wall = _kind(t)
        name = t.get("name") or t.get("name:fr") or ""
        if p is None:
            dropped.append({"osm": oid, "name": name, "why": "no position in the answer"})
            continue
        if not zone.contains(p):
            dropped.append({"osm": oid, "name": name, "why": "beyond the build area"})
            continue
        if (t.get("railway") == "subway_entrance" or t.get("wikidata") == GUIMARD
                or ("barrier" in t and "uimard" in " ".join(map(str, t.values())))):
            dropped.append({"osm": oid, "name": name, "why": "a métro entrance or its Guimard railing", "detail": "the metro step draws them"})
            continue
        if t.get("fountain") == "wallace" or "wallace" in f"{name} {t.get('description', '')}".lower():
            dropped.append({"osm": oid, "name": name, "why": "a Wallace fountain", "detail": "the statues step's, from the City's register"})
            continue
        if (INVADER.search(" ".join(str(t.get(k, "")) for k in ("artist_name", "artist:name", "artist", "website")))
                or t.get("artist:wikidata") == "Q1671666" or INVADER_CODE.search(name) or "space invader" in name.lower()):
            dropped.append({"osm": oid, "name": name, "why": "Invader's: a project of its own"})
            continue
        if wall and kind == "mural" and (INDOOR.search(" ".join(str(t.get(k, "")) for k in ("artist_name", "artist:name", "artist")))
                                         or _deep_inside(p)):
            dropped.append({"osm": oid, "name": name, "why": "a painting indoors (a room's decoration, not street art)"})
            continue
        qid = str(t.get("wikidata", "")).strip()
        twin = by_qid.get(qid) if qid else None
        if twin is None and not wall:
            twin = next((s for s in statues if math.hypot(s["place"][0] - p.x, s["place"][1] - p.y) < SAME), None)
        if twin is not None:
            dropped.append({"osm": oid, "name": name, "why": "placed by the statues step", "detail": f"{twin['id']}, {twin.get('name', '')}"})
            continue
        if not wall:
            inside = next((n for n, g in grounds if g.contains(p)), None)
            if inside:
                dropped.append({"osm": oid, "name": name, "why": "inside a landmark's model", "detail": inside})
                continue
        w = {"osm": oid, "kind": kind, "artwork_type": t.get("artwork_type"), "wall_work": wall, "name": name,
             "artist": t.get("artist_name") or t.get("artist:name") or t.get("artist") or "", "year": _year(t.get("start_date")),
             "tags": {k: t[k] for k in KEEP if k in t},
             "l93": [round(p.x, 2), round(p.y, 2)], "at_m": [round(p.x - ox, 1), round(p.y - oy, 1)]}
        if shape is not None:
            w["shape"] = "area" if shape.geom_type in ("Polygon", "MultiPolygon") else "line"
            w["length_m"] = round(shape.length if w["shape"] == "line" else shape.exterior.length, 1) if shape.geom_type != "MultiPolygon" else None
        if wall:
            walls = walls or Walls()
            found = walls.nearest(p, _direction(t.get("direction")))
            if found:
                found["at_m"] = [round(found["at"][0] - ox, 1), round(found["at"][1] - oy, 1)]
            w["wall"] = found
        works.append(w)
    works.sort(key=lambda w: (w["kind"], w["osm"]))
    wall_works = [w for w in works if w["wall_work"]]
    stats = {"asked": answer is not None, "elements": len(elements), "listed": len(works),
             "by_kind": dict(Counter(w["kind"] for w in works).most_common()),
             "by_artist": dict(Counter(w["artist"] for w in works if w["artist"]).most_common(10)),
             "wall_works": len(wall_works), "wall_found": sum(1 for w in wall_works if w.get("wall")),
             "with_wikidata": sum(1 for w in works if "wikidata" in w["tags"]),
             "with_commons": sum(1 for w in works if "wikimedia_commons" in w["tags"] or "commons" in str(w["tags"].get("image", ""))),
             "dropped": dict(Counter(d["why"] for d in dropped)), "dropped_list": dropped,
             "statues_step": statues_ran}
    return {"stats": stats, "works": works}


def _answer(path: Path | None):
    """The Overpass answer to read: the one given, else the area's art bundle (None when the area does not ask for it)."""
    if path is not None:
        return json.loads(path.read_text())
    if "art" not in osm.needed():
        return None
    return osm.bundle("art")


def run(answer_file: Path | None = None, write: bool = True) -> dict:
    result = build(_answer(answer_file))
    s = result["stats"]
    if write:
        issues.clear("artworks")
        if not s["asked"]:
            issues.found("art_bundle_absent", f"{area.FILE.name} does not ask for OpenStreetMap's artworks: the list is empty",
                         step="artworks")
        else:
            if not s["statues_step"]:
                issues.found("artworks_no_statues", "the statues step has not run: a statue may be listed here as well", step="artworks")
            if s["wall_works"] - s["wall_found"]:
                issues.found("artwork_no_wall", f"{s['wall_works'] - s['wall_found']} of {s['wall_works']} wall work(s) found no building wall "
                             f"within {WALL_REACH:.0f} m (on a fence, a bridge, a kiosk, or mapped off its wall)", step="artworks",
                             n=s["wall_works"] - s["wall_found"])
            for why, n in s["dropped"].items():
                issues.found("artwork_left_out", f"{n} work(s) left out: {why}", step="artworks", n=n)
        text = json.dumps(result, indent=1, ensure_ascii=False)
        if not OUT.exists() or OUT.read_text() != text:   # the export runs again when a file in interim/ is newer than its cells
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(text)
    print(f"artworks: {s['listed']} listed of {s['elements']} in the answer" if s["asked"] else
          "artworks: the area does not ask for the art bundle; an empty list", flush=True)
    return result


def show(result: dict) -> None:
    s = result["stats"]
    if not s["asked"]:
        print(f"{area.NAME}: no art bundle (add `art` to osm.bundles in {area.FILE.name} and plan); nothing listed")
        return
    print(f"{area.NAME}: {s['elements']} element(s) tagged tourism=artwork in the answer, {s['listed']} listed")
    print("by kind:   " + ", ".join(f"{k} {n}" for k, n in s["by_kind"].items()))
    print("by artist: " + (", ".join(f"{k} {n}" for k, n in s["by_artist"].items()) or "none named"))
    print(f"wall works: {s['wall_works']}, of which {s['wall_found']} found their wall within {WALL_REACH:.0f} m")
    print(f"with a wikidata tag: {s['with_wikidata']}; with a Commons file or category: {s['with_commons']}")
    print("left out:  " + (", ".join(f"{why} {n}" for why, n in s["dropped"].items()) or "none")
          + ("" if s["statues_step"] else "   (the statues step has not run: no statue could be matched)"))
    for d in s["dropped_list"]:
        if d["why"] != "beyond the build area":
            print(f"    {d['osm']:18s} {d['name'][:40]:40s} {d['why']}" + (f" ({d['detail']})" if d.get("detail") else ""))
    ww = [w for w in result["works"] if w["wall_work"]]
    if ww:
        print(f"\n{'kind':9s} {'osm':18s} {'name':34s} {'artist':22s} {'x':>8s} {'y':>8s}  wall")
        for w in ww:
            wl = w.get("wall")
            print(f"{w['kind']:9s} {w['osm']:18s} {(w['name'] or '-')[:34]:34s} {(w['artist'] or '-')[:22]:22s} {w['at_m'][0]:8.1f} {w['at_m'][1]:8.1f}  "
                  + (f"{wl['bid']} at {wl['distance_m']:.1f} m, faces {wl['faces_deg']:.0f}" if wl else "not found"))
    rest = [w for w in result["works"] if not w["wall_work"]]
    if rest:
        print(f"\nand {len(rest)} work(s) in the round or of no wall type:")
        for w in rest:
            print(f"{w['kind']:12s} {w['osm']:18s} {(w['name'] or '-')[:40]:40s} {(w['artist'] or '-')[:22]:22s} {w['at_m'][0]:8.1f} {w['at_m'][1]:8.1f}")


if __name__ == "__main__":
    args = sys.argv[1:]
    given = Path(args[args.index("--answer") + 1]) if "--answer" in args else None
    if given is not None:
        show(run(given, write=False))
        print("\n(read from " + str(given) + "; nothing written)")
    else:
        show(run())
