# system design — single source of truth

Every change to system behaviour, data, parameters or outputs updates this file and its
Decision log in the same commit. README.md explains how to run; this file explains what
the system is and why. Move sections longer than roughly one screen into docs/specs/
and retain a summary and link here.

Last updated: 2026-12-05 by Oybek (drafted with Claude Code).

**Status: chosen design + one pilot result.** The team chose HeatPrint on 2026-12-05.
Only the pilot in section 4 has been run; every other result below is a plan, not a finding.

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

```
STAC (Planetary Computer) -> LST stack + QA mask -> per-scene anomaly -> summer composites
land cover (IO LULC, Sentinel-2 NDVI) -> stable transitions 2017->2023
            \___________________ 90 m analysis grid ___________________/
                                   |
          mandatory layers (hotspots, districts, factors, persistence) -> outputs/
          natural-experiment engine (DiD, event study, spillover) -> price list + validation
                                   |
              static web app: map + time machine + Heat Receipt + proof view
```

- No server: the receipt engine runs in the browser from exported coefficients and grids,
  so the live demo cannot fail on a backend. No AI agent (team decision).

## 3. Data

All sources are free, no login, read through the Planetary Computer STAC API (verified 2026-12-05).

| Layer | Source | Notes |
|---|---|---|
| LST | Landsat 8/9 C2 L2 `lwir11` (ST_B10), `qa_pixel`, WRS-2 154/031 | °C = DN×0.00341802+149.0−273.15; overpass ~11:04 local; filter items without `lwir11` (L2SR) |
| ST intermediates | `trad`,`urad`,`drad`,`atran`,`emis` | scales 0.001 / 0.0001; L9 B10 K1 799.0284, K2 1329.2405 (stretch: emissivity fix) |
| Land cover | IO LULC annual v02, 10 m | only 2017–2023; labels urban trees as built |
| Canopy change | Sentinel-2 L2A NDVI, 10 m | available from 2017; needed for in-city tree loss |
| Districts | OSM admin_level=6 (12 districts + Yangi Toshkent) | geoBoundaries lacks Yangihayot |
| Population | WorldPop 100 m (to verify) | residents affected on the receipt |

Scenes: summers (Jun–Aug) 2014–2026, scene cloud <10 %. The 2026-07-20 L9 scene (day after
the 44.3 °C heatwave) is held out for validation. Areas/lengths: EPSG:32642.

## 4. Method

1. LST per scene, QA_PIXEL bits 0–5 masked; anomaly = LST − scene median (removes weather
   and sensor differences); composites need ≥3 valid observations per cell.
2. Mandatory layers: hotspot rule (anomaly percentile + Getis-Ord Gi*), persistence share,
   district mean/median/p90, hotspot area and share, ≥3 factors (NDVI, built, water, density).
3. Transitions: cells whose class was stable 2017=2018 before and 2022=2023 after.
4. Effect: ΔLST (2024–26 minus 2014–17 anomaly) of changed cells minus that of matched
   unchanged cells of the same origin class (difference-in-differences).
5. Event study with annual composites around the conversion year (pre-trend check).
6. Spillover: ΔLST of unchanged cells by distance to converted sites.
7. Context model: gradient boosting trained on before→after changes; compared with a
   snapshot (cross-sectional) model, which is how existing what-if simulators work.

**Pilot (run 2026-12-05, `src/pilot_natural_experiments.py`, 90 m grid, 10+10 scenes):**

| Result | Value |
|---|---|
| Cropland → built, 2017–2023 | ~2,000 ha (rangeland → built 328 ha, bare → built 34 ha) |
| Cropland → built vs stable cropland | ≈ +2.2 °C (1,814 cells, se ≈ 0.07) |
| Rangeland → built vs stable rangeland | ≈ +0.8 °C |
| Bare → built | ≈ 0 °C (only 16 cells) |
| Unchanged neighbours at ~100 / 200 / 300 m | +0.5 / +0.3 / +0.2 °C; ≈ 0 beyond 500 m |
| Placebo: stable built cells | −0.16 °C (62,511 cells) |

Preliminary: no matching or event study yet; the first ~100 m partly reflects thermal
sensor blur (~100 m native resolution).

## 5. Parameters

| Setting | Value / status | Where |
|---|---|---|
| Analysis grid | 90 m, EPSG:32642, bbox 69.10–69.50 E, 41.18–41.42 N | pilot script |
| Before / after periods | summers 2014–2017 / 2024–2026 | pilot script |
| Transition threshold | ≥50 % of cell converted; stable control ≥90 % | pilot script |
| Hotspot threshold / persistence | pending development analysis | — |
| Matching variables, model features | pending | — |

## 6. Validation

- Reproduce USGS ST from radiance intermediates (code check for the emissivity fix).
- Benchmark zones: hot (Sergeli, Bektemir, Yashnabad industry, airport) vs cool
  (Botanical Garden, Navoi Park, Yangi O'zbekiston Park, rivers).
- Placebo on unchanged cells; pre-trend in the event study.
- Back-test: hold out whole changed sites (spatial blocks), predict ΔLST, report
  RMSE/MAE/bias vs the snapshot-model baseline.
- Unseen 2026-07-20 heatwave scene; MODIS cross-check (not ground truth).

## 7. Outputs

| File | Content |
|---|---|
| outputs/lst_summer_<year>.tif | LST °C composites, QA-masked |
| outputs/hotspots.gpkg | hotspots with rule, persistence, observation counts |
| outputs/district_stats.csv | mean/median/p90, hotspot area and share per district |
| outputs/price_list.csv | °C per transition ± CI, n cells |
| outputs/spillover.csv | ΔLST by distance |
| outputs/validation.csv | placebo, back-test, held-out scene metrics |
| outputs/app/ | static web app (map, time machine, Heat Receipt, proof) |

## 8. Limitations and scope decisions

- LST is surface temperature at ~11:00, not air temperature or health risk.
- IO LULC errors; in-city tree loss is invisible to it (use Sentinel-2 NDVI).
- Few cooling transitions (built → trees ≈ 6 ha); park effect relies on NDVI and the
  Yangi O'zbekiston Park case (104 ha, opened 2021) — wider uncertainty.
- Novelty claim is the validated causal method, not "a simulator": what-if LST simulators
  already exist (URSUS_LST 2025, a 2025 DNN land-use-plan simulator, a Bucharest GitHub tool),
  all trained on snapshots. Cite them in README related work.
- Stretch (cut first): emissivity correction, "is 30 % canopy enough for Tashkent?",
  New Tashkent scenarios.

## 9. Decision log

| When | Decision | Why | Rejected alternatives | Who |
|---|---|---|---|---|
| 2026-12-05 | Adopt HeatPrint (natural-experiment heat price list + Heat Receipt + back-test) | Answers a question other teams do not; pilot shows a clear signal; strong validation story | CoolTash proposal (map + priorities + AI agent), decision panel, generic ML/SHAP map | Team; drafted by Oybek with Claude Code |
| 2026-12-05 | No AI agent; static, serverless app | Reliable live demo, evidence over chat | LangGraph agent service | Team |

## 10. AI assistance log

| When | Part | Tool | Team's own work on it |
|---|---|---|---|
| 2026-12-05 | Idea research, prior-art search, pilot script, this design | Claude Code | Oybek directed the research, chose the idea with the team, reviewed results |
| 2026-12-05 | Mentor question draft in docs/mentor_notes.md; no answers or method changes | Codex | Dilshodbek requested preparation; team review and mentor discussion pending |
