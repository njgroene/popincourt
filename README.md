<img src="assets/icon.svg" width="64" height="64" alt="">

# popincourt

A walkable, illustrated 3D model of a Paris neighbourhood, for web and mobile browsers. The layout is
faithful, built from public geodata; the look is ink and watercolour on paper, drawn by shaders.

**[Walk around in your browser →](https://njgroene.github.io/popincourt/)**

[![A street in Popincourt as the viewer draws it](docs/screenshot.png)](https://njgroene.github.io/popincourt/)

- **Real streets.** Buildings, roofs, kerbs, crossings, trees, street furniture, métro entrances,
  terraces, parked cars and bicycle stands sit where the open data says they are. Shopfronts carry the
  names OpenStreetMap records.
- **Drawn, not photographed.** No photo textures, no photogrammetry. Photographs are never shipped.
- **Runs in a browser.** PlayCanvas on WebGL2, first person on foot, with touch controls, a mini map
  and a menu to switch between neighbourhoods.
- **Reusable.** One config file per neighbourhood. Two are built so far, both in the 11th
  arrondissement: Popincourt (round the Richard-Lenoir métro) and Charonne. See
  [docs/PIPELINE.md](docs/PIPELINE.md) to build another.

The `main` branch holds code only; the data is downloaded by the pipeline and never committed there.
The `gh-pages` branch holds the built demo, cells included, as a single commit replaced on each update.

## How it is built

Twelve pipeline stages, then the viewer's look. This is what each one leaves behind, for Popincourt; the full
description is in [docs/PIPELINE.md](docs/PIPELINE.md). The maps are drawn from the interim files by
`uv run python -m pipeline.figures`; all but the first, the third and the twelfth show the same
280 x 210 m window around the origin (boulevard Richard-Lenoir runs up the middle). The last four are
the viewer itself (`cd web && node scripts/stages.mjs`).

**1. `district`, `osm`, `test_area`: where.** The arrondissement outline bounds the OpenStreetMap
extract. The config's outline (here the hull of two métro stations and two streets, grown by 50 m)
becomes the walkable area; the origin is one station; the 150 m cells that touch the area are what
gets built.

![Outline of the arrondissement, the walkable area and the cell grid](docs/stages/01_outline.png)

**2. `bdtopo`, `volumes`, `infill`: footprints.** IGN's surveyed footprints, plus the low buildings
they miss (kiosks, courtyard sheds), taken from the City's volumes only where LiDAR shows something
standing there.

![Building footprints](docs/stages/02_footprints.png)

**3. `lidar`: the ground.** Ground points on a 2 m grid, filled under buildings (only 28 % of the
cells are measured). Orange: cells more than 0.5 m off their surroundings, dropped as faults, mostly
courtyard slabs and ramps. The ground is at about 35 m and rises to 38 to 40 m to the north-east;
the darkest patches lie under large blocks, where the level is filled in, not measured.

![Ground model with contours and dropped faults](docs/stages/03_ground.png)

**4. `heights`: one height per building.** The 90th percentile of the LiDAR points classified as
building inside each footprint, above the ground under it.

![Buildings coloured by height](docs/stages/04_heights.png)

**5. `roofs`: the profile.** Where the points rise more than 1 m from the block's edge inwards, the
building gets an eave, a mansard break and an upper roof height. White is a flat roof, or too few
points to tell. Only these three heights are measured; the roof's shape is drawn by rule.

![Buildings coloured by roof rise](docs/stages/05_roofs.png)

**6. `trees`.** Position and genus from the City's register; height and crown width from the LiDAR
vegetation points around each trunk. Red dots are crowns LiDAR shows where the register has no tree
(private gardens, courtyards).

![Trees with measured crowns](docs/stages/06_trees.png)

**7. `kerbs` (read by `export`): the street.** The City's street plan gives pavements, reservations,
islands, separators and crossings as closed outlines. The carriageway is not a layer of the plan: it
is what these leave over along the roads OpenStreetMap maps for vehicles.

![Surveyed kerbs and the carriageway between them](docs/stages/07_streets.png)

**8. `furniture`.** Every post, lamp, bin, bench and railing is at its surveyed position. What kind
of object a plan symbol is, is read from its size and shape, so some are wrong: the curved row of
"bins" on the right is something else.

![Street furniture by kind](docs/stages/08_furniture.png)

**9. `groundcover`.** Parks, pitches and play areas from OpenStreetMap; inside them and in
courtyards, lawns and beds classified from LiDAR vegetation and the IGN orthophoto (the photo is read
for its colour, never shipped).

![Lawns, beds, sand and play surfaces](docs/stages/09_groundcover.png)

**10. `shops`.** Every shop, restaurant, café and bar in OpenStreetMap, sorted into ten front types.
The export then finds the nearest street front and gives it bays, paint and its name in lettering.

![Shops by front type](docs/stages/10_shops.png)

**11. `streetlife`.** Parking bays, bicycle parking and terrace permits from the City's registers.
Where they are is surveyed; how many bays hold a car is drawn by lot, and the cars are laid out by
rule along the kerb.

![Parked cars, bicycle parking and terraces](docs/stages/11_streetlife.png)

**12. `export`: the cells.** Everything above is cut on the 150 m grid into one GLB file per cell
(triangles and shipped size shown), compressed with meshopt, alongside the collision outlines and a
height field.

![Cells with triangle counts and sizes](docs/stages/12_cells.png)

What is in the cells, seen in the viewer with the look switched off (`?look=0`): geometry and a class
per vertex, nothing else.

![The exported geometry from above, unshaded](docs/stages/13_cells_above.png)

**13. The look (viewer, not pipeline).** The same cells through [web/src/look.ts](web/src/look.ts): ink outlines,
washes by class, and every window, door and shopfront drawn in the shader.

![The same view with the ink-and-watercolour look](docs/stages/14_look_above.png)

On foot, at the origin, without and with the look:

![Street view, unshaded](docs/stages/15_street_grey.png)

![Street view with the look](docs/stages/16_street_look.png)

## Layout

```
config/     areas/<name>.yaml (one per neighbourhood), sources.yaml (data sources), origin.json (Popincourt's origin)
pipeline/   Python package, one module per step
web/        Vite + TypeScript + PlayCanvas viewer
data/       downloads, intermediate files and viewer data, per area (gitignored, never committed)
docs/       PIPELINE.md: the steps, the area config, how to build another neighbourhood; stages/: the pictures above
reports/    markdown reports and small figures
```

## Running

The pipeline needs Python 3.11+ (managed by `uv`) and, for the GLB export step, the `gltfpack` binary that
`npm install` puts in `web/node_modules`. The screenshot and smoke scripts also need a headless browser:
`npx playwright install chromium`, once.

A first run downloads its data: about 0.7 GB and four minutes for Charonne, the smaller of the two areas
(`--area charonne`), about 1.5 GB for both.

```
cd web && npm install && cd ..
uv sync
uv run python -m pipeline.run      # every step in order; each skips work whose output exists
uv run python -m pipeline.run --area charonne   # the same for another area (config/areas/charonne.yaml)
cd web
npm run dev                        # serves every exported area; the active one opens first (AREA=<name> for another)
npm run build                      # static bundle in web/dist (cell data copied to dist/data)
npm run screenshots                # six look screenshots into reports/look (headless Chromium)
node scripts/smoke.mjs             # scripted check of controls, collision and gestures
npm run deploy                     # build, then publish web/dist to the gh-pages branch (GitHub Pages)
```

Downloads are cached under `data/raw` and are never fetched twice; a failed step can simply be re-run.

Viewer controls: click to look, WASD to walk, Shift to run, `H` for the readout, `L` to switch between the
look pass and grey-box shading, `M` for the full map. On touch: left thumb walks (push to the rim to run),
right thumb looks, triple tap for the readout, four-finger tap for grey-box. Hold the map to aim and let
go to jump there. The button top left switches neighbourhood. URL parameters `area`, `x`, `y`, `yaw`,
`pitch` choose the area and place the camera (metres east and north of the area's origin, degrees).

## Reports

- `reports/coverage.md`: street-by-street photo coverage of the first test area.
- `reports/predictions.md`: district-wide estimates recorded before any data was fetched.

## Licence and data

The code is under the [MIT licence](LICENSE).

The data is not part of this repository and keeps its own licences: OpenStreetMap and Ville de Paris
under ODbL 1.0, IGN under Licence Ouverte 2.0. Sources and credits are in
[ATTRIBUTION.md](ATTRIBUTION.md) and `config/sources.yaml`. Files the pipeline derives from that data,
including the cells a built viewer serves, carry the same terms, so the viewer shows a credit line.
Keep it if you host a build.

Created in [T3 Code](https://t3.codes).
