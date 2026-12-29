"""Boats: what lies moored on the water.

Nothing surveys a boat: the LiDAR's returns on the water are thrown out with the water, and a boat is not there
the next day. What the maps do say is where boats lie: OpenStreetMap maps each port of the river as a ground
(`leisure=marina`, `mooring=*`: Port des Célestins, Port Henri-IV, the Bassin de l'Arsenal) and, in a marina, each
floating pier (`man_made=pier`). So the boats are set out by rule, where the maps say boats are, and every one is
a plain stand-in:

  a floating pier     its planks on the water, and a pleasure boat along each side of it more often than not: a
                      cabin cruiser, or a sailing boat with its mast up and its sail furled.
  a river port        along its water's edge, barges of the canals' gauge (30 to 38.5 m by 5.05) lying alongside
                      the quay, with gaps between them; none under a bridge.
  barques             small rowing boats, tied to the quay in a gap between two barges, at the foot of a stairway
                      of the lower quays that comes down by the water (stairs.py), and here and there along the
                      quay of a marina.

Each lies at its place by lot drawn from the OpenStreetMap id of its port or pier (so it stays where it is from
one run to the next), and only where its whole hull is on the water and clear of the others. What is by rule and
not surveyed: every boat, its size and its colours. No boat carries a name, and none is a likeness of one.

Writes interim/boats.json (Lambert-93; `level` the water's altitude). The export draws each in its cell. Nothing
of them is a wall: the water is closed to the walker already.

  AREA=<name> uv run python -m pipeline.boats
"""
from __future__ import annotations

import json
import zlib

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points

from . import grid, issues, osm
from .common import INTERIM

RESULT, STATS = INTERIM / "boats.json", INTERIM / "boats_stats.json"
RUBBER, METAL, WOOD, GREEN, PALE, RED, PAINT, YELLOW = 28, 40, 80, 103, 120, 160, 186, 200   # COLOR_0 alpha of class 6 (export.CLASS_6)
BIG = 2000.0            # m2: boats lie on a stretch of water this large (a river, a basin), not on a fountain
PIER_W = 1.2            # m: a floating pier
OFF_QUAY, OFF_PIER = 1.0, 0.6   # m of water between a hull and the quay, and a pier
BRIDGE = 10.0           # m: no barge lies this close to a bridge
MIN_EDGE = 26.0         # m: the shortest stretch of quay a barge lies along


def load() -> list[dict]:
    return json.loads(RESULT.read_text()) if RESULT.exists() else []


def _unit(v):
    return v / max(float(np.hypot(*v)), 1e-9)


def hull(o) -> Polygon:
    """The plan of a boat (Lambert-93): pointed at the bow (towards u), square or round at the stern."""
    c, u, L, B = np.array(o["c"]), np.array(o["u"]), float(o["len"]), float(o["beam"])
    v = np.array([-u[1], u[0]])
    if o["kind"] == "peniche":                             # a barge: full almost to the ends, a blunt round bow
        pts = [(-0.5, 0.42), (-0.47, 0.5), (0.40, 0.5), (0.46, 0.40), (0.5, 0.18), (0.5, -0.18), (0.46, -0.40), (0.40, -0.5), (-0.47, -0.5), (-0.5, -0.42)]
    elif o["kind"] == "barque":                            # a rowing boat: widest a little aft of the middle, a small transom
        pts = [(-0.5, 0.34), (-0.25, 0.48), (0.05, 0.5), (0.32, 0.36), (0.5, 0.0), (0.32, -0.36), (0.05, -0.5), (-0.25, -0.48), (-0.5, -0.34)]
    else:                                                  # a cruiser, a sailing boat
        pts = [(-0.5, 0.40), (-0.30, 0.5), (0.08, 0.48), (0.34, 0.30), (0.5, 0.0), (0.34, -0.30), (0.08, -0.48), (-0.30, -0.5), (-0.5, -0.40)]
    return Polygon([c + u * a * L + v * b * B for a, b in pts])


def run() -> list[dict]:
    from . import bridges, stairs, water
    big = [(water.shape(o), float(o["level"])) for o in water.load() if o["area_m2"] >= BIG]
    out: list[dict] = []
    counts: dict = {}
    if big:
        wet = shapely.union_all([p for p, _ in big])
        inner = wet.buffer(-0.3)
        ground = grid.build_area()
        level = lambda q: next((lv for p, lv in big if p.buffer(1.0).contains(Point(*q))), big[0][1])
        decks = shapely.union_all([Polygon(b["ring"]).buffer(0) for b in bridges.load()] or [Polygon()]).buffer(BRIDGE)
        taken: list[Polygon] = []

        def place(o) -> bool:
            g = hull(o)
            if not inner.contains(g) or not ground.contains(Point(*o["c"])) or any(g.distance(t) < 0.5 for t in taken):
                return False
            if o["kind"] == "peniche" and g.intersects(decks):
                return False
            taken.append(g)
            out.append({**o, "c": [round(float(o["c"][0]), 2), round(float(o["c"][1]), 2)], "u": [round(float(o["u"][0]), 4), round(float(o["u"][1]), 4)],
                        "len": round(float(o["len"]), 1), "beam": round(float(o["beam"]), 2), "level": round(level(o["c"]), 2)})
            counts[o["kind"]] = counts.get(o["kind"], 0) + 1
            return True

        # ---- the floating piers of a marina, and a boat along each side
        piers = osm.ways(lambda t: t.get("man_made") == "pier")
        for geom, wid in zip(piers.geometry, piers.osm_id):
            c = np.asarray(geom.coords)[:, :2]
            if len(c) != 2 or not geom.intersects(wet) or not ground.contains(Point(*c.mean(axis=0))):
                continue
            a, b = (c[0], c[1]) if wet.boundary.distance(Point(*c[0])) < wet.boundary.distance(Point(*c[1])) else (c[1], c[0])   # a: the end at the quay
            u, L = _unit(b - a), float(np.hypot(*(b - a)))
            v = np.array([-u[1], u[0]])
            out.append({"kind": "pier", "c": [round(float(v_), 2) for v_ in (a + b) / 2], "u": [round(float(u[0]), 4), round(float(u[1]), 4)], "len": round(L, 1),
                        "beam": PIER_W, "h": [wid & 255, (wid >> 8) & 255], "level": round(level((a + b) / 2), 2)})
            counts["pier"] = counts.get("pier", 0) + 1
            taken.append(LineString([a, b]).buffer(PIER_W / 2, cap_style="flat"))
            for side in (1, -1):
                h = zlib.crc32(f"pier{wid}/{side}".encode())
                if h % 100 >= 78:
                    continue
                kind = "sail" if (h >> 8) % 5 < 2 else "cruiser"
                ln = float(np.clip(L - 0.5 + ((h >> 12) % 40) / 10.0, 6.5, 12.5))
                beam = ln * (0.28 if kind == "sail" else 0.32)
                bow_out = (h >> 20) % 3 == 0
                for try_ in range(3):                      # a shorter boat where the first does not fit beside its neighbour
                    cc = a + u * (ln / 2 + 0.8) + v * side * (PIER_W / 2 + OFF_PIER + beam / 2)
                    if place({"kind": kind, "c": cc, "u": u if bow_out else -u, "len": ln, "beam": beam, "h": [h & 255, (h >> 8) & 255]}):
                        break
                    ln, beam = ln * 0.82, beam * 0.82

        # ---- the ports of the river: barges alongside the quay, and a barque in a gap
        ports = osm.ways(lambda t: t.get("leisure") == "marina" or bool(t.get("mooring")))
        seen = Polygon()
        for geom, wid, closed in zip(ports.geometry, ports.osm_id, ports.closed):
            if not closed or len(geom.coords) < 4:
                continue
            port = Polygon(geom.coords).buffer(0)
            basin = port.intersection(wet).area > 0.9 * port.area          # a basin of its own: its boats lie at its piers
            edge = wet.boundary.intersection(port.buffer(3.0)).difference(seen.buffer(1.0))
            seen = shapely.union_all([seen, port])
            for ln_ in getattr(shapely.line_merge(edge), "geoms", [shapely.line_merge(edge)]):
                if ln_.geom_type != "LineString" or ln_.length < (12.0 if basin else MIN_EDGE):
                    continue
                ln_ = ln_.simplify(1.0)
                h = zlib.crc32(f"port{wid}/{round(ln_.length)}".encode())
                s = 4.0 + (h % 60) / 10.0
                k = 0
                while s < ln_.length - 4.0:
                    hh = zlib.crc32(f"port{wid}/{round(ln_.length)}/{k}".encode())
                    k += 1
                    L = 4.2 if basin or hh % 100 < 22 else float(30.0 + (hh >> 8) % 9) if (hh >> 8) % 4 else 38.5
                    if s + L > ln_.length - 2.0:
                        L = 4.2
                    kind, beam = ("barque", 1.45) if L < 5 else ("peniche", 5.05)
                    p0, p1 = np.array(ln_.interpolate(s).coords[0][:2]), np.array(ln_.interpolate(s + L).coords[0][:2])
                    u = _unit(p1 - p0)
                    v = np.array([-u[1], u[0]])
                    mid = (p0 + p1) / 2
                    if not wet.contains(Point(*(mid + v * 3.0))):
                        v = -v
                    off = (0.4 if kind == "barque" else OFF_QUAY) + beam / 2
                    ok = False
                    if (hh >> 4) % 100 < (14 if basin else 62 if kind == "peniche" else 45):                  # more quay than boats
                        for more in (0.0, 0.8, 1.8):                             # a little further out where the edge is not straight
                            if place({"kind": kind, "c": mid + v * (off + more), "u": u if (hh >> 16) % 2 else -u, "len": L, "beam": beam, "h": [hh & 255, (hh >> 8) & 255]}):
                                ok = True
                                break
                    s += (L + 3.0 + (hh >> 20) % 14) if ok else (9.0 + (hh >> 20) % 12)

        # ---- a barque at the foot of a stairway that comes down by the water
        for r in stairs.load():
            sh = stairs.shape(r)
            g_ = sh["seg"][-1]
            foot = g_["p"] + g_["u"] * g_["len"]
            if wet.distance(Point(*foot)) > 6.0:
                continue
            hh = zlib.crc32(f"stairs{r['id']}".encode())
            near = nearest_points(wet.boundary, Point(*foot))[0]
            q = np.array(near.coords[0][:2])
            n = _unit(q - foot) if np.hypot(*(q - foot)) > 0.2 else g_["u"]
            if not wet.contains(Point(*(q + n * 2.0))):
                continue
            u = np.array([-n[1], n[0]]) * (1 if hh % 2 else -1)
            for along in (2.5, -2.5, 5.5, -5.5):
                if place({"kind": "barque", "c": q + n * (0.4 + 1.45 / 2) + u * along, "u": u, "len": 4.2, "beam": 1.45, "h": [hh & 255, (hh >> 8) & 255]}):
                    break
    text = json.dumps(out)
    if not RESULT.exists() or RESULT.read_text() != text:  # the export is made again only when a boat changed
        RESULT.write_text(text)
    text = json.dumps({"boats": counts})
    if not STATS.exists() or STATS.read_text() != text:
        STATS.write_text(text)
    issues.clear("boats")
    return out


# ---------------------------------------------------------------- the boats

def add(m, o, z):
    """Draw one boat, or a pier, on water at altitude z (export.Mesh). Its frame: u towards the bow, v to port."""
    from .export import _rect, add_prism, add_slab
    c, u, h, L, B = np.array(o["c"]), np.array(o["u"]), o["h"], float(o["len"]), float(o["beam"])
    v = np.array([-u[1], u[0]])
    col = lambda mat, d=0: (6, h[0], (h[1] + d) % 256, mat)
    at = lambda a, b_=0.0: c + u * a + v * b_
    box = lambda a, b_, la, lb, z0, z1, mat, d=0, bottom=False: add_slab(m, _rect(at(a, b_), u, v, la, lb), z + z0, z + z1, col(mat, d), bottom=bottom)
    k = o["kind"]
    shell = hull(o)
    if k == "pier":                                        # planks on floats, a post at the outer end
        box(0, 0, L, B, 0.05, 0.42, WOOD)
        for b_ in (-B / 2 + 0.08, B / 2 - 0.08):
            add_prism(m, *at(L / 2 - 0.15, b_), 0.06, z - 0.3, z + 1.25, 6, col(METAL))
        return
    if k == "barque":                                      # a rim of planks, the floor inside it, two thwarts, the oars shipped
        paint = (GREEN, PAINT, RED, PALE)[h[0] % 4]
        inside = shell.buffer(-0.09, join_style="mitre")
        add_slab(m, shell.difference(inside), z - 0.15, z + 0.42, col(paint))
        add_slab(m, inside, z - 0.15, z + 0.06, col(WOOD))
        for a in (-0.16 * L, 0.14 * L):
            box(a, 0, 0.22, B * 0.86, 0.26, 0.31, WOOD, 3, bottom=True)
        for b_ in (-0.2, 0.2):
            box(-0.02 * L, b_, 2.5, 0.06, 0.33, 0.37, WOOD, 9, bottom=True)
        return
    if k == "peniche":                                     # a barge: the hull, the hatches over the hold, the wheelhouse aft, the bitts
        dark = (RUBBER, PAINT, RUBBER, GREEN)[h[0] % 4]
        add_slab(m, shell, z - 0.4, z + 1.05, col(dark))
        add_slab(m, shell.buffer(-0.35, join_style="mitre"), z + 1.05, z + 1.12, col(WOOD))          # the deck inside the bulwark
        hold = L - 12.0
        box(L / 2 - 4.5 - hold / 2, 0, hold, B - 1.3, 1.05, 1.75, (PALE, WOOD, RUBBER)[h[1] % 3], 5)  # the hatch covers, in one run
        for i in range(1, int(hold // 5.5)):                # and the joints between them
            box(L / 2 - 4.5 - i * 5.5, 0, 0.12, B - 1.25, 1.05, 1.80, METAL)
        wa = -L / 2 + 4.2
        box(wa, 0, 3.4, B - 1.5, 1.05, 3.15, PALE)          # the wheelhouse, its band of windows, its roof
        box(wa, 0, 3.46, B - 1.44, 2.15, 2.75, RUBBER)
        box(wa, 0, 3.9, B - 1.0, 3.15, 3.27, WOOD, 7, bottom=True)
        box(-L / 2 + 1.3, 0, 1.6, B - 2.2, 1.05, 1.9, PALE, 11)   # the low cabin right aft
        for a in (L / 2 - 1.6, -L / 2 + 0.7):
            for b_ in (-B / 2 + 0.55, B / 2 - 0.55):
                add_prism(m, *at(a, b_), 0.11, z + 1.05, z + 1.5, 6, col(METAL))
        return
    # a pleasure boat: a pale hull, the deck, a cabin with its band of windows; a sailing boat has its mast and its boom
    sail = k == "sail"
    add_slab(m, shell, z - 0.3, z + (0.75 if sail else 0.95), col(PALE))
    top = 0.75 if sail else 0.95
    add_slab(m, shell.buffer(-0.12, join_style="mitre"), z + top, z + top + 0.05, col(WOOD if h[0] % 2 else PALE, 6))
    add_slab(m, shell.buffer(0.03).difference(shell.buffer(-0.02)), z + top - 0.25, z + top - 0.12, col((PAINT, RED, RUBBER, GREEN)[h[1] % 4]))   # the stripe along the sheer
    if sail:
        box(-0.02 * L, 0, 0.34 * L, B * 0.5, top, top + 0.42, PALE, 4)
        box(-0.02 * L, 0, 0.34 * L + 0.04, B * 0.5 + 0.04, top + 0.16, top + 0.30, RUBBER)
        box(-0.34 * L, 0, 0.2 * L, B * 0.42, top - 0.25, top + 0.02, WOOD, 8)                 # the cockpit's floor shows dark
        add_prism(m, *at(0.12 * L), 0.065, z + top, z + top + L * 1.15, 6, col(METAL))
        box(0.12 * L - 0.21 * L, 0, 0.42 * L, 0.2, top + 1.0, top + 1.24, PALE, 12, bottom=True)   # the boom, the sail furled on it
    else:
        box(0.02 * L, 0, 0.42 * L, B * 0.62, top, top + 0.95, PALE, 4)
        box(0.02 * L, 0, 0.42 * L + 0.05, B * 0.62 + 0.05, top + 0.38, top + 0.74, RUBBER)
        box(0.0, 0, 0.3 * L, B * 0.5, top + 0.95, top + 1.02, PALE, 9, bottom=True)
        box(-0.36 * L, 0, 0.18 * L, B * 0.6, top - 0.3, top + 0.02, WOOD, 8)                  # the open stern


if __name__ == "__main__":
    rows = run()
    st = json.loads(STATS.read_text())["boats"]
    names = {"pier": "floating pier(s)", "peniche": "barge(s)", "barque": "barque(s)", "cruiser": "cabin cruiser(s)", "sail": "sailing boat(s)"}
    print("boats: " + (", ".join(f"{n} {names.get(k, k)}" for k, n in sorted(st.items(), key=lambda x: -x[1])) or "no water to lie on, or no port mapped"))
