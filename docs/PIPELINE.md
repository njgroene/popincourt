# The pipeline, for any Paris neighbourhood

This is what was built for Popincourt, consolidated so that it runs for another neighbourhood of
Paris from one config file. It says what each step does, where each thing in the picture comes from,
what is measured and what is drawn by rule, and what does not carry over.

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
   uv run python -m pipeline.run --area <name>     # every step; each skips work already done
   cd web && AREA=<name> npm run build              # one build holds every exported area; <name> opens first
   AREA=<name> node scripts/smoke.mjs               # walking, collision, touch
   ```

   `echo <name> > config/active_area` makes it the default for both the pipeline and the viewer.

   The viewer has a menu, top left, listing every area that has been exported (it only appears when
   there is more than one). Choosing one reloads the page with `?area=<name>`; that address can also be
   opened directly. The data sits at `dist/data/<name>/` and the list at `dist/data/areas.json`.

3. Read `data/areas/<name>/out/pathcheck.json` and the stats files under
   `data/areas/<name>/interim/*_stats.json` and `*_placed.json`. They say how much was placed, how
   much was left out and why. Then look at the six review viewpoints (`npm run screenshots`).

### What it costs

Measured on the two areas built so far:

| | Popincourt (0.60 km², built over many sessions) | Charonne (0.20 km², built in one run) |
|---|---|---|
| Downloads | about 1.0 GB, of which LiDAR 0.57 GB | 0.44 GB: two new LiDAR tiles (0.28 GB), the rest cut to the area |
| Overpass queries | 2, for the 11th | 0: the 11th was already cached |
| Pipeline time | not measured as one run | about 3.5 minutes, of which ground cover 2.8 |
| Shipped cells | 43 cells, 32 MB, 1.82 M triangles | 16 cells, 11 MB, 0.60 M triangles |
| Checks | path check and smoke test pass | path check and smoke test pass |

Charonne (`config/areas/charonne.yaml`, six lines) is the proof that the pipeline runs on a
neighbourhood it was not written for. It is in the same arrondissement as Popincourt, so **the
pipeline has not yet been run in another arrondissement**: the first run there will make the two
Overpass queries, which have only ever been made for the 11th.

LiDAR tiles are 1 km squares of 100 to 150 MB each and are shared between areas. Every request goes
through `pipeline/common.py` and is logged in `data/raw/requests.jsonl`; the pipeline stops when
`data/raw` reaches 30 GB.

## The area config

`config/areas/<name>.yaml`. Only `arrondissements` and `outline` are required.

| Key | Meaning | Default |
|---|---|---|
| `title` | Page title | the name |
| `arrondissements` | List of arrondissement numbers the area lies in. Bounds the OpenStreetMap extract and clips the outline. | required |
| `district_km2` | Expected district area; the run stops if the download is more than 3 % off | no check |
| `outline.kind` | `around` (disc: `centre`, `radius_m`), `hull` (convex hull of `stations` and `streets`, grown by `buffer_m`), or `polygon` (`file`: GeoJSON in WGS84) | required |
| `outline.limits_km2` | Smallest and largest area accepted | `[0.05, 1.5]` |
| `origin` | `{station: ..}` or `{lon: .., lat: ..}`: the local origin (x = y = 0) | the outline's centre or first station |
| `start` | `{street, cross, inset_m}`: start on a street, a few metres in from a corner. Or `{x, y, yaw}`. | on the named street nearest the origin |
| `walk_to` | List of `{station: ..}` and `{street: ..}` the path check must reach from the origin | every métro station in the area |
| `landmarks` | Buildings with a model of their own. Only `saint_ambroise` exists. | none |
| `audits` | Optional steps. Only `panoramax` (the photo-coverage audit of the first handoff). | none |
| `flyover` | Keyframes `[seconds, x, y, z, look-at x, y, z]` for `?fly=1` | no flight |
| `layout: legacy` | Popincourt only: its files stay where they were before areas existed | |

Where files go: `data/raw` holds downloads shared by all areas (LiDAR tiles, one OpenStreetMap
extract per arrondissement, the request ledger); `data/raw/areas/<name>` holds downloads cut to the
area's bounding box; `data/areas/<name>/interim` and `.../out` hold the rest. The origin is written
to `config/areas/<name>.origin.json`. Nothing under `data/` is committed.

## The steps

`uv run python -m pipeline.run --list` prints them. All geometry is Lambert-93 (EPSG:2154); the
viewer's frame is metres east and north of the origin.

| Step | Source | What it gives | How |
|---|---|---|---|
| `district` | Paris open data, arrondissements | The district outline | downloaded |
| `osm` | OpenStreetMap (Overpass), two queries per arrondissement | Streets, stations, parks, amenities; shops | downloaded once, cached for good |
| `test_area` | config + OSM | The walkable outline, the origin | by rule from the config |
| `bdtopo` | IGN BD TOPO (WFS) | Building footprints | surveyed |
| `lidar` | IGN LiDAR HD | Ground model on a 2 m grid; building points | measured; cells more than 0.5 m off the median of their 26 m surroundings are dropped as faults and filled from their neighbours |
| `volumes`, `infill` | Paris "Volumes bâtis" | Low buildings BD TOPO misses | added only where LiDAR confirms them |
| `heights` | LiDAR HD, BD TOPO as fallback | One height per building | measured (90th percentile of roof points) |
| `roofs` | LiDAR HD | Eave, mansard break and upper roof height per building | measured; shape by rule (roofs slope back from the block's outline) |
| `trees` | Paris tree register + LiDAR HD | Position and genus; height and crown | position surveyed, size measured |
| `furniture` | Paris street plan, lighting register | Bollards, benches, bins, kiosks, shelters, lamps | position surveyed; **type guessed from the size of the plan symbol** |
| `groundcover` | OSM, LiDAR HD, IGN orthophotos | Lawns, beds, sand, water, play surfaces | mapped where OSM has it, otherwise classified |
| `shops` | OSM | Each place with one of ten front types and a name | position and name mapped; front type by rule |
| `streetlife` | Paris terrace permits, on-street parking register | Terraces, bicycle racks, parked cars | **position from the register, layout by rule, occupancy drawn by lot** |
| `export` | all of the above, plus `kerbs` (Paris street plan: pavements, reservations, islands, separators, crossings, cycle tracks) and `metro` (OSM) | The cells (GLB, 150 m grid), collision, heightfield, start point | see below |
| `pathcheck` | the shipped collision | Can the targets be walked to | checked |
| `viewpoints`, `minimap` | OSM | Six review views; the map | by rule |

### The steps in pictures

What each step leaves behind, for Popincourt. The maps are drawn from the interim files by
`uv run python -m pipeline.figures`; all but the first, the third and the twelfth show the same
280 x 210 m window around the origin (boulevard Richard-Lenoir runs up the middle). The last four are
the viewer itself (`cd web && node scripts/stages.mjs`).

**1. `district`, `osm`, `test_area`: where.** The arrondissement outline bounds the OpenStreetMap
extract. The config's outline (here the hull of two métro stations and two streets, grown by 50 m)
becomes the walkable area; the origin is one station; the 150 m cells that touch the area are what
gets built.

![Outline of the arrondissement, the walkable area and the cell grid](stages/01_outline.png)

**2. `bdtopo`, `volumes`, `infill`: footprints.** IGN's surveyed footprints, plus the low buildings
they miss (kiosks, courtyard sheds), taken from the City's volumes only where LiDAR shows something
standing there.

![Building footprints](stages/02_footprints.png)

**3. `lidar`: the ground.** Ground points on a 2 m grid, filled under buildings (only 28 % of the
cells are measured). Orange: cells more than 0.5 m off their surroundings, dropped as faults, mostly
courtyard slabs and ramps. The ground is at about 35 m and rises to 38 to 40 m to the north-east;
the darkest patches lie under large blocks, where the level is filled in, not measured.

![Ground model with contours and dropped faults](stages/03_ground.png)

**4. `heights`: one height per building.** The 90th percentile of the LiDAR points classified as
building inside each footprint, above the ground under it.

![Buildings coloured by height](stages/04_heights.png)

**5. `roofs`: the profile.** Where the points rise more than 1 m from the block's edge inwards, the
building gets an eave, a mansard break and an upper roof height. White is a flat roof, or too few
points to tell. Only these three heights are measured; the roof's shape is drawn by rule.

![Buildings coloured by roof rise](stages/05_roofs.png)

**6. `trees`.** Position and genus from the City's register; height and crown width from the LiDAR
vegetation points around each trunk. Red dots are crowns LiDAR shows where the register has no tree
(private gardens, courtyards).

![Trees with measured crowns](stages/06_trees.png)

**7. `kerbs` (read by `export`): the street.** The City's street plan gives pavements, reservations,
islands, separators and crossings as closed outlines. The carriageway is not a layer of the plan: it
is what these leave over along the roads OpenStreetMap maps for vehicles.

![Surveyed kerbs and the carriageway between them](stages/07_streets.png)

**8. `furniture`.** Every post, lamp, bin, bench and railing is at its surveyed position. What kind
of object a plan symbol is, is read from its size and shape, so some are wrong: the curved row of
"bins" on the right is something else.

![Street furniture by kind](stages/08_furniture.png)

**9. `groundcover`.** Parks, pitches and play areas from OpenStreetMap; inside them and in
courtyards, lawns and beds classified from LiDAR vegetation and the IGN orthophoto (the photo is read
for its colour, never shipped).

![Lawns, beds, sand and play surfaces](stages/09_groundcover.png)

**10. `shops`.** Every shop, restaurant, café and bar in OpenStreetMap, sorted into ten front types.
The export then finds the nearest street front and gives it bays, paint and its name in lettering.

![Shops by front type](stages/10_shops.png)

**11. `streetlife`.** Parking bays, bicycle parking and terrace permits from the City's registers.
Where they are is surveyed; how many bays hold a car is drawn by lot, and the cars are laid out by
rule along the kerb.

![Parked cars, bicycle parking and terraces](stages/11_streetlife.png)

**12. `export`: the cells.** Everything above is cut on the 150 m grid into one GLB file per cell
(triangles and shipped size shown), compressed with meshopt, alongside the collision outlines and a
height field.

![Cells with triangle counts and sizes](stages/12_cells.png)

What is in the cells, seen in the viewer with the look switched off (`?look=0`): geometry and a class
per vertex, nothing else.

![The exported geometry from above, unshaded](stages/13_cells_above.png)

**13. The look (viewer, not pipeline).** The same cells through `web/src/look.ts`: ink outlines,
washes by class, and every window, door and shopfront drawn in the shader.

![The same view with the ink-and-watercolour look](stages/14_look_above.png)

On foot, at the origin, without and with the look:

![Street view, unshaded](stages/15_street_grey.png)

![Street view with the look](stages/16_street_look.png)

### What the export draws, and from what

- **Ground.** One mesh of flat triangles (7.5 m squares cut along a diagonal) read from the ground
  model; road, pavement, kerbs and everything standing on them are cut on those same triangles, so
  they meet exactly. The carriageway is the street space the City's plan leaves between surveyed pavements,
  reservations, islands and kerbed separators, within 9 to 17 m of a road OpenStreetMap maps for
  vehicles. Further than 14 m from any surveyed pavement it falls back to a width guessed from the
  road class. Crossing outlines are surveyed; their painted bands are by rule.
- **Buildings.** Footprint and height are real. Each street front stands on the ground in front of
  it: the upper floors keep one level, and on a slope the ground floor is stretched or squeezed, by
  1.2 m at most, so that doors and shop windows meet the ground along the whole front. **Everything on a facade is drawn in the shader by rule**: window bays (2.3 to 3 m, from a
  hash of the building), floor heights, doors. No facade is read from the real building.
- **Shopfronts.** Which building a shop is in, its kind and its name are from OpenStreetMap. Which
  bays it takes, its paint, and whether it gets the Japanese-inspired treatment (Japanese
  restaurants, and one in four other restaurants and shops) are by rule.
- **Street furniture.** Positions are surveyed; shapes are typical. The City's plan draws posts with
  several symbols, read by shape: a 0.3 m circle is a pavement post, a 0.2 m circle a lane marker
  post on the carriageway, a 0.3 m square a low stud. A pavement post the two surveys put up to 1 m
  off the kerb is stood back on the pavement. What the symbols mean was inferred from where they
  stand, not from a legend.
- **Roof detail.** Dormers and chimneys are by rule.
- **Métro entrances.** Position and direction from OpenStreetMap; the Art Nouveau surround is drawn
  on every one of them, real or not.
- **Lettering.** An alphabet drawn for the project; no font file.

The look (ink and watercolour) is entirely in `web/src/look.ts` and does not depend on the area.

## What does not carry over, and what to check in a new area

- **Paris only.** Nine of the sources are City of Paris datasets (kerbs, furniture, trees, lamps,
  terraces, parking, building volumes). Outside the city limits those steps have nothing to read.
  IGN and OpenStreetMap steps would run anywhere in France.
- **Built for the 11th.** Rules were tuned on one neighbourhood of 19th-century blocks: the mansard
  roof rule, the 3.7 m ground floor, shops only on fronts 7 m or higher, the furniture size classes.
  Expect them to read less well on a slab-block estate, a hill (Montmartre, Belleville: a ground
  floor follows a slope by 1.2 m at most, and fronts lower than 7 m not at all), the quays or the
  Seine.
- **Landmarks.** A church, a station or a monument comes out as extruded footprints with rule-made
  windows. Saint-Ambroise has a hand-built model (`pipeline/church.py`); every other landmark needs
  one written for it.
- **Ground faults and real steps.** The fault filter cannot tell a courtyard slab a storey up from a
  real terrace, stair or quay wall: both are flattened if they are smaller than about 13 m across.
  A larger step survives (in Popincourt, the 3.5 m between boulevard Beaumarchais and rue Amelot).
  `dtm.npz` keeps the dropped cells as `faults`; look at where they are in a new area.
- **LiDAR date.** Heights are as flown (2023 in the 11th). Check `lidar/tiles.json` for the date.
- **OpenStreetMap completeness.** Shops, passages through buildings and métro stairs are only as
  good as the mapping. A missing `building_passage` tag is a wall across a real passage.
- **An area across two arrondissements** needs both listed, which makes a new OpenStreetMap extract
  (two more Overpass queries) rather than reusing the single-arrondissement ones.
- **Cells are per area.** Two neighbouring areas are two separate viewers; nothing joins them.
- **Not automated:** the flyover keyframes, and the judgement of whether the result looks right.

## Hard rules the pipeline keeps

Open-licence sources only (list and attributions: `config/sources.yaml`, `ATTRIBUTION.md`); nothing
from Google; no photograph and no LiDAR point is shipped; no generative image model; no paid service
or API key; nothing under `data/` is committed; Overpass is queried once per arrondissement and
never again while the cache file exists.
