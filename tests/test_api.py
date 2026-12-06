"""The optional API (api/main.py) must give the same receipt as the browser engine on the real data."""
import json
import os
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
    m.DATABASE_URL = None
    m.projects_db.cache_clear()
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


def test_ogc_features_and_processes(client):
    assert "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core" in client.get("/ogc/conformance").json()["conformsTo"]
    ids = [c["id"] for c in client.get("/ogc/collections").json()["collections"]]
    assert ids == ["projects", "districts", "hotspots", "priority-areas"]
    d = client.get("/ogc/collections/districts/items")
    assert d.headers["content-type"].startswith("application/geo+json")
    assert d.json()["numberMatched"] == 13
    one = client.get("/ogc/collections/hotspots/items?limit=5")
    assert one.json()["numberReturned"] == 5 and any(l["rel"] == "next" for l in one.json()["links"])
    geom = {"type": "Polygon", "coordinates": [SITES[1]]}
    ex = client.post("/ogc/processes/heat-receipt/execution", json={"inputs": {"geometry": geom, "preset": "housing"}})
    direct = client.post("/api/v1/receipt", json={"geometry": geom, "preset": "housing"}).json()
    assert ex.json()["receipt"]["onsite_c"] == direct["onsite_c"]
    pid = client.post("/api/v1/projects", json={"geometry": geom, "preset": "housing", "name": "OGC test"}).json()["id"]
    f = client.get(f"/ogc/collections/projects/items/{pid}").json()
    assert f["properties"]["name"] == "OGC test" and f["geometry"]["type"] == "Polygon"
    assert client.get(f"/api/v1/projects/{pid}/overlap").status_code == 501  # SQLite: PostGIS only


@pytest.mark.skipif(not os.environ.get("HP_TEST_DATABASE_URL"), reason="set HP_TEST_DATABASE_URL to test PostGIS")
def test_postgis_store():
    """Run with a PostGIS that has api/db/schema.sql and api.load_layers loaded."""
    import api.main as m
    m.DATABASE_URL = os.environ["HP_TEST_DATABASE_URL"]
    m.projects_db.cache_clear()
    try:
        c = TestClient(app)
        assert c.get("/api/v1/health").json()["database"] == "postgis"
        geom = {"type": "Polygon", "coordinates": [SITES[1]]}
        p = c.post("/api/v1/projects", json={"geometry": geom, "preset": "housing", "name": "PostGIS test"}).json()
        assert p["geometry"]["type"] == "MultiPolygon" and p["receipt"]["onsite_c"] is not None
        o = c.get(f"/api/v1/projects/{p['id']}/overlap").json()
        assert o["site_ha"] == pytest.approx(150, rel=0.3) and o["districts"]
        assert c.get("/ogc/collections/projects/items?bbox=69.39,41.21,69.42,41.24").json()["numberReturned"] >= 1
        assert c.get("/ogc/collections/projects/items?bbox=60,30,60.1,30.1").json()["numberReturned"] == 0
        assert c.delete(f"/api/v1/projects/{p['id']}").status_code == 204
    finally:
        m.DATABASE_URL = None
        m.projects_db.cache_clear()
