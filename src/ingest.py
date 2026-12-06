"""YEARLY INGESTION: append new clear summer scenes to config/scenes_pinned.csv.

    python -m src.ingest              # latest pinned summer up to this year; appends new scenes
    python -m src.ingest --dry-run    # report only, write nothing
    python -m src.ingest --year 2027  # one summer
    python -m src.ingest --all-years  # every summer since 2014 (late or reprocessed scenes)

Uses the scene filter of the data step (stac.search_landsat), so the rules live in one place.
Rows already pinned are never removed or reordered: earlier results stay reproducible. The
cached year files of summers that gained scenes are deleted, so `python -m src.fetch` downloads
them again; then `python -m src.run`. The last printed line is NEW_SCENES=<n>; when GITHUB_OUTPUT
is set (GitHub Actions), new_scenes=<n> and new_years=<y1 y2> are written there too.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import os
import sys
from collections import defaultdict

from . import config as C
from . import stac


def default_years(pinned: list[dict], today: dt.date) -> list[int]:
    """From the latest pinned summer (late scenes) up to the current year (new summers)."""
    last = max((int(r["date"][:4]) for r in pinned), default=C.FIRST_YEAR)
    return list(range(last, today.year + 1))


def find_new(items, pinned: list[dict]) -> list:
    """Catalog items whose id is not pinned yet, first occurrence only, in date order."""
    seen = {r["id"] for r in pinned}
    new = []
    for it in sorted(items, key=lambda i: i.datetime):
        if it.id not in seen:
            seen.add(it.id)
            new.append(it)
    return new


def ingest(cat, years: list[int], dry_run: bool = False) -> list:
    """Search `years`, append the new scenes (unless dry_run) and print a report. Returns them."""
    pinned = stac.read_pinned()
    found = stac.search_landsat(cat, years)
    new = find_new(found, pinned)
    found_ids = {i.id for i in found}
    by_year = defaultdict(list)
    for it in new:
        by_year[it.datetime.year].append(it)

    print(f"Summers searched: {', '.join(map(str, years))} (WRS-2 {C.WRS_PATH}/{C.WRS_ROW}, "
          f"Jun-Aug, cloud < {C.MAX_SCENE_CLOUD} %, thermal band)")
    print(f"Pinned scenes: {len(pinned)}; catalog matches in these summers: {len(found_ids)}")
    for y in years:
        ids = [i.id for i in by_year.get(y, [])]
        print(f"  {y}: {len(ids)} new" + (": " + ", ".join(ids) if ids else ""))
    gone = [r["id"] for r in pinned if int(r["date"][:4]) in years and r["id"] not in found_ids]
    if gone:  # kept in the pin on purpose; reported so the team can look
        print(f"  note: {len(gone)} pinned scene(s) no longer match the filter: {', '.join(gone)}")

    if new and not dry_run:
        stac.append_pinned(new)
        print(f"Appended {len(new)} row(s) to {C.SCENES_PINNED}")
        for y in sorted(by_year):
            cached = C.DATA_DIR / "raw" / "landsat" / f"{y}.npz"
            if cached.exists():
                cached.unlink()
                print(f"Deleted stale cache {cached} (src.fetch downloads it again)")
    elif new:
        print("Dry run: nothing written")
    return new


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="report new scenes, write nothing")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--year", type=int, help="search this summer only")
    g.add_argument("--all-years", action="store_true", help=f"search every summer since {C.FIRST_YEAR}")
    args = ap.parse_args(argv)

    today = dt.date.today()
    if args.year:
        years = [args.year]
    elif args.all_years:
        years = list(range(C.FIRST_YEAR, today.year + 1))
    else:
        years = default_years(stac.read_pinned(), today)
    new = ingest(stac.client(), years, dry_run=args.dry_run)

    n = len(new)
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"new_scenes={n}\n")
            f.write(f"new_years={' '.join(str(y) for y in sorted({i.datetime.year for i in new}))}\n")
    print(f"Total new: {n}")
    print(f"NEW_SCENES={n}", flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.exit(main())
