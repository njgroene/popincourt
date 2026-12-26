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
from .common import RAW, TO_WGS, download
from .furniture import API

LAYERS = {
    "pavements": "plan-de-voirie-trottoirs-emprises",
    "medians": "plan-de-voirie-terre-pleins",
    "islands": "plan-de-voirie-ilots-directionnels",
    "mixed": "plan-de-voirie-aires-mixtes-vehicules-et-pietons",
    "cycle": "plan-de-voirie-pistes-cyclables-et-couloirs-de-bus",
}


def layer(key: str) -> gpd.GeoDataFrame:
    x0, y0, x1, y1 = grid.build_area().buffer(20).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    f = download(API.format(LAYERS[key]), RAW / "paris" / f"kerbs_{key}.geojson", tag="paris-opendata", timeout=900,
                 params={"where": f"in_bbox(geo_point_2d, {lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f})"})
    g = gpd.read_file(f).to_crs(2154)
    return g[g.intersects(grid.build_area().buffer(20))]


def raised() -> shapely.Geometry:
    """Everything the plan draws as standing above the carriageway: pavements, reservations, islands."""
    return shapely.union_all([g.buffer(0) for k in ("pavements", "medians", "islands") for g in layer(k).geometry.values])


def mixed() -> shapely.Geometry:
    """Surfaces shared by vehicles and people on foot; drawn as pavement."""
    return shapely.union_all([g.buffer(0) for g in layer("mixed").geometry.values])


def cycle_tracks() -> shapely.Geometry:
    g = layer("cycle")
    return shapely.union_all([p.buffer(0) for p in g[g.lib_classe == "Piste cyclable"].geometry.values])
