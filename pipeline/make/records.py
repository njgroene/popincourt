"""One record for every element of the model, by cell: what it is, its id, where it stands, what was drawn and where
each value came from.

    AREA=<area> uv run python -m pipeline.records <id>            print a record (pipeline/records.py)
    AREA=<area> uv run python -m pipeline.records --at X,Y        the element at a point of the viewer, and the nearest

The rule `records` makes a cell's records beside its mesh and its side file, from sources of its own, and the export
publishes them as out/records/<cell>.json. The mesh and the side file do not read them, the viewer does not load them
and the site's build does not copy them (web/vite.config.ts names what it copies). What is painted on the walls is not
the export's, so its records are written by the layer's step (graffiti_rule.py) as out/records/<cell>.walls.json.
`out/records/about.json` says once what every record would repeat: the sources with their licences, and for each
kind the origin of the features a record does not name in its own `from`.

A cell's file:

    {"cell": [ix, iy], "records": [
      {"id": "...", "kind": "building", "name": "...",     what it is
       "alt": {...},                                       its other names: the RNB id, the IGN ids it replaces, a survey key
       "at": [x, y],                                       the viewer's metres: a point in it, and its second way to be found
       "drawn": {...},                                     its features as drawn
       "from": {"height": "source:ign-lidar", ...},        where each came from, where it is not the kind's own
       ...]}

An origin is `source:<key>` (about.json has its name and licence), `rule:<file>` (code that decides) or
`hand:<file>#<entry>` (the file to edit, and the entry in it; the line is looked up when it is asked for, since a line
number in the record would change with every entry written above it).

Ids. An element is named by what its source calls it, never by its place in a list: the IGN id with its piece number,
OpenStreetMap's type and number, the register's own number, the name of a hand entry. What has no such name is
named by its place, `@x,y` in Lambert-93 to the centimetre, as the source has it before the export moves or cuts it:
such a name can be read back into a place, so that an element that moved can be looked for where it was. The ids
below that the model already had (buildings, landmarks, bridges, stairways, hand entries) are what they were, with
their kind before them where the bare number says nothing.

Two elements with one id are a fault of this file: both are written, the second with `~2`, and the run says so
(`id_collision`). Rows that are the same in everything (a source that lists a thing twice) are numbered `~2`, `~3`
as well, and only noted: which of them is which cannot be told, or matter.

What the export draws by lot from a list's order keeps that order for its seed (the métro's `m<k>`, the parks'
`park<k>`, the lock gates and the pitches' second byte, a Wallace fountain's `wallace:<k>`, ...): the ids here seed
nothing, or the city would have been drawn anew.
"""
from __future__ import annotations

import json
import re

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

from .. import export as E
from ..records import file_of, number, place_key, shape_key
from . import core
from . import rules as R

VERSION = 1
S = R.S                             # what the preparation left, as the rules have it

SOURCES = {
    "ign-bdtopo": ("IGN BD TOPO", "Licence Ouverte 2.0 (IGN)"),
    "ign-lidar": ("IGN LiDAR HD", "Licence Ouverte 2.0 (IGN)"),
    "ign-ortho": ("IGN aerial images", "Licence Ouverte 2.0 (IGN)"),
    "osm": ("OpenStreetMap", "ODbL (OpenStreetMap contributors)"),
    "paris-volumes": ("City of Paris, Volumes bâtis", "ODbL (Ville de Paris)"),
    "paris-trees": ("City of Paris, Les arbres", "ODbL (Ville de Paris)"),
    "paris-plan": ("City of Paris, the street plan (Plan de voirie) and the lighting register", "ODbL (Ville de Paris)"),
    "paris-street": ("City of Paris, the registers of terraces and of parking places", "ODbL (Ville de Paris)"),
    "paris-green": ("City of Paris, green spaces and their posted hours", "ODbL (Ville de Paris)"),
    "paris-fountains": ("City of Paris, Fontaines à boire", "ODbL (Ville de Paris)"),
    "paris-graffiti": ("City of Paris, Dans Ma Rue: the reports of graffiti", "ODbL (Ville de Paris)"),
    "apur-bdcom": ("Apur, BDCOM 2023: the survey of ground-floor shops", "ODbL (Apur)"),
    "wikidata": ("Wikidata", "CC0 (Wikidata)"),
    "panoramax": ("read off Panoramax street photographs (no photograph is kept here, nor which one)", "CC BY-SA 4.0 (Panoramax contributors)"),
}
LOOK = "rule:web/src/look.ts"
# where a kind's features come from when a record does not say otherwise, and what one edits to change it
KINDS = {
    "building": {"from": {"footprint": "source:ign-bdtopo", "ground": "source:ign-lidar", "height": "source:ign-lidar", "roof": "source:ign-lidar",
                          "floors": "source:ign-bdtopo", "period": "rule:pipeline/eras.py", "front": LOOK},
                 "edit": {"front": "web/src/look.ts (the rule of its period)", "period": "pipeline/eras.py (the rule)", "height": "pipeline/heights.py, pipeline/roofs.py (the rules)",
                          "model": "config/landmarks/ (a hand file)", "door": "config/doors.yaml", "shop front": "config/shopfronts.yaml"}},
    "landmark": {"from": {"model": "rule:pipeline/landmarks.py", "place": "source:ign-bdtopo", "ground": "source:ign-lidar"},
                 "edit": {"model": "config/landmarks/ (its hand file, or a new one)"}},
    "statue": {"from": {"model": "rule:pipeline/statues.py", "place": "source:wikidata", "ground": "source:ign-lidar"}, "edit": {"model": "config/statues.yaml"}},
    "bridge": {"from": {"place": "source:osm", "model": "rule:pipeline/bridges.py"}, "edit": {"model": "config/landmarks/ (its hand file)", "left out": "config/bridges.yaml"}},
    "stairway": {"from": {"line": "hand:config/stairs.yaml", "levels": "source:ign-lidar"}, "edit": {"all": "config/stairs.yaml"}},
    "quay": {"from": {"all": "hand:config/quays.yaml"}, "edit": {"all": "config/quays.yaml"}},
    "shop": {"from": {"place": "source:osm", "name": "source:osm", "trade": "source:osm", "front": "rule:pipeline/export.py", "address": "source:apur-bdcom"},
             "edit": {"front": "config/shopfronts.yaml"}},
    "front": {"from": {}, "edit": {"front": "config/shopfronts.yaml"}},
    "door": {"from": {}, "edit": {"all": "config/doors.yaml"}},
    "house": {"from": {}, "edit": {"all": "config/houses.yaml"}},
    "park": {"from": {"outline": "source:osm", "fence": "source:osm", "gates": "source:osm", "hours": "rule:pipeline/parks.py", "hedge": "rule:pipeline/parks.py"},
             "edit": {"gates, railing": "config/parks.yaml"}},
    "park gate": {"from": {"place": "source:osm"}, "edit": {"place": "config/parks.yaml"}},
    "metro entrance": {"from": {"place": "source:osm", "depth": "source:osm", "width": "rule:pipeline/metro.py", "surround": "source:osm"}, "edit": {}},
    "lock gate": {"from": {"place": "rule:pipeline/export.py", "levels": "source:ign-lidar"}, "edit": {}},
    "pitch": {"from": {"outline": "source:osm", "edge": "rule:pipeline/export.py"}, "edit": {}},
    "play": {"from": {"ground": "source:osm", "piece": "rule:pipeline/playgrounds.py"}, "edit": {}},
    "boat": {"from": {"all": "rule:pipeline/boats.py"}, "edit": {}},
    "bookstall": {"from": {"all": "rule:pipeline/bookstalls.py"}, "edit": {"quays": "config/bookstalls.yaml"}},
    "tree": {"from": {"place": "source:paris-trees", "species": "source:paris-trees", "size": "source:ign-lidar"}, "edit": {}},
    "furniture": {"from": {"place": "source:paris-plan", "kind": "rule:pipeline/furniture.py"}, "edit": {}},
    "street life": {"from": {"place": "source:paris-street", "layout": "rule:pipeline/streetlife.py"}, "edit": {}},
    "work on a wall": {"from": {"place": "rule:pipeline/graffiti_rule.py", "drawing": "rule:pipeline/graffiti_rule.py", "how many": "source:paris-graffiti"},
                       "edit": {"how many, where": "config/graffiti.yaml", "a known work": "config/artworks.yaml"}},
}


def about() -> dict:
    return {"about": "out/records: one record an element, by the cell that owns it (pipeline/make/records.py). <cell>.json is the export's, "
                     "<cell>.walls.json the layer of what is painted on the walls. A feature a record does not name in `from` is its kind's here.",
            "version": VERSION, "units": "metres; at: the viewer's (Lambert-93 less `origin`); @x,y in an id: Lambert-93",
            "origin": [round(float(S["ox"]), 3), round(float(S["oy"]), 3)], "ground_altitude": round(float(S["z0"]), 3),
            "sources": {k: {"name": n, "licence": l} for k, (n, l) in SOURCES.items()}, "kinds": KINDS}


# ---------------------------------------------------------------- names and places

def _num(v):
    return None if v is None or v != v else v


def _xy(x, y) -> list:
    return [round(float(x) - S["ox"], 2), round(float(y) - S["oy"], 2)]


def _ring(g) -> list:
    return [_xy(*q[:2]) for q in np.asarray(g.exterior.coords)[:-1]]


def _home(x, y):
    """The cell of a point, as the export's `home`: on the city's grid what lies past the area's cells is left to the area
    that has them; alone, an area takes it into its nearest cell."""
    k = (int(np.floor((x - S["ox"]) / E.CELL)), int(np.floor((y - S["oy"]) / E.CELL)))
    if k in S["cells"]:
        return k
    if E.grid.CITY:
        return None
    ks = np.array(list(S["cells"]))
    n = ks[np.argmin(np.abs(ks[:, 0] - k[0]) + np.abs(ks[:, 1] - k[1]))]
    return int(n[0]), int(n[1])


def _entry(file: str, key) -> str:
    return f"hand:config/{file}#{key}"


def _clean(d: dict) -> dict:
    """Without what is not known (None, "", an empty list or table): a record says nothing rather than null."""
    return {k: v for k, v in d.items() if v is not None and v != "" and v != [] and v != {}}


def _rec(id_, kind, x, y, cell=None, **more) -> dict:
    """One record; `cell` is the cell that owns it (None: none of this area's), taken out when it is written."""
    return _clean({"id": id_, "kind": kind, "name": more.pop("name", ""), "alt": _clean(more.pop("alt", {})), "at": _xy(x, y),
                   "cell": cell if cell is not None else _home(x, y), **{k: _clean(v) if isinstance(v, dict) else v for k, v in more.items()}})


# ---------------------------------------------------------------- the elements, kind by kind

def _landmarks():
    """The landmarks, statues and fountains, and the church: one record a model, in the cell of its largest footprint."""
    rows, out = R._rows(), []
    if E.CHURCH and E.church.BID in rows:
        r = rows[E.church.BID]
        q = r.geometry.representative_point()
        out.append(_rec(E.church.BID, "landmark", q.x, q.y, (int(r.ix), int(r.iy)), name="Église Saint-Ambroise",
                        drawn={"model": "by hand, in code", "eave_m": round(float(r.height), 2)}, **{"from": {"model": "rule:pipeline/church.py", "place": "source:osm"}}))
    pieces: dict = {}
    for bid in rows:
        if bid.startswith("landmark:"):
            pieces.setdefault(bid.rsplit(":", 1)[0], []).append(bid)
    fixes = E.memo.yaml(E.ROOT / "config" / "statues.yaml") or {} if (E.ROOT / "config" / "statues.yaml").exists() else {}
    for base, bids in pieces.items():
        bids.sort(key=lambda b: int(b.rsplit(":", 1)[1]))
        lm = S["marks"].get(bids[0])
        if lm is None:
            continue
        lm = R.VARIANT["marks"].get(bids[0].split(":")[1], lm)
        r = rows[bids[0]]
        q = r.geometry.representative_point()
        what, fr = lm["id"].split(":")[0], {}
        id_, kind, hand = f"landmark:{lm['id']}", "landmark", lm.get("hand_file")
        if what in ("statue", "wallace"):                 # placed by the registers: their `hand_file` is the register's address
            kind, hand = "statue", None
            if what == "wallace":                         # the register's fountains have no name of their own but their place
                id_ = f"landmark:wallace:{place_key(q.x, q.y)}"
                fr = {"place": "source:paris-fountains"}
            elif lm["id"].split(":")[1] in fixes:
                fr = {"model": _entry("statues.yaml", lm["id"].split(":")[1])}
        elif hand:
            fr = {"model": f"hand:config/landmarks/{hand}"}
            if what == "hand":
                fr["place"] = fr["model"]
        fit, ign = lm.get("parts") or [], [] if kind == "statue" else lm.get("bids", [])
        out.append(_rec(id_, kind, q.x, q.y, (int(r.ix), int(r.iy)), name=lm.get("name", ""), alt={"pieces": bids, "ign": sorted(ign), "rnb": sorted({v for i in ign for v in _rnb(i)})},
                        drawn={"nature": lm.get("nature"), "detail": lm.get("detail"), "model": "by hand" if hand else "stand-in" if kind == "statue" else "fitted to the LiDAR",
                               "solids": len(lm.get("hand") or []) or len(fit), "top_m": round(float(E.landmarks.top(lm)), 2), "ground": round(float(lm["ground"]), 2),
                               "stone": lm.get("stone"), "floodlit": bool(E.landmarks.lit(lm)) or None, "arcades": len(lm.get("galleries") or []) or None},
                        **{"from": fr}))
    return out


def _bridges():
    model = {lm["id"]: lm for lm in S["spans"]}
    out = []
    for b in E.bridges.load():
        g = Polygon(b["ring"]).buffer(0)
        lm = model.get(f"bridge:{b['id']}")
        q = Point(lm["at"]) if lm else g.representative_point()
        out.append(_rec(f"bridge:{b['id']}", "bridge", q.x, q.y, name=b["name"], alt={"osm": f"way/{b['id']}"}, ring=_ring(g) if g.geom_type == "Polygon" else None,
                        drawn={"model": "by hand" if lm else f"part of bridge:{b['part_of']}" if b.get("part_of") else "none: " + b["left"] if b.get("left") else "a plain deck",
                               "draft": b.get("draft") or None, "over": b.get("over"), "structure": b.get("structure"), "length_m": b["length_m"], "width_m": b["width_m"],
                               "private": b.get("private") or None},
                        **{"from": {"model": f"hand:config/landmarks/{b['hand_file']}"} if b.get("hand_file") else {}}))
    return out


def _quays():
    """The stairways of the lower quays that are drawn, and the quay pieces drawn flat by hand."""
    out = []
    for cell, rows in S["stair_at"].items():
        for st in rows:
            r = st["row"]
            zt, zf = S["stair_z"][r["id"]]
            out.append(_rec(f"stairs:{r['id']}", "stairway", *r["line"][0], cell, alt={"osm": f"way/{r['id']}"}, line=[_xy(*q) for q in r["line"]],
                            drawn={"width_m": r["width"], "rise_m": round(float(zt - zf), 2), "landings": len(r.get("landings") or []) or None, "sides": r.get("sides"),
                                   "draft": r.get("draft") or None},
                            **{"from": {"line": _entry("stairs.yaml", f"way {r['id']}")}}))
    for e in E.quays_hand.entries() if not S["quays"].is_empty else []:
        for p in e["pieces"] + e["joins"]:
            g, sp = p["poly"], p["spec"]
            if g.is_empty:
                continue
            q = Polygon(sp["ring"]).buffer(0).representative_point()     # of the piece as written: the same in every area that draws it
            big = max(getattr(g, "geoms", [g]), key=lambda v: v.area)
            out.append(_rec(f"quay:{e['name']}/{p['name']}", "quay", q.x, q.y, name=p["name"], ring=_ring(big),
                            drawn={"of": e["name"], "level": sp.get("level"), "levels": sp.get("levels"), "paving": sp.get("paving"), "area_m2": round(g.area), "join": sp.get("join")},
                            **{"from": {"all": _entry("quays.yaml", e["name"] + "/" + p["name"])}}))
    return out


def _by_hand():
    """The street doors and the timber houses of the hand files, on the walls the export gives them."""
    out, b = [], S["b"]
    doors = E.door_list.config() if E.door_list.FILE.exists() else []
    houses = E.houses.config() if E.houses.FILE.exists() else {"timber": [], "entresol": []}
    rows = [*doors, *houses["timber"], *houses["entresol"]]
    if not rows:
        return out
    from ..common import TO_L93
    near = shapely.union_all([Point(*TO_L93.transform(*r["at"][:2])).buffer(E.door_list.REACH + 5.0) for r in rows])
    ks = sorted(int(k) for k in b.sindex.query(near, predicate="intersects"))        # the rings in reach, in their order: the same answer as of them all
    if not ks:
        return out
    gs = [b.geometry.iloc[k] for k in ks]
    rings = [np.asarray(g.simplify(0.05).exterior.coords) - (S["ox"], S["oy"]) for g in gs]
    file = {str(r["id"]): r for r in doors}
    put, _, _, which = E.door_list.place(doors, rings) if doors else ([], [], 0, [])
    for d, k in zip(put, which):
        e, bid = file[d["id"]], b.bid.iloc[ks[k]]
        out.append(_rec(f"door:{d['id']}", "door", d["x"] + S["ox"], d["y"] + S["oy"], name=d["name"], on=bid, faces=round(float(np.degrees(np.arctan2(d["nx"], d["ny"])) % 360), 1),
                        drawn={**{k_: e.get(k_) for k_ in ("address", "head", "surround", "paint", "leaves", "over", "with", "open")}, "opening_m": [round(2 * d["s"][0], 2), d["s"][1]]},
                        **{"from": {"all": _entry("doors.yaml", d["id"])}}))
    for kind in ("timber", "entresol"):
        for r, at, nrm, hw, k in E.houses.place(houses[kind], rings)[0] if houses[kind] else []:
            skip = {"id", "name", "at", "faces"}
            out.append(_rec(f"house:{r['id']}", "house", at[0] + S["ox"], at[1] + S["oy"], name=r.get("name", ""), on=b.bid.iloc[ks[k]],
                            faces=round(float(np.degrees(np.arctan2(nrm[0], nrm[1])) % 360), 1),
                            drawn={"as": kind, **{k_: v for k_, v in r.items() if k_ not in skip and isinstance(v, (str, int, float, bool))}}, **{"from": {"all": _entry("houses.yaml", r["id"])}}))
    return out


def _parks():
    """The parks and their gates. A park's place is a point of its whole outline as the source has it, not of what lies in
    this area: two arrondissements that share a park must put it in one cell."""
    from ..parks import BARE
    out, whole, rows = [], {}, S["park_rows"]
    bare = json.loads(BARE.read_text()) if BARE.exists() else []
    ids = {p["osm"] for p in [*rows, *bare]}
    if not ids:
        return out
    green = lambda t: t.get("leisure") in ("park", "garden")
    w = E.osm.ways(green)
    for r in w[w.closed].itertuples():
        if f"way {r.osm_id}" in ids and len(r.geometry.coords) >= 4:
            whole[f"way {r.osm_id}"] = Polygon(r.geometry.coords).buffer(0)
    if any(i.startswith("relation") for i in ids):
        for r in E.osm.relations(green).itertuples():
            whole[f"relation {r.osm_id}"] = r.geometry
    if any(i.startswith("green") for i in ids):
        from .. import greens
        for r in greens.load().itertuples():
            whole[f"green {r.id}"] = r.geometry
    def place(p):
        g = whole.get(p["osm"])
        g = Polygon(p["ring"]).buffer(0) if g is None or g.is_empty else g
        return max(getattr(g, "geoms", [g]), key=lambda v: v.area).representative_point()

    for p in bare:                                        # open ground: a garden all the same, with nothing of its own to draw
        q, key = place(p), p["osm"].replace(" ", "/")
        hand, register = "config/parks.yaml" in p["why"], "register says" in p["why"]
        out.append(_rec(f"park:{key}", "park", q.x, q.y, name=p["name"], alt={"osm" if not key.startswith("green") else "register": key}, ring=[_xy(*v) for v in p["ring"]],
                        drawn={"area_m2": p["area_m2"], "railing": "none", "why": p["why"]},
                        **{"from": {"fence": _entry("parks.yaml", p["osm"]) if hand else "source:paris-green" if register else "rule:pipeline/parks.py"}}))
    fixes = E.memo.yaml(E.ROOT / "config" / "parks.yaml") or {} if (E.ROOT / "config" / "parks.yaml").exists() else {}
    for p in rows:
        q = place(p)
        key, hand = p["osm"].replace(" ", "/"), fixes.get(p["osm"]) or {}
        fr = {}
        if p["osm"].startswith("green"):
            fr["outline"] = "source:paris-green"
        if "register" in p["fenced_by"]:
            fr["fence"] = "source:paris-green"
        elif "by rule" in p["fenced_by"]:
            fr["fence"] = "rule:pipeline/parks.py"
        gates = _entry("parks.yaml", p["osm"]) if hand.get("gates") else "rule:pipeline/parks.py" if p["gate_by_rule"] else None
        if gates:
            fr["gates"] = gates
        if p.get("posted"):
            fr["hours"] = "source:paris-green"
        if hand.get("railing"):
            fr["railing"] = _entry("parks.yaml", p["osm"])
        if p.get("shrubs") == "measured":
            fr["hedge"] = "source:ign-lidar"
        out.append(_rec(f"park:{key}", "park", q.x, q.y, name=p["name"], alt={"osm" if not key.startswith("green") else "register": key}, ring=[_xy(*v) for v in p["ring"]],
                        drawn={"area_m2": p["area_m2"], "railing": "low" if p.get("low") else "tall", "fence_m": round(sum(LineString(f).length for f in p["fence"])),
                               "hedges": len(p["hedge"]), "gates": len(p["gates"]), "always_open": p["always"] or None, "hours": p["hours_from"], "fenced_by": p["fenced_by"]},
                        **{"from": fr}))
        for g_ in p["gates"]:
            m = (np.array(g_["a"]) + np.array(g_["b"])) / 2
            out.append(_rec(f"parkgate:{key}{place_key(*m)}", "park gate", *m, name=p["name"], of=f"park:{key}",
                            drawn={"width_m": round(float(np.hypot(*(np.array(g_["a"]) - np.array(g_["b"])))), 2)}, **{"from": {"place": gates} if gates else {}}))
    return out


def _small():
    """The métro's entrances, the lock gates, the boules pitches, the playgrounds' pieces, the boats, the booksellers' boxes."""
    out = []
    for e in S["entrances"]:
        out.append(_rec(f"metro:{e['osm']}", "metro entrance", *e["top"], name=e["name"], alt={"osm": e["osm"]},
                        drawn={"ref": e["ref"], "surround": "Guimard" if e["guimard"] else "plain", "depth_m": round(e["depth"], 2)}))
    if S["gates"]:                                        # a gate of the drawn locks, by OpenStreetMap's where each is the other's nearest
        n = E.osm.nodes(lambda t: t.get("waterway") == "lock_gate")
        cs = [leaf.representative_point() for leaf, _, _ in S["gates"]]
        D = np.array([[c.distance(g) for g in n.geometry.values] for c in cs]).reshape(len(cs), len(n))
        for k, (leaf, lo, hi) in enumerate(S["gates"]):
            j = int(np.argmin(D[k])) if len(n) else -1
            osm = f"node/{n.osm_id.iloc[j]}" if j >= 0 and D[k, j] < 8.0 and int(np.argmin(D[:, j])) == k else ""
            out.append(_rec(f"lockgate:{osm or place_key(cs[k].x, cs[k].y)}", "lock gate", cs[k].x, cs[k].y, alt={"osm": osm}, ring=_ring(leaf),
                            drawn={"foot": round(float(lo + S["z0"]), 2), "top": round(float(hi + S["z0"]), 2)}))
    if S["pitches"]:                                      # the pieces of one pitch (a tree pit, a path across it) are one element
        w = E.osm.ways(lambda t: t.get("leisure") == "pitch" and t.get("sport") == "boules")
        w = w[w.closed]
        whole = {f"way/{r.osm_id}": Polygon(r.geometry.coords).buffer(0) for r in w.itertuples()}
        of: dict = {}
        for p in S["pitches"]:
            best = max(((g.intersection(p).area, i) for i, g in whole.items()), default=(0.0, ""))
            q = p.representative_point()
            of.setdefault(best[1] if best[0] > 0.5 * p.area else place_key(q.x, q.y), []).append(p)
        for i, ps in of.items():
            q = (whole[i] if i in whole else ps[0]).representative_point()
            out.append(_rec(f"pitch:{i}", "pitch", q.x, q.y, alt={"osm": i if i in whole else ""}, ring=_ring(max(ps, key=lambda p: p.area)),
                            drawn={"game": "boules", "area_m2": round(sum(p.area for p in ps)), "pieces": len(ps) if len(ps) > 1 else None}))
    hand = E.memo.yaml(E.ROOT / "config" / "skate.yaml") or {} if (E.ROOT / "config" / "skate.yaml").exists() else {}
    for o in S["play_rows"]:
        out.append(_rec(f"play:way/{o['of']}:{o.get('is', o['kind'])}{place_key(*o['c'])}", "play", *o["c"], of=f"way/{o['of']}", drawn={"piece": o["kind"], "is": o.get("is")},
                        **{"from": {"piece": _entry("skate.yaml", f"way {o['of']}")} if o["kind"] == "skate" and f"way {o['of']}" in hand else {}}))
    for o in S["boat_rows"]:
        out.append(_rec(f"boat:{o['kind']}{place_key(*o['c'])}", "boat", *o["c"], drawn={"is": o["kind"], "length_m": round(float(o["len"]), 2), "beam_m": round(float(o["beam"]), 2)}))
    for o in S["book_rows"]:
        out.append(_rec(f"bookstall:{place_key(*o['p'])}", "bookstall", *o["p"], drawn={"open": bool(o["open"])}))
    return out


def _handle(t, n) -> str:
    return f"{t}/{int(n)}" if isinstance(t, str) and t else ""


def _shops():
    """Every place of the area, with the building whose front it has; and the fronts by hand that are no place's. Whether it
    was given a front is the building's to say: the rule `records` puts it in (`_fronts`)."""
    sh, out, b = S["sh"], [], R._rows()
    at = {(q[0], q[1]): bid for bid, qs in S["pois"].items() for q in qs}
    hand = {(bid, xy): e for bid, es in S["hand_fronts"].items() for xy, e in es.items()}
    loose = {k: (x, y) for k, (x, y) in enumerate(zip(sh.geometry.x, sh.geometry.y)) if str(at.get((x, y), "landmark:")).startswith("landmark:")}
    arc = E.arcade_places(S["arc"], [(x, y, "", k, 0) for k, (x, y) in loose.items()]) if S["arc"] else {}
    under = {q[3]: (run, q[0], q[1]) for run, qs in arc.items() for q in qs}
    survey = sh.survey_id if "survey_id" in sh.columns else [""] * len(sh)
    hrs = E.hours.load()
    hours = S["rows"] if hrs and len(hrs["rows"]) == len(sh) else []      # with the hours off the rows are the export's own stand-ins
    for k, (t, n, x, y, kind, trade, tsrc, name, src, num, street, sid) in enumerate(zip(
            sh.osm_type, sh.osm_id, sh.geometry.x, sh.geometry.y, sh.kind, sh.trade, sh.trade_source, sh["name"], sh.source, sh.num, sh.street, survey)):
        osm, sid = _handle(t, n), sid if isinstance(sid, str) else ""
        bid, cell, run = at.get((x, y)), None, None
        if bid is not None and not bid.startswith("landmark:"):
            cell = (int(b[bid].ix), int(b[bid].iy))
        elif k in under:
            run = under[k]
            cell = next((c for c, ks in S["arc_at"].items() if run[0] in ks), None)
        cell = None if cell == (E.NOWHERE, E.NOWHERE) else cell if cell is not None else _home(x, y)
        e = hand.get((bid, (x, y)))
        e = e if e and str(e.get("shop")) == E.shopfronts.handle(t, n) else None
        fr = {} if src == "osm" else {"place": "source:apur-bdcom", "name": "source:apur-bdcom", "trade": "source:apur-bdcom"}
        if tsrc == "bdcom":
            fr["trade"] = "source:apur-bdcom"
        if e:
            fr["front"] = _entry("shopfronts.yaml", e["id"])
        hr = hours[k] if k < len(hours) else None
        r = _rec(f"shop:{osm or sid}", "shop", x, y, cell, name=name if isinstance(name, str) else "", alt={"osm": osm, "survey": sid}, on=bid,
                 drawn={"kind": kind, "trade": trade, "address": f"{num} {street}".strip() if isinstance(num, str) else "", "hours": None if not hr else "typical" if hr[1] else "mapped"},
                 **{"from": fr})
        r["cell"] = cell
        r["_at"] = (("arcade", run[1], run[2]) if run else (bid, x, y)) + (f"{kind}|{name if isinstance(name, str) else ''}",)
        out.append(r)
    for (bid, xy), e in hand.items():
        if not e.get("shop"):
            r = _rec(f"front:{e['id']}", "front", *xy, (int(b[bid].ix), int(b[bid].iy)), name=str(e.get("name") or ""), on=bid,
                     drawn={"second front of": str(e["with"]) if e.get("with") else None}, **{"from": {"front": _entry("shopfronts.yaml", e["id"])}})
            r["_at"] = (bid, *xy, None)
            out.append(r)
    return out


def _bulk():
    """What stands by the thousand: the trees, the furniture of the street plan, the street life. Their records say little."""
    out, tr, fu = [], S["tr"], S["fu"]
    ox, oy, CELLS = S["ox"], S["oy"], S["cells"]
    own = lambda ix, iy: (int(ix), int(iy)) if (int(ix), int(iy)) in CELLS else None
    for i, g, ge, es, fr_, h, cr, cb, src, ix, iy in zip(tr.idbase, tr.geometry, tr.genre, tr.espece, tr.libellefrancais, tr.height, tr.crown_r, tr.crown_base, tr.source, tr.ix, tr.iy):
        alone = src == "lidar-only"                       # found by the LiDAR alone: its `L<k>` is its place in a list
        r = {"id": f"tree:{place_key(g.x, g.y) if alone else i}", "kind": "tree", "name": _num(fr_) or "", "at": _xy(g.x, g.y), "cell": own(ix, iy),
             "drawn": {"species": f"{_num(ge) or ''} {_num(es) or ''}".strip(), "height_m": round(float(h), 1), "crown_m": round(float(cr), 1), "crown_from_m": round(float(cb), 1)}}
        if not r["name"]:
            del r["name"]
        if not r["drawn"]["species"]:
            del r["drawn"]["species"]
        if alone:
            r["from"] = {"place": "source:ign-lidar"}
        elif src != "lidar":
            r["from"] = {"size": "source:paris-trees" if src == "register" else "rule:pipeline/trees.py"}
        out.append(r)
    for kind, g, src, h, ix, iy, fid in zip(fu.kind, fu.geometry, fu.src, fu.height, fu.ix, fu.iy, fu.fid):
        s = src if src is not None and not isinstance(src, float) else g
        q = g if g.geom_type == "Point" else g.representative_point()
        r = {"id": f"furniture:{kind}{place_key(s.x, s.y) if s.geom_type == 'Point' else shape_key(s)}", "kind": "furniture", "at": _xy(q.x, q.y), "cell": own(ix, iy), "drawn": {"is": kind, "height_m": round(float(h), 2)}}
        if g.geom_type.endswith("LineString"):
            r["drawn"]["length_m"] = round(g.length, 1)
        if kind == "lawn_edge":
            r["from"] = {"kind": "rule:pipeline/export.py"}
        out.append(r)
    sh, survey = S["sh"], S["sh"].survey_id if "survey_id" in S["sh"].columns else None
    for o in S["life"]:
        x, y = float(o["c"][0]), float(o["c"][1])
        d = {"is": o["kind"]}
        for k_, n_ in (("units", "tables"), ("bikes", "bicycles")):
            if o.get(k_):
                d[n_] = len(o[k_])
        r = {"id": f"life:{o['kind']}{place_key(x, y)}", "kind": "street life", "at": _xy(x, y), "cell": own(o["ix"], o["iy"]), "drawn": d}
        si = int(o.get("row") or 0) - 1
        if 0 <= si < len(sh):
            r["of"] = f"shop:{_handle(sh.osm_type.iloc[si], sh.osm_id.iloc[si]) or survey.iloc[si]}"
        if o.get("place") is not None:
            r["from"] = {"place": "hand:config/shopfronts.yaml", "layout": "hand:config/shopfronts.yaml"}
        out.append(r)
    return out


def ready() -> dict:
    """Every element but the buildings, by its cell, with its final id; worked out once a run, before the cells are handed
    to the pool. The buildings' ids are IGN's or the City's own; their records are made cell by cell."""
    if "records" not in R._C:
        recs = [r for f in (_landmarks, _bridges, _quays, _by_hand, _parks, _small, _shops, _bulk) for r in f()]
        recs, clash, twins = number(recs)
        bids = S["b"].bid
        clash += sorted(set(bids[bids.duplicated()]))
        by: dict = {}
        for r in recs:
            by.setdefault(r.pop("cell", None), []).append(r)
        beyond = len(by.pop(None, []))
        R._C["records"] = {"by": by, "clash": clash, "twins": twins, "beyond": beyond}
    return R._C["records"]


def _ign() -> dict:
    """{building: (its RNB ids, IGN's or the survey's word for its height)}, and which were photographed: read once a run."""
    if "ign" not in R._C:
        h = E.heights.load()
        R._C["ign"] = dict(zip(h.bid, h.identifiants_rnb.fillna("")))
        f = E.area_cfg.RAW_AREA / "fronts" / "choice.json"
        R._C["seen"] = {v["bid"] for v in json.loads(f.read_text())["views"]} if f.exists() else None
        f = E.eras.RESULT
        R._C["dated"] = {k for k, v in json.loads(f.read_text()).items() if v[1]} if f.exists() else set()
    return R._C["ign"]


def _rnb(bid: str) -> list[str]:
    return [v for v in re.split(r"[/,; ]+", _ign().get(bid, "")) if v]


_HEIGHT = {"lidar": None, "lidar+dtm": None, "lidar-infill": None, "bdtopo": "source:ign-bdtopo", "default": "rule:pipeline/heights.py"}


def _building(r) -> dict:
    """A building as the rule `bldg` draws it: the same bytes worked out, read back as words."""
    bid, era, prof, read = r.bid, int(S["era_of"].get(r.bid, 0)), S["profiles"].get(r.bid), S["read_fronts"].get(r.bid)
    hsh, levels, fr = R.zlib.crc32(bid.encode()), S["levels"].get(bid), {}
    first, second = hsh & 255, (hsh >> 8) & 255
    wall = prof[0] if prof else float(r.height)
    st = E._storeys(levels, wall, prof[2] - prof[0] if prof else 0.0) if era else 0
    if era:
        second = (second & 15) | (st << 4)
    how = "by lot"
    if era and read is not None:
        first, how = E.fronts.first_byte(first, era, read), "read off photographs: " + ", ".join(n for k, n in (("brick", "the material"), ("k", "the wash"), ("bay", "the bays")) if k in read)
        fr["front"] = "source:panoramax"
    elif era in S["brick_share"]:
        first, how = E.fronts.first_byte(first, era, E.fronts.by_share(first, second, S["brick_share"][era])), "by lot, with the period's share of brick"
    drawn = {"ground": round(float(r.ground_z), 2), "height_m": round(float(wall), 2)}
    if prof:
        drawn["roof"] = {"eave_m": round(float(prof[0]), 2), "break_m": round(float(prof[1]), 2), "ridge_m": round(float(prof[2]), 2)}
    else:
        fr["roof"] = "rule:pipeline/export.py"
    if era:
        w0, dw = E.BAY_WIDTH[era]
        brick = (first % 3 == 2 if era == 4 else first % 3 < 2) if era in E.fronts.BRICK_ERAS else None
        drawn.update(period=E.eras.NAMES[era], dated=bid in R._C["dated"], floors=st or None, front=_clean({"brick": brick, "wash": (first // 4) % 4, "bay_m": round(w0 + first % 4 * dw, 2), "chosen": how}))
        if drawn["dated"]:
            fr["period"] = "source:ign-bdtopo"
        if not st:
            fr["floors"] = LOOK
    seen = R._C["seen"]
    drawn["photographs"] = None if seen is None else "read" if read is not None else "seen, not read" if bid in seen else "none"
    if bid in S["passage_clear"]:
        drawn["passage"] = True
    if bid.startswith("VB"):
        fr["footprint"] = "source:paris-volumes"
    h = _HEIGHT.get(str(r.height_source).replace("+min2m", ""))
    if h:
        fr["height"] = fr["ground"] = h
    q = r.geometry.representative_point()
    return _rec(bid, "building", q.x, q.y, (int(r.ix), int(r.iy)), alt={"rnb": _rnb(bid)},
                drawn={**_clean(drawn), "area_m2": round(float(r.geometry.area))}, **{"from": fr})


@core.source("records_of")
def _records_of(ix, iy):
    """The elements a cell owns, its buildings with them, by their ids."""
    key, rows = (ix, iy), R._rows()
    out = list(ready()["by"].get(key, []))
    for bid in R.cell_bids(ix, iy):
        if not bid.startswith("landmark:") and bid != (E.church.BID if E.CHURCH else ""):
            r = _building(rows[bid])
            r.pop("cell", None)
            out.append(r)
    out.sort(key=lambda r: (r["kind"], r["id"]))
    return R.Read(out, json.dumps(out, sort_keys=True).encode())


@core.rule("records", version=VERSION, raw=True)
def records(ctx, key) -> bytes:
    """A cell's records as its file has them. Whether a place got a shop front comes from the part that drew the building."""
    rows = [dict(r) for r in ctx.read("records_of", *key).value]
    had: dict = {}
    for r in rows:
        at = r.pop("_at", None)
        if at is None:
            continue
        on, x, y, who = at
        if on is None or str(on).startswith("landmark:"):
            r["drawn"] = {**r.get("drawn", {}), "front": "none: " + ("no building within 8 m" if on is None else "on a landmark's model, which has its own walls")}
            continue
        if on not in had:
            part = ctx.need("arcades", key) if on == "arcade" else ctx.need("bldg", on)
            had[on] = {}
            for px, py, kind, name, why in part.get("lists", {}).get("shops", []):    # a building a passage cuts is drawn in pieces, and its
                for k in (f"{kind}|{name}", None):                                    # places put to each: one that takes it is enough
                    had[on].setdefault((round(px, 3), round(py, 3), k), []).append(why)
        why = had[on].get((round(x, 3), round(y, 3), who))
        why = ("" if "" in why else why[0]) if why else "its building has no street front"
        r["drawn"] = {**r.get("drawn", {}), "front": f"none: {why}" if why else "under the arcades" if on == "arcade" else "by hand" if r.get("from", {}).get("front") else "by rule"}
    return file_of(key, rows)
