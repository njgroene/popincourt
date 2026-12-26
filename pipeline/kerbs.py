"""Surveyed kerbs: pavements, central reservations and traffic islands from the City's street plan.

These layers are closed outlines (unlike the furniture layers of the same plan, which are loose
strokes), so they are used as they come: their union is the ground that is not carriageway. The
carriageway itself is not a layer of the plan; the export takes it as the street space left over
between these outlines along the roads OpenStreetMap maps for vehicles.
"""
from __future__ import annotations

import geopandas as gpd
import shapely

from . import grid
from .common import RAW_AREA, TO_WGS, download
from .furniture import API

LAYERS = {
    "pavements": "plan-de-voirie-trottoirs-emprises",
    "medians": "plan-de-voirie-terre-pleins",
    "islands": "plan-de-voirie-ilots-directionnels",
    "mixed": "plan-de-voirie-aires-mixtes-vehicules-et-pietons",
    "cycle": "plan-de-voirie-pistes-cyclables-et-couloirs-de-bus",
    "separators": "plan-de-voirie-separateurs-franchisssement-stationnement",
    "crossings": "plan-de-voirie-passages-pietons",
}


def layer(key: str) -> gpd.GeoDataFrame:
    x0, y0, x1, y1 = grid.build_area().buffer(20).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    f = download(API.format(LAYERS[key]), RAW_AREA / "paris" / f"kerbs_{key}.geojson", tag="paris-opendata", timeout=900,
                 params={"where": f"in_bbox(geo_point_2d, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    g = gpd.read_file(f).to_crs(2154)
    return g[g.intersects(grid.build_area().buffer(20))]


def raised() -> shapely.Geometry:
    """Everything the plan draws as standing above the carriageway: pavements, reservations, islands, and
    the kerbed strips that part a cycle track or a parking lane from the traffic (bus shelters stand on them)."""
    return shapely.union_all([g.buffer(0) for k in ("pavements", "medians", "islands", "separators") for g in layer(k).geometry.values])


def mixed() -> shapely.Geometry:
    """Surfaces shared by vehicles and people on foot; drawn as pavement."""
    return shapely.union_all([g.buffer(0) for g in layer("mixed").geometry.values])


def cycle_tracks() -> shapely.Geometry:
    g = layer("cycle")
    return shapely.union_all([p.buffer(0) for p in g[g.lib_classe == "Piste cyclable"].geometry.values])


def zebra(roadway, axes) -> shapely.Geometry:
    """Painted bands of the pedestrian crossings: 0.5 m bands 0.5 m apart, lying along the traffic, inside
    each surveyed crossing where it lies on the carriageway. The plan gives the outline of a crossing,
    not its bands."""
    import numpy as np
    from shapely.geometry import Polygon
    out = []
    for p in layer("crossings").geometry.values:
        p = p.buffer(0).intersection(roadway)
        if p.is_empty or p.area < 4:
            continue
        q = np.asarray(p.minimum_rotated_rectangle.exterior.coords)[:4]
        e0, e1 = q[1] - q[0], q[2] - q[1]
        c = p.centroid
        # direction of the traffic: the side of the outline best aligned with the nearest road line
        near = min(getattr(axes, "geoms", [axes]), key=lambda g: g.distance(c))
        s = near.project(c)
        t0, t1 = near.interpolate(max(s - 1, 0)), near.interpolate(min(s + 1, near.length))
        t = np.array([t1.x - t0.x, t1.y - t0.y]); t /= max(np.hypot(*t), 1e-6)
        along, across = (e0, e1) if abs(e0 @ t) / np.hypot(*e0) > abs(e1 @ t) / np.hypot(*e1) else (e1, e0)
        La, Lc = np.hypot(*along), np.hypot(*across)
        if La < 1.5 or Lc < 2:
            continue
        ua, uc = along / La, across / Lc
        o = q.mean(0) - ua * La / 2 - uc * Lc / 2
        n = int((Lc - 0.3) // 1.0)
        start = (Lc - (n * 1.0 - 0.5)) / 2
        for k in range(n):
            b = o + uc * (start + k * 1.0)
            band = Polygon([b + ua * 0.25, b + ua * (La - 0.25), b + ua * (La - 0.25) + uc * 0.5, b + ua * 0.25 + uc * 0.5])
            out.append(band.intersection(p.buffer(-0.15)))
    return shapely.union_all([g for g in out if not g.is_empty] or [Polygon()])
