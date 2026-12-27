"""What each step of the pipeline made for an area, and what needs a look: one line a step.

    python -m pipeline.report [--area NAME]        the table
    python -m pipeline.report --md                 the same as a Markdown table

It reads what the steps left behind (their outputs and stats files), the record the runner keeps of each
step (run.json: time taken, whether it failed and how) and the consent file (what was downloaded against
what was agreed). It computes nothing and downloads nothing. A step is

    ok        it ran and nothing in its figures asks for attention
    look      it ran; the note says what to look at (a check that failed, a rule not yet met, a figure out of range)
    failed    its last run stopped with an error (the note has it)
    not run   it has left no output (an audit step that is not switched on says so)

The table is also written to <interim>/report.json.
"""
from __future__ import annotations

import json
import sys

OK, LOOK, FAILED, NOT_RUN = "ok", "look", "failed", "not run"


def _json(f):
    return json.loads(f.read_text()) if f.exists() else None


def _n(f) -> int:
    """Rows of a GeoPackage layer, without reading the geometry."""
    import pyogrio
    return int(pyogrio.read_info(f)["features"])


def _mb(n) -> str:
    return f"{n / 1e6:.0f} MB" if n >= 5e6 else f"{n / 1e6:.1f} MB"


def steps() -> list[dict]:
    import numpy as np
    from . import area, consent, osm
    from .common import INTERIM, OUT, RAW_AREA
    from .run import STEPS
    ran = _json(INTERIM / "run.json") or {}
    rows = []

    def row(step, made, status, note):
        rows.append({"step": step, "status": status, "made": made, "note": note})

    def district():
        import geopandas as gpd
        g = gpd.read_file(INTERIM / "district.gpkg")
        return f"outline of arrondissement(s) {area.ARRONDISSEMENTS}, {g.geometry.area.sum() / 1e6:.2f} km2", OK, ""

    def osm_():
        scope = osm.reach()[0]
        got, missing = [], []
        for b in osm.needed():
            f = osm.where(b)[0]
            (got if f.exists() else missing).append(f"{b} {len(json.loads(f.read_text())['elements'])}" if f.exists() else b)
        made = f"bundles (elements): {', '.join(got)}; cut to the {'neighbourhood' if scope == 'area' else 'arrondissement'}"
        return made, (LOOK if missing else OK), (f"not on disk: {', '.join(missing)}" if missing else "")

    def test_area():
        f = _json(OUT / "test_area_facts.json")
        st = [s["name"] for s in f.get("stations", [])]
        return (f"walkable outline {f['area_km2']:.2f} km2; origin {f.get('origin_note', '')}; stations: {', '.join(st) or 'none'}",
                OK if st else LOOK, "" if st else "no métro station inside the outline: the path check has only streets to walk to")

    def bdtopo():
        n = _n(INTERIM / "bdtopo_buildings.gpkg")
        return f"{n} building footprints", (OK if n else LOOK), ("" if n else "no building at all")

    def lidar():
        t = _json(RAW_AREA / "lidar" / "tiles.json") or []
        d = np.load(INTERIM / "dtm.npz")
        meas, faults = float(d["measured"].mean()), int(d["faults"].sum())
        when = sorted({x.get("date_debut_acquisition", "")[:7] for x in t})
        made = f"{len(t)} tile(s), flown {', '.join(when)}; ground model {d['z'].shape[1]} x {d['z'].shape[0]} cells, {meas:.0%} measured"
        return made, OK, f"{faults} ground cell(s) set aside as faults (a slab or a deck classed as ground)" if faults else ""

    def volumes():
        v = _json(INTERIM / "volumes_alignment.json")
        made = f"{v['volumes']} City volumes against {v['bdtopo_polygons']} footprints: {v['share_within_1m']:.0%} of edges within 1 m (median {v['median_m']:.2f} m)"
        return made, (OK if v["share_within_1m"] >= 0.8 else LOOK), ("" if v["share_within_1m"] >= 0.8 else "the two building sources disagree here more than elsewhere")

    def heights():
        h = _json(INTERIM / "heights_stats.json")
        src = h["sources_test_area"]
        n = max(sum(src.values()), 1)
        made = f"{h['buildings_test_area']} buildings in the outline, median {h['median_height_test_area']:.1f} m, tallest {h['max']:.0f} m; height from LiDAR for {(n - src.get('default', 0) - src.get('bdtopo', 0)) / n:.0%}"
        d = src.get("default", 0)
        return made, (OK if d <= 0.05 * n else LOOK), (f"{d} with no measured height stand at the default" if d else "")

    def infill():
        return f"{_n(INTERIM / 'infill.gpkg')} buildings the City's volumes have and BD TOPO has not", OK, ""

    def roofs():
        r, n = _json(INTERIM / "roofs.json"), _n(INTERIM / "buildings.gpkg")
        return f"roof profile for {len(r)} of {n} buildings (the rest stay flat)", OK, ""

    def trees():
        import geopandas as gpd
        t = gpd.read_file(INTERIM / "trees.gpkg", ignore_geometry=True)
        return f"{len(t)} trees ({', '.join(f'{k} {v}' for k, v in t.source.value_counts().items())})", (OK if len(t) else LOOK), ("" if len(t) else "no tree")

    def furniture():
        s = _json(INTERIM / "furniture_stats.json")
        b = s["build_area"]
        top = ", ".join(f"{k} {v}" for k, v in list(b.items())[:5])
        u = s.get("unclassified_objects", {})
        return f"{sum(b.values())} objects ({top}, ...)", OK, (f"{sum(u.values())} objects of the street plan not drawn ({', '.join(u)})" if u else "")

    def groundcover():
        s = _json(INTERIM / "groundcover_stats.json")["area_m2_test_area_before_clipping"]
        by = {}
        for k, v in s.items():
            by[k.split(" ")[0]] = by.get(k.split(" ")[0], 0) + v
        return "in the outline: " + ", ".join(f"{k} {v:.0f} m2" for k, v in sorted(by.items(), key=lambda kv: -kv[1])), OK, ""

    def bridges():
        s = _json(INTERIM / "bridges_stats.json")
        b, w = s["bridges"], s["hand_model_wanted"]
        made = f"{len(b)} bridge(s), {sum(x['over_water'] for x in b)} over open water" + (": " + ", ".join(x["name"] for x in b[:8]) if b else "")
        return made, (LOOK if w else OK), (f"the bridge rule: {len(w)} stand as a plain deck and want a hand model" if w else "")

    def shops():
        s, p = _json(INTERIM / "shops_stats.json"), _json(INTERIM / "shops_placed.json")
        made = f"{s['test_area']['places']} places in the outline ({s['test_area'].get('named', 0)} named)"
        if p:
            made += f"; {p['placed']} fronts drawn, {p['signs']['lettered']} lettered"
        note = f"{p['low_or_short'] + p['no_front'] + p['same_bay']} places found no front of their own" if p else "fronts are placed by the export"
        return made, OK, note

    def streetlife():
        p = _json(INTERIM / "streetlife_placed.json")
        if not p:
            return f"{_n(INTERIM / 'streetlife.gpkg')} terraces and bays read", OK, "placed by the export"
        left = p.get("furniture", {}).get("left_on_carriageway", {})
        posts = sum(v for k, v in left.items() if k in ("bollard", "post", "lamp", "bin"))
        made = f"{p['cars']} cars, {p['bicycles']} bicycles, {p['terraces']} terraces with {p['tables']} tables, {p['stalls']} stalls"
        return made, OK, f"{p['place_does_not_fit']} parking places did not fit; {posts} posts, lamps or bins still stand on the carriageway"

    def statues():
        s = _json(INTERIM / "statues_stats.json")
        made = f"{len(s['statues'])} statue(s), {s['wallace_fountains']} Wallace fountain(s); {s['listed_in_the_box']} works listed"
        return made, OK, (f"{len(s['skipped'])} listed works left out (on a building, or no shape in the registers)" if s["skipped"] else "")

    def landmarks():
        s = _json(INTERIM / "landmarks_stats.json")
        w = s.get("hand_model_wanted", [])           # stats written before the town hall rule have no such list
        made = f"{len(s['modelled'])} modelled ({len(s.get('hand_files_used', []))} from a hand file): " + ", ".join(v["name"] for v in s["modelled"][:8])
        note = "; ".join(filter(None, [f"the town hall rule: {', '.join(w)} wants a hand model" if w else "",
                                       f"{len(s['skipped'])} skipped ({', '.join(v['name'] for v in s['skipped'][:4])})" if s.get("skipped") else ""]))
        return made, (LOOK if w else OK), note

    def export():
        i = _json(OUT / "cells" / "index.json")
        c = i["cells"]
        made = f"{len(c)} cells, {sum(x['triangles'] for x in c):,} triangles, {_mb(sum(x['bytes'] for x in c))}; start {i['start']['note']}"
        return made, OK, ""

    def pathcheck():
        p = _json(OUT / "pathcheck.json")
        inf = [k for k, v in p["walk_m"].items() if v is None or v == float("inf")]
        made = f"{p['reachable_fraction_of_walkable']:.0%} of the open ground reached on foot from the start; {len(p['walk_m']) - len(inf)} of {len(p['walk_m'])} targets reached"
        return made, (OK if p["ok"] else LOOK), ("the check FAILED" + (f": not reached: {', '.join(inf)}" if inf else ": less than half the ground is reachable") if not p["ok"] else "")

    def viewpoints():
        return f"{len(_json(OUT / 'viewpoints.json'))} review viewpoints", OK, ""

    def minimap():
        m = _json(OUT / "minimap.json")
        return f"{len(m['streets'])} street lines, {len(m['stations'])} station(s), {len(m.get('water', []))} water shape(s)", OK, ""

    def quarters():
        q = _json(OUT / "quarters.json")
        return f"{len(q)} quarter(s)", OK, ("" if q else "no quarter lies four fifths inside the area: the menu has no starting points")

    def shade():
        s = _json(OUT / "shade.json")
        return f"shadow map {s['nx']} x {s['ny']}, {len(s.get('trees', []))} trees", OK, ""

    made_by = {"district": (district, INTERIM / "district.gpkg"), "osm": (osm_, None), "test_area": (test_area, OUT / "test_area_facts.json"),
               "bdtopo": (bdtopo, INTERIM / "bdtopo_buildings.gpkg"), "lidar": (lidar, INTERIM / "dtm.npz"),
               "volumes": (volumes, INTERIM / "volumes_alignment.json"), "heights": (heights, INTERIM / "heights_stats.json"),
               "infill": (infill, INTERIM / "infill.gpkg"), "roofs": (roofs, INTERIM / "roofs.json"), "trees": (trees, INTERIM / "trees.gpkg"),
               "furniture": (furniture, INTERIM / "furniture_stats.json"), "groundcover": (groundcover, INTERIM / "groundcover_stats.json"),
               "bridges": (bridges, INTERIM / "bridges_stats.json"), "shops": (shops, INTERIM / "shops_stats.json"),
               "streetlife": (streetlife, INTERIM / "streetlife.gpkg"), "statues": (statues, INTERIM / "statues_stats.json"),
               "landmarks": (landmarks, INTERIM / "landmarks_stats.json"), "export": (export, OUT / "cells" / "index.json"),
               "pathcheck": (pathcheck, OUT / "pathcheck.json"), "viewpoints": (viewpoints, OUT / "viewpoints.json"),
               "minimap": (minimap, OUT / "minimap.json"), "quarters": (quarters, OUT / "quarters.json"), "shade": (shade, OUT / "shade.json")}
    for mod, _, what, audit in STEPS:
        last = ran.get(mod, {})
        if last.get("status") == "failed":
            row(mod, what, FAILED, last.get("error", ""))
        elif mod not in made_by or (made_by[mod][1] is not None and not made_by[mod][1].exists()):
            row(mod, what, NOT_RUN, f"an audit step; switch it on with `audits: [{audit}]`" if audit and audit not in area.AUDITS else "")
        else:
            try:
                row(mod, *made_by[mod][0]())
            except Exception as e:                       # an output this report cannot read is itself worth a look
                row(mod, what, LOOK, f"its output could not be read: {type(e).__name__}: {e}")
        rows[-1]["seconds"] = last.get("seconds")
    agreed = consent.agreed()
    spent = consent.spent()
    downloads = [{"source": tag, "agreed_requests": agreed.get(tag, {}).get("requests", 0), "agreed_bytes": agreed.get(tag, {}).get("bytes", 0),
                  "requests": spent.get(tag, {}).get("requests", 0), "bytes": spent.get(tag, {}).get("bytes", 0)}
                 for tag in sorted(set(agreed) | set(spent))]
    out = {"area": area.NAME, "title": area.TITLE, "steps": rows, "downloads": downloads, "refused": consent.refused()}
    (INTERIM / "report.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def show(rep: dict, md: bool = False) -> None:
    rows = rep["steps"]
    count = {s: sum(r["status"] == s for r in rows) for s in (OK, LOOK, FAILED, NOT_RUN)}
    head = f"{rep['title']} (area {rep['area']}): {count[OK]} steps ok, {count[LOOK]} to look at, {count[FAILED]} failed, {count[NOT_RUN]} not run"
    if md:
        print(f"**{head}**\n\n| Step | Status | What it made | To look at |\n|---|---|---|---|")
        for r in rows:
            print(f"| {r['step']} | {r['status']} | {r['made']} | {r['note']} |")
    else:
        print(head)
        for r in rows:
            t = f"{r['seconds']:6.1f} s" if (r.get("seconds") or 0) >= 0.1 else "        "   # a step that found its output on disk took no time
            print(f"  {r['step']:12s} {r['status']:8s} {t}  {r['made']}")
            if r["note"]:
                print(f"  {'':12s} {'':8s} {'':8s}  -> {r['note']}")
    d = rep["downloads"]
    if d:
        print("\nDownloads, against what was agreed to:" if not md else "\n| Source | Agreed | Downloaded |\n|---|---|---|")
        for x in d:
            a = f"{x['agreed_requests']} requests, {_mb(x['agreed_bytes'])}"
            s = f"{x['requests']} requests, {_mb(x['bytes'])}"
            print(f"| {x['source']} | {a} | {s} |" if md else f"  {x['source']:16s} agreed {a:26s} downloaded {s}")
        ta, ts = sum(x["agreed_bytes"] for x in d), sum(x["bytes"] for x in d)
        print(f"| in all | {_mb(ta)} | {_mb(ts)} |" if md else f"  {'in all':16s} agreed {_mb(ta):26s} downloaded {_mb(ts)}")
    if rep["refused"]:
        print("\nRefused (asked for without an agreement that covers it):", ", ".join(rep["refused"]))


if __name__ == "__main__":
    import os
    args = sys.argv[1:]
    if "--area" in args:
        i = args.index("--area")
        os.environ["AREA"] = args[i + 1]
        del args[i:i + 2]
    show(steps(), md="--md" in args)
