"""Street doors drawn by hand: the coach doors and portals of the old town that `config/doors.yaml` lists, each set
into the wall it belongs to.

A front is a type of its period (web/src/look.ts), and its door a door by rule (gateRule there): an arch or a
lintel, a paint, leaves, by lot. Where a door is known, that is not good enough: the red doors of the hôtel
d'Hozier are red, and stand under a round head. So the hand file names such doors one by one, in the words the
drawing has (head, surround, paint, leaves, what fills the head, what goes with it), with the place of each: the
City's address plaque, and the way its wall faces. This step finds the wall: the side of a building footprint
nearest the plaque that looks that way (REACH, TURN), with the door moved along it until it stands clear of the
wall's ends. The viewer draws the door there, over whatever the rule had put on that stretch of wall.

Nothing is downloaded and no photograph is read here: what a door looks like was written into the hand file by
whoever looked at the photographs. A door whose wall is not found (the building has a hand model that draws its
own, the plaque is on the far side of a court) is left out and named in the report.

A gate that stands open onto a public passage (`open: true`) is drawn at the passage's mouth: its stone and its
head on the front, the vault's shadow in the head, its leaves folded back against the walls inside. Its `ways`, the
OpenStreetMap ways of the passage that run under buildings, are cut through them by the export as any building
passage (export.passages), the opening as wide as the entry says and the vault as high as its head springs; a way
OpenStreetMap closes to the public (`access=private`, `no`) is never cut, whatever the entry says. Such a gate is
placed by its way: the threshold is where the way crosses the line of the front.

The same step sets the house fronts drawn by hand (config/houses.yaml, pipeline/houses.py): the timber-framed
houses, and the rows whose entresol is known. They go into the same file, with `kind`.

Output: data/.../out/doors.json, [{id, name, x, y, nx, ny, s, l}] in local metres: the middle of the threshold,
the way the wall faces, and the two rows of numbers the shader takes (gatePart in web/src/look.ts); a house front
has `kind: "house"` and its own rows (houses.py).
"""
from __future__ import annotations

import json

import numpy as np
import shapely
import yaml
from pyproj import Transformer

from . import area, houses, issues
from .common import INTERIM, OUT, load_origin

FILE = area.ROOT / "config" / "doors.yaml"
RESULT = OUT / "doors.json"
FOOTING = INTERIM / "doors_at.json"
REACH = 16.0      # m from the address plaque within which the wall is looked for
TURN = 55.0       # degrees a wall may face away from what the entry says
CLEAR = 0.7       # m of wall kept between the opening and the wall's end
ROOM = 1.1        # m of wall either side of the opening that the door's stone frame takes (the viewer draws it that wide)

HEAD = {"lintel": 0, "segment": 1, "round": 2}
SURROUND = {"band": 0, "channelled": 1, "cornice": 2, "pediment": 3}
PAINT = {"green": 0, "forest": 1, "navy": 2, "blue": 3, "burgundy": 4, "red": 5, "oak": 6, "brown": 7, "grey-green": 8,
         "black-green": 9, "grey": 10, "bleached": 11, "teal": 12, "slate": 13, "honey": 14, "blue-black": 15}
LEAVES = {"fields": 0, "nails": 1, "fans": 2, "round": 3, "planks": 4, "grille": 5, "none": 6}
OVER = {"leaves": 0, "wood": 1, "lattice": 2, "fan": 3, "open": 4}
WITH = {"guards": 1, "hoops": 2, "knocker": 4, "brass": 8, "spy": 16, "wicket": 32, "cartouche": 64}
OPEN = 128        # added to the extras of a gate that stands open (look.ts: gateOpen)
CLEAR_UNDER = 0.20   # m the vault of an open gate's passage is cut lower than where its head springs: the head is drawn over it
CLEAR_LEAST = 2.40   # m: no passage is cut lower than this


def config() -> list[dict]:
    if not FILE.exists():
        return []
    rows = (yaml.safe_load(FILE.read_text()) or {}).get("doors") or []
    for r in rows:
        for key, table in (("head", HEAD), ("surround", SURROUND), ("paint", PAINT), ("leaves", LEAVES), ("over", OVER)):
            if r.get(key) not in table:
                raise SystemExit(f"{FILE.name}: door {r.get('id')}: `{key}: {r.get(key)}` is not one of {', '.join(table)}")
        for w in r.get("with") or []:
            if w not in WITH:
                raise SystemExit(f"{FILE.name}: door {r.get('id')}: `with: {w}` is not one of {', '.join(WITH)}")
        if r.get("ways") and not r.get("open"):
            raise SystemExit(f"{FILE.name}: door {r.get('id')}: `ways` are for a gate that stands open (`open: true`)")
        if r.get("open") and r["leaves"] == "grille":
            raise SystemExit(f"{FILE.name}: door {r.get('id')}: a grille that stands open is not drawn: give it `leaves: planks` or `none`")
    return rows


def spring(r: dict) -> float:
    """Where the head of an entry's opening springs, m above the threshold (gateSpring in look.ts)."""
    w, h = (float(v) for v in r["opening"])
    return h if r["head"] == "lintel" else h - 0.36 * w / 2 if r["head"] == "segment" else h - w / 2


def open_gates() -> list[dict]:
    """The gates that stand open onto a passage, with what the export cuts for each: {id, at, width, clear, ways, through}."""
    return [{"id": str(r["id"]), "at": [float(v) for v in r["at"]], "width": float(r["opening"][0]),
             "clear": max(CLEAR_LEAST, spring(r) - CLEAR_UNDER), "ways": [int(w) for w in r.get("ways") or []],
             "through": bool(r.get("through"))}
            for r in config() if r.get("open")]


def _runs(ring: np.ndarray):
    """The straight stretches of a footprint's ring: (start, end, outward normal), corners of under 12 degrees ignored."""
    p = ring[:-1] if np.allclose(ring[0], ring[-1]) else ring
    n = len(p)
    if n < 3:
        return []
    area2 = float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))
    seg = np.roll(p, -1, axis=0) - p
    length = np.hypot(seg[:, 0], seg[:, 1])
    keep = length > 0.05
    ang = np.arctan2(seg[:, 1], seg[:, 0])
    # start a run at a real corner
    turn = np.abs((ang - np.roll(ang, 1) + np.pi) % (2 * np.pi) - np.pi)
    starts = [i for i in range(n) if keep[i] and turn[i] > np.radians(12.0)] or [0]
    out = []
    for k, i in enumerate(starts):
        j = starts[(k + 1) % len(starts)]
        a, b = p[i], p[j] if j != i else p[(i + n - 1) % n]
        d = b - a
        L = float(np.hypot(*d))
        if L < 1.0:
            continue
        t = d / L
        nrm = np.array([t[1], -t[0]]) if area2 > 0 else np.array([-t[1], t[0]])   # outward of a ring that turns anticlockwise
        out.append((a, b, nrm))
    return out


def footing() -> None:
    """What the export itself takes from the hand file: where each door near this area stands and how wide it is, since
    the export keeps the shops clear of them. Written only when it changes (the cells are made again when a file of
    interim/ is newer than they are): a new paint on a door does not make them again, a door moved or added does.
    Called before the export (rebuild.refresh)."""
    from .test_area import OUT_FILE
    if not OUT_FILE.exists():
        return
    box = shapely.union_all([shapely.geometry.shape(f["geometry"]) for f in json.loads(OUT_FILE.read_text())["features"]]).buffer(0.003)
    near = [[str(r["id"]), *[round(float(v), 7) for v in r["at"]], float(r["faces"]), float(r["opening"][0])]
            for r in config() if box.contains(shapely.Point(*r["at"]))]
    text = json.dumps(sorted(near), separators=(",", ":"))
    if (near or FOOTING.exists()) and (not FOOTING.exists() or FOOTING.read_text() != text):
        FOOTING.write_text(text)


def _mouth(r: dict, to, ox, oy):
    """An open gate's mouth by its ways: the end of a way nearest the entry's place, and the way's last stretch
    there (a point inside, the end), in local metres; None if no way of the entry is in the data."""
    want = {int(w) for w in r.get("ways") or []}
    if not want:
        return None
    from . import osm
    ws = osm.ways(lambda t: True)
    ws = ws[ws.osm_id.isin(want)]
    if not len(ws):
        return None
    x, y = to.transform(*r["at"])
    best = None
    for g in ws.geometry:
        c = np.asarray(g.coords)
        for e, n in ((0, 1), (-1, -2)):
            d = float(np.hypot(*(c[e] - (x, y))))
            if best is None or d < best[0]:
                best = (d, c[n] - (ox, oy), c[e] - (ox, oy))
    return best[1], best[2]


def place(rows: list[dict], rings: list[np.ndarray], bounds=None):
    """Each door of `rows` set into the wall it belongs to among `rings` (footprints, local metres):
    (the doors as the viewer takes them, the rows that found no wall, how many lie in the area, the ring of each door)."""
    ox, oy = load_origin()
    to = Transformer.from_crs(4326, 2154, always_xy=True)
    tree = shapely.STRtree([shapely.LineString(r) for r in rings])
    bounds = shapely.Polygon() if bounds is None else bounds
    out, lost, n_in, which = [], [], 0, []
    for r in rows:
        x, y = to.transform(*r["at"])
        x, y = x - ox, y - oy
        here = shapely.Point(x, y)
        if not bounds.is_empty and not bounds.buffer(20.0).contains(here):
            continue                                       # another area's door
        n_in += 1
        b = np.radians(float(r["faces"]))
        face = np.array([np.sin(b), np.cos(b)])
        w, h = (float(v) for v in r["opening"])
        mouth = _mouth(r, to, ox, oy) if r.get("open") else None
        if mouth is not None:                              # an open gate stands where its passage meets the front
            x, y = mouth[1]
            here = shapely.Point(x, y)
        best = None
        for k in tree.query(here.buffer(REACH)):
            for a, c, nrm in _runs(rings[int(k)]):
                if float(nrm @ face) < np.cos(np.radians(TURN)):
                    continue
                d = c - a
                L = float(np.hypot(*d))
                t = d / L
                s = float(np.clip((np.array([x, y]) - a) @ t, 0.0, L))
                dist = float(np.hypot(*(a + t * s - np.array([x, y]))))
                if dist > REACH:
                    continue
                if mouth is not None:                      # the line of this front, met by the way: no need to fit in the run
                    p0, p1 = mouth
                    dv = p1 - p0
                    den = float(dv @ nrm)
                    if abs(den) < 1e-6:
                        continue
                    lam = float((a - p0) @ nrm) / den
                    hit = p0 + lam * dv
                    along = float((hit - a) @ t)
                    if along < -w or along > L + w or float(np.hypot(*(hit - p1))) > REACH:
                        continue                           # the way meets this front's line beyond the front
                    score = float(np.hypot(*(hit - p1))) + 6.0 * (1.0 - float(nrm @ face))
                    if best is None or score < best[0]:
                        best = (score, hit, nrm, 2 * w, int(k))
                    continue
                room = w / 2 + CLEAR
                s = L / 2 if L < 2 * room else float(np.clip(s, room, L - room))
                score = dist + (4.0 if L < 2 * room else 0.0) + 6.0 * (1.0 - float(nrm @ face))
                if best is None or score < best[0]:
                    best = (score, a + t * s, nrm, L, int(k))
        if best is None:
            lost.append(r)
            continue
        _, at, nrm, L, k = best
        which.append(k)
        w = min(w, max(L - 0.6, 1.6))
        out.append({"id": str(r["id"]), "name": r.get("name", ""), "x": round(float(at[0]), 2), "y": round(float(at[1]), 2),
                    "nx": round(float(nrm[0]), 4), "ny": round(float(nrm[1]), 4),
                    "s": [round(w / 2, 2), round(h, 2), HEAD[r["head"]], SURROUND[r["surround"]]],
                    "l": [PAINT[r["paint"]], LEAVES[r["leaves"]], OVER[r["over"]], sum(WITH[v] for v in r.get("with") or []) + (OPEN if r.get("open") else 0)]})
    return out, lost, n_in, which


def run() -> list[dict]:
    rows = config()
    col = OUT / "collision.json"
    if not (rows or houses.FILE.exists()) or not col.exists():
        RESULT.write_text("[]")
        (OUT / "doors_stats.json").write_text(json.dumps({"listed": len(rows), "here": 0, "set": 0, "lost": []}))
        return []
    data = json.loads(col.read_text())
    rings = [np.array(b["rings"][0], float) for b in data.get("buildings", []) if len(b["rings"][0]) >= 3]
    bounds = shapely.union_all([shapely.Polygon(r[0]) for r in data.get("bounds", [])] or [shapely.Polygon()])
    out, lost, n_in, _ = place(rows, rings, bounds)
    fronts, f_lost = houses.shader_rows(rings, bounds)
    issues.clear("doors")
    if lost:
        issues.found("door_without_a_wall", f"{len(lost)} door(s) of {FILE.name} found no wall facing their way within {REACH:.0f} m of their address: "
                     + ", ".join(f"{r.get('address') or r.get('name')}" for r in lost[:8]) + (" ..." if len(lost) > 8 else ""), step="doors", n=len(lost))
    if f_lost:
        issues.found("house_without_a_wall", f"{len(f_lost)} house front(s) of {houses.FILE.name} found no wall facing their way within {houses.REACH:.0f} m of their address: "
                     + ", ".join(f_lost[:8]) + (" ..." if len(f_lost) > 8 else ""), step="doors", n=len(f_lost))
    RESULT.write_text(json.dumps(out + fronts, ensure_ascii=False, separators=(",", ":")))
    opened = [d for d in out if int(d["l"][3]) & OPEN]
    (OUT / "doors_stats.json").write_text(json.dumps({"listed": len(rows), "here": n_in, "set": len(out), "lost": [str(r["id"]) for r in lost],
                                                      "open": len(opened), "houses": sum(1 for f in fronts if f["l"][1] < 10),
                                                      "entresols": sum(1 for f in fronts if f["l"][1] >= 10), "houses_lost": f_lost}))
    return out + fronts


if __name__ == "__main__":
    for d in run():
        print(d["id"], d["name"], d["x"], d["y"], d["nx"], d["ny"], d["s"], d["l"])
