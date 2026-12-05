"""Scene search on the Planetary Computer STAC API, with a pinned scene list for reproducibility."""
from __future__ import annotations

import csv

import planetary_computer
import pystac_client

from . import config as C
from .grid import lonlat_bbox


def client() -> pystac_client.Client:
    # sign_inplace gives fresh SAS tokens at search time (they expire after roughly an hour)
    return pystac_client.Client.open(C.STAC_URL, modifier=planetary_computer.sign_inplace)


def _keep(item) -> bool:
    p = item.properties
    return (
        p.get("landsat:wrs_path") == C.WRS_PATH
        and p.get("landsat:wrs_row") == C.WRS_ROW
        and item.datetime.month in C.SUMMER_MONTHS
        and "lwir11" in item.assets  # L2SR items have no thermal band
    )


def search_landsat(cat) -> list:
    items = []
    for y in C.YEARS:
        res = cat.search(
            collections=["landsat-c2-l2"],
            bbox=lonlat_bbox(),
            datetime=f"{y}-06-01/{y}-08-31",
            query={"eo:cloud_cover": {"lt": C.MAX_SCENE_CLOUD}},
            max_items=200,
        )
        items += [i for i in res.items() if _keep(i)]
    return sorted(items, key=lambda i: i.datetime)


def write_pinned(items) -> None:
    C.CONFIG_DIR.mkdir(exist_ok=True)
    with open(C.SCENES_PINNED, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "date", "platform", "cloud_cover"])
        for i in items:
            w.writerow([i.id, i.datetime.strftime("%Y-%m-%d"), i.properties["platform"], i.properties["eo:cloud_cover"]])


def read_pinned() -> list[dict]:
    if not C.SCENES_PINNED.exists():
        return []
    with open(C.SCENES_PINNED, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def landsat_items(cat, year: int | None = None) -> list:
    """Items of the pinned scene list, freshly signed. Creates the pin on first use."""
    if not read_pinned():
        write_pinned(search_landsat(cat))
    ids = [r["id"] for r in read_pinned() if year is None or r["date"].startswith(str(year))]
    if not ids:
        return []
    items = list(cat.search(collections=["landsat-c2-l2"], ids=ids, max_items=len(ids)).items())
    for it in items:
        # 2026 items tag ST_QA as ["data", "overview"]; odc-stac then ignores it as a band
        for a in it.assets.values():
            if a.roles and "data" in a.roles and "overview" in a.roles:
                a.roles = [r for r in a.roles if r != "overview"]
    return sorted(items, key=lambda i: i.datetime)
