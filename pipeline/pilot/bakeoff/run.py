"""Run the bake-off's scenarios on one of the three cores, each scenario in a fresh process (as a build is run).

    data/pilot/bakeoff-venv/bin/python -m pipeline.pilot.bakeoff.run <ours|redun|dagster>

Scenarios, in order, on the table copied from the trees step (common.py):
  cold      everything made from nothing
  noop      nothing changed
  height    one tree a metre taller (cell 3_-7): that cell's part and that cell, nothing else
  unread    a column the rule does not read changed: nothing
  bump      the trees rule's version bumped, its output the same: every part made, no cell (identical output stops)
  scoped    an edit in cell 3_-7 with only cell 2_-5 asked for: nothing made; then status of the region
  undo      the table as it was: back to the first outputs
Writes docs/pilot/bakeoff/<core>.json.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CORE = {"ours": "pipeline.pilot.bakeoff.ours", "redun": "pipeline.pilot.bakeoff.with_redun", "dagster": "pipeline.pilot.bakeoff.with_dagster"}


def child(core: str, what: str, env=None) -> dict:
    code = f"""
import json, time, sys
t0 = time.time()
import importlib
from pipeline.pilot.bakeoff import common as C
m = importlib.import_module({CORE[core]!r})
t1 = time.time()
what = {what!r}
if what.startswith('scoped'):
    r = m.build([(2, -5)])
else:
    r = m.build()
t2 = time.time()
st = None
if what == 'scoped' and hasattr(m, 'status'):
    st = m.status()
elif what == 'scoped' and hasattr(m, 'stale'):
    st = m.stale(m.instance())
print('RESULT' + json.dumps({{'import_s': round(t1 - t0, 2), 'build_s': round(t2 - t1, 2), 'made': [list(map(str, x)) for x in r['made']],
                              'same': [list(map(str, x)) for x in r.get('same', [])], 'sliced': r.get('sliced'), 'status': st}}, default=str))
"""
    t = time.time()
    p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "AREA": "paris11", **(env or {})}, capture_output=True, text=True)
    wall = round(time.time() - t, 2)
    line = [ln for ln in p.stdout.splitlines() if ln.startswith("RESULT")]
    if not line:
        return {"error": (p.stdout + p.stderr)[-1500:], "wall_s": wall}
    out = json.loads(line[0][6:])
    out["wall_s"] = wall
    return out


def main(core: str) -> dict:
    from pipeline.pilot.bakeoff import common as C
    for d in ("ours", "redun", "dagster"):
        if d == core:
            shutil.rmtree(C.DIR / d, ignore_errors=True)
    C.edit("undo")
    res = {}
    res["cold"] = child(core, "cold")
    res["noop"] = child(core, "noop")
    res["height_cell"] = C.edit("height")
    res["height"] = child(core, "height")
    C.edit("undo")
    res["undo1"] = child(core, "undo")
    C.edit("unread")
    res["unread"] = child(core, "unread")
    C.edit("undo")
    res["bump"] = child(core, "bump", {"BAKE_VERSION": "2"})
    C.edit("height")
    res["scoped"] = child(core, "scoped", {"BAKE_VERSION": "2"})
    C.edit("undo")
    res["undo"] = child(core, "undo", {"BAKE_VERSION": "2"})
    out = ROOT / "docs" / "pilot" / "bakeoff"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{core}.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    r = main(sys.argv[1])
    for k, v in r.items():
        if isinstance(v, dict):
            made = v.get("made", [])
            print(f"{k:8s} wall {v.get('wall_s')} s import {v.get('import_s')} build {v.get('build_s')}  made {len(made)}: "
                  f"{sorted(set(m[0] for m in made))} same {len(v.get('same', []))} sliced {v.get('sliced')}"
                  + (f"  status {len(v['status']) if isinstance(v['status'], dict) else v['status']}" if v.get('status') is not None else "")
                  + (f"  ERROR {v['error'][-600:]}" if v.get("error") else ""))
