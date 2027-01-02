"""The export's preparation called for the parts: what the cells read, by name, and the export's end run after them.

`export.area_ready` gets the area ready and hands all of it, by name, to the function it is given; that function makes the
cells, and the export then writes what is the area's and not a cell's. Here it is called in one of two ways (`prepare`):
with `then`, which makes and publishes the cells (cells.py), so that the whole export runs; or without, and the run is
stopped at the cells, for what only looks (`cells --status`, `--audit`, a build published elsewhere).

What the preparation writes on the way (it is not a pure function): interim/issues.json (the export's faults),
interim/streetlife_placed.json, interim/streetlife_objects.json, out/lettering.json, out/edges.json, the walls for the
graffiti layer (out/art_walls.json, out/art_edges.npy) and, by a river, banks.gpkg.
"""
from __future__ import annotations

import time


class _Got(Exception):
    pass


def prepare(profile: bool = False, then=None) -> dict:
    """{name: value} of everything the cells read, and `__seconds`, `__tail_s`.

    With `then`, the run is not stopped at the cells: `then(state)` makes and publishes them (the parts of rules.py), and the
    export goes on to its end: it reads the side files back from disk and writes what is the area's and not a cell's (the
    heightfields, `sides/_area.json` with the start and the ground read from the neighbours, the viewer's gathered files,
    the park gate's leaf, the ground classes)."""
    from .. import export
    state: dict = {}

    def grab(values):
        state.update(values)
        if then is None:
            raise _Got
        state["__seconds"] = time.time() - t
        then(state)

    t = time.time()
    prof = None
    if profile:
        import cProfile
        prof = cProfile.Profile()
        prof.enable()
    try:
        export.area_ready(grab)
    except _Got:
        pass
    finally:
        if prof:
            prof.disable()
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
