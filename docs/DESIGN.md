# System design — single source of truth

Every change to system behaviour, data, parameters or outputs updates this file and its
Decision log in the same commit. README.md explains how to run; this file explains what
the system is and why. Move sections longer than roughly one screen into docs/specs/
and retain a summary and link here.

Last updated: 2026-12-05 by Codex at Dilshodbek's request.

**Status: design proposal, not implemented.** The repository currently contains scaffolding.
CoolTash is a working name from the team's ChatGPT discussion. Team name, role assignments,
challenge requirements, data access and final implementation choices need team confirmation.
No results, runtime, accuracy or cooling benefits have been demonstrated.

## 1. Goal and user

- Proposed track: Uzspace Hackathon 2026, Challenge 3 — Urban Heat Islands (Tashkent).
  Verify the official brief before treating any requirement or deadline as confirmed.
- User: a municipal planner deciding where to investigate and prioritize cooling measures.
- Questions: where is it hot, where is it repeatedly hot, what features are associated
  with heat, which areas deserve attention, and which interventions could be suitable?
- Core completion: reproducible LST maps, district summaries, persistent hotspots,
  transparent priority scores, validation evidence and an interactive map.
- Extension: a tool-calling assistant explains these outputs and proposes interventions.
  Exact mandatory submission files must be reconciled with the official brief.

## 2. Architecture

Planned flow; module names are responsibilities, not existing files:

```
data/ -> quality checks -> satellite + GIS processing -> validated outputs/
                                                        |-> map/dashboard
                                                        |-> analytical tools -> AI agent
```

- Remote sensing: LST, quality masks, vegetation/built-up indicators, repeated hotspots.
- GIS: boundaries, contextual layers, spatial joins, district summaries and validation.
- UI: date/layer selection, district comparison, evidence inspection and downloads.
- Agent: optional LangGraph service calling shared analytical functions.
- Candidate division: remote sensing/ML; GIS/validation; frontend; Dilshodbek on agent/backend.
  These roles are proposed, not assigned. Runtime/backend hosting remains undecided;
  a static map can be hosted separately from an agent service.

## 3. Data

Candidate sources only; record exact product, dates, access steps, resolution and licence
before use. Download instructions belong in the team-written README.

| Layer | Candidate source | Purpose / checks |
|---|---|---|
| Thermal observations | Landsat surface-temperature product | LST; verify scale, units, QA and valid coverage |
| Vegetation / built-up indicators | Compatible multispectral imagery | Document index definitions and date alignment |
| Districts / buildings / roads / parks / facilities | OpenStreetMap or verified official layers | Verify completeness, dates and all 12 proposed districts |
| Land cover | ESA WorldCover, if suitable | Check year, classes and alignment |
| Comparison temperature | MODIS, if suitable | Compare at compatible time and spatial support |

Aim for 6–8 usable summer dates only if coverage permits; do not count cloudy gaps as cool.
The claim that a supplied boundary omits Yangihayot is unverified.
Areas/lengths: EPSG:32642. Latitude/longitude exports: EPSG:4326.
Never commit input packs, downloaded data or Planet imagery; respect source licences.

## 4. Method

1. Confirm the challenge, AOI, dates and acceptance criteria with the team.
2. Check products, quality masks, CRS, alignment and missing observations.
3. Derive LST in degrees Celsius and contextual indicators using documented conversions.
4. Summarize valid pixels by district; define hotspots and persistence explicitly,
   including a minimum valid-observation requirement.
5. Relate heat to vegetation and urban features. Associations do not establish causation.
   Add temperature regression only after a useful baseline and spatial evaluation exist.
6. Rank candidate areas using documented heat, exposure and vulnerability components.
7. Present source dates, coverage and limitations alongside each map/statistic.
8. Add grounded intervention recommendations only after the core pipeline is validated.

## 5. Parameters

Every threshold and setting must have a rationale and implementation location.
Tune on development data only; never on the held-out validation set.

| Setting | Proposal / status |
|---|---|
| Summer dates and AOI | Pending coverage and boundary checks |
| Hotspot threshold / persistence | Pending development analysis; no arbitrary final values |
| Spatial aggregation and resampling | Pending product resolution and intended metric |
| Priority components / weights | Pending team rationale; expose sensitivity |
| ML features / split / baseline | Pending data; spatial separation required |
| Agent model / provider / limits | Pending team choice; keep secrets outside Git |

## 6. Validation

- Reserve a scene/date before tuning; where feasible also separate geographic evaluation.
- Check qualitative contrasts such as parks and industrial areas without treating
  selected examples as proof of city-wide accuracy.
- If using MODIS, account for resolution, acquisition time and valid coverage;
  cross-sensor agreement is not ground truth.
- For regression, report baseline comparison, MAE/RMSE, split design and sample counts.
  Avoid features that directly leak the target and random nearby-pixel leakage.
- Inspect boundaries, joins, units, nodata handling and stable hotspot denominators.
- Test agent answers against underlying tool outputs, including unavailable evidence.
- Before submission, reproduce outputs from a fresh environment using README alone.

## 7. Outputs

Proposed contracts only; no listed deliverable exists yet. Finalize against the brief.

| Proposed file | Content | CRS |
|---|---|---|
| outputs/lst_<date>.tif | LST with nodata and source-date metadata | Document chosen grid |
| outputs/district_stats.csv | District/date metrics and valid coverage | N/A |
| outputs/hotspots.gpkg | Repeated hotspot areas and observation counts | EPSG:32642 |
| outputs/priority_zones.gpkg | Candidate zones, score components and reasons | EPSG:32642 |
| outputs/summary_metrics.csv | Verified headline metrics | N/A |
| outputs/validation.csv | Checks, sample counts and measured results | N/A |
| outputs/map.html | Interactive evidence view, if static delivery is selected | EPSG:4326 display |

Commit permitted, reasonably sized derived deliverables; confirm redistribution rights.
README run instructions must eventually reproduce them with one install step, one data
step and one run command. The existing src.run command remains a placeholder.

## 8. Limitations and scope decisions

- LST is land surface temperature, not air temperature or a direct health-risk estimate.
- Clouds, observation times, mixed pixels and incomplete OSM layers can bias conclusions.
- Recommend investigation candidates, not approved construction or engineering plans.
- Candidate interventions: shade trees/urban forests, cool roofs, green roofs and suitable
  pavement changes. Suitability needs site, ownership, water and structural checks.
- Core GIS evidence and reproducibility come first; add a small reliable agent afterwards.
- Proposed tools: district summary, hotspot lookup, area assessment, priority explanation
  and intervention recommendation. Return source/date evidence; report missing data.
- Simulation and budget allocation are stretch goals. Any scenario must expose assumptions
  and uncertainty; never present simulated cooling as observed or validated effectiveness.
- Do not add building-segmentation training or flood prediction to the core hackathon scope.

## 9. Decision log

Newest first. Record date, decision, rationale, rejected alternatives and author.

| When | Decision | Why | Rejected alternatives | Who |
|---|---|---|---|---|
| 2026-12-05 | Document CoolTash as a proposed Challenge 3 design | Bring the earlier discussion into the shared source of truth | Presenting plans as completed functionality | Dilshodbek requested; Codex drafted |
| 2026-12-05 | Prioritize GIS evidence, validation and reproducibility; agent second | Keep the 24-hour proposal feasible and grounded | Building simulation and agent features before reliable data | Codex analysis; team confirmation pending |
| 2026-12-05 | Keep README prose team-authored | Follow CLAUDE.md and the recorded hackathon rule | Replacing README with AI-written prose | Codex following repository rules |

## 10. AI assistance log

Feeds README section 7; the team must independently prepare its disclosure prose.

| When | Part | Tool | Team's own work on it |
|---|---|---|---|
| 2026-12-05 | Earlier CoolTash concept and possible agent/intervention features | ChatGPT | User supplied a GIS proposal and requested comparison; final team review not recorded |
| 2026-12-05 | Read repository and relevant ChatGPT conversation; analyze scope and draft this proposal | Codex | Dilshodbek requested analysis and GitHub publication; technical review, data verification and implementation remain pending |

Prior conversation: https://chatgpt.com/c/6b13bac5-a65c-83ed-994a-dbeeae3b7bc4
(account access may be required). Its paper discussion is inspiration, not independently
verified evidence or a source of measured results for this project.
