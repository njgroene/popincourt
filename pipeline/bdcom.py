"""Shops as the city's own survey counts them: APUR's BDCOM, the premises OpenStreetMap has not got.

The Atelier parisien d'urbanisme, with the City and the chamber of commerce, walks every street of Paris
every three years and writes down each ground-floor premises with a shop window: its house number and
street, what is sold there (233 coded trades), its sign, and whether it stands on the street, on a corner
or in a court. The 2023 survey is published under the ODbL as a layer of APUR's map server, 60,845 points
for the whole city, each at its address.

OpenStreetMap stays the first source: it is newer, its places stand at their door, and it has the opening
hours. The survey fills what it lacks. A premises of the survey is the same place as one of OpenStreetMap
when they are near each other and share a word of their names, or stand at the same door with the same kind
of trade; what is left over at an address is added only as far as the survey counts more premises there
than OpenStreetMap has places (ADD), so that a shop that changed hands since 2023 is not drawn twice.
Each added place keeps its house number and street, which is how a front finds its arch under an arcade.

Asked once per area with the build area's bounding box, 1,000 premises a page, and kept for good under
data/raw/areas/<name>/bdcom. An area can leave it out with `bdcom: false` in its config; nothing is asked then.
"""
from __future__ import annotations

import hashlib
import json
import math
import re

import geopandas as gpd
import numpy as np
import shapely.prepared
from shapely.geometry import Point

from . import area, grid, trades
from .common import RAW_AREA, http_get

LAYER = "https://carto2.apur.org/apur/rest/services/BDCOM/bdcom2023/MapServer/0/query"
TAG = "apur-bdcom"             # a source of its own in the plan
PROBE = "apur-probe"           # how many premises the box holds: one answer of a few bytes, so that the plan is exact
DIR = RAW_AREA / "bdcom"
COUNT = DIR / "count.json"
FIELDS = ["OBJECTID", "num", "let", "typ_voie", "lib_voie", "sit", "type", "codact", "ens", "surf"]
PAGE = 1000
PER_PREMISES = 225             # bytes of one premises in an answer with these fields (measured: the 5,232 of the 4th's box)

NEAR, DOOR = 30.0, 9.0         # a shared word of the name within NEAR m, or the same kind of trade within DOOR m, is the same place
ADDRESS = 14.0                 # an OpenStreetMap place this near an address of the survey is counted at that address
UNNAMED = "NON RENSEIGNE"
JAPANESE = re.compile(r"\b(SUSHI|RAMEN|UDON|SOBA|IZAKAYA|YAKITORI|BENTO|TEMPURA|GYOZA|JAPONAIS)")
WORDS = {"LE", "LA", "LES", "DE", "DU", "DES", "ET", "AU", "AUX", "EN", "THE", "PARIS", "GALERIE", "GALLERY", "RESTAURANT", "CAFE", "BAR",
         "BRASSERIE", "BOULANGERIE", "PHARMACIE", "SALON", "MAISON", "ATELIER", "BOUTIQUE", "CHEZ", "SARL", "SAS", "STORE", "SHOP"}
# which kinds may be one place seen twice: the two sources do not sort a café that serves meals the same way
ALIKE = [{"restaurant", "japanese", "cafe", "bar", "fast_food"}, {"food_shop", "bakery"}, {"shop", "gallery", "vacant"},
         {"service", "shop", "vacant"}, {"pharmacy"}]


def wanted() -> bool:
    return area.get("bdcom", True) is not False and not area.PARTS


def _box() -> list[int]:
    x0, y0, x1, y1 = grid.build_area().buffer(20).bounds
    return [math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)]


def _ask(tag: str, **more) -> dict:
    r = http_get(LAYER, tag=tag, timeout=120, params={
        "where": "1=1", "geometry": ",".join(str(v) for v in _box()), "geometryType": "esriGeometryEnvelope", "inSR": 2154,
        "spatialRel": "esriSpatialRelIntersects", "f": "json", **more})
    r.raise_for_status()
    d = json.loads(r.content)
    if "error" in d:
        raise RuntimeError(f"APUR's map server refused the query: {d['error']}")
    return d


def count() -> int:
    """How many premises the survey has in the area's box: asked once, to draw up the plan."""
    if COUNT.exists():
        c = json.loads(COUNT.read_text())
        if c["box"] == _box():
            return c["count"]
    n = int(_ask(PROBE, returnCountOnly="true")["count"])
    DIR.mkdir(parents=True, exist_ok=True)
    COUNT.write_text(json.dumps({"box": _box(), "count": n, "layer": LAYER}))
    return n


def _pages() -> list:
    return sorted(DIR.glob("premises_*.json"))


def complete() -> bool:
    ps = _pages()
    return bool(ps) and len(json.loads(ps[-1].read_text())["features"]) < PAGE


def pending() -> tuple[int, int]:
    """(requests, bytes) still to ask for, for the plan."""
    if complete():
        return 0, 0
    n = count()
    left = max(n - PAGE * len(_pages()), 0)
    return left // PAGE + 1, left * PER_PREMISES + 2048


def raw() -> list[dict]:
    """Every premises of the box, as the server gives it: {attributes, geometry {x, y}} in Lambert-93."""
    DIR.mkdir(parents=True, exist_ok=True)
    feats, start = [], 0
    while True:
        page = DIR / f"premises_{start:06d}.json"
        if not page.exists():
            d = _ask(TAG, outFields=",".join(FIELDS), outSR=2154, orderByFields="OBJECTID", resultOffset=start, resultRecordCount=PAGE)
            page.write_text(json.dumps({"layer": LAYER, "box": _box(), "features": d["features"]}, ensure_ascii=False))
        fs = json.loads(page.read_text())["features"]
        feats += fs
        if len(fs) < PAGE:
            return feats
        start += PAGE


def kind(code: str, typ: str, sit: str, name: str) -> str | None:
    """The front a coded trade is drawn with (shops.KINDS), or None for what has no shop front on the street."""
    code = code or ""
    if sit not in ("R", "A") or typ in ("D", "K", "E", "Z"):    # in a court or a shopping centre; a cash machine, a kiosk, a public building, a theatre
        return None
    g, n = code[:2], int(code[2:]) if code[2:].isdigit() else 0
    if g == "AA":
        return "vacant"
    if g == "CH":
        if n == 113 or n >= 501:
            return "bar" if n == 501 else "fast_food"
        if n < 200:
            return "japanese" if JAPANESE.search(name) else "restaurant"
        return {201: "cafe", 202: "cafe", 301: "fast_food", 302: "fast_food", 303: "fast_food", 401: "cafe", 402: "cafe", 403: "bar"}.get(n, "restaurant")
    if g == "CA":
        return "bakery" if n in (103, 104) else "cafe" if n == 113 else "food_shop"
    if code in ("CE302", "SA301"):                              # a gallery; a framer, who sells pictures too
        return "gallery"
    if code in ("CC101", "CC201"):
        return "pharmacy"
    if g in ("CI", "AE") or code in ("CE104", "SB202", "SA408"):   # hotels, theatres, kiosks, cash machines, cinemas: not shop fronts
        return None
    if code == "SA404":
        return "bar"
    if g in ("SB", "AC", "AD", "AF") or (g == "SA" and not 300 <= n < 400) or (g == "CG" and 200 <= n < 300):
        return "service"
    return "shop"


def survey_id(num: str, street: str, code: str, name: str) -> str:
    """A premises' own key, from what the survey itself says of it (its address, its coded trade, its sign) and not
    from its place in the list, nor from the layer's OBJECTID, which a new edition numbers again. `places` keeps one
    premises for each such four, so no two share a key."""
    return "bdcom:" + hashlib.blake2b("\x1f".join((num, street, code, name)).encode(), digest_size=6).hexdigest()


def _name(v) -> str:
    v = (v or "").strip()
    return "" if not v or UNNAMED in v else v


def places() -> gpd.GeoDataFrame:
    """The survey's premises that have a front on the street, one row each (EPSG:2154): kind, name, num, street, code."""
    rows, seen = [], set()
    ground = shapely.prepared.prep(grid.build_area())     # the box is wider than the area: what lies past its ground is not its own
    for f in raw():
        a, g = f["attributes"], f.get("geometry")
        if not g or not ground.contains(Point(g["x"], g["y"])):
            continue
        name = _name(a.get("ens"))
        k = kind(a.get("codact"), a.get("type"), a.get("sit"), name)
        num = f"{a['num']}{(a.get('let') or '').strip().lower()}" if a.get("num") else ""
        street = " ".join(str(a.get(c) or "").strip() for c in ("typ_voie", "lib_voie")).strip()
        key = (num, street, a.get("codact"), name)                 # the layer holds some premises twice
        if k is None or key in seen:
            continue
        seen.add(key)
        rows.append({"kind": k, "name": name, "num": num, "street": street, "code": a.get("codact") or "",
                     "survey_id": survey_id(num, street, a.get("codact") or "", name),
                     "corner": a.get("sit") == "A", "geometry": Point(g["x"], g["y"])})
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=2154) if rows else gpd.GeoDataFrame(
        {"kind": [], "name": [], "num": [], "street": [], "code": [], "survey_id": [], "corner": []}, geometry=[], crs=2154)


def _words(name) -> set[str]:
    from . import lettering
    return {w for w in re.split(r"[^A-Z0-9]+", lettering.clean(name if isinstance(name, str) else "")) if len(w) > 2 and w not in WORDS}


def _alike(a: str, b: str) -> bool:
    return a == b or any(a in s and b in s for s in ALIKE)


def merge(p: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, dict]:
    """OpenStreetMap's places `p` (kind, name, geometry) with the survey's added after them: the rows of `p` keep
    their order, which is what the hours are numbered by. Returns the stats too."""
    import pandas as pd
    b = places()
    p = p.copy()
    p["source"], p["num"], p["street"], p["survey_id"] = "osm", "", "", ""     # survey_id: the premises of the survey a place is
    stats = {"premises": len(b), "same_as_osm": 0, "added": 0, "held_back": 0, "second_doors": 0, "added_by_kind": {}, "addresses_given": 0}
    if not len(b):
        return p, stats
    b["trade"] = b.code.map(trades.SURVEY).fillna("")
    b["trade_source"] = ["bdcom" if t else "" for t in b.trade]
    pw = [_words(n) for n in p["name"]]
    px, py = p.geometry.x.values, p.geometry.y.values
    taken = np.zeros(len(p), bool)                     # an OpenStreetMap place is one premises of the survey at most
    same = np.zeros(len(b), bool)
    order = sorted(range(len(b)), key=lambda i: not b["name"].iloc[i])      # the named ones choose first
    for want_name in (True, False):
        for i in order:
            if same[i]:
                continue
            g, w, k = b.geometry.iloc[i], _words(b["name"].iloc[i]), b.kind.iloc[i]
            d = np.hypot(px - g.x, py - g.y)
            best = None
            for j in np.argsort(d)[:40]:
                if d[j] > NEAR:
                    break
                if taken[j]:
                    continue
                if (w & pw[j]) if want_name else (d[j] <= DOOR and _alike(k, p.kind.iloc[j])):
                    best = j
                    break
            if best is not None:
                same[i], taken[best] = True, True
                p.at[p.index[best], "survey_id"] = b.survey_id.iloc[i]
                if b.trade.iloc[i] and p.unspecified.iloc[best] and p.kind.iloc[best] in trades.GENERIC:
                    p.at[p.index[best], "trade"] = b.trade.iloc[i]
                    p.at[p.index[best], "trade_source"] = "bdcom"
                if not p.at[p.index[best], "num"]:           # the place gets its address from the survey
                    p.at[p.index[best], "num"], p.at[p.index[best], "street"] = b.num.iloc[i], b.street.iloc[i]
                    stats["addresses_given"] += 1
    stats["same_as_osm"] = int(same.sum())
    # what is left over, address by address: no more places than the survey counted premises there
    add = []
    key = [(g.x, g.y) for g in b.geometry]
    for xy in dict.fromkeys(key):
        here = [i for i in range(len(b)) if key[i] == xy]
        there = int((np.hypot(px - xy[0], py - xy[1]) <= ADDRESS).sum())
        left = [i for i in here if not same[i]]
        # a business with two doors has two addresses in the survey and one place on the map: its second door is not a second shop
        twice = [i for i in left if (w := _words(b["name"].iloc[i])) and any(w & pw[j] for j in np.nonzero(np.hypot(px - xy[0], py - xy[1]) <= NEAR)[0])]
        stats["second_doors"] += len(twice)
        left = [i for i in left if i not in twice]
        left.sort(key=lambda i: (b.kind.iloc[i] == "vacant", not b["name"].iloc[i]))
        room = max(len(here) - len(twice) - max(there, len(here) - len(twice) - len(left)), 0)
        add += left[:room]
        stats["held_back"] += len(left) - min(room, len(left))
    extra = b.iloc[sorted(add)].copy()
    extra["source"], extra["cuisine"] = "bdcom", ""
    for c in p.columns:                                   # osm_type, osm_id: none, in the column's own type
        if c not in extra.columns:
            extra[c] = 0 if pd.api.types.is_numeric_dtype(p[c]) else ""
    stats["added"] = len(extra)
    stats["added_by_kind"] = {k: int(v) for k, v in extra.kind.value_counts().items()}
    out = pd.concat([p, extra[list(p.columns)]], ignore_index=True)
    return gpd.GeoDataFrame(out, geometry="geometry", crs=2154), stats


if __name__ == "__main__":
    b = places()
    print(f"{len(raw())} premises in the box, {len(b)} with a front on the street")
    print(b.kind.value_counts().to_dict())
