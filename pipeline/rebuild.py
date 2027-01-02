"""An outline that changed since the area's files were made, and downloads cut to an outline that has grown.

Every step keeps its output and skips its work when the output is there, so a redrawn outline would
otherwise go unnoticed: the old cells would stand, cut to the old shape. Two stamps catch it.

- `<interim>/built_for.json` holds the fingerprint of what places the area (its `outline`, the polygon
  file it names, `arrondissements`, `origin`, and whether it stands on the city's grid). When a run finds another fingerprint it clears the area's
  derived files (everything under its `interim` and `out`, less the agreement, the plan and this stamp)
  and builds again. Downloads are never touched by this.
- `<raw>/areas/<name>/extent.json` holds the ground the area's own downloads were cut to. A smaller
  outline reads the same files. A larger one does not fit them: the files cut to the old extent (the
  City's registers, BD TOPO, Wikidata, the LiDAR tile list) are set aside in `superseded_<date>/`, not
  deleted, and the plan lists them as to fetch, so the run asks before fetching them again.

A third rule is about time, not place (`refresh`): the later steps are made from the earlier ones' files and
from the hand files in config/landmarks/ and config/statues.yaml. When one of those is newer than what was made from it, the output
goes and the step makes it again: a hand file written or edited since the landmarks were stood, landmarks
or water levels newer than the cells, cells newer than the path check, the mini map or the shadow map. For the
export that means checking, not making everything: it makes again only the parts of cells whose reads changed
(pipeline/make/cells.py), and writes the files the viewer reads only where they changed, so
the steps after it run again only when what they read did.

Popincourt keeps its files where they were before areas existed, mixed with other things: there the run
stops and says what to move, and clears nothing.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import time

from . import area, issues

STAMP = area.INTERIM / "built_for.json"
EXTENT = area.RAW_AREA / "extent.json"
KEEP = {"consent.json", "built_for.json"}                 # what a rebuild leaves in interim
CUT_TO_EXTENT = ("paris", "markets", "bdtopo", "wikidata", "lidar/tiles.json", "lidar/plan_tiles.json", "plan_probe.json")


def fingerprint() -> str:
    o = area.get("outline") or {}
    parts = {"outline": o, "arrondissements": area.ARRONDISSEMENTS, "origin": area.get("origin")}
    if area.CITY:                                         # the city's grid is another frame and other cells
        parts["grid"] = [area.get("grid"), json.loads(area.FRAME.read_text())["x"], json.loads(area.FRAME.read_text())["y"], area.PARTS]
    if o.get("file") and (area.ROOT / o["file"]).exists():
        parts["file"] = hashlib.sha1((area.ROOT / o["file"]).read_bytes()).hexdigest()
    return hashlib.sha1(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def stale() -> bool:
    """The area's files were made for another outline than the config now draws."""
    return STAMP.exists() and json.loads(STAMP.read_text())["fingerprint"] != fingerprint()


def check(force: bool = False) -> list[str]:
    """Called when a run starts. Clears the derived files when the outline is not the one they were made for
    (or when `force`), and returns what it cleared."""
    # the record of a way of building that was retired at the end of phase 0 (docs/pilot/notes.md), left by an older export:
    # nothing reads it. It goes here, before any step is asked whether it holds: a name that goes during a run makes the
    # steps before it run once more at the next (kept.names_print)
    (area.OUT / "sides" / "_made_from.json").unlink(missing_ok=True)
    now = fingerprint()
    had = json.loads(STAMP.read_text())["fingerprint"] if STAMP.exists() else None
    cleared: list[str] = []
    if force or (had is not None and had != now):
        if area.LEGACY:
            raise SystemExit(f"the outline of {area.NAME} is not the one its files were made for, and this area keeps its files in the "
                             f"shared folders data/interim and data/out: move the derived files aside by hand, then delete {STAMP}")
        for d in (area.INTERIM, area.OUT):
            for f in sorted(d.iterdir()) if d.exists() else []:
                if d == area.INTERIM and f.name in KEEP:
                    continue
                shutil.rmtree(f) if f.is_dir() else f.unlink()
                cleared.append(str(f.relative_to(area.ROOT)))
        print(f"{'rebuild asked for' if force and had == now else 'the outline changed since this area was built'}: "
              f"cleared {len(cleared)} derived files and folders under {area.INTERIM.parent.relative_to(area.ROOT)} (downloads kept)", flush=True)
        if not (force and had == now):
            issues.found("outline_changed", "the outline in the config was not the one the area's files were made for",
                         fixed=f"{len(cleared)} derived files cleared and the area built again; downloads kept", step="test_area", event=True)
    if had != now or not STAMP.exists():
        STAMP.parent.mkdir(parents=True, exist_ok=True)
        STAMP.write_text(json.dumps({"fingerprint": now, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}))
    return cleared


def extent(ext) -> list[str]:
    """Called by the plan with the ground the downloads must cover. Sets aside the files cut to a smaller
    extent, and returns what it set aside."""
    import shapely
    if ext is None or area.LEGACY:
        return []
    had = shapely.from_wkt(json.loads(EXTENT.read_text())["wkt"]) if EXTENT.exists() else None
    moved: list[str] = []
    if had is not None and not had.buffer(1.0).covers(ext):
        aside = area.RAW_AREA / f"superseded_{time.strftime('%Y%m%d_%H%M%S')}"
        for rel in CUT_TO_EXTENT:
            f = area.RAW_AREA / rel
            if f.exists():
                (aside / rel).parent.mkdir(parents=True, exist_ok=True)
                f.rename(aside / rel)
                moved.append(rel)
        if moved:                                         # what they were cut to goes with them: they still serve, as a source (assemble.py)
            (aside / "extent.json").write_text(EXTENT.read_text())
        grown = ext.difference(had).area
        print(f"the area reaches {grown:.0f} m2 past what its downloads were cut to: {len(moved)} of them set aside in {aside.relative_to(area.ROOT)}; "
              f"the plan lists them again", flush=True)
        issues.found("outline_grew", f"the area reaches {grown:.0f} m2 past the ground its own downloads were cut to",
                     fixed=f"those downloads were set aside ({aside.name}), not deleted, and are in the plan to be fetched again with your agreement",
                     step="test_area", event=True)
        had = None
    if had is None or not EXTENT.exists():
        EXTENT.parent.mkdir(parents=True, exist_ok=True)
        EXTENT.write_text(json.dumps({"wkt": ext.wkt if had is None else had.wkt, "crs": "EPSG:2154",
                                      "note": "the ground this area's own downloads were cut to"}))
    return moved


BOOKKEEPING = {"consent.json", "built_for.json", "issues.json", "run.json", "report.json", "walk.png", "refresh.json", "kept.json"}
# the steps after the export: a source newer than the output but with the content it had when the step last ran leaves the
# output standing (E23: a file rewritten with the same bytes used to make the step run again)
BY_CONTENT = {"pathcheck", "viewpoints", "minimap", "transit", "markets", "doors", "shopfronts", "graffiti_rule", "shade"}
SEEN = area.INTERIM / "refresh.json"                    # {step: {file: [size, mtime_ns, digest]}} as each step last ran


def _made_from(step: str):
    """(what a step is made from, what it makes) for the steps that are checked for age."""
    I, O = area.INTERIM, area.OUT
    index, collision, walked = O / "cells" / "index.json", O / "collision.json", O / "pathcheck.json"
    if step == "statues":                                 # the corrections of config/statues.yaml move a statue or leave it out
        return [area.ROOT / "config" / "statues.yaml"], [I / "statues.json"]
    if step == "landmarks":                               # the statues stand among the landmarks, and give way to their models
        return sorted((area.ROOT / "config" / "landmarks").glob("*.yaml")) + [I / "statues.json"], [I / "landmarks.json"]
    if step == "export":
        # the steps' files, and the hand files the export reads itself. Its index then goes, and the export makes again
        # only the parts of cells whose reads changed (pipeline/make/cells.py)
        made = [f for f in I.iterdir() if f.is_file() and f.name not in BOOKKEEPING and not f.name.startswith("plan")] if I.exists() else []
        hand = [area.FILE] + [area.ROOT / "config" / f for f in ("bridges.yaml", "bookstalls.yaml", "doors.yaml", "houses.yaml", "shopfronts.yaml", "stairs.yaml", "skate.yaml", "shutters.yaml")]
        return made + hand + sorted((area.ROOT / "config" / "landmarks").glob("*.yaml")), [index]
    return {"pathcheck": ([collision], [walked]), "viewpoints": ([index, walked], [O / "viewpoints.json"]),
            "minimap": ([collision, walked], [O / "minimap.json"]), "transit": ([collision, walked], [O / "metro.json"]),
            "markets": ([collision, index], [O / "markets.json"]), "doors": ([collision, area.ROOT / "config" / "doors.yaml", area.ROOT / "config" / "houses.yaml"], [O / "doors.json"]), "shopfronts": ([I / "shops_placed.json", area.ROOT / "config" / "shopfronts.yaml"], [O / "shopfronts_stats.json"]), "graffiti_rule": ([O / "art_walls.json", O / "art_edges.npy", I / "graffiti.json", I / "artworks.json", area.ROOT / "config" / "graffiti.yaml", area.ROOT / "config" / "artworks.yaml", area.ROOT / "pipeline" / "graffiti_rule.py", area.ROOT / "pipeline" / "wallspans.py"], [O / "art" / "_made_from.json"]), "shade": ([index], [O / "shade.png", O / "shade.json"])}.get(step, ([], []))


def refresh(step: str) -> None:
    """Before a step runs: if what it is made from is newer than what it made, its output goes and it works again."""
    if step == "export":                                  # where the doors drawn by hand stand: the export keeps the shops clear of them
        from . import doors
        doors.footing()
    sources, outputs = _made_from(step)
    have = [f for f in outputs if f.exists()]
    if not have:
        return
    made = min(f.stat().st_mtime for f in have)
    newer = [f for f in sources if f.exists() and f.stat().st_mtime > made + 0.5]
    if not newer:
        return
    if step in BY_CONTENT and _same_content(step, newer):
        return
    for f in have:
        f.unlink()
    names = ", ".join(f.name for f in newer[:4]) + (f" and {len(newer) - 4} more" if len(newer) > 4 else "")
    issues.found("out_of_date", f"the output of {step} was older than what it is made from ({names})", fixed="made again", step=step, event=True)
    print(f"{step}: made again, its sources changed since ({names})", flush=True)


def _seen() -> dict:
    try:
        return json.loads(SEEN.read_text())
    except Exception:
        return {}


def _state(f, had=None) -> list:
    """[size, mtime_ns, digest] of a file; the digest taken again only when the size or time moved since `had`."""
    st = f.stat()
    if had and had[0] == st.st_size and had[1] == st.st_mtime_ns:
        return had
    return [st.st_size, st.st_mtime_ns, hashlib.blake2b(f.read_bytes(), digest_size=16).hexdigest()]


def _same_content(step: str, newer) -> bool:
    """Whether every source newer than the step's output has the content it had when the step last ran."""
    rec = _seen().get(step)
    if not rec:
        return False
    for f in newer:
        had = rec.get(str(f.relative_to(area.ROOT)))
        if not had or _state(f, had)[2] != had[2]:
            return False
    return True


def remember(step: str) -> None:
    """After a step ran: the content of what it is made from, for `refresh` to compare by content next time."""
    if step not in BY_CONTENT:
        return
    sources, _ = _made_from(step)
    seen = _seen()
    was = seen.get(step, {})
    seen[step] = {str(f.relative_to(area.ROOT)): _state(f, was.get(str(f.relative_to(area.ROOT)))) for f in sources if f.exists()}
    SEEN.parent.mkdir(parents=True, exist_ok=True)
    SEEN.write_text(json.dumps(seen, indent=0))
