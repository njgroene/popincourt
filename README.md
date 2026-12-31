# popincourt

Popincourt is a digital twin of Paris, built from open data and kept in step with the
city's own: its clock, its weather, its market days, its opening hours. You can walk
through it in a browser on your computer or phone.

**[Walk through Paris](https://njgroene.github.io/popincourt/)**

[![Boulevard Voltaire on a sunny afternoon](docs/screenshot.png)](https://njgroene.github.io/popincourt/)

The map keeps Paris time and follows the city’s weather and seasons. The City’s open
data tells us when the markets set up, when park gates close and how busy a street
usually gets at rush hour. Shops open and shut on a weekly schedule. At a métro
entrance, tap a stop on the map of its lines to come up in another neighbourhood.

The project is growing one arrondissement at a time. The 3rd, 4th, 10th and 11th
already join up on [one map](config/areas/paris.yaml). The aim is to cover the whole city.

Read [the long version, with pictures](docs/TOUR.md).

![Between the stalls at the Marché Bastille](docs/stages/48_market_aisle.png)

## Data sources

The build reads public surveys, maps and registers. The browser checks the weather while
**Paris now** is on. Traffic follows a typical week calculated from eight weeks of counts.
Where opening hours are missing, the map estimates them.

| Source | Licence | What it gives the map |
|---|---|---|
| IGN BD TOPO | Licence Ouverte 2.0 | Building footprints, dates, floor counts, fallback heights, named landmarks and bell towers |
| IGN LiDAR HD | Licence Ouverte 2.0 | Ground levels, building heights, roof shapes, tree crowns and shrubs |
| IGN BD ORTHO | Licence Ouverte 2.0 | Colour and infrared aerial photographs to distinguish grass, sand and other ground cover |
| OpenStreetMap contributors, via Overpass | ODbL 1.0 | Streets, paths, parks, playgrounds, water, bridges, railways, métro lines and entrances, bus stops, shops and opening hours |
| Apur, Ville de Paris and CCI Paris, BDCOM 2023 | ODbL 1.0 | A street survey that fills gaps in the shop map and adds addresses |
| Wikidata | CC0 1.0 | Locations, subjects and materials of public statues and busts |
| Panoramax catalogue and street photographs | Licence Ouverte 2.0 or CC BY-SA 4.0, per item | Street coverage, reference views and clues to the appearance of façades |
| [Open-Meteo](https://open-meteo.com/) | CC BY 4.0 | Current weather and cloud cover in Paris. The free service is for non-commercial use |

### City of Paris open data

The City publishes the following registers under ODbL 1.0.

| Register | What it gives the map |
|---|---|
| Arrondissements | District boundaries |
| Quartiers administratifs | Neighbourhood outlines for the map and its menu |
| Volumes bâtis | Buildings missing from IGN’s footprints, where LiDAR confirms them |
| Les arbres | Tree positions, genus and trunk girth |
| Plan de voirie, street surfaces | Kerbs, pavements, central reservations, islands, shared spaces, cycle tracks, separators and crossings |
| Plan de voirie, street furniture | Benches, bins, planters, bollards, barriers, kiosks and bus shelters |
| Éclairage public | Street lamp positions and heights |
| Terrasses et étalages | Where cafés and shops may put tables and displays, and how much room they have |
| Stationnement sur voie publique | Parking bays, bicycle stands and hire bike docks |
| Fontaines à boire, Eau de Paris | Locations and types of Wallace fountains |
| Marchés découverts | Market pitches, days, hours and total length of stall fronts |
| Espaces verts et assimilés | Garden boundaries, fences and which parks stay open all night |
| Îlots de fraîcheur, espaces verts frais | Daily opening hours for each listed garden in the current season |
| Référentiel des comptages routiers | Stretches of road covered by traffic sensors |
| Comptages routiers permanents | Hourly vehicle counts on those stretches |
| Comptage vélo | Hourly bicycle counts at each counter |
| Dans Ma Rue, anomalies signalées | Where graffiti, tags and stickers are reported, on walls, shutters and street furniture (only for an area with `graffiti: true`) |

The pipeline reads photographs. No images, crops or sampled colours from them reach the viewer.
Nothing comes from Google. No paid service, API key or account is needed.

## Sources under consideration

Neither feed is in use yet.

- **Vélib’** could show live availability at each station. The map already shows the docks.
- **Bus schedules** could set departure times. Today the map works out routes from mapped stops.

## Visual style

The streets look like ink and watercolour on paper. Shaders draw windows, balconies and
shadows by rule. There are no photographic textures, photogrammetry, splats or generative
image models.

![A house from around 1900, a shuttered faubourg house and a cut-stone block side by side](docs/stages/61_eras_street.png)

IGN gives a date for most buildings. The pipeline sorts them into eight periods, from
the faubourg houses of the early 1800s to contemporary blocks. An undated building usually
takes its period from its neighbours. Each period has a few variations. Street photographs
help choose between brick and stone, four washes of colour and four bay widths.
Courtyard buildings get a variant at random.

**Skinning is a future project.** Today a building wears the drawn skin of its period.
The idea is to give each building a skin based on its own façade.

Shopfronts vary by trade. Bridges, mainline railway stations and selected landmarks have
hand-built models. Statues and other public art are plain stand-ins until someone
has modelled the work by hand.

![The hand-built Gare du Nord seen from the forecourt](docs/stages/72_station_nord_front.png)

Street doors of houses built before 1915 are drawn as joinery in a stone frame: coach doors
under an arch or a lintel, stair doors with a light over them, their shape and paint by lot.
The known portals of the Marais and the Île Saint-Louis are listed by hand in
`config/doors.yaml`, each with its own head, leaves and paint, read off photographs that
are looked at and never shipped.

![A blue studded coach door with brass plates on the Île Saint-Louis, drawn from the hand list](docs/stages/85_doors_hand.png)

Famous brasseries and cafés have their own fronts, listed by hand in `config/shopfronts.yaml`: the
Clown Bar's mahogany case under its raspberry awning, the Bistrot du Peintre's Art Nouveau tracery
under its marquise and cream blinds, in plain shapes and named washes, read off photographs that are
looked at and never shipped.

## How it is built

The build pipeline is designed for a coding agent to run. You can start with one line.

> Add the neighbourhood round the métro station Jourdain (19th) to this project, following AGENTS.md.

The agent writes the area’s config and prepares a download plan. A few small requests
for outlines, tile indexes and counts help size the job. The plan lists each source,
its licence, request count and estimated size, plus what’s cached and how much disk space
is free. The agent waits for your agreement before fetching the planned data.

The agent runs the steps, fixes what it can, writes the bridge and station models and
checks the result in the viewer. You get a report showing what was repaired and what’s
still open. You decide on each download plan, the visual reviews, any extra landmark
models and whether to push or deploy.

[AGENTS.md](AGENTS.md) is the agent’s brief. The [pipeline reference](docs/PIPELINE.md)
covers every step and config option. The [illustrated walkthrough](docs/TOUR.md#how-it-is-built)
shows how the map takes shape. Browse the [landmark catalogue](docs/LANDMARKS.md), or [search it online](https://njgroene.github.io/popincourt/landmarks/).
The cafés, brasseries and old shopfronts drawn by hand have a [guide of their own](docs/SHOPS.md), [also online](https://njgroene.github.io/popincourt/shops/).
How the river's quays were drawn, and what failed along the way, is told in [a short report](https://njgroene.github.io/popincourt/quays/) ([its page in this repository](docs/quays/index.html)).
All of these start from [the guides' front page](https://njgroene.github.io/popincourt/guide/) ([in this repository](docs/guide/index.html)), with a guide to each arrondissement built so far: its notable sites, a walk, a map and a searchable index of everything made by hand there.

### Build commands

The agent needs Python 3.11 or later, uv and npm. The web dependencies include the
mesh packer. Chromium runs the viewer checks. Here’s the sequence for the
[Charonne example](config/areas/charonne.yaml) from the repository root.

```sh
uv sync
(cd web && npm install && npx playwright install chromium)
uv run python -m pipeline.run --area charonne --plan
uv run python -m pipeline.run --area charonne
```

The last command asks for approval at the terminal. If a station or street name determines
the outline, the agent brings back a second plan once it knows the boundary. A rerun
reuses cached downloads. The report for this example is `data/areas/charonne/report.html`.

### Steps

Each arrondissement exports its own 150 m cells. The city map runs a shorter sequence
that joins those cells with `compose` and checks the result across district boundaries.
The photo audits and visual review are optional.

| Step | What it does |
|---|---|
| `district` | Read the arrondissement boundaries. |
| `osm` | Fetch and cache the OpenStreetMap layers. |
| `test_area` | Set the walkable outline and local origin. |
| `panoramax` | Read the street photo catalogue for the optional coverage audit. |
| `coverage` | Check photo coverage street by street. |
| `bdtopo` | Load IGN building footprints. |
| `lidar` | Make a ground model on a 2 m grid. |
| `volumes` | Check the City’s building outlines against IGN’s. |
| `heights` | Measure each building’s height. |
| `infill` | Add missing buildings confirmed by LiDAR. |
| `eras` | Assign each building to one of eight periods. |
| `reference` | Gather street views for the optional review. |
| `roofs` | Fit roof profiles to LiDAR points. |
| `trees` | Match registered trees to their measured crowns. |
| `furniture` | Place street furniture and lamps. |
| `groundcover` | Map lawns, beds, sand, play surfaces and water. |
| `parks` | Check parks and gardens against both City registers for boundaries, fences and hours, then place gates. |
| `playgrounds` | Lay out slides, swings, hoops and other equipment by rule on mapped play and sports grounds. |
| `water` | Set the level of each stretch of water. |
| `railway` | Lay out tracks, platforms and railway land above ground. |
| `bridges` | Stop if a bridge still needs a hand model. |
| `shops` | Match shops and restaurants to the Apur survey and assign shopfronts. |
| `hours` | Make a weekly opening timetable for each place. |
| `streetlife` | Lay out terraces, parked cars and bicycle stands. |
| `statues` | Locate statues, busts and Wallace fountains. |
| `landmarks` | Fit landmarks to LiDAR and apply hand models. |
| `fronts` | Choose façade variants from street photographs. |
| `graffiti` | Count reported graffiti by place, for an area that asks for it. |
| `export` | Write the cells, collision data and starting point. |
| `compose` | Join the built arrondissements and check their shared edges. |
| `pathcheck` | Check that streets, destinations and bridges are reachable on foot. |
| `viewpoints` | Pick six views for inspection. |
| `minimap` | Draw the street map. |
| `transit` | Put métro stops in line order and choose walkable exits. |
| `markets` | Fit stalls to each pitch and record market days and hours. |
| `busyness` | Calculate typical traffic by street, weekday and hour. |
| `life` | Build models and routes for walkers, cyclists, cars and buses. |
| `quarters` | Choose a starting point in each administrative quarter. |
| `doors` | Set the street doors listed by hand into their walls. |
| `shopfronts` | Say which famous shop fronts listed by hand were drawn in place of the rule's. |
| `shade` | Map roofs and trees for the sun’s shadows. |
| `review` | Show the drawn façades beside reference photos for your decision on each period. |

![The path check showing where you can walk around the Canal Saint-Martin](docs/stages/43_report_walk.png)

## Run the viewer locally

The map data lives outside the repository. Once the example above has been built, run
`cd web` and then `AREA=charonne npm run dev`. With the combined map on disk, plain
`npm run dev` opens Paris.

Click to look around, walk with **WASD**, hold **Shift** to run and press **M** for the map.
On a phone, walk with your left thumb and look around with your right.

![The sun at the end of the street at dusk](docs/sky/dusk.png)

## Licence and data

The code is under the [MIT licence](LICENSE). The data keeps its own licences, as do
the files derived from it, including the cells served by the viewer. Please keep the
on-screen credits if you host a build. The viewer credits Open-Meteo while its weather
is in use. See [the full credits](ATTRIBUTION.md) and [source catalogue](config/sources.yaml).
