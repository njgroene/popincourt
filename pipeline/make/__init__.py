"""The build of the cells from their parts, kept in a store by what each part was made from.

    core.py       rules, sources, the store (objects, traces, refs) and the check of a part against its traces
    rules.py      the rules of a cell: a building, the trees, the furniture, ... the cell's mesh and its side file
    prepare.py    the export's preparation, its slow pieces kept as nodes; capture.py runs it up to the cells
    cells.py      the export step through the store (export.run comes here unless OLD_EXPORT=1)
    map.py        the compose step of a map through its parts' stores (compose.run comes here unless OLD_EXPORT=1)
    variants.py   another model of one building or landmark, built, served and dropped beside main
    shade_local.py, foreign.py, checks.py   the shadow over a window, meshes from another maker, the checks a change needs
    store.py      where the store is, the guards (an area named, only its own folders), and its upkeep (size, sweep)
    exams/        the proof harness: the edits and the exams of docs/pilot/notes.md

Its record, from the pilot to phase 0a, is docs/pilot/notes.md.
"""
