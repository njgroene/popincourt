"""The neighbourhood being built.

Everything that is particular to one neighbourhood lives in one file, config/areas/<name>.yaml: which
arrondissement(s) it is in, how its outline is drawn, where the local origin and the start point are,
which landmarks have a model of their own. The pipeline code holds no street or station name.

The active area is the AREA environment variable, else the one line of config/active_area, else
"popincourt". `python -m pipeline.run --area <name>` sets it for one run.

Where things go:
  data/raw                      downloads shared by every area: LiDAR tiles, aerial squares and street
                                photographs (shared.py), one OpenStreetMap extract per arrondissement,
                                arrondissement outlines, the request ledger
  data/raw/areas/<name>         downloads cut to this area's bounding box (put together from other areas'
                                files where those cover its ground: assemble.py)
  data/areas/<name>/interim     intermediate files
  data/areas/<name>/out         what the viewer loads
  config/areas/<name>.origin.json   the area's own origin, written by the test_area step
  config/city.json              the one origin of every area with `grid: city`, and the grid that goes with it
The first area, popincourt, was built before areas existed and keeps its files where they were
(`layout: legacy` in its config): data/raw, data/interim, data/out, config/origin.json.
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
AREAS = CONFIG / "areas"


def _active() -> str:
    if os.environ.get("AREA"):
        return os.environ["AREA"]
    f = CONFIG / "active_area"
    return f.read_text().strip() if f.exists() and f.read_text().strip() else "popincourt"


NAME = _active()
FILE = AREAS / f"{NAME}.yaml"
if not FILE.exists():
    raise SystemExit(f"no area config {FILE}; areas: {sorted(p.stem for p in AREAS.glob('*.yaml'))}")
CFG: dict = yaml.safe_load(FILE.read_text()) or {}
LEGACY = CFG.get("layout") == "legacy"

RAW = ROOT / "data" / "raw"
RAW_AREA = RAW if LEGACY else RAW / "areas" / NAME
INTERIM = ROOT / "data" / "interim" if LEGACY else ROOT / "data" / "areas" / NAME / "interim"
OUT = ROOT / "data" / "out" if LEGACY else ROOT / "data" / "areas" / NAME / "out"
ORIGIN = CONFIG / "origin.json" if LEGACY else AREAS / f"{NAME}.origin.json"


def get(key: str, default=None):
    """A value from the area config by dotted key, e.g. get("outline.radius_m", 300)."""
    v = CFG
    for k in key.split("."):
        if not isinstance(v, dict) or k not in v:
            return default
        v = v[k]
    return v


TITLE: str = CFG.get("title", NAME.replace("-", " ").title())
ARRONDISSEMENTS: list[int] = [int(a) for a in CFG.get("arrondissements", [])]
if not ARRONDISSEMENTS:
    raise SystemExit(f"{FILE}: `arrondissements` is required (a list of numbers 1 to 20)")
_lm = CFG.get("landmarks", []) or []
LANDMARKS: list[str] = [_lm] if isinstance(_lm, str) else list(_lm)   # "auto": every landmark IGN names gets a fitted model (landmarks.py)
AUDITS: list[str] = list(CFG.get("audits", []) or [])
# `grid: city`: the area is built on the one origin and the one grid of the whole city (config/city.json), so that
# a cell has the same name and the same square whichever area made it, and a map can take each cell from the area
# that owns it. `parts: [a, b]`: the area is such a map, made of those areas' cells (compose.py).
CITY: bool = CFG.get("grid") == "city"
FRAME = CONFIG / "city.json"
PARTS: list[str] = list(CFG.get("parts", []) or [])
if PARTS and not CITY:
    raise SystemExit(f"{FILE}: a map made of `parts` stands on the city's grid: add `grid: city`")
