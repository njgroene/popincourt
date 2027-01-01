"""Build the pilot region from parts, publish its cells, compare them with the present export's.

    AREA=paris11 uv run python -m pipeline.pilot.build [--scope here|all|<cells>] [--publish out|<dir>] [--compare <dir>]
                                                        [--status] [--variant <name>] [--audit] [--log]

  --scope      the cells to make (default: the region, region.json); `--status` says what is stale and makes nothing
  --publish    `out`: write the cells and side files into data/areas/paris11/out (as the export does, a file only when it
               changed) and gather the viewer's files; a folder: write them there
  --compare    compare what was published with the cells and side files of a folder (default: the present export's)
  --variant    build on a named side of the store (a variant of the parts, kept beside the main one)
  --audit      make every part of the scope again whatever its record says, and list those whose output moved

Prints one line per stage with its seconds, then what was made. Writes data/pilot/paris11/last_build.json.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from . import core, region

T0 = time.time()
ROOT = Path(__file__).resolve().parents[2]


def store() -> core.Store:
    from .. import area
    return core.Store(Path(os.environ.get("PILOT_STORE", ROOT / "data" / "pilot" / area.NAME)) / "store")


def publish(st: core.Store, keys, into: Path, variant: str = "main") -> dict:
    """Write each cell's mesh and side file where the viewer (or the comparison) reads them: from the refs, a file only
    when its bytes changed. Returns {written, kept}."""
    from .. import grid
    cells, sides = into / "cells", into / "sides"
    cells.mkdir(parents=True, exist_ok=True)
    sides.mkdir(parents=True, exist_ok=True)
    gl, sd = st.refs("glb", variant), st.refs("side", variant)
    written, kept = [], 0
    import pickle
    for k in keys:
        n = core._kname(k)
        name = grid.cell_name(*k)
        g = pickle.loads(st.get(gl[n]))
        s = pickle.loads(st.get(sd[n]))
        text = json.dumps(s, separators=(",", ":"))
        for f, data in ((cells / f"{name}.glb", g["glb"]), (sides / f"{name}.json", text.encode())):
            if data is None:
                if f.exists() and f.suffix == ".glb":
                    f.unlink()
                    written.append(f.name)
                continue
            if f.exists() and f.read_bytes() == data:
                kept += 1
                continue
            f.write_bytes(data)
            written.append(f.name)
    return {"written": written, "kept": kept}


def _norm_counts(s):
    s = json.loads(json.dumps(s))
    s["counts"] = {k: {kk: v for kk, v in d.items() if v} for k, d in s.get("counts", {}).items()}
    s["counts"] = {k: d for k, d in s["counts"].items() if d}
    return s


def compare(a: Path, b: Path, keys) -> dict:
    """Cell by cell: the meshes byte for byte; the side files as data (the counts with their zeros left out: the present
    export's carry zeros that depend on which cells a worker made before)."""
    from .. import grid
    out = {"glb_same": 0, "glb_diff": [], "side_same": 0, "side_diff": []}
    for k in keys:
        name = grid.cell_name(*k)
        ga, gb = a / "cells" / f"{name}.glb", b / "cells" / f"{name}.glb"
        if ga.exists() == gb.exists() and (not ga.exists() or ga.read_bytes() == gb.read_bytes()):
            out["glb_same"] += 1
        else:
            out["glb_diff"].append(name)
        sa, sb = a / "sides" / f"{name}.json", b / "sides" / f"{name}.json"
        ja, jb = json.loads(sa.read_text()), json.loads(sb.read_text())
        if _norm_counts(ja) == _norm_counts(jb):
            out["side_same"] += 1
        else:
            out["side_diff"].append([name, sorted(k_ for k_ in set(ja) | set(jb) if _norm_counts(ja).get(k_) != _norm_counts(jb).get(k_))])
    return out


def main(argv) -> dict:
    from .. import area, grid
    from . import prepare
    if area.PARTS:                                        # a map is put together (mapcompose.py), never built: its preparation
        raise SystemExit(f"{area.NAME} is a map of parts: set AREA to one of {area.PARTS}, or run pipeline.pilot.mapcompose")
    rep = {"stages": []}
    stage = lambda name, t: rep["stages"].append([name, round(time.time() - t, 2)])
    stage("start python and import", T0)
    scope = region.cells()
    if "--scope" in argv:
        v = argv[argv.index("--scope") + 1]
        if v == "all":
            scope = sorted(grid.cells())
        elif v != "here":
            scope = [tuple(int(x) for x in c.replace("cell_", "").split("_")) for c in v.split(",")]
    variant = argv[argv.index("--variant") + 1] if "--variant" in argv else "main"
    if "--switch" in argv:                                # serve another variant: publish its refs, nothing made
        v = argv[argv.index("--switch") + 1]
        t = time.time()
        rep["published"] = publish(store(), scope, area.OUT, v)
        stage(f"switch the region to variant {v!r}: its cells written from the store", t)
        t = time.time()
        gather_area()
        stage("gather the viewer's files", t)
        rep["total_s"] = round(time.time() - T0, 2)
        return rep
    if "--top" in argv:                                   # the area's top: what the cells do not read (title, flyover)
        t = time.time()
        f = area.OUT / "sides" / "_area.json"
        top = json.loads(f.read_text())
        new = {**top, "title": area.TITLE, "flyover": area.CFG.get("flyover") or []}
        rep["top_changed"] = new != top
        if new != top:
            f.write_text(json.dumps(new, separators=(",", ":")))
            gather_area()
        stage("the area's top: title and flyover into _area.json, the viewer's files gathered if it changed", t)
        rep["total_s"] = round(time.time() - T0, 2)
        return rep
    tail = "--publish" in argv and argv[argv.index("--publish") + 1] == "out" and "--status" not in argv and "--audit" not in argv
    done: dict = {}
    t_prep = time.time()

    def work(state):
        """The parts made and published; with `tail`, inside the export's run, which then writes the area's own files."""
        stage("prepare the area (pilot: present preparation, its slow pieces kept by what they read)", t_prep)
        rep["prepare"] = state.get("__nodes", {})
        from . import parts
        parts.setup(state)
        parts.load_variant(variant)
        st = store()
        b = core.Build(st, variant=variant, log="--log" in argv)
        if "--status" in argv:
            t = time.time()
            stale = {r: b.status(r, scope) for r in ("glb", "side")}
            stage("status (nothing made)", t)
            rep["stale"] = stale
            done['early'] = True
            return
        if "--audit" in argv:
            t = time.time()
            rules = ["bldg"] + parts.CELL_PARTS + ["glb", "side"]
            moved = {}
            for k in scope:
                for bid in parts.cell_bids(*k):
                    if b.audit("bldg", [bid]):
                        moved.setdefault("bldg", []).append(bid)
                for r in parts.CELL_PARTS + ["glb", "side"]:
                    if b.audit(r, [k]):
                        moved.setdefault(r, []).append(core._kname(k))
            stage("audit: every part of the scope made again and compared", t)
            rep["audit_moved"] = moved
            done['early'] = True
            return
        t = time.time()
        n = int(os.environ.get("PILOT_WORKERS", 0)) or max(1, min(len(scope), (os.cpu_count() or 2) - 2))
        if n <= 1 or len(scope) < 2:
            for k in scope:
                b.make("glb", k)
                b.make("side", k)
        else:                                                 # a pool over the cells, as the present export's _each: each
            global _POOL_ARGS                                 # worker a copy of this process, the area ready in it; the
            _POOL_ARGS = (st.root, variant, "--log" in argv)  # store's objects and records are per part, the refs handed back
            parts._rows()                                     # the index of the rows, made once before the fork
            for r_ in core.RULES.values():                    # and the fingerprint of each rule's code (core.reach)
                r_.code
            import multiprocessing
            with multiprocessing.get_context("fork").Pool(n) as pool:
                for got in pool.imap_unordered(_work, scope, chunksize=1):
                    st.take(got["touched"])
                    for k_ in ("made", "same", "back", "drift"):
                        getattr(b, k_).extend(tuple(x) for x in got[k_])
                    b.fresh.extend(got["fresh"])
                    for r_, s_ in got["seconds"].items():
                        b.seconds[r_] = b.seconds.get(r_, 0.0) + s_
        st.flush()
        rep["workers"] = n
        stage(f"check and make the parts of {len(scope)} cells ({n} worker(s))", t)
        rep["made"] = [list(x[:2]) for x in b.made]
        rep["same"] = [list(x[:2]) for x in b.same]
        rep["back"] = [list(x) for x in b.back]
        rep["why"] = sorted({x[2] for x in b.made + b.same})[:40]
        rep["drift"] = sorted({x[0] for x in b.drift})
        rep["fresh_count"] = len(b.fresh)
        rep["seconds_by_rule"] = {k: round(v, 2) for k, v in sorted(b.seconds.items(), key=lambda kv: -kv[1])}
        if "--publish" in argv:
            v = argv[argv.index("--publish") + 1]
            into = area.OUT if v == "out" else Path(v)
            t = time.time()
            rep["published"] = publish(st, scope, into, variant)
            stage(f"publish into {into}", t)
            if v == "out" and not tail:
                t = time.time()
                gather_area()
                stage("gather the viewer's files (index, collision, hours, lamps, parks, seats) from every side file", t)
    state = prepare.prepare(then=work if tail else None)
    if not tail:
        work(state)
    else:
        rep["stages"].append(["the export's own end: the area's heightfields, top, gathered files, gate leaf, ground classes",
                              round(state.get("__tail_s", 0.0), 2)])
    rep["prepare"] = state.get("__nodes", {})             # known only once the preparation has returned
    if done.get("early"):
        return rep
    if "--compare" in argv:
        v = argv[argv.index("--compare") + 1]
        t = time.time()
        rep["compare"] = compare(Path(argv[argv.index("--publish") + 1]) if "--publish" in argv and argv[argv.index("--publish") + 1] != "out" else area.OUT,
                                 area.OUT if v == "present" else Path(v), scope)
        stage("compare", t)
    rep["total_s"] = round(time.time() - T0, 2)
    return rep


_POOL_ARGS = None


def _work(key) -> dict:
    """One cell's glb and side, made in a worker (forked after the preparation)."""
    root, variant, log = _POOL_ARGS
    st = core.Store(root)
    b = core.Build(st, variant=variant, log=log)
    b.make("glb", key)
    b.make("side", key)
    return {"touched": st.touched, "made": b.made, "same": b.same, "back": b.back, "drift": b.drift, "fresh": b.fresh, "seconds": b.seconds}


def gather_area() -> None:
    """The viewer's files for the whole area, from every side file on disk and the area's top (gather.py): what the export
    does after its cells."""
    from .. import area, gather, shops
    sides = area.OUT / "sides"
    made = [json.loads(f.read_text()) for f in sorted(sides.glob("cell_*.json"), key=lambda f: tuple(int(v) for v in f.stem[5:].split("_")))]
    top = json.loads((sides / "_area.json").read_text())
    gather.write(area.OUT, shops.STATS.parent, made, top)


if __name__ == "__main__":
    from .. import area
    r = main(sys.argv[1:])
    for name, s in r["stages"]:
        print(f"{s:8.2f} s  {name}")
    for k in ("made", "same", "back"):
        if r.get(k) is not None:
            by = {}
            for x in r[k]:
                by[x[0]] = by.get(x[0], 0) + 1
            print(f"{k}: {len(r[k])} {by}")
    for k in ("top_changed", "drift", "why", "stale", "compare", "published", "audit_moved", "prepare", "seconds_by_rule"):
        if r.get(k):
            v = r[k]
            if k == "published":
                v = {"written": len(v["written"]), "kept": v["kept"], "files": v["written"][:12]}
            print(k, json.dumps(v)[:1500])
    out = Path(os.environ.get("PILOT_STORE", ROOT / "data" / "pilot" / area.NAME))
    out.mkdir(parents=True, exist_ok=True)
    (out / "last_build.json").write_text(json.dumps(r, indent=1, default=str))
