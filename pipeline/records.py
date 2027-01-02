"""The records of the model's elements (pipeline/make/records.py makes them), found and printed.

    AREA=<area> uv run python -m pipeline.records <id> [<id> ...]        the record of an element
    AREA=<area> uv run python -m pipeline.records --at X,Y [--n 6] [--kind shop]
                                                                         the element at a point of the viewer (its metres, as
                                                                         ?x=..&y=..), and the nearest ones with their distances
    AREA=<area> uv run python -m pipeline.records <id> --near X,Y [--rnb <id>]   what else is known of an id that may be gone
    AREA=<area> uv run python -m pipeline.records --count                how many of each kind, and their size

An id is found by itself, then by the element's other names (an OpenStreetMap `node/123`, a bridge's or a stairway's bare
way number, a landmark's footprint, the IGN building a landmark replaces, an RNB id, the survey's key of a shop, a hand
entry's own id). A building whose IGN id is gone is looked for by what was on record when it was last built: its RNB
id first, then its position; the answer says how it was found. `retired.json` beside the area's out/ keeps that for
each building id that left the records (RNB ids, place, the day), and drops it if the id comes back; an id that was
never built here can be looked for with --near and --rnb. An id that names a place (`@x,y`) whose element moved is
looked for round that place, among those of its kind.

`--json` prints the records as they are kept; without it each origin is written out, with its licence and, for a hand
file, the line of the entry. Exit code 1: nothing found.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .gather import whole

WALLS = ".walls.json"
MOVED = 3.0          # m: an element named by its place is looked for this far round it
ROUND = 6.0          # m: and a building whose id is gone, this far from where it stood, if no footprint holds the point


# ---------------------------------------------------------------- an element's name, a cell's file

def place_key(x, y, *more) -> str:
    return "@" + ",".join(f"{float(v):.2f}" for v in (x, y, *more))


def shape_key(g) -> str:
    """A thing with an outline or a line: its place and a print of its shape, to the cm. Its place alone will not do: a
    planter in a planter, two hoops round one middle."""
    import hashlib

    import numpy as np
    import shapely
    q = g.representative_point()
    return place_key(q.x, q.y) + "." + hashlib.blake2b(np.round(shapely.get_coordinates(shapely.normalize(g)) * 100).astype("<i8").tobytes(), digest_size=3).hexdigest()


def number(recs: list[dict]) -> tuple[list[dict], list[str], int]:
    """(the records with no id twice, the ids two different elements came with, how many were listed twice alike)."""
    by: dict = {}
    for r in recs:
        by.setdefault(r["id"], []).append(r)
    clash, twins = [], 0
    for i, rs in by.items():
        if len(rs) < 2:
            continue
        rs.sort(key=lambda r: json.dumps(r, sort_keys=True))             # not their order in the list
        if all({**r, "cell": 0} == {**rs[0], "cell": 0} for r in rs):
            twins += len(rs) - 1
        else:
            clash.append(i)
        for k, r in enumerate(rs[1:], 2):
            r["id"] = f"{i}~{k}"
    return recs, clash, twins


def file_of(cell, rows) -> bytes:
    """A cell's file: a record a line, so that a change of one is a change of one line."""
    line = lambda r: json.dumps(r, ensure_ascii=False, separators=(",", ":"), default=lambda v: v.item())
    return (f'{{"cell":[{int(cell[0])},{int(cell[1])}],"records":[\n' + ",\n".join(line(r) for r in rows) + "\n]}\n").encode()


# ---------------------------------------------------------------- written by the build

def ids(data: bytes) -> list[str]:
    return [json.loads(b'"' + i + b'"') for i in re.findall(rb'^\{"id":"((?:[^"\\]|\\.)*)"', data, re.M)]


def _buildings(data: bytes) -> dict:
    return {r["id"]: r for r in json.loads(data)["records"] if r["kind"] == "building"}


def _put(f: Path, data: bytes) -> bool:
    if f.exists() and f.read_bytes() == data:
        return False
    whole(f, data)
    return True


def publish(out: Path, files: dict, cells: list[str], about: dict | None = None) -> dict:
    """The cells' records into out/records, a file only when its bytes changed; files of cells the area no longer has go
    (the walls' records are their own step's). The building ids that left are kept in retired.json."""
    d = out / "records"
    d.mkdir(parents=True, exist_ok=True)
    was, now, wrote = {}, {}, []
    for name, data in files.items():
        f = d / f"{name}.json"
        old = f.read_bytes() if f.exists() else b""
        if old == data:
            continue
        if old:
            was.update(_buildings(old))
        now.update(_buildings(data))
        whole(f, data)
        wrote.append(f.name)
    for f in d.glob("cell_*.json"):
        if not f.name.endswith(WALLS) and f.stem not in cells:
            f.unlink()
    if about is not None:
        _put(d / "about.json", json.dumps(about, indent=1, ensure_ascii=False).encode())
    _retire(out.parent / "retired.json", {k: v for k, v in was.items() if k not in now}, now)
    return {"written": wrote}


def _retire(f: Path, gone: dict, back: dict) -> None:
    old = json.loads(f.read_text()) if f.exists() else {}
    new = {k: v for k, v in old.items() if k not in back}
    new.update({k: {"rnb": v.get("alt", {}).get("rnb", []), "at": v["at"], "gone": time.strftime("%Y-%m-%d")} for k, v in gone.items()})
    if new != old:
        whole(f, json.dumps(new, indent=0, sort_keys=True))


def publish_walls(out: Path, cells: dict) -> int:
    """The records of what is painted on the walls: {cell name: bytes}, every cell that has any. Returns how many files changed."""
    d = out / "records"
    d.mkdir(parents=True, exist_ok=True)
    n = sum(_put(d / f"{name}{WALLS}", data) for name, data in cells.items())
    for f in d.glob(f"*{WALLS}"):
        if f.name[: -len(WALLS)] not in cells:
            f.unlink()
            n += 1
    return n


def publish_map(out: Path, taken: dict) -> dict:
    """A map's records: each cell's from the part that owns it ({cell name: that part's out/}), linked as its mesh is. An
    element stands in one cell, and a cell has one owner, so each comes once; an id found twice all the same is said."""
    from .compose import _link
    d = out / "records"
    d.mkdir(parents=True, exist_ok=True)
    keep, new, seen, twice, size = {"about.json"}, 0, set(), [], 0
    for name, src in taken.items():
        for f in (src / "records" / f"{name}.json", src / "records" / f"{name}{WALLS}"):
            if f.exists():
                new += _link(f, d / f.name)
                keep.add(f.name)
                data = f.read_bytes()
                size += len(data)
                for i in ids(data):
                    twice.append(i) if i in seen else seen.add(i)
    for src in list(dict.fromkeys(taken.values()))[:1]:
        new += _link(src / "records" / "about.json", d / "about.json")
    for f in d.iterdir():
        if f.name not in keep:
            f.unlink()
    return {"records": len(seen), "bytes": size, "files_changed": new, "twice": sorted(twice)}


# ---------------------------------------------------------------- read

class Records:
    def __init__(self, out: Path, parts: list[Path] = ()):
        self.out, self.parts = out, [out, *parts]
        d = out / "records"
        if not (d / "about.json").exists():
            raise SystemExit(f"no records in {out}: run the area's export first")
        self.about = json.loads((d / "about.json").read_text())
        self.all: dict = {}
        for f in sorted(d.glob("cell_*.json")):
            j = json.loads(f.read_bytes())
            for r in j["records"]:
                r["cell"] = j["cell"]
                self.all.setdefault(r["id"], r)
        self._names = self._shapes = None

    def names(self) -> dict:
        """{another name: [(id, what the name is)]}"""
        if self._names is None:
            self._names = n = {}
            put = lambda k, i, how: n.setdefault(str(k), []).append((i, how)) if k and str(k) != i else None
            for i, r in self.all.items():
                a = r.get("alt", {})
                put(a.get("osm"), i, "its OpenStreetMap id")
                put(a.get("survey"), i, "its key in the survey of shops")
                for v in a.get("rnb", []):
                    put(v, i, "its RNB id")
                for v in a.get("pieces", []):
                    put(v, i, "one of its footprints")
                for v in a.get("ign", []):
                    put(v, i, "an IGN building this model replaces")
                if r["kind"] == "building":
                    put(i.rsplit("_", 1)[0], i, "its IGN id without the piece")
                elif r["kind"] not in ("furniture", "street life", "tree") and ":" in i:
                    put(i.split(":", 1)[1], i, "its own id, without the kind")
        return self._names

    def shapes(self):
        """(ids, shapes) of what has an outline or a line: the buildings' and the models' footprints from the walker's
        file (collision.json), the others' from their records."""
        if self._shapes is None:
            from shapely.geometry import LineString, Polygon
            whose = {p: i for i, r in self.all.items() for p in r.get("alt", {}).get("pieces", [])}
            rows = [(whose.get(b["id"], b["id"]), Polygon(b["rings"][0], b["rings"][1:])) for b in json.loads((self.out / "collision.json").read_text())["buildings"]]
            for i, r in self.all.items():
                if len(r.get("ring", [])) >= 3:
                    rows.append((i, Polygon(r["ring"])))
                elif len(r.get("line", [])) >= 2:
                    rows.append((i, LineString(r["line"])))
            self._shapes = [i for i, _ in rows if i in self.all], [g for i, g in rows if i in self.all]
        return self._shapes

    def at(self, x: float, y: float, n: int = 6, kind: str | None = None) -> list[tuple[float, dict]]:
        """The nearest elements of a point with their distances, those it lies in first, the smaller before the larger."""
        import numpy as np
        import shapely
        p, size = shapely.Point(x, y), {}
        rs = [r for r in self.all.values() if kind is None or r["kind"] == kind]
        d = {r["id"]: float(v) for r, v in zip(rs, np.hypot(*(np.array([r["at"] for r in rs]).reshape(-1, 2) - (x, y)).T))}
        ids_, gs = self.shapes()
        near: dict = {}
        for i, v, a in zip(ids_, shapely.distance(gs, p), shapely.area(gs)):
            if i in d:
                near[i], size[i] = min(near.get(i, 1e9), float(v)), size.get(i, 0.0) + float(a)
        d.update(near)
        best = sorted(d, key=lambda i: (round(d[i], 2), size.get(i, 0.0), i))[:n]
        return [(round(d[i], 2), self.all[i]) for i in best]

    def _stood(self, q: str) -> dict | None:
        for out in self.parts:
            f = out.parent / "retired.json"
            if f.exists() and q in (j := json.loads(f.read_text())):
                return j[q]
        return None

    def find(self, q: str, near=None, rnb: str | None = None) -> list[tuple[dict, str]]:
        """[(the record, how it was found)]: one, unless a name is shared (one RNB id over several footprints)."""
        q = q.strip()
        if q in self.all:
            return [(self.all[q], "by its id")]
        bare = q[4:] if q.lower().startswith("rnb:") else re.sub(r"^(way|node|relation|green) ", r"\1/", q)
        names = self.names()
        hit = names.get(bare) or (names.get(f"way/{bare}") if bare.isdigit() else None) or []
        if hit:
            return [(self.all[i], f"by {how}: {bare}") for i, how in dict(hit).items()]
        old = self._stood(q)
        where = near or (old or {}).get("at")
        for v in [rnb] if rnb else (old or {}).get("rnb", []):
            same = [self.all[i] for i, _ in names.get(v, []) if self.all[i]["kind"] in ("building", "landmark")]
            if same:
                far = lambda r: ((r["at"][0] - where[0]) ** 2 + (r["at"][1] - where[1]) ** 2) ** 0.5 if where else 0.0
                r = min(same, key=far)
                return [(r, f"{q} is not in the records now: found by its RNB id {v}" + (f", {far(r):.1f} m from where it stood" if where else "")
                         + (f" (the nearest of {len(same)} footprints with that RNB id)" if len(same) > 1 else ""))]
        if where:
            for kind in ("building", "landmark"):
                for d, r in self.at(*where, n=1, kind=kind):
                    if d <= (0.0 if kind == "building" and self.at(*where, n=1, kind="landmark")[:1] and self.at(*where, n=1, kind="landmark")[0][0] == 0.0 else ROUND):
                        return [(r, f"{q} is not in the records now: found by its position, " + ("inside this footprint" if d == 0 else f"{d:.1f} m from this footprint")
                                 + (" (no RNB id led to it)" if (old or {}).get("rnb") or rnb else " (it had no RNB id)" if old else ""))]
        m = re.match(r"^(.*?)@(-?[\d.]+),(-?[\d.]+)", q)
        if m:                                             # an element named by its place: round that place, among its kind
            ox, oy = self.about["origin"]
            x, y = float(m[2]) - ox, float(m[3]) - oy
            best = min(((((r["at"][0] - x) ** 2 + (r["at"][1] - y) ** 2) ** 0.5, i) for i, r in self.all.items() if i.startswith(m[1] + "@")), default=(1e9, ""))
            if best[0] <= MOVED:
                return [(self.all[best[1]], f"{q} is not in the records now: found by its place, {best[0]:.2f} m away")]
        return []


def line_of(root: Path, file: str, key: str) -> int | None:
    """The line of an entry in a hand file: a key at the head of a line, or an `id:`; `<entry>/<piece>` in two steps."""
    f = root / file
    if not f.exists():
        return None
    lines, at = f.read_text().splitlines(), 0
    steps = key.split("/", 1) if file.endswith("quays.yaml") else [key]
    for s in steps:
        k = re.escape(s)
        rx = re.compile(rf"""^\s*(?:-\s+)?(?:id:\s*["']?{k}["']?\s*(?:#.*)?$|["']?{k}["']?\s*:)""")
        at = next((n for n in range(at, len(lines)) if rx.match(lines[n])), None)
        if at is None:
            return None
    return at + 1


def full(r: dict, about: dict, root: Path) -> dict:
    """A record with what it leaves to its kind written in: every origin in words, with its licence or its line."""
    kind = about["kinds"].get(r["kind"], {})
    fr = {}
    for feature, o in {**kind.get("from", {}), **r.get("from", {})}.items():
        what, v = o.split(":", 1)
        if what == "source":
            s = about["sources"].get(v, {"name": v, "licence": "not known"})
            fr[feature] = {"source": s["name"], "licence": s["licence"]}
        elif what == "hand":
            file, _, key = v.partition("#")
            fr[feature] = {"hand file": file, **({"entry": key, "line": line_of(root, file, key)} if key else {})}
        else:
            fr[feature] = {"rule": v}
    skip = ("from",)
    return {**{k: v for k, v in r.items() if k not in skip}, "from": fr, "edit": kind.get("edit", {}), "view": f"?x={r['at'][0]}&y={r['at'][1]}"}


def of_area() -> Records:
    from . import area
    return Records(area.OUT, [area.OUT.parents[1] / n / "out" for n in area.PARTS])


def main(argv: list[str]) -> int:
    from . import area
    opt = lambda k: argv[argv.index(k) + 1] if k in argv else None
    xy = lambda v: tuple(float(c) for c in v.split(",")) if v else None
    taken = {argv.index(k) + 1 for k in ("--at", "--n", "--kind", "--near", "--rnb") if k in argv}
    want = [a for i, a in enumerate(argv) if i not in taken and not a.startswith("--")]
    if not argv or "--help" in argv:
        print(__doc__)
        return 2
    rec = of_area()
    show = lambda r: print(json.dumps(r if "--json" in argv else full(r, rec.about, area.ROOT), ensure_ascii=False, indent=1))
    if "--count" in argv:
        from collections import Counter
        c = Counter(r["kind"] for r in rec.all.values())
        for k, n in c.most_common():
            print(f"{n:8d}  {k}")
        size = sum(f.stat().st_size for f in (rec.out / "records").iterdir())
        print(f"{len(rec.all):8d}  records in {len(list((rec.out / 'records').glob('cell_*.json')))} files, {size / 1e6:.1f} MB")
        return 0
    if "--at" in argv:
        got = rec.at(*xy(opt("--at")), n=int(opt("--n") or 6), kind=opt("--kind"))
        for k, (d, r) in enumerate(got):
            print(f"{d:8.2f} m  {r['kind']}  {r['id']}" + (f"  {r['name']}" if r.get("name") else "") + ("  (the point lies in it)" if d == 0 else ""))
        if got:
            print(f"\nthe {'element there' if got[0][0] == 0 else 'nearest, ' + str(got[0][0]) + ' m away'}:")
            show(got[0][1])
        return 0 if got else 1
    missing = 0
    for q in want:
        got = rec.find(q, xy(opt("--near")), opt("--rnb"))
        if not got:
            print(f"{q}: no element of {area.NAME} has this id, nor did one have it")
            missing += 1
        for r, how in got:
            print(f"{q}: found {how}")
            show(r)
    return 1 if missing else 0


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
