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

```
uv sync                         # Python 3.11+ environment
uv run python -m pipeline.run   # all pipeline steps; each skips work already done
cd web && npm install && npm run dev
```

See `reports/STATUS.md` for what is built and measured.

Created in [T3 Code](https://t3.codes).
