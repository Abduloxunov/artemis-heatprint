import json
from pathlib import Path

import numpy as np
import pytest

from src.receipt import receipt
from tests.make_receipt_cases import MODEL, cases

CASES = json.loads(Path(__file__).with_name("receipt_cases.json").read_text())


def test_dense_housing_on_fields_by_hand():
    c = cases()[0]["expected"]
    assert c["onsite_c"] == pytest.approx(4.0)
    # 8 edge neighbours at 90 m (band 0-90: 1.0) and 4 corner neighbours at 127 m (band 90-180: 0.7),
    # scaled by 4.0 / 3.0
    assert c["near_c"][0] == pytest.approx((8 * 1.0 + 4 * 0.7) / 12 * 4 / 3)
    assert c["neutral_canopy_share"] == pytest.approx(4 / 7)  # 4 - 7 t = 0
    assert c["neutral_trees"] == round(4 / 7 * 4 * 8100 / 50)


def test_park_on_dry_land_cools_and_needs_no_canopy():
    c = cases()[1]["expected"]
    assert c["onsite_c"] == pytest.approx(0.5 * -3.0 + 0.05 * -2.5 - 3.0)
    assert c["near_c"][0] < 0
    assert c["neutral_canopy_share"] == 0.0


def test_json_cases_match_python():
    for case, fresh in zip(CASES["cases"], cases()):
        for k, v in case["expected"].items():
            if isinstance(v, list):
                np.testing.assert_allclose(v, fresh["expected"][k], atol=1e-9)
            elif v is None:
                assert fresh["expected"][k] is None
            else:
                assert fresh["expected"][k] == pytest.approx(v)


def test_scenario_must_sum_to_one():
    with pytest.raises(ValueError):
        receipt(np.ones((2, 2), bool), np.zeros((5, 2, 2)), {"built": 0.5}, MODEL, np.zeros((2, 2)))


def test_js_engine_matches_python():
    import shutil
    import subprocess

    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    root = Path(__file__).resolve().parents[1]
    r = subprocess.run(["node", str(root / "app" / "check_engine.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
