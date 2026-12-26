"""M2 step 1: building footprints from IGN BD TOPO (layer BDTOPO_V3:batiment) through the Géoplateforme WFS."""
from __future__ import annotations

import json

import geopandas as gpd
import shapely

from . import grid
from .common import INTERIM, RAW_AREA, http_get

WFS = "https://data.geopf.fr/wfs/ows"
LAYER = "BDTOPO_V3:batiment"
PAGE = 1000
OUT = INTERIM / "bdtopo_buildings.gpkg"
KEEP = ["cleabs", "nature", "usage_1", "construction_legere", "etat_de_l_objet", "hauteur", "nombre_d_etages",
        "altitude_minimale_sol", "altitude_minimale_toit", "date_d_apparition", "identifiants_rnb"]


def load() -> gpd.GeoDataFrame:
    if OUT.exists():
        return gpd.read_file(OUT)
    area = grid.build_area()
    x0, y0, x1, y1 = area.buffer(20).bounds
    raw_dir = RAW_AREA / "bdtopo"
    raw_dir.mkdir(parents=True, exist_ok=True)
    feats, start = [], 0
    while True:
        page = raw_dir / f"batiment_{start:06d}.geojson"
        if not page.exists():
            r = http_get(WFS, tag="ign-bdtopo", timeout=300, params={
                "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": LAYER,
                "SRSNAME": "EPSG:2154", "BBOX": f"{x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f},EPSG:2154",
                "OUTPUTFORMAT": "application/json", "COUNT": PAGE, "STARTINDEX": start, "SORTBY": "cleabs"})
            r.raise_for_status()
            json.loads(r.content)
            page.write_bytes(r.content)
        fs = json.loads(page.read_text())["features"]
        feats += fs
        if len(fs) < PAGE:
            break
        start += PAGE
    g = gpd.GeoDataFrame.from_features(feats, crs=2154)[KEEP + ["geometry"]].drop_duplicates("cleabs")
    g["geometry"] = shapely.force_2d(g.geometry.values)
    g["geometry"] = g.geometry.make_valid()
    g = g[g.intersects(area)].reset_index(drop=True)
    g = g.explode(index_parts=False)
    g = g[g.geometry.geom_type == "Polygon"].reset_index(drop=True)
    g["bid"] = [f"{c}_{i}" for c, i in zip(g.cleabs, g.groupby("cleabs").cumcount())]
    g.to_file(OUT, driver="GPKG")
    return g


if __name__ == "__main__":
    g = load()
    print(len(g), "footprint polygons;", g.cleabs.nunique(), "BD TOPO buildings")
    print(g.hauteur.describe()); print(g.etat_de_l_objet.value_counts()); print(g.nature.value_counts().head(8))
