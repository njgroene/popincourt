"""How busy each street usually is, hour by hour: the City of Paris's counts.

Nothing here is live. The City publishes its counts a day late, so what they give is the usual week: for each
counted stretch of street, the cars that pass in each hour of each weekday (road sensors), and for each bicycle
counter the bicycles. The viewer runs on the Paris clock already; with these it can put more traffic on a boulevard
at six in the evening than in a side street at three in the morning. Nobody counts the pavements: walkers go by
rule (what is open, the markets, the métro entrances).

Three requests an area, each kept for good:
  - the counted stretches of street that touch the area (their lines), from the sensors' register;
  - the hourly counts of the last WEEKS weeks on those stretches: the flow and the share of the hour the sensor
    was occupied, cut to the area and to four columns on the City's side;
  - the hourly counts of the bicycle counters in the area over the same weeks.
"""
from __future__ import annotations

from .common import RAW_AREA

WEEKS = 8                          # the usual week is the mean of this many
EXPORT = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/{}/exports/{}"
SOURCES = {   # tag -> (dataset, format, file, what the plan says of it, requests, MB per km2 of the area's box, MB whatever its size)
    "paris-traffic-arcs": ("referentiel-comptages-routiers", "geojson", "arcs.geojson",
                           "the stretches of street the City's road sensors count, as lines", 1, 0.08, 0.2),
    "paris-traffic-counts": ("comptages-routiers-permanents", "csv", "traffic.csv",
                             f"cars an hour on each counted stretch over the last {WEEKS} weeks: the usual week of each street", 1, 2.2, 1.0),
    "paris-bike-counts": ("comptage-velo-donnees-compteurs", "csv", "bikes.csv",
                          f"bicycles an hour at each counter over the last {WEEKS} weeks", 1, 0.25, 0.3),
}
DIR = RAW_AREA / "busyness"


def _box() -> str:
    """The build area's box, as the City's API wants it: south, west, north, east."""
    from . import grid
    from .common import TO_WGS
    x0, y0, x1, y1 = grid.build_area().buffer(30).bounds
    lo, hi = TO_WGS.transform(x0, y0), TO_WGS.transform(x1, y1)
    return f"{lo[1]:.6f}, {lo[0]:.6f}, {hi[1]:.6f}, {hi[0]:.6f}"


def _since() -> str:
    """The day the weeks start on: fixed by the first fetch, so that a run made again asks for the same."""
    import datetime
    f = DIR / "since.txt"
    if not f.exists():
        DIR.mkdir(parents=True, exist_ok=True)
        f.write_text((datetime.date.today() - datetime.timedelta(weeks=WEEKS, days=2)).isoformat())
    return f.read_text().strip()


def fetch(tag: str):
    """One of the three files, fetched once."""
    from .common import download
    dataset, fmt, name, *_ = SOURCES[tag]
    box, since = _box(), _since()
    params = {
        "paris-traffic-arcs": {"where": f"in_bbox(geo_point_2d, {box})"},
        "paris-traffic-counts": {"where": f"in_bbox(geo_point_2d, {box}) and t_1h >= date'{since}'", "select": "iu_ac,t_1h,q,k", "delimiter": ";"},
        "paris-bike-counts": {"where": f"in_bbox(coordinates, {box}) and date >= date'{since}'", "select": "id_compteur,nom_compteur,date,sum_counts,coordinates", "delimiter": ";"},
    }[tag]
    return download(EXPORT.format(dataset, fmt), DIR / name, tag=tag, timeout=900, params=params)


HOUR_SHIFT = 1  # h: the City stamps an hour's count with the hour it ends at


def run() -> dict:
    """The usual week of every counted street and bicycle counter of the area: out/busyness.json.
    {'arcs': [{'id', 'name', 'line': [[x, y], ...], 'week': 168 cars an hour, Monday 0 h first}], 'bikes': [{'id', 'name',
    'at': [x, y], 'week': 168}], 'city': {'cars': 168, 'bikes': 168} (each the area's mean, 1.0 = its busiest hour)}."""
    import json
    import geopandas as gpd
    import numpy as np
    import pandas as pd
    from . import area, grid, issues
    from .common import OUT, TO_L93, load_origin
    out_file, stats_file = OUT / "busyness.json", OUT / "busyness_stats.json"
    if not area.get("busyness", True):
        out = {"arcs": [], "bikes": [], "city": {}, "note": "switched off in the area's config"}
        out_file.write_text(json.dumps(out)); stats_file.write_text(json.dumps({"arcs": 0, "bikes": 0}))
        return out
    for tag in SOURCES:
        fetch(tag)
    ox, oy = load_origin()
    here = grid.build_area()

    def week(df: pd.DataFrame, when: str, value: str) -> pd.DataFrame:
        """Rows of 168: the mean of `value` for each hour of the week, one row a counter."""
        t = pd.to_datetime(df[when], utc=True).dt.tz_convert("Europe/Paris") - pd.Timedelta(hours=HOUR_SHIFT)
        df = df.assign(slot=t.dt.day_of_week * 24 + t.dt.hour).dropna(subset=[value])
        w = df.pivot_table(index=df.columns[0], columns="slot", values=value, aggfunc="mean").reindex(columns=range(168))
        # an hour never counted takes the same hour of the other days, then the counter's mean
        byhour = np.stack([np.nanmean(w.values[:, h::24], axis=1) for h in range(24)], axis=1) if len(w) else np.zeros((0, 24))
        fill = np.where(np.isnan(w.values), np.tile(byhour, 7), w.values)
        fill = np.where(np.isnan(fill), np.nanmean(fill, axis=1, keepdims=True), fill)
        return pd.DataFrame(fill, index=w.index)

    arcs = gpd.read_file(DIR / "arcs.geojson").to_crs(2154)
    arcs = arcs[arcs.intersects(here)].drop_duplicates("iu_ac").set_index("iu_ac")
    tr = pd.read_csv(DIR / "traffic.csv", sep=";", dtype={"iu_ac": str}, encoding="utf-8-sig")
    counted = tr.dropna(subset=["q"]).groupby("iu_ac").size()
    wk = week(tr, "t_1h", "q")
    wk = wk[(counted.reindex(wk.index).fillna(0) >= 24 * 7)]          # a sensor heard for less than a week in all tells no usual week
    rows = []
    for iu, w in wk.iterrows():
        if iu not in arcs.index:
            continue
        g = arcs.geometry[iu]
        for ln in getattr(g, "geoms", [g]):
            rows.append({"id": str(iu), "name": str(arcs.libelle[iu]).replace("_", " "), "line": [[round(x - ox, 1), round(y - oy, 1)] for x, y in ln.coords],
                         "week": [int(round(v)) for v in w.values]})
    bk = pd.read_csv(DIR / "bikes.csv", sep=";", dtype={"id_compteur": str}, encoding="utf-8-sig").dropna(subset=["id_compteur"])
    bw, bikes = week(bk, "date", "sum_counts"), []
    first = bk.drop_duplicates("id_compteur").set_index("id_compteur")
    for i, w in bw.iterrows():
        lat, lon = (float(v) for v in str(first.coordinates[i]).split(","))
        x, y = TO_L93.transform(lon, lat)
        if here.buffer(30).contains(__import__("shapely").Point(x, y)):
            bikes.append({"id": i, "name": str(first.nom_compteur[i]), "at": [round(x - ox, 1), round(y - oy, 1)], "week": [int(round(v)) for v in w.values]})
    norm = lambda m: [round(float(v), 3) for v in (m / m.max())] if len(m) and m.max() > 0 else []
    city = {"cars": norm(np.mean([r["week"] for r in {r["id"]: r for r in rows}.values()], axis=0)) if rows else [],
            "bikes": norm(np.mean([b["week"] for b in bikes], axis=0)) if bikes else []}
    out = {"arcs": rows, "bikes": bikes, "city": city, "weeks": WEEKS, "since": _since()}
    out_file.write_text(json.dumps(out, separators=(",", ":")))
    n_arcs, silent = len({r["id"] for r in rows}), int(len(arcs) - len({r["id"] for r in rows}))
    peak = max(rows, key=lambda r: max(r["week"])) if rows else None
    stats = {"arcs": n_arcs, "arcs_listed": int(len(arcs)), "silent": silent, "bikes": len(bikes), "weeks": WEEKS, "since": _since(),
             "km": round(sum(arcs.geometry[i].length for i in {r["id"] for r in rows}) / 1000, 1),
             "busiest": {"name": peak["name"], "cars_an_hour": max(peak["week"])} if peak else None}
    stats_file.write_text(json.dumps(stats))
    issues.clear("busyness")
    if silent:
        issues.found("busyness_silent", f"{silent} of {len(arcs)} counted stretches gave no flow in these {WEEKS} weeks (a sensor that measures occupancy only, or one out of order)",
                     n=silent, step="busyness")
    return out


if __name__ == "__main__":
    import sys
    if sys.argv[1:]:
        for t in sys.argv[1:]:
            f = fetch(t)
            print(t, f, f.stat().st_size, "bytes")
    else:
        o = run()
        print(len(o["arcs"]), "counted stretches,", len(o["bikes"]), "bicycle counters")
