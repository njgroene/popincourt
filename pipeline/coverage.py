"""M1 steps 4 and 6-10: street sets, checks against the chat sample, coverage metric, facade candidate,
and the M1 reports and maps."""
from __future__ import annotations

import json

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from matplotlib.collections import LineCollection
from scipy.spatial import cKDTree
from shapely.geometry import LineString, MultiLineString
from shapely.ops import linemerge

from . import district, osm, panoramax, test_area
from .common import OUT, PANORAMAX_API, REPORTS, StopAndReport, TO_L93, http_get

SET_A = {"primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian"}
SET_B = {"footway", "service", "path", "steps"}
STEP, RADIUS = 5.0, 15.0
CLASSES = ["city", "city360", "vol360", "any"]
LABEL = {"city": "city photos", "city360": "city 360 photos", "vol360": "volunteer 360 photos", "any": "any photo"}
BOXES = {8: (2.3731, 48.8589, 2.3749, 48.8601), 9: (2.3686, 48.8579, 2.3704, 48.8591), 16: (2.3711, 48.8564, 2.3729, 48.8576)}
REF_COLLECTION, REF_ITEMS = "05a8a27d-c3e1-4e35-b857-3b5c84ce2b7b", 35958


def _lines(g):
    if g.is_empty:
        return []
    if isinstance(g, LineString):
        return [g]
    return [p for p in getattr(g, "geoms", []) if isinstance(p, LineString) and p.length > 0]


def streets() -> gpd.GeoDataFrame:
    """Set A and set B ways clipped to the test area (one row per clipped piece)."""
    area = test_area.polygon()
    w = osm.ways(lambda t: t.get("highway") in SET_A | SET_B)
    rows = []
    for r in w.itertuples():
        # closed pedestrian areas are polygons, not centrelines; keep their outline as the way geometry
        for piece in _lines(r.geometry.intersection(area)):
            hw = r.tags["highway"]
            rows.append({"osm_id": r.osm_id, "name": r.tags.get("name"), "highway": hw,
                         "set": "A" if hw in SET_A else "B", "length_m": piece.length, "geometry": piece})
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=2154)


def sample(line: LineString) -> np.ndarray:
    d = np.arange(0, line.length + 1e-6, STEP)
    return np.array([line.interpolate(x).coords[0] for x in d])


def _box_l93(b):
    xs, ys = TO_L93.transform([b[0], b[2], b[2], b[0]], [b[1], b[1], b[3], b[3]])
    return shapely.Polygon(zip(xs, ys))


def box_checks(items: pd.DataFrame, area) -> dict:
    res = {}
    for n, b in BOXES.items():
        poly = _box_l93(b)
        inside = bool(area.contains(poly))
        inb = items[(items.lon >= b[0]) & (items.lon <= b[2]) & (items.lat >= b[1]) & (items.lat <= b[3])]
        city = inb[inb.city]
        res[n] = {"entirely_inside": inside, "overlap_fraction": poly.intersection(area).area / poly.area,
                  "items": len(inb), "city": len(city),
                  "city_2025_06_28": int((city.datetime.dt.date.astype(str) == "2025-06-28").sum()),
                  "city_dates": sorted(set(city.datetime.dt.date.astype(str))),
                  "city_collections": sorted(set(city.collection_id))}
        if n in (8, 16) and inside and res[n]["city_2025_06_28"] == 0:
            raise StopAndReport(f"box {n} is inside the test area but has no city photo dated 2025-06-28: {res[n]}")
    return res


def collection_check() -> dict:
    cache = OUT / "collection_check.json"
    if cache.exists():
        return json.loads(cache.read_text())
    r = http_get(f"{PANORAMAX_API}/collections/{REF_COLLECTION}", tag="panoramax-api")
    r.raise_for_status()
    n = r.json().get("stats:items", {})
    n = n.get("count") if isinstance(n, dict) else n
    out = {"stats_items": n, "expected": REF_ITEMS, "within_1pct": abs(n - REF_ITEMS) / REF_ITEMS <= 0.01}
    cache.write_text(json.dumps(out))
    return out


def _newest(s):
    return max([x for x in s if isinstance(x, str)], default=None)


def _runs(mask: np.ndarray):
    """(start, end) index pairs of maximal True runs."""
    m = np.concatenate([[0], mask.astype(int), [0]])
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0] - 1))


def run() -> dict:
    area = test_area.polygon()
    items = panoramax.items()
    st = streets()
    masks = {"city": items.city, "city360": items.city & items.is360, "vol360": ~items.city & items.is360,
             "any": pd.Series(True, index=items.index)}
    xy = items[["x", "y"]].to_numpy()
    trees = {c: cKDTree(xy[m.to_numpy()]) for c, m in masks.items()}
    alltree = cKDTree(xy)
    dates = items.datetime.to_numpy()

    # per way piece
    recs, seg_lines, seg_class = [], [], []
    for r in st.itertuples():
        pts = sample(r.geometry)
        cov = {c: np.array([len(x) > 0 for x in trees[c].query_ball_point(pts, RADIUS)]) for c in CLASSES}
        near = sorted({i for x in alltree.query_ball_point(pts, RADIUS) for i in x})
        near_city = [i for i in near if items.city.iat[i]]
        recs.append({"n_points": len(pts), **{f"n_{c}": int(cov[c].sum()) for c in CLASSES},
                     "newest": str(dates[near].max())[:10] if near else None,
                     "newest_city": str(dates[near_city].max())[:10] if near_city else None,
                     "n_city_photos": len(near_city)})
        if r.set == "A":
            cls = np.where(cov["city360"], 0, np.where(cov["city"], 1, np.where(cov["any"], 2, 3)))
            for i in range(len(pts)):
                a = pts[i]
                b = pts[i + 1] if i + 1 < len(pts) else np.array(r.geometry.coords[-1])
                seg_lines.append([a, b]); seg_class.append(cls[i])
    st = pd.concat([st, pd.DataFrame(recs)], axis=1)
    st = gpd.GeoDataFrame(st, geometry="geometry", crs=2154)
    for c in CLASSES:
        st[f"cov_{c}"] = (st[f"n_{c}"] / st.n_points).round(4)

    totals = {s: {c: float(g[f"n_{c}"].sum() / g.n_points.sum()) for c in CLASSES} | {
        "ways": int(g.osm_id.nunique()), "pieces": len(g), "length_m": float(g.length_m.sum()), "points": int(g.n_points.sum())}
        for s, g in st.groupby("set")}

    A = st[st.set == "A"]
    named = A[A.name.notna()].groupby("name").agg(
        length_m=("length_m", "sum"), n_points=("n_points", "sum"), ways=("osm_id", "nunique"),
        **{f"n_{c}": (f"n_{c}", "sum") for c in CLASSES},
        newest=("newest", _newest),
        newest_city=("newest_city", _newest)).reset_index()
    for c in CLASSES:
        named[f"cov_{c}"] = named[f"n_{c}"] / named.n_points
    named = named.sort_values("length_m", ascending=False)

    # facade candidate: longest continuous covered run along each named street's merged centreline
    def longest(cls):
        best = None
        for name, g in A[A.name.notna()].groupby("name"):
            merged = linemerge(MultiLineString(list(g.geometry)))
            for line in _lines(merged):
                pts = sample(line)
                hit = np.array([len(x) > 0 for x in trees[cls].query_ball_point(pts, RADIUS)])
                for a, b in _runs(hit):
                    length = (b - a) * STEP
                    if best is None or length > best["run_m"]:
                        ids = {i for x in trees[cls].query_ball_point(pts[a:b + 1], RADIUS) for i in x}
                        best = {"street": name, "run_m": float(length), "photos": len(ids), "class": cls,
                                "from": pts[a].tolist(), "to": pts[b].tolist()}
        return best
    cand = longest("city360")
    cand360 = cand
    if cand is None or cand["run_m"] < 150:
        cand = longest("city")
        cand["has_360"] = False
    else:
        cand["has_360"] = True

    boxes = box_checks(items, area)
    coll = collection_check()

    out = st.drop(columns=[c for c in st.columns if c.startswith("n_") and c != "n_points"]).to_crs(4326)
    (OUT / "coverage.geojson").unlink(missing_ok=True)
    out.to_file(OUT / "coverage.geojson", driver="GeoJSON")

    result = {"totals": totals, "candidate": cand, "best_360_run": cand360, "boxes": boxes, "collection": coll,
              "items": {"all": len(items), "city": int(items.city.sum()), "city360": int(masks["city360"].sum()),
                        "vol360": int(masks["vol360"].sum()), "volunteer": int((~items.city).sum())},
              "named_streets_A": int(len(named)),
              "unnamed_A_length_m": float(A[A.name.isna()].length_m.sum())}
    (OUT / "coverage_summary.json").write_text(json.dumps(result, indent=2, default=str))
    _report(result, named, items)
    _maps(area, st, items, np.array(seg_lines), np.array(seg_class), cand)
    return result


def _d(x):
    return x if isinstance(x, str) else 'none'


def _pct(x):
    return f"{100 * x:.1f}%"


def _report(res, named, items):
    f = test_area.facts()
    L = ["# M1: photo coverage audit of the test area", "",
         "Generated by `pipeline/coverage.py`. All figures are for the **test area only** and must not be compared "
         "with `reports/predictions.md`, which is about the whole district.", "",
         f"Panoramax items inside the test area buffered by 30 m: **{res['items']['all']:,}** "
         f"({res['items']['city']:,} city photos, of which {res['items']['city360']:,} are 360; "
         f"{res['items']['volunteer']:,} volunteer photos, of which {res['items']['vol360']:,} are 360).", "",
         "Metric: sample points every 5 m along each way's centreline (clipped to the test area); a point is covered "
         "by a class if at least one photo of that class lies within 15 m.", "",
         "## Coverage by street set", "",
         "| Street set | Ways | Length | Sample points | City photos | City 360 | Volunteer 360 | Any photo |",
         "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for s in ("A", "B"):
        t = res["totals"][s]
        L.append(f"| {s} | {t['ways']} | {t['length_m']:,.0f} m | {t['points']:,} | {_pct(t['city'])} | {_pct(t['city360'])} | "
                 f"{_pct(t['vol360'])} | {_pct(t['any'])} |")
    L += ["", "Set A is `highway` in primary, secondary, tertiary, unclassified, residential, living_street, pedestrian. "
          "Set B is footway, service, path, steps. The two are never mixed.", "",
          "## The three streets named in the brief", ""]
    for nm in ("Rue Amelot", "Rue Sedaine", "Boulevard Richard-Lenoir"):
        r = named[named.name == nm]
        if r.empty:
            L.append(f"- **{nm}**: not present in set A inside the test area.")
            continue
        r = r.iloc[0]
        L.append(f"- **{nm}**: {r.length_m:,.0f} m of centreline in the test area; city {_pct(r.cov_city)}, city 360 "
                 f"{_pct(r.cov_city360)}, volunteer 360 {_pct(r.cov_vol360)}, any photo {_pct(r.cov_any)}; "
                 f"newest city photo {_d(r.newest_city)}, newest photo of any class {_d(r.newest)}.")
    c = res["candidate"]
    L += ["", "## Facade candidate street", ""]
    if c["has_360"]:
        L.append(f"**{c['street']}**: the longest continuous run of sample points covered by city 360 photos is "
                 f"**{c['run_m']:.0f} m**, with {c['photos']} city 360 photos within 15 m of the run.")
    else:
        b = res["best_360_run"]
        L.append(f"**{c['street']}**, and **the candidate has no 360 coverage**. No named street in set A has a "
                 f"continuous city 360 run of 150 m or more (the longest is "
                 + (f"{b['run_m']:.0f} m on {b['street']}" if b else "0 m") +
                 f"), so the rule falls back to the longest continuous run covered by any city photo: "
                 f"**{c['run_m']:.0f} m**, with {c['photos']} city photos within 15 m of the run.")
    L += ["", "Runs are measured along each named street's merged centreline (OSM ways of the same name joined end to "
          "end); parallel carriageways of one street count as separate lines.", "",
          "## Streets in set A with no city photos", ""]
    none = named[named.n_city == 0]
    L += [f"- {r.name} ({r.length_m:,.0f} m; any photo {_pct(r.cov_any)})" for r in none.itertuples()] or ["None."]
    L += ["", f"Unnamed set A ways total {res['unnamed_A_length_m']:,.0f} m and are counted in the set A totals but not listed below.",
          "", "## Named streets in set A", "",
          "Length is the summed centreline length of the street's OSM ways inside the test area (a dual carriageway "
          "counts both sides).", "",
          "| Street | Length | City | City 360 | Volunteer 360 | Any | Newest photo | Newest city photo |",
          "|---|---:|---:|---:|---:|---:|---|---|"]
    for r in named.itertuples():
        L.append(f"| {r.name} | {r.length_m:,.0f} m | {_pct(r.cov_city)} | {_pct(r.cov_city360)} | {_pct(r.cov_vol360)} | "
                 f"{_pct(r.cov_any)} | {_d(r.newest)} | {_d(r.newest_city)} |")
    L += ["", "## Checks", ""]
    for n, b in res["boxes"].items():
        where = "entirely inside the test area" if b["entirely_inside"] else f"not entirely inside the test area ({_pct(b['overlap_fraction'])} overlap)"
        if n == 9:
            L.append(f"- Box 9: {where}. City photos in the box: {b['city']} (zero expected)"
                     + (f"; dates {', '.join(b['city_dates'])}; collections {', '.join(b['city_collections'])}." if b["city"] else "."))
        else:
            verdict = ("tested, passed" if b["entirely_inside"] else "not tested as a check")
            L.append(f"- Box {n}: {where}; {verdict}. City photos in the box: {b['city']}, of which dated 2025-06-28: {b['city_2025_06_28']}.")
    co = res["collection"]
    L.append(f"- Collection `{REF_COLLECTION}`: `stats:items` = {co['stats_items']:,} (expected {co['expected']:,} within 1%: "
             f"{'yes' if co['within_1pct'] else 'no, the catalogue has changed'}).")
    by = items[items.city].groupby([items.datetime.dt.date.astype(str), "camera_model"]).size()
    L += ["", "## City photo drives seen in the test area", "", "| Date | Camera | Items |", "|---|---|---:|"]
    L += [f"| {d} | {cam} | {n:,} |" for (d, cam), n in by.items()]
    L += ["", "![coverage map](coverage.png)", ""]
    (REPORTS / "coverage.md").write_text("\n".join(L))


def _maps(area, st, items, seg_lines, seg_class, cand):
    f = test_area.facts()
    hw = osm.ways(lambda t: "highway" in t)
    hw = hw[hw.intersects(area.buffer(150))]
    # test_area.png
    fig, ax = plt.subplots(figsize=(8, 10), dpi=130)
    hw.plot(ax=ax, color="#b9b9b9", linewidth=0.5)
    gpd.GeoSeries([area]).plot(ax=ax, facecolor="#3b6ea522", edgecolor="#3b6ea5", linewidth=1.6)
    for nm, col in (("Rue Amelot", "#c0392b"), ("Rue Sedaine", "#1e8449")):
        g = hw[[t.get("name") == nm for t in hw.tags]]
        g.plot(ax=ax, color=col, linewidth=2.2)
        c = g.union_all().intersection(area).centroid
        ax.annotate(nm[0].lower() + nm[1:], (c.x, c.y), color=col, fontsize=10, weight="bold",
                    xytext=(8, 8), textcoords="offset points")
    for key, lab in (("rl_l93", "RL  Richard-Lenoir"), ("sa_l93", "SA  Saint-Ambroise")):
        x, y = f[key]
        ax.plot(x, y, "o", color="black", ms=7)
        ax.annotate(lab, (x, y), xytext=(8, -12), textcoords="offset points", fontsize=10, weight="bold")
    ax.set_title(f"Test area: {f['area_km2']:.3f} km²  (EPSG:2154)")
    ax.set_aspect("equal"); ax.set_axis_off()
    b = area.buffer(120).bounds; ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3])
    fig.savefig(REPORTS / "test_area.png", bbox_inches="tight"); plt.close(fig)

    # coverage.png
    cols = np.array(["#7b2cbf", "#1f78b4", "#f4a259", "#d62828"])
    fig, ax = plt.subplots(figsize=(8, 10), dpi=130)
    hw.plot(ax=ax, color="#dddddd", linewidth=0.4)
    gpd.GeoSeries([area]).plot(ax=ax, facecolor="none", edgecolor="#555555", linewidth=1, linestyle="--")
    ax.add_collection(LineCollection(seg_lines, colors=cols[seg_class], linewidths=2.2))
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([0], [0], color=c, lw=3, label=l) for c, l in zip(
        cols, ["city 360", "city other", "volunteer only", "none"])], loc="lower left", title="Set A, photos within 15 m")
    ax.annotate(f"facade candidate:\n{cand['street']}", cand["from"], xytext=(30, 30), textcoords="offset points",
                arrowprops={"arrowstyle": "->"}, fontsize=9)
    for key, lab in (("rl_l93", "RL"), ("sa_l93", "SA")):
        x, y = f[key]; ax.plot(x, y, "o", color="black", ms=5); ax.annotate(lab, (x, y), xytext=(5, 5), textcoords="offset points")
    ax.set_title("Street set A in the test area, by best photo class per 5 m sample")
    ax.set_aspect("equal"); ax.set_axis_off()
    b = area.buffer(60).bounds; ax.set_xlim(b[0], b[2]); ax.set_ylim(b[1], b[3])
    fig.savefig(REPORTS / "coverage.png", bbox_inches="tight"); plt.close(fig)


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: r[k] for k in ("totals", "candidate", "best_360_run", "boxes", "collection")}, indent=1, default=str))
