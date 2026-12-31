"""Café furniture. Local x follows the row, y points into the pavement. Chairs stand side by side with their
backs to the wall and face the street, as on a Paris pavement (the owner's correction, December 2026).
The City gives an address and dimensions. Everything below is conjectural.
"""
import numpy as np
import shapely
from shapely.geometry import Point

# Chair, frame, top, canvas. Material numbers from the viewer's prop palette.
STYLES = {
    "cane": (80, 40, 120, 160),
    "folding": (104, 28, 80, 104),
    "stack": (160, 160, 120, 72),
    "banquette": (72, 80, 120, 28),
    "high": (80, 28, 80, 110),
    "sling": (110, 80, 40, 104),
    "brasserie": (28, 80, 110, 28),
    "garden": (120, 104, 104, 110),
    "royal": (80, 28, 120, 160),       # under an arcade: cane chairs, white cloths to the ground, red or cream parasols outside
}


class Designer:
    def __init__(self, trees, shops, chairs=None):
        self.trees = shapely.STRtree(trees)
        food = shops[shops.kind.isin(["bar", "cafe", "restaurant", "japanese", "fast_food"])] if shops is not None else None
        self.places = shapely.STRtree(food.geometry.values if food is not None else [])
        self.kinds = food.kind.values if food is not None else []
        # the chairs a front drawn by hand names for its terrace (config/shopfronts.yaml), by the place's row
        self.chairs = [(chairs or {}).get(i) for i in food.index] if food is not None else []
        self.neighbours = {}

    def finish(self, o, plan):
        if plan == "hand":                                   # a terrace laid out by hand: its entry says what stands on it
            style = o["hand"]["chairs"] if o["hand"]["chairs"] in STYLES else "cane"
            o.update(plan="hand", style=style, shade=o.get("hand_shade", []))
            return
        a, b = o["h"]
        c = Point(o["c"])
        i = self.places.nearest(c)
        kind = self.kinds[i] if i is not None and c.distance(self.places.geometries[i]) < 15 else ""
        preferred = {"bar": ("high", "stack"), "cafe": ("cane", "folding"),
                     "restaurant": ("brasserie", "banquette")}.get(kind, ("garden", "sling"))
        styles = tuple(k for k in STYLES if k != "royal")
        style = preferred[b % 2] if a % 3 == 0 else styles[b % len(styles)]
        named = self.chairs[i] if kind and self.chairs[i] in STYLES else None
        # Avoid an immediate repeat across adjacent addresses, including different permits.
        key = (int(c.x // 12), int(c.y // 12))
        used = {s for x in range(key[0]-1, key[0]+2) for y in range(key[1]-1, key[1]+2)
                for p, s in self.neighbours.get((x, y), ()) if c.distance(p) < 12}
        for _ in styles:
            if named or style not in used:
                break
            style = styles[(styles.index(style) + 1) % len(styles)]
        style = named or style
        self.neighbours.setdefault(key, []).append((c, style))
        units = o["units"]
        if plan == "front" and len(units) >= 2 and a % 4 == 0 and all(t @ o["u"] > .997 for _, t in units):
            plan = "awning"
        if plan == "kerb" and len(self.trees.query(c, predicate="dwithin", distance=4)):
            plan = "grove"
        shade = []
        for j, (p, _) in enumerate(units):
            if (plan in ("deck", "kerb") or plan in ("square", "passage") and o["depths"][j] > 0) and all(
                    np.linalg.norm(p - units[k][0]) > 2.6 for k in shade):
                shade.append(j)
        o.update(plan=plan, style=style, shade=shade)


def _hand_paint(wash, fallback):
    """A wash of the hand file (shopfronts.WASH), as a front drawn by hand paints it (look.ts: HAND)."""
    from .shopfronts import PAINT, WASH
    return (6, WASH.index(wash if wash in WASH else fallback), 0, PAINT)


def draw_hand(m, o, z, timed, sit=None):
    """A terrace laid out by hand (streetlife._hand_piece; config/shopfronts.yaml): woven bistro chairs side by side,
    their backs to the wall, in the washes the entry names, the two liveries alternating chair by chair, each with white
    bands across its back; small round tables with pale tops on dark pedestals; square parasols on dark masts; windscreens
    of clear glass in thin dark frames, drawn as their frames and a few glints, so that what stands behind shows; planter
    boxes with tall shrubs, a clipped round shrub in a tub. The tables, chairs and parasols are out while the place is
    open; the screens and the planted boxes stay."""
    from .export import _rect, add_prism, add_slab
    from .shopfronts import GLAZE, GLASS
    from .streetlife import _plate

    hd = o["hand"]
    liv = [w for w in hd.get("livery") or [] if w] or ["red"]
    seats = [_hand_paint(w, "red") for w in liv]
    white = _hand_paint("white", "white")
    frame = _hand_paint(hd.get("frame") or "caramel", "caramel")
    top = _hand_paint(hd.get("top") or "white", "white")
    ped = _hand_paint(hd.get("pedestal") or "black", "black")
    box_w = _hand_paint(hd.get("planter") or "black", "black")
    leaf = (6, o["h"][0], o["h"][1], 145)
    glint = (6, GLASS["frosted"], 0, GLAZE)

    def slab(c, u, v, w, d, off, lo, hi, col):
        add_slab(m, _rect(c, u, v, w, d, off), z + lo, z + hi, col, bottom=lo > .1)

    def post(c, radius, lo, hi, col, sides=4, taper=1.0):
        add_prism(m, c[0], c[1], radius, z + lo, z + hi, sides, col, taper=taper)

    # what stays: the windscreens, the planted boxes
    sh = float(hd.get("screen_height", 1.6))
    for a, b in o.get("screens", []):
        a, b = np.asarray(a, float), np.asarray(b, float)
        L = float(np.hypot(*(b - a)))
        if L < 0.3:
            continue
        t = (b - a) / L
        n = np.array([-t[1], t[0]])
        k = max(1, int(np.ceil(L / 1.25)))
        for q in range(k + 1):                                            # the posts
            slab(a + t * (L * q / k), t, n, .045, .045, (0, 0), 0, sh, ped)
        for lo, hi in ((0.06, 0.12), (sh - 0.05, sh)):                    # the rails
            slab(a + t * L / 2, t, n, L, .04, (0, 0), lo, hi, ped)
        for q in range(k):                                                # glints across each pane
            x0 = L * q / k
            w = L / k
            for f, wd in ((0.18, 0.07), (0.34, 0.035)):
                s0 = x0 + w * f
                _plate(m, a, t, [(s0, 0.35), (s0 + wd, 0.35), (s0 + wd + 0.45 * w, sh - 0.3), (s0 + 0.45 * w, sh - 0.3)], -.006, .006, z, glint)
    for c, u, kind in o.get("pots", []):
        c, u = np.asarray(c, float), np.asarray(u, float)
        v = np.array([-u[1], u[0]])
        if kind == "planter":
            slab(c, u, v, 1.2, .5, (0, 0), 0, .58, box_w)
            slab(c, u, v, 1.24, .54, (0, 0), .58, .63, box_w)
            for s, hh in ((-.36, 1.75), (0.0, 2.05), (.36, 1.85)):          # tall leafy shrubs, three to a box, each a few loose tufts
                q = c + u * s
                post(q, .14, .6, .95, leaf, 5, 1.6)
                post(q + v * .04, .26, .95, hh - .45, leaf, 7, .95)
                post(q - v * .03 + u * .03, .22, hh - .5, hh, leaf, 6, .35)
        else:                                                             # a clipped round shrub in a square tub
            slab(c, u, v, .55, .55, (0, 0), 0, .5, box_w)
            slab(c, u, v, .6, .6, (0, 0), .5, .55, box_w)
            post(c, .04, .55, .75, frame, 4)
            post(c, .2, .62, .76, leaf, 10, 1.75)
            post(c, .35, .76, 1.0, leaf, 10, 1.14)
            post(c, .4, 1.0, 1.2, leaf, 10, .78)
            post(c, .31, 1.2, 1.34, leaf, 10, .45)

    since = len(m.uv1)
    high = o["style"] == "high"
    h, tt = (.73, 1.04) if high else (.45, .74)
    cover = float(hd.get("cover") or 0.0)
    for i, (c, u) in enumerate(o["units"]):
        c, u = np.asarray(c, float), np.asarray(u, float)
        v = np.array([-u[1], u[0]])                                       # out to the street: the way the chairs face
        tc = c + .1 * v
        post(tc, .18, -.03, .045, ped, 5, .65)                            # the table: its foot, its stem, its round top
        post(tc, .043, .04, tt - .04, ped, 4)
        post(tc, .29, tt - .045, tt, top, 10)
        for j, sign in enumerate((-1, 1)):
            P, F = c + sign * .5 * u - .12 * v, v
            S = np.array([-F[1], F[0]])
            if sit:
                sit(P, F, z + h, timed[0] if timed else 0, bool(o.get("offs") and o["offs"][i] < cover), sign)
            seat = seats[(i * 2 + j + o["depths"][i]) % len(seats)]
            cbox = lambda f, s_, lf, ls, lo, hi, col: add_slab(m, _rect(P, F, S, lf, ls, (f, s_)), z + lo, z + hi, col, bottom=lo > .1)
            cbox(0, 0, .4, .41, h - .06, h, seat)                         # the woven seat, white at its front edge
            cbox(.17, 0, .06, .412, h - .055, h + .004, white)
            for df in (-.16, .16):
                for ds in (-.16, .16):
                    add_prism(m, *(P + df * F + ds * S), .022, z - .03, z + h - .05, 3, frame, taper=1)
            if high:
                cbox(0, 0, .36, .34, .25, .28, frame)
                continue
            _plate(m, P - .19 * F, S, [(-.205, h), (.205, h), (.205, .79), (.14, .89), (0, .92), (-.14, .89), (-.205, .79)], -.02, .02, z, seat)
            for lo, hi in ((.56, .6), (.69, .73)):                        # white bands across the woven back
                cbox(-.19, 0, .05, .412, lo, hi, white)
            cbox(-.19, 0, .05, .415, .86, .9, frame)                      # the bent cane of its top rail
    pa = hd.get("parasol") or {}
    # square parasols on dark masts: standing in a table of the outer row, or on the ground between tables, on a foot plate
    masts = [(np.asarray(o["units"][i][0], float) + .1 * np.array([-o["units"][i][1][1], o["units"][i][1][0]]),
              np.asarray(o["units"][i][1], float), False) for i in o.get("shade", [])]
    masts += [(np.array(q[:2], float), np.array(q[2:4], float), True) for q in o.get("hand_masts", [])]
    for tc, u, ground in masts:
        v = np.array([-u[1], u[0]])
        r = float(pa.get("size", 3.0)) / 2
        cloth = _hand_paint(pa.get("wash", "red"), "red")
        if ground:
            slab(tc, u, v, .42, .42, (0, 0), -.02, .05, ped)              # the foot plate
            post(tc, .09, .05, .16, ped, 6, .6)
            post(tc, .04, .05, 2.75, ped, 4)
        else:
            post(tc, .035, tt, 2.75, ped, 4)
        zr, za = z + 2.42, z + 2.82
        corners = [tc + r * (sx * u + sy * v) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        apex = np.array([tc[0], tc[1], za])
        for q in range(4):                                                # the canopy: four flat sides up to the mast
            p0, p1 = corners[q], corners[(q + 1) % 4]
            P3 = np.array([[p0[0], p0[1], zr], [p1[0], p1[1], zr], apex])
            nrm = np.cross(P3[1] - P3[0], P3[2] - P3[0])
            nrm = nrm / np.linalg.norm(nrm)
            if nrm[2] < 0:
                P3, nrm = P3[[1, 0, 2]], -nrm
            m.add(P3, tuple(nrm), cloth, np.zeros((3, 2)), (0, 0), [0, 1, 2])
            m.add(P3[[1, 0, 2]], tuple(-nrm), cloth, np.zeros((3, 2)), (0, 0), [0, 1, 2])
        add_slab(m, _rect(tc, u, v, 2 * r, 2 * r, (0, 0)), zr - .2, zr, cloth, bottom=True)   # its valance all round
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):             # the ribs under it
            q = tc + r * .95 * (sx * u + sy * v)
            _plate(m, tc, (q - tc) / np.linalg.norm(q - tc), [(0, 1.95), (r * 1.34, 2.2), (r * 1.34, 2.24), (0, 2.0)], -.012, .012, z, ped)
    if timed:
        m.stamp(since, timed)


def draw(m, o, z, timed, sit=None):
    from .export import _rect, add_prism, add_slab
    from .streetlife import _plate

    if o.get("plan") == "hand":
        return draw_hand(m, o, z, timed, sit)
    a, b = o["h"]
    plan, style = o["plan"], o["style"]
    seat, frame, top, cloth = STYLES[style]
    if (b // 8) % 3 == 1:
        cloth = 120
    col = lambda mat: (6, a, b, mat)

    def box(x, y, w, d, lo, hi, mat):
        add_slab(m, _rect(c, u, v, w, d, (x, y)), z + lo, z + hi, col(mat), bottom=lo > .1)

    def post(x, y, radius, lo, hi, mat, sides=3, taper=1):
        add_prism(m, *(c + x*u + y*v), radius, z + lo, z + hi, sides, col(mat), taper=taper)

    if plan == "deck":
        c, u, v = o["c"], o["u"], o["n"]
        L, W = o["L"], o["W"]
        box(0, 0, L, W, -.02, .16, 80)
        z += .16
        for sign in (-1, 1):
            box(sign*(L/2-.05), 0, .08, W, 0, .77, 80)
        for y in (.22, .52, .78):
            box(0, W/2-.05, L, .08, y-.11, y, 80)
        for x in np.linspace(-L/2+.1, L/2-.1, int(L/1.5)+2):
            box(x, W/2-.1, .08, .1, 0, .84, frame)
        if a % 2:
            box(0, W/2-.19, L-.3, .24, .58, .86, 72)
            box(0, W/2-.19, L-.34, .28, .86, 1.12, 255)

    # A fixed blind stays over the pavement when the tables are brought in.
    if plan == "awning":
        for c, u in o["units"]:
            v = np.array([-u[1], u[0]])
            for j in range(5):
                mat = cloth if j % 2 == 0 else (120 if cloth != 120 else seat)
                _plate(m, c, v, [(-.51, 3.04), (1.05, 2.62), (1.05, 2.4), (1, 2.4),
                                  (1, 2.58), (-.51, 2.99)], (j-2.5)*.38, (j-1.5)*.38, z, col(mat))

    # Under an arcade, what stays when the tables are brought in: a canvas valance hung in each arch of the house,
    # a bay tree in a tub at each side of the opening, and a lantern hung from the crown of the vault.
    if plan == "gallery":
        u = o["u"]; v = -np.asarray(o["inn"]); c = None
        half = o["bay"] / 2 - .42                                  # the opening, between two piers
        trim = 120 if cloth != 120 else seat
        for c in o["arches"]:
            box(0, -.32, 2 * half, .05, 2.5, 3.02, cloth)
            box(0, -.32, 2 * half, .07, 2.42, 2.5, trim)
            for k in range(-3, 4):                                  # a scalloped edge
                post(k * half / 3.5, -.32, .16, 2.3, 2.44, cloth, 4, .2)
            for sign in (-1, 1):
                x = sign * (half - .3)
                box(x, -.55, .46, .46, 0, .5, 40)
                box(x, -.55, .5, .5, .46, .52, 28)
                post(x, -.55, .035, .52, 1.5, 80, 4)
                post(x, -.55, .34, 1.4, 1.75, 145, 6, 1.2)
                post(x, -.55, .41, 1.75, 2.1, 145, 6, .5)
            y = -(o["deep"] / 2 + .5)
            post(0, y, .012, 3.72, 4.45, 28, 3)
            post(0, y, .13, 3.66, 3.72, 28, 6, .5)
            post(0, y, .11, 3.34, 3.66, 132, 6, 1.18)
            post(0, y, .13, 3.3, 3.34, 28, 6)

    since = len(m.uv1)
    for i, (c, u) in enumerate(o["units"]):
        v = np.array([-u[1], u[0]])
        if plan == "deck":
            c = c - .12*o["n"]
        high = style == "high"
        h, t = (.73, 1.04) if high else (.45, .74)
        # On a Paris pavement the chairs stand side by side with their backs to the wall and look out at the
        # street, the small table between and just in front of them. Only the inner tables of a terrace spread
        # on a square keep chairs facing each other.
        outward = not (plan == "square" and o["depths"][i] > 0)
        ty = .1 if outward else 0
        post(0, ty, .18, -.03, .045, frame, 5, .65)
        post(0, ty, .043, .04, t-.04, frame, 4)
        if plan == "gallery":
            # a table laid for a meal: a white cloth that falls nearly to the ground, a lantern on it, lit after dark
            post(0, ty, .36, .1, t-.04, top, 8, 1.12)
            post(0, ty, .4, t-.04, t, top, 8)
            post(0, ty, .05, t, t+.05, 28, 4)
            post(0, ty, .055, t+.05, t+.2, 132, 4)
            post(0, ty, .07, t+.2, t+.24, 28, 4, .3)
            # a clipped box in a square tub closes each row at both ends, and stands between the tables outside
            ends = [k for k in range(len(o["units"])) if o["depths"][k] == o["depths"][i]]      # this table's row, along the arcade
            for sign in (-1, 1):
                if (sign == -1 and i == ends[0]) or (sign == 1 and i == ends[-1]) or (o["depths"][i] == 2 and sign == 1 and ends.index(i) % 2 == 1):
                    x = sign * .95
                    box(x, -.02, .4, .4, 0, .44, 40)
                    box(x, -.02, .44, .44, .4, .46, 28)
                    post(x, -.02, .25, .46, .68, 145, 6, 1.15)
                    post(x, -.02, .29, .68, .9, 145, 6, .55)
        elif style in ("folding", "banquette", "garden"):
            box(0, ty, .5 if outward else .56, .5 if outward else .57, t-.05, t, top)
        else:
            post(0, ty, .27 if outward else .31, t-.05, t, top, 8)
        for sign in (-1, 1):
            # Trade one end chair for a chalkboard or a planted tub. Both fit
            # inside the same timed footprint, even on a narrow pavement.
            if i == 0 and sign == -1 and len(o["units"]) >= 3 and b % 3 and plan != "gallery":
                if b % 3 == 1:
                    box(-.59, 0, .44, .6, 0, .49, 80)
                    box(-.59, 0, .46, .62, .43, .52, 72)
                    for y in (-.17, .14):
                        post(-.59, y, .19, .52, .94+y, 255, 6, .84)
                else:
                    for side in (-1, 1):
                        box(-.59, side*.125, .42, .04, 0, 1, 80)
                        box(-.59, side*.15, .36, .02, .23, .95, 28)
                        for j in range(3):
                            box(-.59, side*.163, .25-.04*j, .01, .8-j*.1, .822-j*.1, 120)
                    box(-.59, 0, .44, .29, .98, 1.02, 80)
                continue
            # the chair in its own frame: P the middle of the seat, F the way the sitter faces, S to their side
            P, F = (c + sign*.5*u - .12*v, v) if outward else (c + sign*.57*u, -sign*u)
            if sit:
                covered = plan == "awning" or (plan == "gallery" and o["depths"][i] < 2)
                sit(P, F, z + h, timed[0] if timed else 0, covered, sign if outward else 0)
            S = np.array([-F[1], F[0]])
            cbox = lambda f, s_, lf, ls, lo, hi, mat: add_slab(m, _rect(P, F, S, lf, ls, (f, s_)), z + lo, z + hi, col(mat), bottom=lo > .1)
            cpost = lambda f, s_, radius, lo, hi, mat: add_prism(m, *(P + f*F + s_*S), radius, z + lo, z + hi, 3, col(mat), taper=1)
            bench = style == "banquette"
            width = (.6 if outward else .64) if bench else .41
            cbox(0, 0, .4, width, h-.06, h, seat)
            if bench:
                cbox(0, 0, .33, width-.07, 0, h-.06, frame)
            else:
                for df in (-.16, .16):
                    for ds in (-.16, .16):
                        cpost(df, ds, .024, -.03, h-.05, frame)
            if high:
                cbox(0, 0, .36, .34, .25, .28, frame)
                continue
            if style in ("cane", "brasserie", "royal"):
                _plate(m, P - .19*F, S, [(-.205, h), (.205, h), (.205, .79), (.14, .89),
                                         (0, .92), (-.14, .89), (-.205, .79)], -.02, .02, z, col(seat))
                cbox(-.19, 0, .05, .405, .73, .78, frame)
                if style in ("cane", "royal"):
                    cbox(-.19, 0, .05, .395, .63, .66, 120)
            elif style in ("folding", "garden", "sling"):
                for ds in (-.18, .18):
                    cpost(-.19, ds, .024, h-.03, .88, frame)
                count = {"folding": 2, "garden": 3, "sling": 1}[style]
                for j in range(count):
                    cbox(-.19, 0, .04, .4, .58+j*.3/count, .55+(j+1)*.3/count, seat)
            else:
                cbox(-.19, 0, .065, width, h, .94 if bench else .79, seat)
                if not bench:
                    for ds in (-.19, .19):
                        cbox(-.03, ds, .34, .04, .62, .66, frame)
        if i in o["shade"]:
            post(0, ty, .033, t, 2.58, frame, 4)
            post(0, ty, 1.21, 2.15, 2.55, cloth, 8, .045)
            # A closed underside and a contrasting binding, visible from the street.
            add_slab(m, Point(c + ty*v).buffer(1.21, quad_segs=2), z+2.06, z+2.15,
                     col(120 if a % 2 else cloth), bottom=True)
        elif (a + i) % 3 == 0 and plan != "gallery":
            post(0, ty, .065, t, t+.14, 72, 5, 1.2)
            post(0, ty, .105, t+.14, t+.28, 255, 5, .5)
        if (plan in ("grove", "kerb") and not o["depths"][i]) or (plan == "passage" and o["depths"][i]):
            edge = .33 if plan == "passage" else -.33
            box(0, edge, 1.68, .055, .08, .69, cloth)
            box(0, edge, 1.7, .06, .69, .74, frame)
            for x in (-.81, .81):
                post(x, edge, .03, 0, .8, frame, 4)
    if timed:
        m.stamp(since, timed)
