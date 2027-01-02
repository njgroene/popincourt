# The pipeline, for any Paris neighbourhood

This is what was built for Popincourt, consolidated so that it runs for another neighbourhood of
Paris from one config file. It says what each step does, where each thing in the picture comes from,
what is measured and what is drawn by rule, and what does not carry over.

Nobody is expected to run this by hand. [AGENTS.md](../AGENTS.md) is the brief for a coding agent
that builds an area for a person: the same steps as below, with what the agent may decide and what
it must bring to the person (the download plan, the decision gates, hand models, pushing).

## Building a new neighbourhood

1. Write `config/areas/<name>.yaml`. The smallest one that works:

   ```yaml
   title: Charonne
   arrondissements: [11]
   outline:
     kind: around
     centre: {station: Charonne}      # a métro station as OpenStreetMap names it, or {lon: .., lat: ..}
     radius_m: 250
   ```

2. Build it and look at it:

   ```
   uv run python -m pipeline.run --area <name> --plan   # what it would download, and stop
   uv run python -m pipeline.run --area <name>     # asks you to agree to that plan, then runs the area's steps
   cd web && AREA=<name> npm run build              # a build holds that area alone (AREAS=all: every exported area, each at `?area=<name>`)
   AREA=<name> node scripts/smoke.mjs               # walking, collision, touch
   node scripts/metro.mjs <outdir> <name>           # a ride on the métro, from the button to the other station
   node scripts/markets.mjs <outdir> <name>         # the open-air markets: by the hour, always, a stall in the way, the map
   node scripts/life.mjs <outdir> <name>            # the street life: there at midday and moving, clear of walls and of each other, a car stops for the walker, terrace and garden seats follow opening hours
   node scripts/parks.mjs <outdir> <name>           # the parks: gates open by day and shut at night, the fence and a shut gate stop the walker, nobody in a shut park
   node scripts/bridges.mjs <outdir> <name>         # the edges of every bridge and quay street: pushed outwards everywhere, the walker never drops off a deck or the street, nor stands over the water
   node scripts/sound.mjs <outdir> <name>           # the sound: silent before the first tap, steps, the traffic near, rain, birds under trees, bells on the hour and half hour, the button
   node scripts/clock.mjs <outdir> <name>           # the one clock: the real time in Paris, a set hour, light and markets following
   node scripts/hours.mjs <outdir> <name>           # opening hours: who is open at three hours, a front lit and dark, a terrace out and in
   ```

   A film of the map, cut from scenes: `node scripts/film.mjs ../config/films/paris.json <out.mp4> paris`
   (`DIST=<folder>` for the build to film, `ONLY=<scene>,<scene>` and `STILLS=<dir>` to frame scenes on three
   stills each before rendering). A scene is a day and hour, a sky and two or more camera keys
   `[seconds, x, y, height over the ground, look-at x, y, height]`; each is flown frame by frame in the viewer
   (`?fly=film`), so the street life moves by the film's clock, and the scenes are joined by cross-fades
   (`cut: true` on a scene for a plain cut). `config/films/paris.json` is the thirty-second tour.

   To remake the [landmark catalogue](LANDMARKS.md) after composing `paris` and building the viewer,
   run `uv run python -m pipeline.catalogue` from the repository root. Set `DIST=dist-cat` for a viewer
   in `web/dist-cat` instead of `web/dist`. The command reads the parts and the composed map, renders
   missing pictures with `shot.mjs`, and writes this guide’s Markdown, JSON and searchable
   [offline page](landmarks/index.html). Keep the page beside its `img` directory. Add `--retake`
   to replace all the pictures or `--retake pont_marie` to replace one. Add `--pictures-only` to
   leave the pages alone. `config/catalogue.yaml` holds camera corrections and notes drawn from the
   hand files. Sites are assigned by the centre of their model, with the market register’s point for
   long pitches. Only hand models are included beyond the walking boundary, under the nearest district.

   The [guide to the shops and restaurants](SHOPS.md) is its sibling: every front of `config/shopfronts.yaml`
   that an arrondissement of the map drew, with the history notes of `config/shopguide.yaml` (keyed by the
   front's `id`: `about`, `sources`, and `listed`/`merimee`, `view`, `walk` where needed). Run
   `uv run python -m pipeline.shopguide` from the repository root: it reads where each part set each front
   (`out/shopfronts_stats.json`), takes the missing pictures from the pavement opposite, square to the front
   and 8 to 12 m out, and writes `SHOPS.md` and [its page](shops/index.html), whose look it shares with the
   landmark guide (`pipeline/guide.css`). `--dist <folder>` is the build to take the pictures in (an absolute
   path, or one relative to `web/`), `--area parts` asks a build holding the arrondissements as separate areas
   for each front's own, `--retake [id ...]` takes pictures again, `--no-pictures` only writes the pages, and
   `--contact <png>` writes a sheet of every picture to look over. A front with no note is listed with its name,
   address and kind, and the run names it. How the fronts are drawn is said once at the top of the page; the
   notes are about the places, from sources named under each.

   The [guides' front page](guide/index.html) and a guide per arrondissement come after both:
   `uv run python -m pipeline.arrguide` writes `docs/guide/index.html` and `docs/guide/<N>/index.html` for each of
   the map's `parts`, with an introduction, notable sites and a walk from `config/arrguide.yaml`, a map drawn from
   the minimap's street lines, an index of everything written by hand there (the landmark files, shop fronts,
   doors and houses, quays, quay stairways, garden gates, booksellers' quays, posed statues, the skate ground),
   the street art OpenStreetMap maps, figures from the part's own steps and what is still open. It reads the other
   two guides' JSON, so run it after them; `--page-only` writes the pages alone, `--retake [key ...]` takes its
   own pictures again (`--dist`, `--port` as for the shop guide). An arrondissement added to `parts` gets its
   page with no code change; one with no entry in `config/arrguide.yaml` is listed with its hand models as sites.

   `config/active_area` names the default for the viewer and for commands such as `pipeline.report`.
   It is the map, `paris`, which is what a plain `npm run build` holds and `npm run deploy` publishes,
   and no other. The map is put together from its parts, the arrondissements, each an area of its own
   (`paris3`, `paris4`, `paris10`, `paris11`), as "One map, built by arrondissement" says below.
   Name the area for `pipeline.run` (`--area <name>` or `AREA=<name>`, except for `--list`) and for
   the export and the build by hand (`AREA=<name>`). They take no default.

   Every check script reads `web/dist`; `DIST=<folder>` points one at another build (a build made with
   `npx vite build --outDir dist-check`), so that a build can be checked while `dist` is being served.

   `AREAS=name,name npm run build` holds those areas instead, and `AREAS=all` every area that has been
   exported: the page opens on the first, and `?area=<name>` in the address opens another (there is no menu
   for it: a published build holds the one map). Each area is its own map, closed at its
   outline, so two areas side by side in one build do not join: to walk from one arrondissement into the
   next, they are parts of one map. The data sits at `dist/data/<name>/` and the list at `dist/data/areas.json`.

   Each build has a number (`dist/version.json`). The viewer asks for that file past the browser's
   cache on every start and loads the data with the number in the address; if the number is newer
   than the code it is running, it reopens the page under `?v=<number>`. A new build therefore shows
   on the next reload, although the host lets browsers keep files for ten minutes.

   When an area holds whole administrative quarters (the 11th has four), the overview outlines and
   names them, and `?quarter=<name>` starts on a pavement by the métro station nearest that quarter's
   middle. There is no menu of quarters: the walker gets about by the overview (hold a point and let
   go) and by the métro.

   Top left are the controls of the one clock. The button shows the day and the time and opens a sheet
   with a slider for the hour and Day, Dusk and Night. Under it, always on screen: **Now**, the one
   way back to Paris as it is (the real hour, the weather there, the season of the month; its dot is
   full while the map follows all three); the weather (clear, rain, snow); the sound; and, on a row of
   their own, the season (summer, autumn, winter: the trees in leaf, turning, bare). A bare crown is drawn as
   branches that climb it and fork, the street seen between them; from some 30 m off its gaps fill, patch by
   patch, with a pale grey haze, so that a row of bare trees down a quay reads as trees and not as poles.

   Near a station's stairs a button (or the key E) offers the métro: the line first, where there is
   more than one, then the stop, tapped on the overview, which shows that line across the paled
   streets. A train is seen leaving and the walker comes up at the head of the other station's
   stairs. Stops the line has in other areas of the build are listed under the map and open that
   area; `?station=<name>` starts at a station.

   An open-air market has its stalls up while it is held, by the day and hour in Paris, and the
   street is bare the rest of the week. "Markets always", at the foot of the hour-and-weather menu,
   keeps every market up whatever the hour; the choice is remembered. On a market's pitch a card
   names it, its days and hours and whether it is open, with an eye that makes the same choice and
   unmakes it (the key K does too; the eye answers a tap even while a thumb rests on the screen). Both
   maps show the pitches, fuller while the stalls stand. `?markets=always` (or `hours`, or `never`)
   sets the choice from the address. The markets go by the map's one clock, the time in Paris, like
   the light and the sun: `?when=thu-0930` stops that clock at a day and hour for everything at once.
   A stall stops the walker like any other furniture, for as long as it stands.

   The shops, cafés and restaurants go by the same clock. A shut place has its shutter down or its
   window dark, and is not lit at night; an open one is. The tables of a terrace are out, and stop
   the walker, only while the place they belong to is open. There is no switch for this in the menu:
   `?when=sun-1100` shows an hour of the week, and a script's picture that names no hour (`?sky=day`
   with `shot=1`) shows every place open. The readout (H) says how many places are open.

   A café fills for lunch and again for the apéritif and dinner. Who sits there and on a bench is
   drawn by lot. The City's usual week for cars has a small influence on the odds. There are fewer
   people in winter and very few in rain or snow except under a blind or the vault of a gallery.
   A bench seats up to two, only while the park is open. The export records each seat where it draws
   it, including on decks and high stools. Each entry gives x, y and the seat height in the map's
   frame, facing in degrees from east towards north, the hours row (−1 for a bench, 0 always out),
   whether it is covered and which side the table or companion is on (+1 left, −1 right, 0 ahead).
   Gather adds the cell's row offset. Older cells need one fresh export to include seats.
   The viewer keeps up to 48 seated figures within 55 m, fewer on a slow device. A near seat in view
   keeps its occupant or stays empty until you look away, except at closing. `?life=off` empties them all.

   For church bells, a hand model can give `bell: [a, c]` in its own frame. The life step reads those
   files through the area's landmarks (through each part's on a joined map), tower parts of fitted
   churches and mapped Christian places of worship with a tower marked by IGN or OpenStreetMap.
   Each church sounds once as a source, even one with two towers. The nearest three within 800 m
   strike the Paris hour on a twelve-hour clock and give one shorter stroke at half past. The sound
   travels at 343 m/s, grows fainter with distance and goes through the same sound button as traffic.
   The model sets the pitch and the quiet hours from 22:00 until 08:00 by rule.
   Notre-Dame gets the lowest bourdon. The viewer synthesises every stroke from decaying tones.

   The mini map zooms with a pinch or the wheel. A tap opens the overview, which zooms the same way
   and moves with a drag; holding a point aims, and letting go jumps there and closes the overview.

3. Read the report the run prints when it ends (`uv run python -m pipeline.report --area <name>`
   prints it again, `--md` as a Markdown table): one line a step, with what the step made and whether
   it is `ok`, wants a `look` (a failed check, a rule not yet met, a fault left open), `failed` or
   was `not run`; under each step the faults it found and what was done about each; then the downloads
   against what was agreed. Every build also writes the report as a page,
   `data/areas/<name>/report.html` (`--html` writes it again): the same table, what needs a person at
   the top, and a map of the ground the path check reached on foot. It is one file with its picture
   inside, so it can be opened from disk or sent on. The figures behind it are in
   `data/areas/<name>/out/pathcheck.json` and the stats files under
   `data/areas/<name>/interim/*_stats.json` and `*_placed.json`: how much was placed, how much was
   left out and why. Then look at the six review viewpoints (`npm run screenshots`).

### Nothing is downloaded without your agreement

There is no size limit on downloads. Instead the pipeline says what it is about to fetch and waits
for a yes.

- **The plan.** Before the first step, the run works out what the area still needs (`pipeline/plan.py`):
  for each source the number of requests, the size, what is already on disk, the licence and what the
  data is for; then the total and the free space on the disk. Sizes are exact where the server gives
  them (LiDAR tiles) and estimates marked `~` elsewhere. To draw it up the plan makes a few small
  requests of its own (the arrondissement outline, the LiDAR tile index, three counts from IGN: about
  20 kB in all), and says so.
- **The agreement.** At a terminal the run shows the plan and asks. Otherwise it stops (exit 3):
  `python -m pipeline.plan --area <name>` shows the plan, `--approve` records your agreement to the plan
  as shown, and `pipeline.run --area <name> --yes` agrees to it as it stands. One agreement covers the
  whole plan of one area. It is kept in `data/areas/<name>/interim/consent.json` with the time, the
  plan's fingerprint and the agreed size per source; no name, no address.
- **The gate.** Every request goes through `pipeline/common.py`, which asks `pipeline/consent.py`
  first. A request to a source the plan does not cover is refused. A source that takes more than 1.5
  times what was agreed for it (plus 5 MB and two requests of slack) stops the run, mid-download if
  need be, and the next plan shows the difference. A gateway error (502, 503, 504) is tried again
  after 20 s and after 60 s; Overpass is the exception and is never asked the same thing twice by
  itself.
- **What no agreement unlocks.** Requests go only to the six hosts of the open sources
  (`data.geopf.fr`, `opendata.paris.fr`, `overpass-api.de`, `query.wikidata.org`,
  `api.panoramax.xyz`, and `carto2.apur.org` for the survey of shops). One exception, for photograph files only: Panoramax's catalogue holds no
  photographs, so the `fronts` step and the optional `reference` step fetch each from the instance it is kept on
  (`panoramax.ign.fr` and its storage `panoramax-storage-public-fast.s3.gra.perf.cloud.ovh.net`,
  `panoramax.openstreetmap.fr`: `consent.PHOTO_HOSTS`); a forward to any other host is not followed.
  The rules at the end of this page stand whatever is agreed to.
- **OpenStreetMap in bundles.** An area asks Overpass for what it needs, once: `base` (streets,
  squares, green, barriers, stations, bridges) and `shops` always; `water` (canals and basins mapped as
  relations, locks) and `art` (every `tourism=artwork`: murals, graffiti walls, mosaics, sculptures, its own
  plan line `overpass-art`, estimated at 0.15 MB a km² of the query, under a megabyte an arrondissement) when the area lists them under
  `osm.bundles`; and whatever selectors it lists under
  `osm.extra`. A new area is asked for the neighbourhood and 200 m round it, not the whole
  arrondissement (`osm.scope: arrondissement` asks for that instead, which pays when several areas
  share one). The shape asked for is kept: an outline redrawn inside it reads the same answers. The
  plan also suggests bundles: it counts water surfaces and railway in the area and names the town
  hall, from IGN.
- **A register added later is a line of its own.** The open-air markets came after the other City
  registers, so they have their own line in the plan (`paris-markets`, one request, about 0.1 MB):
  an agreement given before they existed does not cover them, and the run asks again.
  The traffic counts (`busyness`) are three such lines: `paris-traffic-arcs`, `paris-traffic-counts`
  and `paris-bike-counts`, one request each, about 20 MB a km² of box for eight weeks of hours.
  The City's register of green spaces (`paris-green`, one request, about 0.15 MB a km² of box) is
  another: it says which gardens are fenced and which never shut (`pipeline/greens.py`). The hours the
  City posts for each garden are in a register of their own (`paris-park-hours`, one request, about
  0.1 MB a km² of box), and so a line of their own.
  The survey of shops (`apur-bdcom`, from Apur's map server) is another: the plan asks the server how
  many premises the area's box holds (a probe of a few bytes), so its line is exact: 1,000 premises a
  request, about 225 bytes each (the 4th: 6 requests, 1.2 MB).
  The City's reports of graffiti (`paris-dansmarue-graffiti`, `graffiti: true` only) are another: one CSV
  export of the "Dans Ma Rue" register (ODbL) per arrondissement the area names, four columns of the type
  "Graffitis, tags, affiches et autocollants", estimated as the rows the API counted for that arrondissement
  (the 11th: 48,827 for 2025 and 2026) times 150 bytes a row: about 7 MB for the 11th, 3 MB for the 4th.

### What it costs

Measured on the four areas built so far:

| | Popincourt (0.60 km², built over many sessions) | Charonne (0.20 km², built in one run) | Paris 11e (3.67 km², the whole arrondissement) | Canal Saint-Martin (0.29 km², in the 10th) |
|---|---|---|---|---|
| Downloads | about 1.0 GB, of which LiDAR 0.57 GB | 0.44 GB: two new LiDAR tiles (0.28 GB), the rest cut to the area | about 1.5 GB: two new LiDAR tiles, orthophotos, the City's layers | 0.70 GB against a plan of 0.71: three new LiDAR tiles (0.32 GB), aerial images (0.34 GB), everything else 36 MB |
| Overpass queries | 2, for the 11th | 0: the 11th was already cached | 0: the 11th was already cached | 3, cut to the neighbourhood: 3.4 MB in all |
| Pipeline time | not measured as one run | about 3.5 minutes, of which ground cover 2.8 | about 15 minutes, most of it downloading; the export takes under 2 | about 7 minutes with the downloads; 25 seconds again from disk |
| Shipped cells | 43 cells, 32 MB, 1.82 M triangles | 16 cells, 11 MB, 0.60 M triangles | 196 cells, 145 MB, 8.7 M triangles | 24 cells, 16 MB, 0.91 M triangles |
| Checks | path check and smoke test pass | path check and smoke test pass | path check passes (all 22 métro stations reached on foot); smoke test passes | path check passes (the station and both quays reached on foot); smoke test passes; every bridge in the outline crossed on foot and the water stops the walker from both quays |

The viewer loads only the cells near the walker (about 20 at a time), so the size of an area does not
weigh on a phone. Charonne (`config/areas/charonne.yaml`, six lines) is the proof that the pipeline runs on a
neighbourhood it was not written for. Canal Saint-Martin (`config/areas/canal.yaml`) is the first
area outside the 11th, and the first with open water: what it showed is under
[What does not carry over](#what-does-not-carry-over-and-what-to-check-in-a-new-area).

The street photographs the `fronts` step reads came later and are not in the table: for the 11th,
94 MB of catalogue metadata and 1,759 photographs, 557 MB, against a plan of 3,299 and 1.5 GB (the
allowance; the step fetched only what it chose), in about 35 minutes at under two requests a second.

LiDAR tiles are 1 km squares of 100 to 150 MB each and are shared between areas. So are the aerial
squares (a fixed 500 m grid) and the street photographs (each named by its Panoramax id): they are kept
once, under `data/raw/ign/ortho` and `data/raw/fronts/photos`, and an area fetches only those no area has
(`pipeline/shared.py`). The `fronts` step chooses among the photographs on disk first and fetches new ones
only for buildings those leave short of a view, so an area that overlaps others, or a map made of areas
already built, asks for few: the plan for the 3rd, 10th and 11th as one map went from 8,163 photographs and
106 aerial squares (5.6 GB) to at most 323 photographs and no square (0.15 GB) once the three areas' files
were shared. Its allowance of new photographs is 900 per km² of ground no other area has photographed, and a
tenth of the photographs on disk again, for the seams and for fronts only a newer photograph shows.

The files cut to an area (the City's registers, IGN's footprints and named places, Wikidata's sculptures, the
counts, the photograph catalogue, OpenStreetMap's answers, the reference photographs) are not fetched again
either where other areas hold them: when the ground other areas' downloads were cut to covers a new area's,
the plan first puts each file the area lacks together from theirs, record by record, each record once
(`pipeline/assemble.py`; `data/raw/areas/<name>/assembled.json` lists what was put together and from which
areas). Where one area's file already holds every record it is linked, not copied. A file that one of the
source areas lacks stays in the plan. So a map made of areas already built costs next to nothing: the 3rd,
10th and 11th as one map came down to one OpenStreetMap request (the water bundle, which the 3rd had not
asked for) and its allowance of new photographs. The rule for growing the map follows: build an
arrondissement by itself, then add it to the map's `parts` (below). Every
request goes through `pipeline/common.py` and is logged in `data/raw/requests.jsonl`. There is no size limit: the
plan says what a run will fetch and nothing is fetched without an agreement (above).

### What the runner keeps

`pipeline.run --area <name> parks export` takes just the steps named, in the pipeline's order.
`--skip review` leaves out the review. Give several names to `--skip` with commas and no spaces.
The map has its own shorter list (`MAP_STEPS` in `pipeline/run.py`).

The runner watches 18 steps (`pipeline/kept.py`). Before the export they are `eras`, `parks`,
`playgrounds`, `hours`, `artworks`, `graffiti` and `stairs`. After it they are `pathcheck`,
`viewpoints`, `minimap`, `transit`, `markets`, `life`, `quarters`, `doors`, `shopfronts`,
`graffiti_rule` and `shade`. Each goes by its record in `interim/kept.json` alone.

- **What it read and wrote.** The record gives the digests of the files read, the names in
  folders listed and the digests of the files the step left. A file's digest is used again
  while its size and modification time hold. A loader that gives back a result from memory
  passes its reads on to the step. The watch starts before the area's config is read. That file
  counts for every step watched, so even a change of title makes them all work again. The runner
  sets its own reading for the plan and the outline check aside.
- **What it runs by.** The code digest covers the step's module, the pipeline modules it imports
  in turn (including `import_module` with a literal name), `make.prepare` and the library versions.
- **What came or went.** A step may only have asked whether a file exists. So a name added or
  lost anywhere under `config/`, or in the area's `interim/` or `out/` and their immediate
  subfolders, makes every watched step work again. Bookkeeping names (`kept.BOOK`) and files
  ending in `.tmp` are left out.

If all three checks pass, the run prints
`kept: N file(s) read and M written as they were` and puts `"kept": true` in `interim/run.json`.
Otherwise it runs the step, first removing any output that would make it give back its old work.
When it removes any it prints `<step>: made again (<why>): <files> taken away first`. Removing one
step's entry from `kept.json` makes it work next time. Only steps outside the watch go through
the rule by time (`rebuild.refresh`), including the export's check below.

| Switch | What it does |
|---|---|
| `KEPT_OFF=1` | Turns off the watch. Every selected step goes through `rebuild.refresh` and is called. It may still return existing work. For some steps after the export, `refresh` compares newer sources by content against `interim/refresh.json`. |
| `KEPT_AUDIT=1` or `pipeline.run --audit` | Runs each step it would have kept. It copies `interim/` and `out/`, removes recorded outputs and those that would let the step return early, then compares new, changed and missing files with the copy. A difference opens `kept_wrongly` and the run exits 1. |
| `MAKE_NODES=0` | Turns off reuse of the preparation nodes below. To make the export check the cells too, call `pipeline.export` directly with `AREA=<name>`. |
| `MAKE_TIMING=1` | Times the export's preparation by statement. See `prepare_lines` in `data/store/<name>/last_build.json`. |

The audit leaves out bookkeeping and temporary files. In `out/art/_made_from.json` it sets aside
`at` and `changed`, and in `out/graffiti_rule_stats.json` the `layer` figures. It writes the
step's new work in place. The review and its decisions are separate.

**Changing a step.** Keep steps that depend on the clock, the network or the environment out of
`kept.KEPT`. Class a new module cache in `pipeline/caches.py`. In `KNOWN` give the module, the
cache and the function that fills it, so the watch sees its reads. For a cache that keeps no
such reading give the reason in `NOT_FROM_FILES`. For a JSON file that changes often,
`kept.read_json_keys(path, keys)` returns the whole file but records only the named keys. Use
**no other key**. Of `cells/index.json`, the path check takes `start` and `decks`, the markets
`ground_model`.

**The standing exam edits its copy.** Give it one scratch copy of the repository without
`.git`, with its own data. Never use a checkout or hard-link the copy to one.

```
uv run python -m pipeline.make.exams.kept <copy> --fresh-store --fault
```

`--fresh-store` empties the tested areas' stores before the baseline run. For each edit the
exam compares the ordinary run with the audit, then with everything made afresh. It runs
`MAKE_NODES=0 AREA=<name> uv run python -m pipeline.export --force`, removes files that let
steps return early, then runs the area with `KEPT_OFF=1 MAKE_NODES=0`. Runs omit `review`.
Taking the edit back must restore the baseline, allowing for bookkeeping and files carrying
times or counts. `--fault` hides a read of the graffiti config to test the audit. See
`data/exams/kept/summary.txt` and the logs beside it in the copy.

Look at the drawing in the viewer too. A rule that draws the wrong thing can repeat its
mistake in every build.

### One map, built by arrondissement

The city is one frame and one grid. `config/city.json` holds the origin (the métro station République) and
the datum of heights; an area whose config says `grid: city` counts its 150 m cells from there, so a cell
has the same name, the same place and the same lattice of ground under it whichever build made it. Such an
area is an arrondissement built by itself. The map (`config/areas/paris.yaml`) lists them under `parts` and
is put together from their stores by the `compose` step (`pipeline/make/map.py`). Both the export and
the map build through the store. A non-empty `OLD_EXPORT` other than `0` stops the run.

- **The preparation.** Four pieces of the export's work are kept as nodes in the store
  (`pipeline/make/prepare.py`). The key covers the node's name, its arguments (the footprints
  alone for `roofs.blocks`), its code and the functions and constants it reaches by name
  (`core.reach`), and the digest of the area's config. A trace lists the files opened under
  `config/` and `data/` (less stores and caches) and their digests. Only a version 2 trace
  with matching key and files and its result still in the store can answer.
  Before making a node the build empties the known loaders. If it finds an unclassified cache
  holding something it makes the value without keeping a new trace.
  `terrain.ground` and `kerbs.zebra` must open files or raise `NodeError`. `streetlife.place`
  and `roofs.blocks` take their inputs as arguments (`reads=False`) and may list none.
  In an ordinary arrondissement run every step takes the drawn ground through the same node.
  Its files count as reads even when the answer comes from the store.
  `AREA=paris11 uv run python -m pipeline.make.cells --audit` checks the parts and repeats each
  node call with empty loaders and no stored result. Look for changes in `audit_moved`
  (parts, including records) and `audit_nodes` (preparation).

- **The ground of an arrondissement** is its outline and 100 m round it (`grid.ground_of`), so that the far
  side of a border street and the fronts that close a view are there. If another area's downloads already
  cover that ground (every `extent.json` on disk counts, one set aside in a `superseded_<date>/` folder too),
  the area is cut from them and its plan fetches nothing: the 10th was built by itself from what the 10th
  and 11th had fetched together. `fronts: {photos: on_disk}` says the same for street photographs: read
  those there are, fetch none.
- **A cell is made from its parts.** `export.area_ready` passes the prepared values by name to
  `make_cells`. `pipeline/make/cells.py` checks and makes the parts of several cells at a time
  (`EXPORT_WORKERS`, by default two fewer than the machine's cores). A cell has some fifty parts, one for each building (`bldg`, or
  `imported` for a mesh from another maker), eighteen of its own (`arcades`, `spread`, `trees`, `furniture`, `life`,
  `metro`, `play`, `boats`, `stairs`, `parks`, `rail`, `quaymarks`, `bank`, `deckrails`, `ground`, `spans`,
  `pitches`, `kerbs`), then its mesh (`glb`, `out/cells/<name>.glb`) and a side file
  (`side`, `out/sides/<name>.json`) with its buildings, trees, posts and walls
  for collision, its lamps, its places and their hours, its parks, seats,
  decks and counts. A third output, `records`, describes the [elements of the cell](#finding-an-element).
  Neither the mesh nor the side file reads it. The start, bounds and water belong
  to the area and go in `out/sides/_area.json`. `pipeline/gather.py` writes the files the viewer reads
  (`cells/index.json`, `collision.json`, `hours.json`, `lamps.json`, `parks.json`, `life/seats.json`) from the side files, the
  same way for one area and for the map. A place is numbered inside its cell and the cell's line of the
  index says where its numbers start (`rows`), so the map has no limit on the number of places.
- **A part is made again only when what it read or the code it reaches changed.** Each part leaves
  a trace in `data/store/<area>/records/<rule>/<variant>/<key>.json`. It says what the rule read
  (the building's row, say, or the trees in that square), the digest of each answer, the rule's
  version and the fingerprint of the code it reaches by name, and the hash of what it gave. Up to
  eight traces are kept. Take a change back and an older trace can give the answer straight out of
  the store. A part made again that gives what it gave before makes nothing else stale. A mesh, side file
  or record file is written only when its bytes changed. Each is written beside the old file and
  moved into place, so a hard link on the map still gives the old file until the next compose.
  An object of the street plan is seeded by
  its own row in the furniture file, not by its place among those left after the cuts: a bin taken
  out of one gateway does not repaint every bench of the arrondissement.
- **When to check.** The runner takes away `out/cells/index.json` when a file of `interim/` (less
  plans and bookkeeping) or a hand file the export reads is more than half a second newer. With the
  index there, the export does nothing if the last build checked every cell and
  `data/store/<area>/gate.json` still agrees on the code (the export, its imports and
  `pipeline/make/*.py`), the libraries, the config, origin and city frame, the variant served and
  the names, sizes and times in `out/cells`, `out/sides` and `out/records`. The index is checked
  separately and `*.walls.json` belongs to `graffiti_rule`, so both are left out of that stamp.
  Otherwise the export checks every part. By hand,
  `AREA=<name> uv run python -m pipeline.export` always checks. `--at X,Y [--radius R]` (20 m by
  default) or `--cells 3_-2,4_-2` makes every part of those cells again, leaving the others to be
  checked at the next export. `--force` makes every part again.
- **One ground sheet.** Each area writes the heights of its street sheet at the lattice's corners
  (`out/sides/_ground.npz`). A corner inside an arrondissement's outline takes that arrondissement's
  height, in every area that draws it; past every outline, the first area by name. Two neighbours therefore
  draw the same ground along the street they share, and `compose` measures it: in the trial it
  checked 48 shared edges, none more than 5 cm apart. The map runs a part's export again in a
  process of its own if the part drew its margin on an older sheet of a neighbour's, has no build
  on record, lacks `out/records/about.json` or has files that no longer match its store's stamp.
- **Who owns a cell.** Along a border both neighbours make the cell. The map takes it whole from one: the
  part whose ground covers most of it, then the one whose outline holds its middle, then the one with more
  of its outline in it, then the first in `parts`. The map reads the owner's store. It takes the
  cell again when the owner, its refs (the hashes chosen for the mesh and side file) or the tables
  of shop kinds changed, or the saved side is missing. The mesh is linked where it can be, copied
  otherwise. The map links the owner's records, including those of the walls, the same way.
  Newer files in a part's `out/art/` or `out/records/` reopen composition even if no mesh or
  side file changed. The layer's `_made_from.json` is left out of this check.
  The map keeps the heights and seams, the ground classes and the shade picture by the
  owners and the digests of the files they are made from. It joins the water, markets, bridges and railway.
  The steps that need the whole (path check, viewpoints, mini map, métro, traffic, street life,
  quarters, doors, review) then run on the map. Each part keeps its own report.
- **What it costs.** The [warm runs with records](pilot/notes.md#proof) leave out `review`.
  Figures are seconds, the middle of three runs. “Check” calls the export directly, then runs
  the steps after it. For the map that is `make.map`, its later steps and the viewer build.
  The map's edit times include the 11th's run, the map's run and the viewer build.

  | Area | Unchanged | Check | Height | Door |
  |---|---:|---:|---:|---:|
  | 3rd | 2.8 | 12.1 | 23.2 | 12.8 |
  | 4th | 3.1 | 26.7 | 45.0 | 27.7 |
  | 10th | 3.4 | 21.2 | 40.1 | 29.7 |
  | 11th | 3.0 | 21.2 | 48.0 | 22.6 |
  | Map | 3.2 | 4.7 | 60.7 | 35.7 |

- **What the store keeps.** Each different answer goes into `objects/` by its hash. A build deletes
  none. `AREA=<name> uv run python -m pipeline.make.store size` counts them and their bytes, records,
  traces and refs. In place of `size`, `sweep --dry-run` says what would go and the bytes it would
  free. `sweep` removes objects no longer named by any trace, ref, variant or map's keep file.
  Never sweep while a build of that area runs.
- **What was given up.** A cell on a border is drawn whole from one arrondissement's build, the buildings
  of the neighbour that stand in it too. Each build reads the fronts on its own ground from the photographs
  on disk and may choose other photographs than its neighbour did, and the share of brick among the fronts
  nobody read is each arrondissement's own. So a front can draw another variant of its period than it did
  when the three were one area: about one read front in thirteen does, in the 3rd and the 11th. It is still
  a front of its period. At the edge of the map the 100 m of ground past the outline is drawn, not walked.
- **Not done yet.** The registers and footprints are still fetched by an area's own box when no area on
  disk covers it, not by a fixed tile. The viewer still loads collision, hours and lamps for the whole map
  at the start (13 MB today, 12 of them collision); the side files are what it would stream from instead. The published demo is
  on GitHub Pages, which holds about 1 GB: at 0.7 MB a cell that is some 1,400 cells, a third of the city.

To add an arrondissement: write `config/areas/paris<N>.yaml` with `outline: {kind: district}` and
`grid: city`, get its plan agreed, run it, check it by itself (the viewer and every check script take
`AREA=paris<N>`), write its bridges and stations, then add its name to `parts` and its number to
`arrondissements` in `config/areas/paris.yaml` and run `paris`.

### Finding an element

Every element has a lasting id and one record in the cell that owns it. To find the file and
entry behind something seen in the viewer, give its id or a point in the viewer's metres
(`?x=…&y=…`). These examples use the Paris map.

```
AREA=paris uv run python -m pipeline.records bridge:78327546
AREA=paris uv run python -m pipeline.records --at -947.7,-1111.9 --n 3
```

A point gives the nearest elements with distances and prints the first one's record. Outlines
containing the point come first, smaller ones before larger ones. Add `--kind shop` to narrow
the search. The command gives the source and licence, the drawing rule or the hand file and
entry for each feature. It looks up the line when asked. `--json` leaves the origins in their short form.
Use `--count` for totals by kind and the size on disk.

| Under `out/records/` | What it holds |
|---|---|
| `about.json` | Sources and licences, each kind's usual origins and what to edit |
| `<cell>.json` | The export's `cell` pair and `records` array, one element per line |
| `<cell>.walls.json` | The same for works on walls, where `graffiti_rule` placed any |

A record gives `id`, `kind`, `at` and, where known, `name` and other ids (`alt`). `drawn` says
what was drawn and `from` gives exceptions to the kind's usual origins. `on` names a building,
`of` the element this one belongs to. Building and model footprints come from `collision.json`.
Continuous ground and tracks have no individual records. Faults stay in `interim/issues.json`.
The viewer does not load the records and the site's build leaves them out.

- A building keeps IGN's id with its piece number. If IGN reissues it, look up the old id.
  The command tries the national building id (RNB), then looks within 6 m of the old position.
  `data/areas/<name>/retired.json` covers only what was built on this machine. For an id from
  elsewhere give `--rnb <id>` or `--near X,Y`. The answer says how it found the building.
- A shop keeps its OpenStreetMap id where it has one. The City's survey key (`survey_id` in
  `shops.gpkg`) is a second name for a match. A shop known only from the survey gets a new
  id if its sign, trade code or address changes.
- An element placed by rule and named by its place (`@x,y` in Lambert-93, to the centimetre)
  gets a new id if the rule moves it. The command looks within 3 m for a possible match.
  List order can still change the paint on a bench, a park or a métro entrance.

For a new kind, add its entry in `KINDS` and its function in `ready` in `pipeline/make/records.py`.
Choose an id independent of list position and settle any `id_collision`. For works on walls
the keys come from `graffiti_rule.records`. When two different elements share a key the step
keeps both, numbering the second `~2`. On the map `compose` reports repeated ids across cells.

## The area config

`config/areas/<name>.yaml`. Only `arrondissements` and `outline` are required.

| Key | Meaning | Default |
|---|---|---|
| `title` | Page title | the name |
| `arrondissements` | List of arrondissement numbers the area lies in. Clips the outline, and bounds the OpenStreetMap extract when that is taken for the arrondissement. | required |
| `district_km2` | Expected district area; the run stops if the download is more than 3 % off | no check |
| `outline.kind` | `around` (disc: `centre`, `radius_m`), `hull` (convex hull of `stations` and `streets`, grown by `buffer_m`), `district` (the whole of the arrondissements listed), or `polygon` (`file`: GeoJSON in WGS84) | required |
| `outline.limits_km2` | Smallest and largest area accepted | `[0.05, 1.5]` |
| `origin` | `{station: ..}` or `{lon: .., lat: ..}`: the local origin (x = y = 0) | the outline's centre or first station |
| `grid` | `city`: the cells, the frame and the datum are the city's (`config/city.json`), not the area's own; the area's ground is its outline and 100 m round it, and `origin` only says where the walker starts. An arrondissement that is to join the map needs it. | the area's own frame, cells folded in at its edge |
| `parts` | A list of areas on the city grid: this area is a map put together from them (`pipeline/compose.py`), and runs only the steps that need the whole. Its `arrondissements` are theirs. | none: the area is built from its downloads |
| `start` | `{street, cross, inset_m}`: start on a street, a few metres in from a corner. Or `{x, y, yaw}`. | on the nearest clear pavement of the named street nearest the origin |
| `walk_to` | List of `{station: ..}` and `{street: ..}` the path check must reach from where the player starts | every métro station in the area and its three longest named streets |
| `osm.bundles` | OpenStreetMap bundles to ask for besides `base` and `shops`. `water`: canals and basins mapped as relations, locks. `art`: every node, way and relation tagged `tourism=artwork` (murals, graffiti walls, mosaics, sculptures, installations), which the `artworks` step lists. | none |
| `osm.extra` | A list of Overpass selectors of your own, such as `way[bridge]` or `relation[type=bridge]`; they make one more query | none |
| `osm.scope` | `area`: ask Overpass for the neighbourhood and 200 m round it. `arrondissement`: for the arrondissements listed and 100 m round them, shared by every area in them. | `arrondissement` where that extract is already on disk or the outline names stations or streets, else `area` |
| `landmarks` | `auto`: every landmark IGN names in the area gets a model fitted to LiDAR (`pipeline/landmarks.py`). `saint_ambroise`: the one model written by hand (`pipeline/church.py`). A list may hold both. | none |
| `markets` | `false` leaves out the open-air markets (`pipeline/markets.py`); their register is then not in the download plan. | `true` |
| `greens` | `false` leaves out the City's register of green spaces (`pipeline/greens.py`): which gardens are fenced is then read from OpenStreetMap alone, and the register is not in the download plan. | `true` |
| `bdcom` | `false` leaves out the city's survey of shops (`pipeline/bdcom.py`): the places are then OpenStreetMap's alone, without house numbers, and the survey is not in the download plan. | `true` |
| `busyness` | `false` leaves out the usual week of traffic (`pipeline/busyness.py`); its three registers are then not in the download plan. | `true` |
| `graffiti` | `true` asks for the City's reports of graffiti ("Dans Ma Rue", `pipeline/graffiti.py`): one line more in the download plan, and the `graffiti` step writes where graffiti is reported. Off, the step does nothing and writes nothing. | `false` |
| `eras` | `false` leaves out the period of each building (`pipeline/eras.py`): every front is then drawn by the one old rule. | `true` |
| `stairs` | OSM (`highway=steps` that touch a lower quay), LiDAR HD for a draft, `config/stairs.yaml` | `stairs.json`: each stairway of a river's lower quays with its line, width, landings and sides; which have no entry, which are left out and why | **by hand, one entry a stairway**, as a bridge's file; `draft` measures a first one. The export sets its two levels on the drawn ground |
| `boats` | OSM (`leisure=marina`, `mooring=*`, `man_made=pier`), the water's levels, the stairways | `boats.json`: floating piers with pleasure boats, barges along the river ports, barques | **all by rule and by lot from the OpenStreetMap id of the port**: where boats lie is mapped, no boat is surveyed; plain stand-ins without a name |
| `fronts` | `false` leaves out the reading of fronts from street photographs (`pipeline/fronts.py`): every building then draws its period's variant by lot, and the photographs are not in the download plan. `{photos: N}` sets how many photographs the area may fetch; those already on disk from another area cost nothing and are not counted. `{photos: on_disk}` fetches none: for an area cut from ground already photographed. | `true`, 900 photographs per km² of ground no other area has photographed |
| `hours` | `false` leaves out the opening hours (`pipeline/hours.py`): every place is then drawn open at all hours, and every terrace out. | `true` |
| `statues` | `false` leaves out the statues, busts and Wallace fountains of the registers (`pipeline/statues.py`). | `true` |
| `audits` | Optional steps. `panoramax` (the photo-coverage audit of the first handoff); `reference` (a few street photographs of dated fronts, to look at when the rules for the fronts are drawn: `pipeline/reference.py`). | none |
| `flyover` | Keyframes `[seconds, x, y, z, look-at x, y, z]` for `?fly=1` | no flight |
| `layout: legacy` | Popincourt only: its files stay where they were before areas existed | |

Where files go: `data/raw` holds downloads shared by all areas (LiDAR tiles, aerial squares, street
photographs, the OpenStreetMap extract of an arrondissement, the request ledger); `data/raw/areas/<name>` holds downloads cut to the
area's bounding box, its own OpenStreetMap answers among them (`osm/<bundle>_<fingerprint>.json`, and
`osm/reach.json`, the shape they were asked for); `data/areas/<name>/interim` and `.../out` hold the
rest, with the plan, the agreement (`consent.json`), the runner's record of each step (`run.json`) and
the report in `interim`. Under `out`, `cells/` holds the meshes, `sides/` the lists and counts gathered
for the area, `art/` the paint on walls and `records/` the [element records](#finding-an-element)
by cell. The site's build leaves out `sides/` and `records/`. The origin is written
to `config/areas/<name>.origin.json`; the city's is `config/city.json`. Nothing under `data/` is committed.

## The steps

`uv run python -m pipeline.run --list` prints them. All geometry is Lambert-93 (EPSG:2154); the
viewer's frame is metres east and north of the origin.

| Step | Source | What it gives | How |
|---|---|---|---|
| `district` | Paris open data, arrondissements | The district outline | downloaded |
| `osm` | OpenStreetMap (Overpass): one query per bundle, for the neighbourhood or for the arrondissement | Streets, stations, parks, amenities, bridges; shops; water mapped as relations and locks where asked for | downloaded once, cached for good |
| `test_area` | config + OSM | The walkable outline, the origin | by rule from the config |
| `bdtopo` | IGN BD TOPO (WFS) | Building footprints | surveyed |
| `lidar` | IGN LiDAR HD | Ground model on a 2 m grid; building points | measured; cells more than 0.5 m off the median of their 26 m surroundings are dropped as faults and filled from their neighbours |
| `volumes`, `infill` | Paris "Volumes bâtis" | Low buildings BD TOPO misses | added only where LiDAR confirms them |
| `heights` | LiDAR HD, BD TOPO as fallback | One height per building | measured (90th percentile of roof points) |
| `eras` | IGN BD TOPO (`date_d_apparition` of the footprints already on disk; nothing is downloaded) | One of eight periods per building (to 1850, 1851–1870, 1871–1894, 1895–1914, 1915–1939, 1940–1974, 1975–1999, since 2000); `eras_stats.json` counts them | **year as IGN gives it, six times in ten a round decade; a building with no year (four in ten in the 11th) takes the period of the dated building it shares the longest wall with, else of most of the dated buildings within 45 m, else the commonest of the area, and is marked `assumed`** |
| `reference` (optional: `audits: [reference]`) | Panoramax: one catalogue search per spot (`api.panoramax.xyz`), then the photographs from the instance each is kept on (IGN's and its storage, OpenStreetMap France's) | Up to 42 street photographs at 18 spots where the dated buildings on both sides are of one period, under `data/raw/.../reference/`, with an index of where, when, by whom and under which licence | **spots by rule from the dated buildings; the photographs are looked at by whoever draws the rules: no step reads them, nothing is traced or measured from them, they are never shipped; at most 300 are kept** |
| `roofs` | LiDAR HD | Eave, mansard break and upper roof height per building | measured; shape by rule (roofs slope back from the block's outline) |
| `trees` | Paris tree register + LiDAR HD | Position and genus; height and crown | position surveyed, size measured |
| `furniture` | Paris street plan, lighting register | Bollards, benches, bins, kiosks, shelters, lamps | position surveyed; **type guessed from the size of the plan symbol** |
| `groundcover` | OSM, LiDAR HD, IGN orthophotos | Lawns, beds, sand, water, play surfaces | mapped where OSM has it, otherwise classified |
| `parks` | OSM (parks, gardens, barriers, gates, paths, pedestrian crossings), the City's register of green spaces (`espaces_verts`: fenced or not, open day and night or not, the outline), its register of the gardens' posted hours (`ilots-de-fraicheur-espaces-verts-frais`: each day of the week, for the season it names), IGN footprints, the LiDAR's low vegetation | Every public park and garden of 250 m² or more behind a fence: where the fence runs (its outline, less where a building is the boundary), a hedge behind it, its gates, its hours. `interim/parks_open.json` gives the outlines of gardens without a railing and why they have none. A garden the register says is fenced is fenced, whatever OpenStreetMap maps; one it says has no fence is left open unless OpenStreetMap maps the fence; one it says is open day and night keeps its railing, and its gates stand open. Where OpenStreetMap maps only the planted beds of a garden (the squares down the middle of the boulevard Richard-Lenoir), the register's outline is the railing. Round a promenade or a mall (the register's category) the railing is the low one, to the waist, on a kerb, and what stands behind it is the shrubbery as the LiDAR has it: masses of shrubs where there is vegetation between 0.5 and 2.5 m above the ground within 6 m of the railing, each mass its own height, none where the survey has none. In the cells: railings on a stone foot, the hedge, two piers a gate; the gate's leaves are the viewer's, open by day and drawn shut at closing, when the opening is closed to the walker too (a park one stands in stays open until one has walked out) and nobody of the street life goes in. Corrections by hand in `config/parks.yaml`, by OpenStreetMap id: `leave` for a garden mapped as public that is a house's own (no fence, no gate), `gates` for the real ways into a garden reached through the doors of a hand model, in place of those found by rule, `railing: low` or `high` against the rule. `greens: false` in the area's config leaves both registers out. **The check** (the garden rule): every garden is set against the register, and `audit` in `parks_stats.json` and the step's line of the report list the gardens fenced or left open on the register's word, those the register has that the map does not draw, those the model fences that the register does not know, and those whose gates were set by rule; `python -m pipeline.parks look "<name>"` sets the street photographs taken along one garden's railing on a sheet (at each gate by rule and every 40 m of fence, the nearest photograph already on disk, turned towards the railing; kept under `data/raw/areas/<area>/parks/look/`, never shipped), from which the real gates are read and written into `config/parks.yaml` | the outline, the barriers and the gates are mapped; a gate is also set wherever a mapped path crosses the outline; where none is mapped, **by rule** where a pedestrian crossing comes up to the railing (two that come up to the corners of one end share a gate in the middle of that end), moved to the nearest break in the shrubbery within 10 m, and failing a crossing one gate on the side nearest a street: the register has no gates, so these are likely places and not surveyed ones (`gates` in `config/parks.yaml` gives the real ones); that a promenade's railing is the low one is a rule drawn from the photographs of one boulevard; a named square, jardin or parc is fenced whether or not OpenStreetMap maps the fence, since in Paris they all are; the hedge is by rule; **the hours are the City's where its register has the garden**, for the season the register names (a few months: the file on disk is the season of the day it was fetched, and the viewer uses it only while the map's date lies in it); outside that season, and for a garden it does not list, they are **by rule**: open at 8 (9 at the weekend), shut at an hour that follows the sun, month by month (17:00 in December, 21:30 in midsummer), which is the City's usual timetable and not each park's own |
| `playgrounds` | OSM, already on disk (`leisure=playground`, `leisure=pitch` with its `sport`, `leisure=fitness_station`, `playground=sandpit`), the trees, the street furniture, IGN footprints | What stands on each playground and games ground: spring riders, a slide, a swing, a climbing frame with its tower, a seesaw, a roundabout, by the playground's size; the plank border of a boules ground; a post, a board and a ring at each end of a basketball court; table-tennis tables; small goals; pull-up frames; the low border of a sandpit; on a skate ground (`sport=skateboard`), a flat rail on a pad, low granite blocks, a slab and steps by lot, or the pieces a hand layout in `config/skate.yaml` names for that ground (`pipeline/skate.py`: a pyramid, a star block, curved ledges, a long bench, a stepped platform, each placed in the ground's own frame). Each piece is drawn in its cell and closed to the walker (`pipeline/playgrounds.py`) | **the ground is mapped; every piece, its place, its turn and its colours are by rule and by lot** (seeded with the ground's OpenStreetMap id, so a piece stays where it is from one run to the next): the City has no register of play equipment, and OpenStreetMap maps a swing or a slide one by one in few places. No maker's model is copied |
| `water` | groundcover + LiDAR HD | The level of each stretch of open water (a basin, a lock chamber) | measured on the water where the survey has returns off it, else on a dry floor (a drained lock, an empty basin), else set between the stretches beside it, else 0.15 m under its bank (a pond, a water mirror) |
| `railway` | OSM, already on disk (`railway=rail` not in a tunnel and not below ground, `landuse=railway`, `railway=platform`, mapped walls) | The tracks above ground, the land they lie on and the platforms beside them: `railway.json`. Near it the export draws the ground on two levels (`terrain.py`): the streets on their sheet, level to the edge, and the tracks on their bed, with ballast, two rails and sleepers along each track and a low slab for each platform; a retaining wall with a parapet where the two meet, a dark mouth where a track runs in under a street; the bed closed to the walker | mapped; the gauge, the sleepers, the fence and a platform's height are by rule |
| `bridges` | OSM (`man_made=bridge` outlines; roads and paths tagged `bridge` that no outline covers) + hand files in `config/landmarks/` | Each bridge of the area with its name, kind, length and width; which have a hand model, which are left out and why | found by rule; **the hard rule is a hand model for every bridge: the step fails while one has none**, see below |
| `shops` | OSM; Apur's BDCOM 2023, the survey on foot of every ground-floor premises with a shop window (`pipeline/bdcom.py`) | OpenStreetMap's places first; then the survey's premises it has not got (the same place when the two are within 30 m and share a word of their names, or at the same door with the same kind of trade; no more places at an address than the survey counted there, so that a shop that changed hands since 2023 is not drawn twice), and for each place the two share its house number and street. `interim/shops.gpkg` keeps the survey key in `survey_id`. Each place with one of twelve front types and a name (the viewer draws bakeries and galleries from tables of twenty and sixteen designs respectively, chosen by the shop's hash and the building's period). Ordinary shops, food shops and services also keep their trade and its source when known (twenty-four trades with three fronts each, below). The export hangs a blind (the canvas awning of a café) over the fronts of cafés, restaurants, bars and food shops: its roller in a box on the wall, the canvas with the place's name on its valance, out while the place is open and rolled up when it shuts; at a street corner a café's blind goes on round the corner. And it sets the street's name on the wall at each corner of two named streets: a blue enamel plaque in a green frame, the arrondissement in its cap. **Under an arcade**: the houses round a square with arcades are a hand model, which has no fronts of its own, so the wall at the back of each of its `galleries` is drawn as a ground floor of the oldest period, one front per house (`house: <arches>` in the gallery's line; `clear`, the height under the vault, 4.2 m; `fronts: false` leaves a gallery bare), and the places that stand behind it take their bays there as on any street front (`export.add_arcade`) | position and name mapped; front type by rule; **which places have a blind, its depth and its colour are by lot; a plaque's name is that of the nearest named street running along the wall (OSM), its place on the wall by rule** |
| `hours` | OSM (`opening_hours` of the places the shops step keeps; nothing is downloaded) | A weekly table for each place; the export numbers each front, name and terrace with its place and writes `hours.json` (tables, places) and, in `collision.json`, which outlines are terrace tables (`timed`) | **hours mapped for about half the places; the others take the hours of another place of their kind, and are marked `assumed`**; a terrace's place: the nearest café within 15 m, by rule |
| `streetlife` | Paris terrace permits, on-street parking register | Terraces, bicycle racks, parked cars | **permit address and size from the register, nine layouts by street geometry, eight furniture sets weighted by nearby shops, parking occupancy drawn by lot**. Closed terraces are omitted. A front of `config/shopfronts.yaml` may lay its place's terrace out by hand instead, its permits then left out ("Shop fronts by hand"). Under an arcade the ground is the houses' own and the register stops at the arches: a hand file may give its `galleries` (each the line of its arches, the gallery on the left of the line, its `depth`, its `arches` counted between the end piers), and a café or restaurant that OpenStreetMap gives `outdoor_seating=yes` and that stands behind one (12 m at most; further, it opens onto a court) has its tables under the vault, on the arches of one house: a row at the wall, a row behind the piers, the walk between them free, a row under parasols outside where the pavement has the room, cloths to the ground, a valance in each arch, bay trees in tubs, a lantern under the vault. **Which arches, and all the furniture, are by rule; only the place and its seats outside are mapped** (`config/landmarks/place_des_vosges.yaml` is the example) |
| `statues` | Wikidata (public sculptures with a position: three small SPARQL questions per area) + Paris drinking-fountain register (Wallace fountains) + optional corrections in `config/statues.yaml` | A stand-in for each statue, bust and Wallace fountain: a pedestal and a plain figure in one of a few poses | **position and what it is: from the registers; every size, most poses and the way it faces: by rule** |
| `artworks` | OSM, the `art` bundle (`tourism=artwork`; nothing is asked when the area does not list the bundle) + the statues of the step before | `interim/artworks.json`: one entry per work with its OpenStreetMap id, its kind (mural, graffiti, mosaic, sculpture, statue, installation, relief, other, from `artwork_type`), name, artist, year, the tags worth keeping (wikidata, Commons, material, sizes, direction), its place in Lambert-93 and in the viewer's metres, and for a wall work the nearest building wall within 6 m one can see (the footprint, the point on the wall, the way it faces); works the statues step places (and every Wallace fountain), the métro entrances and Guimard railings OpenStreetMap often tags as artworks, and works in the round inside a landmark's model are counted and left out. Also left out and counted, each with its reason: every work of Invader (by its artist, its website or its name, `PA_732` and the like: "Invader's: a project of its own"), and a painting indoors (by one of the eighteenth-century painters of the Hôtel de Soubise and the like, or a mural mapped more than 3 m inside a footprint: "a painting indoors"). `AREA=<name> uv run python -m pipeline.artworks` prints the counts by kind and artist and every wall work; `--answer <file>` reads another Overpass answer and writes nothing. **Draws nothing by itself: the export does not read it; the `graffiti_rule` step draws the works `config/artworks.yaml` describes on the walls it found** | **what and where: mapped by OpenStreetMap's contributors; the wall: by rule (the nearest one not shared with a neighbour, turned towards `direction` where it is given)** |
| `graffiti` | Paris open data, "Dans Ma Rue - Anomalies signalées" (`dans-ma-rue`, ODbL): the reports of the type "Graffitis, tags, affiches et autocollants" in the area's arrondissements, the previous year and this one (only with `graffiti: true`) | `interim/graffiti.json`: `{"years": [...], "points": [{"at_m": [x, y], "wall": n, "shutter": n, "furniture": n}]}`, one entry per place in the viewer's metres, reports within 2 m added up by support; `out/graffiti_stats.json`: reports read, kept by support, left out by reason and by sub-type, the densest places with their address, counts by quarter. `AREA=<name> uv run python -m pipeline.graffiti` prints them; `--answer <csv> [--to <file>]` reads another answer in the same format and writes only to `--to` | **reported** by Parisians and the City's agents: where graffiti was found and cleaned off, on what (a wall, a shop's shutter, street furniture); by rule: which sub-types count as which support, and that posters only, paint on the ground, hateful inscriptions and works of art are left out. It says where graffiti comes back, not what is on the walls today |
| `landmarks` | IGN BD TOPO (named places, bell towers) + OSM (which railway stations stand in the area) + LiDAR HD + hand files in `config/landmarks/` + the statues of the step before | A model for each church, town hall, museum, big venue and free-standing monument; a railway station where a hand file models it; the statues stood on the ground | which buildings: surveyed; walls and roof shape: measured; what is on the walls: by rule; a hand file overrides the fit |
| `fronts` | Panoramax: the catalogue's metadata for the area (the weekly GeoParquet export, read remotely by bounding box), then photographs taken all round at 2048 px from the instance each is kept on | For each building it could read: red brick or not (periods 1895 to 1939), which of the period's four washes, which of its four bay widths (`fronts.json`); the share of brick among the read fronts, which the unread ones of those periods then follow | **which photographs: by rule, with no download (4 to 30 m before a front, near square, nothing built in the way, leafless months and few tree crowns first, two views a building, photographs already on disk before new ones, never more new ones than the allowance); the reading: plain image arithmetic on the front set square by the footprint and the roof profile. A front not read keeps its variant by lot. No photograph, crop or sampled colour is shipped** |
| `export` | all of the above, plus `kerbs` (Paris street plan: pavements, reservations, islands, separators, crossings, cycle tracks) and `metro` (OSM) | The cells (GLB, 150 m grid), made from their parts through the store (`data/store/<area>/`), several cells at a time. A part is made again only when what it read or its code changed, a mesh, side file or element record file written only when its bytes changed. Collision and the index are gathered from the side files, the heightfield and start point written for the area. The ground is the street sheet (`terrain.py`, under "The railway"): every street of the map at the level of the returns on its own axis, and the ground model drawn again round the stretches it had more than 0.3 m off | see below |
| `compose` (a map with `parts` only, in place of every step from `bdtopo` to `export`) | the parts' stores and their files on disk | The map put together from the parts' stores, each cell linked from the part that owns it; its index, collision, hours, lamps and parks gathered from their side files; the heights, the shade, the water, the markets, the bridges and the railway joined; `compose.json`: which part gave which cell, what changed since last time (the digest of each mesh and side file), how far apart two parts' grounds are on each shared edge. A part whose margin or cell files are out of date is exported again first | by rule (who owns a cell: above); a shared edge more than 5 cm apart, or a cell no part made whole, is a fault |
| `pathcheck` | the shipped collision | Can the targets be walked to from where the player starts, without crossing a building or open water; is every bridge crossed; is any street cut off or closed off; `walk.png`, the map of it | checked, and repaired where it can be (below) |
| `viewpoints`, `minimap` | OSM | Six review views; the map, with open water | by rule |
| `transit` | OSM (stations, stop positions, tracks with the line's number, stairs), the path check | `metro.json`: the lines calling at each station, the stations of each line in order, and for each station a place to come up, at the head of one of its stairs | lines and order surveyed; the place to come up by rule (the walkable spot 2.5 m past the head of the nearest stairs) |
| `markets` | Paris open data (`marches-decouverts`), the shipped collision and ground classes, the ground model | `markets.json`: each market's pitch, its hours for each day of the week, what it sells, and the outlines its stalls close to the walker; `markets/<id>.glb`: its stalls, kept out of the cells because they come and go | pitch, days, hours and length of stall front surveyed; the stalls laid out by rule (rows facing across an aisle, fitted between the trees and furniture, no more front than the register gives) |
| `busyness` | Paris open data: the permanent traffic sensors (`comptages-routiers-permanents`, their stretches from `referentiel-comptages-routiers`) and the bicycle counters (`comptage-velo-donnees-compteurs`), the last eight weeks inside the area's box | `busyness.json`: for each counted stretch of street its line and its usual week (cars an hour for each of the 168 hours, Monday first, by the clock in Paris); the same for each bicycle counter; and the area's two mean weeks, 1.0 at the busiest hour | counted: the flows, hour by hour. By rule: an hour is the mean of that hour over the weeks; an hour never counted takes the same hour of the other days. Not counted at all: people on foot (the City publishes no count of them), and any street without a sensor, which is most side streets. It is a usual week, a day old at best, not the street as it is this minute |
| `life` | OSM (streets with their direction and lanes, pavements and crossings as mapped, bus stops with the numbers of their lines), the shipped collision, `busyness.json`, seat positions, church models and mapped bell towers | `life/*.glb` and `models.json`: the walkers (four poses of a stride and one standing), cars, vans, cyclists, a bus; `life/net.json`: the lanes (one to the right of the axis each way, stopping short of each crossing), the pavement paths, the lines and stops of the buses, the area's usual week. Seated figures, the chairs and benches in `life/seats.json` from the export, and the ringing points and pitches in `life/bells.json` (see above) | surveyed: where the streets and pavements run, which way a street goes, where the stops are, how busy a counted street is. By rule: a street no sensor counts takes a flow by its class; a bus line is the streets between the stops that carry its number, joined the short way, not its real course; people on foot follow a curve of the day, since nobody counts them; the viewer keeps the traffic within 300 m of the walker and the people on foot within 85 m, several times busier than the counts (which give a boulevard one car every quarter of a minute) and half as fast again as the town's limit, so that a street is never dead and a car still passes someone running; nothing obeys a traffic light, a car gives way to the walker and to anyone on a crossing. Two vehicles whose paths over a crossing come within about 3 m of each other take it in turn (after 4 s of waiting the one that waited goes next); nobody goes on to a crossing without room on the lane beyond it; a lane shorter than a car is part of the crossing, never stood on; a vehicle that has stood 10 s in a tangle out of the walker's sight is taken away. A car that reaches a dead end or the area's edge is taken away there. No trains yet |
| `quarters` | Paris open data (`quartier_paris`) | The quarters lying inside the area, each with an outline and a starting point | outline surveyed; start by rule (pavement nearest the métro station closest to the middle) |
| `doors` (after the export, which has already kept the shops clear of them, cut the passages of the gates that stand open and stood the gables of the timber houses) | `config/doors.yaml` and `config/houses.yaml` (hand files), the shipped collision, OpenStreetMap (the ways of a gate that stands open) | `doors.json`: each street door the hand file lists, set into its wall: the middle of its threshold, the way the wall faces, and what it is made of in the words the drawing has (its head, its surround, its paint, its leaves, what fills the head, what goes with it). Its place is the side of a building footprint nearest the City's address plaque that faces the way the entry says, within 16 m, with the door moved along it until it stands clear of the wall's ends; a gate that stands open (`open: true`) stands where its passage's way crosses the line of the front. With them, `kind: "house"`, the timber-framed fronts and the entresol rows of `config/houses.yaml`, each on the wall facing its way, moved along it until its width fits. A door or a house whose wall is not found is left out and named in the report | the address and the way the wall faces are looked up by hand; **what the door looks like was read off photographs by whoever wrote the entry, and is drawn, not surveyed**: its place along the wall is right to a few metres, its sizes are estimates |
| `shopfronts` (after the export, which has drawn them) | `config/shopfronts.yaml` (a hand file), `interim/shops_placed.json`, the shops | `shopfronts_stats.json`: which fronts of the hand file lie in the area, which were drawn in place of the rule's, which name a place the shops step does not have, which found no wall, and which are described but tied to no place yet (`untied`) | **what a front looks like was read off photographs by whoever wrote the entry, and is drawn, not surveyed** |
| `graffiti_rule` (after the export, which lists the walls) | `out/art_walls.json` and `out/art_edges.npy` (the export), `interim/graffiti.json` (the `graffiti` step: the City's reports of graffiti cleaned off), `interim/artworks.json`, `config/graffiti.yaml`, `config/artworks.yaml` | the layer: `out/art/<cell>.glb` and `out/art/index.json`, written only where they changed, never a cell ("Graffiti", below); `out/graffiti_rule_stats.json`: how many of each kind stand on each kind of wall, their triangles, the spots and the hand works and where each went; `out/graffiti_placed.json` and `out/records/<cell>.walls.json`; `AREA=<name> uv run python -m pipeline.graffiti_rule` prints the table | **all invented and placed by rule; how much where: a likelihood from the City's reports, not a census; the hand works: drawn from photographs looked at, on the wall OpenStreetMap's point lies on** |
| `shade` | heights, infill, roofs, landmarks, trees, ground model | `shade.png`: the height of the ground and of every roof on a 2 m grid, seen from above; `shade.json`: its place and scale, and the trees. The viewer works out the sun's shadows from it | heights as in the model; a landmark as a stack of its outlines; nothing thinner than 2.6 m |
| `review` (last; with `audits: [reference]`) | the reference photographs, the viewer (`web/scripts/review.mjs`, which serves the source and the cells as they are on disk) | A page setting each photograph beside the viewer's picture from the same place and heading, period by period (`data/raw/.../reference/review/index.html`, never shipped); `config/areas/<name>.review.json`, the decisions | **decides nothing itself: each period waits for a person's `accepted` or `refine` with a note (`AREA=<name> python -m pipeline.review --accept 2`, `--refine 2 "..."`; asked at a terminal). The step is "to look at" until every period is accepted. A decision is kept with the stamp of the pictures it was made on: each picture's stamp is that of the rules (`look.ts`), the photograph, and what the viewer loads round the camera (every cell within its load radius, mesh and side file, and there the shade picture, the heightfield, the decks, the hand-drawn doors, the markets; the lettering). A decision lapses when one of its pictures' stamps changes, and only the pictures whose stamp changed are taken again: a change of `look.ts` opens every period, a gate moved opens only the periods with a picture near it. What moves by itself (the street life, the clock) and the viewer's other source are not in the stamp, as before** |

Each step is shown with a picture of what it produces in the [README](../README.md#how-it-is-built).
`python -m pipeline.report` says, a line a step, what each made for an area and what needs a look.

### Faults: found, repaired, or handed to you

Steps check their own work and say what they find in one list (`pipeline/issues.py`,
`data/areas/<name>/interim/issues.json`). The report prints each fault under the step that found it.
A fault is **repaired** (the pipeline put it right, and the entry says how), **open** (it needs a
person, and the entry says what to do) or **noted** (a limit of the data). A step with an open fault
is `look`. Places are given in the viewer's metres, and the page gives the address to open there.

| Found by | Fault | What the pipeline does |
|---|---|---|
| the runner | the outline in the config is not the one the area was built for | clears the area's derived files and builds again (`--rebuild` forces it); downloads are never touched |
| the plan | the outline has grown past the ground the area's downloads were cut to (`extent.json`) | sets the files cut to the old extent aside in `superseded_<date>/` and lists them as to fetch: the run asks before fetching |
| the runner | `out_of_date` under the rule by time (landmarks newer than the cells, for instance) | removes the old output. The export checks every part and makes those whose reads or code changed. Watched steps go by [their records](#what-the-runner-keeps) instead. |
| the runner | `cache_untapped` | open. Class the cache named at the end of the run in `pipeline/caches.py`. |
| the runner | `kept_wrongly` | open. The audit names the step and file. Find the missing read and record it. The run exits 1. |
| every download | a gateway error (502, 503, 504) | asks again after 20 s, then 60 s (never OpenStreetMap, whose queries are sent once) |
| `parks` | a park with no gate or path mapped on its outline | sets a gate where a pedestrian crossing comes up to its railing, or one on the side nearest a street |
| `parks` | a garden OpenStreetMap maps with no fence, or only as its planted beds, that the City's register says is fenced | fences it, along the register's outline where OpenStreetMap has none |
| `parks` | a public garden of the City's register that the map has no garden for, and that the register does not fence | noted: open ground, drawn as the street plan and the aerial photograph have it |
| `parks` | gates set by rule | repaired, and listed to be looked at: `python -m pipeline.parks look "<name>"`, then `gates:` in `config/parks.yaml` |
| `playgrounds` | a playground or a games ground with no room for a piece (trees, benches, a ground too narrow) | noted: drawn with the pieces that fit |
| `parks` | a gate that falls on a corner of the park's outline, where its two piers would stand too close to pass | slides it along to the nearest straight stretch that looks onto open ground and a street |
| `water` | a stretch of water with no return off its surface | sets it between the stretches beside it, or under its bank |
| `bridges` | a bridge without a hand model | **the step fails and the run stops**: names the bridge and the command that drafts its model |
| `bridges` | a bridge model that is still the draft made from the survey; a bridge left a plain deck (private, beyond the outline, or named in `config/bridges.yaml`) | open: look at it in the viewer and finish the file; noted, with the reason |
| `landmarks` | a town hall on its fitted model; a railway station with no hand model; a named place with nothing to fit | open: names the file to write (both); noted |
| `export` | railings and barriers of the street plan across a bridge; objects standing in open water; pavement posts just off the kerb | takes them off; leaves them out; stands them back on the pavement |
| `export` | the street's own furniture inside a railed-in garden (bollards and posts of a street the garden was laid out on), anything of the street plan in a gateway, a hatching filed as a railing | takes them out: the plan is older than the garden, or the object would shut its gate |
| `export` | rows of the street plan's small round symbol in a garden, two metres apart round every lawn (a litter bin, in a street) | draws each row as the lawn's low border, which the walker steps over; a post is joined to its nearest first, and joined again only to close a ring round a lawn, so that two rows close together are not laced into a trellis |
| `export` | a tree that the survey alone found, standing on a statue, a column or a fountain that has a model | leaves it out: it is the monument |
| `landmarks` | an unnamed monument of IGN's fitted within 3 m of a model placed by hand | takes it out: it is the same monument, read off whatever stood beside it |
| `pathcheck` | the start stands on ground that leads nowhere | moves it to the nearest pavement of the main walkable ground |
| `pathcheck` | a strip of street inside the outline that no street inside it leads to (the outline runs along a street) | leaves it out of the walk, with any station on it: no target, no map marker, no viewpoint there. Moving the outline's edge is still cleaner |
| `transit` | a station with no stairs mapped near it | brings the rider up on the pavement nearest the station's point |
| `transit` | a station no track with a line's number passes | noted: it is on the map, and no line calls at it |
| `transit` | a station with no ground near it that can be walked away from | open: says which |
| `eras` | no building of the area carries a year | noted: every front is drawn by the one old rule |
| `fronts` | buildings with an open wall that could not be read: on no photographed street, hidden from every camera, or showing too little wall (leaves, sky, night, a wall the footprint misplaces) | noted, with the count of each: they keep the variant of their period drawn by lot |
| `fronts` | the allowance of new photographs used up with buildings still short of a view (an area set beside others, whose allowance counts what they left on disk) | open: `fronts: {photos: N}` in the config allows more; set `fronts/choice.json` aside so that the step chooses again, and plan |
| `fronts` | a photograph the catalogue lists that its host no longer has | noted; it is not asked for again (`fronts/gone.json`) |
| `reference` | a photograph kept on a host that is not one of the photograph hosts (`consent.PHOTO_HOSTS`) | skips it and names the host in the index: nothing is fetched from there |
| `review` | a period on the review sheet with no decision, or one that lapsed because one of its pictures changed (the rules, or what stands round its camera) | open: names the sheet and the command to decide |
| `review` | a period decided `refine` | open, with the note, until the rule is changed and the period accepted |
| `review` | the viewer's tools are not installed, or it could not take its pictures | open: says what is missing |
| `hours` | an `opening_hours` value that cannot be read (words, holidays only, a rule by the sun) | the place takes the hours of another place of its kind; the report says how many |
| `hours` | more places in one area than a front can be numbered with (16,383; a map put together from parts has no such limit, its places are numbered cell by cell) | noted: the places beyond keep no hours and are drawn open |
| `compose` | a part's ground sheet is older than a neighbour's it was drawn from | runs that part's export again, which checks every cell and makes the parts whose ground changed, then goes on |
| `compose` | two parts' grounds more than 5 cm apart on a shared edge; a cell no part made whole | open: names the cell and the parts |
| `export` | `out_written_elsewhere`: the stamp changed and a mesh or side file differed from the store's | repaired, written again from the store |
| `export`, `graffiti_rule`, `compose` | `id_collision`: two different elements share an id or an id occurs twice on the map | open. Correct the key or the owning cell so neighbours agree. Identical source rows numbered `~2`, `~3` within a part raise no fault. |
| `export` | the hours on disk are of another list of places than the shops step gives | noted: every place is drawn open until the hours step has run again |
| `markets` | a market held on a day for which the register gives no hours | gives it the hours of its other days, or 7:00 to 14:30 |
| `markets` | a pitch that mostly lies outside the walkable area | leaves the market out, and says so in the report |
| `markets` | fewer stalls fit on the pitch than three fifths of the register's length of front; none fit; a market with no day | noted; open: says where to look; open |
| `pathcheck` | a park behind its fence that cannot be walked into through any of its gates | open: look at its gates in the viewer (a garden in a courtyard the walker never reaches is only noted, and so is one behind the houses with no gate or path mapped, whose gate by rule looks onto a wall) |
| `pathcheck` | a footway over a lock, from one lower quay to the other; a bridge on railway land | noted: it stands where the walker cannot go, and is owed no crossing |
| `stairs` | a stairway of the lower quays with no entry in `config/stairs.yaml`; an entry still a draft | open: names the stairway and the command that drafts or draws it (`python -m pipeline.stairs draft`, `plan`) |
| `export` | a stairway whose two ends the drawn ground has less than 0.8 m apart | does not draw it (the quay wall stands unbroken there) and names it with the rise it found: its line is the wrong way round, stops short of the street or of the quay, or the flight is a few steps |
| `pathcheck` | a stairway of the lower quays that is not walked from its top to its foot | open: look at it in the viewer, correct its line, its width or its sides |
| `pathcheck` | a stretch of lower quay no ramp or stairway of its own comes down to | noted: this check cuts the quays at each bridge; the walker goes there under one |
| `pathcheck` | a street inside the area that cannot be reached; a bridge that cannot be crossed; open water that can be walked on; a target not reached | open: says where to look |

What is not checked is listed further down, under what does not carry over.

### Bridges: the rule is a hand model for each

A bridge cannot be read off the data the way a house can. LiDAR's ground stops at the abutments, the
footprints have no arch, and every bridge is its own design: an iron footbridge with stairs, a swing
bridge, a stone arch, a concrete girder bridge over twenty tracks. So the pipeline does not generate
one (`pipeline/bridges.py`). It finds the bridges of the area and holds each to a rule.

- **The rule is hard: every bridge has a hand model, and the `bridges` step fails while one has
  none.** The run stops there; nothing is exported with a bare deck in it. The message names each
  bridge and its OpenStreetMap way.
- **A bridge has its hand model** when a file in `config/landmarks/` names it with `bridge: <name>`
  (or the way's number). A bridge mapped in several pieces (a carriageway each way, a pavement each
  side) is one bridge: the file names one piece and lists the others under `with: [<way id>, ...]`,
  and its frame is that of the piece it names.
- **A first model is drafted from the survey**: `AREA=<name> uv run python -m pipeline.bridges draft
  <way id> [<way id> ...]` measures the bridge in the LiDAR returns and writes the file. Measured:
  where the deck starts and ends (the returns classed as bridge deck), its line of heights, its
  width, what stands along each edge and how high (nothing, a parapet, or a girder one walks
  beside), whether something stands over the deck (a viaduct: reported in the file, not drawn), and
  how far below the ground lies. By rule, and labelled so in the file: the pavements, every
  thickness, and all that is under the deck (abutments, piers every 22 m with round arches where
  OpenStreetMap says arch, every 28 m otherwise, one pier every 80 m under a deck hung between two
  girders). `python -m pipeline.bridges measure <way id>` prints the measurements alone.
- **A draft says `draft: true`.** It counts as a model, so the build goes on, and the report lists
  it as an open fault until someone has looked at the bridge in the viewer, corrected the file and
  taken the line out.
- **What the rule holds for:** a bridge with an outline of its own, or over open water or open
  railway. **What it leaves out**, each named in the report with its reason: a stretch of street that
  OpenStreetMap only tags `bridge` (over a covered canal, over the métro), left as the street it
  looks like; a bridge marked `access=private` or `no` (a station's service deck); a bridge wholly
  beyond the outline, in the strip built as a backdrop; and a bridge named under `leave:` in
  `config/bridges.yaml` (`leave: {<way id>: <why>}`), which is a person's decision. These stay plain
  decks: the ground at the level of the banks, walkable and bare, with the street plan's railings
  taken off them (`taken_off_bridge_decks` in `streetlife_placed.json`). A covered walk between two
  buildings (`indoor=yes`) is part of those buildings and not a bridge here.
- **Open water is closed to the walker** (`water` in `collision.json`), and the decks are cut out of
  it, so a bridge is the only way across. The mini map draws the water and offers no jump onto it.
- **The ground is smooth, and a bridge must meet it.** The ground model smooths a quay wall or a
  cutting's edge into a slope (`lidar.py`). Where the survey puts the foot of a bridge's steps on a
  terrace that the drawn ground has smoothed away, the file brings the steps down to the drawn
  ground and says so (`passerelle_michele_morgan.yaml`); the path check finds the cases.

A bridge's hand file is written in the bridge's own frame: `a` runs along it from its western end
(`from: east` turns it round), `c` across it to the left, heights above `ground` (the bank's altitude).
Four solids are made for bridges and run along that frame or, with `across: true`, across it:
`ribbon` (a strip on a line of heights: a deck, an arch rib; with `up_to: z` it is filled up to a
level top, the wall over an arch), `stairs` (treads between two heights; `down_to` makes the flight a
solid block of stone), `railing` (rails, posts and crossed bars) and `truss` (the same figure at the
size of a girder: `height`, a panel `every` so many metres, `fill: zigzag` for one bar a panel).
`stone: cream | ochre | white | grey | rose` picks the wash of the masonry.

The file also says what is walked on, under `walk`: a list of rectangles, each with a line of heights
along the bridge (`along: [[a, z], ...]`, `c: [c0, c1]` wide) or across it (`across: [[c, z], ...]`,
`a: [a0, a1]` wide). A deck, the steps up an arch, a landing, the steps down its side. The viewer
stands the walker on them (`decks` in `cells/index.json`), and the export closes their edge with a
wall line wherever it stands more than 0.45 m off the ground beside it, so the way on is where the
steps meet the quay and nowhere else. A modelled bridge has water under it; a plain deck is ground.

The examples: the canal's four arched iron footbridges with steps on their own line, one whose
landings are reached by steps along the quay (`passerelle_emmanuelle_riva.yaml`), its road bridges
level with the quays; and from the 10th, two bridges that carry a street over the tracks of the Gare
de l'Est between tall girders (`rue_la_fayette.yaml`, `rue_de_l_aqueduc.yaml`) and the two bridges of
the boulevard de la Chapelle with the métro viaduct's bowed spans over them
(`boulevard_de_la_chapelle_*.yaml`). Their heights were read off the LiDAR returns.
To check one on foot: `cd web && npm run build && node scripts/walk.mjs <area> x:y x:y ...` walks a
route in the built viewer and prints the height the walker stood at on each leg.

**No way off a deck but its ends.** The landmarks step opens a deck's edge where the survey's ground model beside
it comes within 0.45 m of the deck, and that model runs across a river at about the height of its bridges: the
sides of a span over the water or over a lower quay, and a deck standing higher than the drawn street beside it,
were left open, and the walker who pushed at one stood a storey down. The export shuts them again
(`export._deck_walls`): an edge is a wall too where what lies 0.6 m beyond it is the water or the railway's land, or
drawn more than 0.6 m under the deck (the lower quays' sheet over them), each such stretch run on half a metre
either way; nothing the landmarks step shut is opened. At a bridgehead the quay wall now runs on to 0.1 m of the
deck for both levels (it stopped 0.7 m short, and the walker passed through the gap onto the quay), its parapet to
0.5 m, where the bridge's own begins. The quays' second level (`low` in `collision.json`) reaches 5 cm past the
quay wall, drawn to 5 cm (it reached 0.2 m, drawn to 0.15, and took in the walker leaning on the parapet from the
street, who stood on the quay a storey down for as long as they leaned), and it stops half a metre short of each
end of a stairway's top, where the parapet ends and the flight's sides begin. In the viewer a deck is taken 4 cm
past its outline (`World.decksAt`): two pieces of one bridge meet edge to edge, each rounded to the centimetre by
itself, and in the crack between them the walker stood on nothing. `node scripts/bridges.mjs <outdir> <area>` is
the check: on every bridge it sets the walker down a metre inside each outer edge of its walked pieces, every metre,
and on every street a metre outside each edge of the lower quays, and walks them outwards (straight and at 35
degrees either way) with the viewer's own rules (`__probe`); a hole is where the level under them gives way by more
than half a metre in a step and they end more than a metre down, or where they stand over the water or the tracks
with no deck under them. A stairway's treads and a ramp are ways down, not holes. Each hole is printed with its
place, its bridge and its side, written to `holes.json` and pictured as from a phone held upright (`SHOTS=0`: no
pictures).

### What the export draws, and from what

- **Ground.** One mesh of flat triangles (7.5 m squares cut along a diagonal) read from the ground
  model; road, pavement, kerbs and everything standing on them are cut on those same triangles, so
  they meet exactly. The carriageway is the street space the City's plan leaves between surveyed pavements,
  reservations, islands and kerbed separators, within 9 to 17 m of a road OpenStreetMap maps for
  vehicles. Further than 14 m from any surveyed pavement it falls back to a width guessed from the
  road class. Crossing outlines are surveyed; their painted bands are by rule.
- **Buildings.** Footprint and height are real. Each street front stands on the ground in front of
  it: the upper floors keep one level, and on a slope the ground floor is stretched or squeezed, by
  1.2 m at most, so that doors and shop windows meet the ground along the whole front. **Everything on a facade is drawn in the shader by rule**: window bays (from a
  hash of the building), floor heights, doors. No facade is read from the real building.
- **Fronts by period.** The rule a front is drawn by is that of its building's period (`eras`): the
  width of a bay (`export.BAY_WIDTH`, which `bayWidth` in `web/src/look.ts` must repeat: 1.9 to
  2.3 m before 1850, 3.4 to 4.4 m for 1940–1974), the height of a floor, wall and roof colour,
  windows, balconies, doors. The period is real where the building is dated; what is drawn is the
  type of the period, not the building. The export writes it in the first colour byte of every wall
  and roof vertex beside the class, as class × 40 + period (0 for no period: the one old rule), so
  a cell exported before the step existed, whose byte is class × 40, is still drawn as it was. A
  landmark carries no period.
- **Street doors.** Every front built before 1915 has its door drawn as a piece of joinery in a stone
  frame, not as a dark panel (`gateRule` and `gatePart` in `web/src/look.ts`). Where the front has no shop
  in its door bay and the bay is wide enough it is a coach door: two leaves 2.1 to 2.8 m across, as tall as
  the ground floor allows, under a lintel, a segmental or a round arch; a plain moulding round it, or (before
  1850) channelled stone with a keystone, a cornice, a pediment; leaves with a kick board and fields, under
  nail heads, with iron fan grilles, with round-headed fields, or of planks; the head filled by the leaves,
  by a wooden tympanum, or glazed behind a lattice or an iron fan; wheel guards of stone or iron hoops at
  its feet, a knocker, brass kick plates, two round lights, a wicket cut into one leaf. Elsewhere it is the
  narrow door of a stair, with a barred light over it or none. All of that is **by lot** from the
  building's hash: an old street gets the variety of an old street, no door is the door of its house.
  Sixteen paints, eleven of them used by lot before 1850 and six after. A front since 1915 keeps its plain door.
  **Doors by hand**: `config/doors.yaml` lists doors that are known (68 in the Marais and on the Île
  Saint-Louis so far: the portals of the hôtels the monuments list names, at their addresses), each in the
  same vocabulary, with its own width and height; the `doors` step sets each into its wall and the viewer
  draws the four nearest the walker over whatever the rule had put there (the rule's own door is not drawn
  on that wall, and a window of the rule that the door's frame would touch is left out whole, never cut). The
  export keeps the shops of that building clear of it: a place whose bay the door and its
  stone frame (1.1 m either side of the opening) stand in moves to the nearest bay clear of them, and a shop
  front stops short of it; so the export reads where the doors stand, from `interim/doors_at.json`, which is
  written before it only when a door of the area is added, moved or made wider (a new paint does not make
  the cells again). What was given up: a hand door is as flat as the wall
  (no reveal, no carving: a mask, a relief or a coat of arms is a plain keystone or a plain cartouche, and
  nothing is lettered); it is one of the drawing's shapes at about the real size and in the real paint, not a
  portrait; a terrace the register gives that stretch of pavement still stands before it; the ground floor is
  3.7 m high on every front, so a door by rule stops under that and a hand door of 4 to 5 m rises through the
  band over it; and the doors of a building that has a hand model are that model's, not this file's.
  **Gates onto passages**: an entry with `open: true` is a gate that stands open onto a public passage
  (passage de l'Ancre, passage Vendôme, passage Molière, passage Saint-Paul, two entrances of the Village
  Saint-Paul). It stands where its passage meets the front (the threshold is where its OpenStreetMap way crosses
  the line of the wall, not the plaque), its stone and its head are drawn on the front (a band at least 0.36 m
  wide, in a deeper wash and a firmer line than a shut door's, so that the mouth reads from across the street), what of the opening
  the cut leaves on the wall (over the vault's soffit) is the vault's shadow, and its leaves, if the photograph
  shows them, are drawn folded back flat against the walls of the passage just inside the mouth (`gateLeaf`).
  Its `ways` are cut through the buildings by the export as any building passage (`export.passages`), though
  OpenStreetMap often tags them only `covered=yes` or `tunnel=yes`, which the export does not cut by itself:
  as wide as the gate's opening, with the soffit 0.2 m under where its head springs (never under 2.4 m), and
  run on past the mouth the gate stands at (past every end with `through: true`). A way OpenStreetMap closes to
  the public (`access=private` or `no`) is never cut: such a gate is an ordinary hand door, drawn shut as it was
  seen (passage Sainte-Avoie: a grille, `leaves: grille`, the vault dark behind it, `over: open`). Two new words:
  `leaves: none` (an opening with no leaves to be seen) and `over: open` (nothing in the head: the vault). What
  was given up: the cut is a straight corridor of one width with a flat soffit; a vault's curve, a column in the
  opening (rue de Turbigo), steps under the vault (passage Vendôme) and the lettering over the gates are not
  drawn; a gate nobody photographed (the impasse des Arbalétriers' street gate, the Village Saint-Paul's other
  passages, the street side of 187 rue du Temple) has no entry and its mouth stays a bare opening.
- **Timber-framed houses.** `config/houses.yaml` (`timber:`) names the houses whose timber frame shows to the
  street (11 and 13 rue François-Miron, with no. 13's flank on rue Cloche-Perce; 3 rue Volta; 12 rue des
  Barres on rue du Grenier-sur-l'Eau), each in the words the drawing has: its width, the stone or shop storey
  under the timber, the storeys of timber and the windows to a storey, the pattern (close studs and rails with
  St Andrew's crosses under the windows, long braces across the piers, studs only, or crosses with great X
  braces), the washes of the timber and of the infill, the jetty, a gable to the street, and what the wall shows
  over the timber where the block is taller than the house (render, or a steep slate roof with a dormer to each
  bay). The `doors` step sets each on its wall (the plaque or the middle of its front, the wall facing its way,
  moved along it until its width fits) and writes it into `doors.json` with `kind: "house"`; the viewer draws
  the four nearest over the front of the rule (`houseFront` in `web/src/look.ts`): the rule's ground floor,
  shops and all, stays under the timber's beam. A gable to the street is geometry: the export stands a triangle
  of wall on the eave of the front, its peak `gable` metres over it, with two slopes of roof running 5 m back
  into the roof behind (`add_gable`), and the triangle carries the timbers like the wall under it. What was given
  up: a jetty is the shadow under the beam, not a step in the wall (half a metre of relief, storey by storey,
  would cut the walls and the collision outline for what the shadow already says); the timbers are a pattern
  drawn to the house's numbers, not each post where it stands; a house's own roof lower than its block is
  painted on the block's wall; the court front of 4 rue Elzévir is not in a street and has no entry.
- **The entresol.** On a front before 1850 a low storey often stands between the shop and the first floor. The rule
  gives one to about one front in four of that period over 11.5 m high (by lot from the building's hash, so every
  wall of a building agrees), 1.55 to 1.85 m high, where the floors over it stay 2.55 m high or more: IGN's count of
  levels is taken first to include it and, where that would make the floors over it too high, to leave it out (133
  rue Saint-Antoine: four levels for 19 m, the entresol not among them); a front whose count leaves room neither way
  keeps none. It reads three ways, by lot: a small window of small panes with a low guard in a shallow round-headed
  recess over each bay, as along the row of 2-14 rue François-Miron; a glazed half-round under a stone archivolt
  over each bay, as over the shop of 133 rue Saint-Antoine; or a full low storey of square windows over banded
  stone, as at the corner of the rue du Pont-Louis-Philippe. The ground floor keeps its 3.7 m (the shops' fascias,
  signs and blinds are built to it); the floors over it move up. A window of the entresol that a hand door's frame
  would meet is left out whole, as on the floors above. `config/houses.yaml` (`entresol:`) can say by hand how a row
  reads, or that it has none, on the wall the entry stands on; it is honoured only on a front the rule draws as old
  (before 1915) and where the floors over it keep their 2.55 m. Where IGN's count of levels was not believed for the
  floors (it would make them lower than 2.35 m or higher than 3.9 m), the floors over an entresol go by the period's
  height, not by that count. The row of 2-14 rue François-Miron has no entry: IGN dates its building after 2000, so
  the rule draws it as a front of that period, which has no entresol, and an entry there would draw nothing. The
  great blind arch over two bays and two levels (42 rue François-Miron) and the coach door whose head lights the
  room over the passage are not among the three.
- **Shop fronts by hand.** A shop's front is drawn by rule for its trade. A front that is known (a brasserie
  of 1900, a café whose case is the street's landmark) is described by hand in `config/shopfronts.yaml`, in
  plain words (`pipeline/shopfronts.py` gives the vocabulary): its width in bays, the case (varnished or
  painted wood, thin metal frames, mosaic, iron bars), the lights left to right (windows with square,
  round-shouldered, arched or Art Nouveau heads, doors, plain bordered panels, the bare wall between two
  cases), the stall riser, the fascia and where the name stands, an awning (or a deep shelter: a dark roof on a
  frame with the canvas at its edge), small awnings over the windows above, a marquise of iron and glass
  with its crest and the blinds that hang from it, lamps, a board, a sign on a bracket, a glazed terrace
  closed on the pavement, an open terrace laid out by hand. The export finds the entry's shop by its OpenStreetMap id, gives it as many of
  its building's bays as the entry says round the bay it stands in (fewer where a neighbour, the house's
  door or a door by hand is in the way; `over_door` lets it take the bay the rule gave the house's door, and a
  wall the rule lays out as one bay, which is the door's).
  A listed front chooses its bays before the rule's shops of its building, and where the nearest wall has no room
  for it (a cut corner too short for a bay, the house's door, a bay another listed front holds) it takes the next
  nearest wall that has; it stands on a wall as low as 5.5 m (a house of two storeys), where the rule's shops want
  7; and a place mapped more than 3 m inside a building whose walls are all shared, behind another that has an open
  wall nearer it (a café behind its own glazed annex), goes to that one. A front whose premises today cannot be
  matched to a row of the shops is tied to its wall instead (`wall: true`): it stands on the wall nearest its `at`
  (the City's address plaque), as a place with no name and no hours, its glass never lit. A place whose front
  runs on under the next house has a second entry there (`with: <id>`), standing at its own `at` in the same way
  but with the first entry's name and hours. The export
  then leaves the ground floor of those bays bare in the shader (`HAND_CODE` 253) and draws the front as plain
  shapes in front of the wall, in forty-one named washes (`HAND` in `web/src/look.ts`): an ink line where two
  meet, the glass lit while the place is open. It runs on round a street corner for `round` metres. The
  name is the shops step's, lettered where the entry says, as on every shop. The neighbours, the upper
  floors, the house's door and the doors by hand are untouched; an open terrace keeps the City's register's
  place, with the chairs the entry names. Where the register's terrace is too small or missing (the Café
  Français, place de la Bastille: three small permits on one house and a counter-terrace no kerb takes), the
  entry lays its terrace out by hand, in pieces, each along the street front nearest its `at`, `length` by
  `depth` metres (`streetlife._hand_piece`, drawn by `terraces.draw_hand`), and the register's permits of that
  place (its name, or the place nearest them) are left out. The tables stand in pairs of rows, the chairs side by
  side facing the street with the table before them, an aisle between two pairs and a free column every few, a
  way through to the door; they take the place's hours and are walls only while it is open. The entry may add
  woven chairs in alternating liveries, square parasols over the outer row (in its tables, or on
  the ground between them, one over each run of a few tables and set back to cover the row behind), planter boxes with tall shrubs and a
  clipped shrub in a tub (walls at all hours), and windscreens of clear glass across the ends, drawn as their
  dark frames and a few glints so that what stands behind shows through (the viewer has no transparent glass).
  Each entry is read by its building's part (`bldg`). Changing one makes that part again and,
  if what it gives changed, the cell's mesh and side file. What was given up: a hand front is drawn,
  not surveyed (its sizes are estimates off a photograph, its colours words for a wash); a panel is a plain panel in its
  border and a sign a plain board, whatever is painted on it, and nothing is lettered but the name; a front
  is as high as the rule's ground floor (3.55 m unless the entry says `height`); the small awnings over the
  windows above stand at the middle of each bay the viewer lays out, at a height the entry gives, not at the
  window the shader draws there; a terrace laid out by hand is a plan by rule on a size read off photographs,
  not a survey of its tables; and an entry whose place
  in the shops was not established is tied to its wall and lettered with no name, or written `untied` and drawn
  nowhere. `shopfronts_stats.json` says where each front was drawn (its two ends and the way it faces, for the
  pictures) and why one found no bays.
- **Floors.** Where a building has a period, the high half of its second hash byte (the colour's blue)
  is its number of upper floors: IGN's `nombre_d_etages` (levels: the ground floor and the floors in
  the roof count) less the ground floor and the levels the roof profile makes room for (none under a
  rise of 2 m, one under 5.2 m, else two; one more or less is tried), kept where it gives floors
  2.45 to 3.75 m high on the measured wall. 0 means not known: the viewer divides the wall by the
  floor height of the period. `index.json` counts both (`storeys`).
- **Shopfronts.** Which building a shop is in, its kind and its name are from OpenStreetMap. Which
  bays it takes, its paint, and whether it gets the Japanese-inspired treatment (Japanese
  restaurants, and one in four other restaurants and shops) are by rule.
  Galleries (`shop=art`, `shop=frame` or `tourism=gallery`, excluding museums and arts centres)
  use wall alpha 250, 251 or 252 for a plain, left-corner or right-corner front. Each has a flush
  fascia and no blind. In `web/src/look.ts`, `GA_PICK` selects a row of `GA_JOIN`, `GA_HANG` and
  `GA_WORK` for the joinery, the hanging and the works. `GALLERY_PICK` in `pipeline/export.py` repeats
  the choice for pale, dark or gilt lettering. Paintings and sculpture are invented. The gallery
  fallback when there are too few donors is Tuesday to Saturday, 11 to 19.
  Ordinary shops, food shops and services keep their kind and wall alpha. `pipeline/trades.py`
  gives the trade by `shop`, `craft`, `amenity` or `office`, or by Apur’s `codact` for added premises
  and matches without a specific tag. The survey mapping is inferred from signs. Mixed headings
  such as fashion accessories stay generic. The shops file keeps `trade` and `trade_source` separately
  from the source of the place. An unnamed front can use the word in the table.
  Each trade has a permanent number from 1, appended to the place’s row in the cell and in
  `hours.json`. Compose remaps only the kind. The green byte of the hours texel carries the number
  alongside red for open. An old row has no number and keeps its old front. A scripted picture
  keeps the numbers with every place open, and with `hours: false` only places with a trade get
  rows, all open all week. Use `?trades` to try trades by lot on generic fronts in an old build.
  In `web/src/trades.ts` the shop hash and building period pick panelled joinery, a rounded head
  or a thin metal frame, each with its own paint. One shader draws the stock from a table of
  rectangles and ellipses sorted into an eight-by-eight grid per display. Boxes and buckets are
  drawn over the joinery on the wall plane. They add no solid to the pavement. Permitted stalls
  from the street register are still separate objects. The trade sets the closure, a roller,
  a grille or a dark window.
  The shops step reclassifies its cached points when the list of kinds or the trade tables change. Run shops, hours
  and export again for each part, then compose. Existing OSM extracts are kept, so places tagged
  only `tourism=gallery` can be missing until a new extract is needed. In old cells `?galleries`
  draws every ordinary shop as a gallery with its old lettering and hours. For a single 3.9 m bay
  in the design sheet use `sheet.html?galleries&arcade` under Vite.
- **Street furniture.** Positions are surveyed; shapes are typical. The City's plan draws posts with
  several symbols, read by shape: a 0.3 m circle is a pavement post, a 0.2 m circle a lane marker
  post on the carriageway, a 0.3 m square a low stud. A pavement post the two surveys put up to 1 m
  off the kerb is stood back on the pavement. What the symbols mean was inferred from where they
  stand, not from a legend.
- **Landmarks.** IGN's layer of named places says which buildings are places of worship, town halls,
  museums and venues (those it ranks 1 to 5 of 6 in importance; venues 1 to 4), and where monuments
  stand. Each is fitted, part by part, to every LiDAR return over it that is not ground or
  vegetation: a part is first split wherever a piece of it stands above the rest behind a step of
  2.5 m or more (a drum above its annexes, a nave above its aisles, a tower); a small squarish piece
  or a round one becomes its own outline shrinking with height (a spire, a cone, a column); any other
  piece gets either a roof that varies across its long axis (gables, lean-tos, hips) or one that
  varies with the distance in from its outline (a building round a courtyard), whichever fits the
  returns better. So the massing is measured, to about a metre; nothing on it is. Buildings IGN
  calls Eglise, Basilique or Chapelle get round-headed windows, a rose on a gable end and belfry
  openings on towers; the others keep ordinary windows. Two rules keep that honest on a church of
  our time: a gable end gets its rose only where the wall is tall enough to hold one, and a flat
  roof whose returns the survey classes as vegetation, lying on the roof and not above it, is a roof
  garden (drawn planted; a church under one keeps plain walls). In the 11th that is the Bon Pasteur,
  a 1972 church sunk into the grounds of a housing estate. A landmark loses its shopfronts.
  `landmarks_stats.json` lists what was modelled, what was skipped and the roof gardens found.
- **Hand models (optional).** A file in `config/landmarks/` replaces or adds to the fitted model of
  the landmark it names under `match` (the IGN name), in any area that landmark falls in; or it adds
  one IGN does not list, standing at `place: [x, y]` (Lambert-93) under its own `name`, in any area
  that reaches there (a building IGN draws on that spot gives way to it). It lists
  solids in metres in the landmark's own frame: `spindle` (radius against height, with a number of
  sides), `box` (a rectangle or outline between two heights, with a flat, pyramid or gable top; for a building also `taper` or `hip`, see the town hall rule below),
  `limb` (a tapering round bar between two points), `skin` (a smooth surface through `sections`, for
  sculpture: each section is `{at: [a, c, z], r: [ra, rc]}`, a rounded outline round a point, lying level
  or, with `path: free`, square to the line through the sections, as an arm or a tail wants; a section
  may be squarer (`power`), turned (`turn`), pushed out towards one side (`bulge: [[deg, amount,
  width_deg]]`: a knee under a robe, a nose), given a sharp edge or groove there (`ridge`, the same
  three numbers: a shin, a brow, the crest of a fold), waved (`folds: [n, depth, phase_deg]`: a wreath,
  a flame) or pleated (`pleats`, the same three: round ridges and sharp valleys, drapery, a mane);
  `sides` points round each section, `between` more sections on a smooth curve from one to the
  next; it is shaded as one form, not as facets, but for its edges (a ridge, the valleys of pleats),
  which the viewer inks: a form with no edge in it reads as a balloon, so build a body of masses that
  overlap (a shoulder blade on a flank, a lock on a mane) and give cloth its folds; the walker passes
  through it, so stand it on a box or a spindle), `sprig` (a stem `from` one point `to` another with
  `leaves` leaves along it, each `leaf: [length, width]`, standing `out_deg` off the stem and turning
  round it, or with `flat: [a, c, z]` to the left and the right in the plane that faces that way: an
  olive branch, a palm on a wall, an ear of wheat), `figure` (the plain stand-in the statues step
  draws: `pose` standing, seated, kneeling, bust, equestrian or lion, a `height`, the height `z` of
  its feet, `at`, `face_deg`, and for a standing one `robe` and `arms`) and `group` (some of these
  repeated, turned about the axis by each angle of `about_deg`; `ring` does it `n` times evenly: dentils, the swags of a garland), each in a material (stone, roof,
  bronze, patina: a statue's bronze gone green, lighter than bronze so that its form shows; metal, wood, pale, red, gilt, glass, tile, green, yellow, planted, and lamp: glass that is lit at night). A box whose foot is
  1.5 m or more off the ground gets an underside (a balcony, a canopy, an eave). A box whose two `z` are equal is a roof
  alone, and is drawn on both faces: one walks under it (a market hall, a platform roof). `places: [[x, y], ...]` stands the same model at several
  points, and `name` beside `match` names a monument IGN leaves unnamed. `profile` also takes a point (`profile 653332,6863241`). To write one:
  `python -m pipeline.landmarks profile "<name>"` prints the measured radius at each height of a
  monument, and `python -m pipeline.landmarks draft "<name>"` writes the fit out as a file to edit;
  then delete `landmarks.json` and re-run `landmarks` and `export`. The Colonne de Juillet is done
  this way (`config/landmarks/colonne_de_juillet.yaml`): its fit had the right height and widths but
  could not show a gallery wider than the shaft, or tell stone from bronze. The numbers in a hand
  file are meant to come from the LiDAR returns, not from photographs or drawings. The Monument à
  la République (`config/landmarks/monument_a_la_republique.yaml`) is placed by its file: sizes and
  positions from the returns, what the parts are from published descriptions and how they look from
  photographs on Wikimedia Commons, listed in its header and looked at as reference only. It is the one model
  sculpted to resemble its statue, under the statue rule: its sculptor (Léopold Morice) died in 1920,
  more than seventy years ago, so the work is in the public domain; its figures, drapery and lion are
  `skin` solids, and a statue whose sculptor's rights still run keeps the plain stand-in. Three
  more are done the same way: Le Triomphe de la République at place de la Nation
  (`le_triomphe_de_la_republique.yaml`, in place of the fit: a chariot, two lions and seven figures on
  an oval base), the two Colonnes du Trône (`colonnes_du_trone.yaml`, one model at two places, every
  size from the returns) and the Cirque d'Hiver (`cirque_d_hiver.yaml`, added to the fit: lantern,
  cornice, a column at each of its twenty corners, the porch).
- **The town hall rule.** An area's town hall (IGN nature `Mairie`) gets a hand model. A fit gives it
  its bulk and nothing of its front, and it is the one public building every arrondissement has.
  `landmarks` names a town hall that still stands on its fit, in its output and under
  `hand_model_wanted` in `landmarks_stats.json`; it does not stop for it, so a new area builds first
  and is finished after. To write the file: `python -m pipeline.landmarks plan "<IGN name>" [axis_deg]`
  draws the LiDAR heights over the building as a picture with a metre grid in a frame of its own
  (`interim/plan_<name>.png`) and prints the `origin`, `axis_deg` and `ground` to copy; wings, eaves,
  ridges, towers and chimneys are read off it. A building's file uses a few things a monument's does
  not. A `box` may carry `roof: taper` (the roof climbs from the top of the walls to a smaller outline
  `cap`, or `cap_rect`, at `top`: a mansard with sides of different slopes, a hipped roof when the cap
  is a line) or `roof: hip` (`steps: [[metres in, height], ...]`, the same from every side, flat past
  the last step); `roof_material` paints the roof apart from the walls; a box whose two `z` are the
  same is a roof alone. `walls` picks what the viewer draws on a stone box: `blind` (nothing, the
  default), `front` (ordinary windows), `bays`, `gable`, `tower` (a church's), `arcade` (a town hall's
  middle: a round-arched door with a gate in each bay of about 4.7 m, a tall arched window over it) or
  `civic` (a town hall's other walls: a window on each of two tall floors, a string course, a
  cornice). `ground` is the altitude the file's heights are measured from, when that is not the fit's.
  The Mairie du 11e is done this way (`mairie_du_11e.yaml`, in place of the fit, 69 parts): plan,
  wall and roof heights, the clock tower and every chimney from the returns; how many doors and
  windows the front has, its four columns, the dormer with the arms and the clock from two photographs
  looked at as reference (Wikimedia Commons), which is as far as a photograph goes here: nothing of it
  is in the model. Its courtyard walls and the tower's other three faces are guesses.
- **The station rule.** A mainline railway station that stands above ground gets a hand model. IGN's
  table of named places holds no stations, and it maps one as many footprints (the Gare de l'Est is
  fourteen: front buildings, halls, platform roofs), so a station left to itself is drawn as so many
  houses with the windows of their period. `landmarks` finds the stations in OpenStreetMap, already on
  disk (`railway=station` with `train=yes`, not a métro station, not under ground; one entry a name),
  and names each that no hand file models, in its output, as an open fault and under
  `station_model_wanted` in `landmarks_stats.json`; like the town hall rule it does not stop the run.
  `python -m pipeline.landmarks stations` lists them; `plan "<station name>" <axis_deg> <reach>` draws
  the heights over one (it also takes a point `x,y`). A station's file carries `station: <the
  OpenStreetMap name>`, a `place`, a `ground`, and a `site`: a ring in the file's frame round all the
  station's ground, or a list of rings; every building footprint that lies mostly on it gives way to the model (a
  file that names one of IGN's landmarks with `match:` and an `origin` may carry a `site` too, for the strips
  and outbuildings IGN maps as footprints of their own along its walls: a town hall's are the example). Three
  things serve such files. `mirror: {parts: [...]}` draws its parts and the same again on the other
  side of the frame's axis (c to -c), and `row: {from: [a, c], to: [a, c], n: k, parts: [...]}` stands
  its parts k times, evenly from one point to the other: a symmetrical front, a line of posts, a
  dozen gables. Two more `walls`: `fan` (the front of a hall: an arcade of doors and over it one great
  half-round window with bars like the spokes of a wheel) and `glazed` (tall round-headed bays of glass
  in iron bars from the pavement up, one for about every 0.56 of the wall's height); and for a modern
  hall `curtain`, a wall that is all clear glass in a pale frame. And a model wider
  than a cell is not put whole into the cell of its largest footprint, which the viewer loads only
  from 300 m: the export sorts its solids into the cells they stand in, so a platform roof is there
  when one stands beside it.
- **The railway.** A station's file models its buildings and roofs; what lies on the ground behind it is
  the `railway` step's, and needs no hand. It takes from OpenStreetMap every track above ground (not
  in a tunnel, not on a level or a layer under -1: a layer of -1 alone is how a track in a cutting
  under a street is often mapped), the land mapped as railway within 30 m of such a track (so a
  forecourt mapped into it stays open) with 2.6 m either side of every track whatever is mapped, and
  the platforms that are not the métro's. **Two levels** (`pipeline/terrain.py`). One smooth ground
  model cannot hold a wall: beside a cutting it blended the street with the tracks 6 to 10 m below,
  so the street sagged and wobbled by metres, the cutting's wall was a slope, and a deck over the
  tracks was a hump with rails climbing through it. A walker does not forgive that, and it is not
  what the survey says: the returns on a street's own axis are smooth. So the ground is designed,
  not copied, and where the two disagree what plays well wins. *The street sheet,* over the whole
  map: every street takes its level from the ground returns within 2.5 m of its axis (their median
  every 2 m, smoothed along the street; a service road is not a street here, for a ramp down to a car
  park is nobody's street level, nor is the outline of a square, a tunnel or a covered passage). No
  reading is taken where the returns round the axis lie on two levels 1.5 m apart (the edge of a
  stair well down to a station) nor one that stands 1 m off the middle one of the readings 10 m
  either side of it. A reading the survey does not give is carried straight across from its
  neighbours: within 200 m of railway land however long the gap (a deck, a viaduct overhead, an
  opening in a slab), elsewhere across 6 m at most, so that over water, on a bridge and under a
  building the ground model is kept. On railway land and 12 m round it, and 15 m round any stretch
  that the ground model draws more than 0.3 m away from its street's returns (a street beside a
  raised garden, on a slab, along a quay), the ground is drawn again as the smooth surface through
  those levels, which meets the untouched ground 10 m further out. What this gives up away from the
  streets: within that reach a court or a garden takes the level the streets round it give it, not
  its own. Railway land is spanned as if there were no cutting, so a street runs level to the very edge
  of it. *The bed sheet:* the level of the tracks, read where they lie open (under no bridge nor
  within 8 m of one, and not 1 m over the lower quarter of the tracks within 120 m, which is a slab
  no map calls a bridge or the foot of a slope). *The zone* where the bed is the ground: the railway
  land that the survey shows nearer the bed than the street (so the wall stands half-way up the
  slope the ground model made of it), all of it where the two are within 1.5 m of each other, and
  under each bridge that has a model with 8 m either side of its deck. The map's railway land is
  not the whole cutting (it is kept to 30 m from a track): where the survey shows the ground beyond
  it down at the bed as well, the zone grows there, 12 m at a time and four times at most, the street
  sheet being drawn again over what was added, so that the wall stands at the foot of the street and
  not out in the yard. Never in the zone: a public street with its 3.5 m of pavement, a public
  square, a bridge left a plain deck, a slab, and a pocket under 150 m2. The export
  lays the zone with ballast on the bed sheet, each track as two rails 1.435 m apart with a sleeper
  every 1.2 m (one in two), each platform as a slab 0.75 m high in pieces of 15 m, and everything
  else on the street sheet; a building, a tree or a post stands on whichever it is in. Where the two
  sheets meet stands a **retaining wall**: its face wherever they differ by 0.15 m, on top a stone
  parapet 1.05 m high where the drop is over 1 m (low enough to look over: the railway is there to be
  looked at) with a pier every 12 m where it is over 2 m, and a fence 2 m high where there is no
  drop; no parapet against a building or along a modelled bridge, which has its own sides. Where a
  track leaves the zone under a street more than 3.2 m above it, the wall has a dark **mouth** 5 m
  wide. **The zone is closed to the walker**, like open water (`closed` in `collision.json`; the path
  check and the mini map know it): one crosses it by the bridges that have a model, which are cut out
  of it, and the viewer's heightfield is the street sheet throughout, so nobody sinks at the edge.
  Railway land that stays at street level is the street's, and open, when public streets cover a
  fifth of it (a slab under a junction); otherwise it is the railway's (a deck over the tracks that
  no public street runs on, a yard) and closed behind a fence, so a bridge that OpenStreetMap marks
  private is not reached. A yard road (a service road that lies mostly on the land, or one marked
  private) goes with the land. Not drawn: trains, signals, the overhead wires and their masts,
  points, buffer stops, and whatever lies under a slab. **What this gives up**, on purpose: the top
  of a railway's own deck and the ground of a yard at street level are drawn at the streets' level,
  not their own; the wall stands where the survey's slope is, a metre or two from the real one, and
  its piers and parapet are a rule's, not the place's; an opening in a slab keeps the rounded shape
  the survey gives it. An area with no railway above ground is not touched.
- **The river's banks.** A river's quay is two levels: the street, a wall, a lower quay some three metres over
  the water, a wall, the water. The ground model smears each wall over ten metres and the ground's triangles
  (7.5 m) over more, so the street slid down to the water. The survey's own returns are crisp, so round every
  stretch of water of 2 ha or more (`terrain.banks`: the Seine, a dock; not a canal's basins) they are sorted on a
  1 m grid, and the ground that reaches the water's edge, lies 1.2 m or more under the streets' level round it
  (the 85th centile within 50 m) and no higher than three quarters of the way up from the water is a lower quay.
  The lower quays get a sheet of their own, as the railway's bed has; the street sheet beside them is drawn again
  from the returns and carried level across the quay and the water; where the two meet the export stands the
  quay wall with a stone parapet on it, and a barrier where a ramp or a stair goes down (both sheets hold the
  ramp's own level there, so no wall stands across it). The zone's edge is straightened (2 m) before the wall is
  stood on it: a quay wall is a line, not the grid's staircase. The water's own quay wall rises to whichever
  level lies beside it. The shadow map (`shade`) gives open water its own level: left at the street sheet's, a
  river lay under the ground and in shadow at every hour. `water` keeps a river's islands (without them everything on an island lay "in" the river and took
  its level: a garden pond eight metres down a shaft). **The lower quays are walked.** The viewer's ground has two
  storeys there: `low.bin` is the quays' own sheet beside the street's (`ground.bin`), and the walker stands on
  whichever they came by. The quays' sheet is calmed before it is drawn: each point takes the middle height of the
  quay within 4 m of it (`BANK_CALM`), because read point by point it held the foot of the wall, the flights along
  it and the bank's slope into the water as dents and humps of a metre. And `low.bin` is not on the heightfield's
  5 m points but on the corners of the ground's own 7.5 m squares (`ground.low_grid` in `index.json`), read by the
  viewer on the same two triangles a square: between the heightfield's points the walker stood half a metre over the
  drawn quay at the foot of a stairway, or in it. The walker stands on
  whichever they came by (`standAt`, `lowAt` in `web/src/world.ts`): on the deck of a bridge, or on the quay
  under it. `collision.json` names the quays (`quays`), the walls one cannot step over from the street (`walls`),
  those that count only for the walker on a deck (`over`) and only for the walker under it (`under`). One gets
  down by the ramps, which are in the ground itself, and by the **stairways**, each by hand in
  `config/stairs.yaml` (`pipeline/stairs.py`: the middle line of the flight, its width, its landings, what stands
  along each side; `draft` measures a first entry in the LiDAR returns, `plan` draws the returns round one in plan
  and in section). The two levels of a stairway are not in its entry: the export reads them off the drawn ground
  at its top and at its foot, so that it always meets both, opens the parapet at its top and gives the viewer its
  treads as a walked surface with a wall along each side. The usual stairway of a Paris quay does not come down
  from the street end on: it runs along the quay wall and is entered sideways, through a gap in the parapet at
  its head. `enter: left` or `enter: right` says so in an entry: the flight then starts with a landing at the
  street's level, open on that side, with a parapet across its end; `top: street` holds a top to the street's
  sheet where the banks' zone has taken the wall's own top for quay, and `head: N` says that the first N metres of
  such a flight are the street's too (a flight that starts in a well cut into the pavement). Where a stairway comes
  down from the street the quay is level for 4 m round it, at the level of its foot. A stairway whose two ends the drawn ground has less
  than 0.8 m apart is not drawn, and the report names it with the reason. **Where no lower quay lies between**,
  the street stands straight over the river: the same stone parapet runs along the water's edge there, on the
  street's own level (`shore_m` in the report), but only where the drawn water lies beside it: under a deck the
  mapped river runs on to the bridge's mapped outline, and a parapet stood there across the way onto the bridge.
  The parapet stands wherever the street is more than WALL_FROM (0.6 m) over the quay, as the wall that stops the
  walker does (from 1 m, 300 m of wall stopped the walker with nothing drawn on it). **The net**: the quays'
  outline for the walker (`low` in `collision.json`) is walked every half metre, and wherever the street beside
  it stands more than a metre over the quay (a fall, as `bridges.mjs` counts one; from WALL_FROM it walled the
  way over the head of the pont Louis-Philippe) with no wall, stairway, ramp, deck or building there, a wall and its
  parapet are stood on that gap (`gaps_walled` in the report): before, a walker who found a crack between a
  bridge's abutment, a stairway's head and the quay wall dropped a storey. What a bridge's model stands on a lower quay from the
  quay up past the walker's head (a wing wall, an abutment, a pier) is a wall to who walks the quay (`hand_walls_on_quays_m`):
  the Voie Mazas's shore wing stood across the end of the port Henri IV and was walked through. Nothing of the street
  plan stands on the way onto a stairway (a bench across the quai de Bourbon's flight), and what the aerial photograph
  took for grass or gravel is not drawn on a quay piece of `config/quays.yaml`, which says what it is paved with. The water under a deck is cut out of the
  walker's way by the deck itself (its walk), not by a band 0.3 m round it: the band left a strip beside a walled
  deck to slip down. The street sheet inside a region of `config/quays.yaml` never sinks to within 1.5 m of the
  water (`quays.OVER_WATER`), and the banks rule takes the upper quartile of each block, leaving out the returns
  off the quays' foot (`terrain.banks`): read by their mean, the Cité's bridgeheads dipped into a crack beside the
  deck. **The edge rule** (`pipeline/edges.py`): every half metre of a deck's walls and of the quay walls, and of
  every parapet and every piece of a bridge's model that rises through the walker's way at a deck's edge, the
  export sets what stops the walker against what is drawn there. A deck wall with nothing of its model on it (a
  bridgehead past the model's own parapet, a footbridge's landing standing over the street) gets a parapet drawn
  at the deck's level: a railing where the bridge's sides are iron, else a plain stone parapet like the quay's;
  a quay wall with none gets the quay's parapet; and the deck's edge beside a piece of its model that nothing
  stopped the walker at (a parapet past the deck's walled stretch, on ground level with it) is shut. What is
  left goes into `out/edges.json` and the report's `water` line, and `web/scripts/bridges.mjs` prints it with its
  holes and fails on it. Given up: those parapets are a type, not the bridge's, and at a short landing they are
  a block of stone by itself. **Under a bridge that has a model** the water runs on and nothing
  of the street plan is drawn over it: the carriageway there is the deck's, which the model draws; laid on the
  street sheet it hung down to the river and walled up every arch. **The booksellers' boxes**
  (`pipeline/bookstalls.py`): on the parapets of the quays `config/bookstalls.yaml` names (the eleven the City
  lets to its booksellers), within 22 m of the street of that name, stands of two to four dark green boxes of the
  regulation size (2 m by 0.75, 0.35 m high at the pavement and 0.60 at the river), gaps between the stands, one
  stretch in seven empty, six stands in ten open with the lid raised as a roof on its stays. Which stand is open,
  and what is in it, is by lot; no title, print or lettering is drawn. No box stands against a bridge, on its
  deck, or within a metre of a stairway's head (the stand goes on without it); the edge rule counts any that
  does (`bookstalls_misplaced`). **Boats** (`pipeline/boats.py`): nothing
  surveys one, so they are set out by rule where OpenStreetMap says boats lie: pleasure boats at the floating
  piers of a marina, barges of the canals' gauge along a river port, barques in the gaps and at the foot of a
  stairway that comes down by the water. Every one is a plain stand-in, without a name. **The street life on the
  quays.** A walker or a car keeps to a way of OpenStreetMap's and was stood on the street's level wherever it went, a
  storey up in the air over every lower quay. Now `life` cuts each way where it crosses the quays' outline: the stretch on
  the quay is the quay's (`net.json`, a path's flag 2, a lane's 4) and the viewer stands it on the quay's sheet, whatever
  bridge passes overhead (`World.levelAt`); the two stretches stay one way only where the two levels meet at the cut (a
  ramp), and where a wall stands between them the way ends there and a walker turns back. A gate's leaves stand on the
  drawn ground (`World.drawnAt`). `quays.mjs` checks that nobody of the street life stands off the quay. **What was
  given up:** the street life does not take a stairway (steps are not walked by it): who walks a quay reached only
  by stairs walks its own stretch of way and turns back at the ends; a stairway is straight flights
  between level landings, whatever its stone really does; the steps that go down into the water are not drawn; a
  ramp narrower than the 4 m the quays' sheet is calmed over is drawn gentler at its edges than it is;
  on the path check's one sheet the quays are cut at each bridge, so a stretch reached only under a bridge is
  noted, not walked (it is counted with the quays out of reach, not as a street closed off, even where the quay is a
  road). **Quays drawn flat, by hand** (`pipeline/quays.py`, `config/quays.yaml`; so far the port de
  l'Arsenal and the Seine's right bank in the 4th from the Voie Mazas to the pont au Change). The rule above reads a quay off the returns, and on a narrow quay its 4 m window takes in the top
  of the wall: the Arsenal's west quay, 6 m wide, was drawn rising up to 4 m into its wall over a third of its length,
  its wall stepping with the 1 m grid. The returns are not to blame (half of the west quay's lie within 5 cm of one
  height over 520 m); the reading is. So where the file names a stretch of water, its quays inside the file's
  `region` are pieces written by hand: a ring with straight borders each (the water's edge is the water's own
  outline, a ring may run out into it; a wall is placed on the returns or on what OpenStreetMap maps, then
  straightened), one level each, the middle of its returns, or two for an inclined plane between them (a promenade
  rising along the water, a lawn bank up to a terrace). Inside the region the street sheet is drawn again from the
  returns on no piece, leaving out those within 2 m of one (a wall's face) and taking the upper quartile of each 5 m
  square. The export stands the quay wall wherever a piece meets the street, and none between two pieces. What is on
  each piece is written beside it in words read off photographs (`surface`, `edges`); the drawing still takes its
  ground classes from the street plan. `python -m pipeline.quays` measures each piece against its returns (how many
  lie more than 0.3 m off it), `plan` draws the pieces on them. **What this gives up:** every slope that is not one
  of the planes is drawn flat or straight (at the Arsenal a lawn strip up to half a metre over the promenade, a shelf
  half-way up a bank, the slant of the steps between the garden's two terraces); a wall stands where the hand put
  it, a metre at most from the survey's; and the low sheet is still read on 7.5 m squares, so two pieces at
  different levels meet in a slope across one square, not a step. Changing the file makes the export again (the
  `stairs` step keeps a copy of it in `interim/quays.json`: run `stairs export`, not `export` alone). The export
  reads the quays' rings and the walls' lines each from its own lowest corner (`shapely.normalize`), and closes each
  cluster of quays by itself (`_closed`: a buffer of the whole river's quays shifts every corner of it by micrometres
  when one changes), so that pieces written at one bank leave every other wall, parapet and bookseller's box exactly
  where it was. A region must not touch a quay the bank rule draws: the walls along a long ring are read along all of
  it, and cutting into the ring moves its parapets' ends a hair from end to end. Where the walker must pass from the
  pieces onto such a quay, the region stops a metre short and a **join** (`join: true`) carries the walk across: a
  piece outside the region, on the street's sheet, set to its level within 8 m and walked as a quay (the Arsenal's
  passage under the Voie Mazas onto the port Henri IV). **Walks** (`walks:`, routes of points) are what the walker
  must be able to take; `quays.mjs` takes each there and back; `walkshots.mjs` takes a picture every 9 m along
  each, looking ahead as a phone held upright does, there and back, and lays them on a contact sheet. Inside a region
  a bridge's hand model is its own abutment: no quay face is stood within 1.2 m of what the model stands on the
  ground with (a box, or a stretch of a ribbon, whose foot is 2.5 m under its deck and on the drawn ground: an arch's
  springings, not the rest of its curve), and under the rest of its deck the face stands, being the only wall between
  the quay and the street's sheet. The water of a lock under a modelled bridge is water, and a deck that lands within
  1.5 m of the quays under it (a lock's footbridge) has no wall across its ends. A pavement's kerb that crosses from
  the quays' sheet onto the street's is cut where the two meet, each piece at its own sheet's level (before, it rose
  up the face as a pale ribbon). The pieces' fill round them stops short of the bank rule's quays, but not of the
  railway's zone: there the rule's quay is the cutting's bed, and a piece beside it kept its own level. **Surfaces and edges,
  drawn.** A piece's words carry a small vocabulary the export draws by rule, never from a photograph: `paving`
  (setts, flags, asphalt, concrete, gravel: a code and the angle of the piece's long side in the ground's colour, which
  `look.ts` draws as a wash with its joints, gone where they would be finer than a pixel; a lawn or a bed of the street
  plan stays one, and gravel on a piece is taken for the aerial picture's guess); `kerb` (the water's edge as straight
  lines, the land on their left: inside the ring the water is cut on them, `quays.kerbed`, and a stone coping 0.45 m
  wide runs along them a hand's breadth proud); `bollards` and `posts` (a black cast-iron mooring bollard, a pale-green
  service post, every so many metres along the kerb). At the Arsenal they were read off eleven Commons photographs of
  the basin and the lock, looked at and not kept. The route from the Arsenal to the Seine is walked: the west quay, the
  south quay, the passage through the pont Morland's west abutment (opened in its hand model), the lock side under the
  métro bridge, the passage under the Voie Mazas, the join, the port Henri IV; the lock's tail, between the lock side
  and the water below the lower gates under the Voie Mazas, is drawn as the lock side's floor run on to the water
  (the lock's head platform, a metre up, is given up); and the lock's footbridge from the south
  quay to the 4th's outline, which runs down the middle of the lock (the garden side is the 12th's, drawn, not walked).
  **Also given up:** a garden on three levels (the Arsenal's garden: the promenade, a terrace, an upper terrace) has
  its two lower ones on the quays' one sheet, so the steps between two terraces are a slope and are left out; drawing
  them wants a third sheet. Bollards and posts are not in the walker's way.
  **The Seine.** A long river is drawn in several entries, one stretch between two bridges each, every one naming its
  water (`water: La Seine`) and with its own region; two regions meet edge to edge under a bridge, and their pieces
  must run up to that edge (a piece's ring may run past it: it is cut there) so that the quay goes on under the
  bridge. The port Henri IV and the port des Célestins are drawn so: a quay of setts and the old riverside road
  (asphalt) side by side on one incline, the ramps along the quay wall as inclined planes kept 0.8 m off the wall
  over the quay (that strip is the street's: a wall stands between a ramp and the quay below it, where two pieces
  would meet in a slope), a landing open onto the street, a flight along the wall with `enter`. A kerb's strip of
  water goes only to the water it borders (else a basin a lock away took the river's strips, at its own level, and
  stood them a metre over the river as a brown band along every flat quay), and the polygon a kerb cuts is written
  back as it was, from the same vertex. Inside its ring, all that lies within 12 m right of a kerb is water
  (`WET_OUT`): round the Île Saint-Louis OpenStreetMap's water stops 3 to 4 m short of the coping, and a strip of 3 m
  left a paved ledge beyond the coping all round the island. There a piece's ring runs 12 m out into the river, so
  that the kerb's strip is mostly water and goes to it. A kerb that ends on its ring's border (a cut across the quay
  where two pieces meet) is run on straight past that end, so the corner between it and an oblique cut is no sliver
  of quay standing in the river. A garden on a quay wall's top (the square Barye, the square de l'Île-de-France) has
  its railing, in plan, on the wall's foot, where the lower quay's sheet begins: each part of a railing over the quays
  whose garden ground beside it is mostly not quay stands on the street's sheet, so it runs along the wall's top and
  not along the quay below it. Round each piece, as far as a square's diagonal, the quays' sheet takes the
  nearest piece's level wherever no other quay lies: past a region's edge the bank rule's sheet pulled a landing's
  border down and stood a wall along it. `railing: true` stands an iron railing on a kerb's coping (the Parc Rives de
  Seine, where no boats lie). **Every change on a river stays where it is made:** the export cuts the bank's walls,
  parapets and faces line by line and joins the quays and their stairways quay by quay (`_lines_each`, `_local`,
  `_joined`), never in one union of the whole river, and each cell draws its own pieces of them turned their own way
  round; the booksellers' boxes are set on parapets joined end to end and turned their own way round the same way.
  A union of the whole river nodes every line against every other: a stretch redrawn at the port Henri IV shifted the
  parapets' panels and the boxes on the quai de l'Hôtel de Ville, and took a 0.6 m face at a stairway's top on the
  Cité. **Given up on the Seine:** the strip a metre lower along the water at the port Henri IV is drawn at the
  quay's level; the sloping stone face at the water is not drawn (a word for it waits: the boats would lie on it); the
  promenade of the port des Célestins is drawn on the road's incline, up to 0.4 m over its returns by the water;
  the riverside road's tunnels (under the esplanade, under the pont Marie) are not drawn.
  **The port de l'Hôtel de Ville and the quai de Gesvres** (the pont Marie to the pont au Change) are drawn the same
  way, in five sections between the bridges and the ramps, each a promenade of setts with its kerb and bollards and
  the road beside it, each section level and the next at its own level (29.6 to 30.5 m, read off the returns); the
  ramps up to the head of the pont Louis-Philippe and down from it, and the road's old ramp up to the quai by the
  Jardin des Combattants-de-la-Nueve, as planes between the OpenStreetMap walls; at Gesvres a narrow quay with an
  iron railing at the water, ending at the mouth of the tunnel under the pont au Change. The Jardin
  Federico-García-Lorca lies on the lower level, beside the road, and is drawn on the promenade's piece. The
  promenade passes each bridge on its own level: under the pont Louis-Philippe, the pont d'Arcole and the pont
  Notre-Dame the quay runs on under the arch (the road's tunnels under the first two are drawn open under the deck),
  and under the pont Marie a piece fills the gap to the port des Célestins. A footbridge crosses the road from the
  quai and comes down a ramp along the promenade (OpenStreetMap way 45173100): the bridge rule had left it as a street
  tagged as a bridge, being on land, and its plan's railings stood across the road below; it has a hand model now,
  its ramp written as `solid` walk pieces (`landmarks._walk`: filled to the ground, its sides are walls to who walks on
  the quay too, and where the span lands on it the end of the fill is a wall to who passes under). The walks are laid
  on the path check's raster, a metre or more clear of what stands on the quays, and no more than 3 m apart on the
  ramps. **Every change on a river stays where it is made, again:** the walls, faces and parapets of a long quay were
  cut where a test held by sampling each line every 2 m from its start, and a quay's ring runs for kilometres, so a
  piece written at the Hôtel de Ville moved the ends of faces by up to 2 m at the Voie Mazas, 400 m away; each segment
  of a line is now sampled from its own two ends (`_where_each`), and the walls are cut line by line. **Given up
  here:** the ramps are narrower than the ground's 7.5 m squares, so their surface dips by up to 0.6 m where a square's
  corner falls on the quay beside them; the road's tunnels are not drawn; the bicycle stands at the head of the pont
  Louis-Philippe are walked round. Reading level across a ramp's width wants either a sheet finer than 7.5 m under
  the quays, or a ramp drawn and walked as a deck of its own over the sheet, as a stairway is.
  **The islands** (the Île Saint-Louis all round, the Cité's east end in the 4th). The quai de Bourbon's lower quay
  (from the pont Saint-Louis round the west point to the pont Marie: 29.5 m, rising to 29.8 and to 30.2 on the west
  face), the quai d'Anjou's (from the pont Marie to the head of the steps on the east face: 29.7 to 29.9) and the
  square Barye's at the east point (28.4 m, between the pont de Sully's arms) are drawn flat: old narrow quays of
  setts 3.5 to 10 m wide at the foot of the quai's wall, with a coping at the water over a sloping stone face (drawn as
  the coping's straight face), the quai d'Anjou's with its row of trees on the quay; each with its stairways from the
  street (`walks:` from one bridge to the next, and round the square Barye's point). The quai de Béthune and the
  Cité's south face (the quai de l'Archevêché, the square Jean-XXIII) have no lower quay: the wall stands in the water,
  and entries with a region and no pieces take away the slivers the bank rule drew where OpenStreetMap's water stops
  short of the wall. **Given up on the islands:** the quai d'Orléans's lower quay, a strip 2 to 3 m wide falling into
  the water, is left to the bank rule (see above: narrower than the ground's squares), its two stairways from the
  street drafts; the ledges a metre over the water by the pont Saint-Louis's abutments and under the pont de Sully are
  not drawn, and the steps down to them are left out; the quai de Bourbon's point is one level where the returns give a
  strip 0.6 m higher under its trees.
- **Trees on two levels.** A tree stands on the sheet its trunk is on (the lower quay's inside its zone, the street's
  elsewhere), its height and crown as the survey measured them over its own ground. The trees of a lower quay grow
  against the quay wall, and their crowns reach over it: drawn as measured, the part of a crown under the street's
  level lay inside the wall and the street, and from the quai a row of crowns stood cut off flat on the pavement (131
  of them in the 4th: the quais d'Anjou and de Bourbon, the port des Célestins, round the square Barye). The export
  (`_fit_trees`) starts such a crown 1.3 m over the street's level, over the parapet, keeping the top the survey gave
  it; a tree too short for that keeps its crown on the quay, narrowed to stop short of the wall. **Given up:** the
  crown's underside is higher than the real one on the quay's side of the trunk. A tree that cannot stand where the
  register puts it is left out, and the export says how many: in open water, on a stairway, on a bridge deck the rule
  holds for, or with its trunk against a quay wall (12 in the 4th). The sun's shadows of the crowns (`shade`) are
  those of the trees the export drew, as it drew them (`collision.json`).
- **More buildings by hand.** Three in the 11th are done the way the Mairie is, each file's header
  saying what is measured, what a photograph gave and what is a guess. (A court that a model's wings close in,
  a hole of more than 30 m² in the ground its solids stand on, is open ground: drawn, and walked on where a
  passage leads in.) Saint-Joseph des Nations
  (`eglise_saint_joseph_des_nations.yaml`, 81 parts): plan, roofs, tower, spire and buttress lines
  from the returns; doors, clocks and belfry openings from three photographs. Sainte-Marguerite
  (`eglise_sainte_marguerite.yaml`, 78 parts): front block, low nave, high crossing and choir, arms,
  chapels and tower from the returns; the pediment, doors and the tower's slate from three
  photographs; its side windows and east end are guesses. The Bataclan (`le_bataclan.yaml`, 66
  parts): the front's levels, balcony, canopy, tiled roof, attic and the hall from the returns; the
  counts and the colours of the front from two photographs, as flat bands; no lettering. Its five
  first-floor windows are the `arcade` pattern, which is close and not a survey. Its outer walls
  stand on IGN's outline so that they meet the neighbours; the churches follow the LiDAR, which lies
  up to a metre from IGN's outline. The Bon Pasteur's file (`eglise_du_bon_pasteur.yaml`) adds a
  door to a fit that is otherwise left alone.
- **Statues and Wallace fountains.** `statues` asks Wikidata for every sculpture with a position in
  the area's bounding box (CC0; cached, never asked twice) and reads the Wallace fountains from the
  City's drinking-fountain register. Neither says what a work looks like, and LiDAR cannot: a statue
  under trees has no returns of its own. So each is a stand-in: a stone pedestal and a plain figure
  in a pose picked from the register's words (bust, equestrian, seated, kneeling, else standing; a
  robe if it shows a woman), in the register's material, facing the nearest street or path. Sizes are
  one rule (a standing figure of 2.1 m on a 1.5 m pedestal) unless Wikidata has a height. No statue
  is a likeness. Left out, with the reason in `statues_stats.json`: works that are gone, works on a
  building, plaques and reliefs, sculptures that are not figures, double entries, and anything where
  a monument with its own model stands. `config/statues.yaml` corrects one entry by its Wikidata id
  (pose, sizes, facing, position, extra solids, or leave it out); the step and the landmarks after it are made
  again when that file changes. In the 11th: 6 statues and busts,
  2 mounted figures at the Cirque d'Hiver and 9 Wallace fountains; Wikidata lists 83 sculptures in
  the area, most of them the City's history panels and wall plaques.
- **Roof detail.** Dormers and chimneys are by rule.
- **Métro entrances.** Position and direction from OpenStreetMap; the Art Nouveau surround is drawn
  only where OpenStreetMap carries the monument listing of a Guimard entrance (12 of 95 in the 11th);
  the others get a plain railing and a mast with a yellow M. Both are drawn as types, not surveyed:
  the real plain entrances vary more than this.
- **Lettering.** An alphabet drawn for the project; no font file.
- **Day.** Under "Paris now" the sun's place is computed from the date and the hour (good to a fraction
  of a degree); a chosen day or dusk has a fixed sun. A building's shadow is as long as its drawn roof
  makes it, on a 2 m grid, so its edge is soft and a narrow passage is all shadow or none. A tree's
  shadow is one soft blot on the ground, placed by the height of its crown; it does not fall on roofs
  or on other trees. Lamp posts, cars and other street furniture throw none. How many clouds there are
  follows the weather service under "Paris now"; where they are is a pattern, not a forecast.
- **Night.** Lamp positions and mast heights are from the lighting register (`lamps.json`, written by
  `export`); how far each one lights, and which windows and shop signs are lit, is by rule. The stars
  are scattered by a hash, not a star chart; the moon's phase is computed from the date, its place in
  the sky is fixed. Rain, snow and the state of the trees are choices in the viewer, not data.
- **Floodlit monuments.** After dark the monuments stand lit: a warm white wash over the monument's own
  walls from the ground to the top, a little less high up and on its roofs, gilding that answers it, and a
  glow on the ground at its foot; the houses beside it stay dark. Which ones: by rule
  (`landmarks.lit`): churches, town halls, railway stations, the opera, and monuments that are not a statue
  on a pedestal or a fountain (the Colonne de Juillet, the city gates, the Monument à la République). A hand
  file overrides it with `lit: true` or `lit: false`. The City lights some 300 sites, but no register this
  pipeline reads lists them, so the rule is a guess at that list. The export writes each lit monument's
  ground into its cell's side file and `lit.json` gathers them; the viewer draws them into a picture beside
  the lamp light (`sky.ts`). They go on at dusk and off at one in the morning. That hour is given up to
  play: since September 2022 the City switches its own monuments off at ten in the evening, and the map
  keeps the older hour so that an evening walk, and the Night button at eleven, still find them lit.

The look (ink and watercolour) is entirely in `web/src/look.ts` and does not depend on the area.

### Graffiti

What is painted **on** the walls is a layer of its own; what is **of** the city (a wall, a window, a shop's
shutter) is the cell. The export does not draw graffiti: it lists the walls a work may stand on
(`out/art_walls.json`: each stretch of bare wall with its foot, its free spans and its street, and
`out/art_edges.npy`: every first-ring edge of the buildings, with what the rule's front lays out on it), and the
`graffiti_rule` step places every work and draws it into `out/art/<cell>.glb`, one file a cell that has
something on its walls, listed in `out/art/index.json`. The viewer loads a cell's layer after the cell and drops
it with the cell; `?graffiti=0` does not load it. `compose` copies the layer files that changed into the map.

- **What a change costs.** A change to how a work looks (`make_*`, `draw` in `pipeline/graffiti_rule.py`), to
  where works stand (`fill_wall`, `fill_spot`), to `config/graffiti.yaml` or `config/artworks.yaml` runs the
  `graffiti_rule` step alone (`AREA=<name> uv run python -m pipeline.graffiti_rule`, or
  `uv run python -m pipeline.run --area <name> graffiti_rule`). The runner can keep the layer.
  When the step works it draws the whole layer (some 5 s on the 4th, 8 s on the 11th) and replaces only the files whose
  bytes changed. On the 11th, a line of drawing code changed: 7.7 s, 4 of 144 layer files written,
  0 of 243 cells, 0 side files, collision and hours unchanged; an opacity changed: 7.8 s, all 144
  layer files, 0 cells. Each rule carries a version bumped by hand
  (`DRAW_VERSION`, `PLACE_VERSION`), written in `out/art/_made_from.json` and printed. No rule of the cells
  reads the layer. No source in `pipeline/make/rules.py` gives it, and neither the export nor the
  build imports `graffiti_rule`, so the layer can never make a cell again. Both read `wallspans.py`.
- **What a layer-only change still needs**: a look at the pictures (`node scripts/shot.mjs`, some 6 m from a
  wall), `smoke.mjs` for the load, and the version check of the build; nothing touches collision, the paths, the
  hours or the ground, so the other checks of step 7 do not need running again.
- **Opacity** (`opacity` in `config/graffiti.yaml`): how strongly a work shows, `all` and a value per kind, a
  spot's own over it; `aged` thins half the works, by their seed, by up to that share more. It travels in the
  works' colours (`COLOR_0.b` = 16 + 100 x opacity), so an opacity change rewrites the layer files and nothing
  else. In the shader a thinned work leans towards the wall's pale stone and lets the paper's blotches and grain
  through, its ink line thinning with it; below 0.02 it is not drawn. Nothing is blended: no sorting, no extra
  pass, the same cost on a phone. One uniform (`uGraffiti`, set
  on the layer's mesh instances) scales every value live: the viewer shows each work at 0.6 of its own opacity
  (`GRAFFITI_DEFAULT` in `web/src/world.ts`, the person's choice on a phone), and `?graffiti=1` or any other value
  tries another without an export. The defaults (tags, stencils and buff 0.85,
  throw-ups and rollers 0.9, pieces and characters 0.95, paste-ups 1, `aged` 0.2) were chosen on sheets of five
  values at four walls by day, at dusk and at night: below 0.7 a tag goes in the night's wash.
- **The kinds**: tags (a writer's name in one of six hands, with drips and a mark beside it sometimes);
  throw-ups (classic, hollow, chrome or one colour, with a cloud, a shadow, drips, a shine); pieces (blocks,
  wild, bubble or 3d letters over a ground of cloud, bubbles, bars or stars, a character beside some); rollers
  (big flat letters high on a gable, a quay or a railway wall); characters (five figures of our own); stencils
  (one or two layers, 34 motifs of our own and a line of script, the street's motif repeated, sometimes three in
  a row); paste-ups (sheets, a row of prints, torn ones, cut-out figures, stickers at the door's jambs); buff
  patches (paint rolled over a cleaned work, a shade off the wall, where the City's reports are many). A newer
  tag sometimes stands over a buff patch, a throw-up or a piece. Each is seeded by its wall and its place along
  it: the same at every run. Flat, a centimetre or two proud of the wall, in the hand washes of `look.ts`.
  Nothing is read off a photograph and nothing is a real work: the letters are strokes of no alphabet.
- **The writers**: `writers:` invents some forty for an area, each with a name, a hand, an ink, a mark, a
  throw-up and a route; a tag, a throw-up or a roller near a route is that writer's seven times in ten, so a name
  recurs along a walk, with a crew mate's beside it now and then.
- **Where**: the bare ground floors of street fronts with no shop (under the sills, on the piers between
  windows, never in the door's bay, never on glass: the step lays the bays out as `look.ts` does); the party
  walls bare over a lower neighbour; the river's quay walls; the railway's retaining walls; the walls of the
  canal and the basins; and the known walls of `spots:`, covered in layers, over a rolled `ground` where the
  entry gives one, round the windows unless it says `cover: all`. Never on a building with a hand model, a hand
  door, house or shop front, a shop's building (but a spot that covers all), a school.
- **How much**: where `interim/graffiti.json` exists (the `graffiti` step, the City's "Dans ma rue" reports of
  graffiti cleaned off), the wall reports within 15 m of a place give it a likelihood, from none below 2 to the
  full rate at 30 and never above; throw-ups and pieces on fronts and gables only from 25. Those are reports of
  what the City's cleaners were sent to, not a census of the walls: a street that is cleaned often and one that
  is never reported both read low, and the map takes the counts as a relative likelihood only, with a firm
  ceiling, never one work per report. The cleaners do not go down to the water or the tracks, so those walls
  have a floor of their own. Without the file, a multiplier per arrondissement and per street stands in. The
  quarters of `zones:` (the islands kept clean, the canal's banks) count either way, and `volume` turns
  everything up or down.
- **Works drawn by hand** (`config/artworks.yaml`): a mosaic or a mural that stands in public space, drawn to
  resemble it from photographs looked at and not shipped, as flat shapes in the viewer's washes (a mosaic laid
  in tiles with grout between), on the wall the `artworks` step found for its OpenStreetMap point. Each entry
  names the work, its maker and its year and ends with `# Seen:`. Two so far: Robert Combas's "La femme, lumière
  de l'homme" (2000, rue des Haudriettes) and the mosaic panel by the Faïencerie Boulenger (rue de Paradis).
- **Shop shutters**: a rolled-down shutter carries a tag drawn in the shader with the shutter (`look.ts`
  `shutterTag`), so that it goes up when the shop opens; it is of the shop, not of the layer. Which shutters:
  each place's chance from the reports' `shutter` counts within `reach_m` (`config/shutters.yaml`), read by the
  export (`wallspans.shutter_tags`) into the place's hours row; `?graffiti=0` hides them too.
- **The figures**: `out/graffiti_rule_stats.json` (how many of each kind on each kind of wall, their triangles,
  the spots, the hand works, the layer files written) and `out/graffiti_placed.json` (every work); `AREA=<name>
  uv run python -m pipeline.graffiti_rule` prints the table. Triangles: some 68,000 on the 4th, 48,000 on the
  11th, 94,000 on the 10th, 29,000 on the 3rd, in the cells loaded round the walker a few thousand.
- **A specimen sheet**: `GRAFFITI_SHEET="x,y,bearing"` (the viewer's metres) while the step runs adds boards of
  every style there, for looking at the vocabulary in the viewer; never in a build that ships.

What was given up: the reports' `furniture` counts are not used (no street cabinet and no hoarding is drawn
for them to stand on); a spot on a front with windows covers them only where it says so; a tag on a shutter is
one invented scrawl, not a survey; fewer works are drawn by hand than were looked for (only those with a
photograph on Commons that shows the whole work).

## What does not carry over, and what to check in a new area

- **Paris only.** Nine of the sources are City of Paris datasets (kerbs, furniture, trees, lamps,
  terraces, parking, building volumes). Outside the city limits those steps have nothing to read.
  IGN and OpenStreetMap steps would run anywhere in France.
- **Built for the 11th.** Rules were tuned on one neighbourhood of 19th-century blocks: the mansard
  roof rule, the 3.7 m ground floor, shops only on fronts 7 m or higher, the furniture size classes.
  Expect them to read less well on a slab-block estate, a hill (Montmartre, Belleville: a ground
  floor follows a slope by 1.2 m at most, and fronts lower than 7 m not at all), the quays or the
  Seine.
- **Landmarks.** The fitted models give a landmark its true bulk, towers and roof, not its
  architecture: no portico, no columns, no sculpture, and a monument is a tapering block. A landmark
  IGN does not list as a named place with a real outline (many theatres are a point) stays an
  ordinary building. Twenty-nine have a hand model: twenty-eight files in `config/landmarks/` (thirteen
  of them bridges, two railway stations, one that only adds a door) and Saint-Ambroise (older, written as code in
  `pipeline/church.py`). A church's
  windows in a hand model are still the viewer's rule, spaced to the wall, not counted. A town hall's doors and windows are one pattern
  sized to the wall, not a survey of that town hall.
- **Statues.** A statue is where Wikidata puts it, which can be a few metres off, and looks like
  every other statue in its pose: the registers hold no shape, size or direction. Works Wikidata
  does not list, or lists without a position, are missing.
- **Ground faults and real steps.** The fault filter cannot tell a courtyard slab a storey up from a
  real terrace, stair or quay wall: both are flattened if they are smaller than about 13 m across.
  A larger step survives (in Popincourt, the 3.5 m between boulevard Beaumarchais and rue Amelot).
  `dtm.npz` keeps the dropped cells as `faults`; look at where they are in a new area.
- **LiDAR date.** Heights are as flown (2023 in the 11th). Check `lidar/tiles.json` for the date.
- **OpenStreetMap completeness.** Shops, passages through buildings and métro stairs are only as
  good as the mapping. A missing `building_passage` tag is a wall across a real passage.
- **Water.** Each stretch of open water lies flat at a level measured from LiDAR (the `water` step),
  with a plain wall down from the bank and a timber slab where two stretches at different levels
  meet. That is all a lock is here: no gate leaves, no sluices, no ladders, and a chamber stands at
  the level the survey happened to find it, full or drained. The quay wall is the outline of the
  water in OpenStreetMap, not a surveyed wall.
- **Bridges** each have a hand model (above), or the build does not go through. What a model shows
  above the deck is measured; ironwork, piers, arches and everything under a deck are by rule, not
  surveyed. The aerial métro is drawn only where it crosses a modelled bridge: the rest of a viaduct
  is not in the pipeline yet.
- **A redrawn outline** is noticed and the area rebuilt. One drawn larger than the ground its
  downloads cover needs those downloads again: the plan lists them and the run asks first. The old
  files are set aside, not deleted.
- **An outline that runs along a street.** The canal area's first outline cut boulevard de Strasbourg
  lengthwise: a strip of it with a métro station lay inside the area and could not be reached from the
  rest. The path check now leaves such a strip out of the walk and says so; the result is an area
  with a dead strip at its edge. Draw an edge through blocks, not along a street.
- **A fault nothing checks for** is still yours to see: a facade that looks wrong, a roof read badly,
  a landmark fitted to the wrong bulk. The faults list covers what can be walked and what the rules
  ask for, not how the result looks.
- **An area across two arrondissements** needs both listed. Cut to the neighbourhood, its
  OpenStreetMap queries are its own either way.
- **Cells are per area.** Two neighbouring areas are two separate viewers; nothing joins them.
- **Not automated:** the flyover keyframes, and the judgement of whether the result looks right.

## Hard rules the pipeline keeps

Open-licence sources only (list and attributions: `config/sources.yaml`, `ATTRIBUTION.md`); nothing
from Google; no photograph and no LiDAR point is shipped; no generative image model; no paid service
or API key; nothing under `data/` is committed; nothing is downloaded that the user has not agreed
to, and requests go only to the hosts of the open sources; an Overpass question is asked once and never
again while its answer is on disk.

The build never takes a default area or builds a map as an area. Under `data/areas/` and
`data/store/` it writes only into the named area's own folders. A map reads its parts' stores
and leaves each part to write its own files.
