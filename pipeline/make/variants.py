"""Variants: another model of one building or landmark, kept beside the one served, built, served and dropped.

    AREA=<area> uv run python -m pipeline.make.variants new <name> --hand <file.yaml>            a landmark's hand file of its own
    AREA=<area> uv run python -m pipeline.make.variants new <name> --mesh <file.glb> --bid <bid> [--yaw <deg>]
                                                                                               a mesh from another maker for one building
    AREA=<area> uv run python -m pipeline.make.variants build <name>     make what differs (parts, cells, the shadow)
    AREA=<area> uv run python -m pipeline.make.variants list             every variant, what it changes, whether built, which is served
    AREA=<area> uv run python -m pipeline.make.variants serve <name>     the viewer's files become the variant's (`serve main`: back)
    AREA=<area> uv run python -m pipeline.make.variants drop <name>      forget it (its records and refs; objects stay in the store)

A variant is a file, data/store/<area>/variants/<name>.json, with a copy of what it brings beside it. Building it
runs cells.py on the variant's side of the store (`--variant <name>`): a variant with no record of its own starts
from main's traces, so only the parts that read what it changes are made. The shadow picture is made again over the
model's window (shade_local.py) and kept in the store under the variant's name.

What a variant may change: one landmark's hand file, with the same ground (its footprint); or one building's part,
replaced by a mesh (metres, Y up, origin at the foot: foreign.py). A hand file that changes the landmark's ground
is refused (notes, "a remodel that changes the footprint").
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .. import area

from ..gather import whole
from . import store as _st

HOME = _st.home()
DIR = HOME / "variants"
SERVED = HOME / "served.json"


def _defn(name: str) -> dict:
    f = DIR / f"{name}.json"
    if not f.exists():
        raise SystemExit(f"no variant {name!r} (variants list)")
    return json.loads(f.read_text())


def _main_mark(match: str) -> dict:
    from .. import landmarks
    for lm in landmarks.load():
        if lm["name"] == match or lm["id"] == match:
            return lm
    raise SystemExit(f"no landmark {match!r} in this area")


def hand_record(lm: dict, hand: dict) -> dict:
    """The landmark's record with another hand file applied, as landmarks._apply_hand applies one ("match" files)."""
    from .. import landmarks
    new = copy.deepcopy(lm)
    if "fitted" in new:                                   # the fitted parts the served hand file had replaced
        new["parts"] = new.pop("fitted")
    for k in ("hand", "stone", "lit"):
        new.pop(k, None)
    hand = {**hand, "file": "variant"}
    new["hand"] = landmarks._resolve(hand, new)
    if hand.get("stone"):
        new["stone"] = hand["stone"]
    if hand.get("lit") is not None:
        new["lit"] = bool(hand["lit"])
    if hand.get("name"):
        new["name"] = hand["name"]
    if hand.get("ground") is not None:
        new["ground"] = float(hand["ground"])
    if hand.get("replace", True):
        new["fitted"], new["parts"] = new["parts"], []
    return new


def overrides(name: str) -> dict:
    """What the variant changes, as parts.VARIANT holds it."""
    d = _defn(name)
    if d["kind"] == "hand":
        from .. import landmarks, memo
        lm = _main_mark(d["match"])
        new = hand_record(lm, memo.yaml(DIR / d["file"]))
        a, b = landmarks.footprint(lm), landmarks.footprint(new)
        if a.symmetric_difference(b).area > 0.5:
            raise SystemExit(f"variant {name}: its hand file changes the landmark's ground by {a.symmetric_difference(b).area:.1f} m2; "
                             "a variant keeps the ground (see notes, a remodel that changes the footprint)")
        return {"marks": {lm["id"]: new}, "meshes": {}}
    return {"marks": {}, "meshes": {d["bid"]: {"glb": str((DIR / d["file"]).relative_to(area.ROOT)), "yaw_deg": d.get("yaw", 0.0)}}}


def new(name: str, args: list) -> dict:
    DIR.mkdir(parents=True, exist_ok=True)
    if "--hand" in args:
        src = Path(args[args.index("--hand") + 1])
        from .. import memo
        hand = memo.yaml(src) or {}
        if not hand.get("match"):
            raise SystemExit("a variant's hand file names its landmark with `match:` (a landmark IGN lists)")
        d = {"name": name, "kind": "hand", "match": hand["match"], "file": f"{name}.yaml"}
        shutil.copyfile(src, DIR / d["file"])
    elif "--mesh" in args:
        src = Path(args[args.index("--mesh") + 1])
        d = {"name": name, "kind": "mesh", "bid": args[args.index("--bid") + 1], "file": f"{name}.glb",
             "yaw": float(args[args.index("--yaw") + 1]) if "--yaw" in args else 0.0}
        shutil.copyfile(src, DIR / d["file"])
    else:
        raise SystemExit("new <name> --hand <file.yaml> | --mesh <file.glb> --bid <bid> [--yaw <deg>]")
    d["made"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (DIR / f"{name}.json").write_text(json.dumps(d, indent=1))
    return d


def _store():
    return _st.of()


def _window(name: str):
    """The ground the variant's model stands on, with its main model's, grown by 30 m: where the shadow can change."""
    from .. import landmarks
    import shapely
    d = _defn(name)
    ov = overrides(name)
    if d["kind"] == "hand":
        lm = _main_mark(d["match"])
        g = shapely.union_all([landmarks.footprint(lm), landmarks.footprint(ov["marks"][lm["id"]])])
    else:
        from . import rules as parts
        g = None
        for lm in landmarks.load():
            if d["bid"].startswith(f"landmark:{lm['id']}:"):
                g = landmarks.footprint(lm)
        if g is None:
            import geopandas as gpd
            b = gpd.read_file(area.INTERIM / "buildings.gpkg")
            g = b.geometry[b.bid == d["bid"]].iloc[0]
        g = g.buffer(25.0)                                # a mesh may stand wider than the row it replaces
    x0, y0, x1, y1 = g.buffer(30.0).bounds
    return (x0, y0, x1, y1)


def shade_of(name: str) -> dict:
    """The shadow picture with the variant's model in it: made over the window, written into main's picture."""
    import pickle
    from .. import landmarks, shade
    from . import shade_local
    st = _store()
    base = st.refs("shade", "main").get("picture")
    if base is None:                                      # main's picture: the present step's, kept once
        base = st.put(shade.PICTURE.read_bytes())
        st.set_ref("shade", "picture", base, "main")
    d = _defn(name)
    ov = overrides(name)
    marks = [ov["marks"].get(lm["id"], lm) for lm in landmarks.load()]
    meshes = []
    if d["kind"] == "mesh":
        from . import core
        rec = st.record("imported", d["bid"], name)
        if rec:
            arr = pickle.loads(st.get(rec["out"]))["arrays"]
            z0 = json.loads((area.OUT / "sides" / "_area.json").read_text())["origin"]["ground_altitude_ign69"]
            pos = arr[0].copy()
            pos[:, 2] += z0                               # the part's heights are above the area's zero; shade's are altitudes
            meshes.append((pos, arr[5]))
            lid = d["bid"].split(":")[1] if d["bid"].startswith("landmark:") else None
            marks = [lm for lm in marks if lm["id"] != lid] + [{**lm, "parts": [], "hand": []} for lm in marks if lm["id"] == lid]
    g, at, clipped = shade_local.block(_window(name), marks, meshes)
    pic = shade_local.patch(st.get(base), [(g, at)])
    out = st.put(pic)
    st.set_ref("shade", "picture", out, name)
    st.flush()
    return {"pixels": int(g.size), "clipped": clipped, "changed_from_main": pic != st.get(base)}


def build(name: str) -> dict:
    _defn(name)
    t = time.time()
    p = subprocess.run([sys.executable, "-m", "pipeline.make.cells", "--scope", "all", "--variant", name], env={**os.environ},
                       capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(p.stdout[-2000:] + p.stderr[-2000:])
    lb = json.loads((HOME / "last_build.json").read_text())
    t_parts = time.time() - t
    t = time.time()
    sh = shade_of(name)
    return {"parts_s": round(t_parts, 2), "shade_s": round(time.time() - t, 2), "made": lb.get("made"), "shade": sh}


def serve(name: str) -> dict:
    """The viewer's files become the variant's: its cells and side files (only those that differ are written), the
    area's files gathered again, its shadow picture."""
    from . import cells as B
    from .. import grid, shade
    st = _store()
    keys = sorted(grid.cells())
    t = time.time()
    pub = B.publish(st, keys, area.OUT, name)
    B.gather_area()
    pic = st.refs("shade", name).get("picture") or st.refs("shade", "main").get("picture")
    if pic and shade.PICTURE.read_bytes() != st.get(pic):
        whole(shade.PICTURE, st.get(pic))
        pub["written"].append("shade.png")
    whole(SERVED, json.dumps({"served": name, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}))
    return {"s": round(time.time() - t, 2), "written": pub["written"]}


def listing() -> list:
    st = _store()
    served = json.loads(SERVED.read_text())["served"] if SERVED.exists() else "main"
    out = []
    for f in sorted(DIR.glob("*.json")) if DIR.exists() else []:
        d = json.loads(f.read_text())
        built = bool(st.refs("glb", d["name"]))
        out.append({**d, "built": built, "served": d["name"] == served})
    return out


def drop(name: str) -> dict:
    d = _defn(name)
    served = json.loads(SERVED.read_text())["served"] if SERVED.exists() else "main"
    if served == name:
        raise SystemExit(f"{name} is served: `serve main` first")
    st = _store()
    gone = 0
    for f in (st.root / "refs").glob(f"*.{name}.json"):
        f.unlink()
        gone += 1
    for rdir in (st.root / "records").glob(f"*/{name}"):
        shutil.rmtree(rdir)
        gone += 1
    (DIR / f"{name}.json").unlink()
    (DIR / d["file"]).unlink(missing_ok=True)
    return {"removed": gone}


if __name__ == "__main__":
    a = sys.argv[1:]
    t = time.time()
    if not a or a[0] not in ("new", "build", "list", "serve", "drop"):
        print(__doc__)
        sys.exit(2)
    _st.arrondissement()                                  # a variant is an arrondissement's: never the default area, never a map
    r = {"new": lambda: new(a[1], a[2:]), "build": lambda: build(a[1]), "list": listing, "serve": lambda: serve(a[1]), "drop": lambda: drop(a[1])}[a[0]]()
    print(json.dumps(r, indent=1, default=str)[:3000])
    print(f"{a[0]}: {time.time() - t:.2f} s")
