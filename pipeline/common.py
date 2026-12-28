"""Shared paths, HTTP helper with a request/byte ledger, and coordinate helpers.

Every network request made by the pipeline goes through `http_get`, which first asks consent.py
whether the person running it has agreed to that download (there is no fixed cap: see consent.py and
plan.py), then appends one line to data/raw/requests.jsonl. That ledger is the record of what was
downloaded.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests
from pyproj import Transformer

from . import area, consent

ROOT = area.ROOT
CONFIG = area.CONFIG
RAW = area.RAW              # downloads shared by every area (LiDAR tiles, an arrondissement's OpenStreetMap extract)
RAW_AREA = area.RAW_AREA    # downloads cut to this area's bounding box
INTERIM = area.INTERIM
OUT = area.OUT
REPORTS = ROOT / "reports"
LEDGER = RAW / "requests.jsonl"

for _d in (RAW, RAW_AREA, INTERIM, OUT, REPORTS):
    _d.mkdir(parents=True, exist_ok=True)

USER_AGENT = "paris-webtwin-pipeline/0.2 (open-data research; generic client)"
PANORAMAX_API = "https://api.panoramax.xyz/api"

TO_L93 = Transformer.from_crs("EPSG:4326", "EPSG:2154", always_xy=True)
TO_WGS = Transformer.from_crs("EPSG:2154", "EPSG:4326", always_xy=True)

CELL = 150.0  # metres


class StopAndReport(RuntimeError):
    """Raised where the handoff says 'stop and report'."""


def raw_bytes() -> int:
    return sum(p.stat().st_size for p in RAW.rglob("*") if p.is_file())


def _log(entry: dict) -> None:
    entry["t"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with LEDGER.open("a") as f:
        f.write(json.dumps(entry) + "\n")


_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT
_last_panoramax = 0.0
_consecutive_429 = 0


def _throttle(url: str) -> None:
    """At most 2 requests per second to any Panoramax host."""
    global _last_panoramax
    if "panoramax" in url:
        wait = 0.55 - (time.monotonic() - _last_panoramax)
        if wait > 0:
            time.sleep(wait)
        _last_panoramax = time.monotonic()


def http_get(url: str, *, params=None, tag: str = "", timeout: float = 120, stream_to: Path | None = None,
             headers=None, method: str = "GET", data=None, redirects: bool = True) -> requests.Response:
    """GET (or POST) with ledger logging, Panoramax throttling and 429 handling.

    A gateway error (502, 503, 504) is the server's passing trouble: the request is tried again after 20 s and
    after 60 s, then given up. Overpass is the exception: a query that fails there is not sent again by itself."""
    global _consecutive_429
    hiccups = 0
    while True:
        consent.before(tag, url)                      # raises ConsentNeeded unless an approved plan covers it
        _throttle(url)
        r = _session.request(method, url, params=params, timeout=timeout, stream=stream_to is not None,
                             headers=headers, data=data, allow_redirects=redirects)
        n = 0
        if r.status_code == 429:
            _consecutive_429 += 1
            _log({"url": r.url, "status": 429, "bytes": 0, "tag": tag})
            consent.after(tag, 0)
            if _consecutive_429 >= 3:
                raise StopAndReport("three HTTP 429 responses in a row from " + url)
            time.sleep(60)
            continue
        _consecutive_429 = 0
        if r.status_code in (502, 503, 504) and hiccups < 2 and "overpass" not in url:
            _log({"url": r.url[:600], "status": r.status_code, "bytes": 0, "tag": tag, "retry": hiccups + 1})
            consent.after(tag, 0)
            r.close()
            from . import issues
            issues.found("gateway_error", f"{url.split('/')[2]} answered {r.status_code} to a request for {tag or 'data'}",
                         fixed=f"asked again after {(20, 60)[hiccups]} s", event=True)
            time.sleep((20, 60)[hiccups])
            hiccups += 1
            continue
        if stream_to is not None and r.ok and not r.is_redirect:
            tmp = stream_to.with_suffix(stream_to.suffix + ".part")
            stream_to.parent.mkdir(parents=True, exist_ok=True)
            room = consent.room(tag)
            with tmp.open("wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
                    n += len(chunk)
                    if n > room:                          # far more than was agreed to: stop here and ask
                        break
            if n > room:
                r.close()
                tmp.unlink(missing_ok=True)
                _log({"url": r.url[:600], "status": r.status_code, "bytes": n, "tag": tag, "stopped": "over the agreed size"})
                consent.after(tag, n)
                consent.before(tag, url)
                raise consent.ConsentNeeded(f"{url} is larger than the plan for '{tag}' allows; stopped after {n / 1e6:.0f} MB")
            tmp.rename(stream_to)
        else:
            n = len(r.content)
        _log({"url": r.url[:600], "status": r.status_code, "bytes": n, "tag": tag})
        consent.after(tag, n)
        return r


def download(url: str, dest: Path, *, tag: str = "", params=None, timeout: float = 600) -> Path:
    """Download to dest unless it already exists (re-runnable)."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    r = http_get(url, params=params, tag=tag, timeout=timeout, stream_to=dest)
    if not r.ok:
        raise RuntimeError(f"{r.status_code} for {url}: {r.text[:300] if not r.raw.closed else ''}")
    return dest


def own_origin() -> tuple[float, float]:
    """The area's own origin (a station, the middle of its outline): where one starts in it."""
    if not area.ORIGIN.exists():
        from . import test_area
        test_area.build()
    o = json.loads(area.ORIGIN.read_text())
    if o.get("x") is None:
        raise RuntimeError(f"{area.ORIGIN} not set; run pipeline.test_area first")
    return float(o["x"]), float(o["y"])


def load_origin() -> tuple[float, float]:
    """The origin of the area's local frame, which the cells are counted from: its own, or the city's when the
    area stands on the city's grid (`grid: city`)."""
    if area.CITY:
        o = json.loads(area.FRAME.read_text())
        return float(o["x"]), float(o["y"])
    return own_origin()


def ground_altitude() -> float | None:
    """The altitude heights are counted from on the city's grid; None for an area with its own origin, which
    counts them from the ground at that origin."""
    return float(json.loads(area.FRAME.read_text())["ground_altitude_ign69"]) if area.CITY else None


def ledger_summary() -> dict:
    out: dict = {"requests": 0, "bytes": 0, "by_tag": {}}
    if not LEDGER.exists():
        return out
    for line in LEDGER.read_text().splitlines():
        e = json.loads(line)
        out["requests"] += 1
        out["bytes"] += e.get("bytes", 0)
        t = out["by_tag"].setdefault(e.get("tag") or "other", {"requests": 0, "bytes": 0})
        t["requests"] += 1
        t["bytes"] += e.get("bytes", 0)
    return out


if __name__ == "__main__":  # exploratory fetch, logged like any other request
    resp = http_get(sys.argv[1], tag=sys.argv[2] if len(sys.argv) > 2 else "explore")
    sys.stderr.write(f"{resp.status_code} {len(resp.content)} bytes {resp.headers.get('content-type')}\n")
    sys.stdout.write(resp.text[: int(sys.argv[3]) if len(sys.argv) > 3 else 3000])
