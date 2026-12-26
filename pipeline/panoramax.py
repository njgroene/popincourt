"""M1 step 5: metadata for every Panoramax item inside the test area buffered by 30 m.

First choice (used): the weekly GeoParquet export, read remotely. The file is spatially sorted, so the
footer's row-group statistics on `bbox` select a handful of row groups; only those, and only the
metadata columns, are fetched by HTTP range request. The API fallback (`/search` per 100 m cell with
quadtree splitting) is implemented in `fetch_via_api` and used only if the export cannot be read.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import shapely

from . import test_area
from .common import INTERIM, PANORAMAX_API, RAW_AREA, TO_L93, TO_WGS, http_get
from .rangefile import HttpRangeFile

EXPORT = "https://api.panoramax.xyz/data/geoparquet/panoramax.parquet"
ITEMS = INTERIM / "panoramax_items.parquet"
CITY_PROVIDER = "Immergis pour la Ville de Paris"
COLUMNS = ["id", "bbox", "collection", "datetime", "license", "view:azimuth", "pers:interior_orientation",
           "providers", "instance"]


def _wgs_bbox(poly):
    x0, y0, x1, y1 = poly.bounds
    xs, ys = TO_WGS.transform([x0, x0, x1, x1], [y0, y1, y0, y1])
    return min(xs), min(ys), max(xs), max(ys)


def fetch_via_export(area30) -> pa.Table:
    box = _wgs_bbox(area30)
    cache_dir = RAW_AREA / "panoramax"
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta_file = cache_dir / "export_meta.json"
    f = pf = None

    def remote():
        nonlocal f, pf
        if pf is None:
            f = HttpRangeFile(EXPORT, "panoramax-geoparquet")
            pf = pq.ParquetFile(f, pre_buffer=True)
        return pf

    if meta_file.exists():
        meta = json.loads(meta_file.read_text())
    else:
        md = remote().metadata
        names = [md.row_group(0).column(i).path_in_schema for i in range(md.row_group(0).num_columns)]
        ix = {n: i for i, n in enumerate(names)}
        groups = []
        for g in range(md.num_row_groups):
            rg = md.row_group(g)
            s = {k: rg.column(ix["bbox." + k]).statistics for k in ("xmin", "ymin", "xmax", "ymax")}
            if any(v is None or not v.has_min_max for v in s.values()) or (
                    s["xmin"].min <= box[2] and s["xmax"].max >= box[0] and s["ymin"].min <= box[3] and s["ymax"].max >= box[1]):
                groups.append(g)
        meta = {"url": EXPORT, "size": f.size, "etag": f.etag, "last_modified": f.last_modified,
                "rows": md.num_rows, "row_groups": md.num_row_groups, "bbox": box, "selected_row_groups": groups}
        meta_file.write_text(json.dumps(meta, indent=2))

    parts = []
    for g in meta["selected_row_groups"]:
        part = cache_dir / f"export_rowgroup_{g}.parquet"
        if not part.exists():
            t = remote().read_row_group(g, columns=COLUMNS)
            bb = t["bbox"].combine_chunks()
            x, y = bb.field("xmin").to_numpy(), bb.field("ymin").to_numpy()
            keep = (x >= box[0]) & (x <= box[2]) & (y >= box[1]) & (y <= box[3])
            pq.write_table(t.filter(pa.array(keep)), part)
        parts.append(pq.read_table(part))
    return pa.concat_tables(parts)


def fetch_via_api(area30) -> pd.DataFrame:  # pragma: no cover - fallback, not used when the export works
    """Fallback: /search per 100 m cell; a cell returning exactly `limit` items is split in four down to
    12 m, then by date halves."""
    limit = 1000
    x0, y0, x1, y1 = area30.bounds
    todo = [(x, y, 100.0, None) for x in np.arange(x0, x1, 100) for y in np.arange(y0, y1, 100)
            if area30.intersects(shapely.box(x, y, x + 100, y + 100))]
    feats = {}
    while todo:
        x, y, s, dt = todo.pop()
        lo = TO_WGS.transform(x, y); hi = TO_WGS.transform(x + s, y + s)
        params = {"bbox": f"{lo[0]:.7f},{lo[1]:.7f},{hi[0]:.7f},{hi[1]:.7f}", "limit": limit}
        if dt:
            params["datetime"] = f"{dt[0].isoformat()}Z/{dt[1].isoformat()}Z"
        r = http_get(PANORAMAX_API + "/search", params=params, tag="panoramax-search")
        r.raise_for_status()
        fs = r.json()["features"]
        if len(fs) == limit:
            if s > 12:
                h = s / 2
                todo += [(x, y, h, dt), (x + h, y, h, dt), (x, y + h, h, dt), (x + h, y + h, h, dt)]
                continue
            a, b = dt or (pd.Timestamp("1990-01-01"), pd.Timestamp.utcnow().tz_localize(None))
            if (b - a) > pd.Timedelta(hours=1):
                mid = a + (b - a) / 2
                todo += [(x, y, s, (a, mid)), (x, y, s, (mid, b))]
                continue
        for ft in fs:
            feats[ft["id"]] = ft
    rows = []
    for ft in feats.values():
        p = ft["properties"]; io_ = p.get("pers:interior_orientation") or {}
        dims = io_.get("sensor_array_dimensions") or [None, None]
        rows.append(dict(id=ft["id"], lon=ft["geometry"]["coordinates"][0], lat=ft["geometry"]["coordinates"][1],
                         datetime=pd.Timestamp(p["datetime"]).tz_convert(None), azimuth=p.get("view:azimuth"),
                         field_of_view=io_.get("field_of_view"), sensor_width=dims[0], sensor_height=dims[1],
                         camera_model=io_.get("camera_model"), licence=p.get("license"), collection_id=ft.get("collection"),
                         provider_names=[x["name"] for x in ft.get("providers", [])],
                         source_instance=(p.get("geovisio:instance") or "")))
    return pd.DataFrame(rows)


def _flatten(t: pa.Table) -> pd.DataFrame:
    bb = t["bbox"].combine_chunks()
    io_ = t["pers:interior_orientation"].combine_chunks()
    dims = io_.field("sensor_array_dimensions").to_pylist()
    return pd.DataFrame({
        "id": t["id"].to_pylist(),
        "lon": bb.field("xmin").to_numpy(), "lat": bb.field("ymin").to_numpy(),
        "datetime": t["datetime"].to_pandas(),
        "azimuth": t["view:azimuth"].to_pandas(),
        "field_of_view": io_.field("field_of_view").to_pandas(),
        "sensor_width": pd.array([d[0] if d else None for d in dims], dtype="Int32"),
        "sensor_height": pd.array([d[1] if d and len(d) > 1 else None for d in dims], dtype="Int32"),
        "camera_model": io_.field("camera_model").to_pylist(),
        "licence": t["license"].to_pylist(),
        "collection_id": t["collection"].to_pylist(),
        "provider_names": [[p["name"] for p in (ps or [])] for ps in t["providers"].to_pylist()],
        "source_instance": [(i or {}).get("name") for i in t["instance"].to_pylist()],
    })


def items() -> pd.DataFrame:
    """Items inside the test area buffered by 30 m, with local Lambert-93 x/y and class flags added."""
    if not ITEMS.exists():
        area30 = test_area.polygon().buffer(30)
        try:
            df = _flatten(fetch_via_export(area30))
            method = "geoparquet-export"
        except Exception as e:  # remote querying impossible -> API fallback
            print("GeoParquet export failed, using API fallback:", repr(e))
            df = fetch_via_api(area30)
            method = "api-search"
        x, y = TO_L93.transform(df.lon.to_numpy(), df.lat.to_numpy())
        inside = shapely.contains_xy(area30, x, y)
        df = df[inside].drop_duplicates("id").reset_index(drop=True)
        df.attrs = {}
        df.to_parquet(ITEMS, index=False)
        (INTERIM / "panoramax_method.txt").write_text(method)
    df = pd.read_parquet(ITEMS)
    df["x"], df["y"] = TO_L93.transform(df.lon.to_numpy(), df.lat.to_numpy())
    df["city"] = np.array([CITY_PROVIDER in list(p) for p in df.provider_names]) & (df.licence == "etalab-2.0").to_numpy()
    df["is360"] = df.field_of_view == 360
    return df


if __name__ == "__main__":
    d = items()
    print(len(d), "items;", int(d.city.sum()), "city;", int((d.city & d.is360).sum()), "city 360;",
          int((~d.city & d.is360).sum()), "volunteer 360")
    print(d.groupby(["city", "camera_model", "field_of_view"], dropna=False).size().sort_values(ascending=False).head(15))
    print(d[d.city].groupby([d.datetime.dt.date, "collection_id", "source_instance"]).size())
    print(d.licence.value_counts())
