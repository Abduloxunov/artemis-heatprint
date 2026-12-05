# HeatPrint — mentor discussion notes

Date: 2026-12-05
Prepared for: Konstantin Kan
Team contact: Dilshodbek Tolibjonov — AI Engineer, scientific evidence and communication
Status: Questions prepared. Discussion and mentor approval are pending.

## Introduction

We are working on Challenge 3: Urban Heat Islands in Tashkent. HeatPrint compares summer land surface temperature before and after land-cover changes, using unchanged areas as controls. We want to estimate temperature differences by transition type and test predictions on held-out changed sites. Our pilot is preliminary: matching and event-study checks are not yet complete. Which claims and validation checks are defensible within this hackathon?

Design reference: https://github.com/Abduloxunov/gis-hackathon/blob/main/docs/DESIGN.md

## Priority questions

### 1. Scene normalisation

We subtract each Landsat scene's median LST over a fixed study area. Does this adequately reduce scene-wide weather differences? Which spatially varying weather, irrigation, seasonal or sensor effects remain? Should we also test a stable reference area and report absolute LST?

Mentor answer: Pending discussion.

### 2. Analysis scale

Our analysis uses 90 m cells; thermal measurements have a coarser native resolution than the delivered 30 m grid. Is 90 m defensible? Should we check larger cells and require a minimum changed-site size?

Mentor answer: Pending discussion.

### 3. Controls and difference-in-differences

We plan to compare changed cells with unchanged cells of the same original land-cover class. Which pre-change variables should we match on? How far from changed sites should controls be? What minimum pre-trend and placebo checks are needed before interpreting differences as causal effects?

Mentor answer: Pending discussion.

### 4. Spillover versus sensor mixing

How can we distinguish physical neighbourhood warming from thermal sensor blur, mixed pixels and nearby simultaneous changes? Should the first distance band be excluded from physical spillover claims? Which distance-band sensitivity check is feasible today?

Mentor answer: Pending discussion.

### 5. Hotspot definition

For the mandatory hotspot layer, should we use an anomaly percentile, Getis-Ord Gi*, or both with different labels? How should we choose the spatial neighbourhood, handle multiple testing and define persistence?

Mentor answer: Pending discussion.

## If time permits

- Validation: are whole-site holdouts, spatial separation, a baseline and MAE/RMSE/bias sufficient? How should uncertainty account for correlated neighbouring cells?
- Scenario detail: our pilot uses a broad built class. Can residential, industrial and parking scenarios be distinguished without separate training evidence?
- Cooling: can canopy needed for a heat-neutral scenario be estimated with available evidence, or should this remain unavailable until validated?
- Wording: should preliminary results be called observed differences, estimated effects or causal effects? What evidence would justify stronger wording?

## Discussion record

Actual time and timezone: Pending
Mentor: Pending
Recorded by: Pending
Notes checked with mentor: No

| Topic | Recommendation (label paraphrases) | Agreed action | Owner | Status |
|---|---|---|---|---|
| Normalisation | Pending | Pending | Unassigned | Awaiting discussion |
| Scale | Pending | Pending | Unassigned | Awaiting discussion |
| Controls | Pending | Pending | Unassigned | Awaiting discussion |
| Spillover | Pending | Pending | Unassigned | Awaiting discussion |
| Hotspots | Pending | Pending | Unassigned | Awaiting discussion |

## Developer handoff

Separate mentor recommendations from accepted team decisions. Accepted changes to methodology, parameters or outputs must update DESIGN.md and its decision log. This question sheet does not change the chosen method.

Request each result with its value, unit, sample size, period, method, validation status, uncertainty and source output path. Keep pilot values separate from validated final results.

## AI assistance

Codex drafted these questions from the team's task brief and existing DESIGN.md. No mentor answers were generated. Dilshodbek will conduct the discussion, record actual answers and review the claims. Record this assistance in DESIGN.md section 10 when integrating this document.
