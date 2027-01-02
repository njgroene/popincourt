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


# Phase 0a: the build core is the path the pipeline takes

Branch `phase0/build-as-pipeline`, cut from `main` at a2f2c11. Every figure below is from a saved log in the
scratchpad (`p0logs/`), named beside it; none is committed. Every run went through a dead proxy
(`HTTPS_PROXY=http://127.0.0.1:9`): nothing was downloaded.

## What changed, in one paragraph

`pipeline.run --area <arrondissement>` runs the export step as before, and the export step now makes the cells from
their parts through the store: `export.run` hands over to `pipeline/make/cells.py`, which runs the export's own
preparation, checks every part of every cell against its traces, makes what changed in a pool, writes a cell's mesh and
side file only where their bytes changed, and lets the export write the area's own files (heightfields, `_area.json`,
the gathered files, the gate leaf, the ground classes), as it always did. `pipeline.run --area paris` runs the compose
step as before, and the compose step now puts the map together from the parts' stores (`pipeline/make/map.py`). Every
step before and after is unchanged, but for two things: the steps after the export keep their output when a newer
source has the same content (E23), and `pipeline.run` no longer takes a default area. `OLD_EXPORT=1` in the environment
sends both steps down the old paths (`export.run_whole`, `compose.run_whole`), which give the same files.

## The commands

Every command below needs the area named (`--area <name>` for `pipeline.run`, `AREA=<name>` for the others); without it
each stops with "say which area" and exit code 1, and nothing is run.

| command | purpose | example | what it prints |
|---|---|---|---|
| `uv run python -m pipeline.run --area <arrondissement>` | every step; the export through the store | `uv run python -m pipeline.run --area paris11` | a line a step with its seconds, as before; the export's line is `export: 13359 part(s) made {...}, 0 found in an older trace, 0 made again unchanged, 0 fresh; 0 file(s) written; 48.7 s` when it builds, `export: nothing to do (the last build of the store still describes out/)` when it does not; then the report |
| `uv run python -m pipeline.run --area <arrondissement> <steps>` | only those steps (`parks export`, `landmarks export`, `stairs export`, `export doors`) | `uv run python -m pipeline.run --area paris11 parks export` | the same lines for those steps |
| `uv run python -m pipeline.run --area paris` | the map: its few steps, the compose step through the parts' stores | | `compose 7.1 s`, or `compose: nothing to do (the map is newer than its parts, and every part's out/ is its store's)`; a part built again first says `map: paris4 has an out/ its store did not write (or no build of the store): its export runs again` |
| `AREA=<a> uv run python -m pipeline.export` | the export step alone, always checking every cell (no gate) | `AREA=paris11 uv run python -m pipeline.export` | the export's line, then `242 cells; ... triangles; ... bytes; largest ...` |
| `AREA=<a> uv run python -m pipeline.export --at X,Y [--radius R]` | make every part of the cells within R m (20) of the viewer's point again, whatever their traces; the others are checked at the next export | `AREA=paris11 uv run python -m pipeline.export --at 520,-980` | `export: the cells asked for: cell_3_-7`, then the export's line |
| `AREA=<a> uv run python -m pipeline.export --cells c1,c2` | the same for named cells | `--cells 3_-7,2_-3` | the export's line |
| `AREA=<a> uv run python -m pipeline.export --force` | every part of every cell made again, whatever its traces | | the export's line (all parts "made" or "made again unchanged") |
| `OLD_EXPORT=1 <any of the above>` | the switch: the whole-cell export and the whole-map compose | `OLD_EXPORT=1 uv run python -m pipeline.run --area paris11` | the run's first line ends `; OLD_EXPORT: the whole-cell export and the whole-map compose`; the export prints `export: N of M cells made (...)` as it did before this phase |
| `AREA=<a> uv run python -m pipeline.make.cells [--status] [--audit] [--scope cells] [--force] [--variant v] [--publish out\|<dir>] [--compare <dir>]` | the build by hand: `--status` says what is stale and makes nothing; `--audit` makes every part of the scope again and lists those whose output moved without their reads moving; `--publish <dir>` into a folder outside data/areas (a comparison); `--variant` builds a variant's side (publishes nothing unless it is served) | `AREA=paris11 uv run python -m pipeline.make.cells --status` | one line per stage with its seconds, then `made:`, `same:`, `back:` counts by rule, `stale`, `published`; writes data/store/<a>/last_build.json |
| `AREA=paris uv run python -m pipeline.make.map [--force]` | the map's step by hand (no gate: it always looks); `--force` makes every piece again | | one line per stage, `cells taken again: N [...]`, the seams, the art layer, `map: 1.3 s` |
| `AREA=<a> uv run python -m pipeline.make.variants new\|build\|list\|serve\|drop` | variants, as in stage 2 | `AREA=paris11 uv run python -m pipeline.make.variants list` | JSON, then `list: 0.04 s` |
| `AREA=<a> uv run python -m pipeline.make.store size` | what the area's store holds | | objects and their bytes, records, traces, refs, objects named and not named by a trace or ref |
| `AREA=<a> uv run python -m pipeline.make.store sweep [--dry-run]` | remove every object no kept trace, ref, variant or keep file names (never while a build of that area runs) | | objects removed, bytes freed, objects kept |
| `AREA=<a> uv run python -m pipeline.make.exams.edits apply\|revert\|list <n>` | the exam edits (1 door, 2 a height, 3 trees' code, 4a/4b dormers' code, 5a a comment, 5b métro posts' code, 6 the title, 7 the ground, 10a the Cirque's lantern, 10b its porch, 11 a park's gate) | | `edit n taken back` |
| `uv run python -m pipeline.make.exams.exam2 <whole root> <parts root> <edits>` and `exam_map` | stage 2's exams, the whole side now run with the switch | | a line per edit |
| `uv run python -m pipeline.report --area <a> [--md]` | the report; the export's row says what the last build through the store did | | as before |


## How the run decides whether to build at all

Three layers, the first two as before:

1. **The runner** (`rebuild.refresh`, unchanged for the export): before the export step, if a file of interim/ (less the
   bookkeeping: consent, built_for, issues, run, report, walk.png, refresh.json) or a hand file the export reads
   (the area's config, `config/bridges.yaml`, `bookstalls`, `doors`, `houses`, `shopfronts`, `stairs`, `skate`, `shutters`,
   every `config/landmarks/*.yaml`) is newer than `out/cells/index.json`, the index is removed.
2. **The export's gate** (`cells.gate_holds`, new; it replaces the whole-cell path's test at the head of `run`, which compared
   the record's code with the code of the moment). The export does nothing when all of these hold: the index is there;
   `data/store/<area>/gate.json` exists and says the last build checked every cell; it was made by the same code (the
   digest of the export and every pipeline module it imports, as `export._code` reads them, and of every file of
   pipeline/make); under the same libraries, area config, origin and city frame; for the same variant served; and the
   names, sizes and times of the files of out/cells and out/sides (less `_made_from*`) are those the build left. Any file
   written there by something else (the switch's path, a hand) fails the last test and the export checks everything.
   A run with nothing to do costs 0.2 s for the export step (test C), against the same for the switch's path.
3. **The parts** (when the gate does not hold): every part is checked against its traces (the reads made again, their
   digests compared), and only those that changed are made. A change the gate lets through but no part reads makes
   nothing (stage 2: a comment, 5a; a title, 6).

What the whole-cell path picked up, the default path picks up: a file in interim/ and a hand file through layer 1, a code
change in the export or a module it imports through layer 2 (and the parts' own code fingerprint, `core.reach`, in
layer 3). It also picks up a change in pipeline/make and a file of out/ written behind its back, which the whole-cell path
did not. `python -m pipeline.export` by hand and the compose step's export of a stale part skip layer 2 and always check.

For the map: as compose.py did, nothing is done while the map's index is newer than every part's index, markets and
shadow file and than the map's config; and, new, while every part's out/ is what its last build of the store left
(the same stamp as layer 2, read from the part's `gate.json`). A part whose out/ is not its store's is built again
first.

**The steps after the export (E23).** `rebuild.refresh` still compares times first. For the nine steps after the export
that it checks (pathcheck, viewpoints, minimap, transit, markets, doors, shopfronts, graffiti_rule, shade), when a source
is newer than the output it now compares the source's content with what it was when the step last ran
(`interim/refresh.json`: size, time and digest of each source, written by the runner after the step succeeds; the digest
is taken again only when the size or time moved). Same content: the output stays and the step does not run again. No
record yet (the first run after this phase): as before, by time. The steps themselves are unchanged and still area-wide.

## The names

| was (pilot, stages 1 and 2) | is now | what it is |
|---|---|---|
| package `pipeline/pilot/` | `pipeline/make/` | the build of the cells from their parts, kept in a store |
| `pipeline/pilot/build.py`, `python -m pipeline.pilot.build` | `pipeline/make/cells.py`, `python -m pipeline.make.cells` | an arrondissement's cells through the store; also the export step itself (`export_step`) |
| `pipeline/pilot/mapcompose.py`, `python -m pipeline.pilot.mapcompose` | `pipeline/make/map.py`, `python -m pipeline.make.map` | a map put together from its parts' stores; also the compose step itself (`step`) |
| `pipeline/pilot/parts.py` | `pipeline/make/rules.py` | the rules and sources of a cell (the parts) |
| `pipeline/pilot/core.py`, `prepare.py`, `capture.py`, `variants.py`, `shade_local.py`, `foreign.py`, `checks.py` | the same names under `pipeline/make/` | unchanged in what they do |
| `python -m pipeline.pilot.variants` | `python -m pipeline.make.variants` | new, build, list, serve, drop |
| (none) | `pipeline/make/store.py`, `python -m pipeline.make.store size`, `sweep` | where a store is, the guards, the upkeep |
| `pipeline/pilot/edits.py`, `exam2.py`, `exam_map.py` | `pipeline/make/exams/edits.py`, `exam2.py`, `exam_map.py` | the proof harness; the two sides are now called `whole` (the switch) and `parts` |
| store folder `data/pilot/<area>/` (objects under `store/`) | `data/store/<area>/` (objects, records, refs directly in it) | one folder per area, never under interim/ or out/ |
| `data/pilot/edits/` | `data/exams/edits/` | the backups of the exam edits |
| `PILOT_STORE` | removed | the store is always data/store/<area> of the repository the command runs in (a test copy is a copy of the repository) |
| `PILOT_WORKERS` | `EXPORT_WORKERS` | the export's pool, the same variable as the whole-cell path's |
| `PILOT_VERSION=rule:n` | `MAKE_BUMP=rule:n` | bump a rule's version for one run |
| `PILOT_NODES=0` | `MAKE_NODES=0` | the preparation's slow pieces not kept (for measuring) |
| `pilot_digest` (attribute of a value read by its cut) | `cut_digest` | |
| the export's `run` (whole-cell) | `export.run_whole`; `export.run` is the step, which dispatches | |
| the compose's `run` (whole-map) | `compose.run_whole`; `compose.run` is the step, which dispatches | |
| (none) | `OLD_EXPORT=1` | the switch back to `run_whole` in both |

Removed from stage 1, with the reason: `region.py` and `region.json` (the pilot's 47 cells round Oberkampf: every
build is of the whole arrondissement since stage 2, and `--scope` names cells); `bench.py`, `exam_pilot.py`,
`exam_present.py` (stage 1's exam on that region; stage 2's `exam2.py` does it on all 242 cells, and test E of this
phase through the normal commands); `bakeoff/` (the comparison with redun and dagster that chose the design; its
result is in the notes, section B, and it needed packages the project does not carry). Their results stay in this file
and under docs/pilot/.

## What an agent does now when it makes a cell read something new, or adds a rule

Replaces AGENTS.md "Changing the pipeline", the items "After a change to the code of the export ..." (with `made_from`
and `COVERED`) and "A local change ... `--at X,Y` ... `--cells`".

- A change to a drawing helper of the export (`add_tree`, `add_building`, a constant they use) needs nothing more: every
  rule's code is fingerprinted with all it reaches by name (`core.reach`), so the parts that call the helper are made
  again, and only those (stage 2: the trees' crowns remade 688 parts in 230 cells, the métro posts 120 parts in 41).
- A global the pipeline sets while it runs (the step being run, `issues.CURRENT`; the politeness counters of common.py),
  if a rule's code reaches it, goes into `core.VOLATILE`: the fingerprint reads the value of every global a rule reaches,
  and one that moves with the entry point made all the building parts stale at each change of command (27da87b).
- A cell is drawn by the rules of `pipeline/make/rules.py`, not by `one` inside `export.run_whole`: `one` is the switch's
  path. A change to what a cell draws is made in `rules.py` (and, while the switch is kept, the same change in `one`), so
  that both paths give the same files. The build compares `one` with the version the rules were last set against
  (`rules.ONE_SEEN`, the digest of `one` as the parser reads it, comments left out): when `one` changed and the rules
  were not, every export says so and records an open fault (`one_changed`) until `ONE_SEEN` is set to
  `cells.one_print()`, which is to be done only after the two paths were proved equal.
- A cell that must read something new from the preparation reads it through a source (`@core.source(name)` in
  `rules.py`) that gives the value cut to the key (the cell's slice, the building's row); the rule reads it with
  `ctx.read(name, key)`. The digest of what the source gives is what the trace holds, so only the parts whose slice
  changed are made again. A value the rules use without reading it through a source is not seen: that is the one
  way to make the parts stale, and `--audit` (below) finds it.
- A new kind of thing in a cell (a new rule): `@core.rule(name, version)` in `rules.py`, its name in `CELL_PARTS` (in
  the order `one` draws), and `glb` and `side` need it through `ctx.need`. Give it a version; bump the version when the
  rule's output changes for a reason its code does not show (a data file read outside `ctx.read`).
- Proving a change local: the default path after the change, then the switch (`OLD_EXPORT=1 AREA=paris11 uv run python
  -m pipeline.export --force`) into a copy, and every file the same but the ones named in test A below. Or, in one copy,
  `AREA=paris11 uv run python -m pipeline.make.cells --audit` (every part made again and compared with its trace: a part
  whose output moved without its reads moving is listed).
- What `made_from` and `COVERED` in export.py are for now: the switch's path only. They are kept as they were.

## AGENTS.md: passages now wrong, and what is true instead

| where (heading; first words) | what is true now |
|---|---|
| "5. Run it"; "`uv run python -m pipeline.run --area <name>` It takes from a few minutes..." | still right. Add: the export step builds the cells from their parts through the store (data/store/<name>/); `OLD_EXPORT=1` before the command is the switch back to the whole-cell path, for a check, not for everyday use |
| "Adding an arrondissement to the map", item 3; "The `compose` step takes each cell from the part that owns it and exports again, by itself, a neighbour whose ground along the new border has changed" | true, through the stores: the compose step of the map is `pipeline/make/map.py`; it also builds again, by itself, a part whose out/ was written by the switch's path (or that has no store yet): its first run after this phase builds each part's store (some 50 to 70 s a part) |
| "Changing the pipeline"; "A step before `export` writes its interim files only when their content changed ...: the export runs again whenever a file in `interim/` (or a hand file it reads) is newer than the cells, and makes again only the cells whose fingerprint changed" | the export runs again whenever a file in interim/ or a hand file it reads is newer than its index (unchanged), and then checks every part of every cell against its traces in the store and makes only those whose reads or code changed; a cell file is written only where its bytes changed |
| same; "A step after `export` writes nothing into `interim/`" | still the rule for steps. The runner itself keeps `interim/refresh.json` (the content of what each step after the export was made from); it is bookkeeping, like run.json |
| same; "A local change (a door, a gate, a landmark file) is made by running the steps it goes through ... The export prints how many cells it made again; on the 11th that takes some 30 s in all" | the commands are the same (`parks export`, `landmarks export`, `export doors`, `stairs export`). The export now prints `export: N part(s) made {rule: count}, M found in an older trace, K made again unchanged, F fresh; W file(s) written; S s`. Times: test E |
| same; "If you know where you changed something, `AREA=<name> uv run python -m pipeline.export --at X,Y [--radius R]` ... or `--cells 3_-2,4_-2` makes those cells whatever their fingerprint; the others are checked at the next export" | `--at` and `--cells` now make every part of those cells again whatever its traces (and check only those cells); the others are checked at the next export (the gate records that only some cells were checked). They are rarely needed: a plain `pipeline.run ... export` finds what changed by itself |
| same; "After a change to the code of the export or of a module it imports, every cell is made again by itself at the next export (the record of what each cell is made from, `out/sides/_made_from.json`, holds the code's fingerprint ...)" | after a change to the code of the export, of a module it imports or of pipeline/make, the next export checks every cell (the gate holds the code's fingerprint), and makes again only the parts whose code (what each rule reaches by name) or reads changed: a comment or a function no rule reaches makes nothing again. `--force` makes every part again whatever its traces. `out/sides/_made_from.json` is the switch's record; the default path drops from it the line of every cell it writes, so the switch never keeps a cell the default path changed |
| same; "When you make a cell read something new in `export.one`, make `made_from` read it too and add its name to `COVERED` ..." | replaced: "What an agent does now when it makes a cell read something new, or adds a rule", above |
| same; "A change that must be local is proved so on `paris11`: the export after it, then `--force` into a copy, and every file the same but `ground_classes.gpkg` ... and the record" | the same proof, with the switch as the reference: the default path after the change, the switch with `--force` in a copy; files that may differ are named in test A below |
| same; "The area is read from `AREA` when the package is imported: `AREA=<name> uv run python -m pipeline.<step>` runs one step; only `pipeline.run`, `pipeline.plan` and `pipeline.report` take `--area`" | still true; and `pipeline.run`, `pipeline.export` and every `pipeline.make.*` command refuse to run without an area named (`--area` or `AREA`): they do not take config/active_area |
| same; "A change to the export is tested on one arrondissement ... then `paris` is run again: `compose` takes the new cells and says how many changed" | true; the compose line of the report now also says "put together through the parts' stores: N cell(s) taken again" |
| same; "Each cell is made by itself (`export.one`), in a process of its own ..." | each cell's parts are made in a process of the pool (`rules.py`); what a part needs is read through a source, never written |
| "8. Hand over the gates" and step 7 | unchanged. The review step serves the viewer on `PORT` (default 4189, from the environment) |

## docs/PIPELINE.md: passages now wrong, and what is true instead

| where (heading; first words) | what is true now |
|---|---|
| "Building a new neighbourhood", item on `config/active_area`: "`config/active_area` names the default for both the pipeline and the viewer" | it names the default for the viewer and for the read-only commands (`pipeline.report`, a step run alone); `pipeline.run`, the export and the build do not take it: they need `--area` or `AREA` |
| "One map, built by arrondissement"; "**A cell is made by itself.** The export gets the area ready once, then makes each cell alone (`export.one`), several at a time (`EXPORT_WORKERS` ...)" | the export gets the area ready once (the same preparation), then checks and makes each cell's parts in a pool (`EXPORT_WORKERS`, the same default); a cell is made of some fifty parts: one per building (`bldg`, `imported` for a mesh from another maker), eighteen of the cell's own (`arcades`, `spread`, `trees`, `furniture`, `life`, `metro`, `play`, `boats`, `stairs`, `parks`, `rail`, `quaymarks`, `bank`, `deckrails`, `ground`, `spans`, `pitches`, `kerbs`), its mesh (`glb`) and its side file (`side`). The side files and gather.py are as described |
| same; "**A cell is made again only when what it is made from changed.** Each cell has a fingerprint of every value its `one` reads ... `out/sides/_made_from.json` keeps them ..." | a part is made again only when what it read or the code it reaches changed. Each part has traces in data/store/<area>/records/<rule>/<variant>/<key>.json: every value it read through a source, with the digest of what came back, the fingerprint of its code, the hash of its output; up to eight traces are kept, so going back to an earlier state finds its output in the store and makes nothing. A part made again with the output it had stops there (what needs it stays fresh). The export decides whether to check at all by `data/store/<area>/gate.json`: the code's fingerprint, the libraries and the area's config, the variant served, and the names, sizes and times of out/cells and out/sides as the last build left them. By hand: `AREA=<name> uv run python -m pipeline.export` (check every cell), `--at X,Y [--radius R]` or `--cells 3_-2,4_-2` (make those cells' parts again; the others at the next export), `--force` (every part again). `_made_from.json` is the switch's record |
| same; "A cell made alone is the same file, byte for byte, as the same cell of a full export: on the 11th, after a gate moved ..." | the cells made through the store are the files of the whole-cell path, byte for byte: test A and B below |
| same; "An area whose neighbour's sheet has changed since it was exported is exported again by `compose`" | true (through `pipeline.export` in a process of its own, which takes the default path); also a part whose out/ its store did not write |
| same; "**Who owns a cell.** ... The mesh is linked, not copied ..." | true of the map's step through the stores; it takes a cell again only when its owner or its owner's refs changed, and keeps the heightfield, the ground classes and the shadow picture by the digests of the parts' files they are made from |
| same; "**What it costs.** On twelve cores: the 3rd from disk in 1.5 minutes ..." | the figures of test A and C below replace them |
| "The steps", table, row `export`: "The cells ..., each made by itself with a side file, several at a time, and only those whose fingerprint changed (`out/sides/_made_from.json`, above)" | "... made from their parts through the store (data/store/<area>), several cells at a time, a part made again only when what it read or its code changed; a cell file written only where its bytes changed" |
| "The steps", table: a new row is not needed for compose beyond "the map put together from its parts' stores" | |
| "Faults: found, repaired, or handed to you", row "the runner / a step's output is older than what it is made from ... the export then makes again only the cells whose fingerprint changed" | "... removes that output and runs the step again; the export then checks every part and makes those whose reads or code changed; a step after the export whose newer sources have the content they had when it last ran keeps its output (`interim/refresh.json`)" |
| same table: new rows | `export`, `out_written_elsewhere`: cell files of out/ were not the store's (written by the switch's path, or by hand) -> repaired, written again from the store. `export`, `one_changed`: export.run_whole's `one` changed since the rules were set against it -> open: make the change in rules.py, prove it against the switch, set `rules.ONE_SEEN` |
| "What the export draws, and from what", the shop fronts: "Each entry is in the fingerprint of the cells of its building: changing one makes only those cells again" | "Each entry is read by the part of its building (`bldg`): changing one makes only that building's part, and the cell's mesh and side file, again" |
| "Graffiti": "The export's own record does not hold the layer (`made_from` reads nothing of it, the export does not import `graffiti_rule`), so the layer can never make a cell again" | "No rule of the cells reads the layer (no source of rules.py gives it, and neither the export nor pipeline/make imports `graffiti_rule`), so the layer can never make a cell again" |
| "Hard rules the pipeline keeps" (if it lists the store or the default area) | add: the build never takes a default area, never builds a map as an area, and writes only into its own area's folders (data/areas/<name>/, data/store/<name>/) |

## The tests

Two copies of the repository, each with this branch's code at fea4656 and the worktree's data cloned (APFS clones,
so both start from the same bytes): `p0new` runs the default path, `p0old` the switch (`OLD_EXPORT=1`). The starting
state is what the pipeline made at the merge (the whole-cell export and the whole-map compose). Every file of
data/areas/<area>/out and interim was hashed before and after each run (`p0tools/snap.py`; `cmp.py` and `table.py`
compare two hashings). The review step served the viewer on port 4441.

### A. From an empty store, the four arrondissements and the map through `pipeline.run` (`p0logs/A_new/`)

`uv run python -m pipeline.run --area <a>` for paris3, paris4, paris10, paris11, then `--area paris`, in `p0new`, with no
data/store at all. Against the starting state (`A_table.txt`):

| area | run s | export s (compose for the map) | parts made | cell files written | files hashed | cell meshes equal | side files equal | other files that differ |
|---|---|---|---|---|---|---|---|---|
| paris3 | 229.8 | 23.5 | 6,494 (bldg 4,614) | 0 | 444 | 94 of 94 | 94 of 94 | the bookkeeping (a); `ground_classes.gpkg` (b); the graffiti layer's record and statistics (c) |
| paris4 | 212.5 | 45.8 | 6,530 (bldg 4,030) | 0 | 540 | 125 of 125 | 125 of 125 | (a), (b), (c) |
| paris10 | 86.0 | 43.8 | 9,625 (bldg 5,825) | 0 | 710 | 190 of 190 | 190 of 190 | (a), (b), (c) |
| paris11 | 260.6 | 48.7 | 13,359 (bldg 8,519) | 0 | 836 | 242 of 242 | 242 of 242 | (a), (b), (c) |
| paris (map) | 448.0 | 7.1 | 549 cells taken from the stores | | 1,090 | 549 of 549 | (kept in the map's store) | (a), (b), `interim/compose.json` (d), `interim/railway.json` (e) |

(a) the runner's and the report's own files: `interim/issues.json` (times, order), `run.json`, `report.json`, `plan.json`
(the free disk space it records), and the new `interim/refresh.json` (the content of what each step after the export
was made from, E23). (b) `out/ground_classes.gpkg` carries the date it was written; its geometries are the same (as in
stage 2). (c) `out/art/_made_from.json` (its `at`), `out/graffiti_placed.json` and `out/graffiti_rule_stats.json`
(`layer.seconds`, 8.1 against 8.7 on paris11): the graffiti layer's step places and draws the whole layer at every run
and its files carry when and how long it took (C shows the same with nothing changed). (d) `at`, `seconds`, and three new keys of the map's step through the
stores (`path: store`, `taken_again`, `pieces`). (e) the mini map's `railway.load()` rewrites it after compose (E27);
the same happens on the switch's side, and the two are equal (B).

Seams (`interim/compose.json`): 48 cell edges where two arrondissements meet, 0 over 5 cm, at most 0.0 m, on both sides.
The art layer: 385 cells, 229,932 triangles, the same 386 files under out/art on both sides. One cell (`cell_-3_-7`,
paris3) reaches 3 m2 past the ground its arrondissement was built on: it was so at the merge, and is so on both sides.

Most of each run is the review step retaking its pictures (paris3 179 s, paris4 110 s, paris11 164 s, the map 424 s:
"64 of 64 pictures taken again"), the same on both sides; the review's pictures are not part of out/ or interim/.

### B. The switch, from the same state (`p0logs/B_old/`)

The same commands with `OLD_EXPORT=1` in `p0old`. The whole-cell path made every cell (its record's code fingerprint was
of the code before this phase: "the code changed (pipeline.export)"). Against the default path's result
(`B_table.txt`):

| area | run s | export s | cells made | cell meshes equal to the default path's | side files equal | other files that differ |
|---|---|---|---|---|---|---|
| paris3 | 230.1 | 23.3 | 94 of 94 | 94 of 94 | 94 of 94 | (a), (b), `out/art/_made_from.json`, `out/sides/_made_from.json` (f) |
| paris4 | 214.3 | 47.3 | 125 of 125 | 125 of 125 | 125 of 125 | (a), (b), (c), (f) |
| paris10 | 86.0 | 44.0 | 190 of 190 | 190 of 190 | 190 of 190 | (a), (b), `out/art/_made_from.json`, (f) |
| paris11 | 258.0 | 46.8 | 242 of 242 | 242 of 242 | 242 of 242 | (a), (b), (c), (f) |
| paris (map) | 447.6 | 6.5 | 549 | 549 of 549 | | (a), (b), `interim/compose.json` (d) |

(f) `out/sides/_made_from.json`, the switch's own record: rewritten by the switch (every cell made, by this code); the
default path left the merge's record as it was (it wrote no cell, so it dropped no line). `issues.json` holds the same
faults on both sides (compared by step, code and text).

### C. A second run of each with nothing changed (`p0logs/C_new/`, `C_old/`)

| area | default path: run s | export (compose) s | cell files written | switch: run s | export (compose) s | cell files written |
|---|---|---|---|---|---|---|
| paris3 | 22.3 | 0.2 | 0 | 22.5 | 0.2 | 0 |
| paris4 | 46.3 | 0.2 | 0 | 47.0 | 0.2 | 0 |
| paris10 | 35.5 | 0.2 | 0 | 35.9 | 0.2 | 0 |
| paris11 | 42.4 | 0.2 | 0 | 42.7 | 0.2 | 0 |
| paris (map) | 19.2 | 0.0 | 0 | 19.2 | 0.0 | 0 |

The export says `export: nothing to do (the last build of the store still describes out/)`, the map
`compose: nothing to do (...)`. The rest of each run is the steps that do their work every time, on both paths alike:
`stairs` (20.8 s on paris4), `graffiti_rule` (8.0 s on paris11), `life`, `playgrounds`. Files whose time moved
(`cmp.py --written`), the same 86 on both sides: the runner's bookkeeping, and files the steps after the export write
every time with the same bytes (viewpoints, minimap, doors, busyness, life, shopfronts' statistics), but for the graffiti
layer's record and statistics (their `at` and `seconds`). No file of out/cells or out/sides, and no file the export writes.

### D. The viewer on the map, and the ten checks (`p0logs/D/`)

`AREA=paris npx vite build --outDir dist-phase0` in `p0new` after A and C (exit 0), then each check alone with
`DIST=dist-phase0`, one after the other, nothing else running on the copy's `web/dist-phase0`:

| check | exit | FAIL lines | ok lines | seconds |
|---|---|---|---|---|
| smoke | 0 | 0 | (a JSON report: collision 0 samples inside a building) | 160.6 |
| quays | 0 | 0 | 15 (31 of 31 stairways down and up; 6 of 6 passages under bridges; every walk there and back) | 1708.3 |
| life | 0 | 0 | 26 | 157.1 |
| parks | 0 | 0 | 12 | 133.7 |
| hours | 0 | 0 | 11 | 135.5 |
| metro | 0 | 0 | 16 | 15.6 |
| markets | 0 | 0 | 25 | 34.4 |
| sound | 0 | 0 | 18 | 82.5 |
| clock | 0 | 0 | 24 | 46.1 |
| bridges | 0 | 0 | 2 (0 holes in the edges of 31 bridges and the quay streets, 29,004 probes) | 37.6 |

### E. Four real edits through the normal commands (`p0logs/E_new/`, `E_old/`)

On paris11, each edit made with `pipeline.make.exams.edits apply <n>`, the step it goes through run with `pipeline.run`,
then taken back and run again; in `p0new` (the default path) and then in `p0old` (the switch), from the same files. Code
at 27da87b on both sides; before it, one run of `pipeline.run --area paris11 export` in each copy (`p0logs/W/`): the
default path checked every cell (its code changed: the fingerprint's new exclusions, below) and made 8,519 building parts
again with the output they had (0 files written, 32.2 s); the switch did nothing (0.3 s; its fingerprint does not read
pipeline/make). Then a run with nothing changed: 4.9 s (export 0.3 s).

| edit | command | default path: run s | parts made (again unchanged; from an older trace) | cell files written | switch: run s | cells made | files changed, default path = switch |
|---|---|---|---|---|---|---|---|
| 2: one building 6 m higher (interim/buildings.gpkg) | `pipeline.run --area paris11 export` | 28.3 | bldg 1, glb 1 (1 unchanged) | 1 (`cell_3_-7.glb`) | 38.2 | 1 of 242 | `cell_3_-7.glb`, `art_edges.npy` (and the edited `buildings.gpkg`) |
| 2 taken back | same | 28.4 | 0 (3 from an older trace) | 1 | 37.9 | 1 of 242 | the same |
| 10a: the Cirque d'Hiver's lantern (its hand file) | `pipeline.run --area paris11 landmarks export` | 31.6 | bldg 1, glb 1, side 1 (4 unchanged) | 2 (`cell_1_-4.glb`, `.json`) | 41.0 | 1 of 242 | `cell_1_-4.glb`, `sides/cell_1_-4.json`, `cells/index.json`, `landmarks.json`, `landmarks_stats.json` |
| 10a taken back | same | 31.5 | 0 (7 from an older trace) | 2 | 40.8 | 1 of 242 | the same |
| 1: a door added to config/doors.yaml | `pipeline.run --area paris11 export doors` | 28.7 | 0 (1 unchanged) | 0 | 38.1 | 1 of 242 (made with the bytes it had) | `doors_at.json`, `out/doors.json`, `doors_stats.json` |
| 1 taken back | same | 28.6 | 0 (1 from an older trace) | 0 | 38.2 | 1 of 242 | the same |
| 11: a second gate for the Jardin May Picqueray (config/parks.yaml) | `pipeline.run --area paris11 parks export` | 31.3 | parks 2, glb 2, side 2 | 4 (`cell_3_-3`, `cell_3_-4`: mesh and side) | 41.4 | 2 of 242 | the four cell files, `cells/index.json`, `collision.json`, `out/parks.json`, `parks.json`, `parks_stats.json` |
| 11 taken back | same | 31.3 | 0 (6 from an older trace) | 4 | 41.0 | 2 of 242 | the same |

After each of the eight runs, every file of the two copies' out/ and interim/ is equal but the runner's bookkeeping
(issues, run, report, plan, refresh), `ground_classes.gpkg` (its date), `out/art/_made_from.json` (its `at`) and
`out/sides/_made_from.json` (the switch's record); and after edit 2 the edited `buildings.gpkg`, which the exam tool
wrote in each copy with its own write time (the same 8,054 rows, equal as read by geopandas). The default path is some
10 s quicker on each: its export is 23.5 s, the switch's 33.5 s ("after 31 s of getting the area ready": the default
path keeps the preparation's slow pieces, stage 2's `MAKE_NODES`).

### F. Each command an agent is told to use, tried (`p0logs/F/`)

In `p0new` after A and C, code at fea4656 (before the fingerprint fix of 27da87b: see "What went wrong"). Each command
hashed every file of the five areas before and after (2,466 files).

| # | command | exit | s | what it did |
|---|---|---|---|---|
| F01 | `uv run python -m pipeline.run` (no area) | 1 | 0.0 | "say which area"; nothing run |
| F02 | `AREA=paris uv run python -m pipeline.export` | 1 | 0.4 | refused: paris is a map of parts, never exported |
| F03 | `AREA=paris uv run python -m pipeline.make.cells` | 1 | 0.3 | refused, the same |
| F03b | `uv run python -m pipeline.make.cells` (no AREA) | 1 | 0.3 | "say which area" |
| F04 | `uv run python -m pipeline.make.map` (no AREA) | 1 | 0.3 | "say which area" |
| F04b | `AREA=paris11 uv run python -m pipeline.make.map` | 1 | 0.3 | refused: paris11 names no parts |
| F05 | `AREA=paris11 uv run python -m pipeline.make.cells --publish data/areas/paris4/out` | 1 | 0.3 | refused: paris11 may not write into data/areas/paris4/out |
| F06 | `pipeline.run --area paris11 parks export` | 0 | 8.0 | parks ran; export: nothing to do (0.2 s) |
| F07 | `pipeline.run --area paris11 landmarks export` | 0 | 5.0 | the same |
| F08 | `pipeline.run --area paris4 stairs export` | 0 | 26.2 | the same (the stairs step is 20 s) |
| F09 | `pipeline.run --area paris11 export doors` | 0 | 5.2 | export nothing to do; doors ran (same bytes) |
| F10 | `AREA=paris11 uv run python -m pipeline.export` | 0 | 29.3 | checked every cell: 0 parts made, 8,519 made again unchanged (the fingerprint fault, fixed in 27da87b), 0 files written |
| F11 | `... pipeline.export --at 520,-980` | 0 | 23.9 | `cell_3_-7`: its 42 parts made again unchanged, 0 files written |
| F12 | `pipeline.run --area paris11 export` | 0 | 29.1 | "the last build checked only some cells": every cell checked, 0 made, 0 files |
| F13 | `... pipeline.export --cells 3_-7,2_-3` | 0 | 23.8 | 109 parts made again unchanged, 0 files |
| F14 | `pipeline.run --area paris11 export` | 0 | 29.2 | every cell checked again (only some were), 0 made, 0 files |
| F15 | `... pipeline.export --force` | 0 | 45.7 | 13,359 parts made again unchanged, 0 files |
| F16 | `OLD_EXPORT=1 ... pipeline.export --force` | 0 | 55.2 | the switch: 242 of 242 cells made; 249 files rewritten with the same bytes (the whole-cell path writes every file it makes) |
| F17 | `pipeline.run --area paris11 export` | 0 | 29.6 | "out/cells or out/sides changed since the last build": every cell checked, 0 made, 0 files |
| F18 | `pipeline.run --area paris compose` | 0 | 11.0 | the map composed (paris11's index was newer): 0 cells taken again |
| F19 | `AREA=paris uv run python -m pipeline.make.map` | 0 | 1.4 | 0 cells taken again |
| F20 | `AREA=paris11 ... pipeline.make.cells --status` | 0 | 44.6 | stale: none |
| F21, F22a, F22b, F22c | `... pipeline.make.variants list`, `new`, `build`, `drop` | 0 | 0.1, 0.1, 30.6, 0.5 | a variant (a taller lantern) made and dropped; out/ untouched |
| F22 | `uv run python -m pipeline.report --area paris11 --md` | 0 | 0.7 | the export row: "0 part(s) made, 8519 found in an older trace, ... 0 file(s) of 242 cells written" |
| F23 | `AREA=paris11 ... pipeline.make.store size` | 0 | 0.8 | 10,323 objects (1,134,445,175 bytes), 35,391 traces, 22 refs, 4 objects no trace names (the variant dropped) |
| F24 | `AREA=paris11 ... pipeline.make.store sweep` | 0 | 0.4 | 4 objects removed, 1,949,136 bytes freed, 10,319 kept |
| F25 | `... store size` | 0 | 0.7 | 10,319 objects, 0 not named |
| F26 | `AREA=paris11 uv run python -m pipeline.export` | 0 | 24.9 | after the sweep: 0 parts made, 8,519 from an older trace, 4,840 fresh, 0 files written |
| F27, F28 | exam edit 3 (the trees' crowns 5 % wider: code of export.py), then `pipeline.run --area paris11 export` | 0 | 32.9 | "the code changed": 688 parts made (trees 230, glb 230, side 228), 458 cell files written |
| F29, F30 | edit 3 taken back, `pipeline.run ... export` | 0 | 29.5 | 702 from an older trace, 458 files written |
| F31 to F34 | exam edit 5a (a comment in export.py), run, taken back, run | 0 | 29.3, 29.4 | every cell checked (the code's digest moved), 0 parts made, 0 files written |
| F35, F36 | `AREA=paris ... store size`, `sweep` | 0 | 0.1 | 552 objects, 22,257,260 bytes; 0 removed |
| F37 | `AREA=paris uv run python -m pipeline.make.map` | 0 | 6.0 | 549 cells, 0 taken again; seams 48 edges, 0 over 5 cm |

### G. Not slower than main

main's own code (a2f2c11, `git archive`) in a third copy, `p0main`, with the data of `p0old` after C; a warm-up run, then
a run with nothing changed, `pipeline.run --area <a>` for each (`p0logs/M_noop/`):

| | paris3 | paris4 | paris10 | paris11 | map |
|---|---|---|---|---|---|
| main, run s | 22.7 | 47.0 | 35.9 | 43.0 | 19.2 |
| this branch, default path (C), run s | 22.3 | 46.3 | 35.5 | 42.4 | 19.2 |
| this branch, the switch (C), run s | 22.5 | 47.0 | 35.9 | 42.7 | 19.2 |

The export step is 0.2 s on all three, compose 0.0. An edit (E) costs 28 to 32 s through the default path against 38 to
41 s through the switch, which is the present export.

## The store, and its upkeep

`data/store/<area>/` holds `objects/` (every distinct output of a part, by its hash), `records/` (the traces: up to
eight a part, newest first), `refs/` (what the last build of each variant gave), `gate.json` and `last_build.json`.
After every test above, in `p0new` (`p0logs/G/`): paris3 582 MB, paris4 868 MB, paris10 844 MB, paris11 1.4 GB, the
map 23 MB; 3.7 GB in all. After A alone it was 3.4 GB (paris11 1.1 GB).

What grows it: an edit adds the new output of every part it changed, and keeps the old one while one of the last eight
traces of that part names it (that is what lets a change taken back find its output: "from an older trace"). A change to
a helper many parts use grows it most: edit 3 (the trees' crowns) and its reversal added 230 cell meshes and 228 side
files, part of paris11's 0.3 GB of growth; a variant built adds its parts' outputs and its ref. Nothing else writes
objects. The growth of one part is bounded by its eight traces; an object no trace names is not read again.

The upkeep: `AREA=<a> uv run python -m pipeline.make.store sweep [--dry-run]` removes every object that no kept trace,
ref, variant or keep file names. It is not to be run while a build of that area runs. F23 to F26 above: 4 objects
(1.9 MB, the dropped variant's) removed, and the export after it made nothing. After the edits of E the traces name every
object (0 unnamed in each store): an old output goes only when eight newer traces of its part push its trace out.
`size` says how much a sweep would free.

## The guards (point 5 of the brief)

What went wrong in stage 2: a build started without `AREA` took the default area, the map, ran the map's steps as an
area's and wrote into paris11's margin. Each is now refused:

| what | where refused | test |
|---|---|---|
| a default area | `pipeline.run` stops with "say which area" unless `--area` or `AREA` is given (`--list` excepted); `pipeline.export` and every `pipeline.make.*` command stop when `AREA` is not in the environment (`store.named()`); none reads config/active_area | F01, F03b, F04 |
| a map built as an area | `export.run` and `cells.main` refuse an area whose config has `parts`; `map.run` refuses one that has none | F02, F03, F04b |
| writing into another area's folder | `store.own(path)` is called before every write of a build (the publish folder, the store): a path under data/areas/<other> or data/store/<other> is refused; another area's store is opened read-only (`store.reader`, which creates nothing) and only by the map | F05; the map's step reads the parts' stores through `reader` in A and F19 |
| a stale part taken into the map | a part whose out/ is not what its store's last build left is exported again, in a process of its own with `AREA=<part>`, before the map takes it | `p0logs/H/`: the switch wrote paris11's out/ (`OLD_EXPORT=1 ... --force`, 52.6 s); then `pipeline.run --area paris compose` said "paris11 has an out/ its store did not write ...: its export runs again", checked paris11 through its store (13,359 parts fresh, 0 files written: the switch's bytes were the store's), composed (34.9 s in all); a second run: "compose: nothing to do" (5.0 s) |

## What is still open

- **The preparation (E1, E28)** is still area-wide: it is the floor of every build that checks (23.5 s on paris11, the
  whole of an edit's export but a second), and the map pays it again for every part it must build.
- **The steps after the export** are still area-wide (E9, E10): doors, markets, the mini map, life, the review. E23
  now keeps their output when their newer sources have the content they had; it does not make them local. Some of them
  (viewpoints, minimap, doors, busyness, life, shopfronts' statistics) still rewrite their files with the same bytes at
  every run, and the graffiti layer draws itself at every run (8 s on paris11): the no-op run is 19 to 47 s for that
  reason, as on main.
- **E27**: the mini map's `railway.load()` rewrites the map's `interim/railway.json` after compose.
- **The review step serves on `PORT`, default 4189.** A run must set PORT (44xx here); the default is main's and was
  not changed.
- **`rules.ONE_SEEN` must be kept up**: while the switch exists, a change to what a cell draws is made twice (in
  `rules.py` and in `one`) and proved equal before `ONE_SEEN` is set. The warning and the open fault `one_changed` say
  when `one` moved alone; nothing says when `rules.py` moved alone but test B.
- **The fingerprint's limits (E24)**: a value a rule uses without reading it through a source or reaching it by name
  is not seen; `--audit` finds it after the fact. The gate's code digest covers the export, what it imports and
  pipeline/make, not data a rule reads outside `ctx.read`.
- A whole-cell export by hand (the switch, or an agent running `OLD_EXPORT=1`) makes the next default export check every
  cell (some 25 s on paris11) and write nothing: it is not an error, but it is the cost of using the switch.
- The store grows by the outputs of the last eight traces of every part; nothing sweeps it by itself.

## What went wrong, and what was not done

- **A port outside 44xx.** The first run of test A went out with the review step serving the viewer on its default port,
  4189: I had not set PORT. I stopped that run, set `PORT=4441` (4442 to 4447 for the other scripts), cloned the copies
  again from the worktree's data and ran A from the start. No request left the machine (the dead proxy), but the rule
  on ports was broken for the minutes that run lasted.
- **Test F ran on fea4656, before 27da87b.** Its figures show the fault that commit fixes: the code fingerprint of the
  building rules read `issues.CURRENT`, which is "export" under `pipeline.run` and empty under `python -m
  pipeline.export`, so each change of command made 8,519 building parts again with the output they had (F10, F12, F17:
  no file written, some 5 s lost). F was not run again after the fix; E and H ran on 27da87b and show a change of
  command costs nothing (the one remake in `p0logs/W/new1.log` is the fix's own code change).
- **A to C, D and F ran on fea4656**; 27da87b changes only what `core.reach` reads (no output), which W shows: every part
  made again came out unchanged, 0 files written.
- E's default path and switch ran on two copies with the same files, one after the other, not at the same time; their
  seconds are comparable, the machine carrying nothing else.
- The exam edits of stage 2 other than the four of E (3, 5a in F; 4a, 4b, 5b, 6, 7, 10b) were not run again through the
  normal commands; `exam2` and `exam_map` were not run again.
- The map's steps after compose were run only as part of `pipeline.run --area paris` (A, C); the map was not rebuilt
  from an empty store by itself after E.
- No step after the export was made local. The checks of step 7 were run on the map only, not on each arrondissement.
- AGENTS.md, docs/PIPELINE.md and the README were not edited (as asked): the passages above are what must change.
- No push, no merge into main, nothing under `data/` committed; the logs stay in the scratchpad.

## From an empty store, in the main checkout

Set the dead proxy if nothing is to be fetched, and a port for the review:
`export HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 NO_PROXY= no_proxy= PORT=4441`.

| command | what it does | time (from A, C and F, on the machine of these tests) |
|---|---|---|
| `uv run python -m pipeline.run --area paris3` (then `paris4`, `paris10`, `paris11`) | each arrondissement: its store built, every cell checked; 0 cell files written when out/ was made by main's export (the bytes are the same) | 86 to 261 s each; the export 23 to 49 s of it, the review's pictures most of the rest |
| `uv run python -m pipeline.run --area paris` | the map from the parts' stores | about 450 s, of which compose 7 s and the review's 64 pictures 424 s |
| the same five again | nothing changed | 22, 46, 36, 42, 19 s; export 0.2 s, compose 0.0 s |
| `AREA=paris11 uv run python -m pipeline.make.store size`, then `sweep`, then `AREA=paris11 uv run python -m pipeline.export` | the upkeep, and a build after it | 1 s, 1 s, about 25 s with 0 parts made |
| `OLD_EXPORT=1 uv run python -m pipeline.run --area paris11` | the switch, for a comparison | as the default path; its export writes every cell file again (the same bytes), and the next default run checks every cell (25 s) |


# Phase 0c: the wait after an edit

Branch `phase0/the-wait`, on `phase0/fixes-0a` (the two fixes of phase 0a, 3228d0d and 23094c7, asked for first). Every
figure below comes from a log in the scratchpad (`c_logs/`, not committed); every run had the dead proxy
(`HTTPS_PROXY=http://127.0.0.1:9 ...`) and a port in 44xx.

## How it was measured

- Two copies of the worktree's data, cloned (APFS) from the same state: one for the default path, one for the switch.
  The four arrondissements and the map had been built in them through the store.
- `measure.sh`, three times over, for each arrondissement: **L** is `AREA=<a> uv run python -m pipeline.export` (the
  build made to look, every cell checked), then `pipeline.run --area <a>` on the steps after the export. **h** is a
  height: `exams.edits apply h` (+6 m on the flat-roofed building measured by LiDAR nearest the area's start, in
  `interim/buildings.gpkg`), then `pipeline.run --area <a> --skip review`. **d** is a door: `apply d` (a door in
  `config/doors.yaml` on another building), then the same run. Each edit is taken back and run again before the next.
  After paris11's h and d: `pipeline.run --area paris --skip review` and `AREA=paris npx vite build`. The map by itself:
  `make.map`, the map's steps after compose, the viewer's build.
- `MAKE_TIMING=1` gives the preparation's seconds statement by statement (`pipeline/make/timing.py`, on
  `sys.monitoring`). It was on in both series; it costs under 0.1 s.
- **Warm**: the page cache and the store were warm, and the runs came one after the other. A cold cache cannot be forced
  without `sudo purge`, which was not used. The machine carried nothing else: load 1.4 to 2.8, from the runs themselves.
  The three runs of a case agree within 0.5 s.
- **Before** is 343ee31 with the edit h's choice of a flat roof (86bc3df). **After** is 0de4359. The review step was
  left out of every run: its pictures are another phase's matter.

The first baseline was stopped and run again from the start. The edit h then took the nearest building measured by
LiDAR; in the 4th that building has a roof profile, so its eave does not come from `height`, and the edit drew nothing
new. 86bc3df picks a flat roof instead.

## Where the wait went, before

**paris3** (seconds, median of 3; L = `pipeline.export` then the steps after it; h = a height; d = a door)

| | L | h | d |
|---|---|---|---|
| **wait, edit saved to the files right** | 23.0 | 36.6 | 34.6 |
| the three runs | 22.9 / 23.3 / 23.0 | 36.6 / 36.6 / 36.9 | 34.5 / 34.7 / 34.6 |
| the runner outside its steps (Python, imports, the plan twice, the report) | 5.1 | 8.7 | 8.7 |
| steps before the export | 0.0 | 7.5 | 7.5 |
| &nbsp;&nbsp;eras |  | 0.2 | 0.2 |
| &nbsp;&nbsp;parks |  | 0.7 | 0.7 |
| &nbsp;&nbsp;playgrounds |  | 2.0 | 2.0 |
| &nbsp;&nbsp;hours |  | 0.2 | 0.2 |
| &nbsp;&nbsp;artworks |  | 0.3 | 0.3 |
| &nbsp;&nbsp;graffiti |  | 1.8 | 1.8 |
| &nbsp;&nbsp;stairs |  | 2.2 | 2.2 |
| the export | 12.7 | 12.8 | 12.7 |
| &nbsp;&nbsp;preparation | 10.9 | 11.0 | 11.0 |
| &nbsp;&nbsp;check and make the parts | 0.9 | 0.9 | 0.9 |
| &nbsp;&nbsp;publish | 0.1 | 0.1 | 0.1 |
| &nbsp;&nbsp;gate | 0.2 | 0.2 | 0.2 |
| steps after the export | 5.2 | 7.6 | 5.6 |
| &nbsp;&nbsp;markets | 0.0 | 0.3 | 0.0 |
| &nbsp;&nbsp;life | 2.1 | 2.2 | 2.2 |
| &nbsp;&nbsp;doors | 0.2 | 0.2 | 0.2 |
| &nbsp;&nbsp;graffiti_rule | 2.6 | 3.0 | 3.0 |
| &nbsp;&nbsp;shade | 0.0 | 1.8 | 0.0 |

preparation by statement (h, over 0.4 s): `3771` _art_walls(b, shape, clean_, era_of, read_fronts 3.92; `2878` blk = roofs.blocks(b) 1.34; `3447` life, life_stats = streetlife.place(streetlife.l 0.78; `3087` for name in groundcover.ORDER: 0.51; `3071` open_ground = shapely.union_all([pavement, groun 0.45

**paris4** (seconds, median of 3; L = `pipeline.export` then the steps after it; h = a height; d = a door)

| | L | h | d |
|---|---|---|---|
| **wait, edit saved to the files right** | 43.5 | 80.8 | 77.0 |
| the three runs | 43.4 / 43.5 / 43.5 | 80.8 / 80.9 / 80.6 | 77.0 / 76.8 / 77.0 |
| the runner outside its steps (Python, imports, the plan twice, the report) | 5.4 | 8.9 | 8.8 |
| steps before the export | 0.0 | 28.9 | 29.3 |
| &nbsp;&nbsp;eras |  | 0.2 | 0.2 |
| &nbsp;&nbsp;parks |  | 1.4 | 1.4 |
| &nbsp;&nbsp;playgrounds |  | 3.6 | 3.6 |
| &nbsp;&nbsp;hours |  | 0.2 | 0.2 |
| &nbsp;&nbsp;landmarks |  | 0.2 | 0.2 |
| &nbsp;&nbsp;artworks |  | 0.4 | 0.4 |
| &nbsp;&nbsp;graffiti |  | 1.5 | 1.5 |
| &nbsp;&nbsp;stairs |  | 21.2 | 21.6 |
| the export | 29.7 | 29.5 | 29.6 |
| &nbsp;&nbsp;preparation | 27.6 | 27.4 | 27.5 |
| &nbsp;&nbsp;check and make the parts | 1.2 | 1.2 | 1.1 |
| &nbsp;&nbsp;publish | 0.1 | 0.1 | 0.1 |
| &nbsp;&nbsp;gate | 0.2 | 0.2 | 0.2 |
| steps after the export | 8.4 | 13.5 | 9.2 |
| &nbsp;&nbsp;markets | 0.0 | 1.7 | 0.0 |
| &nbsp;&nbsp;life | 3.7 | 3.7 | 3.7 |
| &nbsp;&nbsp;doors | 0.2 | 0.3 | 0.3 |
| &nbsp;&nbsp;graffiti_rule | 4.2 | 5.0 | 5.0 |
| &nbsp;&nbsp;shade | 0.0 | 2.6 | 0.0 |

preparation by statement (h, over 0.4 s): `3771` _art_walls(b, shape, clean_, era_of, read_fronts 5.71; `3188` if not quays.is_empty: 4.14; `3120` if rw["tracks"]: 3.06; `2878` blk = roofs.blocks(b) 2.14; `3365` if not bridge_decks.is_empty: 1.17; `3696` for lm in spans: 1.14; `3447` life, life_stats = streetlife.place(streetlife.l 0.97; `3444` blockers = [g.buffer(0.25) for g in fu.geometry. 0.70; `3708` _, _, bare_ = edges.audit(*edge_args, bank_parap 0.63; `3724` edge_figures, edge_found, _ = edges.audit(*edge_ 0.61; `3657` for rings_ in [*(landmarks.lit_rings(lm) for lm  0.60; `3087` for name in groundcover.ORDER: 0.56; `3728` if book_rows: 0.52; `3071` open_ground = shapely.union_all([pavement, groun 0.47; `2855` for lm in landmarks.load(): 0.44

**paris10** (seconds, median of 3; L = `pipeline.export` then the steps after it; h = a height; d = a door)

| | L | h | d |
|---|---|---|---|
| **wait, edit saved to the files right** | 37.1 | 60.0 | 60.1 |
| the three runs | 37.3 / 37.0 / 37.1 | 60.0 / 59.9 / 60.1 | 60.1 / 60.1 / 60.1 |
| the runner outside its steps (Python, imports, the plan twice, the report) | 5.5 | 9.0 | 9.1 |
| steps before the export | 0.0 | 18.5 | 18.5 |
| &nbsp;&nbsp;eras |  | 0.2 | 0.2 |
| &nbsp;&nbsp;parks |  | 1.1 | 1.1 |
| &nbsp;&nbsp;playgrounds |  | 6.0 | 6.0 |
| &nbsp;&nbsp;hours |  | 0.4 | 0.4 |
| &nbsp;&nbsp;graffiti |  | 3.2 | 3.2 |
| &nbsp;&nbsp;stairs |  | 7.3 | 7.3 |
| the export | 24.0 | 23.8 | 23.9 |
| &nbsp;&nbsp;preparation | 20.7 | 20.6 | 20.7 |
| &nbsp;&nbsp;check and make the parts | 2.0 | 2.0 | 2.0 |
| &nbsp;&nbsp;publish | 0.2 | 0.2 | 0.2 |
| &nbsp;&nbsp;gate | 0.2 | 0.2 | 0.2 |
| steps after the export | 7.6 | 8.7 | 8.6 |
| &nbsp;&nbsp;viewpoints | 0.2 | 0.0 | 0.0 |
| &nbsp;&nbsp;minimap | 0.2 | 0.3 | 0.2 |
| &nbsp;&nbsp;life | 0.6 | 0.6 | 0.6 |
| &nbsp;&nbsp;graffiti_rule | 6.4 | 7.6 | 7.6 |

preparation by statement (h, over 0.4 s): `3771` _art_walls(b, shape, clean_, era_of, read_fronts 8.14; `3447` life, life_stats = streetlife.place(streetlife.l 1.30; `3120` if rw["tracks"]: 1.06; `3087` for name in groundcover.ORDER: 1.04; `3071` open_ground = shapely.union_all([pavement, groun 0.85; `3516` if door_list.FOOTING.exists(): 0.77; `3444` blockers = [g.buffer(0.25) for g in fu.geometry. 0.77; `2879` shape = (blk.buffer(-roofs.D1, join_style="mitre 0.65; `2878` blk = roofs.blocks(b) 0.63; `3455` for o in life: 0.43; `3365` if not bridge_decks.is_empty: 0.40

**paris11** (seconds, median of 3; L = `pipeline.export` then the steps after it; h = a height; d = a door)

| | L | h | d |
|---|---|---|---|
| **wait, edit saved to the files right** | 37.5 | 71.5 | 71.4 |
| the three runs | 37.6 / 37.3 / 37.5 | 71.7 / 71.5 / 71.4 | 71.4 / 71.3 / 71.4 |
| the runner outside its steps (Python, imports, the plan twice, the report) | 5.3 | 8.9 | 9.1 |
| steps before the export | 0.0 | 24.2 | 24.0 |
| &nbsp;&nbsp;eras |  | 0.3 | 0.3 |
| &nbsp;&nbsp;parks |  | 3.0 | 2.9 |
| &nbsp;&nbsp;playgrounds |  | 9.9 | 9.9 |
| &nbsp;&nbsp;hours |  | 0.3 | 0.3 |
| &nbsp;&nbsp;graffiti |  | 4.1 | 4.1 |
| &nbsp;&nbsp;stairs |  | 6.4 | 6.3 |
| the export | 24.1 | 23.6 | 23.6 |
| &nbsp;&nbsp;preparation | 20.6 | 20.6 | 20.6 |
| &nbsp;&nbsp;check and make the parts | 1.9 | 1.7 | 1.8 |
| &nbsp;&nbsp;publish | 0.3 | 0.2 | 0.2 |
| &nbsp;&nbsp;gate | 0.2 | 0.2 | 0.2 |
| steps after the export | 8.2 | 14.7 | 14.6 |
| &nbsp;&nbsp;minimap | 0.2 | 0.2 | 0.2 |
| &nbsp;&nbsp;markets | 0.0 | 2.6 | 2.6 |
| &nbsp;&nbsp;life | 0.5 | 0.5 | 0.5 |
| &nbsp;&nbsp;doors | 0.2 | 0.2 | 0.2 |
| &nbsp;&nbsp;graffiti_rule | 7.1 | 8.6 | 8.5 |
| &nbsp;&nbsp;shade | 0.0 | 2.5 | 2.5 |
| the map's run after it |  | 23.5 | 23.1 |
| &nbsp;&nbsp;compose |  | 6.0 | 5.6 |
| &nbsp;&nbsp;doors |  | 1.4 | 1.4 |
| &nbsp;&nbsp;life |  | 5.8 | 5.9 |
| &nbsp;&nbsp;minimap |  | 0.6 | 0.6 |
| &nbsp;&nbsp;osm |  | 0.2 | 0.2 |
| the viewer's build |  | 0.7 | 0.5 |

preparation by statement (h, over 0.4 s): `3771` _art_walls(b, shape, clean_, era_of, read_fronts 9.07; `3447` life, life_stats = streetlife.place(streetlife.l 1.69; `3087` for name in groundcover.ORDER: 1.52; `3071` open_ground = shapely.union_all([pavement, groun 1.20; `2878` blk = roofs.blocks(b) 0.95; `2879` shape = (blk.buffer(-roofs.D1, join_style="mitre 0.56; `3705` edge_rest = ([w_ for v in stair_at.values() for  0.55; `3410` built_all = shapely.union_all(b.geometry.values) 0.55; `3455` for o in life: 0.52; `3444` blockers = [g.buffer(0.25) for g in fu.geometry. 0.46; `3516` if door_list.FOOTING.exists(): 0.41

**The map** by itself (`make.map`, nothing changed; its steps; the viewer's build): 1.35 + 13.2 + 0.47 = 15.0 s. The
steps are life 5.8, doors 1.3, minimap 0.6 and viewpoints 0.3.

**The ranking**, summed over the eight edits (h and d in each arrondissement), with paris11's map run and viewer build:

| rank | piece | seconds over 8 edits | share |
|---|---|---|---|
| 1 | export: prepare | 159.4 | 30 % |
| 2 | step stairs | 74.5 | 14 % |
| 3 | the runner outside its steps | 71.1 | 13 % |
| 4 | step graffiti_rule | 48.3 | 9 % |
| 5 | step playgrounds | 43.0 | 8 % |
| 6 | step graffiti | 21.2 | 4 % |
| 7 | map: the runner outside its steps | 18.6 | 3 % |
| 8 | step life | 14.0 | 3 % |
| 9 | step parks | 12.3 | 2 % |
| 10 | export: parts | 11.7 | 2 % |
| 11 | map: step life | 11.7 | 2 % |
| 12 | map: step compose | 11.6 | 2 % |
| 13 | step shade | 9.4 | 2 % |
| 14 | step markets | 7.2 | 1 % |
| 15 | map: step doors | 2.8 | 1 % |
| 16 | step hours | 2.2 | 0 % |
| | all | 533.6 | |

Read with the tables:

- **The preparation** was the floor of every edit: 11 to 27.5 s, the same for L, h and d.
- **The stairways' step** (14 %) was the drawn ground, `terrain.ground`: 21 s in the 4th. It was made by the first step
  of the run to ask for it. The stairways, the playgrounds, the graffiti reports and the parks did all their work on
  every run, and wrote nothing when nothing had changed.
- **The runner outside the steps** was 8.7 to 9.1 s a run. Of that, 7.8 s was the plan, built twice (`plan.ensure`).
  In each plan, 3.9 s went to parsing the 128 landmark files in pure Python, only to read their `match` key.
- **The graffiti layer** redrew everything whenever its walls moved: 3 to 8.7 s.
- **After a one-cell change, the map** paid 23 s: compose 6, life 5.8, doors 1.4 and the runner's 9.

## What an edit needs, by kind

This table comes from the files each step read, as recorded in `interim/kept.json` (paris11 and paris4), and from the
rule by time's lists (`rebuild._made_from`). The export's part comes from its code. Only h and d were timed; the other
rows are read, not measured.

| edit | the file that changes | really needs | pays for without needing it |
|---|---|---|---|
| a building's height | `interim/buildings.gpkg` | the export: the building's part and its cell, and in the preparation the frame of buildings and the art walls (the walls' heights; 1.5 to 4 s after G3). After the export: the shade (one building's shadow; 2 to 3.6 s for the whole picture), the graffiti layer (the building's walls; 3 to 9 s for the whole layer), the street life (reads the cells; 0.2 to 4 s) | before the export, every step that reads `buildings.gpkg` for the footprints alone: the playgrounds (2 to 10 s), the parks (0.9 to 3.3), the artworks (0.3 to 0.5), the periods (0.2). A read is recorded by file, not by column. The rest of the preparation (in the 4th: the quays 4.1 s, the railway 3.1, the bridge decks 1.2, the spans 1.2; everywhere the ground cover, the open ground, the street life's inputs), all of it area-wide. The markets (read `cells/index.json` only for its `ground_model`; 0.3 to 2.9 s). For the map: life over the whole map (6 s) |
| a building's period | `interim/eras.json` (the periods step, from the dates) | the export: the building's part (its front's period) and the art walls (which read the period); the graffiti layer if a wall's period moves | as for a height, except the shade, which does not read periods |
| a façade choice | `interim/fronts.json` | the export: the building's part, and the art walls (which read the fronts); the graffiti layer if the walls moved | the whole preparation. No step before the export reads it |
| a landmark's hand file | `config/landmarks/<x>.yaml`, then `interim/landmarks.json` | the landmarks step (0.1 to 0.2 s); the export (the model's parts and cells); the shade (the model casts shade); the street life; the artworks (walls under a model) | the drawn ground (`terrain.ground`: 7 to 23 s) reads every landmark file, because a bridge's walk and spans shape it. Any landmark edit therefore makes it again, and with it the markets and the stairways, which stand on it. Only a bridge's edit needs this |
| a door | `config/doors.yaml` | the export: the door's parts, and the art walls, which give way to doors; the doors step; the graffiti layer when the door lands on a wall that carries works (7.2 s in the 10th) | the whole preparation (7 to 21 s); the markets and the street life when a cell's bytes change (2.8 + 0.7 s in the 11th) |
| a shop front | `config/shopfronts.yaml` | the export (the front in its cell); the shopfronts step | the whole preparation |
| a work on a wall | `config/graffiti.yaml`, `config/artworks.yaml` | the graffiti layer only (it is not in the export's sources) | the layer draws every wall again (3 to 9 s); one wall's works would do |
| a park's gate | `config/parks.yaml` | the parks step (1 to 3 s); the export (the gate in its cell, and collision.json); the path check, and through it the mini map, transit and viewpoints, which read `pathcheck.json` | the whole preparation |
| a shop's name or trade | `interim/shops.gpkg` (the shops step, from OpenStreetMap) | the opening hours (that shop's); the shopfronts step; the export (the sign) | the whole preparation; the hours of every shop |

For every kind, then, the largest cost paid without need is the same: the area-wide preparation. Next come, before
the export, the steps that read a whole file when they need one column of it, and, after the export, the steps that
redo the whole area for one wall or one cell.

## The gains

The gains are listed largest first. Each is its own commit on `phase0/the-wait`.

**G1: a step kept by what it read** (`pipeline/kept.py`, cac33e0).
- *What it does.* The runner watches 18 steps that depend only on their files: the periods, parks, playgrounds,
  hours, artworks, graffiti reports, stairways, path check, viewpoints, mini map, transit, markets, street life,
  quarters, doors, shop fronts, the graffiti layer and the shade.
- *What it records* (in `interim/kept.json`):
  - every file a step opened to read, with its digest, and every folder it listed;
  - every file it wrote (opened to write, renamed into place, or written by GDAL through geopandas);
  - the digest of its code (its module and every pipeline module it imports, with the libraries' versions);
  - the names of the files in config/ and in the area's interim/ and out/ (a file that appears or goes runs every
    kept step).
- *Cached loaders.* A loader that keeps what it made for the process (the OpenStreetMap bundle, the grid's ground,
  the drawn ground, the street names) is tapped. A later step that finds the loader already filled still gets
  recorded as reading the files the loader read.
- *When a step is left alone.* It does not run again while its code, those names, every file it read and every file
  it wrote are as they were. It is then reported as `kept: N file(s) read and M written as they were`, and `run.json`
  says `"kept": true`.
- *What is left out.* A step that reads the clock, the network or the environment is not kept: the review, the
  downloads, busyness (it reads the date). `KEPT_OFF=1` runs every step as before.
- *Effect.* Before the export: paris11 h 24.2 to 13.6 s, d 24.0 to 0.2 s. After the export: L 8.2 to 0.5 s, d 14.6 to 3.8 s.

**G2: the plan reads the landmarks' YAML with libyaml** (a3def6a).
- *What it does.* `plan._suggest` parses `config/landmarks/*.yaml` with `yaml.CSafeLoader` where it is there:
  3.9 s to 0.56 s, twice a run.
- *Safety.* Every YAML file of config/ gives the same value with both loaders (checked: 0 differ). The decision logic
  of the consent gate was not touched. The plan's file comes out the same in every state (only `disk_free` moves).
- *Effect.* With G5, the runner outside its steps went from 8.7 to 9.1 s down to 2.3 to 2.9 s.

**G3: two pieces of the preparation** (ad1e9b4).
- *The art walls.* They sampled the ground once for each foot of each edge, about 170,000 calls of one point each.
  They now gather every foot first and sample once, giving the same values in the same order.
- *The blocks of touching buildings* (`roofs.blocks`, 1 to 2.2 s). This is now a node in the store, keyed by the
  footprints' WKB: a height, a period or a door leaves it as it was.
- *Effect.* paris3's preparation 11.0 to 7.3 s; paris11's 20.6 to 14.5; the art walls 9.1 to 3.9 s in the 11th.

**G4: the record of a step's work, asked before the rule by time; the drawn ground from the store** (85021d9).
- *The record first.* The rule by time (`rebuild.refresh`) takes a step's output away when a file newer than it is
  listed among the step's sources. The steps after the export list the cells' index, which moves with every cell,
  whether they read the index or not. So the shade ran after a door, though it reads the buildings, the landmarks and
  the ground, never the cells. Now, when a step's record comes from a run that did its work (it wrote its files), the
  runner asks that record first. A record of a run that only found its output standing says nothing about what the
  work reads, and is asked only after the rule, as in G1.
- *The ground.* With the stairways kept, the drawn ground was made by the next step to ask for it: the markets, 25 s
  in the 4th. For an arrondissement, the runner now gives every step the ground through the export's own node
  (`prepare.ground_for_the_run`), made from the same files.
  - On a hit, the node's files are put to the watched step (`kept.saw`). The step therefore records them, though it
    opened none.
  - `core.reach` looks through the wrappers, so the cells' fingerprints do not change.
- *Effect.* paris4 h: the markets took 24 to 25 s with G1 to G3 alone (`proof_new`, two copies running at once, so
  only roughly comparable) and 1.9 s with G4 (`after2`). The shade is kept after a door in all four.

**G5: the kept steps' code digest parses each module once a run** (0de4359): 1.5 s to 0.36 s a run, with the same
digests (checked for the 18 steps).

### The proof: every file the same

- *The runs.* `c_tools/proof.sh` ran on the two copies. The default path had every gain (G1 to G4; G5 changes no
  digest). The switch ran with every step (`OLD_EXPORT=1 KEPT_OFF=1`). For each arrondissement the series was: a run;
  the edit h, run; taken back, run; the edit d, run; taken back, run. For paris11 the map's run came after each edit
  and each taking-back.
- *What was compared.* After each run, every file of the area's out/ and interim/ (and the map's) was hashed:
  21 states, 445 to 1,091 files each. `snap2.py` takes the times out of the digest of the files that carry one:
  issues.json as a set, the layer's `seconds`, `_made_from.json`'s `at`, and ground_classes.gpkg's rows (its class
  and geometry, not its date). See `c_logs/proof_new4`, `proof_old3` and `pcmp.py`.
- *Result.* No output file differs. What differs is listed here:
  - the runner's bookkeeping (run.json, refresh.json, report.json, plan.json's `disk_free`, kept.json);
  - `out/sides/_made_from.json`: the switch's own record;
  - `interim/buildings.gpkg` in the h states, written by the edit tool (GeoPackage keeps the time it was written);
  - issues.json, in the events that say why the export ran. These name the files found newer, and depend on when
    each copy's files were last written, as does the open alarm `out_written_elsewhere` (below, under what was found
    on the way);
  - in the first state of the 10th, the graffiti layer's write counts (`layer.made`, `_made_from.changed`): the
    default path kept the layer, with the counts of the run that made it, while the switch ran it and counted 0
    files written. The placements, the walls and the cells are the same.
- *Earlier proofs.* G1 to G3 alone were proved the same way (`proof_new` against `proof_old`), with the same result.
  Both copies end, taken back, the same as the baseline copy's files (`proof_c0base.json`), apart from the
  bookkeeping and the dates.
- *The audit.* `AREA=paris11 uv run python -m pipeline.make.cells --audit` and the same for paris4
  (`c_logs/audit/`) made every part again and compared: nothing moved.

## Where the wait goes, after

**paris3** (seconds, median of 3; L = `pipeline.export` then the steps after it; h = a height; d = a door)

| | L | h | d |
|---|---|---|---|
| **wait, edit saved to the files right** | 11.3 | 22.7 | 12.0 |
| the three runs | 11.2 / 11.3 / 11.3 | 22.5 / 22.7 / 23.0 | 12.0 / 12.0 / 12.0 |
| the runner outside its steps (Python, imports, the plan twice, the report) | 1.9 | 2.3 | 2.3 |
| steps before the export | 0.0 | 3.6 | 0.2 |
| &nbsp;&nbsp;eras |  | 0.2 | 0.0 |
| &nbsp;&nbsp;parks |  | 0.9 | 0.1 |
| &nbsp;&nbsp;playgrounds |  | 2.1 | 0.0 |
| &nbsp;&nbsp;artworks |  | 0.3 | 0.0 |
| the export | 9.0 | 9.1 | 9.1 |
| &nbsp;&nbsp;preparation | 7.3 | 7.3 | 7.3 |
| &nbsp;&nbsp;check and make the parts | 0.9 | 0.9 | 0.9 |
| &nbsp;&nbsp;publish | 0.1 | 0.1 | 0.1 |
| &nbsp;&nbsp;gate | 0.2 | 0.2 | 0.2 |
| steps after the export | 0.3 | 7.7 | 0.4 |
| &nbsp;&nbsp;markets | 0.2 | 0.3 | 0.0 |
| &nbsp;&nbsp;life | 0.0 | 2.2 | 0.0 |
| &nbsp;&nbsp;doors | 0.0 | 0.0 | 0.3 |
| &nbsp;&nbsp;graffiti_rule | 0.0 | 3.0 | 0.0 |
| &nbsp;&nbsp;shade | 0.0 | 2.1 | 0.0 |

preparation by statement (h, over 0.4 s): `3793` _art_walls(b, shape, clean_, era_of, read_fronts 1.57; `3469` life, life_stats = streetlife.place(streetlife.l 0.79; `3109` for name in groundcover.ORDER: 0.52; `3093` open_ground = shapely.union_all([pavement, groun 0.45

**paris4** (seconds, median of 3; L = `pipeline.export` then the steps after it; h = a height; d = a door)

| | L | h | d |
|---|---|---|---|
| **wait, edit saved to the files right** | 25.8 | 45.5 | 26.8 |
| the three runs | 25.7 / 25.8 / 25.8 | 45.4 / 45.5 / 45.6 | 26.7 / 26.8 / 26.8 |
| the runner outside its steps (Python, imports, the plan twice, the report) | 2.1 | 2.5 | 2.5 |
| steps before the export | 0.0 | 6.2 | 0.4 |
| &nbsp;&nbsp;eras |  | 0.2 | 0.0 |
| &nbsp;&nbsp;parks |  | 1.7 | 0.1 |
| &nbsp;&nbsp;playgrounds |  | 3.6 | 0.0 |
| &nbsp;&nbsp;landmarks |  | 0.2 | 0.2 |
| &nbsp;&nbsp;artworks |  | 0.4 | 0.0 |
| the export | 23.2 | 23.2 | 23.3 |
| &nbsp;&nbsp;preparation | 21.2 | 21.1 | 21.2 |
| &nbsp;&nbsp;check and make the parts | 1.1 | 1.1 | 1.1 |
| &nbsp;&nbsp;publish | 0.1 | 0.1 | 0.1 |
| &nbsp;&nbsp;gate | 0.2 | 0.2 | 0.2 |
| steps after the export | 0.4 | 13.6 | 0.5 |
| &nbsp;&nbsp;markets | 0.2 | 1.8 | 0.0 |
| &nbsp;&nbsp;life | 0.0 | 3.7 | 0.0 |
| &nbsp;&nbsp;doors | 0.0 | 0.0 | 0.3 |
| &nbsp;&nbsp;graffiti_rule | 0.0 | 5.0 | 0.0 |
| &nbsp;&nbsp;shade | 0.0 | 2.9 | 0.0 |

preparation by statement (h, over 0.4 s): `3210` if not quays.is_empty: 4.15; `3142` if rw["tracks"]: 3.06; `3793` _art_walls(b, shape, clean_, era_of, read_fronts 1.50; `3387` if not bridge_decks.is_empty: 1.18; `3718` for lm in spans: 1.15; `3469` life, life_stats = streetlife.place(streetlife.l 0.97; `3466` blockers = [g.buffer(0.25) for g in fu.geometry. 0.69; `3730` _, _, bare_ = edges.audit(*edge_args, bank_parap 0.63; `3746` edge_figures, edge_found, _ = edges.audit(*edge_ 0.62; `3679` for rings_ in [*(landmarks.lit_rings(lm) for lm  0.61; `3109` for name in groundcover.ORDER: 0.56; `3750` if book_rows: 0.52; `3093` open_ground = shapely.union_all([pavement, groun 0.47; `2877` for lm in landmarks.load(): 0.43

**paris10** (seconds, median of 3; L = `pipeline.export` then the steps after it; h = a height; d = a door)

| | L | h | d |
|---|---|---|---|
| **wait, edit saved to the files right** | 20.7 | 35.9 | 28.2 |
| the three runs | 20.7 / 20.6 / 20.7 | 35.9 / 35.9 / 35.8 | 28.2 / 28.2 / 28.3 |
| the runner outside its steps (Python, imports, the plan twice, the report) | 2.4 | 2.9 | 2.7 |
| steps before the export | 0.0 | 7.7 | 0.3 |
| &nbsp;&nbsp;eras |  | 0.2 | 0.0 |
| &nbsp;&nbsp;parks |  | 1.3 | 0.1 |
| &nbsp;&nbsp;playgrounds |  | 6.0 | 0.0 |
| the export | 17.7 | 17.6 | 17.6 |
| &nbsp;&nbsp;preparation | 14.5 | 14.4 | 14.4 |
| &nbsp;&nbsp;check and make the parts | 2.0 | 2.0 | 2.0 |
| &nbsp;&nbsp;publish | 0.2 | 0.2 | 0.1 |
| &nbsp;&nbsp;gate | 0.2 | 0.2 | 0.2 |
| steps after the export | 0.6 | 7.7 | 7.5 |
| &nbsp;&nbsp;minimap | 0.3 | 0.3 | 0.3 |
| &nbsp;&nbsp;markets | 0.2 | 0.0 | 0.0 |
| &nbsp;&nbsp;graffiti_rule | 0.0 | 7.3 | 7.0 |

preparation by statement (h, over 0.4 s): `3793` _art_walls(b, shape, clean_, era_of, read_fronts 2.58; `3469` life, life_stats = streetlife.place(streetlife.l 1.31; `3142` if rw["tracks"]: 1.06; `3109` for name in groundcover.ORDER: 1.04; `3093` open_ground = shapely.union_all([pavement, groun 0.85; `3538` if door_list.FOOTING.exists(): 0.77; `3466` blockers = [g.buffer(0.25) for g in fu.geometry. 0.77; `2901` shape = (blk.buffer(-roofs.D1, join_style="mitre 0.65; `3477` for o in life: 0.44; `3387` if not bridge_decks.is_empty: 0.40

**paris11** (seconds, median of 3; L = `pipeline.export` then the steps after it; h = a height; d = a door)

| | L | h | d |
|---|---|---|---|
| **wait, edit saved to the files right** | 20.2 | 49.4 | 24.1 |
| the three runs | 20.3 / 20.2 / 20.2 | 49.5 / 49.4 / 49.4 | 24.1 / 24.1 / 24.1 |
| the runner outside its steps (Python, imports, the plan twice, the report) | 2.2 | 2.5 | 2.5 |
| steps before the export | 0.0 | 13.6 | 0.2 |
| &nbsp;&nbsp;eras |  | 0.3 | 0.0 |
| &nbsp;&nbsp;parks |  | 3.3 | 0.2 |
| &nbsp;&nbsp;playgrounds |  | 9.9 | 0.0 |
| the export | 17.5 | 17.7 | 17.5 |
| &nbsp;&nbsp;preparation | 14.5 | 14.5 | 14.5 |
| &nbsp;&nbsp;check and make the parts | 1.7 | 1.9 | 1.7 |
| &nbsp;&nbsp;publish | 0.2 | 0.2 | 0.2 |
| &nbsp;&nbsp;gate | 0.2 | 0.2 | 0.2 |
| steps after the export | 0.5 | 15.6 | 3.8 |
| &nbsp;&nbsp;minimap | 0.2 | 0.2 | 0.2 |
| &nbsp;&nbsp;markets | 0.2 | 2.7 | 2.7 |
| &nbsp;&nbsp;life | 0.0 | 0.6 | 0.6 |
| &nbsp;&nbsp;doors | 0.0 | 0.0 | 0.2 |
| &nbsp;&nbsp;graffiti_rule | 0.0 | 8.6 | 0.0 |
| &nbsp;&nbsp;shade | 0.0 | 3.4 | 0.0 |
| the map's run after it |  | 15.7 | 16.9 |
| &nbsp;&nbsp;compose |  | 6.0 | 5.6 |
| &nbsp;&nbsp;doors |  | 0.0 | 1.5 |
| &nbsp;&nbsp;life |  | 6.1 | 6.1 |
| &nbsp;&nbsp;minimap |  | 0.8 | 0.7 |
| &nbsp;&nbsp;osm |  | 0.2 | 0.2 |
| the viewer's build |  | 0.5 | 0.5 |

preparation by statement (h, over 0.4 s): `3793` _art_walls(b, shape, clean_, era_of, read_fronts 3.89; `3469` life, life_stats = streetlife.place(streetlife.l 1.67; `3109` for name in groundcover.ORDER: 1.52; `3093` open_ground = shapely.union_all([pavement, groun 1.20; `2901` shape = (blk.buffer(-roofs.D1, join_style="mitre 0.56; `3727` edge_rest = ([w_ for v in stair_at.values() for  0.55; `3432` built_all = shapely.union_all(b.geometry.values) 0.55; `3477` for o in life: 0.51; `3466` blockers = [g.buffer(0.25) for g in fu.geometry. 0.49; `3538` if door_list.FOOTING.exists(): 0.41

**The map** by itself: 1.35 + 2.97 + 0.47 = 4.8 s (the mini map 0.9; the street life kept).

| rank | piece | seconds over 8 edits | share |
|---|---|---|---|
| 1 | export: prepare | 114.8 | 42 % |
| 2 | step graffiti_rule | 30.9 | 11 % |
| 3 | step playgrounds | 21.6 | 8 % |
| 4 | the runner outside its steps | 20.3 | 7 % |
| 5 | map: step life | 12.2 | 4 % |
| 6 | export: parts | 11.8 | 4 % |
| 7 | map: step compose | 11.6 | 4 % |
| 8 | step shade | 8.4 | 3 % |
| 9 | step parks | 7.7 | 3 % |
| 10 | step markets | 7.5 | 3 % |
| 11 | step life | 7.1 | 3 % |
| 12 | map: the runner outside its steps | 5.2 | 2 % |
| 13 | map: step doors | 1.5 | 1 % |
| 14 | map: step minimap | 1.5 | 1 % |
| 15 | step minimap | 1.4 | 1 % |
| 16 | export: gate | 1.3 | 0 % |
| | all | 271.8 | |

## The warm process

- *The prototype* (`c_tools/warmproto.py`). One process imported the pipeline once (0.43 s) and made paris11's
  export five times: with nothing changed, then with the edit h made and taken back twice by another process. It took
  17.97, 18.10, 17.99, 18.18 and 18.43 s, with the preparation at 14.8 to 15.4 s each time, the same as in a fresh
  process (14.5 s).
- *Why warmth alone gives nothing.* The preparation is one function (`export.run_whole` up to the cells). It reads
  its files and computes everything each time it is called. The four nodes already keep their slow pieces across
  processes, and Python's start and imports are under a second.
- *What a warm process would need.* The preparation itself cut into nodes, each kept in memory and in the store under
  the digests of what it reads. This redesigns a present step, the export's preparation, so it is where this phase
  stops. An estimate from the breakdown of h:
  - in the 11th, a height edit needs the frame of buildings and the art walls (3.9 s), the parts (1.7 s), the publish
    and the gate (0.4 s) and the export's end (1 to 3 s): 7 to 9 s against 17.6. With the art walls made by building,
    so that only the changed building's walls are redone, 4 to 5 s;
  - a door edit needs the door list and the wall edges (about 1 s), then the parts and the end: about 4 s against
    17.5.
  - In the 4th the quays, the railway and the bridges (9.6 s) are needed by neither edit.
- *How it would know its memory is stale.*
  1. Each node's key holds the digests of the files it opened, recorded as `prepare.Opened` and `kept.Watch` do now
     (a digest taken again only when the size or the time moved), and the digests of the nodes it is made from.
  2. It watches config/, the area's interim/ and data/raw/areas/<a> (FSEvents, or `stat` every half second). On a
     change it re-checks only the nodes that read the changed file.
  3. At every request it compares the code digest (the gate's `code_print`, with the libraries' versions). If the
     code has moved, the process ends and a new one starts.
  4. `AREA`, `OLD_EXPORT` and `MAKE_NODES` are fixed when it starts.
- *Its blind spot.* This is the blind spot of the kept steps: a value held in a module's cache and not re-read from a
  file (`terrain._GROUND`, `osm.bundle`), which is why those loaders are tapped.

## Before and after: seconds from an edit saved to the viewer's files right

Median of 3, warm. An arrondissement's figure is its run. The map's is paris11's edit, then the map's run, then the
viewer's build.

| | L before | L after | h before | h after | d before | d after |
|---|---|---|---|---|---|---|
| paris3 | 23.0 | 11.3 | 36.6 | 22.7 | 34.6 | 12.0 |
| paris4 | 43.5 | 25.8 | 80.8 | 45.5 | 77.0 | 26.8 |
| paris10 | 37.1 | 20.7 | 60.0 | 35.9 | 60.1 | 28.2 |
| paris11 | 37.5 | 20.2 | 71.5 | 49.4 | 71.4 | 24.1 |
| the map (paris11's edit + map + viewer) | 15.0 | 4.8 | 95.7 (71.5 + 23.5 + 0.7) | 65.6 (49.4 + 15.7 + 0.5) | 95.0 (71.4 + 23.1 + 0.5) | 41.5 (24.1 + 16.9 + 0.5) |

For the map, L is `make.map` with nothing changed, its steps and the viewer's build.

- *The first run after a change of code* runs every kept step whose code moved, once. It costs about what "before"
  did, and records what the next run needs.
- *The edit h in the 11th* is still 49 s: the preparation 14.5, the playgrounds 10.1, the graffiti layer 8.8, the
  shade 3.6, the parks 3.3 and the markets 2.8.

## What is still open, and what the next gain would take

1. **The preparation (42 % of what remains)**: 7.3 to 21 s for every edit. This needs the export's preparation cut
   into nodes (the warm process, above), a present step redesigned. It would give 8 to 13 s on an h edit and 13 to
   17 s on a d edit in the 11th, and the same again in a warm process.
2. **The graffiti layer (11 %)** redraws the whole layer when one wall moves. It would be local if it drew only the
   walls whose record changed and kept the other cells' files. That is within the layer, but changes how it keeps its
   record (`PLACE_VERSION`). It would give 3 to 8 s on an h edit.
3. **The playgrounds and the parks (11 %)** read `buildings.gpkg` for the footprints alone. A record by column, or an
   interim file of footprints, would keep them through a height. That is a new interim record (phase 0b's ground). It
   would give 3 to 13 s on an h edit.
4. **The map after a one-cell change (16 s)**: compose 5.6 to 6 s (it checks every part's store), the street life over
   the whole map 6 s, doors 1.5 s.
5. **The markets** read `cells/index.json` for one key (`ground_model`) and therefore run whenever a cell changes
   (2.8 s in the 11th). Reading that key from the area's config would keep them, but changes the step.

## Found on the way

- **The alarm `out_written_elsewhere` is raised where nothing was written elsewhere.** `out_stamp` counts the names in
  out/cells, and the runner removes `out/cells/index.json` before an export whose sources are newer. The stamp
  therefore differs whenever the runner ran the export, and when the export writes a cell it says "N cell file(s) of
  out/ were not the store's". This was already so before phase 0c (the baseline's h logs say it). Not fixed: it is
  the gate's matter.
- **The graffiti layer's statistics depend on history**: `layer.made` and `_made_from.changed` count the files written
  by that run. Kept, the layer keeps the counts of the run that made it.
- **The drawn ground was made by whichever step asked first** (the stairways before the export). A step that is kept,
  or skipped, moved its cost to the next one. G4 ends that for the arrondissements; the map has no such step.

## What a writer must correct

AGENTS.md:
- Step 5, "Each step skips work already on disk". Now a step that depends only on its files is left as it is when
  nothing it read, wrote or runs by changed. The run says `kept: N file(s) read and M written as they were`.
  `KEPT_OFF=1` runs every step. Removing a step's entry from `data/areas/<a>/interim/kept.json` runs that one step.
- "Changing the pipeline". A new step that reads the clock, the network or the environment must not be put in
  `kept.KEPT`. A new loader that keeps what it made for the process must be tapped in `kept.install`.
- `pipeline.run --skip a,b`: every step but those. `MAKE_TIMING=1`: the preparation's seconds by statement, in
  `data/store/<a>/last_build.json`.
- The two 0a fixes:
  - every file a build writes is written beside itself and moved into place;
  - every `pipeline.make` command names its area and refuses the wrong kind: variants, cells, capture, shade_local and
    the exam edits need an arrondissement, and `make.map` needs a map.

docs/PIPELINE.md:
- The runner. Each step goes through three checks in turn: the record of its work (kept.json), then the rule by time
  (`rebuild.refresh`, by content for the steps after the export), then the record again.
- For an arrondissement, every step takes the drawn ground from the export's node.
- `run.json`'s `kept`.
- The list of environment switches: `KEPT_OFF`, `MAKE_TIMING`.

The README needs no change: nothing the picture shows moved.

## What went wrong, and what was not done

- *Two proof series ran without the switch.* The argument that picks the switch was read from the wrong place, so
  those series were the default path on both copies. They were found in the logs ("kept:" lines, no "OLD_EXPORT"
  line), thrown away and run again (`proof_old`, `proof_old3`).
- *The warm process* was prototyped only to measure what warmth alone buys (nothing). The preparation was not cut into
  nodes.
- *Timings.* None of the gains was timed cold. The edit kinds other than h and d were mapped from the read sets, not
  timed.
- *Nothing was made local after the export:* not the graffiti layer, the shade, the street life or the map's steps.
- *Untouched, as asked:* AGENTS.md, docs/PIPELINE.md, the README, docs/plan/ and docs/architecture/.
- No push, no merge into main, nothing under data/ committed, the main checkout and its data untouched.

## The commands, to check the figures in the main checkout

First set the dead proxy, a port and the timing:
`export HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 NO_PROXY= no_proxy= PORT=4441 MAKE_TIMING=1`.
The exam edits write `interim/buildings.gpkg` and `config/doors.yaml` (a tracked file) until they are taken back, and
keep their backups in data/exams/edits.

| command | what it shows | here |
|---|---|---|
| `for a in paris3 paris4 paris10 paris11 paris; do uv run python -m pipeline.run --area $a --skip review; done` | the first run after the new code: every kept step runs once | as before |
| `time uv run python -m pipeline.run --area paris11 --skip review` | nothing changed | 4 s |
| `AREA=paris11 uv run python -m pipeline.make.exams.edits apply h`, then `time uv run python -m pipeline.run --area paris11 --skip review`, then `... revert h` and the run again | a height | 49 s (before 71.5) |
| the same with `d` | a door | 24 s (before 71.4) |
| after the edit's run: `time uv run python -m pipeline.run --area paris --skip review; (cd web && time AREA=paris npx vite build --outDir dist-wait)` | the map after a one-cell change | 16 + 0.5 s (before 23.5 + 0.7) |
| `KEPT_OFF=1` before any of these | every step run, as before the kept steps | |
| `AREA=paris11 uv run python -m pipeline.make.cells --audit` | every part made again and compared | nothing moved, about 150 s |

## Phase 0c, second round

The coordinator checked phase 0c and found four faults. Its figures held. Two faults sat under phase 0a and stage 2 on
main; they are fixed on the branch `phase0/fixes-ground`, and `phase0/the-wait` is rebased on it. The standing exam
written for the fourth found three more faults. Those are fixed as well. Logs: scratchpad `c_logs/r2/` (the fixes
of the ground), `c_logs/r2b/` (the rest, with `exam_g2.out` and `exam_g2_logs/` for the final exam) and
`c_logs/r2_measure2/` (the table of the wait).

### The faults, their causes and their fixes

**1. The stored ground was never made again (phase 0a, on main).** `terrain.ground.json` in every store held one
trace with `"files": []`. `all([])` is true, so that trace answered for ever. Under `pipeline.run` the stairways
fill `terrain._GROUND` before the export. The node then found the value in memory, opened no file, and kept a trace
that named none.
*Fix* (`phase0/fixes-ground`, d744d66):
- A node's trace carries a version (2). Traces of version 1, which is everything made before, no longer answer.
- Before a node is made, every loader of the pipeline that keeps what it read is emptied. These loaders are listed
  in the new `pipeline/caches.py` (KNOWN).
- A node that reads files and opens none raises `NodeError`.
- While a cache that nobody has classed holds something (`caches.held`), the value is made but no trace is kept.
- A node that reads no file by design (the street life, the blocks) says so (`reads=False`).

**2. A node's key held no code (stage 2, on main).** It was reproduced with `AXIS_R` 2.5 → 3.0 in `terrain.py`:
"0 part(s) made", with the ground taken from the store (`c_logs/r2/f2_repro.log`).
*Fix* (1b8f739): the key holds what the node runs, through `core.reach` as a rule's key does, and the digest of the
area's config. Lru caches of pipeline functions are followed (`through_caches`). A module imported inside a body is
imported before the print is taken, so the key does not depend on what the process happened to import first
(the-wait, 5d54d44).

**3. What was read before a step started was in no record (0c).**
- a. The area's config is read at import.
- b. The export's import filled the OpenStreetMap bundle before the loaders were tapped.
- c. The steps that take the ground were not known to list its files.
- d. The code print did not follow `pipeline/make/` or `importlib.import_module`.

*Fix* (a03130a):
- `kept.start()` is the first thing the runner does. It comes before any other module of the pipeline is imported.
- `start()` taps every loader of `caches.KNOWN`. A loader found full at that point is an error. It then imports
  the kept steps' modules under the watch.
- What is read outside any step, and outside the runner's own reading (`kept.aside`: the plan, the check of the
  outline), is counted for every kept step. In every arrondissement this set holds the area's config alone. The
  128 landmark files read by the plan are not in it.
- A tap keeps, for its loader, what it read, whatever the loader was asked.
- At the end of a run, a cache of a pipeline module that holds something and is neither tapped nor classed is an
  open fault of the run (`cache_untapped`). The first run listed five such caches, all now classed:
  - `graffiti_rule._EDGES` and `_STROKE` are tables written out in the source. A non-empty display at a module's
    head counts as a constant.
  - `kept._OUT` and `kept._SKIP` are the watch's own state.
  - `make.rules._C` is the export's preparation indexed for the parts.

  None has been found since, in the four arrondissements or the map.
- The code print follows packages, absolute imports and `import_module` with a constant name. Code is no longer
  counted as a read.

For 3c, see "Found by the exam" B below.

**4. Nothing could catch a step wrongly kept.**
*Fix* (f571f06):
- `KEPT_AUDIT=1` (or `pipeline.run --audit`) runs every step that would be kept, and makes it do its work. First the
  files it is on record as writing, and those that make it give back what stands, are moved aside. Every file of
  out/ and interim/ that the run changed, made, took away or did not make again is then compared with what the kept
  step had left, using an APFS clone taken before. A difference is an open fault (`kept_wrongly`) naming the step
  and the file, and the run exits 1.
- `cells --audit` also makes every node of the preparation afresh, with its caches emptied and nothing from the
  store. It compares the result with what the call was given, pickled at the call: the export changes the street
  life's list after the call.
- `pipeline/make/exams/kept.py` is the standing exam (the coordinator's `all.sh`, cleaned). `edits.py` gains the
  edits it uses: bundles, volume, quay, const and osmpark. It now puts files back by writing a new file into place,
  never in place. osmpark refuses a file that has more than one link.

**Smaller items.**
- `out_written_elsewhere` is no longer raised when nothing was written elsewhere (7a1d97f). The stamp of out/ held
  the cells' index, which the runner takes away. A gate written before this fix fails once: the next export checks
  every cell and makes nothing.
- The graffiti layer's seconds and its count of files made moved from `out/graffiti_placed.json` to its statistics
  (471269a). The viewer does not read that file. The report reads the statistics' kinds, triangles and spots only.

### Found by the exam

The first full exam (`exam_e1.out`) found nine differences. The second (`exam_f1.out`) found five. Both had two
causes.

**A. A step that gives back what stands was left to the rule by time.** The path check, the shade, the métro, the
markets and the quarters give back their output when it exists. The rule by time (`rebuild._made_from`) watches a
few of their sources: the collision map and the cells' index. After the park's name was changed in the OpenStreetMap
bundle, and after edit 7, the path check ran but gave back its old file. The runner with every step run
(`KEPT_OFF=1`, the runner's logic before the kept steps) gave the same old file (`c_logs/r2b/stale/`: the park's old
name stayed in out/pathcheck.json).
*Fix* (be526c4): a kept step whose record does not hold has those files taken away first (`kept.take_away`; the
quarters too, which nothing watched). It then works, and its record says what its work reads. The rule by time is
left to the steps that are not kept. The exam's runs with every step run take the same files away (05c04ab).

**B. Only the first step to take the drawn ground listed its files.** The runner's ground copied the tapped ground's
mark with `functools.wraps`, so `kept.tap` took it for tapped and left it alone. The shade was kept after edit 7.
*Fix* (1e2dcd5): the runner's ground is tapped itself. Now the stairways, the markets and the shade all list the LiDAR
ground model, the railway, the water, the quays' hand file and OpenStreetMap.

Fix A made two costs appear:
- `out/ground_classes.gpkg` holds the time it was written, so every export that looked made four kept steps work
  again. It is now written only when its classes change (5687209). This took the steps after an export that looked
  from 14 s to 1.9 s in the 11th.
- The path check and the markets read the cells' index, which moves with every cell. On the map that cost 48 s for
  the path check. They are now put to the keys they use (`kept.read_json_keys`: the start and the decks; the ground
  model) (b54ae2d).

### The tests

**The fixes of the ground** (`c_logs/r2/`, a copy):
- The first export made the ground with 10 files. The second found it. The store held `[('2', 10), ('1', 0)]`.
- `AXIS_R` 3.0 before fix 2: 0 parts made. After it, in the exam: see "const" below.
- Edit 7 through the runner: the ground was made again and 34 parts were made, the coordinator's figure
  (`fg_run7.log`).

**The exam** (`uv run python -m pipeline.make.exams.kept <copy> --switch <copy> --fresh-store --fault`; final run
`exam_g2.out`, code as committed, 0 faults, 1 h 2 min). It used two copies of the data, both APFS clones: the
default one and the switch's. Both stores were emptied and then built by `pipeline.run`:

| | the 11th | the 4th |
|---|---|---|
| first build | 100.6 s | 94.9 s |
| nothing changed | 3.0 s | 3.1 s |
| against the switch's copy | 0 files apart | 0 files apart |
| audit | 18 steps, 0 differences | 18 steps, 0 differences |

Every trace of the ground lists its files: 10 in the 11th, 143 in the 4th. Every trace of the zebras lists 3. The
street life and the blocks read none, by design. This held after every edit.

For each edit, the default run is compared with the audit's, with every step run with the nodes off (the export
made to look first: `MAKE_NODES=0 python -m pipeline.export`), and with the switch (G). The edit taken back is
compared with the baseline. "Files changed" are what the edit changed; 0 is the number of other files apart in
each comparison (less the runner's bookkeeping and the files that carry a run's time):

| edit | where | files changed | default run | audit | every step, nodes off | the switch | taken back |
|---|---|---|---|---|---|---|---|
| h (a height) | 11th | 6 | 46.9 s | 0 | 0 | | 0 |
| d (a door) | 11th | 8 | 21.1 s | 0 | 0 | | 0 |
| 6 (the title) | 11th | 2 | 77.6 s | 0 | 0 | | 0 |
| 10a (the Cirque's lantern) | 11th | 6 | 31.2 s | 0 | 0 | | 0 |
| 11 (a park's gate) | 11th | 10 | 41.7 s | 0 | 0 | | 0 |
| graffiti volume 1.0 → 0.8 | 11th | 107 | 19.3 s | 0 | 0 | | 0 |
| `bundles: [art]` → `[]` | 11th | 1 | 77.4 s | 0 | 0 | | 0 |
| the OpenStreetMap park's name | 11th | 5 | 59.4 s | 0 | 0 | | 0 |
| 7 (the ground +0.5 m) (G) | 11th | 18 | 46.9 s | 0 | 0 | 0 | 0 |
| a quay's level +0.1 m (G) | 4th | 20 | 73.5 s | 0 | 0 | 0 | 0 |
| `AXIS_R` 2.5 → 3.0 (G) | 11th | 34 | 75.0 s (143 parts made) | 0 | 0 | 0 | 0 (1084 parts found in older traces) |

The OpenStreetMap edit was made in the copy's own file: one link, inode 9688905 against the main checkout's
4778777. The file was put back and compared byte for byte with the source copy. The main checkout's file still has
its digest `67c844d5…` (`inodes_g2.txt`).

**A fault made on purpose.** `config/graffiti.yaml` was taken out of the graffiti layer's record by hand, and the
volume was changed. The layer was kept (wrongly). The audit then found it: 109 files differ, the run exits 1. The
edit taken back gives the baseline.

**`cells --audit` on the 11th** (g2, after the exam): no part moved. All four nodes came out the same when made
afresh: roofs.blocks, terrain.ground, kerbs.zebra and streetlife.place. An earlier run found the street life
"different" because the export changes its list after the call. The audit now keeps what the call was given.

**The other arrondissements and the map** (`g2after/`): KEPT_AUDIT on the 3rd, the 10th and the map found no
difference. No cache was left untapped.

### The wait, again

The second measurement was taken in copy g2 after the exam (`c_logs/r2_measure2/`, `c_tools/measure2.sh`). Each
figure is the median of 3, warm, on an idle machine (load 1.3 to 2.6).
- **N**, a plain run with nothing changed, is the second of two runs in a row. The first (N0, 12 to 27 s) follows
  the previous arrondissement's door being taken back, which rewrites doors.yaml. That is the export checking its
  cells by time.
- **L** is the export made to look, then the steps after it.
- An arrondissement's h or d is its run.
- The map's h or d is paris11's edit, then the map's run, then the viewer's build.

| | N | L before 0c | L first round | L now | h before | h first round | h now | d before | d first round | d now |
|---|---|---|---|---|---|---|---|---|---|---|
| paris3 | 2.7 | 23.0 | 11.3 | 11.4 (9.7 + 1.7) | 36.6 | 22.7 | 22.4 | 34.6 | 12.0 | 12.1 |
| paris4 | 3.1 | 43.5 | 25.8 | 25.9 (24.1 + 1.8) | 80.8 | 45.5 | 44.0 | 77.0 | 26.8 | 26.7 |
| paris10 | 3.4 | 37.1 | 20.7 | 20.5 (18.5 + 2.1) | 60.0 | 35.9 | 39.4 | 60.1 | 28.2 | 28.1 |
| paris11 | 3.0 | 37.5 | 20.2 | 20.1 (18.2 + 1.9) | 71.5 | 49.4 | 46.6 | 71.4 | 24.1 | 21.3 |
| the map | 3.2 | 15.0 | 4.8 | 4.9 (1.4 + 3.1 + 0.5) | 95.7 | 65.6 | 58.9 (46.6 + 11.4 + 0.9) | 95.0 | 41.5 | 34.1 (21.3 + 12.4 + 0.5) |

The coordinator measured N at 2.6 to 3.2 s an arrondissement and 3.0 s for the map. Here it is 2.7 to 3.4 s and
3.2 s.

Against the first round:
- **h in the 10th is 3.5 s slower**, because the shade now works on a height: 3.4 s. It reads the buildings'
  heights, and before this round it was given back by the rule by time, with an old picture.
- **h and d in the 11th are faster**, by 2.8 s each.
- **The map after one cell is faster** (11.4 to 12.4 s against 15.7 to 16.9 s). The map's steps are kept more often,
  and the path check is put to the keys it reads.
- Every other figure is within 0.4 s.

### What a writer must correct

AGENTS.md:
- Step 5, as corrected after the first round. In addition: a kept step whose record does not hold has the files that
  would make it give back taken away, and then works. The run says "`<step>`: made again (`<why>`): `<files>` taken
  away first". `KEPT_AUDIT=1` (or `pipeline.run --audit`) runs every kept step all the same and compares its files.
  A difference is an open fault, and the run exits 1.
- "Changing the pipeline":
  - A new module cache that keeps what it read goes into `pipeline/caches.py`: in KNOWN with the function that fills
    it, or in NOT_FROM_FILES with the reason. The runner reports one that is in neither.
  - A step that reads only some keys of a file that changes often can read it with `kept.read_json_keys`, and must
    then use no other key.
  - The standing exam of the kept steps is `pipeline/make/exams/kept.py`, run on copies, never on a checkout.
- `cells --audit` also makes every node afresh and compares it.

docs/PIPELINE.md:
- The runner. A kept step goes through its record only. The rule by time is for the steps that are not kept.
- What the runner reads before the steps is counted for every kept step (the area's config).
- Nodes. Their key holds their code and the area's config. A trace lists the files the node opened, and one that
  lists none does not exist.
- The environment switches: `KEPT_AUDIT`.

The README needs no change.

### What is still open

- **An edit to the area's config makes every kept step work**, because the config is read at import and counted
  for all of them: 77 s in the 11th for the title. Taking the config's keys through a tap, as `read_json_keys` does
  for a file, would keep the steps that read no changed key.
- **A file that appears or goes in config/, interim/ or out/ (one level down) makes every kept step work**, through
  the record's list of names. The graffiti volume taken back (fewer art files) shows it. A step's listings are
  recorded by the watch, so the list of names could be dropped, but that was not tried.
- **A change to a shared hand file** (doors.yaml) makes every arrondissement's export check its cells at their next
  run (9 to 25 s), by time. This is as before.
- `life` still reads the cells' index whole (0.6 s).

### What went wrong, and what was not done

- **The fixes-ground runner has no `--skip`.** Given `--skip review` in a copy, it ran the review alone. Given an
  explicit list that held `panoramax` and `coverage`, the consent gate stopped the coverage (dead proxy) and recorded
  a refusal in that copy's consent.json. The copy's consent.json and plan.json were put back from the source copy.
  Nothing was fetched.
- **One commit took every change** when a chained command partly failed. It was undone (`git reset --soft`) and made
  again as one fix.
- **The first measurement was stopped** when fix A showed its costs. Its figures are not used.
- The exam was run four times: e1 (9 faults), f1 (5), g1 (0), g2 (0, the code as committed). Only g2 is the proof.
- Untouched, as asked: AGENTS.md, docs/PIPELINE.md, the README, docs/plan/ and docs/architecture/. No push, no merge,
  nothing under data/ committed, the main checkout and its data untouched. Phase 0b was not started.

## Phase 0b: stable ids and a record for every element (branch `phase0/records`, from `main` at 87ec936)

Every element the build draws has an id that does not come from its place in a list, and a record: what it is, where
it stands, what was drawn, and where each value came from. The export writes the records by cell, as a part like any
other. `python -m pipeline.records` prints one by id or by point. Nothing that was drawn before has changed.

Code: `pipeline/make/records.py` (the rule and the elements), `pipeline/records.py` (ids, publication, the command).
Logs: `bench/logs/0b/` (not committed), named below.

### The files

    out/records/about.json               the sources with their licences; each kind's usual origins and what to edit
    out/records/<cell>.json              the export's elements, one a line
    out/records/<cell>.walls.json        the works on the walls, by the graffiti_rule step (a layer apart from the cells)
    data/areas/<area>/retired.json       building ids that left the records: RNB ids, place, day (beside out/, not in it)

The map's files are hard links to those of the part that owns the cell, as its meshes are.

### A record

| Key | What it says |
|---|---|
| `id`, `kind`, `name` | what it is |
| `alt` | its other names: `rnb`, `osm`, `survey`, `register`; for a landmark `ign` (the buildings it replaces) and `pieces` (its footprints in collision.json) |
| `at` | a point of it, in the viewer's metres. For a building it is also the second way to find it |
| `on`, `of` | the building it stands on; the element it belongs to (a gate's park, a terrace's shop) |
| `faces`, `ring`, `line` | which way its wall looks; its outline; its line |
| `drawn` | its features as drawn |
| `from` | where a feature came from, if not from its kind's usual origin |

An origin is `source:<key>`, `rule:<file>` or `hand:<file>#<entry>`. What a kind's records have in common is said once,
in about.json. The command writes it all out, with the licence of each source and the line of each entry. The line is
looked up when asked for. Kept in the record, it would change with every entry added above it.

A building's or model's outline is not repeated: collision.json has it, under the same id. The cell is the file's.

### The ids

| Kind | Id | Before |
|---|---|---|
| building | IGN's, with the piece (`BATIMENT…_0`); `VB…` for an infill from the City's volumes | the same |
| landmark, statue | `landmark:hand:<file>`, `landmark:<IGN id>`, `landmark:statue:<Wikidata id>` | the same, by footprint |
| Wallace fountain | `landmark:wallace:@x,y` | `wallace:<k>`, a place in a list |
| bridge, stairway | `bridge:<way>`, `stairs:<way>` | the same |
| quay piece | `quay:<entry>/<piece>` | no id |
| shop | `shop:node/…`, `shop:way/…` | the same |
| shop of the survey alone | `shop:bdcom:<key>`, the key a print of its address, trade code and sign | none |
| front, door, house, mural by hand | `front:`, `door:`, `house:`, `art:` and the entry's id | the same |
| park | `park:way/…`, `park:relation/…`, `park:green/…` (the City's register alone) | its place in a list |
| park gate | `parkgate:<park>@x,y` | its place in a list |
| métro entrance | `metro:node/…` | its place in a list |
| lock gate | `lockgate:node/…`; `lockgate:@x,y` where OpenStreetMap maps none | its place in a list |
| boules pitch | `pitch:way/…` | its place in a list |
| piece of a playground | `play:way/…:<piece>@x,y` | its place in a list |
| tree | `tree:<the City's number>`; `tree:@x,y` where the LiDAR alone has it | `L<k>` for the latter |
| furniture | `furniture:<kind>@x,y`, and a print of the shape for a line or an outline | its row |
| street life, boat, bookstall | `life:<kind>@x,y`, `boat:<kind>@x,y`, `bookstall:@x,y` | none |
| work on a wall, by rule | `art:<kind>@x,y,z` | a seed that two works can share |

`@x,y` is Lambert-93, to the centimetre.

Two different elements with one id are an open fault, `id_collision`, on the step that wrote them (export,
graffiti_rule, or compose for the map). Both are kept, the second as `<id>~2`. Rows that are alike in everything are
numbered too, with no fault: the source lists one thing twice. The map has no fault of this kind and 34 such
twins: 12 bins and 4 planters of the 10th and a lawn edge of the 4th, and 17 works on walls that the export lists twice.
The first version did report faults: two planters, or two lawn edges, round one middle. A print of the shape was added
to their ids.

### One real example of each kind

Outlines are cut short here (`…`).

**boat** (243 on the map)

    {"id": "boat:cruiser@653564.72,6861175.49", "kind": "boat", "at": [241.95, -2078.41], "drawn": {"is": "cruiser", "length_m": 9.7, "beam_m": 3.12}}

**bookstall** (647 on the map)

    {"id": "bookstall:@652273.77,6862010.74", "kind": "bookstall", "at": [-1049.0, -1243.16], "drawn": {"open": false}}

**bridge** (64 on the map)

    {"id": "bridge:78327546", "kind": "bridge", "name": "Pont d'Arcole", "alt": {"osm": "way/78327546"}, "at": [-974.52, -1337.72], "ring": [[-993.14, -1379.6], [-996.7, -1377.79], …], "drawn": {"model": "by hand", "over": "water", "structure": "arch", "length_m": 91.6, "width_m": 35.5}, "from": {"model": "hand:config/landmarks/pont_d_arcole.yaml"}}

**building** (19,405 on the map)

    {"id": "BATIMENT0000000000153606_0", "kind": "building", "alt": {"rnb": ["F69TFK58A7YK"]}, "at": [-947.05, 1807.2], "drawn": {"ground": 57.85, "height_m": 13.66, "period": "faubourg", "dated": true, "front": {"wash": 2, "bay_m": 2.02, "chosen": "read off photographs: the wash"}, "photographs": "read", "area_m2": 1169}, "from": {"front": "source:panoramax", "roof": "rule:pipeline/export.py", "period": "source:ign-bdtopo", "floors": "rule:web/src/look.ts"}}

**furniture** (99,437 on the map)

    {"id": "furniture:bollard@653016.65,6862205.83", "kind": "furniture", "at": [-306.12, -1048.07], "drawn": {"is": "bollard", "height_m": 1.05}}

**shop** (15,307 on the map)

    {"id": "shop:node/697571359", "kind": "shop", "name": "Les Acrobates", "alt": {"osm": "node/697571359", "survey": "bdcom:3b042501c955"}, "at": [-809.93, -890.04], "on": "BATIMENT0000000245158050_0", "drawn": {"kind": "cafe", "address": "20 RUE RENARD", "hours": "mapped", "front": "by rule"}}
    {"id": "shop:bdcom:0078e0ddf4cc", "kind": "shop", "name": "CHICHA & CO", "alt": {"survey": "bdcom:0078e0ddf4cc"}, "at": [-1011.54, 1465.97], "on": "BATIMENT0000000245196373_0", "drawn": {"kind": "shop", "address": "157 RUE FAUBOURG POISSONNIERE", "hours": "typical", "front": "by rule"}, "from": {"place": "source:apur-bdcom", "name": "source:apur-bdcom", "trade": "source:apur-bdcom"}}

**stairway** (55 on the map)

    {"id": "stairs:55407765", "kind": "stairway", "alt": {"osm": "way/55407765"}, "at": [-778.88, -1651.13], "line": [[-778.88, -1651.13], [-777.99, -1659.58]], "drawn": {"width_m": 2.4, "rise_m": 6.05, "sides": ["wall", "parapet"], "draft": true}, "from": {"line": "hand:config/stairs.yaml#way 55407765"}}

**street life** (27,070 on the map)

    {"id": "life:dock@653580.58,6865051.80", "kind": "street life", "at": [257.81, 1797.9], "drawn": {"is": "dock", "bicycles": 1}}

**tree** (20,800 on the map)

    {"id": "tree:223354", "kind": "tree", "name": "Orme de Sibérie", "at": [367.44, -1423.81], "drawn": {"species": "Zelkova serrata", "height_m": 13.6, "crown_m": 3.5, "crown_from_m": 2.9}}

**work on a wall** (2,299 on the map)

    {"id": "art:piece@652669.16,6861762.86,-4.79", "kind": "work on a wall", "at": [-653.61, -1491.04], "faces": 31.1, "drawn": {"is": "piece", "wall": "quay", "width_m": 3.1, "height_m": 1.71, "foot": -4.79, "opacity": 0.8}}
    {"id": "art:boulenger_paradis", "kind": "work on a wall", "at": [-722.37, 798.73], "faces": 198.6, "drawn": {"is": "mosaic", "wall": "hand", "width_m": 1.6, "height_m": 3.9, "foot": -0.65, "opacity": 1.0}, "from": {"drawing": "hand:config/artworks.yaml#boulenger_paradis", "how many": "hand:config/artworks.yaml#boulenger_paradis", "place": "source:osm"}, "alt": {"osm": "node/10600528225"}}

**metro entrance** (196 on the map)

    {"id": "metro:node/10099270353", "kind": "metro entrance", "name": "Rue de la Coutellerie", "alt": {"osm": "node/10099270353"}, "at": [-947.72, -1111.97], "drawn": {"ref": "3", "surround": "plain", "depth_m": 3.2}}

**landmark** (131 on the map)

    {"id": "landmark:hand:hotel_de_chenizot", "kind": "landmark", "name": "Hôtel de Chenizot", "alt": {"pieces": ["landmark:hand:hotel_de_chenizot:0"], "ign": ["BATIMENT0000000245184267_0"], "rnb": ["XCZPBXY5JCWQ"]}, "at": [-638.9, -1740.33], "drawn": {"nature": "Monument", "model": "by hand", "solids": 859, "top_m": 23.46, "ground": 35.47, "stone": "cream"}, "from": {"model": "hand:config/landmarks/hotel_de_chenizot.yaml", "place": "hand:config/landmarks/hotel_de_chenizot.yaml"}}

**door** (76 on the map)

    {"id": "door:6396", "kind": "door", "name": "Immeuble · 23 rue des Rosiers", "at": [-365.31, -1130.66], "on": "BATIMENT0000000245157538_0", "faces": 30.1, "drawn": {"address": "23 rue des Rosiers (4e)", "head": "round", "surround": "channelled", "paint": "teal", "leaves": "round", "over": "wood", "opening_m": [2.7, 4.0]}, "from": {"all": "hand:config/doors.yaml#6396"}}

**play** (323 on the map)

    {"id": "play:way/259358398:boules@655041.58,6862560.28", "kind": "play", "at": [1718.81, -693.62], "of": "way/259358398", "drawn": {"piece": "boules"}}

**park** (118 on the map)

    {"id": "park:way/1339594473", "kind": "park", "name": "Jardin du Clos des Blancs-Manteaux - Francesca Dandolo", "alt": {"osm": "way/1339594473"}, "at": [-539.51, -1002.29], "ring": [[-518.44, -973.29], [-516.36, -974.57], …], "drawn": {"area_m2": 995, "railing": "tall", "fence_m": 41, "hedges": 4, "gates": 1, "hours": "the hours the City posts for 2026-10-25 to 2027-02-28; outside them the City's usual hours, by rule", "fenced_by": "the City's register"}, "from": {"fence": "source:paris-green", "hours": "source:paris-green"}}

**quay** (50 on the map)

    {"id": "quay:Port Henri IV/quay", "kind": "quay", "name": "quay", "at": [-61.85, -2197.11], "ring": [[-17.7, -2210.8], [-11.4, -2212.7], …], "drawn": {"of": "Port Henri IV", "level": 30.63, "paving": "setts", "area_m2": 3574}, "from": {"all": "hand:config/quays.yaml#Port Henri IV/quay"}}

**statue** (39 on the map)

    {"id": "landmark:statue:Q3127515", "kind": "statue", "name": "Harmonie", "alt": {"pieces": ["landmark:statue:Q3127515:0"]}, "at": [-517.62, -220.6], "drawn": {"nature": "Statue", "model": "stand-in", "solids": 9, "top_m": 3.6, "ground": 34.14}}

**front** (12 on the map)

    {"id": "front:boulangerie_malher", "kind": "front", "name": "Boulangerie (ancienne), 13 rue Malher", "at": [-191.82, -1256.06], "on": "BATIMENT0000000245185696_0", "from": {"front": "hand:config/shopfronts.yaml#boulangerie_malher"}, "drawn": {"front": "by hand"}}

**park gate** (256 on the map)

    {"id": "parkgate:way/118651574@655541.64,6861782.14", "kind": "park gate", "name": "Jardin Damia", "at": [2218.87, -1471.76], "of": "park:way/118651574", "drawn": {"width_m": 2.73}}

**lock gate** (6 on the map)

    {"id": "lockgate:node/1151224107", "kind": "lock gate", "alt": {"osm": "node/1151224107"}, "at": [163.09, -2277.22], "ring": [[164.23, -2280.65], [164.19, -2280.68], …], "drawn": {"foot": 28.44, "top": 30.79}}

**house** (6 on the map)

    {"id": "house:miron-13", "kind": "house", "name": "Maison à l'enseigne du Mouton · 13 rue François-Miron", "at": [-510.96, -1310.53], "on": "BATIMENT0000000245184753_0", "faces": 196.4, "drawn": {"as": "timber", "address": "13 rue François-Miron, corner of rue Cloche-Perce (4e)", "width": 5.4, "ground": 3.7, "storeys": 4, "eave": 0, "windows": 2, "pattern": "saltires-and-braces", "timber": "dark-brown", "infill": "buff", "jetty": 0.15, "gable": 4.0, "over": "none"}, "from": {"all": "hand:config/houses.yaml#miron-13"}}

**pitch** (19 on the map)

    {"id": "pitch:way/627264268", "kind": "pitch", "alt": {"osm": "way/627264268"}, "at": [299.4, -2044.76], "ring": [[290.52, -2064.13], [302.94, -2023.76], …], "drawn": {"game": "boules", "area_m2": 236}}

### The command

    AREA=paris uv run python -m pipeline.records bridge:78327546
    AREA=paris uv run python -m pipeline.records --at -947.7,-1111.9 --n 3 [--kind shop]
    AREA=paris uv run python -m pipeline.records <an id that is gone> [--near X,Y] [--rnb <RNB id>]
    AREA=paris uv run python -m pipeline.records --count

An id is also found by its other names: an OpenStreetMap `way/…`, a bare way number, an RNB id, the survey's key, a
footprint of a landmark, an IGN building a landmark replaced. The answer says which. For a point, what it lies in comes
first, the smaller before the larger, then the nearest, each with its distance.

### When IGN reissues an id

The RNB id was on disk already, in IGN's own file (`identifiants_rnb`): nothing was downloaded. Buildings without one:
40 of 3,963 in the 3rd, 63 of 3,511 in the 4th, 99 of 5,446 in the 10th, 151 of 8,054 in the 11th, and every infill.
58, 91, 91 and 150 have several. 27, 42, 82 and 190 share theirs with another footprint: then the nearest to where the
old one stood is given.

When a building id leaves the records, its RNB ids and place go into `retired.json`. Looking the old id up tries its
RNB id, then its position (the footprint there, or one within 6 m), and says which it used. **This knows only what was
built on this machine.** An id from elsewhere needs `--rnb` or `--near`, so the issues of phase 2 should carry the RNB
id and the position beside the id.

### Seeds that still come from a list position

The new ids seed nothing. These draws still take their lot from a position, because changing it would repaint them:

- the métro entrances (`m<k>`), the parks (`park<k>`) and their shrubs (`shrub<k>,<j>`);
- the colour byte of the lock gates and the boules pitches;
- the street furniture (`f<row>` of furniture.gpkg);
- the Wallace fountains (`landmark:wallace:<k>:0`) and the trees found by the LiDAR alone (`L<k>`). Two arrondissements
  can give one number to two different ones;
- the pieces of playgrounds and skate parks (the count of pieces so far).

An element added before them in the source still changes how they are painted, though not their ids. To end it, seed
by the new id, once, and accept one repaint. That choice is the person's.

### The records and the build

- The rule `records` is keyed by cell. It reads its elements through one source and, for the shops, asks the parts
  that drew the buildings whether each got a front. No mesh or side file reads a record.
- The elements are named once a run, before the pool starts: 0.4 to 0.7 s.
- Every element has one owning cell: a building's or model's is the cell that draws it, a shop's its building's, and
  any other's the cell of its point. A park's point is taken from its whole outline in the source, so that
  two arrondissements put it in the same cell.
- `cells --status`, `--audit` and the gate know the records. So does the map: it takes a part's export again when that
  part has no records, and runs again when only the walls or the records changed. Before, a change of
  config/graffiti.yaml alone reached it only through another file's time: in the two cases tried, the part's shade.json
  or markets.json happened to be written again.
- **The switch writes no records** (`OLD_EXPORT=1`), and leaves those it finds as they were. They go stale until the
  next default run. The exam compares the two paths without them.
- The viewer does not load them, and `vite build` does not copy them: `FILES` in web/vite.config.ts names what it
  copies. The dev server does serve them, at `/data/<area>/records/`.
- No photograph, no link to one and no person's name from a source's free text is in a record. Whether a building was
  photographed is (`read`, `seen, not read`, `none`). An artwork carries its maker's name, as OpenStreetMap has it.

Sizes, as written: 6.0 MB for the 3rd, 6.6 for the 4th, 9.8 for the 10th, 14.0 for the 11th. The map has 186,559
records in 934 files, 32.3 MB (5.3 MB compressed). A cell's file is 24 kB in the middle and 129 kB at most. Most of it
is small things: 99,437 pieces of furniture and 27,070 of street life.

### Proof

Everything ran in scratch copies behind a dead proxy, nothing downloaded. Copy g2, the last one of phase 0c, is what
`main` gives.

**a. From an empty store, the four arrondissements and the map** (`b_logs/a/`). Every file of g2's out/ is there with
the same bytes, but two that carry the last run's own count or time in the 10th (`graffiti_rule_stats.json`,
`art/_made_from.json`). New: out/records, and `interim/parks_open.json`. The runs took 46, 102, 89, 104 and 72 s.
In interim/, `shops.gpkg` has the new column. Records against what other files say was drawn:

| Kind | 3rd | 4th | 10th | 11th | Against |
|---|---|---|---|---|---|
| building | 4,041 / 4,041 | 3,495 / 3,495 | 5,756 / 5,756 | 8,471 / 8,462 | the ids in collision.json. The 9 more in the 11th stand wholly over a passage: drawn, with no wall at the foot |
| landmark and statue | 52 | 83 | 32 | 44 | every landmark footprint in collision.json (573, 534, 69, 47) is named by one record |
| shop | 4,113 / 4,411 | 3,400 / 3,550 | 5,273 / 10,881 | 5,913 / 5,913 | shops.gpkg. The others lie past the area's cells |
| shop and front with a front drawn | 2,928 / 2,932 | 2,301 / 2,306 | 4,191 / 4,195 | 5,269 / 5,275 | the export's count. It counts twice a place whose building a passage cuts in two and that has a front on both pieces |
| tree, street life | all | all | all | all | collision.json; streetlife_objects.json |
| furniture | 18,302 / 18,776 | 19,843 / 21,561 | 30,219 / 31,925 | 42,986 / 44,379 | furniture.gpkg and the export's lawn edges. The export takes the others away: on a road or a deck, in a stairwell, a gateway or the water |
| park | 18 + 3 | 24 + 10 | 22 + 3 | 37 + 14 | parks.json + parks_open.json. The 10th's file has one more, whose cell is the 11th's |
| park gate, métro entrance, bridge, boat, piece of play | all | all | all | all | their own files |
| stairway | 0 | 55 / 77 | 0 | 0 | stairs.json. The 22 others are not drawn; the report's `water` line names them |
| work on a wall | 345 | 593 | 894 | 550 | graffiti_placed.json: all |
| door, house | 46, 1 | 45, 5 | 0 | 2, 0 | the doors step counts 43, 36, 0 and 1 doors, in the area proper; the others are on its margin |

Bookstalls, quay pieces, pitches and lock gates have no second count to compare with.

**b. Ids through a change of the sources** (`b_logs/b4.out`), in the 4th, which has every kind. An unrelated element was
put at the head of each list: a shop, a garden with its fence and gate, a pitch, a métro entrance with its steps and a
private footbridge in OpenStreetMap; a premises of the survey; a building; a landmark's hand file. What the steps keep
was worked out again. **No id went, none moved to another cell, and the new elements alone were added.** In what the
records say, two pitches' outlines start at another corner.

Then every list was turned end to end: OpenStreetMap, the survey, the buildings, the trees, the furniture. The building,
the shop, the park, the bridge, the landmark, the shop of the survey alone, the métro entrance, the gate, the pitch,
the lock gate, a Wallace fountain, a LiDAR tree and a door were each found by id and by point before, after the
addition and after the turn: 39 lookups by id, 39 by point. What did change is under "What did not hold".

**c. A reissued IGN id** (`b_logs/c/`), three buildings of the 11th: one found by its RNB id, one that has none by its
position, one whose RNB id was changed too by its position. Each answer says so, on the map as well:

    BATIMENT0000000240741912_0 is not in the records now: found by its RNB id NCX6XYS3E6Y8, 0.0 m from where it stood

Without `retired.json` the same building is found with `--rnb` and with `--near`, and by nothing else.

**d. One height, one door**: the edit rewrote one record file in each of the four arrondissements, that of the
building's cell (`c_logs/b_m2/*.build.json`; the exam for the files themselves, in the 11th). Taken back, the baseline.

**e. Records that do not depend on how they were made**: with the stores emptied, the nodes off, `KEPT_OFF=1` and the
give-back files taken away, all 1,993 record files of the five areas are the same (`b_logs/e/result.txt`). They are also
the same after three rounds of edits made and taken back. `KEPT_AUDIT` found nothing in the four arrondissements and
on the map. `cells --audit` moved no part in the four. The exam with edits h, d and 7, the last against the switch:
0 faults (`exam_j2.out`).

**f. Borders** (`b_logs/f.txt`): no id comes twice in the map's 186,559 records. 134 elements with an outline lie in
more than one cell and have one record each. 20,717 are known to two or more arrondissements. The square Louis-XIII,
between the 3rd and the 4th and over four cells, is in cell 0_-9 for both and once on the map. The pont d'Arcole lies in
two cells and is in -7_-9.

**g. The wait** (`c_logs/b_m2/`), median of 3, warm, idle machine, seconds; in brackets the change against phase 0c:

| | nothing changed | made to look | a height | a door |
|---|---|---|---|---|
| 3rd | 2.8 (+0.1) | 12.1 (+0.7) | 23.2 (+0.8) | 12.8 (+0.7) |
| 4th | 3.1 (0) | 26.7 (+0.8) | 45.0 (+1.0) | 27.7 (+1.0) |
| 10th | 3.4 (0) | 21.2 (+0.7) | 40.1 (+0.7) | 29.7 (+1.6) |
| 11th | 3.0 (0) | 21.2 (+1.1) | 48.0 (+1.4) | 22.6 (+1.4) |
| map (an edit in the 11th, the map, the viewer's build) | 3.2 (0) | 4.7 (+0.3) | 60.7 (+1.7) | 35.7 (+1.6) |

It stays under 2 s. Naming the elements takes 0.4 to 0.7 s of it; the rest is the check of one more part a cell, the
publication, and on the map the reading of every record file to look for an id that comes twice.

The first run after the merge makes every building once more, unchanged (the code of the shop bays changed), and
works the survey's shops out again: 14 to 31 s an arrondissement for the export. No file of the drawing is written.

**One change came after the exam and the timings:** how `cells --audit` compares the ground's
search tree. It called the tree different in the 4th and the 10th, on `main` too, where nothing is wrong. The audits
and proof e were run with it.

### Where the plan and the code differ

- The plan and E11 name parks, métro entrances, gates and pitches. The LiDAR's trees, the Wallace fountains, the
  furniture and the playgrounds' pieces came from a list position too, and have ids now.
- Phase 1 wants a search by address. **No building's address is in the data**: only shops and hand entries have one.
  Phase 1 needs the City's address register (a new source, to be agreed), or searches the shops' addresses.
- Phase 1's card shows open faults. They are not in the records: each run writes them anew, and the records would be
  rewritten with them. `interim/issues.json` has a place for many of them, so the card can join them by distance.
- Gardens with no railing were known only by name. The parks step now writes their outlines (`interim/parks_open.json`)
  so that a tap on one has an answer.

### What has no record

- Open-air markets, métro stations, the ground, kerbs, tracks, banks and railings of the railway: not single elements.
- Stairways and artworks that are listed but not drawn.
- Parks, shops and furniture that lie beyond an area's cells: the neighbour's.

### What did not hold, and limits

- **Things set out by rule are named by their place, so they are new when the rule moves them.** With every list turned
  end to end, 35 of the 4th's 243 boats and 66 of its 218 lawn edges were placed elsewhere. An id of this kind that is gone is
  looked for within 3 m, among its kind. The same holds for graffiti when its volume or its walls change.
- **Two shops of the survey changed identity when the survey was turned.** Two premises at one address compete for one
  unnamed shop of OpenStreetMap, and the first in the list wins it; the other is drawn. Neither record is lost: the
  survey's key is kept on OpenStreetMap's shop, and finds it.
- **A survey shop that changes its sign, trade or address has a new id.** It has nothing steadier of its own: the survey's
  OBJECTID is numbered again at each edition.
- **The fallback needs a memory** (above): a fresh checkout knows no old id.
- A point inside a park's outline in the source can lie a metre or two outside the outline drawn (one of the 4th's: 1.6 m).
- A change of `data/raw/areas/<area>/fronts/choice.json` alone does not reopen the export, so `photographs` can be late.
- On the map's own edge a few things are in a part and not on the map, because the part that owns the cell does not
  reach them (20 buildings, 24 shops). They are not drawn there either.
- Not done: the viewer's checks were not run, since no file the viewer reads has changed.

### What a writer must correct

AGENTS.md:
- "The store" or step 5: the export also writes `out/records/`, and `pipeline.records` prints one. Say when an agent
  should use it: to find the file and the entry behind something seen in the viewer.
- "Changing the pipeline": a new kind of element needs a record (`pipeline/make/records.py`: a line in KINDS, a
  function in `ready`), with an id that is not a list position. An `id_collision` is an open fault to settle there.
- The report table: a row for `id_collision`.

docs/PIPELINE.md:
- The files of `out/`, with `records/` and the fact that the site's build leaves them out.
- The survey of shops has `survey_id`. `parks` writes `parks_open.json`.
- The map: its records, and that it runs again when only the walls of a part changed.
- The switch writes no records.

docs/plan/: 0b is done but for the coordinator's check. The address search of phase 1 has no data behind it yet.

The README needs no change.

### Corrections to the notes of phase 0c

Two figures of the section above this one were wrong, and are corrected there:
- The final exam (g2) took 1 h 2 min, not 2 h 44 min. Its log runs from 03:18 to 04:20.
- The exam was run four times, not three: e1 (9 faults), f1 (5), g1 (0) and g2 (0, the code as committed).


## Phase 0, the switch retired (branch `phase0/retire-switch`, from `main` at ecce4d7)

There is one way to build: the parts, through the store (`pipeline/make`). `OLD_EXPORT` used to send the export and the
map down a second way of drawing everything. It is gone. Logs: `docs/pilot/bench/logs/switch/` (not committed).

### What went

257 lines added, 1,304 removed, all under `pipeline/`.

- **export.py** (39 added, 659 removed). `one`, the whole drawing of a cell. `made_from`, its fingerprint, with COVERED,
  `_record`, `_settings`, `_why_all`. The pool over whole cells (`_each`). The record `out/sides/_made_from.json`.
- **compose.py** (6, 164). The old whole-map compose. The pieces make/map.py is made of stay: Part, owners, seams,
  heightfield, shadow picture, markets.
- **make/cells.py**. What watched `one`: `one_print`, the fault `one_changed`, `rules.ONE_SEEN`. What kept the old record
  honest (`_forget_whole_record`). `compare` no longer leaves zero counts out: only the old path wrote them by chance.
- **Exams.** `exam2.py` and `exam_map.py` compared with the old path and nothing else. With them went `MAKE_BUMP`, which
  only `exam2.py` set.
- **report.py** no longer reads the old record. **review.py never did**: its stamps hash the cells' meshes and side files,
  and on a map it reads compose.json. The comment in export.py that said otherwise went too. No code of review.py changed.

`removed_names.txt` lists each name with its uses before and after. One name is left: `OLD_EXPORT`, in the guard.

### What took its place

- **`export.area_ready(make_cells)`** is what `run_whole` really was for the build: it gets the area ready, hands 86 values
  by name to `make_cells`, then writes what is the area's and not a cell's. capture.py used to read those values out of the
  closure of `one` by replacing `_each`. Now they are passed.
- **`rules.py` is the only place that draws a cell.** The comments of `one` that say why a thing is drawn as it is were
  carried over. Less comments and docstrings, its code is unchanged but for ONE_SEEN and the loop
  that read `MAKE_BUMP`.
- **The guard** (`store.no_switch`). With `OLD_EXPORT` set (but to 0), the runner, the export, the map step and the commands
  of `pipeline.make` that work on an area stop with one line and exit 1.
- **The old record is taken away** as a run starts (`rebuild.check`). It is the only file of `out/` that goes.

### The last comparison, before anything was removed

On `main`'s code, in a copy: the four arrondissements with `OLD_EXPORT=1 python -m pipeline.export --force`, then every
step of all five areas with `OLD_EXPORT=1 KEPT_OFF=1 MAKE_NODES=0`. The copy had no store. Its `out/` was empty but for each
part's `_area.json` and `_ground.npz`, which a neighbour's margin is drawn from.

| | files of `out/`, records left out |
|---|---|
| by each way | 3,366 |
| the same | 3,354 |
| differ | 12: in each arrondissement the old record, `graffiti_rule_stats.json` and `art/_made_from.json` |

The last two hold a run's time and how many files it changed. Every mesh, every side file, the map, the heightfields and the
shadow pictures are the same to the byte. `a/diff.txt`, `a/bookkeeping.txt`.

### After

- **From empty stores and an empty `out/`** (records included): 5,355 files against `main`'s 5,359. The four missing are
  the old record. The 8 that differ are the two bookkeeping files of each arrondissement. `b/`.
- **From what `main` leaves**: one run settles it, then nothing to do. Each part is checked and, its code having changed,
  made again with the same output: no file of a cell is written.

| seconds | 3rd | 4th | 10th | 11th | the map | all |
|---|---|---|---|---|---|---|
| the run that settles | 38 | 68 | 68 | 86 | 67 | 327 |
| the run after | 3 | 3 | 4 | 3 | 3 | 16 |

  The parts are made again because `core.reach` reads docstrings and comments inside a function, and those had to change.
  In a first version the export took the old record away in mid-run. The steps before it then ran once more the next time
  (8 to 22 s): moved to the start of the run. `c_first/`, `c/`.
- **Edits h, d, 7 and 10a** through the exam, from an empty store, each taken back: 0 faults. The fault made on purpose was
  found. 20 minutes. `d/exam.out`.
- **The audits**: `KEPT_AUDIT=1` ran every kept step again, 18 in each arrondissement and 6 on the map: none differs.
  `cells --audit` on the 11th and the 4th: no part moved, the four nodes the same. `d/results.txt`. The 11th's first audit
  ran only 2 kept steps, because the exam had just taken files away; the second ran all 18 (`d/audit_paris11_again.log`).
- **The review's decisions**, in a copy of the 11th. Three periods (1, 2, 4) were accepted there on `main`'s code. After a
  whole run of the new code all three stand: none of the 25 pictures' stamps changed. Edit h changes 4 pictures: periods 1
  and 2 lapse, 4 stands. Edit 10a changes 5: period 2 lapses, 1 and 4 stand. Each taken back, all stand again. No run
  wrote the decisions file. The person's own decisions on the 11th (29 December) had lapsed on `main` already. `e/`.
- **The viewer**, built on the map. The ten checks ran one at a time, each exit 0 with no FAIL line: smoke (160 s), metro
  (16), markets (34), life (157), parks (134), quays (1,712), bridges (39), sound (82), clock (47), hours (135). `smoke.mjs`
  gives no verdict of its own: its figures were read (no sample inside a building or outside the area). `f/`.
- **A fresh clone with no data**: `pipeline.run --list` works. `--plan` on a new area (the métro station Jourdain) stops on
  the first request, refused by the dead proxy, and on nothing before it. `g/`.

### What guards the drawing now

- **A part kept although it should not be**: `cells --audit` makes every part again and compares. The exam does it after each
  edit: its export now runs with `--force`, the nodes off. Before, only the three edits marked G were held against something
  that did not trust the traces, and that was the switch. Now every edit is.
- **A node or a step kept wrongly**: as before (`cells --audit`, `KEPT_AUDIT=1`, `MAKE_NODES=0`, `KEPT_OFF=1`).
- **A change meant to draw nothing new**: build before and after in two copies and compare every file of `out/`. The
  command `cells --publish <dir> --compare <dir>` does it for the cells alone.
- **What nothing guards any more**: a rule that draws the wrong thing. Two drawings written apart could disagree. One
  cannot: it makes the same mistake every time. That is looked at in the viewer.

### What a writer must correct

One list, with what was open from phase 0b. Nothing of it is done yet.

AGENTS.md:
- Step 5, "For a check, put `OLD_EXPORT=1`…": goes. A check is `AREA=<name> uv run python -m pipeline.make.cells --audit`.
- "The store" or step 5: the export also writes `out/records/`, and `pipeline.records` prints one. Say when an agent
  should use it: to find the file and the entry behind something seen in the viewer.
- "Changing the pipeline":
  - The exam takes one copy. `--switch <second-copy>` goes.
  - "Change what a cell draws in `rules.py`": the rest of that passage goes (`one` in `export.run_whole`, `one_changed`,
    `ONE_SEEN`, `one_print`). The rules are the only drawing. What the area gets ready is in `export.area_ready`.
  - A value a cell newly needs is added to what `area_ready` hands over, then read through a source.
  - A new rule goes into `CELL_PARTS`. The order is part of the file, and no longer that "in which `one` draws".
  - "Prove a change local" with the old export: now a second copy built from an empty store, or `cells --audit`.
    "The switch's own record" goes.
  - A docstring or a comment inside a rule, or inside a function a rule reaches, makes its parts again once, with the same
    output. AGENTS.md says only that a comment outside the functions does not.
  - A new kind of element needs a record (`pipeline/make/records.py`: a line in KINDS, a function in `ready`), with an id
    that is not a list position. An `id_collision` is an open fault to settle there.
- The report table: a row for `id_collision`.

docs/PIPELINE.md:
- "One map, built by arrondissement": the two sentences on `OLD_EXPORT`.
- The standing exam: one copy, no `--switch`, no old export. Each edit is held against everything made afresh.
- The export's gate: "less the index and `_made_from*`" is now "less the index". It also covers `out/records`.
- The table of faults: `one_changed` goes. `out_written_elsewhere` is no longer "by the switch".
- The files of `out/`, with `records/` and the fact that the site's build leaves them out. `sides/_made_from.json` is gone.
  `out/art/_made_from.json` is another file, the graffiti layer's, and stays.
- The survey of shops has `survey_id`. `parks` writes `parks_open.json`.
- The map: its records, and that it runs again when only the walls of a part changed.

docs/architecture/index.html:
- The note "For comparison · `OLD_EXPORT=1`" and the two-way diagram (`OLD_EXPORT=1` beside "normal run").
- The paragraph "With `OLD_EXPORT=1`, `export.run_whole` uses a fingerprint per cell".
- The gate, which excluded `_made_from*`.
- capture.py: it no longer replaces `export._each` nor reads a closure. `area_ready` calls it.
- "A new input or part": the order of `CELL_PARTS`.
- "For a full comparison…", the `one_changed` paragraph, the `--switch` of the exam, and `exam2.py` and `exam_map.py`.
- E13 is history: the zero counts came from the old path.

docs/plan/: 0a says to keep `OLD_EXPORT=1` until the end of phase 0: it is retired. 0b is done. Phase 0 is closed. The
address search of phase 1 has no data behind it yet.

README.md: no change.

### What did not hold

- The first version needed two runs to settle (above).
- The settling run is not free: 327 s for the five areas, for comments and docstrings alone.
- The 11th's decisions of 29 December have lapsed. This change did not do it, and does not bring them back.
- `npm run screenshots`, the six review viewpoints, was not run: the files the viewer reads are those of `main`.
