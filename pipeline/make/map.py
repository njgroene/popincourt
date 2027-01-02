"""The map put together from its parts' stores: the compose step of a map (`pipeline.run --area paris`, through
`compose.run`). What a map is, and the pieces this step is made of (the owners, the seams, the heightfield, the shadow
picture, the markets), are in compose.py.

    AREA=paris uv run python -m pipeline.make.map            put the map together; prints what was taken again
    AREA=paris uv run python -m pipeline.make.map --force    every piece made again

To read every part's files each time would be to hash all 549 meshes (some 440 MB), read every side file, and make the
heightfield, the shadow picture and the ground classes again. Each part says what it serves through its store's refs
(`glb.<variant>`, `side.<variant>`, the variant from the part's `served.json`), and:

  - the owners are kept by what decides them (each part's outline, ground and list of cells);
  - a map cell is taken again only when its owner or its owner's refs changed: its mesh linked (a second
    name, no copy) and its side file remapped to the map's kinds and kept in the map's store; the others come from there;
  - the heightfield and the seams, the shadow picture and the ground classes are kept by the digests of the parts'
    files they are made from (and the owners): made again only when one of those changed;
  - what is cheap and the map's single files are written each time (gather.write keeps a file that did not change).

Whether to put it together at all: when the map's index is older than a part's index, markets or shadow file, or than
the map's config; and also when a part's out/ is not what its last build of the store left there (something else wrote
it, or it was never built): such a part is built again first (its export, `python -m pipeline.export`, in a process of its
own with AREA set to it), as is a part that drew its margin on an older sheet of a neighbour's (compose.stale). The map
writes only into its own folders; it reads its parts' stores and never writes into them.

The map's store is data/store/<map>: objects and `compose_keep.json`, what each piece was made from.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import shapely
import shapely.affinity

from .. import area, compose as C, gather, issues, test_area
from ..common import CELL, INTERIM, OUT, load_origin, own_origin
from ..gather import whole
from . import core, store as S

HOME = S.home()
KEEP = HOME / "compose_keep.json"


def _fd(f: Path) -> str:
    """A file's digest, or '' when it is not there."""
    return core.h(f.read_bytes()) if f.exists() else ""


def _part_store(name: str) -> tuple[core.Store, str]:
    home = S.home(name)
    served = json.loads((home / "served.json").read_text())["served"] if (home / "served.json").exists() else "main"
    return S.reader(name), served


def not_the_stores(names) -> list[str]:
    """The parts whose out/ is not what their last build of the store left there (or that have no build on record)."""
    from . import cells
    out = []
    for n in names:
        g = S.home(n) / "gate.json"
        if not (C.AREAS / n / "out" / "records" / "about.json").exists() or not g.exists() or json.loads(g.read_text()).get("out") != cells.out_stamp(C.AREAS / n / "out"):
            out.append(n)
    return out


def up_to_date() -> bool:
    """The map's index newer than every part's index, markets and shadow file, and the map's config,
    the same of what is painted on the parts' walls and of the records (a change of config/graffiti.yaml alone writes
    those and no cell), and every part's out/ its store's."""
    index_file = OUT / "cells" / "index.json"
    made_from = [C.AREAS / n / "out" / f for n in area.PARTS for f in ("cells/index.json", "markets.json", "shade.json")]
    made_from += [f for n in area.PARTS for d in ("art", "records") for f in (C.AREAS / n / "out" / d).glob("*") if not f.name.startswith("_made_from")]
    newest = max((f.stat().st_mtime for f in [*made_from, area.FILE] if f.exists()), default=0)
    return index_file.exists() and C.RECORD.exists() and index_file.stat().st_mtime > newest and not not_the_stores(area.PARTS)


def _export_again(n: str, why: str) -> None:
    import subprocess
    print(f"map: {n} {why}: its export runs again", flush=True)
    subprocess.run([sys.executable, "-m", "pipeline.export"], cwd=area.ROOT, env={**os.environ, "AREA": n}, check=True)


def step() -> dict:
    """The compose step of a map through the stores: nothing when `up_to_date`, else `run`."""
    S.named()
    if up_to_date():
        print("compose: nothing to do (the map is newer than its parts, and every part's out/ is its store's)", flush=True)
        return json.loads(C.RECORD.read_text())
    return run()["record"]


def run(force: bool = False) -> dict:
    import geopandas as gpd
    S.named()
    if not area.PARTS:
        raise SystemExit(f"{area.FILE} names no `parts`: it is an area built by itself (python -m pipeline.run --area {area.NAME})")
    t0 = time.time()
    st = S.of()
    keep = json.loads(KEEP.read_text()) if KEEP.exists() and not force else {}
    took: dict = {"stages": []}
    stage = lambda name, t: took["stages"].append([name, round(time.time() - t, 2)])

    t = time.time()
    frame = json.loads(area.FRAME.read_text())
    ox, oy = load_origin()
    elsewhere = not_the_stores(area.PARTS)
    for n in elsewhere:                                   # a part whose out/ is not its store's: built again
        _export_again(n, "has an out/ its store did not write (or no build of the store)")
    parts = [C.Part(n, frame) for n in area.PARTS]
    again = C.stale(parts)
    for n in again:                                       # its margin is a neighbour's old ground (E26)
        _export_again(n, "drew its margin before a neighbour's sheet changed")
    if again:
        parts = [C.Part(n, frame) for n in area.PARTS]
        if C.stale(parts):
            raise SystemExit(f"map: {C.stale(parts)} still draw their margin on another sheet than their neighbours'")
    again = elsewhere + [n for n in again if n not in elsewhere]
    took["built_again"] = again
    stage(f"the parts read (their tops, side lists, heightfields){'; built again: ' + ', '.join(again) if again else ''}", t)

    t = time.time()
    own_key = core.digest([[p.name, p.top["outline"], p.top["built_on"], sorted(p.sides)] for p in parts])
    if keep.get("owners", {}).get("key") == own_key:
        own = {tuple(int(v) for v in k.split("_")): o for k, o in keep["owners"]["own"].items()}
        took["owners"] = "kept"
    else:
        own = C.owners(parts, ox, oy)
        keep["owners"] = {"key": own_key, "own": {f"{ix}_{iy}": o for (ix, iy), o in own.items()}}
        took["owners"] = "made"
    walk = test_area.polygon()
    # a new shop kind moves the two trailing hours kinds (terrace, display): parts built before it still carry the old
    # numbers, and only their hours rows need remapping
    kinds = max((p.top["kinds"] for p in parts), key=len)
    kind_ids = [[kinds.index(kind) for kind in p.top["kinds"]] for p in parts]
    stage(f"owners ({took['owners']})", t)

    # the cells: from the parts' refs
    t = time.time()
    stores = {p.name: _part_store(p.name) for p in parts}
    refs = {n: (s.refs("glb", v), s.refs("side", v)) for n, (s, v) in stores.items()}
    cells_keep = keep.setdefault("cells", {})
    (OUT / "cells").mkdir(parents=True, exist_ok=True)
    sides, fresh, kept, built, holes, digests, side_digests = [], 0, set(), {p.name: 0 for p in parts}, [], {}, {}
    before = json.loads(C.RECORD.read_text()).get("digests", {}) if C.RECORD.exists() else {}
    taken = []
    for (ix, iy), k in sorted(own.items()):
        p, name = parts[k], C.gather_name(ix, iy)
        g_ref, s_ref = refs[p.name][0].get(f"{ix}_{iy}"), refs[p.name][1].get(f"{ix}_{iy}")
        why = core.digest([p.name, g_ref, s_ref, p.top["kinds"], kinds])
        ck = cells_keep.get(name)
        if ck is None or ck["why"] != why or g_ref is None or not st.has(ck["side"]):
            s = json.loads(p.sides[name].read_text())
            if p.top["kinds"] != kinds:
                for row in s["hours"]["rows"]:
                    row[2] = kind_ids[k][row[2]]
            sha = None
            if s.get("entry"):
                sha = hashlib.sha1((p.out / "cells" / s["entry"]["file"]).read_bytes()).hexdigest()[:16]
                s["entry"]["from"] = p.name
            text = json.dumps(s, separators=(",", ":"))
            ck = cells_keep[name] = {"why": why, "side": st.put(text.encode()), "sha": sha,
                                     "side_digest": hashlib.sha1(text.encode()).hexdigest()[:16], "file": s["entry"]["file"] if s.get("entry") else None}
            taken.append(name)
        s = json.loads(st.get(ck["side"]))
        if ck["file"]:
            C._link(p.out / "cells" / ck["file"], OUT / "cells" / ck["file"])
            digests[name] = ck["sha"]
            fresh += before.get(name) != digests[name]
            kept.add(ck["file"])
            built[p.name] += 1
        sides.append(s)
        side_digests[name] = ck["side_digest"]
        box = shapely.box(ox + ix * CELL, oy + iy * CELL, ox + (ix + 1) * CELL, oy + (iy + 1) * CELL)
        hk = f"{name}|{core.digest([p.top['built_on'], keep['owners']['key']])}"
        if keep.setdefault("bare", {}).get(name, [None])[0] != hk:
            keep["bare"][name] = [hk, box.intersection(walk).difference(p.ground.buffer(0.5)).area]
        bare = keep["bare"][name][1]
        if bare > 1.0:
            holes.append({"cell": name, "part": p.name, "m2": round(bare), "at": [round(box.centroid.x - ox), round(box.centroid.y - oy)]})
    for name in [n for n in cells_keep if tuple(int(v) for v in n.split("_")[1:]) not in own]:
        del cells_keep[name]
    for f in (OUT / "cells").glob("*.glb"):
        if f.name not in kept:
            f.unlink()
    took["cells_taken_again"] = taken
    stage(f"cells: {len(taken)} of {len(own)} taken again from their parts' refs", t)

    # the records of the elements (records.py): each cell's, and its walls', from the part that owns the cell
    t = time.time()
    from ..records import publish_map
    recs = publish_map(OUT, {C.gather_name(ix, iy): parts[k].out for (ix, iy), k in sorted(own.items())})
    took["records"] = {k: v for k, v in recs.items() if k != "twice"}
    stage(f"records: {recs['records']} elements, {recs['files_changed']} file(s) changed", t)

    # the layer of what is painted on the walls: linked, as the meshes, so that only a file that changed is copied
    t = time.time()
    art_index, art_new = {}, 0
    for (ix, iy), k in sorted(own.items()):
        p, name = parts[k], C.gather_name(ix, iy)
        ai = p.art.get(name)
        if ai:
            art_new += C._link(p.out / "art" / ai["file"], OUT / "art" / ai["file"])
            art_index[name] = {**ai, "from": p.name}
    for f in (OUT / "art").glob("*.glb") if (OUT / "art").exists() else []:
        if f.stem not in art_index:
            f.unlink()
    if art_index or (OUT / "art").exists():
        (OUT / "art").mkdir(parents=True, exist_ok=True)
        gather._keep(OUT / "art" / "index.json", json.dumps({"about": "the layer of what is painted on the walls, each cell's from the part that owns it",
                                                             "cells": art_index}, indent=1, sort_keys=True))
    stage("art layer linked", t)

    # the heightfield and the seams: kept by the parts' fields
    t = time.time()
    hkey = core.digest([keep["owners"]["key"], [[p.top["ground"], _fd(p.out / "cells" / p.top["ground"]["file"]),
                                                 _fd(p.out / "cells" / p.top["ground"]["low"]) if p.top["ground"].get("low") else ""] for p in parts]])
    hk = keep.get("heights", {})
    if hk.get("key") == hkey and st.has(hk["out"]):
        field_b, ground, seams, lower_b = pickle.loads(st.get(hk["out"]))
        took["heights"] = "kept"
    else:
        field, ground, seams, lower = C._heights(parts, own, ox, oy)
        field_b, lower_b = field.astype("<i2").tobytes(), (lower.astype("<i2").tobytes() if lower is not None else None)
        keep["heights"] = {"key": hkey, "out": st.put(pickle.dumps((field_b, ground, seams, lower_b)))}
        took["heights"] = "made"
    for f, b in ((OUT / "cells" / "ground.bin", field_b), (OUT / "cells" / "low.bin", lower_b)):
        if b is not None and (not f.exists() or f.read_bytes() != b):
            whole(f, b)
    stage(f"heightfield and seams ({took['heights']})", t)

    t = time.time()
    tops = [p.top for p in parts]
    stt = area.get("start") or {}
    here = shapely.Point(*own_origin())
    if "x" in stt:
        start = {"x": float(stt["x"]), "y": float(stt["y"]), "yaw": float(stt.get("yaw", 0.0)), "note": "set in the area config"}
    else:                                                 # the start of the part that starts nearest the map's own origin
        start = min((tt["start"] for tt in tops), key=lambda s: np.hypot(s["x"] + ox - here.x, s["y"] + oy - here.y))
    # open water and closed railway land, the quays: each part's, as far as its own cells go
    ck_ = core.digest([keep["owners"]["key"], [[tt.get(k) for k in ("water", "closed", "quays", "low")] for tt in tops]])
    if keep.get("joined", {}).get("key") == ck_:
        jn = keep["joined"]["v"]
    else:
        cells_of = [shapely.union_all([shapely.box(ix * CELL, iy * CELL, (ix + 1) * CELL, (iy + 1) * CELL) for (ix, iy), o in own.items() if o == k] or [C.Polygon()]) for k in range(len(parts))]
        flat = lambda key: [q for k, tt in enumerate(tops) for r in tt.get(key, []) for q in C._polys(C._poly(r).intersection(cells_of[k]))]
        joined = lambda key: [C._rings(q) for q in C._polys(shapely.union_all(flat(key) or [C.Polygon()])) if q.area > 4.0]
        jn = {k: joined(k) for k in ("water", "closed", "quays", "low")}
        keep["joined"] = {"key": ck_, "v": jn}
    top = {
        "area": area.NAME, "title": area.TITLE, "origin": {"x": ox, "y": oy, "ground_altitude_ign69": frame["ground_altitude_ign69"]},
        "cell_size": CELL, "ground_model": tops[0]["ground_model"], "class_6": tops[0]["class_6"], "kinds": kinds,
        "start": start, "ground": ground, "railway": C._tally(tops, "railway"), "streets_sheet": C._tally(tops, "streets_sheet"),
        "gate_leaf": tops[0]["gate_leaf"], "flyover": area.get("flyover") or [],
        "shops": C._tally(tops, "shops"), "life_rows": C._tally(tops, "life_rows"),
        "bounds": [C._rings(shapely.affinity.translate(q, -ox, -oy)) for q in C._polys(walk)],
        "water": jn["water"], "closed": jn["closed"], "quays": jn["quays"], "low": jn["low"], "banks": C._tally(tops, "banks"),
        "parts": {p.name: built[p.name] for p in parts},
    }
    index = gather.write(OUT, INTERIM, sides, top)
    os.utime(OUT / "cells" / "index.json")
    stage("the map's top and its single files (gather.write, each written only if it changed)", t)

    # the ground classes, for the path check, the mini map and the quarters, each part's as far as its own cells go: kept
    # by the parts' files
    t = time.time()
    gkey = core.digest([keep["owners"]["key"], [_fd(p.out / "ground_classes.gpkg") for p in parts]])
    if keep.get("classes") != gkey or not (OUT / "ground_classes.gpkg").exists():
        cells_of = [shapely.union_all([shapely.box(ix * CELL, iy * CELL, (ix + 1) * CELL, (iy + 1) * CELL) for (ix, iy), o in own.items() if o == k] or [C.Polygon()]) for k in range(len(parts))]
        classes = {}
        for k, p in enumerate(parts):
            mine = shapely.affinity.translate(cells_of[k], ox, oy)
            for r in gpd.read_file(p.out / "ground_classes.gpkg").itertuples():
                classes.setdefault(r.cls, []).append(r.geometry.intersection(mine))
        tmp = OUT / f".ground_classes.{os.getpid()}.tmp.gpkg"                # moved into place, as every file of the map (the
        try:                                                                  # layer named as the file always named it)
            gpd.GeoDataFrame({"cls": list(classes)}, geometry=[shapely.union_all(v) for v in classes.values()], crs=2154).to_file(tmp, driver="GPKG", layer="ground_classes")
            os.replace(tmp, OUT / "ground_classes.gpkg")
        finally:
            tmp.unlink(missing_ok=True)
        keep["classes"] = gkey
        took["classes"] = "made"
    else:
        took["classes"] = "kept"
    for p in parts:                                       # one leaf of a park gate and the stroke alphabet are the same in every part
        if (p.out / "parks" / "leaf.glb").exists():
            C._link(p.out / "parks" / "leaf.glb", OUT / "parks" / "leaf.glb")
        if (p.out / "lettering.json").exists():
            C._link(p.out / "lettering.json", OUT / "lettering.json")
    stage(f"ground classes ({took['classes']})", t)

    t = time.time()
    markets = C._markets(parts, own)
    stage("markets", t)

    # the shadow picture: kept by the parts' pictures
    t = time.time()
    skey = core.digest([keep["owners"]["key"], [[_fd(p.out / "shade.json"), _fd(p.out / "shade.png")] for p in parts]])
    sk = keep.get("shade", {})
    if sk.get("key") == skey and st.has(sk.get("png", "")):
        took["shade"] = "kept"
        for f, k_ in ((OUT / "shade.png", sk["png"]), (OUT / "shade.json", sk["json"])):
            if not f.exists() or _fd(f) != k_:
                whole(f, st.get(k_))
    else:
        C._shade(parts, own, ox, oy)
        keep["shade"] = {"key": skey, "png": st.put((OUT / "shade.png").read_bytes()), "json": st.put((OUT / "shade.json").read_bytes())}
        took["shade"] = "made"
    stage(f"shadow picture ({took['shade']})", t)

    t = time.time()                                       # what the steps after this one read of the steps before it: the
    bridges, seen = [], set()                             # bridges (path check) and the railway (mini map)
    for p in parts:
        f = p.interim / "bridges.json"
        for b in json.loads(f.read_text()) if f.exists() else []:
            if b["id"] not in seen:
                seen.add(b["id"])
                bridges.append(b)
    gather._keep(INTERIM / "bridges.json", json.dumps(bridges))
    rail: dict = {}
    for p in parts:
        f = p.interim / "railway.json"
        for key, rows in (json.loads(f.read_text()) if f.exists() else {}).items():
            had = {json.dumps(r) for r in rail.setdefault(key, [])}
            rail[key] += [r for r in rows if json.dumps(r) not in had]
    gather._keep(INTERIM / "railway.json", json.dumps(rail))

    issues.clear("compose")
    if recs["twice"]:
        issues.found("id_collision", f"{len(recs['twice'])} id(s) come in the records of two cells of the map: " + ", ".join(recs["twice"][:8]), n=len(recs["twice"]), step="compose",
                     todo="an element stands in one cell: its place must be the same in every part that draws it (pipeline/make/records.py)")
    wide = sorted((s for s in seams if s["max_m"] > C.SEAM), key=lambda s: -s["max_m"])
    if wide:
        w = wide[0]
        issues.found("seam_step", f"along {len(wide)} of the {len(seams)} cell edges where two arrondissements meet, their grounds are more than {C.SEAM * 100:.0f} cm apart "
                     f"(at most {w['max_m']} m, between {w['parts'][0]} and {w['parts'][1]})", n=len(wide), where=(w["at"][0] + ox, w["at"][1] + oy), step="compose")
    if holes:
        h = max(holes, key=lambda h: h["m2"])
        issues.found("cell_not_whole", f"{len(holes)} cell(s) reach past the ground their arrondissement was built on, {sum(h['m2'] for h in holes)} m2 of the map in all "
                     f"(most in {h['cell']}, of {h['part']})", n=len(holes), where=(h["at"][0] + ox, h["at"][1] + oy), step="compose")
    record = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(time.time() - t0, 1), "parts": {p.name: {"cells_made": len(p.sides), "cells_taken": built[p.name]} for p in parts},
              "cells": len(index["cells"]), "new_or_changed": fresh, "triangles": sum(c["triangles"] for c in index["cells"]), "bytes": sum(c["bytes"] for c in index["cells"]),
              "exported_again": again, "markets": markets, "art": {"cells": len(art_index), "copied": art_new, "triangles": sum(c["triangles"] for c in art_index.values())}, "seams": {"edges": len(seams), "over_5cm": len(wide), "max_m": max((s["max_m"] for s in seams), default=0.0),
                                            "mean_m": round(float(np.mean([s["mean_m"] for s in seams])), 3) if seams else 0.0, "widest": wide[:20]},
              "holes": holes, "digests": digests, "side_digests": side_digests,
              "path": "store", "taken_again": len(taken), "records": took["records"], "pieces": {k: took.get(k) for k in ("owners", "heights", "classes", "shade")}}
    whole(C.RECORD, json.dumps(record, indent=1))
    S.own(HOME).mkdir(parents=True, exist_ok=True)
    whole(KEEP, json.dumps(keep, separators=(",", ":")))
    stage("bridges, railway, issues, record", t)
    took["total_s"] = round(time.time() - t0, 2)
    took["record"] = {k: v for k, v in record.items() if k not in ("holes", "digests", "side_digests")}
    return took


if __name__ == "__main__":
    S.a_map()
    r = run(force="--force" in sys.argv)
    for name, s in r["stages"]:
        print(f"{s:8.2f} s  {name}")
    print("cells taken again:", len(r["cells_taken_again"]), r["cells_taken_again"][:20])
    print(json.dumps({k: r["record"][k] for k in ("cells", "new_or_changed", "seams", "art", "markets")})[:1500])
    print(f"map: {r['total_s']} s")
