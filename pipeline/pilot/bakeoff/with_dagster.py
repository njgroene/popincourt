"""The bake-off rule on dagster (https://dagster.io/docs): software-defined assets partitioned by cell, each with a
code version, returning a data version (the hash of what it made). Dagster marks an asset partition stale when its
code version changed or an upstream data version it was made from changed; a partition made again whose data version
is the same leaves what is downstream of it not stale."""
from __future__ import annotations

import hashlib
import os

import dagster as dg

from pipeline.pilot.bakeoff import common as C

RAN: list = []
NAMES = [f"{ix}_{iy}" for ix, iy in C.region()]
CELLS = dg.StaticPartitionsDefinition(NAMES)


def _h(b: bytes) -> str:
    return hashlib.blake2b(b, digest_size=16).hexdigest()


def _key(context) -> tuple:
    a, b = context.partition_key.split("_")
    return int(a), int(b)


@dg.asset(partitions_def=CELLS, code_version="1")
def trees_of(context) -> dg.Output:
    rows = C.cut(C.read_table(), _key(context))
    RAN.append(("trees_of", context.partition_key))
    return dg.Output(rows, data_version=dg.DataVersion(_h(repr(rows).encode())))


@dg.asset(partitions_def=CELLS, code_version=C.VERSION)
def trees_part(context, trees_of) -> dg.Output:
    b = C.trees_part(trees_of)
    RAN.append(("trees_part", context.partition_key))
    return dg.Output(b, data_version=dg.DataVersion(_h(b)))


@dg.asset(partitions_def=CELLS, code_version="1")
def cell(context, trees_part) -> dg.Output:
    b = C.cell_bytes(_key(context), trees_part)
    RAN.append(("cell", context.partition_key))
    return dg.Output(b, data_version=dg.DataVersion(_h(b)))


ASSETS = [trees_of, trees_part, cell]


def instance() -> dg.DagsterInstance:
    home = C.DIR / "dagster"
    home.mkdir(parents=True, exist_ok=True)
    os.environ["DAGSTER_HOME"] = str(home)
    return dg.DagsterInstance.get()


def stale(inst, names=None) -> dict:
    """{asset: [partitions stale or never made]}: dagster's own resolver (an internal class: no public API gives it)."""
    # (as dagster's own test helper builds it: dagster._utils.test.data_versions.get_stale_status_resolver)
    from dagster._core.definitions.data_version import StaleStatus
    from dagster._utils.test.data_versions import get_stale_status_resolver
    res = get_stale_status_resolver(inst, ASSETS)
    out = {}
    for a in ("trees_of", "trees_part", "cell"):
        k = dg.AssetKey(a)
        out[a] = [p for p in (names or NAMES) if res.get_status(k, p) != StaleStatus.FRESH]
    return out


def build(keys=None, everything=False):
    """Make what is stale. trees_of is always run (it has no upstream asset to be stale from: the table is not an
    asset here), then trees_part and cell where stale."""
    RAN.clear()
    inst = instance()
    names = [f"{ix}_{iy}" for ix, iy in (keys or C.region())]
    for p in names:
        dg.materialize([trees_of], partition_key=p, instance=inst)
    for a in ("trees_part", "cell"):                  # in order: a cell is stale only once its part has a new data version
        st = stale(inst, names)[a]
        for p in names:
            if p in st or everything:
                dg.materialize(ASSETS, partition_key=p, instance=inst, selection=[a])
    return {"made": [r for r in RAN if r[0] != "trees_of"], "sliced": sum(r[0] == "trees_of" for r in RAN)}
