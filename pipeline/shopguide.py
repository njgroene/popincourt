"""Publish the guide to the shops and restaurants whose fronts are drawn by hand. Reads data, writes only docs.

The landmark guide's sibling (catalogue.py). It lists every front of config/shopfronts.yaml that some arrondissement
of the map drew (its out/shopfronts_stats.json says where), with the notes of config/shopguide.yaml: what the place
is and its history, and the pages it was read on. A front with no note yet is listed with its name, address and
kind, and is named at the end of the run. Each front gets one picture, taken in the viewer from the pavement
opposite, by day: the camera stands on the line square to the front's wall, short of the houses across the street.

    uv run python -m pipeline.shopguide                     # pictures still missing, then the pages
    uv run python -m pipeline.shopguide --retake            # every picture again (or --retake <id> ...)
    uv run python -m pipeline.shopguide --dist /abs/path/to/web/dist-x --area parts --port 4325

`--dist` is the viewer build the pictures are taken in (default web/dist), `--area` the area to ask it for: the
map, `paris` (default), or `parts`, each front in the arrondissement that drew it (a build holding the parts as
separate areas).
"""
import argparse
from collections import defaultdict
from itertools import groupby
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

import geopandas as gpd
import numpy as np
from PIL import Image
import shapely as sh
import yaml

from .area import CONFIG, ROOT
from .catalogue import ORIGIN, WGS, jpeg, page, slug

DOC = ROOT / "docs/shops"
FRONTS = CONFIG / "shopfronts.yaml"
NOTES = CONFIG / "shopguide.yaml"
DEMO = "https://njgroene.github.io/popincourt/"
KINDS = {
    "brasserie": "Brasseries", "cafe": "Cafés and bars", "restaurant": "Restaurants and bistros",
    "shop": "Shops and tea rooms", "former": "Old shopfronts",
}
TRADE = {"restaurant": "restaurant", "cafe": "cafe", "bar": "cafe", "pub": "cafe"}   # shops.gpkg `kind`
ASPECT = 1080 / 675


def read(path):
    return json.loads(path.read_text())


class Part:
    """One arrondissement of the map: where it drew each listed front, its outline, and what stands in its streets."""

    def __init__(self, name):
        self.name = name
        self.number, = yaml.safe_load((CONFIG / f"areas/{name}.yaml").read_text())["arrondissements"]
        root = ROOT / "data/areas" / name
        stats = read(root / "out/shopfronts_stats.json")
        self.at = {k: v for k, v in stats.get("at", {}).items() if k in set(stats.get("drawn", []))}
        self.district = gpd.read_file(root / "interim/district.gpkg").geometry.union_all()
        self.root = root
        self._streets = None
        shops = gpd.read_file(root / "interim/shops.gpkg", columns=["osm_type", "osm_id", "kind"], ignore_geometry=True)
        self.trade = {f"{t}/{n}": k for t, n, k in zip(shops.osm_type, shops.osm_id, shops.kind)}

    def streets(self):
        """Buildings (what the camera looks across to) and what it must not stand in."""
        if self._streets is None:
            c = read(self.root / "out/collision.json")
            houses = [sh.Polygon(b["rings"][0], b["rings"][1:]) for b in c["buildings"]]
            solid = list(houses)
            solid += [sh.Polygon(r) for r in c["solids"] if len(r) >= 3]
            solid += [sh.Polygon(r[0], r[1:]) for k in ("closed", "water") for r in c[k]]
            solid += [sh.Point(x, y).buffer(r + .45, quad_segs=3) for x, y, r, *_ in c["trees"]]
            solid += [sh.Point(x, y).buffer(r + .3, quad_segs=2) for x, y, r, *_ in c["posts"]]
            bounds = sh.union_all([sh.Polygon(r[0], r[1:]) for r in c["bounds"]]).buffer(-.6)
            self._streets = sh.STRtree(houses), sh.STRtree(solid), bounds
        return self._streets


def camera(part, at, view):
    """From the pavement opposite: square to the wall, 8 to 12 m out where the street allows, the whole front in frame.
    Returns ([x, y, yaw, pitch, eye, fov], walk point). Yaw: 0 looks north, positive turns west."""
    x0, y0, x1, y1, nx, ny = at
    a, b, n = np.array([x0, y0]), np.array([x1, y1]), np.array([nx, ny]) / math.hypot(nx, ny)
    width = float(np.linalg.norm(b - a))
    along = (b - a) / max(width, 1e-6)
    mid = (a + b) / 2 + along * view.get("shift", 0)
    houses, solid, bounds = part.streets()
    ray = sh.LineString([mid + .4 * n, mid + 45 * n])
    hits = [houses.geometries[i].intersection(ray) for i in houses.query(ray, predicate="intersects")
            if houses.geometries[i].distance(sh.Point(mid)) > 1]          # not the house the front stands on
    across = min((sh.distance(sh.Point(mid), h) for h in hits if not h.is_empty), default=45)
    d = view.get("D", min(max(across - 1.6, 4.5), 11))
    eye = view.get("eye", 1.65)
    best = None
    for step in (0, -.5, -1, -1.5, -2, -2.5, -3):
        for side in (0, 1, -1, 2, -2, 3, -3):
            if d + step < 3.5:
                continue
            p = mid + (d + step) * n + side * along
            q = sh.Point(p)
            if not bounds.contains(q) or len(solid.query(q, predicate="intersects")):
                continue
            best = p
            break
        if best is not None:
            break
    if view.get("D") is not None or best is None:
        best = mid + d * n
    if view.get("at"):
        best = np.array(view["at"], dtype=float)
    look = mid - best
    dist = float(np.linalg.norm(look))
    yaw = math.degrees(math.atan2(-look[0], look[1])) + view.get("turn", 0)
    # what must be in frame: the whole case with a metre and a half each side, the pavement at its foot, the fascia
    lateral = abs(float(np.dot(best - mid, along)))
    half_h = math.atan((width / 2 + 1.5 + lateral) / max(dist, 1))
    v_h = 2 * math.degrees(math.atan(math.tan(half_h) / ASPECT))
    down, up = math.atan(eye / dist), math.atan((5.2 - eye) / dist)
    v_v = math.degrees(down + up) + 6
    fov = view.get("fov", round(min(max(v_h, v_v, 52), 82)))
    pitch = view.get("pitch", math.degrees(up - down) / 2)
    cam = [round(float(v), 2) for v in (best[0], best[1])] + [round(yaw, 1), round(pitch, 1), round(eye, 2), fov]
    return view.get("cam") or cam, [round(float(best[0]), 1), round(float(best[1]), 1), round(yaw)]


def source(s):
    """A source as {label, url}: a URL alone is labelled by its site."""
    if isinstance(s, dict):
        return {"label": s.get("title") or s.get("label") or urlparse(s["url"]).netloc, "url": s["url"]}
    host = urlparse(s).netloc.removeprefix("www.")
    m = re.match(r"(\w+)\.wikipedia\.org", host)
    if m:
        label = {"fr": "Wikipédia", "en": "Wikipedia"}.get(m[1], "Wikipedia") + f" ({m[1]})"
    elif host == "pop.culture.gouv.fr":
        ref = s.rstrip("/").rsplit("/", 1)[-1]
        label = f"POP, Mérimée {ref}" if ref.startswith("PA") else "POP (Ministry of Culture)"
    else:
        label = host
    return {"label": label, "url": s}


def collect():
    cfg = yaml.safe_load((CONFIG / "areas/paris.yaml").read_text())
    parts = [Part(p) for p in cfg["parts"]]
    notes = (yaml.safe_load(NOTES.read_text()) or {}) if NOTES.exists() else {}
    entries, shots, missing = [], {}, []
    for front in yaml.safe_load(FRONTS.read_text())["fronts"]:
        if front.get("with"):      # a second front of a place that has its own entry: the place is listed once
            continue
        key = str(front["id"])
        drawn = [p for p in parts if key in p.at]
        if not drawn:
            continue                          # untied, or in no arrondissement of the map yet
        note = notes.get(key) or {}

        def owns(p):
            x0, y0, x1, y1, *_ = p.at[key]
            return p.district.contains(sh.Point(np.array([(x0 + x1) / 2, (y0 + y1) / 2]) + ORIGIN))

        part = next((p for p in drawn if owns(p)), drawn[0])
        at = part.at[key]
        mid = np.array(at[:2]) / 2 + np.array(at[2:4]) / 2
        lon, lat = WGS.transform(*(mid + ORIGIN))
        cam, walk = camera(part, at, note.get("view") or {})
        if note.get("walk"):
            walk = [*note["walk"][:2], note["walk"][2] if len(note["walk"]) > 2 else walk[2]]
        trade = part.trade.get(str(front.get("shop")), "")
        name = front.get("name") or key
        kind = note.get("kind") or ("former" if front.get("wall") else "brasserie" if "brasserie" in name.lower()
                                    else TRADE.get(trade, "shop" if trade and trade != "vacant" else "former"))
        if kind not in KINDS:
            raise SystemExit(f"{NOTES.name}: {key}: kind `{kind}` is not one of {', '.join(KINDS)}")
        address = re.sub(r"\s*\(\d+e\)\s*$", "", note.get("address") or front.get("address") or "")
        title = note.get("name") or name
        if not note.get("about"):
            missing.append(key)
        entries.append(dict(
            slug=key, name=title, other_names=[n for n in [name, *note.get("aliases", [])] if n != title],
            kind=kind, address=address, arrondissement=part.number, area=part.name,
            lat=round(lat, 7), lon=round(lon, 7), viewer=np.round(mid, 2).tolist(), walk=walk,
            about=(note.get("about") or "").strip(), drawing=(note.get("drawing") or "").strip(),
            listed=(note.get("listed") or "").strip(), merimee=note.get("merimee") or "",
            sources=[source(s) for s in note.get("sources") or []], picture=f"img/{key}.jpg"))
        shots[key] = (part.name, cam)
    unknown = set(notes) - {e["slug"] for e in entries}
    for k in sorted(unknown):
        print(f"{NOTES.name}: a note for a front the map does not draw: {k}")
    order = list(KINDS)
    entries.sort(key=lambda e: (e["arrondissement"], order.index(e["kind"]), slug(e["name"])))
    return entries, shots, missing


def render(shots, retake, dist, area, port):
    img = DOC / "img"
    img.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, VIEW="1080x675x1", WHEN="wed-1230", SKY="clear,green", WAIT="1500",
               MARKETS="never", QUERY="life=off", LOOK="", PORT=str(port))
    if dist:
        env["DIST"] = str((ROOT / "web" / dist).resolve())      # an absolute path, or one relative to web/
    pending = [k for k in shots if retake == [] or k in (retake or ()) or not (img / f"{k}.jpg").exists()]
    by_area = defaultdict(list)
    for k in pending:
        by_area[shots[k][0] if area == "parts" else area].append(k)
    with TemporaryDirectory() as tmp:
        for name, keys in by_area.items():
            for i in range(0, len(keys), 16):
                batch = keys[i:i + 16]
                views = [k + ":" + ":".join(map(str, shots[k][1])) for k in batch]
                subprocess.run(["node", "scripts/shot.mjs", tmp, name, *views], cwd=ROOT / "web",
                               env=dict(env, AREA=name), check=True)
                for k in batch:
                    jpeg(Path(tmp) / f"{k}.png", img / f"{k}.jpg")
    return pending


def href(e):
    x, y, yaw = e["walk"]
    return f"{DEMO}?x={x}&y={y}&yaw={yaw}"


def place(e):
    return " · ".join(filter(None, [e["address"], f"{e['arrondissement']}e", f"{e['lat']:.5f}, {e['lon']:.5f}"]))


INTRO = ("Each front in this guide was described by hand, in the project's own vocabulary of cases, lights, awnings and "
         "marquises, from photographs that were looked at and not kept. The viewer draws it from those words in the "
         "map's flat washes: the shop's own name appears as plain lettering, and painted panels, signs and glass are "
         "drawn as plain shapes, without logos, emblems or painted scenes. The rest of the street around it is drawn "
         "by rule, like everywhere else on the map.")


def markdown(entries):
    lines = ["# Shops and restaurants of Paris",
             f"These {len(entries)} brasseries, cafés, restaurants, shops and old shopfronts have fronts of their own on the "
             "map. Each note tells the place's story from the sources listed under it, and each picture is the viewer's, "
             "taken from the pavement opposite on a summer day.",
             INTRO,
             "Use Find in your browser, or open the [searchable guide](shops/index.html) to filter by name, kind and "
             "arrondissement. The “Walk here” links start on the pavement opposite, facing the front. The churches, "
             "bridges, gardens and monuments are in the [landmark guide](LANDMARKS.md).",
             "## A to Z"]
    for letter, group in groupby(sorted(entries, key=lambda e: slug(e["name"])), lambda e: slug(e["name"])[0].upper()):
        lines.append(f"**{letter}** · " + " · ".join(f"[{e['name']}](#shop-{e['slug']})" for e in group))
    for district, local in groupby(entries, lambda e: e["arrondissement"]):
        lines.append(f"## {district}e arrondissement")
        for kind, group in groupby(local, lambda e: e["kind"]):
            lines.append("### " + KINDS[kind])
            for e in group:
                lines += [f'<a name="shop-{e["slug"]}"></a>', "#### " + e["name"],
                          f"![{e['name']}](shops/{e['picture']})",
                          f"{place(e)} · [Walk here]({href(e)})"]
                text = " ".join(filter(None, [e["about"], e["drawing"]]))
                if text:
                    lines.append(text)
                if e["listed"]:
                    ref = f" ([Mérimée {e['merimee']}](https://pop.culture.gouv.fr/notice/merimee/{e['merimee']}))" if e["merimee"] else ""
                    lines.append(f"*Historic monument:* {e['listed']}{ref}")
                if e["sources"]:
                    lines.append("Sources: " + " · ".join(f"[{s['label']}]({s['url']})" for s in e["sources"]))
    return "\n\n".join(lines) + "\n"


def check(entries):
    for e in entries:
        path = DOC / e["picture"]
        if not path.exists():
            raise SystemExit(f"no picture for {e['slug']}: run with --retake {e['slug']}")
        with Image.open(path) as image:
            if image.size != (720, 450) or path.stat().st_size >= 80_000 or image.format != "JPEG":
                raise SystemExit(f"Retake {e['slug']}")
            image.verify()


def contact(entries, out):
    """A sheet of every picture with its id, for looking at them all at once (not part of the guide)."""
    from PIL import ImageDraw
    cols, w, h = 5, 360, 225
    rows = math.ceil(len(entries) / cols)
    sheet = Image.new("RGB", (cols * w, rows * (h + 22)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, e in enumerate(entries):
        x, y = i % cols * w, i // cols * (h + 22)
        with Image.open(DOC / e["picture"]) as im:
            sheet.paste(im.convert("RGB").resize((w, h)), (x, y))
        draw.text((x + 4, y + h + 4), e["slug"], fill="black")
    sheet.save(out)
    print("contact sheet:", out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--retake", nargs="*", metavar="ID", help="retake selected pictures, or all if no ids follow")
    parser.add_argument("--dist", help="the viewer build to take the pictures in (default web/dist)")
    parser.add_argument("--area", default="paris", help="the area to ask the build for: paris (default) or parts")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 4325)), help="the port shot.mjs serves on")
    parser.add_argument("--pictures-only", action="store_true", help="leave the pages and shops.json unchanged")
    parser.add_argument("--no-pictures", action="store_true", help="take no picture, write the pages")
    parser.add_argument("--contact", metavar="PNG", help="also write a contact sheet of every picture there")
    parser.add_argument("--cameras", action="store_true", help="print each front's camera and stop")
    args = parser.parse_args()
    entries, shots, missing = collect()
    if args.cameras:
        for k, (a, cam) in shots.items():
            print(k, a, ":".join(map(str, cam)))
        return
    unknown = set(args.retake or []) - shots.keys()
    if unknown:
        parser.error(f"unknown fronts: {sorted(unknown)}")
    if not args.no_pictures:
        render(shots, args.retake, args.dist, args.area, args.port)
    check(entries)
    if args.contact:
        contact(entries, args.contact)
    if not args.pictures_only:
        (DOC / "shops.json").write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
        (DOC.parent / "SHOPS.md").write_text(markdown(entries))
        (DOC / "index.html").write_text(page("shopguide.html", __KINDS__=KINDS, __ENTRIES__=entries, __INTRO__=INTRO))
    print(f"{len(entries)} fronts, {len(entries) - len(missing)} with a note")
    if missing:
        print(f"no note in {NOTES.name} yet ({len(missing)}): " + ", ".join(missing))


if __name__ == "__main__":
    main()
