"""Run every pipeline step in order for one area. Each step skips work whose output already exists.

    python -m pipeline.run --area marais       every step, for the area of config/areas/marais.yaml (AREA=marais the same)
    python -m pipeline.run --area marais export minimap      only the named steps
    python -m pipeline.run --area marais --skip review       every step but those named (comma-separated)
    python -m pipeline.run --list              the steps
    python -m pipeline.run --plan              what this area still has to download, and stop (see plan.py)
    python -m pipeline.run --yes               agree to that plan as it stands, then run
    python -m pipeline.run --rebuild           clear the area's derived files first (downloads stay) and build again
    python -m pipeline.report                  what each step made and what needs a look (printed after every run too)

The area must be named (`--area`, or AREA in the environment): the run does not take the default of config/active_area.

An area with `parts:` in its config is a map made of other areas' cells: it runs the few steps of MAP_STEPS only
(compose.py). Its parts are built first, each by itself, with this same command.

The export step makes an arrondissement's cells from their parts through the store (pipeline/make/cells.py), and the
compose step puts a map together from its parts' stores (pipeline/make/map.py). `OLD_EXPORT=1` in the environment
throws the switch back to the whole-cell export and the whole-map compose, which give the same files (kept until phase 1
of docs/plan is done).

A run looks after itself where it can. It notices an outline that changed since the area was built and builds
again (rebuild.py); each step records the faults it finds and what it did about them (issues.py); and when
it ends it prints the report and writes it as a page to open (report.py).

Nothing is downloaded that has not been agreed to: before the first step the run draws up the plan of
what is missing, shows it when it is not covered by an earlier agreement, and asks (consent.py).
"""
from __future__ import annotations

import importlib
import json
import os
import sys
import time

# (module, function, what it does, audit it belongs to or None)
STEPS = [
    ("district", "load", "arrondissement outline(s)", None),
    ("osm", "raw", "OpenStreetMap: the bundles the area asks for, for the neighbourhood or the arrondissement", None),
    ("test_area", "polygon", "outline of the walkable area and the local origin", None),
    ("panoramax", "items", "street-photo metadata", "panoramax"),
    ("coverage", "run", "photo-coverage audit", "panoramax"),
    ("bdtopo", "load", "building footprints (IGN BD TOPO)", None),
    ("lidar", "dtm", "LiDAR HD tiles, ground model", None),
    ("volumes", "alignment", "City building volumes, alignment check", None),
    ("heights", "load", "building heights from LiDAR", None),
    ("infill", "load", "buildings missing from BD TOPO", None),
    ("eras", "run", "the period of each building, from the year IGN dates it to", None),
    ("reference", "run", "reference photographs of dated fronts, to look at when the rules are drawn", "reference"),
    ("roofs", "load", "roof profiles from LiDAR", None),
    ("trees", "load", "trees (City register + LiDAR)", None),
    ("furniture", "load", "street furniture and lamps", None),
    ("groundcover", "load", "lawns, beds, sand, water", None),
    ("parks", "run", "parks and gardens: the fence round each, its hedge, its gates and its hours", None),
    ("playgrounds", "run", "playgrounds and games grounds: the slides, swings, hoops and tables that stand on them", None),
    ("water", "load", "water: the level of each stretch, from LiDAR", None),
    ("railway", "load", "railways above ground: the tracks, the land they lie on, the platforms", None),
    ("bridges", "step", "bridges: where they are, and the hard rule that each has a hand model", None),
    ("shops", "load", "shops and restaurants", None),
    ("hours", "run", "opening hours: a weekly table for each place", None),
    ("streetlife", "load", "terraces and parking bays", None),
    ("statues", "load", "statues, busts and Wallace fountains (Wikidata, the City's fountain register)", None),
    ("landmarks", "load", "landmark models fitted to LiDAR (churches, town hall, venues, monuments)", None),
    ("artworks", "run", "public artworks of OpenStreetMap (the art bundle): murals, graffiti, mosaics, sculptures, listed and counted; nothing drawn yet", None),
    ("graffiti", "run", "where graffiti is reported (the City's Dans Ma Rue, with `graffiti: true`): reports by place, on walls, shutters, street furniture", None),
    ("stairs", "run", "the stairways down to a river's lower quays, each from its entry by hand", None),
    ("boats", "run", "what lies moored on the water: boats at the piers of a marina, barges and barques along a river's ports", None),
    ("fronts", "run", "each front read from street photographs: brick or stone, the wall's tone, bays", None),
    ("export", "run", "cells, collision, start point", None),
    ("compose", "run", "the map put together from its parts: each cell from the arrondissement that owns it", None),
    ("pathcheck", "run", "walkability check", None),
    ("viewpoints", "run", "review viewpoints", None),
    ("minimap", "run", "mini map", None),
    ("transit", "run", "the métro: each station's lines, each line's stations, and where a rider comes up", None),
    ("markets", "run", "open-air markets: the days and hours of each, and its stalls", None),
    ("busyness", "run", "the usual week: cars an hour on each counted street, bicycles at each counter", None),
    ("life", "run", "what moves: the models of walkers, cars, buses, and the lanes and pavements they keep to", None),
    ("quarters", "run", "the City's quarters and a place to start in each", None),
    ("doors", "run", "the street doors drawn by hand (config/doors.yaml), each set into its wall", None),
    ("shopfronts", "run", "the shop fronts drawn by hand (config/shopfronts.yaml): which were drawn, and which found no shop or no wall", None),
    ("graffiti_rule", "run", "the graffiti drawn by rule: how many of each kind on each kind of wall, and their triangles", None),
    ("shade", "run", "roof heights and trees from above, for the sun's shadows", None),
    ("review", "run", "the fronts as drawn beside the reference photographs, and a decision on each period", "reference"),
]

# A map made of parts (`parts:` in its config, compose.py) measures and draws nothing itself: of the steps above it
# runs those that place it, the one that puts it together, and those that look at the whole map.
MAP_STEPS = {"district", "osm", "test_area", "compose", "pathcheck", "viewpoints", "minimap", "transit", "busyness", "life", "quarters", "doors", "review"}


def mine(mod: str) -> bool:
    """Whether the active area runs this step: a map of parts runs MAP_STEPS, any other area all but `compose`."""
    from . import area
    return mod in MAP_STEPS if area.PARTS else mod != "compose"


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--area" in args:
        i = args.index("--area")
        os.environ["AREA"] = args[i + 1]
        del args[i:i + 2]
    elif "--list" not in args and not os.environ.get("AREA"):
        raise SystemExit("say which area: python -m pipeline.run --area <name> (or AREA=<name>); the run does not take the default of config/active_area")
    if "--list" in args:
        for mod, fn, what, audit in STEPS:
            print(f"{mod:12s} {what}" + (f"  [only with audits: {audit}]" if audit else ""))
        sys.exit(0)
    skip = set()
    if "--skip" in args:
        i = args.index("--skip")
        skip = set(args[i + 1].split(","))
        del args[i:i + 2]
    yes, plan_only, again = "--yes" in args, "--plan" in args, "--rebuild" in args
    if "--audit" in args:
        os.environ["KEPT_AUDIT"] = "1"
    args = [a for a in args if a not in ("--yes", "--plan", "--rebuild", "--audit")]
    from . import kept                                    # the watch first: before any other module of the pipeline
    kept.start()                                          # is imported, every known loader tapped (kept.py; KEPT_OFF=1: no)
    from . import area, consent, issues, plan, rebuild
    print(f"area {area.NAME} ({area.TITLE}); arrondissement(s) {area.ARRONDISSEMENTS}; output {area.OUT}"
          + ("; OLD_EXPORT: the whole-cell export and the whole-map compose" if os.environ.get("OLD_EXPORT", "") not in ("", "0") else ""), flush=True)
    if plan_only:
        with kept.aside():
            plan.show(plan.build())
        sys.exit(0)
    issues.new_run()
    if not kept.OFF:
        from .make import prepare
        prepare.ground_for_the_run()                  # the drawn ground from the store for every step (make/prepare.py)
    with kept.aside():                                # the runner's own reading, given to no step
        rebuild.check(force=again)                    # an outline that changed since the area was built: its derived files go
        plan.ensure(yes)
    kept.steps_begin()
    audit_faults = 0
    only = set(args)
    from .common import INTERIM
    record_file = INTERIM / "run.json"                    # the last run of each step: read by report.py
    record = json.loads(record_file.read_text()) if record_file.exists() else {}

    def note(mod, t, status, error="", kept_=False):
        record[mod] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(time.time() - t, 1), "status": status, **({"error": error} if error else {}),
                       **({"kept": True} if kept_ else {})}
        record_file.parent.mkdir(parents=True, exist_ok=True)
        record_file.write_text(json.dumps(record, indent=1, ensure_ascii=False))

    for mod, fn, what, audit in STEPS:
        if (only and mod not in only) or not mine(mod) or mod in skip:
            continue
        if audit and audit not in area.AUDITS and mod not in only:
            continue
        t = time.time()
        issues.CURRENT = mod
        watched = mod in kept.KEPT and not kept.OFF
        ok_, why_ = kept.holds(mod, whole=True) if watched else (False, "")   # nothing its work read, wrote or runs by
        if watched and not ok_:                           # changed: left as it is (kept.py)
            gone = kept.take_away(mod)                    # else it does its work: nothing it would give back instead stands
            if gone:
                print(f"{mod}: made again ({why_}): {', '.join(gone)} taken away first", flush=True)
        elif not watched:
            rebuild.refresh(mod)                          # made from files that changed since: made again
        if ok_ and kept.AUDIT:                            # KEPT_AUDIT: the kept step run all the same, and its files compared
            try:
                faults, w = kept.audit(mod, getattr(importlib.import_module(f"pipeline.{mod}"), fn))
            except BaseException as e:
                note(mod, t, "failed", f"{type(e).__name__}: {str(e)[:400]} (under the audit of a kept step)")
                kept.forget(mod)
                raise
            issues.clear(mod, "kept_wrongly")
            for f in faults:
                issues.found("kept_wrongly", f"kept although its work gives another file: {f}", step=mod,
                             todo="a read the record of kept.py missed: find it, put it through a tap or into the record")
            audit_faults += len(faults)
            note(mod, t, "ok")
            kept.remember(mod, w)
            rebuild.remember(mod)
            print(f"{mod:10s} {time.time() - t:7.1f} s  audit of a kept step: "
                  + (f"{len(faults)} file(s) differ: " + "; ".join(faults[:5]) if faults else f"the same files ({len(w.wrote)} written, "
                     f"the others left as they were)"), flush=True)
            continue
        if ok_:
            note(mod, t, "ok", kept_=True)
            print(f"{mod:10s} {time.time() - t:7.1f} s  kept: {why_}", flush=True)
            continue
        watch = kept.Watch() if watched else None
        try:
            if watch is not None:
                with watch:
                    getattr(importlib.import_module(f"pipeline.{mod}"), fn)()
            else:
                getattr(importlib.import_module(f"pipeline.{mod}"), fn)()
        except consent.ConsentNeeded as e:
            note(mod, t, "failed", f"stopped to ask: {e}")
            print(f"\nstopped at step {mod}: {e}", flush=True)
            sys.exit(3)
        except BaseException as e:                        # keep what went wrong where the report finds it, then fail as before
            note(mod, t, "failed", f"{type(e).__name__}: {str(e)[:400]}")
            kept.forget(mod)
            raise
        note(mod, t, "ok")
        if watch is not None:
            kept.remember(mod, watch)
        rebuild.remember(mod)                             # what it was made from, by content (the steps after the export)
        print(f"{mod:10s} {time.time() - t:7.1f} s", flush=True)
        if mod == "test_area":
            with kept.aside():
                plan.ensure(yes)                      # the outline is known now: an area drawn from names can plan the rest
    if not kept.OFF:
        held = kept.untapped()                        # a cache of the pipeline that holds something no record can see
        issues.CURRENT = "run"
        issues.clear("run", "cache_untapped")
        for c in held:
            issues.found("cache_untapped", f"{c} holds values at the end of the run and is not tapped", step="run",
                         todo="tap its loader (caches.KNOWN) or class it in caches.NOT_FROM_FILES with the reason")
        if held:
            print(f"\ncaches that hold something and are not tapped: {', '.join(held)}", flush=True)
    from . import report
    print(flush=True)
    rep = report.steps()
    report.show(rep)
    print(f"\nthe report as a page: {report.write_html(rep)}", flush=True)
    if audit_faults:
        print(f"\nKEPT_AUDIT: {audit_faults} file(s) differ from what a kept step left", flush=True)
        sys.exit(1)
