"""The pilot's build core: rules with a version, reads recorded through a handle, outputs kept by their hash.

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
not is *not* made again: the record notes the drift (`status` says so), and `audit` makes it to see whether the output
moved (then the version should have been bumped).

Sources are named functions `source(name)(fn)`: `fn(*args)` gives a value (a slice of a layer, a file's bytes, a
config entry). The digest of that value is what is recorded, so a source that gives a cell's slice of a big table
records only that slice. A source must be cheap to call: it is called again for every read when a part is checked.

Scope: `build(rule, keys)` makes what is stale among `keys` only; `status(rule, keys)` says what is stale without
making anything. What the viewer is served is whatever the *refs* point at (`refs/<rule>.json`: key -> output hash):
a stale part keeps being served until it is made. A *variant* (`variant="before"`) keeps its own records and refs,
side by side with the default one, so two versions of a part stand in the store at once and switching is a change of
ref.

Everything is in one folder (`PILOT_STORE`, by default data/pilot/<area>), outside interim/ and out/.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import os
import pickle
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
    if hasattr(v, "pilot_digest"):                         # a value read by its cut (parts.Read): the cut is what is recorded
        return v.pilot_digest
    from .. import memo
    return memo.Digest()(v).hex(32)


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        (self.root / "objects").mkdir(parents=True, exist_ok=True)
        (self.root / "records").mkdir(parents=True, exist_ok=True)
        (self.root / "refs").mkdir(parents=True, exist_ok=True)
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
        f.write_text(json.dumps([rec] + old[: self.TRACES - 1], separators=(",", ":")))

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
            (self.root / "refs" / f"{n}.json").write_text(json.dumps(r, indent=0, sort_keys=True))


def _kname(key) -> str:
    if isinstance(key, (tuple, list)):
        return "_".join(str(v) for v in key)
    return str(key)


class Rule:
    def __init__(self, name: str, fn, version: int | str, raw: bool):
        self.name, self.fn, self.version, self.raw = name, fn, str(version), raw
        try:
            self.code = h(inspect.getsource(fn).encode())
        except OSError:
            self.code = "?"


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

    def __init__(self, store: Store, variant: str = "main", log: bool = False):
        self.store, self.variant, self.log = store, variant, log
        self.made, self.fresh, self.same, self.back, self.drift = [], [], [], [], []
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
            ok, w = self._match(rec, variant)
            if ok:
                if rec.get("code") != r.code:
                    self.drift.append((rule, _kname(key)))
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
