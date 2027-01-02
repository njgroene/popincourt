"""Where the build keeps its work, one folder per area, and the upkeep of that folder.

    AREA=<area> uv run python -m pipeline.make.store size             what the area's store holds, by kind
    AREA=<area> uv run python -m pipeline.make.store sweep [--dry-run]  remove every object no kept trace or ref names

The store of an area is data/store/<area>/ (never under interim/ or out/):

    objects/<h[:2]>/<h>                every output by its hash; written once, never overwritten
    records/<rule>/<variant>/<key>.json  the traces of each part (what it was made from), newest first, at most eight
    records/node/main/<name>.json      the same for the slow pieces of the preparation (prepare.py)
    refs/<rule>.<variant>.json         what is served: key -> hash
    file_hashes.json                   a file's content hash by its size and time (so a big file is not read for nothing)
    last_build.json                    what the last build did (read by the report)
    gate.json                          what the last build published (the export's decision to build at all: cells.py)
    served.json, variants/             the variant served, and each variant's definition (variants.py)
    compose_keep.json                  a map only: what each piece of the map was made from (map.py)

A build never deletes an object: going back to an earlier state finds its output here. What grows the store is every
making of a part whose output is new (an edit, and its undoing, each leave their objects), up to eight traces a part.
`sweep` removes the objects that no trace and no ref names any more (those of traces pushed out past the eighth, of a
dropped variant, of a map piece made again); every object a trace still names stays, so a build after a sweep makes
nothing it would not have made before.

The guards of the build are here too: a switch that was retired stops the run (`no_switch`), an area is always named (`named`), a command of one arrondissement refuses a
map (`arrondissement`), the map's step refuses an arrondissement (`a_map`), and nothing is written into another area's
folders (`own`). Every `python -m pipeline.make...` command calls one of them before it reads or writes anything of an
area, or reads none (`checks`, `foreign make`, the exams' drivers, which name the area of each command they run).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HEX = re.compile(r"\b[0-9a-f]{32}\b")


def no_switch() -> None:
    """Stop if the environment still sets OLD_EXPORT. It used to send the export and the map down a second way of drawing
    everything, to compare the build with; that way is gone (docs/pilot/notes.md, "Phase 0, the switch retired"), and a run
    that took no notice would pass for a comparison nobody made."""
    if os.environ.get("OLD_EXPORT", "") not in ("", "0"):
        raise SystemExit("OLD_EXPORT was retired: there is one way to build now, through the store, and nothing was run; unset it "
                         "(to check a build against one made afresh: python -m pipeline.make.cells --audit)")


def named() -> str:
    """The area, which must have been named (`AREA=<name>` or `pipeline.run --area <name>`): the build never takes the
    default area of config/active_area. Returns its name."""
    from .. import area
    no_switch()
    if not os.environ.get("AREA"):
        raise SystemExit(f"say which area: AREA=<name> (or pipeline.run --area <name>); the build does not take the default "
                         f"area ({area.NAME}). Areas: {sorted(p.stem for p in area.AREAS.glob('*.yaml'))}")
    return area.NAME


def arrondissement() -> str:
    """`named`, and not a map: for a command that builds, serves or edits one arrondissement (the cells, a variant, the
    preparation, an exam edit). A map of parts is put together, never built, and has no variants."""
    from .. import area
    name = named()
    if area.PARTS:
        raise SystemExit(f"{name} is a map of parts ({', '.join(area.PARTS)}): this command works on one arrondissement; "
                         f"set AREA to one of them")
    return name


def a_map() -> str:
    """`named`, and a map of parts: for the map's own step (map.py)."""
    from .. import area
    name = named()
    if not area.PARTS:
        raise SystemExit(f"{name} names no parts: it is an arrondissement, built by pipeline.run --area {name}; the map "
                         f"is put together with AREA=<a map>")
    return name


def home(name: str | None = None) -> Path:
    """The store's folder of an area (by default the active one)."""
    from .. import area
    return ROOT / "data" / "store" / (name or area.NAME)


def own(path: Path) -> Path:
    """`path`, if the active area may write there: anywhere outside data/, or under its own data/areas/<name>/ or
    data/store/<name>/. A path into another area's folders stops the run."""
    from .. import area
    p = Path(path).resolve()
    data = (ROOT / "data").resolve()
    if not p.is_relative_to(data):
        return Path(path)
    for mine in (data / "areas" / area.NAME, data / "store" / area.NAME):
        if p.is_relative_to(mine):
            return Path(path)
    for theirs in (data / "areas", data / "store"):
        if p.is_relative_to(theirs):
            raise SystemExit(f"{area.NAME} may not write into {p.relative_to(ROOT.resolve())}: that is another area's folder")
    return Path(path)


def of(name: str | None = None):
    """The active area's store (core.Store). Only the active area's store is opened for writing."""
    from . import core
    from .. import area
    if name and name != area.NAME:
        raise SystemExit(f"{area.NAME} may not open the store of {name} for writing; read it with `reader({name!r})`")
    return core.Store(own(home()))


def reader(name: str):
    """Another area's store, to read its refs and objects (a map reads its parts'). Nothing is created in it."""
    from . import core
    h = home(name)
    if not (h / "refs").exists():
        raise SystemExit(f"{name} has no store yet ({h.relative_to(ROOT)}): build it first (pipeline.run --area {name})")
    return core.Store(h, create=False)


def _named_objects(h: Path) -> set:
    """Every hash named by a trace, a ref, a variant, a map's keep file, under the store's folder."""
    keep = set()
    for sub in ("records", "refs", "variants"):
        for f in (h / sub).rglob("*.json") if (h / sub).exists() else []:
            keep |= set(HEX.findall(f.read_text()))
    for f in ("compose_keep.json",):
        if (h / f).exists():
            keep |= set(HEX.findall((h / f).read_text()))
    return keep


def size(name: str | None = None) -> dict:
    h = home(name)
    out = {"store": str(h.relative_to(ROOT)), "objects": 0, "objects_bytes": 0, "records": 0, "records_bytes": 0, "traces": 0, "refs": 0}
    for f in (h / "objects").rglob("*") if (h / "objects").exists() else []:
        if f.is_file():
            out["objects"] += 1
            out["objects_bytes"] += f.stat().st_size
    for f in (h / "records").rglob("*.json") if (h / "records").exists() else []:
        out["records"] += 1
        out["records_bytes"] += f.stat().st_size
        try:
            out["traces"] += len(json.loads(f.read_text()))
        except Exception:
            pass
    out["refs"] = len(list((h / "refs").glob("*.json"))) if (h / "refs").exists() else 0
    named_ = _named_objects(h)
    out["objects_named"] = sum(1 for f in (h / "objects").rglob("*") if f.is_file() and f.name in named_) if (h / "objects").exists() else 0
    out["objects_unnamed"] = out["objects"] - out["objects_named"]
    return out


def sweep(dry: bool = False) -> dict:
    """Remove every object of the active area's store that no trace, ref, variant or keep file names. Temporary files
    left by a process that was stopped while writing go too."""
    h = own(home())
    named_ = _named_objects(h)
    gone, freed, kept = 0, 0, 0
    for f in (h / "objects").rglob("*") if (h / "objects").exists() else []:
        if not f.is_file():
            continue
        if f.name in named_:
            kept += 1
            continue
        freed += f.stat().st_size
        gone += 1
        if not dry:
            f.unlink()
    return {"store": str(h.relative_to(ROOT)), "objects_removed": gone, "bytes_freed": freed, "objects_kept": kept, "dry_run": dry}


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] not in ("size", "sweep"):
        print(__doc__)
        sys.exit(2)
    named()
    t = time.time()
    r = size() if a[0] == "size" else sweep(dry="--dry-run" in a)
    for k, v in r.items():
        print(f"{k:16s} {v:,}" if isinstance(v, int) and not isinstance(v, bool) else f"{k:16s} {v}")
    print(f"{a[0]}: {time.time() - t:.2f} s")
