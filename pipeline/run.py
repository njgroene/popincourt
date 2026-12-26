"""Run every pipeline step in order. Each step skips work whose output already exists."""
from __future__ import annotations

import importlib
import sys
import time

STEPS = [
    ("district", "load"), ("osm", "raw"), ("test_area", "polygon"), ("panoramax", "items"), ("coverage", "run"),
    ("bdtopo", "load"), ("lidar", "dtm"), ("volumes", "alignment"), ("heights", "load"), ("infill", "load"), ("roofs", "load"), ("trees", "load"), ("furniture", "load"), ("groundcover", "load"), ("shops", "load"), ("streetlife", "load"), ("export", "run"), ("pathcheck", "run"), ("viewpoints", "run"), ("minimap", "run"),
]

if __name__ == "__main__":
    only = set(sys.argv[1:])
    for mod, fn in STEPS:
        if only and mod not in only:
            continue
        t = time.time()
        getattr(importlib.import_module(f"pipeline.{mod}"), fn)()
        print(f"{mod:10s} {time.time() - t:7.1f} s", flush=True)
