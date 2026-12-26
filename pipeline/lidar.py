"""M2 steps 2 and 5: IGN LiDAR HD point clouds for the build area.

Tiles are found through the WFS layer IGNF_LIDAR-HD_METADONNEE:metadata (attribute `url_npl` is the
COPC LAZ download address). From each tile only ground (class 2) and building (class 6) points inside
the build area are kept, in data/interim/lidar_points.npz. A ground model (DTM) on a regular grid is
derived from the ground points.
"""
from __future__ import annotations

import json

import numpy as np
import shapely
from scipy import ndimage

from . import grid
from .common import INTERIM, RAW, RAW_AREA, TO_WGS, download, http_get

WFS = "https://data.geopf.fr/wfs/ows"
LAYER = "IGNF_LIDAR-HD_METADONNEE:metadata"
POINTS = INTERIM / "lidar_points.npz"
DTM = INTERIM / "dtm.npz"
TILES = RAW_AREA / "lidar" / "tiles.json"   # which tiles this area needs; the tiles themselves are shared
DTM_RES = 2.0
FAULT_WINDOW, FAULT_STEP = 26.0, 0.5   # see dtm(): metres
GROUND, BUILDING = 2, 6


def tiles() -> list[dict]:
    """LiDAR HD tiles intersecting the build area. Empty list = LiDAR HD unavailable here."""
    if TILES.exists():
        return json.loads(TILES.read_text())
    area = grid.build_area()
    x0, y0, x1, y1 = area.bounds
    r = http_get(WFS, tag="ign-lidar-index", params={
        "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": LAYER, "SRSNAME": "EPSG:2154",
        "BBOX": f"{x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f},EPSG:2154", "OUTPUTFORMAT": "application/json", "COUNT": 100})
    r.raise_for_status()
    out = []
    for f in r.json()["features"]:
        p = f["properties"]
        if not p.get("url_npl") or not shapely.geometry.shape(f["geometry"]).buffer(-1).intersects(area):
            continue
        out.append({k: p.get(k) for k in ("coordonnees_nw", "url_npl", "nombre_points", "date_debut_acquisition",
                                          "date_fin_acquisition", "date_edition", "procede_classement", "code_mission")})
    TILES.parent.mkdir(parents=True, exist_ok=True)
    TILES.write_text(json.dumps(out, indent=2))
    return out


def points() -> dict[str, np.ndarray] | None:
    """{'ground': (n,3), 'building': (n,3)} float64 Lambert-93 + IGN69 altitude, or None if no LiDAR."""
    if POINTS.exists():
        z = np.load(POINTS)
        return {"ground": z["ground"], "building": z["building"]}
    ts = tiles()
    if not ts:
        return None
    import laspy
    area = grid.build_area()
    x0, y0, x1, y1 = area.bounds
    acc = {GROUND: [], BUILDING: []}
    for t in ts:
        f = download(t["url_npl"], RAW / "lidar" / t["url_npl"].rsplit("/", 1)[1], tag="ign-lidar", timeout=1800)
        with laspy.open(f) as rd:
            for ch in rd.chunk_iterator(4_000_000):
                cls = np.asarray(ch.classification)
                x, y = np.asarray(ch.x), np.asarray(ch.y)
                m = ((cls == GROUND) | (cls == BUILDING)) & (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
                if not m.any():
                    continue
                xyz = np.column_stack([x[m], y[m], np.asarray(ch.z)[m]])
                inside = shapely.contains_xy(area, xyz[:, 0], xyz[:, 1])
                c = cls[m][inside]
                xyz = xyz[inside]
                for k in acc:
                    acc[k].append(xyz[c == k])
    g, b = np.concatenate(acc[GROUND]), np.concatenate(acc[BUILDING])
    np.savez(POINTS, ground=g, building=b)
    return {"ground": g, "building": b}


def dtm() -> dict:
    """Ground model on a DTM_RES grid over the build area bounds: {'x0','y0','res','z'} with z[row=y, col=x].
    Cells with no ground return (under buildings) are filled from the nearest measured cell, then smoothed."""
    if DTM.exists():
        d = np.load(DTM)
        if "faults" in d:    # a ground model from before faults were taken out is built again
            return {"x0": float(d["x0"]), "y0": float(d["y0"]), "res": float(d["res"]), "z": d["z"], "measured": d["measured"], "faults": d["faults"]}
    p = points()
    area = grid.build_area()
    x0, y0, x1, y1 = area.buffer(10).bounds
    nx, ny = int(np.ceil((x1 - x0) / DTM_RES)) + 1, int(np.ceil((y1 - y0) / DTM_RES)) + 1
    if p is None:
        raise RuntimeError("no LiDAR; caller must use the flat-ground fallback")
    g = p["ground"]
    # value at grid node = mean of ground points in the DTM_RES square centred on the node
    ix = np.clip(np.rint((g[:, 0] - x0) / DTM_RES).astype(int), 0, nx - 1)
    iy = np.clip(np.rint((g[:, 1] - y0) / DTM_RES).astype(int), 0, ny - 1)
    s = np.zeros((ny, nx)); n = np.zeros((ny, nx))
    np.add.at(s, (iy, ix), g[:, 2]); np.add.at(n, (iy, ix), 1)
    measured = n >= 3
    raw = np.where(measured, s / np.maximum(n, 1), np.nan)
    fill = lambda ok: raw[tuple(ndimage.distance_transform_edt(~ok, return_distances=False, return_indices=True))]
    # Faults: returns classed as ground that are not the ground one walks on (a courtyard slab a storey
    # up, a car-park ramp, a sunken yard, a low roof). They made mounds and pits several metres high
    # against the fronts. A city's ground is smooth at street scale, so a cell that leaves the median of
    # its FAULT_WINDOW surroundings by more than FAULT_STEP is dropped and filled from its neighbours.
    # A plain slope has no such cells; a real terrace, stair or quay wall is flattened with the faults.
    ok, w = measured.copy(), int(round(FAULT_WINDOW / DTM_RES)) | 1
    for _ in range(3):
        base = ndimage.median_filter(fill(ok), size=w)
        bad = ok & (np.abs(raw - base) > FAULT_STEP)
        if not bad.any():
            break
        ok &= ~ndimage.binary_dilation(bad)      # the rim of a fault is a slope between the two levels
    faults = measured & ~ok
    z = ndimage.gaussian_filter(fill(ok), 2.0)  # street-scale smoothing: kerbs and noise out, slopes kept
    np.savez(DTM, x0=x0, y0=y0, res=DTM_RES, z=z.astype(np.float32), measured=ok, faults=faults)
    return {"x0": x0, "y0": y0, "res": DTM_RES, "z": z.astype(np.float32), "measured": ok, "faults": faults}


def sample_dtm(d: dict, x, y) -> np.ndarray:
    """Bilinear ground altitude at Lambert-93 points."""
    z = d["z"]
    fx = np.clip((np.asarray(x, float) - d["x0"]) / d["res"], 0, z.shape[1] - 1.001)
    fy = np.clip((np.asarray(y, float) - d["y0"]) / d["res"], 0, z.shape[0] - 1.001)
    ix, iy = fx.astype(int), fy.astype(int)
    tx, ty = fx - ix, fy - iy
    return (z[iy, ix] * (1 - tx) * (1 - ty) + z[iy, ix + 1] * tx * (1 - ty)
            + z[iy + 1, ix] * (1 - tx) * ty + z[iy + 1, ix + 1] * tx * ty)


if __name__ == "__main__":
    print(json.dumps(tiles(), indent=1))
    p = points()
    if p:
        print({k: v.shape for k, v in p.items()})
        d = dtm()
        print("dtm", d["z"].shape, float(d["z"].min()), float(d["z"].max()), "measured fraction", float(d["measured"].mean()))
