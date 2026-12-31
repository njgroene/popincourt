"""Part D, the pilot: each exam edit made, the pilot build run on it (parts, cells published into out/, the viewer's files
gathered), the checks it calls for planned, the edit taken back and the build run again, which must put every file back.

    uv run python -m pipeline.pilot.exam_pilot 1 2 3 4 5a 5b 6 7 8 9 10a 10b 10c

Writes docs/pilot/exam/pilot_e<n>.json. Runs in its own copy of the repository (it rewrites data/areas/paris11/out).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import checks, region

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "areas" / "paris11" / "out"
DOCS = ROOT / "docs" / "pilot" / "exam"
PILOT = ROOT / "data" / "pilot" / "paris11"
STREET = ("POLYGON ((653598.7 6862737.1, 653765.9 6862835.3, 653880 6862908.1, 653899.1 6862909.5, 653913.6 6862896.9, 653916.2 6862885, "
          "653911.5 6862871.3, 653877.7 6862846.5, 653791.9 6862792.6, 653625.9 6862695.2, 653614.2 6862691.8, 653602.3 6862694.3, "
          "653589.7 6862708.7, 653590.9 6862727.8, 653598.7 6862737.1))")
CIRQUE = "landmark:SURFACTI0000000216601009:0"
OFF = int(os.environ.get("EXAM_V", "0"))      # added to the bumped versions, so that a second exam finds no trace of the first
START = {"cell_0_0", "cell_1_0", "cell_0_1", "cell_-1_0", "cell_0_-1"}


def env(**kw):
    e = {**os.environ, "AREA": "paris11"}
    e.update({k: str(v) for k, v in kw.items()})
    return e


def sh(args, **kw) -> tuple[int, float, str]:
    t = time.time()
    p = subprocess.run(args, cwd=ROOT, env=env(**kw), stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return p.returncode, round(time.time() - t, 2), (p.stdout + p.stderr)[-3000:]


def edit(cmd, n):
    rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.pilot.edits", cmd, n])
    if rc:
        raise SystemExit(log)


def build(*args, store=None, **kw) -> dict:
    extra = {"PILOT_STORE": store} if store else {}
    rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.pilot.build", *args], **extra, **kw)
    lb = Path(store or PILOT) / "last_build.json"
    r = json.loads(lb.read_text()) if rc == 0 else {}
    made = r.get("made", [])
    by = {}
    for x in made:
        by[x[0]] = by.get(x[0], 0) + 1
    return {"args": list(args), "env": kw, "exit": rc, "wall_s": s, "stages": r.get("stages"), "made": len(made), "made_by_rule": by,
            "cells_remade": sorted({x[1] for x in made if x[0] == "glb"}), "same": len(r.get("same", [])), "back": len(r.get("back", [])),
            "drift": r.get("drift"), "why": r.get("why"), "published": {"written": (r.get("published") or {}).get("written")},
            "compare": r.get("compare"), "stale": r.get("stale"), "audit_moved": r.get("audit_moved"), "prepare": r.get("prepare"),
            "seconds_by_rule": r.get("seconds_by_rule"), "log": log[-800:] if rc else ""}


def snap() -> dict:
    """The hashes of the region's cells and side files, and of the viewer's gathered files."""
    h = {}
    for k in region.cells():
        n = f"cell_{k[0]}_{k[1]}"
        for f in (OUT / "cells" / f"{n}.glb", OUT / "sides" / f"{n}.json"):
            h[str(f.relative_to(OUT))] = hashlib.blake2b(f.read_bytes(), digest_size=12).hexdigest() if f.exists() else None
    for f in sorted(OUT.glob("*.json")) + sorted(OUT.glob("*.bin")):
        h[f.name] = hashlib.blake2b(f.read_bytes(), digest_size=12).hexdigest()
    return h


def sides() -> dict:
    return {f.stem: json.loads(f.read_text()) for f in (OUT / "sides").glob("cell_*.json")}


def street_cells() -> str:
    import shapely
    from .. import grid
    s = shapely.from_wkt(STREET)
    return ",".join(f"cell_{ix}_{iy}" for ix, iy in region.cells() if grid.cell_box(ix, iy).intersects(s))


def one(n: str) -> dict:
    rep = {"edit": n, "runs": []}
    s0, d0 = snap(), sides()
    t_apply = time.time()
    run = lambda label, *a, **kw: rep["runs"].append({"label": label, **build(*a, **kw)}) or rep["runs"][-1]
    if n in ("1", "2", "6", "7"):
        edit("apply", n)
        run("edit", "--publish", "out")
        if n == "6":
            r = run("edit: the area's top (title, flyover)", "--top")
        d1 = sides()
        edit("revert", n)
        run("back", "--publish", "out")
        if n == "6":
            run("back: the area's top", "--top")
    elif n == "3":
        edit("apply", n)
        run("edit (trees:2)", "--publish", "out", PILOT_VERSION=f"trees:{2 + OFF}")
        d1 = sides()
        edit("revert", n)
        run("back (trees:1)", "--publish", "out")
    elif n == "4":
        cells = street_cells()
        rep["street_cells"] = cells.split(",")
        edit("apply", "4a")
        run("4a: one street, scope its cells (bldg:2)", "--scope", cells, "--publish", "out", PILOT_VERSION=f"bldg:{2 + OFF}")
        run("4a: status of the rest of the region", "--status", PILOT_VERSION=f"bldg:{2 + OFF}")
        d1 = sides()
        edit("revert", "4a")
        edit("apply", "4b")
        run("4b: rolled out, the region (bldg:3)", "--publish", "out", PILOT_VERSION=f"bldg:{3 + OFF}")
        edit("revert", "4b")
        run("back (bldg:1)", "--publish", "out")
    elif n == "5a":
        edit("apply", n)
        run("edit, no version bump", "--publish", "out")
        run("audit of the region", "--audit")
        d1 = sides()
        edit("revert", n)
        run("back", "--publish", "out")
    elif n == "5b":
        edit("apply", n)
        run("edit (metro:2)", "--publish", "out", PILOT_VERSION=f"metro:{2 + OFF}")
        d1 = sides()
        edit("revert", n)
        run("back (metro:1)", "--publish", "out")
    elif n == "8":
        c = next(iter(region.cells()))
        run("status (trees:3)", "--status", PILOT_VERSION=f"trees:{3 + OFF}")
        run("served meanwhile: nothing made, the old cells stay", "--status")
        run("build here: one cell", "--scope", f"cell_{c[0]}_{c[1]}", "--publish", "out", PILOT_VERSION=f"trees:{3 + OFF}")
        run("status after one cell", "--status", PILOT_VERSION=f"trees:{3 + OFF}")
        run("build the region", "--publish", "out", PILOT_VERSION=f"trees:{3 + OFF}")
        run("build everywhere (242 cells, status only)", "--scope", "all", "--status", PILOT_VERSION=f"trees:{3 + OFF}")
        d1 = sides()
        run("back (trees:1)", "--publish", "out")
    elif n == "9":
        a, b = ROOT / "data" / "pilot" / "cold_a", ROOT / "data" / "pilot" / "cold_b"
        for d in (a, b):
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True)
        run("cold build A (empty store)", "--publish", str(a / "pub"), "--compare", str(OUT), store=str(a))
        run("cold build B (empty store)", "--publish", str(b / "pub"), "--compare", str(a / "pub"), store=str(b))
        d1 = d0
    elif n == "10a":
        edit("apply", n)
        rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", "landmarks"])
        rep["runs"].append({"label": "present step: landmarks", "exit": rc, "wall_s": s, "log": log[-600:]})
        run("edit", "--publish", "out")
        d1 = sides()
        edit("revert", n)
        rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", "landmarks"])
        rep["runs"].append({"label": "present step: landmarks (back)", "exit": rc, "wall_s": s, "log": log[-600:]})
        run("back", "--publish", "out")
    elif n == "10b":
        edit("apply", "10a")
        sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", "landmarks"])
        run("variant 'remodel' built beside main", "--variant", "remodel")
        edit("revert", "10a")
        sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", "landmarks"])
        run("main is still served: check", "--publish", "out")
        rep["switch"] = []
        for v in ("remodel", "main", "remodel", "main"):
            rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.pilot.build", "--switch", v])
            rep["switch"].append({"to": v, "exit": rc, "wall_s": s, "log": log[-600:]})
        d1 = d0
    elif n == "10c":
        from . import foreign
        g = PILOT / "foreign" / "drum.glb"
        g.parent.mkdir(parents=True, exist_ok=True)
        p, i = foreign.drum()
        foreign.write_plain_glb(g, p, i)
        (PILOT / "foreign.json").write_text(json.dumps({CIRQUE: {"glb": str(g), "yaw_deg": 0}}))
        run("the Cirque's part replaced by an outside mesh", "--publish", "out")
        d1 = sides()
        (PILOT / "foreign.json").unlink()
        run("back", "--publish", "out")
    else:
        raise SystemExit(f"no edit {n}")
    s1 = snap()
    rep["edit_to_viewer_s"] = rep["runs"][0].get("wall_s") if rep["runs"] else None
    rep["restored"] = s1 == s0
    rep["not_restored"] = sorted(k for k in set(s0) | set(s1) if s0.get(k) != s1.get(k))
    rep["checks"] = checks.plan(d0, d1, start_cells=START)
    rep["total_s"] = round(time.time() - t_apply, 2)
    return rep


if __name__ == "__main__":
    DOCS.mkdir(parents=True, exist_ok=True)
    for n in sys.argv[1:]:
        r = one(n)
        (DOCS / f"pilot_e{n}.json").write_text(json.dumps(r, indent=1, default=str))
        line = "; ".join(f"{x['label']}: exit {x['exit']} {x['wall_s']} s made {x.get('made')} back {x.get('back')}" for x in r["runs"])
        print(f"edit {n}: {line}; restored {r['restored']} {r['not_restored'][:6]}", flush=True)
