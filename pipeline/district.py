"""The district: the arrondissement(s) the area lies in, from the City of Paris open data.

One file per arrondissement, shared by every area. The district bounds the OpenStreetMap extract and
clips the area's outline."""
from __future__ import annotations

import geopandas as gpd
import pandas as pd
import shapely

from . import area
from .common import INTERIM, RAW, StopAndReport, download

URL = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/arrondissements/exports/geojson"


def load() -> gpd.GeoDataFrame:
    out = INTERIM / "district.gpkg"
    if out.exists():
        return gpd.read_file(out)
    parts = []
    for n in area.ARRONDISSEMENTS:
        raw = download(URL, RAW / "paris" / f"arrondissement_{n}.geojson", params={"where": f"c_ar={n}"}, tag="paris-opendata")
        g = gpd.read_file(raw)
        if len(g) != 1:
            raise StopAndReport(f"expected one feature for arrondissement {n}, got {len(g)}")
        parts.append(g.to_crs(2154)[["c_ar", "l_aroff", "geometry"]])
    g = pd.concat(parts, ignore_index=True)
    km2 = g.geometry.area.sum() / 1e6
    want = area.get("district_km2")
    if want and abs(km2 - want) / want > 0.03:
        raise StopAndReport(f"district area {km2:.4f} km2 is not within 3% of {want}")
    g.to_file(out, driver="GPKG")
    return g


def polygon():
    """The district as one polygon (touching arrondissements merge; gaps under a metre are closed)."""
    g = load().geometry.values
    return g[0] if len(g) == 1 else shapely.union_all(list(g)).buffer(0.5).buffer(-0.5)


if __name__ == "__main__":
    print(f"district area: {polygon().area / 1e6:.4f} km2")
