"""M1 step 1: the district polygon (11th arrondissement) from the City of Paris open data."""
from __future__ import annotations

import geopandas as gpd

from .common import RAW, INTERIM, StopAndReport, download

URL = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/arrondissements/exports/geojson"
EXPECTED_KM2 = 3.67


def load() -> gpd.GeoDataFrame:
    out = INTERIM / "district.gpkg"
    if out.exists():
        return gpd.read_file(out)
    raw = download(URL, RAW / "paris" / "arrondissement_11.geojson", params={"where": "c_ar=11"}, tag="paris-opendata")
    g = gpd.read_file(raw)
    if len(g) != 1:
        raise StopAndReport(f"expected one arrondissement feature, got {len(g)}")
    g = g.to_crs(2154)[["c_ar", "l_aroff", "geometry"]]
    km2 = g.geometry.iloc[0].area / 1e6
    if abs(km2 - EXPECTED_KM2) / EXPECTED_KM2 > 0.03:
        raise StopAndReport(f"district area {km2:.4f} km2 is not within 3% of {EXPECTED_KM2}")
    g.to_file(out, driver="GPKG")
    return g


def polygon():
    return load().geometry.iloc[0]


if __name__ == "__main__":
    print(f"district area: {polygon().area / 1e6:.4f} km2")
