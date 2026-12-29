"""Pictures of what each pipeline step produces, for docs/PIPELINE.md.

    uv run python -m pipeline.figures            writes docs/stages/*.png for the active area

Maps are drawn from the interim files, in metres east and north of the origin. Most show the same
280 x 210 m window around the origin so that the steps can be compared. Nothing is downloaded: the
steps must have run first. The three viewer pictures come from `node scripts/stages.mjs` in web/.
"""
from __future__ import annotations

import json

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from matplotlib.collections import LineCollection, PatchCollection
from matplotlib.colors import LightSource, Normalize
from matplotlib.patches import Circle, Rectangle

from . import area, district, grid, kerbs, osm, test_area
from .common import CELL, INTERIM, OUT, ROOT, load_origin

DEST = ROOT / "docs" / "stages"
WIN = (-140.0, -100.0, 140.0, 110.0)      # local x0, y0, x1, y1 of the detail window

PAPER, INK, WASH = "#f6f1e4", "#3a3a44", "#e4dccb"
ROAD, PAVE, BUILT = "#d9d5cc", "#efe8d8", "#d8cdb8"


def _local(g):
    ox, oy = load_origin()
    return g.translate(-ox, -oy) if hasattr(g, "translate") else shapely.affinity.translate(g, -ox, -oy)


def _read(path, clip=True):
    g = gpd.read_file(path)
    g["geometry"] = _local(g.geometry)
    return g[g.intersects(shapely.box(*WIN))] if clip else g


def _fig(win=WIN, width=11.0):
    x0, y0, x1, y1 = win
    fig, ax = plt.subplots(figsize=(width, width * (y1 - y0) / (x1 - x0)), dpi=110)
    fig.subplots_adjust(0, 0, 1, 1)
    fig.patch.set_facecolor(PAPER)
    ax.set_facecolor(PAPER)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, ax


def _scale(ax, win=WIN, length=50):
    x0, y0, x1, y1 = win
    s = (x1 - x0) / 280
    ax.plot([x1 - 14 * s - length, x1 - 14 * s], [y0 + 10 * s] * 2, color=INK, lw=2.5, solid_capstyle="butt", zorder=30)
    ax.text(x1 - 14 * s - length / 2, y0 + 13 * s, f"{length} m", ha="center", va="bottom", fontsize=10, color=INK, zorder=30)


def _legend(ax, items, loc="upper left"):
    hs = [plt.Line2D([], [], marker=m, ls="", color=c, markeredgecolor=INK, markeredgewidth=0.4, markersize=9, label=t) for t, c, m in items]
    ax.legend(handles=hs, loc=loc, frameon=True, facecolor=PAPER, edgecolor=INK, fontsize=10, framealpha=0.92).set_zorder(40)


def _save(fig, name):
    DEST.mkdir(parents=True, exist_ok=True)
    fig.savefig(DEST / name, facecolor=fig.get_facecolor())
    plt.close(fig)
    print("wrote", (DEST / name).relative_to(ROOT))


def _buildings():
    return _read(INTERIM / "buildings.gpkg")


def _base(ax, buildings=True, ground=True):
    """Road, pavement and building footprints as a quiet background."""
    if ground:
        gc = _read(OUT / "ground_classes.gpkg", clip=False)
        for cls, col in (("pavement", PAVE), ("roadway", ROAD)):
            gc[gc.cls == cls].clip(shapely.box(*WIN)).plot(ax=ax, color=col, zorder=1)
    if buildings:
        _buildings().plot(ax=ax, color=BUILT, edgecolor="#a89c86", lw=0.4, zorder=2)


def outline():
    dist, ta = _local(district.polygon()), _local(test_area.polygon())
    x0, y0, x1, y1 = dist.bounds
    win = (x0 - 80, y0 - 80, x1 + 80, y1 + 80)
    fig, ax = _fig(win, 10)
    gpd.GeoSeries([dist]).plot(ax=ax, color=WASH, edgecolor=INK, lw=1.2, zorder=1)
    ways = osm.ways(lambda t: t.get("highway") in {"primary", "secondary", "tertiary", "residential", "living_street", "pedestrian", "unclassified"})
    _local(ways.geometry).plot(ax=ax, color="#8d8a84", lw=0.5, zorder=2)
    for b in grid.cells().values():
        ax.add_patch(Rectangle(_local(b).bounds[:2], CELL, CELL, fill=False, edgecolor="#b0553f", lw=0.5, zorder=3))
    gpd.GeoSeries([ta]).plot(ax=ax, color="#c9584233", edgecolor="#b0553f", lw=1.8, zorder=4)
    st = osm.nodes(lambda t: t.get("station") == "subway" or t.get("railway") == "station")
    st = st[_local(st.geometry).within(dist)]
    for p, t in zip(_local(st.geometry), st.tags):
        ax.plot(p.x, p.y, "o", color=INK, ms=3.5, zorder=6)
        if p.within(ta.buffer(60)):
            ax.text(p.x + 18, p.y + 12, t.get("name", ""), fontsize=8, color=INK, zorder=6)
    ax.plot(0, 0, "+", color="#b0553f", ms=16, mew=2, zorder=7)
    ax.add_patch(Rectangle(WIN[:2], WIN[2] - WIN[0], WIN[3] - WIN[1], fill=False, edgecolor=INK, lw=1.4, ls="--", zorder=7))
    _scale(ax, win, 500)
    _legend(ax, [("district (arrondissement)", WASH, "s"), ("walkable area, on the 150 m cell grid", "#e6b3a8", "s"),
                 ("origin (x = y = 0)", "#b0553f", "+"), ("window of the pictures below", PAPER, "s")], "upper right")
    _save(fig, "01_outline.png")


def footprints():
    fig, ax = _fig()
    _read(INTERIM / "bdtopo_buildings.gpkg").plot(ax=ax, color=BUILT, edgecolor=INK, lw=0.6, zorder=2)
    _read(INTERIM / "infill.gpkg").plot(ax=ax, color="#d9826b", edgecolor=INK, lw=0.6, zorder=3)
    _scale(ax)
    _legend(ax, [("IGN BD TOPO footprint", BUILT, "s"), ("added from the City's volumes, confirmed by LiDAR", "#d9826b", "s")])
    _save(fig, "02_footprints.png")


def ground():
    d = np.load(INTERIM / "dtm.npz")
    ox, oy = load_origin()
    z, res = d["z"], float(d["res"])
    ext = (float(d["x0"]) - ox, float(d["x0"]) - ox + z.shape[1] * res, float(d["y0"]) - oy, float(d["y0"]) - oy + z.shape[0] * res)
    ta = _local(test_area.polygon())
    x0, y0, x1, y1 = ta.buffer(120).bounds
    fig, ax = _fig((x0, y0, x1, y1), 10)
    lo, hi = np.percentile(z, [1, 99])
    rgb = LightSource(315, 40).shade(z, cmap=plt.get_cmap("YlGnBu_r"), vert_exag=6, dx=res, dy=res, blend_mode="soft", vmin=lo, vmax=hi)
    ax.imshow(rgb, extent=ext, origin="lower", zorder=1)
    f = np.ma.masked_where(~d["faults"], np.ones(z.shape))
    ax.imshow(f, extent=ext, origin="lower", cmap="autumn", vmin=0, vmax=2, zorder=2, interpolation="nearest")
    gpd.GeoSeries([ta]).plot(ax=ax, color="none", edgecolor=INK, lw=1.4, zorder=3)
    cs = ax.contour(np.linspace(ext[0], ext[1], z.shape[1]), np.linspace(ext[2], ext[3], z.shape[0]), z, levels=np.arange(np.floor(lo), hi, 1.0), colors=INK, linewidths=0.35, zorder=2)
    ax.clabel(cs, fmt="%d m", fontsize=7)
    _scale(ax, (x0, y0, x1, y1), 200)
    _legend(ax, [("ground level, 1 m contours (IGN69)", INK, "_"), ("cells dropped as faults and filled from neighbours", "#ff5500", "s")], "upper right")
    _save(fig, "03_ground.png")


def _coloured(ax, g, values, cmap, vmin, vmax, label):
    norm = Normalize(vmin, vmax)
    g.plot(ax=ax, color=plt.get_cmap(cmap)(norm(values)), edgecolor=INK, lw=0.35, zorder=3)
    cax = ax.inset_axes([0.03, 0.06, 0.26, 0.025])
    cb = plt.colorbar(plt.cm.ScalarMappable(norm, cmap), cax=cax, orientation="horizontal")
    cb.set_label(label, fontsize=10, color=INK)
    cb.ax.tick_params(labelsize=9, colors=INK)
    cax.set_zorder(40)


def heights():
    fig, ax = _fig()
    _base(ax, buildings=False)
    b = _buildings()
    _coloured(ax, b, b.height.to_numpy(float), "YlOrBr", 3, 32, "building height (m)")
    _scale(ax)
    _save(fig, "04_heights.png")


def roofs():
    fig, ax = _fig()
    _base(ax, buildings=False)
    b = _buildings()
    prof = json.loads((INTERIM / "roofs.json").read_text())
    rise = np.array([(prof[k][2] - prof[k][0]) if k in prof else 0.0 for k in b.bid])
    _coloured(ax, b, rise, "PuBuGn", 0, 8, "roof rise above the eave (m)")
    _scale(ax)
    _save(fig, "05_roofs.png")


def trees():
    fig, ax = _fig()
    _base(ax)
    t = _read(INTERIM / "trees.gpkg")
    norm = Normalize(4, 24)
    ax.add_collection(PatchCollection([Circle((p.x, p.y), r) for p, r in zip(t.geometry, t.crown_r)], facecolor=plt.get_cmap("YlGn")(norm(t.height.to_numpy(float))),
                                      edgecolor="#3d5a3a", lw=0.5, alpha=0.85, zorder=5))
    only = t[t.source == "lidar-only"]
    ax.plot(only.geometry.x, only.geometry.y, ".", color="#b0553f", ms=4, zorder=6)
    cax = ax.inset_axes([0.03, 0.06, 0.26, 0.025])
    cb = plt.colorbar(plt.cm.ScalarMappable(norm, "YlGn"), cax=cax, orientation="horizontal")
    cb.set_label("tree height (m); circle = measured crown", fontsize=10, color=INK)
    cb.ax.tick_params(labelsize=9, colors=INK)
    _scale(ax)
    _legend(ax, [("found in LiDAR only, not in the register", "#b0553f", ".")])
    _save(fig, "06_trees.png")


def streets():
    fig, ax = _fig()
    box = shapely.box(*WIN)
    _base(ax)
    cols = {"pavements": PAVE, "medians": "#e3d9bd", "islands": "#e8c9a0", "separators": "#c8b79a", "mixed": "#eadfc4"}
    for key, col in cols.items():
        g = _local(kerbs.layer(key).geometry)
        if g.intersects(box).any():
            g[g.intersects(box)].plot(ax=ax, color=col, edgecolor=INK, lw=0.5, zorder=3)
    cy = _local(kerbs.layer("cycle").geometry)
    cy[cy.intersects(box)].plot(ax=ax, color="#9cc3a5", edgecolor="none", alpha=0.8, zorder=3)
    cr = _local(kerbs.layer("crossings").geometry)
    cr[cr.intersects(box)].plot(ax=ax, color="#fbfaf5", edgecolor="#b0553f", lw=0.9, zorder=4)
    _buildings().plot(ax=ax, color=BUILT, edgecolor="#a89c86", lw=0.4, zorder=5)
    _scale(ax)
    _legend(ax, [("carriageway: what the plan leaves over", ROAD, "s"), ("pavement", PAVE, "s"), ("central reservation", cols["medians"], "s"),
                 ("island", cols["islands"], "s"), ("kerbed separator", cols["separators"], "s"), ("cycle track or bus lane", "#9cc3a5", "s"),
                 ("crossing outline", "#fbfaf5", "s")])
    _save(fig, "07_streets.png")


def furniture():
    fig, ax = _fig()
    _base(ax)
    f = _read(INTERIM / "furniture.gpkg")
    style = {"bollard": ("#3a3a44", "o", 3.2, "pavement post"), "post": ("#6d7f96", "o", 3.2, "slim post"), "marker": ("#e0a030", "o", 3.2, "lane marker post"),
             "stud": ("#b9b4a8", "s", 3.2, "low stud"), "lamp": ("#f2c230", "*", 9, "street lamp"), "bin": ("#5d8c6a", "s", 4.5, "bin"),
             "stop_pole": ("#c04a3a", "^", 6, "bus stop pole")}
    for kind, (col, m, ms, _) in style.items():
        g = f[(f.kind == kind) & (f.geom_type == "Point")]
        ax.plot(g.geometry.x, g.geometry.y, m, color=col, ms=ms, mec=INK, mew=0.3, zorder=6)
    shapes = {"bench": "#8a5a3c", "block": "#9a958a", "shelter": "#4f7fa8", "kiosk": "#3f6b4f", "planter": "#7fae6a", "column": "#3f6b4f", "panel": "#777", "railing": "#555"}
    for kind, col in shapes.items():
        g = f[(f.kind == kind) & (f.geom_type != "Point")]
        if len(g):
            g.plot(ax=ax, color=col, edgecolor=col, lw=1.4, zorder=6)
    _scale(ax)
    _legend(ax, [(t, c, m) for c, m, _, t in style.values()] + [("bench", shapes["bench"], "s"), ("bus shelter", shapes["shelter"], "s"),
                                                                 ("kiosk, column", shapes["kiosk"], "s"), ("railing", shapes["railing"], "_")])
    _save(fig, "08_furniture.png")


def groundcover():
    fig, ax = _fig()
    _base(ax)
    g = _read(INTERIM / "groundcover.gpkg")
    cols = {"park": "#cfe0b4", "grass": "#a9cf8a", "bed": "#6fa36a", "gravel": "#e6d3a3", "pitch": "#d8b98a", "play": "#e9a98f", "water": "#9cc4dd"}
    for cover in ("park", "gravel", "grass", "pitch", "play", "bed", "water"):
        s = g[g.cover == cover]
        if len(s):
            s.plot(ax=ax, color=cols[cover], edgecolor={"osm": INK, "lidar": "#5a7a4a", "ortho": "#5a7a4a"}.get(s.source.iloc[0], INK), lw=0.4, zorder=4)
    _scale(ax)
    _legend(ax, [("park outline (OSM)", cols["park"], "s"), ("lawn", cols["grass"], "s"), ("planted bed", cols["bed"], "s"),
                 ("stabilised sand", cols["gravel"], "s"), ("play surface", cols["play"], "s")])
    _save(fig, "09_groundcover.png")


def shops():
    fig, ax = _fig()
    _base(ax)
    s = _read(INTERIM / "shops.gpkg")
    style = {"shop": ("#4f7fa8", "shop"), "food_shop": ("#d9a441", "food shop"), "bakery": ("#b9772f", "bakery"),
             "gallery": ("#914c85", "gallery"), "restaurant": ("#c04a3a", "restaurant"), "japanese": ("#3a4f8a", "Japanese restaurant"),
             "cafe": ("#8a5a3c", "café"), "bar": ("#3f6b4f", "bar"), "fast_food": ("#e8743b", "fast food"), "pharmacy": ("#4caf6a", "pharmacy"),
             "service": ("#8f8fa3", "service"), "vacant": ("#c9c4b8", "closed")}
    for kind, (col, _) in style.items():
        g = s[s.kind == kind]
        ax.plot(g.geometry.x, g.geometry.y, "o", color=col, ms=7, mec=INK, mew=0.5, zorder=6)
    named = s[s.name.notna()].copy()
    named["d"] = named.geometry.distance(shapely.Point(0, 0))
    for p, n in zip(named.sort_values("d").geometry[:14], named.sort_values("d").name[:14]):
        ax.text(p.x + 3, p.y + 2, n, fontsize=7.5, color=INK, zorder=7)
    _scale(ax)
    _legend(ax, [(t, c, "o") for c, t in style.values()])
    _save(fig, "10_shops.png")


def streetlife():
    fig, ax = _fig()
    _base(ax)
    objs = json.loads((INTERIM / "streetlife_objects.json").read_text())
    x0, y0, x1, y1 = WIN
    lines, seen = {"car": [], "bike": []}, {}
    cols = {"car": "#4f6f96", "bike": "#c04a3a"}
    for o in objs:
        kind, x, y, ux, uy = o[0], o[1], o[2], o[3], o[4]
        if not (x0 < x < x1 and y0 < y < y1):
            continue
        seen[kind] = seen.get(kind, 0) + 1
        if kind in {"car", "hoop", "dock"}:
            k, h = ("car", 2.0) if kind == "car" else ("bike", 0.85)
            lines[k].append([(x - ux * h, y - uy * h), (x + ux * h, y + uy * h)])
        else:
            ax.plot(x, y, "s", color={"deck": "#b98a5a", "stall": "#7fae6a"}.get(kind, "#e3b04b"), ms=6, mec=INK, mew=0.3, zorder=6)
    ax.add_collection(LineCollection(lines["car"], colors=cols["car"], lw=4.2, capstyle="round", zorder=6))
    ax.add_collection(LineCollection(lines["bike"], colors=cols["bike"], lw=1.3, zorder=6))
    print("street life objects in the window:", seen)
    _scale(ax)
    _legend(ax, [("parked car", cols["car"], "s"), ("bicycle hoop or hire dock", cols["bike"], "_"), ("terrace", "#e3b04b", "s"), ("terrace deck on a parking bay", "#b98a5a", "s"), ("shop stall", "#7fae6a", "s")])
    _save(fig, "11_streetlife.png")


def cells():
    idx = json.loads((OUT / "cells" / "index.json").read_text())
    ta = _local(test_area.polygon())
    x0, y0, x1, y1 = ta.buffer(170).bounds
    fig, ax = _fig((x0, y0, x1, y1), 10)
    b = _read(INTERIM / "buildings.gpkg", clip=False)
    b.plot(ax=ax, color=BUILT, zorder=1)
    norm = Normalize(0, max(c["triangles"] for c in idx["cells"]))
    for c in idx["cells"]:
        cx, cy = c["ix"] * CELL, c["iy"] * CELL
        ax.add_patch(Rectangle((cx, cy), CELL, CELL, facecolor=plt.get_cmap("OrRd")(norm(c["triangles"])), alpha=0.6, edgecolor=INK, lw=0.8, zorder=2))
        ax.text(cx + CELL / 2, cy + CELL / 2, f"{c['triangles'] / 1000:.0f}k\n{c['bytes'] / 1024:.0f} kB", ha="center", va="center", fontsize=7.5, color=INK, zorder=4)
    gpd.GeoSeries([ta]).plot(ax=ax, color="none", edgecolor="#b0553f", lw=1.6, zorder=3)
    _scale(ax, (x0, y0, x1, y1), 150)
    _legend(ax, [("one GLB file per 150 m cell: triangles, shipped size", "#f2a080", "s"), ("walkable area", "#b0553f", "_")], "upper right")
    _save(fig, "12_cells.png")


def markets():
    """One market's pitch with what stands on it, and the stalls the rule fits in between."""
    f = OUT / "markets.json"
    ms = json.loads(f.read_text())["markets"] if f.exists() else []
    if not ms:
        print("no market in this area: no picture")
        return
    m = max(ms, key=lambda q: q["bays"] / max(1.0, (q["box"][2] - q["box"][0]) * (q["box"][3] - q["box"][1])))   # the most stalls for its picture
    x0, y0, x1, y1 = m["box"]
    win = (x0 - 22, y0 - 14, x1 + 22, y1 + 14)
    fig, ax = _fig(win, 7.5)
    inside = lambda x, y: win[0] < x < win[2] and win[1] < y < win[3]
    cls = gpd.read_file(OUT / "ground_classes.gpkg")
    gpd.GeoSeries([_local(cls[cls.cls == "roadway"].geometry.iloc[0]).intersection(shapely.box(*win))]).plot(ax=ax, color=ROAD, zorder=1)
    col = json.loads((OUT / "collision.json").read_text())
    for b in col["buildings"]:
        if any(inside(x, y) for x, y in b["rings"][0]):
            ax.fill(*np.array(b["rings"][0]).T, color=BUILT, ec=INK, lw=0.3, zorder=2)
    for s in col["solids"]:
        if inside(*s[0]):
            ax.fill(*np.array(s).T, color="#8f9bb0", zorder=3)
    ax.add_collection(PatchCollection([Circle((t[0], t[1]), max(t[3] * 0.45, 1.0)) for t in col["trees"] if inside(t[0], t[1])], color="#9dbb86", alpha=0.55, zorder=4))
    ax.add_collection(PatchCollection([Circle((t[0], t[1]), 0.35) for t in col["trees"] if inside(t[0], t[1])], color="#5f7f52", zorder=6))
    for r in m["rings"]:
        ax.plot(*np.array(r + r[:1]).T, color="#b0553f", lw=1.3, ls=(0, (5, 3)), zorder=7)
    for k, s in enumerate(m["solids"]):
        ax.fill(*np.array(s).T, color=("#d9694f", "#e3b04b", "#7fae6a")[k % 3], ec=INK, lw=0.4, zorder=5)
    _scale(ax, win, 20)
    _legend(ax, [(f"{m['name']}: its pitch in the City's register", "#b0553f", "_"), (f"stalls laid out by rule ({m['front_m']} m of front; the register has {m['register_m']} m)", "#d9694f", "s"),
                 ("tree, with its crown", "#5f7f52", "o"), ("parked cars, benches and other furniture", "#8f9bb0", "s")])
    _save(fig, "53_market_layout.png")


def eras():
    """Each building by the period it was put up in; paler where the period is taken from a neighbour."""
    from . import eras as eras_step
    if not eras_step.RESULT.exists():
        return
    win = (-450.0, -340.0, 450.0, 335.0)
    fig, ax = _fig(win)
    gc = _read(OUT / "ground_classes.gpkg", clip=False)
    gc[gc.cls == "roadway"].clip(shapely.box(*win)).plot(ax=ax, color=ROAD, zorder=1)
    of = json.loads(eras_step.RESULT.read_text())
    b = pd.concat([gpd.read_file(INTERIM / "buildings.gpkg")[["bid", "geometry"]], gpd.read_file(INTERIM / "infill.gpkg")[["bid", "geometry"]]], ignore_index=True)
    b["geometry"] = _local(b.geometry)
    b = b[b.intersects(shapely.box(*win))]
    cols = ["#c9c4b8", "#e9dfc6", "#d9b45a", "#c98f4a", "#b8563f", "#8a4a5c", "#6f8fb0", "#7fb0a0", "#4f6f8a"]
    label = ["", "to 1850", "1851 to 1870, Haussmann's years", "1871 to 1894", "1895 to 1914", "1915 to 1939", "1940 to 1974", "1975 to 1999", "since 2000"]
    for e in range(1, 9):
        for assumed, alpha in ((0, 1.0), (1, 0.5)):
            g = b[[of.get(k, [0, 1]) == [e, assumed] for k in b.bid]]
            if len(g):
                g.plot(ax=ax, color=cols[e], alpha=alpha, edgecolor=INK, lw=0.25, zorder=3)
    _scale(ax, win, 100)
    _legend(ax, [(label[e], cols[e], "s") for e in range(1, 9)] + [("paler: taken from a neighbour", "#dddddd", "s")])
    _save(fig, "60_eras_map.png")


ALL = [outline, footprints, ground, heights, roofs, trees, streets, furniture, groundcover, shops, streetlife, cells, markets, eras]

if __name__ == "__main__":
    import sys
    print(f"area {area.NAME}")
    for f in ALL:
        if len(sys.argv) < 2 or f.__name__ in sys.argv[1:]:
            f()
