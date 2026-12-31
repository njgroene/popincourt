"""Where graffiti is reported: the City of Paris's "Dans Ma Rue" reports of graffiti, tags and stickers, as a
density for the drawing of graffiti (the export draws; this step only counts).

Where from
  "Dans Ma Rue - Anomalies signalées" (dataset `dans-ma-rue` on opendata.paris.fr, ODbL, updated daily, holding
  the previous year and the current one): every anomaly a Parisian or a City agent has reported, with its type,
  its sub-type, its address and a point. No photograph and no free text are published. This step asks for the
  reports of one type, "Graffitis, tags, affiches et autocollants", one export request per arrondissement the area
  names, four columns only (sub-type, address, date, point), as CSV; each answer is kept under the area's raw
  `graffiti/` folder and never asked for again while it is on disk (another area's answer to the same question is
  copied, not fetched). The reports are then cut to the area's build area (its outline and the 100 m round it): a
  report across the border of an arrondissement the area does not name is not asked for, and the map takes each
  cell from the arrondissement that owns it.

What is kept
  Each report is sorted by its sub-type into the support it was found on:
    wall       "Graffitis et autocollants sur mur, façade sur rue, pont et descente d'eau pluviale"
    shutter    "Graffitis sur rideau métallique" (a shop's metal shutter)
    furniture  "Affiches, autocollants ou graffitis sur mobilier ..." and the named pieces of street furniture
               (letter boxes, public toilets, bus shelters, Morris columns, Vélib' stations, ...)
  and left out, counted by sub-type: posters only ("Affiches sur mur ...", the agents' reserved poster sub-types),
  paint on the pavement or the carriageway, hateful inscriptions, works of art and statues, anything else.

  The City geocodes a report to its address, so many share a point: reports within MERGE m of each other are one
  place, whose counts by support are added up. A place stands where its first report of the most frequent point does.

  These are reports of graffiti that was then cleaned off: they say where it comes back, not what stands on the
  walls today.

Output, written only when its content changed (the export runs again when a file in interim/ is newer than its
cells), and only when the area asks for it (`graffiti: true` in its config; an area that does not runs as before,
writes nothing and notes nothing):

  <interim>/graffiti.json      {"years": [2025, 2026], "points": [{"at_m": [x, y], "wall": n, "shutter": n,
                               "furniture": n}, ...]}   one entry per place, in the viewer's metres. A contract
                               with the export's drawing: do not change it.
  <out>/graffiti_stats.json    the counts the table and the report give (beside the result: a file under interim/
                               would count as something the export is made from)

    AREA=paris11 uv run python -m pipeline.graffiti                          the table, from the answers on disk
                                                                             (fetched first when the plan allows)
    AREA=paris11 uv run python -m pipeline.graffiti --answer FILE [--to F]   the table from another answer in the
                                                                             same CSV format, whatever the config
                                                                             says; writes the result to F only
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import area
from .common import INTERIM, OUT, RAW, RAW_AREA

TAG = "paris-dansmarue-graffiti"     # a source of its own in the plan: an agreement to the other registers does not cover it
DATASET = "dans-ma-rue"
EXPORT = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{}/exports/csv"
TYPE = "Graffitis, tags, affiches et autocollants"
SELECT = "soustype,adresse,datedecl,geo_point_2d"
DIR = RAW_AREA / "graffiti"
RESULT = INTERIM / "graffiti.json"
STATS = OUT / "graffiti_stats.json"
MERGE = 2.0                          # m: reports closer than this are one place

# The plan's estimate. Rows of the type by arrondissement, counted through the API on 2026-12-31 (2025 and 2026);
# an arrondissement not counted takes the city's mean (415,266 / 20). A row of the CSV asked for: 127 bytes on average
# in rows written in that format with the real sub-types in their proportions, addresses of the 11th and points to
# 7 decimals (the sub-type 31 to 90 bytes, the address about 32, the date 10, the point 24, separators and the end of
# line); taken as 150, for points written to more decimals. The address is a quarter of it: it names the densest places.
ROWS = {3: 32_377, 4: 21_717, 10: 45_594, 11: 48_827}
ROWS_MEAN = 415_266 // 20
ROW_BYTES = 150

WALL = "graffitis et autocollants sur mur, façade sur rue, pont et descente d'eau pluviale"
FURNITURE_WORDS = ("mobilier", "boîte aux lettres", "boite aux lettres", "sanisette", "abribus", "colonne morris", "vélib", "velib",
                   "kiosque", "horodateur", "corbeille", "panneau", "potelet", "armoire", "banc", "poteau", "borne", "jardinière",
                   "candélabre", "candelabre", "feu", "signalisation", "barrière", "grille", "conteneur", "colonne", "fontaine",
                   "cabine", "mât", "mat ")


def wanted() -> bool:
    """Whether the area asks for the reports: `graffiti: true` in its config (off by default; never for a map of parts)."""
    return area.get("graffiti", False) is True and not area.PARTS


def _where(n: int) -> str:
    return f'type = "{TYPE}" and arrondissement = {int(n)}'


def _params(n: int) -> dict:
    return {"select": SELECT, "where": _where(n), "delimiter": ";"}


def _file(n: int) -> Path:
    """The answer for one arrondissement. Its name carries a fingerprint of the question: another question is another file."""
    key = hashlib.sha1(json.dumps(_params(n), sort_keys=True).encode()).hexdigest()[:8]
    return DIR / f"dansmarue_graffiti_{int(n):02d}_{key}.csv"


def _held(n: int) -> Path | None:
    """Another area's answer to the same question, if one is on disk."""
    name = _file(n).name
    for f in sorted((RAW / "areas").glob(f"*/graffiti/{name}")):
        if f != _file(n) and f.stat().st_size > 0:
            return f
    return None


def estimate() -> tuple[int, float, int]:
    """(requests, bytes still to fetch, bytes on disk) for the plan."""
    n, size, have = 0, 0.0, 0
    for a in area.ARRONDISSEMENTS:
        f = _file(a) if _file(a).exists() else _held(a)
        if f is not None and f.exists():
            have += f.stat().st_size
        else:
            n += 1
            size += ROWS.get(a, ROWS_MEAN) * ROW_BYTES
    return n, size, have


def fetch() -> list[Path]:
    """The answer for each arrondissement of the area: on disk, copied from another area, or fetched once."""
    from .common import download
    out = []
    for a in area.ARRONDISSEMENTS:
        f = _file(a)
        if not f.exists() and (h := _held(a)) is not None:
            f.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(h, f)
        out.append(download(EXPORT.format(DATASET), f, tag=TAG, timeout=900, params=_params(a)))
    return out


# ---------------------------------------------------------------- reading the answer

def support(soustype: str) -> tuple[str | None, str]:
    """(wall, shutter or furniture, or None when left out; the reason it is left out)."""
    s = " ".join(str(soustype or "").lower().replace("’", "'").split())
    if not s:
        return None, "no sub-type"
    if "haineuse" in s:
        return None, "hateful inscriptions"
    if "œuvre" in s or "oeuvre" in s or "statue" in s or "sculpture" in s or "monument" in s:
        return None, "works of art and statues"
    if "chaussée" in s or "chaussee" in s or "trottoir" in s or "au sol" in s or "sur le sol" in s:
        return None, "paint on the pavement or the carriageway"
    if s.startswith("affiche") and "graffiti" not in s and "autocollant" not in s and "tag" not in s:
        return None, "posters only"
    if s.startswith("[réservé") or s.startswith("[reserve"):
        if "affiche" in s and "graffiti" not in s:
            return None, "posters only"
    if s == WALL or s.startswith("graffitis et autocollants sur mur"):
        return "wall", ""
    if "rideau" in s:
        return "shutter", ""
    if s.startswith("affiches, autocollants ou graffitis sur mobilier") or any(w in s for w in FURNITURE_WORDS):
        return "furniture", ""
    return None, "other"


def _point(v) -> tuple[float, float] | None:
    """(lon, lat) from the CSV's geo_point_2d: "lat, lon" as the City's exports write it (a JSON object is read too)."""
    s = str(v or "").strip()
    if not s:
        return None
    if s.startswith("{"):
        try:
            d = json.loads(s)
            return float(d["lon"]), float(d["lat"])
        except (ValueError, KeyError, TypeError):
            return None
    try:
        a, b = (float(t) for t in s.split(",")[:2])
    except ValueError:
        return None
    return (b, a) if abs(a) > abs(b) else (a, b)      # Paris: the latitude (48.8) is the larger


def read(text: str) -> list[dict]:
    """The rows of one CSV answer."""
    text = text.lstrip("\ufeff")
    if not text.strip():
        return []
    head = text.split("\n", 1)[0]
    sep = ";" if head.count(";") >= head.count(",") else ","
    return list(csv.DictReader(io.StringIO(text), delimiter=sep))


def build(rows: list[dict]) -> tuple[dict, dict]:
    """(the result, its stats) from the rows of the answers."""
    from shapely.geometry import Point
    from shapely.prepared import prep
    from . import grid
    from .common import TO_L93, load_origin
    ox, oy = load_origin()
    zone = grid.build_area()
    prepared = prep(zone)
    kept_by, left_by, left_sub = Counter(), Counter(), Counter()
    no_point, beyond = 0, 0
    years = set()
    spots = defaultdict(lambda: {"wall": 0, "shutter": 0, "furniture": 0, "addresses": Counter(), "x": 0.0, "y": 0.0})
    for r in rows:
        kind, why = support(r.get("soustype"))
        p = _point(r.get("geo_point_2d"))
        if p is None:
            no_point += 1
            continue
        x, y = TO_L93.transform(*p)
        if not prepared.contains(Point(x, y)):
            beyond += 1
            continue
        if kind is None:
            left_by[why] += 1
            left_sub[str(r.get("soustype") or "(none)").strip()] += 1
            continue
        kept_by[kind] += 1
        d = str(r.get("datedecl") or "")[:4]
        if d.isdigit():
            years.add(int(d))
        key = (round(x, 1), round(y, 1))
        s = spots[key]
        s[kind] += 1
        s["x"], s["y"] = key
        a = " ".join(str(r.get("adresse") or "").split())
        if a:
            s["addresses"][a] += 1
    places = _merge(list(spots.values()))
    points = sorted(({"at_m": [round(p["x"] - ox, 1), round(p["y"] - oy, 1)], "wall": p["wall"], "shutter": p["shutter"],
                      "furniture": p["furniture"]} for p in places), key=lambda q: (q["at_m"][0], q["at_m"][1]))
    result = {"years": sorted(years), "points": points}
    total = lambda p: p["wall"] + p["shutter"] + p["furniture"]
    densest = sorted(places, key=lambda p: (-total(p), p["x"], p["y"]))[:10]
    stats = {"asked": True, "arrondissements": area.ARRONDISSEMENTS, "read": len(rows), "no_point": no_point, "beyond": beyond,
             "kept": sum(kept_by.values()), "by_support": {k: kept_by.get(k, 0) for k in ("wall", "shutter", "furniture")},
             "left_out": sum(left_by.values()), "left_by_reason": dict(left_by.most_common()), "left_by_subtype": dict(left_sub.most_common()),
             "places": len(points), "years": sorted(years), "merge_m": MERGE,
             "densest": [{"at_m": [round(p["x"] - ox, 1), round(p["y"] - oy, 1)], "reports": total(p), "wall": p["wall"], "shutter": p["shutter"],
                          "furniture": p["furniture"], "address": p["addresses"].most_common(1)[0][0] if p["addresses"] else ""} for p in densest],
             "by_quarter": _quarters(places)}
    return result, stats


def _merge(spots: list[dict]) -> list[dict]:
    """Points within MERGE m of each other are one place: the busiest point first takes in those near it."""
    order = sorted(spots, key=lambda s: (-(s["wall"] + s["shutter"] + s["furniture"]), s["x"], s["y"]))
    cells: dict[tuple[int, int], list[dict]] = defaultdict(list)
    places = []
    for s in order:
        cx, cy = int(math.floor(s["x"] / MERGE)), int(math.floor(s["y"] / MERGE))
        home = None
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for p in cells.get((cx + i, cy + j), ()):
                    if math.hypot(p["x"] - s["x"], p["y"] - s["y"]) <= MERGE and (home is None or
                            math.hypot(p["x"] - s["x"], p["y"] - s["y"]) < math.hypot(home["x"] - s["x"], home["y"] - s["y"])):
                        home = p
        if home is None:
            p = {"x": s["x"], "y": s["y"], "wall": s["wall"], "shutter": s["shutter"], "furniture": s["furniture"], "addresses": Counter(s["addresses"])}
            cells[(cx, cy)].append(p)
            places.append(p)
        else:
            for k in ("wall", "shutter", "furniture"):
                home[k] += s[k]
            home["addresses"].update(s["addresses"])
    return places


def _quarters(places: list[dict]) -> dict:
    """Reports kept in each of the City's quarters, when the area has their outlines on disk (the quarters step's file:
    nothing is asked for here)."""
    f = RAW_AREA / "paris" / "quartiers.geojson"
    if not f.exists() or not places:
        return {}
    import geopandas as gpd
    from shapely.geometry import Point
    q = gpd.read_file(f).to_crs(2154)
    out = Counter()
    for p in places:
        pt = Point(p["x"], p["y"])
        hit = q[q.contains(pt)]
        out[str(hit.l_qu.iloc[0]) if len(hit) else "(in no quarter)"] += p["wall"] + p["shutter"] + p["furniture"]
    return dict(out.most_common())


def _write(f: Path, text: str) -> None:
    if not f.exists() or f.read_text() != text:          # the export runs again when a file in interim/ is newer than its cells
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)


def run(answer: Path | None = None, to: Path | None = None) -> dict | None:
    from . import issues
    if answer is None and not wanted():
        print("graffiti: the area does not ask for the reports (`graffiti: true` in its config); nothing done", flush=True)
        return None
    if answer is not None:
        rows = read(answer.read_text(encoding="utf-8-sig"))
    else:
        rows = [r for f in fetch() for r in read(f.read_text(encoding="utf-8-sig"))]
    result, stats = build(rows)
    if answer is not None:
        stats["answer"] = str(answer)
        if to is not None:
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_text(json.dumps(result, separators=(",", ":")))
        return {"result": result, "stats": stats}
    _write(RESULT, json.dumps(result, separators=(",", ":")))
    _write(STATS, json.dumps(stats, indent=1, ensure_ascii=False))
    issues.clear("graffiti")
    if stats["no_point"]:
        issues.found("graffiti_no_point", f"{stats['no_point']} report(s) with no point in the answer", step="graffiti", n=stats["no_point"])
    for why, n in stats["left_by_reason"].items():
        issues.found("graffiti_left_out", f"{n} report(s) left out: {why}", step="graffiti", n=n)
    if not stats["kept"]:
        issues.found("graffiti_none", "no report of graffiti on a wall, a shutter or street furniture lies in the area", step="graffiti")
    print(f"graffiti: {stats['kept']} report(s) kept of {stats['read']} read, at {stats['places']} place(s)", flush=True)
    return {"result": result, "stats": stats}


def show(out: dict | None) -> None:
    if out is None:
        print(f"{area.NAME}: no reports asked for (add `graffiti: true` to {area.FILE.name} and plan)")
        return
    s = out["stats"]
    print(f"\nDans Ma Rue, graffiti reports: {area.NAME}, arrondissement(s) {s['arrondissements']}, years {s['years'] or '-'}"
          + (f"  (read from {s['answer']})" if s.get("answer") else ""))
    print(f"{'reports read':44s} {s['read']:>8,d}")
    print(f"{'  with no point':44s} {s['no_point']:>8,d}")
    print(f"{'  beyond the build area':44s} {s['beyond']:>8,d}")
    print(f"{'kept':44s} {s['kept']:>8,d}")
    for k, n in s["by_support"].items():
        print(f"{'  ' + k:44s} {n:>8,d}")
    print(f"{'left out':44s} {s['left_out']:>8,d}")
    for why, n in s["left_by_reason"].items():
        print(f"{'  ' + why:44s} {n:>8,d}")
    if s["left_by_subtype"]:
        print("left out, by sub-type:")
        for sub, n in s["left_by_subtype"].items():
            print(f"    {n:>7,d}  {sub}")
    print(f"{'places (reports within ' + format(s['merge_m'], 'g') + ' m merged)':44s} {s['places']:>8,d}")
    if s["densest"]:
        print(f"\nthe {len(s['densest'])} densest places\n{'reports':>8s} {'wall':>6s} {'shutter':>8s} {'furniture':>10s} {'x':>8s} {'y':>8s}  address")
        for d in s["densest"]:
            print(f"{d['reports']:>8d} {d['wall']:>6d} {d['shutter']:>8d} {d['furniture']:>10d} {d['at_m'][0]:>8.1f} {d['at_m'][1]:>8.1f}  {d['address'] or '-'}")
    if s["by_quarter"]:
        print("\nreports kept by quarter")
        for q, n in s["by_quarter"].items():
            print(f"    {n:>7,d}  {q}")
    print("\nThese are reports of graffiti that was then cleaned off: they say where it comes back, not what stands on the walls today.")


if __name__ == "__main__":
    args = sys.argv[1:]
    given = Path(args[args.index("--answer") + 1]) if "--answer" in args else None
    to = Path(args[args.index("--to") + 1]) if "--to" in args else None
    if given is None:
        show(run())
    else:
        show(run(given, to))
        print(f"(read from {given}; " + (f"the result written to {to})" if to else "nothing written)"))
