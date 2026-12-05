# Web data contract (pipeline → static app)

`src/export_web.py` writes the data; `app/` reads it. This file is the interface between them:
change it in the same commit as both sides.

## Rules

- The app is static: `outputs/app/index.html` works from `file://` or any static server, offline
  except for the basemap tiles. Therefore **no `fetch()`**: every data file is a script that
  assigns to a global, loaded with `<script src="data/....js">` before `app.js`.
- `python -m src.run --stage web` copies `app/` to `outputs/app/` and writes `outputs/app/data/`.
- Map library: Leaflet 1.9.4, vendored in `app/vendor/leaflet/` (BSD-2). Basemap: Esri World
  Light Gray Canvas (streets) and World Imagery (satellite) with their label layers; no API key.
- Coordinates: the app converts lat/lon ↔ EPSG:32642 with its own UTM 42N (Krüger series) code
  in `app/engine.js`; `app/check_engine.js` checks it against pyproj values (no proj4 needed).
- Grid arrays are base64 strings of little-endian typed arrays, row-major, row 0 = north.
- Prose shown in the app lives in `app/copy.js` (`window.HP_COPY`); numbers come from the data.

## App files

| File | Role |
|---|---|
| `index.html`, `style.css` | layout: header with 4 tabs, map, side panel |
| `copy.js` | all prose (team-editable) |
| `engine.js` | UTM 42N, base64 decoding, receipt arithmetic, polygon → cells (`HPEngine`) |
| `charts.js` | small SVG charts: line with band, scatter, bars with intervals (`HPCharts`) |
| `app.js` | the four screens: Map, Time machine, Heat Receipt, Proof |
| `check_engine.js` | `node app/check_engine.js`: JS receipt = Python fixtures (also run by pytest) |

## Files

All data files extend one global: `window.HP = window.HP || {}`.

### `data/meta.js` → `HP.meta`
```js
{
  title, bbox4326: [lon0, lat0, lon1, lat1],
  grid: { crs: "EPSG:32642", proj4, x0, y1, dx: 90, nx, ny },   // x0 = west edge, y1 = north edge
  years: [2014, ..., 2026], lulcYears: [2017, ..., 2023],
  classes: ["built","trees","irrigated","dry","water"], classColors: {...}, classLabels: {...},
  lulcColors: { code: "#hex" },
  scenes: { used, total, heldOut: "2026-07-20", heldOutMedianC, heldOutRank, medianC },
  legends: { lst|anomaly|persistence|ndvi|priority: {min, max, unit, colors: [7 hex]},
             lulc: {categories: [{code, color, label}]} },
  summary: [{ section, metric, value }]        // outputs/summary_metrics.csv
}
```
Cell (row r, col c) has its centre at `x = x0 + (c + 0.5) * dx`, `y = y1 - (r + 0.5) * dx`.

### `data/layers.js` → `HP.layers`
Coloured, transparent PNGs in `data/layers/`, already reprojected to Web Mercator, shown with
`L.imageOverlay(url, bounds)`: `{ id, label, legend, group, file, bounds: [[s, w], [n, e]], year? }`.

| Group | Ids |
|---|---|
| Heat | `lst2024`, `lst2025`, `lst2026`, `anomaly` (2022–2026), `persistence` |
| Factors / Action | `ndvi` / `priority` |
| Time | `anom2014` … `anom2026` (yearly anomaly, 90 m), `lulc2017` … `lulc2023` |
| Proof | `heldout`: anomaly of the held-out day, same scale as `anomaly` |

### `data/vectors.js` → `HP.vectors`
GeoJSON FeatureCollections in EPSG:4326.
- `districts`: `district`, `code` (= `HP.grid.district`), every column of `district_stats.csv`,
  plus `heat_debt_c_ha`, `warmed_ha`, `cooled_ha` from `district_heat_debt.csv`.
- `hotspots`: `hotspot_id`, `area_ha`, `anomaly_c`, `persistence`, `district`.
- `priority`: `rank`, `area_ha`, `residents`, `anomaly_c`, `ndvi`, `plantable_pct`, `in_hotspot_pct`, `district`.
- `sites` (points): every column of `validation_sites.csv` (`site_id`, `transition`, `from`,
  `n_cells`, `area_ha`, `block`, `fold`, `observed_c`, `predicted_c`, `price_only_c`,
  `snapshot_c`, `snapshot_ndvi_c`) plus `story` (text from the team, or null).
- `benchmarks` (only when `docs/benchmark_zones.geojson` exists; written by `src/benchmarks.py`):
  `zone_id` (C01… cool, H01… hot), `name`, `expected` ("hot"/"cool"), `source` ("OSM <key>=<value>"),
  `osm_id`, `area_ha`, `district`, plus from `outputs/benchmark_zones.csv`: `anomaly_c` (mean
  2022–2026 anomaly, °C), `pixels`, `as_expected` (1/0). The matching summary is the
  `validation` row whose `test` starts with "benchmark zones:" (`hot_mean_c`, `cool_mean_c`,
  `as_expected_pct`, `pairs_ordered_pct`, `passed`, `note` naming the exceptions).

### `data/grid.js` → `HP.grid` (base64 typed arrays, length n = nx·ny unless noted)
| key | type | meaning |
|---|---|---|
| `frac` | Uint8 × 5·n | 2023 shares of the 5 receipt classes ×200 (0–200), class-major: `frac[k*n + i]` |
| `pop` | Uint16 | residents per cell (WorldPop 2025) |
| `anom` | Int16 | 2022–2026 mean LST anomaly ×100 (°C), −32768 = no data |
| `ndvi` | Int8 | recent summer NDVI ×100, −128 = no data |
| `anomYears` | Int8 × 13·n | yearly mean anomaly ×10, year-major, −128 = no data |
| `lulcYears` | Uint8 × 7·n | IO LULC majority class code per year 2017–2023 (0 = none) |
| `district` | Uint8 | district code (0 outside) |

### `data/model.js` → `HP.model`
```js
{
  classes: ["built","trees","irrigated","dry","water"], reference: "irrigated",
  price: { built, trees, irrigated: 0, dry, water },     // °C per fully converted cell
  priceDraws: [[5 values], ...],                          // 200 draws, same class order
  priceSource: { class: "measured: crops->built" | "NDVI model: ..." | "reference" },
  spill: { edges_m: [0, 90, ..., 900], c: [9 values], ref_c },   // spillover.csv, scaled by onsite / ref_c
  eta, classNdvi: { class: ndvi },
  priceList: rows of price_list.csv, spillover: rows of spillover.csv, eventStudy: rows of event_study.csv,
  receiptPrices: rows of receipt_prices.csv, factors: rows of factors.csv,
  factorModels: rows of factor_models.csv, stability: rows of hotspot_stability.csv,
  presets: [{ id, label, shares: { class: share } }],
  validation: rows of validation.csv                      // test, model, rmse_c, bias_c, r, n, effect_c, ci_low, ...
}
```
The receipt arithmetic is defined in [receipt-engine.md](receipt-engine.md); `src/receipt.py` is
the reference implementation and `tests/test_receipt.py` holds the fixtures the JS reproduces.
