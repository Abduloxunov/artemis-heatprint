"""Sensor-blur check of the spillover (src/blur_check.py)."""
import numpy as np
import pandas as pd

from src import config as C
from src.blur_check import blur_only


def test_blur_decays_fast_around_one_block():
    nb = np.zeros((41, 41), bool)
    nb[18:23, 18:23] = True  # a 450 m block
    unchanged = ~nb
    on, bands = blur_only(nb, unchanged, (0, 90, 180, 270, 360), 75, 90)
    assert 0.5 < on < 1
    assert bands[0] > bands[1] > bands[2] >= bands[3] >= 0
    assert bands[3] < 0.01 * on  # blur is gone by 270-360 m


def test_committed_check_matches_spillover():
    out = pd.read_csv(C.OUT_DIR / "spillover_blur_check.csv")
    sp = pd.read_csv(C.OUT_DIR / "spillover.csv")
    assert list(out["distance_m"]) == list(sp["distance_m"])
    far = out[out["distance_m"].isin(["270-360", "360-450", "450-540"])]
    assert (far["blur_only_c_sigma94"] < 0.1 * far["observed_c"]).all()
