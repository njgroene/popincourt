"""A step kept by what it read: not run again while nothing it read, nothing it wrote and none of its code changed.

Most steps of a run do their whole work every time and then write their files only if the bytes changed (so that what
is made from them stands): the parks, the playgrounds, the graffiti reports, the stairways, the layer of graffiti, the
street life's network. With nothing changed that is most of a run with nothing to do (some 30 s of the 11th's 42 s),
and after an edit it is paid again by every step the edit does not reach. Here the runner watches each step of KEPT
as it runs and writes down, in `<interim>/kept.json`:

- every file it opened to read, under the repository (less the store, the caches, the virtual environment), with its
  size, time and content digest; every folder it listed, with the names in it;
- every file it wrote (opened to write, moved into place, written by GDAL through geopandas), with its digest after;
- the digest of its code: its module and every module of the pipeline it imports, as the sources read now;
- the names of the files in config/ and in the area's interim/ and out/ (a file a step only tests for, with
  `exists()`, is not opened and would not be seen: a file appearing or going anywhere there runs every kept step).

Before the step runs again, the runner compares (`holds`): the same code, the same names, every file read with the
content it had (its digest taken again only when its size or time moved), every file written still there with the
content the step left. All the same: the step is not run, and its files, its faults in issues.json and its line in the
report stand as they are. Anything different, or no record: it runs, watched again. A step that fails leaves no record.

What it cannot see, and why those steps are not in KEPT: what a step reads from the clock or the network (the review,
the downloads, busyness's window of weeks), from a library's own files, or from the environment. `KEPT_OFF=1` in the
environment runs every step as before (for measuring, and as the way back).
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from . import area

FILE = area.INTERIM / "kept.json"
OFF = os.environ.get("KEPT_OFF", "") not in ("", "0")
# pure over their files (read for the clock, the network and the environment: none of these reads any)
KEPT = {"eras", "parks", "playgrounds", "hours", "artworks", "graffiti", "stairs",
        "pathcheck", "viewpoints", "minimap", "transit", "markets", "life", "quarters", "doors", "shopfronts", "graffiti_rule", "shade"}
BOOK = {"issues.json", "run.json", "report.json", "kept.json", "refresh.json", "consent.json", "built_for.json", "plan.json"}
ROOT = area.ROOT
_SKIP = [str(ROOT / d) + os.sep for d in (".venv", ".git", "data/store", "data/cache", "web/node_modules")]


def _ours(p: str) -> str | None:
    """The path relative to the repository if it is one a step's output can depend on, else None."""
    try:
        p = os.path.abspath(os.fsdecode(p))
    except (TypeError, ValueError):
        return None
    if not p.startswith(str(ROOT) + os.sep) or any(p.startswith(s) for s in _SKIP) or "__pycache__" in p or p.endswith((".pyc", ".tmp")):
        return None
    rel = p[len(str(ROOT)) + 1:]
    return None if Path(rel).name in BOOK and "/interim/" in f"/{rel}" else rel


class Watch:
    """What a piece of work reads, lists and writes, by Python's audit hook (`open`, `os.rename`, `os.remove`,
    `os.listdir`, `os.scandir`, `glob.glob`) and through geopandas/pyogrio, which read and write in C. Watches nest (a
    cache being filled inside a step: `tap`); what is seen goes to every watch open."""
    stack: list = []
    hooked = False

    def __init__(self):
        self.read, self.wrote, self.listed, self.gone = set(), set(), set(), set()

    def __enter__(self):
        if not Watch.hooked:
            sys.addaudithook(Watch._hook)
            import geopandas
            import pyogrio
            for mod, fname, kind in ((geopandas, "read_file", "r"), (pyogrio, "read_dataframe", "r"), (pyogrio, "write_dataframe", "w")):
                f0 = getattr(mod, fname)

                def w(path, *a, _f0=f0, _k=kind, **kw):
                    Watch._note(path, _k)
                    return _f0(path, *a, **kw)
                setattr(mod, fname, w)
            Watch.hooked = True
        Watch.stack.append(self)
        return self

    def __exit__(self, *a):
        Watch.stack.remove(self)

    @staticmethod
    def _note(path, kind):
        if not Watch.stack or not isinstance(path, (str, bytes, os.PathLike)):
            return
        rel = _ours(path)
        if rel is None:
            return
        for w in Watch.stack:
            if kind == "r":
                w.read.add(rel)
            elif kind == "w":
                w.wrote.add(rel)
                w.gone.discard(rel)
            elif kind == "l":
                w.listed.add(rel)
            elif kind == "x":
                w.gone.add(rel)
                w.wrote.discard(rel)

    @staticmethod
    def _hook(event, args):
        if not Watch.stack:
            return
        if event == "open" and args and args[0] is not None and not isinstance(args[0], int):
            mode = args[1] if len(args) > 1 and isinstance(args[1], str) else "r"
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            writes = any(c in mode for c in "wax+") or (flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND))
            Watch._note(args[0], "w" if writes else "r")
        elif event == "os.rename" and len(args) >= 2:
            Watch._note(args[1], "w")
        elif event == "os.remove" and args:
            Watch._note(args[0], "x")
        elif event in ("os.listdir", "os.scandir") and args and args[0] is not None and not isinstance(args[0], int):
            Watch._note(args[0], "l")
        elif event == "glob.glob" and args:
            Watch._note(os.path.dirname(os.fsdecode(args[0])) or ".", "l")


# ---------------------------------------------------------------- what a cache was filled from

TAPS: dict = {}


def tap(mod, name: str) -> None:
    """A loader that keeps what it made for the rest of the process (an lru_cache, a module's dict): the files read
    while it was filled are put to every step that calls it afterwards, though the later calls open nothing. Without
    this, a step that finds the OpenStreetMap bundle already parsed by an earlier step would not know it reads it."""
    f0 = getattr(mod, name)
    if getattr(f0, "_kept_tap", False):
        return
    import functools
    seen = TAPS.setdefault(f"{mod.__name__}.{name}", {})

    @functools.wraps(f0)
    def w(*a, **kw):                                      # watched even when no step is: a cache filled by the export
        try:                                              # serves the steps after it
            k = repr((a, sorted(kw.items())))
        except Exception:
            k = "?"
        with Watch() as sub:
            v = f0(*a, **kw)
        got = sub.read | sub.listed
        if got:
            seen[k] = seen.get(k, set()) | got
        for ww in Watch.stack:
            ww.read |= seen.get(k, set())
        return v
    w._kept_tap = True
    for k in ("cache_clear", "cache_info"):               # an lru_cache's own handles (prepare.py empties them)
        if hasattr(f0, k):
            setattr(w, k, getattr(f0, k))
    setattr(mod, name, w)


def saw(paths) -> None:
    """Files a piece of work depends on though it did not open them (a node of the build found in the store, make/
    prepare.py): put to every step being watched."""
    got = {r for r in (_ours(p) for p in paths) if r}
    for ww in Watch.stack:
        ww.read |= got


def install() -> None:
    """The loaders of the pipeline that keep what they made for the process (named in the docstring of each)."""
    from . import export, grid, osm, shared, terrain
    for mod, name in ((osm, "bundle"), (osm, "_elements"), (grid, "_ground"), (shared, "folder"), (terrain, "ground"),
                      (export, "_named_streets")):
        tap(mod, name)


# ---------------------------------------------------------------- what the record holds

def _digest(f: Path) -> str:
    h = hashlib.blake2b(digest_size=16)
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


ABSENT = ["absent", 0, "absent"]


def _state(rel: str, had=None):
    """[size, mtime_ns, digest] of a file (ABSENT if it is not there: a step that tried to read it, and found none, runs
    again when one comes); the digest taken again only if size or time moved."""
    f = ROOT / rel
    try:
        st = f.stat()
    except OSError:
        return ABSENT
    if not f.is_file():
        return ["dir", 0, _names(rel)]
    if had and had[0] == st.st_size and had[1] == st.st_mtime_ns:
        return had
    return [st.st_size, st.st_mtime_ns, _digest(f)]


def _names(rel: str) -> str:
    d = ROOT / rel
    try:
        return hashlib.blake2b("\n".join(sorted(os.listdir(d))).encode(), digest_size=12).hexdigest()
    except OSError:
        return ""


def names_print() -> str:
    """The names of the files in config/ and in the area's interim/ and out/ (out/ to one level down), less bookkeeping."""
    rows = []
    for d, deep in ((area.CONFIG, True), (area.INTERIM, False), (area.OUT, False)):
        if not d.exists():
            continue
        it = d.rglob("*") if deep else [*d.iterdir(), *(q for p in d.iterdir() if p.is_dir() for q in p.iterdir())]
        rows += sorted(str(p.relative_to(ROOT)) for p in it if p.name not in BOOK and not p.name.endswith(".tmp"))
    return hashlib.blake2b("\n".join(rows).encode(), digest_size=16).hexdigest()


_CODE: dict = {}
_SRC: dict = {}                                           # a module's (source, the modules it imports), read once a run


def _src(m: str):
    if m not in _SRC:
        f = ROOT / "pipeline" / f"{m}.py"
        if not f.exists():
            _SRC[m] = None
        else:
            b, names = f.read_bytes(), []
            for n in ast.walk(ast.parse(b)):
                if isinstance(n, ast.ImportFrom) and n.level == 1:
                    names += [n.module.split(".")[0]] if n.module else [a.name for a in n.names]
                elif isinstance(n, ast.ImportFrom) and (n.module or "").startswith("pipeline."):
                    names.append(n.module.split(".")[1])
            _SRC[m] = (b, names)
    return _SRC[m]


def code_print(mod: str) -> str:
    """Its module and every module of the pipeline it imports, at the head or in a function, and so on down (as the
    export's own fingerprint reads them, export._code), with the libraries' versions."""
    if mod in _CODE:
        return _CODE[mod]
    from . import memo
    seen, todo = set(), [mod]
    while todo:
        m = todo.pop()
        if m in seen or _src(m) is None:
            continue
        seen.add(m)
        todo += _src(m)[1]
    _CODE[mod] = memo.digest(memo.versions(), {m: _src(m)[0] for m in sorted(seen)})
    return _CODE[mod]


def _load() -> dict:
    try:
        return json.loads(FILE.read_text())
    except Exception:
        return {}


def _save(rec: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_name(f".kept.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(rec, separators=(",", ":")))
    os.replace(tmp, FILE)


def holds(step: str, whole: bool = False) -> tuple[bool, str]:
    """(whether the step may be left as it is, why not). `whole`: only on the record of a run that did the step's work
    (it wrote its files): asked before the runner's rule by time (rebuild.refresh), which takes a step's output away when
    a file newer than it is listed among its sources, whether the step reads that file or not (the steps after the export
    list the cells' index, which moves with every cell). A record of a run that found its output standing and gave it back
    (it read that output and wrote nothing) says nothing about what the work reads, and is asked only after the rule."""
    if OFF or step not in KEPT:
        return False, "not kept"
    r = _load().get(step)
    if not r:
        return False, "no record"
    if whole and not r.get("whole"):
        return False, "no record of its work"
    if r.get("code") != code_print(step):
        return False, "its code changed"
    if r.get("names") != names_print():
        return False, "a file came or went in config/, interim/ or out/"
    for rel, had in r["read"].items():
        if _state(rel, had)[2] != had[2]:
            return False, f"{rel} changed"
    for rel, had in r["wrote"].items():
        if _state(rel, had)[2] != had[2]:
            return False, f"{rel} is not what it left"
    return True, f"{len(r['read'])} file(s) read and {len(r['wrote'])} written as they were"


def forget(step: str) -> None:
    rec = _load()
    if rec.pop(step, None) is not None:
        _save(rec)


def remember(step: str, w: Watch) -> None:
    """After the step ran: what it read, listed and wrote, for `holds` next time."""
    if OFF or step not in KEPT:
        return
    read = {rel: _state(rel) for rel in sorted((w.read | w.listed) - w.wrote)}
    wrote = {rel: _state(rel) for rel in sorted(w.wrote)}
    wrote = {k: v for k, v in wrote.items() if v != ABSENT}
    rec = _load()
    old = rec.get(step)
    if not wrote and old and old.get("whole") and holds(step, whole=True)[0]:
        return                                            # it gave back the output of the work on record, which still holds
    rec[step] = {"code": code_print(step), "names": names_print(), "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                 "read": read, "wrote": wrote, "removed": sorted(w.gone), "whole": bool(wrote)}
    _save(rec)
