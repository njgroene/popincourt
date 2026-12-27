"""The last step: the fronts as drawn beside the fronts as photographed, and a decision on each period.

Fronts are drawn by rule, one rule per period (eras.py, web/src/look.ts). Whether a rule fits the streets of an
area is a matter of looking, and of someone deciding. This step prepares the looking and keeps the decision; it
decides nothing itself. It runs only where the reference photographs are switched on (`audits: [reference]`).

  1. the sheet: for every reference photograph (reference.py) the viewer is put where the camera stood, looking
     the same way, and its picture is set beside the photograph, period by period, in one page:
     <raw>/reference/review/index.html. It stays beside the photographs: never shipped, never committed.
  2. the gates: each period on the sheet waits for a decision,
        accepted   the rule fits these streets
        refine     it does not, with a note saying what is wrong (the rule is then changed by hand, in look.ts)
     kept in config/areas/<area>.review.json, which is meant to be committed: who builds the area next sees
     what was looked at and what was found. Until every period is decided the step is "to look at" in the
     report, and a `refine` stays open until the same period is accepted.
  3. a decision is about what was on the sheet. When the rules or the cells change the sheet is made again and
     the gates open again.

    AREA=<name> python -m pipeline.review                      make the sheet if it is out of date, say what waits
    AREA=<name> python -m pipeline.review --accept 2           the rule of period 2 fits (--accept all: every period)
    AREA=<name> python -m pipeline.review --refine 2 "the balconies are too low"

Run at a terminal, the step asks for each open period (enter leaves it open). It never answers for anyone.
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import os
import shutil
import subprocess
import sys
import time

from . import area, issues, reference
from .common import OUT, load_origin

DIR = reference.DIR / "review"
SHEET = DIR / "index.html"
STATE = DIR / "sheet.json"
DECISIONS = area.FILE.with_name(area.FILE.stem + ".review.json")
WEB = area.ROOT / "web"
EYE = 2.4                                    # a survey car's camera, metres above the road
LABEL = {1: "before 1850 (faubourg)", 2: "1851 to 1894 (the Haussmann order)", 3: "1871 to 1894", 4: "1895 to 1914",
         5: "1915 to 1939", 6: "1940 to 1974", 7: "1975 to 1999", 8: "since 2000"}


def stamp() -> str:
    """What a decision is about: the rules as written and the cells as exported."""
    h = hashlib.sha1()
    for f in (WEB / "src" / "look.ts", OUT / "cells" / "index.json", reference.INDEX):
        h.update(f.read_bytes() if f.exists() else b"-")
    return h.hexdigest()[:10]


def _vfov(hfov: float, w: int, h: int) -> float:
    return round(math.degrees(2 * math.atan(math.tan(math.radians(hfov) / 2) * h / w)), 1)


def views() -> list[dict]:
    """One view per photograph looking ahead, two per photograph taken all round: where the camera stood, the way it looked."""
    index = json.loads(reference.INDEX.read_text())
    ox, oy = load_origin()
    spots = {s["n"]: s for s in index["spots"]}
    out = []
    for p in index["photos"]:
        spot = spots[p["spot"]]
        at = next((q for q in reference._search(spot) if q["id"] == p["id"]), None)      # from the search already on disk
        x, y = (at["x"], at["y"]) if at else (spot["x"], spot["y"])
        base = {"spot": spot["n"], "period": spot["period"], "street": spot["street"], "x": round(x - ox, 1), "y": round(y - oy, 1), "eye": EYE,
                "when": p["when"], "by": (p["by"] or ["?"])[-1], "licence": p["licence"]}
        if p["kind"] == "round":
            for name, turn in zip(p["views"], (-90.0, 90.0)):
                yaw = -((spot["bearing"] + turn + 180.0) % 360.0 - 180.0)
                out.append({**base, "name": name[:-4], "photo": f"../views/{name}", "yaw": round(yaw, 1), "pitch": 18, "w": 1200, "h": 900, "fov": _vfov(90, 4, 3)})
        else:
            yaw = -((p["azimuth"] + 180.0) % 360.0 - 180.0)
            out.append({**base, "name": p["file"][:-4], "photo": f"../photos/{p['file']}", "yaw": round(yaw, 1), "pitch": 6, "w": 1200, "h": 634,
                        "fov": _vfov(95, 4096, 2160)})
    return out


def decisions() -> dict:
    return json.loads(DECISIONS.read_text()) if DECISIONS.exists() else {"about": "what was decided about the fronts of each period, looking at "
                                                                         "the review sheet (pipeline/review.py)", "decisions": {}}


def _state(period: int, now: str) -> dict | None:
    """The decision on a period that still holds: made about this very sheet."""
    d = decisions()["decisions"].get(str(period))
    return d if d and d.get("of") == now else None


def decide(period: int, verdict: str, note: str = "") -> None:
    d = decisions()
    d["decisions"][str(period)] = {"verdict": verdict, "note": note, "at": time.strftime("%Y-%m-%d"), "of": stamp()}
    DECISIONS.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def _inline(path) -> str:
    """A picture as an address that holds it (1200 pixels wide at most): the page is then one file, and opens from anywhere,
    whatever the viewer it is opened in lets a page reach."""
    import base64
    import io
    from PIL import Image
    if not path.exists():
        return ""
    im = Image.open(path).convert("RGB")
    im.thumbnail((1200, 1200))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _page(vs: list[dict], now: str) -> None:
    out = ["<!doctype html><meta charset='utf-8'><title>Fronts: drawn and photographed</title>",
           "<style>body{font:15px/1.45 system-ui,sans-serif;margin:24px;max-width:1500px;color:#223}h2{margin-top:36px}"
           ".pair{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0 4px}.pair img{width:100%;display:block}"
           "figure{margin:0 0 22px}figcaption{color:#556;font-size:13px}.gate{padding:8px 12px;border-left:4px solid #c80;background:#fff7e6}"
           ".gate.ok{border-color:#3a7;background:#eefaf2}.gate.no{border-color:#c33;background:#fdeeee}code{background:#eef;padding:1px 4px}</style>",
           f"<h1>{html.escape(area.TITLE)}: the fronts as drawn, beside the fronts as photographed</h1>",
           "<p>Left, a street photograph from Panoramax. Right, the viewer from the same place, looking the same way. The photographs are "
           "for looking at only: nothing in them is traced or measured, and neither they nor this page are shipped (the page holds its pictures: it is one file). The dates behind the "
           "periods are IGN's and coarse, and a front is drawn as the type of its period, not as itself: look for whether the street reads "
           f"right, not for a match window by window. Sheet {now}.</p>"]
    for period in sorted({v["period"] for v in vs}):
        d = _state(period, now)
        out.append(f"<h2>Period {period}: {LABEL[period]}</h2>")
        if d:
            out.append(f"<p class='gate {'ok' if d['verdict'] == 'accepted' else 'no'}'>Decided {d['at']}: <b>{d['verdict']}</b>"
                       + (f". {html.escape(d['note'])}" if d["note"] else "") + "</p>")
        else:
            out.append(f"<p class='gate'>Waits for a decision: <code>AREA={area.NAME} uv run python -m pipeline.review --accept {period}</code> "
                       f"or <code>--refine {period} \"what is wrong\"</code></p>")
        for v in (v for v in vs if v["period"] == period):
            out.append(f"<figure><div class='pair'><img src='{_inline(DIR / v['photo'])}' loading='lazy'><img src='{_inline(DIR / (v['name'] + '.png'))}' loading='lazy'></div>"
                       f"<figcaption>{html.escape(v['street'])}, spot {v['spot']}. Photograph {v['when']} by {html.escape(str(v['by']))} "
                       f"({html.escape(str(v['licence']))}).</figcaption></figure>")
    SHEET.write_text("\n".join(out))


def make(vs: list[dict], now: str) -> str | None:
    """Take the viewer's pictures and write the page. Returns why not, or None."""
    if not shutil.which("node") or not (WEB / "node_modules" / "playwright").exists():
        return "the viewer's tools are not installed (in web/: npm install, npx playwright install chromium)"
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / "views.json").write_text(json.dumps(vs))
    r = subprocess.run(["node", "scripts/review.mjs", str(DIR / "views.json"), str(DIR)], cwd=WEB, env={**os.environ, "AREA": area.NAME},
                       capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        return "the viewer could not take its pictures: " + (r.stderr.strip().splitlines() or ["no message"])[-1][:200]
    STATE.write_text(json.dumps({"of": now, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "views": len(vs), "periods": sorted({v["period"] for v in vs})}))
    return None


def run(ask: bool | None = None) -> dict | None:
    issues.clear("review")
    if not reference.INDEX.exists():
        print("review: no reference photographs for this area (audits: [reference]): nothing to compare the fronts with")
        return None
    now, vs = stamp(), views()
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("of") != now:
        why = make(vs, now)
        if why:
            issues.found("fronts_sheet_not_made", f"the review sheet was not made: {why}", todo="put that right, then: python -m pipeline.review", step="review")
            print("review: " + why)
            return None
        state = json.loads(STATE.read_text())
    periods = state["periods"]
    if (sys.stdin.isatty() if ask is None else ask):
        print(f"review: the sheet is {SHEET}")
        for p in periods:
            if _state(p, now) is None:
                a = input(f"  period {p}, {LABEL[p]}: [a]ccepted, [r]efine, enter to leave it open: ").strip().lower()
                if a in ("a", "accepted"):
                    decide(p, "accepted")
                elif a in ("r", "refine"):
                    decide(p, "refine", input("    what is wrong: ").strip())
    _page(vs, now)                                         # with the decisions as they now stand
    waiting = []
    for p in periods:
        d = _state(p, now)
        if d is None:
            old = decisions()["decisions"].get(str(p))
            waiting.append(p)
            issues.found("fronts_await_decision", f"the fronts of period {p} ({LABEL[p]}) wait for a decision"
                         + (f": the rules or the cells changed since they were {old['verdict']} on {old['at']}" if old else ""),
                         todo=f"look at {SHEET}, then: AREA={area.NAME} uv run python -m pipeline.review --accept {p}   or   --refine {p} \"what is wrong\"", step="review")
        elif d["verdict"] == "refine":
            issues.found("fronts_to_refine", f"the fronts of period {p} ({LABEL[p]}) were found wanting on {d['at']}: {d['note'] or 'no note'}",
                         todo="change the rule of that period in web/src/look.ts; the sheet is then made again and the period decided again", step="review")
    print(f"review: {len(vs)} pairs on the sheet for {len(periods)} period(s); "
          + (f"{len(waiting)} wait for a decision: {SHEET}" if waiting else "every period is decided"))
    return state


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--area" in args:                                   # the area is read when the package loads
        raise SystemExit("name the area in the environment: AREA=<name> uv run python -m pipeline.review ...")
    if args and args[0] in ("--accept", "--refine"):
        state = json.loads(STATE.read_text()) if STATE.exists() else None
        if not state or state.get("of") != stamp():
            raise SystemExit("the sheet is out of date or was never made: run python -m pipeline.review first, and look at it")
        which = state["periods"] if args[1] == "all" else [int(args[1])]
        if any(p not in state["periods"] for p in which):
            raise SystemExit(f"the sheet has periods {state['periods']}")
        if args[0] == "--refine" and len(args) < 3:
            raise SystemExit("say what is wrong: --refine 2 \"the balconies are too low\"")
        for p in which:
            decide(p, "accepted" if args[0] == "--accept" else "refine", " ".join(args[2:]))
        run(ask=False)
    else:
        run()
