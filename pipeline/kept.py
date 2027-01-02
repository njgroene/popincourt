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

What is read before any step runs (phase 0c, second round). The runner starts the watch (`start`) before the first
module of the pipeline is imported, taps every loader of caches.KNOWN before anything can fill it (one found full is
an error), and imports the kept steps' modules then: what the imports and the runner's own preparation read outside a
step (the area's config, above all) is counted for every kept step (OUTSIDE), less what the runner reads for itself
and gives no step (the plan, the check of the outline: `aside`). `KEPT_AUDIT=1` runs every step that would have been
kept and compares what it writes with its record (`audit`): a difference is an open fault, and the run fails.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import sys
import time
from pathlib import Path

OFF = os.environ.get("KEPT_OFF", "") not in ("", "0")
AUDIT = os.environ.get("KEPT_AUDIT", "") not in ("", "0")
# pure over their files (read for the clock, the network and the environment: none of these reads any)
KEPT = {"eras", "parks", "playgrounds", "hours", "artworks", "graffiti", "stairs",
        "pathcheck", "viewpoints", "minimap", "transit", "markets", "life", "quarters", "doors", "shopfronts", "graffiti_rule", "shade"}
BOOK = {"issues.json", "run.json", "report.json", "kept.json", "refresh.json", "consent.json", "built_for.json", "plan.json"}
ROOT = Path(__file__).resolve().parent.parent           # as area.ROOT, without importing area (start comes first)
# the code is not a read: a step's code is in its record by `code_print`
_SKIP = [str(ROOT / d) + os.sep for d in (".venv", ".git", "data/store", "data/cache", "web/node_modules", "pipeline")]


def _file() -> Path:
    from . import area
    return area.INTERIM / "kept.json"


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
        Watch.hook()
        Watch.stack.append(self)
        return self

    @staticmethod
    def hook():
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

    def __exit__(self, *a):
        Watch.stack.remove(self)

    @staticmethod
    def _note(path, kind):
        if _QUIET["n"] or not isinstance(path, (str, bytes, os.PathLike)):
            return
        if not Watch.stack:                               # outside any step: counted for every kept step (OUTSIDE)
            if _OUT["on"] and not _OUT["aside"] and kind in ("r", "l"):
                rel = _ours(path)
                if rel is not None:
                    OUTSIDE.add(rel)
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
        if not Watch.stack and not (_OUT["on"] and not _OUT["aside"]):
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


# ---------------------------------------------------------------- a file read for some of its keys

_QUIET = {"n": 0}


def read_json_keys(path, keys: list[str]) -> dict:
    """A JSON file read whole, but put to the step being watched for the keys it uses alone ("<file>#<k1>,<k2>", whose
    state is the digest of those keys' values): the path check takes the start and the decks from the cells' index, the
    markets its ground model, and the index changes with every cell. The caller must use no other key."""
    _QUIET["n"] += 1
    try:
        d = json.loads(Path(path).read_text())
    finally:
        _QUIET["n"] -= 1
    rel = _ours(str(path))
    if rel is not None:
        for w in Watch.stack:
            w.read.add(f"{rel}#{','.join(keys)}")
    return d


def _keys_state(rel: str):
    base, ks = rel.split("#", 1)
    try:
        d = json.loads((ROOT / base).read_text())
    except (OSError, ValueError):
        return ABSENT
    v = json.dumps([d.get(k) for k in ks.split(",")], sort_keys=True, default=str).encode()
    return ["keys", 0, hashlib.blake2b(v, digest_size=16).hexdigest()]


# ---------------------------------------------------------------- what is read outside a step

OUTSIDE: set = set()                                      # read outside any step: counted for every kept step
_OUT = {"on": False, "aside": 0}


class aside:
    """What the runner reads for itself and gives no step (the plan's notes, the check of the outline): not counted."""
    def __enter__(self):
        _OUT["aside"] += 1

    def __exit__(self, *a):
        _OUT["aside"] -= 1


def start() -> None:
    """Before the first module of the pipeline is imported: the watch on, every known loader tapped before anything can
    fill it, then the modules of the kept steps imported, so that what their imports read is seen (OUTSIDE, or a tap)."""
    if OFF:
        return
    Watch.hook()
    _OUT["on"] = True
    from . import caches
    import importlib
    for mod, attr, filler in caches.KNOWN:                # in this order: the export imports the others and fills osm
        m = importlib.import_module(mod)
        full = caches._size(getattr(m, attr, None))
        if full:
            raise RuntimeError(f"{mod}.{attr} holds {full} value(s) before it could be tapped: what filled it is in no record")
        tap(m, filler)
    for step in sorted(KEPT):
        importlib.import_module(f"pipeline.{step}")


def steps_begin() -> None:
    """The runner's own preparation is over: from here a read outside a step is the runner's bookkeeping."""
    _OUT["on"] = False


# ---------------------------------------------------------------- what a cache was filled from

TAPS: dict = {}


def tap(mod, name: str) -> None:
    """A loader that keeps what it made for the rest of the process (an lru_cache, or the function that fills a module's
    dict): the files read while it was filled are put to every step that calls it afterwards, though the later calls
    open nothing. Without this, a step that finds the OpenStreetMap bundle already parsed by an earlier step would not
    know it reads it. What a loader read is kept for the loader, whatever it was asked (a step asking for one bundle is
    counted as reading every bundle read so far: more than it needs, never less)."""
    f0 = getattr(mod, name)
    if getattr(f0, "_kept_tap", False):
        return
    import functools
    seen = TAPS.setdefault(f"{mod.__name__}.{name}", set())

    @functools.wraps(f0)
    def w(*a, **kw):                                      # watched even when no step is: a cache filled by the export
        with Watch() as sub:                              # serves the steps after it
            v = f0(*a, **kw)
        seen.update(sub.read | sub.listed)
        for ww in Watch.stack:
            ww.read |= seen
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
    """The loaders of caches.KNOWN tapped (start does it first; here for a process that did not start the watch)."""
    start()


def untapped() -> list[str]:
    """At the end of a run: the caches of pipeline modules that hold something and are neither tapped nor classed."""
    from . import caches
    return caches.held()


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
    if "#" in rel:
        return _keys_state(rel)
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
    """The names of the files in config/ and in the area's interim/ and out/ (out/ to one level down), less bookkeeping
    and less out/records: no step reads the elements' records, and a cell's first work on a wall must not run them all."""
    from . import area
    rows = []
    for d, deep in ((area.CONFIG, True), (area.INTERIM, False), (area.OUT, False)):
        if not d.exists():
            continue
        here = [p for p in d.iterdir() if not (d == area.OUT and p.name == "records")]
        it = d.rglob("*") if deep else [*here, *(q for p in here if p.is_dir() for q in p.iterdir())]
        rows += sorted(str(p.relative_to(ROOT)) for p in it if p.name not in BOOK and not p.name.endswith(".tmp"))
    return hashlib.blake2b("\n".join(rows).encode(), digest_size=16).hexdigest()


_CODE: dict = {}
_SRC: dict = {}                                           # a module's (source, the modules it imports), read once a run


def _path(m: str):
    """The file of pipeline module `m` ("terrain", "make.prepare"), a package's __init__ for a package."""
    base = ROOT / "pipeline" / Path(*m.split("."))
    for f in (base.with_suffix(".py"), base / "__init__.py"):
        if f.exists():
            return f
    return None


def _resolve(m: str, level: int, name: str | None) -> str | None:
    """`from <level dots><name> import ...` in module m, as a name under pipeline ("" for the package itself)."""
    pkg = m.split(".")[:-1] if _path(m) and _path(m).name != "__init__.py" else m.split(".")
    if level > 1:
        pkg = pkg[:len(pkg) - (level - 1)] if level - 1 <= len(pkg) else None
        if pkg is None:
            return None
    return ".".join([*pkg, *([name] if name else [])])


def _src(m: str):
    if m not in _SRC:
        f = _path(m)
        if f is None:
            _SRC[m] = None
        else:
            b, names = f.read_bytes(), []
            for n in ast.walk(ast.parse(b)):
                if isinstance(n, ast.ImportFrom) and n.level >= 1:
                    base = _resolve(m, n.level, n.module)
                    if base is None:
                        continue
                    if base:
                        names.append(base)
                    names += [f"{base}.{a.name}".lstrip(".") for a in n.names]      # a submodule, if it is one
                elif isinstance(n, ast.ImportFrom) and (n.module or "").startswith("pipeline."):
                    base = n.module[len("pipeline."):]
                    names += [base] + [f"{base}.{a.name}" for a in n.names]
                elif isinstance(n, ast.ImportFrom) and n.module == "pipeline":
                    names += [a.name for a in n.names]
                elif isinstance(n, ast.Import):
                    names += [a.name[len("pipeline."):] for a in n.names if a.name.startswith("pipeline.")]
                elif (isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", None)) == "import_module"
                      and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
                    v = n.args[0].value                   # importlib.import_module("pipeline.x") or (".x", package)
                    if v.startswith("pipeline."):
                        names.append(v[len("pipeline."):])
                    elif v.startswith("."):
                        lv = len(v) - len(v.lstrip("."))
                        r = _resolve(m, lv, v.lstrip(".") or None)
                        if r:
                            names.append(r)
            _SRC[m] = (b, [x for x in names if x])
    return _SRC[m]


# every step of an arrondissement takes the drawn ground through the export's node (make/prepare.ground_for_the_run)
SERVES = ["make.prepare"]


def code_print(mod: str) -> str:
    """Its module and every module of the pipeline it imports, at the head or in a function, in a package or by name
    (importlib.import_module with a constant), and so on down, with the modules that serve every step (SERVES) and the
    libraries' versions."""
    if mod in _CODE:
        return _CODE[mod]
    from . import memo
    seen, todo = set(), [mod, *SERVES]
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
        return json.loads(_file().read_text())
    except Exception:
        return {}


def _save(rec: dict) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f".kept.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(rec, separators=(",", ":")))
    os.replace(tmp, f)


def holds(step: str, whole: bool = False) -> tuple[bool, str]:
    """(whether the step may be left as it is, why not). `whole`: only on the record of its work (see remember). The
    runner asks only that: a step whose record does not hold has its give-back files taken away (take_away) and works.
    A record of a run that gave back what stood says nothing about what the work reads."""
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


# a step that gives back its output when it finds it standing, without looking at what it is made from: besides those
# the rule by time watches (rebuild._made_from), the quarters (out/quarters.json, watched by nothing)
GIVES_BACK_TOO = {"quarters": ["quarters.json"]}


def outputs(step: str) -> list[Path]:
    """The files whose presence makes the step give back what stands instead of working."""
    from . import area, rebuild
    return [Path(p) for p in rebuild._made_from(step)[1]] + [area.OUT / n for n in GIVES_BACK_TOO.get(step, [])]


def take_away(step: str) -> list[str]:
    """Before a kept step runs because its record does not hold: the files that would make it give back its old output
    are taken away, so that it does its work and its record says what that work reads. (The rule by time, which did this
    before, watches a few sources a step is made from: the path check and the shade read more than it knew, and the
    quarters nothing. A step given back that way after an edit of what it reads left its old output standing.)"""
    gone = []
    for f in outputs(step):
        if f.exists():
            f.unlink()
            gone.append(f.name)
    return gone


def forget(step: str) -> None:
    rec = _load()
    if rec.pop(step, None) is not None:
        _save(rec)


def remember(step: str, w: Watch) -> None:
    """After the step ran: what it read, listed and wrote, for `holds` next time."""
    if OFF or step not in KEPT:
        return
    read = {rel: _state(rel) for rel in sorted((w.read | w.listed | OUTSIDE) - w.wrote)}
    wrote = {rel: _state(rel) for rel in sorted(w.wrote)}
    wrote = {k: v for k, v in wrote.items() if v != ABSENT}
    rec = _load()
    old = rec.get(step)
    if not wrote and old and old.get("whole") and holds(step, whole=True)[0]:
        return                                            # it gave back the output of the work on record, which still holds
    # whole: a record of the step's work. A step that never gives back works at every run (it writes only what changed);
    # one that gives back worked if it wrote (its outputs were taken away first: take_away)
    rec[step] = {"code": code_print(step), "names": names_print(), "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                 "read": read, "wrote": wrote, "removed": sorted(w.gone), "whole": bool(wrote) or not outputs(step),
                 "outside": sorted(OUTSIDE)}
    _save(rec)


# ---------------------------------------------------------------- the audit (KEPT_AUDIT=1)

# files that carry the time of the run that wrote them, or its counts: compared less those keys
STAMPED = {"_made_from.json": ("at", "changed"), "graffiti_rule_stats.json": ("layer",)}


def _content(f: Path):
    """What a file says, for the audit: its digest, or for a stamped JSON file its value less the stamps."""
    keys = STAMPED.get(f.name)
    if keys and f.parent.name in ("art", "out"):
        try:
            d = json.loads(f.read_text())
            return json.dumps({k: v for k, v in d.items() if k not in keys}, sort_keys=True) if isinstance(d, dict) else d
        except Exception:
            pass
    return _digest(f)


def _tree_state() -> dict:
    """Every file of the area's out/ and interim/ but bookkeeping: {rel: (size, mtime_ns)}."""
    from . import area
    out = {}
    for top in (area.OUT, area.INTERIM):
        for dp, dn, fn in os.walk(top):
            dn[:] = [d for d in dn if not d.startswith(".kept_audit")]
            for n in fn:
                f = os.path.join(dp, n)
                rel = _ours(f)
                if rel is not None:
                    st = os.stat(f)
                    out[rel] = (st.st_size, st.st_mtime_ns)
    return out


def _snapshot(dst: Path) -> None:
    """The area's out/ and interim/ as they stand, copied into dst (an APFS clone where the disk allows: no room taken)."""
    import shutil
    import subprocess
    from . import area
    dst.mkdir(parents=True, exist_ok=True)
    for top in (area.OUT, area.INTERIM):
        if not top.exists():
            continue
        if sys.platform == "darwin" and subprocess.run(["cp", "-c", "-R", str(top), str(dst / top.name)]).returncode == 0:
            continue
        shutil.copytree(top, dst / top.name)


def audit(step: str, run_step) -> tuple[list[str], "Watch"]:
    """The step run although its record holds, and made to do its work: every file it is on record as writing, and those
    the rule by time would take away (rebuild._made_from), is moved aside first. Then every file of the area's out/ and
    interim/ that the run changed, made, took away or did not make again is compared with what the kept step had left (a
    copy taken before). Returns the differences and the watch of the run."""
    import shutil
    from . import area
    rec = _load().get(step) or {}
    mine = set(rec.get("wrote", {})) | {r for r in (_ours(str(p)) for p in outputs(step)) if r}
    mine = {r for r in mine if (ROOT / r).is_file()}
    hold = area.INTERIM.parent / f".kept_audit_{step}"
    shutil.rmtree(hold, ignore_errors=True)
    _snapshot(hold)
    was = lambda r: hold / Path(r).relative_to(area.INTERIM.parent.relative_to(ROOT))
    before = _tree_state()
    for r in mine:
        os.remove(ROOT / r)
    w = Watch()
    faults = []
    try:
        with w:
            run_step()
    finally:
        for r in sorted(mine):                            # what the step did not make again is put back as it was
            if not (ROOT / r).exists():
                shutil.copy2(was(r), ROOT / r)
                faults.append(f"{r}: not made again (the step gave back what stood)")
        after = _tree_state()
        try:
            for r in sorted(set(before) | set(after)):
                if any(f.startswith(r + ":") for f in faults) or (before.get(r) == after.get(r) and r not in mine):
                    continue
                if r not in after:
                    faults.append(f"{r}: gone")
                elif r not in before:
                    faults.append(f"{r}: new")
                elif _content(ROOT / r) != _content(was(r)):
                    faults.append(f"{r}: differs from what the kept step left" + ("" if r in mine else " (and is not on its record as written)"))
        finally:
            shutil.rmtree(hold, ignore_errors=True)
    return faults, w
