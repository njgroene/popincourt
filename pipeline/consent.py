"""Informed consent for downloads: nothing is fetched that the person running the pipeline has not agreed to.

There is no fixed cap on downloads. Instead `python -m pipeline.plan` draws up what an area still needs
(which source, why, under which licence, how many requests, about how much), and the run fetches only
what an approved plan covers. The approval is kept beside the area's data (interim/consent.json): the
date, a fingerprint of the plan, and per source the requests and bytes agreed to. It holds nothing
about who agreed.

Every request the pipeline makes passes through `common.http_get`, which asks here first (`before`)
and reports what came back (`after`). A request stops the run, with `ConsentNeeded`, when
  - its source is not in an approved plan, or
  - the source has already taken OVER times what was agreed (plus a little slack): an estimate that
    was wrong is a reason to ask again, not to carry on.
A few small requests are always allowed (PROBES): the ones a plan cannot be drawn up without, such as
the outline of the arrondissement and the index of LiDAR tiles. They are listed in the plan too.

What consent does not unlock is not decided here: only open-licence sources (ALLOWED hosts), and the
politeness rules of common.py.
"""
from __future__ import annotations

import json
import time
from urllib.parse import urlparse

from . import area

FILE = area.INTERIM / "consent.json"
OVER = 1.5                          # a source may take this many times its estimate before the run asks again
SLACK_BYTES, SLACK_REQUESTS = 5 * 1024**2, 2
# small requests needed to draw up a plan: tag -> the most one answer may weigh
PROBES = {"paris-outline": 2 * 1024**2, "ign-lidar-index": 2 * 1024**2, "ign-probe": 1024**2, "apur-probe": 64 * 1024}
# the open-licence sources the pipeline may talk to at all; consent cannot add to this list
ALLOWED = ("data.geopf.fr", "opendata.paris.fr", "overpass-api.de", "query.wikidata.org", "api.panoramax.xyz",
           "carto2.apur.org")      # APUR's map server: the survey of shops (bdcom.py), ODbL
# Panoramax's catalogue holds no photographs: each stays on the instance it was given to. Those hosts may be
# asked for photograph files only (reference.py, fronts.py), never for anything else.
# The third is the storage the IGN instance keeps its files on: the address the catalogue gives for them.
PHOTO_HOSTS = ("panoramax.ign.fr", "panoramax.openstreetmap.fr", "panoramax-storage-public-fast.s3.gra.perf.cloud.ovh.net")
PHOTO_TAG = "panoramax-reference-photos"
FRONTS_TAG = "panoramax-front-photos"          # the photographs each front is read from (fronts.py)
PHOTO_TAGS = (PHOTO_TAG, FRONTS_TAG)


def photo_host(host: str) -> bool:
    return any(host == h or host.endswith("." + h) for h in PHOTO_HOSTS)


class ConsentNeeded(RuntimeError):
    """A download nobody has agreed to. Draw up a plan and approve it: python -m pipeline.plan"""


def _state() -> dict:
    if FILE.exists():
        return json.loads(FILE.read_text())
    return {"area": area.NAME, "approvals": [], "spent": {}, "refused": {}}


def _save(s: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(s, indent=1, ensure_ascii=False))


def agreed(s: dict | None = None) -> dict:
    """tag -> {"requests": n, "bytes": b}: everything approved so far, added up."""
    out: dict = {}
    for a in (s or _state())["approvals"]:
        for tag, v in a["sources"].items():
            t = out.setdefault(tag, {"requests": 0, "bytes": 0})
            t["requests"] += v["requests"]
            t["bytes"] += v["bytes"]
    return out


def spent() -> dict:
    return _state()["spent"]


def refused() -> dict:
    """tag -> the address of the last request the gate stopped: the plan makes sure these are covered."""
    return _state().get("refused", {})


def settle(tags) -> None:
    """Forget a refusal whose files have arrived another way (put together from another area's: assemble.py)."""
    s = _state()
    if any(t in s.get("refused", {}) for t in tags):
        s["refused"] = {k: v for k, v in s["refused"].items() if k not in tags}
        _save(s)


def room(tag: str) -> float:
    """Bytes this source may still take before the run asks again (infinite for a probe's own small limit)."""
    if tag in PROBES:
        return float(PROBES[tag])
    s = _state()
    a = agreed(s).get(tag)
    if a is None:
        return 0.0
    return a["bytes"] * OVER + SLACK_BYTES - s["spent"].get(tag, {}).get("bytes", 0)


def before(tag: str, url: str) -> None:
    """Called before every request. Raises ConsentNeeded unless the request is covered."""
    host = urlparse(url).hostname or ""
    if not any(host == h or host.endswith("." + h) for h in ALLOWED) and not (tag in PHOTO_TAGS and photo_host(host)):
        raise ConsentNeeded(f"{host} is not one of the open-licence sources the pipeline may use ({', '.join(ALLOWED)}); "
                            f"that list is in pipeline/consent.py and a plan cannot add to it")
    if tag in PROBES:
        return
    s = _state()
    a, sp = agreed(s).get(tag), s["spent"].get(tag, {"requests": 0, "bytes": 0})
    why = None
    if a is None:
        why = f"no approved plan for area {area.NAME} covers the source '{tag}'"
    elif sp["bytes"] > a["bytes"] * OVER + SLACK_BYTES:
        why = (f"the source '{tag}' has taken {sp['bytes'] / 1e6:.1f} MB, more than {OVER} times the "
               f"{a['bytes'] / 1e6:.1f} MB agreed to")
    elif sp["requests"] + 1 > a["requests"] * OVER + SLACK_REQUESTS:
        why = f"the source '{tag}' has made {sp['requests']} requests, more than {OVER} times the {a['requests']} agreed to"
    if why:
        s.setdefault("refused", {})[tag] = url[:300]
        _save(s)
        raise ConsentNeeded(f"{why}. Nothing was fetched. See what is needed and approve it:  "
                            f"uv run python -m pipeline.plan --area {area.NAME}")


def after(tag: str, nbytes: int) -> None:
    """Called after every request with what it weighed."""
    if tag in PROBES:
        return
    s = _state()
    t = s["spent"].setdefault(tag, {"requests": 0, "bytes": 0})
    t["requests"] += 1
    t["bytes"] += int(nbytes)
    _save(s)


def approve(plan: dict) -> dict:
    """Record that the plan was agreed to. Returns the approval."""
    s = _state()
    sources: dict = {}
    for it in plan["items"]:
        if it["tag"] in PROBES or not it["requests"] or it.get("covered"):   # what an earlier agreement covers is not agreed to twice
            continue
        t = sources.setdefault(it["tag"], {"requests": 0, "bytes": 0})
        t["requests"] += int(it["requests"])
        t["bytes"] += int(it["bytes"])
    a = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "plan": plan["fingerprint"], "sources": sources,
         "requests": sum(v["requests"] for v in sources.values()), "bytes": sum(v["bytes"] for v in sources.values())}
    s["approvals"].append(a)
    s["refused"] = {k: v for k, v in s.get("refused", {}).items() if k not in sources}
    _save(s)
    return a
