"""Unit tests that need no downloaded data."""
import numpy as np
import pytest

from src import config as C
from src import grid, hotspots, indices, lst


def test_lst_formula_matches_usgs_scaling():
    # 300 K -> DN = (300 - 149) / 0.00341802
    dn = np.array([round((300.0 - 149.0) / 0.00341802)], "uint16")
    assert lst.to_celsius(dn)[0] == pytest.approx(26.85, abs=0.01)


@pytest.mark.parametrize("bit", range(6))
def test_each_qa_bit_0_to_5_masks_the_pixel(bit):
    st = np.array([44000], "uint16")
    st_qa = np.array([150], "int16")
    assert lst.clear_mask(st, np.array([0], "uint16"), st_qa)[0]
    assert not lst.clear_mask(st, np.array([1 << bit], "uint16"), st_qa)[0]


def test_qa_bits_above_5_do_not_mask():
    # bit 6 = clear, bit 7 = water: both are fine
    st, st_qa = np.array([44000], "uint16"), np.array([150], "int16")
    assert lst.clear_mask(st, np.array([(1 << 6) | (1 << 7)], "uint16"), st_qa)[0]


def test_fill_and_uncertain_pixels_are_masked():
    qa = np.zeros(3, "uint16")
    st = np.array([0, 44000, 44000], "uint16")
    st_qa = np.array([150, 600, -9999], "int16")  # 1.5 K ok, 6 K too uncertain, nodata
    assert not lst.clear_mask(st, qa, st_qa).any()


def test_anomaly_ignores_a_uniform_shift():
    rng = np.random.default_rng(0)
    a = rng.normal(40, 3, (30, 30)).astype("float32")
    city = np.ones_like(a, bool)
    a1, _ = lst.anomaly(a, city)
    a2, _ = lst.anomaly(a + 7.5, city)
    np.testing.assert_allclose(a1, a2, atol=1e-4)


def test_block_mean_handles_nan():
    a = np.arange(36, dtype="float32").reshape(6, 6)
    a[0, 0] = np.nan
    m = grid.block_mean(a, 3, min_valid=1)
    assert m.shape == (2, 2)
    assert m[0, 0] == pytest.approx(np.nanmean(a[:3, :3]))
    assert np.isnan(grid.block_mean(np.full((3, 3), np.nan, "float32"), 3)[0, 0])


def test_block_frac():
    m = np.zeros((9, 9), bool)
    m[:3, :3] = True
    assert grid.block_frac(m, 9)[0, 0] == pytest.approx(1 / 9)


def test_ndvi_of_vegetation_and_bare_soil():
    sr = {b: np.array([0.05, 0.25], "float32") for b in ("blue", "green", "swir16", "swir22")}
    sr["red"] = np.array([0.04, 0.25], "float32")
    sr["nir08"] = np.array([0.40, 0.30], "float32")
    ndvi = indices.compute(sr)["ndvi"]
    assert ndvi[0] > 0.8 and ndvi[1] < 0.1


def test_gi_star_finds_a_planted_hot_cluster():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 1, (60, 60))
    x[20:26, 20:26] += 4
    z = hotspots.gi_star(x, np.ones_like(x, bool))
    assert z[22, 22] > 5 and abs(np.nanmedian(z)) < 0.5


def test_fdr_controls_false_discoveries():
    rng = np.random.default_rng(2)
    p = rng.uniform(size=10000)
    assert hotspots.fdr(p, 0.05).sum() < 10


def test_persistent_mask_drops_small_specks():
    pers = np.zeros((10, 10), "float32")
    pers[1, 1] = 0.9  # 1-pixel speck
    pers[5:7, 5:7] = 0.9  # 4-pixel patch
    n = np.full((10, 10), 12)
    m = hotspots.persistent_mask(pers, n, np.ones((10, 10), bool))
    assert not m[1, 1] and m[5:7, 5:7].all()
    assert C.MIN_HOTSPOT_PIXELS == 3


def test_benchmark_zones_file_is_well_formed():
    import geopandas as gpd

    z = gpd.read_file(C.ROOT / "docs" / "benchmark_zones.geojson")
    assert {"zone_id", "name", "expected", "source"} <= set(z.columns)
    assert set(z["expected"]) == {"hot", "cool"} and z["zone_id"].is_unique
    assert all(10 <= (z["expected"] == k).sum() <= 15 for k in ("hot", "cool"))
    assert z["source"].str.startswith("OSM ").all()
    zz = z.to_crs(C.CRS)
    inner = gpd.GeoDataFrame(geometry=zz.geometry.buffer(-1), crs=C.CRS)
    hits = inner.sjoin(zz[["geometry"]], predicate="intersects")
    assert (hits.index == hits["index_right"]).all()  # zones do not overlap
    assert zz.within(grid.districts().union_all().buffer(1)).all()
