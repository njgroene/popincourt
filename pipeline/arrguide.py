"""Publish the guide per arrondissement and the guides' front page. Reads the repository and the built data, writes only docs.

The landmark guide (catalogue.py) and the guide to the shops (shopguide.py) list places across the whole map; this one
takes the map arrondissement by arrondissement. For each part of the map (config/areas/paris.yaml, `parts`) it writes
docs/guide/<N>/index.html: an introduction and the quarters (config/arrguide.yaml, the `quarters` step), the notable
sites with their pictures, a suggested walk, a map drawn from the minimap's street lines, a searchable index of
everything in that arrondissement that was written by hand rather than drawn by rule, the street art OpenStreetMap
maps there, a few local figures and market days. docs/guide/index.html is the front
page of all the guides. A part with no entry in config/arrguide.yaml still gets a page; nothing in this file needs
changing when an arrondissement is added to the map.

    uv run python -m pipeline.arrguide                       # the pictures still missing, then the pages
    uv run python -m pipeline.arrguide --page-only           # the pages only, no picture taken
    uv run python -m pipeline.arrguide --retake [KEY ...]    # take pictures again (all, or those named)
    uv run python -m pipeline.arrguide --dist dist-guide --port 4363

Pictures of the landmark guide and the shop guide are used where they are (docs/landmarks/img, docs/shops/img),
by relative path; only the shots of config/arrguide.yaml are taken here, into docs/guide/img.

Where each thing comes from (every figure on the pages is read from one of these, none is typed in):
  the arrondissement's outline        data/areas/<part>/interim/district.gpkg
  landmark hand models                docs/landmarks/catalogue.json (model "hand"; its arrondissement)
  shop fronts                         data/areas/<part>/out/shopfronts_stats.json, config/shopfronts.yaml, docs/shops/shops.json
  street doors, open gates, houses    data/areas/<part>/out/doors.json, config/doors.yaml, config/houses.yaml
  quays drawn flat                    config/quays.yaml
  quay stairways                      config/stairs.yaml (drafts counted apart: data/areas/<part>/interim/stairs_stats.json)
  garden gates set by hand            config/parks.yaml, data/areas/<part>/interim/parks.json
  booksellers' quays                  config/bookstalls.yaml, data/areas/paris/out/minimap.json
  statues posed by hand, skate ground config/statues.yaml (data/areas/<part>/interim/statues.json), config/skate.yaml
  quarters, métro, street lines       data/areas/paris/out/quarters.json, metro.json, minimap.json
  street art                          data/areas/<part>/interim/artworks.json
  buildings, periods                  data/areas/<part>/interim/heights_stats.json, eras_stats.json
  trees, shops                        data/areas/<part>/interim/trees.gpkg, shops.gpkg (counted inside the outline)
  terraces, gardens, statues          data/areas/<part>/interim/streetlife_stats.json, parks_stats.json, statues_stats.json
  markets                             data/areas/<part>/out/markets_stats.json
  faults still open                   data/areas/<part>/interim/issues.json (state "open")
"""
import argparse
from collections import Counter, defaultdict
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unicodedata

import geopandas as gpd
import numpy as np
from PIL import Image
import shapely as sh
import yaml

from .area import CONFIG, ROOT
from .catalogue import KINDS as LANDMARK_KINDS, ORIGIN, page

DOC = ROOT / "docs/guide"
NOTES = CONFIG / "arrguide.yaml"
DATA = ROOT / "data/areas"
MAP = DATA / "paris/out"
DEMO = "https://njgroene.github.io/popincourt/"
REPO = "https://github.com/njgroene/popincourt/blob/main/"
KINDS = {**LANDMARK_KINDS,
         "shopfront": "Shops and restaurants", "door": "Street doors and open gates", "house": "Timber-framed houses and entresols",
         "quay": "Riverside walks", "stair": "Quay stairways", "gate": "Garden gates",
         "bookstall": "Booksellers’ quays", "figure": "Garden and street sculptures", "skate": "Skate spots"}
ART = {"mosaic": "Mosaics", "mural": "Murals", "graffiti": "Graffiti", "sculpture": "Sculptures", "statue": "Statues",
       "relief": "Reliefs", "installation": "Installations", "other": "Other works"}
# Left out of the street art at the owner's word: Invader's mosaics (a project of their own) and the painted decoration
# inside the Hôtel de Soubise, which OpenStreetMap tags as murals. Harmless once the artworks step leaves them out.
NOT_STREET_ART = {"charles natoire", "françois boucher", "francois boucher", "jean restout", "carle van loo",
                  "charles trémolières", "charles tremolieres", "ferdinand elle"}
INVADER_CODE = re.compile(r"^[A-Z]{2,5}_\d+")
PERIODS = {"faubourg": "before 1850", "haussmann": "1851–1894", "fin_de_siecle": "1895–1914",
           "nineteen_hundred": "1915–1939", "interwar": "1940–1954", "modern": "1955–1974", "late": "1975–1999",
           "contemporary": "since 2000"}
EATING = {"cafe", "bar", "restaurant", "fast_food", "japanese"}


def read(path):
    return json.loads(Path(path).read_text())


def ordinal(n):
    return f"{n}{'st' if n == 1 else 'nd' if n == 2 else 'rd' if n == 3 else 'th'}"


def web_slug(s):
    """As the viewer names a quarter or a station in its address (web/src/main.ts, metro.ts)."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub("[^a-z0-9]+", "-", s).strip("-")


def v(xy):
    """Lambert-93 to the viewer's metres."""
    return [round(float(xy[0]) - ORIGIN[0], 1), round(float(xy[1]) - ORIGIN[1], 1)]


def yaw_to(frm, to):
    """The viewer's yaw (0 north, positive west) looking from one point at another."""
    dx, dy = to[0] - frm[0], to[1] - frm[1]
    return round(math.degrees(math.atan2(-dx, dy)))


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if s]


def plain(text, keep=3):
    """A guide's text without its sentences about how the model was made."""
    words = ("model", "LiDAR", "viewer", "mapped grounds", "survey", "IGN names")
    prose = " ".join([s for s in sentences(text) if not any(w in s for w in words)][:keep])
    return re.sub(r" \(died \d{4}\)", "", prose)


def line_of(path, pattern):
    """The line number in a hand file where a pattern first matches, for a link to it on GitHub."""
    for i, line in enumerate(Path(path).read_text().splitlines(), 1):
        if re.search(pattern, line):
            return i
    return None


def file_link(rel, pattern=None):
    n = line_of(ROOT / rel, pattern) if pattern else None
    return {"path": rel, "url": REPO + rel + (f"#L{n}" if n else "")}


def door_note(door):
    """Describe the doorway from its features. The survey comments are for editors."""
    head = {"round": "a round arch", "segment": "a shallow arch", "lintel": "a straight lintel"}[door["head"]]
    if door.get("open"):
        return f"Walk through the passage under {head}."
    if door.get("leaves") == "grille":
        return f"An iron grille closes the passage under {head}."
    paint = door["paint"]
    colour = {"bleached": "pale wood", "forest": "forest green", "honey": "honey-coloured",
              "slate": "slate grey", "navy": "navy blue"}.get(paint, paint)
    detail = {"fan": "A fanlight fills the space above.", "lattice": "A lattice covers the glass above."}.get(door.get("over"))
    if not detail:
        detail = {"nails": "Rows of studs pick out the panels.", "fans": "Look for the iron grilles near the foot of the doors."}.get(door.get("leaves"))
    features = {"guards": "Stone guards flank the entrance.", "knocker": "Look for the ring knocker.",
                "cartouche": "Look up for the cartouche.", "wicket": "One leaf has a smaller door set into it."}
    detail = detail or next((features[k] for k in door.get("with", []) if k in features), "")
    return f"{colour[0].upper() + colour[1:]} doors under {head}." + (" " + detail if detail else "")


def key_comment(path, key):
    """The comment on a mapping key's own line (parks.yaml, statues.yaml)."""
    for line in Path(path).read_text().splitlines():
        if line.startswith(f"{key}:"):
            return line.split("#", 1)[1].strip() if "#" in line else ""
    return ""


class Part:
    def __init__(self, name):
        self.name = name
        self.root = DATA / name
        self.number, = yaml.safe_load((CONFIG / f"areas/{name}.yaml").read_text())["arrondissements"]
        self.district = gpd.read_file(self.root / "interim/district.gpkg").geometry.union_all()
        self.view = sh.affinity.translate(self.district, -ORIGIN[0], -ORIGIN[1])
        sh.prepare(self.view)

    def stat(self, rel, default=None):
        p = self.root / rel
        return read(p) if p.exists() else default


class City:
    def __init__(self):
        cfg = yaml.safe_load((CONFIG / "areas/paris.yaml").read_text())
        self.parts = [Part(p) for p in cfg["parts"]]
        self.by_number = {p.number: p for p in self.parts}
        self._houses = None

    def owner(self, xy, reach=150):
        """The arrondissement a viewer point lies in, or the nearest within `reach` metres; None beyond."""
        pt = sh.Point(xy)
        for p in self.parts:
            if p.view.contains(pt):
                return p.number
        d, n = min((p.view.distance(pt), p.number) for p in self.parts)
        return n if d <= reach else None

    def houses(self):
        if self._houses is None:
            c = read(MAP / "collision.json")
            self._houses = sh.STRtree([sh.Polygon(b["rings"][0], b["rings"][1:]) for b in c["buildings"]])
        return self._houses

    def out_front(self, at, normal, reach=(7, 6, 5, 4, 3)):
        """A point on the pavement in front of a wall, clear of the houses opposite, and the yaw looking back at it."""
        n = np.array(normal, float) / (np.hypot(*normal) or 1)
        houses = self.houses()
        for d in reach:
            p = np.array(at) + d * n
            if not len(houses.query(sh.Point(p), predicate="intersects")):
                break
        return [round(float(p[0]), 1), round(float(p[1]), 1), yaw_to(p, at)]


def entry(kind, ident, name, at, walk, arr, **more):
    e = dict(id=ident, kind=kind, name=name, at=[round(at[0], 1), round(at[1], 1)], walk=walk, arr=arr,
             where="", note="", file=None, picture=None, guide=None)
    e.update({k: val for k, val in more.items() if val is not None})
    return e


# ---- the index: everything written by hand -------------------------------------------------------------------

def landmarks(city, catalogue):
    out = []
    for e in catalogue:
        if e["model"] != "hand":
            continue
        walk = [*e["walk"], yaw_to(e["walk"], e["viewer"])]
        file = e.get("file") or ""
        name, note = e["name"], plain(e["description"], 2)
        if name.startswith("Bridge (OpenStreetMap way"):
            name, note = "Riverside footbridge", ""
        out.append(entry(e["kind"], "l-" + e["slug"], name, e["viewer"], walk, e["arrondissement"],
                         where=e.get("street") or "", note=note,
                         file=file_link(file) if file else None,
                         picture=f"../../landmarks/{e['picture']}" if e.get("picture") else None,
                         guide={"label": "Landmark guide", "url": f"../../landmarks/index.html#{e['slug']}"},
                         also=e.get("other_names") or []))
    return out


def shopfronts(city, shops):
    fronts = {str(f["id"]): f for f in yaml.safe_load((CONFIG / "shopfronts.yaml").read_text())["fronts"]}
    guide = {s["slug"]: s for s in shops}
    seen, out = set(), []
    for part in city.parts:
        stats = part.stat("out/shopfronts_stats.json", {})
        for key in stats.get("drawn", []):
            if key in seen or key not in stats.get("at", {}):
                continue
            x0, y0, x1, y1, nx, ny = stats["at"][key]
            mid = [(x0 + x1) / 2, (y0 + y1) / 2]
            if not part.view.contains(sh.Point(mid)) and any(p.view.contains(sh.Point(mid)) for p in city.parts):
                continue                           # drawn in the margin of a neighbour: its owner lists it
            seen.add(key)
            f = fronts.get(key, {})
            g = guide.get(key) or guide.get(str(f.get("with") or ""))
            walk = list(g["walk"]) if g else city.out_front(mid, (nx, ny), (9, 8, 7, 6, 5, 4))
            note = plain(g.get("about"), 1) if g else ""
            # Keep the first clause, omitting inventory references and cross-references to other shops.
            note = re.split(r"[;:] |, PA[0-9]+|, named in the list of", note)[0]
            note = note.replace("fitted out", "decorated").replace("by the decorator ", "by ")
            if note and not note.endswith((".", "!", "?")):
                note += "."
            if f.get("with") and g:
                note = f"{g['name']} continues round the corner here."
            out.append(entry("shopfront", "s-" + key, f.get("name") or (g or {}).get("name") or key, mid, walk,
                             part.number, where=re.sub(r"\s*\(\d+e\)(:.*)?$", "", f.get("address") or ""), note=note,
                             file=file_link("config/shopfronts.yaml", rf"- id: \"?{re.escape(key)}\"?\s*$"),
                             picture=f"../../shops/{g['picture']}" if g else None,
                             guide={"label": "Shop guide", "url": f"../../shops/index.html#{g['slug']}"} if g else None))
    return out


def doors(city):
    doors_yaml = {str(d["id"]): d for d in yaml.safe_load((CONFIG / "doors.yaml").read_text())["doors"]}
    houses_yaml = yaml.safe_load((CONFIG / "houses.yaml").read_text())
    houses = {str(h["id"]): (h, k) for k in ("timber", "entresol") for h in houses_yaml.get(k) or []}
    seen, out = set(), []
    for part in city.parts:
        for d in part.stat("out/doors.json", []):
            key = str(d["id"])
            at = [d["x"], d["y"]]
            if key in seen or (not part.view.contains(sh.Point(at)) and any(p.view.contains(sh.Point(at)) for p in city.parts)):
                continue
            seen.add(key)
            walk = city.out_front(at, (d["nx"], d["ny"]))
            if key in doors_yaml:
                y = doors_yaml[key]
                words = door_note(y)
                out.append(entry("door", "d-" + key, y.get("name") or key, at, walk, part.number,
                                 where=re.sub(r"\s*\(\d+e\)\s*$", "", y.get("address") or ""), note=words,
                                 file=file_link("config/doors.yaml", rf'- id: "?{re.escape(key)}"?\s*$'),
                                 tag="open gate" if y.get("open") else None))
            elif key in houses:
                y, sort = houses[key]
                words = ("Look above the ground floor for the timber frame." if sort == "timber"
                         else "Look for the low windows of the entresol above the shopfront.")
                out.append(entry("house", "h-" + key, y.get("name") or key, at, walk, part.number,
                                 where=re.sub(r"\s*\(\d+e\)\s*$", "", y.get("address") or ""), note=words,
                                 file=file_link("config/houses.yaml", rf'- id: "?{re.escape(key)}"?\s*$'),
                                 tag="timber-framed" if sort == "timber" else "entresol"))
    return out


def quays(city, notes):
    out = []
    for name, q in (yaml.safe_load((CONFIG / "quays.yaml").read_text()) or {}).items():
        if not isinstance(q, dict) or not q.get("region"):
            continue
        region = sh.Polygon([v(p) for p in q["region"]])
        at = list(region.centroid.coords[0])
        arr = city.owner(at)
        if arr is None:
            continue
        pieces = q.get("pieces") or {}
        walks = q.get("walks") or {}
        if walks:
            route = [v(p) for p in next(iter(walks.values()))]
            i = len(route) // 2
            j = min(i + 1, len(route) - 1)
            walk = [*route[i], yaw_to(route[i], route[j]) if j != i else 0]
        else:
            rings = [sh.Polygon([v(p) for p in pc["ring"]]) for pc in pieces.values() if isinstance(pc, dict) and pc.get("ring")]
            p = max(rings, key=lambda r: r.area).representative_point() if rings else region.representative_point()
            walk = [round(p.x, 1), round(p.y, 1), 0]
        quay = notes.get(arr, {}).get("quays", {}).get(name, {})
        at = quay.get("at", at)  # Keep a guide pin in place as the bank outline changes.
        note = quay.get("text", "" if pieces else "Stay at street level here. There is no lower quay.")
        out.append(entry("quay", "q-" + web_slug(name), name, at, walk, arr, where=q.get("water") or "",
                         note=note, file=file_link("config/quays.yaml", rf"^{re.escape(name)}:")))
    return out


def stairs(city, notes):
    out = []
    for key, s in (yaml.safe_load((CONFIG / "stairs.yaml").read_text()) or {}).items():
        if not str(key).startswith("way ") or not isinstance(s, dict) or not s.get("line") or s.get("draft") or s.get("leave"):
            continue
        line = np.array([v(p) for p in s["line"]])
        arr = city.owner(line[0])
        if arr is None:
            continue
        d = line[1] - line[0]
        d = d / (np.hypot(*d) or 1)
        start = line[0] - 2.5 * d
        number = int(key.split()[1])
        name = notes.get(arr, {}).get("stairs", {}).get(number, "Steps to the lower quay")
        out.append(entry("stair", "t-" + key.split()[1], name.strip(), line[0].tolist(),
                         [round(float(start[0]), 1), round(float(start[1]), 1), yaw_to(start, line[0])], arr,
                         file=file_link("config/stairs.yaml", rf"^{re.escape(key)}:")))
    return out


def gates(city):
    out = []
    gardens = {}
    for part in city.parts:
        for g in part.stat("interim/parks.json", []):
            if g.get("osm"):
                gardens.setdefault(g["osm"], g)
    for key, p in (yaml.safe_load((CONFIG / "parks.yaml").read_text()) or {}).items():
        if not isinstance(p, dict) or not p.get("gates"):
            continue
        g = gardens.get(key)
        pts = [v(q) for q in p["gates"]]
        centre = v(sh.Polygon(g["ring"]).centroid.coords[0]) if g else pts[0]
        arr = city.owner(pts[0])
        if arr is None:
            continue
        d = np.array(pts[0]) - centre
        d = d / (np.hypot(*d) or 1)
        start = np.array(pts[0]) + 4 * d
        note = "Garden entrance" if len(pts) == 1 else f"{len(pts)} garden entrances"
        words = key_comment(CONFIG / "parks.yaml", key)
        out.append(entry("gate", "g-" + key.split()[-1], (g or {}).get("name") or words.split(":")[0] or key, pts[0],
                         [round(float(start[0]), 1), round(float(start[1]), 1), yaw_to(start, centre)], arr,
                         note=note,
                         file=file_link("config/parks.yaml", rf"^{re.escape(key)}:")))
    return out


def bookstalls(city):
    names = (yaml.safe_load((CONFIG / "bookstalls.yaml").read_text()) or {}).get("quays") or []
    streets = defaultdict(list)
    for s in read(MAP / "minimap.json")["streets"]:
        if s.get("name") in names and len(s.get("pts") or []) > 1:
            streets[s["name"]].append(sh.LineString(s["pts"]))
    out = []
    for name in names:
        if not streets.get(name):
            continue
        line = max(streets[name], key=lambda l: l.length)
        mid = line.interpolate(.5, normalized=True)
        ahead = line.interpolate(min(1, .5 + 10 / max(line.length, 1)), normalized=True)
        arr = city.owner([mid.x, mid.y], 30)
        if arr is None:
            continue
        out.append(entry("bookstall", "b-" + web_slug(name), name, [mid.x, mid.y],
                         [round(mid.x, 1), round(mid.y, 1), yaw_to([mid.x, mid.y], [ahead.x, ahead.y])], arr,
                         note="Look for the green boxes of the bouquinistes along the parapet.",
                         file=file_link("config/bookstalls.yaml", re.escape(name))))
    return out


def figures(city):
    """Statues the statues step draws with a pose or parts written by hand, and the skate ground laid out by hand."""
    out = []
    placed = {}
    for part in city.parts:
        for s in part.stat("interim/statues.json", []):
            if s.get("id") and s.get("place"):
                placed.setdefault(s["id"], s)
    for q, fix in (yaml.safe_load((CONFIG / "statues.yaml").read_text()) or {}).items():
        if not isinstance(fix, dict) or set(fix) <= {"place"}:
            continue                     # only placed: the sculpted hand model is its entry (config/landmarks)
        s = placed.get(f"statue:{q}")
        if not s:
            continue
        at = v(s["place"])
        arr = city.owner(at)
        if arr is None:
            continue
        start = [at[0], at[1] - 6]
        words = key_comment(CONFIG / "statues.yaml", q)
        out.append(entry("figure", "f-" + q, s.get("name") or q, at, [*start, 0], arr,
                         where=words.partition(", ")[2].split(" (")[0],
                         file=file_link("config/statues.yaml", rf"^{re.escape(q)}:")))
    for key, g in (yaml.safe_load((CONFIG / "skate.yaml").read_text()) or {}).items():
        if not isinstance(g, dict) or not g.get("away_from"):
            continue
        at = v(g["away_from"])
        spot = [round(at[0] + 14, 1), round(at[1] - 14, 1)]          # the ground is the half of the square south-east of it
        arr = city.owner(spot)
        if arr is None:
            continue
        out.append(entry("skate", "k-" + key.split()[-1], "Skate ground, place de la République" if abs(at[0]) < 60 and abs(at[1]) < 60 else f"Skate ground, OpenStreetMap {key}",
                         spot, [*spot, yaw_to(spot, at)], arr,
                         note="Look for the low stone ledges and steps on the south-east side of the square.",
                         file=file_link("config/skate.yaml", rf"^{re.escape(key)}:")))
    return out


# ---- the rest of a page ----------------------------------------------------------------------------------------

def artworks(city):
    works, seen = defaultdict(list), set()
    for part in city.parts:
        for w in (part.stat("interim/artworks.json", {}) or {}).get("works", []):
            artist = (w.get("artist") or "").strip()
            name = (w.get("name") or "").strip()
            if "invader" in artist.lower() or "invader" in name.lower() or (w.get("kind") == "mosaic" and INVADER_CODE.match(name)):
                continue
            if name == "Paris, France, vendredi 13 novembre 2015":  # outside the guide’s remit
                continue
            if artist.lower() in NOT_STREET_ART:
                continue
            if w["osm"] in seen:
                continue
            at = w.get("at_m") or v(w["l93"])
            arr = city.owner(at, 0)
            if arr is None:
                continue
            seen.add(w["osm"])
            wall = w.get("wall")
            if wall and wall.get("faces_deg") is not None:
                f = math.radians(wall["faces_deg"])
                base = wall.get("at_m") or at
                walk = city.out_front(base, (math.sin(f), math.cos(f)), (5, 4, 3))
            else:
                walk = [round(at[0], 1), round(at[1] - 5, 1), 0]
            works[arr].append(dict(id="a-" + w["osm"].replace("/", "-"), kind=w.get("kind") or "other", name=name,
                                   artist=artist, year=w.get("year"), at=[round(at[0], 1), round(at[1], 1)], walk=walk,
                                   osm="https://www.openstreetmap.org/" + w["osm"]))
    return works


def quarters(city):
    out = defaultdict(list)
    for q in read(MAP / "quarters.json"):
        c = sh.Polygon(q["ring"]).representative_point()
        arr = city.owner([c.x, c.y], 0)
        if arr is not None:
            out[arr].append(dict(name=q["name"], url=f"{DEMO}?quarter={web_slug(q['name'])}"))
    return out


def stations(city):
    out = defaultdict(list)
    net = read(MAP / "metro.json")
    for s in net["stations"]:
        arr = city.owner([s["x"], s["y"]], 0)
        if arr is not None:
            out[arr].append(dict(name=s["name"], lines=s.get("lines") or [], url=f"{DEMO}?station={web_slug(s['name'])}"))
    return out


def counts(part, n_quarters, n_stations, markets):
    """A few figures, each from the file it names."""
    inside = part.district
    out = []

    def add(value, label, source):
        if value is not None:
            out.append(dict(value=value, label=label, source=source))

    add(f"{inside.area / 1e6:.2f} km²", "area", "interim/district.gpkg")
    add(str(n_quarters), "quarters", "out/quarters.json")
    trees = part.root / "interim/trees.gpkg"
    if trees.exists():
        t = gpd.read_file(trees, columns=[], bbox=inside.bounds)
        add(f"{int(t.within(inside).sum()):,}", "trees", "interim/trees.gpkg")
    streets = {s["name"] for s in read(MAP / "minimap.json")["streets"]
               if s.get("name") and len(s.get("pts") or []) > 1 and part.view.intersects(sh.LineString(s["pts"]))}
    add(f"{len(streets):,}", "named streets", "out/minimap.json of the map")
    shops = part.root / "interim/shops.gpkg"
    if shops.exists():
        s = gpd.read_file(shops, columns=["kind"], bbox=inside.bounds)
        s = s[s.within(inside)]
        add(f"{int(s.kind.isin(EATING).sum()):,}", "cafés, bars and restaurants", "interim/shops.gpkg")
        add(f"{int((~s.kind.isin(EATING | {'vacant'})).sum()):,}", "shops and services", "interim/shops.gpkg")
    life = part.stat("interim/streetlife_stats.json", {})
    if life.get("test_area"):
        add(f"{life['test_area'].get('terrace', 0):,}", "café terraces on the pavement", "interim/streetlife_stats.json")
    parks = part.stat("interim/parks_stats.json", {})
    if parks.get("parks") is not None:
        add(str(parks["parks"]), "gardens behind railings", "interim/parks_stats.json")
    add(str(n_stations), "métro stations", "out/metro.json of the map")
    if markets:
        add(str(len(markets)), "open-air markets", "out/markets.json")
    return out


def market_days(part):
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    names = {"Marché Elisabeth Ii- Fleurs": "Marché aux fleurs Reine-Elizabeth II",
             "Marché Barbes": "Marché Barbès", "Marché Menilmontant": "Marché Ménilmontant",
             "Marché Père Chaillet - Bio": "Marché biologique Père Chaillet"}
    out = []
    for m in part.stat("out/markets.json", {}).get("markets", []):
        opened = [day for day, hours in zip(days, m["hours"]) if hours]
        if opened:
            label = "Daily" if len(opened) == 7 else ", ".join(opened)
            out.append(dict(name=names.get(m["name"], m["name"]), days=label))
    return out


def periods(part):
    eras = part.stat("interim/eras_stats.json", {}).get("by_period") or {}
    return [dict(key=k, label=PERIODS.get(k, k), n=int(v_.get("dated", 0) + v_.get("assumed", 0)))
            for k, v_ in eras.items()]


def missing(part, catalogue):
    """What a contributor could take up here: sites still on a fitted model, drafts, gates by rule, open faults."""
    out = []
    fitted = [e for e in catalogue if e["arrondissement"] == part.number and e["model"] == "fitted"]
    if fitted:
        out.append(dict(head=f"{len(fitted)} landmark{'s' if len(fitted) != 1 else ''} still drawn from the survey by rule, with no hand file",
                        items=[dict(name=e["name"], url=f"../../landmarks/index.html#{e['slug']}") for e in fitted]))
    standins = [e for e in catalogue if e["arrondissement"] == part.number and e["model"] == "stand-in"]
    if standins:
        out.append(dict(head=f"{len(standins)} statue{'s' if len(standins) != 1 else ''} and fountain{'s' if len(standins) != 1 else ''} shown as plain stand-ins",
                        items=[dict(name=e["name"]) for e in standins]))
    st = part.stat("interim/stairs_stats.json", {})
    if st.get("drafts"):
        out.append(dict(head=f"{len(st['drafts'])} quay stairways still drafts, measured and not yet looked at",
                        items=[dict(name=f"way {w}", url=file_link("config/stairs.yaml", rf"^way {w}:")["url"]) for w in st["drafts"]]))
    br = part.stat("interim/bridges_stats.json", {})
    left = [b for b in br.get("bridges", []) if b.get("left")]
    if left:
        out.append(dict(head=f"{len(left)} bridge{'s' if len(left) != 1 else ''} left a plain deck, {'each ' if len(left) != 1 else ''}for a stated reason",
                        items=[dict(name=f"{b['name']}: {b['left']}") for b in left]))
    pk = part.stat("interim/parks_stats.json", {})
    if pk.get("gate_by_rule"):
        out.append(dict(head="Gardens whose gates are still placed by rule, to find in the street photographs",
                        items=[dict(name=n) for n in pk["gate_by_rule"]]))
    issues = [i for i in part.stat("interim/issues.json", []) if i.get("state") == "open"]
    if issues:
        out.append(dict(head=f"{len(issues)} fault{'s' if len(issues) != 1 else ''} the area's report leaves open",
                        items=[dict(name=f"{i['step']}: {i['what'][:220]}{'…' if len(i['what']) > 220 else ''}") for i in issues]))
    return out


# ---- the map ----------------------------------------------------------------------------------------------------

def svg_path(geom, close=True):
    parts = []
    for g in getattr(geom, "geoms", [geom]):
        if g.is_empty:
            continue
        if g.geom_type == "Polygon":
            for ring in [g.exterior, *g.interiors]:
                c = np.round(np.asarray(ring.coords)[:, :2]).astype(int)
                parts.append("M" + " ".join(f"{x} {-y}" for x, y in c[:-1]) + "Z")
        elif g.geom_type in ("LineString", "LinearRing"):
            c = np.round(np.asarray(g.coords)[:, :2]).astype(int)
            parts.append("M" + " ".join(f"{x} {-y}" for x, y in c))
        elif hasattr(g, "geoms"):
            parts.append(svg_path(g, close))
    return "".join(parts)


def draw_map(part, city, minimap, gardens):
    frame = part.view.buffer(70)
    x0, y0, x1, y1 = frame.bounds
    box = sh.box(x0, y0, x1, y1)
    water = sh.union_all([sh.Polygon(p[0], p[1:]).buffer(0) for p in minimap["water"] if len(p[0]) >= 3]).intersection(box)
    rail = sh.union_all([sh.Polygon(p[0], p[1:]).buffer(0) for p in (minimap.get("rail") or {}).get("land", []) if len(p[0]) >= 3]).intersection(box)
    green = sh.union_all([g for g in gardens if g.intersects(box)]).intersection(box) if gardens else sh.Polygon()
    lines = [sh.LineString(s["pts"]) for s in minimap["streets"] if len(s.get("pts") or []) > 1]
    tree = sh.STRtree(lines)
    streets = sh.union_all([lines[i].intersection(box) for i in tree.query(box)]).simplify(1.5)
    mask = box.difference(part.view)
    svg = [f'<svg viewBox="{x0:.0f} {-y1:.0f} {x1 - x0:.0f} {y1 - y0:.0f}" role="img" aria-label="Map of the {ordinal(part.number)} arrondissement" '
           f'xmlns="http://www.w3.org/2000/svg">',
           f'<path class="green" d="{svg_path(green.simplify(1))}"/>',
           f'<path class="rail" d="{svg_path(rail.simplify(1.5))}"/>',
           f'<path class="water" d="{svg_path(water.simplify(1))}"/>',
           f'<path class="streets" d="{svg_path(streets)}"/>',
           f'<path class="mask" fill-rule="evenodd" d="{svg_path(mask.simplify(1))}"/>',
           f'<path class="outline" d="{svg_path(part.view.exterior.simplify(1))}"/>',
           '<g class="pins"></g></svg>']
    return "".join(svg)


# ---- the pictures -----------------------------------------------------------------------------------------------

def save_jpeg(source, target, size, limit):
    with Image.open(source) as image:
        small = image.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    for quality in range(84, 20, -3):
        buf = BytesIO()
        small.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        if buf.tell() < limit:
            target.write_bytes(buf.getvalue())
            return
    raise SystemExit(f"{target}: cannot fit in {limit // 1000} kB")


def render(shots, retake, dist, port):
    img = DOC / "img"
    img.mkdir(parents=True, exist_ok=True)
    pending = [k for k in shots if retake == [] or k in (retake or ()) or not (img / f"{k}.jpg").exists()]
    if not pending:
        return []
    with TemporaryDirectory() as tmp:
        groups = defaultdict(list)
        for k in pending:
            groups[(shots[k].get("query") or "", bool(shots[k].get("hero")))].append(k)
        for (query, hero), keys in groups.items():
            env = dict(os.environ, VIEW="1280x800x1" if hero else "1080x675x1", WHEN="sun-1030", SKY="clear,green",
                       WAIT="1500", MARKETS="always", QUERY=query, LOOK="", PORT=str(port), AREA="paris")
            if dist:
                env["DIST"] = str((ROOT / "web" / dist).resolve())
            views = [k + ":" + ":".join(str(c) for c in shots[k]["cam"]) for k in keys]
            subprocess.run(["node", "scripts/shot.mjs", tmp, "paris", *views], cwd=ROOT / "web", env=env, check=True)
            for k in keys:
                save_jpeg(Path(tmp) / f"{k}.png", img / f"{k}.jpg", (1280, 800) if hero else (720, 450),
                          230_000 if hero else 80_000)
    return pending


# ---- putting a page together ------------------------------------------------------------------------------------

def source(url):
    host = re.sub(r"^www\.", "", re.match(r"https?://([^/]+)", url).group(1))
    m = re.match(r"(\w+)\.wikipedia\.org", host)
    if m:
        title = unicodedata.normalize("NFC", re.sub(r"_", " ", url.rsplit("/", 1)[-1]))
        from urllib.parse import unquote
        return dict(label=f"{unquote(title)} · Wikipedia ({m.group(1)})", url=url)
    if host == "paris.fr":
        title = re.sub(r"-[0-9]+$", "", url.rsplit("/", 1)[-1]).replace("-", " ")
        title = title.title().replace("Marche ", "Marché ").replace("Barbes", "Barbès").replace("Menilmontant", "Ménilmontant")
        title = title.replace("Biologique Pere", "biologique Père").replace("Aux Fleurs Reine Elizabeth Ii", "aux fleurs Reine-Elizabeth II")
        return dict(label=f"{title} · Ville de Paris", url=url)
    if host == "pop.culture.gouv.fr":
        return dict(label="Ministère de la Culture · Monuments historiques", url=url)
    return dict(label=host, url=url)


def resolve(stop, catalogue, shops, here):
    """A site or a walk's stop as the page shows it."""
    if stop.get("landmark"):
        e = catalogue.get(stop["landmark"])
        if not e:
            raise SystemExit(f"{NOTES.name}: no landmark `{stop['landmark']}` in docs/landmarks/catalogue.json")
        return dict(name=stop.get("name") or e["name"], kind=LANDMARK_KINDS.get(e["kind"], e["kind"]),
                    where=stop.get("where") or e.get("street") or "", text=stop.get("text") or plain(e["description"]),
                    picture=f"../../landmarks/{e['picture']}" if e.get("picture") else None,
                    at=e["viewer"], walk=[*e["walk"], yaw_to(e["walk"], e["viewer"])],
                    ref="l-" + e["slug"] if e["model"] == "hand" else None,
                    guide=f"../../landmarks/index.html#{e['slug']}")
    if stop.get("shop"):
        s = shops.get(stop["shop"])
        if not s:
            raise SystemExit(f"{NOTES.name}: no shop `{stop['shop']}` in docs/shops/shops.json")
        return dict(name=stop.get("name") or s["name"], kind="Shops and restaurants", where=s.get("address") or "",
                    text=stop.get("text") or " ".join(sentences(s.get("about"))[:2]),
                    picture=f"../../shops/{s['picture']}", at=s["viewer"], walk=s["walk"], ref="s-" + s["slug"],
                    guide=f"../../shops/index.html#{s['slug']}")
    return dict(name=stop["name"], kind=stop.get("kind") or "", where=stop.get("where") or "", text=stop.get("text") or "",
                picture=f"../img/{stop['shot']}.jpg" if stop.get("shot") else None,
                at=stop["at"], walk=stop["walk"], ref=None, guide=None)


def build(city, notes, page_only):
    catalogue = read(ROOT / "docs/landmarks/catalogue.json")
    shops = read(ROOT / "docs/shops/shops.json")
    by_slug = {e["slug"]: e for e in catalogue}
    shop_by = {s["slug"]: s for s in shops}
    index = (landmarks(city, catalogue) + shopfronts(city, shops) + doors(city) + quays(city, notes) + stairs(city, notes)
             + gates(city) + bookstalls(city) + figures(city))
    art, qs, ms = artworks(city), quarters(city), stations(city)
    minimap = read(MAP / "minimap.json")
    gardens = []
    for part in city.parts:
        for g in part.stat("interim/parks.json", []):
            if g.get("ring") and len(g["ring"]) >= 3:
                gardens.append(sh.Polygon([v(p) for p in g["ring"]]).buffer(0))
    cards = []
    order = list(KINDS)
    for part in city.parts:
        n = part.number
        note = notes.get(n) or {}
        mine = sorted((e for e in index if e["arr"] == n), key=lambda e: (order.index(e["kind"]), e["name"].lower()))
        sites = [resolve(s, by_slug, shop_by, n) for s in note.get("sites") or []]
        if not sites:                                        # no hand-written guide yet: its pictured hand models
            sites = [dict(name=e["name"], kind=KINDS[e["kind"]], where=e["where"], text=e["note"], picture=e["picture"],
                          at=e["at"], walk=e["walk"], ref=e["id"], guide=(e.get("guide") or {}).get("url"))
                     for e in mine if e["picture"] and e["kind"] in LANDMARK_KINDS][:12]
        walk = note.get("walk") or {}
        stops = [resolve(s, by_slug, shop_by, n) for s in walk.get("stops") or []]
        svg = draw_map(part, city, minimap, gardens)
        works = sorted(art.get(n, []), key=lambda w: (w["name"] == "", w["name"].lower()))
        markets = market_days(part)
        figs = counts(part, len(qs[n]), len(ms[n]), markets)
        descriptions = {s["ref"]: s["text"] for s in sites if s["ref"]}
        for place in mine:
            if place["id"] in descriptions:
                place["note"] = descriptions[place["id"]]
        hero = note.get("picture")
        data = dict(
            number=n, ordinal=ordinal(n), name=note.get("name") or "", line=note.get("line") or "",
            intro=(note.get("intro") or "").strip(), sources=[source(u) for u in note.get("sources") or []],
            hero=f"../img/{hero}.jpg" if hero else None, quarters=qs.get(n, []), stations=ms.get(n, []),
            sites=sites, walk=dict(title=walk.get("title") or "", about=walk.get("about") or "", stops=stops),
            index=mine, kinds={k_: KINDS[k_] for k_ in order if any(e["kind"] == k_ for e in mine)},
            art=works, art_kinds=ART, figures=figs, periods=periods(part), markets=markets,
            demo=DEMO,
            others=[dict(number=p.number, ordinal=ordinal(p.number)) for p in city.parts])
        out = DOC / str(n)
        out.mkdir(parents=True, exist_ok=True)
        html = page("arrguide.html", __DATA__=data).replace("__MAP__", svg)
        (out / "index.html").write_text(html)
        by_kind = Counter(e["kind"] for e in mine)
        cards.append(dict(number=n, ordinal=ordinal(n), name=data["name"], line=data["line"],
                          picture=f"img/{hero}.jpg" if hero else None, sites=len(sites), stations=len(ms[n]),
                          terraces=next((f["value"] for f in figs if f["label"] == "café terraces on the pavement"), "0")))
        print(f"{ordinal(n)}: {len(mine)} hand models ({', '.join(f'{c} {k_}' for k_, c in by_kind.most_common())}); "
              f"{len(sites)} sites, {len(stops)} stops, {len(works)} works of street art")
    slim = [dict(id=e["id"], name=e["name"], kind=e["kind"], arr=e["arr"], where=e["where"]) for e in index
            if e["arr"] in city.by_number]
    (DOC / "index.html").write_text(page("arrguide_front.html", __CARDS__=cards, __KINDS__=KINDS, __INDEX__=slim, __DEMO__=DEMO))
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--retake", nargs="*", metavar="KEY", help="take pictures again: all, or the shots named")
    parser.add_argument("--page-only", action="store_true", help="write the pages, take no picture")
    parser.add_argument("--dist", help="the viewer build to take the pictures in (default web/dist)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 4326)), help="the port shot.mjs serves on")
    args = parser.parse_args()
    notes = {int(k): val for k, val in (yaml.safe_load(NOTES.read_text()) or {}).items()} if NOTES.exists() else {}
    city = City()
    shots = {k: s for n, note in notes.items() if n in city.by_number for k, s in (note.get("shots") or {}).items()}
    unknown = set(args.retake or []) - shots.keys()
    if unknown:
        parser.error(f"unknown shots: {sorted(unknown)}")
    if not args.page_only:
        taken = render(shots, args.retake, args.dist, args.port)
        if taken:
            print("pictures taken:", ", ".join(taken))
    for k in shots:
        if not (DOC / "img" / f"{k}.jpg").exists():
            raise SystemExit(f"no picture docs/guide/img/{k}.jpg: run without --page-only")
    for n in notes:
        if n not in city.by_number:
            print(f"{NOTES.name}: an entry for the {ordinal(n)}, which is not a part of the map yet")
    for part in city.parts:
        if part.number not in notes:
            print(f"{NOTES.name}: no entry for the {ordinal(part.number)}: its page has no introduction, sites by default")
    build(city, notes, args.page_only)


if __name__ == "__main__":
    main()
