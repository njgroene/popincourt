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
| E3 | ground classes: the present keys on all of export.py and keeps one result (30 s on every code edit and on every undo) | a present fault | **closed in stage 2**: ported to `export.py` (78f3218), the pilot's patch taken out |
| E4 | rule fingerprint covers only the rule's body: edits to export.py helpers (add_tree, the dormers, the métro surround) or to pilot helpers (cell_parts) are not seen | the version is the declaration; drift detection reads only the rule's source | **closed in stage 2** (7cfcefd): `core.reach` fingerprints everything a rule loads by name; see E24 for what it cannot see |
| E5 | coarse reads make parts depend on more than they use (foreign.json whole: 92 parts remade the same) | reads are recorded as made | sources that return a cell's or a building's slice; reviewed per rule |
| E6 | `gather.write` remakes the area's viewer files from every side file (0.3 to 0.4 s) | one function over all sides | small; could be per-key appends |
| E7 | compose into `paris` was not made local by the pilot (present: 7 s, and 91 s after a DTM change) | out of scope | **closed in stage 2** (8cd1665): `mapcompose.py`; a stale neighbour's margin (compose.stale) still needs its part built again, by hand |
| E8 | the review is a global stamp of look.ts plus the cells near each camera (165 s and 256 s after a code edit) | a step of its own | pictures as parts keyed by the cells they see (the present already does this by radius) |
| E9 | the checks are global, sampled walks with fixed ports | written as scripts over the whole build | made local by key (`checks.py`); parks shows the gain (48 s against 126 s). **Ports: closed in stage 2** (d05bd58: clock, metro, markets, life, sound, review.mjs take `PORT`) |
| E10 | shade, markets and doors steps after export are area-wide and not in the pilot; shade reads landmarks.json, so a foreign mesh's shadow is the old model's | outside the export | **shade: closed for variants** (222ef05, `shade_local.py`: the window made again, kept per variant). On the main path the present shade step stays (2.5 s, area-wide). markets, doors: open |
| E11 | identity by list position: parks, métro mouths, gates and pitches hash by their index | the present's lists | stable ids (OSM id, or a hash of geometry) |
| E12 | the present preparation writes files as a side effect (graffiti PLACED) | present code | redirected by the pilot to a scratch file |
| E13 | the present side files' "hand" counts depend on which cells a worker made before (zeros) | present code | compared with zeros left out |
| E14 | `bank_low`'s digest is whole in `side_of`; the graffiti reports and config are read whole | not cut by cell yet | slice by cell |
| E15 | file-level recording misses what a loader caches in memory | lru caches (osm.bundle, osm._elements, grid._ground, export._NAMED) | caches cleared before a node is made |
| E16 | one bad entry in a hand file stops the whole run (present, doors.yaml) | validation is per file | validate per entry; leave the bad one out and report it |
| E17 | the cold pilot build is sequential (65 s for 47 cells) | no pool yet | **closed in stage 2** (04ea40a): a fork pool over the cells, as the export's `_each` |
| E18 | Saint-Ambroise is code (`church.py`), not a hand file | present design | the remodel exam used the Cirque d'Hiver |
| E19 | the prepared ground classes live in the pipeline's memo cache, not the pilot's store: a "cold" pilot store still finds them | memo.CACHE | move under the store |
| E20 | every area's export reads every other area's street sheet on disk (`export._one_ground` globs `data/areas/*/out/sides/_ground.npz`), a map's included if one was ever written | present design | record the sheets read as inputs with their digests (the pilot sees them only through the heights it reads); never write a sheet for a map |
| E21 | a variant may not change a landmark's ground (refused over 0.5 m2) | the variant's parts are the landmark's own; a new ground moves what gives way round it | a footprint change goes through the main path (the `landmarks` step, then a build: 10b, 33.2 s) |
| E22 | a mesh that replaces a whole landmark drops its other pieces (the Cirque's annex) and leaves what other steps placed beside it (the statues step's two riders stand against the drum) | the landmark is one model, drawn from its piece `:0` | the statues and doors placed from the landmark's record read through the variant |
| E23 | the present steps after export decide by file times: after a footprint change `graffiti_rule` ran 7.1 s and changed 0 files (art_walls.json rewritten with the same bytes) | rebuild.refresh compares mtimes | compare digests, as the pilot does |
| E24 | `core.reach` does not see a function reached through a value (a callback, a dict of functions, a method of an object of another class) or a module imported only at run time | static reading of the bytecode | declare those with the rule's version (kept for that); `--audit` remakes and compares |
| E25 | serving a variant does not run the steps after export that read the model (path check, mini map, transit, markets, doors); their files stay main's until the next full run | they are area-wide steps | the same parts and keys for those steps (`checks.py` already plans which would run) |
| E26 | the map's street sheet and stale margins: when a neighbour is built again, the present compose exports the other part again by itself (compose.stale); mapcompose builds it again with the pilot (47003a8), which makes 0 parts but pays the whole preparation (edit 7 on the map: 113.8 s for paris3, 4 and 10) | not made local | the margin's cells as parts reading the neighbour's sheet |
| E27 | `interim/railway.json` of the map is written by compose and then rewritten by the mini map's `railway.load()` from the map's own OpenStreetMap (a present quirk: the two differ) | present design | one writer |
| E28 | the preparation is still area-wide and dominates every build: 14.6 s (paris3) to 50.7 s (paris4), paid once per arrondissement, four times for the map (E1) | stage 2 did not get to E1 | see E1 |
| E29 | a node's trace named its files by absolute path, so a copied store checked the files of the copy it came from (edit 7's first run on the map: 0 parts made where 34 were due) | fixed in 69eb6bc: files under the repository recorded relative to it | the foreign meshes' paths in `file_bytes` reads are still absolute: a variant's store does not move with its copy |

## What was not done

- The present check scripts that failed on a port (life in 2, sound in 1) were not run again.
- No check script other than parks was made local; the planner says which would run, and none was run per edit on the
  pilot except parks (local and full) and the pictures of 10c.
- No pool for the pilot's parts; no compose, review, shade or steps after export as parts.
- Footprint-changing remodel not measured (10c kept the footprint).

# Stage 2

Logs are in the scratchpad of the session that ran them, under `s2logs/` (not committed: they hold local paths); each
figure below names its log. "dev2" is the pilot's copy of the repository (code synced from this branch, data an APFS
clone of the worktree's); the present pipeline ran in the worktree. From the whole-map runs on (step A), every pipeline
and pilot run had `HTTPS_PROXY`/`HTTP_PROXY` pointed at a dead local port, so no request could leave.

## 0. main merged, and E3 ported

- main 7ece496 was merged in 1f662d4 and 9d820f7 in 7085ced. The parts were brought to main (04ea40a): no graffiti
  part (graffiti is a layer outside the cells since main), the deck rails, the shutters' tags in the hours rows.
- The present paris11, rebuilt with the merged code (`present_rebuild_merged.log`): exit 0, 126.9 s; its export made
  242 of 242 cells in 23 s after 49 s of preparation. The pilot's cold build from an empty store gave the same 242
  meshes and 242 side files (`pilot_cold_a.log`: glb_same 242, side_same 242), and into the present's out/ it wrote 0
  of 484 files (`pilot_cold_main.log`).
- E3 ported to the present pipeline alone, **78f3218** (`pipeline/export.py`, `pipeline/memo.py`): the streets' ground
  classes are keyed by the functions `_ground_classes` reaches and the constants they name, and the last four keys are
  kept. Output unchanged: 242 cells made, all 484 files equal to the merged rebuild's hashes (`e3_export1.log`,
  `hash_merged.txt`). A comment in export.py now costs 31 s of preparation instead of 49 to 55 s (`e3_comment.log`,
  `e3_comment_back.log`: export 53.3 and 53.6 s).

## 1. The pool (E17), and the exam like for like on 242 cells

A fork pool over the cells (`build.py`, `PILOT_WORKERS`, default cpu-2 = 10 here), as the present export's `_each`: the
area is prepared once, each worker makes a cell's glb and side in a store of its own, and hands back the refs it set.

Cold, all 242 cells of paris11, empty store: **64.3 s** (`pilot_cold_a.log`: prepare 34.0, parts 21.8, 13 359 parts;
CPU summed over workers: glb 210.6 s, ground 58.4, kerbs 45.6, bldg 41.4). The present export, cold (`--force`):
**54.2 s** (`arr/present_cold_paris11.log`, 22 s of cells after 31 s of preparation); the pilot again with the final
code, **55.5 s** (`arr/pilot_cold_paris11.log`). Every file the same (below, step A).

The exam (`exam2.py`, `docs/pilot/exam2/*.json` in dev2, `exam2.log`, `exam2_b.log`, per-run logs `exam2/`): each edit
applied in both copies one after the other, the present side running `pipeline.run --area paris11 [steps] export`,
the pilot side `build.py --scope all --publish out`; then taken back and run again. "Files" are paris11's cell
meshes and side files that changed.

| edit | present s | present cells made | pilot s | pilot parts made | pilot cells remade | files changed, present / pilot | same files | back: present s / pilot s |
|---|---|---|---|---|---|---|---|---|
| 1 door (then `doors`) | 43.1 | 1 | 28.4 | 0 | 0 | 0 / 0 | yes | 42.9 / 28.0 |
| 2 one building's height | 38.1 | 1 | 23.1 | 2 (bldg 1, glb 1) | 1 | 1 / 1 | yes | 38.0 / 23.0 |
| 3 trees code (rule-wide) | 58.3 | 242 | 26.5 | 688 (trees 230, glb 230, side 228) | 230 | 458 / 458 | yes | 58.3 / 23.2 |
| 4a dormers, one street | 58.4 | 242 | 27.3 | 19 (bldg 12, glb 4, side 3) | 4 | 7 / 7 | yes | 58.3 / 23.3 |
| 4b dormers, everywhere | 57.9 | 242 | 30.4 | 2131 (bldg 1720, glb 220, side 191) | 220 | 411 / 411 | yes | 58.6 / 23.4 |
| 5a a comment | 58.7 | 242 | 23.2 | 0 | 0 | 0 / 0 | yes | 58.9 / 23.1 |
| 5b métro posts | 58.6 | 242 | 23.9 | 120 (metro 41, glb 41, side 38) | 41 | 79 / 79 | yes | 58.7 / 23.2 |
| 6 the area's title | 58.0 | 242 | 23.6 | 0 (+ `--top`) | 0 | 0 / 0 | yes | 58.3 / 23.6 |
| 7 the ground (DTM) | 38.3 | 4 | 29.8 | 34 | 4 | 7 / 7 | yes | 38.3 / 23.1 |
| 10a remodel (then `landmarks` first) | 46.0 | 1 | 31.2 | 3 (bldg 1, glb 1, side 1) | 1 | 2 / 2 | yes | 45.5 / 30.9 |
| 10b footprint (then `landmarks` first) | 46.2 | 5 | 33.2 | 3 | 1 | 2 / 2 | yes | 46.0 / 31.0 |

Of every pilot run, some 20.7 s is the preparation (E1); a no-op build is 23.3 s (`reach_noop.log`: prepare 20.7,
check 1.7). The present's floor is its preparation too (31 s) plus the export's fingerprint of all cells, and any change
to export.py or the area's config remakes all 242 cells.

**4b's first pass was wrong, and why.** The exam first bumped a rule's version by hand for the code edits (3, 4a, 4b,
5b), each to "20". 4a and 4b both bumped `bldg` to 20, so 4b found 4a's traces under version 20 and took all 8527 of
them back: it served 4a's roofs, 7 files changed where the present changed 411 (`dev2/docs/pilot/exam2/first/
4b_v20_reused.json`). A version is a promise the code cannot check. Run again with its own number (21), 4b matched
(`exam2_b.log`). Then E4 was closed (**7cfcefd**): `core.reach` fingerprints a rule by everything it loads by name, and
a trace holds only under the same fingerprint. On the exam's code edits it names exactly the rules each changes
(3: trees; 4a, 4b: bldg; 5b: metro; 5a: none), so no bump is needed any more; the first build under it made every part
once and every output came out the same (`reach_first_build.log`: 13 359 the same, 0 files written).

## 2. Variants as a command

`pipeline/pilot/variants.py`, for a person's agent, without reading the code:

```
AREA=paris11 uv run python -m pipeline.pilot.variants new lantern --hand my_cirque.yaml      # a landmark's own hand file (`match:` names it)
AREA=paris11 uv run python -m pipeline.pilot.variants new drum --mesh drum.glb --bid landmark:SURFACTI0000000216601009:0 [--yaw 15]
AREA=paris11 uv run python -m pipeline.pilot.variants build lantern     # make what differs: parts, cells, the shadow picture
AREA=paris11 uv run python -m pipeline.pilot.variants list              # each variant: what it changes, built or not, served or not
AREA=paris11 uv run python -m pipeline.pilot.variants serve lantern     # the viewer's files become the variant's
AREA=paris11 uv run python -m pipeline.pilot.variants serve main        # and back
AREA=paris11 uv run python -m pipeline.pilot.variants drop lantern      # forget it (refused while served)
```

- A hand variant is a hand file for one landmark, as `config/landmarks/` holds them, with the same ground: a file that
  changes the landmark's ground is refused (E21; that is a main-path edit, 10b).
- A mesh variant is a plain GLB in metres, Y up, its origin at its foot (`foreign.py`). It stands at the landmark's
  hand-file `origin` (the axis its maker measured), else at the middle of the landmark's whole ground, else at the
  middle of the building's footprint; `--yaw` turns it.
- After a `serve`, rebuild the viewer (`npx vite build`, 0.4 to 0.9 s) or reload the dev server.
- Files: `data/pilot/<area>/variants/<name>.json` and a copy of the file it brings; `served.json`.

Each verb, on the Cirque d'Hiver (`s2logs/variants/*.log`, wall seconds of the whole command):

| verb | s | what it did |
|---|---|---|
| new (hand, mesh) | 0.06, 0.03 (`new_timing_*.log`) | wrote the definition and copied the file |
| build lantern | 29.5 | parts 22.7 (of which the preparation some 20.7): the 5 pieces of the Cirque, its cell's glb and side; shadow 6.8 over 4 819 pixels |
| build drum | 29.6, then 29.2 after the anchor fix | the imported part, glb, side; shadow 6.6 over 8 840 pixels |
| list | 0.04 | |
| serve lantern | 0.84 | wrote cell_1_-4.glb, cell_1_-4.json, shade.png, then gathered the area's files |
| serve main | 0.85 | the same three files back; every file of paris11's out/ and interim/ as before the variant (bar interim/issues.json) |
| serve drum | 0.83 | |
| drop drum | 0.53 (a variant never built: 0.04) | 45 refs and record folders removed; objects stay in the store |

## 3. What follows a swap

- **Shadow** (E10, for variants): `shade_local.block` makes the shadow picture's grey levels again over the model's
  window and a 40 m margin, on the present picture's grid and scale (its `z0` and `step` kept), and writes them into
  main's picture; each variant's picture is kept in the store. Check against the present step over the Cirque's
  window: 0 pixels differ (41 x 41 pixels, 6.4 s). The window costs more than its size: the 6.4 to 6.8 s are the
  casters loaded, not the pixels.
- **Collision**: a mesh's part gives what stops the walker from its own foot (the concave hull of its vertices within
  2.5 m of its ground); the side file drops the replaced landmark's other pieces. With the drum: 51 footprints in the
  cell before, 47 after, the drum's ring among them.
- **Floodlight** (`lit.json`): the variant's lit ring is the mesh's foot (a 21 m circle round the hand file's axis).
- **The landmark in the viewer's lists**: the viewer reads the model only through the cell's side file (footprints, lit
  rings); the one other mention of the Cirque in out/ is a métro exit's name.
- **Not followed** (E22, E25): the statues step's two riders stay where they were; the path check, mini map, transit,
  markets and doors are main's until a full run.

Pictures at `VIEW=390x844x2` (scratchpad `pics/before`, `pics/lantern`, `pics/drum`: `front`, `above`, `night`; not
committed): the taller lantern and its longer shadow; the drum in place of the Cirque, standing on its axis, floodlit at
night, its annex gone (E22).

## 4. A remodel that changes the footprint

Edit `10b` in `edits.py` (stage 1's "10b" was the variant switch): the Cirque's porch on the rue Amelot drawn 3 m
deeper, some 25 m2 more ground.

- Present (`exam2_b.log`): `landmarks` 7.8 s, export 38.4 s (5 cells made by fingerprint, 1 changed): 46.2 s.
- Pilot: `landmarks` 7.8 s, build 25.4 s: 3 parts (the Cirque's `bldg`, its cell's glb and side), 1 cell; the
  `streetlife.place` node made again (2.5 s, it reads the buildings): 33.2 s.
- What else changed on disk (`fp_before.txt` against `fp_after.txt`): out/cells/index.json, out/collision.json,
  out/lit.json, interim/landmarks.json. What the present runs again after that, by file times (`fp_after_steps.log`):
  path check 8.0 s, viewpoints 0.0, mini map 0.2, transit 2.0, markets 8.4, doors 0.2, shop fronts 0.0,
  graffiti_rule 7.1 (0 files changed: E23), shade 2.5: **28.4 s** after the export, on either side.
- Made local: the cells and the shadow (for variants). Left as exceptions: the path check, mini map, transit, markets,
  doors (E25), graffiti_rule's decision by file times (E23), and the map's compose of the changed cell (done, step B).

**A fault of mine, on the way.** A pilot build run by hand without `AREA` took the default area, `paris` (the map). Its
preparation ran the map's own present steps: it made one request, to data.geopf.fr (`ign-lidar-index`, 68 537 bytes,
a planning probe the consent gate allows without a plan; line 4961 of dev2's `data/raw/requests.jsonl`, the
worktree's ledger untouched), started decoding LiDAR tiles already on disk, and wrote a street sheet for the map
(`data/areas/paris/out/sides/_ground.npz`) in dev2. It was stopped. Every area's export reads every sheet on disk
(E20), so dev2's paris11 then drew its margin on the map's sheet, and its next build remade 8 299 buildings: the pilot
saw the change through the heights it reads, as the present would have. The map's files were moved aside
(`scratchpad/poisoned_*`) and cloned again from the worktree; the next build took all 10 916 parts back from their
traces in 2.4 s. Since then `build.py` refuses an area with parts, and every run goes through a dead proxy.

**A gap found late, and closed (47003a8).** Until then the pilot wrote each cell's mesh and side file and gathered the
viewer's files, but not what the export writes after its cells: `cells/ground.bin`, `cells/low.bin`,
`sides/_area.json` (the start, the water, the railway land, the lower quays, the ground read from the neighbours), the
gate leaf, the ground classes. Those stayed as the last present export had written them. The exam compared only cells
and side files, so for edit 7 (the ground) the pilot's heightfield would have stayed the old one where the present's
moved. Now, with `--publish out`, the parts are made inside the export's own run in place of its cells, and the
export goes on to its end as if every cell had been kept: it reads the side files back and writes those files as it
always does. On paris11 (`tail_test.log`, a copy with 4 workers): 25.2 s, the export's end 4.1 s; every file of out/
and interim/ equal to the present's but `interim/issues.json` (times) and `out/ground_classes.gpkg`, which the export
rewrites with a new date every time. The map's exam (E) compares `ground.bin` too.

## A. The four arrondissements, cold, against the present export

Present: each arrondissement run through the present pipeline (no review, no photo audits: `arr/present_run_*.log`),
then its export made cold (`pipeline.export --force`, `arr/present_cold_*.log`). The data was then cloned (APFS) into
dev2, the pilot's stores emptied, and the pilot built each cold, published apart and compared
(`arr/pilot_cold_*.log`), then published into out/ (`arr/pilot_out_*.log`); every file of out/ and interim/ was
hashed on both sides (`arr/present_hash_*.txt`, `arr/pilot_hash_*.txt`). No request was made (the ledger stayed at
4 960 lines, `arr/progress.txt`).

| area | cells | present cold s (prep + cells) | pilot cold s (prep + parts) | meshes, sides equal | pilot into out/: files written | files hashed | files that differ |
|---|---|---|---|---|---|---|---|
| paris3 | 94 | 25.7 (15 + 10) | 26.0 (14.6 + 10.7) | 94, 94 | 0 of 188 | 443 | interim/issues.json |
| paris4 | 125 | 69.1 (52 + 16) | 68.5 (50.7 + 16.8) | 125, 125 | 0 of 250 | 539 | interim/issues.json |
| paris10 | 190 | 52.2 (32 + 18) | 52.2 (31.9 + 19.1) | 190, 190 | 0 of 380 | 709 | interim/issues.json |
| paris11 | 242 | 54.2 (31 + 22) | 55.5 (31.8 + 22.4) | 242, 242 | 0 of 484 | 835 | interim/issues.json |

`interim/issues.json` holds the same 37 issues on both sides; their times (`at`) and their order differ. These runs were
made before 47003a8: the area's own files (`ground.bin`, `_area.json` and the rest) were the present's, not the pilot's;
see the note above for the same comparison after it. A pilot
no-op into out/ takes 12.7, 29.5, 23.9 and 23.3 s: the preparation (E1, E28). Cold, the pilot and the present export
now take the same time: both are the same preparation followed by the same drawing over ten processes.

## B. The map from the stores

The present map was put together in the worktree (`arr/present_compose.log`: compose 6.5 s, 549 cells, 48 shared
edges 0 cm apart, no part exported again) and its steps after compose run (`arr/present_map_after.log`: path check
47.5 s, transit 5.2, life 5.8, the rest under 2 s; 65.7 s in all). In dev2 every file compose writes was moved aside
and `mapcompose.py --force` run (`arr/mapcompose_cold.log`): **7.1 s**, 549 of 549 cells taken from the parts' refs.

All 1 089 files of the map's out/ and interim/ compared (`arr/present_hash_paris.txt`, `arr/pilot_hash_paris.txt`):
equal, the 549 meshes, the art layer (385 cells) and every single file the viewer reads included, but:

- `interim/compose.json`: `at`, `seconds`, and `new_or_changed` (549 against 395: the record it counts from was moved
  aside); the 549 side digests the review goes by are equal;
- `interim/issues.json`: times;
- `out/ground_classes.gpkg`: the same classes and the same geometries, exactly (`equals_exact` with 0 tolerance); the
  file carries a date;
- `interim/railway.json`: rewritten after compose by the mini map's `railway.load()` in the present run (E27); the same
  call in dev2 made the two files equal.

Seams: 48 edges, none over 5 cm, at most 0.0 m. A no-op mapcompose: **1.3 s** (`arr/mapcompose_noop.log`: 0 of 549 cells
taken again; owners, heights, ground classes, shadow kept), against the present compose's 6.5 s (11.5 s through
`pipeline.run`).

## C. The viewer on the pilot's map, and the ten checks

`AREA=paris npx vite build --outDir dist-pilot` in dev2 on the map of step B (0.8 s, `vite_paris.log`), then each check
alone, `DIST=dist-pilot PORT=4431` (the ports of E9, d05bd58), logs `s2logs/checks/<name>.log`, summary
`s2logs/checks/summary.txt`:

| check | exit | FAIL | what passed (its own last line) | wall |
|---|---|---|---|---|
| smoke | 0 | 0 | walking, collision, touch (the report as JSON, no failure) | 2:41 |
| quays | 0 | 0 | 15 of 15 checks passed (31 of 31 stairways, 6 of 6 passages under bridges, every walk there and back) | 28:28 |
| life | 0 | 0 | all 26 checks passed | 2:37 |
| parks | 0 | 0 | 12 of 12 checks passed | 2:14 |
| hours | 0 | 0 | all checks passed (11 ok lines) | 2:15 |
| metro | 0 | 0 | 16 ok lines, the last "no page errors" | 0:16 |
| markets | 0 | 0 | all checks passed (25 ok lines) | 0:34 |
| sound | 0 | 0 | all 18 checks passed | 1:23 |
| clock | 0 | 0 | all checks passed (24 ok lines) | 0:46 |
| bridges | 0 | 0 | 0 stretches where what stops the walker and what is drawn part (deck walls 4845 m, quay walls 8049 m, parapets 9589 m, 1.8 m open in stretches under a metre) | 0:39 |

All ten pass on the map put together by mapcompose from the four stores. smoke ran first, alone; the nine others ran one
after another in one background run (`checks_map.sh`), while the map exam (E) and the swap (D) ran in dev4, a separate
copy with its own data and port (4433): that load is why quays took 28 minutes. **A first run of the nine was cut** by
the background time limit (30 min) in the middle of quays, with 13 ok lines and no FAIL; I then stopped its quays, and
the run above is the second, from quays on, in full. Pictures the checks took are in the scratchpad
(`checkshots/<check>/`), not in the repository.

## D. One swap on the map

In a copy of dev2 (dev4: the four arrondissements and the map, their stores, cloned), the Cirque d'Hiver's tall-lantern
variant made in paris11, switched into `paris` and back (`swap_map.sh`, `s2logs/swap/times.txt`):

| step | s |
|---|---|
| `variants new lantern --hand …` (paris11) | 0.05 |
| `variants build lantern` (1 part made: the Cirque's building; parts 23.5 s, of which the preparation is most; shadow window 6.9 s) | 30.6 |
| `variants serve lantern` (paris11's out/) | 0.9 |
| `mapcompose` (paris): 1 of 549 cells taken again, seams 48 edges at 0 cm, the shadow picture made again | 1.7 |
| `npx vite build` (paris) | 0.5 |
| **swap, end to end** | **33.8** |
| `variants serve main`, `mapcompose`, `vite build`: **back, end to end** | **3.2** (0.9 + 1.7 + 0.5) |

What changed in the map's files (`hash_before.txt` against `hash_swapped.txt`): `out/cells/cell_1_-4.glb`,
`out/cells/index.json`, `out/shade.png` (and `interim/compose.json`). After the way back, every file as before but
`interim/compose.json` and `interim/issues.json` (`hash_back.txt`). Pictures at `VIEW=390x844x2` in the scratchpad:
`pics/map4_before`, `pics/map_lantern`, `pics/map_back` (`front`, `above`). The present pipeline has no way to hold two
models of one landmark: the same change is an edit of the hand file, the `landmarks` step, paris11's export and the
map's compose (edit 10a below: 58.3 s), and the same again to go back.

## E. The edits on the map

`exam_map.py` (dev4's `docs/pilot/exam_map/*.json`, `s2logs/exam_map.log`, `exam_map_7b.log`, per-run logs
`s2logs/exam_map/`). Present, in the worktree: `pipeline.run --area paris11 [landmarks] export`, then
`pipeline.run --area paris compose`. Pilot, in dev4: `build.py --scope all --publish out` (paris11), then
`mapcompose.py` (paris). The steps after compose that look at the whole map are the same on both sides and were not
run. These runs went on while the viewer checks of C ran in dev2, so both sides carry that load.

| edit | present: paris11 cells remade | present s: paris11 + map = end to end | pilot: paris11 cells remade (parts) | pilot s: paris11 + map = end to end | map cells changed, present / pilot | map side files changed | map files changed (both) | same | back: present s / pilot s |
|---|---|---|---|---|---|---|---|---|---|
| 2 one building's height | 1 | 38.2 + 11.6 = 49.8 | 1 (2) | 24.7 + 6.2 = 30.9 | 1 / 1 | 0 / 0 | none | yes | 49.5 / 30.2 |
| 3 trees code | 242 | 58.9 + 11.6 = 70.5 | 230 (688) | 28.0 + 6.2 = 34.2 | 207 / 207 | 206 / 206 | index.json | yes | 70.8 / 30.8 |
| 7 the ground | 4 | 39.0 + 120.0 = 159.0 | 4 (34) | 31.1 + 113.8 = 144.9 | 4 / 4 | 3 / 3 | ground.bin, index.json | yes | 158.6 / 99.6 |
| 10a remodel | 1 | 46.7 + 11.5 = 58.3 | 1 (3) | 32.8 + 5.9 = 38.8 | 1 / 1 | 1 / 1 | index.json | yes | 58.1 / 38.4 |

- The map's side of the pilot is 5.9 to 6.2 s here against 11.5 to 11.6 s for the present compose (both through `uv run`;
  the present's through `pipeline.run`, which adds its own checks and report). A no-op mapcompose is 1.3 s.
- Edit 7 changes paris11's street sheet, so paris3, paris4 and paris10 drew their margins on its old sheet: the
  present compose exported each again (120 s), and mapcompose built each again with the pilot (113.8 s). The pilot made
  0 parts in each of them; the time is their three preparations (E1, E26, E28).
- **Edit 7's first pilot run was wrong** (`7_first_absolute_paths.json`: 0 parts, 0 map cells): dev4's store was a copy
  of dev2's, and its nodes' traces named dev2's files by absolute path, so `terrain.ground` checked dev2's unchanged
  ground model and was taken from its trace. Fixed in 69eb6bc (a node's files relative to the repository); the run
  above is the one after the fix (pilot side only; the present side is from the first run).

Seconds a person waits, from the edit to a map the viewer can load, are about a third less with the pilot for local
edits and a half less for a rule-wide one (edit 3). The floor on both sides is the arrondissement's preparation (some 21
s of the pilot's 25 to 33), which the pilot does not yet make local (E1, E28).

## What was not done in stage 2, and what went wrong

- **E1 not attempted.** The preparation is still area-wide and is now the floor of every build (E28): about 21 s of a
  no-op on paris11, 14.6 to 50.7 s per arrondissement cold, four times over when the map must build its parts again.
- No step after the export was made local but the shadow picture for a variant (E10, E25); markets and doors still
  read the whole area. The checks were not made local beyond the ports (E9).
- The map's present cold run was measured only as far as compose (6.5 s; 11.5 s through `pipeline.run`) and its steps
  after (65.7 s); the present arrondissements were run cold one by one (A), not as one map run.
- The four arrondissements' comparison (A) was made before the tail mode (47003a8); the tail was then checked on paris11
  alone (`tail_test.log`: every file equal but `issues.json` and the dated `ground_classes.gpkg`), not again on all four.
- **One request went out.** A pilot build started without `AREA` took the default area, the map, ran the map's present
  steps and sent one request to data.geopf.fr (the LiDAR index, 68 537 bytes, a probe the ledger allows without a plan;
  written to the copy's ledger, not the worktree's), then began to decode LiDAR into the map's folder, which poisoned
  paris11's margin in that copy. It was stopped; the copy's map and stores were set aside and cloned again. Since then
  `build.py` refuses an area with `parts`, and every run of mine went through a dead proxy (no request can leave).
- Early in stage 2 a mistaken `pipeline.run --help` ran the map's report step and reset its issues record in the copy.
- Edit 4b's first run reused a hand bump and was wrong (kept as `exam2/first/4b_v20_reused.json`); edit 7's first run
  on the map was wrong by E29 (kept as `exam_map/7_first_absolute_paths.json`). Both were run again after the fix; the
  tables give the second runs.
- The timings of E and D were taken while the checks of C ran: both sides carry that load.
- No push, no merge into main, nothing under `data/` committed; the bench logs stay in the scratchpad.

## Architecture, as built

Each statement here can be checked against the code at this branch's head; line counts are `wc -l`.

### The modules (`pipeline/pilot/`)

| file | lines | what it holds |
|---|---|---|
| `core.py` | 386 | `Store` (objects `put`/`get`/`has`; traces `traces`/`record`/`keep`; refs `refs`/`set_ref`/`take`/`flush`), `reach` (a rule's code fingerprint), `Rule`, the decorators `rule` and `source`, `Ctx` (`read`, `need`), `Build` (`check`, `_match`, `make`, `build`, `status`, `audit`) |
| `parts.py` | 1130 | the rules and sources over the present export's prepared state: `setup`, `load_variant`, 34 sources, 22 rules (`bldg`, the 18 of `CELL_PARTS`, `imported`, `glb`, `side`), `cell_parts`, `merge`, `pack`, `VERSION` |
| `prepare.py` | 171 | `prepare`: the present preparation (capture.py) with three slow pieces kept as nodes (`_node`: keyed by their arguments and by the files they open, `Opened`, `_fhash`) and `config/quays.yaml` parsed once per text (`_once_per_text`) |
| `capture.py` | 74 | `prepare`: runs `export.run` with `_each` replaced, takes the closure of `one` (every value the cells read), then stops, or (`then`) has the pilot make the cells and lets the export finish |
| `build.py` | 267 | `main` (scope, variant, pool, publish, compare, status, audit, switch, top), `_work` (one cell in a worker), `publish`, `compare`, `gather_area`, `store` |
| `variants.py` | 244 | `new`, `build`, `listing`, `serve`, `drop`; `overrides` (what a variant changes), `hand_record`, `shade_of`, `_window` |
| `shade_local.py` | 111 | `block` (the shadow picture's grey levels over a window), `patch` (written into a picture), `_casters_of_mesh` |
| `mapcompose.py` | 299 | `run`: the map put together from its parts' refs, each piece kept by what it is made from; a part with a stale margin built again |
| `foreign.py` | 92 | `write_plain_glb`, `read_plain_glb`, `drum` (a stand-in mesh) |
| `checks.py` | 72 | `changed_keys`, `plan`, `sides`: which viewer checks a set of changed cells would need |
| `region.py`, `edits.py`, `exam2.py`, `exam_map.py`, `exam_pilot.py`, `exam_present.py`, `bench.py` | 39 to 204 | the region of stage 1, the exam's edits (`apply`, `revert`), the exams and the bench |

### Parts, rules, keys, and how reads are recorded

- A **rule** is a function `f(ctx, key)` declared with `@core.rule(name, version)`. A **part** is one rule at one key.
  Keys: `bldg` and `imported` by building id (`BATIMENT…_k`, or `landmark:<id>:<k>` for a landmark's pieces: 8 519 on
  paris11); the 18 cell parts (`arcades` … `kerbs`, in the order `one` draws them), `glb` and `side` by cell `(ix, iy)`.
- `glb` needs every building part of its cell (`bldg`, or `imported` for a building listed in `foreign.json` or a
  variant's meshes) and the 18 cell parts, merges their arrays and writes and packs the mesh as `one` does (gltfpack).
  `side` needs `glb` and gives the cell's side file.
- A rule reads only through its handle. `ctx.read(source, *args)` calls the source and records `[source, args, digest]`;
  the digest is `memo.Digest` of the value (shapes, arrays and tables exact to the bit) or, for a value read by its cut
  (`parts.Read`), the digest of the cut. `ctx.need(rule, key)` makes or finds that part and records `["@rule",
  [key, variant], its output hash]`.
- A **record** (one trace) holds `version`, `variant`, `reads`, `out` (the output's hash), `code` (`reach` of the rule),
  `why`, `at`. A trace **holds** when its version and code are the rule's, its output is in the store, and every read,
  made again, gives the recorded digest (a `need` is checked by checking that part first). The newest trace is tried
  first, then the older ones: up to 8 are kept. A trace found below the newest becomes the newest ("back"). A part made
  again whose output has the hash it had is "same", and what needs it stays fresh (early cut-off).
- `reach` (E4): the source of the rule, of every pipeline function and class it loads by name (a global, an attribute
  of a pipeline module, a name imported in its body) and recursively of theirs, and the values of the plain constants
  loaded the same way. `VERSION` and `PILOT_VERSION=rule:n` remain, for what the code does not show.
- A new variant with no record of its own is checked against main's traces, so only what reads its change is made.
- **Nodes** (`prepare._node`): `terrain.ground`, `streetlife.place`, `kerbs.zebra`, each kept under the digest of its
  arguments and of the content of every file of config/ or data/ it opened (Python's audit hook and the geopandas and
  pyogrio readers; a file under the repository by its path relative to it, 69eb6bc), in the store's `records/node/main/`.

### The store

`data/pilot/<area>/` (or `PILOT_STORE`):

- `store/objects/<h[:2]>/<h>`: every output by its hash (blake2b, 16 bytes): pickles, or raw bytes; written once
  (through a temporary file and a rename), never overwritten, **never deleted** by any command.
- `store/records/<rule>/<variant>/<key>.json`: the traces of a part, newest first, **cut to 8**.
- `store/refs/<rule>.<variant>.json`: key to output hash, what is served; `shade.<variant>.json` holds a variant's
  shadow picture. Overwritten by each build.
- beside it: `file_hashes.json` (a file's content hash by its size and time), `last_build.json`, `variants/<name>.json`
  with the file it brings, `served.json`, and stage 1's `foreign.json`.
- `variants drop` deletes the variant's refs, its record folders, its definition and its file, and nothing else.
- the map's: `data/pilot/paris/store/` (the map's side files and pickled pieces) and `compose_keep.json` (what each piece
  was made from: owners, cells, heights, water and railway land, ground classes, shadow, bare ground).
- Not in the store: the present export's cache of the ground classes (`data/areas/<area>/cache/`, the last four kept,
  E19).

### One build

An arrondissement (`AREA=paris11 uv run python -m pipeline.pilot.build --scope all --publish out`):

1. refuse an area with `parts`; choose the cells (`--scope`);
2. prepare: the present export's preparation up to its cells (capture.py), its slow pieces found by their nodes;
3. `parts.setup(state)`, `parts.load_variant(variant)`; each rule's `reach` taken once;
4. a fork pool (`PILOT_WORKERS`, default cpu-2): each worker checks and makes `glb` then `side` for its cell in a store
   of its own over the same folder, and hands back the refs it set; the parent takes them and writes the refs;
5. publish: each cell's mesh and side file written into `out/` where its bytes differ;
6. with `--publish out`, steps 3 to 5 run inside the export's own run, in place of its `_each` (capture.py, `then`);
   the export then goes on to its end as if every cell had been kept: it reads the side files back and writes
   `cells/ground.bin`, `cells/low.bin`, `sides/_area.json`, the viewer's gathered files (`cells/index.json`,
   `collision.json`, `hours.json`, `lamps.json`, `lit.json`, `parks.json`, `life/seats.json`, each only if it changed),
   the gate leaf and `ground_classes.gpkg`. Without it (a folder, `--status`, `--audit`) the run stops before the cells.

The map (`AREA=paris uv run python -m pipeline.pilot.mapcompose`):

1. read each part's top and side list; a part that drew its margin on an older sheet of a neighbour (compose.stale) is
   built again with the pilot (`build.py --scope all --publish out`), as compose.py exports it again;
2. owners: kept while the parts' outlines, grounds and cell lists are the same;
3. for each map cell, its owner's refs (`glb`, `side` of the variant in the part's `served.json`): taken again only if
   they or the owner changed (mesh linked, side remapped to the map's kinds and kept in the map's store);
4. the art layer linked; the heightfield and seams, water and railway land, ground classes, shadow picture each kept
   by the digests of the parts' files they are made from;
5. the map's single files written by gather.write, then markets, bridges, railway, issues, `interim/compose.json`.

### Beside the present pipeline

- **Before**, unchanged: every present step up to `export` (district … fronts). They write `interim/`; the pilot reads it.
- **Replaced**: the export's work per cell (`one`, `made_from`, `_each`) by the parts; the export's preparation is run as
  it is (E1, E28). For a map, `compose` by `mapcompose`.
- **After**, unchanged and area-wide, deciding by file times: pathcheck, viewpoints, minimap, transit, markets,
  busyness, life, quarters, doors, shopfronts, graffiti_rule, shade (on the main path), review.
- **Not local yet**: the preparation (E1, E28), the steps after the export (E10 but shade for variants, E23, E25), the
  review (E8), the checks (E9, but parks and the ports).

### The commands

| command | for | example |
|---|---|---|
| `pipeline.pilot.build` | build an arrondissement's parts, publish, compare, status, audit | `AREA=paris11 uv run python -m pipeline.pilot.build --scope all --publish out` |
| `pipeline.pilot.build --status` | what is stale, nothing made | `AREA=paris11 uv run python -m pipeline.pilot.build --scope all --status` |
| `pipeline.pilot.build --audit` | make every part again and list those whose output moved | `AREA=paris11 uv run python -m pipeline.pilot.build --scope cell_1_-4 --audit` |
| `pipeline.pilot.build --top` | the area's title and flyover, no parts | `AREA=paris11 uv run python -m pipeline.pilot.build --top` |
| `pipeline.pilot.variants` | name, build, list, serve, drop a variant | `AREA=paris11 uv run python -m pipeline.pilot.variants serve lantern` |
| `pipeline.pilot.mapcompose` | put the map together from the stores | `AREA=paris uv run python -m pipeline.pilot.mapcompose` |
| `pipeline.pilot.shade_local` | check the window's shadow against the present picture | `AREA=paris11 uv run python -m pipeline.pilot.shade_local 653597.35 6862774.74 40` |
| `pipeline.pilot.foreign make` | write the stand-in drum | `uv run python -m pipeline.pilot.foreign make drum.glb` |
| `pipeline.pilot.edits` | apply or take back an exam edit | `uv run python -m pipeline.pilot.edits apply 10b` |
| `pipeline.pilot.exam2`, `exam_map` | the exams | `uv run python -m pipeline.pilot.exam2 <present root> <pilot root> 2 3` |

### Invariants, and how each is checked

| invariant | checked by |
|---|---|
| the pilot's cells and side files are the present export's, byte for byte | `build --compare present` (meshes by bytes, side files as data with zero counts left out, E13), and `--publish out` writing 0 files; every file of out/ and interim/ hashed on both sides (step A: four arrondissements) |
| the map is the present compose's | every file of the map hashed on both sides (step B); seams in `interim/compose.json` |
| a part is made again when and only when what it reads or the code it reaches changed | the exam: the same files changed on both sides for every edit; `--audit` makes everything again and lists what moved |
| going back costs no making | the back runs (every one restored every file); 10 916 parts back in 2.4 s after the map's sheet was taken away |
| publishing writes only what differs, and `serve main` restores main exactly | `published.written`; a hash of out/ and interim/ before a variant and after `serve main` |
| a map is never built as an area | `build.py` exits on an area with `parts` |
| a variant keeps its landmark's ground | `variants.overrides` refuses a ground that moves by more than 0.5 m2 |

### Limits

By exception number (section E): E1 and E28 (the preparation), E2, E5, E6, E8, E9 (but parks and the ports), E10 (markets,
doors), E11 to E16, E18, E19, E20 to E27, E29 (the foreign meshes' paths).
