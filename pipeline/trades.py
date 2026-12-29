"""Refinements of the three ordinary shop fronts. IDs are stored in the cells' side files.
Append only, in the order of web/src/trades.ts. BDCOM codes inferred from the signs in the
2023 survey, leaving mixed headings (accessories, building trades, etc.) alone.
"""
from __future__ import annotations

# trade, word on an unnamed fascia, OpenStreetMap shop values, survey codes
TABLE = [
    ("florist", "FLEURS", "florist garden_centre", "CF201 CF202"),
    ("books", "LIBRAIRIE", "books", "CE101"),
    ("butcher", "BOUCHERIE", "butcher", "CA109"),
    ("cheese", "FROMAGERIE", "cheese", "CA112"),
    ("fish", "POISSONNERIE", "seafood fishmonger", "CA110"),
    ("produce", "PRIMEUR", "greengrocer", "CA108"),
    ("wine", "CAVE", "wine alcohol", "CA111"),
    ("chocolate", "CONFISERIE", "chocolate confectionery", "CA105"),
    ("tobacco", "TABAC", "tobacco", "CE501"),
    ("press", "PRESSE", "newsagent", "CE103"),
    ("hair", "COIFFURE", "hairdresser barber", "SA201"),
    ("optician", "OPTIQUE", "optician", "CC301"),
    ("clothes", "MODE", "clothes fashion tailor", "CB101 CB102 CB103 CB104 CB105 CB106 CB107 CB108 CB109"),
    ("shoes", "CHAUSSURES", "shoes", "CB201 CB202 CB203 CB204"),
    ("jeweller", "BIJOUTERIE", "jewelry jewellery watches", "CB301 CB302 CB303"),
    ("laundry", "LAVERIE", "laundry", "SA105"),
    ("bank", "BANQUE", "bank", "SB201"),
    ("estate", "IMMOBILIER", "estate_agent", "SB101"),
    ("electronics", "TELEPHONIE", "mobile_phone electronics computer", "CE402 CE403 CE407"),
    ("grocer", "EPICERIE", "convenience supermarket grocery", "CA201 CA202 CA203 CA204 CA301 CA302 CA303 CA304"),
    ("cycles", "CYCLES", "bicycle", "CE203"),
    ("toys", "JOUETS", "toys games", "CE503"),
    ("interiors", "DECORATION", "furniture interior_decoration antiques lighting", "CD101 CD204 CD401"),
    ("perfume", "PARFUMERIE", "perfumery cosmetics", "CC202"),
]
OTHER = {"craft": {"jeweller": "jeweller", "watchmaker": "jeweller", "goldsmith": "jeweller",
                   "tailor": "clothes", "dressmaker": "clothes", "shoemaker": "shoes",
                   "hairdresser": "hair", "optician": "optician", "butcher": "butcher"},
         "amenity": {"bank": "bank"}, "office": {"estate_agent": "estate"}}
GENERIC = ("shop", "food_shop", "service")
SHOP = {tag: name for name, _, tags, _ in TABLE for tag in tags.split()}
SURVEY = {code: name for name, _, _, codes in TABLE for code in codes.split()}
WORD = {name: word for name, word, _, _ in TABLE}
ID = {name: i for i, name in enumerate(WORD, 1)}


def osm_trade(tags: dict, kind: str) -> str:
    if kind not in GENERIC:
        return ""
    return SHOP.get(tags.get("shop")) or next((m[tags[k]] for k, m in OTHER.items() if tags.get(k) in m), "")


def unspecified(tags: dict) -> bool:
    # A specific tag even outside the table (e.g. a tailor's neighbour selling bags)
    # takes precedence over a survey match, which may come from the next door.
    return all(tags.get(k) in (None, "", "yes", "no", "other") for k in ("shop", *OTHER))
