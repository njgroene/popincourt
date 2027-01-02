"""The build core: rules with a version, reads recorded through a handle, outputs kept by their hash.

A *rule* makes one *part* for one *key* (a cell, a landmark, the area). It is a plain function `f(ctx, key)` that
reads everything it uses through `ctx.read(source, *args)` or `ctx.need(rule, key)`, and returns bytes or a value
that pickles. For each (rule, key) the core keeps a *record*:

    {"version": the rule's version, "variant": the variant it was made under,
     "reads": [[source, args, digest of what came back], ...], "out": hash of the output, "code": hash of the rule's source}

and the output itself in a content-addressed store (`objects/<hash[:2]>/<hash>`), never overwritten, never pruned by
a build. A part is *fresh* when a trace of it (the record of one making: up to eight are kept, newest first) has the rule's
version and every read of it, made again, gives the same digest; a fresh part is not made. Going back to an earlier
state (an edit undone, a variant switched back) finds the older trace and its output, still in the store. A part that is made and comes out with the hash it had stops the wave there: what
read it (through `ctx.need`) finds the same digest and stays fresh. A rule whose source changed while its version did
not was, in stage 1, *not* made again (a drift, noted); since stage 2 a trace holds only while the fingerprint of all
the code the rule reaches (`reach`: its own source, the helpers it calls by name in any pipeline module, the constants
they name) is the one recorded, so an edit to a helper remakes what calls it, and an edit taken back finds its old
trace. The version stays, for a change the code does not show (a data file read outside `ctx.read`).

Sources are named functions `source(name)(fn)`: `fn(*args)` gives a value (a slice of a layer, a file's bytes, a
config entry). The digest of that value is what is recorded, so a source that gives a cell's slice of a big table
records only that slice. A source must be cheap to call: it is called again for every read when a part is checked.

Scope: `build(rule, keys)` makes what is stale among `keys` only; `status(rule, keys)` says what is stale without
making anything. What the viewer is served is whatever the *refs* point at (`refs/<rule>.json`: key -> output hash):
a stale part keeps being served until it is made. A *variant* (`variant="before"`) keeps its own records and refs,
side by side with the default one, so two versions of a part stand in the store at once and switching is a change of
ref.

Everything is in one folder, data/store/<area> (store.py), outside interim/ and out/.
"""
from __future__ import annotations

import dis
import hashlib
import importlib.util
import inspect
import json
import os
import pickle
import sys
import time
from pathlib import Path

RULES: dict[str, "Rule"] = {}
SOURCES: dict[str, callable] = {}


def h(data: bytes) -> str:
    return hashlib.blake2b(data, digest_size=16).hexdigest()


def digest(v) -> str:
    """The digest of a value, as memo.Digest gives it (shapes, arrays, tables exact to the bit), or of bytes."""
    if isinstance(v, (bytes, bytearray)):
        return h(bytes(v))
    if hasattr(v, "cut_digest"):                         # a value read by its cut (rules.Read): the cut is what is recorded
        return v.cut_digest
    from .. import memo
    return memo.Digest()(v).hex(32)


class Store:
    def __init__(self, root: Path, create: bool = True):
        self.root = Path(root)
        for sub in ("objects", "records", "refs") if create else ():
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self._refs: dict[str, dict] = {}
        self.touched: dict[str, dict] = {}                # the refs set by this process (a worker hands them back)

    # --- objects: bytes under their hash
    def put(self, data: bytes) -> str:
        k = h(data)
        f = self.root / "objects" / k[:2] / k
        if not f.exists():
            f.parent.mkdir(exist_ok=True)
            tmp = f.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, f)
        return k

    def get(self, k: str) -> bytes:
        return (self.root / "objects" / k[:2] / k).read_bytes()

    def has(self, k: str) -> bool:
        return (self.root / "objects" / k[:2] / k).exists()

    # --- records: what each part was made from
    def _rec_file(self, rule: str, key, variant: str) -> Path:
        return self.root / "records" / rule / variant / f"{_kname(key)}.json"

    TRACES = 8                                            # the traces kept for each part, newest first

    def traces(self, rule: str, key, variant: str = "main") -> list[dict]:
        f = self._rec_file(rule, key, variant)
        return json.loads(f.read_text()) if f.exists() else []

    def record(self, rule: str, key, variant: str = "main") -> dict | None:
        t = self.traces(rule, key, variant)
        return t[0] if t else None

    def keep(self, rule: str, key, variant: str, rec: dict) -> None:
        f = self._rec_file(rule, key, variant)
        f.parent.mkdir(parents=True, exist_ok=True)
        old = [t for t in self.traces(rule, key, variant) if t != rec]
        _whole(f, json.dumps([rec] + old[: self.TRACES - 1], separators=(",", ":")))

    # --- refs: what is served
    def refs(self, rule: str, variant: str = "main") -> dict:
        n = f"{rule}.{variant}"
        if n not in self._refs:
            f = self.root / "refs" / f"{n}.json"
            self._refs[n] = json.loads(f.read_text()) if f.exists() else {}
        return self._refs[n]

    def set_ref(self, rule: str, key, out: str, variant: str = "main") -> None:
        self.refs(rule, variant)[_kname(key)] = out
        self.touched.setdefault(f"{rule}.{variant}", {})[_kname(key)] = out

    def take(self, touched: dict) -> None:
        """Refs set by another process (a worker of the pool): they become this store's."""
        for n, kv in touched.items():
            rule, variant = n.rsplit(".", 1)
            self.refs(rule, variant).update(kv)

    def flush(self) -> None:
        for n, r in self._refs.items():
            _whole(self.root / "refs" / f"{n}.json", json.dumps(r, indent=0, sort_keys=True))


def _whole(f: Path, text: str) -> None:
    """A record or a ref written beside itself and moved into place: a map (map.py) reads a part's store while that part
    may be building, and must find the old file or the new one, never half of one."""
    tmp = f.with_name(f".{f.name}.{os.getpid()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, f)


def _kname(key) -> str:
    if isinstance(key, (tuple, list)):
        return "_".join(str(v) for v in key)
    return str(key)


def _codes(f):
    import types
    out, todo = [], [f.__code__]
    while todo:
        c = todo.pop()
        out.append(c)
        todo += [k for k in c.co_consts if isinstance(k, types.CodeType)]
    return out


CONST = (int, float, str, bool, tuple, frozenset, type(None))
# module globals of plain type that the pipeline sets while it runs: their value says which step or process is running,
# not what a rule does, so they are left out of the fingerprint (issues.CURRENT is "export" under pipeline.run and ""
# under python -m pipeline.export: with it, every building's part was "its code changed" at each change of entry point)
VOLATILE = {"pipeline.issues.CURRENT", "pipeline.export.PARTS_TAIL", "pipeline.export.OLD",
            "pipeline.common._last_panoramax", "pipeline.common._consecutive_429"}


def reach(fn, through_caches: bool = False) -> str:
    """The fingerprint of the code a rule is made by (E4): its own source, that of every function and class of the
    pipeline it loads by name, as a global of its own module or as an attribute of a pipeline module it loads
    (`E.add_tree`), and those reach in turn, and the values of the plain constants loaded the same way (numbers,
    strings, tuples: not a dict or a list, which a module may fill as it runs). A class reached brings all its methods.
    A module or a function imported in the body (`from .. import grid`) is followed as a global is. Not seen: a function
    reached through a value (passed in, held in a dict, a method of an object of another class), and a module not yet
    imported when the fingerprint is taken. A comment outside a function changes nothing.

    `through_caches`: a function of the pipeline behind an lru_cache (`osm.bundle`) is followed too, and a module of the
    pipeline imported in a body is imported if it is not yet, so that the fingerprint does not depend on what the
    process happened to import before (the nodes of the preparation ask for it; the rules do not, so that their
    fingerprints stay what they were)."""
    import types
    seen: dict = {}
    consts: dict = {}
    todo = [fn]
    while todo:
        f = todo.pop()
        k = f"{f.__module__}.{f.__qualname__}"
        if k in seen:
            continue
        try:
            seen[k] = inspect.getsource(f)
        except (OSError, TypeError):
            seen[k] = "?"
            continue
        fns = [f] if isinstance(f, types.FunctionType) else [v for v in vars(f).values() if isinstance(v, types.FunctionType)]
        for fx in fns:
            g = fx.__globals__
            local: dict = {}                              # names bound by an import in the body: `from .. import grid`
            for code in _codes(fx):
                prev, consts_, imp, got = None, [None, None], None, None
                for ins in dis.get_instructions(code):
                    v, where = None, None
                    if ins.opname == "LOAD_CONST":
                        consts_ = [consts_[1], ins.argval]
                    elif ins.opname == "IMPORT_NAME":
                        try:
                            name = importlib.util.resolve_name("." * (consts_[0] or 0) + ins.argval, fx.__module__.rsplit(".", 1)[0]) if consts_[0] else ins.argval
                        except (ImportError, ValueError):
                            name = ins.argval
                        if through_caches and name not in sys.modules and (name == "pipeline" or name.startswith("pipeline.")):
                            try:                          # a node's key must not hang on what this process happened to import
                                importlib.import_module(name)
                            except Exception:
                                pass
                        imp = got = sys.modules.get(name)
                    elif ins.opname == "IMPORT_FROM" and imp is not None:
                        got = getattr(imp, ins.argval, None)
                        got = sys.modules.get(f"{imp.__name__}.{ins.argval}") if got is None else got
                    elif ins.opname in ("STORE_FAST", "STORE_DEREF") and got is not None:
                        local[ins.argval], got = got, None
                    if ins.opname in ("LOAD_GLOBAL", "LOAD_NAME") and isinstance(ins.argval, str):
                        v, where = g.get(ins.argval), fx.__module__
                    elif ins.opname in ("LOAD_FAST", "LOAD_DEREF", "LOAD_FAST_CHECK") and ins.argval in local:
                        v, where = local[ins.argval], fx.__module__
                    elif ins.opname in ("LOAD_ATTR", "LOAD_METHOD") and prev is not None:
                        v, where = getattr(prev, ins.argval, None), prev.__name__
                    if ins.opname in ("IMPORT_FROM", "IMPORT_NAME") and isinstance(got, (types.FunctionType, type)):
                        v, where = got, fx.__module__
                    prev = v if isinstance(v, types.ModuleType) and v.__name__.startswith("pipeline") else None
                    while getattr(v, "_kept_tap", False) or getattr(v, "_node", False):   # a loader the runner watches (kept.tap)
                        v = v.__wrapped__                 # or takes from the store (prepare.ground_for_the_run): the loader itself
                    if isinstance(v, (types.FunctionType, type)) and getattr(v, "__module__", "").startswith("pipeline"):
                        todo.append(v)
                    elif (through_caches and hasattr(v, "cache_info") and isinstance(getattr(v, "__wrapped__", None), types.FunctionType)
                          and v.__wrapped__.__module__.startswith("pipeline")):
                        todo.append(v.__wrapped__)
                    elif v is not None and isinstance(v, CONST) and f"{where}.{ins.argval}" not in VOLATILE:
                        consts[f"{where}.{ins.argval}"] = repr(v)
    return h(json.dumps([sorted(seen.items()), sorted(consts.items())]).encode())


class Rule:
    def __init__(self, name: str, fn, version: int | str, raw: bool):
        self.name, self.fn, self.version, self.raw = name, fn, str(version), raw
        self._code = None

    @property
    def code(self) -> str:
        """What the rule is made by (reach): computed once, when first asked (after every module is imported)."""
        if self._code is None:
            self._code = reach(self.fn)
        return self._code


def rule(name: str, version: int | str = 1, raw: bool = False):
    """Declare a rule. `raw`: it returns bytes, kept as they are (else its value is pickled)."""
    def wrap(fn):
        RULES[name] = Rule(name, fn, version, raw)
        return fn
    return wrap


def source(name: str):
    def wrap(fn):
        SOURCES[name] = fn
        return fn
    return wrap


class Ctx:
    """The handle a rule reads through. Every read is recorded with the digest of what it gave."""

    def __init__(self, build: "Build", rule: str, key):
        self.b, self.rule, self.key, self.reads = build, rule, key, []

    def read(self, src: str, *args):
        v = SOURCES[src](*args)
        self.reads.append([src, _jsonable(args), digest(v)])
        return v

    def need(self, rule: str, key, variant: str | None = None):
        out = self.b.make(rule, key, variant or self.b.variant)
        self.reads.append(["@" + rule, _jsonable([key, variant or self.b.variant]), out])
        return self.b.value(rule, out)


def _jsonable(v):
    return json.loads(json.dumps(v, default=lambda x: x.item() if hasattr(x, "item") else str(x)))


class Build:
    """One build: what was checked, made and kept, and why. `variant` names the side of the store it works on."""

    def __init__(self, store: Store, variant: str = "main", log: bool = False, force: bool = False):
        self.store, self.variant, self.log, self.force = store, variant, log, force   # force: no trace holds (every part made)
        self.made, self.fresh, self.same, self.back = [], [], [], []
        self._done: dict = {}
        self.seconds: dict[str, float] = {}

    def value(self, rule: str, out: str):
        data = self.store.get(out)
        return data if RULES[rule].raw else pickle.loads(data)

    def _match(self, rec: dict, variant: str) -> tuple[bool, str]:
        """Whether every read of one trace, made again (on this variant), gives what it gave then."""
        for src, args, d in rec["reads"]:
            if src.startswith("@"):
                now = self.make(src[1:], tuple(args[0]) if isinstance(args[0], list) else args[0], variant)
            else:
                try:
                    now = digest(SOURCES[src](*args))
                except Exception as e:                    # a read that cannot be made again: not this trace
                    return False, f"{src}{tuple(args)}: {type(e).__name__}"
            if now != d:
                return False, f"read {src}{tuple(args)[:2]} changed"
        return True, ""

    def check(self, rule: str, key, variant: str) -> tuple[dict | None, str]:
        """(the trace that still holds, or None; why none does). The newest trace is tried first, then the older ones
        kept beside it: going back to an earlier state finds its output in the store and makes nothing."""
        r, recs = RULES[rule], self.store.traces(rule, key, variant)
        if self.force:
            return None, "asked for (--force, --cells, --at)"
        if not recs and variant != "main":               # a new variant starts from main's traces: what it shares is not made
            recs = self.store.traces(rule, key, "main")
        if not recs:
            return None, "never made"
        why = ""
        for rec in recs:
            if rec["version"] != r.version:
                why = why or f"version {rec['version']} -> {r.version}"
                continue
            if not self.store.has(rec["out"]):
                why = why or "output not in the store"
                continue
            if rec.get("code") != r.code:                 # the code it is made by changed (reach): not this trace
                why = why or "its code changed"
                continue
            ok, w = self._match(rec, variant)
            if ok:
                return rec, ""
            why = why or w
        return None, why

    def make(self, rule: str, key, variant: str | None = None) -> str:
        """The hash of the part's output, made if no trace of it holds."""
        variant = variant or self.variant
        k = (rule, _kname(key), variant)
        if k in self._done:
            return self._done[k]
        hit, why = self.check(rule, key, variant)
        last = (self.store.traces(rule, key, variant) or [None])[0]
        if hit is not None:
            out = hit["out"]
            (self.fresh if hit == last else self.back).append((rule, _kname(key)))
            if hit != last:                               # the trace that holds becomes the newest
                self.store.keep(rule, key, variant, hit)
        else:
            t = time.time()
            ctx = Ctx(self, rule, key)
            val = RULES[rule].fn(ctx, key)
            data = val if RULES[rule].raw else pickle.dumps(val, protocol=pickle.HIGHEST_PROTOCOL)
            out = self.store.put(data)
            self.seconds[rule] = self.seconds.get(rule, 0.0) + time.time() - t
            (self.same if last and last["out"] == out else self.made).append((rule, _kname(key), why))
            self.store.keep(rule, key, variant, {"version": RULES[rule].version, "variant": variant, "reads": ctx.reads, "out": out,
                                                 "code": RULES[rule].code, "why": why, "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
            if self.log:
                print(f"  made {rule} {_kname(key)} ({why}){' : same output' if last and last['out'] == out else ''}", flush=True)
        self.store.set_ref(rule, key, out, variant)
        self._done[k] = out
        return out

    def build(self, rule: str, keys) -> dict:
        out = {_kname(k): self.make(rule, k) for k in keys}
        self.store.flush()
        return out

    def status(self, rule: str, keys) -> dict:
        """{key: why it is stale} without making anything: a part read through `need` that is stale counts as stale."""
        out = {}
        for k in keys:
            fresh, why = self._peek(rule, k, self.variant)
            if not fresh:
                out[_kname(k)] = why
        return out

    def _peek(self, rule, key, variant):
        r, recs = RULES[rule], self.store.traces(rule, key, variant)
        if not recs and variant != "main":               # a new variant starts from main's traces: what it shares is not made
            recs = self.store.traces(rule, key, "main")
        if not recs:
            return False, "never made"
        rec = recs[0]                                     # what is served is the newest trace
        if rec["version"] != r.version:
            return False, f"version {rec['version']} -> {r.version}"
        for src, args, d in rec["reads"]:
            if src.startswith("@"):
                key2 = tuple(args[0]) if isinstance(args[0], list) else args[0]
                f2, w2 = self._peek(src[1:], key2, args[1])
                if not f2:
                    return False, f"{src[1:]} {_kname(key2)} stale ({w2})"
                if self.store.traces(src[1:], key2, args[1])[0]["out"] != d:
                    return False, f"{src[1:]} {_kname(key2)} was made again"
            elif digest(SOURCES[src](*args)) != d:
                return False, f"read {src}{tuple(args)[:2]} changed"
        return True, ""

    def audit(self, rule: str, keys) -> list:
        """Make each part again whatever its record says, and list those whose output is not the one on record: a
        rule whose output moved without its version moving, or a part that is not made the same twice."""
        moved = []
        for k in keys:
            rec = self.store.record(rule, k, self.variant)
            ctx = Ctx(self, rule, k)
            val = RULES[rule].fn(ctx, k)
            data = val if RULES[rule].raw else pickle.dumps(val, protocol=pickle.HIGHEST_PROTOCOL)
            if rec is None or h(data) != rec["out"]:
                moved.append(_kname(k))
        return moved
