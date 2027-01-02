"""What an area still has to download, drawn up before anything is fetched, for the person running the
pipeline to agree to (consent.py). There is no cap on downloads: there is this plan.

    python -m pipeline.plan --area canal             show the plan (and write interim/plan.json)
    python -m pipeline.plan --area canal --approve   agree to the plan last shown
    python -m pipeline.run  --area canal             shows the plan and asks, when something is not covered
    python -m pipeline.run  --area canal --yes       agrees to the plan as it stands, then runs

Each line is one source: who publishes it and under which licence, what the pipeline wants it for, how
many requests it will take and about how much it weighs, and what is already on disk. LiDAR tiles are
exact (the server is asked for each tile's size); OpenStreetMap is one request per bundle; aerial squares
and street photographs are kept once for all areas (shared.py), so only those no area has are counted; the rest
are estimates from what the 11th arrondissement cost per square kilometre (RATES), good to about half
as much again. A source that takes more than 1.5 times its estimate stops the run and asks again.

Before it counts, the plan puts together the files this area lacks and other areas hold between them
(assemble.py): a map made of areas already built asks the servers for next to nothing.

To draw the plan up, a few small requests are made without asking (consent.PROBES): the outline of the
arrondissement, the index of LiDAR tiles and each new tile's size, and a count of what IGN maps as
water and railway there, from which bundles are suggested. They are counted at the foot of the plan.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import sys

import yaml

MB = 1024 ** 2
# what the 11th cost: megabytes per km2 (of the bounding box for sources asked by box, of the query's polygon for OpenStreetMap)
RATES = {"paris": 42.0, "bdtopo": 4.0, "wikidata": 0.5, "osm-base": 2.9, "osm-shops": 0.3, "osm-water": 0.3, "osm-extra": 0.5,
         # artworks: none had been asked for when this was written. Overpass's JSON with geometry runs about 1 kB a work
         # (the 22 the base bundle of the 10th caught by chance: 14.5 kB compact, way outlines included); the densest
         # quarters (the Marais, Invader's mosaics) are put at 150 works a km2 of the query's polygon
         "osm-art": 0.15}
ORTHO_TILE, LIDAR_TILE = 18.5 * MB, 130 * MB    # one 500 m aerial image; a LiDAR tile whose size the server would not give
# the files each step leaves under data/raw/areas/<name> (the registers' names are assemble.PARIS): what is missing from these is
# what is left to fetch. A step that fetches something not listed here is stopped by the gate, and the next plan shows it as a line of its own.
WIKIDATA = ["box", "kinds", "details"]
LICENCES = {"ign": "Licence Ouverte 2.0 (IGN)", "paris": "ODbL (Ville de Paris)", "osm": "ODbL (OpenStreetMap contributors)",
            "wikidata": "CC0 (Wikidata)", "panoramax": "CC BY-SA 4.0 (Panoramax contributors)", "apur": "ODbL (Apur)"}


def _size(p) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


def _extent():
    """The ground the downloads have to cover: the build area where it is known, else the outline and 100 m
    round it. None while only OpenStreetMap can say where the outline is."""
    from . import area, grid, rebuild, test_area
    if rebuild.stale():                               # the files on disk are for another outline: plan for the one in the config
        o = test_area.outline_geometry()
        if o is not None:
            return grid.ground_of(o)
    if test_area.OUT_FILE.exists() and area.ORIGIN.exists():
        return grid.build_area()
    o = test_area.outline_geometry()
    if o is None and test_area.OUT_FILE.exists():
        o = test_area.polygon()
    return None if o is None else grid.ground_of(o)


def _lidar_tiles(ext) -> list[dict]:
    """The LiDAR tiles over the extent, with the size of each one not yet on disk."""
    import shapely
    from . import lidar
    from .common import RAW, RAW_AREA, http_get
    f = RAW_AREA / "lidar" / "plan_tiles.json"
    if lidar.TILES.exists():
        ts = [{"url": t["url_npl"]} for t in json.loads(lidar.TILES.read_text())]
    elif f.exists():
        ts = json.loads(f.read_text())
    else:
        x0, y0, x1, y1 = ext.bounds
        r = http_get(lidar.WFS, tag="ign-lidar-index", params={
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": lidar.LAYER, "SRSNAME": "EPSG:2154",
            "BBOX": f"{x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f},EPSG:2154", "OUTPUTFORMAT": "application/json", "COUNT": 100})
        r.raise_for_status()
        ts = [{"url": ft["properties"]["url_npl"]} for ft in r.json()["features"]
              if ft["properties"].get("url_npl") and shapely.geometry.shape(ft["geometry"]).buffer(-1).intersects(ext)]
    for t in ts:
        dest = RAW / "lidar" / t["url"].rsplit("/", 1)[1]
        t["on_disk"] = dest.exists() and dest.stat().st_size > 0
        if not t["on_disk"] and "bytes" not in t:
            h = http_get(t["url"], method="HEAD", tag="ign-lidar-index")
            t["bytes"] = int(h.headers.get("Content-Length") or 0) or int(LIDAR_TILE)
    if not lidar.TILES.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps([{k: v for k, v in t.items() if k != "on_disk"} for t in ts], indent=1))
    return ts


def _hits(layer: str, ext) -> int:
    """How many features IGN has of one kind over the extent: a count, not the features."""
    import re
    from .common import http_get
    x0, y0, x1, y1 = ext.bounds
    r = http_get("https://data.geopf.fr/wfs/ows", tag="ign-probe", params={
        "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": layer, "SRSNAME": "EPSG:2154",
        "BBOX": f"{x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f},EPSG:2154", "RESULTTYPE": "hits"})
    m = re.search(r'numberMatched="(\d+)"', r.text)
    return int(m.group(1)) if r.ok and m else 0


def _town_halls(ext) -> list[str]:
    """The town halls IGN names on the extent (their names only). The question is asked by bounding box, so the
    answer is cut to the extent here: a hall in the box and beyond the outline is not this area's. Nor is a mark
    a hall: IGN keeps the halls of the 1st, 2nd and 4th arrondissements as 25 m2 marks on the one that replaced them."""
    import shapely
    from .common import http_get
    x0, y0, x1, y1 = ext.bounds
    r = http_get("https://data.geopf.fr/wfs/ows", tag="ign-probe", params={
        "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": "BDTOPO_V3:zone_d_activite_ou_d_interet",
        "SRSNAME": "EPSG:2154", "OUTPUTFORMAT": "application/json", "COUNT": 50, "PROPERTYNAME": "toponyme,nature,geometrie",
        "CQL_FILTER": f"nature='Mairie' AND BBOX(geometrie,{x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f},'EPSG:2154')"})
    if not r.ok:
        return []
    return [f["properties"].get("toponyme") or "a town hall" for f in r.json().get("features", [])
            if f.get("geometry") and (g := shapely.geometry.shape(f["geometry"])).intersects(ext) and g.area >= 100.0]


def _suggest(ext) -> list[str]:
    """Bundles the area does not ask for and probably wants, from what IGN maps there."""
    from . import area, osm
    from .common import RAW_AREA
    f = RAW_AREA / "plan_probe.json"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"water": _hits("BDTOPO_V3:surface_hydrographique", ext), "rail": _hits("BDTOPO_V3:troncon_de_voie_ferree", ext)}))
    seen, out = json.loads(f.read_text()), []
    if "halls" not in seen:                           # ("town_halls", in older files: every hall of the bounding box)
        seen["halls"] = _town_halls(ext)
        f.write_text(json.dumps(seen))
    # the landmarks' hand files read by libyaml where it is there (3.9 s of pure-Python parsing for 128 files, twice a run,
    # against 0.6 s; every file of config/ reads the same by both: phase 0c)
    load = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    hand = {str(yaml.load(p.read_text(), Loader=load).get("match")) for p in (area.CONFIG / "landmarks").glob("*.yaml")}
    for name in seen["halls"]:
        if "auto" in area.LANDMARKS and name not in hand:
            out.append(f"IGN names a town hall here ({name}). It will be built from a fit, and the town hall rule will then ask for "
                       f"a hand model of it (config/landmarks/, docs/PIPELINE.md)")
    if seen.get("water") and "water" not in osm.needed():
        out.append(f"IGN maps {seen['water']} stretch(es) of water here: add `osm: {{bundles: [water]}}` to {area.FILE.name} "
                   f"if the water is a canal or a basin (OpenStreetMap often maps those as relations, which the base bundle leaves out)")
    if seen.get("rail"):
        out.append(f"IGN maps {seen['rail']} stretch(es) of railway here; the base bundle already has OpenStreetMap's rails")
    return out


def _footprint_pages(box_km2: float) -> int:
    """Requests still needed for IGN's footprints: they come 1,000 a page, about two pages per km2 of the box in Paris.
    0 when the pages on disk end with a short one (the last)."""
    from . import bdtopo
    from .common import RAW_AREA
    pages = sorted((RAW_AREA / "bdtopo").glob("batiment_*.geojson"))
    if pages and len(json.loads(pages[-1].read_text())["features"]) < bdtopo.PAGE:
        return 0
    return max(2, math.ceil(2.3 * box_km2) - len(pages))


def build() -> dict:
    """The plan for the active area: what is on disk, what is still to fetch."""
    from . import area, consent, district, osm
    from .common import LEDGER, RAW, RAW_AREA
    before = LEDGER.stat().st_size if LEDGER.exists() else 0
    district.load()                                   # the outline of the arrondissement(s): a probe
    ext = _extent()
    from . import rebuild
    rebuild.extent(ext)                               # downloads cut to a smaller outline are set aside and planned again
    from . import assemble
    put = assemble.run(ext)                           # what other areas hold of this ground is not fetched again
    PARIS = assemble.PARIS
    items: list[dict] = []

    def item(tag, source, licence, what, requests, size, on_disk, exact=False):
        items.append({"tag": tag, "source": source, "licence": LICENCES[licence], "what": what, "requests": int(requests),
                      "bytes": int(size), "on_disk": int(on_disk), "exact": exact})

    scope, poly = osm.reach()
    for b in osm.needed():
        f, _ = osm.where(b)
        what = {"base": "streets, squares, green, barriers, stations", "shops": "shops, galleries, restaurants and their names",
                "water": "canals and basins mapped as relations, locks",
                "art": "public artworks: murals, graffiti walls, mosaics, sculptures (tourism=artwork); listed, not yet drawn", "extra": "extra tags: " + ", ".join(area.get("osm.extra") or [])}[b]
        est = RATES[f"osm-{b}"] * poly.area / 1e6 * MB
        item(osm._selectors(b)[2], f"OpenStreetMap, {b} bundle ({'the neighbourhood' if scope == 'area' else 'the whole arrondissement'})",
             "osm", what, 0 if f.exists() else 1, 0 if f.exists() else est, f.stat().st_size if f.exists() else 0)
    notes = []
    if ext is None:
        notes.append("This outline is given by station or street names, which OpenStreetMap has to place: the rest of the plan "
                     "can only be drawn up once the extract above is in. Run the plan again then.")
    else:
        x0, y0, x1, y1 = ext.bounds
        box_km2 = (x1 - x0) * (y1 - y0) / 1e6
        ts = _lidar_tiles(ext)
        new = [t for t in ts if not t["on_disk"]]
        item("ign-lidar", f"IGN LiDAR HD: {len(ts)} tile(s) of 1 km, shared between areas", "ign",
             "ground, building heights, roofs, trees, landmarks", len(new), sum(t["bytes"] for t in new),
             sum((RAW / "lidar" / t["url"].rsplit("/", 1)[1]).stat().st_size for t in ts if t["on_disk"]), exact=True)
        import shapely
        from . import ortho
        from . import shared
        d = shared.folder(ortho.DIR)
        need = [f"{k}_{tx}_{ty}.tif" for tx in range(int(x0 // ortho.TILE) * ortho.TILE, int(x1) + 1, ortho.TILE)
                for ty in range(int(y0 // ortho.TILE) * ortho.TILE, int(y1) + 1, ortho.TILE)
                if ext.intersects(shapely.box(tx, ty, tx + ortho.TILE, ty + ortho.TILE)) for k in ortho.LAYERS]
        miss = [n for n in need if not (d / n).exists()]
        item("ign-ortho", f"IGN aerial images (20 cm, colour and infrared): {len(need)} squares of 500 m, shared between areas", "ign",
             "telling lawn from gravel from paving; never shipped", len(miss), len(miss) * ORTHO_TILE, shared.size(ortho.DIR, need))
        # sources cut to the area's bounding box: what is left is the share of their files not yet on disk
        named = "auto" in area.LANDMARKS
        parts = [("ign-bdtopo", "bdtopo", "IGN BD TOPO: buildings, named places", "ign", "building footprints, which buildings are landmarks", 1.0,
                  [("batiment_000000.geojson", _footprint_pages(box_km2), 0.85)] + ([("zone_d_activite_ou_d_interet.json", 1, 0.1), ("construction_ponctuelle.json", 1, 0.05)] if named else [])),
                 ("paris-opendata", "paris", "City of Paris open data: eighteen registers cut to the area", "paris",
                  "trees, street furniture, lamps, kerbs, terraces, parking, building volumes, quarters, fountains", 2.0,
                  [(n + ".geojson", 1, 1 / len(PARIS)) for n in (["quartiers"] if area.PARTS else PARIS)] + ([] if area.PARTS else [("eclairage_meta.json", 1, 0.0)]))]
        if area.get("statues", True):
            parts.append(("wikidata", "wikidata", "Wikidata: public sculptures with a position", "wikidata", "where statues and busts stand", 1.0,
                          [(n + ".json", 2, 1 / len(WIKIDATA)) for n in WIKIDATA]))
        for tag, sub, source, lic, what, fixed, files in parts:
            est = (RATES[sub] * box_km2 + fixed) * MB
            miss = [(n, r, share) for n, r, share in files if not (RAW_AREA / sub / n).exists() or (n.startswith("batiment") and r)]
            item(tag, source, lic, what, sum(r for _, r, _ in miss), est * sum(share for *_, share in miss) + (0.2 * MB if miss else 0), _size(RAW_AREA / sub))
        if area.get("markets", True):                 # a register of its own: an agreement to the eighteen above does not cover it
            from . import markets
            mf = markets.RAW_FILE
            item(markets.TAG, "City of Paris open data: open-air markets (Marchés découverts), those of the area", "paris",
                 "where street markets stand, on which days and at what hours", 0 if mf.exists() else 1, 0 if mf.exists() else 0.3 * MB,
                 mf.stat().st_size if mf.exists() else 0)
        from . import greens
        if greens.wanted():                           # the register of green spaces: which gardens are railed in, which never shut
            n, size = greens.estimate()
            item(greens.TAG, "City of Paris open data: green spaces (Espaces verts et assimilés), those of the area's box", "paris",
                 "which parks and gardens have a fence round them, and which stay open at night", n, size,
                 greens.RAW_FILE.stat().st_size if greens.RAW_FILE.exists() else 0)
            n, size = greens.estimate_hours()
            item(greens.HOURS_TAG, "City of Paris open data: the green spaces' posted hours (Ilots de fraîcheur - Espaces verts frais), those of the area's box", "paris",
                 "the hours each park and garden is open, day by day, over the running season", n, size,
                 greens.HOURS_FILE.stat().st_size if greens.HOURS_FILE.exists() else 0)
        from . import bdcom
        if bdcom.wanted():                            # the survey of shops: exact, the server is asked how many premises the box holds
            n, size = bdcom.pending()
            item(bdcom.TAG, "Apur BDCOM 2023: the survey of ground-floor shops, those of the area's box", "apur",
                 "shops, galleries and restaurants OpenStreetMap has not got, with their house numbers", n, size, _size(bdcom.DIR), exact=True)
        if area.get("busyness", True):                # the City's counts: how busy each street usually is, hour by hour
            from . import busyness
            for tag, (_, _, name, what, n, rate, fixed) in busyness.SOURCES.items():
                f = busyness.DIR / name
                item(tag, "City of Paris open data: " + {"paris-traffic-arcs": "road sensors, the counted stretches", "paris-traffic-counts": "road sensors, hourly counts",
                                                           "paris-bike-counts": "bicycle counters, hourly counts"}[tag], "paris", what,
                     0 if f.exists() else n, 0 if f.exists() else (rate * box_km2 + fixed) * MB, f.stat().st_size if f.exists() else 0)
        from . import graffiti
        if graffiti.wanted():                         # the City's reports of graffiti (`graffiti: true`): one CSV export per arrondissement
            n, size, have = graffiti.estimate()
            item(graffiti.TAG, "City of Paris open data: Dans Ma Rue, the reports of graffiti, tags and stickers of the area's arrondissement(s)", "paris",
                 "where graffiti comes back, on walls, shutters and street furniture: a density for drawing it", n, size, have)
        from . import fronts
        if "panoramax" in area.AUDITS or fronts.wanted():
            have = _size(RAW_AREA / "panoramax")
            item("panoramax-geoparquet", "Panoramax: street-photo metadata (no photographs)", "panoramax",
                 "choosing the photographs each front is read from" if fronts.wanted() else "the photo-coverage audit",
                 0 if have else 25, 0 if have else 90 * MB, have)
        if "panoramax" in area.AUDITS:
            have = _size(RAW_AREA / "panoramax")
            item("panoramax-search", "Panoramax API", "panoramax", "the photo-coverage audit", 0 if have else 10, 0 if have else MB, 0)
            item("panoramax-api", "Panoramax API", "panoramax", "the photo-coverage audit", 0 if have else 5, 0 if have else MB, 0)
        if fronts.wanted():                            # read by the fronts step, never shipped: exact once the photographs are chosen
            left = fronts.pending()
            n, held, held_bytes = fronts.to_fetch(ext) if left is None else (left, *fronts.on_disk())
            item(fronts.TAG, "Panoramax photographs taken all round, at 2048 px, from the IGN and OpenStreetMap France instances, shared between areas: "
                 + ((f"up to {n} new, {held} taken here are on disk from other areas" if held else f"up to {n}") if left is None
                    else f"{n} chosen and not yet on disk"), "panoramax",
                 "reading each front: brick or stone, the wall's tone, bays, floors; never shipped", n, n * fronts.PHOTO_MB * MB,
                 held_bytes, exact=False)
        if "reference" in area.AUDITS:                 # photographs to look at when the rules are drawn: read by no step, never shipped
            from . import reference
            done = reference.INDEX.exists()
            have = _size(reference.DIR / "photos")
            item(reference.SEARCH_TAG, f"Panoramax catalogue: which street photographs exist at {reference.SPOTS} spots", "panoramax",
                 "choosing reference photographs of dated fronts", 0 if done else reference.SPOTS, 0 if done else reference.SPOTS * 0.7 * MB,
                 _size(reference.DIR / "search"))
            flat = reference.SPOTS * 2
            item(reference.PHOTO_TAG, f"Panoramax photographs, from the IGN and OpenStreetMap France instances: up to {flat} at 2048 px, "
                 f"{reference.ROUND} taken all round at full size", "panoramax", "reference for drawing the fronts of each period; looked at, never shipped",
                 0 if done else 2 * (flat + reference.ROUND), 0 if done else (flat * 0.6 + reference.ROUND * 8) * MB, have)
        notes += _suggest(ext)
    if area.PARTS:
        # a map made of parts (compose.py) measures and draws nothing: of the sources above it reads OpenStreetMap, the
        # City's quarters and counts, and the reference photographs of its review sheet. The rest is its parts' to fetch.
        items[:] = [i for i in items if i["tag"].startswith(("overpass", "paris-traffic", "panoramax-reference")) or i["tag"] in ("paris-bike-counts", "paris-opendata")]
        notes.append(f"This area is a map made of {len(area.PARTS)} parts ({', '.join(area.PARTS)}): each part has its own plan for what it is built from")
    if put.get("runs"):
        n, frm = sum(len(r["files"]) for r in put["runs"]), sorted({a for r in put["runs"] for a in r["from"]})
        notes.append(f"{n} of this area's files were put together from what {' and '.join(frm)} hold on disk, with no request "
                     f"({assemble.RECORD.relative_to(area.ROOT)} lists them)")
    for tag, url in consent.refused().items():       # anything the gate stopped that no line above covers
        if not any(i["tag"] == tag and i["requests"] for i in items):
            item(tag, f"a request the plan had not foreseen ({url.split('?')[0]})", "ign" if "geopf" in url else "paris" if "paris" in url else "osm",
                 "stopped by the gate during a run", 3, 5 * MB, 0)
    probes = []
    if LEDGER.exists():
        with LEDGER.open() as fh:
            fh.seek(before)
            probes = [json.loads(line) for line in fh if line.strip()]
    todo = [i for i in items if i["requests"]]
    agreed, spent = consent.agreed(), consent.spent()
    for i in items:                                   # is what is left of each source inside what was agreed to?
        a, s = agreed.get(i["tag"]), spent.get(i["tag"], {"requests": 0, "bytes": 0})
        i["covered"] = not i["requests"] or (a is not None and s["bytes"] + i["bytes"] <= a["bytes"] * consent.OVER + consent.SLACK_BYTES
                                             and s["requests"] + i["requests"] <= a["requests"] * consent.OVER + consent.SLACK_REQUESTS)
    plan = {"area": area.NAME, "title": area.TITLE, "arrondissements": area.ARRONDISSEMENTS,
            "extent_km2": None if ext is None else round(ext.area / 1e6, 3), "items": items, "notes": notes,
            "requests": sum(i["requests"] for i in todo), "bytes": sum(i["bytes"] for i in todo),
            "on_disk": sum(i["on_disk"] for i in items), "disk_free": shutil.disk_usage(RAW).free,
            "probes": {"requests": len(probes), "bytes": sum(p.get("bytes", 0) for p in probes)},
            "needs_consent": any(not i["covered"] for i in items)}
    plan["fingerprint"] = hashlib.sha1(json.dumps([[i["tag"], i["source"], i["requests"], i["bytes"]] for i in todo]).encode()).hexdigest()[:10]
    (area.INTERIM / "plan.json").write_text(json.dumps(plan, indent=1, ensure_ascii=False))
    return plan


def _mb(n: float) -> str:
    return "-" if not n else f"{n / MB:,.0f} MB" if n >= 10 * MB else f"{n / MB:.1f} MB"


def show(plan: dict) -> None:
    print(f"\nDownload plan for {plan['title']} (area {plan['area']}, arrondissement(s) {plan['arrondissements']}"
          + (f", {plan['extent_km2']} km2 with its 100 m margin)" if plan["extent_km2"] else ")"))
    print(f"{'source':66s} {'requests':>8s} {'to fetch':>10s} {'on disk':>10s}  licence")
    for i in plan["items"]:
        size = _mb(i["bytes"]) if i["exact"] or not i["bytes"] else "~" + _mb(i["bytes"])
        print(f"{i['source'][:66]:66s} {i['requests'] or '-':>8} {size:>10s} {_mb(i['on_disk']):>10s}  {i['licence']}"
              + ("" if i["covered"] else "   <- not yet agreed to"))
        print(f"    for: {i['what']}")
    print(f"{'in all':66s} {plan['requests']:>8d} {'~' + _mb(plan['bytes']) if plan['bytes'] else '-':>10s} {_mb(plan['on_disk']):>10s}")
    print(f"Free space on the disk: {plan['disk_free'] / 1024 ** 3:.0f} GB. Sizes marked ~ are estimates; a source that takes more "
          f"than 1.5 times its estimate stops the run and asks again.")
    if plan["probes"]["requests"]:
        print(f"Drawing up this plan took {plan['probes']['requests']} small request(s), {plan['probes']['bytes'] / 1024:.0f} kB "
              f"(the arrondissement's outline, the LiDAR index and tile sizes, IGN counts).")
    for n in plan["notes"]:
        print("Note: " + n)
    if not plan["requests"]:
        print("Nothing to fetch: everything this area needs is on disk.")
    elif plan["needs_consent"]:
        print(f"Plan {plan['fingerprint']} has not been agreed to. To agree:  uv run python -m pipeline.plan --area {plan['area']} --approve")
    else:
        print(f"Plan {plan['fingerprint']} is covered by what was agreed to earlier.")


def ensure(yes: bool = False) -> None:
    """Before a run: show the plan when something is not covered, and ask. `yes` agrees to it as it stands."""
    from . import consent
    plan = build()
    if not plan["needs_consent"]:
        return
    show(plan)
    if not yes:
        if not sys.stdin.isatty():
            raise SystemExit(3)
        if input("Agree to these downloads? [y/N] ").strip().lower() not in ("y", "yes", "o", "oui"):
            raise SystemExit("not agreed: nothing was fetched")
    a = consent.approve(plan)
    print(f"agreed: plan {a['plan']}, {a['requests']} requests, about {_mb(a['bytes'])}", flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--area" in args:
        i = args.index("--area")
        os.environ["AREA"] = args[i + 1]
        del args[i:i + 2]
    from . import area, consent
    if "--approve" in args:
        f = area.INTERIM / "plan.json"
        if not f.exists():
            raise SystemExit("no plan has been shown yet: run python -m pipeline.plan first")
        shown, now = json.loads(f.read_text()), build()
        if shown["fingerprint"] != now["fingerprint"]:
            show(now)
            raise SystemExit(f"the plan has changed since it was shown (was {shown['fingerprint']}): look at it again, then --approve")
        if not now["needs_consent"]:
            raise SystemExit("nothing to agree to: the plan is covered")
        a = consent.approve(now)
        print(f"agreed: plan {a['plan']}, {a['requests']} requests, about {_mb(a['bytes'])}")
    else:
        show(build())
