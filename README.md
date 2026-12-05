# <Project name>

> **Uzspace Hackathon 2026 — Challenge <N>: <challenge name>**
> Team: <team name>

<!--
Rules for this file (delete this comment before submitting):
- The Challenge Book requires README.md to be "independently prepared by the team".
  Write the prose yourselves; headings below are just the 7 required items + run steps.
- A judge must be able to go from a fresh clone to our outputs/ using ONLY this file.
  Test that on a clean machine/venv before the deadline.
- Design reasoning lives in docs/DESIGN.md. Keep this file about what, how to run, results.
-->

## 1. Team

| Name | Role |
|---|---|
| | |

## 2. Problem and our solution

<!-- 3–5 sentences: who the user is, what they get, one screenshot. -->

## 3. Quick start (reproduce our results)

**Requirements:** Python 3.x, ~X GB disk, no paid accounts.

```bash
git clone <repo-url>
cd <repo>
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Get the data** (not committed, see `.gitignore`):

1. Download `<pack>.zip` from <link>.
2. Unzip into `data/` so that `data/01_aoi/pilot_boundary.gpkg` exists.

**Run:**

```bash
python -m src.run          # writes everything in outputs/
```

**Open the prototype:** <how: `streamlit run app.py` / open `outputs/map.html` / notebook>

Expected runtime: ~X min on a normal laptop.

## 4. Results

<!-- The required numbers as a table, copied from outputs/summary_metrics.csv. -->

| Metric | Value |
|---|---|
| | |

Output files are listed in [docs/DESIGN.md](docs/DESIGN.md#outputs).

## 5. Methodology and data sources

Short summary here; full reasoning, parameters and decision log in [docs/DESIGN.md](docs/DESIGN.md).

| Data | Source | Date | Licence |
|---|---|---|---|
| | | | |

## 6. Validation and limitations

<!-- Sample-check table, what goes wrong and why, what is "indicative". -->

## 7. AI-assisted components (disclosure)

<!-- Which parts used AI tools, for what, and what the team did itself. Required by the rules. -->

## Repository layout

```
README.md           how to run + results (this file)
docs/DESIGN.md      single source of truth: architecture, decisions, parameters
docs/specs/         per-module specs, linked from DESIGN.md when it grows
src/                pipeline code
outputs/            required deliverables (committed)
data/               input data (NOT committed; see Quick start)
```
