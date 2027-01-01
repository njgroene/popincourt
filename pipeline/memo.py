"""Fingerprints of what a piece of work is made from, and the slow pieces kept on disk under them.

The export makes a cell from what the steps before it left, read through a long preparation. Two things here let
it do only the work a change asks for (export.py, "made from"):

  - `Digest`: a fingerprint of values as the code holds them (shapes, arrays, tables, dicts, numbers), exact to the
    last bit: two values with one fingerprint are the same value, so what is made from them is the same.
  - `kept(name, key, make)`: a slow result kept on disk under the fingerprint of everything it is made from
    (`data/areas/<area>/cache/<name>.pkl`, one result a name). Another fingerprint makes it again. The cache is not
    under `interim/`, whose files the runner watches, nor under `out/`, which is shipped.
  - `yaml(path)`: a hand file read once: the parsed file is kept under the fingerprint of its text
    (`data/cache/yaml.pkl`), so the 126 landmark files are not parsed again by every step that looks at them.

Nothing here decides what a result is made from: the caller says it, and says all of it.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import struct
import sys
from pathlib import Path

from . import area

CACHE = area.ROOT / "data" / "areas" / area.NAME / "cache"
SHARED = area.ROOT / "data" / "cache"


class Digest:
    """A running sha1 of values. Each value goes in with its kind, so that 1, 1.0, "1" and [1] differ."""

    def __init__(self):
        self.h = hashlib.sha1()

    def __call__(self, *vals) -> "Digest":
        for v in vals:
            self._one(v)
        return self

    def _tag(self, t: bytes, n: int = 0):
        self.h.update(t + struct.pack("<q", n))

    def _one(self, v):
        import numpy as np
        if v is None or isinstance(v, bool):
            self._tag(b"b", -1 if v is None else int(v))
        elif isinstance(v, (int, np.integer)):
            self._tag(b"i")
            self.h.update(str(int(v)).encode())
        elif isinstance(v, (float, np.floating)):
            self._tag(b"f")
            self.h.update(struct.pack("<d", float(v)))
        elif isinstance(v, str):
            b = v.encode()
            self._tag(b"s", len(b))
            self.h.update(b)
        elif isinstance(v, bytes):
            self._tag(b"y", len(v))
            self.h.update(v)
        elif isinstance(v, np.ndarray):
            if v.dtype == object:
                import shapely
                flat = v.ravel()
                if len(flat) and shapely.is_geometry(flat).all():   # shapes, many at once
                    w = shapely.to_wkb(flat, include_srid=False, output_dimension=3, byte_order=1)
                    self._tag(b"G", len(w))
                    self.h.update(np.array([len(x) for x in w], np.int64).tobytes())
                    self.h.update(b"".join(w))
                    return
                self._tag(b"O", len(flat))
                for x in flat:
                    self._one(x)
            else:
                a = np.ascontiguousarray(v)
                self._tag(b"a", a.size)
                self.h.update(str(a.dtype).encode() + str(a.shape).encode())
                self.h.update(a.tobytes())
        elif isinstance(v, dict):
            self._tag(b"d", len(v))
            for k, x in v.items():                         # in the dict's own order: the code reads it in that order
                self._one(k)
                self._one(x)
        elif isinstance(v, (list, tuple)):
            self._tag(b"l", len(v))
            for x in v:
                self._one(x)
        elif isinstance(v, (set, frozenset)):
            self._tag(b"S", len(v))
            for x in sorted(v, key=repr):
                self._one(x)
        elif hasattr(v, "geom_type") and hasattr(v, "wkb"):  # a shape: its coordinates in their order, bit for bit
            import shapely
            self._tag(b"g")
            self.h.update(shapely.to_wkb(v, include_srid=False, output_dimension=3, byte_order=1))
        elif hasattr(v, "columns") and hasattr(v, "index"):  # a table: its index, then each column
            self._tag(b"T", len(v))
            self._one([str(c) for c in v.columns])
            self._one(np.asarray(v.index))
            for c in v.columns:
                col = v[c]
                if hasattr(col, "geom_type"):              # a GeoSeries
                    self._one(np.asarray(col.values, dtype=object))
                else:
                    self._one(np.asarray(col.values))
        elif callable(v):
            raise TypeError(f"a function has no fingerprint: {v!r}")
        else:
            self._tag(b"r")
            self.h.update(repr(v).encode())

    def hex(self, n: int = 20) -> str:
        return self.h.hexdigest()[:n]


def digest(*vals) -> str:
    return Digest()(*vals).hex()


def source(*modules) -> str:
    """The fingerprint of the source of some modules: what a kept result is made by."""
    d = Digest()
    for m in modules:                                       # by file: run as `python -m`, a module is called __main__
        d(Path(m.__file__).name, Path(m.__file__).read_bytes())
    return d.hex()


def reached(module, *starts: str) -> str:
    """The fingerprint of what some functions of a module are made by: their own source, that of every function of the
    same module they call by name (and those call), and the values of the module's constants they name. An edit
    elsewhere in the module (another function, a comment between two) leaves it as it was, where `source` changes."""
    import inspect
    import types

    def codes(f):
        out, todo = [], [f.__code__]
        while todo:
            c = todo.pop()
            out.append(c)
            todo += [k for k in c.co_consts if isinstance(k, types.CodeType)]
        return out
    seen, todo = [], list(starts)
    while todo:
        n = todo.pop()
        f = getattr(module, n, None)
        if n in seen or not isinstance(f, types.FunctionType) or f.__module__ != module.__name__:
            continue
        seen.append(n)
        todo += [c for code in codes(f) for c in code.co_names]
    consts = sorted({c for n in seen for code in codes(getattr(module, n)) for c in code.co_names
                     if hasattr(module, c) and not isinstance(getattr(module, c), (types.FunctionType, types.ModuleType, type))})
    return digest([(n, inspect.getsource(getattr(module, n))) for n in sorted(seen)], [(c, repr(getattr(module, c))) for c in consts])


def kept(name: str, key: str, make, keep: int = 1):
    """`make()`, or what it gave under the same `key`. One result is kept for each name; with `keep` more than one, the
    results of the last `keep` keys, so that going back to an earlier state (an edit taken back) finds its result."""
    if keep > 1:
        f = CACHE / f"{name}.{key}.pkl"
        if f.exists():
            try:
                with open(f, "rb") as fh:
                    had, val = pickle.load(fh)
                if had == key:
                    os.utime(f)                             # the newest kept is the one last used
                    return val
            except Exception:
                pass
        val = make()
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f".{os.getpid()}.tmp")
        with open(tmp, "wb") as fh:
            pickle.dump((key, val), fh, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, f)
        old = sorted(CACHE.glob(f"{name}.*.pkl"), key=lambda q: q.stat().st_mtime, reverse=True)
        for q in old[keep:]:
            q.unlink(missing_ok=True)
        return val
    f = CACHE / f"{name}.pkl"
    if f.exists():
        try:
            with open(f, "rb") as fh:
                had, val = pickle.load(fh)
            if had == key:
                return val
        except Exception:                                   # a file cut short or of an older form: made again
            pass
    val = make()
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f".{os.getpid()}.tmp")
    with open(tmp, "wb") as fh:
        pickle.dump((key, val), fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, f)
    return val


_YAML: dict | None = None
_YAML_NEW = False


def yaml(path) -> object:
    """A YAML file as yaml.safe_load gives it, parsed once for its text. Every call gets its own copy."""
    global _YAML, _YAML_NEW
    import yaml as y
    text = Path(path).read_text()                          # read as the callers always read it
    key = hashlib.sha1(text.encode()).hexdigest()
    if _YAML is None:
        _YAML = {}
        try:
            with open(SHARED / "yaml.pkl", "rb") as fh:
                _YAML = pickle.load(fh)
        except Exception:
            pass
    if key not in _YAML:
        _YAML[key] = pickle.dumps(y.safe_load(text), protocol=pickle.HIGHEST_PROTOCOL)
        if not _YAML_NEW:
            import atexit
            atexit.register(yaml_save)
        _YAML_NEW = True
    return pickle.loads(_YAML[key])


def yaml_save() -> None:
    """Keep what `yaml` parsed for the next process (when the process ends)."""
    global _YAML_NEW
    if not _YAML_NEW or _YAML is None:
        return
    SHARED.mkdir(parents=True, exist_ok=True)
    try:
        with open(SHARED / "yaml.pkl", "rb") as fh:          # another process may have kept others meanwhile
            have = pickle.load(fh)
    except Exception:
        have = {}
    have.update(_YAML)
    if len(have) > 4000:                                    # files edited many times: keep the newest
        have = dict(list(have.items())[-4000:])
    tmp = SHARED / f"yaml.{os.getpid()}.tmp"
    with open(tmp, "wb") as fh:
        pickle.dump(have, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, SHARED / "yaml.pkl")
    _YAML_NEW = False


def versions() -> dict:
    """The libraries whose arithmetic is in every cell: another version may round a coordinate otherwise."""
    import geopandas
    import mapbox_earcut
    import numpy
    import pandas
    import shapely
    gltf = area.ROOT / "web" / "node_modules" / "gltfpack" / "package.json"
    return {"python": sys.version.split()[0], "numpy": numpy.__version__, "shapely": shapely.__version__, "geos": shapely.geos_version_string,
            "pandas": pandas.__version__, "geopandas": geopandas.__version__, "earcut": getattr(mapbox_earcut, "__version__", "?"),
            "gltfpack": json.loads(gltf.read_text()).get("version", "?") if gltf.exists() else "?"}
