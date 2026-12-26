<img src="assets/icon.svg" width="64" height="64" alt="">

# popincourt

A walkable, illustrated 3D model of a Paris neighbourhood, for web and mobile browsers.
Layout is faithful (public geodata); the look is ink and watercolour on paper.

Built first for Popincourt, round the Richard-Lenoir métro in the 11th arrondissement. The pipeline now
runs for any neighbourhood of Paris from one config file: see [docs/PIPELINE.md](docs/PIPELINE.md).

## Layout

```
config/     areas/<name>.yaml (one per neighbourhood), sources.yaml (data sources), origin.json (Popincourt's origin)
pipeline/   Python package, one module per step
web/        Vite + TypeScript + PlayCanvas viewer
data/       downloads, intermediate files and viewer data, per area (gitignored, never committed)
docs/       PIPELINE.md: the steps, the area config, how to build another neighbourhood
reports/    markdown reports and small figures
```

## Running

The pipeline needs Python 3.11+ (managed by `uv`) and, for the GLB export step, the `gltfpack` binary that
`npm install` puts in `web/node_modules`.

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
```

Downloads are cached under `data/raw` and are never fetched twice; a failed step can simply be re-run.

Viewer controls: click to look, WASD to walk, Shift to run, `H` for the readout, `L` to switch between the
look pass and grey-box shading. On touch: left thumb walks (push to the rim to run), right thumb looks,
triple tap for the readout, four-finger tap for grey-box. URL parameters `x`, `y`, `yaw`, `pitch` place the
camera (metres east and north of the area's origin, degrees).

## Reports

- `reports/STATUS.md`: what is built, every check with its measured value, and what is still open.
- `reports/coverage.md`: street-by-street photo coverage of the test area.
- `reports/predictions.md`: district-wide estimates recorded before any data was fetched.

Created in [T3 Code](https://t3.codes).
