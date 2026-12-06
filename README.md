# <Project name>

> **Uzspace Hackathon 2026 — Challenge <N>: <challenge name>**
> Team: <team name>

<!--
Rules for this file (delete this comment before submitting):
- The Challenge Book requires README.md to be "independently prepared by the team".
  Write the prose yourselves; headings below are just the 7 required items + run steps.
- A judge must be able to go from a fresh clone to our outputs/ using ONLY this file.
  Test that on a clean machine/venv before the deadline.
- Design reasoning lives in docs/SYSTEM_DESIGN.md. Keep this file about what, how to run, results.
-->

## 1. Team

| Name | Role |
|---|---|
| | |

## 2. Problem and our solution

<!-- 3–5 sentences: who the user is, what they get, one screenshot. -->

## 3. Quick start (reproduce our results)

**Requirements:** Python 3.11+, ~1 GB disk, internet (Microsoft Planetary Computer, WorldPop), no accounts or keys.

```bash
git clone https://github.com/Abduloxunov/gis-hackathon.git
cd gis-hackathon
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

Expected runtime (clean clone, Windows laptop): install ~5 min, data step ~35 min, run ~6 min.

## 4. Results

<!-- The required numbers as a table, copied from outputs/summary_metrics.csv. -->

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

Output files are listed in [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md#7-outputs).

## 5. Methodology and data sources

Short summary here; full reasoning, parameters and decision log in [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md).

| Data | Source | Date | Licence |
| --- | --- | --- | --- |
| Land surface temperature + reflectance | Landsat 8/9 Collection 2 Level-2 (ST_B10, QA_PIXEL, ST_QA, SR bands), Microsoft Planetary Computer `landsat-c2-l2` | summers (Jun–Aug) 2014–2026, scenes pinned in `config/scenes_pinned.csv` | USGS, public domain |
| Land cover | Impact Observatory / Esri 10 m Annual LULC v02, Planetary Computer `io-lulc-annual-v02` | 2017–2023 | CC BY 4.0 |
| Population | WorldPop Global2 R2025A, 100 m, constrained | 2025 | CC BY 4.0 |
| Elevation | Copernicus DEM GLO-30, Planetary Computer `cop-dem-glo-30` | GLO-30 release | Copernicus DEM licence (free, with attribution) |
| District boundaries | OpenStreetMap admin_level=6 relations (13 districts) → `assets/tashkent_districts.geojson` | retrieved 2026-12-05 | © OpenStreetMap contributors, ODbL 1.0 |
| Benchmark zones | OpenStreetMap polygons (parks, forest, water; industrial, railway, car parks, markets) → `docs/benchmark_zones.geojson` | retrieved 2026-12-05 | © OpenStreetMap contributors, ODbL 1.0 |
| Basemap (app only) | Esri World Light Gray Canvas, World Imagery | live tiles | Esri terms of use, attribution shown |

## 6. Validation and limitations

<!-- Sample-check table, what goes wrong and why, what is "indicative". -->

## 7. AI-assisted components (disclosure)

<!-- Which parts used AI tools, for what, and what the team did itself. Required by the rules. -->

## Repository layout

```
README.md                     how to run + results (this file)
CLAUDE.md                     working rules for AI-assisted edits
requirements.txt              Python dependencies
docs/SYSTEM_DESIGN.md         single source of truth: architecture, decisions, parameters
docs/specs/                   module specs (build plan, mandatory layers, natural experiments,
                              receipt engine, web data contract, data sources)
docs/benchmark_zones.geojson  OSM hot/cool benchmark zones (python -m src.benchmarks)
assets/                       tashkent_districts.geojson (13 districts, OSM)
config/scenes_pinned.csv      the Landsat scenes the data step downloads
src/fetch.py                  data step (python -m src.fetch)
src/run.py                    pipeline (python -m src.run): lst, indices, landcover, hotspots,
                              districts, factors, priority, experiments, validate, export_web
src/benchmarks.py             rebuilds the benchmark zones from OSM (not needed to reproduce)
src/pilot_natural_experiments.py  first pilot, kept for the record
app/                          static web app source (copied to outputs/app/ by the web stage)
tests/                        pytest checks (python -m pytest -q)
outputs/                      deliverables (committed), incl. outputs/app/index.html
data/                         input data (NOT committed; see Quick start)
```
