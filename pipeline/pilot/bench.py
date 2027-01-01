"""Time the present chain after an edit, stage by stage, and say what was remade (pilot, part A).

    uv run python -m pipeline.pilot.bench <label> [--checks smoke,metro,...] [--no-paris] [--no-checks]

Runs, one after the other, as AGENTS.md has them: `pipeline.run --area paris11` (each step's seconds from its own
log), `pipeline.run --area paris` (compose and the map's steps), the viewer build (AREA=paris11), and each check
script of step 7 on that build. Before and after, every file under data/areas/paris11/out and data/areas/paris/out
is fingerprinted, so the record says which files changed, and how many of the pilot region's cells. Writes
docs/pilot/bench/<label>.json. Downloads nothing (every step finds its input on disk).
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

ROOT = Path(__file__).resolve().parents[2]
OUTS = {"paris11": ROOT / "data/areas/paris11/out", "paris": ROOT / "data/areas/paris/out"}
BENCH = ROOT / "docs/pilot/bench"
SHOTS = Path(os.environ.get("PILOT_SHOTS", "/tmp/pilot-shots"))
CHECKS = ["smoke", "metro", "markets", "life", "parks", "bridges", "sound", "clock", "hours"]   # quays: paris11 has no lower quay


def snapshot() -> dict:
    out = {}
    for name, d in OUTS.items():
        for f in d.rglob("*"):
            if f.is_file():
                st = f.stat()
                out[f"{name}/{f.relative_to(d)}"] = (st.st_size, st.st_mtime_ns, hashlib.blake2b(f.read_bytes(), digest_size=12).hexdigest())
    return out


def changed(a: dict, b: dict) -> list[str]:
    return sorted(k for k in set(a) | set(b) if (a.get(k) or (0, 0, ""))[2] != (b.get(k) or (0, 0, ""))[2])


def timed(cmd, env=None, cwd=ROOT, log=None):
    t = time.time()
    r = subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    s = round(time.time() - t, 1)
    if log:
        log.write_text(r.stdout + "\n--- stderr ---\n" + r.stderr)
    return s, r.returncode, r.stdout + r.stderr


def steps(text: str) -> dict:
    return {m.group(1): float(m.group(2)) for m in re.finditer(r"^([a-z_]+)\s+([0-9.]+) s$", text, re.M)}


def main(label: str, checks=CHECKS, paris=True) -> dict:
    BENCH.mkdir(parents=True, exist_ok=True)
    logs = BENCH / "logs"
    logs.mkdir(exist_ok=True)
    region = set(json.loads((ROOT / "pipeline/pilot/region.json").read_text())["cells"])
    rec = {"label": label, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "stages": []}
    before = snapshot()
    s, code, text = timed(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris11"], log=logs / f"{label}.paris11.log")
    m = re.search(r"export: (\d+) of (\d+) cells made([^\n]*)", text)
    rec["stages"].append({"stage": "run paris11", "s": s, "exit": code, "steps": steps(text), "export": m.group(0) if m else None})
    if paris:
        s, code, text = timed(["uv", "run", "python", "-m", "pipeline.run", "--area", "paris"], log=logs / f"{label}.paris.log")
        m = re.search(r"compose +\S+ +[0-9.]+ s +([^\n]*)", text)
        rec["stages"].append({"stage": "run paris", "s": s, "exit": code, "steps": steps(text), "compose": m.group(1)[:400] if m else None})
    after = snapshot()
    ch = changed(before, after)
    cells_ = sorted({Path(k).stem for k in ch if k.startswith("paris11/cells/") and k.endswith(".glb")})
    rec["changed_files"] = {"paris11": [k for k in ch if k.startswith("paris11/")], "paris": [k for k in ch if k.startswith("paris/")]}
    rec["paris11_cells_changed"] = cells_
    rec["region_cells_changed"] = sorted(set(cells_) & region)
    s, code, _ = timed(["npm", "run", "build"], env={"AREA": "paris11"}, cwd=ROOT / "web", log=logs / f"{label}.build.log")
    rec["stages"].append({"stage": "viewer build (paris11)", "s": s, "exit": code})
    for c in checks:
        args = ["node", f"scripts/{c}.mjs"] + ([] if c == "smoke" else [str(SHOTS / c), "paris11"])
        s, code, text = timed(args, env={"AREA": "paris11"}, cwd=ROOT / "web", log=logs / f"{label}.{c}.log")
        rec["stages"].append({"stage": f"check {c}", "s": s, "exit": code, "fails": len(re.findall(r"^FAIL", text, re.M))})
    rec["total_s"] = round(sum(x["s"] for x in rec["stages"]), 1)
    (BENCH / f"{label}.json").write_text(json.dumps(rec, indent=1))
    return rec


if __name__ == "__main__":
    a = sys.argv[1:]
    chk = CHECKS
    if "--checks" in a:
        chk = a[a.index("--checks") + 1].split(",")
    if "--no-checks" in a:
        chk = []
    r = main(a[0], chk, "--no-paris" not in a)
    for x in r["stages"]:
        print(f"{x['stage']:28s} {x['s']:7.1f} s  exit {x['exit']}" + (f"  FAIL x{x['fails']}" if x.get("fails") else ""))
    print("cells changed (paris11):", len(r["paris11_cells_changed"]), "of which in the region:", len(r["region_cells_changed"]))
    print("files changed:", {k: len(v) for k, v in r["changed_files"].items()}, "total", r["total_s"], "s")
