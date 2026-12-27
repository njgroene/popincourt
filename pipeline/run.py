"""Run every pipeline step in order for one area. Each step skips work whose output already exists.

    python -m pipeline.run                     every step, for the active area
    python -m pipeline.run --area marais       for another area (config/areas/marais.yaml)
    python -m pipeline.run export minimap      only the named steps
    python -m pipeline.run --list              the steps
"""
from __future__ import annotations

import importlib
import os
import sys
import time

# (module, function, what it does, audit it belongs to or None)
STEPS = [
    ("district", "load", "arrondissement outline(s)", None),
    ("osm", "raw", "OpenStreetMap extract of the district (cached per arrondissement)", None),
    ("test_area", "polygon", "outline of the walkable area and the local origin", None),
    ("panoramax", "items", "street-photo metadata", "panoramax"),
    ("coverage", "run", "photo-coverage audit", "panoramax"),
    ("bdtopo", "load", "building footprints (IGN BD TOPO)", None),
    ("lidar", "dtm", "LiDAR HD tiles, ground model", None),
    ("volumes", "alignment", "City building volumes, alignment check", None),
    ("heights", "load", "building heights from LiDAR", None),
    ("infill", "load", "buildings missing from BD TOPO", None),
    ("roofs", "load", "roof profiles from LiDAR", None),
    ("trees", "load", "trees (City register + LiDAR)", None),
    ("furniture", "load", "street furniture and lamps", None),
    ("groundcover", "load", "lawns, beds, sand, water", None),
    ("shops", "load", "shops and restaurants", None),
    ("streetlife", "load", "terraces and parking bays", None),
    ("statues", "load", "statues, busts and Wallace fountains (Wikidata, the City's fountain register)", None),
    ("landmarks", "load", "landmark models fitted to LiDAR (churches, town hall, venues, monuments)", None),
    ("export", "run", "cells, collision, start point", None),
    ("pathcheck", "run", "walkability check", None),
    ("viewpoints", "run", "review viewpoints", None),
    ("minimap", "run", "mini map", None),
    ("quarters", "run", "the City's quarters and a place to start in each", None),
    ("shade", "run", "roof heights and trees from above, for the sun's shadows", None),
]

if __name__ == "__main__":
    args = sys.argv[1:]
    if "--area" in args:
        i = args.index("--area")
        os.environ["AREA"] = args[i + 1]
        del args[i:i + 2]
    if "--list" in args:
        for mod, fn, what, audit in STEPS:
            print(f"{mod:12s} {what}" + (f"  [only with audits: {audit}]" if audit else ""))
        sys.exit(0)
    from . import area
    print(f"area {area.NAME} ({area.TITLE}); arrondissement(s) {area.ARRONDISSEMENTS}; output {area.OUT}", flush=True)
    only = set(args)
    for mod, fn, what, audit in STEPS:
        if only and mod not in only:
            continue
        if audit and audit not in area.AUDITS and mod not in only:
            continue
        t = time.time()
        getattr(importlib.import_module(f"pipeline.{mod}"), fn)()
        print(f"{mod:10s} {time.time() - t:7.1f} s", flush=True)
