"""Street and park trees: the City's tree register, checked and sized against LiDAR HD.

Position, genus and trunk girth come from the Paris "les-arbres" dataset. Height and crown come from
LiDAR HD vegetation points (classes 4 and 5, medium and high vegetation) more than MIN_ABOVE above the
ground model: each such point is given to the nearest registered tree within REACH, and a tree with
MIN_PTS points or more is "lidar": height = 95th percentile of its points, crown radius = 85th
percentile of their horizontal distance from the trunk, crown base = 10th percentile of their height.
The flight was on 2023-03-03, before leaf-out, so the points are branches; the crown radius is
therefore on the small side for trees in leaf.
A tree with fewer points keeps the register's height if that is plausible, else SAPLING_HEIGHT, and is
marked "register"/"default": it was planted after the flight, is small, or is no longer there.
Trees whose trunk falls inside a building footprint are dropped (register position errors).

The register lists public trees only. Trees in courtyards and private gardens are found in the LiDAR
alone ("lidar-only"): the vegetation points are rasterised to a canopy height model at CHM_RES, and a
local maximum at least PEAK_MIN high, at least PEAK_SPACING from a higher one, outside every building
footprint and clear of every registered tree's crown, with at least PEAK_PTS points in its crown, is
taken as a tree top. Its trunk is placed under the top, which is only roughly where a real trunk is.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy.spatial import cKDTree

from . import grid, heights, infill, lidar, test_area
from .common import INTERIM, RAW, RAW_AREA, TO_WGS, download

URL = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/les-arbres/exports/geojson"
OUT = INTERIM / "trees.gpkg"
VEG = INTERIM / "lidar_vegetation.npz"
MEDIUM_VEG, HIGH_VEG = 4, 5
MIN_ABOVE, REACH, MIN_PTS = 2.5, 6.0, 25
SAPLING_HEIGHT = 5.0
CHM_RES, PEAK_MIN, PEAK_SPACING, PEAK_PTS = 1.0, 4.5, 3.5, 30


def vegetation() -> np.ndarray | None:
    """(n, 3) vegetation points over the build area, read from the tiles already downloaded for M2."""
    if VEG.exists():
        return np.load(VEG)["veg"]
    ts = lidar.tiles()
    if not ts:
        return None
    import laspy
    area = grid.build_area()
    x0, y0, x1, y1 = area.bounds
    acc = []
    for t in ts:
        f = download(t["url_npl"], RAW / "lidar" / t["url_npl"].rsplit("/", 1)[1], tag="ign-lidar", timeout=1800)
        with laspy.open(f) as rd:
            for ch in rd.chunk_iterator(4_000_000):
                cls = np.asarray(ch.classification)
                x, y = np.asarray(ch.x), np.asarray(ch.y)
                m = ((cls == MEDIUM_VEG) | (cls == HIGH_VEG)) & (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
                if m.any():
                    xyz = np.column_stack([x[m], y[m], np.asarray(ch.z)[m]])
                    acc.append(xyz[shapely.contains_xy(area, xyz[:, 0], xyz[:, 1])])
    veg = np.concatenate(acc) if acc else np.zeros((0, 3))
    np.savez(VEG, veg=veg)
    return veg


def canopy() -> dict | None:
    """Canopy height model: highest vegetation point above the ground model per CHM_RES cell (0 where none)."""
    veg = vegetation()
    if veg is None or not len(veg):
        return None
    d = lidar.dtm()
    h = veg[:, 2] - lidar.sample_dtm(d, veg[:, 0], veg[:, 1])
    x0, y0, x1, y1 = grid.build_area().bounds
    nx, ny = int((x1 - x0) / CHM_RES) + 1, int((y1 - y0) / CHM_RES) + 1
    ix = np.clip(((veg[:, 0] - x0) / CHM_RES).astype(int), 0, nx - 1)
    iy = np.clip(((veg[:, 1] - y0) / CHM_RES).astype(int), 0, ny - 1)
    top = np.zeros((ny, nx), np.float32)
    np.maximum.at(top, (iy, ix), np.clip(h, 0, 60).astype(np.float32))
    n = np.zeros((ny, nx), np.int32)
    np.add.at(n, (iy, ix), 1)
    low = np.zeros((ny, nx), np.int32)  # points between 0.4 and 2.5 m: shrubs and hedges
    m = (h > 0.4) & (h < 2.5)
    np.add.at(low, (iy[m], ix[m]), 1)
    return {"x0": x0, "y0": y0, "res": CHM_RES, "top": top, "n": n, "low": low}


def _lidar_only(t: gpd.GeoDataFrame, built) -> list[tuple]:
    from scipy import ndimage
    c = canopy()
    if c is None:
        return []
    top = np.where(c["top"] > MIN_ABOVE, c["top"], 0)
    smooth = ndimage.gaussian_filter(top, 1.0)
    k = int(round(PEAK_SPACING / CHM_RES)) * 2 + 1
    peak = (smooth == ndimage.maximum_filter(smooth, size=k)) & (top >= PEAK_MIN)
    iy, ix = np.nonzero(peak)
    px, py = c["x0"] + (ix + 0.5) * CHM_RES, c["y0"] + (iy + 0.5) * CHM_RES
    keep = ~shapely.contains_xy(built, px, py) & shapely.contains_xy(grid.build_area(), px, py)
    if len(t):
        dist, j = cKDTree(np.column_stack([t.geometry.x, t.geometry.y])).query(np.column_stack([px, py]))
        keep &= dist > np.maximum(t.crown_r.values[j], 2.5) + 1.0
    px, py, iy, ix = px[keep], py[keep], iy[keep], ix[keep]
    if not len(px):
        return []
    # every canopy cell goes to its nearest tree top, registered trees included, to size the crowns
    cy, cx = np.nonzero(top > 0)
    cxy = np.column_stack([c["x0"] + (cx + 0.5) * CHM_RES, c["y0"] + (cy + 0.5) * CHM_RES])
    tops = np.concatenate([np.column_stack([px, py]), np.column_stack([t.geometry.x, t.geometry.y])]) if len(t) else np.column_stack([px, py])
    dist, j = cKDTree(tops).query(cxy, distance_upper_bound=REACH)
    ok = np.isfinite(dist) & (j < len(px))
    cells = np.bincount(j[ok], minlength=len(px))
    pts = np.bincount(j[ok], weights=c["n"][cy[ok], cx[ok]], minlength=len(px))
    d = lidar.dtm()
    ground = lidar.sample_dtm(d, px, py)
    rows = []
    for i in range(len(px)):
        if pts[i] < PEAK_PTS:
            continue
        h = float(np.clip(top[iy[i], ix[i]], 3.0, 40.0))
        r = float(np.clip(np.sqrt(cells[i] * CHM_RES ** 2 / np.pi), 1.2, 5.5))
        rows.append((f"L{len(rows)}", h, r, float(np.clip(h * 0.4, 2.2, h * 0.55)), float(np.clip(h * 0.012, 0.06, 0.4)),
                     float(ground[i]), "lidar-only", int(pts[i]), shapely.Point(px[i], py[i])))
    return rows


def load() -> gpd.GeoDataFrame:
    if OUT.exists():
        return gpd.read_file(OUT)
    area = grid.build_area()
    x0, y0, x1, y1 = area.buffer(20).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    raw = download(URL, RAW_AREA / "paris" / "arbres.geojson", tag="paris-opendata", timeout=900,
                   params={"where": f"in_bbox(geo_point_2d, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    t = gpd.read_file(raw).to_crs(2154)
    t = t[t.within(area)].reset_index(drop=True)
    built = shapely.union_all(list(heights.load().geometry.values) + list(infill.load().geometry.values))
    t = t[~shapely.contains_xy(built, t.geometry.x, t.geometry.y)].reset_index(drop=True)
    xy = np.column_stack([t.geometry.x, t.geometry.y])
    d = lidar.dtm() if lidar.points() is not None else None
    ground = lidar.sample_dtm(d, xy[:, 0], xy[:, 1]) if d is not None else np.zeros(len(t))
    reg_h = np.nan_to_num(np.asarray(t.get("hauteurenm", 0), dtype=float))
    girth = np.nan_to_num(np.asarray(t.get("circonferenceencm", 0), dtype=float))
    rows = []
    veg = vegetation() if d is not None else None
    per = [np.zeros((0, 2))] * len(t)
    if veg is not None and len(veg) and len(t):
        above = veg[:, 2] - lidar.sample_dtm(d, veg[:, 0], veg[:, 1])
        veg, above = veg[above > MIN_ABOVE], above[above > MIN_ABOVE]
        dist, idx = cKDTree(xy).query(veg[:, :2], distance_upper_bound=REACH)
        ok = np.isfinite(dist)
        order = np.argsort(idx[ok], kind="stable")
        ids, dd, hh = idx[ok][order], dist[ok][order], above[ok][order]
        cuts = np.searchsorted(ids, np.arange(len(t) + 1))
        per = [np.column_stack([dd[a:b], hh[a:b]]) for a, b in zip(cuts[:-1], cuts[1:])]
    for i in range(len(t)):
        p = per[i]
        if len(p) >= MIN_PTS:
            h, r, base, src = np.percentile(p[:, 1], 95), np.percentile(p[:, 0], 85), np.percentile(p[:, 1], 10), "lidar"
        elif 2.0 <= reg_h[i] <= 35.0:
            h, r, base, src = reg_h[i], reg_h[i] * 0.22, reg_h[i] * 0.4, "register"
        else:
            h, r, base, src = SAPLING_HEIGHT, 1.1, 2.2, "default"
        h = float(np.clip(h, 3.0, 40.0))
        r = float(np.clip(r, 1.0, 6.5))
        base = float(np.clip(base, 2.2, h * 0.55))
        # girth is measured at 1.3 m; 0 or absurd values fall back to a trunk in proportion to the height
        tr = girth[i] / 100 / (2 * np.pi) if 15 <= girth[i] <= 500 else h * 0.012
        rows.append((h, r, base, float(np.clip(tr, 0.06, 0.8)), float(ground[i]), src, len(p)))
    for k, col in enumerate(["height", "crown_r", "crown_base", "trunk_r", "ground_z", "source", "n_pts"]):
        t[col] = [r[k] for r in rows]
    t["in_test_area"] = t.within(test_area.polygon()).values
    keep = [c for c in ["idbase", "libellefrancais", "genre", "espece", "domanialite", "stadedeveloppement"] if c in t.columns]
    t = t[keep + ["height", "crown_r", "crown_base", "trunk_r", "ground_z", "source", "n_pts", "in_test_area", "geometry"]]
    t["idbase"] = t["idbase"].astype(str)
    extra = _lidar_only(t, built) if d is not None else []
    if extra:
        e = gpd.GeoDataFrame(extra, columns=["idbase", "height", "crown_r", "crown_base", "trunk_r", "ground_z", "source", "n_pts", "geometry"],
                             geometry="geometry", crs=2154)
        e["in_test_area"] = e.within(test_area.polygon()).values
        t = gpd.GeoDataFrame(pd.concat([t, e], ignore_index=True), geometry="geometry", crs=2154)
    t.to_file(OUT, driver="GPKG")
    return t


if __name__ == "__main__":
    t = load()
    a = t[t.in_test_area]
    print(len(t), "trees in the build area;", len(a), "in the test area")
    print("sources (test area):", a.source.value_counts().to_dict())
    print("height p10/50/90:", a.height.quantile([.1, .5, .9]).round(1).tolist(),
          "crown radius p10/50/90:", a.crown_r.quantile([.1, .5, .9]).round(1).tolist())
    if "genre" in a: print("genera:", a.genre.value_counts().head(8).to_dict())
    if "domanialite" in a: print("where:", a.domanialite.value_counts().to_dict())
