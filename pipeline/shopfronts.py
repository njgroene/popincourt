"""Shop fronts drawn by hand: the brasseries, cafés and restaurants of `config/shopfronts.yaml`, each drawn as its
own front in place of the one the rule gives its trade.

A shop's front is drawn by rule (export.py `_shop_bays`, web/src/look.ts): bays, a fascia, a blind, a paint, by
lot within its trade. A famous front is known, and the rule's is not good enough: the Clown Bar is a mahogany case
under a raspberry awning, Bofinger a long oak case under a crest of iron and crimson drop blinds. So the hand file
names such fronts one by one, in the words the drawing has (the case and its washes, the lights from left to right,
the heads of the windows, the fascia, the awning, a marquise and the blinds that hang from it, lamps, panels, a
terrace), and the shop each belongs to by its OpenStreetMap id, the handle the shops step already has
(`interim/shops.gpkg`). The export gives the shop its bays as it gives any shop (`bays` of them, round the bay it
stands in, clear of its neighbours, of the house's door and of a door drawn by hand) and draws the listed front
there instead of the rule's: the neighbours, the house's door, the floors above and the doors of doors.yaml stay
as they are. The shop's name is what it was, lettered where the entry says (the fascia, the valance, the blinds).

A front is drawn as plain shapes in front of the wall, in the map's look: an ink line where one wash meets
another, flat washes named in WASH and picked by eye (look.ts: HAND). No picture is read here and nothing of one is
in the model: what a front looks like was written into the hand file by whoever looked at the photographs.

`run` (after the export) says which listed fronts were drawn and which were not, for the report.
"""
from __future__ import annotations

import json

import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient

from . import area, issues, lettering, memo

FILE = area.ROOT / "config" / "shopfronts.yaml"
STATS = area.OUT / "shopfronts_stats.json"

# the washes (web/src/look.ts: HAND, in this order)
WASH = ["honey", "oak", "mahogany", "walnut", "black", "bottle", "oxblood", "rose", "cream", "crimson", "raspberry", "wine",
        "plum", "aubergine", "maroon", "taupe", "grey-beige", "white", "gilt", "navy", "iron", "grey-green", "green", "red",
        "ochre", "pale-yellow", "jade", "caramel", "salmon", "slate", "red-marble", "maroon-brown", "pale-green", "dark-red",
        "blossom", "blue", "pale-grey", "brown", "anthracite", "sand", "lime",
        # spray paint, for the graffiti (graffiti.py) and the street art of config/artworks.yaml
        "silver", "yellow", "magenta", "turquoise", "orange", "violet", "sky", "spray-green"]
LAID = {"paint": 0, "mosaic": 1, "marble": 2, "slats": 3}
GLASS = {"clear": 0, "frosted": 1, "lace": 2, "black": 3}
CASE = {"varnished", "painted", "metal", "mosaic", "grille"}
LIGHT = {"window", "door", "panel", "pier", "wall"}
ON = {"front", "round", "all"}
PANES = {"plain", "small", "tall", "mullion"}
HEAD = {"square", "shoulder", "arch", "tracery", "ellipse"}
DADO = {"panelled", "plain", "marble", "louvred", "none"}
LETTERS = {"pale": 212, "gilt": 217, "dark": 222, "red": 223, "green": 224, "blue": 225}
NAME_ON = {"fascia", "valance", "blinds", "board", "wall", "none"}
LAMP = {"globe", "drum", "lantern", "ball", "swan"}
LAMP_AT = {"piers", "fascia", "transom", "marquise", "ends"}
VALANCE = {"straight", "scalloped"}
CREST = {"scrolls", "spikes", "none"}
ROOF = {"flat", "scallops", "pitched"}
SIGN = {"board", "box", "arrow", "lantern"}
CHAIRS = {"cane", "folding", "stack", "banquette", "high", "sling", "brasserie", "garden"}
SCREENS = {"left", "right", "ends"}

PAINT, GLAZE = 165, 168          # COLOR_0.a of a hand front's wash and of its glass (class 6; look.ts: handPaint, handGlass)
TIMED_OUT, TIMED_SIGN = 7.0, 8.0  # as export.py: out only while the place is open; lit only while it is open
GROUND_FLOOR = 3.7               # the viewer's ground floor (export.GROUND_FLOOR)
CASE_TOP = 3.55                  # the top of a case: the rule's fronts stop here too (look.ts: front)

DRAWN: dict = {}                 # {entry id: fronts drawn}, per cell (export.TALLY)
SOLIDS: list = []                # what the walker cannot pass through that a front drew: an enclosed terrace (the cell takes them)
AT: list = []                    # (entry id, x0, y0, x1, y1, nx, ny): where each front was drawn, its ends and the way it faces (export.LISTS)
MISS: list = []                  # (entry id, why): a front that found its place but no bays to stand on (export._shop_bays)


# ---------------------------------------------------------------- the hand file

def _check(e: dict, where: str, key: str, table, value=None):
    v = e.get(key) if value is None else value
    if v is not None and v not in table:
        raise SystemExit(f"{FILE.name}: {where}: `{key}: {v}` is not one of {', '.join(sorted(table))}")


def _wash(e: dict, where: str, key: str, value=None):
    v = e.get(key) if value is None else value
    if v is not None and v not in WASH:
        raise SystemExit(f"{FILE.name}: {where}: `{key}: {v}` is not one of the washes ({', '.join(WASH)})")


def config() -> list[dict]:
    """The entries of the hand file, checked against the vocabulary."""
    if not FILE.exists():
        return []
    rows = _on((memo.yaml(FILE) or {}).get("fronts") or [])
    seen = set()
    for e in rows:
        w = str(e.get("id"))
        if w in seen:
            raise SystemExit(f"{FILE.name}: two entries have the id {w}")
        seen.add(w)
        if e.get("shop") is None:
            if not e.get("at") or not (e.get("untied") or e.get("wall") is True or e.get("with")):
                raise SystemExit(f"{FILE.name}: {w}: an entry with no `shop` says where it is (`at`), and that it stands there on its wall "
                                 "(`wall: true`), that it is a second front of another entry's place (`with`), or why it is tied to no place (`untied`)")
            if sum(bool(e.get(k)) for k in ("wall", "untied", "with")) > 1:
                raise SystemExit(f"{FILE.name}: {w}: `wall: true`, `with` and `untied` exclude one another")
        elif not str(e["shop"]).startswith(("node/", "way/", "relation/")):
            raise SystemExit(f"{FILE.name}: {w}: `shop` names the place by its OpenStreetMap id, as node/<n> or way/<n>")
        _check(e, w, "case", CASE)
        if not isinstance(e.get("over_door", False), bool):
            raise SystemExit(f"{FILE.name}: {w}: `over_door` is true or false")
        for k in ("wash", "joinery", "trim", "dado_wash", "pier_wash"):
            _wash(e, w, k)
        _check(e, w, "head", HEAD)
        _check(e, w, "dado", DADO)
        _check(e, w, "name_on", NAME_ON)
        _check(e, w, "glass", GLASS)
        for li in e.get("lights") or []:
            _check(e, w, "lights", LIGHT, li.get("kind", "window") if isinstance(li, dict) else li)
            if isinstance(li, dict):
                _check(li, w, "head", HEAD); _check(li, w, "panes", PANES); _check(li, w, "dado", DADO); _check(li, w, "glass", GLASS)
                _wash(li, w, "wash"); _wash(li, w, "border")
        _check(e, w, "panes", PANES)
        _wash(e, w, "wall_plinth")
        for k in ("awning", "blinds", "board", "wall_name", "terrace"):
            for o in _list(e.get(k)):
                if isinstance(o, dict):
                    _check(o, w, "on", ON)
        f = e.get("fascia")
        if isinstance(f, dict):
            _wash(f, w, "wash")
            _check(f, w, "letters", LETTERS)
        for a in _list(e.get("awning")):
            _wash(a, w, "wash"); _wash(a, w, "valance_wash"); _wash(a, w, "stripes"); _wash(a, w, "edge"); _wash(a, w, "roof"); _wash(a, w, "frame")
            _check(a, w, "valance", VALANCE); _check(a, w, "letters", LETTERS)
        mq = e.get("marquise")
        if mq:
            _check(mq, w, "crest", CREST); _check(mq, w, "roof", ROOF); _wash(mq, w, "wash"); _check(mq, w, "glass", GLASS)
        bl = e.get("blinds")
        if bl:
            _wash(bl, w, "wash"); _wash(bl, w, "line"); _check(bl, w, "letters", LETTERS)
        for lp in _list(e.get("lamps")):
            _check(lp, w, "kind", LAMP); _check(lp, w, "at", LAMP_AT)
        p = e.get("panel")
        if p:
            _wash(p, w, "wash"); _wash(p, w, "border")
        for s in _list(e.get("sign")):
            _check(s, w, "kind", SIGN); _wash(s, w, "wash")
        wn = e.get("wall_name")
        if wn:
            _check(wn, w, "letters", LETTERS)
        bd = e.get("board")
        if bd:
            _wash(bd, w, "wash"); _wash(bd, w, "border"); _check(bd, w, "letters", LETTERS)
        for t in _list(e.get("terrace")):
            _check(t, w, "kind", {"open", "enclosed"}); _check(t, w, "chairs", CHAIRS); _wash(t, w, "wash")
            for k in ("frame", "top", "pedestal", "planter_wash"):
                _wash(t, w, k)
            for lv in t.get("livery") or []:
                _wash(t, w, "livery", lv)
            sc = t.get("screens")
            _check({"screens": sc.get("at") if isinstance(sc, dict) else sc}, w, "screens", SCREENS)
            if isinstance(t.get("parasols"), dict):
                _wash(t["parasols"], w, "wash")
                bad = set(t["parasols"]) - {"wash", "size", "every", "span", "back"}
                if bad:
                    raise SystemExit(f"{FILE.name}: {w}: a terrace's parasols take wash, size, every, span and back, not {', '.join(sorted(map(str, bad)))}")
            if t.get("at") and not (t.get("length") and t.get("depth")):
                raise SystemExit(f"{FILE.name}: {w}: a terrace laid out by hand (`at`) gives its `length` and its `depth`")
        for wa in _list(e.get("windows")):
            _wash(wa, w, "wash")
    ids = {str(e.get("id")) for e in rows}
    for e in rows:
        if e.get("with") and (str(e["with"]) not in ids or not next(x for x in rows if str(x.get("id")) == str(e["with"])).get("shop")):
            raise SystemExit(f"{FILE.name}: {e.get('id')}: `with: {e['with']}` names no entry tied to a place")
    return rows


def _on(v):
    """YAML reads a bare `on:` as the key True: give the word back."""
    if isinstance(v, dict):
        return {("on" if k is True else k): _on(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_on(x) for x in v]
    return v


def _list(v) -> list:
    return [] if not v else v if isinstance(v, list) else [v]


def handle(osm_type, osm_id) -> str:
    try:
        return f"{osm_type}/{int(osm_id)}"
    except (TypeError, ValueError):
        return ""


def pieces(e) -> list[dict]:
    """The pieces of an entry's terrace laid out by hand (those that say where: `at`), for streetlife._hand_piece."""
    return [t for t in _list(e.get("terrace")) if isinstance(t, dict) and t.get("kind", "open") == "open" and t.get("at")]


def chairs(sh, rows=None) -> dict:
    """{row of the shops table: chair style} for the listed fronts whose open terrace names its chairs (terraces.py)."""
    by = {str(e["shop"]): t["chairs"] for e in (config() if rows is None else rows) for t in _list(e.get("terrace"))[:1]
          if e.get("shop") and isinstance(t, dict) and t.get("chairs")}
    if not by:
        return {}
    return {i: by[h] for i, h in zip(sh.index, (handle(t, n) for t, n in zip(sh.osm_type, sh.osm_id))) if h in by}


# ---------------------------------------------------------------- drawing

class Path:
    """The wall a front stands on: a line of points in the plan, left to right as seen from the street, so that the
    street lies on its right (the outward normal of a footprint walked anticlockwise). `at(s, d)`: the point s metres
    along it and d out from the wall, mitred at a bend."""

    def __init__(self, pts):
        p = [np.asarray(pts[0], float)]
        for q in pts[1:]:
            q = np.asarray(q, float)
            if np.hypot(*(q - p[-1])) > 0.02:
                p.append(q)
        self.p = np.array(p)
        seg = np.diff(self.p, axis=0)
        self.len = np.hypot(seg[:, 0], seg[:, 1])
        self.t = seg / self.len[:, None]
        self.n = np.column_stack([self.t[:, 1], -self.t[:, 0]])
        self.S = np.concatenate([[0.0], np.cumsum(self.len)])
        self.L = float(self.S[-1])

    def seg(self, s):
        return int(np.clip(np.searchsorted(self.S, s, side="right") - 1, 0, len(self.len) - 1))

    def normal(self, s):
        return self.n[self.seg(s)]

    def at(self, s, d=0.0, miter=True):
        k = self.seg(s)
        base = self.p[k] + self.t[k] * (s - self.S[k])
        if miter and d and 0 < k and abs(s - self.S[k]) < 1e-6:
            m = self.n[k - 1] + self.n[k]
            m = m / max(1.0 + float(self.n[k - 1] @ self.n[k]), 0.2)
            return base + m * d
        return base + self.n[k] * d

    def stations(self, s0, s1):
        """s0, the bends between, s1."""
        return [s0] + [float(s) for s in self.S[1:-1] if s0 + 1e-4 < s < s1 - 1e-4] + [s1]


class Pen:
    """Plain shapes in front of a wall, in the washes of the hand file."""

    def __init__(self, m, path: Path, z: float):
        self.m, self.path, self.z = m, path, z

    @staticmethod
    def paint(wash, laid="paint"):
        return (6, WASH.index(wash), LAID[laid], PAINT)

    @staticmethod
    def glass(kind="clear"):
        return (6, GLASS[kind], 0, GLAZE)

    def quad(self, a, b, c, d, col, out, uv=None, uv1=(0, 0)):
        """A flat four-sided piece, wound so that it faces `out`."""
        P = np.array([a, b, c, d], float)
        nrm = np.cross(P[1] - P[0], P[3] - P[0])
        if np.linalg.norm(nrm) < 1e-9:
            nrm = np.cross(P[2] - P[1], P[0] - P[1])
            if np.linalg.norm(nrm) < 1e-9:
                return
        nrm = nrm / np.linalg.norm(nrm)
        if nrm @ np.asarray(out, float) < 0:
            P, nrm = P[::-1], -nrm
            uv = None if uv is None else uv[::-1]
        self.m.add(P, nrm, col, np.zeros((4, 2)) if uv is None else uv, uv1, [0, 1, 2, 0, 2, 3])

    def _xyz(self, s, d, z, miter=True):
        q = self.path.at(s, d, miter)
        return (q[0], q[1], self.z + z)

    def box(self, s0, s1, z0, z1, d0, d1, col, ends=True, bottom=None, uv1=(0, 0)):
        """A block from s0 to s1 along the wall, z0 to z1 above the ground, d0 to d1 out from the wall."""
        if s1 - s0 < 1e-3 or z1 - z0 < 1e-3:
            return
        st = self.path.stations(s0, s1)
        X = lambda s, d, z: self._xyz(s, d, z)
        for a, b in zip(st[:-1], st[1:]):
            n = self.path.normal((a + b) / 2)
            o = (n[0], n[1], 0.0)
            self.quad(X(a, d1, z0), X(b, d1, z0), X(b, d1, z1), X(a, d1, z1), col, o, [(a, z0), (b, z0), (b, z1), (a, z1)], uv1)
            self.quad(X(a, d0, z1), X(b, d0, z1), X(b, d1, z1), X(a, d1, z1), col, (0, 0, 1), [(a, z1), (b, z1), (b, z1), (a, z1)], uv1)
            if bottom if bottom is not None else z0 > 0.05:
                self.quad(X(a, d0, z0), X(b, d0, z0), X(b, d1, z0), X(a, d1, z0), col, (0, 0, -1), None, uv1)
        if ends:
            for s, sg in ((s0, -1.0), (s1, 1.0)):
                t = self.path.t[self.path.seg(s if sg > 0 else s + 1e-4)] * sg
                self.quad(X(s, d0, z0), X(s, d1, z0), X(s, d1, z1), X(s, d0, z1), col, (t[0], t[1], 0.0), [(s, z0), (s, z0), (s, z1), (s, z1)], uv1)

    def shape(self, poly, d0, d1, col, uv1=(0, 0), back=False):
        """A flat outline in (s, z), given a thickness from d0 to d1: each piece on the straight stretch of wall it lies
        on (an outline across a bend of the wall is cut there, and each part laid on its own stretch: never flat out into
        the street past a corner)."""
        from .export import _triangulate
        if poly.is_empty:
            return
        if len(self.path.len) > 1:
            x0, z0, x1, z1 = poly.bounds
            cuts = [float(c) for c in self.path.S[1:-1] if x0 + 1e-4 < c < x1 - 1e-4]
            if cuts:
                import shapely
                edges = [x0 - 1.0] + cuts + [x1 + 1.0]
                for a, b in zip(edges[:-1], edges[1:]):
                    piece = poly.intersection(shapely.box(a, z0 - 1.0, b, z1 + 1.0))
                    if not piece.is_empty and piece.area > 1e-5:
                        self.shape(piece, d0, d1, col, uv1, back)
                return
        for p in getattr(poly, "geoms", [poly]):
            if p.is_empty or p.area < 1e-5:
                continue
            sc = p.representative_point().x
            k = self.path.seg(sc)
            t, n, b0 = self.path.t[k], self.path.n[k], self.path.p[k] - self.path.t[k] * self.path.S[k]
            P = lambda s, z, d: (b0[0] + t[0] * s + n[0] * d, b0[1] + t[1] * s + n[1] * d, self.z + z)
            verts, tri = _triangulate(p)
            if len(tri):
                tri = np.asarray(tri).reshape(-1, 3)
                pos = [P(s, z, d1) for s, z in verts]
                V = np.asarray(verts, float)[:, :2]                  # each triangle anticlockwise in (s, z): it then faces n
                A, B, C = V[tri[:, 0]], V[tri[:, 1]], V[tri[:, 2]]
                ccw = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0]) >= 0
                order = np.where(ccw[:, None], tri, tri[:, ::-1])
                self.m.add(pos, (n[0], n[1], 0.0), col, verts, uv1, order.ravel())
                if back:
                    self.m.add([P(s, z, d0) for s, z in verts], (-n[0], -n[1], 0.0), col, verts, uv1, order[:, ::-1].ravel())
            p = orient(p, 1.0)                                # the outline anticlockwise, its holes clockwise: (dz, -ds) faces out
            for ring in [p.exterior, *p.interiors]:
                c_ = np.asarray(ring.coords)
                for (sa, za), (sb, zb) in zip(c_[:-1], c_[1:]):
                    e = np.array([sb - sa, zb - za])
                    if np.hypot(*e) < 1e-4:
                        continue
                    o2 = np.array([e[1], -e[0]])
                    o = (t[0] * o2[0], t[1] * o2[0], o2[1])
                    self.quad(P(sa, za, d0), P(sb, zb, d0), P(sb, zb, d1), P(sa, za, d1), col, o, [(sa, za), (sb, zb), (sb, zb), (sa, za)], uv1)

    def sheet(self, s0, s1, prof, col, both=True, uv1=(0, 0)):
        """A cross-section `prof` [(d, z), ...] swept along the wall from s0 to s1 (an awning, a canopy)."""
        st = self.path.stations(s0, s1)
        for a, b in zip(st[:-1], st[1:]):
            n = self.path.normal((a + b) / 2)
            for (da, za), (db, zb) in zip(prof[:-1], prof[1:]):
                p = [self._xyz(a, da, za), self._xyz(b, da, za), self._xyz(b, db, zb), self._xyz(a, db, zb)]
                up = np.array([-(zb - za) * n[0], -(zb - za) * n[1], db - da])
                up = up if up[2] >= 0 or abs(up[2]) < 1e-6 and (np.array([n[0], n[1], 0]) @ up) >= 0 else -up
                uv = [(a, za), (b, za), (b, zb), (a, zb)]
                self.quad(*p, col, up, uv, uv1)
                if both:
                    self.quad(*p, col, -up, uv, uv1)

    def curtain(self, s0, s1, d, top, bot, col, step=0.08, uv1=(0, 0), both=True):
        """An upright strip d out from the wall from s0 to s1, between bot(s) and top(s): a valance, a crest, a blind."""
        n_ = max(1, int(np.ceil((s1 - s0) / step)))
        ss = sorted(set(np.linspace(s0, s1, n_ + 1).tolist() + [s for s in self.path.stations(s0, s1)]))
        for a, b in zip(ss[:-1], ss[1:]):
            n = self.path.normal((a + b) / 2)
            p = [self._xyz(a, d, bot(a)), self._xyz(b, d, bot(b)), self._xyz(b, d, top(b)), self._xyz(a, d, top(a))]
            uv = [(a, bot(a)), (b, bot(b)), (b, top(b)), (a, top(a))]
            self.quad(*p, col, (n[0], n[1], 0.0), uv, uv1)
            if both:
                self.quad(*p, col, (-n[0], -n[1], 0.0), uv, uv1)

    def ball(self, s, z, d, r, col, flat=1.0, uv1=(0, 0)):
        from .export import ICO_F, ICO_V
        k = self.path.seg(s)
        t, n = self.path.t[k], self.path.n[k]
        c = np.array(self._xyz(s, d, z, miter=False))
        M = np.column_stack([np.array([t[0], t[1], 0.0]) * r, np.array([n[0], n[1], 0.0]) * r * flat, np.array([0.0, 0.0, r])])
        self.m.add(c + ICO_V @ M.T, ICO_V @ np.linalg.inv(M), col, np.zeros((len(ICO_V), 2)), uv1, ICO_F.ravel())

    def letters(self, s0, s1, zmid, d, text, cap, alpha, row=0, uv1=None, least=0.09):
        """The name centred between s0 and s1, d out from the wall, capitals `cap` high at most; words are dropped
        from the end until it fits, as on a fascia (export.add_sign)."""
        from .export import SIGN_LINKS
        words = text.split()
        room = s1 - s0 - (0.4 if s1 - s0 > 2.4 else 0.2)
        if room <= 0 or not words:
            return False
        fit = lambda w: min(cap, room / max(lettering.width(" ".join(w)), 1e-6))
        while len(words) > 1 and fit(words) < least:
            words = words[:-1]
            while len(words) > 1 and words[-1] in SIGN_LINKS:
                words = words[:-1]
        line, c = " ".join(words), fit(words)
        if len(line.replace(" ", "")) < 2 or c < least:
            return False
        k = self.path.seg((s0 + s1) / 2)
        t, n = self.path.t[k], self.path.n[k]
        g, cell, org = lettering.GRID, lettering.CELL, lettering.ORIGIN
        sm = (s0 + s1) / 2 - lettering.width(line) * c / 2
        zf = zmid - c / 2
        col = (6, 0, 0, alpha)
        u1 = uv1 if uv1 is not None else ((row, TIMED_SIGN) if row else (0, 0))
        for gi, x in lettering.layout(line):
            a_, b_ = sm + (x - org) * c, sm + (x - org + cell) * c
            z0, z1 = zf - org * c, zf + (cell - org) * c
            p0 = self.path.p[k] + t * (a_ - self.path.S[k]) + n * d
            p1 = self.path.p[k] + t * (b_ - self.path.S[k]) + n * d
            cx, cy = gi % g, gi // g
            self.m.add([(p0[0], p0[1], self.z + z0), (p1[0], p1[1], self.z + z0), (p1[0], p1[1], self.z + z1), (p0[0], p0[1], self.z + z1)],
                       (n[0], n[1], 0.0), col, [(cx / g, cy / g), ((cx + 1) / g, cy / g), ((cx + 1) / g, (cy + 1) / g), (cx / g, (cy + 1) / g)],
                       u1, [0, 1, 2, 0, 2, 3])
        return True


def _head_poly(kind, s0, s1, z0, z1):
    """The outline of a light's glass in (s, z)."""
    w = s1 - s0
    if kind == "shoulder":
        r = min(0.32, w * 0.25, (z1 - z0) * 0.3)
        return Polygon([(s0, z0), (s1, z0)] + [(s1 - r + r * np.cos(a), z1 - r + r * np.sin(a)) for a in np.linspace(0, np.pi / 2, 7)]
                       + [(s0 + r + r * np.cos(a), z1 - r + r * np.sin(a)) for a in np.linspace(np.pi / 2, np.pi, 7)[1:]])
    if kind in ("arch", "ellipse"):
        rise = min(w / 2, (z1 - z0) * 0.4) if kind == "arch" else min(w * 0.18, (z1 - z0) * 0.3)
        a = np.linspace(0, np.pi, 17)
        return Polygon([(s0, z0), (s1, z0)] + [((s0 + s1) / 2 + w / 2 * np.cos(x), z1 - rise + rise * np.sin(x)) for x in a])
    return Polygon([(s0, z0), (s1, z0), (s1, z1), (s0, z1)])


def _tracery(s0, s1, z0, z1, bar):
    """The Art Nouveau tracery over a light's upper half: a whiplash that loops into a lopsided oval, as plain bars."""
    w, h = s1 - s0, z1 - z0
    zt = z0 + h * 0.45
    k = np.linspace(0, 1, 24)
    left = LineString([(s0 + 0.02, zt - h * 0.05 + h * 0.5 * x ** 0.7) for x in k][:1] + [(s0 + w * (0.10 + 0.32 * np.sin(np.pi * x)), zt + (z1 - zt) * x) for x in k])
    loop = LineString([((s0 + s1) / 2 + w * 0.30 * np.cos(a) - w * 0.05 * np.sin(2 * a), zt + (z1 - zt) * (0.55 + 0.38 * np.sin(a))) for a in np.linspace(0, 2 * np.pi, 40)])
    whip = LineString([(s1 - w * (0.06 + 0.25 * x), zt - h * 0.06 + (z1 - zt) * 0.6 * np.sin(np.pi * x * 0.8)) for x in k])
    return [g.buffer(bar / 2, cap_style=2, join_style=1) for g in (left, loop, whip)]


def _crest(kind, x):
    """The crest of iron along a marquise's edge: height (0 to 1) at x metres along it."""
    if kind == "spikes":
        f = (x / 0.25) % 1.0
        return 0.35 + 0.65 * max(0.0, 1.0 - abs(f - 0.5) * 4.0)
    f = (x / 0.6) % 1.0
    return 0.45 + 0.4 * abs(np.sin(np.pi * f)) ** 0.6 + 0.15 * (abs(f - 0.5) < 0.05)


def draw(m, ring, run, u0, u1, e, ground, name, row, corner=(False, False), bays=None):
    """Draw entry `e` over [u0, u1] of facade run `run` of a footprint ring (export.add_building's form), the shop's
    ground at `ground`. `corner`: does the span begin, or end, where another street front of the building meets it.
    `bays`: run -> (number of bays, their width), as the viewer lays out the windows of that run (for `windows`)."""
    v, L, off, tot, rid, front, street = ring[:7]
    nv = len(v)
    ids = sorted((i for i in range(nv) if rid[i] == run and L[i] > 1e-3), key=lambda i: off[i])
    if not ids:
        return False
    run_len = max(off[i] + L[i] for i in ids)
    if corner[0] and u0 - off[ids[0]] < 0.8:              # at a street corner the front runs to the end of the wall
        u0 = 0.0
    if corner[1] and run_len - u1 < 0.8:
        u1 = run_len
    pts = []
    for i in ids:
        a, b = v[i], v[(i + 1) % nv]
        lo, hi = max(u0, off[i]), min(u1, off[i] + L[i])
        if hi - lo < 1e-3:
            continue
        d = (b - a) / L[i]
        if not pts:
            pts.append(a + d * (lo - off[i]))
        pts.append(a + d * (hi - off[i]))
    # round the corner: the street fronts that follow, for `round` metres (`side: both`: either way)
    rnd, before = e.get("round"), 0.0
    after, ahead = [], []                                  # (run, where along it the piece starts, its length): what follows, what goes before
    if rnd and pts:
        side = rnd.get("side") or ("right" if corner[1] and u1 >= run_len - 1e-6 else "left" if corner[0] and u0 <= 1e-6 else None)
        if side in ("right", "both") and u1 >= run_len - 1e-6:
            left = float(rnd.get("width", 4.0))
            k = ids[-1]
            while left > 0.3:
                k = (k + 1) % nv
                if k == ids[0] or L[k] < 1e-3 or not (front[k] and street[k]):
                    break
                take = min(L[k], left)
                pts.append(v[k] + (v[(k + 1) % nv] - v[k]) / L[k] * take)
                after.append((int(rid[k]), float(off[k]), take))
                left -= take
        if side in ("left", "both") and u0 <= 1e-6:
            left = float(rnd.get("width", 4.0))
            k = ids[0]
            while left > 0.3:
                k = (k - 1) % nv
                if k == ids[-1] or L[k] < 1e-3 or not (front[k] and street[k]):
                    break
                take = min(L[k], left)
                b = v[(k + 1) % nv]
                pts.insert(0, b - (b - v[k]) / L[k] * take)
                ahead.insert(0, (int(rid[k]), float(off[k] + L[k] - take), take))
                before += take
                left -= take
    if len(pts) < 2:
        return False
    path = Path(pts)
    if path.L < 1.2:
        return False
    pen = Pen(m, path, ground)
    _front(pen, path, e, name, row, (before, before + (u1 - u0)))
    if e.get("windows") and bays is not None:              # the small awnings over the windows of the floor above
        pieces_, s = [], 0.0
        for r_, a_, t_ in ahead + [(int(run), float(u0), float(u1 - u0))] + after:
            pieces_.append((s, r_, a_, t_))
            s += t_
        _windows(pen, e, pieces_, bays, row)
    DRAWN[str(e["id"])] = DRAWN.get(str(e["id"]), 0) + 1
    n_ = path.normal(path.L / 2)
    AT.append((str(e["id"]), float(path.p[0][0]), float(path.p[0][1]), float(path.p[-1][0]), float(path.p[-1][1]), float(n_[0]), float(n_[1])))
    return True


def _lights(e) -> list[tuple[str, dict]]:
    """The lights of an entry, left to right: (kind, what is said of that one besides what is said of all)."""
    out = []
    for li in e.get("lights") or ["window", "door", "window"]:
        if isinstance(li, dict):
            out.append((li.get("kind", "window"), {q: w for q, w in li.items() if q != "kind"}))
        else:
            out.append((li, {}))
    return out


def _layout(S, lights, pier, door_w, panel_w, wall_w=0.9):
    """(kind, s0, s1, what is said of it) of each light, left to right, piers between them and at either end; a
    `wall` between two cases has no piers of its own."""
    fixed_w = lambda k, o: (float(o["width"]) if "width" in o else door_w if k == "door" else panel_w if k == "panel"
                            else pier if k == "pier" else wall_w if k == "wall" else None)
    n_piers = sum(1 for j in range(len(lights) + 1)
                  if not ((j > 0 and lights[j - 1][0] == "wall") or (j < len(lights) and lights[j][0] == "wall")))
    fixed = sum(fixed_w(k, o) or 0.0 for k, o in lights)
    wins = sum(1 for k, o in lights if fixed_w(k, o) is None)
    free = S - pier * n_piers - fixed
    scale = 1.0
    if wins == 0 or free / max(wins, 1) < 0.7:                  # no room for the windows at their width: everything shrinks
        want = fixed + 0.7 * wins
        scale = max(S - pier * n_piers, 0.3) / max(want, 1e-6)
        free = 0.7 * wins * scale
    win = free / wins if wins else 0.0
    out, s = [], 0.0
    for j, (k, o) in enumerate(lights):
        if k != "wall" and (j == 0 or lights[j - 1][0] != "wall"):
            s += pier
        fw = fixed_w(k, o)
        w = win if fw is None else fw * scale
        out.append((k, s, s + w, o))
        s += w
    return out


def _cases(lay, S):
    """The cases of a front, (s0, s1): one, or one between each `wall`."""
    out, start = [], 0.0
    for k, s0, s1, o in lay:
        if k == "wall":
            if s0 - start > 0.3:
                out.append((start, s0))
            start = s1
    if S - start > 0.3:
        out.append((start, S))
    return out or [(0.0, S)]


def _front(pen: Pen, path: Path, e: dict, name: str, row: int, main=None):
    S = path.L
    main = main or (0.0, S)
    parts = {"all": [(0.0, S)], "front": [main], "round": [r for r in ((0.0, main[0]), (main[1], S)) if r[1] - r[0] > 0.3] or [(0.0, 0.0)]}
    case = e.get("case", "varnished")
    wash = e.get("wash", "walnut")
    joinery = e.get("joinery", wash)
    trim = e.get("trim", joinery)
    laid = "mosaic" if case == "mosaic" else "paint"
    C = pen.paint(wash, laid)
    J = pen.paint(joinery)
    P_ = pen.paint(e.get("pier_wash", wash), laid)
    lit = (row, TIMED_SIGN) if row else (0, 0)
    text = lettering.clean(name or "")
    fas = e.get("fascia", {"deep": 0.55})
    fas = {} if fas in (None, False, "none") else (fas if isinstance(fas, dict) else {"deep": 0.55})
    H = float(e.get("height", CASE_TOP))
    fdeep = float(fas.get("deep", 0.55)) if fas else 0.0
    gtop = H - fdeep - (0.12 if fas else 0.22)                 # the top of the glass
    pier = float(e.get("pier", 0.12 if case == "metal" else 0.24))
    lay = _layout(S, _lights(e), pier, float(e.get("door_width", 1.6)), float(e.get("panel_width", 0.55)), float(e.get("wall_width", 0.9)))
    cases = _cases(lay, S)
    name_on = e.get("name_on", "fascia" if fas else "valance")
    letters = LETTERS[(fas.get("letters") if fas else None) or e.get("letters") or "gilt"]
    say = lambda o, k, dflt=None: o.get(k, e.get(k, dflt))

    # the cases: a board over the wall from the ground to its top, the piers standing out from it, a rail over the lights
    for c0, c1 in cases:
        pen.box(c0, c1, 0.0, H, 0.0, 0.05, C)
        pen.box(c0, c1, gtop, gtop + 0.08, 0.05, 0.11, J)
        if e.get("dado", "panelled") != "none":
            pen.box(c0, c1, 0.0, 0.12, 0.05, 0.13, C)                           # the plinth
    edges = sorted({round(x, 4) for c0, c1 in cases for x in (c0, c1)} | {round(x, 4) for k, s0, s1, o in lay if k != "wall" for x in (s0, s1)})
    inside = lambda x: any(c0 - 1e-3 <= x <= c1 + 1e-3 for c0, c1 in cases)
    taken = [(s0, s1) for k, s0, s1, o in lay]
    for a_, b_ in zip(edges[:-1], edges[1:]):                                   # the piers: what of a case no light takes
        mid = (a_ + b_) / 2
        if b_ - a_ > 0.02 and inside(mid) and not any(s0 - 1e-3 <= mid <= s1 + 1e-3 for s0, s1 in taken):
            pen.box(a_, b_, 0.0, gtop + 0.06, 0.05, 0.12, P_)
    for k, s0, s1, o in lay:
        if k == "wall" and e.get("wall_plinth"):
            pen.box(s0, s1, 0.0, 0.55, 0.0, 0.02, pen.paint(e["wall_plinth"]))
    if case == "mosaic":                                                       # mosaic: a frame of the second wash round each light
        for k, s0, s1, o in lay:
            if k in ("window", "door"):
                hd = say(o, "head", "square") if k == "window" else "square"
                z0 = float(say(o, "dado_height", 0.8)) if k == "window" else 0.0
                pen.shape(_head_poly(hd, s0 - 0.14, s1 + 0.14, max(z0 - 0.1, 0.0), gtop + 0.1).difference(_head_poly(hd, s0, s1, z0, gtop)),
                          0.05, 0.07, pen.paint(trim, "mosaic"))

    for k, s0, s1, o in lay:
        if k == "wall":
            continue
        dado = say(o, "dado", "panelled")
        dz = 0.0 if dado == "none" else float(say(o, "dado_height", 0.8))
        glass_kind = say(o, "glass", "clear")
        G = pen.glass(glass_kind)
        if k == "pier":
            pen.box(s0, s1, 0.0, gtop, 0.05, 0.14, C)
            continue
        if k == "panel":
            p = {**(e.get("panel") or {}), **o}
            pen.box(s0, s1, dz, gtop, 0.05, 0.10, pen.paint(p.get("border", "gilt")))
            pen.box(s0 + 0.06, s1 - 0.06, dz + 0.06, gtop - 0.06, 0.10, 0.11, pen.paint(p.get("wash", "black")))
            if dz:
                pen.box(s0, s1, 0.12, dz, 0.05, 0.09, J)
            continue
        if k == "door":
            dtop = min(2.45, gtop - 0.35)
            mid = (s0 + s1) / 2
            leaves = [(s0, mid), (mid, s1)] if s1 - s0 > 1.25 else [(s0, s1)]
            Jd = pen.paint(o["wash"]) if o.get("wash") else J                   # a door of its own wash (an oak house door in an iron front)
            pen.box(s0, s1, dtop, dtop + 0.08, 0.05, 0.11, Jd)                 # the head of the door frame
            for a, b in leaves:
                pen.box(a, b, 0.0, dtop, 0.05, 0.075, Jd)                       # the leaf
                hd = say(o, "door_head", "square")
                if hd == "square":
                    pen.box(a + 0.09, b - 0.09, 0.55, dtop - 0.12, 0.075, 0.08, G, uv1=lit)
                else:
                    pen.shape(_head_poly(hd, a + 0.09, b - 0.09, 0.55, dtop - 0.12), 0.075, 0.08, G, uv1=lit)
                pen.box(a + 0.09, b - 0.09, 0.12, 0.45, 0.075, 0.09, Jd)        # the kick panel
                if glass_kind == "clear" and say(o, "curtains") == "lace":
                    pen.box(a + 0.1, b - 0.1, 0.58, min(1.4, dtop - 0.35), 0.08, 0.084, pen.glass("lace"))
            if gtop - dtop > 0.3:                                               # the transom over it
                pen.box(s0, s1, dtop + 0.08, gtop, 0.05, 0.055, G, uv1=lit)
                pen.box(mid - 0.03, mid + 0.03, dtop + 0.08, gtop, 0.055, 0.09, J)
            continue
        # a window: the stall riser, the glass, its bars
        if dado == "panelled":
            pen.box(s0, s1, 0.12, dz, 0.05, 0.09, J)
            if s1 - s0 > 0.5:
                pen.box(s0 + 0.1, s1 - 0.1, 0.22, dz - 0.1, 0.09, 0.11, J)      # its raised field
        elif dado == "marble":
            pen.box(s0, s1, 0.12, dz, 0.05, 0.10, pen.paint(say(o, "dado_wash", "red-marble"), "marble"))
        elif dado == "louvred":
            pen.box(s0, s1, 0.12, dz, 0.05, 0.09, pen.paint(joinery, "slats"))
        elif dado == "plain":
            pen.box(s0, s1, 0.12, dz, 0.05, 0.09, pen.paint(say(o, "dado_wash", joinery), laid))
        g0 = dz + (0.05 if dz else 0.15)
        head = say(o, "head", "square")
        h = "square" if head == "tracery" else head
        if h == "square":
            pen.box(s0, s1, g0, gtop, 0.05, 0.055, G, uv1=lit)
        else:
            pen.shape(_head_poly(h, s0, s1, g0, gtop), 0.05, 0.055, G, uv1=lit)
            pen.shape(Polygon([(s0, g0), (s1, g0), (s1, gtop), (s0, gtop)]).difference(_head_poly(h, s0 + 0.05, s1 - 0.05, g0, gtop - 0.05)), 0.055, 0.10, J)
        if head == "tracery":
            for g in _tracery(s0, s1, g0, gtop, 0.06):
                pen.shape(g.intersection(Polygon([(s0, g0), (s1, g0), (s1, gtop), (s0, gtop)])), 0.055, 0.095, J)
        if say(o, "curtains") == "lace" and glass_kind == "clear":
            pen.box(s0 + 0.04, s1 - 0.04, g0 + 0.02, min(g0 + 0.85, gtop - 0.4), 0.058, 0.061, pen.glass("lace"))
        if say(o, "frosted"):
            pen.box(s0 + 0.02, s1 - 0.02, g0 + 0.02, g0 + (gtop - g0) * 0.55, 0.058, 0.061, pen.glass("frosted"))
        if say(o, "etched"):                                                    # an etched border round a large pane
            ring_ = Polygon([(s0 + 0.06, g0 + 0.06), (s1 - 0.06, g0 + 0.06), (s1 - 0.06, gtop - 0.06), (s0 + 0.06, gtop - 0.06)])
            pen.shape(ring_.difference(ring_.buffer(-0.12, join_style=2)), 0.055, 0.058, pen.glass("frosted"))
        if say(o, "transom"):
            zt = gtop - 0.55
            pen.box(s0, s1, zt - 0.04, zt + 0.04, 0.055, 0.10, J)
            n = max(2, int(round((s1 - s0) / 0.45)))
            for q in range(1, n):
                sq = s0 + (s1 - s0) * q / n
                pen.box(sq - 0.02, sq + 0.02, zt, gtop, 0.055, 0.09, J)
        panes = say(o, "panes", "plain")
        if panes == "small":
            nx_ = max(2, int(round((s1 - s0) / 0.42)))
            for q in range(1, nx_):
                sq = s0 + (s1 - s0) * q / nx_
                pen.box(sq - 0.018, sq + 0.018, g0, gtop, 0.055, 0.085, J)
            nz = max(2, int(round((gtop - g0) / 0.5)))
            for q in range(1, nz):
                z = g0 + (gtop - g0) * q / nz
                pen.box(s0, s1, z - 0.018, z + 0.018, 0.055, 0.085, J)
        elif panes == "tall":                                                   # tall lights side by side, one rail across near the top
            nx_ = max(2, int(round((s1 - s0) / 0.55)))
            for q in range(1, nx_):
                sq = s0 + (s1 - s0) * q / nx_
                pen.box(sq - 0.03, sq + 0.03, g0, gtop, 0.055, 0.095, J)
            zr = gtop - min(0.6, (gtop - g0) * 0.28)
            pen.box(s0, s1, zr - 0.03, zr + 0.03, 0.055, 0.095, J)
        elif panes == "mullion" and s1 - s0 > 1.2:
            mid = (s0 + s1) / 2
            pen.box(mid - 0.03, mid + 0.03, g0, gtop, 0.055, 0.10, J)
        if case == "grille":                                                   # upright bars before the glass, a small gilt knob on each
            n = max(3, int((s1 - s0) / 0.12))
            for q in range(1, n):
                sq = s0 + (s1 - s0) * q / n
                pen.box(sq - 0.012, sq + 0.012, g0, gtop - 0.05, 0.10, 0.125, pen.paint("iron"))
                pen.ball(sq, gtop - 0.03, 0.112, 0.028, pen.paint("gilt"))
            pen.box(s0, s1, g0 + 0.05, g0 + 0.09, 0.10, 0.125, pen.paint("iron"))
            pen.box(s0, s1, gtop - 0.16, gtop - 0.12, 0.10, 0.125, pen.paint("iron"))

    # the fascia over each case and its cornice; the name on the longest
    longest = max(cases, key=lambda c: c[1] - c[0])
    for c0, c1 in cases:
        if fas:
            pen.box(c0, c1, H - fdeep, H, 0.05, 0.17, pen.paint(fas.get("wash", wash), laid))
            pen.box(c0 - 0.04, c1 + 0.04, H - 0.02, H + 0.06, 0.05, 0.23, pen.paint(fas.get("cornice", fas.get("wash", wash))))
            if name_on == "fascia" and text and (c0, c1) == longest:
                pen.letters(c0, c1, H - fdeep / 2, 0.175, text, min(0.34, fdeep * 0.62), letters, row)
        else:
            pen.box(c0 - 0.03, c1 + 0.03, H - 0.06, H + 0.04, 0.05, 0.2, C)

    for lp in _list(e.get("lamps")):
        _lamps(pen, lp, lay, S, H, fdeep, gtop, row)

    # the marquise, and the blinds that hang from its edge
    zm = None
    mq = e.get("marquise")
    if mq:
        zm = _marquise(pen, mq, S, H, row)
    bl = e.get("blinds")
    if bl:
        zb = zm if zm is not None else H + 0.15
        reach = float((mq or {}).get("reach", bl.get("reach", 0.9)))
        drop = float(bl.get("drop", 1.0))
        W = pen.paint(bl.get("wash", "crimson"))
        wave = bl.get("edge") == "wave"
        bot = (lambda s: zb - drop + (0.05 * np.sin(s * 2 * np.pi / 0.9) if wave else 0.0))
        for a, b in _spans(bl, lay, S, parts):
            pen.curtain(a, b, reach + 0.02, lambda s: zb, bot, W)
            if bl.get("line"):
                pen.curtain(a, b, reach + 0.026, lambda s: bot(s) + 0.17, lambda s: bot(s) + 0.11, pen.paint(bl["line"]), both=False)
            if name_on == "blinds" and text:
                pen.letters(a, b, zb - drop * 0.48, reach + 0.03, text, min(0.3, drop * 0.38), LETTERS[bl.get("letters", "gilt")], row)
    aws = _list(e.get("awning"))
    named = next((k for k, aw in enumerate(aws) if aw.get("name")), 0)       # the name goes on the valance of the first, or of the one that says so
    for k, aw in enumerate(aws):
        _awning(pen, aw, lay, S, H, zm, text if name_on == "valance" and k == named else "", row, parts)

    # what stands out from the wall: a lettered board, a sign on a bracket, the name painted high up
    bd = e.get("board")
    if bd:
        zc = float(bd.get("z", H - fdeep / 2 if fas else H + 0.3))
        hh = float(bd.get("height", 0.45))
        for a, b in _spans(bd, lay, S, parts):
            pen.box(a + 0.1, b - 0.1, zc - hh / 2, zc + hh / 2, 0.17, 0.22, pen.paint(bd.get("border", "dark-red")))
            pen.box(a + 0.16, b - 0.16, zc - hh / 2 + 0.05, zc + hh / 2 - 0.05, 0.22, 0.225, pen.paint(bd.get("wash", "taupe")))
            if text:
                pen.letters(a + 0.1, b - 0.1, zc, 0.23, text, min(0.26, hh * 0.55), LETTERS[bd.get("letters", "red")], row)
    for sg in _list(e.get("sign")):
        _sign(pen, sg, S, H)
    wn = e.get("wall_name")
    if wn and text:
        for a, b in _spans(wn, lay, S, parts):
            pen.letters(a, b, float(wn.get("z", 7.0)), 0.03, text, float(wn.get("cap", 0.5)), LETTERS[wn.get("letters", "dark")], row, least=0.12)
    for t in _list(e.get("terrace")):
        if isinstance(t, dict) and t.get("kind") == "enclosed":
            _enclosed(pen, t, S, H, row, _spans(t, lay, S, parts)[0])


def _spans(o, lay, S, parts=None):
    """Where a thing goes: one to a light (`per: light`), or over the whole front, its return round the corner (`on:
    front`, `on: round`, `on: all`), a share of that (`span: [a, b]`)."""
    if o.get("per") == "light":
        return [(s0 - 0.08, s1 + 0.08) for k, s0, s1, *_ in lay if k in ("window", "door")]
    out = []
    for r0, r1 in (parts or {}).get(o.get("on", "all"), [(0.0, S)]):
        a, b = o.get("span", [0.0, 1.0])
        if r1 - r0 > 0.3:
            out.append((r0 + a * (r1 - r0), r0 + b * (r1 - r0)))
    return out or [(0.0, S)]


def _lamps(pen, lp, lay, S, H, fdeep, gtop, row):
    kind, at = lp.get("kind", "globe"), lp.get("at", "piers")
    z = float(lp.get("z", gtop - 0.25 if at == "transom" else H + 0.3 if at == "fascia" else 2.6))
    if at == "piers":
        ss = [(lay[k - 1][2] + lay[k][1]) / 2 for k in range(1, len(lay)) if lay[k][0] != "wall" and lay[k - 1][0] != "wall"] or [S / 2]
    elif at == "ends":
        ss = [0.2, S - 0.2]
    elif at == "transom":
        ss = []
        for k, s0, s1, *_ in lay:
            if k == "window":
                n = int(lp.get("n", 3))
                ss += [s0 + (s1 - s0) * (q + 0.5) / n for q in range(n)]
    else:
        n = int(lp.get("n", max(2, int(S / 2.5))))
        ss = [S * (q + 0.5) / n for q in range(n)]
    out = 0.12 if at == "transom" else float(lp.get("out", 0.4))      # transom lamps hang just behind the glass: drawn on it
    lamp_glass = pen.glass("clear")
    for s in ss:
        if at != "transom":                                                   # the bracket
            pen.box(s - 0.02, s + 0.02, z + 0.12, z + 0.16, 0.05, out, pen.paint("iron"), bottom=True)
            if kind == "swan":
                pen.box(s - 0.02, s + 0.02, z + 0.02, z + 0.16, out - 0.04, out, pen.paint("iron"), bottom=True)
        if kind in ("globe", "swan"):
            pen.ball(s, z, out, 0.13, pen.glass("frosted"), uv1=(row, TIMED_SIGN) if row else (0, 0))
        elif kind == "drum":
            pen.ball(s, z, out, float(lp.get("size", 0.15)), pen.glass("frosted"), flat=0.3, uv1=(row, TIMED_SIGN) if row else (0, 0))
        elif kind == "ball":
            pen.ball(s, z, out, 0.11, pen.paint(lp.get("wash", "anthracite")))
        elif kind == "lantern":
            pen.box(s - 0.12, s + 0.12, z - 0.2, z + 0.12, out - 0.12, out + 0.12, lamp_glass, uv1=(row, TIMED_SIGN) if row else (0, 0))
            pen.box(s - 0.15, s + 0.15, z + 0.12, z + 0.17, out - 0.15, out + 0.15, pen.paint("iron"), bottom=True)
            pen.box(s - 0.08, s + 0.08, z - 0.26, z - 0.2, out - 0.08, out + 0.08, pen.paint("iron"), bottom=True)
            for ds in (-0.12, 0.12):
                pen.box(s + ds - 0.015, s + ds + 0.015, z - 0.2, z + 0.12, out - 0.135, out - 0.105, pen.paint("iron"))
                pen.box(s + ds - 0.015, s + ds + 0.015, z - 0.2, z + 0.12, out + 0.105, out + 0.135, pen.paint("iron"))


def _marquise(pen, mq, S, H, row):
    """A canopy of iron and glass over the whole front: its slab, the brackets under it, the crest on its edge. Returns
    the height of its edge, where blinds hang."""
    z = float(mq.get("z", H + 0.12))
    reach = float(mq.get("reach", 1.0))
    I = pen.paint(mq.get("wash", "iron"))
    roof = mq.get("roof", "flat")
    if roof == "pitched":
        rise = float(mq.get("rise", 0.6))
        pen.sheet(0.0, S, [(0.05, z + rise), (reach, z)], pen.glass(mq.get("glass", "clear")) if mq.get("glazed", True) else I)
        n = max(2, int(S / 1.2))
        for q in range(n + 1):
            s = min(max(S * q / n, 0.03), S - 0.03)
            pen.sheet(s - 0.025, s + 0.025, [(0.05, z + rise + 0.05), (reach, z + 0.05)], I)
            if q % 2 == 0:                                                    # tie rods up to the wall
                pen.sheet(s - 0.01, s + 0.01, [(reach - 0.05, z + 0.05), (0.05, z + rise + 0.9)], I)
        pen.box(0.0, S, z - 0.1, z + 0.02, reach - 0.06, reach + 0.02, I)
    else:
        pen.box(0.0, S, z, z + 0.09, 0.05, reach, I, bottom=True)
        if roof == "scallops":                                                # a row of small glass hoods
            n = max(2, int(round(S / 0.55)))
            w = S / n
            for q in range(n):
                s0, s1 = q * w + 0.02, (q + 1) * w - 0.02
                arc = [(0.06 + (reach - 0.12) * 0.5 * (1 - np.cos(a)), z + 0.09 + 0.16 * np.sin(a)) for a in np.linspace(0, np.pi, 7)]
                pen.sheet(s0, s1, arc, pen.glass("frosted"), both=False)
                mid, hw = (s0 + s1) / 2, (s1 - s0) / 2                        # its face to the street: a half round
                pen.curtain(s0, s1, reach - 0.06, lambda s, mid=mid, hw=hw: z + 0.09 + 0.16 * np.sqrt(max(0.0, 1 - ((s - mid) / hw) ** 2)),
                            lambda s: z + 0.09, pen.glass("frosted"), step=0.04, both=False)
    crest = mq.get("crest", "scrolls")
    if crest != "none":
        ch = float(mq.get("crest_height", 0.35))
        zc = z + (0.02 if roof == "pitched" else 0.09)
        pen.curtain(0.0, S, reach - 0.02, lambda s: zc + ch * _crest(crest, s), lambda s: zc, I)
    for s in np.linspace(0.25, S - 0.25, max(2, int(S / 2.2) + 1)):           # the brackets under it: an iron quarter
        pen.sheet(s - 0.02, s + 0.02, [(0.05, z - 0.65), (reach * 0.55, z - 0.04)], I)
    if mq.get("festoon"):
        n = max(2, int(S / 0.45))
        for q in range(n):                                                    # each bulb on a short drop under the edge
            sq = S * (q + 0.5) / n
            pen.box(sq - 0.006, sq + 0.006, z - 0.2, z - 0.02, reach - 0.04, reach - 0.028, I)
            pen.ball(sq, z - 0.25, reach - 0.034, 0.06, pen.glass("frosted"), uv1=(row, TIMED_SIGN) if row else (0, 0))
    return z


def _awning(pen, aw, lay, S, H, zm, text, row, parts=None):
    """A canvas blind on arms: from its roller over the fascia down and out over the pavement, its valance hanging from
    the outer edge, straight or scalloped, the cheeks at its ends."""
    reach = float(aw.get("reach", 1.8))
    zt = float(aw.get("z", (zm + 0.1) if zm is not None else H + 0.12))
    fall = float(aw.get("fall", 0.32)) * reach
    zo = zt - fall
    val = float(aw.get("valance_depth", 0.3))
    W = pen.paint(aw.get("wash", "crimson"))
    V = pen.paint(aw.get("valance_wash", aw.get("wash", "crimson")))
    stripes = aw.get("stripes")
    scal = aw.get("valance", "straight") == "scalloped"
    timed = (row, TIMED_OUT) if row else (0, 0)
    for a, b in _spans(aw, lay, S, parts):
        a, b = max(a, 0.02), min(b, S - 0.02)
        if b - a < 0.6:
            continue
        pen.box(a, b, zt - 0.02, zt + 0.14, 0.05, 0.2, pen.paint("iron" if aw.get("box_wash") is None else aw["box_wash"]))   # the roller's box
        if aw.get("roof"):                                 # a deep shelter: a dark roof on a frame, the canvas only its outer edge
            R = pen.paint(aw["roof"])
            canvas = min(float(aw.get("canvas", 1.0)), reach - 0.3)
            dr = reach - canvas
            zr = zt - 0.05 * dr
            pen.sheet(a, b, [(0.15, zt), (dr, zr)], R, uv1=timed)
            pen.sheet(a, b, [(dr, zr), (reach, zo)], W, uv1=timed)
            F_ = pen.paint(aw.get("frame", aw["roof"]))                                                    # the frame stays when the roof is drawn in
            pen.box(a, b, zr - 0.12, zr + 0.03, dr - 0.06, dr + 0.06, F_, bottom=True)                      # its front beam
            n_ = max(2, int(round((b - a) / 1.5)))
            for q in range(n_ + 1):                                                                       # its rafters, wall to beam
                sq = min(max(a + (b - a) * q / n_, a + 0.03), b - 0.03)
                pen.sheet(sq - 0.03, sq + 0.03, [(0.15, zt - 0.1), (dr, zr - 0.1)], F_)
        elif stripes:
            n = max(2, int(round((b - a) / 0.32)))
            for q in range(n):
                pen.sheet(a + (b - a) * q / n, a + (b - a) * (q + 1) / n, [(0.15, zt), (reach, zo)], W if q % 2 == 0 else pen.paint(stripes), uv1=timed)
        else:
            pen.sheet(a, b, [(0.15, zt), (reach, zo)], W, uv1=timed)
        bot = (lambda s, a=a: zo - val + (0.07 * (1.0 - abs(np.sin(np.pi * (s - a) / 0.42))) if scal else 0.0))
        pen.curtain(a, b, reach, lambda s: zo, bot, V, step=0.05 if scal else 0.5, uv1=timed)
        if aw.get("edge"):
            pen.curtain(a, b, reach + 0.004, lambda s, bot=bot: bot(s) + 0.035, bot, pen.paint(aw["edge"]), step=0.05 if scal else 0.5, uv1=timed, both=False)
        if aw.get("cheeks"):
            for s in (a, b):
                t = np.array([*pen.path.t[pen.path.seg(min(max(s, a + 1e-3), b - 1e-3))], 0.0])
                k = pen.path.seg(min(max(s, a + 1e-3), b - 1e-3))
                P = lambda d, z: (*(pen.path.p[k] + pen.path.t[k] * (s - pen.path.S[k]) + pen.path.n[k] * d), pen.z + z)
                pen.quad(P(0.15, zt), P(reach, zo), P(reach, zo - val * 0.6), P(0.15, zo - val * 0.6 + 0.3), W, t, None, timed)
                pen.quad(P(0.15, zt), P(reach, zo), P(reach, zo - val * 0.6), P(0.15, zo - val * 0.6 + 0.3), W, -t, None, timed)
        for s in ([] if aw.get("roof") else [a + 0.3, b - 0.3] if b - a > 1.6 else [(a + b) / 2]):     # the arms under it (a roof's frame has none)
            pen.sheet(s - 0.015, s + 0.015, [(0.08, zt - 0.9), (reach - 0.05, zo - 0.03)], pen.paint("iron"), uv1=timed)
        if text:                                           # on the longest straight stretch of it: letters do not turn a corner
            st = pen.path.stations(a, b)
            la, lb = max(zip(st[:-1], st[1:]), key=lambda q: q[1] - q[0])
            pen.letters(la, lb, zo - val / 2 + (0.03 if scal else 0.0), reach + 0.012, text, min(0.2, val * 0.62),
                        LETTERS[aw.get("letters", "pale")], row, uv1=timed, least=0.08)


def _windows(pen, e, pieces_, bays, row):
    """Small awnings over the windows of the floor above the front: one over the middle of each bay the viewer lays out
    there (export._bays, look.ts), on each wall the front runs along, a sloping canvas with closed cheeks."""
    timed = (row, TIMED_OUT) if row else (0, 0)
    for wa in _list(e.get("windows")):
        W = pen.paint(wa.get("wash", "red"))
        reach, drop = float(wa.get("reach", 0.6)), float(wa.get("drop", 0.45))
        zt, half = float(wa.get("z", GROUND_FLOOR + 2.55)), float(wa.get("width", 1.2)) / 2
        val = float(wa.get("valance_depth", 0.12))
        done = set()
        for s0, r_, a_, t_ in pieces_:
            nb, w = bays(r_)
            for j in range(nb):
                uc = 0.55 + (j + 0.5) * w                     # look.ts: the bays' margin is 0.55 m
                if not (a_ + half - 0.05 <= uc <= a_ + t_ - half + 0.05) or (r_, j) in done:
                    continue
                done.add((r_, j))
                s = s0 + uc - a_
                lo, hi = max(s - half, 0.02), min(s + half, pen.path.L - 0.02)
                pen.box(lo - 0.03, hi + 0.03, zt - 0.02, zt + 0.08, 0.02, 0.12, pen.paint("iron"))     # its box on the wall
                pen.sheet(lo, hi, [(0.06, zt), (reach, zt - drop)], W, uv1=timed)
                pen.curtain(lo, hi, reach, lambda s_: zt - drop, lambda s_: zt - drop - val, W, step=0.5, uv1=timed)
                for sc in (lo, hi):                           # its cheeks
                    k = pen.path.seg(min(max(sc, lo + 1e-3), hi - 1e-3))
                    t = np.array([*pen.path.t[k], 0.0])
                    P = lambda d, z: (*(pen.path.p[k] + pen.path.t[k] * (sc - pen.path.S[k]) + pen.path.n[k] * d), pen.z + z)
                    for o_ in (t, -t):
                        pen.quad(P(0.06, zt), P(reach, zt - drop), P(reach, zt - drop - val), P(0.06, zt - drop - val), W, o_, None, timed)


def _sign(pen, sg, S, H):
    """A plain sign standing out from the wall on a bracket: a board, a box, an arrow, a lantern."""
    kind = sg.get("kind", "board")
    s = {"left": 0.35, "right": S - 0.35, "middle": S / 2}.get(sg.get("at", "left"), 0.35)
    z = float(sg.get("z", H + 1.2))
    w, h = sg.get("size", [0.7, 0.5])
    W = pen.paint(sg.get("wash", "cream"))
    I = pen.paint("iron")
    k = pen.path.seg(s)
    if kind == "lantern":
        pen.sheet(s - 0.02, s + 0.02, [(0.05, z + h + 0.15), (0.35 + w, z + h + 0.15)], I)
        pen.box(s - 0.16, s + 0.16, z, z + h * 0.7, 0.35 + w / 2 - 0.16, 0.35 + w / 2 + 0.16, pen.glass("clear"))
        pen.box(s - 0.2, s + 0.2, z + h * 0.7, z + h * 0.78, 0.35 + w / 2 - 0.2, 0.35 + w / 2 + 0.2, I, bottom=True)
        pen.box(s - 0.025, s + 0.025, z + h * 0.78, z + h, 0.35 + w / 2 - 0.25, 0.35 + w / 2 + 0.25, W)
        return
    d0, d1 = 0.3, 0.3 + w
    pen.sheet(s - 0.015, s + 0.015, [(0.05, z + h + 0.12), (d1, z + h + 0.12)], I)      # the bracket
    if kind == "arrow":
        prof = Polygon([(d0, z), (d1 - 0.25, z), (d1, z + h / 2), (d1 - 0.25, z + h), (d0, z + h)])
    else:
        prof = Polygon([(d0, z), (d1, z), (d1, z + h), (d0, z + h)])
    th = 0.16 if kind in ("box", "arrow") else 0.05
    # an upright outline across the wall: drawn in a frame turned a quarter
    t, n = pen.path.t[k], pen.path.n[k]
    base = pen.path.p[k] + t * (s - pen.path.S[k])
    from .export import _triangulate
    verts, tri = _triangulate(prof)
    tri = np.asarray(tri).reshape(-1, 3)
    for side in (-1, 1):
        P = [(base[0] + n[0] * dd + t[0] * side * th / 2, base[1] + n[1] * dd + t[1] * side * th / 2, pen.z + zz) for dd, zz in verts]
        A, B, Cc = (np.array(P[i]) for i in tri[0])
        order = tri if np.cross(B - A, Cc - A) @ np.array([t[0] * side, t[1] * side, 0]) > 0 else tri[:, ::-1]
        pen.m.add(P, (t[0] * side, t[1] * side, 0.0), W, np.zeros((len(P), 2)), (0, 0), order.ravel())
    c = np.asarray(orient(prof, 1.0).exterior.coords)
    Pq = lambda dd, zz, sd: (base[0] + n[0] * dd + t[0] * sd * th / 2, base[1] + n[1] * dd + t[1] * sd * th / 2, pen.z + zz)
    for (da, za), (db, zb) in zip(c[:-1], c[1:]):
        o2 = np.array([zb - za, -(db - da)])
        pen.quad(Pq(da, za, -1), Pq(db, zb, -1), Pq(db, zb, 1), Pq(da, za, 1), W, (n[0] * o2[0], n[1] * o2[0], o2[1]))


def _enclosed(pen, t, S, H, row, span=None):
    """A glazed terrace closed on the pavement: posts, glass, a low panel under it, a flat roof; the walker goes round it."""
    from .export import _room
    depth = float(t.get("depth", 2.4))
    mid = pen.path.at(pen.path.L / 2)
    nn = pen.path.normal(pen.path.L / 2)
    depth = max(0.8, min(depth, _room(mid, nn, depth)))
    W = pen.paint(t.get("wash", "navy"))
    zr = float(t.get("height", 2.6))
    lit = (row, TIMED_SIGN) if row else (0, 0)
    a, b = (span[0] + 0.05, span[1] - 0.05) if span else (0.05, S - 0.05)
    pen.box(a, b, zr, zr + 0.18, 0.05, depth + 0.08, W, bottom=True)                    # the roof
    pen.box(a, b, 0.0, 0.45, depth - 0.06, depth, W)                                     # the low panel along the front
    pen.box(a, b, 0.45, zr, depth - 0.04, depth - 0.035, pen.glass("clear"), ends=False, uv1=lit)
    n = max(2, int(round((b - a) / float(t.get("bay", 1.3)))))
    for q in range(n + 1):
        s = a + (b - a) * q / n
        pen.box(max(s - 0.04, a), min(s + 0.04, b), 0.0, zr, depth - 0.07, depth + 0.01, W)
    for s, sg in ((a, 1), (b, -1)):                                                      # its two ends
        lo, hi = (s, s + 0.06) if sg > 0 else (s - 0.06, s)
        pen.box(lo, hi, 0.0, 0.45, 0.05, depth, W)
        pen.box(lo, hi, 0.45, zr, 0.05, 0.12, W)
        pen.box(lo + 0.02, hi - 0.02, 0.45, zr, 0.12, depth - 0.06, pen.glass("clear"), uv1=lit)
    ring = [pen.path.at(s, 0.0) for s in pen.path.stations(a, b)] + [pen.path.at(s, depth + 0.05) for s in reversed(pen.path.stations(a, b))]
    SOLIDS.append(Polygon(ring).buffer(0))


# ---------------------------------------------------------------- after the export: what was drawn

def run() -> dict:
    """Which listed fronts lie in the area, which were drawn, and which were not and why: out/shopfronts_stats.json."""
    import shapely
    from . import shops
    from .common import INTERIM
    from .test_area import OUT_FILE
    rows = config()
    placed = json.loads((INTERIM / "shops_placed.json").read_text()) if (INTERIM / "shops_placed.json").exists() else {}
    drawn = {k: v for k, v in (placed.get("hand_fronts") or {}).items() if v}
    sh = shops.load()
    have = set(handle(t, n) for t, n in zip(sh.osm_type, sh.osm_id))
    outline = shapely.union_all([shapely.geometry.shape(f["geometry"]) for f in json.loads(OUT_FILE.read_text())["features"]]) if OUT_FILE.exists() else None
    here, lost, not_drawn, untied = [], [], [], []
    for e in rows:
        x, y = e["at"] if e.get("at") else (None, None)       # the outline is in lon, lat (CRS84)
        inside = outline is not None and x is not None and outline.contains(shapely.Point(x, y))
        if not inside and str(e["id"]) not in drawn:
            continue                                      # another area's front
        here.append(str(e["id"]))
        if not e.get("shop") and not e.get("wall") and not e.get("with"):
            untied.append(str(e["id"]))
        elif not e.get("shop"):
            if str(e["id"]) not in drawn:
                not_drawn.append(str(e["id"]))
        elif str(e["shop"]) not in have:
            lost.append(str(e["id"]))
        elif str(e["id"]) not in drawn:
            not_drawn.append(str(e["id"]))
    issues.clear("shopfronts")
    if lost:
        issues.found("shopfront_without_its_shop", f"{len(lost)} front(s) of {FILE.name} name a place the shops step does not have: " + ", ".join(lost[:8]),
                     step="shopfronts", n=len(lost), todo="check the OpenStreetMap id in the entry against interim/shops.gpkg")
    why = {}
    for k, w in placed.get("hand_missed") or []:
        why.setdefault(k, w)
    if not_drawn:
        issues.found("shopfront_not_drawn", f"{len(not_drawn)} front(s) of {FILE.name} found their place but no front to stand on: "
                     + ", ".join(f"{k} ({why.get(k, 'no building within 8 m')})" for k in not_drawn[:8]), step="shopfronts", n=len(not_drawn),
                     todo="look at the place in the viewer")
    if untied:
        issues.found("shopfront_untied", f"{len(untied)} front(s) of {FILE.name} are described but tied to no place yet (which row of the shops "
                     "is behind the front was not established): " + ", ".join(untied[:8]), step="shopfronts", n=len(untied))
    out = {"listed": len(rows), "here": len(here), "drawn": sorted(drawn), "lost": lost, "not_drawn": not_drawn, "untied": untied,
           "why_not_drawn": {k: why.get(k, "no building within 8 m") for k in not_drawn},
           "at": {a[0]: a[1:] for a in placed.get("hand_at") or []}}
    STATS.write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    s = run()
    print(f"{len(s['drawn'])} front(s) drawn by hand of {s['here']} listed in the area ({s['listed']} in {FILE.name})")
    for k in ("drawn", "lost", "not_drawn", "untied"):
        if s[k]:
            print(f"  {k}: {', '.join(s[k])}")
