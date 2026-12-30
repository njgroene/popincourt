"""Publish the Paris field guide from a composed map. Reads data, writes only docs."""
import argparse
from collections import defaultdict
from itertools import groupby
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
from pyproj import Transformer
import shapely as sh
import yaml

from .area import CONFIG, ROOT

OUT = ROOT / "data/areas/paris/out"
DOC = ROOT / "docs/landmarks"
HAND = CONFIG / "landmarks"
CITY = json.loads((CONFIG / "city.json").read_text())
ORIGIN = np.array([CITY["x"], CITY["y"]])
WGS = Transformer.from_crs(CITY["crs"], 4326, always_xy=True)
KINDS = {
    "church": "Churches and temples", "public": "Town halls and public buildings",
    "hall": "Museums, theatres and halls", "hotel": "Hôtels particuliers",
    "monument": "City gates, columns and monuments", "statue": "Statues and fountains",
    "station": "Railway stations", "bridge": "Bridges and footbridges",
    "park": "Squares and gardens", "market": "Markets and passages",
}
NOTES = yaml.safe_load((CONFIG / "catalogue.yaml").read_text())


def slug(name):
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub("[^a-z0-9]+", "_", ascii_name.lower()).strip("_")


def read(path):
    return json.loads(path.read_text())


def hand_points(parts):
    for p in parts:
        for key in ("ring", "centre", "p0", "p1", "left", "right", "path", "pts"):
            if p.get(key) is None:
                continue
            try:
                a = np.atleast_2d(np.asarray(p[key], dtype=float))
            except (TypeError, ValueError):
                continue
            if a.ndim == 2 and a.shape[1] >= 2:
                yield from a[:, :2]


def camera(points, top, kind, axis, view):
    """Frame the long dimension. Angles here run from east towards north."""
    centre = (points.min(0) + points.max(0)) / 2
    b = points - points.mean(0)
    minor, major = np.linalg.eigh(b.T @ b)[1].T
    span = np.ptp(b @ major)
    side = math.atan2(minor[1], minor[0]) + math.radians(22)
    if math.sin(side) > 0:
        side += math.pi
    angle = side if kind == "bridge" else math.radians(232 if axis is None else axis + 28)
    small = span < 16
    distance = min(max(1.5 * top + 7, 9), 60) if small else min(max(.95 * max(span, 1.7 * top) + 12, 18), 185)
    elevation = 10 if small else 20 if kind == "bridge" else 30
    aim, fov = (.5 if small else .35) * top, 42
    if kind in ("park", "market", "fitted"):
        angle = math.atan2(major[1], major[0]) + math.radians(104)
        if math.sin(angle) > 0:
            angle += math.pi
        if kind == "park":
            distance, elevation, aim, fov = max(31, min(.65 * span + 8, 112)), 52, 3, 54
        elif kind == "market":
            distance, elevation, aim, fov = 32, 29, 1, 58
            angle -= 1.1
            centre = points.mean(0)
        else:
            distance = max(36, min(max(.88 * span, top * 1.6) + 7, 120))
            elevation, aim, fov = 39, top * .36, 48
    angle = math.radians(view.get("t", math.degrees(angle)) + view.get("turn", 0))
    distance = view.get("D", distance)
    elevation = view.get("el", elevation)
    eye = distance * math.tan(math.radians(elevation)) + view.get("aim", aim)
    dx, dy = distance * np.array([math.cos(angle), math.sin(angle)])
    yaw = math.degrees(math.atan2(dx, -dy))
    x, y = centre + [dx, dy]
    return view.get("cam") or [round(float(v), 1) for v in (x, y, yaw, -elevation, eye, view.get("fov", fov))]


class Map:
    def __init__(self):
        cfg = yaml.safe_load((CONFIG / "areas/paris.yaml").read_text())
        self.districts = {}
        for part in cfg["parts"]:
            n, = yaml.safe_load((CONFIG / f"areas/{part}.yaml").read_text())["arrondissements"]
            path = ROOT / "data/areas" / part / "interim"
            self.districts[n] = (path, gpd.read_file(path / "district.gpkg").geometry.union_all())
        collision = read(OUT / "collision.json")
        self.outline = sh.union_all([sh.Polygon(r[0], r[1:]) for r in collision["bounds"]])
        self.bounds = self.outline.buffer(-.6)
        self.church = next((b["rings"][0] for b in collision["buildings"] if b["id"] == "church:saint-ambroise"), None)
        streets = [s for s in read(OUT / "minimap.json")["streets"] if s.get("name") and len(s.get("pts", [])) > 1]
        self.names = [s["name"] for s in streets]
        self.streets = sh.STRtree([sh.LineString(s["pts"]) for s in streets])
        ground = gpd.read_file(OUT / "ground_classes.gpkg", where="cls='pavement'")
        self.pavement = ground.geometry.iloc[0]
        sh.prepare(self.pavement)
        sh.prepare(self.bounds)
        obstacles = [sh.Polygon(b["rings"][0], b["rings"][1:]) for b in collision["buildings"]]
        obstacles.extend(sh.Polygon(r) for r in collision["solids"] if len(r) >= 3)
        obstacles.extend(sh.Polygon(r[0], r[1:]) for k in ("closed", "water", "quays") for r in collision[k])
        obstacles.extend(sh.Point(x, y).buffer(r, quad_segs=3) for k in ("trees", "posts") for x, y, r, *_ in collision[k])
        self.obstacles = sh.STRtree(obstacles)

    def locate(self, centre):
        p = sh.Point(centre + ORIGIN)
        distance, district = min((d.distance(p), n) for n, (_, d) in self.districts.items())
        return district, distance

    def approach(self, centre, axis):
        # Prefer the front side. Test progressively wider rings for dry, unoccupied pavement.
        angles = np.arange(48) * math.pi / 24
        directions = np.array([np.cos(angles), np.sin(angles)]).T
        radii = np.arange(3, 125, 2)
        pts = centre + (directions * radii[:, None, None]).reshape(-1, 2)
        good = sh.contains_xy(self.bounds, *pts.T) & sh.contains_xy(self.pavement, *(pts + ORIGIN).T)
        pts = pts[good]
        keep = np.ones(len(pts), dtype=bool)
        keep[self.obstacles.query(sh.points(pts), predicate="dwithin", distance=.75)[0]] = False
        pts = pts[keep]
        if not len(pts):
            return centre
        delta = pts - centre
        cost = np.linalg.norm(delta, axis=1)
        if axis is not None:
            t = math.radians(axis)
            cost -= .55 * delta @ [math.cos(t), math.sin(t)]
        return pts[cost.argmin()]


def classify(key, row):
    if row.get("kind") == "bridge":
        return "bridge"
    if key.startswith("gare_"):
        return "station"
    if key.startswith(("mairie_", "annexe_", "caserne_", "bibliotheque_", "lycee_", "prefecture_", "tribunal_")) or key in ("hotel_de_ville", "hotel_dieu", "caran"):
        return "public"
    if key.startswith(("hotel", "pavillon_de_breton", "archives_")):
        return "hotel"
    if key.startswith("memorial_"):
        return "monument"
    if key.startswith(("fontaine", "statue", "charlemagne", "la_victoire", "le_triomphe", "l_homme")):
        return "statue"
    if key.startswith(("place_", "jardin_", "square_")):
        return "park"
    if key.startswith("marche_"):
        return "market"
    if key.startswith(("eglise", "cathedrale", "temple", "synagogue")) or (row.get("nature") or "").startswith("Culte"):
        return "church"
    if key.startswith(("musee", "cirque", "centre_pompidou", "atelier", "le_bataclan", "maison_", "theatre", "ircam", "pavillon", "bazar")):
        return "hall"
    return row.get("kind") or "monument"


def collect():
    city = Map()
    entries, shots = {}, {}
    sites, gardens, standins = defaultdict(dict), {}, {}
    play = {}
    for path, _ in city.districts.values():
        if (path / "playgrounds.json").exists():
            for piece in read(path / "playgrounds.json"):
                if piece.get("c") and piece.get("kind"):
                    play[tuple(piece["c"])] = piece["kind"]
        placed = {s["id"]: s for s in read(path / "statues.json") if s.get("id") and s.get("place")}
        for row in read(path / "landmarks.json"):
            ident = str(row.get("id") or row.get("name") or "unnamed")
            if ident.startswith(("statue:", "wallace:")):
                if ident in placed:
                    s = placed[ident]
                    standins[tuple(s["place"])] = s
                continue
            file = row.get("hand_file") or ""
            key = Path(file).stem if file else slug(row.get("name") or ident)
            # One file can place a group. Keep its fullest survey in the overlap.
            old = sites[key].get(ident)
            if not old or len(row.get("hand") or row.get("parts") or []) > len(old.get("hand") or old.get("parts") or []):
                sites[key][ident] = row
        for g in read(path / "parks.json"):
            if g.get("name") and g.get("ring"):
                gardens.setdefault(slug(g["name"]), g)

    def add(key, name, kind, points, top, method, description, *, file=None, keywords=(), street="", axis=None, style=None, location=None):
        if not len(points):
            print("No geometry:", name)
            return
        centre = np.array(location) if location is not None else (points.min(0) + points.max(0)) / 2
        district, outside = city.locate(centre)
        # Ordinary neighbours are scenery in the 100 m margin. Keep border hand models.
        if outside and not file:
            return
        note = NOTES.get(key, {})
        start = np.array(note["walk"], dtype=float) if note.get("walk") else city.approach(centre, axis)
        if not city.bounds.contains(sh.Point(start)):
            raise ValueError(f"{name}: no approach within the map")
        street_index = city.streets.nearest(sh.Point(start))
        if not street and street_index is not None and city.streets.geometries[street_index].distance(sh.Point(start)) < 22:
            street = "near " + city.names[street_index]
        xy = np.round(centre + ORIGIN, 2).tolist()
        lon, lat = WGS.transform(*xy)
        title = note.get("name", name)
        compact = method == "stand-in"
        if key in entries:
            raise ValueError(f"duplicate slug {key}")
        aliases = list(note.get("aliases", []))
        if name != title and note.get("keep_name", True):
            aliases.append(name)
        entries[key] = dict(
            slug=key, name=title, other_names=aliases,
            kind=kind, arrondissement=district, street=note.get("street", street), lambert93=xy,
            lat=round(lat, 7), lon=round(lon, 7), viewer=np.round(centre, 2).tolist(),
            walk=np.round(start, 2).tolist(), edge=bool(outside) or not city.outline.covers(sh.Point(np.round(centre, 2))), model=method, file=file,
            description=note.get("description", description), picture=None if compact else f"img/{key}.jpg",
            keywords=[s for s in (*keywords, *note.get("keywords", [])) if s])
        if not compact:
            shots[key] = camera(points, top, style or kind, axis, note.get("view", {}))

    for key, group in sites.items():
        row = next(iter(group.values()))
        name = row.get("name") or key.replace("_", " ").capitalize()
        kind = classify(key, row)
        file = row.get("hand_file")
        keywords = [row.get("nature"), row.get("detail")]
        if file and (HAND / file).is_file():
            hand = yaml.safe_load((HAND / file).read_text()) or {}
            parts = [p for r in group.values() for p in r.get("hand") or []]
            pts = np.array(list(hand_points(parts)))
            top = max((p.get("top") or 0 for p in parts), default=0)
            if not pts.size:
                pts = np.atleast_2d(hand.get("place") or hand.get("origin") or [])[:, :2]
                if pts.shape[1] < 2:
                    print("Missing geometry:", file)
                    continue
            note = NOTES.get(key, {})
            intro = note.get("about", f"{name} appears on the map as a {kind}.")
            if not top or len(pts) < 2:
                detail = "The viewer draws the site from a hand model."
            elif kind == "bridge":
                span = np.ptp((pts - pts.mean(0)) @ np.linalg.eigh(np.cov(pts.T))[1][:, 1])
                detail = f"The hand model follows the LiDAR profile for about {span:.0f} m along the crossing."
            elif kind == "hotel":
                detail = f"The hand model follows the LiDAR plan, with the highest roof details {top:.1f} m above its base."
            else:
                detail = f"The hand model rises {top:.1f} m above its base, following the IGN LiDAR survey."
            detail = note.get("model", detail)
            add(key, name, kind, pts - ORIGIN, min(top, 110), "hand", f"{intro} {detail}",
                file=f"config/landmarks/{file}", keywords=keywords, axis=hand.get("axis_deg"), style="hand" if kind != "bridge" else kind)
        else:
            parts = row.get("parts") or []
            pts = np.array([q for p in parts for q in (p.get("ring") or [])])
            if not pts.size:
                print("Missing geometry:", name)
                continue
            models = [p.get("model") or {} for p in parts]
            top = max(max([m.get("top") or 0] + (m.get("z") or [])) for m in models)
            what = {"Temple protestant": "Protestant church", "Eglise": "church", "Basilique": "basilica",
                     "Chapelle": "chapel", "Synagogue": "synagogue", "Mosquée": "mosque", "Statue": "statue",
                     "Théâtre": "theatre", "Cinéma": "cinema"}.get(row.get("detail"), "museum" if row.get("nature") == "Musée" else "building")
            towers = sum(p.get("role") == "tower" for p in parts)
            eaves = [m["eave"] for m in models if m.get("eave")]
            if towers:
                detail = "one tower" if towers == 1 else f"{towers} towers"
                desc = f"The model of this {what} picks out {detail} above the roofline."
            elif len(eaves) > 1:
                desc = f"The eaves of this {what} range from {min(eaves):.1f} to {max(eaves):.1f} m above the ground."
            else:
                box = sh.minimum_rotated_rectangle(sh.MultiPoint(pts))
                corners = sh.get_coordinates(box)
                sides = np.linalg.norm(np.diff(corners, axis=0), axis=1)
                desc = f"The model of this {what} is about {max(sides, default=0):.0f} m long."
            if top:
                desc += f" The highest part of the LiDAR fit reaches {top:.1f} m."
            else:
                desc += " The model follows the footprint and the available LiDAR returns."
            add(key, name, kind, pts - ORIGIN, top, "fitted", desc, keywords=keywords, style="fitted")
    # Saint-Ambroise predates the YAML models and is exported directly from church.py.
    if city.church:
        add("eglise_saint_ambroise", "Église Saint-Ambroise", "church", np.array(city.church), 68, "hand",
            "Twin spires rise 68 m above the west front. The hand model follows the OpenStreetMap plan and IGN LiDAR over the western two thirds, completing the east end by symmetry.",
            file="pipeline/church.py", style="fitted")
    # A hand-modelled garden or fountain group already has its own entry.
    for key, g in gardens.items():
        if key in entries:
            continue
        gates = len(g.get("gates") or [])
        garden = sh.Polygon(g["ring"])
        equipment = {piece for xy, piece in play.items() if garden.contains(sh.Point(xy))}
        activities = []
        if equipment - {"goal", "basket", "boules", "ping"}:
            activities.append("playground")
        for piece, label in (("goal", "goals"), ("basket", "basketball"), ("boules", "boules"), ("ping", "table tennis")):
            if piece in equipment:
                activities.append(label)
        boundary = "a low railing" if g.get("low") else "a tall railing"
        access = f"The model has {boundary} with {gates} gate{'s' if gates != 1 else ''}." if gates else "The model leaves the perimeter open."
        area = g.get("area_m2") or garden.area
        desc = f"The mapped grounds cover {area:,.0f} m². {access}"
        if gates:
            desc += " The gates stay open around the clock." if g.get("always") else " The gates follow seasonal hours."
        if activities:
            features = {"playground": "play equipment", "basketball": "a basketball hoop", "goals": "goals",
                        "boules": "a boules pitch", "table tennis": "a table tennis table"}
            items = [features[a] for a in activities]
            listing = ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else items[0]
            desc += f" The viewer adds {listing} by rule."
        add(key, g["name"], "park", np.array(g["ring"]) - ORIGIN, 0, "mapped", desc,
            keywords=["garden", "park", "square", *activities])
    for market in read(OUT / "markets.json")["markets"]:
        name = market.get("name") or f"Marché {market.get('id', '')}"
        pts = np.array([q for r in (market.get("rings") or []) for q in r] or ([market["at"]] if market.get("at") else []))
        days = [d for d, h in zip("Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(), market.get("hours") or []) if h]
        schedule = ", ".join(days[:-1]) + " and " + days[-1] if len(days) > 1 else "".join(days)
        desc = f"This open-air market trades on {schedule}. " if schedule else "The map shows an open-air market here. "
        desc += f"The viewer sets out {market.get('bays', 0)} stall bays along its mapped pitches."
        add(slug(name), name, "market", pts, 0, "mapped", desc, location=market.get("at"), street=market.get("where") or "", keywords=[market.get("what")])
    # Wallace IDs are local to a part. The register position identifies the fountain.
    for xy, s in standins.items():
        name = s.get("name") or "Statue"
        key = slug(name)
        if key in entries and not s["id"].startswith("wallace:"):
            key += "_" + slug(s["id"])
        if s["id"].startswith("wallace:"):
            key += "_%d_%d" % xy
        desc = "Wallace drinking fountain" if s.get("pose") == "wallace" else (s.get("pose") or "figure").capitalize() + " · " + (s.get("material") or "statue")
        if name.lower().startswith("fontaine du"):
            desc = "Fountain · generic figure"
        desc = desc.replace(" · pale", " · pale stone")
        add(key, name, "statue", np.array([xy]) - ORIGIN, 0, "stand-in", desc, keywords=s.get("creators") or [])
    return sorted(entries.values(), key=lambda e: (e["arrondissement"], list(KINDS).index(e["kind"]), slug(e["name"]))), shots


def jpeg(source, target):
    with Image.open(source) as image:
        small = image.convert("RGB").resize((720, 450), Image.Resampling.LANCZOS)
        for quality in range(82, 0, -3):
            buf = BytesIO()
            small.save(buf, "JPEG", quality=quality, optimize=True)
            if buf.tell() < 80_000:
                target.write_bytes(buf.getvalue())
                return
    raise ValueError(f"{target}: cannot fit in 80 kB")


def render(shots, retake):
    img = DOC / "img"
    img.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, VIEW="1080x675x1", WHEN="sun-1030", SKY="clear,green", WAIT="1000",
               MARKETS="always", QUERY="", LOOK="")
    pending = [k for k in shots if retake == [] or k in (retake or ()) or not (img / f"{k}.jpg").exists()]
    with TemporaryDirectory() as tmp:
        for i in range(0, len(pending), 16):
            batch = pending[i:i+16]
            views = [k + ":" + ":".join(map(str, shots[k])) for k in batch]
            subprocess.run(["node", "scripts/shot.mjs", tmp, "paris", *views], cwd=ROOT / "web", env=env, check=True)
            for k in batch:
                jpeg(Path(tmp) / f"{k}.png", img / f"{k}.jpg")


def location(e):
    district = f"{e['arrondissement']}e" + (" boundary" if e["edge"] else "")
    return " · ".join(filter(None, [district, e["street"], f"{e['lat']:.5f}, {e['lon']:.5f}"]))


def markdown(entries):
    cards = [e for e in entries if e["picture"]]
    wallace = sum(e["slug"].startswith("fontaine_wallace_") for e in entries)
    n = len(entries) - len(cards) - wallace
    lines = ["# Landmarks of Paris",
             f"These {len(cards)} views show the map’s hand-built landmarks, fitted buildings and monuments, "
             "named gardens and open-air markets. The viewer drew every picture in the same summer morning light. "
             f"The tables list another {n} works represented by plain figures and {wallace} Wallace fountains.",
             "Use Find in your browser, search GitHub with `path:docs/LANDMARKS.md`, or open the "
             "[searchable catalogue](landmarks/index.html) locally to filter by name, kind and arrondissement. "
             "Coordinates mark the model. The links start on nearby pavement where possible. "
             "Border models outside the walkable outline appear under the nearest arrondissement.",
             "The cafés, restaurants and old shopfronts whose fronts are drawn by hand have a guide of their own: "
             "[Shops and restaurants of Paris](SHOPS.md).",
             "## A to Z"]
    for letter, group in groupby(sorted(cards, key=lambda e: slug(e["name"])), lambda e: slug(e["name"])[0].upper()):
        lines.append(f"**{letter}** · " + " · ".join(f"[{e['name']}](#site-{e['slug']})" for e in group))

    def link(e):
        x, y = e["walk"]
        return f"[Walk here](https://njgroene.github.io/popincourt/?x={x}&y={y})"

    for district, local in groupby(entries, lambda e: e["arrondissement"]):
        lines.append(f"## {district}e arrondissement")
        local = list(local)
        for kind, group in groupby((e for e in local if e["picture"]), lambda e: e["kind"]):
            lines.append("### " + KINDS[kind])
            for e in group:
                lines += [f'<a name="site-{e["slug"]}"></a>', "#### " + e["name"],
                          f"![{e['name']}](landmarks/{e['picture']})",
                          f"{location(e)} · {link(e)}", e["description"]]
        table = [f"| {e['name']} | {e['description']} | {location(e)} | {link(e)} |" for e in local if not e["picture"]]
        if table:
            lines += ["### Stand-ins and Wallace fountains",
                      "| Work | Model | Location | Viewer |\n|---|---|---|---|\n" + "\n".join(table)]
    return "\n\n".join(lines) + "\n"


def page(template, **fill):
    """A guide's page: its template, the shared stylesheet, and each __KEY__ replaced by its value as JSON."""
    text = Path(__file__).with_name(template).read_text()
    text = text.replace("__STYLE__", Path(__file__).with_name("guide.css").read_text().rstrip("\n"))
    for key, value in fill.items():
        text = text.replace(key, json.dumps(value, ensure_ascii=False).replace("<", r"\u003c"))
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retake", nargs="*", metavar="SLUG", help="retake selected pictures, or all if no slugs follow")
    parser.add_argument("--pictures-only", action="store_true", help="leave the pages and catalogue.json unchanged")
    parser.add_argument("--page-only", action="store_true", help="write the page and LANDMARKS.md again from catalogue.json, with no map")
    args = parser.parse_args()
    if args.page_only:
        entries = read(DOC / "catalogue.json")
        (DOC.parent / "LANDMARKS.md").write_text(markdown(entries))
        (DOC / "index.html").write_text(page("catalogue.html", __KINDS__=KINDS, __ENTRIES__=entries))
        return
    entries, shots = collect()
    unknown = set(args.retake or []) - shots.keys()
    if unknown:
        parser.error(f"unknown pictures: {sorted(unknown)}")
    render(shots, args.retake)
    for e in entries:
        if not e["description"]:
            raise ValueError(e["slug"])
        if e["picture"]:
            path = DOC / e["picture"]
            with Image.open(path) as image:
                if image.size != (720, 450) or path.stat().st_size >= 80_000 or image.format != "JPEG":
                    raise ValueError(f"Retake {e['slug']}")
                image.verify()
    if not args.pictures_only:
        (DOC / "catalogue.json").write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
        (DOC.parent / "LANDMARKS.md").write_text(markdown(entries))
        (DOC / "index.html").write_text(page("catalogue.html", __KINDS__=KINDS, __ENTRIES__=entries))
    print(f"{len(shots)} pictures and {len(entries) - len(shots)} table rows")
    for f in sorted(HAND.glob("*.yaml")):
        if f.stem not in shots:
            print("Hand file absent from this map:", f.name)


if __name__ == "__main__":
    main()
