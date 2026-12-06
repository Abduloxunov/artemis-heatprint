# Data sources: what we have locally and what we can get

Checked live on 2026-12-05 (Earth Engine, Planetary Computer and Planet queried over the Tashkent
bbox 69.13–69.45 E, 41.20–41.40 N). Linked from [SYSTEM_DESIGN.md §3](../SYSTEM_DESIGN.md#3-data).

**Status key:** ✅ on our PC · 🟡 quicklook only on PC (PNG, re-fetch as GeoTIFF for analysis) ·
☁️ available online, not downloaded · ❌ not available here.
**Heat** = use for our HeatPrint (Challenge 3) work. Other tracks are listed so we can borrow.

| # | Source | What it gives | Res. / dates | Where to get it | Status | Use for |
|---|---|---|---|---|---|---|
| **Official challenge packs** |
| 1 | Ch2 New Tashkent pack | 2 × Sentinel-2 L2A 6-band (B2 B3 B4 B8 B11 B12) + SCL, 2023-08-17 & 2025-08-16; OSM roads (14,327) & buildings (70,455); 8 dev + 26 validation points; AOI 69.34–69.62 E | 10 m, EPSG:32642, 115 MB | [Drive](https://drive.google.com/drive/folders/1KKhV4coDRQB4NyWbzpXTvN5AMxkt22zZ) | ✅ `uzspace_ch2_new_tashkent_pack/` (zip downloaded twice, identical) | Ch2; Heat: New Tashkent before/after scenarios, NDVI/NDBI |
| 2 | Ch1 Sardoba flood pack | S1 pre/post VV/VH dB, JRC water, WorldCover 2020, OSM roads, 10 + 36 points | 10 m, 88 MB | [Drive](https://drive.google.com/drive/folders/1-VxpSRYKDTXGnAU1JvUVgoM3QF-6IZ2s) | ☁️ | Ch1 only |
| **Land surface temperature (the core of Heat)** |
| 3 | Landsat 8 C2 L2 (`ST_B10`, SR bands, `QA_PIXEL`) | Surface temperature + optical bands for NDVI/NDBI | 30 m (thermal 100 m), 2013–now; **68 summer scenes < 20 % cloud, latest 2026-08-29** | GEE `LANDSAT/LC08/C02/T1_L2`; Planetary Computer `landsat-c2-l2`; [EarthExplorer](https://earthexplorer.usgs.gov/) | ☁️ (🟡 RGB per year in `data/timeline/`) | **Heat main input**; Ch4 |
| 4 | Landsat 9 C2 L2 | Same as L8, second satellite (8-day combined revisit) | 30 m, 2021–now; **26 summer scenes, latest 2026-08-21** | GEE `LANDSAT/LC09/C02/T1_L2`; PC `landsat-c2-l2` | ☁️ | **Heat main input** |
| 5 | ECOSTRESS L2T LSTE v2 | LST from the Space Station at **varying times of day** (incl. afternoon/evening) | 70 m, 2018–now; **218 scenes 2023–26** | GEE `NASA/ECOSTRESS/L2T_LSTE/V2` | ☁️ | **Heat: independent sensor check, diurnal story** |
| 6 | MODIS MOD11A1 / MYD11A1 | Daily day & night LST | 1 km, 2000–now (92 days in summer 2026) | GEE `MODIS/061/MOD11A1`; PC `modis-11A1-061` | ☁️ | Heat: night heat island, trend context |
| 7 | ERA5-Land hourly | Air temperature, wind, soil moisture (reanalysis) | ~9 km, hourly, 1950–now | GEE `ECMWF/ERA5_LAND/HOURLY` | ☁️ | Heat: show LST ≠ air temp; pick heatwave days |
| **Optical, radar, land cover** |
| 8 | Sentinel-2 L2A | 13 bands + SCL cloud mask | 10/20 m, 2017–now; 47 scenes summer 2026 | GEE `COPERNICUS/S2_SR_HARMONIZED`; PC `sentinel-2-l2a`; [CDSE](https://browser.dataspace.copernicus.eu/) | ✅ 2 dates (pack, east side only) | Heat: fine NDVI/NDBI; Ch2, Ch4 |
| 9 | Sentinel-1 GRD / RTC | Radar VV/VH, through clouds | 10 m, 2014–now; 26 (GEE) / 24 RTC (PC) summer 2026 | GEE `COPERNICUS/S1_GRD`; PC `sentinel-1-rtc` | ☁️ | Ch1, Ch2, Ch4 |
| 10 | IO / Esri 10 m LULC annual v02 | 9 classes (water, trees, crops, built, bare, rangeland…) per year | 10 m, **2017–2023** (7 years) | PC `io-lulc-annual-v02` | 🟡 `data/reference/lulc/` 2017–23 + class shares in `sources.json` | **Heat: which pixels changed class (crop → built)** |
| 11 | ESA WorldCover | 11 classes | 10 m, 2020 & 2021 | GEE `ESA/WorldCover/v200`; PC `esa-worldcover` | ☁️ | Heat factor; all tracks |
| 12 | Dynamic World V1 | Per-scene class probabilities (built, trees, water…) | 10 m, every S2 date 2015–now (44 in summer 2026) | GEE `GOOGLE/DYNAMICWORLD/V1` | 🟡 `data/reference/dynamic_world/` built 2016–2026 | Heat: land cover for 2024–26 (IO LULC stops at 2023); Ch2 |
| 13 | GHSL built surface / height / population | Built-up m² per cell, building height, population | 10 m (2018), 100 m epochs 1975–2030 (12) | GEE `JRC/GHSL/P2023A/GHS_BUILT_S`; [GHSL](https://human-settlement.emergency.copernicus.eu/) | 🟡 `data/reference/ghsl/` 1975–2030 | Heat: density & height factors; Ch2 context |
| 14 | JRC Global Surface Water | Water occurrence %, seasonality | 30 m, 1984–2021 | GEE `JRC/GSW1_4/GlobalSurfaceWater`; PC `jrc-gsw` | 🟡 `data/reference/water/` | Heat: water/river factor; Ch1 |
| 15 | ESA WorldCereal | Temporary crops | 10 m, 2021 | [esa-worldcereal.org](https://esa-worldcereal.org/) | 🟡 `data/reference/worldcereal/` | Ch1 (indicative) |
| 16 | Copernicus DEM GLO-30 | Elevation, slope, aspect | 30 m | GEE `COPERNICUS/DEM/GLO30`; PC `cop-dem-glo-30` | ☁️ | Heat: elevation control; Ch1, Ch4 |
| **People and buildings** |
| 17 | WorldPop R2025A | Population per 100 m cell | 100 m, **2015–2030** | GEE `WorldPop/GP/100m/R2025A/v1/pop` | ☁️ | **Heat: "people affected" in the heat receipt** |
| 18 | Microsoft ML building footprints | Building polygons (undated) | ~1 m polygons | PC `ms-buildings`; [GitHub](https://github.com/microsoft/GlobalMLBuildingFootprints) | ✅ `data/reference/vector/ms_buildings_tashkent.geojsonl.gz` (379,298) | Heat: building density; Ch2 context |
| 19 | Google Open Buildings 2.5D temporal | Yearly building presence/height | 4 m, 2016–2023 | GEE | ❌ no coverage over Tashkent (0 images) | – |
| 20 | Overture Maps | Merged OSM + ML roads, buildings | vector, monthly | [overturemaps.org](https://overturemaps.org/) | ☁️ | backup building layer |
| **Vectors and boundaries** |
| 21 | OpenStreetMap (Geofabrik) | Roads, buildings, parks, water, land use | vector | [Geofabrik](https://download.geofabrik.de/asia/uzbekistan.html) | ✅ `data/reference/vector/` roads (8,673), rail, waterways (2,319), admin boundaries; ✅ Ch2 pack OSM | Heat: road density, parks, water |
| 22 | geoBoundaries / HDX COD-AB | Admin boundaries (districts) | vector | [geoboundaries.org](https://www.geoboundaries.org/), [HDX](https://data.humdata.org/) | 🟡 OSM admin boundaries only | **Heat: district stats. Check all 12 districts incl. Yangihayot (created 2020)** |
| 23 | National Geoportal / Shaffof Qurilish / data.gov.uz | Cadastre, registered construction sites, open stats | vector / tables | [open.ngis.uz](https://open.ngis.uz/), [dshk.shaffofqurilish.uz](https://dshk.shaffofqurilish.uz/), [data.gov.uz](https://data.gov.uz/) | ☁️ (respect terms, no scraping) | Heat: real projects to back-test; Ch2 |
| **Very high resolution (visual checks only)** |
| 24 | **PlanetScope (Planet E&R)** | 4/8-band optical, near-daily. **No thermal band.** | 3 m, 2016–now; **≥250 clear (< 5 % cloud) Jul–Aug scenes per year** over Tashkent (2017, 2020, 2023, 2025, 2026) | Planet API, key in parent project `.env` | ☁️ quota **3,000 km²/month, 0 used**, account to 2028-11-05 | Close-up before/after of a few sites for the video. **Licence: do not publish imagery or commit it; prize use not yet approved by Planet** |
| 25 | Esri World Imagery Wayback | Sub-metre historical basemaps | 0.3–0.5 m, ~2014–now | [Wayback](https://livingatlas.arcgis.com/wayback/) | ☁️ | Visual checks of benchmark zones, back-test sites |
| 26 | KH-9 Hexagon frames | 1970s declassified photos | ~6–9 m | USGS EarthExplorer | ✅ `data/kh9/` | Not needed for the hackathon |

## Platform summary

| Platform | Login | What it is best for here | Checked today |
|---|---|---|---|
| Google Earth Engine | ✅ project `fit-discipline-481012-d3` | Landsat LST stacks, ECOSTRESS, MODIS, ERA5, WorldPop, GHSL, Dynamic World: server-side compositing and export | Works |
| Microsoft Planetary Computer | none for search; free token signing for downloads | Landsat C2 L2, S2, S1 RTC, **IO LULC 2017–23**, WorldCover, Cop DEM, JRC water, MS buildings as cloud GeoTIFFs (no GEE needed → good for the "runs without GEE" rule) | Works |
| Copernicus Data Space (CDSE) | free account | Sentinel-1/2 originals, openEO | not tested |
| Planet | ✅ E&R key | 3 m visuals only | Works, 0 quota used |

## Notes

- Our PC layers in `data/reference/` are **PNG quicklooks**. For analysis, fetch GeoTIFFs from GEE or Planetary Computer on one common grid.
- Reproducibility: judges cannot use our GEE project. Either export the GEE inputs once to files we publish with the outputs, or provide a Planetary Computer path that needs no login.
- Landsat thermal is 100 m resampled to 30 m: small sites (under ~1 ha) are blurred.
- Planet E&R terms forbid sharing imagery with third parties and work with compensation. Keep it out of the repo, slides and public video until Planet confirms in writing.
