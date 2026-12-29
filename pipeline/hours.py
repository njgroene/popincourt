"""When each shop, café and restaurant is open: a weekly table per place, from OpenStreetMap.

Source: the `opening_hours` tag of the places the shops step keeps (the cached Overpass answers; nothing is
downloaded). The tag is read into seven lists of [start, end] in minutes, Monday first; an end over 1440
runs past midnight into the next day. What is read: weekday lists and ranges, several time ranges, `off`
and `closed`, `24/7`, a rule that replaces the days it names (after `;`) or adds to them (after `,`).
Public and school holidays are not known here, so those parts are passed over; rules for part of the year
count only when the tag has no other rule. A tag that cannot be read counts as no tag.

A place with no hours of its own takes the hours of another place of its kind in the area, picked by its
OpenStreetMap id: the street then opens and closes as unevenly as it does in fact, and no kind keeps one
made-up timetable. Such a place is marked `assumed`. A kind with too few known timetables falls back on
TYPICAL. Vacant premises have no hours: their shutter is down for good.

The rows are those of shops.gpkg, in order: the export numbers each front and each terrace with its row + 1
(0 = no hours known, drawn open as before) and writes hours.json for the viewer, which keeps the central
clock (web/src/clock.ts) and opens and shuts each place by it.

Area config: `hours: false` leaves the step out; every place is then drawn open at all hours.
"""
from __future__ import annotations

import json
import re
import zlib

from . import area as area_cfg, issues, osm, shops, test_area
from .common import INTERIM

RESULT = INTERIM / "hours.json"
STATS = INTERIM / "hours_stats.json"
MAX_ROWS = 16383          # what a front can carry next to its length and height (export.py)
DONORS = 8                # a kind with fewer known timetables than this uses TYPICAL instead
DAYS = ["mo", "tu", "we", "th", "fr", "sa", "su"]
WEEK = lambda spans: [list(spans) for _ in range(7)]
_h = lambda a, b: [int(a * 60), int(b * 60)]
# Monday first. Used only where an area knows too few timetables of a kind.
TYPICAL = {
    "restaurant": [[], *[[_h(12, 14.5), _h(19, 22.5)]] * 5, [_h(12, 15)]],
    "japanese": [[], *[[_h(12, 14.5), _h(19, 22.5)]] * 5, [_h(12, 15)]],
    "cafe": [*[[_h(7.5, 20)]] * 6, [_h(9, 19)]],
    "bar": [[_h(17, 26)], [_h(17, 26)], [_h(17, 26)], [_h(17, 26)], [_h(17, 26)], [_h(17, 26)], [_h(17, 24)]],
    "fast_food": WEEK([_h(11, 23)]),
    "food_shop": [[], *[[_h(8, 13), _h(15.5, 20)]] * 5, [_h(8, 13)]],
    "bakery": [[], *[[_h(7, 20)]] * 5, [_h(7, 13.5)]],
    "gallery": [[], *[[_h(11, 19)]] * 5, []],
    "shop": [*[[_h(10.5, 19.5)]] * 6, []],
    "pharmacy": [*[[_h(8.5, 20)]] * 6, []],
    "service": [*[[_h(9.5, 18.5)]] * 5, [_h(10, 13)], []],
    "terrace": WEEK([_h(8, 23.5)]),
}

_TIME = r"(\d{1,2})(?:[:h.](\d{2})|h)?"
_SPAN = re.compile(rf"{_TIME}\s*(?:-\s*{_TIME}(\+)?|(\+))")
_DAY = r"(?:mo|tu|we|th|fr|sa|su)"
_DAYS = re.compile(rf"^((?:{_DAY}|ph|sh)(?:\s*[-,]\s*(?:{_DAY}|ph|sh))*)\b\s*:?\s*")
_DATED = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|week|easter)\b|\b(19|20)\d\d\b")


def _days(text: str) -> set[int] | None:
    """The weekdays a selector names; an empty set when it names holidays only."""
    out: set[int] = set()
    for part in re.split(r"\s*,\s*", text):
        ends = [p for p in re.split(r"\s*-\s*", part) if p]
        if any(p in ("ph", "sh") for p in ends):
            continue
        if len(ends) == 1:
            out.add(DAYS.index(ends[0]))
        elif len(ends) == 2:
            a, b = DAYS.index(ends[0]), DAYS.index(ends[1])
            out.update((a + k) % 7 for k in range((b - a) % 7 + 1))
        else:
            return None
    return out


def _spans(text: str) -> list[list[int]] | None:
    """Every time range of a rule, or None when something else is written there."""
    out, left = [], text
    for m in _SPAN.finditer(text):
        h0, m0, h1, m1, _, open_end = m.groups()
        a = int(h0) * 60 + int(m0 or 0)
        if h1 is None:
            b = a + 240 if open_end else None             # "18:00+": for a while
        else:
            b = int(h1) * 60 + int(m1 or 0)
        if b is None or a > 1440 or b > 2880:
            return None
        if b <= a:
            b += 1440                                    # past midnight
        if b - a > 1440:
            return None
        out.append([a, b])
        left = left.replace(m.group(0), " ", 1)
    return out if out and not re.sub(r"[\s,;]", "", left) else None


def parse(text: str) -> list[list[list[int]]] | None:
    """The weekly table of an `opening_hours` value, or None when it cannot be read."""
    if not isinstance(text, str):
        return None
    t = re.sub(r'"[^"]*"', " ", text.lower()).split("||")[0]
    t = t.replace("–", "-").replace("—", "-").replace(" to ", "-")
    t = re.sub(r"\bopen\b", " ", t).strip(" ;,")
    if not t:
        return None
    week: list[list[list[int]]] = [[] for _ in range(7)]
    plain, dated, said = [], [], False
    for rule in (r.strip() for r in t.split(";")):
        if rule:
            (dated if _DATED.search(rule) else plain).append(rule)
    for rule in plain or [r for r in dated if not re.search(r"\b(off|closed)\b", r)]:
        if _DATED.search(rule):                           # "Jul 14-Aug 31: Mo-Fr 10:00-18:00": the days and hours are what is kept
            rule = re.sub(rf"^[\s\d,:-]*?(?=\b{_DAY}\b|\d{{1,2}}[:h]\d{{2}}|off|closed|$)", "", _DATED.sub(" ", rule))
        rule = rule.strip(" :,")
        if not rule:
            continue
        if "[" in rule or "sunrise" in rule or "sunset" in rule or "dawn" in rule or "dusk" in rule:
            return None
        if rule in ("24/7", "24/24", "00:00-24:00"):
            week, said = WEEK([[0, 1440]]), True
            continue
        # one rule may hold several parts that add up: "Tu-Fr 09:00-12:30, Tu-Sa 13:30-18:00". A comma begins a
        # new part when a weekday follows it and the part before it has already said its hours.
        parts: list[str] = []
        for piece in (q.strip() for q in rule.split(",")):
            if parts and not (re.match(rf"{_DAY}\b|ph\b|sh\b", piece) and re.search(r"\d|off|closed", parts[-1])):
                parts[-1] += "," + piece
            else:
                parts.append(piece)
        cleared: set[int] = set()
        for part in parts:
            part = part.strip()
            m = _DAYS.match(part)
            days = _days(m.group(1)) if m else set(range(7))
            rest = part[m.end():].strip() if m else part
            if days is None:
                return None
            if not days:
                continue                                 # holidays only
            if rest in ("off", "closed"):
                for d in days:
                    week[d] = []
                said = True
                continue
            if rest in ("24/7", "00:00-24:00"):
                spans = [[0, 1440]]
            else:
                spans = _spans(rest)
            if spans is None:
                return None
            for d in days:
                if d not in cleared:
                    week[d] = []                         # a rule replaces what stood for its days
                    cleared.add(d)
                week[d] = sorted(week[d] + [list(s) for s in spans])
            said = True
    return week if said else None


def open_at(week, day: int, minutes: int) -> bool:
    return any(a <= minutes < b for a, b in week[day]) or any(minutes + 1440 < b for a, b in week[(day - 1) % 7])


def load() -> dict | None:
    """{"tables": [...], "rows": [[table, assumed] or None per row of shops.gpkg]}, or None when the area keeps no hours."""
    return json.loads(RESULT.read_text()) if RESULT.exists() and area_cfg.get("hours", True) is not False else None


def run() -> dict | None:
    issues.clear("hours")
    if area_cfg.get("hours", True) is False:
        for f in (RESULT, STATS):
            f.unlink(missing_ok=True)
        print("hours: left out by the area's config")
        return None
    sh = shops.load()
    tags = {(r.osm_type, r.osm_id): r.tags for r in osm.pois().itertuples()}
    area = test_area.polygon()
    inside = sh.within(area).values
    tables, index, rows = [], {}, []
    known: dict[str, list[int]] = {}
    stats = {"places": 0, "with_hours": 0, "unreadable": 0, "assumed": 0, "from_typical": 0, "vacant": 0, "by_kind": {}}
    unread = []

    def table(week) -> int:
        key = json.dumps(week, separators=(",", ":"))
        if key not in index:
            index[key] = len(tables)
            tables.append(week)
        return index[key]

    read = []
    for r in sh.itertuples():
        t = tags.get((r.osm_type, r.osm_id), {})
        raw = t.get("opening_hours")
        week = parse(raw) if r.kind != "vacant" else None
        if raw and week is None and r.kind != "vacant":
            unread.append(raw)
        read.append(week)
        if week is not None:
            known.setdefault(r.kind, []).append(table(week))
    for k, (r, week) in enumerate(zip(sh.itertuples(), read)):
        by = stats["by_kind"].setdefault(r.kind, {"places": 0, "with_hours": 0})
        if inside[k]:
            stats["places"] += 1
            by["places"] += 1
        if r.kind == "vacant" or k >= MAX_ROWS:
            rows.append(None)
            stats["vacant"] += int(inside[k] and r.kind == "vacant")
            continue
        if week is not None:
            rows.append([table(week), 0])
            if inside[k]:
                stats["with_hours"] += 1
                by["with_hours"] += 1
            continue
        donors = known.get(r.kind, [])
        if len(donors) >= DONORS:
            rows.append([donors[zlib.crc32(f"{r.osm_type}{r.osm_id}".encode()) % len(donors)], 1])
        else:
            rows.append([table(TYPICAL.get(r.kind, TYPICAL["shop"])), 1])
            stats["from_typical"] += int(inside[k])
        stats["assumed"] += int(inside[k])
    stats["unreadable"] = len(unread)
    stats["unreadable_examples"] = sorted(set(unread))[:12]
    stats["tables"] = len(tables)
    # how much of the area is open through a week, by the tables just made: every hour of every day
    counted = [(rw, r.kind) for rw, r, ins in zip(rows, sh.itertuples(), inside) if rw and ins]
    stats["open_share"] = {DAYS[d]: [round(sum(open_at(tables[rw[0]], d, h * 60 + 30) for rw, _ in counted) / max(len(counted), 1), 3) for h in range(24)] for d in range(7)}
    if len(sh) > MAX_ROWS:
        issues.found("hours_too_many_places", f"{len(sh) - MAX_ROWS} places beyond the {MAX_ROWS} a front can be numbered with keep no hours: they are drawn open at all hours",
                     n=len(sh) - MAX_ROWS, step="hours")
    if unread:
        issues.found("hours_unreadable", f"{len(unread)} opening_hours values could not be read (such as {sorted(set(unread))[0]!r}): those places take the hours of another of their kind",
                     n=len(unread), fixed="hours assumed", step="hours")
    # written only when it says something new: the export is made again when this file is newer than its cells
    for f, text in ((RESULT, json.dumps({"tables": tables, "rows": rows}, separators=(",", ":"))), (STATS, json.dumps(stats, indent=1))):
        if not f.exists() or f.read_text() != text:
            f.write_text(text)
    print(f"hours: {stats['places']} places in the area, {stats['with_hours']} with their own hours, {stats['assumed']} assumed "
          f"({stats['from_typical']} from the typical table), {stats['vacant']} vacant, {stats['unreadable']} unreadable, {len(tables)} timetables")
    return stats


if __name__ == "__main__":
    run()
