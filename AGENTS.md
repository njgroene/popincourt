# Instructions for an agent

This repository is meant to be run by a coding agent working for a person, not by hand. If you are
that agent, this page is your brief: how to add a Paris neighbourhood, what you may decide yourself,
and what belongs to the person you work for. The reference behind it is
[docs/PIPELINE.md](docs/PIPELINE.md) (every step, every config key, every fault) and the
[README](README.md) (what each step looks like).

A person can start you with one line, for example:

> Add the neighbourhood round the métro station Jourdain (19th) to this project, following AGENTS.md.

## What is yours to decide, and what is not

| | |
|---|---|
| **Yours** | the area's config file, running steps, re-running a step that failed, repairing what a step reports as repairable, the order of work, a hand model for every bridge (rule 9) and every railway station (the station rule, below), an entry for every stairway of a river's lower quays ("A river", below), the check of every garden against the City's registers (the garden rule, below), small fixes to the pipeline when a new area shows a fault in it |
| **The person's** | agreeing to a download plan; every decision gate (`review`); whether to write a hand model for a landmark; whether a bridge may be left without one (`leave:` in `config/bridges.yaml`); pushing, deploying, opening a pull request; anything that adds a data source or a host |

Rules that hold whatever you are asked, short of the person changing them in so many words:

1. **Nothing is downloaded without the person's agreement to a plan.** Show them the plan's own
   numbers (sources, requests, size, licences) and wait. Do not pass `--yes` or `--approve` on your
   own judgement. If they have told you, in this conversation, that you may agree for them, record
   the agreement and tell them the numbers afterwards. An agreement to one plan is not an agreement
   to the next.
2. **Open-licence sources only**, and only the hosts in `pipeline/consent.py`. Nothing from Google
   (tiles, Street View, Earth), no paid service, no API key, no account. Do not add a host yourself.
3. **Every request goes through `pipeline/common.py`** (`http_get`, `download`): it keeps the
   ledger, the consent gate and the politeness rules. No `curl`, no `requests.get` of your own.
4. **Be polite to the servers.** Panoramax: at most 2 requests a second; on a 429 wait 60 s; after
   three in a row stop and say so. Overpass: a query is sent once, and never again while its answer
   is on disk. Do not delete anything under `data/raw`.
5. **Photographs are read, never shipped.** No photograph, crop or colour sampled from one goes
   into `data/areas/*/out` or `web/`. No generative image model, no photogrammetry, no splats.
6. **Never commit anything under `data/`**, and never a photograph. Commit only files you wrote or
   edited, one commit per piece of work, on a branch if you are on `main` and were not told
   otherwise. Do not push or deploy unless asked.
7. **A decision gate is answered by the person.** Show them the sheet and the commands; do not run
   `--accept` or `--refine` for them.
8. **Say what happened.** A step that failed, a check you skipped, a fault left open: report it as
   it is.
9. **Every bridge gets a hand model.** The `bridges` step fails, and the run stops, while a bridge of
   the area has none: no area is built with a bare deck in it. Writing them is your work, not a
   question for the person: see "Bridges" below. Only the person may leave a bridge out.

## Adding a neighbourhood

### 1. Ask, if you were not told

- which neighbourhood, and which arrondissement(s) it lies in;
- how to draw its outline: a disc round a métro station (simplest), the hull of some stations and
  streets, a whole arrondissement, or a GeoJSON polygon;
- nothing else. Everything further has a default.

### 2. Check the tools

```
uv sync
cd web && npm install && npx playwright install chromium && cd ..
uv run python -m pipeline.run --list
```

### 3. Write `config/areas/<name>.yaml`

The smallest that works (all keys: [docs/PIPELINE.md](docs/PIPELINE.md#the-area-config)):

```yaml
title: Jourdain
arrondissements: [19, 20]
outline:
  kind: around
  centre: {station: Jourdain}      # as OpenStreetMap names it, or {lon: .., lat: ..}
  radius_m: 250
```

Start small (0.2 to 0.6 km²). A whole arrondissement works (`outline: {kind: district}`) and costs
ten times as much. Leave the optional keys alone on a first build.

### 4. Draw up the plan and get it agreed

```
uv run python -m pipeline.run --area <name> --plan
```

Give the person the table it prints: each source, its requests, its size, its licence, the total
and the free disk space. If the plan carries notes (water in the area, a town hall), pass them on
with your recommendation; a note about water usually means adding `osm: {bundles: [water]}` to the
config and planning again. Street art and public artworks (murals, graffiti walls, Invader's mosaics,
sculptures: OpenStreetMap's `tourism=artwork`) are the `art` bundle, `osm: {bundles: [water, art]}`: add
it when the person wants them listed; it is one more line in the plan (`overpass-art`, one request, under a
megabyte) and the `artworks` step lists and counts them; those you draw by hand ("Street art", below) stand on the walls it
found. Where graffiti is reported
(the City's "Dans Ma Rue" register, ODbL) comes with `graffiti: true`: one line more in the plan
(`paris-dansmarue-graffiti`, one CSV request an arrondissement, some 3 to 7 MB each), and the `graffiti` step
writes a density of reports by place. They are graffiti that was cleaned off: where it comes back, not a census.
When they agree:

```
uv run python -m pipeline.plan --area <name> --approve
```

An outline given by station or street names can only be planned in full once OpenStreetMap has
placed them: the run stops a second time after the `test_area` step (exit code 3). That is the
gate working. Show the new plan and ask again.

What to expect: 0.4 to 0.7 GB for a small neighbourhood whose LiDAR tiles are new, plus the street
photographs the `fronts` step reads (about 900 per km², 0.35 MB each; `fronts: {photos: N}` sets
another allowance, `fronts: false` leaves the step out). LiDAR tiles, aerial squares and street
photographs are kept once for all areas: an area beside or over one already built fetches only what
is new, and its plan says how much was on disk.

### Adding an arrondissement to the map

The project's map is `paris` (`config/areas/paris.yaml`): it is not built, it is put together from its
`parts`, each an arrondissement built by itself on the city's grid
([docs/PIPELINE.md](docs/PIPELINE.md), "One map, built by arrondissement"). To add one:

1. Write `config/areas/paris<N>.yaml`: `arrondissements: [<N>]`, `outline: {kind: district}`,
   `grid: city`, `landmarks: auto`, and `osm: {bundles: [water]}` if the plan notes water
   (`config/areas/paris10.yaml` is the example). Leave `fronts: {photos: on_disk}` out: that is for an
   area cut from ground already photographed.
2. Plan it, get the plan agreed, run it, and finish it by itself as any area: bridges, stations, the
   report, the viewer checks with `AREA=paris<N>`. Its ground reaches 100 m past its outline, so a
   bridge or a park on the border may already have a model or a row from the neighbour.
3. Add its name to `parts` and its number to `arrondissements` in `config/areas/paris.yaml`, then
   `uv run python -m pipeline.run --area paris`. Its plan should say there is nothing to fetch but what
   the map itself reads; if it lists more, stop and say so rather than ask the person to pay twice. The
   `compose` step (`pipeline/make/map.py`) reads the parts' stores and takes each cell from the part
   that owns it. It runs a part's export again by itself if a neighbour's ground along the border
   changed, if the part lacks a build record or `out/records/about.json`, or if its files no longer
   match its store's stamp. Allow 50 to 70 s a part. A change to wall paint or records alone also
   makes the map run again.
4. Read the `compose` line of the report: every shared edge must be 0 cm apart and no cell left
   unmade. Then walk across each border street in the viewer, and run the checks of step 7 on `paris`.
5. Remake the guides: `uv run python -m pipeline.catalogue`, `uv run python -m pipeline.shopguide`, then
   `uv run python -m pipeline.arrguide` (docs/guide: the front page and a page per arrondissement, read from
   `parts`). The new one's page is made with no code change; give it an entry in `config/arrguide.yaml` (its
   introduction from pages you opened and name, its notable sites, a walk, and the shots for its pictures).

Never build several arrondissements as one area: that was the old way, and it builds everything again
for each one added.

### 5. Run it

```
uv run python -m pipeline.run --area <name>
```

Name the area on every run (`--area <name>` or `AREA=<name>`, except for `--list`). There is one way
to build, through the store. Unset `OLD_EXPORT`. Any value except `0` or the empty string stops
the run. To check a built arrondissement, run `AREA=<name> uv run python -m pipeline.make.cells --audit`.

It takes from a few minutes to half an hour, most of it downloading: run it in the background and
wait for it, do not poll. If it stops, resume with the same command.
Exit codes: `0` done; `3` stopped to ask for an agreement (step 4); `1` for an audit difference
or a failed step. A first run of an area with bridges stops at `bridges`: that is
the bridge rule (below), not a fault.

**What runs again.** Name steps after the area to run just those, or use `--skip a,b` to leave
those out. The runner watches 18 steps. It leaves a step alone while its code, the files it read
and wrote and the folders it listed still match `data/areas/<name>/interim/kept.json`. It prints
`kept: N file(s) read and M written as they were` and marks the step `"kept": true` in
`interim/run.json`. An edit to the area's config makes them all
work again. So does a file appearing or going anywhere in `config/` or down one level in the
area's `interim/` or `out/`, apart from bookkeeping and `.tmp` files.

Without a matching record the step runs. If the runner removes files to stop the step returning
its old work, it prints `<step>: made again (<why>): <files> taken away first`.
To make one step work again, remove its entry from `kept.json` and run it. `KEPT_OFF=1` turns off
the watch. Steps can still return existing files. To check the record, use `--audit` or
`KEPT_AUDIT=1`. The runner reruns each step it would have kept and compares the files.
A difference is an open fault (`kept_wrongly`) and the run exits 1.

**Find what you saw in the viewer.** Use the element's id or the viewer's `x,y` in metres to
find the rule or the hand file and entry to change. These examples use the Paris map.

```
AREA=paris uv run python -m pipeline.records bridge:78327546
AREA=paris uv run python -m pipeline.records --at -947.7,-1111.9 --n 3
```

Every element has a lasting id and a record in `out/records/`. The export writes `<cell>.json`,
`graffiti_rule` writes `<cell>.walls.json` and `about.json` gives the sources and licences.
The site's build leaves these files out. An element named by its place gets a new id if the rule
moves it. So does a shop known only from the City's survey if its sign, trade or address changes.
For a reissued building id the command knows only what was built here. Give it `--rnb <id>` or `--near X,Y`
if the old id came from elsewhere. Some colours still depend on list order.

**The store.** `data/store/<name>/` keeps what each part gave and how it was made (up to eight
traces a part), so that a change taken back can find the old work there. A build never deletes
an object. To see what is there and make room:

```
AREA=<name> uv run python -m pipeline.make.store size              # objects, bytes, records, traces, refs, objects no longer named
AREA=<name> uv run python -m pipeline.make.store sweep --dry-run   # how many would go and how much room that would make
AREA=<name> uv run python -m pipeline.make.store sweep             # take those objects out
```

A sweep keeps every object named by a trace still on disk, a ref, a variant or the map's keep file.
Never run one while a build of that area runs.

### Bridges

The run stops at `bridges` (it is the step's failure, exit code 1) when a bridge has no model. Then:

```
AREA=<name> uv run python -m pipeline.bridges                    # every bridge, and what it stands as
AREA=<name> uv run python -m pipeline.bridges draft <way id>     # a first model, measured in the LiDAR returns
AREA=<name> uv run python -m pipeline.bridges draft <way id> <way id> ...   # one bridge mapped in several pieces
```

A draft is a file in `config/landmarks/` with `draft: true`: the span, the deck's line of heights,
its width and what stands along each edge are measured; the pavements, every thickness and all that
is under the deck are set by rule, and its comments say which is which. It counts as a model, so the
run goes on. It is not finished: after the build, look at each bridge in the viewer from its deck and
from beside it (`node scripts/shot.mjs`), correct the file (a girder that is really a screen, a
parapet the survey missed, a viaduct or a gantry the draft says stands over the deck and did not
draw, steps that must come down to the drawn ground), write in its first lines what the bridge is and
what was measured, take `draft: true` out, and run again. The path check must cross every one, and `node scripts/bridges.mjs`
must find no hole in its sides or at its heads. The
files already in that folder are the examples: footbridges with steps, a swing bridge, road bridges
over a canal, girder bridges over railway tracks, a boulevard bridge with a métro viaduct over it.

The rule leaves out, by itself and with the reason in the report: a stretch of street only tagged as
a bridge, a bridge OpenStreetMap marks private, one wholly beyond the outline. Anything else that
you think should be left out is the person's decision; if they agree, it goes into
`config/bridges.yaml` under `leave:` with the reason.

### Railway stations

A mainline station above ground (OpenStreetMap: `railway=station`, `train=yes`) is a landmark, and the
pipeline cannot fit one: IGN lists stations in a table it does not read and maps each as a dozen
footprints, so a station left alone is drawn as a dozen houses. The `landmarks` step names every station
that has no hand model; writing it is your work, as a bridge's is, and it is the largest hand file an
area will ask of you.

```
AREA=<name> uv run python -m pipeline.landmarks stations                          # each station, and its file if it has one
AREA=<name> uv run python -m pipeline.landmarks plan "<station name>" <axis> <reach>   # the LiDAR heights over it, in a frame
```

The file names the station (`station: <OpenStreetMap name>`), stands at `place: [x, y]`, and gives its
`site`: the ground of all its buildings, in the file's frame; every footprint that lies mostly on the site
gives way to the model. Measure from the returns: the plan, every eave and ridge, the halls' roofs, the
platform roofs. Take what the parts are from what is published about the building, and say in the
header which is which. `config/landmarks/gare_de_l_est.yaml` and `gare_du_nord.yaml` are the examples;
`mirror` and `row` keep a long symmetrical front short, `walls: fan` and `walls: glazed` are a station's
walls (`walls: curtain` is a modern hall's, all clear glass). Then look at it in the viewer from the
forecourt, from the air and from the tracks. No lettering; a statue's likeness is made by hand, under the rule for public art (below, "Changing the pipeline"). The
tracks, the ballast, the platforms and the fence round the railway's land are not the file's: the
`railway` step draws them from OpenStreetMap and closes that land to the walker, so pictures from the
tracks are taken with `node scripts/shot.mjs`, not on foot. A hall that is open to the tracks is drawn
open: a solid (a `box` from the ground) only where its concourse is, and behind that its roof on thin
walls and posts, so that the rails run in under it; a box that reaches the ground shuts the tracks out.
Near a railway the export draws the ground on two levels by itself: the streets' and the track bed's, with a
retaining wall and a parapet between them (`pipeline/terrain.py`; [docs/PIPELINE.md](docs/PIPELINE.md), "The
railway"). After a build walk each street beside the tracks (it must run level, with the tracks to be seen over
the parapet), look at each railway bridge from its deck and from the tracks, and at every street that lies over
the tracks: no rails, ballast or fence may show on a deck or a street, no street may dip towards the cutting, and
nowhere may the walker get down to the bed.

### Parks and gardens

No garden is drawn from one source alone: that is the garden rule. The `parks` step sets every park and garden
OpenStreetMap maps against the City's two registers (the green spaces: fenced or not, shut at night or not, the
outline; the season's hours, garden by garden), and the `playgrounds` step sets out what stands on each
playground and games ground OpenStreetMap maps. What the sources disagree on, and what none of them says, is
written into the report. Reading that list and settling it is your work, as a bridge's model is:

```
AREA=<name> uv run python -m pipeline.parks                      # every garden: its fence, its gates, its hours, and whose word each is
AREA=<name> uv run python -m pipeline.parks look "<garden>"      # the street photographs along its railing, on a sheet
AREA=<name> uv run python -m pipeline.playgrounds                # every playground and games ground, and what was set on it
```

| The `parks` line says | What you do |
|---|---|
| a garden fenced, or left open, **on the register's word** | look at it once in the viewer: the railing must run where the pavement ends, not across a path |
| a garden of the register that is **not on the map** | look at the place (the aerial picture, `look`). Open ground with no railing stays as it is; a fenced garden nobody mapped is a fault of the rule, to fix there |
| a garden **not in the register** | it is not the City's (a housing estate's, a school's, a church's): check that it is public at all, and `leave:` it in `config/parks.yaml` with the reason if it is not |
| gates **set by rule** | make the sheet with `look`, find the real gates in the photographs (a gate is a break in the railing with posts, often beside a notice board), and write them under `gates:` in `config/parks.yaml`. A garden whose photographs show no gate keeps the rule's, and you say so |
| hours **by rule** | nothing; the register of hours does not have that garden this season |
| `playgrounds`: a ground **with no room** for a piece | look at it; a playground under trees is drawn with fewer pieces, and that is a limit, not a fault |

The sheet is made of photographs: it stays under `data/raw` and nothing of it is shipped. Every piece of play
equipment is a plain stand-in set out by rule, not a survey; no maker's model is copied. After a build, walk
into one garden of each kind (a square behind its tall railing, a promenade behind its low one, a playground,
a boules ground) by day, and stand at a gate after closing.

### A river

Round a stretch of water of 2 ha or more (the Seine, a dock) the export draws the banks on two levels by itself:
the street, a quay wall with a stone parapet, the lower quay, the water (`terrain.banks`;
[docs/PIPELINE.md](docs/PIPELINE.md), "The river's banks"). Where no lower quay lies between, the same parapet
runs along the water's edge. The lower quays are walked: by their ramps, which are in the ground, and by their
stairways, and **every stairway gets an entry by hand** in `config/stairs.yaml`, as a bridge gets a file. That is
your work:

```
AREA=<name> uv run python -m pipeline.stairs                       # every stairway, and what it stands as
AREA=<name> uv run python -m pipeline.stairs draft [<way id> ...]  # first entries, measured in the LiDAR returns
AREA=<name> uv run python -m pipeline.stairs plan <way id> ...     # the returns round each, in plan and in section
```

A draft is not finished. The report's `water` line names each stairway that was not drawn, with the rise the
drawn ground has between its two ends: a line drawn foot first, one that stops short of the street or of the quay,
half of a flight that OpenStreetMap maps in two pieces. Correct the entry on its plan (the line from a step onto
the street to a step onto the quay, the top first; the landings; which side is the quay wall and which a parapet
over the drop; `enter: left` or `right` for the usual flight along the wall that one comes onto sideways through a
gap in the parapet; `top: street`, with `head: N`, for one whose first metres are cut into the pavement), build, look at each from the street, from the quay and on foot, and take `draft: true` out.
`leave:` in that file, with the reason, is for a stairway that is not one of the quays' (steps down into a
monument, into the water).

A stretch of water named in `config/quays.yaml` (so far the Bassin de l'Arsenal, the Seine's right bank in the 4th
from the Voie Mazas to the pont au Change, and the Île Saint-Louis's quais de Bourbon and d'Anjou and square Barye) has its lower quays drawn flat, by
hand (`pipeline/quays.py`, [docs/PIPELINE.md](docs/PIPELINE.md), "Quays drawn flat"). For each you write its
`region` and, for each flat surface in it, a `ring` with straight borders (a wall on the returns or on what
OpenStreetMap maps; the ring may run out into the water, whose own outline is the edge), its `level` (the middle of
its returns), or a `ramp` with two `levels` for an inclined plane, and in words its `surface` and its `edges`, read
off photographs. Pieces that touch meet at one level; only a piece and the street have a wall between them.

```
AREA=<name> uv run python -m pipeline.quays          # every piece: its level, how far its returns lie off it, its words
AREA=<name> uv run python -m pipeline.quays plan     # the pieces drawn on the returns
```

Then check that every stairway's top lies on the street and its foot on a piece (`pipeline.stairs`, the report's
`water` line), and look at it as for any quay. A quay file changes the export only through the `stairs` step, which
keeps a copy of it: run `pipeline.run --area <name> stairs export`, not `export` alone, and `life` after it (the
street life's lanes are read off the export's quays: run before, they stand people in the air over a new quay).

What the islands taught. A ring runs out into the river on the water's side only (a buffer of the water line both
ways reached over the wall onto the street), 12 m out where OpenStreetMap's water stops short of the coping, so that
the kerb's strip of water goes to it. Two stretches that meet under a bridge are cut on the same line, each ring
running on past it before the cut. A walk on a quay planted with trees goes on the water's side of the trunks: the
path check's raster is flat and does not see a quay under a street, so lay the walk on `collision.json` (trunks,
posts, the stairways' decks) and let `quays.mjs` judge it. Where no lower quay lies under the wall but the bank rule
drew slivers of one, an entry with a `region` and no pieces runs the street to the water; a lower quay narrower than
the ground's 7.5 m squares (the quai d'Orléans) is left to the bank rule, with the reason as a comment in the file.

Each piece also says, read off photographs and drawn by rule: `paving` (setts, flags, asphalt, concrete or gravel),
`kerb` (the water's edge as straight lines with the land on their left, drawn on the mapped edge where it is straight;
the water is cut on them and a stone coping runs along them), `bollards` and `posts` (every so many metres along the
kerb). A region must stop a metre short of a quay the bank rule draws (touching it remakes that whole quay along the
river); where the walker goes on onto that quay, write a `join: true` piece across the gap. Write the routes a walker
must be able to take under `walks:` (the way down to the next quay, a lock's footbridge); `node scripts/quays.mjs`
takes each there and back, and `WALKS=1` takes only those. The area's outline stops the walker: a route that crosses it
ends there, and you say so. Lay a route round what stands on the quay (trees, benches, bicycle stands, a terrace's
tables), a metre or more clear of it, and with points no more than 3 m apart on a ramp: the check counts any drop of
more than a metre between two points as a fall. A bridge the rule left as "a street tagged as a bridge" because it
stood on land gets a hand model once a quay drawn flat passes under it (the footbridge of the Port de l'Hôtel de
Ville); a ramp of such a bridge that is filled to the ground is written with `solid: true` walk pieces, whose sides
are walls on both levels.

Boats are set out by rule where OpenStreetMap maps a port or a pier, and the booksellers' boxes on the parapets
of the quays that `config/bookstalls.yaml` names; neither is a survey, and nothing on them is lettered.

After a build walk each quay street (it must run level, with the river to be seen over the parapet, and never
slide down to the water), go down each stairway and each ramp and along the quay under a bridge, look at each
bridge's abutments against the walls and through its arches from the water (`node scripts/shot.mjs` with a
negative eye height), and at the banks from a bridge: a wall that zigzags, a street that dips, ground showing in
the water, an arch one cannot see through are faults of the rule, to fix there. `node scripts/quays.mjs` walks
every stairway down and up again. A footway over a lock, between two lower quays, is noted by the path check and
owed no crossing. A park or a garden whose lawns the street plan borders with rows of posts gets those rows as
low borders; a garden nobody can get into is named by the path check with the reason.

### Street doors

Every front built before 1915 gets a door by rule: a coach door or a stair door, its arch, its paint and its
leaves by lot (`gateRule` in `web/src/look.ts`). A door that is known (the portal of an hôtel the monuments
list names, a famous red or blue coach door) is written by hand into `config/doors.yaml`, in the words the
drawing has; the `doors` step sets it into its wall. Add doors when the person asks for a quarter's, as for a
landmark; for each:

- its place is the City's address plaque (`at: [lon, lat]`) and the way its wall looks (`faces`, degrees
  clockwise from north); its `opening` is the width and the height at the crown, estimated from a person or a
  car in the photograph;
- what it is made of is read off photographs you look at (Wikimedia Commons, the Ministry of Culture's POP
  base) and do not ship, and the entry's last line says what was seen. A door you have no photograph of is
  left to the rule: do not invent one;
- nothing is lettered; a mask, a relief or a coat of arms is a plain keystone or `cartouche`;
- a building that has a hand model draws its own doors: its portal goes into that model, not into this file.

```
AREA=<name> uv run python -m pipeline.doors      # each door, where it was set, and those whose wall was not found
```

Then look at each from the street (`node scripts/shot.mjs`, some 8 m before the wall): it must stand in a
wall and not across a corner, clear of a shop window, and at the house the entry names.

The same file holds the gates that stand open onto a passage (`open: true`, with the OpenStreetMap `ways` of
the passage): the export cuts those ways through the buildings, the gate stands where its way meets the
front, and its leaves are drawn folded back inside the mouth. Only a passage that is public is cut; a gate onto
one marked private (passage Sainte-Avoie) is drawn shut, and a passage whose gate nobody photographed has no
entry. Check each on foot: the walker must go through, and the frame must stand round the mouth.

`config/houses.yaml` is the same kind of hand list for whole fronts: the few timber-framed houses (rue
François-Miron, rue Volta, rue des Barres), drawn over the rule's ground floor, with their gable stood on the
roof by the export; and an entresol seen on a row of old fronts, which overrides the rule's lot (every front
before 1850 that is high enough has one chance in four of one, and keeps it only where its floors leave room). A house with no photograph has no entry.
The `doors` step sets both, and names those whose wall was not found.

### Shop fronts

A shop's front is drawn by rule for its trade. A front that is known (a listed brasserie, a café whose case is
the street's landmark) is described by hand in `config/shopfronts.yaml`, in the words its header gives; the
export draws it in place of the rule's front for that shop alone. Add fronts when the person asks, as for a
landmark; for each:

- `shop` is its OpenStreetMap id, its row in `interim/shops.gpkg`; a front whose row cannot be established (shut,
  another trade, two shops at the address) but whose wall is sure is written with `wall: true` and the reason, and
  stands on the wall at its `at` (the address plaque), unnamed; one whose wall is not sure either is written with
  `untied:` and the reason, and is drawn nowhere;
- what it looks like is read off photographs you look at (Wikimedia Commons, a street photograph already on
  disk) and do not ship, and the entry's last line (`# Seen:`) says what was seen. A coarse or distant view gives
  layout and colour only; a front you have no photograph of is left to the rule;
- nothing is lettered but the shop's own name; a painted panel is a plain panel in its border, a sign a plain
  board; no emblem, no mascot, no poster, no person;
- a front under a hand model's arcade goes into that model.

```
AREA=<name> uv run python -m pipeline.shopfronts   # each front: drawn, no such place, no wall found, untied
```

Then look at each from 8 to 10 m out (`node scripts/shot.mjs`) beside its photograph: the case, its colour, the
awning or the marquise, the terrace, at their true size; correct the entry and run again (only its cells are made).

Each front drawn also has an entry in the guide to the shops and restaurants (`docs/SHOPS.md`, `docs/shops/`,
made by `pipeline/shopguide.py`). Its note goes into `config/shopguide.yaml` under the front's `id`: three to five
sentences about the place (when it opened and under whom, what it is known for, what became of it, whether its
front is a listed monument), each fact from a page you opened and name under `sources` (Wikipedia, the Ministry
of Culture's POP base, paris.fr, the place's own site), in your own words; where nothing is found, say what the
front is and no more. Nothing about how the model is made: the page says that once. A front with no note still
appears, and the generator names it.

### Street art

What is painted on the walls is a layer apart from the cells ([docs/PIPELINE.md](docs/PIPELINE.md), "Graffiti"):
the export lists the walls, and the `graffiti_rule` step places and draws every work into `out/art/<cell>.glb`, in
seconds, never making a cell again. Graffiti is drawn by rule: tags in a writer's hand, throw-ups, pieces, rollers,
characters, stencils, paste-ups and buff patches, all invented, on the bare walls the rule finds, as many as the
City's reports of graffiti cleaned off make likely (`interim/graffiti.json`, the `graffiti` step; `graffiti: true`
in the area's config). How much and how strongly is the person's to say: `volume`, `rates`, `opacity`, `reports`,
`zones` and `writers` in `config/graffiti.yaml`, and the shutters' tags in `config/shutters.yaml`. Yours:

- `spots:` in `config/graffiti.yaml`, the walls known for graffiti (a free wall, a canal's bank, a lane): each gives
  its place (`at`, the nearest building wall within 25 m takes it; `faces` to choose among them), its size, its foot
  and how full it is, whether it is painted over its windows (`cover: all`) and over a rolled `ground`, and ends
  with a `# Seen:` line saying where it was read about or seen. Read about it on the web, never on Google; draw a
  wall in the styles, never a copy of a work on it;
- `config/artworks.yaml`, when the person asks for a quarter's murals and mosaics: a work that stands in public
  space drawn by hand to resemble it, as flat shapes in the viewer's washes (a mosaic in tiles), on the wall the
  `artworks` step found for its OpenStreetMap point (`faces` and `shift_m` to correct it). Find a photograph on
  Wikimedia Commons, then the artist's or the City's pages, never Google; look at it, keep it in scratch, never
  ship it; a work with no photograph that shows it whole is not drawn. The header names the work, its maker and
  its year; the last line is `# Seen:`. Nothing by Invader (a project of its own), no portrait of a living or
  recently dead person, no logo, no lettering (a signature is left out);
- after a change, run the step and build, and look (`node scripts/shot.mjs`, `VIEW=390x844x2`, some 6 m out; a
  hand work beside its photograph at 6 to 10 m): a work must stand on bare wall, under a sill or on a pier, never
  on glass, a door, a shop front or a hand model, unless its entry says so. The viewer shows each work at
  0.6 of its own opacity (the person's choice); `?graffiti=1` or another value in the address tries another
  strength without a run.

```
AREA=<name> uv run python -m pipeline.graffiti_rule     # the layer: how many of each kind on each wall, the spots, the hand works, the files written
```

No real tag, word, signature, logo or character is drawn, and no work of Invader (his works are left out of the
`artworks` list too). A mural that is a portrait of a living or recently dead person is not drawn.

### 6. Read the report, and pass it on

```
uv run python -m pipeline.report --area <name> --md
```

One line a step: `ok`, `look`, `failed` or `not run`, with what the step made and the faults it
found. Give the person the whole table, not a summary of it, then deal with each line that is not
`ok`:

| The report says | What you do |
|---|---|
| a fault **repaired** | nothing; mention it |
| a fault **noted** | nothing; it is a limit of the data |
| a fault **open** with a place | look at it in the viewer (`?x=..&y=..`, or a picture: `node scripts/shot.mjs`), then fix the cause if it is in the config or the code, or describe it to the person |
| `id_collision` in `export`, `graffiti_rule` or `compose` | give different elements distinct ids and make sure both neighbours put the same element in the same cell |
| `bridges` failed: a bridge has no hand model | write it: "Bridges" below. The run goes no further until each has one |
| `bridges`: a model is still a draft | look at that bridge in the viewer, correct its file, take `draft: true` out |
| `bridges`: a bridge left a plain deck, with its reason | nothing; pass the list on |
| `landmarks`: a town hall on its fitted model | tell the person; write `config/landmarks/<name>.yaml` only if they ask (examples in that folder) |
| `parks`: gardens fenced on the register's word, gates set by rule, a garden of the register not on the map | the garden rule: "Parks and gardens" above. Settle each, or pass on what stays open |
| `landmarks`: a railway station with no hand model | write it: "Railway stations" below. The run goes on without it, but the area is not finished |
| `doors`: a door of `config/doors.yaml` whose wall was not found | the plaque is across a court or the building has a hand model: correct `at` or `faces`, or take the entry out and put the door into the model |
| `shopfronts`: a front with no such place, no wall found, or untied | "Shop fronts" above: correct `shop`, or `bays` and `over_door`; an untied front waits for someone to establish its place |
| `stairs`: a stairway with no entry, or still a draft; `water`: a stairway not drawn | "A river" above: draft it, correct it on its plan, look at it |
| `review`: periods wait for a decision | step 8 |
| `pathcheck`: a target not reached, a street cut off | the outline probably runs along a street: move its edge and run again |
| a step `failed` | read the error in the report, fix it, run the pipeline again |

`data/areas/<name>/report.html` is the same report as a page with a map; give the person its path.

### 7. Build the viewer and check it

```
cd web
AREA=<name> npm run build
AREA=<name> node scripts/smoke.mjs                 # walking, collision, touch
node scripts/metro.mjs <outdir> <name>             # a ride on the métro (skip if the area has no station)
node scripts/markets.mjs <outdir> <name>           # open-air markets (skip if it has none)
node scripts/life.mjs <outdir> <name>              # the street life: cars, buses, cyclists, walkers
node scripts/parks.mjs <outdir> <name>             # the parks: their fences, their gates open by day and shut at night
node scripts/quays.mjs <outdir> <name>             # a river's lower quays: every stairway walked down and up (skip if it has none)
node scripts/bridges.mjs <outdir> <name>           # the edges of every bridge and quay street: nowhere does the walker drop off (skip if it has none)
node scripts/sound.mjs <outdir> <name>             # the sound: steps, traffic, rain, birds, the button
node scripts/clock.mjs <outdir> <name>             # the one clock
node scripts/hours.mjs <outdir> <name>             # opening hours
npm run screenshots                                # the six review viewpoints
```

Each script prints `FAIL` lines and exits non-zero when something is wrong. Run them one at a
time, and do not rebuild `web/dist` while one runs. Then look at the screenshots yourself before
showing them: a street that ends in a wall, a building in the roadway, water one can walk on are
things the checks can miss.

`AREA=<name> npm run dev` serves that area for the person to walk through (`AREAS=all`: every exported
area, each at `?area=<name>`). Without `AREA` it is the map (`config/active_area`: `paris`). A check script
reads `web/dist`; `DIST=<folder>` points it at another build, so that the build being served to the
person is not replaced under them (`npx vite build --outDir dist-check`, then `DIST=dist-check node scripts/...`).

### 8. Hand over the gates

If the area has `audits: [reference]`, the last step makes a sheet setting street photographs
beside the viewer's picture from the same place, period by period, and waits:

```
data/raw/areas/<name>/reference/review/index.html          # the sheet: give the person this path
AREA=<name> uv run python -m pipeline.review --accept 2    # theirs to run, or to tell you to run
AREA=<name> uv run python -m pipeline.review --refine 2 "balconies too heavy"
```

A `refine` note is work for you: change the rule in `web/src/look.ts`, run the step again (the
decision lapses by itself), and show the new sheet.

### 9. Report

End with, in this order: the report table; the download figures against what was agreed
(`consent.json` has both); what the checks said, each by name; what is open and whose move it is;
where the pictures are. Then, only if asked: commit the config (`config/areas/<name>.yaml`,
`<name>.origin.json`, the bridge files and any other hand files), never `data/`.

## How the fronts are made, in one paragraph

So that you can explain it: IGN dates most buildings; `eras` sorts each into one of eight periods;
`web/src/look.ts` draws a front of each period by rule, with a few variants (brick or stone, four
washes, four bay widths). `fronts` then fetches street photographs taken all round from Panoramax,
sets each street front square using the footprint and the roof height, and reads it by plain
image arithmetic: red brick or not, how warm or grey the wall is among its period, how wide the
bays are. The export turns that into the variant to draw. A front that cannot be read keeps a
variant by lot, so the period's skin is always the fallback and a wrong reading can only pick
another skin of the same period. Floors come from IGN's count of levels, not from photographs
(read from photographs they were right half the time, so that reading was taken out).

## Changing the pipeline

A new area often shows a fault in a rule. When you fix one:

- This is a place to walk in before it is a copy of a survey. Where the data and a ground that plays
  well disagree (a street that sags towards a cutting, a hump for a bridge, a way down onto the
  tracks), design the ground and say in `docs/PIPELINE.md` what was given up; `pipeline/terrain.py` is
  the example. The limits on sources, photographs and likenesses are not loosened by this.
- Check the PlayCanvas version in `web/package.json` and its documentation before writing engine
  code; do not write its API from memory.
- A step before `export` writes its interim files only when their content changed (see the end of
  `pipeline/eras.py`). When a file of `interim/` (less plans and bookkeeping) or a hand file
  the export reads is more than half a second newer than `out/cells/index.json`, the export checks every part
  against its traces. It makes again only the parts whose reads or code changed, and writes a cell
  file only when its bytes changed. Write a new cell file beside the old one and move it into
  place (`gather.whole`). The map may hold a hard link to the old one. Keep new steps after
  `export` from writing into `interim/`.
- Put a step in `kept.KEPT` only if its files determine its work. Leave out a step that depends on
  the clock, the network or the environment. If it uses only a few keys of a JSON file that changes
  often, use `kept.read_json_keys(path, keys)` and use **no other key** of what it returns.
- Class a new module cache in `pipeline/caches.py`. Put one that keeps what it read in `KNOWN`
  with the function that fills it. Otherwise put it in `NOT_FROM_FILES` with the reason. Look into
  any `cache_untapped` the runner reports.
- Run the standing exam **on a scratch copy only**. It edits code, config and data. Give the
  copy its own data and no `.git`. Run `uv run python -m pipeline.make.exams.kept <copy> --fresh-store --fault`.
  This empties the tested areas' stores, checks each edit against the audit and a fresh build,
  takes it back and tests that the audit catches a missed read. Read `data/exams/kept/summary.txt`
  in the copy.
- Run the steps a local change goes through, as for any change: `uv run python -m pipeline.run
  --area <name> parks export` (or `landmarks export`, `stairs export`, `export doors`). On the 11th
  a warm run of all steps but `review` took 3.0 s unchanged, 48.0 s after a height change and
  22.6 s after a door change. `MAKE_TIMING=1` gives the preparation's seconds by statement in
  `data/store/<name>/last_build.json` under `prepare_lines`.
  The export says `nothing to do` or prints
  `export: N part(s) made {rule: count}, M found in an older trace, K made again unchanged, F fresh; W file(s) written; S s`.
  It finds the place by itself. To make every part there again whatever its traces, use
  `AREA=<name> uv run python -m pipeline.export --at X,Y [--radius R]` (the viewer's metres, 20 m
  by default) or `--cells 3_-2,4_-2`. Only those cells are checked, the others at the next export.
- What is painted **on** the walls (graffiti, the murals and mosaics drawn by hand) is a layer; what is **of** the
  city (a wall, a window, a shutter, a door) is the cell. A rule of the layer lives in `pipeline/graffiti_rule.py`
  and writes `out/art/` and `out/records/<cell>.walls.json`, never a cell mesh. The export only lists the walls
  (`out/art_walls.json`, `out/art_edges.npy`) and must not import the layer's code. Bump `DRAW_VERSION` when you change how a work looks,
  `PLACE_VERSION` when you change where works stand. A layer-only change needs the pictures, `smoke.mjs` and the
  version check, not the other checks of step 7. Something new on the walls goes into the layer the same way.
- A step that checks its own work records what it finds with `pipeline/issues.py` (`fixed=` when it
  repaired it, `todo=` when a person must act), and has a row in `pipeline/report.py`.
- A new download needs a line in `pipeline/plan.py` with an honest estimate, and its own tag.
- After a change to the export, a module it imports or a module of `pipeline/make/`, the next
  export checks every cell. `AREA=<name> uv run python -m pipeline.export` always checks them all.
  Add `--force` to make every part again. A change to a drawing helper (`add_tree`, say) needs nothing
  more. The build checks the code and plain constants each rule reaches by name. A comment outside
  the functions, or a function no rule reaches, makes nothing again. A comment or docstring
  inside a rule or a function it reaches makes its parts again once. Put a global set as the run
  goes on, like `issues.CURRENT`, in `core.VOLATILE` if a rule reaches it and it says nothing about
  the drawing. Otherwise a change of command alone can make every building again.
- Change what a cell draws in `pipeline/make/rules.py`. If a cell needs a new value, add it to
  what `export.area_ready` hands to `make_cells`. Write a source (`@core.source(name)`) for just
  the cell's slice or the building's row. Read it with `ctx.read` so the build sees the change.
- Register a new drawing rule with `@core.rule(name, version)` and add it to `CELL_PARTS`.
  `glb` and `side` ask for the parts through `ctx.need` in `CELL_PARTS` order. That order affects the
  file's bytes. Bump the version for changes the code and reads do not show.
- Give every new kind of element a record and an id independent of list position. Add the kind
  to `KINDS` and its function to `ready` in `pipeline/make/records.py`. Settle any `id_collision`.
- Prove a change local on `paris11`. Check which files changed, then run
  `AREA=paris11 uv run python -m pipeline.make.cells --audit`. Look into differences in
  `audit_moved` (parts) and `audit_nodes` (preparation). For a full comparison use a second
  copy with the same inputs and an empty store. Run
  `MAKE_NODES=0 AREA=paris11 uv run python -m pipeline.export --force` there and compare
  the outputs, allowing for bookkeeping, dated ground data and graffiti timings and counts.
  Look at the result in the viewer. A wrong drawing rule can give the same wrong answer twice.
  See [docs/PIPELINE.md](docs/PIPELINE.md#one-map-built-by-arrondissement) and
  [docs/architecture/index.html](docs/architecture/index.html#parts).
- The area is read from `AREA` when the package is imported: `AREA=<name> uv run python -m
  pipeline.<step>` runs one step; only `pipeline.run`, `pipeline.plan` and `pipeline.report` take
  `--area`. Set `AREA` for the export and store commands too. The export, `make.cells`, `make.variants`,
  `make.capture`, `make.shade_local` and applying or reverting exam edits need an area without
  `parts`. `make.map` needs a map. The build takes no default from `config/active_area`.
- A change to the export is tested on one arrondissement (`paris11` is the reference), then `paris` is
  run again. The `compose` line says how many changed and how many it took again through the parts'
  stores. A decision of the review stands while none of its pictures changed (the rules in
  `look.ts`, or a cell within the viewer's load radius of the camera): a change in one corner of an
  arrondissement opens only the periods whose pictures are near it, and only those pictures are
  taken again. One process of the pool makes a cell's parts (`rules.py`). What a part needs from
  the area it reads through a source and never writes. Whatever a cell makes for the viewer
  besides its mesh goes into its side file, not into a list of the area's.
- Test on one area first (the 11th, `paris11`, is the reference), with the scripts of step 7, and
  update the table of steps in `docs/PIPELINE.md` and the README where what the picture shows has
  changed.
- People and brands are never modelled as likenesses: métro lines go by number, shop names are lettering
  only, no living or recently dead person's portrait is drawn. Public art is the exception, by the person's
  decision (31 December 2026): a work that stands in public space (a statue, a fountain's figures, a mural,
  a mosaic, street art) may be drawn or sculpted by hand to resemble it, whoever made it and whenever, when
  the person asks for it (`skin` in a hand file; `config/landmarks/monument_a_la_republique.yaml` is the
  example for a statue). Until that day the rule was narrower, the statue rule: only a statue whose sculptor
  had died more than seventy years before; the files written under it say so in their headers. Write the
  work's name, its maker and its year in the file's header. What has not changed: the likeness is made by
  hand from looking; no photograph, crop or colour sampled from one is shipped; no photogrammetry, no
  generated mesh or image.

## What this pipeline cannot do yet

Say so rather than work round it: it relies on City of Paris registers, so it runs inside Paris
only; nothing on a wall is surveyed (fronts are a type of their period, chosen with the help of
photographs, not a portrait of the building); courtyard buildings are never photographed and keep
their variant by lot; it has not been checked on Safari or on a real phone by any script.
