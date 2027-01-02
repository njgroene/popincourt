"""Where the seconds of the export's preparation go, statement by statement (phase 0c of docs/plan: the wait after an edit).

`MAKE_TIMING=1` in the environment of an export through the store (`pipeline.run`, `python -m pipeline.export`,
`python -m pipeline.make.cells`) watches the body of `export.area_ready`, and only it, with Python's own monitoring
(`sys.monitoring`, PEP 669: a callback on each line of that one function, none anywhere else, so what it calls runs at
full speed). The time from one line to the next is put to the statement of the function's body that holds the line:
a call to `terrain.ground()`, a loop over the parks. The parts' own work (checked, made, published: make/cells.py
times it by itself) is left out by `pause`/`resume`. The result goes into data/store/<area>/last_build.json under
`prepare_lines` (seconds by statement, first line and its number) and is printed by `python -m pipeline.make.wait`.

Nothing is changed in what is made: the monitoring only reads the clock.
"""
from __future__ import annotations

import ast
import bisect
import os
import sys
import time
from pathlib import Path

ON = os.environ.get("MAKE_TIMING", "") not in ("", "0")
TOOL = 4                                                  # a free tool id of sys.monitoring (0 debugger, 1 coverage, 2 profiler, 5 optimizer)
ROOT = Path(__file__).resolve().parents[2]


class Lines:
    def __init__(self):
        from .. import export
        self.code = export.area_ready.__code__
        src = (ROOT / "pipeline" / "export.py").read_text()
        lines = src.splitlines()
        fn = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "area_ready")
        body = [s for s in fn.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
        self.starts = [s.lineno for s in body]
        self.ends = [s.end_lineno for s in body]
        self.names = [f"{s.lineno}: {lines[s.lineno - 1].strip()[:90]}" for s in body]
        self.secs = [0.0] * len(body)
        self.cur, self.t = None, None

    def _stmt(self, line):
        i = bisect.bisect_right(self.starts, line) - 1
        return i if i >= 0 and line <= self.ends[i] else None

    def _line(self, code, line):
        now = time.perf_counter()
        if self.cur is not None and self.t is not None:
            self.secs[self.cur] += now - self.t
        i = self._stmt(line)
        if i is not None:
            self.cur = i
        self.t = now

    def start(self):
        m = sys.monitoring
        m.use_tool_id(TOOL, "make.timing")
        m.register_callback(TOOL, m.events.LINE, self._line)
        m.set_local_events(TOOL, self.code, m.events.LINE)
        self.t0 = time.perf_counter()

    def pause(self):
        now = time.perf_counter()
        if self.cur is not None and self.t is not None:
            self.secs[self.cur] += now - self.t
        self.t = None

    def resume(self):
        self.t = time.perf_counter()

    def stop(self) -> list:
        self.pause()
        m = sys.monitoring
        m.set_local_events(TOOL, self.code, 0)
        m.register_callback(TOOL, m.events.LINE, None)
        m.free_tool_id(TOOL)
        rows = sorted(((round(s, 3), n) for s, n in zip(self.secs, self.names) if s >= 0.005), reverse=True)
        return [[n, s] for s, n in rows]


WATCH: Lines | None = None


def start():
    global WATCH
    if ON and WATCH is None:
        WATCH = Lines()
        WATCH.start()


def pause():
    if WATCH is not None:
        WATCH.pause()


def resume():
    if WATCH is not None:
        WATCH.resume()


def stop():
    global WATCH
    if WATCH is None:
        return None
    rows, WATCH = WATCH.stop(), None
    return rows
