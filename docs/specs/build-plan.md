# Build plan (hackathon, 5–6 Dec 2026, Tashkent time)

| When | Phase | Gate |
|---|---|---|
| 17:30–18:00 | Setup: skeleton, config, specs | skeleton on GitHub |
| 18:00–19:30 | Data step `python -m src.fetch` (cache outside OneDrive: `HP_DATA_DIR`) | `config/scenes_pinned.csv` committed |
| 19:30–21:00 | Mandatory layers: LST, hotspots, districts, factors, priority | **G1 21:00**: the 9 mandatory items exist in `outputs/` |
| 19:00–23:00 | App shell on sample data (`app/`) | — |
| 21:00–23:00 | Natural experiments: transitions, DiD + matching, γ, η, spillover θ, event study | price list + spillover CSV |
| 23:00–01:00 | Validation: back-test vs zero and snapshot baselines, placebo, held-out scene, benchmarks | **G2**: back-test number exists |
| 07:00–09:00 | Integration: `export_web`, receipt engine in JS, proof view | **G3 09:00**: demo works end to end |
| 09:00–10:00 | Stretch only if G3 passed; README commands; clean-clone test | — |
| 10:00–10:30 | Code freeze: `python -m src.run`, commit outputs | — |
| 10:30–12:00 | Video, slides, rehearsal, submission | — |

Outcome: G1–G3 passed and the code freeze is done. Cut: all stretch items, team-checked sites
and site stories; benchmark zones were built from OSM (`src/benchmarks.py`) instead of by hand.

Cut order if late: emissivity check → MODIS → New Tashkent scenarios → snapshot GBM baseline
(zero baseline stays) → full event study → Gi*. Never cut: the 9 mandatory items, price list,
spillover, back-test, placebo, held-out scene, receipt.

Ownership: `src/ tests/ config/ assets/` developer 1; `app/` developer 2 (the shell was built by
developer 1 on 5 Dec because developer 2 had not joined yet); `docs/` (except SYSTEM_DESIGN.md) the two
non-developers. Everyone works on `main` with small commits and
`git pull --rebase` before every push.
