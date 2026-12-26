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

## Layout

```
config/     areas/<name>.yaml (one per neighbourhood), sources.yaml (data sources), origin.json (Popincourt's origin)
pipeline/   Python package, one module per step
web/        Vite + TypeScript + PlayCanvas viewer
data/       downloads, intermediate files and viewer data, per area (gitignored, never committed)
docs/       PIPELINE.md: the steps (with a picture of each), the area config, how to build another neighbourhood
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
