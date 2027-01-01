"""Stage 2, the edits on the map: each edit made in paris11, then the map `paris` put together, in two copies of the
repository one after the other: the whole pipeline's (the arrondissement's export, then compose) and the parts's
(build.py over paris11's cells, then mapcompose.py, which follows the parts' stores).

    uv run python -m pipeline.make.exams.exam_map <whole root> <parts root> 2 3 7 10a

For each side and each run: seconds of the arrondissement's run and of the map's, cells remade in paris11, and the
map's cells (meshes and the side digests compose records) that changed. The steps after compose that look at the
whole map (path check, mini map, métro, traffic, quarters) are the same on both sides and are not run. Writes
docs/parts/exam_map/<n>.json in the parts root's docs; every request goes to a dead proxy.
"""
from __future__ import annotations

# Phase 0a: "whole" (the present pipeline of stage 2) is the switch back to the whole-cell path (OLD_EXPORT=1), "parts" the build through the store.

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .exam2 import BEFORE, AFTER

NET = {"HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "", "no_proxy": ""}


def sh(args, cwd, area):
    t = time.time()
    p = subprocess.run(args, cwd=cwd, env={**os.environ, **NET, "AREA": area}, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return p.returncode, round(time.time() - t, 2), p.stdout + p.stderr


def snap(root: Path) -> dict:
    out = root / "data" / "areas" / "paris" / "out"
    rec = json.loads((root / "data" / "areas" / "paris" / "interim" / "compose.json").read_text())
    cells = {f.name: hashlib.blake2b(f.read_bytes(), digest_size=12).hexdigest() for f in sorted((out / "cells").glob("cell_*.glb"))}
    return {"cells": cells, "sides": rec.get("side_digests", {}),
            "files": {f: hashlib.blake2b((out / f).read_bytes(), digest_size=12).hexdigest() for f in
                      ("collision.json", "hours.json", "lamps.json", "lit.json", "parks.json", "cells/index.json", "cells/ground.bin", "shade.png")
                      if (out / f).exists()}}


def side(root: Path, n: str, kind: str, logdir: Path, tag: str) -> dict:
    os.environ["OLD_EXPORT"] = "1" if kind == "whole" else ""   # since phase 0a the whole side is the switch
    s0 = snap(root)
    runs, log = [], ""
    for steps in [BEFORE.get(n)] if BEFORE.get(n) else []:
        rc, s, lg = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", *steps], root, "paris11")
        runs.append({"what": " ".join(steps), "exit": rc, "s": s})
        log += lg
    if kind == "whole":
        rc, s, lg = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", "export"], root, "paris11")
        m = re.search(r"export: (\d+) of (\d+) cells made[^\n]*", lg)
        runs.append({"what": "export", "exit": rc, "s": s, "line": m.group(0) if m else None, "cells_remade": int(m.group(1)) if m else None})
        log += lg
        rc, s, lg = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris", "compose"], root, "paris")
        runs.append({"what": "compose", "exit": rc, "s": s})
        log += lg
    else:
        rc, s, lg = sh(["uv", "run", "python", "-m", "pipeline.make.cells", "--scope", "all", "--publish", "out"], root, "paris11")
        lb = json.loads((root / "data" / "store" / "paris11" / "last_build.json").read_text()) if rc == 0 else {}
        runs.append({"what": "build", "exit": rc, "s": s, "parts_made": len(lb.get("made", [])),
                     "cells_remade": len({x[1] for x in lb.get("made", []) if x[0] == "glb"})})
        log += lg
        rc, s, lg = sh(["uv", "run", "python", "-m", "pipeline.make.map"], root, "paris")
        m = re.search(r"cells taken again: (\d+)", lg)
        runs.append({"what": "mapcompose", "exit": rc, "s": s, "taken_again": int(m.group(1)) if m else None})
        log += lg
    for steps in [AFTER.get(n)] if AFTER.get(n) else []:
        rc, s, lg = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", *steps], root, "paris11")
        runs.append({"what": " ".join(steps), "exit": rc, "s": s})
        log += lg
    (logdir / f"map_{kind}_{n}_{tag}.log").write_text(log)
    s1 = snap(root)
    return {"runs": runs, "s": round(sum(r["s"] for r in runs), 2),
            "map_cells_changed": sorted(k for k in s1["cells"] if s0["cells"].get(k) != s1["cells"][k]),
            "map_sides_changed": sorted(k for k in s1["sides"] if s0["sides"].get(k) != s1["sides"][k]),
            "map_files_changed": sorted(k for k in s1["files"] if s0["files"].get(k) != s1["files"][k])}


def edit(root: Path, cmd: str, n: str):
    rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.make.exams.edits", cmd, n], root, "paris11")
    if rc:
        raise SystemExit(log)


if __name__ == "__main__":
    whole, parts = Path(sys.argv[1]), Path(sys.argv[2])
    out = parts / "docs" / "pilot" / "exam_map"
    logs = parts.parent / "s2logs" / "exam_map"
    out.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    for n in sys.argv[3:]:
        rep = {"edit": n}
        for kind, root in (("whole", whole), ("parts", parts)):
            if kind not in os.environ.get("EXAM_SIDES", "whole,parts"):
                continue
            edit(root, "apply", n)
            a = side(root, n, kind, logs, "edit")
            edit(root, "revert", n)
            b = side(root, n, kind, logs, "back")
            rep[kind] = {"edit": a, "back": b}
        (out / f"{n}.json").write_text(json.dumps(rep, indent=1))
        f = lambda k, w: (f"{rep[k][w]['s']} s, {len(rep[k][w]['map_cells_changed'])} map cells, {len(rep[k][w]['map_sides_changed'])} sides"
                          if k in rep else "not run")
        print(f"edit {n}: whole {f('whole', 'edit')} (back {f('whole', 'back')}); parts {f('parts', 'edit')} (back {f('parts', 'back')})", flush=True)
