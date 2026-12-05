# System design — single source of truth

Every change to how the system works is recorded here **in the same commit** as the code.
README.md says *how to run*; this file says *what the system is and why*.

When a section grows past roughly one screen, move it to `docs/specs/<module>.md` and leave a
one-line summary plus a link here. This file always stays the entry point.

Last updated: <YYYY-MM-DD HH:MM> by <name>

---

## 1. Goal and user

- **Challenge:** <N — name>
- **User:** <who uses it, what decision they make with it>
- **Done means:** <the required numbers/files from the brief>

## 2. Architecture

```
data/ (pack) ──► src/<step1> ──► src/<step2> ──► outputs/*.csv|gpkg ──► app / map
```

| Module | File | Input | Output | Spec |
|---|---|---|---|---|
| | | | | — |

## 3. Data

| Layer | File / source | Date | CRS / res. | Used for | Notes (licence, gaps) |
|---|---|---|---|---|---|
| | | | | | |

CRS for all areas/lengths: EPSG:32642. Exports with lat/lon: EPSG:4326.

## 4. Method

<!-- Step by step, in plain words. Link specs for detail. -->

## 5. Parameters

Every threshold and setting, with how it was chosen. Tuned only on dev data, never on validation.

| Parameter | Value | Chosen how | Where in code |
|---|---|---|---|
| | | | |

## 6. Validation

<!-- Procedure, result table, error examples, why the sample is not area-wide accuracy. -->

## 7. Outputs

| File | Content | CRS |
|---|---|---|
| | | |

## 8. Limitations and known errors

-

## 9. Decision log

Newest first. One entry per decision that changes behaviour, data or outputs.
Format: date/time — decision — why — alternatives rejected — who.

| When | Decision | Why | Rejected alternatives | Who |
|---|---|---|---|---|
| | | | | |

## 10. AI assistance log

Feeds README section 7. What an AI tool produced, and what the team checked or changed.

| When | Part | Tool | Team's own work on it |
|---|---|---|---|
| | | | |
