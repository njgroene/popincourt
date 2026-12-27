"""The period each building was put up in, so that its front can be drawn as fronts of that period are.

Source: `date_d_apparition` of the IGN BD TOPO buildings already on disk: the year the building dates
from as IGN gives it, six times in ten a round decade. Nothing is downloaded. A year becomes one of eight periods,
cut where Paris fronts change:

  1 faubourg       to 1850      plaster fronts, tall narrow windows with shutters, no balconies
  2 haussmann      1851-1870    cut stone, balconies along the second and the top floor, a strong cornice
  3 fin_de_siecle  1871-1894    the same rule in plainer stone or plaster, a guard at every window
  4 nineteen_hundred 1895-1914  brick with stone bands, a balconet at a window here and there
  5 interwar       1915-1939    brick or render, wide three-part windows, flat bands
  6 modern         1940-1974    a concrete grid: ribbons of window between plain spandrels
  7 late           1975-1999    pale cladding, square windows, loggias
  8 contemporary   2000-        large glazing, panels, no two floors quite alike

About a third of the buildings carry no date: courtyard wings and workshops mostly. Each takes the period of
the dated building it shares the longest wall with (a wing is of its house); failing that, of most of the
dated buildings within NEAR metres; failing that, the commonest period of the area. Those are marked
`assumed`. Buildings added by the infill step have no date either and go the same way.

0 is "no period": the area keeps no eras (`eras: false` in its config) and fronts are drawn by the one old
rule. The export writes the period into the cells (export.py: ERA) and the viewer draws by it (look.ts).
"""
from __future__ import annotations

import json
from collections import Counter

import numpy as np
import pandas as pd
import shapely

from . import area as area_cfg, heights, infill, issues
from .common import INTERIM

RESULT = INTERIM / "eras.json"
STATS = INTERIM / "eras_stats.json"
NAMES = ["none", "faubourg", "haussmann", "fin_de_siecle", "nineteen_hundred", "interwar", "modern", "late", "contemporary"]
LAST_YEAR = [1850, 1870, 1894, 1914, 1939, 1974, 1999]     # the last year of periods 1 to 7
NEAR, TOUCH, VOTERS = 45.0, 0.3, 7


def of_year(year: int) -> int:
    return 1 + int(np.searchsorted(LAST_YEAR, year, side="left"))


def load() -> dict:
    """{bid: period}; empty when the area keeps no eras."""
    if not RESULT.exists() or area_cfg.get("eras", True) is False:
        return {}
    return {k: v[0] for k, v in json.loads(RESULT.read_text()).items()}


def run() -> dict | None:
    issues.clear("eras")
    if area_cfg.get("eras", True) is False:
        for f in (RESULT, STATS):
            f.unlink(missing_ok=True)
        print("eras: left out by the area's config")
        return None
    b = heights.load()
    extra = infill.load()
    b = pd.concat([b[["bid", "date_d_apparition", "in_test_area", "geometry"]], extra[["bid", "in_test_area", "geometry"]]], ignore_index=True)
    year = pd.to_numeric(b.date_d_apparition.astype(str).str[:4], errors="coerce")     # "1880-01-01Z"; years before 1678 are no pandas date
    era = np.array([of_year(int(y)) if y == y and 1000 < y < 2100 else 0 for y in year])
    dated = era > 0
    how = np.where(dated, "dated", "").astype(object)
    geoms = b.geometry.values
    if dated.any():
        idx = np.where(dated)[0]
        tree = shapely.STRtree(geoms[idx])
        common = Counter(era[dated]).most_common(1)[0][0]
        for k in np.where(~dated)[0]:
            g = geoms[k]
            # the house it is a wing of: the dated building with the longest wall in common
            best, best_len = None, 1.0
            for j in tree.query(g.buffer(TOUCH)):
                shared = g.buffer(TOUCH).intersection(geoms[idx[j]].boundary).length
                if shared > best_len:
                    best, best_len = idx[j], shared
            if best is not None:
                era[k], how[k] = era[best], "wing"
                continue
            near = tree.query(g.buffer(NEAR))
            if len(near):
                near = sorted(near, key=lambda j: g.distance(geoms[idx[j]]))[:VOTERS]
                era[k], how[k] = Counter(era[idx[j]] for j in near).most_common(1)[0][0], "street"
            else:
                era[k], how[k] = common, "area"
    else:
        issues.found("eras_no_dates", "no building of the area carries a date: every front is drawn by the one old rule", step="eras")
    inside = b.in_test_area.fillna(False).values.astype(bool)
    stats = {"buildings": int(inside.sum()), "dated": int((inside & dated).sum()),
             "assumed": {h: int((inside & (how == h)).sum()) for h in ("wing", "street", "area")},
             "by_period": {NAMES[e]: {"dated": int((inside & dated & (era == e)).sum()), "assumed": int((inside & ~dated & (era == e)).sum())} for e in range(1, len(NAMES))}}
    result = {bid: [int(e), 0 if d else 1] for bid, e, d in zip(b.bid, era, dated) if e}
    for f, text in ((RESULT, json.dumps(result, separators=(",", ":"))), (STATS, json.dumps(stats, indent=1))):
        if not f.exists() or f.read_text() != text:        # the export is made again when this is newer than its cells
            f.write_text(text)
    print(f"eras: {stats['buildings']} buildings in the area, {stats['dated']} dated; the others by a shared wall ({stats['assumed']['wing']}), "
          f"by the street ({stats['assumed']['street']}), by the area ({stats['assumed']['area']}): "
          + ", ".join(f"{n} {v['dated'] + v['assumed']}" for n, v in stats["by_period"].items()))
    return stats


if __name__ == "__main__":
    run()
