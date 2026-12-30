"""House fronts drawn by hand: the timber-framed houses of the old town, and the rows whose entresol is known.

A front is a type of its period (web/src/look.ts). A few houses are not: the half-timbered houses of rue François-
Miron, rue Volta and rue des Barres show their posts, braces and crosses to the street, and a plain old front of
their period says nothing of that. `config/houses.yaml` names them one by one, in the words the drawing has: how
wide the house is, how high its stone or shop storey, how many storeys of timber over it and how many windows to a
storey, the pattern of the timbers (studs, St Andrew's crosses under the windows, long braces), the wash of the timber
and of the infill, how far each storey stands out over the one below (the jetty), a gable to the street or none, and
what the wall shows over the timber where the block is taller than the house. The same file names rows whose low
storey over the shops, the entresol, was seen on photographs, and how it reads (`entresol:`): the rule puts one on
some old fronts by lot (look.ts), and such an entry says which, and where there is none.

Each entry stands at the City's address plaque (`at`), on the wall of a footprint that looks the way `faces` says,
moved along that wall until its width fits (place). The doors step writes them into doors.json beside the doors,
with `kind: "house"`; the viewer draws a timber front over the wall's own (look.ts: houseFront), and an entresol
entry overrides the lot. A gable to the street needs a wall where the block has none: the export stands a triangle
of wall on the eave with its two slopes of roof running back (add_gable in export.py), and only that is geometry.
A jetty is drawn as the shadow under each storey's beam: half a metre of relief would cut the walls and the
collision outline storey by storey for a line the shadow already gives.

Nothing here is read off a photograph: what a house looks like was written into the hand file by whoever looked
at the photographs (Wikimedia Commons), and its last line says which. A house with no photograph has no entry.
"""
from __future__ import annotations

import numpy as np
import yaml
from pyproj import Transformer

from . import area
from .common import load_origin

FILE = area.ROOT / "config" / "houses.yaml"
REACH, TURN = 16.0, 55.0   # m from the plaque within which the wall is looked for; degrees it may face away from `faces`

TIMBER = {"dark-brown": 0, "grey-brown": 1, "dark-grey": 2, "oak": 3}
INFILL = {"buff": 0, "cream": 1, "grey-cream": 2, "white": 3}
PATTERN = {"saltires": 0, "braces": 1, "studs": 2, "saltires-and-braces": 3, "panels": 4}
OVER = {"none": 0, "render": 1, "slate": 2}
ENTRESOL = {"none": 0, "arches": 1, "lunettes": 2, "storey": 3}


def config() -> dict:
    """{"timber": [...], "entresol": [...]}, checked."""
    if not FILE.exists():
        return {"timber": [], "entresol": []}
    d = yaml.safe_load(FILE.read_text()) or {}
    timber, ent = d.get("timber") or [], d.get("entresol") or []
    for r in timber:
        for key, table in (("timber", TIMBER), ("infill", INFILL), ("pattern", PATTERN), ("over", OVER)):
            if r.get(key) not in table:
                raise SystemExit(f"{FILE.name}: house {r.get('id')}: `{key}: {r.get(key)}` is not one of {', '.join(table)}")
        for key in ("width", "ground", "storeys", "windows"):
            if not isinstance(r.get(key), (int, float)) or r[key] <= 0:
                raise SystemExit(f"{FILE.name}: house {r.get('id')}: `{key}` must be a number over 0")
    for r in ent:
        if r.get("reads") not in ENTRESOL:
            raise SystemExit(f"{FILE.name}: entresol {r.get('id')}: `reads: {r.get('reads')}` is not one of {', '.join(ENTRESOL)}")
    return {"timber": timber, "entresol": ent}


def _runs(ring):
    from .doors import _runs as runs
    return runs(ring)


def place(rows: list[dict], rings: list[np.ndarray], bounds=None, shift=(0.0, 0.0)):
    """Each entry of `rows` on the wall it belongs to among `rings` (footprints, in metres less `shift`):
    [(row, middle of the front at the wall, outward normal, half its width, ring index)], and the rows that found none."""
    import shapely
    ox, oy = load_origin()
    to = Transformer.from_crs(4326, 2154, always_xy=True)
    tree = shapely.STRtree([shapely.LineString(r) for r in rings])
    out, lost = [], []
    for r in rows:
        x, y = to.transform(*r["at"])
        x, y = x - ox - shift[0], y - oy - shift[1]
        here = shapely.Point(x, y)
        if bounds is not None and not bounds.is_empty and not bounds.buffer(20.0).contains(here):
            continue
        b = np.radians(float(r["faces"]))
        face = np.array([np.sin(b), np.cos(b)])
        w = float(r["width"])
        best = None
        for k in tree.query(here.buffer(REACH)):
            for a, c, nrm in _runs(rings[int(k)]):
                if float(nrm @ face) < np.cos(np.radians(TURN)):
                    continue
                d = c - a
                L = float(np.hypot(*d))
                t = d / L
                s = float(np.clip((np.array([x, y]) - a) @ t, 0.0, L))
                dist = float(np.hypot(*(a + t * s - np.array([x, y]))))
                if dist > REACH:
                    continue
                hw = min(w, L) / 2
                s = float(np.clip(s, hw, L - hw))
                score = dist + 6.0 * (1.0 - float(nrm @ face))
                if best is None or score < best[0]:
                    best = (score, a + t * s, nrm, hw, int(k))
        if best is None:
            lost.append(r)
            continue
        out.append((r, best[1], best[2], best[3], best[4]))
    return out, lost


def shader_rows(rings, bounds):
    """The entries near this area as doors.json carries them (kind "house"), and the names of those that found no wall."""
    cfg = config()
    out, lost = [], []
    for kind in ("timber", "entresol"):
        placed, miss = place(cfg[kind], rings, bounds)
        lost += [r.get("address") or r.get("name") or str(r.get("id")) for r in miss]
        for r, at, nrm, hw, _ in placed:
            if kind == "timber":
                s = [round(hw, 2), float(r["ground"]), float(r["storeys"]), float(r.get("eave") or 0.0)]
                l = [TIMBER[r["timber"]] + 4 * INFILL[r["infill"]], PATTERN[r["pattern"]], float(r["windows"]),
                     min(9, round(float(r.get("jetty") or 0.0) * 10)) + 10 * min(99, round(float(r.get("gable") or 0.0) * 10)) + 1000 * OVER[r["over"]]]
            else:
                s = [round(hw, 2), float(r.get("height") or 1.8), 0.0, 0.0]
                l = [0, 10 + ENTRESOL[r["reads"]], 0, 0]
            out.append({"id": str(r["id"]), "name": r.get("name", ""), "kind": "house", "x": round(float(at[0]), 2), "y": round(float(at[1]), 2),
                        "nx": round(float(nrm[0]), 4), "ny": round(float(nrm[1]), 4), "s": s, "l": l})
    return out, lost


def gables(polys, bids, shift) -> dict:
    """{building id: [(middle of the gable at the wall (x, y), outward normal, half its width, its height over the eave)]}
    for the timber houses with a gable to the street, on the footprints `polys` (in the export's metres; `shift` is
    what is taken off them to come to the local frame)."""
    rows = [r for r in config()["timber"] if float(r.get("gable") or 0.0) > 0.0]
    if not rows:
        return {}
    rings = [np.asarray(g.simplify(0.05).exterior.coords) - shift for g in polys]
    placed, _ = place(rows, rings, None, (0.0, 0.0))
    out = {}
    for r, at, nrm, hw, k in placed:
        out.setdefault(bids[k], []).append(((float(at[0]) + shift[0], float(at[1]) + shift[1]), (float(nrm[0]), float(nrm[1])), float(hw), float(r["gable"])))
    return out
