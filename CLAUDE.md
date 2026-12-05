# Working rules for this repo

- `docs/DESIGN.md` is the single source of truth. Any change to behaviour, data, parameters or
  outputs updates it in the same change: the relevant section plus a row in the Decision log.
  Code and DESIGN.md must never disagree.
- When a DESIGN.md section passes about one screen, move it to `docs/specs/<module>.md` and
  leave a summary + link in DESIGN.md.
- Log notable AI-generated work in DESIGN.md section 10 (AI assistance log).
- README.md is written by the team (hackathon rule). Do not write its prose; only suggest
  edits or keep run commands and file lists correct when they change.
- A judge must reproduce `outputs/` from README alone: one install step, one data step, one run
  command. Keep it that way.
- Never commit `data/`, data packs, or Planet imagery. Areas/lengths in EPSG:32642.
- Never use "illegal" or "unpermitted" in any output if we work on Challenge 2.
