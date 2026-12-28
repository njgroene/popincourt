"""Downloads that are the same file whichever area asks for them, kept once for all areas.

An aerial square on IGN's fixed 500 m grid and a street photograph named by its Panoramax id do not depend
on the outline: two areas that overlap, or a map made of areas already built, want the very same files.
They are kept under data/raw (`ign/ortho`, `fronts/photos`), beside the LiDAR tiles, and every area reads
them there, so a second area fetches only what the first did not.

Before they were shared, each area kept its own copy under data/raw/areas/<name>. Those copies stay where
they are: `folder` gives each a second name in the shared folder (a hard link: the same bytes on disk, not
a copy; a copy only where the disk cannot link). Nothing under data/raw is moved or deleted.
"""
from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path

from . import area


@lru_cache(maxsize=None)
def folder(sub: str) -> Path:
    """The shared folder data/raw/<sub>, holding every file the areas keep under their own <sub>."""
    d = area.RAW / sub
    d.mkdir(parents=True, exist_ok=True)
    have = {e.name for e in os.scandir(d)}
    for old in sorted((area.RAW / "areas").glob(f"*/{sub}")):
        for e in os.scandir(old):
            if e.name in have or e.name.endswith(".part") or not e.is_file() or not e.stat().st_size:
                continue
            try:
                os.link(e.path, d / e.name)
            except OSError:
                shutil.copy2(e.path, d / e.name)
            have.add(e.name)
    return d


def size(sub: str, names) -> int:
    """What the named files of a shared folder weigh, those that are there."""
    d = folder(sub)
    return sum((d / n).stat().st_size for n in names if (d / n).exists())
