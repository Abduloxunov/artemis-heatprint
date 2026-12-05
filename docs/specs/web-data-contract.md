# Web data contract (pipeline → static app)

Owner of `app/`: the second developer. Owner of `src/export_web.py`: the first.
This file is the interface between them. Change it only in the same commit as both sides.

## Rules

- The app is static: `outputs/app/index.html` must work when opened from `file://`, offline
  except for the basemap tiles. Therefore **no `fetch()`**: every data file is a script that
  assigns to a global, loaded with `<script src="data/....js">` before `app.js`.
- `python -m src.run --stage web` copies `app/` to `outputs/app/` and writes `outputs/app/data/`.
- While real data is not ready, build against `app/data/sample/` (same names, same shapes,
  fake values). `index.html` loads `data/*.js`; for local work copy `app/data/sample/*` to
  `app/data/` (that folder is git-ignored).
- Map library: Leaflet 1.9 (vendored in `app/vendor/`), basemap CARTO Positron or OSM.
- Grid arrays are base64 strings of little-endian typed arrays, row-major, row 0 = north.

## Files

All files extend one global: `window.HP = window.HP || {}`.

### `data/meta.js` → `HP.meta`
```js
{
  title: "HeatPrint — Tashkent",
  bbox4326: [lon0, lat0, lon1, lat1],          // map fit bounds
  grid: { crs: "EPSG:32642", x0, y1, dx: 90, nx, ny },  // 90 m cells, x0 = west edge, y1 = north edge
  years: [2014, ..., 2026],                    // summers with data
  lulcYears: [2017, ..., 2023],
  classes: ["water","trees","crops","built","bare","grass"],
  classColors: {...}, classLabels: {...},
  scenes: { used: 83, heldOut: "2026-07-20" },
  legends: { lst: {min, max, unit:"°C"}, anomaly: {min, max}, persistence: {min:0, max:1} }
}
```
Cell (row r, col c) has its centre at `x = x0 + (c + 0.5) * dx`, `y = y1 - (r + 0.5) * dx` in
EPSG:32642. The app converts lat/lon ↔ x/y with proj4 (vendored) using
`+proj=utm +zone=42 +datum=WGS84 +units=m +no_defs`.

### `data/layers.js` → `HP.layers`
Raster layers as coloured, transparent PNG files in `data/layers/`, already in Web Mercator
bounds so they can be shown with `L.imageOverlay(url, bounds)`.
```js
[{ id: "lst2026", label: "Land surface temperature, summer 2026", file: "layers/lst2026.png",
   bounds: [[lat0, lon0], [lat1, lon1]], legend: "lst", group: "Heat" }, ...]
```
Ids: `lst2024`, `lst2025`, `lst2026`, `anomaly`, `persistence`, `heldout`, `ndvi`, `priority`.

### `data/vectors.js` → `HP.vectors`
GeoJSON FeatureCollections in EPSG:4326.
- `districts`: properties = every column of `outputs/district_stats.csv`.
- `hotspots`: persistent hotspot polygons (`hotspot_id`, `area_ha`, `anomaly_c`, `persistence`, `district`).
- `priority`: priority areas (`rank`, `area_ha`, `residents`, `anomaly_c`, `ndvi`, `plantable_pct`, `district`).
- `sites`: validation sites (natural experiments): `site_id`, `transition`, `area_ha`,
  `year_converted`, `observed_c`, `predicted_c`, `baseline_snapshot_c`, `fold`, `story` (text or null).
- `benchmarks`: benchmark zones (`name`, `type`: hot|cool, `anomaly_c`).

### `data/grid.js` → `HP.grid` (base64 typed arrays, length nx*ny unless noted)
| key | type | meaning |
|---|---|---|
| `frac` | Uint8 × 5·n | 2023 shares of the 5 receipt classes ×200 (0–200), class-major: `frac[k*n + i]` |
| `pop` | Uint16 | residents per cell (WorldPop 2025) |
| `anom` | Int16 | recent mean LST anomaly ×100 (°C), −32768 = no data |
| `anomYears` | Int8 × 13·n | yearly mean anomaly ×10, year-major, −128 = no data |
| `lulcYears` | Uint8 × 7·n | majority class code per year 2017–2023 (0 = none) |
| `district` | Uint8 | district code (0 outside) |

### `data/model.js` → `HP.model`
```js
{
  classes: ["built","trees","irrigated","dry","water"], reference: "irrigated",
  price: {built: 4.06, trees: -3.35, irrigated: 0, dry: 2.98, water: -2.79},  // °C per full cell
  priceDraws: [[...5 values], ...],          // 200 draws, same class order
  priceSource: {built: "measured: crops->built", trees: "NDVI model ...", ...},
  spill: { mid_m: [45, 135, 225, ...], c: [1.05, 0.73, 0.51, ...], ref_c: 3.36 },
  priceList: [{ transition: "crops->built", effect_c, ci_low, ci_high, n_cells, area_ha }, ...],
  eventStudy: [{ transition, event_year, diff_c, n }, ...],
  presets: [{ id: "housing", label: "Housing block on former fields", shares: {built: 0.75, irrigated: 0.15, trees: 0.1} }, ...],
  validation: { backtest: [...rows of validation.csv...], heldOut: {...}, placebo: [...] }
}
```
The receipt arithmetic is defined in `docs/specs/receipt-engine.md`; `src/receipt.py` is the
reference implementation and `tests/test_receipt.py` holds fixtures the JS must reproduce.
