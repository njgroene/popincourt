"""The area made ready for the pilot's parts: the present export's preparation (capture.py), with two changes.

1. The graffiti are not placed for the whole area here: `export._graffiti` is stood in for by a function that keeps its
   arguments, and the `graffiti` part of each cell places the walls of that cell (parts.py).
2. The slow pieces of the preparation are nodes: each is kept in the store under the digest of what it is called with
   and of the files it opens, and is not made again while those are the same (NODES below; `PILOT_NODES=0` turns
   this off, for measuring).
"""
from __future__ import annotations

import functools
import json
import os
import pickle
import time
from pathlib import Path

from . import capture, core

NODES_ON = os.environ.get("PILOT_NODES", "1") != "0"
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
            if p.startswith(o.root) and ("/config/" in p or "/data/" in p) and "/data/pilot/" not in p and "/cache/" not in p:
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
        f = Path(os.environ.get("PILOT_STORE", core_root())) / "file_hashes.json"
        _FH.update(json.loads(f.read_text()) if f.exists() else {})
        _FH["__file"] = str(f)
    k = f"{st.st_size}:{st.st_mtime_ns}"
    if _FH.get(p, [None])[0] != k:
        _FH[p] = [k, core.h(Path(p).read_bytes())]
        Path(_FH["__file"]).write_text(json.dumps(_FH))
    return _FH[p][1]


def _node(name: str, fn, key_of):
    """`fn` kept in the store: under the digest of its arguments (`key_of`) and of every file it opened when it was made
    (recorded, not declared). A call whose arguments and files are those of a trace on record gives back its output."""
    @functools.wraps(fn)
    def wrapped(*a, **kw):
        st = core.Store(Path(os.environ.get("PILOT_STORE", core_root())) / "store")
        t = time.time()
        try:
            ka = core.digest([name, key_of(*a, **kw)])
        except Exception as e:                            # what it is made from has no digest: made, and said so
            NODE_LOG[name] = {"made": True, "why": f"no key: {type(e).__name__}: {e}"[:200], "s": 0.0}
            return fn(*a, **kw)
        for tr in st.traces("node", name):
            if tr["args"] == ka and all(_fhash(f) == h for f, h in tr["files"]) and st.has(tr["out"]):
                v = pickle.loads(st.get(tr["out"]))
                NODE_LOG[name] = {"made": False, "files": len(tr["files"]), "s": round(time.time() - t, 2)}
                return v
        # what the process holds already in memory would not be opened again, and its file would go unrecorded: the few
        # caches of the pipeline's loaders are emptied first (osm, the grid's ground, the street names)
        from .. import export as E, grid, osm
        osm.bundle.cache_clear(); osm._elements.cache_clear(); grid._ground.cache_clear(); E._NAMED.clear()
        with Opened() as op:
            v = fn(*a, **kw)
        try:
            out = st.put(pickle.dumps(v, protocol=pickle.HIGHEST_PROTOCOL))
            st.keep("node", name, "main", {"args": ka, "files": sorted((f, _fhash(f)) for f in op.files), "out": out, "version": "1"})
        except Exception as e:
            NODE_LOG[name + " (not kept)"] = f"{type(e).__name__}: {e}"[:200]
        NODE_LOG[name] = {"made": True, "files": sorted(Path(f).name for f in op.files), "s": round(time.time() - t, 2)}
        return v
    return wrapped


def core_root():
    from .. import area
    return area.ROOT / "data" / "pilot" / area.NAME


def _files(*paths):
    return [(str(p), Path(p).read_bytes() if Path(p).exists() else None) for p in paths]


def prepare() -> dict:
    from .. import export as E
    from .. import kerbs, streetlife, terrain, quays as quays_hand, area
    got: dict = {}
    real = E._graffiti

    def stand_in(b, shape, skip, era_of, read_fronts, brick_share, levels, profiles, zfun, zstreet, zlow, zbed, quays, zone,
                 bank_faces, rail_faces, stretches, home, ox, oy, z0):
        got.update(b=b, shape=shape, skip=skip, era_of=era_of, read_fronts=read_fronts, brick_share=brick_share, levels=levels, profiles=profiles,
                   zfun=zfun, zstreet=zstreet, zlow=zlow, zbed=zbed, quays=quays, zone=zone, bank_faces=bank_faces, rail_faces=rail_faces,
                   stretches=stretches, home=home, ox=ox, oy=oy, z0=z0)
        return {}, {"placed by": "the pilot's graffiti parts"}

    patched = [(E, "_graffiti", stand_in), (E.graffiti_step, "PLACED", Path(core_root()) / "graffiti_placed.scratch.json")]
    if NODES_ON:
        # terrain.ground: the streets' sheet, the railway's bed, the lower quays (7 s): made from the LiDAR ground model, the
        # street plan's kerbs and OpenStreetMap, the water, the railway, the hand file of the quays
        patched.append((terrain, "ground", _node("terrain.ground", terrain.ground, lambda: [])))
        # the street life placed round what stands in the street (3 s): its arguments say it all
        patched.append((streetlife, "place", _node("streetlife.place", streetlife.place, lambda *a, **kw: [a, sorted(kw.items())])))
        # the zebra crossings (2.7 s)
        patched.append((kerbs, "zebra", _node("kerbs.zebra", kerbs.zebra, lambda *a, **kw: [a, sorted(kw.items())])))
        # config/quays.yaml, parsed 16 times by the present preparation (2.7 s): once for its text
        patched.append((quays_hand, "config", _once_per_text(quays_hand.config, area.ROOT / "config" / "quays.yaml")))
        # the streets' ground classes (some 30 s): the present export keeps one result, under the source of the whole of
        # export.py, so any edit of that file (a comment) makes it again, and going back makes it again. Here: under the
        # source of the functions of export.py it reaches, and one result kept for each key
        from .. import memo
        patched.append((memo, "source", _source_reached(memo.source, E, "_ground_classes")))
        patched.append((memo, "kept", _kept_by_key(memo.kept, {"ground_classes"})))
    keep = [(m, n, getattr(m, n)) for m, n, _ in patched]
    for m, n, v in patched:
        setattr(m, n, v)
    NODE_LOG.clear()
    try:
        state = capture.prepare()
    finally:
        for m, n, v in keep:
            setattr(m, n, v)
    state["__graffiti_args"], state["__graffiti_fn"], state["__nodes"] = got, real, dict(NODE_LOG)
    return state


def reached(mod, start: str) -> list:
    """The functions of `mod` that `start` can call by name (its code's names, and theirs, in its nested code too)."""
    import types
    seen, todo = [], [start]
    while todo:
        n = todo.pop()
        f = getattr(mod, n, None)
        if n in seen or not isinstance(f, types.FunctionType) or f.__module__ != mod.__name__:
            continue
        seen.append(n)
        codes = [f.__code__]
        while codes:
            c = codes.pop()
            todo += list(c.co_names)
            codes += [k for k in c.co_consts if isinstance(k, types.CodeType)]
    return sorted(seen)


def _codes(f):
    import types
    out, todo = [], [f.__code__]
    while todo:
        c = todo.pop()
        out.append(c)
        todo += [k for k in c.co_consts if isinstance(k, types.CodeType)]
    return out


def _source_reached(real, mod, start: str):
    import inspect

    @functools.wraps(real)
    def source(*modules):
        if mod not in modules:
            return real(*modules)
        import types
        rest = [m for m in modules if m is not mod]
        names = reached(mod, start)
        # and the module's constants those functions name (ROAD_WIDTH, KERB...): their values, not the file's text
        consts = sorted({c for n in names for code in _codes(getattr(mod, n)) for c in code.co_names
                         if hasattr(mod, c) and not isinstance(getattr(mod, c), (types.FunctionType, types.ModuleType, type))})
        NODE_LOG["ground_classes: functions and constants of export.py read"] = [len(names), len(consts)]
        return core.digest([real(*rest) if rest else "", [(n, inspect.getsource(getattr(mod, n))) for n in names],
                            [(c, repr(getattr(mod, c))) for c in consts]])
    return source


def _kept_by_key(real, names: set):
    @functools.wraps(real)
    def kept(name, key, make):
        if name not in names:
            return real(name, key, make)
        t = time.time()
        made = []
        v = real(f"{name}.{key[:16]}", key, lambda: made.append(1) or make())
        NODE_LOG[name] = {"made": bool(made), "s": round(time.time() - t, 2)}
        return v
    return kept


def _once_per_text(fn, path: Path):
    memo: dict = {}

    @functools.wraps(fn)
    def wrapped(*a, **kw):
        k = (path.read_bytes() if path.exists() else b"", repr(a), repr(sorted(kw.items())))
        if k not in memo:
            memo[k] = fn(*a, **kw)
        return pickle.loads(pickle.dumps(memo[k]))
    return wrapped
