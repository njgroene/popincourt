"""The faults a run finds, and what it did about each.

Every step that checks its own work says here what it found. A fault is one of two things:

    repaired   the pipeline put it right by itself; the entry says how (`fixed`)
    open       it needs a person; the entry says what to do (`todo`)
    noted      a known limit of the data or the rules, with nothing to do about it here

    issues.found("cut_off_street", "boulevard de Strasbourg: 142 m of street no way leads to",
                 fixed="taken out of the outline", where=(x, y))
    issues.found("bridge_wants_model", "Passerelle Arletty stands as a plain deck",
                 todo="a hand file in config/landmarks/ with `bridge: Passerelle Arletty`")

The list is <interim>/issues.json; report.py prints it under the step that found it, and counts both
kinds at the end. A step drops its own entries when it does its work again (`issues.clear`), so the
list always describes the files on disk. Something that happened during a run and left nothing wrong
behind (a server that had to be asked twice) is an `event`: kept until the next run starts.

`where` is a point in Lambert-93; the report gives it in the viewer's metres east and north of the origin.
"""
from __future__ import annotations

import json
import time

from . import area

FILE = area.INTERIM / "issues.json"
CURRENT = ""          # the step the runner is in: the default owner of what is found


def load() -> list[dict]:
    return json.loads(FILE.read_text()) if FILE.exists() else []


def _save(rows: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(rows, indent=1, ensure_ascii=False))


def clear(step: str | None = None, code: str | None = None) -> None:
    """Forget what `step` found before (all of it, or one kind): it is about to look again."""
    step = step or CURRENT
    _save([r for r in load() if not (r["step"] == step and not r.get("event") and (code is None or r["code"] == code))])


def new_run() -> None:
    """A run begins: the events of the last one are history."""
    _save([r for r in load() if not r.get("event")])


def found(code: str, what: str, *, fixed: str | None = None, todo: str | None = None, where=None,
          step: str | None = None, event: bool = False, n: int | None = None) -> None:
    """Record a fault. Give `fixed` (what the pipeline did about it) or `todo` (what a person should do); with neither it is noted."""
    row = {"step": step or CURRENT or "run", "code": code, "what": what, "state": "repaired" if fixed else "open" if todo else "noted",
           "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if fixed:
        row["fixed"] = fixed
    if todo:
        row["todo"] = todo
    if where is not None:
        row["where"] = [round(float(where[0]), 1), round(float(where[1]), 1)]
    if n is not None:
        row["n"] = int(n)
    if event:
        row["event"] = True
    rows = [r for r in load() if not (r["step"] == row["step"] and r["code"] == code and r["what"] == what)]
    _save(rows + [row])


def of(step: str) -> list[dict]:
    return [r for r in load() if r["step"] == step]
