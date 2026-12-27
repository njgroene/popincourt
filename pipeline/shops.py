"""Real shops, restaurants and services from OpenStreetMap, as points with a front type.

Sources: the two cached Overpass answers (pipeline/osm.py). Each place gets one of eleven kinds, which is
all the viewer draws of it: the front type. A trade that has its own table of fronts in the viewer (so far
the bakery) is a kind of its own, added at the end of KINDS so that the older kinds keep their numbers. The name is kept for later use (lettering is not drawn).
Places tagged on a floor other than the ground floor are left out.
"""
from __future__ import annotations

import json
import re

import geopandas as gpd

from . import osm, test_area
from .common import INTERIM

OUT = INTERIM / "shops.gpkg"
STATS = INTERIM / "shops_stats.json"

KINDS = ["restaurant", "japanese", "food_shop", "shop", "pharmacy", "service", "vacant", "cafe", "bar", "fast_food", "bakery"]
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
    if s in (None, "no"):
        if "craft" in t:
            return "shop"
        return "service" if t.get("office") in OFFICE else None
    if s == "vacant":
        return "vacant"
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
    if OUT.exists():
        return gpd.read_file(OUT)
    p = osm.pois()
    p["kind"] = [kind(t) for t in p.tags]
    p = p[p.kind.notna()].copy()
    p["name"] = [sign_name(t) for t in p.tags]
    p["cuisine"] = [t.get("cuisine", "") for t in p.tags]
    p = p.drop(columns=["tags"]).reset_index(drop=True)
    area = test_area.polygon()
    inside = p[p.within(area)]
    STATS.write_text(json.dumps({
        "district_buffer": {"places": len(p), **p.kind.value_counts().to_dict()},
        "test_area": {"places": len(inside), "named": int((inside.name != "").sum()), **inside.kind.value_counts().to_dict()},
    }, indent=1))
    p.to_file(OUT, driver="GPKG")
    return p


if __name__ == "__main__":
    load()
    print(STATS.read_text())
