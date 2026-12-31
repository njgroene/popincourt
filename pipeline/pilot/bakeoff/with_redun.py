"""The bake-off rule on redun (https://insitro.github.io/redun/): tasks with a version, cached by the hash of their
arguments. A read is an argument: the cell's rows are the output of a task `trees_of`, so a cell whose rows did not
change calls `trees_part` with the same argument, and redun takes it from its cache."""
from __future__ import annotations

from redun import Scheduler, task
from redun.config import Config

from pipeline.pilot.bakeoff import common as C

redun_namespace = "bake"
RAN: list = []                                # what was really run, for the bake-off's tally


@task(version="1")
def trees_of(table_hash: str, ix: int, iy: int) -> list:
    """One cell's rows. Its argument is the table's hash: every cell's is run again when the table changes."""
    RAN.append(("trees_of", (ix, iy)))
    return C.cut(C.read_table(), (ix, iy))


@task(version=C.VERSION)
def trees_part(rows: list) -> bytes:
    RAN.append(("trees_part", None))
    return C.trees_part(rows)


@task(version="1")
def cell(ix: int, iy: int, part: bytes) -> bytes:
    RAN.append(("cell", (ix, iy)))
    return C.cell_bytes((ix, iy), part)


@task(version="1")
def region(table_hash: str, keys: list) -> list:
    return [cell(ix, iy, trees_part(trees_of(table_hash, ix, iy))) for ix, iy in keys]


def scheduler() -> Scheduler:
    (C.DIR / "redun").mkdir(parents=True, exist_ok=True)
    s = Scheduler(config=Config({"backend": {"db_uri": f"sqlite:///{C.DIR / 'redun' / 'redun.db'}"}}))
    s.load(migrate=True)                      # the database is made or opened here (the CLI does this for you)
    return s


def build(keys=None):
    RAN.clear()
    keys = [list(k) for k in (keys or C.region())]
    scheduler().run(region(C.file_hash(), keys))
    return {"made": [r for r in RAN if r[0] != "trees_of"], "sliced": sum(r[0] == "trees_of" for r in RAN)}
