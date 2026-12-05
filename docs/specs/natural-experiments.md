# Natural experiments (heat price list, spillover, event study)

Code: `src/experiments.py`; validation in `src/validate.py`. Parameters: `src/config.py`.

## Data on the 90 m grid
- Anomaly per scene (LST − city median), averaged per cell over summers 2014–2017 (A0, "before")
  and 2024–2026 (A1, "after"); a cell needs ≥ 3 clear scenes in each period. ΔA = A1 − A0.
- IO LULC 10 m pixels are **stable** when 2017 = 2018 and 2022 = 2023. T[o, d] = share of the
  cell's pixels that were stable o before and stable d after. A cell counts as changed when
  ≥ 25 % of it converted or ≥ 50 % of its pixels are unstable.

## Difference-in-differences per transition
- Treated for o → d: T[o, d] ≥ 0.5 (the conversion happened between 2018 and 2022).
- Control pool: T[o, o] ≥ 0.9 and ≥ 600 m from any changed cell (outside the measured
  spillover, so controls are not warmed by the projects).
- Matching: 5 nearest controls on A0 and distance to the centre, both standardised (with
  replacement). Effect of a treated cell = ΔA − mean ΔA of its controls.
- Reported: mean effect, 95 % CI from 1,000 bootstrap resamples of 2 km blocks, the naive
  difference against all stable cells of the origin class, mean converted share, and the price per
  full cell (= effect / mean converted share). Transitions need ≥ 20 treated cells.

## Event study
Conversion year = first year 2018–2023 in which the destination class covers ≥ 50 % of the
cell. For each summer 2014–2026: yearly anomaly of treated cells minus their matched controls,
averaged by event year (summer − conversion year), keeping event years with ≥ 20 cells.

## Spillover
Unchanged cells (one class ≥ 90 % stable, < 5 % converted), grouped by distance to the nearest
new built-up cell (≥ 50 % converted to built) in bands 0–90 … 720–900 m. Each band is compared
with matched unchanged cells of the same class ≥ 1 km from new built-up land and ≥ 600 m from
any change. 300 block-bootstrap resamples give the CI.

## Receipt prices
Five receipt classes. IO LULC → receipt: crops → irrigated green, grass (rangeland) and bare →
dry open land, built, trees, water. Prices per full cell relative to irrigated green:
- built, water: per-full-cell DiD of cropland → built / water; draws = bootstrap means / share;
- trees, dry open land: η × (typical NDVI of the class − typical NDVI of irrigated green).
  η = slope of ΔA on ΔNDVI (summer NDVI 2024–26 − 2014–17) in cells that are ≥ 90 % stable and
  < 5 % converted, with A0 and distance to the centre as controls. Typical NDVI = median 2022–26
  NDVI of cells ≥ 90 % covered by that class (trees fall back to 0.6 if < 20 such cells).
- Cropland → dry open land is also measured directly (+4.2 °C per treated cell); it is higher
  than the NDVI-based price, likely because part of that land was a building site by 2024–26.

## Placebos
- Pre-trend: cropland → built cells whose buildings first appear in 2021–2023, with 2014–15 as
  "before" and 2016–17 as "after" (≥ 4 years before the buildings).
- Fake treatment: 1,000 random far, stable cropland (and built-up) cells treated as converted.
- Consistency: η from unchanged cells vs the slope of converted cells' residuals on extra greening.

## Back-test
Sites = 8-connected patches of treated cells (any transition), majority transition per site.
Folds: 5 groups of 2 km blocks. For each fold the test sites and every cell within 600 m of them
are removed, prices and η are re-estimated, and each test site is predicted as the mean over
its cells of Σ_r p_r ΔS_r + η × (ΔNDVI − Σ_r ΔS_r × NDVI_r), i.e. class prices plus the greening
beyond what the class change implies (the receipt's canopy input; here the greenery actually built). Observed = site mean of the cell DiD effects. Baselines: zero
change; class prices alone; a snapshot LightGBM trained on the training cells' 2024–26 anomaly
from 2023 class shares and distance to the centre, predicting f(shares 2023) − f(shares 2017)
(how existing what-if simulators work); and the same with summer NDVI as an extra input.
Metrics: RMSE, MAE, bias, Pearson r, share with the right sign (cell-weighted).
