# Heat Receipt engine

The user draws a polygon (a planned project) and picks a scenario. The app returns a receipt.
Everything runs in the browser from `HP.grid` and `HP.model` (see `web-data-contract.md`).
`src/receipt.py` is the Python reference; `tests/test_receipt.py` fixes cases the JS must
reproduce to 0.01 °C.

## Classes
Five receipt classes: `built` (buildings, paving), `trees` (canopy), `irrigated` (irrigated
green: fields, lawns), `dry` (dry open land: bare soil, dry grass), `water`.
Current shares per cell come from IO LULC 2023: crops → irrigated, grass + bare → dry.

## Inputs
- Polygon → the set P of 90 m cells whose centre falls inside (at least one cell).
- Current shares f_ik per cell, scenario shares g_k (a preset or sliders; they sum to 1).

## Lines of the receipt
1. **On-site change (°C)**, per cell i in P: `Δ_i = Σ_k p_k (g_k − f_ik)`, p = price per full
   cell relative to irrigated green (`HP.model.price`). Shown: mean Δ over P with a 90 %
   interval from the 200 draws (`HP.model.priceDraws`).
2. **Neighbours (°C at ~100 / ~200 / ~300 m)**: for each cell j outside P, d_j = distance from
   its centre to the nearest centre in P. `Δ_j = s(d_j) × mean(Δ_P) / s_ref`, where s is the
   measured spillover curve (`HP.model.spill`: band edges and °C per band, a step function
   over (lo, hi], 0 beyond the last band) and s_ref the cropland → built effect that produced it. Reported:
   mean Δ_j for d in (0,135], (135,225], (225,315] m, and the area with Δ_j ≥ 0.1 °C.
3. **Residents affected**: residents in P plus residents of neighbour cells with Δ_j ≥ 0.1 °C.
4. **Heat-neutral canopy**: the smallest canopy share t that makes mean Δ_P ≤ 0 when t of the
   scenario's non-tree share is turned into trees proportionally:
   `g'(t) = (1 − t) g + t·e_trees`, so `Δ(t) = Δ(0) + t·Σ_i (p_trees − Σ_k p_k g_k)/|P|`.
   If no t ≤ 1 works, the receipt says so. Trees ≈ t × area / 50 m² (one mature crown).
5. **Confidence**: interval from the draws; a note when a price comes from the NDVI model
   (trees, dry) rather than a measured experiment (`HP.model.priceSource`).

## Presets (initial)
| id | label | g |
|---|---|---|
| housing | Housing block on former fields | built 0.75, irrigated 0.15, trees 0.10 |
| dense | Dense housing or paving, no greenery | built 1.0 |
| park | Park with lawns and trees | trees 0.5, irrigated 0.45, water 0.05 |
| abandon | Field left unirrigated | dry 1.0 |
| green_built | Housing with 30 % canopy | built 0.6, trees 0.3, irrigated 0.1 |

## Speed
Neighbour distances depend only on the site, not on the plan, so `engine.js` computes them once
per site (each site cell stamps a disk of the last band radius; cost = cells × disk) and caches
them; moving a slider only rescales by the new on-site change. A 4,000-cell site of any shape
updates in about 10 ms.
