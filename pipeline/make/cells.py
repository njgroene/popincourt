"""An arrondissement's cells made from their parts (rules.py) through the store, and published into out/.

This is the export step. `pipeline.run --area <name>` (and `AREA=<name> python -m pipeline.export`) comes here through
`export.run`, unless the switch `OLD_EXPORT=1` sends it down the whole-cell path (`export.run_whole`).

    AREA=<area> uv run python -m pipeline.make.cells                      check every cell, make what is stale, publish into out/
    AREA=<area> uv run python -m pipeline.make.cells --status             what is stale, nothing made or written
    AREA=<area> uv run python -m pipeline.make.cells --audit [--scope c]  make every part again and list those whose output moved, and every node of the preparation made afresh and compared with what it gave
    AREA=<area> uv run python -m pipeline.make.cells --scope cell_3_-2,cell_4_-2 --force   make those cells' parts again, whatever their traces
    AREA=<area> uv run python -m pipeline.make.cells --variant <name>     build on a variant's side of the store (variants.py), nothing published
    AREA=<area> uv run python -m pipeline.make.cells --publish <dir> [--compare <dir>]   publish into a folder (not out/) and compare

Prints one line per stage with its seconds, then the parts made, found back and unchanged. Writes
data/store/<area>/last_build.json (read by the report).

How the export step decides whether to build at all (`export_step`): it does nothing, as the whole-cell path did,
when the index is on disk, nothing asked for a check, and `gate.json` (written by the last build) still describes what
is there: the same code (the export, every module it imports, this package), the same libraries and area config, the
same variant served, and the cells' and side files' names, sizes and times as that build left them. The runner
removes the index when a file the export reads is newer than it (rebuild.py), so an edit in interim/ or a hand file
is always checked; a file of out/cells or out/sides touched by anything else (the switch's path) is checked too.
Otherwise it runs the export's preparation (prepare.py), checks every part of every cell against its traces in the
store, makes those whose reads or code changed, in a pool of processes (`EXPORT_WORKERS`, as the whole-cell path: default cores - 2), writes a
cell's mesh and side file only where its bytes changed, and lets the export write the area's own files (capture.py).
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import time
from pathlib import Path

from ..gather import whole
from . import core, store as S

T0 = time.time()
ROOT = Path(__file__).resolve().parents[2]


def store() -> core.Store:
    return S.of()


def publish(st: core.Store, keys, into: Path, variant: str = "main") -> dict:
    """Write each cell's mesh and side file where the viewer (or the comparison) reads them, and its records
    (records.py) beside them: from the refs, a file only when its bytes changed. Returns {written, kept, records}."""
    from .. import grid
    from ..records import publish as publish_records
    S.own(into)
    cells, sides = into / "cells", into / "sides"
    cells.mkdir(parents=True, exist_ok=True)
    sides.mkdir(parents=True, exist_ok=True)
    gl, sd = st.refs("glb", variant), st.refs("side", variant)
    written, kept = [], 0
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
            whole(f, data)                                # beside it and moved into place: the map holds the mesh as a hard link
            written.append(f.name)
    rc = st.refs("records", variant)
    from . import records
    had = publish_records(into, {grid.cell_name(*k): st.get(rc[core._kname(k)]) for k in keys if core._kname(k) in rc},
                          [grid.cell_name(*k) for k in grid.cells()], records.about() if records.S else None)
    return {"written": written, "kept": kept, "records": had}


def _norm_counts(s):
    s = json.loads(json.dumps(s))
    s["counts"] = {k: {kk: v for kk, v in d.items() if v} for k, d in s.get("counts", {}).items()}
    s["counts"] = {k: d for k, d in s["counts"].items() if d}
    return s


def compare(a: Path, b: Path, keys) -> dict:
    """Cell by cell: the meshes byte for byte; the side files as data (the counts with their zeros left out: the
    whole-cell path's carry zeros that depend on which cells a worker made before)."""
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


def served() -> str:
    """The variant the viewer is served (variants.py `serve`), main by default."""
    f = S.home() / "served.json"
    return json.loads(f.read_text())["served"] if f.exists() else "main"


# ---------------------------------------------------------------- whether to build at all

def code_print() -> str:
    """The code the cells are made by: the export and every pipeline module it imports (export._code), and this package."""
    from .. import export, memo
    mine = {f"pipeline.make.{f.stem}": memo.digest(f.read_bytes()) for f in sorted(Path(__file__).parent.glob("*.py"))}
    mine["pipeline.records"] = memo.digest((Path(__file__).parents[1] / "records.py").read_bytes())
    return memo.digest(export._code(), mine)


def settings_print() -> str:
    from .. import area, memo
    files = [area.FILE, area.ORIGIN] + ([area.FRAME] if area.CITY else [])
    return memo.digest(memo.versions(), [(f.name, f.read_bytes() if f.exists() else b"") for f in files])


def out_stamp(out: Path | None = None) -> str:
    """The names, sizes and times of the files of out/cells, out/sides and out/records (less the records of what is painted
    on the walls, which another step writes; less the whole-cell path's record, and less the
    cells' index, which the runner takes away when a file the export reads is newer: that is no other path writing, and
    gate_holds asks for the index by itself): what a build left there, or what something else changed since. `out`:
    another area's out/ (a map checks its parts')."""
    from .. import area, memo
    out = out or area.OUT
    rows = []
    for d in (out / "cells", out / "sides", out / "records"):
        for f in sorted(d.iterdir()) if d.exists() else []:
            if f.is_file() and not f.name.startswith("_made_from") and not f.name.endswith(".walls.json") and not (d.name == "cells" and f.name == "index.json"):
                s = f.stat()
                rows.append((d.name, f.name, s.st_size, s.st_mtime_ns))
    return memo.digest(rows)


GATE = lambda: S.home() / "gate.json"


def one_print() -> str:
    """The digest of what a cell draws in the whole-cell path: the body of `one` inside export.run_whole, as the parser
    reads it (comments and spacing do not count). rules.ONE_SEEN holds the digest the rules were last set against: when
    they differ, `one` was changed and the parts may not draw what it now draws (the build says so)."""
    import ast
    from .. import memo
    t = ast.parse((ROOT / "pipeline" / "export.py").read_text())
    for n in ast.walk(t):
        if isinstance(n, ast.FunctionDef) and n.name == "run_whole":
            for m in ast.walk(n):
                if isinstance(m, ast.FunctionDef) and m.name == "one":
                    return memo.digest(ast.unparse(m))
    return ""


def gate_holds() -> tuple[bool, str]:
    """(whether the last build still describes what is on disk, why not)."""
    from .. import area
    f = GATE()
    if not (area.OUT / "cells" / "index.json").exists():
        return False, "no index (the runner removes it when a file the export reads is newer)"
    if not f.exists():
        return False, "no build of the store on record for this area"
    g = json.loads(f.read_text())
    if g.get("unchecked"):
        return False, "the last build checked only some cells (--cells, --at)"
    if g.get("variant") != served():
        return False, f"the variant served changed ({g.get('variant')} -> {served()})"
    if g.get("code") != code_print():
        return False, "the code changed (the export, a module it imports, or pipeline/make)"
    if g.get("settings") != settings_print():
        return False, "the libraries or the area's config changed"
    if g.get("out") != out_stamp():
        return False, "out/cells, out/sides or out/records changed since the last build (another path wrote there)"
    return True, ""


def _forget_whole_record(written: list[str]) -> int:
    """The whole-cell path's record (out/sides/_made_from.json) says what each cell was made from when IT made it: a
    cell written here since is no longer that, so its line goes, and the switch's path makes that cell again if it is
    thrown. Returns how many lines went."""
    from .. import export
    f = export.MADE_FROM
    if not f.exists():
        return 0
    names = {n.rsplit(".", 1)[0] for n in written}
    try:
        rec = json.loads(f.read_text())
    except Exception:
        return 0
    gone = [n for n in rec.get("cells", {}) if n in names]
    if gone:
        for n in gone:
            del rec["cells"][n]
        whole(f, json.dumps(rec, indent=0))
    return len(gone)


def export_step(force: bool = False, check: bool = False, only=None) -> dict:
    """The export step through the store. `check` (python -m pipeline.export): check every cell even if the gate holds.
    `only` (cells): check those cells and make their parts again whatever their traces; the others are checked at the next
    export. `force`: make every part again whatever its traces (with `only`, those cells')."""
    from .. import area, issues
    S.named()
    index_file = area.OUT / "cells" / "index.json"
    if not (force or check or only):
        ok, why = gate_holds()
        if ok:
            rep = {"nothing_to_do": True, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "total_s": round(time.time() - T0, 2)}
            _write_last(rep, keep_counts=True)
            print("export: nothing to do (the last build of the store still describes out/)", flush=True)
            return json.loads(index_file.read_text())
        print(f"export: checking every cell through the store ({why})", flush=True)
    argv = ["--publish", "out", "--variant", served()]
    if only:
        from .. import grid
        argv += ["--scope", ",".join(grid.cell_name(*k) for k in only)]
    else:
        argv += ["--scope", "all"]
    if force or only:
        argv.append("--force")
    issues.clear("export", "out_written_elsewhere")
    stale_out = GATE().exists() and json.loads(GATE().read_text()).get("out") != out_stamp()
    rep = main(argv)
    written = rep.get("published", {}).get("written", [])
    if stale_out and written:
        issues.found("out_written_elsewhere", f"{len(written)} cell file(s) of out/ were not the store's (written by the whole-cell path, or by hand, since the last build)",
                     fixed="written again from the store", step="export")
    _write_last(rep)
    made = {}
    for x in rep.get("made", []):
        made[x[0]] = made.get(x[0], 0) + 1
    print(f"export: {len(rep.get('made', []))} part(s) made {made}, {len(rep.get('back', []))} found in an older trace, "
          f"{len(rep.get('same', []))} made again unchanged, {rep.get('fresh_count', 0)} fresh; "
          f"{len(written)} file(s) written; {rep['total_s']} s", flush=True)
    return json.loads(index_file.read_text())


def _write_last(rep: dict, keep_counts: bool = False) -> None:
    f = S.own(S.home() / "last_build.json")
    f.parent.mkdir(parents=True, exist_ok=True)
    if keep_counts and f.exists():                        # a run with nothing to do keeps the last build's counts beside it
        last = json.loads(f.read_text())
        last["last_run"] = rep
        whole(f, json.dumps(last, indent=1, default=str))
        return
    whole(f, json.dumps({**rep, "last_run": {"nothing_to_do": False, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}}, indent=1, default=str))


# ---------------------------------------------------------------- the build

def main(argv) -> dict:
    from .. import area, grid
    from . import prepare, timing
    S.named()
    if area.PARTS:                                        # a map is put together (map.py), never built: its preparation
        raise SystemExit(f"{area.NAME} is a map of parts: set AREA to one of {area.PARTS}; the map is put together by "
                         f"pipeline.run --area {area.NAME} (pipeline.make.map)")
    rep = {"stages": [], "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    prepare.AUDIT["on"] = "--audit" in argv               # the nodes' calls kept, to be made afresh at the end
    stage = lambda name, t: rep["stages"].append([name, round(time.time() - t, 2)])
    stage("start python and import", T0)
    scope = sorted(grid.cells())
    if "--scope" in argv:
        v = argv[argv.index("--scope") + 1]
        if v != "all":
            scope = [tuple(int(x) for x in c.replace("cell_", "").split("_")) for c in v.split(",")]
    variant = argv[argv.index("--variant") + 1] if "--variant" in argv else "main"
    force = "--force" in argv
    into = None
    if "--publish" in argv:
        v = argv[argv.index("--publish") + 1]
        into = S.own(area.OUT if v == "out" else Path(v))
    if "--switch" in argv:                                # serve another variant: publish its refs, nothing made
        v = argv[argv.index("--switch") + 1]
        t = time.time()
        rep["published"] = publish(store(), scope, area.OUT, v)
        stage(f"switch to variant {v!r}: its cells written from the store", t)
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
            whole(f, json.dumps(new, separators=(",", ":")))
            gather_area()
        stage("the area's top: title and flyover into _area.json, the viewer's files gathered if it changed", t)
        rep["total_s"] = round(time.time() - T0, 2)
        return rep
    tail = into == area.OUT and "--status" not in argv and "--audit" not in argv
    from . import rules as rules_
    from .. import issues
    if tail:
        issues.clear("export", "one_changed")
    if one_print() != rules_.ONE_SEEN:                    # the whole-cell path's `one` changed since the rules were set against it
        msg = ("export.run_whole's `one` (what a cell draws) is not the one rules.py was last set against: a change made there "
               "is not drawn by the parts until it is made in rules.py too")
        print(f"export: {msg}", flush=True)
        rep["one_changed"] = True
        if tail:
            issues.found("one_changed", msg, step="export",
                         todo="make the same change in pipeline/make/rules.py (a source for what it reads, the rule that draws it), prove it with "
                              "OLD_EXPORT=1 against the default path (the same files), then set rules.ONE_SEEN to cells.one_print()")
    done: dict = {}
    t_prep = time.time()

    def work(state):
        """The parts made and published; with `tail`, inside the export's run, which then writes the area's own files."""
        timing.pause()                                    # the parts time themselves (the stages); the watch is on the preparation
        try:
            _work_in(state)
        finally:
            timing.resume()

    def _work_in(state):
        stage("prepare the area (the export's preparation, its slow pieces kept by what they read)", t_prep)
        from . import records, rules
        rules.setup(state)
        rules.load_variant(variant)
        st = store()
        b = core.Build(st, variant=variant, log="--log" in argv, force=force)
        if "--status" in argv:
            t = time.time()
            rep["stale"] = {r: b.status(r, scope) for r in ("glb", "side", "records")}
            stage("status (nothing made)", t)
            done["early"] = True
            return
        if "--audit" in argv:
            t = time.time()
            moved = {}
            for k in scope:
                for bid in rules.cell_bids(*k):
                    if b.audit("bldg", [bid]):
                        moved.setdefault("bldg", []).append(bid)
                for r in rules.CELL_PARTS + ["glb", "side", "records"]:
                    if b.audit(r, [k]):
                        moved.setdefault(r, []).append(core._kname(k))
            stage("audit: every part of the scope made again and compared", t)
            rep["audit_moved"] = moved
            t = time.time()
            from . import prepare as prepare_
            rep["audit_nodes"] = prepare_.audit_nodes()   # each node of the preparation made afresh and compared
            stage("audit: every node of the preparation made afresh and compared", t)
            done["early"] = True
            return
        t = time.time()
        rec = records.ready()                             # every element named and put to its cell, once, before the fork
        records._ign()
        rep["elements"] = {"named_twice": rec["clash"], "listed_twice_alike": rec["twins"], "left_to_neighbours": rec["beyond"]}
        if tail:
            issues.clear("export", "id_collision")
            if rec["clash"]:
                issues.found("id_collision", f"{len(rec['clash'])} id(s) are shared by two different elements: " + ", ".join(rec["clash"][:8]), n=len(rec["clash"]), step="export",
                             todo="both are in out/records, the second as `<id>~2`: give that kind of element a key that tells them apart (pipeline/make/records.py)")
        stage("name every element and put it to its cell (records.py)", t)
        t = time.time()
        n = int(os.environ.get("EXPORT_WORKERS", 0)) or max(1, min(len(scope), (os.cpu_count() or 2) - 2))
        if n <= 1 or len(scope) < 2:
            for k in scope:
                for r_ in ("glb", "side", "records"):
                    b.make(r_, k)
        else:                                                 # a pool over the cells, as the whole-cell path's _each: each
            global _POOL_ARGS                                 # worker a copy of this process, the area ready in it; the
            _POOL_ARGS = (st.root, variant, "--log" in argv, force)   # objects and records are per part, the refs handed back
            rules._rows()                                     # the index of the rows, made once before the fork
            for r_ in core.RULES.values():                    # and the fingerprint of each rule's code (core.reach)
                r_.code
            import multiprocessing
            with multiprocessing.get_context("fork").Pool(n) as pool:
                for got in pool.imap_unordered(_work, scope, chunksize=1):
                    st.take(got["touched"])
                    for k_ in ("made", "same", "back"):
                        getattr(b, k_).extend(tuple(x) for x in got[k_])
                    b.fresh.extend(got["fresh"])
                    for r_, s_ in got["seconds"].items():
                        b.seconds[r_] = b.seconds.get(r_, 0.0) + s_
        st.flush()
        rep["workers"] = n
        rep["cells"] = len(scope)
        stage(f"check and make the parts of {len(scope)} cells ({n} worker(s))", t)
        rep["made"] = [list(x[:2]) for x in b.made]
        rep["same"] = [list(x[:2]) for x in b.same]
        rep["back"] = [list(x) for x in b.back]
        rep["why"] = sorted({x[2] for x in b.made + b.same})[:40]
        rep["fresh_count"] = len(b.fresh)
        rep["seconds_by_rule"] = {k: round(v, 2) for k, v in sorted(b.seconds.items(), key=lambda kv: -kv[1])}
        if into == area.OUT and variant != served():
            rep["published"] = {"written": [], "kept": 0, "note": f"variant {variant} is not served: nothing published (variants serve)"}
        elif into is not None:
            t = time.time()
            rep["published"] = publish(st, scope, into, variant)
            stage(f"publish into {into}", t)
    timing.start()                                        # MAKE_TIMING=1: the preparation's seconds by statement (timing.py)
    state = prepare.prepare(then=work if tail else None)
    if not tail:
        work(state)
    lines = timing.stop()
    if lines is not None:
        rep["prepare_lines"] = lines
    else:
        rep["stages"].append(["the export's own end: the area's heightfields, top, gathered files, gate leaf, ground classes",
                              round(state.get("__tail_s", 0.0), 2)])
    rep["prepare"] = state.get("__nodes", {})             # known only once the preparation has returned
    if tail and not done.get("early"):                    # what out/ now is: the gate of the next export, and the whole-cell
        t = time.time()                                   # path's record cleared of the cells written here
        rep["whole_record_lines_dropped"] = _forget_whole_record(rep.get("published", {}).get("written", []))
        whole(GATE(), json.dumps({"code": code_print(), "settings": settings_print(), "variant": served(), "out": out_stamp(),
                                      "unchecked": len(scope) != len(grid.cells()) or variant != served(),
                                      "at": time.strftime("%Y-%m-%dT%H:%M:%S")}))
        stage("the gate of the next export (gate.json)", t)
    if done.get("early"):
        rep["total_s"] = round(time.time() - T0, 2)
        return rep
    if "--compare" in argv:
        v = argv[argv.index("--compare") + 1]
        t = time.time()
        rep["compare"] = compare(into or area.OUT, Path(v), scope)
        stage("compare", t)
    rep["total_s"] = round(time.time() - T0, 2)
    return rep


_POOL_ARGS = None


def _work(key) -> dict:
    """One cell's glb and side, made in a worker (forked after the preparation)."""
    root, variant, log, force = _POOL_ARGS
    st = core.Store(root)
    b = core.Build(st, variant=variant, log=log, force=force)
    for r_ in ("glb", "side", "records"):
        b.make(r_, key)
    return {"touched": st.touched, "made": b.made, "same": b.same, "back": b.back, "fresh": b.fresh, "seconds": b.seconds}


def gather_area() -> None:
    """The viewer's files for the whole area, from every side file on disk and the area's top (gather.py): what the export
    does after its cells."""
    from .. import area, gather, shops
    sides = area.OUT / "sides"
    made = [json.loads(f.read_text()) for f in sorted(sides.glob("cell_*.json"), key=lambda f: tuple(int(v) for v in f.stem[5:].split("_")))]
    top = json.loads((sides / "_area.json").read_text())
    gather.write(area.OUT, shops.STATS.parent, made, top)


if __name__ == "__main__":
    S.arrondissement()
    r = main(sys.argv[1:])
    for name, s in r["stages"]:
        print(f"{s:8.2f} s  {name}")
    for k in ("made", "same", "back"):
        if r.get(k) is not None:
            by = {}
            for x in r[k]:
                by[x[0]] = by.get(x[0], 0) + 1
            print(f"{k}: {len(r[k])} {by}")
    for k in ("top_changed", "why", "stale", "compare", "published", "audit_moved", "audit_nodes", "prepare", "seconds_by_rule"):
        if r.get(k):
            v = r[k]
            if k == "published":
                v = {"written": len(v["written"]), "kept": v["kept"], "files": v["written"][:12]}
            print(k, json.dumps(v)[:1500])
    if "--status" not in sys.argv and "--audit" not in sys.argv:
        _write_last(r)
