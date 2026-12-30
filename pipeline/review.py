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
  3. a decision is about the pictures it was given on. Each picture has a stamp of everything that can show in it:
     the rules (look.ts), the photograph, and what the viewer loads round the camera (every cell within its load
     radius, mesh and side file, and there the shade picture, the heightfield, the bridges' decks, the doors drawn
     by hand, the markets; the lettering). A period's decision stands while every one of its pictures has the stamp
     it had; when one changes, that picture is taken again and the period waits for a decision again. A change of
     look.ts changes every stamp. The others stand: a gate moved in one garden opens no gate whose pictures are
     far from it.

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


def _load_radius() -> float | None:
    """How far round the camera the viewer loads cells (LOAD_RADIUS in web/src/world.ts); None if it cannot be read,
    and then every cell counts as seen."""
    import re
    m = re.search(r"LOAD_RADIUS\s*=\s*([0-9.]+)", (WEB / "src" / "world.ts").read_text()) if (WEB / "src" / "world.ts").exists() else None
    return float(m.group(1)) if m else None


def _digest(b: bytes | None) -> str | None:
    return hashlib.sha1(b).hexdigest()[:16] if b is not None else None


def stamps(vs: list[dict]) -> dict[str, str]:
    """{view: the stamp of everything that can show in its picture}. Two equal stamps mean the same picture but for
    what moves by itself (the street life, the clock)."""
    import numpy as np
    from . import compose
    index = json.loads((OUT / "cells" / "index.json").read_text())
    if area.PARTS:                                         # a map: its meshes are its parts', and compose has their digests
        rec = json.loads(compose.RECORD.read_text()) if compose.RECORD.exists() else {}
        mesh, side = rec.get("digests", {}), rec.get("side_digests", {})
        cells = {c["name"]: (c["bounds"], mesh.get(c["name"]), side.get(c["name"])) for c in index["cells"]}
    else:
        cells = {c["name"]: (c["bounds"], _digest((OUT / "cells" / c["file"]).read_bytes()),
                             _digest((OUT / "sides" / f"{c['name']}.json").read_bytes()) if (OUT / "sides" / f"{c['name']}.json").exists() else None)
                 for c in index["cells"]}
    reach = _load_radius()
    rules = (WEB / "src" / "look.ts").read_bytes() if (WEB / "src" / "look.ts").exists() else b"-"
    read = lambda f: json.loads(f.read_text()) if f.exists() else None
    letters = _digest((OUT / "lettering.json").read_bytes()) if (OUT / "lettering.json").exists() else None
    doors, markets = read(OUT / "doors.json") or [], (read(OUT / "markets.json") or {}).get("markets", [])
    g = index["ground"]
    field = np.frombuffer((OUT / "cells" / g["file"]).read_bytes(), "<i2").reshape(g["ny"], g["nx"]) if (OUT / "cells" / g["file"]).exists() else None
    shade, pic = read(OUT / "shade.json"), None
    if shade and (OUT / "shade.png").exists():
        from PIL import Image
        pic = np.asarray(Image.open(OUT / "shade.png"))
    out = {}
    for v in vs:
        x, y = v["x"], v["y"]
        r = reach if reach is not None else 1e9
        near = lambda px, py, m=0.0: (px - x) ** 2 + (py - y) ** 2 <= (r + m) ** 2
        seen = sorted((n, a, b_) for n, (bd, a, b_) in cells.items()
                      if np.hypot(max(bd[0] - x, 0, x - bd[2]), max(bd[1] - y, 0, y - bd[3])) <= r + 1.0)
        h = hashlib.sha1()
        for part in (rules, json.dumps({k: v[k] for k in sorted(v)}, sort_keys=True).encode(), json.dumps(seen).encode(), str(reach).encode(),
                     json.dumps([g, letters]).encode(),
                     json.dumps([d for d in index.get("decks", []) if any(near(px, py, 1.0) for px, py in d["ring"])]).encode(),
                     json.dumps([d for d in doors if near(d.get("x", 0.0), d.get("y", 0.0), 1.0)] if all(isinstance(d, dict) for d in doors) else doors).encode(),
                     json.dumps([[m, _digest((OUT / m["file"]).read_bytes()) if m.get("file") and (OUT / m["file"]).exists() else None]
                                 for m in markets if near(m["at"][0], m["at"][1], 60.0)]).encode()):
            h.update(hashlib.sha1(part).digest())
        if field is not None:                              # the heightfield round the camera
            i0, i1 = int((x - r - g["x0"]) // g["res"]), int((x + r - g["x0"]) // g["res"]) + 2
            j0, j1 = int((y - r - g["y0"]) // g["res"]), int((y + r - g["y0"]) // g["res"]) + 2
            h.update(field[max(j0, 0):max(j1, 0), max(i0, 0):max(i1, 0)].tobytes())
        if pic is not None:                                # the shade picture round it: the sun's shadows on what is seen
            c0, c1 = int((x - r - shade["x0"]) // shade["res"]), int((x + r - shade["x0"]) // shade["res"]) + 2
            r0, r1 = int((shade["y1"] - (y + r)) // shade["res"]), int((shade["y1"] - (y - r)) // shade["res"]) + 2
            h.update(json.dumps([shade[k] for k in ("x0", "y1", "res", "nx", "ny", "z0", "step")]).encode())
            h.update(np.ascontiguousarray(pic[max(r0, 0):max(r1, 0), max(c0, 0):max(c1, 0)]).tobytes())
            h.update(json.dumps([t for t in shade.get("trees", []) if near(t[0] / 10, t[1] / 10, 30.0)]).encode())
        out[v["name"]] = h.hexdigest()[:20]
    return out


def period_stamps(vs: list[dict], st: dict[str, str]) -> dict[int, str]:
    """{period: the stamp of its pictures}: what a decision on it is about."""
    out = {}
    for p in sorted({v["period"] for v in vs}):
        out[p] = hashlib.sha1(json.dumps(sorted((v["name"], st[v["name"]]) for v in vs if v["period"] == p)).encode()).hexdigest()[:20]
    return out


def stamp(vs: list[dict] | None = None, st: dict[str, str] | None = None) -> str:
    """The stamp of the whole sheet: of every picture on it."""
    vs = views() if vs is None else vs
    st = stamps(vs) if st is None else st
    return hashlib.sha1(json.dumps(sorted(st.items())).encode()).hexdigest()[:10]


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


def _state(period: int, now: dict[int, str]) -> dict | None:
    """The decision on a period that still holds: made on pictures every one of which is as it was."""
    d = decisions()["decisions"].get(str(period))
    return d if d and d.get("of") == now.get(period) else None


def decide(period: int, verdict: str, note: str = "", now: dict[int, str] | None = None) -> None:
    if now is None:
        vs = views()
        now = period_stamps(vs, stamps(vs))
    d = decisions()
    d["decisions"][str(period)] = {"verdict": verdict, "note": note, "at": time.strftime("%Y-%m-%d"), "of": now[period]}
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


def _page(vs: list[dict], sheet: str, now: dict[int, str]) -> None:
    out = ["<!doctype html><meta charset='utf-8'><title>Fronts: drawn and photographed</title>",
           "<style>body{font:15px/1.45 system-ui,sans-serif;margin:24px;max-width:1500px;color:#223}h2{margin-top:36px}"
           ".pair{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0 4px}.pair img{width:100%;display:block}"
           "figure{margin:0 0 22px}figcaption{color:#556;font-size:13px}.gate{padding:8px 12px;border-left:4px solid #c80;background:#fff7e6}"
           ".gate.ok{border-color:#3a7;background:#eefaf2}.gate.no{border-color:#c33;background:#fdeeee}code{background:#eef;padding:1px 4px}</style>",
           f"<h1>{html.escape(area.TITLE)}: the fronts as drawn, beside the fronts as photographed</h1>",
           "<p>Left, a street photograph from Panoramax. Right, the viewer from the same place, looking the same way. The photographs are "
           "for looking at only: nothing in them is traced or measured, and neither they nor this page are shipped (the page holds its pictures: it is one file). The dates behind the "
           "periods are IGN's and coarse, and a front is drawn as the type of its period, not as itself: look for whether the street reads "
           f"right, not for a match window by window. Sheet {sheet}.</p>"]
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


def make(vs: list[dict], st: dict[str, str], had: dict) -> str | None:
    """Take again the viewer's pictures whose stamp changed (or that are missing), and keep the stamps. Returns why
    not, or None."""
    if not shutil.which("node") or not (WEB / "node_modules" / "playwright").exists():
        return "the viewer's tools are not installed (in web/: npm install, npx playwright install chromium)"
    DIR.mkdir(parents=True, exist_ok=True)
    was = had.get("stamps", {})
    again = [v for v in vs if was.get(v["name"]) != st[v["name"]] or not (DIR / f"{v['name']}.png").exists()]
    if again:
        (DIR / "views.json").write_text(json.dumps(again))
        r = subprocess.run(["node", "scripts/review.mjs", str(DIR / "views.json"), str(DIR)], cwd=WEB, env={**os.environ, "AREA": area.NAME},
                           capture_output=True, text=True, timeout=3600)
        if r.returncode != 0:
            return "the viewer could not take its pictures: " + (r.stderr.strip().splitlines() or ["no message"])[-1][:200]
    print(f"review: {len(again)} of {len(vs)} pictures taken again, the others are as they were", flush=True)
    STATE.write_text(json.dumps({"of": stamp(vs, st), "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "views": len(vs), "taken": len(again),
                                 "periods": sorted({v["period"] for v in vs}), "stamps": st}))
    return None


def run(ask: bool | None = None) -> dict | None:
    issues.clear("review")
    if not reference.INDEX.exists():
        print("review: no reference photographs for this area (audits: [reference]): nothing to compare the fronts with")
        return None
    vs = views()
    st = stamps(vs)
    sheet, now = stamp(vs, st), period_stamps(vs, st)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("of") != sheet or state.get("stamps") != st:
        why = make(vs, st, state)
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
                    decide(p, "accepted", now=now)
                elif a in ("r", "refine"):
                    decide(p, "refine", input("    what is wrong: ").strip(), now=now)
    _page(vs, sheet, now)                                  # with the decisions as they now stand
    waiting = []
    for p in periods:
        d = _state(p, now)
        if d is None:
            old = decisions()["decisions"].get(str(p))
            waiting.append(p)
            issues.found("fronts_await_decision", f"the fronts of period {p} ({LABEL[p]}) wait for a decision"
                         + (f": a picture it was {old['verdict']} on has changed since {old['at']} (the rules, or what stands round the camera)" if old else ""),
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
        vs = views()
        st = stamps(vs)
        if not state or state.get("of") != stamp(vs, st) or state.get("stamps") != st:
            raise SystemExit("the sheet is out of date or was never made: run python -m pipeline.review first, and look at it")
        which = state["periods"] if args[1] == "all" else [int(args[1])]
        if any(p not in state["periods"] for p in which):
            raise SystemExit(f"the sheet has periods {state['periods']}")
        if args[0] == "--refine" and len(args) < 3:
            raise SystemExit("say what is wrong: --refine 2 \"the balconies are too low\"")
        for p in which:
            decide(p, "accepted" if args[0] == "--accept" else "refine", " ".join(args[2:]), now=period_stamps(vs, st))
        run(ask=False)
    else:
        run()
