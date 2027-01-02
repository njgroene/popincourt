"""The area made ready for the parts (rules.py): the export's own preparation (capture.py), with one change.

(Stage 1 also stood in for the area's graffiti, placed here by cell, and kept the streets' ground classes by what they
read. Since main's 7ece496 the graffiti are a layer outside the cells, and the ground classes' key is the present
export's own, export.py: see notes, E3.)

The slow pieces of the preparation are nodes: each is kept in the store under the digest of what it is called with
   and of the files it opens, and is not made again while those are the same (NODES below; `MAKE_NODES=0` turns
   this off, for measuring).
"""
from __future__ import annotations

import functools
import json
import os
import pickle
import time
from pathlib import Path

from . import capture, core, store

NODES_ON = os.environ.get("MAKE_NODES", "1") != "0"
NODE_LOG: dict = {}


class Opened:
    """The files a piece of work opens while it runs, recorded: by Python's audit hook (`open`), and through
    geopandas/pyogrio, which open theirs in C. Only files of the repository's config/ and data/ count."""
    stack: list = []
    hooked = False

    def __enter__(self):
        from .. import area
        self.files, self.root = set(), str(area.ROOT)
        if not Opened.hooked:
            import sys
            sys.addaudithook(Opened._hook)
            import geopandas, pyogrio
            for mod, fname in ((geopandas, "read_file"), (pyogrio, "read_dataframe")):
                f0 = getattr(mod, fname)

                def w(path, *a, _f0=f0, **kw):
                    Opened.note(path)
                    return _f0(path, *a, **kw)
                setattr(mod, fname, w)
            Opened.hooked = True
        Opened.stack.append(self)
        return self

    def __exit__(self, *a):
        Opened.stack.remove(self)

    @staticmethod
    def _hook(event, args):
        if event == "open" and Opened.stack and args and isinstance(args[0], (str, Path)):
            mode = args[1] if len(args) > 1 and isinstance(args[1], str) else "r"
            if "r" in mode and "+" not in mode or mode == "rb":
                Opened.note(args[0])

    @staticmethod
    def note(path):
        p = str(path)
        for o in Opened.stack:
            if p.startswith(o.root) and ("/config/" in p or "/data/" in p) and "/data/store/" not in p and "/cache/" not in p:
                o.files.add(p)


_FH: dict = {}


def _fhash(p: str) -> str | None:
    """A file's content hash; read again only when its size or time moved since it was last hashed (kept beside the
    store: a big LiDAR file is not read for nothing at every build)."""
    try:
        st = Path(p).stat()
    except OSError:
        return None
    if not _FH:
        f = core_root() / "file_hashes.json"
        _FH.update(json.loads(f.read_text()) if f.exists() else {})
        _FH["__file"] = str(f)
    k = f"{st.st_size}:{st.st_mtime_ns}"
    if _FH.get(p, [None])[0] != k:
        _FH[p] = [k, core.h(Path(p).read_bytes())]
        Path(_FH["__file"]).write_text(json.dumps(_FH))
    return _FH[p][1]


VERSION = "2"      # of a node's trace: only traces of this version answer (1: phase 0a and stage 2, whose ground could hold no file)


class NodeError(RuntimeError):
    pass


AUDIT = {"on": False}      # cells --audit: each node's calls kept, to be made afresh and compared (audit_nodes)
NODE_CALLS: list = []


def _same(a, b) -> bool:
    """Two values equal, whatever order a set or a dict was filled in (a pickle's bytes may differ for that alone)."""
    import numpy as np
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, np.ndarray):
        return a.shape == b.shape and a.dtype == b.dtype and bool(np.array_equal(a, b, equal_nan=a.dtype.kind == "f"))
    if hasattr(a, "equals") and hasattr(a, "columns"):   # a (Geo)DataFrame
        try:
            return bool(a.equals(b))
        except Exception:
            return False
    if hasattr(a, "wkb"):
        return a.wkb == b.wkb
    if type(a).__name__ == "cKDTree":                     # its pickle is not the same twice: the points are what it says
        return _same(np.asarray(a.data), np.asarray(b.data))
    if type(a).__module__.startswith("pipeline.") and hasattr(a, "__dict__"):    # an object of the pipeline's own: by what it holds
        return _same(vars(a), vars(b))
    try:
        return bool(a == b)
    except Exception:
        return pickle.dumps(a) == pickle.dumps(b)


def _args(a, kw) -> bytes:
    """A call's arguments as they were (the caller may change them afterwards)."""
    return pickle.dumps((a, kw), protocol=pickle.HIGHEST_PROTOCOL)


def audit_nodes() -> dict:
    """Each node called in this process made afresh (its caches emptied, nothing from the store) and compared with what
    the call gave: {name: "same" | "differs" | why not}. What the store gave back for a node that should have been made
    again shows here."""
    from .. import caches
    out = {}
    for name, fn, args, given in NODE_CALLS:
        a, kw = pickle.loads(args)
        v = pickle.loads(given)
        caches.empty()
        try:
            v2 = fn(*a, **kw)
        except Exception as e:
            out[name] = f"not made: {type(e).__name__}: {e}"[:200]
            continue
        same = given == pickle.dumps(v2, protocol=pickle.HIGHEST_PROTOCOL) or _same(v, v2)
        out[name] = "same" if same and out.get(name, "same") == "same" else "differs"
    return out


def _node(name: str, fn, key_of, reads: bool = True):
    """`fn` kept in the store: under the digest of its arguments (`key_of`), of its code (core.reach: its source and that
    of every function of the pipeline it reaches, with the plain constants they read), of the area's config, and of
    every file it opened when it was made (recorded, not declared). A call whose key and files are those of a trace on
    record gives back its output.

    `reads`: the work reads files (the ground, the zebras). Made, it must have opened at least one: a node that reads files
    and records none found its value in memory, and its trace would hold for ever (`all([])`): that is an error, not a
    trace. Before it is made, every loader of the pipeline that keeps what it read is emptied (caches.KNOWN); while a
    cache nobody has classed holds something (caches.held), the value is made but no trace is kept."""
    from .. import caches
    inner = fn                                        # the function itself, through an lru_cache or a watch (kept.tap)
    while getattr(inner, "__wrapped__", None) is not None and (not hasattr(inner, "__code__") or getattr(inner, "_kept_tap", False)
                                                               or getattr(inner, "_node", False)):
        inner = inner.__wrapped__
    code: list = []

    @functools.wraps(fn)
    def wrapped(*a, **kw):
        st = store.of()
        t = time.time()
        if not code:                                      # the code it runs, and what that reaches by name (as a rule's)
            code.append(core.reach(inner, through_caches=True))
        try:
            ka = core.digest([name, key_of(*a, **kw), code[0], _config()])
        except Exception as e:                            # what it is made from has no digest: made, and said so
            NODE_LOG[name] = {"made": True, "why": f"no key: {type(e).__name__}: {e}"[:200], "s": 0.0}
            return fn(*a, **kw)
        from .. import area
        here = lambda f: f if os.path.isabs(f) and not f.startswith("config/") and not f.startswith("data/") else str(area.ROOT / f)
        for tr in st.traces("node", name):                # files are kept relative to the repository (a store moves with it)
            if (tr.get("version") == VERSION and tr["args"] == ka and tr.get("rel") and (tr["files"] or not reads)
                    and all(_fhash(here(f)) == h for f, h in tr["files"]) and st.has(tr["out"])):
                v = pickle.loads(st.get(tr["out"]))
                from .. import kept                       # a step the runner watches reads those files, though it opens none
                kept.saw([here(f) for f, _ in tr["files"]])
                NODE_LOG[name] = {"made": False, "files": len(tr["files"]), "s": round(time.time() - t, 2)}
                if AUDIT["on"]:                           # as given: its caller may change it afterwards
                    NODE_CALLS.append((name, fn, _args(a, kw), st.get(tr["out"])))
                return v
        # what the process holds already in memory would not be opened again, and its file would go unrecorded: every
        # loader of the pipeline that keeps what it read is emptied first (caches.KNOWN: OpenStreetMap, the grid's
        # ground, the shared folders, the drawn ground, the street names, the artworks' footprints)
        caches.empty()
        unknown = caches.held()
        with Opened() as op:
            v = fn(*a, **kw)
        if AUDIT["on"]:
            NODE_CALLS.append((name, fn, _args(a, kw), pickle.dumps(v, protocol=pickle.HIGHEST_PROTOCOL)))
        if reads and not op.files:
            raise NodeError(f"node {name} read no file: its value came from memory (a cache not emptied?), and a trace "
                            f"without files would answer for ever. Caches holding something: {caches.known_full() + unknown}")
        if unknown:
            NODE_LOG[name] = {"made": True, "files": sorted(Path(f).name for f in op.files), "s": round(time.time() - t, 2),
                              "not kept": f"caches nobody has classed held something: {unknown} (pipeline/caches.py)"}
            return v
        try:
            out = st.put(pickle.dumps(v, protocol=pickle.HIGHEST_PROTOCOL))
            root = str(area.ROOT) + os.sep
            st.keep("node", name, "main", {"args": ka, "files": sorted((f[len(root):] if f.startswith(root) else f, _fhash(f)) for f in op.files),
                                           "out": out, "version": VERSION, "rel": True})
        except Exception as e:
            NODE_LOG[name + " (not kept)"] = f"{type(e).__name__}: {e}"[:200]
        NODE_LOG[name] = {"made": True, "files": sorted(Path(f).name for f in op.files), "s": round(time.time() - t, 2)}
        return v
    return wrapped


def _config() -> str:
    """The area's config file, as a node reads its settings through `area` (which read it when it was imported)."""
    from .. import area
    return core.h(Path(area.FILE).read_bytes()) if Path(area.FILE).exists() else "-"


def core_root():
    return store.home()


def _files(*paths):
    return [(str(p), Path(p).read_bytes() if Path(p).exists() else None) for p in paths]


def prepare(then=None) -> dict:
    from .. import export as E
    from .. import kerbs, roofs, streetlife, terrain, quays as quays_hand, area
    patched = []
    if NODES_ON:
        # terrain.ground: the streets' sheet, the railway's bed, the lower quays (7 s): made from the LiDAR ground model, the
        # street plan's kerbs and OpenStreetMap, the water, the railway, the hand file of the quays
        if not _is_node(terrain.ground):                  # the runner's (ground_for_the_run) is the same node
            patched.append((terrain, "ground", _node("terrain.ground", terrain.ground, lambda: [])))
        # the street life placed round what stands in the street (3 s): its arguments say it all
        patched.append((streetlife, "place", _node("streetlife.place", streetlife.place, lambda *a, **kw: [a, sorted(kw.items())], reads=False)))
        # the zebra crossings (2.7 s)
        patched.append((kerbs, "zebra", _node("kerbs.zebra", kerbs.zebra, lambda *a, **kw: [a, sorted(kw.items())])))
        # the blocks of touching buildings (1.3 to 2.2 s: a union of every footprint, buffered out and in), by the footprints
        # themselves: a height, a period, a door or a gate leaves them as they were (phase 0c)
        patched.append((roofs, "blocks", _node("roofs.blocks", roofs.blocks, lambda b: [_geoms(b)], reads=False)))
        # config/quays.yaml, parsed 16 times by the present preparation (2.7 s): once for its text
        patched.append((quays_hand, "config", _once_per_text(quays_hand.config, area.ROOT / "config" / "quays.yaml")))
    keep = [(m, n, getattr(m, n)) for m, n, _ in patched]
    for m, n, v in patched:
        setattr(m, n, v)
    NODE_LOG.clear()
    try:
        state = capture.prepare(then=then)
    finally:
        for m, n, v in keep:
            setattr(m, n, v)
    state["__nodes"] = dict(NODE_LOG)
    return state


def _geoms(b) -> str:
    """The digest of a frame's geometries, in order, as their WKB bytes."""
    import hashlib
    import shapely
    h = hashlib.blake2b(digest_size=16)
    for w in shapely.to_wkb(b.geometry.values):
        h.update(w)
        h.update(b"|")
    return h.hexdigest()


def _once_per_text(fn, path: Path):
    memo: dict = {}

    @functools.wraps(fn)
    def wrapped(*a, **kw):
        k = (path.read_bytes() if path.exists() else b"", repr(a), repr(sorted(kw.items())))
        if k not in memo:
            memo[k] = fn(*a, **kw)
        return pickle.loads(pickle.dumps(memo[k]))
    return wrapped


def ground_for_the_run() -> None:
    """terrain.ground, for every step of a run of an arrondissement, through the export's node: the steps after the
    export that stand things on the drawn ground (the markets, the shade, the stairways) find it in the store, made from
    the same files, instead of making it again (7 to 23 s). It used to be made by the first step of the run to ask for it
    (the stairways, before the export) and kept for the process; a step left as it is (kept.py) asks for nothing, and
    the cost went to the next one (phase 0c)."""
    from .. import area, terrain
    if not NODES_ON or area.PARTS or _is_node(terrain.ground):
        return
    f = _node("terrain.ground", terrain.ground, lambda: [])

    @functools.wraps(terrain.ground)
    def ground():
        if "g" not in terrain._GROUND:                    # once a run, as terrain.ground itself
            terrain._GROUND["g"] = f()
        return terrain._GROUND["g"]
    ground._node = True
    ground._kept_tap = False                              # wraps copied the tapped ground's mark: this one is not tapped yet
    terrain.ground = ground
    from .. import kept
    kept.tap(terrain, "ground")                           # every call, not only the first, puts the files to the step


def _is_node(f) -> bool:
    while f is not None:
        if getattr(f, "_node", False):
            return True
        f = getattr(f, "__wrapped__", None)
    return False
