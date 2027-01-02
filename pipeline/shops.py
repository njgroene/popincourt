"""Real shops, restaurants and services from OpenStreetMap, as points with a front type.

Sources: the two cached Overpass answers (pipeline/osm.py). Each place gets one of twelve kinds.
Bakeries and galleries go at the end of KINDS so older kinds keep their numbers. A shop, food shop
or service can also have a trade (trades.py) and the source of that trade. The name is kept for the lettering on the fascia.
Places tagged on a floor other than the ground floor are left out.

After them come the premises the city's survey of shops has and OpenStreetMap has not (pipeline/bdcom.py), and each
place the two share gets its house number and street from the survey: `source`, `num`, `street`. `survey_id` is the
premises' own key in the survey (bdcom.survey_id): the identity of a place the survey alone has, and a second name for
one both have (the records, make/records.py).
"""
from __future__ import annotations

import hashlib
import json
import re

import geopandas as gpd

from . import osm, test_area, trades
from .common import INTERIM

OUT = INTERIM / "shops.gpkg"
STATS = INTERIM / "shops_stats.json"

KINDS = ["restaurant", "japanese", "food_shop", "shop", "pharmacy", "service", "vacant", "cafe", "bar", "fast_food", "bakery", "gallery"]
DRINK = {"restaurant": "restaurant", "cafe": "cafe", "ice_cream": "cafe", "bar": "bar", "pub": "bar", "nightclub": "bar",
         "biergarten": "bar", "fast_food": "fast_food", "food_court": "fast_food"}
JAPANESE = re.compile(r"japanese|sushi|ramen|udon|soba|izakaya|okonomiyaki|yakitori|bento|donburi|tempura|gyoza")
BAKERY = {"bakery", "pastry"}
FOOD = {"butcher", "greengrocer", "cheese", "deli", "seafood", "wine", "alcohol", "convenience",
        "supermarket", "chocolate", "confectionery", "tea", "coffee", "frozen_food", "health_food", "organic",
        "beverages", "pasta", "spices", "dairy", "farm"}
SERVICE_SHOP = {"hairdresser", "beauty", "laundry", "dry_cleaning", "estate_agent", "travel_agency", "massage",
                "tattoo", "funeral_directors", "money_lender", "copyshop", "locksmith", "tailor", "ticket"}
SERVICE_AMENITY = {"bank", "post_office", "bureau_de_change", "driving_school"}
OFFICE = {"estate_agent", "insurance", "employment_agency", "travel_agent", "telecommunication"}


def kind(t: dict) -> str | None:
    if t.get("level", "0").strip() not in ("0", ""):
        return None
    a, s = t.get("amenity"), t.get("shop")
    if a in DRINK:
        japanese = DRINK[a] in ("restaurant", "fast_food") and JAPANESE.search(t.get("cuisine", "").lower())
        return "japanese" if japanese else DRINK[a]
    if a == "pharmacy":
        return "pharmacy"
    if a in SERVICE_AMENITY:
        return "service"
    if s == "vacant":
        return "vacant"
    if a != "arts_centre" and t.get("tourism") != "museum" and (s in ("art", "frame") or t.get("tourism") == "gallery"):
        return "gallery"
    if s in (None, "no"):
        if "craft" in t:
            return "shop"
        return "service" if t.get("office") in OFFICE else None
    if s in BAKERY:
        return "bakery"
    if s in FOOD:
        return "food_shop"
    if s == "chemist":
        return "pharmacy"
    return "service" if s in SERVICE_SHOP else "shop"


def sign_name(t: dict) -> str:
    """The name to letter on the fascia. The alphabet is Latin capitals only, so a name mostly written in
    another script gives way to a Latin form of it, when OpenStreetMap has one."""
    from . import lettering
    def kept(s):
        n = sum(not c.isspace() for c in s)
        return len(lettering.clean(s).replace(" ", "")) / n if n else 0.0
    name = t.get("name", "")
    if kept(name) >= 0.7:
        return name
    for k in ("name:fr", "name:en", "int_name", "name:latin", "official_name", "alt_name", "short_name", "brand"):
        if kept(t.get(k, "")) >= 0.7:
            return t[k]
    return name


def load() -> gpd.GeoDataFrame:
    # Reclassify cached places once when kinds or trade tables change, or when the survey of shops comes in or goes out.
    from . import bdcom
    had = json.loads(STATS.read_text()) if OUT.exists() and STATS.exists() else None
    revision = hashlib.sha256(json.dumps([trades.TABLE, trades.OTHER], sort_keys=True).encode()).hexdigest()
    keyed = lambda: not bdcom.wanted() or "survey_keys" in had               # written before the survey's premises had keys
    if had and keyed() and had.get("trades") == revision and had.get("kinds") == KINDS and bool(had.get("survey")) == bdcom.wanted():
        return gpd.read_file(OUT)
    p = osm.pois()
    p["kind"] = [kind(t) for t in p.tags]
    p = p[p.kind.notna()].copy()
    p["trade"] = [trades.osm_trade(t, k) for t, k in zip(p.tags, p.kind)]
    p["trade_source"] = ["osm" if t else "" for t in p.trade]
    p["unspecified"] = [trades.unspecified(t) for t in p.tags]
    p["name"] = [sign_name(t) for t in p.tags]
    p["cuisine"] = [t.get("cuisine", "") for t in p.tags]
    p = p.drop(columns=["tags"]).reset_index(drop=True)
    survey = None
    if bdcom.wanted():                 # the city's survey of shops: its premises OpenStreetMap has not got, and each place's house number
        p, survey = bdcom.merge(p)
    p = p.drop(columns=["unspecified"])
    area = test_area.polygon()
    inside = p[p.within(area)]
    p.to_file(OUT, driver="GPKG")
    STATS.write_text(json.dumps({
        "kinds": KINDS, "trades": revision, "survey": survey, **({"survey_keys": int((p.survey_id != "").sum())} if survey else {}),
        "district_buffer": {"places": len(p), **p.kind.value_counts().to_dict()},
        "test_area": {"places": len(inside), "named": int((inside.name != "").sum()), **inside.kind.value_counts().to_dict()},
    }, indent=1))
    return p


if __name__ == "__main__":
    load()
    print(STATS.read_text())
