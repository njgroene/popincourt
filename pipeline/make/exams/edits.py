"""The exam edits: each made in a copy of the repository and taken back, the same for the build through the store and
for the switch's whole-cell path (stages 1 and 2 of docs/pilot/notes.md, phase 0a).

    AREA=paris11 uv run python -m pipeline.make.exams.edits apply <n>     make edit n (a backup of each file it touches is kept)
    AREA=paris11 uv run python -m pipeline.make.exams.edits revert <n>    put every file back from its backup
    AREA=paris11 uv run python -m pipeline.make.exams.edits list

None of these edits is meant to stay: the door of edit 1 has no photograph and is taken out again (AGENTS.md: a
door nobody photographed is left to the rule).
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BACK = ROOT / "data" / "exams" / "edits"
I11 = ROOT / "data" / "areas" / "paris11" / "interim"
EXPORT = ROOT / "pipeline" / "export.py"
BUILDING = "BATIMENT0000000245187409_0"     # in cell 3_-7, rue Saint-Sébastien side of the region
NEAR_OBERKAMPF = "BATIMENT0000000245187318_0"

EDITS = {
    "1": "a door added to config/doors.yaml on a house by the métro Oberkampf (cell 2_-3 side)",
    "2": f"one building's height in interim/buildings.gpkg, +6 m ({BUILDING})",
    "3": "the code of the trees' crowns (add_tree): crowns 5 % wider",
    "4a": "the code of the roofs' dormers, for one street only (rue Oberkampf's buildings, by a test on the building's id list)",
    "4b": "the same dormer change everywhere",
    "5a": "a comment added to export.py (no output change)",
    "5b": "the code of the métro entrances' surround: its posts 2 cm thicker (a few cells change)",
    "6": "the title of config/areas/paris11.yaml",
    "7": "the ground's level at one place: the LiDAR ground model (interim/dtm.npz) raised 0.5 m over 12 x 12 m of rue Oberkampf",
    "10a": "the Cirque d'Hiver's hand file (config/landmarks/cirque_d_hiver.yaml): its lantern 4 m taller and its roof cone steeper",
    "11": "a park's gate: a second gate written by hand for the Jardin May Picqueray (config/parks.yaml), where the rule found one",
    "h": "any arrondissement (AREA): one building's height in interim/buildings.gpkg, +6 m: the flat-roofed building measured by LiDAR nearest the area's start (phase 0c)",
    "d": "any arrondissement (AREA): a door added to config/doors.yaml on the longest wall of the second such building (phase 0c)",
    "bundles": "paris11's config: `bundles: [art]` made `bundles: []` (the artworks go; phase 0c, second round)",
    "volume": "config/graffiti.yaml: `volume: 1.0` made 0.8 (phase 0c, second round)",
    "quay": "config/quays.yaml: the first piece's `level` 0.1 m higher (paris4; phase 0c, second round)",
    "const": "a constant of pipeline/terrain.py: AXIS_R 2.5 made 3.0 (the drawn ground's node; phase 0c, second round)",
    "osmpark": "the OpenStreetMap base bundle (data/raw/osm/district_buffer100.json): the Jardin May Picqueray's name changed; only in a "
               "copy whose file is its own (one link; refused otherwise), put back by revert (phase 0c, second round)",
    "10b": "the Cirque d'Hiver's footprint: its porch on the rue Amelot drawn 3 m deeper (config/landmarks/cirque_d_hiver.yaml), some 25 m2 more ground",
}


def _backup(f: Path, n: str) -> None:
    d = BACK / n
    d.mkdir(parents=True, exist_ok=True)
    t = d / f.relative_to(ROOT).as_posix().replace("/", "__")
    if not t.exists():
        shutil.copy2(f, t)


def _sub(f: Path, n: str, old: str, new: str, count: int = 1) -> None:
    _backup(f, n)
    s = f.read_text()
    assert s.count(old) >= 1, f"{old!r} not in {f}"
    f.write_text(s.replace(old, new, count))


def _near_start(k: int, flat: bool = False) -> str:
    """The id of the k-th building measured by LiDAR (in the area, over 100 m2) nearest the area's start: a building
    any arrondissement has, chosen the same way each time. `flat`: one with no roof profile (roofs.json), whose eave is
    its `height` (a building with a profile is drawn at the profile's eave, and a change of `height` draws nothing new)."""
    import geopandas as gpd
    import shapely
    from ... import area, grid, roofs
    b = gpd.read_file(area.INTERIM / "buildings.gpkg")
    b = b[(b.height_source == "lidar").values & b.in_test_area.astype(bool).values & (b.area > 100).values]
    if flat:
        prof = roofs.load()
        b = b[~b.bid.isin(list(prof)).values]
    d = b.distance(shapely.Point(*grid.own_origin()))
    return str(b.bid.loc[d.sort_values().index[k]])


def _door(n: str, bid: str, at_gpkg: Path, tag: str) -> None:
    import geopandas as gpd
    import numpy as np
    import shapely
    from pyproj import Transformer
    b = gpd.read_file(at_gpkg)
    g = b.geometry[b.bid == bid].iloc[0]
    g = max(getattr(g, "geoms", [g]), key=lambda x: x.area)
    c = np.asarray(g.exterior.coords)
    k = int(np.argmax(np.hypot(*(c[1:] - c[:-1]).T)))          # its longest wall
    a, e = c[k], c[k + 1]
    mid, d = (a + e) / 2, (e - a) / np.hypot(*(e - a))
    nrm = np.array([d[1], -d[0]])
    if g.contains(shapely.Point(*(mid + nrm * 0.5))):
        nrm = -nrm
    faces = float(np.degrees(np.arctan2(nrm[0], nrm[1]))) % 360
    lon, lat = Transformer.from_crs(2154, 4326, always_xy=True).transform(*mid)
    f = ROOT / "config" / "doors.yaml"
    _backup(f, n)
    f.write_text(f.read_text().rstrip("\n") + f"""

  - id: "{tag}"
    name: "Exam test door (taken out again)"
    address: "exam"
    at: [{lon:.7f}, {lat:.7f}]
    faces: {faces:.0f}
    opening: [2.6, 3.8]
    head: round
    surround: band
    paint: green
    leaves: fields
    over: wood
    with: []
    # Exam edit {n}: no photograph; taken out again after the measurement.
""")


def apply(n: str) -> None:
    if n in ("h", "d"):
        from ... import area
        f = area.INTERIM / "buildings.gpkg"
        if n == "h":
            import geopandas as gpd
            bid = _near_start(0, flat=True)
            _backup(f, n)
            b = gpd.read_file(f)
            b.loc[b.bid == bid, "height"] += 6.0
            b.to_file(f, driver="GPKG")
        else:
            bid = _near_start(1)
            _door(n, bid, f, f"exam_{area.NAME}")
        print(f"edit {n} made on {bid}")
        return
    if n == "1":
        import geopandas as gpd
        import numpy as np
        from pyproj import Transformer
        b = gpd.read_file(I11 / "buildings.gpkg")
        g = b.geometry[b.bid == NEAR_OBERKAMPF].iloc[0]
        c = np.asarray(g.exterior.coords)
        k = int(np.argmax(np.hypot(*(c[1:] - c[:-1]).T)))          # its longest wall
        a, e = c[k], c[k + 1]
        mid, d = (a + e) / 2, (e - a) / np.hypot(*(e - a))
        nrm = np.array([d[1], -d[0]])
        if g.contains(__import__("shapely").Point(*(mid + nrm * 0.5))):
            nrm = -nrm
        faces = float(np.degrees(np.arctan2(nrm[0], nrm[1]))) % 360
        lon, lat = Transformer.from_crs(2154, 4326, always_xy=True).transform(*mid)
        f = ROOT / "config" / "doors.yaml"
        _backup(f, n)
        f.write_text(f.read_text().rstrip("\n") + f"""

  - id: "exam1"
    name: "Exam test door (taken out again)"
    address: "rue Oberkampf (11e)"
    at: [{lon:.7f}, {lat:.7f}]
    faces: {faces:.0f}
    opening: [2.6, 3.8]
    head: round
    surround: band
    paint: green
    leaves: fields
    over: wood
    with: []
    # Exam edit 1: no photograph; taken out again after the measurement.
""")
    elif n == "2":
        import geopandas as gpd
        f = I11 / "buildings.gpkg"
        _backup(f, n)
        b = gpd.read_file(f)
        b.loc[b.bid == BUILDING, "height"] += 6.0
        b.to_file(f, driver="GPKG")
    elif n == "3":
        _sub(EXPORT, n, "rad = np.array([crown_r * sh, crown_r * sh, rz * sv])", "rad = np.array([crown_r * sh * 1.05, crown_r * sh * 1.05, rz * sv])")
    elif n == "4a":                                       # the present pipeline cannot be told "here": the street is in the code
        _sub(EXPORT, n, "add_slab(m, _rect(p, t, inward, 1.05, back, (0, 0.16 + back / 2)), eave + 0.05, eave + ht, roofc)",
             "add_slab(m, _rect(p, t, inward, 1.25 if poly.intersects(EXAM_STREET) else 1.05, back, (0, 0.16 + back / 2)), eave + 0.05, eave + ht, roofc)")
        _sub(EXPORT, n, "\ndef add_roof_detail(", "\nEXAM_STREET = shapely.from_wkt(\"POLYGON ((653598.7 6862737.1, 653765.9 6862835.3, 653880 6862908.1, 653899.1 6862909.5, 653913.6 6862896.9, 653916.2 6862885, 653911.5 6862871.3, 653877.7 6862846.5, 653791.9 6862792.6, 653625.9 6862695.2, 653614.2 6862691.8, 653602.3 6862694.3, 653589.7 6862708.7, 653590.9 6862727.8, 653598.7 6862737.1))\")   # exam edit 4a: rue Oberkampf in the region\n\n\ndef add_roof_detail(")
    elif n == "4b":
        _sub(EXPORT, n, "add_slab(m, _rect(p, t, inward, 1.05, back, (0, 0.16 + back / 2)), eave + 0.05, eave + ht, roofc)",
             "add_slab(m, _rect(p, t, inward, 1.25, back, (0, 0.16 + back / 2)), eave + 0.05, eave + ht, roofc)")
    elif n == "5b":
        _sub(EXPORT, n, "add_prism(m, p[0], p[1], 0.04, zb, zb + 1.1, 5, col(METAL))", "add_prism(m, p[0], p[1], 0.06, zb, zb + 1.1, 5, col(METAL))")
    elif n == "5a":
        _sub(EXPORT, n, "def add_tree(m: Mesh,", "# (exam edit 5a: a comment, no output change)\ndef add_tree(m: Mesh,")
    elif n == "bundles":
        _sub(ROOT / "config" / "areas" / "paris11.yaml", n, "bundles: [art]", "bundles: []   ")
    elif n == "volume":
        _sub(ROOT / "config" / "graffiti.yaml", n, "\nvolume: 1.0", "\nvolume: 0.8")
    elif n == "quay":
        f = ROOT / "config" / "quays.yaml"
        s = f.read_text()
        m = re.search(r"(?m)^(\s+level: )(-?[0-9.]+)", s)
        _backup(f, n)
        f.write_text(s[:m.start()] + m.group(1) + str(round(float(m.group(2)) + 0.1, 2)) + s[m.end():])
    elif n == "const":
        _sub(ROOT / "pipeline" / "terrain.py", n, "\nAXIS_R = 2.5 ", "\nAXIS_R = 3.0 ")
    elif n == "osmpark":
        import os
        f = ROOT / "data" / "raw" / "osm" / "district_buffer100.json"
        if f.stat().st_nlink != 1:                        # a hard link may be the main checkout's file under another name
            raise SystemExit(f"{f} has {f.stat().st_nlink} links: it may be another checkout's file; not touched")
        d = json.loads(f.read_text())
        e = next(e for e in d["elements"] if e.get("type") == "way" and e.get("id") == 15459294)
        _backup(f, n)
        e["tags"]["name"] = e["tags"]["name"] + " (exam)"
        tmp = f.with_name(f.name + ".exam.tmp")           # a new file put in its place: never written in place
        tmp.write_text(json.dumps(d))
        os.replace(tmp, f)
    elif n == "6":
        _sub(ROOT / "config" / "areas" / "paris11.yaml", n, "title: Paris 11e", "title: Paris 11e arrondissement")
    elif n == "7":
        import numpy as np
        f = I11 / "dtm.npz"
        _backup(f, n)
        z = dict(np.load(f))
        X, Y = 653753.7, 6862798.8                       # the middle of rue Oberkampf in the region
        i0, j0 = int((X - 6 - z["x0"]) / z["res"]), int((Y - 6 - z["y0"]) / z["res"])
        z["z"] = z["z"].copy()
        z["z"][j0:j0 + 6, i0:i0 + 6] += np.float32(0.5)
        np.savez(f, **z)
    elif n == "10a":
        f = ROOT / "config" / "landmarks" / "cirque_d_hiver.yaml"
        _sub(f, n, "profile: [[22.6, 3.5], [25.6, 3.5]]", "profile: [[22.6, 3.5], [29.6, 3.5]]")
        _sub(f, n, "profile: [[25.6, 3.9], [26.1, 3.9], [26.5, 2.0], [27.3, 0.9], [27.5, 0.3]]",
             "profile: [[29.6, 3.9], [30.1, 3.9], [31.5, 2.0], [32.8, 0.9], [33.5, 0.3]]")
        _sub(f, n, "profile: [[27.5, 0.22], [28.0, 0.3], [28.3, 0.12], [29.2, 0.0]]", "profile: [[33.5, 0.22], [34.0, 0.3], [34.3, 0.12], [35.2, 0.0]]")
    elif n == "10b":
        f = ROOT / "config" / "landmarks" / "cirque_d_hiver.yaml"
        _sub(f, n, "box: {rect: [20.6, -4.2, 22.9, 4.2], z: [0, 6.2], roof: gable, top: 7.9}",
             "box: {rect: [20.6, -4.2, 25.9, 4.2], z: [0, 6.2], roof: gable, top: 7.9}")
    elif n == "11":
        import numpy as np
        park = next(p for p in json.loads((I11 / "parks.json").read_text()) if p["osm"] == "way 15459294")
        g = park["gates"][0]
        ring = np.asarray(park["ring"] if not isinstance(park["ring"][0][0], list) else park["ring"][0], float)
        mid = (np.asarray(g["a"]) + np.asarray(g["b"])) / 2
        far = ring[int(np.argmax(np.hypot(*(ring - mid).T)))]
        f = ROOT / "config" / "parks.yaml"
        _backup(f, n)
        f.write_text(f.read_text().rstrip("\n") + f"""

way 15459294:             # Jardin May Picqueray, 11th: exam edit 11 (taken out again), a second gate at the far corner
  gates: [[{mid[0]:.2f}, {mid[1]:.2f}], [{far[0]:.2f}, {far[1]:.2f}]]
""")
    else:
        raise SystemExit(f"no edit {n}")


def revert(n: str) -> None:
    d = BACK / n
    for t in sorted(d.iterdir()) if d.exists() else []:
        f = ROOT / t.name.replace("__", "/")
        tmp = f.with_name(f.name + ".exam.tmp")           # a new file put in its place (a new time: what is made from it
        shutil.copyfile(t, tmp)                           # sees it changed), never written in place
        tmp.replace(f)
        t.unlink()
    print(f"edit {n} taken back")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] in ("apply", "revert"):                 # an edit is made in one arrondissement's files: named, never a map;
        from .. import store                              # the numbered edits are paris11's
        name = store.arrondissement()
        if (a[1][0].isdigit() or a[1] in ("bundles", "osmpark")) and name != "paris11":
            raise SystemExit(f"edit {a[1]} is made in paris11's files: AREA=paris11 (not {name})")
    if a[0] == "list":
        for k, v in EDITS.items():
            print(k, v)
    elif a[0] == "apply":
        apply(a[1])
        print(f"edit {a[1]} made: {EDITS[a[1]]}")
    elif a[0] == "revert":
        revert(a[1])
