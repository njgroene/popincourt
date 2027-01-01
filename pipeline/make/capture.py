"""The present export's preparation, run up to the cells and stopped there: what `one` reads, by name.

`export.run_whole` gets the area ready in one function and then hands each cell to `_each`. Here `_each` is replaced, for
the length of one call, by a function that takes the closure of `one` (every value the preparation left for the cells,
by the name `one` reads it under) and stops the run. Nothing in export.py is changed. The record of what the cells were
made from (`out/sides/_made_from.json`) is not touched: the run is pointed at a scratch copy of it.

What the preparation writes on the way (it is not a pure function): interim/issues.json (the export's faults),
interim/streetlife_placed.json, interim/streetlife_objects.json, out/lettering.json, the graffiti step's placed file
and, by a river, banks.gpkg. Each is written with the same content as by the present export.
"""
from __future__ import annotations

import time
from pathlib import Path


class _Got(Exception):
    pass


def prepare(profile: bool = False, then=None) -> dict:
    """{name: value} of everything `one` reads, plus `__one` and `__made_from` (the present functions, for comparison),
    and `__seconds`.

    With `then`, the run is not stopped at the cells: `then(state)` makes and publishes them (the parts of rules.py), and the
    export goes on to its end as if every cell had been kept by its fingerprint: it reads the side files back from disk
    and writes what is the area's and not a cell's (the heightfields, `sides/_area.json` with the start and the ground
    read from the neighbours, the viewer's gathered files, the park gate's leaf, the ground classes), as it always does."""
    from .. import export
    state: dict = {}

    def grab(cell, keys):
        fv = dict(zip(cell.__code__.co_freevars, [c.cell_contents for c in cell.__closure__]))
        one, mf = fv["one"], fv["made_from"]
        state.update(dict(zip(one.__code__.co_freevars, [c.cell_contents for c in one.__closure__])))
        state["__one"], state["__made_from"], state["__keys"] = one, mf, keys
        if then is None:
            raise _Got
        state["__seconds"] = time.time() - t
        then(state)
        return [("parts", None) for _ in keys]            # each cell as if kept: its side file is read back from disk

    keep_each, keep_mf = export._each, export.MADE_FROM
    export._each = grab
    export.PARTS_TAIL = then is not None
    export.MADE_FROM = Path(export.SIDES) / "_made_from.parts-scratch.json"
    t = time.time()
    prof = None
    if profile:
        import cProfile
        prof = cProfile.Profile()
        prof.enable()
    try:
        export.run_whole(check=True)
    except _Got:
        pass
    finally:
        if prof:
            prof.disable()
        export._each, export.MADE_FROM, export.PARTS_TAIL = keep_each, keep_mf, False
        Path(export.SIDES, "_made_from.parts-scratch.json").unlink(missing_ok=True)
    state.setdefault("__seconds", time.time() - t)
    state["__tail_s"] = time.time() - t - state["__seconds"]
    state["__profile"] = prof
    return state


if __name__ == "__main__":
    import pstats
    import sys
    from . import store
    store.arrondissement()                                # the export's preparation is an arrondissement's
    s = prepare(profile=True)
    print(f"preparation: {s['__seconds']:.1f} s; {len([k for k in s if not k.startswith('__')])} values")
    st = pstats.Stats(s["__profile"])
    st.sort_stats("cumulative").print_stats(int(sys.argv[1]) if len(sys.argv) > 1 else 60)
