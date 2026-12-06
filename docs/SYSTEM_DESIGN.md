# system design — single source of truth

Every change to system behaviour, data, parameters or outputs updates this file and its
Decision log in the same commit. README.md explains how to run; this file explains what
the system is and why. Move sections longer than roughly one screen into docs/specs/
and retain a summary and link here.

Last updated: 2026-12-06 (README prose and slides by Oybek; renamed from DESIGN.md, flowchart, optional server mode and roadmap) by the team (with Claude Code).

**Status: code freeze done.** The team chose HeatPrint on 2026-12-05. Implemented: the data step,
the mandatory layers, the natural experiments, validation (incl. OSM benchmark zones), the Heat
Receipt (Python reference + JS) and the static app with its four screens; `outputs/` is committed
from a full run and the clean-clone test passed. Cut: team-checked sites, site stories (the app's
`story` field stays empty) and every stretch item (section 8). README prose and slides
drafted 2026-12-06; left to the team: the video.

## 1. Goal and user

- Track: Uzspace Hackathon 2026, Challenge 3 — Urban Heat Islands (Tashkent).
- Working name: **HeatPrint** — the heat price of every land-use decision in Tashkent.
- User: city planners and the construction/permit authority deciding on new projects;
  greening programmes (Yashil Makon, 3-30-300 under Decree No. 206).
- Question other teams answer: *where is it hot?* Our question: **how many degrees does
  each decision cost, and how far does that heat reach?**
- Idea: since 2017 Tashkent has changed thousands of places (cropland → housing,
  bare land → parks). Landsat recorded the summer surface temperature before and after
  each change. We treat these as natural experiments, measure the effect of each type of
  change against unchanged "twin" cells, and turn the result into:
  1. a **heat price list** (°C per transition type, with uncertainty) and a spillover
     distance kernel;
  2. a **Heat Receipt**: the user draws a planned project on the map and gets the expected
     on-site and neighbourhood warming, residents affected, and the canopy needed within the
     spillover radius to stay heat-neutral;
  3. **proof**: predictions on real changed sites the model never saw, compared with what
     the satellite measured.
- Mandatory Challenge 3 deliverables are the base layer and come first (section 7).

Pitch: *"For ten years Tashkent has been running heat experiments on itself. Nobody read
the results. We did."*

## 2. Architecture

Batch pipeline in Python, run once (orange); the Heat Receipt runs live in the browser (teal).
GitHub draws this chart; numbers are from the code-freeze run.

```mermaid
flowchart TD
  subgraph SRC["Sources: Planetary Computer"]
    L["Landsat 8/9 L2<br/>80 summer scenes 2014-2026"]
    LC["IO LULC 10 m<br/>2017-2023"]
    AUX["WorldPop 2025, Copernicus DEM"]
  end
  OSM["OSM: 13 districts, 29 benchmark zones<br/>run once, committed"]

  F["1 Data step<br/>python -m src.fetch<br/>scenes pinned, cached in data/"]
  T["2 LST stage<br/>LST in C, QA mask<br/>anomaly = LST - city median<br/>NDVI, albedo, land cover on 90 m grid"]
  M["3 Mandatory stage<br/>hotspots, Gi*, stability<br/>districts, factors + SHAP, priority"]
  E["4 Experiments stage<br/>changed cells vs 5 matched twins (DiD)<br/>event study, spillover"]
  V["5 Validate stage<br/>back-test 463 sites, placebos<br/>held-out day, benchmark zones"]
  W["6 Web stage<br/>grids + prices packed as JS<br/>outputs/app/"]
  O[("outputs/<br/>tif, gpkg, csv")]
  P["GitHub Pages<br/>on push to main"]

  L --> F
  LC --> F
  AUX --> F
  F --> T --> M --> E --> V --> W
  OSM --> M
  OSM --> V
  M --> O
  E --> O
  V --> O
  W --> P
  PB["7 Publish stage<br/>COG + STAC catalog"]
  W --> PB --> O
  ING["Yearly ingest, 15 Sep<br/>src.ingest + GitHub Action<br/>PR for review"] -.-> F

  subgraph LIVE["Browser, live: engine.js"]
    D["User draws a site, picks a plan"] --> G["Grid lookup<br/>90 m cells and classes"]
    G --> R["Sum: class price x change<br/>+ greenery + spillover rings"]
    R --> RC["Heat Receipt<br/>on-site C, neighbours C,<br/>residents, canopy needed"]
  end
  P --> D
  API["Optional server: api/<br/>REST + OGC API, PostGIS or SQLite<br/>same numbers as the app"]
  W -.-> API
  RC -.->|save project| API

  classDef batch fill:#fde7d9,stroke:#e8590c,color:#14201c
  classDef live fill:#d9f1f2,stroke:#0a8f99,color:#14201c
  class F,T,M,E,V,W,PB batch
  class D,G,R,RC,P live
```

- No server needed: the receipt engine runs in the browser from exported coefficients and grids,
  so the live demo cannot fail on a backend. No AI agent (team decision).
- Optional server mode (`api/`, spec: [docs/specs/api.md](specs/api.md)): a FastAPI service that
  serves the same app plus a REST API (`/api/v1`: receipt, prices, spillover, cell lookup) and a
  project register (SQLite) so other systems can integrate HeatPrint. It reads only the committed
  `outputs/app/data/*.js`, so it needs no data download; `tests/test_api.py` checks it gives the
  browser engine's numbers on the real data. The switch is `app/config.js` (`apiUrl: null` on
  GitHub Pages); the server overrides it, and the app falls back to static mode when the server
  does not answer, with `?server=off`, or with `HP_API_ENABLED=0`. Docker: `api/Dockerfile`.
- Code: `src/fetch.py` (data step) → `src/run.py` stages `lst` (lst, indices, landcover) →
  `mandatory` (hotspots, districts, factors, priority) → `experiments` → `validate` → `web` →
  `publish` (`src/publish.py`: every `outputs/*.tif` rewritten in place as a Cloud-Optimized GeoTIFF,
  512 tiles, DEFLATE, overviews, pixel values checked identical before replacing; a self-contained
  STAC 1.1 catalog in `outputs/stac/`, collection `heatprint-tashkent`, one item per raster with
  projection fields and its dates). Yearly ingestion: `src/ingest.py` (below, section 8).
  Run once and committed, not part of `src.run`: `python -m src.fetch --districts` (district
  polygons) and `python -m src.benchmarks` (benchmark zones), both from OSM.
  All parameters live in `src/config.py`. Pipeline ↔ app interface:
  [docs/specs/web-data-contract.md](specs/web-data-contract.md); receipt arithmetic:
  [docs/specs/receipt-engine.md](specs/receipt-engine.md).
- Grids: EPSG:32642, extent = the 13 districts + 1 km, snapped to 90 m; Landsat at 30 m,
  land cover at 10 m, analysis cells at 90 m (3×3 Landsat, 9×9 land-cover pixels).
- Cache: `HP_DATA_DIR` (default `./data`, never committed); scene list pinned in
  `config/scenes_pinned.csv` so a rerun reads exactly the same scenes.
- App: `app/` is plain HTML/JS. Map: MapLibre GL 5.24 (vendored) with the OpenFreeMap light (positron) vector style,
  through `hp-gl.js`, a small Leaflet-shaped layer so the screens are engine-independent; it opens in 3D and a switch tilts
  the map, shows OpenMapTiles buildings and raises 270 m heat columns (recent anomaly on the Map screen,
  the selected summer in the Time machine). On open the city tilts into 3D (columns rise) and slowly orbits on
  the Map and Time machine screens (pauses for 9 s after any touch; Orbit button); hovering a column reads its
  value; credits fold into an (i) button. Leaflet 1.9 (vendored) is the fallback when the page is opened
  from `file://`, without WebGL, or with `?map=2d`. `engine.js` (UTM 42N, receipt),
  `charts.js` (SVG charts), `app.js` (four screens: Map, Time machine, Heat Receipt, Proof) and
  `copy.js` (all prose, editable by the team). Layout: a left icon rail switches the four screens
  (keys 1–4), the screen's content sits in a floating card over the right of the map that the user
  can hide; map fits and flights aim at the part of the map the card leaves visible. Type: Montserrat
  (Google Fonts, system-font fallback offline). `python -m src.run --stage web` copies it to
  `outputs/app/` with the data; it opens from `file://` or any static server.
  Live copy: <https://abduloxunov.github.io/artemis-heatprint/>, deployed from `outputs/app/` by
  `.github/workflows/pages.yml` on every push to main that changes it.
- The Heroku demo serves the same `outputs/app/` export in static mode. On Cedar, the
  `heroku/nodejs` buildpack installs the web server and the Procfile starts it on `$PORT`.
  For a local preview with Node.js 24, run `npm ci` and `npm start`, then open
  <http://localhost:3000>. Deploy a tested commit from `codex/heatprint-heroku` with Heroku Git
  by pushing that commit to the Heroku remote's `main`. The `.slugignore` file excludes the
  optional API, GIS pipeline and analysis files from the Heroku build.

## 3. Data

All sources are free, no login, read through the Planetary Computer STAC API (verified 2026-12-05).
Wider inventory of local and public sources (GEE, Planetary Computer, Planet, challenge packs),
with what each gives and what we already hold: [specs/data_sources.md](specs/data_sources.md).

| Layer | Source | Notes |
|---|---|---|
| LST | Landsat 8/9 C2 L2 `lwir11` (ST_B10), `qa_pixel`, WRS-2 154/031 | °C = DN×0.00341802+149.0−273.15; overpass ~11:04 local; filter items without `lwir11` (L2SR) |
| Reflectance | Landsat 8/9 C2 L2 SR (blue … swir22), same scenes | median of the 3 clearest scenes per summer → NDVI, NDBI, MNDWI, albedo |
| Land cover | IO LULC annual v02, 10 m | only 2017–2023; labels urban trees as built |
| Greening / canopy | Landsat summer NDVI (above) | same sensor and dates as LST, 2014–2026; replaces Sentinel-2 (from 2017 only) |
| Districts | OSM admin_level=6 relations (12 districts + New Tashkent), via Nominatim | committed as `assets/tashkent_districts.geojson` (© OpenStreetMap contributors, ODbL); 63,389 ha, no overlaps |
| Population | WorldPop 2025 R2025A, 100 m, constrained | re-binned to 90 m keeping totals (4×4 sub-pixels); 2.41 M inside the districts |
| Elevation | Copernicus DEM GLO-30 | factor analysis |
| Benchmark zones | OSM polygons inside the districts (parks, forest/wood, water; industrial, railway, car parks, markets), via Overpass (osmnx) | committed as `docs/benchmark_zones.geojson` (© OpenStreetMap contributors, ODbL); validation only |

Scenes: summers (Jun–Aug) 2014–2026, WRS-2 154/031 only (one overpass geometry), scene cloud
< 20 %, then pixel QA; a scene is used when ≥ 60 % of city pixels are clear. The pinned list
is `config/scenes_pinned.csv`. The 2026-07-20 L9 scene (day after the 44.3 °C heatwave) is
held out: it is used by no composite, hotspot or model, only by validation.

## 4. Method

1. LST per scene in °C, QA_PIXEL bits 0–5 and ST_QA > 5 K masked; anomaly = LST − scene city
   median (removes weather and sensor differences).
2. Mandatory layers (details: [docs/specs/mandatory-layers.md](specs/mandatory-layers.md)):
   - hotspot: in each scene LST ≥ city mean + 1 SD; **persistent hotspot** = hot in ≥ 50 % of
     ≥ 10 clear scenes 2022–2026, patches ≥ 3 pixels; Getis-Ord Gi* (90 m, FDR 0.05) as a
     second, statistical view;
   - stability: persistence share across dates, yearly hotspots 2014–2026 with Jaccard overlap;
   - districts: LST mean/median/p90, anomaly, hotspot ha and share, residents, NDVI, built-up;
   - factors: NDVI, built-up share, albedo, distance to water, elevation, population density,
     distance to centre → Spearman, OLS (block-bootstrap CI), LightGBM + TreeSHAP, block CV;
   - priority: geometric mean of heat, residents and green-deficit ranks; top 10 % of
     inhabited cells in the hottest quarter, ranked by person-degrees.
3. Natural experiments (details: [docs/specs/natural-experiments.md](specs/natural-experiments.md)):
   a cell is treated for o → d when ≥ 50 % of it was class o in 2017 and 2018 and class d in
   2022 and 2023 (so the change happened 2018–2022); effect = its 2014–17 → 2024–26 anomaly
   change minus that of 5 matched cells that stayed ≥ 90 % class o, ≥ 600 m from any change
   (difference-in-differences, 2 km block-bootstrap CI).
4. Event study: treated − matched control by years since the conversion first appears in the
   annual land cover (pre-trend check).
5. Spillover: unchanged cells by distance to new built-up land vs matched unchanged cells
   ≥ 1 km away.
6. Receipt prices per full 90 m cell, relative to irrigated green (cropland, lawns): built and
   water measured by the experiments; trees and dry open land from η (°C per NDVI inside
   unchanged cells) × their NDVI gap to irrigated green. Formulas: [receipt-engine.md](specs/receipt-engine.md).
7. Back-test against a snapshot (cross-sectional) model, the way existing what-if simulators work.

**Code-freeze run (2026-12-05, 80 scenes; `outputs/price_list.csv`, `receipt_prices.csv`, `spillover.csv`, `event_study.csv`):**

| Result | Value |
|---|---|
| Cropland → built 2018–2022 | 1,502 ha in 2,244 treated cells; **+3.36 °C** (95 % CI 2.75–3.96) vs matched stable cropland |
| Cropland → dry open land / → water | +4.24 °C (449 cells) / −2.28 °C (103 cells) |
| Receipt prices per full cell | built +4.06, dry open +2.98, irrigated 0, water −2.79, trees −3.35 °C |
| Event study, cropland → built | ≈ 0 (−0.5…+0.1) at 5–8 years before the conversion year; rises from year −4 (land clearing) to +3.3 °C at year 0 |
| Spillover to unchanged cells | +1.05 / +0.73 / +0.51 / +0.36 °C at 0–90 / 90–180 / 180–270 / 270–360 m; +0.2 at 500 m. Sensor blur alone could give all of the 0–90 m band and up to ~⅔ of 90–180 m, ≤ 21 % of 180–270 m and ≈ 0 beyond 270 m (section 6) |

Pilot (earlier, 10 + 10 scenes, no matching): cropland → built ≈ +2.2 °C.

## 5. Parameters

All values live in `src/config.py`; this table must match it.

| Setting | Value |
|---|---|
| Extent / grids | 13 districts + 1 km, EPSG:32642, snapped to 90 m; 30 / 10 / 90 m |
| Scenes | L8/9 C2 L2, 154/031, Jun–Aug 2014–2026 (`YEARS` runs to the latest summer in `config/scenes_pinned.csv`), scene cloud < 20 %, ≥ 60 % clear city pixels |
| Mask | QA_PIXEL bits 0–5; ST_QA > 5 K |
| Held-out scene | 2026-07-20 |
| Hotspot | LST ≥ mean + 1 SD per scene; persistent ≥ 50 % of ≥ 10 clear scenes 2022–2026; ≥ 3 pixels |
| Gi* | 90 m, 3×3 queen incl. the cell, analytical z, Benjamini–Hochberg FDR 0.05 |
| Periods | LST before 2014–2017, after 2024–2026; land cover 2017 = 2018 → 2022 = 2023 |
| Treated / control | ≥ 50 % of cell converted / ≥ 90 % stable same class, ≥ 600 m from any change, 5-NN match |
| Uncertainty / CV | 2 km spatial blocks; bootstrap 1,000; 5-fold block CV; seed 42 |
| Spillover bands | 0–90 … 720–900 m from new built-up land; reference unchanged cells ≥ 1 km away |

## 6. Validation

Code: `src/validate.py`, results in `outputs/validation.csv` and `validation_sites.csv`.

| Test | Result (code-freeze run, 2026-12-05) |
|---|---|
| Back-test, 463 converted sites, 5-fold spatial blocks (sites + 600 m removed from training) | **HeatPrint RMSE 2.14 °C, bias −0.11, r 0.46**; class prices alone 2.67; snapshot model on land cover (how existing simulators work) 3.05, bias −1.54; zero change 4.27 |
| Same, 113 sites ≥ 4 ha | HeatPrint RMSE 1.96, bias −0.25, r 0.60; snapshot on land cover 3.13, bias −1.86 |
| Stronger ML baseline: snapshot LightGBM on land cover + NDVI | RMSE 1.97 (all) / 1.76 (≥ 4 ha), r 0.54 / 0.76, but bias −0.48 / −0.62: it under-predicts warming |
| Pre-trend placebo: cropland → built cells built 2021–23, 2014–15 vs 2016–17 | +0.44 °C (−0.16…0.98) |
| Spillover vs sensor blur (`src/blur_check.py`, `spillover_blur_check.csv`): the real 2018–2022 new built-up mask (3,935 cells) with a Gaussian thermal PSF, σ 64 / 75 / 94 m (L8 TIRS edge extent 184–198 m, Wenny et al. 2015; L9 requirement < 240 m), scaled to the measured on-site +3.36 °C (an upper bound for blur) | blur alone: 0–90 m +1.02…1.19 (observed 1.05: could all be blur); 90–180 m +0.23…0.46 (observed 0.73); 180–270 m +0.02…0.11 (observed 0.51); 270–360 m ≤ 0.01 (observed 0.36); 0 beyond. Warming beyond ~180 m is not sensor blur |
| Fake treatment: random stable cropland / built-up cells | +0.02 (−0.26…0.35) / 0.00 (−0.13…0.13) °C |
| Two estimates of the NDVI effect | η = −12.9 °C per NDVI (−13.5…−12.2) in unchanged cells; −10.6 on converted cells |
| Unseen heatwave scene 2026-07-20 | r = 0.81 with the 2022–2026 mean anomaly; persistent hotspots: precision 0.70, recall 0.56 (base rate 0.12) |
| Benchmark zones: 15 expected-hot and 14 expected-cool OSM places (`docs/benchmark_zones.geojson`) | hot mean **+2.96 °C**, cool mean **−4.52 °C** (2022–2026 anomaly); 27 of 29 on the expected side of the city median; 97.1 % of hot–cool pairs ordered. Exceptions: C02 a 3 ha forest strip (+1.1) and C04 Lake City park (+1.9, a new development). Not every hot zone beats every cool zone (`passed` = 0) |
| PlanetScope 3 m check (`src/planet_check.py`, `planet_check.csv`, `planet_check_sites.csv`): 116 back-test sites in one 187 km² clip, summer NDVI 2018-08-06 vs 2023-08-28 (SR harmonised to Sentinel-2), independent of Landsat and IO LULC | NDVI change has the expected sign on **65 %** of 78 cropland → built sites (median 0.36 → 0.28), 8 of 9 built → cropland and 5 of 5 built → grass; across all 116 sites the 3 m NDVI change correlates **r = −0.31** with the observed Landsat warming. Inside 2023 IO LULC "built", **14 %** of 3 m pixels have NDVI > 0.45 (2 % Almazar … 20 % Mirzo Ulugbek): green that the land-cover map counts as built |

In the back-test HeatPrint predicts each site as Σ class price × net class change plus η × the
site's greening beyond what its class change implies (the receipt's canopy input; here the
greenery that was actually built, from NDVI, which is independent of the thermal band).

Benchmark zones are picked by `src/benchmarks.py` from OSM tags and polygon area only, never from
LST: per tag the largest polygons above a minimum size (parks ≥ 5 ha ×6, forest ≥ 3 ha ×3, wood
≥ 3 ha ×2, standing water ≥ 2 ha ×4 without rivers/canals; industrial ≥ 5 ha ×6, railway ≥ 3 ha
×3, car parks ≥ 1 ha ×3, markets ≥ 1 ha ×3), no two zones within 30 m, and a "hot" polygon is
skipped when OSM water/green polygons cover > 10 % of it (a fish farm tagged industrial). Each
zone's value is the mean 2022–2026 anomaly of the 30 m pixels whose centre lies inside it;
per-zone results in `outputs/benchmark_zones.csv`.
The app shows them in Proof section 7 ("Places everyone knows"): zones as expected, hot and cool means, a dot plot of each zone's anomaly by group with the exceptions as hollow dots and named in the text, and a map view of the zones (dashed = not as expected) over the 2022–2026 anomaly.

PlanetScope reading: one August scene per year cannot tell a harvested or fallow field in 2018
from cleared land, and most sites are one or two 90 m cells, so the 35 % of cropland → built sites
without an NDVI fall are not label errors by themselves; a visual check of those sites is next. The
check confirms the direction of the labels and links them to the warming with a sensor the
model never used. NDVI > 0.45 inside "built" is trees or irrigated lawn (no height data).
Planet licence: imagery stays in `data/planet/` (git-ignored), only these derived numbers are
published, © Planet Labs PBC (Education and Research).

Cut (not done): team-checked sites (no one was free to visit them), USGS ST reproduction and the
MODIS cross-check (stretch).

## 7. Outputs

| File | Content | Mandatory item |
|---|---|---|
| scenes.csv | every scene: date, sensor, clear share, city median/mean/SD, used or why not | 2, 8 |
| lst_summer_<2024–2026>.tif | mean summer LST °C, 30 m, QA-masked | 2 |
| lst_anomaly_recent.tif, lst_obs_count.tif | mean anomaly 2022–2026 and clear-scene count, 30 m | 2, 3 |
| hotspot_persistence.tif | share of clear scenes in which the pixel was a hotspot | 3, 9 |
| hotspots.gpkg | persistent hotspot polygons: rule, area, anomaly, persistence, min obs, Gi* share, district | 3 |
| gi_star_z.tif, gi_star_cluster.tif | Gi* z and significant hot/cool clusters, 90 m | 3 |
| hotspot_years.tif, hotspot_stability.csv | yearly hotspots 2014–2026, Jaccard overlaps | 9 |
| district_stats.csv, district_trend.csv | district statistics; anomaly and LST per district and summer | 4 |
| ndvi_recent.tif, albedo_recent.tif | factor layers, 30 m | 5 |
| factors.csv, factor_models.csv | correlations, OLS with CI, SHAP; block-CV scores | 5, 6 |
| priority_score.tif, priority_areas.gpkg/.csv | priority score and ranked priority areas | 7 |
| lst_heldout_2026-07-20.tif | the held-out scene (validation only) | — |
| summary_metrics.csv | headline numbers of every step (slides read from here) | — |
| price_list.csv | DiD effect per transition with CI, naive difference, per-full-cell price, cells, ha | — |
| receipt_prices.csv | receipt price per class with 90 % interval and its source | — |
| spillover.csv, event_study.csv | warming by distance; yearly treated − control by event year | — |
| spillover_blur_check.csv | per distance band: observed spillover and the spillover thermal blur alone would give (σ 64 / 75 / 94 m) | — |
| district_heat_debt.csv | °C·ha implied by each district's 2018–2022 conversions | 4 |
| validation.csv, validation_sites.csv | back-test, placebos, held-out scene, benchmarks; per-site results | — |
| benchmark_zones.csv | per OSM benchmark zone: expected hot/cool, area, pixels, mean anomaly, as expected | — |
| planet_check.csv, planet_check_sites.csv | PlanetScope 3 m check: NDVI 2018/2023 per back-test site, direction agreement, link to observed warming, green share inside IO LULC built (derived numbers only, © Planet) | — |
| app/ | static web app: Map (layers, district table, factors, priorities, stability), Time machine (yearly anomaly and land cover, event study), Heat Receipt (draw a site, choose a plan), Proof (back-test, placebos, price list, spillover, held-out day, OSM benchmark zones); data in app/data/*.js; config.js (server switch, off) and server.js (project register, server mode only) | 1 |

| stac/ | STAC catalog of the rasters above (all Cloud-Optimized GeoTIFFs): catalog.json → heatprint-tashkent collection → one item per tif | 8 |

The whole pipeline (item 8) is `python -m src.fetch` then `python -m src.run`.

## 8. Limitations and scope decisions

- LST is surface temperature at ~11:00, not air temperature or health risk. Surface heat-island
  contrasts are several times larger than air-temperature ones (Venter et al. 2021, Sci. Adv.).
- How to read the method's weak spots (from the literature review of 2026-12-06):
  - Pre-trend placebo +0.44 °C: not significant, but a non-significant pre-test is not proof of
    parallel trends (Roth 2022). The event study is flat 5–8 years before the land-cover change and
    rises from year −4, which fits land clearing before IO LULC labels a cell built (the placebo
    window falls in those years for the 2021 cohort). Re-running it on the 2023 cohort only and with
    a later clearing date needs the data cache (not done).
  - Controls are matched on the before anomaly A0 and distance to the centre; matching on a pre-period
    outcome can bias DiD through regression to the mean (Daw & Hatfield 2018). A covariate-only and an
    unmatched DiD next to the headline are the check (needs the data cache; not done).
  - Spillover: the 0–90 m band is within thermal blur (row in section 6); claim warming from ~180 m on.
  - +3.36 °C is irrigated fields → built in an oasis city. In dry cities building on bare land can
    cool the surface, so always name the starting class. It is a cell-level conversion effect, not a
    city-wide heat-island figure (global daytime SUHI means are ~1–1.5 °C).
  - The tree price (−3.35 °C vs irrigated green) is within, and at the high end of, European estimates
    (Schwaab et al. 2021): plausible, not conservative.
  - The snapshot LightGBM ranks sites better (RMSE, r); HeatPrint has no under-prediction bias. The
    DiD answers "how much does this change cost", the snapshot model "where is it hot".
- WorldPop 2025 sums to 2.41 M residents inside the districts, below the official ~3.1 M:
  resident counts are relative and likely low.
- IO LULC errors; it labels street trees as built, so in-city tree loss is invisible to it
  (greening and canopy therefore come from Landsat NDVI).
- Few cooling transitions (built → trees ≈ 6 ha); park effect relies on NDVI and the
  Yangi O'zbekiston Park case (104 ha, opened 2021) — wider uncertainty.
- Novelty claim is the validated causal method, not "a simulator": what-if LST simulators
  already exist (URSUS_LST 2025, a 2025 DNN land-use-plan simulator, a Bucharest GitHub tool),
  all trained on snapshots. Cite them in README related work.
- Stretch items were all cut: emissivity correction, USGS ST reproduction, MODIS cross-check,
  "is 30 % canopy enough for Tashkent?", New Tashkent scenarios. Team-checked sites were cut too;
  the OSM benchmark zones are the independent map check instead.
- **Batch, not real-time, by design.** The pipeline runs once and the app is static; only the
  Heat Receipt is computed live in the browser, from the fixed price list. Real-time adds little:
  Landsat passes about every 8 days (L8 + L9) and only clear summer scenes count; the price list
  compares 2014–17 with 2024–26, so it barely moves day to day; daily thermal sensors (MODIS,
  VIIRS) are ~1 km, too coarse for one site; planners approve projects over months. Update path:
  after each summer `python -m src.ingest` appends the new scenes to `config/scenes_pinned.csv` and
  the pipeline reruns (`src.fetch`, `src.run`); `.github/workflows/ingest.yml` does this every
  15 September (and on demand) and opens a pull request for the team (see Roadmap).

**Production architecture: built and next.**

Built (in the repo, tested here):
- Ingestion: `python -m src.ingest [--dry-run]` queries the Planetary Computer STAC with the same
  filter as the data step and appends only new scene ids to `config/scenes_pinned.csv`; existing rows
  are never changed or reordered, so earlier results stay reproducible. `.github/workflows/ingest.yml`
  runs it every 15 September and on demand; if there are new scenes it reruns `src.fetch`, `src.run`
  and the tests and opens a pull request (`ingest/<date>`) with the pin and `outputs/` for review.
  Pages deploys only after a merge to main; a guard fails the job if `data/` or Planet files are
  staged. The analysis windows (`AFTER_YEARS`, `RECENT_YEARS`, `MAP_YEARS`) stay fixed until the team
  moves them. Tested with a mocked catalog (`tests/test_ingest.py`); the live STAC was not reachable
  from the build sandbox, and the workflow has not run on GitHub yet (it needs "Allow GitHub Actions
  to create pull requests" in the repo settings).
- Formats: Cloud-Optimized GeoTIFFs and a STAC catalog (`publish` stage, above): any STAC client,
  QGIS or GDAL can read the rasters by HTTP range requests.
- Database: PostGIS project register (`api/db/schema.sql`, `api/store.py`, `docker-compose.yml`):
  projects, districts, hotspots, priority areas, overlap views; SQLite stays the default.
- Integration: REST API and OGC API – Features (projects, districts, hotspots, priority areas) and
  – Processes (`heat-receipt`), spec [docs/specs/api.md](specs/api.md).

Next (designed, not built):
- Orchestration with Airflow or Prefect at city scale; app layers as vector tiles (PMTiles) instead
  of JS files; API keys, a reverse proxy with access control, and a CDN cache for read-only endpoints.
- Streaming (Kafka or a message queue) only when there is a stream: street air-temperature
  sensors or permit events that should trigger receipts. Landsat data arrive every ~8 days, so the
  satellite pipeline stays batch (see above).

**Next, after the hackathon (team decision 2026-12-06, designed, not built):**
- Orchestration (Prefect) and server hardening (API keys, reverse proxy, CDN cache) as listed above.
- **App layers as PMTiles.** Today the app loads the district, hotspot and priority vectors as one
  `vectors.js` (~0.74 MB) and the raster layers as PNG overlays (~11 MB in `outputs/app/data/layers/`).
  Plan: the `web` stage also writes `outputs/app/data/heatprint.pmtiles` (vector layers `districts`,
  `hotspots`, `priority`; zoom 9–16, simplified per zoom) with tippecanoe, plus a raster PMTiles of the
  LST, anomaly, persistence, NDVI and priority PNGs (zoom 10–15). The app draws them with
  protomaps-leaflet by HTTP range requests, so GitHub Pages still serves it with no server. Tables,
  counts and click lookups keep a small attributes-only JSON (no geometry), so the receipt and the
  Proof sections do not change. Worth it when the app grows past one city or to 10 m layers; at
  today's size the gain is load time on slow phones. Check: same feature counts and attribute values
  as `vectors.js`, receipt tests unchanged.
- **PlanetScope 3 m check: built 2026-12-06** for one 187 km² clip (section 6). Next: the same for the
  rest of the 463 sites (~3 more clips, within the 3,000 km²/month quota), a second summer date per
  year to separate harvest from clearing, and a visual check of the sites without an NDVI fall.
  Planet stays research and validation only: imagery never in the repo, app, slides or video.
- **High-resolution maps** (Esri Wayback, the team's own Tashkent images): the same visual checks
  where Planet is cloudy, and close-up maps of chosen sites; view and trace only, under each
  source's terms.

## 9. Decision log

| When | Decision | Why | Rejected alternatives | Who |
|---|---|---|---|---|
| 2026-12-05 | Adopt HeatPrint (natural-experiment heat price list + Heat Receipt + back-test) | Answers a question other teams do not; pilot shows a clear signal; strong validation story | CoolTash proposal (map + priorities + AI agent), decision panel, generic ML/SHAP map | Team; drafted by Oybek with Claude Code |
| 2026-12-05 | No AI agent; static, serverless app | Reliable live demo, evidence over chat | LangGraph agent service | Team |
| 2026-12-05 | Scene filter: cloud < 20 % per scene, then pixel QA and ≥ 60 % clear city pixels | More dates per summer for persistence; pixel QA removes the clouds anyway | cloud < 10 % (fewer scenes) | Oybek + Claude |
| 2026-12-05 | Hotspot = LST ≥ mean + 1 SD per scene, persistent if hot in ≥ 50 % of ≥ 10 clear scenes 2022–2026; Gi* as a second view | Standard mean–SD rule, made robust to single hot days; Gi* adds statistical significance | single-composite percentile threshold | Oybek + Claude |
| 2026-12-05 | Canopy and greening from Landsat NDVI, not Sentinel-2 | Same sensor and dates as LST and covers 2014–2026; IO LULC misses street trees | Sentinel-2 NDVI (2017+ only) | Oybek + Claude |
| 2026-12-05 | 13 OSM districts incl. New Tashkent, fetched once and committed | Full current city; reproducible without Nominatim | geoBoundaries (lacks Yangihayot) | Oybek + Claude |
| 2026-12-05 | Receipt prices from the experiments (built, water) and the NDVI model (trees, dry land); spillover from the measured distance curve | A first-difference regression with ring terms gave +0.35 °C for cropland → built against +3.4 °C measured: on-site and neighbour terms were collinear inside large sites | FD regression with ring sums (dropped) | Oybek + Claude |
| 2026-12-05 | Receipt uses 5 classes (built, trees, irrigated green, dry open land, water) | IO LULC "rangeland" here is dry open land, not lawn; lawns behave like irrigated cropland | the 6 IO LULC classes | Oybek + Claude |
| 2026-12-05 | Drop scenes with an unreadable band (2022-07-01 ST_QA) instead of failing | One archive file is corrupt; 83 scenes remain | stop the data step | Oybek + Claude |
| 2026-12-05 | Back-test adds the site's extra greening × η; report a snapshot + NDVI baseline too | The receipt asks for planned canopy, so the test should use the greenery that was built; the stronger baseline keeps the comparison honest | class prices only (r 0.26); A0/NDVI-before context terms (no gain) | Oybek + Claude |
| 2026-12-05 | Pre-trend placebo only on conversions that appear in 2021–2023 | The event study shows warming starts ~4 years before buildings appear (land clearing) | all conversions (2016–17 is not a clean pre-period for them) | Oybek + Claude |
| 2026-12-05 | Cache outside the repo via `HP_DATA_DIR`; scenes pinned in `config/scenes_pinned.csv` | Large files stay out of git and OneDrive; reruns read the same scenes | committing data packs | Oybek + Claude |
| 2026-12-05 | Developer 1 builds the app shell now instead of waiting for developer 2 | Developer 2 had not joined yet and the demo is 30 % of the score; developer 2 can polish it | waiting until 23:00 with sample data | Oybek + Claude |
| 2026-12-05 | Basemap: Esri Light Gray Canvas and World Imagery (labels on top of the heat layers) | CARTO tiles now answer "API key required"; Esri tiles need no key | CARTO Positron, OSM standard tiles (too busy under heat colours) | Oybek + Claude |
| 2026-12-05 | Own UTM 42N code in `engine.js`, no proj4 | One less dependency; checked against pyproj in `check_engine.js` (run by pytest) | proj4js | Oybek + Claude |
| 2026-12-05 | Held-out day shown as that day's anomaly, on the same scale as the 2022–2026 anomaly map | Its raw LST (city median 46.8 °C) saturates the summer LST scale; the anomaly is what the hotspot test compares | raw LST layer | Oybek + Claude |
| 2026-12-05 | All app prose in `app/copy.js`; numbers in the text come from the data files | The non-developers edit wording without touching code; a re-run cannot leave stale numbers | prose inside app.js | Oybek + Claude |
| 2026-12-05 | Receipt neighbours: each site cell stamps a disk of the last spill band; distances cached per site, sliders only rescale | A pairwise site × ring search froze the page for seconds on big or odd-shaped sites; now ~10 ms per update | per-update ring search | Oybek + Claude |
| 2026-12-05 | App robustness: map keyboard off (arrows/space drive the Time machine), receipt errors caught and shown, shares normalised, tooltips cleared on screen change | Found in a review of demo-breaking paths | — | Oybek + Claude |
| 2026-12-05 | Example receipt site must lie wholly inside New Tashkent; Proof intro says "hot summer day" | The old example straddled the district edge ("outside city limits"); the held-out day ranks 10th of 80, not a heatwave | — | Oybek + Claude |
| 2026-12-05 | Benchmark zones built from OSM by `src/benchmarks.py` (tags + area only), mean anomaly over pixel centres inside each zone; validation reports hot/cool means, share as expected, ordered pairs and names every exception | Hand-drawing zones would take time we did not have; OSM is independent of the model, so the test cannot be tuned to the result | hand-drawn zones; zones picked from the LST map (circular) | Oybek + Claude |
| 2026-12-05 | Cut team-checked sites and all stretch items; SYSTEM_DESIGN.md audited against the code at code freeze | Time; no field visit possible | — | Oybek + Claude |
| 2026-12-05 | App: "?" About window (how it works, Challenge 3 items 1–9 and where to see them, data sources, keys; opens once on first visit); map fits the 13 districts and refits on resize until the user moves it | Judges open the app alone; the old fit left the city small after a resize | — | Oybek + Claude |
| 2026-12-05 | App demo-proofing: overview screens (Map, Time machine, Proof) refit the 13 districts after a receipt site zoom or a panel-width change unless the user moved the map; returning to the receipt zooms back to its site; a result chip on the map shows the on-site change and the canopy needed; Esc cancels only an unfinished drawing; map credits leave room for the scale bar; a popup receipt with no mapped land says so | QA under file:// and http at 1280×720, 1440×900 and 1920×1080: the Proof panel is wider so the city was cut off, the receipt total sat below the fold on a projector, Esc wiped a finished site | keeping any earlier view; scrolling the panel | Oybek + Claude |
| 2026-12-05 | App Proof section 7: OSM benchmark zones (headline as-expected count, hot/cool means, dot plot, exceptions named, zones on the map with tooltips, click a dot to zoom) | An independent check of the heat map that a judge can recognise (bazaars, rail yards, parks, lakes); exceptions shown, not hidden | zone outlines on the Map screen (more clutter, map clicks would fight tooltips) | Oybek + Claude |
| 2026-12-06 | Host the app on GitHub Pages: an Actions workflow publishes `outputs/app/` on pushes to main that touch it | Judges get a link instead of a clone; the app is already static with relative paths, so no code change | Pages from a branch folder (only `/` or `/docs`, and `/docs` holds the design docs); Netlify/Vercel (extra account) | Oybek + Claude |
| 2026-12-06 | README prose and a 10-slide deck (`docs/HeatPrint_slides.pdf`) drafted from the code-freeze numbers; one app screenshot in `docs/screenshot_receipt.jpg` | The team asked for drafts in its own plain voice; every number was checked against `outputs/*.csv`; the deck shows the snapshot + NDVI baseline beating us on RMSE and names the benchmark exceptions | marketing-style deck; leaving README sections empty | Oybek + Claude |
| 2026-12-06 | README and slide 10 list all three members with their roles (Davlatyor team lead) | The work was shared across the team; the submission names everyone | listing one person only | Team |
| 2026-12-05 | Source inventory kept in `specs/data_sources.md`, linked from §3 | §3 lists only layers in use | Inventory in README | Team + Claude Code |
| 2026-12-06 | Renamed `docs/DESIGN.md` to `docs/SYSTEM_DESIGN.md`; all links updated | The name says what the file is: the system design | keep DESIGN.md | Team + Claude Code |
| 2026-12-06 | Record PlanetScope and high-resolution maps as open items in section 8 (research and validation only) | Team wants them; no time to build before the deadline; licence limits use to derived numbers | Add Planet to the pipeline now (no thermal band, rerun risk) | Team + Claude Code |
| 2026-12-06 | Stay batch: yearly rerun after each summer, no real-time feed (section 8) | Landsat revisit ~8 days, price list is multi-year, daily thermal sensors are ~1 km | Real-time LST stream; MODIS/VIIRS daily | Team + Claude Code |
| 2026-12-06 | Optional server mode: FastAPI API + SQLite project register (`api/`), switch in `app/config.js` (off on Pages), `app/server.js` panel; roadmap in section 8 | Lets other systems integrate the receipt and the city keep a register, without risking the static demo; API reads committed app data so it needs no data download | Making the app depend on a server; PostGIS now (no time to test); Kafka now (no stream to carry) | Team + Claude Code |
| 2026-12-06 | PostGIS project register (schema `heatprint`, reference layers, overlap views) behind `HP_DATABASE_URL`; SQLite stays the default; docker-compose for PostGIS + API | The team will run it on its own server; spatial queries (overlap with hotspots) need PostGIS; SQLite keeps the one-container option | PostGIS only (heavier fallback) | Team + Claude Code |
| 2026-12-06 | OGC API – Features and – Processes on the API (`/ogc`) | GIS software and city systems connect without custom code | WFS 2.0 / WPS (older XML standards) | Team + Claude Code |
| 2026-12-06 | New `publish` stage: rasters as Cloud-Optimized GeoTIFFs (values verified identical) + STAC catalog in `outputs/stac/` | Standard, cloud-readable outputs; rasters grow ~34 % (overviews), acceptable for the repo | Plain GeoTIFFs; COGs without overviews | Team + Claude Code |
| 2026-12-06 | Yearly ingestion (`src/ingest.py`, `.github/workflows/ingest.yml`): append-only scene pin, rerun, pull request for review; `YEARS` extends to the latest pinned summer, analysis windows fixed | Keeps results reproducible and reviewed while the city gets new summers | Re-pinning from scratch (changes old results); auto-merge to main | Team + Claude Code |
| 2026-12-06 | Spillover blur check (`src/blur_check.py`, web stage) and the method caveats in section 8 | A judge asked whether the 0–90 m spillover is sensor blur; the literature review flagged placebo, matching and framing points | Claiming the whole spillover curve unqualified | Team + Claude Code |
| 2026-12-06 | App layout: left icon rail for the four screens, floating hideable card on the right instead of a fixed side panel, title chip on the Map screen only, map controls and legend moved clear of the card, Montserrat type | Team found the fixed panel tight and wanted a user-oriented, professional layout; floating card and icon rail follow common GIS/map apps | Bottom sheet (long Receipt and Proof content scrolls badly); top tabs (kept before) | Davlatyor + Claude Code |
| 2026-12-06 | Map engine: MapLibre GL vector basemap (OpenFreeMap dark) with a 3D switch (buildings + 270 m heat columns, per-year in the Time machine), via `app/hp-gl.js`; Leaflet stays as the automatic fallback (file://, no WebGL, `?map=2d`) | Team wanted a distinctive vector/3D map instead of the common raster basemap; a Leaflet-shaped layer kept the four screens and the receipt code unchanged | Vector basemap under Leaflet only (no tilt); rewriting every screen for MapLibre (too risky before the deadline) | Davlatyor + Claude Code |
| 2026-12-06 | Light theme (light vector map, white rail and cards), green gradient accent (lime → green → teal) instead of orange, app opens in 3D | Team preference after seeing the 3D map; green keeps the UI apart from the red/blue heat data colours | Dark map with light cards (tried first); orange accent | Davlatyor + Claude Code |
| 2026-12-06 | Map presentation: drone-in tilt on open, slow orbit (Map + Time machine only, pauses on interaction, toggle), rising columns, hover readout of a block's anomaly, sky/fog and light, compact credits | Team wanted a more striking, alive demo map; orbit and intro are the map's own moves, so screen changes still refit the city | Always-on rotation on every screen (distracts while drawing a receipt) | Davlatyor + Claude Code |
| 2026-12-06 | Development closed at 10:00. PMTiles app layers and the PlanetScope / high-res checks are designed in section 8 (Next, after the hackathon); Prefect and server hardening stay future plans | No time to build and test them before the deadline; PMTiles would touch `app.js` while the GUI is edited on another laptop; Planet orders need delivery time and quota | Build PMTiles now; order Planet scenes now | Team + Claude Code |
| 2026-12-06 | PlanetScope 3 m check of the back-test labels (`src/planet_check.py`): one 2018 and one 2023 clear August scene, SR harmonised to Sentinel-2, clipped to the 116 sites both cover; NDVI direction, link to Landsat warming, green inside IO LULC built; derived numbers only | Shows the labels and the warming with an independent sensor; one clip keeps quota and licence risk low | Visual reading only (slower, not reproducible); whole-city order | Team + Claude Code |
| 2026-12-06 | Submission cleanup: removed the superseded pilot script (`src/pilot_natural_experiments.py`), the hackathon build schedule (`docs/specs/build-plan.md`), empty-folder placeholders, and the JS test file from the published app (`check_engine.js` stays in `app/` and runs in pytest) | Judges get only what runs or documents the system | Keep them "for the record" (git history keeps them) | Team + Claude Code |
| 2026-12-06 | Serve the exported demo on Heroku in static mode | The UI and browser receipt engine run on the existing Node.js web dyno | — | Dilshodbek + Codex |
| 2026-12-06 | Phone layout (≤ 760 px): bottom tab bar for the four screens, the card becomes a bottom sheet that starts collapsed so the map shows first, no auto-orbit on phones, touch drawing for the Heat Receipt | Judges can open the app from the QR codes on the slides on their phones | Desktop-only app with a "use a laptop" note | Davlatyor + Claude Code |
| 2026-12-06 | Slides and video are not kept in the repo; README links the live site (GitHub Pages) and the server demo (Heroku) | Team decision before submission: the repo holds code, outputs and docs | Deck PDF in `docs/` | Davlatyor |

## 10. AI assistance log

| When | Part | Tool | Team's own work on it |
|---|---|---|---|
| 2026-12-05 | Idea research, prior-art search, pilot script, this design | Claude Code | Oybek directed the research, chose the idea with the team, reviewed results |
| 2026-12-05 | Pipeline code `src/` (data step, LST, indices, land cover, hotspots, districts, factors, priority), tests, specs | Claude Code | Oybek set the plan, parameters and gates, ran and checked the outputs |
| 2026-12-05 | Natural experiments, validation, receipt reference (`src/receipt.py`), web export | Claude Code | Oybek reviewed the method changes (receipt prices, back-test baselines) and the results |
| 2026-12-05 | Web app `app/` (engine, charts, four screens, copy) and its browser check | Claude Code | Oybek defined the four screens and the demo flow in the plan; team review of the screens pending |
| 2026-12-05 | Benchmark zones script (`src/benchmarks.py`), benchmark test in `src/validate.py`, DESIGN/spec audit, README tables | Claude Code | Oybek asked for model-independent OSM zones; tags and sizes were chosen by Claude from that brief; team review of the zone list pending |
| 2026-12-06 | GitHub Pages workflow (`.github/workflows/pages.yml`) and the deploy | Claude Code | Oybek asked for the deploy and approved publishing the app |
| 2026-12-06 | README prose (sections 1, 2, 6, 7 and summaries), slide deck with speaker notes, app screenshots for the slides (headless Chrome) | Claude Code | Oybek asked for both in a plain human voice, fixed the storyline, and reviews the text and slides before submitting; the team list (three members and roles) was filled in from the team |
| 2026-12-05 | `specs/data_sources.md` inventory and live availability checks (GEE, Planetary Computer, Planet) | Claude Code | Team chooses which sources the pipeline uses |
| 2026-12-06 | Rename to `SYSTEM_DESIGN.md` and link updates across repo | Claude Code | Team asked for the rename |
| 2026-12-06 | Mermaid flowchart of the pipeline and the live receipt in section 2 (replaces the ASCII sketch) | Claude Code | Team asked for a flowchart in the design file |
| 2026-12-06 | `api/` (FastAPI service, Dockerfile), `app/config.js`, `app/server.js`, `tests/test_api.py` + `tests/engine_real.js` (API vs browser engine on real data), `docs/specs/api.md`, roadmap; research report on pipeline improvements (kept outside the repo) | Claude Code | Team asked for an API, a database and a server switch with a GitHub Pages fallback; team deploys it on its own server |
| 2026-12-06 | PostGIS store and schema, OGC API, docker-compose (`api/`), COG + STAC `publish` stage (`src/publish.py`, `tests/test_publish.py`), yearly ingestion (`src/ingest.py`, `src/stac.py` append, `src/config.py` YEARS, `.github/workflows/ingest.yml`, `tests/test_ingest.py`) | Claude Code | Team asked for ingestion, COG, OGC API and PostGIS in the code; team deploys and tests on its server |
| 2026-12-06 | Literature review (4 research agents + report, kept outside the repo; unverified citations flagged there), `src/blur_check.py` + `tests/test_blur_check.py`, section 8 caveats | Claude Code | Team asked to implement the report; the blur model and its PSF widths come from the review and need team review |
| 2026-12-06 | App layout redesign (rail, floating card, Montserrat) in `app/index.html`, `app/style.css`, `app/app.js` | Claude Code | Davlatyor asked for the redesign, chose the layout and theme, reviews the screens |
| 2026-12-06 | MapLibre 3D map layer `app/hp-gl.js`, 3D heat columns in `app/app.js`, vendored MapLibre GL 5.24.1 | Claude Code | Davlatyor chose full 3D MapLibre over the safer options and reviews the screens |
| 2026-12-06 | Section 8 plans for PMTiles app layers and the PlanetScope / high-res checks; test run (49 passed, PostGIS test needs the Docker DB) | Claude Code | Team asked to set up the open items before the 10:00 close |
| 2026-12-06 | `src/planet_check.py` (Planet search, clipped orders, download, analysis), `outputs/planet_check*.csv`, section 6 row; `HP_DB_PORT` in docker-compose; PostGIS test run against the Docker stack (50 passed; use 127.0.0.1, not localhost, in `HP_TEST_DATABASE_URL` on Windows) | Claude Code | Team asked to use PlanetScope for validation and show it to the judges |
| 2026-12-06 | Heroku static server, deployment configuration and sync with the submission branch | Codex | Dilshodbek requested Heroku hosting and asked to deploy the team updates |
| 2026-12-06 | Phone layout and touch behaviour in `app/style.css`, `app/app.js`, `app/hp-gl.js` (two parallel Claude Code sessions) | Claude Code | Davlatyor asked for it so judges can test from the QR codes, and checks it on a phone |
