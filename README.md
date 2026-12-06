# HeatPrint

> **Uzspace Hackathon 2026, Challenge 3: Urban Heat Islands (Tashkent)**
> Team **Artemis**: Abdulokhunov Davlatyor (lead), Xushnazarov Oybek, Xalimov Muhammadjon, Tolibjonov Dilshodbek

**Live (static site, GitHub Pages):** <https://abduloxunov.github.io/artemis-heatprint/>
**Demo (full version with server):** <https://heatprint-tashkent-33c06e676bc0.herokuapp.com>
The live site works on a laptop and on a phone.

For ten years Tashkent has been running heat experiments on itself. Fields became housing,
empty plots became parks, some land became ponds. Landsat measured each of those places every
summer, before and after. Nobody read the results. We did, and turned them into a heat price
list that a planner can use before anything is built.

![Heat Receipt for a 40 ha housing block on fields in New Tashkent](docs/screenshot_receipt.jpg)

## 1. Team

| Name | Role |
|---|---|
| Abdulokhunov Davlatyor | Team lead. GIS pipelines and data acquisition, PlanetScope validation, repository and live demo deployment |
| Xushnazarov Oybek | Web app and front end, data pipeline |
| Xalimov Muhammadjon | Research and data science |
| Tolibjonov Dilshodbek | UI/UX and front end |

We built HeatPrint together over the 24 hours: we picked the idea as a team, split the work
above, and reviewed the results, the slides and the video together. The benchmark zones in
section 6 come from OpenStreetMap tags and sizes, not from our map, so the test cannot be
tuned to the result.

## 2. Problem and our solution

Tashkent is hot and getting hotter. In July 2026 the air reached 44 °C, and the city keeps
growing, mostly on irrigated fields. A planner who approves a housing block today has no way to
see what it will do to the heat on that site and around it. The new 3-30-300 greenery standard
(Presidential Decree No. 206, 23 Sep 2026) and Yashil Makon's 30 % greening goal both need that
number.

Most heat maps answer "where is it hot?". We answer that too (it is the challenge base layer),
but our real question is different: **how many degrees does a land-use decision cost, and how
far does that heat reach?**

How we get the answer:

- Between 2018 and 2022 thousands of 90 m cells in Tashkent changed land cover. We treat each one
  as a natural experiment and compare it with five "twin" cells that did not change
  (difference-in-differences). Building on fields: **+3.36 °C** (95 % CI 2.75–3.96), measured over
  1,502 ha.
- From all the experiments we build a **heat price list**: built-up +4.06 °C, dry open land
  +2.98, water −2.79, trees −3.35 (per fully converted cell, against irrigated green), plus how
  the warming spreads to neighbours (+1.05 °C next door, about +0.5 at 250 m).
- The **Heat Receipt** in the app uses that list. You draw a site, pick a plan, and get the
  change on site, the warming around it, how many residents live there, and how much tree
  canopy would make the plan heat-neutral. Example: a housing block on 40 ha of New Tashkent
  fields comes out at +2.7 °C on site, 3,443 residents affected, and 45 % canopy to break even.
- Then we test the receipt on real places the model never saw (section 6).

The app has four screens: **Map** (where it is hot, districts, drivers, priorities),
**Time machine** (every summer since 2014 and what the land became), **Heat Receipt** and
**Proof**, on a light 3D map (MapLibre: tilt for buildings and heat columns; it falls back to a
flat Leaflet map without WebGL). It is static: no server, no keys, the numbers are computed in
the browser from the exported coefficients. An optional server mode adds an API and a project
register (section 3). There is no AI agent in the app; we decided against it early.

Who it is for: city planners, the permit authority, and greening programmes that need to
compare plans in degrees, not adjectives.

## 3. Quick start (reproduce our results)

**Requirements:** Python 3.11+, ~1 GB disk, internet (Microsoft Planetary Computer, WorldPop), no accounts or keys.

```bash
git clone https://github.com/Abduloxunov/artemis-heatprint.git
cd artemis-heatprint
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Get the data** (not committed; cached in `data/`, or set `HP_DATA_DIR` to another folder):

```bash
python -m src.fetch        # pinned scenes from config/scenes_pinned.csv, ~550 MB
```

**Run:**

```bash
python -m src.run          # writes everything in outputs/
pytest -q                  # optional checks
```

**Open the prototype:** open `outputs/app/index.html` in a browser (no server needed; only the basemap needs internet).
Opened as a file the map is flat (2D); for the 3D map use the live site or `python -m http.server -d outputs/app`.
The same app is online at <https://abduloxunov.github.io/artemis-heatprint/>.

Expected runtime (clean clone, Windows laptop): install ~5 min, data step ~35 min, run ~6 min.

**Optional server mode** (API + project register; spec in [docs/specs/api.md](docs/specs/api.md)):

```bash
uvicorn api.main:app --port 8000   # app + API at http://localhost:8000, API docs at /docs
```

```bash
docker compose up -d --build       # same with a PostGIS database, on a server
```

Set `HP_DB_PASSWORD` first; if port 5432 is taken on your machine, also set `HP_DB_PORT` (e.g. 55440).

**Yearly update** (new summer scenes; also runs as a GitHub Action every 15 September):

```bash
python -m src.ingest --dry-run     # list new scenes; without --dry-run it appends them, then fetch + run
```

**PlanetScope check** (optional, needs a Planet Education and Research key in `PL_API_KEY`; not
needed to reproduce `outputs/`):

```bash
python -m src.planet_check search && python -m src.planet_check order
python -m src.planet_check download && python -m src.planet_check analyse
```

## 4. Results

| Metric | Value | File |
|---|---|---|
| Landsat summer scenes (Jun–Aug 2014–2026, WRS-2 154/031) | 80 used of 83; 2026-07-20 held out | scenes.csv |
| Persistent hotspots (hot in ≥ 50 % of clear scenes 2022–2026) | 522 patches, 6,134 ha = 9.7 % of the city | hotspots.gpkg |
| Gi* significant hot cells (FDR 0.05) | 23.7 % of 90 m cells | gi_star_cluster.tif |
| Hotspot stability, yearly Jaccard (median) | 0.60 | hotspot_stability.csv |
| Factors: block-CV R², OLS / LightGBM; top factor | 0.51 / 0.75; NDVI | factor_models.csv, factors.csv |
| Priority areas | 158 areas, 3,868 ha, 376,010 residents | priority_areas.gpkg |
| Cropland → built-up 2018–2022 (DiD vs matched stable cropland) | +3.36 °C (95 % CI 2.75–3.96), 1,502 ha | price_list.csv |
| Receipt prices per fully converted 90 m cell (vs irrigated green) | built +4.06, dry open land +2.98, water −2.79, trees −3.35 °C | receipt_prices.csv |
| Spillover to unchanged neighbours | +1.05 °C at 0–90 m, +0.51 at 180–270 m, +0.20 at 450–540 m | spillover.csv |
| Back-test, 463 converted sites the model never saw (RMSE) | HeatPrint 2.14 °C (r 0.46); snapshot model on land cover 3.05; snapshot + NDVI 1.97 (bias −0.48); zero change 4.27 | validation.csv |
| Placebos (should be ≈ 0) | pre-trend +0.44 (−0.16…0.98); fake treatment +0.02 / 0.00 °C | validation.csv |
| Held-out day 2026-07-20 | r = 0.81 with the 2022–2026 anomaly map; hotspot precision 0.70, recall 0.56 (base rate 0.12) | validation.csv |
| OSM benchmark zones (15 hot, 14 cool) | hot +2.96 °C, cool −4.52 °C; 27 of 29 as expected; 97.1 % of hot–cool pairs ordered | validation.csv, benchmark_zones.csv |
| PlanetScope 3 m check, 116 back-test sites (2018 vs 2023) | NDVI fell on 65 % of fields → built-up sites; r = −0.31 with the Landsat warming; 14 % of "built-up" land cover is green at 3 m | planet_check.csv |

Output files are listed in [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md#7-outputs).

In plain words: about a tenth of the city is hot on most clear summer days, Sergeli is the
hottest district (46.1 °C mean summer surface temperature, 26 % of it hotspot), and greenery is
the strongest single driver. Building on fields is the most expensive decision we measured;
water and trees are the cheapest way back.

## 5. Methodology and data sources

Short version. The full reasoning, every parameter and the decision log are in
[docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md).

1. **Land surface temperature.** Landsat 8/9 Collection 2 Level-2 thermal band, summers
   2014–2026, clouds and bad pixels removed with QA_PIXEL and ST_QA. Each scene becomes an
   anomaly (pixel minus that day's city median), so hot and mild summers compare fairly.
2. **Challenge base layers.** Persistent hotspots (≥ mean + 1 SD on at least half of the clear
   days 2022–2026) with Getis-Ord Gi* as a second view; district statistics; factors (NDVI,
   built-up share, albedo, water distance, elevation, population, distance to centre) with
   OLS and LightGBM + SHAP under 2 km block cross-validation; cooling priorities from heat ×
   residents × missing green.
3. **Natural experiments.** A 90 m cell is "treated" when at least half of it went from one land
   class in 2017–18 to another in 2022–23 (IO LULC). Each treated cell gets five matched cells
   that stayed in the original class, with a similar start temperature and distance to the
   centre, at least 600 m from any change. The effect is the change in anomaly from 2014–17 to
   2024–26, treated minus matched. Confidence intervals come from a 2 km block bootstrap.
   An event study and a distance-ring analysis give the timing and the spill-over.
4. **Receipt prices.** Built-up and water prices come straight from the experiments. Trees and
   dry land are too rare as conversions, so their prices use the NDVI effect (−12.9 °C per +1
   NDVI) measured inside unchanged cells. The receipt is just Σ (planned share − current share)
   × price, plus the measured spill-over curve.

Related work: what-if LST simulators already exist (URSUS_LST 2025, a 2025 deep-learning
land-use-plan simulator, a Bucharest urban-heat tool on GitHub). They are trained on snapshots:
one map, one moment. Our contribution is pricing each decision from the city's own before/after
changes and testing those prices on changes the model did not see.

| Data | Source | Date | Licence |
| --- | --- | --- | --- |
| Land surface temperature + reflectance | Landsat 8/9 Collection 2 Level-2 (ST_B10, QA_PIXEL, ST_QA, SR bands), Microsoft Planetary Computer `landsat-c2-l2` | summers (Jun–Aug) 2014–2026, scenes pinned in `config/scenes_pinned.csv` | USGS, public domain |
| Land cover | Impact Observatory / Esri 10 m Annual LULC v02, Planetary Computer `io-lulc-annual-v02` | 2017–2023 | CC BY 4.0 |
| Population | WorldPop Global2 R2025A, 100 m, constrained | 2025 | CC BY 4.0 |
| Elevation | Copernicus DEM GLO-30, Planetary Computer `cop-dem-glo-30` | GLO-30 release | Copernicus DEM licence (free, with attribution) |
| District boundaries | OpenStreetMap admin_level=6 relations (13 districts) → `assets/tashkent_districts.geojson` | retrieved 2026-12-05 | © OpenStreetMap contributors, ODbL 1.0 |
| Benchmark zones | OpenStreetMap polygons (parks, forest, water; industrial, railway, car parks, markets) → `docs/benchmark_zones.geojson` | retrieved 2026-12-05 | © OpenStreetMap contributors, ODbL 1.0 |
| PlanetScope (validation only) | Planet Labs PBC, PlanetScope surface reflectance, harmonised to Sentinel-2, one 187 km² clip | 2018-08-06, 2023-08-28 | Planet Education and Research licence: imagery not redistributed, only derived numbers in `outputs/planet_check*.csv` |
| Basemap (app only) | OpenFreeMap Positron vector tiles (3D map); Esri World Light Gray Canvas (flat map); Esri World Imagery (satellite view) | live tiles | © OpenMapTiles, © OpenStreetMap contributors; Esri terms of use; attribution shown |

## 6. Validation and limitations

We did not want a number that only looks right on the data it came from, so every check below
uses something the prices never saw.

| Check | What we did | Result |
|---|---|---|
| Back-test | 463 real sites that changed in 2017–2023. Prices re-estimated without each site (5 spatial folds, site + 600 m removed), then the site predicted | RMSE 2.14 °C, bias −0.11, r 0.46; sign right on 92 % of sites. Sites ≥ 4 ha: RMSE 1.96, r 0.60 |
| Baselines | Same sites with a land-cover snapshot model (how existing simulators work), a snapshot + NDVI LightGBM, and "nothing changes" | 3.05 (bias −1.54), 1.97 (bias −0.48), 4.27 |
| Placebos | The same DiD where nothing happened: random unchanged fields, random unchanged built-up, and the years before building | +0.02 °C, 0.00 °C, +0.44 °C (CI −0.16…0.98, includes 0) |
| Unseen day | 2026-07-20, a hot day (10th hottest of 80) kept out of every calculation | r = 0.81 with our 2022–2026 map; 70 % of our hotspots were hot that day (random 12 %), we caught 56 % of that day's hotspots |
| Benchmark zones | 29 OpenStreetMap places picked by tag and size only (markets, rail yards, industry; parks, forest, water) | hot +2.96 °C, cool −4.52 °C; 27 of 29 on the expected side; 97.1 % of hot–cool pairs ordered |
| Another satellite | PlanetScope 3 m images of 116 back-test sites, summer 2018 vs 2023, a sensor the model never used | greenness fell on 65 % of fields that became built-up and rose on 13 of 14 built-up sites that became green; its change correlates r = −0.31 with the warming we measured |

Two things we want to be upfront about. First, the snapshot + NDVI model beats us on RMSE
(1.97 vs 2.14). It also under-predicts warming, and it cannot give a causal price, an
uncertainty range or the spill-over, which is what the receipt needs. We show it in the app
anyway. Second, two benchmark zones went the wrong way: a 3 ha forest strip (+1.1 °C) and the
Lake City park (+1.9 °C, a new development). We do not know why yet and have not guessed.

Limitations:

- LST is surface temperature at about 11:00 on clear days. It is not air temperature and not a
  health risk measure.
- WorldPop gives 2.41 M people inside the districts, against an official ~3.1 M. Resident counts
  are relative and probably low.
- IO LULC makes mistakes, and it labels street trees as built-up (PlanetScope shows 14 % of its
  "built-up" is green at 3 m). That is why greenery comes from Landsat NDVI and not from the
  land-cover classes.
- One PlanetScope image per summer cannot tell a harvested field from cleared land, so the
  Planet check confirms the direction of the changes, not every single site.
- Cooling conversions are rare (built-up → trees is about 6 ha), so the tree price comes from
  the NDVI model and is less certain than the built-up price.
- Prices are Tashkent averages for 2017–2023. A single site can differ, and small sites are
  noisier than large ones.
- Cut for time: field visits to check sites, emissivity correction, a MODIS cross-check, and
  scenarios for New Tashkent.
- The phone layout (bottom tabs, bottom sheet, tap to draw a receipt) was added on the last
  morning and is tested less than the laptop view.

Future plans:

1. More phone polish and testing on real devices.
2. The items cut for time above: field visits, emissivity correction, a MODIS cross-check and
   scenarios for New Tashkent.

## 7. AI-assisted components (disclosure)

We used **Claude Code (Anthropic)** as a coding assistant throughout the hackathon. It wrote most
of the code and drafts; we decided what to build and checked what came out.

What Claude Code did:

- prior-art search and the first pilot script for the natural-experiment idea;
- the pipeline in `src/` (data step, LST, indices, land cover, hotspots, districts, factors,
  priorities, natural experiments, validation, web export) and the tests;
- the web app in `app/` (map, time machine, receipt engine, charts, proof screen);
- the OSM benchmark-zone script (`src/benchmarks.py`) and the GitHub Pages workflow;
- the app redesign (icon rail, floating panel, light 3D MapLibre map in `app/hp-gl.js`);
- the optional server (`api/`: REST + OGC API, PostGIS, Docker), the COG + STAC outputs, the
  yearly ingestion workflow and the PlanetScope check (`src/planet_check.py`);
- first drafts of `docs/SYSTEM_DESIGN.md`, `docs/specs/`, this README's wording and the slide deck,
  plus the app screenshots for the slides.

What we did ourselves: chose the idea after rejecting several more generic ones, set the plan,
parameters and checkpoints, ran the pipeline and read every result, reviewed the method
changes (including the stronger baseline), asked for the model-independent OSM check and the
PlanetScope check, defined the four screens, the app layout and theme and the demo flow, and reviewed
the README, slides and video. We own the results, including the parts that did not go our way.

There is no AI model inside the product. The app runs measured coefficients in the browser.
A dated log of AI-assisted work is in [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md), section 10.

## Repository layout

```
README.md                     how to run + results (this file)
CLAUDE.md                     working rules for AI-assisted edits
requirements.txt              Python dependencies
docs/SYSTEM_DESIGN.md         single source of truth: architecture, decisions, parameters
docs/specs/                   module specs (mandatory layers, natural experiments, receipt engine,
                              web data contract, data sources, API)
docs/benchmark_zones.geojson  OSM hot/cool benchmark zones (python -m src.benchmarks)
docs/screenshot_receipt.jpg   the screenshot at the top of this file
assets/                       tashkent_districts.geojson (13 districts, OSM)
config/scenes_pinned.csv      the Landsat scenes the data step downloads
src/fetch.py                  data step (python -m src.fetch)
src/run.py                    pipeline (python -m src.run): lst, indices, landcover, hotspots,
                              districts, factors, priority, experiments, validate, export_web, publish
src/publish.py                Cloud-Optimized GeoTIFFs + STAC catalog (last stage of src.run)
src/blur_check.py             how much of the spillover thermal blur alone could produce (web stage)
src/ingest.py                 yearly ingestion: appends new scenes to config/scenes_pinned.csv
src/planet_check.py           PlanetScope 3 m check of the back-test sites (optional; needs a Planet key; derived numbers only)
src/benchmarks.py             rebuilds the benchmark zones from OSM (not needed to reproduce)
app/                          static web app source (copied to outputs/app/ by the web stage);
                              hp-gl.js = 3D MapLibre map, vendor/ = Leaflet + MapLibre,
                              config.js = server switch (off), server.js = project register panel
api/                          optional server: REST + OGC API, project database (SQLite or PostGIS,
                              api/db/schema.sql), Dockerfile
docker-compose.yml            PostGIS + API on a server
tests/                        pytest checks (python -m pytest -q)
outputs/                      deliverables (committed), incl. outputs/app/index.html, outputs/stac/
.github/workflows/pages.yml   publishes outputs/app/ to GitHub Pages
.github/workflows/ingest.yml  yearly ingestion, opens a pull request with the new results
data/                         input data (NOT committed; see Quick start)
```
