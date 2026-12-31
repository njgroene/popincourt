"""Which of the viewer's checks (AGENTS.md step 7) an edit calls for, and where: read off what changed in the cells.

A check is treated as a rule like any other: it reads some of what the build publishes, and needs to run again only
where what it reads changed. What each script reads (from the scripts themselves):

  smoke     the walk from the start, collision, streaming: the cells round the start, `collision` keys, the viewer code
  metro     metro.json and collision round the stations: a cell's `metro` and collision keys where it has an entrance
  markets   markets.json and collision round them
  life      life/ (lanes, seats): a cell's `seats`, `timed`, and the carriageway (the ground part)
  parks     parks.json and collision in the parks: a cell's `parks` and collision keys where it has a park
  bridges   decks and walls: `decks`, `walls`, `over`, `under`
  sound     the viewer code and the traffic (busyness, life)
  clock     the viewer code
  hours     hours.json: a cell's `hours`

A cell whose mesh alone changed (`entry` and its GLB) calls for none of these: what changed is only seen. The check
for that is a picture of the place (shot.mjs), or the review sheet's pictures near it (review.py does that already).

    uv run python -m pipeline.pilot.checks <before dir> <after dir>      (each with sides/*.json, as build.py publishes)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

COLLISION = ("buildings", "trees", "solids", "posts", "walls", "over", "under", "decks", "timed")
READS = {"smoke": COLLISION, "metro": ("metro",) + COLLISION, "markets": COLLISION, "life": ("seats", "timed"), "parks": ("parks",) + COLLISION,
         "bridges": ("decks", "walls", "over", "under"), "hours": ("hours",)}
WHERE = {"metro": "metro", "parks": "parks", "bridges": "decks"}     # a check that walks only where the cell has one of these


def changed_keys(a: dict, b: dict) -> set:
    return {k for k in set(a) | set(b) if a.get(k) != b.get(k)}


def plan(before: dict, after: dict, start_cells=(), viewer_code_changed=False) -> dict:
    """{check: {"run": bool, "cells": [...], "why": str}} for sides before and after ({cell name: side})."""
    out = {c: {"run": False, "cells": [], "why": ""} for c in list(READS) + ["sound", "clock", "picture"]}
    for name in sorted(set(before) | set(after)):
        a, b = before.get(name, {}), after.get(name, {})
        ks = changed_keys(a, b)
        if not ks:
            continue
        if ks & {"entry"}:
            out["picture"]["run"] = True
            out["picture"]["cells"].append(name)
        for c, reads in READS.items():
            hit = ks & set(reads)
            if not hit:
                continue
            if c in WHERE and not (a.get(WHERE[c]) or b.get(WHERE[c])):
                continue                                  # it walks only where the cell has a park, a deck, an entrance
            if c == "smoke" and name not in start_cells:
                continue
            out[c]["run"] = True
            out[c]["cells"].append(name)
            out[c]["why"] = (out[c]["why"] + " " + ",".join(sorted(hit))).strip()
    if viewer_code_changed:
        for c in out:
            out[c] = {"run": True, "cells": ["all"], "why": "the viewer's code changed"}
    return out


def sides(d: Path) -> dict:
    return {f.stem: json.loads(f.read_text()) for f in sorted((d / "sides").glob("cell_*.json"))}


if __name__ == "__main__":
    p = plan(sides(Path(sys.argv[1])), sides(Path(sys.argv[2])))
    for c, v in p.items():
        print(f"{c:8s} {'RUN ' if v['run'] else 'skip'} {len(v['cells'])} cells {v['why']}")
