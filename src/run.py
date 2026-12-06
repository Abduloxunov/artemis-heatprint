"""Run the HeatPrint pipeline on the cached data and write outputs/.

    python -m src.run                     # every stage, in order
    python -m src.run --stage mandatory   # one stage (earlier stages must have run once)

Stages: lst (LST, indices, land cover) -> mandatory (hotspots, districts, factors, priority)
-> experiments (heat price list, spillover) -> validate -> web (static app in outputs/app/, spillover blur check)
-> publish (outputs/*.tif as Cloud-Optimized GeoTIFFs + STAC catalog in outputs/stac/).
"""
from __future__ import annotations

import argparse
import importlib
import io
import sys
import time

import pandas as pd

from . import config as C

STAGES = {
    "lst": ["lst", "indices", "landcover"],
    "mandatory": ["hotspots", "districts", "factors", "priority"],
    "experiments": ["experiments"],
    "validate": ["validate"],
    "web": ["export_web", "blur_check"],  # blur_check reads the app data export_web writes
    "publish": ["publish"],  # COGs + STAC catalog of outputs/
}


def record(section: str, values) -> None:
    """Keep the headline numbers of every step in outputs/summary_metrics.csv (used for slides)."""
    if not isinstance(values, dict):
        return
    path = C.OUT_DIR / "summary_metrics.csv"
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["section", "metric", "value"])
    new = pd.DataFrame([{"section": section, "metric": k, "value": v} for k, v in values.items()])
    old = old[old["section"] != section]
    pd.concat([old, new]).to_csv(path, index=False)


def main() -> None:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=[*STAGES, "all"], default="all")
    args = ap.parse_args()
    if not (C.DATA_DIR / "raw" / "lulc.npz").exists():
        sys.exit(f"No data in {C.DATA_DIR}. Run the data step first: python -m src.fetch")
    C.OUT_DIR.mkdir(exist_ok=True)
    C.DERIVED_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for stage, modules in STAGES.items():
        if args.stage not in ("all", stage):
            continue
        for name in modules:
            t = time.time()
            mod = importlib.import_module(f"src.{name}")
            record(name, mod.run())
            print(f"  [{stage}/{name}] {time.time() - t:.0f} s", flush=True)
    print(f"Done in {(time.time() - t0) / 60:.1f} min. Outputs in {C.OUT_DIR}")


if __name__ == "__main__":
    main()
