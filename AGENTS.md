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
| **Yours** | the area's config file, running steps, re-running a step that failed, repairing what a step reports as repairable, the order of work, small fixes to the pipeline when a new area shows a fault in it |
| **The person's** | agreeing to a download plan; every decision gate (`review`); whether to write a hand model for a landmark or a bridge; pushing, deploying, opening a pull request; anything that adds a data source or a host |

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
config and planning again. When they agree:

```
uv run python -m pipeline.plan --area <name> --approve
```

An outline given by station or street names can only be planned in full once OpenStreetMap has
placed them: the run stops a second time after the `test_area` step (exit code 3). That is the
gate working. Show the new plan and ask again.

What to expect: 0.4 to 0.7 GB for a small neighbourhood whose LiDAR tiles are new, plus the street
photographs the `fronts` step reads (about 900 per km², 0.35 MB each; `fronts: {photos: N}` sets
another allowance, `fronts: false` leaves the step out).

### 5. Run it

```
uv run python -m pipeline.run --area <name>
```

It takes from a few minutes to half an hour, most of it downloading: run it in the background and
wait for it, do not poll. Each step skips work already on disk, so a run that stopped is simply run
again. Exit codes: `0` done; `3` stopped to ask for an agreement (step 4); anything else, a step
failed and the report names it.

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
| `bridges`: a bridge wants a hand model | tell the person; write `config/landmarks/<bridge>.yaml` only if they ask (examples in that folder) |
| `landmarks`: a town hall on its fitted model | the same |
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
node scripts/clock.mjs <outdir> <name>             # the one clock
node scripts/hours.mjs <outdir> <name>             # opening hours
npm run screenshots                                # the six review viewpoints
```

Each script prints `FAIL` lines and exits non-zero when something is wrong. Run them one at a
time, and do not rebuild `web/dist` while one runs. Then look at the screenshots yourself before
showing them: a street that ends in a wall, a building in the roadway, water one can walk on are
things the checks can miss.

`npm run dev` serves every exported area for the person to walk through; `?area=<name>` opens one.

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
`<name>.origin.json`, any hand files), never `data/`.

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

- Check the PlayCanvas version in `web/package.json` and its documentation before writing engine
  code; do not write its API from memory.
- A step before `export` writes its interim files only when their content changed (see the end of
  `pipeline/eras.py`): the export is made again whenever a file in `interim/` is newer than the
  cells. A step after `export` writes nothing into `interim/`.
- A step that checks its own work records what it finds with `pipeline/issues.py` (`fixed=` when it
  repaired it, `todo=` when a person must act), and has a row in `pipeline/report.py`.
- A new download needs a line in `pipeline/plan.py` with an honest estimate, and its own tag.
- To make the export run again after a code change, delete
  `data/areas/<name>/out/cells/index.json` and run the pipeline.
- The area is read from `AREA` when the package is imported: `AREA=<name> uv run python -m
  pipeline.<step>` runs one step; only `pipeline.run`, `pipeline.plan` and `pipeline.report` take
  `--area`.
- Test on one area first (the 11th, `paris11`, is the reference), with the scripts of step 7, and
  update the table of steps in `docs/PIPELINE.md` and the README where what the picture shows has
  changed.
- People, brands and artworks are never modelled as likenesses: statues are plain stand-ins,
  métro lines go by number, shop names are lettering only.

## What this pipeline cannot do yet

Say so rather than work round it: it relies on City of Paris registers, so it runs inside Paris
only; nothing on a wall is surveyed (fronts are a type of their period, chosen with the help of
photographs, not a portrait of the building); courtyard buildings are never photographed and keep
their variant by lot; it has not been checked on Safari or on a real phone by any script.
