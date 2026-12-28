"""IGN aerial orthophotos (BD ORTHO, 20 cm) over the build area: true colour and colour infrared.

Used only to classify ground cover (pipeline/groundcover.py). The images stay under data/raw and are
never shipped; no pixel of them reaches the cells.
Fetched from the Géoplateforme raster WMS in TILE-metre squares on a fixed grid, lossless (GeoTIFF). The
grid is the same for every area, so the squares are kept once for all of them (shared.py): an area fetches
only the squares no other area has.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import grid, shared
from .common import download

WMS = "https://data.geopf.fr/wms-r/wms"
LAYERS = {"rgb": "ORTHOIMAGERY.ORTHOPHOTOS", "irc": "ORTHOIMAGERY.ORTHOPHOTOS.IRC"}
TILE, RES = 500, 0.2
DIR = "ign/ortho"            # under data/raw: shared between areas
Image.MAX_IMAGE_PIXELS = None


def tiles() -> list[tuple[int, int]]:
    """Lower-left corners (Lambert-93 metres) of the tiles that touch the build area."""
    import shapely
    area = grid.build_area()
    x0, y0, x1, y1 = area.bounds
    out = []
    for tx in range(int(x0 // TILE) * TILE, int(x1) + 1, TILE):
        for ty in range(int(y0 // TILE) * TILE, int(y1) + 1, TILE):
            if area.intersects(shapely.box(tx, ty, tx + TILE, ty + TILE)):
                out.append((tx, ty))
    return out


def tile(kind: str, tx: int, ty: int) -> np.ndarray:
    """(rows, cols, 3) uint8, row 0 at the north edge. irc bands are near infrared, red, green."""
    n = int(TILE / RES)
    f = download(WMS, shared.folder(DIR) / f"{kind}_{tx}_{ty}.tif", tag="ign-ortho", timeout=600, params={
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": LAYERS[kind], "STYLES": "",
        "CRS": "EPSG:2154", "BBOX": f"{tx},{ty},{tx + TILE},{ty + TILE}", "WIDTH": n, "HEIGHT": n, "FORMAT": "image/geotiff"})
    return np.asarray(Image.open(f).convert("RGB"))


if __name__ == "__main__":
    ts = tiles()
    for tx, ty in ts:
        for k in LAYERS:
            a = tile(k, tx, ty)
    print(len(ts), "tiles", a.shape)
