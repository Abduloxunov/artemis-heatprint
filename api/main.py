"""HeatPrint API: the Heat Receipt and the price list over HTTP, for other systems to integrate.

Optional server mode (docs/specs/api.md). It reads only the committed app data in outputs/app/data/,
so it needs no data/ download and gives the same numbers as the static app. Run:

    uvicorn api.main:app --host 0.0.0.0 --port 8000

Environment: HP_API_ENABLED=0 serves the plain static app only (the GitHub Pages behaviour);
HP_DB (default ./api_projects.sqlite3, git-ignored) is the saved-projects database.
"""
from __future__ import annotations

import base64
import json
import os
import re
import sqlite3
import time
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import shapely
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.prepared import prep

from src.receipt import RC, receipt

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "outputs" / "app"
DATA_JS = APP_DIR / "data"
ENABLED = os.environ.get("HP_API_ENABLED", "1") != "0"
DB_PATH = Path(os.environ.get("HP_DB", ROOT / "api_projects.sqlite3"))  # git-ignored
VERSION = "1.0.0"


def read_js(name: str) -> dict:
    """outputs/app/data/<name>.js is 'window.HP.<key> = {json};' (written by src/export_web.py)."""
    text = (DATA_JS / f"{name}.js").read_text(encoding="utf-8")
    m = re.search(r"window\.HP\.\w+ = (.*);\s*$", text, re.S)
    return json.loads(m.group(1))


def b64(s: str, dtype: str, shape_: tuple) -> np.ndarray:
    return np.frombuffer(base64.b64decode(s), dtype=np.dtype(dtype).newbyteorder("<")).reshape(shape_)


@lru_cache(maxsize=1)
def store() -> dict:
    """Load grid, model and district names once (about 6 MB)."""
    meta, model, grid = read_js("meta"), read_js("model"), read_js("grid")
    g = meta["grid"]
    ny, nx = g["ny"], g["nx"]
    frac = b64(grid["frac"], "u1", (5, ny, nx)).astype("float64") / 200.0
    pop = b64(grid["pop"], "u2", (ny, nx)).astype("float64")
    anom = b64(grid["anom"], "i2", (ny, nx)).astype("float64")
    anom[anom == -32768] = np.nan
    ndvi = b64(grid["ndvi"], "i1", (ny, nx)).astype("float64")
    ndvi[ndvi == -128] = np.nan
    district = b64(grid["district"], "u1", (ny, nx))
    m = {
        "price": model["price"],
        "price_draws": np.asarray(model["priceDraws"], "float64"),
        "spill_edges_m": model["spill"]["edges_m"],
        "spill_c": model["spill"]["c"],
        "spill_ref_c": model["spill"]["ref_c"],
    }
    vectors = read_js("vectors")
    names = {}
    for k, f in enumerate((vectors.get("districts") or {}).get("features", [])):
        p = f.get("properties", {})  # same lookup as app.js: code, else position + 1
        names[int(p.get("code") or k + 1)] = p.get("district")
    return {"meta": meta, "grid": g, "model": model, "m": m, "frac": frac, "pop": pop, "anom": anom,
            "ndvi": ndvi, "district": district, "district_names": names,
            "to_utm": Transformer.from_crs("EPSG:4326", g["crs"], always_xy=True)}


def mask_from_geometry(geom: dict) -> np.ndarray:
    """Cells whose centre lies inside the polygon: the same rule as cellsInPolygon in app/engine.js."""
    S = store()
    g = S["grid"]
    try:
        poly = shape(geom)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, f"invalid geometry: {e}")
    if poly.geom_type not in ("Polygon", "MultiPolygon") or poly.is_empty:
        raise HTTPException(422, "geometry must be a GeoJSON Polygon or MultiPolygon in WGS84 (lon, lat)")
    T = S["to_utm"]
    poly_utm = shapely.transform(poly, lambda xy: np.column_stack(T.transform(xy[:, 0], xy[:, 1])))
    x0, y1, dx, nx, ny = g["x0"], g["y1"], g["dx"], g["nx"], g["ny"]
    minx, miny, maxx, maxy = poly_utm.bounds
    c0, c1 = max(0, int((minx - x0) // dx)), min(nx - 1, int((maxx - x0) // dx))
    r0, r1 = max(0, int((y1 - maxy) // dx)), min(ny - 1, int((y1 - miny) // dx))
    mask = np.zeros((ny, nx), bool)
    pp = prep(poly_utm)
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            if pp.contains(Point(x0 + (c + 0.5) * dx, y1 - (r + 0.5) * dx)):
                mask[r, c] = True
    mask &= S["frac"].sum(axis=0) > 0.5  # hasLand in app/app.js: more than half the cell mapped
    if mask.sum() > 20000:
        raise HTTPException(413, "site too large (> 20,000 cells, about 16,000 ha)")
    return mask


# ---------- request / response models ----------

class Plan(BaseModel):
    built: float = 0.0
    trees: float = 0.0
    irrigated: float = 0.0
    dry: float = 0.0
    water: float = 0.0


class ReceiptRequest(BaseModel):
    geometry: dict = Field(..., description="GeoJSON Polygon or MultiPolygon, WGS84 lon/lat")
    preset: str | None = Field(None, description="housing | dense | green_built | park | abandon")
    plan: Plan | None = Field(None, description="planned shares of the five classes; must sum to 1")


class ProjectRequest(ReceiptRequest):
    name: str = Field(..., min_length=1, max_length=120)
    note: str | None = Field(None, max_length=2000)


def plan_shares(req: ReceiptRequest) -> dict:
    if req.plan is not None:
        return req.plan.model_dump()
    presets = {p["id"]: p["shares"] for p in store()["model"]["presets"]}
    if req.preset in presets:
        return dict(presets[req.preset])
    raise HTTPException(422, f"give a plan or one of the presets: {sorted(presets)}")


def compute(req: ReceiptRequest) -> dict:
    S = store()
    mask = mask_from_geometry(req.geometry)
    if not mask.any():
        raise HTTPException(422, "the site covers no 90 m cell of the Tashkent grid (draw it inside the 13 districts)")
    shares = plan_shares(req)
    try:
        out = receipt(mask, S["frac"], shares, S["m"], S["pop"], dx=float(S["grid"]["dx"]))
    except ValueError as e:
        raise HTTPException(422, str(e))
    f = S["frac"][:, mask].mean(axis=1)
    d = S["district"][mask]
    d = d[d > 0]
    out = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in out.items()}
    out["near_c"] = [round(v, 3) for v in out["near_c"]]
    out["residents_onsite"] = round(out["residents_onsite"])
    out["residents_affected"] = round(out["residents_affected"])
    out.update({
        "plan": shares,
        "current_shares": {r: round(float(v), 3) for r, v in zip(RC, f)},
        "district": S["district_names"].get(int(np.bincount(d).argmax())) if d.size else None,
        "units": {"onsite_c": "°C change in summer ~11:00 land surface temperature anomaly, site mean",
                  "near_c": "°C at ~100 / ~200 / ~300 m from the site edge"},
        "model_version": S["meta"].get("title", "HeatPrint"),
    })
    return out


# ---------- database (saved projects) ----------

def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, note TEXT,
        created REAL NOT NULL, geometry TEXT NOT NULL, plan TEXT NOT NULL, receipt TEXT NOT NULL)""")
    return con


def row_to_project(r) -> dict:
    return {"id": r[0], "name": r[1], "note": r[2],
            "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(r[3])),
            "geometry": json.loads(r[4]), "plan": json.loads(r[5]), "receipt": json.loads(r[6])}


# ---------- app ----------

app = FastAPI(title="HeatPrint API", version=VERSION,
              description="Heat price list and Heat Receipt for Tashkent (Landsat 8/9 land surface temperature, "
                          "natural experiments 2018–2022). Surface temperature anomaly, not air temperature.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST", "DELETE"], allow_headers=["*"])


@app.get("/config.js", include_in_schema=False)
def config_js():
    """Overrides outputs/app/config.js when the app is served by this server: turns server features on."""
    cfg = {"apiUrl": "api/v1" if ENABLED else None}
    return PlainTextResponse(f"window.HP_CONFIG = {json.dumps(cfg)};\n", media_type="application/javascript")


if ENABLED:
    @app.get("/api/v1/health")
    def health():
        S = store()
        return {"status": "ok", "version": VERSION, "grid": S["grid"], "scenes": S["meta"].get("scenes")}

    @app.get("/api/v1/prices")
    def prices():
        M = store()["model"]
        return {"reference": M["reference"], "price_c_per_full_cell": M["price"],
                "source": M.get("priceSource"), "receipt_prices": M.get("receiptPrices"),
                "price_list": M.get("priceList")}

    @app.get("/api/v1/spillover")
    def spillover():
        M = store()["model"]
        return {"bands_m": M["spill"]["edges_m"], "c": M["spill"]["c"], "ref_c": M["spill"]["ref_c"],
                "table": M.get("spillover")}

    @app.get("/api/v1/presets")
    def presets():
        return store()["model"]["presets"]

    @app.get("/api/v1/cell")
    def cell(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)):
        S = store()
        g = S["grid"]
        x, y = S["to_utm"].transform(lon, lat)
        c, r = int((x - g["x0"]) // g["dx"]), int((g["y1"] - y) // g["dx"])
        if not (0 <= r < g["ny"] and 0 <= c < g["nx"]):
            raise HTTPException(404, "outside the Tashkent grid")
        a, n = S["anom"][r, c] / 100.0, S["ndvi"][r, c] / 100.0
        return {"row": r, "col": c,
                "anomaly_c_2022_2026": None if np.isnan(a) else round(float(a), 2),
                "ndvi": None if np.isnan(n) else round(float(n), 2),
                "shares_2023": {k: round(float(v), 3) for k, v in zip(RC, S["frac"][:, r, c])},
                "residents": round(float(S["pop"][r, c])),
                "district": S["district_names"].get(int(S["district"][r, c]))}

    @app.post("/api/v1/receipt")
    def post_receipt(req: ReceiptRequest):
        return compute(req)

    @app.post("/api/v1/projects", status_code=201)
    def create_project(req: ProjectRequest):
        rc = compute(req)
        with db() as con:
            cur = con.execute("INSERT INTO projects (name, note, created, geometry, plan, receipt) VALUES (?,?,?,?,?,?)",
                              (req.name, req.note, time.time(), json.dumps(req.geometry), json.dumps(rc["plan"]),
                               json.dumps(rc)))
            r = con.execute("SELECT * FROM projects WHERE id = ?", (cur.lastrowid,)).fetchone()
        return row_to_project(r)

    @app.get("/api/v1/projects")
    def list_projects(limit: int = Query(50, ge=1, le=500)):
        with db() as con:
            rows = con.execute("SELECT * FROM projects ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [row_to_project(r) for r in rows]

    @app.get("/api/v1/projects.geojson")
    def projects_geojson():
        """All saved projects as one GeoJSON FeatureCollection (QGIS / ArcGIS can add it as a layer)."""
        with db() as con:
            rows = con.execute("SELECT * FROM projects ORDER BY id").fetchall()
        feats = []
        for r in rows:
            p = row_to_project(r)
            rc = p["receipt"]
            feats.append({"type": "Feature", "geometry": p["geometry"],
                          "properties": {"id": p["id"], "name": p["name"], "created": p["created"],
                                         "onsite_c": rc.get("onsite_c"), "area_ha": rc.get("area_ha"),
                                         "residents_affected": rc.get("residents_affected"),
                                         "neutral_canopy_share": rc.get("neutral_canopy_share")}})
        return {"type": "FeatureCollection", "features": feats}

    @app.get("/api/v1/projects/{pid}")
    def get_project(pid: int):
        with db() as con:
            r = con.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
        if r is None:
            raise HTTPException(404, "no such project")
        return row_to_project(r)

    @app.delete("/api/v1/projects/{pid}", status_code=204)
    def delete_project(pid: int):
        with db() as con:
            n = con.execute("DELETE FROM projects WHERE id = ?", (pid,)).rowcount
        if not n:
            raise HTTPException(404, "no such project")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(APP_DIR / "index.html")


app.mount("/", StaticFiles(directory=APP_DIR), name="app")
