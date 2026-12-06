"""Every parameter of the pipeline in one place. Mirrors docs/SYSTEM_DESIGN.md section 5."""
from __future__ import annotations

import csv
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Raw and cached data live outside the repo (and outside OneDrive) when HP_DATA_DIR is set.
DATA_DIR = Path(os.environ.get("HP_DATA_DIR", ROOT / "data"))
DERIVED_DIR = DATA_DIR / "derived"
OUT_DIR = ROOT / "outputs"
ASSETS_DIR = ROOT / "assets"
CONFIG_DIR = ROOT / "config"
DISTRICTS_FILE = ASSETS_DIR / "tashkent_districts.geojson"
SCENES_PINNED = CONFIG_DIR / "scenes_pinned.csv"

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
CRS = "EPSG:32642"  # UTM 42N: all areas and lengths
RES_LANDSAT = 30
RES_LULC = 10
RES_CELL = 90  # analysis grid, close to the ~100 m native thermal resolution
AOI_BUFFER_M = 1000
CITY_CENTER_LONLAT = (69.2797, 41.3111)  # Amir Temur Square

# OSM admin_level=6 relations (12 districts + Yangi Toshkent, created 2024)
DISTRICT_RELATIONS = {
    "Almazar": 2441651,
    "Bektemir": 2447560,
    "Chilanzar": 2441810,
    "Mirabad": 2447634,
    "Mirzo Ulugbek": 5620904,
    "Sergeli": 2447546,
    "Shaykhantahur": 2439529,
    "Uchtepa": 2434059,
    "Yakkasaray": 2443769,
    "Yangihayot": 12030887,
    "New Tashkent": 17389398,
    "Yashnabad": 1751444,
    "Yunusabad": 2448072,
}

# Landsat 8/9 Collection 2 Level-2 (Planetary Computer collection "landsat-c2-l2")
WRS_PATH, WRS_ROW = "154", "031"
SUMMER_MONTHS = (6, 7, 8)
FIRST_YEAR, BASE_LAST_YEAR = 2014, 2026


def _last_pinned_year() -> int:
    """Latest summer in the pinned scene list, so a summer added by src.ingest is fetched and run."""
    try:
        with open(SCENES_PINNED, encoding="utf-8") as f:
            return max([BASE_LAST_YEAR, *(int(r["date"][:4]) for r in csv.DictReader(f))])
    except (OSError, KeyError, ValueError):
        return BASE_LAST_YEAR


YEARS = tuple(range(FIRST_YEAR, _last_pinned_year() + 1))
MAX_SCENE_CLOUD = 20  # scene-level filter; pixel-level QA does the rest
MIN_VALID_FRACTION = 0.6  # share of city pixels that must be clear for a scene to be used
HELD_OUT_DATE = "2026-07-20"  # Landsat 9, day after the 44.3 C heatwave: never used for fitting
LANDSAT_BANDS = ("lwir11", "qa_pixel", "qa", "blue", "green", "red", "nir08", "swir16", "swir22")
QA_BAD_BITS = 0b111111  # QA_PIXEL bits 0-5: fill, dilated cloud, cirrus, cloud, cloud shadow, snow
ST_QA_MAX_K = 5.0  # ST_QA uncertainty above this is masked
ST_SCALE, ST_OFFSET = 0.00341802, 149.0  # kelvin
SR_SCALE, SR_OFFSET = 0.0000275, -0.2

# Periods
BEFORE_YEARS = (2014, 2015, 2016, 2017)
AFTER_YEARS = (2024, 2025, 2026)
RECENT_YEARS = (2022, 2023, 2024, 2025, 2026)  # hotspot persistence window
MAP_YEARS = (2024, 2025, 2026)  # summer LST maps written to outputs/
LULC_YEARS = tuple(range(2017, 2024))  # IO LULC annual v02 has 2017-2023 only

# IO LULC v02 class codes (rangeland is called "grass" here)
CLASSES = {"water": 1, "trees": 2, "crops": 5, "built": 7, "bare": 8, "grass": 11}

# Hotspots
HOT_Z = 1.0  # scene hotspot: LST >= city mean + 1 SD (mean-standard-deviation method)
PERSIST_SHARE = 0.5  # persistent: hot in >= 50 % of valid recent scenes
PERSIST_MIN_OBS = 10
MIN_HOTSPOT_PIXELS = 3  # drop specks smaller than 3 Landsat pixels (0.27 ha)
GI_FDR = 0.05

# Natural experiments
TREATED_MIN_FRAC = 0.5
CONTROL_MIN_STABLE = 0.9
CONTROL_MIN_DIST_M = 600  # beyond the measured spillover range
MATCH_K = 5
BLOCK_M = 2000  # spatial blocks for bootstrap and cross-validation
N_BOOT = 1000
N_DRAWS = 200
SPILL_BANDS_M = (0, 90, 180, 270, 360, 450, 540, 630, 720, 900)  # distance bands for spillover
FAR_M = 1000  # spillover reference: unchanged cells at least this far from new built-up land
SEED = 42
