"""The City's register of green spaces ("Espaces verts et assimilés"): which gardens are railed in, and which never shut.

OpenStreetMap gives the outline of most parks and gardens, but maps the railing of few of them, and leaves the planted
strips of a promenade unnamed: by its evidence alone the gardens down the middle of the boulevard Richard-Lenoir stood
open, which they are not. The City keeps one record per green space it looks after, with the outline of its ground on
the street plan and two answers the parks step wants:

  presence_cloture   Oui / Non: whether a fence stands round it
  ouvert_ferme       Oui: open day and night ("Ouverture 24h/24h"); Non: its gates are locked at night

It does not give the hours, nor where the gates are, nor what the railing looks like. The hours the City posts are in
a second register, "Ilots de fraîcheur - Espaces verts frais" (`hours()`): for each garden, by the register's own
number, the hours of each day of the week over the running season (`horaires_periode`, a few months). Outside that
season, and for a garden it does not list, the hours stay by rule (parks.py); so do the gates and the railing.
Planters, tree pits, green walls and cemeteries are in the register too (`categorie`): they are not gardens and are
left out here.

One request per area, the records whose outline touches the build area's box, kept for good. A register of its own in
the plan (`paris-green`, and `paris-park-hours` for the hours): an agreement to the City's other registers does not
cover them. An area can leave both out with
`greens: false` in its config; the parks step then goes by OpenStreetMap alone, as it did.

  AREA=<name> uv run python -m pipeline.greens      # what the register holds for the area
"""
from __future__ import annotations

import re

import geopandas as gpd

from . import area, grid
from .common import RAW_AREA, TO_WGS, download
from .furniture import API

DATASET = "espaces_verts"
RAW_FILE = RAW_AREA / "greens" / "espaces_verts.geojson"
TAG = "paris-green"
HOURS = "ilots-de-fraicheur-espaces-verts-frais"
HOURS_FILE = RAW_AREA / "greens" / "horaires.geojson"
HOURS_TAG = "paris-park-hours"
PER_KM2, FIXED = 0.16, 0.15    # MB: the register's outlines by the square kilometre of the box, and the least an answer weighs
SMALL = {"de", "du", "des", "la", "le", "les", "et", "au", "aux", "sur", "en", "à", "a"}
GARDENS = {"square", "jardin", "jardinet", "jardin partage", "parc", "promenade", "mail", "esplanade", "pelouse", "bois", "plate-bande", "talus", "terrain de boules"}


def wanted() -> bool:
    return area.get("greens", True) is not False and not area.PARTS


def _box():
    x0, y0, x1, y1 = grid.build_area().buffer(20).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    return lo, hi, (x1 - x0) * (y1 - y0) / 1e6


def estimate() -> tuple[int, float]:
    """(requests, bytes) still to ask for, for the plan."""
    if RAW_FILE.exists():
        return 0, 0.0
    return 1, (PER_KM2 * _box()[2] + FIXED) * 1024 * 1024


def estimate_hours() -> tuple[int, float]:
    if HOURS_FILE.exists():
        return 0, 0.0
    return 1, (0.10 * _box()[2] + FIXED) * 1024 * 1024


def _span(v) -> list[int] | None:
    """'08h00 - 17h45' as minutes after midnight; None when the day has no hours (shut, or not given)."""
    t = re.findall(r"(\d{1,2})\s*h\s*(\d{2})", str(v or ""))
    if len(t) < 2:
        return None
    a, b = (int(h) * 60 + int(m) for h, m in t[:2])
    return [a, 1440 if b >= 1439 else b] if b > a else None


def hours() -> dict[int, dict]:
    """The posted hours of each garden of the area, by the register's number: {'from', 'to': the season they hold for
    (ISO dates), 'week': seven [open, close] in minutes, Monday first, None on a day it stays shut}. One request."""
    lo, hi, _ = _box()
    f = download(API.format(HOURS), HOURS_FILE, tag=HOURS_TAG, timeout=300,
                 params={"where": f"in_bbox(geo_shape, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    g = gpd.read_file(f, ignore_geometry=True)
    out = {}
    for r in g.to_dict("records"):
        d = re.findall(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", str(r.get("horaires_periode") or ""))
        week = [_span(r.get("horaires_" + day)) for day in ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")]
        n = r.get("nsq_espace_vert")
        if len(d) == 2 and any(week) and n == n and n is not None:
            iso = lambda q: f"{int(q[2]) + (2000 if int(q[2]) < 100 else 0):04d}-{int(q[1]):02d}-{int(q[0]):02d}"
            out[int(n)] = {"from": iso(d[0]), "to": iso(d[1]), "week": week}
    return out


def name(v) -> str:
    """The register writes names in capitals: 'SQUARE MAY PICQUERAY' is lettered 'Square May Picqueray'."""
    def word(i, w):
        if i and w in SMALL:
            return w
        if w[:2] in ("d'", "l'") and len(w) > 2:
            return (w[:2] if i else w[:2].upper()) + w[2:3].upper() + w[3:]
        return "-".join(q[:1].upper() + q[1:] for q in w.split("-"))
    v = re.sub(r"\s*\(.*?\)|\s+dit\s.*$", "", str(v or "").lower())       # no second name in brackets, no "dit ..."
    inner = [m.start() for m in re.finditer(r"\b(square|jardin|jardinet|mail)\b", v) if m.start()]
    if inner and v.startswith("promenade"):                                                           # "promenade X square Y" is the square Y
        v = v[inner[-1]:]
    return " ".join(word(i, w) for i, w in enumerate(v.split()))


def _yes(v) -> bool | None:
    s = str(v or "").strip().lower()
    return True if s == "oui" else False if s == "non" else None


def load() -> gpd.GeoDataFrame:
    """The green spaces that touch the build area (EPSG:2154): id, name, type, category, fenced, always (True, False or
    None where the register does not say), and the outline. One request, kept for good."""
    lo, hi, _ = _box()
    f = download(API.format(DATASET), RAW_FILE, tag=TAG, timeout=300,
                 params={"where": f"in_bbox(geom, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    g = gpd.read_file(f)
    if not len(g):
        return gpd.GeoDataFrame({"id": [], "name": [], "type": [], "category": [], "fenced": [], "always": []}, geometry=[], crs=2154)
    g = g[g.geometry.notna()].to_crs(2154)
    g = g[g.intersects(grid.build_area())]
    cat = g["categorie"].fillna("").astype(str).str.lower()
    g = g[cat.isin(GARDENS)]
    out = gpd.GeoDataFrame({
        "id": [int(v) if v == v and v is not None else 0 for v in g.get("nsq_espace_vert", 0)],
        "name": [name(v) for v in g.get("nom_ev", "")],
        "type": g.get("type_ev", "").fillna("").astype(str).values,
        "category": g.get("categorie", "").fillna("").astype(str).values,
        "fenced": [_yes(v) for v in g.get("presence_cloture", "")],
        "always": [_yes(v) for v in g.get("ouvert_ferme", "")],
    }, geometry=[q.buffer(0) for q in g.geometry.values], crs=2154)
    return out[~out.geometry.is_empty].reset_index(drop=True)


if __name__ == "__main__":
    for r in load().sort_values("name").itertuples():
        print(f"{r.name[:56]:56s} {r.category[:16]:16s} {r.geometry.area:7.0f} m2  fence {'yes' if r.fenced else 'no' if r.fenced is False else '?':3s}  "
              f"{'day and night' if r.always else 'shut at night' if r.always is False else '?'}")
