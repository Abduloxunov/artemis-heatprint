# HeatPrint API and server mode

Optional. The submission works without it: the app on GitHub Pages and from `file://` is fully static.
Server mode adds a REST API other systems can call and a project register (database) under the Heat
Receipt. Linked from [SYSTEM_DESIGN.md §2](../SYSTEM_DESIGN.md#2-architecture).

## The switch

| Mode | How | What runs |
|---|---|---|
| Static (default) | GitHub Pages, `file://`, any static server; `app/config.js` has `apiUrl: null` | The app only. No request goes to any server. |
| Server | `uvicorn api.main:app` or the Docker image; the API serves its own `/config.js` with `apiUrl: "api/v1"` | The same app plus the API under `/api/v1` and the project register panel |
| Server, forced static | add `?server=off` to the URL, or start the server with `HP_API_ENABLED=0` | The static app, even on the server |

The app shows the project register only when `config.js` sets `apiUrl` and `GET /api/v1/health`
answers within 3 s (`app/server.js`). If the server is late or down, the app still opens as the
static app. Changing modes is a deployment choice: no rebuild and no code change. GitHub Pages
always serves `apiUrl: null`, so it can never depend on the server.

## Endpoints (`/api/v1`)

Interactive docs (OpenAPI/Swagger) at `/docs` on the server.

| Method | Path | Returns |
|---|---|---|
| GET | `/health` | status, version, grid definition, scene counts |
| GET | `/prices` | receipt price per class (°C per full 90 m cell vs irrigated green) and the full price list with CIs |
| GET | `/spillover` | warming by distance band from new built-up land |
| GET | `/presets` | the plan presets used in the app |
| GET | `/cell?lat=&lon=` | one 90 m cell: 2022–2026 anomaly, NDVI, 2023 class shares, residents, district |
| POST | `/receipt` | Heat Receipt for a site: `{geometry: GeoJSON Polygon (WGS84 lon/lat), preset: "housing"}` or `{geometry, plan: {built, trees, irrigated, dry, water}}` (shares sum to 1) |
| POST | `/projects` | as `/receipt` plus `name` (and `note`); computes the receipt on the server and saves it |
| GET | `/projects`, `/projects/{id}` | saved projects with geometry, plan and receipt |
| GET | `/projects.geojson` | all saved projects as one FeatureCollection (add as a layer in QGIS/ArcGIS) |
| GET | `/projects/{id}/overlap` | PostGIS only: hectares and share of the site in persistent hotspots and priority areas, districts touched |
| DELETE | `/projects/{id}` | remove a project |

## OGC API (`/ogc`)

Standard interfaces so GIS software can use HeatPrint without custom code (`api/ogc.py`):

| Standard | Paths | Use |
|---|---|---|
| OGC API – Features, Part 1 core + GeoJSON | `/ogc`, `/ogc/conformance`, `/ogc/collections`, `/ogc/collections/{id}/items?limit=&offset=&bbox=`, `/ogc/collections/{id}/items/{fid}` | Collections `projects` (the register), `districts`, `hotspots`, `priority-areas`. In QGIS: Add WFS / OGC API – Features layer, URL `<server>/ogc` |
| OGC API – Processes, Part 1 core, sync JSON | `/ogc/processes`, `/ogc/processes/heat-receipt`, `POST /ogc/processes/heat-receipt/execution` with `{"inputs": {"geometry": …, "preset": "housing"}}` | The same receipt as `/api/v1/receipt`, for systems that speak OGC Processes (e.g. a permit workflow) |

Not a certified implementation: the endpoints follow the core conformance classes listed at
`/ogc/conformance`; CRS is CRS84 only.

Example:

```bash
curl -X POST http://localhost:8000/api/v1/receipt -H "Content-Type: application/json" \
  -d '{"geometry":{"type":"Polygon","coordinates":[[[69.40,41.22],[69.415,41.22],[69.415,41.23],[69.40,41.23],[69.40,41.22]]]},"preset":"housing"}'
```

## Same numbers as the app

The API reads only the committed app data (`outputs/app/data/meta.js`, `grid.js`, `model.js`,
`vectors.js`), so it needs no `data/` download. It selects cells with the app's rule (cell centre inside
the polygon, more than half the cell mapped) and computes the receipt with `src/receipt.py`, the
Python reference of `app/engine.js`. `tests/test_api.py` runs the browser engine in Node on the real data
for three sites and checks the API matches (on-site change, 90 % range, neighbour bands, affected area,
residents). A save also returns the server's receipt, which the panel shows next to the app's.

## Database

Two interchangeable stores (`api/store.py`), same API either way:

| Store | When | Notes |
|---|---|---|
| SQLite | default (`HP_DB`, default `./api_projects.sqlite3`, git-ignored; `/db/projects.sqlite3` in the single-container image) | One table `projects(id, name, note, created, geometry GeoJSON, plan, receipt)`; bbox filter in Python; no overlap endpoint |
| PostGIS | `HP_DATABASE_URL=postgresql://…` (docker-compose sets it) | Schema `heatprint` (`api/db/schema.sql`): `projects` (geometry in EPSG:4326 plus a generated EPSG:32642 copy, receipt as JSONB with generated columns `onsite_c`, `area_ha`, `residents_affected`, `district`, GiST indexes), reference tables `districts`, `hotspots`, `priority_areas` (EPSG:32642), views `project_overlap` and `district_projects` |

Reference layers are loaded by `python -m api.load_layers` from the committed app data
(`outputs/app/data/vectors.js`, the same polygons the app draws, simplified by 10–20 m; districts total
63,377 ha vs 63,389 ha unsimplified). docker-compose runs it at every start (it replaces those three
tables, never the projects). Tested here against PostgreSQL 16 + PostGIS: `HP_TEST_DATABASE_URL=… pytest
tests/test_api.py` (save, overlap, bbox query, delete).

## Deploy

With PostGIS (recommended on a server):

```bash
docker compose up -d --build
```

Single container with SQLite:

```bash
docker build -f api/Dockerfile -t heatprint .
docker run -d -p 8000:8000 -v heatprint-db:/db --name heatprint heatprint
```

Set `HP_DB_PASSWORD` (environment or a git-ignored `.env`) before the first `docker compose up`; the
database port is bound to 127.0.0.1 only (`HP_DB_PORT`, default 5432; set another port if 5432 is taken,
e.g. by a local Postgres or a Windows reserved range).

Without Docker: `pip install -r api/requirements.txt` then `uvicorn api.main:app --host 0.0.0.0 --port 8000`
from the repo root. The image holds only `api/`, `src/receipt.py` and `outputs/app/` (no pipeline
dependencies). No authentication yet: put it behind a reverse proxy with access control before any
public write access.

Fallback: if the server is not ready, judges use <https://abduloxunov.github.io/artemis-heatprint/> (static).
