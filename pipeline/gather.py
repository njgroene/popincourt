"""The files the viewer reads about a whole map, put together from what each cell says of itself.

The export makes each cell by itself: its mesh (`out/cells/<name>.glb`) and, beside it, a side file
(`out/sides/<name>.json`) that holds everything else the viewer is told of what stands in that cell: the
footprints, trees, posts and other solids it cannot walk through, its seats, its lamps, its métro entrances, its parks,
the decks of its bridges, the weekly table of each of its places, and what the export counted while it drew
it. A cell is whole without its neighbours, so it can be made in parallel with them, kept while they are made
again, and taken into a map from the area that owns it (compose.py).

What a map needs as single files is written here from those side files, the same way for one area and for a
map made of several: `cells/index.json`, `collision.json`, `hours.json`, `lamps.json`, `parks.json`, `life/seats.json`, and the
counts the report reads (`shops_placed.json`). What does not belong to a cell comes in `top`
(`out/sides/_area.json`): the outline, the open water, the closed railway land, the heightfield, the start.

Places are numbered inside their cell (a front carries its number in 14 bits, and a city has more places than
that): `rows` in a cell's line of the index is what the viewer adds to a number read in that cell's mesh to
find its row in hours.json.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

COUNTS = ("storeys", "fronts", "shops", "signs", "blinds", "plaques", "foot", "roof", "hand")


def whole(f: Path, data: bytes | str) -> None:
    """Write a file beside itself and move it into place, never over it: a map holds the parts' meshes (and a few more
    files) as hard links (compose.py), so a file written in place would change the map's under it before the map is put
    together again; and a viewer or a step reading the file while it is written sees the old file or the new one, never
    half of one."""
    f = Path(f)
    tmp = f.with_name(f".{f.name}.{os.getpid()}.tmp")
    (tmp.write_bytes if isinstance(data, bytes) else tmp.write_text)(data)
    os.replace(tmp, f)


def _keep(f: Path, text: str) -> None:
    """Write a file only when what it holds changed: the steps made from it (rebuild.py) then stand, and a map's
    path check is not run again for a change that did not reach its collision. Moved into place (`whole`)."""
    if not f.exists() or f.read_text() != text:
        whole(f, text)


def add(into: dict, more: dict) -> dict:
    """Counts added up, key by key."""
    for k, v in more.items():
        if isinstance(v, dict):
            add(into.setdefault(k, {}), v)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            into[k] = into.get(k, 0) + v
        else:
            into.setdefault(k, v)
    return into


def write(out: Path, interim: Path, sides: list[dict], top: dict) -> dict:
    """Write the map's files under `out` (and its counts under `interim`) from the cells' side files, in the
    order given, and what is not a cell's (`top`). Returns the index."""
    entries, tables, places, lamps, parks, decks, lit = [], [], [], [], [], [], []
    col = {"buildings": [], "trees": [], "posts": [], "solids": [], "timed": [], "metro": [], "over": [], "under": []}
    counts: dict = {k: {} for k in COUNTS}
    at = {"blind": [], "plaque": [], "steep": [], "hand": [], "hand_miss": []}
    seats = []
    fronts = 0
    for s in sides:
        first = len(places)                               # the rows of this cell follow those of the cells before it
        for t, *rest in s["hours"]["rows"]:
            week = s["hours"]["tables"][t]
            if week not in tables:
                tables.append(week)
            places.append([tables.index(week), *rest])
            fronts += bool(rest[4] or rest[5])
        if s.get("entry"):
            entries.append({**s["entry"], **({"rows": first} if s["hours"]["rows"] else {})})
        n = len(col["solids"])
        col["timed"] += [[n + k, first + row] for k, row in s["timed"]]
        col["solids"] += s["solids"] + s.get("walls", [])
        for k in ("buildings", "trees", "posts", "metro"):
            col[k] += s[k]
        for k in ("over", "under"):
            col[k] += s.get(k, [])
        seats += [[x, y, z, face, first + row if row > 0 else row, cover, side]
                  for x, y, z, face, row, cover, side in s.get("seats", [])]
        lamps += s["lamps"]
        lit += s.get("lit", [])
        parks += s["parks"]
        decks += s["decks"]
        add(counts, s["counts"])
        at["blind"] += [[*b[:6], first + b[6] if b[6] else 0] for b in s["at"]["blind"]]
        at["plaque"] += s["at"]["plaque"]
        at["steep"] += s["at"]["steep"]
        at["hand"] += s["at"].get("hand", [])
        at["hand_miss"] += s["at"].get("hand_miss", [])

    index = {
        "version": 2, "area": top["area"], "title": top["title"], "crs": "EPSG:2154", "origin": top["origin"],
        "frame": "local x=east, y=north, z=up (metres); glTF X=east, Y=up, Z=south",
        "cell_size": top["cell_size"], "ground_model": top["ground_model"],
        "classes": {"wall": 0, "roof": 1, "roadway": 2, "pavement": 3, "ground": 4, "kerb": 5, "tree": 6},
        "class_0": "walls; COLOR_0.a 255 = street or courtyard front (the shader draws windows on it), 100 = party wall",
        "class_2": "carriageway; COLOR_0.a 255 plain, 120 cycle track, 200 white paint (crossing bands)",
        "class_4": "ground, cover told by COLOR_0.a: 255 plain, 40 grass, 80 planting, 120 gravel or sand, 160 water, 200 play surface, 224 railway ballast",
        "class_6": top["class_6"],
        "class_encoding": "round(COLOR_0.r * 255 / 40); on walls and roofs what is left over is the building's period, 1 to 8 (eras.py), 0 = none",
        "storeys_encoding": "where a wall has a period: floor(COLOR_0.b * 255 / 16) is its number of upper floors from IGN's count of levels, 0 = not known",
        "storeys": counts["storeys"],
        "fronts_encoding": "where the fronts step read a building from photographs, COLOR_0.g is made so that the viewer's own rules "
                           "(bay width from g % 4, wash from floor(g / 4) % 4, brick from g % 3) draw what was read; no colour comes from a photograph",
        "fronts": counts["fronts"],
        "rows_encoding": "a place is numbered inside its cell: add the cell's `rows` to the number a mesh carries to find its row in hours.json",
        "start": top["start"],
        "ground": top["ground"],
        # walked surfaces that are not the ground: inside `ring` the walker stands at the height `profile` gives
        # for the distance along `u` from `o` (metres above the origin's ground, like the heightfield)
        "railway": top.get("railway", {}), "banks": top.get("banks", {}),
        "streets_sheet": top.get("streets_sheet", {}),    # the streets drawn from the returns on their own axis (terrain.py)
        "decks": decks,
        **({"parts": top["parts"]} if top.get("parts") else {}),
        "cells": entries,
    }
    (out / "life").mkdir(parents=True, exist_ok=True)
    _keep(out / "life" / "seats.json", json.dumps(seats, separators=(",", ":")))
    (out / "cells").mkdir(parents=True, exist_ok=True)
    steep = [t for t in at["steep"] if t[5]]
    _keep(interim / "shops_placed.json", json.dumps({
        **counts["shops"], **top.get("shops", {}), "signs": counts["signs"], "blinds": counts["blinds"], "plaques": counts["plaques"],
        "hand_fronts": {k: v for k, v in counts["hand"].items() if v},  # the fronts of config/shopfronts.yaml drawn, by entry
        "hand_at": at["hand"],                                        # where each was drawn: [id, x0, y0, x1, y1, nx, ny]
        "hand_missed": sorted({tuple(t) for t in at["hand_miss"]}),   # why one found no bays: [id, why]
        "blind_at": at["blind"], "plaque_at": at["plaque"],
        "fronts_on_local_ground": {**{k: int(v) for k, v in counts["foot"].items()},
                                   "sloping_on_streets": len(steep), "sloping_on_streets_followed": sum(1 for t in steep if t[4]),
                                   "by_depth_on_streets": {f"{lo}-{hi} m": sum(1 for t in steep if lo <= t[0] < hi) for lo, hi in ((0.3, 0.5), (0.5, 0.8), (0.8, 1.2), (1.2, 9))},
                                   "steepest_on_streets": [[t[0], t[1], t[2], round(t[3]), t[4]] for t in sorted(steep, reverse=True)[:40]]},
        "roof_detail": counts["roof"]}, indent=1))
    # hours.json: row i + 1 of `places` is what a front, a sign or a terrace goes by whose cell starts at `rows` and
    # whose mesh carries i + 1 - rows
    if places:
        _keep(out / "hours.json", json.dumps({
            "about": "places[i] is row i + 1: [table, 1 if its hours are assumed, kind, x, y, and the way its front faces (0, 0 when no front is drawn), optional trade ID (trades.py, absent = generic), then 1 if its shutter, when down, carries a tag (wallspans.shutter_tags)]. "
                     "tables: seven lists of [start, end] in minutes, Monday first; an end over 1440 runs past midnight. A place is numbered inside its "
                     "cell: the row of what a mesh carries is that number plus the cell's `rows` in cells/index.json. The tables of a terrace that "
                     "stand in the next cell to their café's have a row of their own there, with the café's table and the kind `terrace`.",
            "kinds": top["kinds"], "tables": tables, "places": places,
            "counts": {"fronts": fronts, **top.get("life_rows", {})}}, separators=(",", ":")))
    else:
        (out / "hours.json").unlink(missing_ok=True)
    _keep(out / "flyover.json", json.dumps(top.get("flyover") or []))
    # every light, in decimetres from the origin: street lamps, and one over the mouth of each métro entrance
    _keep(out / "lamps.json", json.dumps(lamps, separators=(",", ":")))
    # the ground of every floodlit monument, as rings in metres: the viewer lights what stands on it after dark
    _keep(out / "lit.json", json.dumps(lit, separators=(",", ":")))
    # the parks for the viewer: each outline, its gates and the hours it is open; and one leaf of a gate, which it swings
    _keep(out / "parks.json", json.dumps({"leaf": {"file": "parks/leaf.glb", "width": top["gate_leaf"]}, "parks": parks}, separators=(",", ":")))
    # collision: building footprints as 2D polygons in local coordinates, plus the walkable boundary
    _keep(out / "collision.json", json.dumps({
        "version": 1, "units": "metres", "frame": "x=east, y=north, relative to the origin in cells/index.json",
        "bounds": top["bounds"], "trees": col["trees"], "posts": col["posts"], "metro": col["metro"],
        # [which of `solids`, row in hours.json]: the tables of a terrace, which stand there only while the place is open
        "timed": col["timed"],
        # with the two sides of each bridge that is walked on, as walls: it is entered at its ends
        "solids": col["solids"],
        # open water: closed to the walker, who crosses by the bridges cut out of it
        "water": top["water"],
        # railway land: closed to the walker like the water, and crossed by the bridges cut out of it
        "closed": top["closed"],
        # a river's lower quays: walked on, at the level of the second heightfield (cells/index.json, ground.low)
        "quays": top.get("quays", []),
        # where the ground has that second level (the quays with their rim in the water)
        "low": top.get("low", []),
        # walls on one level only: `over`, the sides of a bridge that passes over a lower quay (to who is on the bridge);
        # `under`, the quay wall and the water's edge under a bridge (to who is on the quay)
        "over": col["over"], "under": col["under"],
        "buildings": col["buildings"]}, separators=(",", ":")))
    _keep(out / "cells" / "index.json", json.dumps(index, indent=1))
    return index
