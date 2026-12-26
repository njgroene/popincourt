<img src="assets/icon.svg" width="64" height="64" alt="">

# popincourt

A walkable, illustrated 3D model of the 11th arrondissement of Paris, for web and mobile browsers.
Layout is faithful (public geodata); the look is ink and watercolour on paper.

Current scope: one test area around the Richard-Lenoir metro station (milestones M0 to M3).

## Layout

```
config/     origin.json (local origin, EPSG:2154), sources.yaml (data sources)
pipeline/   Python package, one module per step
web/        Vite + TypeScript + PlayCanvas viewer
data/       raw/, interim/, out/ (gitignored, never committed)
reports/    markdown reports and small figures
```

## Running

The pipeline needs Python 3.11+ (managed by `uv`) and, for the GLB export step, the `gltfpack` binary that
`npm install` puts in `web/node_modules`.

```
cd web && npm install && cd ..
uv sync
uv run python -m pipeline.run      # every step in order; each skips work whose output exists
cd web
npm run dev                        # serves the viewer with the cells from ../data/out
npm run build                      # static bundle in web/dist (cell data copied to dist/data)
npm run screenshots                # six look screenshots into reports/look (headless Chromium)
node scripts/smoke.mjs             # scripted check of controls, collision and gestures
```

Downloads are cached under `data/raw` and are never fetched twice; a failed step can simply be re-run.

Viewer controls: click to look, WASD to walk, Shift to run, `H` for the readout, `L` to switch between the
look pass and grey-box shading. On touch: left thumb walks (push to the rim to run), right thumb looks,
triple tap for the readout, four-finger tap for grey-box. URL parameters `x`, `y`, `yaw`, `pitch` place the
camera (metres east and north of the Richard-Lenoir station, degrees).

## Reports

- `reports/STATUS.md`: what is built, every check with its measured value, and what is still open.
- `reports/coverage.md`: street-by-street photo coverage of the test area.
- `reports/predictions.md`: district-wide estimates recorded before any data was fetched.

Created in [T3 Code](https://t3.codes).
