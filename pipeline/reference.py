"""Reference photographs: a few street photographs of dated fronts, for whoever draws the rules to look at.

The fronts are drawn by rule, one rule per period (eras.py, web/src/look.ts). A rule is only as good as what its
author has looked at, so this optional step (`audits: [reference]`) fetches a handful of open-licence street
photographs from Panoramax, taken where the buildings on both sides are dated to one period:

  1. spots, with no download: points along named streets where most dated buildings within REACH metres are of
     the wanted period (WANT), boulevards and avenues first, spread out, a few per street at most;
     (most of them for the Haussmann order, a few for brick of about 1900 and for the faubourg)
  2. one search of the Panoramax catalogue per spot (a box of BOX metres round it);
  3. per spot, the newest photograph looking each way along the street (the City's survey car looks ahead: both
     rows of fronts, in perspective), in the 2048-pixel size; and at the first ROUND spots one photograph taken
     all round, in full size, from which two flat views are cut, each square on to one row of fronts.

What the photographs are for, and not for: they are looked at. Nothing in them is traced, sampled or measured into
the model, no later step reads them, and they are never shipped or committed (they stay under data/raw). At most
MAX_PHOTOS files are ever kept, all inside the area.

The catalogue (api.panoramax.xyz) holds no photographs: each stays on the instance it was given to, so the
files come from the hosts in consent.PHOTO_HOSTS, and from nowhere else. A photograph kept anywhere else is
skipped and named in the index.
"""
from __future__ import annotations

import json
from urllib.parse import urlparse

import numpy as np
import shapely

from . import consent, eras, heights, osm
from .common import PANORAMAX_API, RAW_AREA, TO_L93, TO_WGS, http_get

DIR = RAW_AREA / "reference"
INDEX = DIR / "index.json"
SEARCH_TAG, PHOTO_TAG = "panoramax-reference-search", consent.PHOTO_TAG
# (periods, spots): the Haussmann order first (the dates are too coarse to tell 1868 from 1872, so the two periods
# that share its rule count together, the earlier one double), then brick of about 1900, then the faubourg
WANT = [((2, 3), 12), ((4,), 3), ((1,), 3)]
SPOTS = sum(n for _, n in WANT)
ROUND = 6                                   # spots that also get a photograph taken all round
PER_STREET, APART, REACH, BOX, LIMIT = 3, 140.0, 32.0, 22.0, 400
MAX_PHOTOS = 300
ROADS = {"primary", "secondary", "tertiary", "residential", "unclassified", "living_street", "pedestrian"}


def spots() -> list[dict]:
    """Where to look: [{"period", "street", "x", "y", "bearing", "fronts"}], absolute Lambert-93, no download."""
    b = heights.load()
    known = json.loads(eras.RESULT.read_text()) if eras.RESULT.exists() else {}
    per = np.array([known[i][0] if i in known and not known[i][1] else 0 for i in b.bid])      # dated buildings only
    geoms = b.geometry.values[per > 0]
    per = per[per > 0]
    if not len(per):
        return []
    tree = shapely.STRtree(geoms)
    cands = []
    for r in osm.ways(lambda t: t.get("highway") in ROADS and t.get("name")).itertuples():
        name, line = r.tags["name"], r.geometry
        grand = name.split()[0] in ("Boulevard", "Avenue")
        for s in np.arange(20.0, line.length - 20.0, 30.0):
            p, q = line.interpolate(s), line.interpolate(s + 5.0)
            near = tree.query(p.buffer(REACH), predicate="intersects")
            if len(near) < 4:
                continue
            for periods, _ in WANT:
                n = int(np.isin(per[near], periods).sum())
                if n >= 4 and n >= 0.7 * len(near):
                    cands.append({"period": periods[0], "periods": periods, "street": name, "x": round(p.x, 1), "y": round(p.y, 1),
                                  "bearing": round(float(np.degrees(np.arctan2(q.x - p.x, q.y - p.y)) % 360), 1),
                                  "fronts": n, "score": n + int((per[near] == periods[0]).sum()) + (8 if grand else 0)})
    out = []
    for periods, count in WANT:
        mine = sorted((c for c in cands if c["periods"] == periods), key=lambda c: (-c["score"], c["street"], c["x"]))
        got = []
        for c in mine:
            if len(got) == count:
                break
            if sum(g["street"] == c["street"] for g in got) >= PER_STREET:
                continue
            if any(np.hypot(c["x"] - g["x"], c["y"] - g["y"]) < APART for g in out + got):
                continue
            got.append(c)
        out += got
    for k, c in enumerate(out):
        c["n"] = k
        del c["score"], c["periods"]
    return out


def _search(spot: dict) -> list[dict]:
    f = DIR / "search" / f"{spot['n']:02d}.json"
    if not f.exists():
        (x0, y0), (x1, y1) = (TO_WGS.transform(spot["x"] + s * BOX, spot["y"] + s * BOX) for s in (-1, 1))
        r = http_get(PANORAMAX_API + "/search", params={"bbox": f"{x0:.6f},{y0:.6f},{x1:.6f},{y1:.6f}", "limit": LIMIT}, tag=SEARCH_TAG)
        if not r.ok:
            raise RuntimeError(f"Panoramax search answered {r.status_code}: {r.text[:200]}")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(r.text)
    out = []
    for ft in json.loads(f.read_text()).get("features", []):
        p, g = ft.get("properties", {}), ft.get("geometry") or {}
        if not g.get("coordinates") or p.get("view:azimuth") is None:
            continue
        x, y = TO_L93.transform(*g["coordinates"][:2])
        io_ = p.get("pers:interior_orientation") or {}
        out.append({"id": ft["id"], "x": x, "y": y, "azimuth": float(p["view:azimuth"]), "fov": io_.get("field_of_view"),
                    "camera": io_.get("camera_model"), "when": str(p.get("datetime", ""))[:10], "licence": p.get("license"),
                    "by": [q.get("name") for q in ft.get("providers", [])],
                    "assets": {k: v.get("href") for k, v in (ft.get("assets") or {}).items() if k in ("hd", "sd")}})
    return out


def _turn(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _choose(spot: dict, found: list[dict]) -> list[dict]:
    """The newest photograph looking each way along the street, and for the first spots one taken all round."""
    near = [p for p in found if np.hypot(p["x"] - spot["x"], p["y"] - spot["y"]) < BOX]
    flat = [p for p in near if p["fov"] and 40 <= p["fov"] <= 130 and p["assets"].get("sd")]
    out = []
    for way in (spot["bearing"], (spot["bearing"] + 180.0) % 360.0):
        ahead = sorted((p for p in flat if _turn(p["azimuth"], way) < 25.0), key=lambda p: p["when"], reverse=True)
        if ahead:
            out.append({**ahead[0], "kind": "ahead", "size": "sd"})
    if spot["n"] < ROUND:                       # the first spots are those of the first group in WANT
        # full size from a 72-megapixel camera is 35 MB a file: the others first (3 MB), then the newest
        round_ = sorted((p for p in near if p["fov"] == 360 and p["assets"].get("hd")),
                        key=lambda p: ("x3" not in (p["camera"] or "").lower(), p["when"]), reverse=True)
        if round_:
            out.append({**round_[0], "kind": "round", "size": "hd"})
    return out


def _fetch(url: str, dest, tag: str = PHOTO_TAG) -> str | None:
    """The file, from a photograph host only. Returns why not, or None. A forward to another host is not followed."""
    for _ in range(3):
        host = urlparse(url).hostname or ""
        if not consent.photo_host(host):
            return f"kept on {host}, which is not one of the photograph hosts"
        r = http_get(url, tag=tag, stream_to=dest, redirects=False)
        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
            url = r.headers["location"]
            continue
        return None if r.ok else f"answered {r.status_code}"
    return "forwarded too many times"


def _views(src, azimuth: float, bearing: float, stem: str) -> list[str]:
    """Two flat views cut from a photograph taken all round: square on to the fronts left and right of the street."""
    from PIL import Image
    im = np.asarray(Image.open(src).convert("RGB"))
    H, W = im.shape[:2]
    w, h, f = 1400, 1050, 700.0                              # a 90 degree view
    u, v = np.meshgrid(np.arange(w) - w / 2, h / 2 - np.arange(h))
    out = []
    for side, turn in (("left", -90.0), ("right", 90.0)):
        yaw, pitch = np.radians(bearing + turn - azimuth), np.radians(18.0)
        d = np.stack([u, np.full_like(u, f), v], -1) / np.sqrt(u * u + f * f + v * v)[..., None]     # x right, y ahead, z up
        y2 = d[..., 1] * np.cos(pitch) - d[..., 2] * np.sin(pitch)
        z2 = d[..., 1] * np.sin(pitch) + d[..., 2] * np.cos(pitch)
        lon = np.arctan2(d[..., 0], y2) + yaw
        lat = np.arcsin(np.clip(z2, -1, 1))
        px = ((lon / (2 * np.pi) + 0.5) % 1.0 * W).astype(int) % W
        py = np.clip(((0.5 - lat / np.pi) * H).astype(int), 0, H - 1)
        name = f"{stem}_{side}.jpg"
        Image.fromarray(im[py, px]).save(DIR / "views" / name, quality=88)
        out.append(name)
    return out


def run() -> dict | None:
    if INDEX.exists():
        index = json.loads(INDEX.read_text())
        print(f"reference: {len(index['photos'])} photograph(s) at {len(index['spots'])} spot(s), on disk")
        return index
    places = spots()
    if not places:
        print("reference: no street with enough dated fronts of one period (has the eras step run?)")
        return None
    for d in ("photos", "views"):
        (DIR / d).mkdir(parents=True, exist_ok=True)
    photos, skipped = [], []
    for spot in places:
        for p in _choose(spot, _search(spot)):
            if len(list((DIR / "photos").glob("*.jpg"))) >= MAX_PHOTOS:
                skipped.append({"id": p["id"], "why": f"{MAX_PHOTOS} photographs are kept at most"})
                continue
            dest = DIR / "photos" / f"{spot['n']:02d}_{p['kind']}_{p['id'][:8]}.jpg"
            why = None if dest.exists() else _fetch(p["assets"][p["size"]], dest)
            if why:
                skipped.append({"id": p["id"], "spot": spot["n"], "why": why})
                continue
            entry = {k: p[k] for k in ("id", "kind", "size", "when", "camera", "licence", "by")} | {
                "spot": spot["n"], "file": dest.name, "azimuth": round(p["azimuth"], 1)}
            if p["kind"] == "round":
                entry["views"] = _views(dest, p["azimuth"], spot["bearing"], dest.stem)
            photos.append(entry)
    index = {"about": "reference photographs of dated fronts: looked at when the rules are drawn, read by no step, never shipped",
             "spots": places, "photos": photos, "skipped": skipped}
    INDEX.write_text(json.dumps(index, indent=1, ensure_ascii=False))
    print(f"reference: {len(photos)} photograph(s) at {len(places)} spot(s) in {DIR}" + (f"; {len(skipped)} skipped" if skipped else ""))
    return index


if __name__ == "__main__":
    import sys
    if "--spots" in sys.argv:
        for s in spots():
            print(s)
    else:
        run()
