"""What each step of the pipeline made for an area, what it found wrong, and what it did about it.

    python -m pipeline.report [--area NAME]        the table, and the faults under the step that found each
    python -m pipeline.report --md                 the same as a Markdown table
    python -m pipeline.report --html               the same as a page: <area's data folder>/report.html

The runner prints the table and writes the page at the end of every build. The page stands alone (its one
picture, the map of where one can walk, is inside it), so it can be opened from disk or sent to someone.

It reads what the steps left behind (their outputs and stats files), the record the runner keeps of each
step (run.json: time taken, whether it failed and how) and the consent file (what was downloaded against
what was agreed). It computes nothing and downloads nothing. A step is

    ok        it ran and nothing in its figures asks for attention
    look      it ran; the note says what to look at (a check that failed, a rule not yet met, a figure out of range)
    failed    its last run stopped with an error (the note has it)
    not run   it has left no output (an audit step that is not switched on says so)

A fault (issues.py) is `repaired` (the pipeline put it right, and says how), `open` (it needs a person, and
says what to do) or `noted` (a limit of the data, nothing to do here). A step with an open fault is `look`.

The table is also written to <interim>/report.json.
"""
from __future__ import annotations

import base64
import html as html_
import json
import os
import sys
import time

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
    from . import area, consent, issues, osm
    from .common import INTERIM, OUT, RAW_AREA, load_origin
    from .run import STEPS, mine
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

    def water():
        w = _json(INTERIM / "water_stats.json")["stretches"]
        if not w:
            return "no open water in the area", OK, ""
        how = {"water": "measured on the water", "chamber": "measured on a dry floor (a drained lock, an empty basin)", "neighbours": "set between the stretches beside it", "bank": "set under its bank"}
        by = {}
        for x in w:
            by[x["source"]] = by.get(x["source"], 0) + 1
        made = f"{len(w)} stretch(es) of water, {min(x['under_bank_m'] for x in w):.1f} to {max(x['under_bank_m'] for x in w):.1f} m under their banks: " + ", ".join(f"{n} {how.get(k, k)}" for k, n in by.items())
        q = (_json(OUT / "cells" / "index.json") if (OUT / "cells" / "index.json").exists() else {}).get("banks") or {}
        if q.get("lower_quays_m2"):
            made += (f"; the river's banks on two levels: {q['lower_quays_m2'] / 10000:.1f} ha of lower quays, {q['wall_m']} m of quay wall with a parapet "
                     f"({q['wall_mean_m']} m high on average, {q['wall_max_m']} at most)"
                     + (f", of which {q['shore_m']} m where the street stands straight over the water" if q.get("shore_m") else "")
                     + (f"; the walker goes down by the ramps and by {q['stairways']} stairway(s)" if "stairways" in q else "")
                     + (f"; {q['bookstalls']} booksellers' boxes on the parapets, {q['bookstalls_open']} of them open" if q.get("bookstalls") else ""))
            if q.get("gaps_walled"):
                made += f"; {q['gaps_walled']} gap(s) in the quay wall walled ({q['gaps_walled_m']} m)"
        e = _json(OUT / "edges.json") if (OUT / "edges.json").exists() else {}
        found = e.get("found") or []
        if e:
            f_ = e["figures"]
            made += (f"; edges (edges.py): {f_['deck_walls_m']} m of deck walls, {f_['quay_walls_m']} m of quay walls, "
                     f"{f_.get('deck_parapets_drawn_m', 0)} m of parapet drawn on decks by rule, {f_.get('quay_parapets_added_m', 0)} m on quay walls")
        flat = q.get("stairways_level") or {}
        faults = []
        if flat:
            faults.append(f"{len(flat)} stairway(s) not drawn, the ground at their two ends being drawn at one level: " + ", ".join(f"way {w}" for w in list(flat)[:8]))
        if found:
            faults.append(f"{len(found)} stretch(es) where what stops the walker and what is drawn part: "
                          + "; ".join(f"{x['bridge'] or 'a quay street'}, {x['what']}, at {x['at'][0]}, {x['at'][1]}" for x in found[:6]))
        return made, (LOOK if found else OK), "; ".join(faults)

    def railway():
        s = _json(INTERIM / "railway_stats.json")
        if not s["tracks_m"]:
            return "no railway above ground in the area", OK, ""
        made = f"{s['tracks_m'] / 1000:.1f} km of track above ground on {s['land_m2'] / 10000:.1f} ha of railway land, {s['platforms']} platform(s)"
        e = (_json(OUT / "cells" / "index.json") if (OUT / "cells" / "index.json").exists() else {}).get("railway") or {}
        if e:
            made += (f"; drawn: {e['tracks_drawn_m'] / 1000:.1f} km of rails, {e['ballast_m2'] / 10000:.1f} ha of ballast; closed to the walker: {e['closed_m2'] / 10000:.1f} ha, "
                     f"behind {e['fence_m']} m of fence and {e['wall_m']} m of wall")
            if e.get("retaining_m") is not None:
                g = e.get("ground") or {}
                made += (f"; two levels: the track bed on {e.get('zone_m2', 0) / 10000:.1f} ha, {e['retaining_m']} m of retaining wall with a parapet "
                         f"({e.get('retaining_mean_m', 0)} m high on average, {e.get('retaining_max_m', 0)} m at most), {e.get('mouths', 0)} mouth(s) where tracks run in under a street, "
                         f"{e.get('under_streets_m', 0) / 1000:.1f} km of track under streets and buildings not drawn, {e.get('shut_m2', 0)} m2 of decks and yards at street level closed")
                if g:
                    made += f"; {g.get('beyond_land_m2', 0)} m2 of the cutting lie beyond the land the map gives the railway"
        return made, OK, ""

    def bridges():
        from . import bridges as bridges_
        bridges_.load()                                   # which bridges have a hand file is looked up afresh
        s = _json(INTERIM / "bridges_stats.json")
        b, w = s["bridges"], s["hand_model_wanted"]
        ruled = [x for x in b if not x.get("left")]
        left = [x for x in b if x.get("left") and (x.get("outline") or x.get("over"))]
        drafts = [x for x in ruled if x.get("draft") and not x.get("part_of")]
        made = (f"{len(b)} bridge(s), {sum(x['over_water'] for x in b)} over open water; the rule holds for {len(ruled)}, "
                f"{sum(bool(x.get('hand_file')) for x in ruled)} with a hand model" + (f" ({len(drafts)} still a draft)" if drafts else "")
                + (f"; {len(left)} left a plain deck for a stated reason" if left else ""))
        if w:
            return made, FAILED, f"the bridge rule is broken: {len(w)} without a hand model ({', '.join(w[:6])})"
        return made, (LOOK if drafts else OK), (f"{len(drafts)} bridge model(s) are drafts from the survey and wait to be looked at" if drafts else "")

    def shops():
        s, p = _json(INTERIM / "shops_stats.json"), _json(INTERIM / "shops_placed.json")
        made = f"{s['test_area']['places']} places in the outline ({s['test_area'].get('named', 0)} named)"
        if s.get("survey"):
            v = s["survey"]
            made += (f"; of the {v['premises']} premises of the city's survey of shops (Apur, 2023) on this ground, {v['same_as_osm']} are places OpenStreetMap has, "
                     f"{v['added']} were added, {v['held_back'] + v['second_doors']} held back as probably the same shop under another name")
        if p:
            made += f"; {p['placed']} fronts drawn, {p['signs']['lettered']} lettered"
            if p.get("under_arcades"):
                made += f" ({p['under_arcades']} of them under the arcades of a hand model, on the wall at the back of its galleries)"
            if "trade_osm" in p:
                made += (f"; {p['trade_osm'] + p['trade_bdcom']} fronts by trade "
                         f"({p['trade_osm']} from OpenStreetMap, {p['trade_bdcom']} from Apur)")
            if p.get("blinds"):
                made += f"; {p['blinds']['out']} blinds ({p['blinds']['round_a_corner']} round a corner), {p['plaques']['placed']} street plaques at {p['plaques']['corners']} corners"
        note = f"{p['low_or_short'] + p['no_front'] + p['same_bay'] + p.get('at_a_door', 0)} places found no front of their own" if p else "fronts are placed by the export"
        return made, OK, note

    def eras():
        s = _json(INTERIM / "eras_stats.json")
        a = s["assumed"]
        made = (f"{s['buildings']} buildings: {s['dated']} dated, {a['wing']} by a shared wall, {a['street']} by their street, {a['area']} by the area; "
                + ", ".join(f"{n.replace('_', ' ')} {v['dated'] + v['assumed']}" for n, v in s["by_period"].items()))
        return made, OK, ""

    def reference():
        from .reference import INDEX
        s = _json(INDEX)
        made = (f"{len(s['photos'])} photograph(s) at {len(s['spots'])} spot(s): "
                + ", ".join(f"{n} of period {p}" for p in sorted({q['period'] for q in s['spots']}) for n in [sum(q['period'] == p for q in s['spots'])]))
        return made, OK, (f"{len(s['skipped'])} skipped" if s["skipped"] else "")

    def fronts():
        s = _json(INTERIM / "fronts_stats.json")
        r, n = s["read"], s["buildings_read"]
        made = (f"{s['photographs']} photographs taken all round ({s['megabytes']} MB, of {s['round_photographs_in_the_catalogue']} in the catalogue; "
                + (f"{s['on_disk_already']} were on disk from other areas; " if s.get("on_disk_already") else "") +
                f"allowance {s['allowance']}{' new ones' if s.get('on_disk_already') else ''}); of {s['buildings_before_a_camera']} buildings standing before a camera {s['buildings_with_a_view']} have a clear view and {n} were read: brick or not {r['brick']} "
                f"(brick {s['brick']['yes']}), wash {r['k']}, bays {r['bay']}; the others keep their period's variant by lot")
        lost = sum(s["views_unread"].values())
        return made, OK, (f"{lost} of {s['views']} views showed too little wall (leaves, sky, night)" if lost else "")

    def review():
        from . import review as rv
        vs = rv.views()
        stamps = rv.stamps(vs)
        st, now = _json(rv.STATE), rv.period_stamps(vs, stamps)
        if st.get("of") != rv.stamp(vs, stamps) or st.get("stamps") != stamps:
            return f"a sheet of {st['views']} pairs, made before the rules or what its pictures show last changed", LOOK, "run the step again: python -m pipeline.review"
        d = {p: rv._state(p, now) for p in st["periods"]}
        made = f"{st['views']} pairs of photograph and viewer for {len(d)} period(s)" + (f" ({st['taken']} taken again at the last run)" if "taken" in st else "") + ": " + ", ".join(
            f"period {p} {v['verdict'] if v else 'waits for a decision'}" for p, v in d.items()) + f"; the sheet: {rv.SHEET}"
        return made, (OK if all(v and v["verdict"] == "accepted" for v in d.values()) else LOOK), ""

    def hours():
        s, o = _json(INTERIM / "hours_stats.json"), (_json(OUT / "hours.json") if (OUT / "hours.json").exists() else None)
        made = (f"{s['places']} places: {s['with_hours']} with their own hours, {s['assumed']} take those of another of their kind"
                + (f" ({s['from_typical']} a typical table)" if s["from_typical"] else "") + f", {s['vacant']} vacant; {s['tables']} timetables")
        if o:
            c = o["counts"]
            made += (f"; {c['fronts']} fronts open and shut by the clock, {c['terraces_with_a_place'] + c['terraces_alone']} terraces "
                     f"({c['terraces_alone']} with no place near), {c['displays_with_a_place'] + c['displays_alone']} pavement displays")
        return made, OK, (f"{s['unreadable']} opening_hours values could not be read" if s["unreadable"] else "")

    def streetlife():
        p = _json(INTERIM / "streetlife_placed.json")
        if not p:
            return f"{_n(INTERIM / 'streetlife.gpkg')} terraces and bays read", OK, "placed by the export"
        left = p.get("furniture", {}).get("left_on_carriageway", {})
        posts = sum(v for k, v in left.items() if k in ("bollard", "post", "lamp", "bin"))
        made = f"{p['cars']} cars, {p['bicycles']} bicycles, {p['terraces']} terraces with {p['tables']} tables, {p['stalls']} stalls"
        if p.get("under_galleries"):
            made += f"; {p['under_galleries']} of the terraces under the arcades of a hand model, for places OpenStreetMap gives seats outside"
        return made, OK, f"{p['place_does_not_fit']} parking places did not fit; {posts} posts, lamps or bins still stand on the carriageway"

    def statues():
        s = _json(INTERIM / "statues_stats.json")
        made = f"{len(s['statues'])} statue(s), {s['wallace_fountains']} Wallace fountain(s); {s['listed_in_the_box']} works listed"
        return made, OK, (f"{len(s['skipped'])} listed works left out (on a building, or no shape in the registers)" if s["skipped"] else "")

    def landmarks():
        s = _json(INTERIM / "landmarks_stats.json")
        w = s.get("hand_model_wanted", [])           # stats written before the town hall rule have no such list
        made = f"{len(s['modelled'])} modelled ({len(s.get('hand_files_used', []))} from a hand file): " + ", ".join(v["name"] for v in s["modelled"][:8])
        st = s.get("station_model_wanted", [])
        note = "; ".join(filter(None, [f"the town hall rule: {', '.join(w)} wants a hand model" if w else "",
                                       f"the station rule: {', '.join(st)} wants a hand model" if st else "",
                                       f"{len(s['skipped'])} skipped ({', '.join(v['name'] for v in s['skipped'][:4])})" if s.get("skipped") else ""]))
        return made, (LOOK if w or st else OK), note

    def artworks():
        s = _json(INTERIM / "artworks.json")["stats"]
        if not s["asked"]:
            return "the area does not ask for the art bundle (`osm: {bundles: [art]}`): nothing listed", OK, ""
        made = (f"{s['listed']} work(s) of OpenStreetMap listed, nothing drawn yet: " + ", ".join(f"{n} {k}" for k, n in s["by_kind"].items())
                + f"; {s['wall_found']} of {s['wall_works']} wall work(s) on a building wall; {s['with_wikidata']} with a wikidata tag")
        note = "; ".join(f"{n} left out ({why})" for why, n in s["dropped"].items() if why != "beyond the build area")
        return made, OK, note

    def graffiti():
        from . import graffiti as g
        s = _json(g.STATS)
        if not g.wanted():
            return "the area does not ask for the City's reports of graffiti (`graffiti: true`)", OK, ""
        if s is None:
            return "no reports read yet", NOT_RUN, ""
        b = s["by_support"]
        made = (f"{s['kept']:,} report(s) of {s['read']:,} read ({', '.join(map(str, s['years']))}) at {s['places']:,} place(s): {b['wall']:,} on walls, "
                f"{b['shutter']:,} on shutters, {b['furniture']:,} on street furniture; reports of graffiti cleaned off, not a census")
        return made, OK, "; ".join(f"{n:,} left out ({why})" for why, n in s["left_by_reason"].items())

    def export():
        i = _json(OUT / "cells" / "index.json")
        c = i["cells"]
        made = f"{len(c)} cells, {sum(x['triangles'] for x in c):,} triangles, {_mb(sum(x['bytes'] for x in c))}; start {i['start']['note']}"
        lb_file = area.ROOT / "data" / "store" / area.NAME / "last_build.json"
        lb = _json(lb_file) if lb_file.exists() else {}
        mf = _json(OUT / "sides" / "_made_from.json") if (OUT / "sides" / "_made_from.json").exists() else {}
        whole = os.environ.get("OLD_EXPORT", "") not in ("", "0")
        if lb and not (whole and mf and mf.get("at", "") > lb.get("at", "")):   # the last build through the store (make/cells.py)
            last = lb.get("last_run") or {}
            by = {}
            for x in lb.get("made", []):
                by[x[0]] = by.get(x[0], 0) + 1
            wr = (lb.get("published") or {}).get("written", [])
            made += (f"; the last build through the store ({lb.get('at', '?')}, {lb.get('total_s', '?')} s): {len(lb.get('made', []))} part(s) made"
                     + (f" ({', '.join(f'{k} {v}' for k, v in sorted(by.items(), key=lambda kv: -kv[1]))})" if by else "")
                     + f", {len(lb.get('back', []))} found in an older trace, {len(lb.get('same', []))} made again unchanged, {lb.get('fresh_count', 0)} unchanged and not made; "
                     f"{len(wr)} file(s) of {lb.get('cells', '?')} cells written")
            if last.get("nothing_to_do"):
                made += f"; the run of {last['at']} had nothing to do"
        elif mf:                                          # the switch's path (OLD_EXPORT=1): what its last export made again
            made += (f"; the last whole-cell export made {mf['made']} of them" + (f" ({mf['why']})" if mf.get("why") else ", the others kept by their fingerprint")
                     + ("; the others not checked yet (--cells or --at)" if mf.get("unchecked") else ""))
        st = i.get("storeys") or {}
        if st.get("from_the_register"):
            made += f"; floors from IGN's count of levels on {st['from_the_register']} buildings, by the rule of their period on {st['by_rule']}"
        g = i.get("streets_sheet") or {}
        if g:
            made += (f"; every street drawn from the ground returns on its own axis ({g.get('streets_m', 0) / 1000:.1f} km): the ground model was off by more than "
                     f"0.3 m on {g.get('off_m2', 0)} m2 of them, {g.get('worst_m', 0)} m at worst, and {g.get('redrawn_m2', 0) / 10000:.1f} ha of ground were drawn again")
        return made, OK, ""

    def compose():
        c = _json(INTERIM / "compose.json")
        s = c["seams"]
        made = (f"{c['cells']} cells, {c['triangles']:,} triangles, {_mb(c['bytes'])}, each taken from the arrondissement that owns it: "
                + ", ".join(f"{n} {p['cells_taken']} of the {p['cells_made']} it made" for n, p in c["parts"].items())
                + f"; {c['new_or_changed']} new or changed since the map was last put together; {c['markets']} market(s); "
                f"{s['edges']} cell edges where two arrondissements meet, their grounds {s['mean_m'] * 100:.1f} cm apart on average and {s['max_m'] * 100:.0f} cm at most")
        if c.get("path") == "store":                      # put together through the parts' stores (make/map.py)
            made += f"; put together through the parts' stores: {c.get('taken_again', 0)} cell(s) taken again" + (
                f", {', '.join(c['exported_again'])} built again first" if c.get("exported_again") else "")
        note = "each part has its own report: " + ", ".join(f"python -m pipeline.report --area {n}" for n in c["parts"])
        return made, OK, note

    def pathcheck():
        p = _json(OUT / "pathcheck.json")
        inf = [k for k, v in p["walk_m"].items() if v is None or v == float("inf")]
        made = f"{p['reachable_fraction_of_walkable']:.0%} of the open ground reached on foot from the start; {len(p['walk_m']) - len(inf)} of {len(p['walk_m'])} targets reached"
        if p.get("bridges"):
            made += f"; {sum(p['bridges'].values())} of {len(p['bridges'])} bridges crossed"
        if p.get("stairs"):
            made += f"; {sum(p['stairs'].values())} of {len(p['stairs'])} quay stairways walked"
        if (p.get("quays") or {}).get("m2"):
            made += f"; {p['quays']['reached_m2'] / max(p['quays']['m2'], 1):.0%} of the lower quays reached"
        return made, (OK if p["ok"] else LOOK), ("the check FAILED" + (f": not reached: {', '.join(inf)}" if inf else ": less than half the ground is reachable") if not p["ok"] else "")

    def viewpoints():
        return f"{len(_json(OUT / 'viewpoints.json'))} review viewpoints", OK, ""

    def minimap():
        m = _json(OUT / "minimap.json")
        return f"{len(m['streets'])} street lines, {len(m['stations'])} station(s), {len(m.get('water', []))} water shape(s)", OK, ""

    def transit():
        m = _json(OUT / "metro.json")
        if not m["stations"]:
            return "no métro station in the area", OK, ""
        made = f"{len(m['stations'])} station(s) on {len(m['lines'])} line(s): " + "; ".join(f"{ln['ref']}: {len(ln['stations'])}" for ln in m["lines"])
        return made, OK, ""

    def markets():
        s = _json(OUT / "markets_stats.json")
        if not s["listed"]:
            return "no open-air market on the area's ground", OK, ""
        made = f"{len(s['drawn'])} market(s), {sum(m['bays'] for m in s['drawn'])} stall bays: " + "; ".join(
            f"{m['name'].removeprefix('Marché ')} {m['front_m']} m" + (f" of {m['register_m']}" if m["register_m"] else "") for m in s["drawn"])
        return made, OK, "; ".join(f"{m['name']} not drawn: {m['why']}" for m in s["left_out"])

    def busyness():
        s = _json(OUT / "busyness_stats.json")
        if not s["arcs"] and not s["bikes"]:
            return "no counted street or bicycle counter in the area", OK, ""
        made = (f"the usual week of {s['arcs']} counted stretch(es), {s['km']} km of street, and {s['bikes']} bicycle counter(s), from {s['weeks']} weeks of the City's counts"
                + (f"; busiest {s['busiest']['name']}, {s['busiest']['cars_an_hour']} cars an hour" if s.get("busiest") else ""))
        return made, OK, ""

    def life():
        s = _json(OUT / "life" / "stats.json")
        made = (f"{s['lanes_km']} km of lanes ({s['counted']} of {s['lanes']} with a counted flow), {s['paths_km']} km of pavement paths with {s['crossings']} crossings; "
                f"{len(s['bus_lines'])} bus line(s) on {s['bus_km']} km, halting at {s['bus_stops']} of {s['bus_stops_listed']} stops")
        if "seats" in s:
            made += f"; {s['seats']} seats ({s['bench_seats']} on benches), {s['bells']} bell towers"
        note = "; ".join(x for x in (f"{s['dead_end_km']} km of lanes end at a dead end or at the area's edge: a car that reaches one is taken away there" if s["dead_end_km"] else "",
                                     f"{s['through_walls_km']} km of mapped paths not walked: they run through a building of the model" if s["through_walls_km"] else "",
                                     f"{s['bus_stops_listed'] - s['bus_stops']} bus stop(s) with no lane of their line beside them" if s["bus_stops_listed"] > s["bus_stops"] else "") if x)
        return made, OK, note

    def parks():
        s = _json(INTERIM / "parks_stats.json")
        if not s["parks"]:
            return "no park or garden to fence in the area", OK, ""
        a = s.get("audit") or {}
        made = (f"{s['parks']} park(s) and garden(s) railed in: {s['fence_m']} m of fence, {s['gates']} gate(s), {s['hedge_m2']} m2 of hedge; "
                + (f"{a['hours_posted']} on the hours the City posts for the season, {a['hours_by_rule']} on its usual hours by rule" if a.get("hours_posted")
                   else "open from 8 (9 at the weekend) until an hour that follows the sun, by rule") + (f"; {len(s['always'])} open day and night" if s["always"] else ""))
        r = s.get("register")
        if r:
            made += (f"; the City's register of green spaces speaks of {r['gardens_it_speaks_of']} of them and fences {r['fenced_by_its_word']}"
                     + (f", {len(r['outlined_by_it_alone'])} on its own outline ({', '.join(r['outlined_by_it_alone'][:4])})" if r["outlined_by_it_alone"] else "")
                     + (f"; {r['low_railings']} behind the low railing of a promenade, with the shrubs the LiDAR has" if r["low_railings"] else ""))
        if a:
            made += (f". Checked against the register's {a['register_gardens']} public gardens: {len(a['fenced_on_its_word'])} fenced on its word where the map has no fence, "
                     f"{len(a['left_open_on_its_word'])} left open on its word, {len(a['not_on_the_map'])} it has that the map does not draw as gardens, "
                     f"{len(a['not_in_the_register'])} fenced that it does not know")
        note = "; ".join(x for x in (f"{len(s['left_open'])} left open (no fence, by the register or the map, or walled in)" if s["left_open"] else "",
                                     f"{len(s['gate_by_rule'])} with gates set by rule, to look at in the photographs: " + ", ".join(s["gate_by_rule"][:8]) if s["gate_by_rule"] else "",
                                     "not in the register: " + ", ".join(a["not_in_the_register"][:8]) if a.get("not_in_the_register") else "") if x)
        return made, OK, note

    def stairs():
        s = _json(INTERIM / "stairs_stats.json")
        if not (s["stairways"] or s["missing"] or s["left"] or s["ruled_out"]):
            return "no lower quay in the area, or no stairway down to one", OK, ""
        made = f"{s['stairways']} stairway(s) of the lower quays from their entries in config/stairs.yaml"
        note = "; ".join(x for x in (f"{len(s['drafts'])} still drafts, to look at" if s["drafts"] else "",
                                     f"{len(s['missing'])} with no entry, not drawn" if s["missing"] else "",
                                     f"{len(s['left']) + len(s['ruled_out'])} left out (by hand or by rule)" if s["left"] or s["ruled_out"] else "") if x)
        return made, LOOK if s["drafts"] or s["missing"] else OK, note

    def boats():
        s = _json(INTERIM / "boats_stats.json")["boats"]
        names = {"pier": "floating pier(s)", "peniche": "barge(s)", "barque": "barque(s)", "cruiser": "cabin cruiser(s)", "sail": "sailing boat(s)"}
        if not s:
            return "no port or pier mapped on the area's water", OK, ""
        return "moored by rule where OpenStreetMap maps a port or a pier: " + ", ".join(f"{n} {names.get(k, k)}" for k, n in sorted(s.items(), key=lambda x: -x[1])), OK, ""

    def playgrounds():
        s = _json(INTERIM / "playgrounds_stats.json")
        if not s["grounds"]:
            return "no playground or games ground mapped in the area", OK, ""
        names = {"rider": "spring riders", "slide": "slides", "swing": "swings", "frame": "climbing frames", "seesaw": "seesaws", "roundabout": "roundabouts",
                 "sandpit": "sandpits", "boules": "boules grounds", "basket": "basketball hoops", "ping": "table-tennis tables", "goal": "goals", "bars": "pull-up frames"}
        made = (f"{s['playgrounds']} playground(s) and {s['grounds'] - s['playgrounds']} games ground(s) of OpenStreetMap furnished by rule: "
                + ", ".join(f"{n} {names.get(k, k)}" for k, n in sorted(s["pieces"].items(), key=lambda x: -x[1])))
        return made, OK, (f"{len(s['no_room'])} with no room for a piece" if s["no_room"] else "")

    def quarters():
        q = _json(OUT / "quarters.json")
        return f"{len(q)} quarter(s)", OK, ("" if q else "no quarter lies four fifths inside the area: the menu has no starting points")

    def doors():
        s = _json(OUT / "doors_stats.json")
        made = (f"{s['set']} street door(s) drawn by hand set into their walls, of {s['here']} that config/doors.yaml lists in the area"
                if s["here"] else "no door of config/doors.yaml lies in the area")
        if s.get("open"):
            made += f" ({s['open']} gate(s) standing open onto a passage cut through)"
        if s.get("houses") or s.get("entresols"):
            made += f"; from config/houses.yaml {s.get('houses', 0)} timber-framed front(s) and {s.get('entresols', 0)} entresol row(s)"
        return made, OK, ""

    def shopfronts():
        s = _json(OUT / "shopfronts_stats.json")
        if not s["here"]:
            return "no front of config/shopfronts.yaml lies in the area", OK, ""
        note = "; ".join(x for x in (f"no such place in the shops step: {', '.join(s['lost'])}" if s["lost"] else "",
                                     "not drawn: " + ", ".join(f"{k} ({s.get('why_not_drawn', {}).get(k, 'no wall found')})" for k in s["not_drawn"]) if s["not_drawn"] else "",
                                     f"described, tied to no place yet: {', '.join(s.get('untied', []))}" if s.get("untied") else "") if x)
        return (f"{len(s['drawn'])} shop front(s) drawn by hand in place of the rule's, of {s['here']} that config/shopfronts.yaml lists in the area"
                + (f": {', '.join(s['drawn'])}" if len(s["drawn"]) <= 12 else "")), LOOK if note else OK, note

    def graffiti_rule():
        s = _json(OUT / "graffiti_rule_stats.json")
        k = s["kinds"]
        made = (f"{sum(k.values())} graffiti by rule ({', '.join(f'{v} {n}' for n, v in k.items())}), "
                f"{sum(s['triangles'].values())} triangles; density from {s['density']}, volume {s['volume']}")
        sp = [x for x in s.get("spots", []) if x.get("placed")]
        if sp:
            made += "; spots: " + ", ".join(f"{x['name']} ({x['items']})" for x in sp)
        lost = [x["name"] for x in s.get("spots", []) if not x.get("placed")]
        return made, LOOK if lost else OK, (f"spot(s) with no wall: {', '.join(lost)}" if lost else "")

    def shade():
        s = _json(OUT / "shade.json")
        return f"shadow map {s['nx']} x {s['ny']}, {len(s.get('trees', []))} trees", OK, ""

    made_by = {"district": (district, INTERIM / "district.gpkg"), "osm": (osm_, None), "test_area": (test_area, OUT / "test_area_facts.json"),
               "bdtopo": (bdtopo, INTERIM / "bdtopo_buildings.gpkg"), "lidar": (lidar, INTERIM / "dtm.npz"),
               "volumes": (volumes, INTERIM / "volumes_alignment.json"), "heights": (heights, INTERIM / "heights_stats.json"),
               "infill": (infill, INTERIM / "infill.gpkg"), "roofs": (roofs, INTERIM / "roofs.json"), "trees": (trees, INTERIM / "trees.gpkg"),
               "furniture": (furniture, INTERIM / "furniture_stats.json"), "groundcover": (groundcover, INTERIM / "groundcover_stats.json"),
               "parks": (parks, INTERIM / "parks_stats.json"), "playgrounds": (playgrounds, INTERIM / "playgrounds_stats.json"), "stairs": (stairs, INTERIM / "stairs_stats.json"), "boats": (boats, INTERIM / "boats_stats.json"), "water": (water, INTERIM / "water_stats.json"), "railway": (railway, INTERIM / "railway_stats.json"),
               "bridges": (bridges, INTERIM / "bridges_stats.json"), "shops": (shops, INTERIM / "shops_stats.json"), "hours": (hours, INTERIM / "hours_stats.json"), "eras": (eras, INTERIM / "eras_stats.json"), "fronts": (fronts, INTERIM / "fronts_stats.json"), "reference": (reference, area.RAW_AREA / "reference" / "index.json"),
               "streetlife": (streetlife, INTERIM / "streetlife.gpkg"), "statues": (statues, INTERIM / "statues_stats.json"),
               "landmarks": (landmarks, INTERIM / "landmarks_stats.json"), "artworks": (artworks, INTERIM / "artworks.json"), "graffiti": (graffiti, None), "export": (export, OUT / "cells" / "index.json"),
               "compose": (compose, INTERIM / "compose.json"),
               "pathcheck": (pathcheck, OUT / "pathcheck.json"), "viewpoints": (viewpoints, OUT / "viewpoints.json"),
               "minimap": (minimap, OUT / "minimap.json"), "transit": (transit, OUT / "metro.json"),
               "markets": (markets, OUT / "markets.json"), "busyness": (busyness, OUT / "busyness_stats.json"), "life": (life, OUT / "life" / "stats.json"), "quarters": (quarters, OUT / "quarters.json"), "doors": (doors, OUT / "doors.json"), "shopfronts": (shopfronts, OUT / "shopfronts_stats.json"), "graffiti_rule": (graffiti_rule, OUT / "graffiti_rule_stats.json"), "shade": (shade, OUT / "shade.json"),
               "review": (review, area.RAW_AREA / "reference" / "review" / "sheet.json")}
    for mod, _, what, audit in STEPS:
        if not mine(mod):                                 # a map of parts has the rows of its own steps; each part has its own report
            continue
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
        rows[-1]["what"] = what
    # the faults each step found (issues.py), with the place in the viewer's metres
    ox, oy = load_origin() if (INTERIM / "issues.json").exists() and (area.ROOT / "config").exists() and _origin_known() else (0.0, 0.0)
    found = [{**r, **({"at_m": [round(r["where"][0] - ox), round(r["where"][1] - oy)]} if r.get("where") else {})} for r in issues.load()]
    known = {r["step"] for r in rows}
    for r in rows:
        r["issues"] = [f for f in found if f["step"] == r["step"]]
        if r["status"] == OK and any(f["state"] == "open" for f in r["issues"]):
            r["status"] = LOOK
    agreed = consent.agreed()
    spent = consent.spent()
    downloads = [{"source": tag, "agreed_requests": agreed.get(tag, {}).get("requests", 0), "agreed_bytes": agreed.get(tag, {}).get("bytes", 0),
                  "requests": spent.get(tag, {}).get("requests", 0), "bytes": spent.get(tag, {}).get("bytes", 0)}
                 for tag in sorted(set(agreed) | set(spent))]
    walked = _json(OUT / "pathcheck.json") or {}
    out = {"area": area.NAME, "title": area.TITLE, "at": time.strftime("%Y-%m-%d %H:%M"), "steps": rows, "downloads": downloads, "refused": consent.refused(),
           "run": [f for f in found if f["step"] not in known], "bridges_crossed": walked.get("bridges", {}),
           "walk_picture": str(INTERIM / "walk.png") if (INTERIM / "walk.png").exists() else None, "page": str(INTERIM.parent / "report.html")}
    (INTERIM / "report.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def _origin_known() -> bool:
    try:
        from .common import load_origin
        load_origin()
        return True
    except Exception:
        return False


def _all(rep: dict) -> list[dict]:
    return [f for r in rep["steps"] for f in r.get("issues", [])] + rep.get("run", [])


def _fault(f: dict) -> str:
    """One fault as a line: what, what was done or is to do, where."""
    then = f.get("fixed") or f.get("todo") or ""
    at = f" [at {f['at_m'][0]} m east, {f['at_m'][1]} m north]" if f.get("at_m") else ""
    return f"{f['what']}{' -> ' + then if then else ''}{at}"


def _head(rep: dict) -> tuple[str, str]:
    rows, faults = rep["steps"], _all(rep)
    count = {s: sum(r["status"] == s for r in rows) for s in (OK, LOOK, FAILED, NOT_RUN)}
    n = {s: sum(f["state"] == s for f in faults) for s in ("repaired", "open", "noted")}
    return (f"{rep['title']} (area {rep['area']}): {count[OK]} steps ok, {count[LOOK]} to look at, {count[FAILED]} failed, {count[NOT_RUN]} not run",
            f"{len(faults)} fault(s) found: {n['repaired']} repaired by the pipeline, {n['open']} open, {n['noted']} noted")


def show(rep: dict, md: bool = False) -> None:
    rows = rep["steps"]
    head, faults = _head(rep)
    if md:
        print(f"**{head}**  \n{faults}\n\n| Step | Status | What it made | To look at |\n|---|---|---|---|")
        for r in rows:
            notes = [r["note"]] if r["note"] else []
            notes += [f"{f['state']}: {_fault(f)}" for f in r.get("issues", [])]
            print(f"| {r['step']} | {r['status']} | {r['made']} | {'<br>'.join(notes)} |")
    else:
        print(head)
        print(faults)
        for r in rows:
            t = f"{r['seconds']:6.1f} s" if (r.get("seconds") or 0) >= 0.1 else "        "   # a step that found its output on disk took no time
            print(f"  {r['step']:12s} {r['status']:8s} {t}  {r['made']}")
            if r["note"]:
                print(f"  {'':12s} {'':8s} {'':8s}  -> {r['note']}")
            for f in r.get("issues", []):
                print(f"  {'':12s} {'':8s} {'':8s}  {f['state']:8s} {_fault(f)}")
    for f in rep.get("run", []):
        print(("\n" if f is rep["run"][0] else "") + f"  the run: {f['state']:8s} {_fault(f)}")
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


CSS = """
:root { --bg:#fbfaf7; --ink:#23262b; --soft:#666b73; --line:#dedad2; --card:#fff; --ok:#2e7d4f; --look:#a8690a; --failed:#b3372b; --off:#8a8f98;
        --okbg:#e3f2e8; --lookbg:#fbefd6; --failedbg:#f9dfdb; --offbg:#eceae5; }
@media (prefers-color-scheme: dark) { :root { --bg:#17191c; --ink:#e6e3dc; --soft:#a3a7ae; --line:#33373d; --card:#1f2226; --ok:#7ccf9a; --look:#e7b45c; --failed:#f08c80; --off:#9aa0a8;
        --okbg:#1f3528; --lookbg:#3b2f17; --failedbg:#40211d; --offbg:#2a2d31; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 -apple-system, "Segoe UI", system-ui, sans-serif; }
main { max-width:1080px; margin:0 auto; padding:28px 20px 60px; }
h1 { font-size:26px; margin:0 0 2px; } h2 { font-size:18px; margin:34px 0 10px; }
.sub { color:var(--soft); margin:0 0 18px; }
.tiles { display:flex; flex-wrap:wrap; gap:10px; margin:14px 0 6px; }
.tile { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:10px 16px; min-width:128px; }
.tile b { display:block; font-size:24px; line-height:1.2; } .tile span { color:var(--soft); font-size:13px; }
table { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:10px; overflow:hidden; }
th, td { text-align:left; vertical-align:top; padding:8px 12px; border-top:1px solid var(--line); }
thead th { border-top:0; font-size:12px; letter-spacing:.04em; text-transform:uppercase; color:var(--soft); }
td.step { font-weight:600; white-space:nowrap; } td.t { color:var(--soft); white-space:nowrap; text-align:right; font-variant-numeric:tabular-nums; }
.what { color:var(--soft); font-size:13px; }
.chip { display:inline-block; padding:1px 9px; border-radius:99px; font-size:12px; font-weight:600; white-space:nowrap; }
.ok { color:var(--ok); background:var(--okbg); } .look, .open { color:var(--look); background:var(--lookbg); } .failed { color:var(--failed); background:var(--failedbg); }
.notrun, .noted { color:var(--off); background:var(--offbg); } .repaired { color:var(--ok); background:var(--okbg); }
ul.faults { list-style:none; margin:6px 0 0; padding:0; } ul.faults li { margin:5px 0; padding-left:2px; }
.then { color:var(--soft); } .at { color:var(--soft); font-size:13px; white-space:nowrap; }
.note { color:var(--look); margin-top:4px; }
figure { margin:0; } figure img { max-width:100%; border:1px solid var(--line); border-radius:10px; display:block; image-rendering:auto; }
.legend { display:flex; flex-wrap:wrap; gap:6px 16px; margin:10px 0 0; color:var(--soft); font-size:13px; }
.legend i { display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:6px; vertical-align:-1px; border:1px solid rgba(0,0,0,.15); }
code { font:13px ui-monospace, Menlo, monospace; background:var(--offbg); padding:1px 5px; border-radius:4px; }
.wrap { overflow-x:auto; }
"""


def html(rep: dict) -> str:
    """The report as one page that stands alone."""
    e = html_.escape
    rows, faults = rep["steps"], _all(rep)
    count = {s: sum(r["status"] == s for r in rows) for s in (OK, LOOK, FAILED, NOT_RUN)}
    n = {s: sum(f["state"] == s for f in faults) for s in ("repaired", "open", "noted")}
    chip = lambda s: f'<span class="chip {s.replace(" ", "")}">{e(s)}</span>'

    def fault(f, step=False):
        then = f.get("fixed") or f.get("todo") or ""
        at = f' <span class="at">at {f["at_m"][0]} m east, {f["at_m"][1]} m north (<code>?area={e(rep["area"])}&amp;x={f["at_m"][0]}&amp;y={f["at_m"][1]}</code>)</span>' if f.get("at_m") else ""
        lead = {"repaired": "Repaired: ", "open": "To do: ", "noted": ""}[f["state"]]
        return (f'<li>{chip(f["state"])} {("<b>" + e(f["step"]) + "</b>: ") if step else ""}{e(f["what"])}.'
                + (f' <span class="then">{lead}{e(then)}.</span>' if then else "") + at + "</li>")

    out = [f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
           f'<title>Build report: {e(rep["title"])}</title><style>{CSS}</style></head><body><main>',
           f'<h1>{e(rep["title"])}</h1><p class="sub">Build report for area <code>{e(rep["area"])}</code>, written {e(rep.get("at", ""))}. '
           f'Every step of the pipeline, what it made, what it found wrong and what was done about it.</p>',
           '<div class="tiles">'
           + "".join(f'<div class="tile"><b>{v}</b><span>{e(k)}</span></div>' for k, v in (
               ("steps ok", count[OK]), ("steps to look at", count[LOOK]), ("steps failed", count[FAILED]), ("steps not run", count[NOT_RUN]),
               ("faults repaired", n["repaired"]), ("faults open", n["open"]), ("faults noted", n["noted"]))) + "</div>"]

    todo = [f for f in faults if f["state"] == "open"] + [{"step": r["step"], "state": "open", "what": "its last run stopped with an error: " + r["note"]} for r in rows if r["status"] == FAILED]
    out.append("<h2>What needs a person</h2>")
    out.append('<ul class="faults">' + "".join(fault(f, step=True) for f in todo) + "</ul>" if todo else '<p class="sub">Nothing. No step failed and no fault is open.</p>')

    out.append('<h2>Step by step</h2><div class="wrap"><table><thead><tr><th>Step</th><th>Status</th><th>What it made, and what it found</th><th>Time</th></tr></thead><tbody>')
    for r in rows:
        t = f'{r["seconds"]:.1f} s' if (r.get("seconds") or 0) >= 0.1 else ""
        body = f'<div class="what">{e(r.get("what", ""))}</div>' + (e(r["made"]) if r["made"] != r.get("what") else "")
        if r["note"]:
            body += f'<div class="note">{e(r["note"])}</div>'
        if r.get("issues"):
            body += '<ul class="faults">' + "".join(fault(f) for f in r["issues"]) + "</ul>"
        out.append(f'<tr><td class="step">{e(r["step"])}</td><td>{chip(r["status"])}</td><td>{body}</td><td class="t">{t}</td></tr>')
    out.append("</tbody></table></div>")
    if rep.get("run"):
        out.append('<h2>The run itself</h2><ul class="faults">' + "".join(fault(f) for f in rep["run"]) + "</ul>")

    pic = rep.get("walk_picture")
    if pic:
        from .pathcheck import COLOURS
        from pathlib import Path
        data = base64.b64encode(Path(pic).read_bytes()).decode()
        names = (("reached", "reached on foot from the start"), ("apart", "open ground apart from it (courtyards, gardens)"), ("cut_off", "a strip the outline cuts off"),
                 ("closed_off", "a street closed off"), ("water", "water"), ("stands", "buildings and what stands in the way"), ("start", "the start"))
        out.append('<h2>Where one can walk</h2><figure><img alt="Map of the ground the path check reached on foot" src="data:image/png;base64,' + data + '">'
                   '<figcaption class="legend">' + "".join(f'<span><i style="background:rgb{COLOURS[k]}"></i>{e(v)}</span>' for k, v in names) + "</figcaption></figure>")
    if rep.get("bridges_crossed"):
        out.append('<h2>Bridges</h2><div class="wrap"><table><thead><tr><th>Bridge</th><th>Crossed on foot in the path check</th></tr></thead><tbody>'
                   + "".join(f'<tr><td>{e(k)}</td><td>{chip("ok") if v else chip("failed")}</td></tr>' for k, v in rep["bridges_crossed"].items()) + "</tbody></table></div>")

    d = rep["downloads"]
    if d:
        out.append('<h2>Downloads, against what was agreed to</h2><div class="wrap"><table><thead><tr><th>Source</th><th>Agreed</th><th>Downloaded</th></tr></thead><tbody>')
        for x in d:
            over = x["bytes"] > 1.5 * max(x["agreed_bytes"], 1)
            out.append(f'<tr><td>{e(x["source"])}</td><td>{x["agreed_requests"]} requests, {_mb(x["agreed_bytes"])}</td>'
                       f'<td>{x["requests"]} requests, {_mb(x["bytes"])}{" " + chip("look") if over else ""}</td></tr>')
        out.append(f'<tr><td><b>in all</b></td><td><b>{_mb(sum(x["agreed_bytes"] for x in d))}</b></td><td><b>{_mb(sum(x["bytes"] for x in d))}</b></td></tr></tbody></table></div>')
    if rep["refused"]:
        out.append("<p>Refused (asked for without an agreement that covers it): " + e(", ".join(rep["refused"])) + "</p>")
    out.append(f'<p class="sub" style="margin-top:34px">Made by <code>python -m pipeline.report --area {e(rep["area"])} --html</code>; the runner writes it at the end of every build. '
               'It reads what the steps left on disk and downloads nothing.</p></main></body></html>')
    return "\n".join(out)


def write_html(rep: dict) -> str:
    from pathlib import Path
    f = Path(rep["page"])
    f.write_text(html(rep))
    return str(f)


if __name__ == "__main__":
    import os
    args = sys.argv[1:]
    if "--area" in args:
        i = args.index("--area")
        os.environ["AREA"] = args[i + 1]
        del args[i:i + 2]
    rep = steps()
    if "--html" in args:
        print(write_html(rep))
    else:
        show(rep, md="--md" in args)
