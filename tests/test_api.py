"""The optional API (api/main.py) must give the same receipt as the browser engine on the real data."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SITES = [  # (lon, lat) rings: central Tashkent block, New Tashkent fields, an L-shaped site
    [[69.25, 41.30], [69.257, 41.30], [69.257, 41.305], [69.25, 41.305], [69.25, 41.30]],
    [[69.40, 41.22], [69.415, 41.22], [69.415, 41.23], [69.40, 41.23], [69.40, 41.22]],
    [[69.30, 41.33], [69.31, 41.33], [69.31, 41.334], [69.304, 41.334], [69.304, 41.34], [69.30, 41.34], [69.30, 41.33]],
]
PLANS = [{"built": 0.75, "irrigated": 0.15, "trees": 0.10}, {"trees": 0.5, "irrigated": 0.45, "water": 0.05}, {"dry": 1.0}]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import api.main as m
    m.DB_PATH = tmp_path_factory.mktemp("db") / "projects.sqlite3"
    return TestClient(app)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_api_matches_browser_engine(client):
    cases = [{"latlngs": [[lat, lon] for lon, lat in ring], "shares": plan} for ring, plan in zip(SITES, PLANS)]
    js = json.loads(subprocess.run(["node", str(ROOT / "tests" / "engine_real.js"), json.dumps(cases)],
                                   capture_output=True, text=True, check=True).stdout)
    for ring, plan, want in zip(SITES, PLANS, js):
        got = client.post("/api/v1/receipt", json={"geometry": {"type": "Polygon", "coordinates": [ring]},
                                                    "plan": plan}).json()
        assert got["cells"] == want["ncells"]
        assert got["onsite_c"] == pytest.approx(want["onsite_c"], abs=1e-3)
        assert got["onsite_lo_c"] == pytest.approx(want["onsite_lo_c"], abs=1e-3)
        assert got["near_c"] == pytest.approx(want["near_c"], abs=1e-3)
        assert got["residents_affected"] == pytest.approx(want["residents_affected"], abs=1)
        assert got["affected_ha"] == pytest.approx(want["affected_ha"], abs=1e-6)


def test_projects_roundtrip_and_errors(client):
    geom = {"type": "Polygon", "coordinates": [SITES[0]]}
    p = client.post("/api/v1/projects", json={"geometry": geom, "preset": "park", "name": "Test park"})
    assert p.status_code == 201
    pid = p.json()["id"]
    assert client.get(f"/api/v1/projects/{pid}").json()["name"] == "Test park"
    assert any(f["properties"]["id"] == pid for f in client.get("/api/v1/projects.geojson").json()["features"])
    assert client.delete(f"/api/v1/projects/{pid}").status_code == 204
    far = {"type": "Polygon", "coordinates": [[[0, 0], [0.01, 0], [0.01, 0.01], [0, 0]]]}
    assert client.post("/api/v1/receipt", json={"geometry": far, "preset": "housing"}).status_code == 422
    assert client.post("/api/v1/receipt", json={"geometry": geom, "plan": {"built": 0.5}}).status_code == 422
    assert client.get("/config.js").text.startswith("window.HP_CONFIG")
