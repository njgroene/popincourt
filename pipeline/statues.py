"""Statues, busts and Wallace fountains: where they stand, from two public registers; what they look
like, by rule.

Where
  Wikidata (CC0) lists public sculptures with a position, what kind of thing each is (statue, bust,
  equestrian statue), what it shows, what it is made of, and sometimes its height. Three small SPARQL
  questions per area, cut to the area's bounding box and to the class tree under "sculpture", kept under
  data/raw/areas/<name>/wikidata and not asked again. The City of Paris register of drinking fountains (ODbL) gives every
  Wallace fountain and its model.

What
  Neither register describes a shape, and the LiDAR does not help: a statue under trees gets no return of
  its own, or is filed with the shrubs round it. So each one is a stand-in built from the solids a hand
  landmark file uses (landmarks.py): a stone pedestal and a plain figure in one of a few poses, picked
  from the register's words. bust / equestrian / seated / kneeling / standing; a robe when the register
  says it shows a woman, a coat otherwise; bronze, stone, pale marble or iron from the register's material.
  A Wallace fountain is one fixed model, 2.7 m high. No statue is a likeness: no face, nothing traced or
  copied from the work.

  By rule, not measured: every size (a standing figure of 2.1 m on a 1.5 m pedestal unless Wikidata gives
  a height), the pose where the register does not say, and the way it faces (towards the nearest street or
  path of the OpenStreetMap extract).

Left out, each with its reason in statues_stats.json: works that no longer exist, works on or inside a
building (a relief, a figure on a roof), sculptures that are not figures (no shape to go by), a second
Wikidata entry for the same work, and anything standing where a landmark model already is (landmarks.py
decides that one: a hand file knows its monument's figures better).

`config/statues.yaml` corrects one entry at a time by its Wikidata id, from what is known about the work:
    Q3220549:                 # Le Botteleur
      pose: kneeling          # bust | equestrian | seated | kneeling | standing
      robe: false
      figure_m: 2.0           # the figure's height as if it stood
      plinth_m: 1.2           # pedestal height; plinth_w, plinth_l its width and length
      axis_deg: 200           # the way it faces, anticlockwise from east
      place: [x, y]           # Lambert-93, when Wikidata's point is off
      material: bronze
      parts: [...]            # more solids, as in a landmark file; heights above the pedestal's top
      skip: reason            # leave it out
"""
from __future__ import annotations

import hashlib
import json
import re

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import Point

from . import furniture, grid, heights, infill, osm
from .common import CONFIG, INTERIM, RAW_AREA, TO_L93, TO_WGS, download, http_get

SPARQL = "https://query.wikidata.org/sparql"
ROOT_CLASS = "Q860861"            # sculpture; statue, bust and equestrian statue are under it
FOUNTAINS = "fontaines-a-boire"
OUT = INTERIM / "statues.json"
STATS = INTERIM / "statues_stats.json"
FIX = CONFIG / "statues.yaml"

FIGURE = 2.1                      # m: a standing figure, a little over life size
PLINTH = {"standing": 1.5, "seated": 1.2, "kneeling": 1.0, "bust": 1.7, "equestrian": 2.6}
SAME = 8.0                        # m: two entries this close with the same name are one work
FACE_REACH = 60.0                 # m: how far a street or path may be and still be what the statue faces

BOX = """SELECT ?item ?coord ?kind WHERE {
  SERVICE wikibase:box { ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerSouthWest "Point(%.5f %.5f)"^^geo:wktLiteral .
    bd:serviceParam wikibase:cornerNorthEast "Point(%.5f %.5f)"^^geo:wktLiteral . }
  ?item wdt:P31 ?kind .
}"""
# the hint makes the service walk up from each kind; left to itself it walks down the whole tree and times out
KINDS = 'SELECT ?kind WHERE { VALUES ?kind { %s } ?kind wdt:P279* wd:%s . hint:Prior hint:gearing "forward" . }'
DETAILS = """SELECT ?item ?itemLabel ?kindLabel ?depictsLabel ?materialLabel ?genreLabel ?stateLabel ?height ?inception ?gone ?creatorLabel WHERE {
  VALUES ?item { %s }
  ?item wdt:P31 ?kind .
  OPTIONAL { ?item wdt:P180 ?depicts }
  OPTIONAL { ?item wdt:P186 ?material }
  OPTIONAL { ?item wdt:P136 ?genre }
  OPTIONAL { ?item wdt:P5816 ?state }
  OPTIONAL { ?item p:P2048/psn:P2048/wikibase:quantityAmount ?height }
  OPTIONAL { ?item wdt:P571 ?inception }
  OPTIONAL { ?item wdt:P576 ?gone }
  OPTIONAL { ?item wdt:P170 ?creator }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "fr,en" . }
}"""


# ---------------------------------------------------------------- the registers

def _box():
    x0, y0, x1, y1 = grid.build_area().bounds
    return TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)


def _ask(name: str, query) -> list[dict]:
    """The rows of one SPARQL answer, kept on disk: asked once per area. `query` is only built when needed."""
    f = RAW_AREA / "wikidata" / f"{name}.json"
    if not f.exists():
        r = http_get(SPARQL, method="POST", data={"query": query(), "format": "json"}, tag="wikidata", timeout=120)
        if not r.ok:
            raise RuntimeError(f"{r.status_code} from Wikidata for {name}: {r.text[:300]}")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(r.text)
    return json.loads(f.read_text())["results"]["bindings"]


def listed() -> list[dict]:
    """Every sculpture Wikidata has in the area's bounding box, one entry per work.

    Three small questions rather than one: the class tree under "sculpture" is far too large for the
    public service to walk for every item in the box (it times out). So: everything with a position in the
    box and what it is an instance of; which of those kinds are sculptures; the details of what is left."""
    q = lambda v: v["value"].rsplit("/", 1)[1]
    lo, hi = _box()
    rows = _ask("box", lambda: BOX % (lo[0], lo[1], hi[0], hi[1]))
    kinds = sorted({q(r["kind"]) for r in rows if "/entity/Q" in r["kind"]["value"]})
    yes = {q(r["kind"]) for r in _ask("kinds", lambda: KINDS % (" ".join("wd:" + k for k in kinds), ROOT_CLASS))} if kinds else set()
    where = {q(r["item"]): r["coord"]["value"] for r in rows if q(r["kind"]) in yes}
    items: dict[str, dict] = {}
    for r in _ask("details", lambda: DETAILS % " ".join("wd:" + k for k in sorted(where))) if where else []:
        k = q(r["item"])
        d = items.setdefault(k, {"qid": k, "name": "", "kinds": set(), "depicts": set(), "materials": set(), "genres": set(), "states": set(), "creators": set()})
        d["name"] = r.get("itemLabel", {}).get("value", k)
        m = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", where[k])
        d["x"], d["y"] = TO_L93.transform(float(m[1]), float(m[2]))
        for key, col in (("kinds", "kindLabel"), ("depicts", "depictsLabel"), ("materials", "materialLabel"), ("genres", "genreLabel"), ("states", "stateLabel"), ("creators", "creatorLabel")):
            if col in r:
                d[key].add(r[col]["value"].lower() if key != "creators" else r[col]["value"])
        for key in ("height", "inception", "gone"):
            if key in r:
                d[key] = r[key]["value"]
    return [{k: sorted(v) if isinstance(v, set) else v for k, v in d.items()} for d in items.values()]


def wallace() -> list[dict]:
    """The Wallace fountains of the City's register inside the area: position and model."""
    lo, hi = _box()
    f = download(furniture.API.format(FOUNTAINS), RAW_AREA / "paris" / "fountains_wallace.geojson", tag="paris-opendata", timeout=300,
                 params={"where": f'type_objet="FONTNE_WALLACE" and in_bbox(geo_point_2d, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})'})
    g = gpd.read_file(f)
    if not len(g):
        return []
    g = g.to_crs(2154)
    return [{"x": float(p.x), "y": float(p.y), "model": str(m or ""), "street": str(v or "")}
            for p, m, v in zip(g.geometry, g.get("modele", [""] * len(g)), g.get("voie", [""] * len(g))) if p is not None and not p.is_empty]


# ---------------------------------------------------------------- reading an entry

def _words(d: dict) -> str:
    return " | ".join([d["name"].lower(), *d["kinds"], *d["depicts"], *d["genres"]])


FLAT = re.compile(r"plaque|relief|panneau|médaillon|tomb|sépulture|stèle|peinture|mural|graffiti|mosaïque")


def pose(d: dict) -> str | None:
    """The pose the register's words point to, or None when nothing says the work is a figure in the round."""
    w, name = _words(d), d["name"].lower()
    if any(FLAT.search(k) for k in d["kinds"]):
        return None
    if any("buste" in k or k == "bust" for k in d["kinds"]) or re.match(r"(buste|bust)\b", name):
        return "bust"
    if "équestre" in w or "equestrian" in w or "à cheval" in w or "cheval" in d["depicts"]:
        return "equestrian"
    if re.search(r"genou|agenouill|accroupi|kneel", w):
        return "kneeling"
    if re.search(r"\bassis|seated|sitting", w):
        return "seated"
    figure = any(k in ("statue", "statue en pied", "statue colossale", "groupe sculpté", "monument commémoratif") or "statue" in k for k in d["kinds"]) \
        or re.search(r"\b(homme|femme|enfant|personn|portrait|man|woman|figure humaine|allégorie)", " | ".join(d["depicts"]))
    return "standing" if figure else None


def material(d: dict) -> str:
    w = " ".join(d["materials"])
    if "bronze" in w:
        return "bronze"
    if "marbre" in w or "marble" in w:
        return "pale"
    if re.search(r"fonte|fer\b|acier|iron|steel", w):
        return "metal"
    return "stone"


def _gone(d: dict) -> bool:
    return "gone" in d or bool(re.search(r"détruit|démoli|disparu|destroyed|demolished", " ".join(d["states"])))


# ---------------------------------------------------------------- the stand-ins
# Frame of every part: a = the way the figure faces, c = to its left, heights above the ground.

def _limb(p0, p1, r, mat, sides=6):
    return {"limb": {"from": [round(float(v), 3) for v in p0], "to": [round(float(v), 3) for v in p1],
                     "r": [round(float(v), 3) for v in (r if isinstance(r, (list, tuple)) else (r, r))], "sides": sides, "material": mat}}


def _spindle(at, prof, mat, sides=8):
    return {"spindle": {"at": [round(float(v), 3) for v in at], "sides": sides, "material": mat, "profile": [[round(float(z), 3), round(float(r), 3)] for z, r in prof]}}


def _box_(rect, z, mat="stone"):
    return {"box": {"rect": [round(float(v), 3) for v in rect], "z": [round(float(v), 3) for v in z], "material": mat}}


def plinth(h: float, w: float, l: float | None = None) -> list[dict]:
    """A plain pedestal: a step, the die, a cornice. Its foot goes below the ground, for a slope."""
    l = w if l is None else l
    a, c = l / 2, w / 2
    return [_box_([-a - 0.14, -c - 0.14, a + 0.14, c + 0.14], [-0.4, 0.22]),
            _box_([-a, -c, a, c], [0.22, h - 0.14]),
            _box_([-a - 0.07, -c - 0.07, a + 0.07, c + 0.07], [h - 0.14, h])]


ARMS = {  # elbow and hand, as fractions of the figure's height; c is for the left arm and mirrored for the right
    "down": ([0.0, 0.175, 0.62], [0.04, 0.17, 0.46]),
    "bent": ([0.02, 0.17, 0.63], [0.16, 0.08, 0.66]),
    "out": ([0.10, 0.19, 0.68], [0.25, 0.20, 0.74]),
    "hip": ([-0.03, 0.22, 0.64], [0.03, 0.14, 0.56]),
    "up": ([0.07, 0.21, 0.87], [0.13, 0.25, 1.03]),       # only when a hand file asks for it
}


def _head(a, z, s, mat, at_c=0.0):
    return _spindle([a, at_c], [[z, 0.042 * s], [z + 0.03 * s, 0.062 * s], [z + 0.075 * s, 0.07 * s], [z + 0.12 * s, 0.052 * s], [z + 0.145 * s, 0.0]], mat)


def _arm(side, kind, s, z0, mat, shoulder=(0.0, 0.145, 0.795), da=0.0):
    el, hd = ARMS[kind]
    P = lambda p: [p[0] * s + da, side * p[1] * s, z0 + p[2] * s]
    return [_limb(P(shoulder), P(el), [0.042 * s, 0.035 * s], mat), _limb(P(el), P(hd), [0.035 * s, 0.028 * s], mat)]


def standing(z0: float, s: float, mat: str, robe: bool, seed: int, arms=None) -> list[dict]:
    Z = lambda prof: [[z0 + z * s, r * s] for z, r in prof]
    kinds = list(ARMS)
    left, right = arms or (kinds[seed % 4], kinds[(seed // 4) % 3])    # by rule the right arm never makes the wide gesture
    if robe:
        parts = [_spindle([0, 0], Z([[0, 0.175], [0.10, 0.165], [0.45, 0.13], [0.60, 0.10], [0.72, 0.12], [0.80, 0.132], [0.835, 0.07], [0.86, 0.042]]), mat)]
    else:
        fwd = 0.035 * s * (1 if seed % 2 else -1)                      # one foot a little forward
        parts = [_limb([fwd, 0.062 * s, z0], [0, 0.058 * s, z0 + 0.50 * s], [0.052 * s, 0.078 * s], mat),
                 _limb([-fwd, -0.062 * s, z0], [0, -0.058 * s, z0 + 0.50 * s], [0.052 * s, 0.078 * s], mat),
                 _spindle([0, 0], Z([[0.30, 0.162], [0.46, 0.138], [0.60, 0.112], [0.72, 0.128], [0.80, 0.138], [0.835, 0.07], [0.86, 0.042]]), mat)]
    return parts + [_head(0.012 * s, z0 + 0.855 * s, s, mat)] + _arm(1, left, s, z0, mat) + _arm(-1, right, s, z0, mat)


def seated(z0: float, s: float, mat: str, robe: bool, seed: int) -> list[dict]:
    Z = lambda prof: [[z0 + z * s, r * s] for z, r in prof]
    parts = [_box_([-0.22 * s, -0.19 * s, 0.10 * s, 0.19 * s], [z0, z0 + 0.27 * s], mat),
             _spindle([-0.06 * s, 0], Z([[0.27, 0.145], [0.40, 0.115], [0.52, 0.128], [0.60, 0.138], [0.635, 0.07], [0.66, 0.042]]), mat),
             _head(-0.045 * s, z0 + 0.655 * s, s, mat)]
    for side in (1, -1):
        c = side * 0.078 * s
        parts += [_limb([-0.04 * s, c, z0 + 0.33 * s], [0.25 * s, c, z0 + 0.315 * s], [0.08 * s, 0.062 * s], mat),
                  _limb([0.25 * s, c, z0 + 0.315 * s], [0.28 * s, c, z0], [0.058 * s, 0.044 * s], mat),
                  _limb([-0.06 * s, side * 0.15 * s, z0 + 0.60 * s], [0.0, side * 0.175 * s, z0 + 0.44 * s], [0.042 * s, 0.035 * s], mat),
                  _limb([0.0, side * 0.175 * s, z0 + 0.44 * s], [0.17 * s, side * 0.09 * s, z0 + 0.37 * s], [0.035 * s, 0.028 * s], mat)]
    if robe:
        parts.append(_box_([0.0, -0.15 * s, 0.27 * s, 0.15 * s], [z0, z0 + 0.3 * s], mat))
    return parts


def kneeling(z0: float, s: float, mat: str, robe: bool, seed: int) -> list[dict]:
    """One knee on the ground, bent forward over the hands."""
    P = lambda a, c, z: [a * s, c * s, z0 + z * s]
    return [_limb(P(-0.06, 0, 0.30), P(0.17, 0, 0.55), [0.125 * s, 0.135 * s], mat, 8),              # the back
            _limb(P(0.21, 0, 0.59), P(0.30, 0, 0.64), [0.062 * s, 0.07 * s], mat, 8),                # head
            _limb(P(-0.04, -0.075, 0.28), P(0.20, -0.085, 0.06), [0.08 * s, 0.06 * s], mat),         # right thigh, knee down
            _limb(P(0.20, -0.085, 0.06), P(-0.14, -0.085, 0.045), [0.055 * s, 0.042 * s], mat),
            _limb(P(-0.04, 0.075, 0.28), P(0.21, 0.095, 0.31), [0.08 * s, 0.06 * s], mat),           # left thigh, knee up
            _limb(P(0.21, 0.095, 0.31), P(0.23, 0.095, 0.0), [0.058 * s, 0.044 * s], mat),
            _limb(P(0.17, 0.145, 0.53), P(0.27, 0.15, 0.36), [0.042 * s, 0.035 * s], mat),           # arms, down to the work
            _limb(P(0.27, 0.15, 0.36), P(0.36, 0.07, 0.21), [0.035 * s, 0.028 * s], mat),
            _limb(P(0.17, -0.145, 0.53), P(0.27, -0.15, 0.36), [0.042 * s, 0.035 * s], mat),
            _limb(P(0.27, -0.15, 0.36), P(0.36, -0.07, 0.21), [0.035 * s, 0.028 * s], mat)]


def bust(z0: float, s: float, mat: str, robe: bool, seed: int) -> list[dict]:
    k = s / 1.75 * 1.2                                                                               # busts run larger than life
    Z = lambda prof: [[z0 + z * k, r * k] for z, r in prof]
    return [_spindle([0, 0], Z([[0, 0.15], [0.05, 0.19], [0.20, 0.25], [0.30, 0.26], [0.36, 0.13], [0.42, 0.075]]), mat),
            _spindle([0.015 * k, 0], Z([[0.40, 0.07], [0.45, 0.105], [0.53, 0.118], [0.61, 0.09], [0.66, 0.0]]), mat)]


def equestrian(z0: float, s: float, mat: str, robe: bool, seed: int) -> list[dict]:
    """A rider on a standing horse, one forefoot raised."""
    P = lambda a, c, z: [a * s, c * s, z0 + z * s]
    Z = lambda prof: [[z0 + z * s, r * s] for z, r in prof]
    parts = [_limb(P(-0.42, 0, 0.78), P(0.36, 0, 0.80), [0.20 * s, 0.19 * s], mat, 8),               # barrel
             _limb(P(0.38, 0, 0.86), P(0.66, 0, 1.17), [0.15 * s, 0.09 * s], mat, 8),                # neck
             _limb(P(0.66, 0, 1.20), P(0.88, 0, 1.01), [0.088 * s, 0.05 * s], mat),                  # head
             _limb(P(-0.44, 0, 0.88), P(-0.62, 0, 0.40), [0.05 * s, 0.02 * s], mat, 5),              # tail
             _limb(P(0.31, -0.10, 0.74), P(0.33, -0.10, 0.0), [0.075 * s, 0.036 * s], mat),          # forelegs
             _limb(P(0.31, 0.10, 0.74), P(0.52, 0.10, 0.46), [0.075 * s, 0.045 * s], mat),
             _limb(P(0.52, 0.10, 0.46), P(0.47, 0.10, 0.20), [0.045 * s, 0.034 * s], mat),
             _spindle([0.0, 0], Z([[0.93, 0.135], [1.05, 0.108], [1.17, 0.128], [1.25, 0.138], [1.285, 0.07], [1.31, 0.042]]), mat),
             _head(0.012 * s, z0 + 1.305 * s, s, mat)]
    for side in (1, -1):
        parts += [_limb(P(-0.38, side * 0.10, 0.76), P(-0.46, side * 0.10, 0.0), [0.09 * s, 0.036 * s], mat),   # hind legs
                  _limb(P(0.0, side * 0.10, 0.98), P(0.20, side * 0.215, 0.80), [0.078 * s, 0.06 * s], mat),    # the rider's
                  _limb(P(0.20, side * 0.215, 0.80), P(0.15, side * 0.225, 0.52), [0.055 * s, 0.04 * s], mat),
                  _limb(P(0.0, side * 0.145, 1.245), P(0.06, side * 0.17, 1.08), [0.042 * s, 0.035 * s], mat),
                  _limb(P(0.06, side * 0.17, 1.08), P(0.27, side * 0.06, 1.03), [0.035 * s, 0.028 * s], mat)]
    return parts


def lion(z0: float, s: float, mat: str, robe: bool, seed: int) -> list[dict]:
    """A lion on its feet; s is the height of its mane."""
    P = lambda a, c, z: [a * s, c * s, z0 + z * s]
    parts = [_limb(P(-0.78, 0, 0.60), P(0.36, 0, 0.64), [0.22 * s, 0.25 * s], mat, 8),               # body
             _limb(P(0.40, 0, 0.70), P(0.72, 0, 0.74), [0.30 * s, 0.24 * s], mat, 8),                # mane
             _limb(P(0.72, 0, 0.74), P(0.98, 0, 0.66), [0.19 * s, 0.11 * s], mat),                   # muzzle
             _limb(P(-0.95, 0, 0.68), P(-1.18, 0, 0.30), [0.045 * s, 0.03 * s], mat, 5),             # tail
             _limb(P(-1.18, 0, 0.30), P(-1.22, 0, 0.36), [0.06 * s, 0.05 * s], mat, 5)]
    for side in (1, -1):
        parts += [_limb(P(0.30 + 0.08 * side, side * 0.16, 0.56), P(0.36 + 0.10 * side, side * 0.16, 0.0), [0.10 * s, 0.075 * s], mat),
                  _limb(P(-0.70 - 0.06 * side, side * 0.16, 0.56), P(-0.76 - 0.08 * side, side * 0.16, 0.0), [0.11 * s, 0.075 * s], mat)]
    return parts


POSES = {"standing": standing, "seated": seated, "kneeling": kneeling, "bust": bust, "equestrian": equestrian, "lion": lion}
# how high the pose stands on its pedestal, as a fraction of the standing figure
TALL = {"standing": 1.0, "seated": 0.80, "kneeling": 0.71, "bust": 1.2 * 0.66 / 1.75, "equestrian": 1.45, "lion": 1.0}


SLIDE = {"seated": -0.03, "kneeling": -0.08, "equestrian": -0.1}


def _turn(parts: list[dict], deg: float, at) -> list[dict]:
    """The parts turned about the upright through their own origin, then moved to `at`."""
    cr, sr = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    T = lambda a, c: [round(float(at[0] + a * cr - c * sr), 3), round(float(at[1] + a * sr + c * cr), 3)]
    out = []
    for part in parts:
        (kind, q), = part.items()
        q = dict(q)
        if kind == "group":
            raise ValueError("a group cannot be turned")
        if kind == "spindle":
            q["at"], q["turn_deg"] = T(*q.get("at", [0, 0])), float(q.get("turn_deg", 0.0)) + deg
        elif kind == "box":
            a0, c0, a1, c1 = q.pop("rect")
            q["ring"] = [T(a0, c0), T(a1, c0), T(a1, c1), T(a0, c1)]
        elif kind == "limb":
            q["from"], q["to"] = [*T(*q["from"][:2]), q["from"][2]], [*T(*q["to"][:2]), q["to"][2]]
        out.append({kind: q})
    return out


def figure(q: dict) -> list[dict]:
    """The `figure` solid of a landmark file as plain solids: one of the stand-ins above, as tall as the
    file says it stands (`height`, as posed), its feet at `z`, at `at`, facing `face_deg` from the frame's a axis.

        - figure: {pose: standing, at: [0, 0], z: 6.2, height: 4.3, robe: true, arms: [down, out], material: bronze}
    `arms` (left, right; standing only): down, bent, out, hip or up."""
    p = q.get("pose", "standing")
    if p not in POSES:
        raise ValueError(f"unknown pose {p!r}; one of {sorted(POSES)}")
    s = float(q["height"]) / TALL[p]
    seed = int(q.get("seed", 7))
    mat = q.get("material", "bronze")
    parts = standing(float(q.get("z", 0.0)), s, mat, bool(q.get("robe", False)), seed, q.get("arms")) if p == "standing" \
        else POSES[p](float(q.get("z", 0.0)), s, mat, bool(q.get("robe", False)), seed)
    return _turn(parts, float(q.get("face_deg", 0.0)), q.get("at", [0, 0]))


def wallace_parts(model: str) -> list[dict]:
    """The Wallace fountain: a stepped base, a pedestal, four small figures holding up a scaled dome.
    The small model has plain colonnettes in their place."""
    slim = "colonnette" in model.lower()
    m = "metal"
    return [_spindle([0, 0], [[-0.3, 0.52], [0.13, 0.52], [0.13, 0.43], [0.30, 0.41], [0.36, 0.33]], m),
            _spindle([0, 0], [[0.36, 0.30], [0.50, 0.33], [1.04, 0.30], [1.14, 0.37], [1.22, 0.37], [1.22, 0.2]], m),
            {"group": {"about_deg": [45, 135, 225, 315], "parts": [
                _limb([0.21, 0, 1.22], [0.21, 0, 1.80], [0.05, 0.05] if slim else [0.085, 0.06], m, 5),
                _limb([0.21, 0, 1.80], [0.21, 0, 1.93], [0.05, 0.05] if slim else [0.055, 0.075], m, 5)]}},
            _spindle([0, 0], [[1.22, 0.05], [1.93, 0.05]], m, 5),
            _spindle([0, 0], [[1.93, 0.22], [1.96, 0.41], [2.03, 0.41], [2.20, 0.31], [2.37, 0.16], [2.45, 0.08]], m, 12),
            _spindle([0, 0], [[2.45, 0.07], [2.55, 0.115], [2.62, 0.05], [2.71, 0.0]], m, 6)]


# ---------------------------------------------------------------- the step

def _facing(x: float, y: float, lines, tree) -> float:
    """Degrees anticlockwise from east towards the nearest street or path; south when there is none near."""
    i = tree.nearest(Point(x, y)) if len(lines) else None
    if i is None:
        return -90.0
    q = shapely.shortest_line(Point(x, y), lines[int(i)]).coords[1]
    q = Point(q)
    d = np.hypot(q.x - x, q.y - y)
    return float(np.degrees(np.arctan2(q.y - y, q.x - x))) if 1.0 < d < FACE_REACH else -90.0


def _shift(parts: list[dict], dz: float) -> list[dict]:
    """Solids of a correction, given above the pedestal's top, lifted onto it."""
    out = []
    for part in parts:
        (kind, q), = part.items()
        q = dict(q)
        if kind == "group":
            q["parts"] = _shift(q["parts"], dz)
        elif kind == "spindle":
            q["profile"] = [[z + dz, r] for z, r in q["profile"]]
        elif kind == "box":
            q["z"] = [q["z"][0] + dz, q["z"][1] + dz]
            if "top" in q:
                q["top"] = q["top"] + dz
        elif kind == "limb":
            q["from"], q["to"] = [*q["from"][:2], q["from"][2] + dz], [*q["to"][:2], q["to"][2] + dz]
        out.append({kind: q})
    return out


def _build() -> tuple[list[dict], dict]:
    import yaml
    fix = (yaml.safe_load(FIX.read_text()) or {}) if FIX.exists() else {}
    zone = grid.build_area()
    built = shapely.union_all(list(heights.load().geometry.values) + list(infill.load().geometry.values))
    ways = osm.ways(lambda t: "highway" in t)
    lines = list(ways.geometry.values)
    tree = shapely.STRtree(lines)
    out, skipped, by_rule = [], [], []

    entries = []
    for d in listed():
        f = fix.get(d["qid"], {})
        if f.get("place"):
            d["x"], d["y"] = (float(v) for v in f["place"])
        if zone.contains(Point(d["x"], d["y"])):
            entries.append((d, f))
    # the better-described entry of a pair first, so the other one is the double
    entries.sort(key=lambda e: (-len(e[0]["materials"]) - len(e[0]["depicts"]) - 2 * ("statue" in e[0]["kinds"]), e[0]["qid"]))
    kept: list[dict] = []
    for d, f in entries:
        why = None
        p = f.get("pose") or pose(d)
        if f.get("skip"):
            why = str(f["skip"])
        elif _gone(d):
            why = "no longer exists"
        elif built.intersects(Point(d["x"], d["y"]).buffer(0.5)):
            why = "on or in a building"
        elif p is None:
            why = "not a figure in the round: the registers give no shape"
        elif any(np.hypot(k["x"] - d["x"], k["y"] - d["y"]) < SAME and k["name"].lower() == d["name"].lower() for k in kept):
            why = "a second entry for the same work"
        if why:
            skipped.append({"qid": d["qid"], "name": d["name"], "why": why})
            continue
        kept.append(d)
        mat = f.get("material") or material(d)
        robe = f["robe"] if "robe" in f else any(re.search(r"\b(femme|woman|fille)", w) for w in d["depicts"])
        seed = int(hashlib.md5(d["qid"].encode()).hexdigest()[:6], 16)
        rules = []
        s = float(f.get("figure_m", FIGURE))
        ph = float(f.get("plinth_m", PLINTH[p]))
        if "height" in d and "figure_m" not in f and "plinth_m" not in f:
            # Wikidata's height: the figure alone when it could be one, else figure and pedestal together
            h = float(d["height"])
            if 0.5 <= h <= 3.2 * TALL[p]:
                s = h / TALL[p]
            elif h <= 30:
                s = float(np.clip(0.55 * h / TALL[p], 1.6, 4.0))
                ph = max(h - s * TALL[p], 0.3)
            rules.append("pedestal height" if h <= 3.2 * TALL[p] else "split of the height between figure and pedestal")
        else:
            rules += [k for k, given in (("figure size", "figure_m" in f), ("pedestal height", "plinth_m" in f)) if not given]
        if "pose" not in f and p == "standing":
            rules.append("pose (nothing in the register says otherwise)")
        if "axis_deg" not in f:
            rules.append("the way it faces")
        w = float(f.get("plinth_w", {"bust": 0.55, "equestrian": 0.62 * s, "seated": 0.5 * s, "kneeling": 0.42 * s}.get(p, 0.4 * s)))
        l = float(f.get("plinth_l", {"equestrian": 1.25 * s, "seated": 0.62 * s, "kneeling": 0.62 * s}.get(p, w)))
        fig = POSES[p](ph, s, mat, robe, seed)
        if p in SLIDE:                                      # drawn about the hips: centred on the pedestal instead
            fig = _turn(fig, 0.0, [SLIDE[p] * s, 0.0])
        parts = plinth(ph, w, l) + fig + _shift(f.get("parts", []), ph)
        out.append({"id": "statue:" + d["qid"], "name": d["name"], "nature": "Statue", "place": [round(d["x"], 2), round(d["y"], 2)],
                    "axis_deg": round(float(f.get("axis_deg", _facing(d["x"], d["y"], lines, tree))), 1), "ground_ring": 1.5, "clear": 0,
                    "pose": p, "material": mat, "top_m": round(ph + s * TALL[p], 2), "by_rule": rules, "creators": d["creators"],
                    "source": "https://www.wikidata.org/wiki/" + d["qid"], "parts": parts})
        by_rule.append({"qid": d["qid"], "name": d["name"], "pose": p, "material": mat, "figure_m": round(s, 2), "pedestal_m": round(ph, 2), "by_rule": rules,
                        "corrected": sorted(f)})

    n = 0
    for k, v in enumerate(sorted(wallace(), key=lambda v: (v["x"], v["y"]))):
        p = Point(v["x"], v["y"])
        if not zone.contains(p):
            continue
        if "murale" in v["model"].lower() or built.intersects(p.buffer(0.3)):
            skipped.append({"name": f"Fontaine Wallace, {v['street']}", "why": "on a wall" if "murale" in v["model"].lower() else "on or in a building"})
            continue
        n += 1
        out.append({"id": f"wallace:{k}", "name": "Fontaine Wallace", "nature": "Fontaine", "place": [round(v["x"], 2), round(v["y"], 2)], "axis_deg": 0.0,
                    "ground_ring": 1.5, "clear": 0, "pose": "wallace", "material": "metal", "top_m": 2.71, "by_rule": ["everything but the position and the model"],
                    "source": "https://opendata.paris.fr/explore/dataset/" + FOUNTAINS + "/", "parts": wallace_parts(v["model"])})
    stats = {"listed_in_the_box": len(listed()), "in_the_area": len(entries), "statues": by_rule, "wallace_fountains": n, "skipped": skipped,
             "corrections_file": FIX.name if FIX.exists() else None}
    return out, stats


def load() -> list[dict]:
    """Every statue and Wallace fountain of the area as a placed set of solids (see landmarks.py)."""
    if OUT.exists():
        return json.loads(OUT.read_text())
    out, stats = _build()
    OUT.write_text(json.dumps(out, ensure_ascii=False))
    STATS.write_text(json.dumps(stats, indent=1, ensure_ascii=False))
    return out


if __name__ == "__main__":
    for v in load():
        print(f"{v['pose']:10s} {v['name'][:46]:46s} {v['material']:6s} top {v['top_m']:4.1f} m  faces {v['axis_deg']:6.1f}")
    print(json.dumps(json.loads(STATS.read_text())["skipped"], ensure_ascii=False, indent=1))
