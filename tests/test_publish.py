"""Published outputs: every GeoTIFF is a COG and outputs/stac/ is a valid self-contained catalog."""
import json

import pytest
import rasterio

from src import config as C
from src import publish

TIFS = sorted(C.OUT_DIR.glob("*.tif"))


@pytest.mark.parametrize("path", TIFS, ids=[p.name for p in TIFS])
def test_every_output_tif_is_a_cog(path):
    assert publish.is_cog(path)
    with rasterio.open(path) as src:
        assert src.crs.to_epsg() == 32642
        assert src.compression.name.lower() == "deflate"


def test_catalog_loads_and_every_asset_exists():
    assert publish.check_catalog() == len(TIFS)
    hrefs = set()
    for item_json in (publish.STAC_DIR / publish.COLLECTION_ID).glob("*.json"):
        d = json.loads(item_json.read_text())
        if d["type"] != "Feature":
            continue
        for asset in d["assets"].values():
            assert (item_json.parent / asset["href"]).resolve().is_file(), asset["href"]
            hrefs.add((item_json.parent / asset["href"]).resolve())
    assert hrefs == {p.resolve() for p in TIFS}


def test_catalog_is_self_contained():
    for f in publish.STAC_DIR.rglob("*.json"):
        for link in json.loads(f.read_text())["links"]:
            assert link["rel"] != "self" and not link["href"].startswith(("/", "http")), (f.name, link)
