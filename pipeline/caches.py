"""The pipeline's caches: what a module keeps in memory for the rest of the process once it has read it from files.

A piece of work that is kept by the files it opened (a node of the build, make/prepare.py) must not find such a cache
already full: it would be given the value without opening the file, and its record would miss the file. So:

- KNOWN are the loaders that keep what they read: each can be emptied (`empty`), and each is named with the function
  that fills it, so that a watch of what a step reads can be put on that function;
- NOT_FROM_FILES are module caches that hold something else (a log, digests keyed by a file's own size and time, a
  value keyed by the text of the file it was read from, which is read again at each call), with the reason;
- `held()` scans every pipeline module loaded for a cache that holds something: an lru_cache with entries, or a module
  dict, list or set whose name is private and in capitals (`_GROUND`). What it finds outside both lists is a cache
  nobody has classed: a node is not kept while one holds something, and the runner reports one at the end of a run.
"""
from __future__ import annotations

import re
import sys

# (module, attribute, the function that fills it): an lru_cache is its own filler
KNOWN = [
    ("pipeline.osm", "bundle", "bundle"),
    ("pipeline.osm", "_elements", "_elements"),
    ("pipeline.grid", "_ground", "_ground"),
    ("pipeline.shared", "folder", "folder"),
    ("pipeline.terrain", "_GROUND", "ground"),
    ("pipeline.export", "_NAMED", "_named_streets"),
    ("pipeline.artworks", "_FOOT", "_deep_inside"),
]
NOT_FROM_FILES = {
    "pipeline.memo._YAML": "keyed by the text of the file, which memo.yaml reads again at every call",
    "pipeline.make.prepare._FH": "the store's digests of files, keyed by each file's size and time",
    "pipeline.make.prepare.NODE_LOG": "a log of the nodes of the last preparation",
    "pipeline.make.core.RULES": "the rules declared",
    "pipeline.make.core.SOURCES": "the sources declared",
    "pipeline.kept._CODE": "digests of the pipeline's code, read once a run",
    "pipeline.kept._SRC": "the pipeline's sources, read once a run",
    "pipeline.kept.TAPS": "what the tapped loaders read",
    "pipeline.caches._TABLES": "the names of the modules' written-out tables",
    "pipeline.kept._SKIP": "the folders a watch does not count, worked out from the repository's place",
    "pipeline.make.rules._C": "the export's preparation indexed for the parts (rules.setup, inside the export step, which is not kept)",
}
_PRIVATE = re.compile(r"^_[A-Z][A-Z0-9_]*$")


def _get(mod: str, attr: str):
    m = sys.modules.get(mod)
    return None if m is None else getattr(m, attr, None)


def _size(v) -> int:
    if hasattr(v, "cache_info"):
        try:
            return v.cache_info().currsize
        except Exception:
            return 0
    if isinstance(v, (dict, list, set)):
        return len(v)
    return 0


def empty() -> None:
    """Every known loader emptied (those of modules not imported yet are empty)."""
    for mod, attr, _ in KNOWN:
        v = _get(mod, attr)
        while v is not None and not hasattr(v, "cache_clear") and hasattr(v, "__wrapped__") and not isinstance(v, (dict, list, set)):
            v = v.__wrapped__
        if v is None:
            continue
        if hasattr(v, "cache_clear"):
            v.cache_clear()
        elif isinstance(v, (dict, list, set)):
            v.clear()


def known_full() -> list[str]:
    return [f"{mod}.{attr}" for mod, attr, _ in KNOWN if _size(_get(mod, attr))]


def held() -> list[str]:
    """Every cache of a loaded pipeline module that holds something and is in neither list."""
    known = {f"{m}.{a}" for m, a, _ in KNOWN}
    out = []
    for name, m in list(sys.modules.items()):
        if m is None or not (name == "pipeline" or name.startswith("pipeline.")):
            continue
        for k, v in list(vars(m).items()):
            full = f"{name}.{k}"
            if full in known or full in NOT_FROM_FILES:
                continue
            if hasattr(v, "cache_info") and getattr(v, "__module__", name) == name:
                if _size(v):
                    out.append(full)
            elif isinstance(v, (dict, list, set)) and _PRIVATE.match(k) and v and k not in _tables(name, m):
                out.append(full)
    return sorted(out)


_TABLES: dict = {}


def _tables(name: str, m) -> set:
    """The names a module sets at its head to a table written out in its source (a dict, list or set display that is not
    empty): constants, not caches (graffiti_rule._STROKE)."""
    if name not in _TABLES:
        import ast
        got = set()
        try:
            tree = ast.parse(open(m.__file__, "rb").read())
        except Exception:
            tree = None
        for n in (tree.body if tree else []):
            tg, val = (n.targets, n.value) if isinstance(n, ast.Assign) else ([n.target], n.value) if isinstance(n, ast.AnnAssign) else ([], None)
            if isinstance(val, (ast.Dict, ast.List, ast.Set, ast.Tuple)) and (getattr(val, "keys", None) or getattr(val, "elts", None)):
                got |= {t.id for t in tg if isinstance(t, ast.Name)}
        _TABLES[name] = got
    return _TABLES[name]
