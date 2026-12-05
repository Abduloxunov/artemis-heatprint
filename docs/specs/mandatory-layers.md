# Mandatory layers (Challenge 3 items 1–9)

Code: `src/lst.py`, `src/indices.py`, `src/landcover.py`, `src/hotspots.py`,
`src/districts.py`, `src/factors.py`, `src/priority.py`. Parameters: `src/config.py`.

## LST (item 2)
- °C = ST_B10 × 0.00341802 + 149.0 − 273.15 (USGS Collection 2 Level-2 scaling).
- Masked: QA_PIXEL bits 0–5 (fill, dilated cloud, cirrus, cloud, cloud shadow, snow),
  ST = 0, ST_QA nodata or uncertainty > 5 K.
- A scene is used when ≥ 60 % of the pixels inside the districts are clear.
- Anomaly per scene = LST − median LST of the clear city pixels in that scene. Means of
  anomalies compare places across dates without weather and sensor effects.
- Composites: per summer, the mean of clear observations (30 m).

## Hotspots (item 3) and stability (item 9)
- Scene rule: LST ≥ μ + 1σ, where μ and σ are the mean and SD of the clear city pixels of that
  scene (the mean–standard-deviation method common in urban heat island studies).
- Persistence = share of a pixel's clear scenes 2022–2026 in which it was hot. A pixel is a
  **persistent hotspot** when persistence ≥ 0.5 and it has ≥ 10 clear scenes; connected
  patches (8-neighbour) smaller than 3 pixels (0.27 ha) are dropped.
- Getis-Ord Gi* on the 90 m mean anomaly: binary 3 × 3 queen weights including the cell,
  analytical z, two-sided p, Benjamini–Hochberg FDR 0.05 → significant hot and cool clusters.
  Each hotspot polygon carries the share of its area inside a significant hot cluster.
- Stability across years: for each summer 2014–2026 the yearly mean anomaly (90 m) is
  thresholded with the same μ + 1σ rule. `hotspot_stability.csv` gives the hotspot area, the
  Jaccard overlap with the persistent hotspots and with the previous summer; `hotspot_years.tif`
  counts the summers each cell was hot.

## Districts (item 4)
Per district and for the whole city: LST mean, median and 90th percentile (mean of the
2024–2026 summer composites), mean anomaly, persistent hotspot area (ha) and share (%),
residents and residents in hotspots (WorldPop 2025), NDVI, tree and built-up shares 2023,
built-up area added 2017–2023. `district_trend.csv` has the anomaly per district and summer.

## Factors and relationships (items 5, 6)
Unit: 90 m cells inside the districts. Target: mean anomaly 2022–2026. Factors: NDVI,
built-up share, albedo, distance to open water, elevation, residents per ha, distance to the
centre. Reported per factor: Spearman ρ; OLS slope per SD and per natural unit with a 95 %
interval from a 2 km block bootstrap (1,000 draws); VIF; mean |TreeSHAP| from LightGBM with
the direction of the effect. Both models are scored with 5-fold spatial-block CV (R², RMSE).

## Priority areas (item 7)
Ranks (0–1) within the city: heat (mean anomaly), people (residents; < 5 per cell → 0),
green deficit (1 − NDVI rank). Score = geometric mean, so a cell must score on all three.
Priority cells: inhabited cells (≥ 5 residents) in the top 10 % of scores among inhabited
cells that are also in the hottest quarter (heat rank ≥ 0.75); patches of ≥ 3 cells (2.4 ha) are ranked by person-degrees = Σ residents × anomaly.
Each area lists residents, anomaly, NDVI, plantable share (bare + grass + crops) and the
share inside persistent hotspots.
