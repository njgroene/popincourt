# Pilot: local edits without a global rebuild (paris11, Oberkampf to Bastille)

Branch `pilot/local-build`. Code: `pipeline/pilot/`. Results: `docs/pilot/bench/` (present chain), `docs/pilot/exam/`
(pilot), `docs/pilot/bakeoff/`. Nothing under `data/` committed. No request to any host except PyPI (the bake-off's
packages, installed in a separate venv, `data/pilot/bakeoff-venv`).

## Region and conditions

- 47 of paris11's 242 cells: the cells touched by the hull of the stations Oberkampf, Saint-Ambroise, Richard Lenoir,
  Bréguet-Sabin and Bastille, grown by 120 m (`region.py`, `region.json`).
- The branch was 31 commits behind `main`, while the data on disk had been built by `main` (the graffiti and artworks
  steps). It was fast-forwarded to `main` (98c1dcd) before any work.
- Present runs ran in the worktree. Pilot runs ran in a copy of the worktree in the scratchpad (data cloned with
  `cp -cR`). The two exams ran at the same time, and other agents' check scripts ran throughout, so every second below
  carries noise. Runs of the same stage repeated within about 10 % (smoke 156.2 to 157.0 s, parks 126.1 to 126.6 s).
- Present chain (`bench.py`): `pipeline.run --area paris11`, then `pipeline.run --area paris`, then `npm run build`
  (AREA=paris11), then the step-7 checks, one at a time. quays.mjs was left out because paris11 has no lower quay.
- Pilot chain (`build.py --publish out`): prepare, check and make the parts, write only the changed cells and side
  files into `data/areas/paris11/out`, then gather the viewer's area files.
- Each edit is applied, measured, reverted and measured again. Afterwards every cell, side file and gathered viewer file
  of the region is hashed and compared with its state before the edit.

## A. The present chain, stage by stage (seconds)

"to export" is the sum of paris11's steps up to and including export: the earliest point at which the cells on disk
are new. "after" lists the steps after export that took 0.5 s or more.

| run | paris11 run (exit) | to export | export | after export | paris run (exit): compose, review | viewer build | checks (sum) | paris11 cells changed (region) | total |
|---|---|---|---|---|---|---|---|---|---|
| e0_noop | 36.8 (0) | 25.8 | 0.2 | life 0.6, review 0.7 | 20.0 (0): compose 0.0, review 0.5 | 0.5 | 673.0 | 0 (0) | 730.3 |
| e1_failed | 34.6 (1) | 25.3 | - | - | 16.1 (1): compose 0.0, review - | 0.6 | 675.6 | 0 (0) | 726.9 |
| e1_failed_back | 66.3 (0) | 48.9 | 22.8 | markets 2.8, life 0.5, shade 2.8, review 0.7 | 452.0 (0): compose 7.3, review 425.4 | 0.5 | - | 0 (0) | 518.8 |
| e1 | 95.3 (0) | 46.0 | 21.9 | markets 2.6, life 0.5, shade 2.5, review 34.2 | 79.7 (0): compose 6.6, review 55.2 | 0.4 | 591.8 | 0 (0) | 767.2 |
| e1_back | 96.5 (0) | 47.1 | 22.2 | markets 2.6, life 0.5, shade 2.5, review 34.2 | 79.9 (0): compose 6.6, review 55.2 | 0.5 | - | 0 (0) | 176.9 |
| e2 | 63.9 (0) | 47.6 | 22.3 | markets 2.7, life 0.5, shade 2.6, review 0.7 | 34.4 (0): compose 6.8, review 9.2 | 0.4 | 536.7 | 1 (1) | 635.4 |
| e2_back | 78.6 (0) | 59.4 | 26.3 | markets 3.2, life 0.6, shade 3.0, review 0.9 | 30.0 (0): compose 7.8, review 0.6 | 0.6 | - | 1 (1) | 109.2 |
| e3 | 297.2 (0) | 112.8 | 83.0 | markets 3.7, life 0.7, shade 3.1, review 165.2 | 285.7 (0): compose 8.1, review 255.8 | 0.5 | 676.7 | 230 (46) | 1260.1 |
| e3_back | 284.8 (0) | 101.9 | 74.9 | markets 3.7, life 0.7, shade 3.2, review 164.2 | 280.6 (0): compose 7.1, review 254.8 | 0.5 | - | 230 (46) | 565.9 |
| e4a | 164.9 (0) | 94.5 | 68.8 | markets 3.0, life 0.6, shade 2.6, review 54.4 | 113.8 (0): compose 6.7, review 88.9 | 0.4 | - | 4 (4) | 279.1 |
| e4a_back | 161.7 (0) | 91.7 | 67.2 | markets 2.9, life 0.6, shade 2.5, review 54.3 | 113.4 (0): compose 6.6, review 88.8 | 0.4 | - | 4 (4) | 275.5 |
| e4b | 271.4 (0) | 91.8 | 67.3 | markets 2.9, life 0.5, shade 2.6, review 164.0 | 278.8 (0): compose 6.6, review 254.3 | 0.4 | - | 220 (45) | 550.6 |
| e4b_back | 269.1 (0) | 89.7 | 65.7 | markets 2.9, life 0.5, shade 2.5, review 163.9 | 278.5 (0): compose 6.5, review 254.4 | 0.4 | - | 220 (45) | 548.0 |
| e5a | 115.2 (0) | 97.7 | 72.5 | markets 3.2, life 0.6, shade 2.9, review 0.8 | 28.3 (0): compose 7.3, review 1.9 | 0.6 | - | 0 (0) | 144.1 |
| e5a_back | 117.7 (0) | 99.7 | 73.4 | markets 3.3, life 0.8, shade 2.8, review 0.7 | 28.7 (0): compose 7.4, review 1.9 | 0.6 | - | 0 (0) | 147.0 |
| e5b | 279.8 (0) | 97.8 | 71.2 | markets 3.1, life 0.6, shade 2.8, review 164.8 | 281.3 (0): compose 7.1, review 255.4 | 0.7 | - | 41 (12) | 561.8 |
| e5b_back | 277.7 (0) | 96.5 | 70.2 | markets 3.3, life 0.6, shade 2.9, review 163.9 | 281.8 (0): compose 7.1, review 256.0 | 0.8 | - | 41 (12) | 560.3 |
| e6 | 91.5 (0) | 72.9 | 46.4 | markets 3.1, life 0.5, shade 2.8, review 0.8 | 27.8 (0): compose 7.0, review 1.8 | 0.5 | - | 0 (0) | 119.8 |
| e6_back | 85.6 (0) | 69.0 | 43.7 | markets 2.8, life 0.5, shade 2.6, review 0.7 | 26.6 (0): compose 6.7, review 1.7 | 0.4 | - | 0 (0) | 112.6 |
| e7 | 123.1 (0) | 53.6 | 29.1 | markets 2.7, life 0.5, shade 2.6, review 54.1 | 110.5 (0): compose 91.6, review 0.5 | 0.5 | - | 4 (4) | 234.1 |
| e7_back | 64.7 (0) | 48.7 | 23.3 | markets 2.7, life 0.5, shade 2.7 | 111.2 (0): compose 90.9, review 1.8 | 0.4 | - | 4 (4) | 176.3 |
| e10a | 67.5 (0) | 51.4 | 22.8 | markets 2.7, life 0.5, shade 2.7 | 25.9 (0): compose 6.8, review 0.5 | 0.4 | - | 1 (1) | 93.8 |
| e10a_back | 67.8 (0) | 51.4 | 22.7 | markets 2.8, life 0.5, shade 2.6 | 27.3 (0): compose 6.8, review 1.8 | 0.4 | - | 1 (1) | 95.5 |

Checks, each run (s, exit, FAIL lines):

| run | smoke | metro | markets | life | parks | bridges | sound | clock | hours |
|---|---|---|---|---|---|---|---|---|---|
| e0_noop | 156.3 (0, 0) | 15.8 (0, 0) | 32.6 (0, 0) | 153.2 (0, 0) | 126.4 (0, 0) | 1.0 (0, 0) | 82.4 (0, 0) | 45.5 (0, 0) | 59.8 (0, 0) |
| e1_failed | 156.3 (0, 0) | 16.1 (0, 0) | 32.5 (0, 0) | 153.5 (0, 0) | 126.1 (0, 0) | 1.1 (0, 0) | 82.3 (0, 0) | 45.8 (0, 0) | 61.9 (0, 0) |
| e1 | 156.6 (0, 0) | 15.7 (0, 0) | 32.5 (0, 0) | 153.3 (0, 0) | 126.1 (0, 0) | 1.0 (0, 0) | 0.2 (1, 0) | 45.4 (0, 0) | 61.0 (0, 0) |
| e2 | 157.0 (0, 0) | 15.8 (0, 0) | 32.9 (0, 0) | 0.2 (1, 0) | 126.6 (0, 0) | 1.1 (0, 0) | 82.6 (0, 0) | 45.5 (0, 0) | 75.0 (0, 0) |
| e3 | 156.2 (0, 0) | 15.8 (0, 0) | 32.8 (0, 0) | 153.3 (0, 0) | 126.6 (0, 0) | 1.1 (0, 0) | 82.4 (0, 0) | 45.4 (0, 0) | 63.1 (0, 0) |

- No-op (`e0_noop`): 730 s, of which 673 s is checks (92 %).
- The first no-op after the data was copied took 75 s. The export reported "made again, its sources changed": the copy
  had given the files new modification times. Result: 0 of 242 cells made, 20 s of preparation.
- A code change in export.py (3, 4a, 4b, 5a, 5b) remakes all 242 cells: about 70 to 83 s of export, of which 54 s is
  preparation. Where pictures change, the review then retakes them: 165 s in paris11 and 256 s in paris.
- The area config (6) is part of the export's settings fingerprint, so a title change remakes all 242 cells (46 s,
  0 changed).
- A door in `doors.yaml` (1, back run) retook the paris review pictures: 425 s.
- A change to the DTM (7) made `compose` export the neighbouring arrondissements' border cells again: 91 s.
- Present edit 1, first attempt, failed (exit 1 in both runs): `doors.yaml: door pilot1: over: None is not one of
  leaves, wood, lattice, fan, open`. One bad entry in the hand file stops the whole run. The entry was corrected and the
  edit run again (rows `e1_failed` and `e1`). Its checks ran against a build in which nothing had changed.
- Present edit 2, check life: exit 1 after 0.2 s, `Port 4192 is already in use`. Present edit 1 (second attempt), check
  sound: exit 1 after 0.2 s, `Port 4191 is already in use`. In both cases another worktree's script held the same fixed
  port. They are failures of the checks' set-up, not of the cells, and were not run again.
- The exam driver was stopped by the 2-hour limit on a background task during 4b's back run. That run was started again
  by itself (`e4b_back`), and 1 was re-run after it.
- Present 1, second attempt: export made 1 cell, which came out unchanged. The `doors` step ran in both runs. The
  review retook 5 of 25 pictures in paris11 and 8 of 64 in paris (34 s and 55 s), because the door stands near
  their cameras.

## B. Bake-off: one rule (a cell's trees) and its cell, 47 cells (`bakeoff/*.json`)

| | cold | no-op | one height changed | undo | unread input changed | rule version bumped (same output) | "what is stale?" without building | import |
|---|---|---|---|---|---|---|---|---|
| ours | 0.85 s, 94 made | 0.26 s | 0.59 s, 2 made | 0.26 s, 0 made | 0 made | 0.82 s, 47 made the same, 0 cells (cut-off) | yes, 1 stale | 0.15 s |
| redun 0.51.1 | 2.18 s | 0.89 s | 1.44 s, 2 made (47 slices re-run) | 0 made (cached by arguments) | 47 slices re-run, 0 made | 47 trees re-run, cells cached | no API (dry run only) | 0.4 s |
| dagster 1.13.35 | 13.7 s | 5.35 s | 8.25 s | 2 made | | 9.96 s | only through internal/test helpers | |

Choice: our own core (`core.py`, about 300 lines). Reasons:
1. It records reads as they happen. redun keys on arguments, so a rule that reads a file or table must have the read
   passed in by hand. dagster has assets with declared upstreams only.
2. It keeps several traces per part, so undoing an edit or switching back to a variant makes nothing. redun gets the
   same for free through argument caching. dagster remakes.
3. Early cut-off: a remade part whose output hash is unchanged stops the wave. redun re-runs the downstream calls.
4. Staleness can be asked without building (`--status`). redun has only a dry run. In dagster it takes internal or test
   helpers (`get_stale_status_resolver`), and the public API needs a run.
5. Scope ("build here"), refs (what is served) and variants (named sides of the store) are a few lines each.
6. It starts in 0.15 s, with no database file, daemon or webserver. dagster needs one run per partition, about 0.1 s each.
7. Cost: we maintain it, and it has no UI, distributed execution or scheduler. None of those was needed here.

## C. What the pilot covers

- **Parts.** One part per building, `bldg:<bid>` (1746 in the region; a landmark piece, the church and the apron count
  as buildings). Eighteen kinds of part per cell, in the order `one` draws them: arcades, spread, trees, furniture,
  life, metro, play, boats, stairs, parks, rail, quaymarks, bank, ground, spans, pitches, graffiti, kerbs. Then `glb`
  merges the arrays, writes and packs (gltfpack) the cell's mesh, and `side` writes its side file. In all, 2686 parts.
- **Reads.** Every rule reads through `ctx.read(source, *args)`, which records a digest of what came back, or
  `ctx.need(rule, key)`, which records the upstream part's output hash. The sources cut the area's layers to what one
  part reads: a cell's trees, the buildings within 60 m for graffiti, a cell's reach clips.
- **Graffiti.** Moved from the area-wide preparation (8 s) into a part per cell.
- **Preparation nodes.** `terrain.ground` (8 s), `streetlife.place` (3 s) and `kerbs.zebra` (2 s) are kept by the
  digest of their arguments plus every file they opened. The files are recorded with an audit hook on `open`, not
  declared.
- **Ground classes.** The present export keeps them (30 s) under the source of the whole of export.py, and keeps only
  one result. The pilot keys them on the source of the export functions they reach (4) and the constants those
  functions name (5), and keeps one result per key.
- **quays.yaml.** The present preparation parses it 16 times (2.7 s). The pilot parses it once per text.
- **Viewer.** The cells and side files are byte-for-byte those of the present export, so the viewer needs no change.
- **Proof.** A cold build of the region in an empty store gives 47/47 GLBs byte-identical and 47/47 side files equal
  (counts compared with their zeros left out). A second cold build gives files byte-identical to the first. This was
  checked before and after the ground-classes change (exam 9).
- **Left in one piece.** The area-wide preparation is still the present one, captured by stopping `export.run` after
  its closures are made (`capture.py`). It takes about 12 to 13 s on every build, a no-op included (exception E1).
  `gather.write`'s area files, compose and the review are left whole. Steps after export (shade, markets, doors) are
  not part of the pilot.
- **Data that would need indexing** before the rest of the preparation could become parts: `osm.ways`, which is read
  whole and filtered in memory; the roofs' blocks; the buildings' table, whose union and buffers are area-wide;
  `doors.place` over all rings; the graffiti reports, whose CSV is read whole.

## D. The exam

Seconds are measured from the edit to cells the viewer can load: for the pilot, the whole `build.py` process including
gather; for the present, the run up to and including export (and in brackets the whole chain without checks). A
"made" part had its rule run. A "same" part was run and gave the hash it had before, so the wave stopped there. A "back"
part was found in a kept trace, so nothing was run.

### Side by side

Present: seconds to export (the whole chain without checks in brackets); cells made by the export, and cells changed
in paris11 (in the region). Pilot: seconds of the edit run (with the E3 fix in brackets, where it applies); parts made;
cells remade; files written. Every pilot back run restored every file.

| edit | present s | present cells made / changed | pilot s | pilot parts made | pilot cells / files |
|---|---|---|---|---|---|
| 1 door | 46.0 (175.4) | 1 / 0 | 15.7 | 0 (1 the same) | 0 / 0, plus the `doors` step (not in the pilot) |
| 2 height | 47.6 (98.7) | 1 / 1 (1) | 25.7 | 2 | 1 / 1 |
| 3 trees code | 112.8 (583.4) | 242 / 230 (46) | 55.6 (16.5; glb found in traces, about 25 s first time) | 137 | 46 / 91 |
| 4a dormers, one street | 94.5 (279.1) | 242 / 4 (4) | 43.6 (15.4) | 19 | 4 / 7 |
| 4b dormers, everywhere | 91.8 (550.6) | 242 / 220 (45) | 63.2 (22.4) | 538 | 45 / 84 |
| 5a comment | 97.7 (144.1) | 242 / 0 | 59.5 (43.9: the first run under the fix's keys, which remade the ground classes once; its back run 16.0) | 0 | 0 / 0 |
| 5b métro posts | 97.8 (561.8) | 242 / 41 (12) | 46.7 (16.2) | 35 | 12 / 23 |
| 6 title | 72.9 (119.8) | 242 / 0 | 0.68 (the area's top; a build makes 0 parts, 17.4 s) | 0 | 0 / 0 (top only) |
| 7 ground | 53.6 (234.1, compose 91.6) | 4 / 4 (4) | 37.6 | 34 | 4 / 7 |
| 8 bump, no edit | (not run) | | status 14.3; build here 14.2; region 21.3 | 0 (47 the same) | 0 / 0 |
| 9 audit | | | cold 65.0 and 68.6 | 2686 each | 47 / 94; all equal |
| 10a remodel | 51.4 (93.8) | 1 / 1 (1) | 10.2 landmarks step + 16.3 | 3 | 1 / 2 |
| 10b switch variants | a switch is a full run as in 10a (93.8) | | 0.64 to 0.78 | 0 | 1 / 2 |
| 10c foreign part | no interface | | 19.1 first time, 15.5 from traces | 3 | 1 / 2 |

### Every run

| edit | run | exit | s (edit to viewer) | of which prepare | parts made, by rule | same / back | cells remade | files written |
|---|---|---|---|---|---|---|---|---|
| 1 | edit | 0 | 15.67 | 12.36 | 0 | 1 / 0 | 0 | 0 |
| 1 | back | 0 | 15.74 | 12.39 | 0 | 0 / 1 | 0 | 0 |
| 2 | edit | 0 | 25.66 | 19.77 | bldg 1, glb 1 | 5 / 0 | 1 | 1 |
| 2 | back | 0 | 17.29 | 13.6 | 0 | 0 / 7 | 0 | 1 |
| 3 (before E3 fix) | edit (trees:2) | 0 | 55.57 | 43.27 | trees 46, glb 46, side 45 | 2 / 0 | 46 | 91 |
| 3 (before E3 fix) | back (trees:1) | 0 | 44.33 | 40.94 | 0 | 0 / 139 | 0 | 91 |
| 4 (before E3 fix) | 4a: one street, scope its cells (bldg:2) | 0 | 43.61 | 41.0 | bldg 12, glb 4, side 3 | 180 / 0 | 4 | 7 |
| 4 (before E3 fix) | 4a: status of the rest of the region | 0 | 14.32 | 12.81 | 0 | 0 / 0 | 0 | 0 |
| 4 (before E3 fix) | 4b: rolled out, the region (bldg:3) | 0 | 63.16 | 44.33 | bldg 454, glb 45, side 39 | 1298 / 0 | 45 | 84 |
| 4 (before E3 fix) | back (bldg:1) | 0 | 51.2 | 47.03 | 0 | 0 / 1836 | 0 | 85 |
| 5a (before E3 fix) | edit, no version bump | 0 | 59.53 | 55.54 | 0 | 0 / 0 | 0 | 0 |
| 5a (before E3 fix) | audit of the region | 0 | 52.77 | 13.24 | 0 | 0 / 0 | 0 | 0 |
| 5a (before E3 fix) | back | 0 | 48.56 | 44.93 | 0 | 0 / 0 | 0 | 0 |
| 5b (before E3 fix) | edit (metro:2) | 0 | 46.7 | 41.07 | metro 12, glb 12, side 11 | 36 / 0 | 12 | 23 |
| 5b (before E3 fix) | back (metro:1) | 0 | 46.74 | 43.05 | 0 | 0 / 71 | 0 | 23 |
| 3 (E3 fix, fresh versions) | edit (trees:2) | 0 | 16.51 | 12.73 | trees 46 | 1 / 92 | 0 | 91 |
| 3 (E3 fix, fresh versions) | back (trees:1) | 0 | 16.05 | 12.87 | 0 | 0 / 139 | 0 | 91 |
| 4 (E3 fix, fresh versions) | 4a: one street, scope its cells (bldg:2) | 0 | 15.35 | 13.41 | bldg 12 | 179 / 8 | 0 | 7 |
| 4 (E3 fix, fresh versions) | 4a: status of the rest of the region | 0 | 13.97 | 12.5 | 0 | 0 / 0 | 0 | 0 |
| 4 (E3 fix, fresh versions) | 4b: rolled out, the region (bldg:3) | 0 | 22.35 | 12.57 | bldg 454 | 1292 / 90 | 0 | 84 |
| 4 (E3 fix, fresh versions) | back (bldg:1) | 0 | 16.3 | 12.77 | 0 | 0 / 1836 | 0 | 85 |
| 5b (E3 fix, fresh versions) | edit (metro:2) | 0 | 16.23 | 12.93 | metro 12 | 35 / 24 | 0 | 23 |
| 5b (E3 fix, fresh versions) | back (metro:1) | 0 | 16.1 | 12.77 | 0 | 0 / 71 | 0 | 23 |
| 5a (E3 fix, first under its keys) | edit, no version bump | 0 | 43.89 | 40.61 | 0 | 0 / 0 | 0 | 0 |
| 5a (E3 fix, first under its keys) | audit of the region | 0 | 51.44 | 12.95 | 0 | 0 / 0 | 0 | 0 |
| 5a (E3 fix, first under its keys) | back | 0 | 16.04 | 12.95 | 0 | 0 / 0 | 0 | 0 |
| 6 | edit | 0 | 17.35 | 13.76 | 0 | 0 / 0 | 0 | 0 |
| 6 | edit: the area's top (title, flyover) | 0 | 0.68 |  | 0 | 0 / 0 | 0 | 0 |
| 6 | back | 0 | 17.11 | 13.56 | 0 | 0 / 0 | 0 | 0 |
| 6 | back: the area's top | 0 | 0.66 |  | 0 | 0 / 0 | 0 | 0 |
| 7 | edit | 0 | 37.62 | 30.27 | bldg 14, furniture 3, life 2, ground 4, kerbs 3, glb 4, side 3, trees 1 | 147 / 0 | 4 | 7 |
| 7 | back | 0 | 17.36 | 13.74 | 0 | 0 / 181 | 0 | 7 |
| 8 | status (trees:3) | 0 | 14.26 | 13.25 | 0 | 0 / 0 | 0 | 0 |
| 8 | served meanwhile: nothing made, the old cells stay | 0 | 20.03 | 13.13 | 0 | 0 / 0 | 0 | 0 |
| 8 | build here: one cell | 0 | 14.18 | 13.2 | 0 | 1 / 0 | 0 | 0 |
| 8 | status after one cell | 0 | 17.53 | 15.43 | 0 | 0 / 0 | 0 | 0 |
| 8 | build the region | 0 | 21.3 | 17.08 | 0 | 46 / 0 | 0 | 0 |
| 8 | build everywhere (242 cells, status only) | 0 | 20.38 | 13.35 | 0 | 0 / 0 | 0 | 0 |
| 8 | back (trees:1) | 0 | 16.64 | 13.28 | 0 | 0 / 47 | 0 | 0 |
| 9 | cold build A (empty store) | 0 | 64.98 | 26.76 | arcades 47, spread 47, trees 47, furniture 47, life 47, metro 47, play 47, boats 47, stairs 47, parks 47, rail 47, quaymarks 47, bank 47, ground 47, spans 47, pitches 47, graffiti 47, kerbs 47, glb 47, side 47, bldg 1746 | 0 / 0 | 47 | 94 |
| 9 | cold build B (empty store) | 0 | 68.58 | 24.16 | arcades 47, spread 47, trees 47, furniture 47, life 47, metro 47, play 47, boats 47, stairs 47, parks 47, rail 47, quaymarks 47, bank 47, ground 47, spans 47, pitches 47, graffiti 47, kerbs 47, glb 47, side 47, bldg 1746 | 0 / 0 | 47 | 94 |
| 10a | present step: landmarks | 0 | 10.17 |  | (present step) |  /  | 0 | 0 |
| 10a | edit | 0 | 16.28 | 12.69 | bldg 1, glb 1, side 1 | 8 / 0 | 1 | 2 |
| 10a | present step: landmarks (back) | 0 | 9.57 |  | (present step) |  /  | 0 | 0 |
| 10a | back | 0 | 16.67 | 13.32 | 0 | 0 / 11 | 0 | 2 |
| 10b | variant 'remodel' built beside main | 0 | 16.7 | 13.56 | 0 | 0 / 2686 | 0 | 0 |
| 10b | main is still served: check | 0 | 16.42 | 13.27 | 0 | 0 / 0 | 0 | 0 |
| 10b | switch to remodel | 0 | 0.68 | - | 0 | - | - | 2 |
| 10b | switch to main | 0 | 0.64 | - | 0 | - | - | 2 |
| 10b | switch to remodel | 0 | 0.71 | - | 0 | - | - | 2 |
| 10b | switch to main | 0 | 0.78 | - | 0 | - | - | 2 |
| 10c | the Cirque's part replaced by an outside mesh | 0 | 15.47 | 12.36 | glb 1, side 1 | 0 / 0 | 1 | 2 |
| 10c | back | 0 | 15.49 | 12.19 | 0 | 0 / 2 | 0 | 2 |

Notes on the exam:

- **1 (door).** The pilot remakes `bldg` for the door's building. It comes out the same: the door reaches the cell only
  as clearance for the shops. The door itself is drawn from `out/doors.json`, written by the `doors` step, an area-wide
  list in the map run. Check: a picture at the door.
- **2 (height +6 m).** 1 bldg and 1 glb made. The graffiti parts of 4 cells read that building's height and came out
  the same. The side file did not change: collision is the 2D rings. Check: a picture of cell 3_-7. The checks planner
  sees only side files, so it said "none". The table counts the cells whose GLB changed as needing a picture.
- **3 (tree crowns).** `trees:2` was declared. 46 trees, 46 glb and 45 side were made. The present remade all 242 cells
  and changed 230 of them. Prep was 43 s before the ground-classes fix and 12.7 s after. With the fix, the edit ran in
  16.5 s; its glb and side were found in traces because the trees came out as in the first run. The first-time cost
  with the fix is about 25 s (55.6 s minus the 30 s of ground classes).
- **4 (dormers).** 4a: one street, by scope (5 cells along rue Oberkampf): 12 bldg made, 180 the same, 4 cells, 7 files.
  `--status` then said the other 40 cells were stale (bldg version 1 -> 2). They kept being served unchanged until
  4b, the roll-out (`bldg:3`), which made 454 bldg, the same for 1298, and 45 cells. Back to bldg:1 found 1836 parts in
  traces.
- **5a (comment).** Nothing made and no drift reported. The rule fingerprint covers only the rule's own body, not
  export.py's helpers (exception E4). An audit of the region (every part made again and compared, 39 s) found no
  output moved. Without the fix, the 45 s of prep was the ground classes being remade.
- **5b (métro posts).** `metro:2`: 12 metro parts, 12 glb, 11 side made, 23 files. The present remade 242 cells (41
  changed) and retook review pictures (165 s and 256 s).
- **6 (title).** No part reads it. The area's top (`_area.json` title and flyover, then gather) is a node of its own:
  0.68 s. The present remakes all 242 cells (46 s of export, 0 changed).
- **7 (ground, 12 x 12 m).** terrain.ground was remade area-wide (10.9 s, exception E2). Made: 14 bldg (their reach
  clips read the ground), 4 ground, 3 kerbs, 3 furniture, 2 life, 1 trees; 4 cells, 7 files; 147 parts the same.
  Checks: life on 1 cell (its seats moved), and pictures of 3 cells.
- **8 (version bump with no edit).** Status: 47 stale. The old cells are served meanwhile (nothing made, no file
  written). "Build here" on one cell: 1 trees part the same, cell unchanged. "Build the region": 46 the same, 0 files.
  "Build everywhere": status of 242 cells; 195 are stale because the pilot never made them (outside the region).
- **9 (audit).** Two cold builds into empty stores: 2686 parts each, 65.0 s and 68.6 s (prep 26.8 and 24.2 s,
  sequential parts 37.3 and 43.7 s). Each was equal to the reverted state, and the two were equal to each other. The
  first pair, before the ground-classes change, took 65.9 s and 64.8 s and was also 47/47. Every edit's back run
  restored every file (`restored: true` in each JSON).
- **10a (Cirque d'Hiver remodelled).** Saint-Ambroise is drawn by code (`pipeline/church.py`) and has no hand file, so
  the Cirque d'Hiver's hand file was used: its lantern and cone raised 4 to 6 m. The present `landmarks` step runs first
  (10.2 s as a separate `pipeline.run`, 3.4 s inside the full run). Made: the landmark's part
  `landmark:SURFACTI0000000216601009:0`, then glb and side of cell 1_-4 (2 files, side `entry` only). The same: its 4
  sibling pieces (their rows read the same landmark record), and 4 cells' graffiti (they read the heights within 60 m).
  Not remade: neighbours' party walls, doors, trees, collision (footprint unchanged), lit outlines. Shade is a step
  after export that reads `landmarks.json`; the pilot does not run it, so its shadows lag (exception E10).
- **10b (two versions side by side).** The remodel was built as variant `remodel` beside `main`: 16.7 s, nothing made,
  because the remodel's parts were already in traces from 10a. A variant with no record of its own starts from main's
  traces, so only what differs is made: 3 parts on first build, as in 10a. Switching the served region is a publish
  from the other variant's refs plus gather, taking 0.64 to 0.78 s (2 files written, 92 kept), in both directions, four
  times. Named variants (before/after, season, proposal) cost one refs file per rule per variant
  (`store/refs/<rule>.<variant>.json`) and the objects that differ. A season that changes many parts (trees in winter)
  holds those parts' outputs once per variant.
- **10c (a part from another maker).** A plain glTF drum and cone (`foreign.py drum`, Y up, metres, origin at the foot)
  replaces the Cirque's part through `data/pilot/paris11/foreign.json`. First build: 19.1 s, made `imported`, glb and
  side (2 files, side `entry` only). Back: 15.5 s, found in traces. Viewer pictures before and after
  (`scratchpad/shots_10c/`, not shipped) show the cone in place, with no viewer change. Interface the part had to meet:
  - anchor: the footprint's centroid and the building's ground, from the row, not the file;
  - footprint that gives way: kept, the landmark row's;
  - per-vertex material: COLOR_0 (class in r, the building's hash bytes in g and b, material code in a) and TEXCOORD_1,
    with wall or roof decided by slope;
  - collision: the row's rings;
  - entries in the viewer's lists: none of its own. Doors, shops, lit outlines and graffiti stay with their own parts,
    keyed to the row.
  - A first wiring read the whole `foreign.json` in every cell, which remade 92 parts the same (6 s). Reading
    `foreign_in(cell)` instead made the edit local. Read granularity is the rule's author's duty (exception E5).
- **A remodel that changes a footprint** drags with it everything that reads the buildings' table:
  - ground classes, area-wide (30 s; they read every footprint);
  - the neighbours' reach clips (buildings within 14 m) and graffiti (60 m);
  - shop placement (`places_of`), door placement (`doors.place` over all rings) and collision rings;
  - shade, a step after export, area-wide;
  - the review pictures near it;
  - `compose`, if the footprint is near the arrondissement's border.
  None of these was measured: the exam kept the footprint.

Checks the edits called for (planner `checks.py`: each check script is mapped to the side-file keys it reads; a cell
whose GLB alone changed needs only a picture):

| edit | checks needed | why |
|---|---|---|
| 1 | picture at the door | doors.json changes, the cells do not |
| 2 | picture of 1 cell | GLB only |
| 3 | pictures of 45 cells | GLB and `entry` only; collision of trees unchanged (crowns are not in it) |
| 4a / 4b | pictures of 3 / 45 cells | GLB only |
| 5a | none | nothing changed |
| 5b | pictures of 11 cells | GLB only |
| 6 | none (the title appears in the page) | no cell changed |
| 7 | life on 1 cell, pictures of 3 | `seats` changed in 1 cell |
| 8 | none | no output changed |
| 10a / 10c | picture of cell 1_-4 | `entry` only |

A check made local: `parks.mjs` with `PARKS=<names>` walks only the gates of those parks; the night count still covers
every park. On a `vite build --outDir dist-check` of the pilot's output, `PARKS="Jardin May Picqueray"` (the park in a
cell edit 7 touched) took 48.3 s with 12/12 checks passed, against 126.4 s for the full run (12/12). The rest of the 48
s is the browser, the area's load and the night counts, which do not shrink with the scope. The present pipeline ran
every check on every edit: 537 to 677 s.

## E. Exceptions: where the pilot is not local

| # | what | why | what it would take |
|---|---|---|---|
| E1 | 12 to 13 s of area-wide preparation on every build, a no-op included | the pilot reuses the present preparation (union of streets, buffers, roofs' blocks, osm.ways, doors.place, the export import) | make each overlay a node keyed by its reads (as terrain.ground is), or index the layers by cell (osm ways, buildings) so a part reads its window |
| E2 | terrain.ground is remade area-wide on any DTM change (10.9 s) | it is one node; its output is the whole sheet | split by cell window with a margin, or key it on DTM tiles |
| E3 | ground classes: the present keys on all of export.py and keeps one result (30 s on every code edit and on every undo) | a present fault | done in the pilot (keyed on the reached functions and constants, one result per key); worth porting to `export.py` |
| E4 | rule fingerprint covers only the rule's body: edits to export.py helpers (add_tree, the dormers, the métro surround) or to pilot helpers (cell_parts) are not seen | the version is the declaration; drift detection reads only the rule's source | fingerprint the helpers a rule reaches (as done for the ground classes), or bump by hand and use `--audit` as the backstop (5a: 39 s for the region) |
| E5 | coarse reads make parts depend on more than they use (foreign.json whole: 92 parts remade the same) | reads are recorded as made | sources that return a cell's or a building's slice; reviewed per rule |
| E6 | `gather.write` remakes the area's viewer files from every side file (0.3 to 0.4 s) | one function over all sides | small; could be per-key appends |
| E7 | compose into `paris` was not made local by the pilot (present: 7 s, and 91 s after a DTM change) | out of scope | the same parts and refs at the map's level |
| E8 | the review is a global stamp of look.ts plus the cells near each camera (165 s and 256 s after a code edit) | a step of its own | pictures as parts keyed by the cells they see (the present already does this by radius) |
| E9 | the checks are global, sampled walks with fixed ports | written as scripts over the whole build | made local by key (`checks.py`); parks shows the gain (48 s against 126 s); ports from the environment |
| E10 | shade, markets and doors steps after export are area-wide and not in the pilot; shade reads landmarks.json, so a foreign mesh's shadow is the old model's | outside the export | the same parts for those steps |
| E11 | identity by list position: parks, métro mouths, gates and pitches hash by their index | the present's lists | stable ids (OSM id, or a hash of geometry) |
| E12 | the present preparation writes files as a side effect (graffiti PLACED) | present code | redirected by the pilot to a scratch file |
| E13 | the present side files' "hand" counts depend on which cells a worker made before (zeros) | present code | compared with zeros left out |
| E14 | `bank_low`'s digest is whole in `side_of`; the graffiti reports and config are read whole | not cut by cell yet | slice by cell |
| E15 | file-level recording misses what a loader caches in memory | lru caches (osm.bundle, osm._elements, grid._ground, export._NAMED) | caches cleared before a node is made |
| E16 | one bad entry in a hand file stops the whole run (present, doors.yaml) | validation is per file | validate per entry; leave the bad one out and report it |
| E17 | the cold pilot build is sequential (65 s for 47 cells) | no pool yet | a process pool over parts (they read, never write) |
| E18 | Saint-Ambroise is code (`church.py`), not a hand file | present design | the remodel exam used the Cirque d'Hiver |
| E19 | the prepared ground classes live in the pipeline's memo cache, not the pilot's store: a "cold" pilot store still finds them | memo.CACHE | move under the store |

## What was not done

- The present check scripts that failed on a port (life in 2, sound in 1) were not run again.
- No check script other than parks was made local; the planner says which would run, and none was run per edit on the
  pilot except parks (local and full) and the pictures of 10c.
- No pool for the pilot's parts; no compose, review, shade or steps after export as parts.
- Footprint-changing remodel not measured (10c kept the footprint).
