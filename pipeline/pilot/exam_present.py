"""Part A / D, the present pipeline: each exam edit made, the chain timed (bench.py), the edit taken back and the
chain run again to put the area back (that run timed too, without the checks).

    uv run python -m pipeline.pilot.exam_present 1 2 3 5a ...      (edits as in edits.py; `+` after one: with every check)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time

from . import bench


def edit(cmd: str, n: str) -> None:
    subprocess.run(["uv", "run", "python", "-m", "pipeline.pilot.edits", cmd, n], cwd=bench.ROOT, check=True, env={**__import__("os").environ, "AREA": "paris11"})


if __name__ == "__main__":
    for a in sys.argv[1:]:
        n, full = a.rstrip("+"), a.endswith("+")
        t = time.time()
        edit("apply", n)
        r = bench.main(f"present_e{n}", bench.CHECKS if full else [])
        edit("revert", n)
        back = bench.main(f"present_e{n}_back", [])
        print(f"edit {n}: {r['total_s']} s; cells changed {len(r['paris11_cells_changed'])} (region {len(r['region_cells_changed'])}); "
              f"back {back['total_s']} s, cells changed back {len(back['paris11_cells_changed'])}", flush=True)
