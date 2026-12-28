"""An area on ground other areas have already fetched: its files are put together from theirs.

Most downloads are cut to an area: the City's registers, IGN's footprints and named places, Wikidata's
sculptures, the counts, the photograph catalogue are asked for by the area's bounding box, OpenStreetMap by
its outline. A map made of areas already built (the 3rd with the 10th and the 11th) would ask the servers
again for what is on disk under other names. This module spares that. When the ground other areas'
downloads were cut to (their `extent.json`) covers this area's, each file this area lacks is written from
theirs: the same records, each once. Nothing is requested, and nothing of the other areas is changed.

    files kept record by record (GeoJSON, Overpass and SPARQL answers, CSV counts, the catalogue's rows):
        every record of every source, twins dropped: by identifier where the source gives one (IGN's `id`,
        OpenStreetMap's type and id, a photograph's id, a counter and its hour), else when identical
    IGN's footprints: the same, written again in pages as the step reads them
    the reference photographs (audits: [reference]): the sources' spots one after the other, renumbered,
        their photographs and the catalogue's answer at each spot under a second name (a hard link), so the
        review sheet shows them all

Where one source already holds every record (its box takes in the others'), the file is that source's own
under a second name (a hard link), not a copy. A file is put together only when every source has it; one that a source lacks (a bundle only one of them
asked for) stays in the plan. What was put together, from which areas and when, is in `assembled.json`
beside the files, and the plan says so. The sources may have been fetched on different days: a record that
changed in between is taken as the first source has it where it carries an identifier, and is there twice
where it does not (none was, between the areas this was written on).

The plan calls `run` before it counts what is left to fetch.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time

import shapely

from . import area

AREAS = area.RAW / "areas"
RECORD = area.RAW_AREA / "assembled.json"
PARIS = ["arbres", "fountains_wallace", "furniture_bornes", "furniture_concessions", "furniture_eclairage", "furniture_env",
         "furniture_transport", "kerbs_crossings", "kerbs_cycle", "kerbs_islands", "kerbs_medians", "kerbs_mixed", "kerbs_pavements",
         "kerbs_separators", "quartiers", "streetlife_parking", "streetlife_terraces", "volumes_batis"]
# files of features with no identifier: twins are the identical ones
FEATURES = [f"paris/{n}.geojson" for n in PARIS] + ["markets/marches_decouverts.geojson", "busyness/arcs.geojson"]
BY_ID = ["bdtopo/zone_d_activite_ou_d_interet.json", "bdtopo/construction_ponctuelle.json"]      # IGN gives each feature an id
SPARQL = ["wikidata/box.json", "wikidata/kinds.json", "wikidata/details.json"]
COUNTS = {"busyness/traffic.csv": ["iu_ac", "t_1h"], "busyness/bikes.csv": ["id_compteur", "date"]}
SAME = ["paris/eclairage_meta.json"]                # a description of the register, the same for every area


def sources(ext) -> list[str]:
    """The areas whose downloads together cover `ext`, the one that covers most first; [] when they do not."""
    cands = []
    # the files this area set aside when its ground grew are a source like another area's: what they hold is not fetched again
    for f in sorted([*AREAS.glob("*/extent.json"), *AREAS.glob(f"{area.NAME}/superseded_*/extent.json")]):
        name = str(f.parent.relative_to(AREAS))
        if name != area.NAME:
            g = shapely.from_wkt(json.loads(f.read_text())["wkt"])
            if g.intersects(ext):
                cands.append((name, g.buffer(1.0)))
    chosen, left = [], ext
    while cands and left.area > 1.0:
        name, g = max(cands, key=lambda c: c[1].intersection(left).area)
        if g.intersection(left).area < 1.0:
            break
        chosen.append(name)
        left = left.difference(g)
        cands = [c for c in cands if c[0] != name]
    return chosen if left.area <= 1.0 else []


def _twin(record) -> bytes:
    return hashlib.md5(json.dumps(record, sort_keys=True, separators=(",", ":")).encode()).digest()


def _merge(files, records, key=_twin):
    """(the first file's document, every file's records each once, whether the first file had them all)."""
    doc, seen, out, first = None, set(), [], 0
    for f in files:
        j = json.loads(f.read_text())
        for r in records(j):
            k = key(r)
            if k not in seen:
                seen.add(k)
                out.append(r)
        if doc is None:
            doc, first = j, len(out)
    return doc, out, first == len(out)


def _link(src, dest) -> None:
    """The same file under a second name; a copy where the disk cannot link."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        try:
            os.link(src, dest)
        except OSError:
            shutil.copy2(src, dest)


def _write(dest, doc) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    tmp.rename(dest)


def _features(rel, srcs, key=_twin):
    doc, fs, whole = _merge([AREAS / s / rel for s in srcs], lambda j: j["features"], key)
    if whole:
        _link(AREAS / srcs[0] / rel, area.RAW_AREA / rel)
        return len(fs)
    for k in ("totalFeatures", "numberMatched", "numberReturned"):       # a WFS answer counts its features
        if k in doc:
            doc[k] = len(fs)
    doc["features"] = fs
    _write(area.RAW_AREA / rel, doc)
    return len(fs)


def _footprints(srcs):
    """IGN's footprints, kept in pages of 1,000 in the order of their `cleabs`; the last page is a short one."""
    from . import bdtopo
    doc, fs, first = None, {}, 0
    for s in srcs:
        for page in sorted((AREAS / s / "bdtopo").glob("batiment_*.geojson")):
            j = json.loads(page.read_text())
            doc = doc if doc is not None else j
            for f in j["features"]:
                fs.setdefault(f["id"], f)
        first = first or len(fs)
    if first == len(fs):                              # the first source has them all: its own pages
        for page in sorted((AREAS / srcs[0] / "bdtopo").glob("batiment_*.geojson")):
            _link(page, area.RAW_AREA / "bdtopo" / page.name)
        return len(fs)
    rows = sorted(fs.values(), key=lambda f: f["properties"]["cleabs"])
    for start in range(0, len(rows) + 1, bdtopo.PAGE):                  # + 1: a full last page is followed by an empty one
        page = rows[start:start + bdtopo.PAGE]
        _write(area.RAW_AREA / "bdtopo" / f"batiment_{start:06d}.geojson",
               {**doc, "totalFeatures": len(rows), "numberMatched": len(rows), "numberReturned": len(page), "features": page})
    return len(rows)


def _osm(bundle, srcs):
    """One bundle of OpenStreetMap, when the shapes the sources asked for cover the shape this area would ask for."""
    from shapely.geometry import Polygon
    from . import osm
    scope, poly = osm.reach()
    dest, _ = osm.where(bundle)
    if scope != "area" or dest.exists():
        return None
    files, asked = [], []
    for s in srcs:
        reach = AREAS / s / "osm" / "reach.json"
        got = sorted((AREAS / s / "osm").glob(f"{bundle}_*.json"), key=lambda f: f.stat().st_mtime)
        if not reach.exists() or not got:
            return None
        files.append(got[-1])
        asked.append(Polygon(json.loads(reach.read_text())["ring"]))
    if not shapely.union_all(asked).buffer(5.0).covers(poly):
        return None
    doc, els, whole = _merge(files, lambda j: j["elements"], lambda e: (e["type"], e["id"]))
    if whole:
        _link(files[0], dest)
    else:
        doc["elements"] = els
        _write(dest, doc)
    if not osm.REACH_FILE.exists():                   # as the step does after asking: the shape these answers are for
        osm.REACH_FILE.write_text(json.dumps({"ring": [list(c) for c in poly.exterior.coords], "crs": "EPSG:2154",
                                              "note": "the shape this area's Overpass queries were asked for"}))
    return dest, len(els)


def _catalogue(srcs):
    """The photograph catalogue's rows for the area: the sources' rows, each photograph once, kept as one row group."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq
    metas = [json.loads((AREAS / s / "panoramax" / "export_meta.json").read_text()) for s in srcs]
    tables = [pq.read_table(AREAS / s / "panoramax" / f"export_rowgroup_{g}.parquet") for s, m in zip(srcs, metas) for g in m["selected_row_groups"]]
    t = pa.concat_tables(tables)
    _, first = np.unique(np.asarray(t["id"].to_pylist()), return_index=True)
    t = t.take(pa.array(np.sort(first)))
    d = area.RAW_AREA / "panoramax"
    d.mkdir(parents=True, exist_ok=True)
    g = metas[0]["selected_row_groups"][0]
    pq.write_table(t, d / f"export_rowgroup_{g}.parquet")
    (d / "export_meta.json").write_text(json.dumps({**metas[0], "bbox": None, "selected_row_groups": [g], "assembled_from": srcs,
                                                     "last_modified_of_each": [m.get("last_modified") for m in metas]}, indent=2))
    return t.num_rows


def _counts(rel, key, srcs):
    import pandas as pd
    dfs = [pd.read_csv(AREAS / s / rel, sep=";", dtype=str, encoding="utf-8-sig", keep_default_na=False) for s in srcs]
    df = pd.concat(dfs).drop_duplicates(subset=key)
    if len(df) == len(dfs[0].drop_duplicates(subset=key)):
        _link(AREAS / srcs[0] / rel, area.RAW_AREA / rel)
        return len(df)
    (area.RAW_AREA / rel).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(area.RAW_AREA / rel, sep=";", index=False, encoding="utf-8-sig")
    return len(df)


def _reference(srcs):
    """The reference photographs: every source's spots and photographs, the spots numbered on. A spot that a
    source before it already has (the same period within 40 m) is left out with its photographs."""
    out = {"about": None, "spots": [], "photos": [], "skipped": [], "assembled_from": srcs}
    here = area.RAW_AREA / "reference"
    for s in srcs:
        there = AREAS / s / "reference"
        j = json.loads((there / "index.json").read_text())
        out["about"] = out["about"] or j["about"]
        new = {}
        for sp in j["spots"]:
            if any(o["period"] == sp["period"] and (o["x"] - sp["x"]) ** 2 + (o["y"] - sp["y"]) ** 2 < 40.0 ** 2 for o in out["spots"]):
                continue
            new[sp["n"]] = len(out["spots"])
            out["spots"].append({**sp, "n": new[sp["n"]], "from": [s, sp["n"]]})
            found = there / "search" / f"{sp['n']:02d}.json"          # the catalogue's answer at the spot: the review reads it
            if found.exists():
                _link(found, here / "search" / f"{new[sp['n']]:02d}.json")
        name = lambda old, n: f"{new[n]:02d}_{s}_{old.split('_', 1)[1]}"
        for p in j["photos"]:
            if p["spot"] not in new:
                continue
            q = {**p, "spot": new[p["spot"]], "file": name(p["file"], p["spot"])}
            _link(there / "photos" / p["file"], here / "photos" / q["file"])
            if "views" in p:
                q["views"] = [name(v, p["spot"]) for v in p["views"]]
                for a, b in zip(p["views"], q["views"]):
                    _link(there / "views" / a, here / "views" / b)
            out["photos"].append(q)
        out["skipped"] += [{**k, "spot": new[k["spot"]]} if "spot" in k and k["spot"] in new else k for k in j.get("skipped", [])]
    (here / "index.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return len(out["photos"])


def _half_done(index) -> bool:
    """An index put together here before the spots' catalogue answers were brought with it: done again."""
    j = json.loads(index.read_text())
    return bool(j.get("assembled_from")) and not all((index.parent / "search" / f"{sp['n']:02d}.json").exists() for sp in j["spots"])


def run(ext) -> dict:
    """Put together every file this area lacks and other areas hold between them. Returns the record of all that
    was ever put together for it ({} when nothing)."""
    record = json.loads(RECORD.read_text()) if RECORD.exists() else {}
    if ext is None or area.LEGACY:
        return record
    srcs = sources(ext)
    if not srcs:
        return record
    here, made = area.RAW_AREA, {}
    has = lambda rel: all((AREAS / s / rel).exists() for s in srcs)
    for rel in FEATURES:
        if not (here / rel).exists() and has(rel):
            made[rel] = _features(rel, srcs)
    for rel in BY_ID:
        if not (here / rel).exists() and has(rel):
            made[rel] = _features(rel, srcs, key=lambda f: f["id"])
    if not (here / "bdtopo" / "batiment_000000.geojson").exists() and has("bdtopo/batiment_000000.geojson"):
        made["bdtopo/batiment_*.geojson"] = _footprints(srcs)
    for rel in SPARQL:
        if not (here / rel).exists() and has(rel):
            doc, rows, whole = _merge([AREAS / s / rel for s in srcs], lambda j: j["results"]["bindings"])
            if whole:
                _link(AREAS / srcs[0] / rel, here / rel)
            else:
                doc["results"]["bindings"] = rows
                _write(here / rel, doc)
            made[rel] = len(rows)
    for rel, key in COUNTS.items():
        if not (here / rel).exists() and has(rel):
            made[rel] = _counts(rel, key, srcs)
    since = "busyness/since.txt"                      # the day the counts start from: the earliest of the sources'
    if not (here / since).exists() and has(since) and (here / "busyness").exists():
        (here / since).write_text(min((AREAS / s / since).read_text().strip() for s in srcs))
    for rel in SAME:
        if not (here / rel).exists() and has(rel):
            _link(AREAS / srcs[0] / rel, here / rel)
            made[rel] = 1
    from . import osm
    for b in osm.needed():
        if b != "extra":
            got = _osm(b, srcs)
            if got:
                made[str(got[0].relative_to(here))] = got[1]
    if not (here / "panoramax" / "export_meta.json").exists() and has("panoramax/export_meta.json"):
        made["panoramax/export_rowgroup_*.parquet"] = _catalogue(srcs)
    index = here / "reference" / "index.json"
    if "reference" in area.AUDITS and has("reference/index.json") and (not index.exists() or _half_done(index)):
        made["reference/index.json"] = _reference(srcs)
    if index.exists() and json.loads(index.read_text()).get("assembled_from") and not _half_done(index):
        from . import consent, reference              # a search the review was refused for a spot whose answer is now here
        consent.settle([reference.SEARCH_TAG])
    if made:
        record.setdefault("note", "files put together from other areas' downloads on this disk; nothing was requested for them")
        record.setdefault("runs", []).append({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "from": srcs, "files": made})
        RECORD.write_text(json.dumps(record, indent=1))
        print(f"{len(made)} file(s) of {area.NAME} put together from what {' and '.join(srcs)} hold on disk; nothing requested for them", flush=True)
    return record
