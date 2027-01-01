"""Stage 2, the exam like for like on all of paris11's 242 cells: each edit made in two copies of the repository, the
present pipeline's (PRESENT, its export step) and the pilot's (PILOT, build.py over every cell), one after the other,
never at the same time; each taken back and run again.

    uv run python -m pipeline.pilot.exam2 <present root> <pilot root> 1 2 3 4a 4b 5a 5b 6 7 10a

Present: `pipeline.run --area paris11 [steps before] export [steps after]`. Pilot: `pipeline.pilot.build --scope all
--publish out` (the same steps before and after, run by the present pipeline). For each side: seconds, cells made,
files of out/cells and out/sides that changed. Writes docs/pilot/exam2/<n>.json in the pilot root's docs.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

BEFORE = {"10a": ["landmarks"], "10b": ["landmarks"]}
AFTER = {"1": ["doors"]}
BUMP = {"3": "trees", "4a": "bldg", "4b": "bldg", "5b": "metro"}      # the pilot's rule whose code the edit changes


def sh(args, cwd, **env):
    t = time.time()
    p = subprocess.run(args, cwd=cwd, env={**os.environ, "AREA": "paris11", **env}, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return p.returncode, round(time.time() - t, 2), p.stdout + p.stderr


def snap(root: Path) -> dict:
    out = root / "data" / "areas" / "paris11" / "out"
    return {f"{d}/{f.name}": hashlib.blake2b(f.read_bytes(), digest_size=12).hexdigest()
            for d in ("cells", "sides") for f in sorted((out / d).glob("cell_*"))}


def side(root: Path, n: str, kind: str, version: int, logdir: Path) -> dict:
    """Run one side once: the steps before, the cells, the steps after. kind: present or pilot."""
    s0 = snap(root)
    runs = []
    if BEFORE.get(n):
        rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", *BEFORE[n]], root)
        runs.append({"what": " ".join(BEFORE[n]), "exit": rc, "s": s})
    if kind == "present":
        rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", "export"], root)
        m = re.search(r"export: (\d+) of (\d+) cells made[^\n]*", log)
        runs.append({"what": "export", "exit": rc, "s": s, "line": m.group(0) if m else None, "made": int(m.group(1)) if m else (0 if "export" in log else None)})
    else:
        # stage 2 first pass: the rule's version bumped by hand (BUMP); since core.reach the code is seen by itself (EXAM_BUMP=0)
        env = {"PILOT_VERSION": f"{BUMP[n]}:{version}"} if n in BUMP and version and os.environ.get("EXAM_BUMP", "1") == "1" else {}
        args = ["uv", "run", "python", "-m", "pipeline.pilot.build", "--scope", "all", "--publish", "out"]
        rc, s, log = sh(args, root, **env)
        lb = json.loads((root / "data" / "pilot" / "paris11" / "last_build.json").read_text()) if rc == 0 else {}
        by = {}
        for x in lb.get("made", []):
            by[x[0]] = by.get(x[0], 0) + 1
        runs.append({"what": "build", "exit": rc, "s": s, "env": env, "made": len(lb.get("made", [])), "made_by_rule": by,
                     "cells_remade": len({x[1] for x in lb.get("made", []) if x[0] == "glb"}), "same": len(lb.get("same", [])),
                     "back": len(lb.get("back", [])), "stages": lb.get("stages"), "prepare": lb.get("prepare")})
        if n == "6":
            rc, s, log2 = sh(["uv", "run", "python", "-m", "pipeline.pilot.build", "--top"], root)
            runs.append({"what": "top", "exit": rc, "s": s})
            log += log2
    if AFTER.get(n):
        rc, s, log3 = sh(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11", *AFTER[n]], root)
        runs.append({"what": " ".join(AFTER[n]), "exit": rc, "s": s})
    (logdir / f"{kind}_{n}_{'v' + str(version) if version else 'back'}.log").write_text(log)
    s1 = snap(root)
    changed = sorted(k for k in s0 if s0[k] != s1.get(k))
    return {"runs": runs, "s": round(sum(r["s"] for r in runs), 2), "changed": changed}


def edit(root: Path, cmd: str, n: str):
    rc, s, log = sh(["uv", "run", "python", "-m", "pipeline.pilot.edits", cmd, n], root)
    if rc:
        raise SystemExit(log)


if __name__ == "__main__":
    present, pilot = Path(sys.argv[1]), Path(sys.argv[2])
    out = pilot / "docs" / "pilot" / "exam2"
    logs = pilot.parent / "s2logs" / "exam2"
    out.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    v0 = int(os.environ.get("EXAM_V", "20"))
    for n in sys.argv[3:]:
        rep = {"edit": n}
        for kind, root in (("present", present), ("pilot", pilot)):
            if kind not in os.environ.get("EXAM_SIDES", "present,pilot"):
                continue
            edit(root, "apply", n)
            a = side(root, n, kind, v0, logs)
            edit(root, "revert", n)
            b = side(root, n, kind, 0, logs)
            rep[kind] = {"edit": a, "back": b}
        (out / f"{n}{os.environ.get('EXAM_TAG', '')}.json").write_text(json.dumps(rep, indent=1))
        f = lambda k, w: f"{rep[k][w]['s']} s, {len(rep[k][w]['changed'])} files" if k in rep else "not run"
        print(f"edit {n}: present {f('present', 'edit')} (back {f('present', 'back')}); pilot {f('pilot', 'edit')} (back {f('pilot', 'back')})", flush=True)
