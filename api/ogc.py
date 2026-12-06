"""OGC API endpoints, so GIS software and city systems can use HeatPrint without custom code.

- OGC API - Features (Part 1 core, GeoJSON): collections projects, districts, hotspots, priority-areas.
  QGIS: Layer > Add Layer > Add WFS / OGC API - Features Layer, URL <server>/ogc.
- OGC API - Processes (Part 1 core, sync JSON): process heat-receipt, the same receipt as /api/v1/receipt.
Read-only reference collections come from the committed app data (WGS84 GeoJSON). Spec: docs/specs/api.md.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from api import main as M

router = APIRouter(prefix="/ogc", tags=["OGC API"])
GEOJSON = "application/geo+json"
CONFORMANCE = [
    "http://www.opengis.net/spec/ogcapi-common-1/1.0/conf/core",
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson",
    "http://www.opengis.net/spec/ogcapi-processes-1/1.0/conf/core",
    "http://www.opengis.net/spec/ogcapi-processes-1/1.0/conf/json",
]
REFERENCE = {  # collection id -> (key in outputs/app/data/vectors.js, id property, title, description)
    "districts": ("districts", "code", "Districts of Tashkent",
                  "13 districts with heat statistics (LST, anomaly, hotspot share, residents, NDVI, heat debt)"),
    "hotspots": ("hotspots", "hotspot_id", "Persistent hotspots 2022–2026",
                 "Hot in at least half of the clear summer scenes 2022–2026 (city mean + 1 SD rule)"),
    "priority-areas": ("priority", "rank", "Cooling priority areas",
                       "Hottest inhabited areas with the least green, ranked by person-degrees"),
}


def base(req: Request) -> str:
    return str(req.base_url).rstrip("/") + "/ogc"


def bbox_of(features) -> list[float]:
    xs, ys = [], []

    def walk(c):
        if isinstance(c[0], (int, float)):
            xs.append(c[0]); ys.append(c[1])
        else:
            for k in c:
                walk(k)
    for f in features:
        if f.get("geometry"):
            walk(f["geometry"]["coordinates"])
    return [min(xs), min(ys), max(xs), max(ys)] if xs else [69.1, 41.1, 69.6, 41.5]


def reference_features(cid: str) -> list[dict]:
    key, idp, _, _ = REFERENCE[cid]
    feats = M.read_js("vectors")[key]["features"]
    out = []
    for k, f in enumerate(feats):
        fid = f["properties"].get(idp, k + 1)
        out.append({"type": "Feature", "id": fid, "geometry": f["geometry"], "properties": f["properties"]})
    return out


def collection_meta(req: Request, cid: str) -> dict:
    if cid == "projects":
        title, desc = "Planned projects (Heat Receipts)", "Sites saved through the HeatPrint API with their receipt"
        extent = [69.1088, 41.1482, 69.5391, 41.4324]
    else:
        _, _, title, desc = REFERENCE[cid]
        extent = bbox_of(reference_features(cid))
    b = base(req)
    return {"id": cid, "title": title, "description": desc, "itemType": "feature",
            "crs": ["http://www.opengis.net/def/crs/OGC/1.3/CRS84"],
            "extent": {"spatial": {"bbox": [extent], "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},
            "links": [{"href": f"{b}/collections/{cid}", "rel": "self", "type": "application/json"},
                      {"href": f"{b}/collections/{cid}/items", "rel": "items", "type": GEOJSON}]}


@router.get("")
def landing(req: Request):
    b = base(req)
    return {"title": "HeatPrint OGC API", "description": "Tashkent heat price list and Heat Receipt (Landsat 8/9 "
            "land surface temperature, natural experiments 2018–2022). Surface temperature anomaly, not air temperature.",
            "links": [{"href": b, "rel": "self", "type": "application/json"},
                      {"href": str(req.base_url) + "openapi.json", "rel": "service-desc",
                       "type": "application/vnd.oai.openapi+json;version=3.0"},
                      {"href": str(req.base_url) + "docs", "rel": "service-doc", "type": "text/html"},
                      {"href": f"{b}/conformance", "rel": "conformance", "type": "application/json"},
                      {"href": f"{b}/collections", "rel": "data", "type": "application/json"},
                      {"href": f"{b}/processes", "rel": "http://www.opengis.net/def/rel/ogc/1.0/processes",
                       "type": "application/json"}]}


@router.get("/conformance")
def conformance():
    return {"conformsTo": CONFORMANCE}


@router.get("/collections")
def collections(req: Request):
    ids = ["projects", *REFERENCE]
    return {"collections": [collection_meta(req, c) for c in ids],
            "links": [{"href": f"{base(req)}/collections", "rel": "self", "type": "application/json"}]}


@router.get("/collections/{cid}")
def collection(req: Request, cid: str):
    if cid != "projects" and cid not in REFERENCE:
        raise HTTPException(404, "no such collection")
    return collection_meta(req, cid)


def parse_bbox(bbox: str | None):
    if not bbox:
        return None
    try:
        v = [float(x) for x in bbox.split(",")]
        assert len(v) == 4
        return v
    except (ValueError, AssertionError):
        raise HTTPException(400, "bbox must be minLon,minLat,maxLon,maxLat")


@router.get("/collections/{cid}/items")
def items(req: Request, cid: str, limit: int = Query(100, ge=1, le=10000), offset: int = Query(0, ge=0),
          bbox: str | None = None):
    bb = parse_bbox(bbox)
    if cid == "projects":
        db = M.projects_db()
        feats = [M.project_feature(p) for p in db.list(limit=limit, offset=offset, bbox=bb)]
        matched = db.count() if bb is None else None
    elif cid in REFERENCE:
        allf = reference_features(cid)
        if bb:
            allf = [f for f in allf if _hits(f, bb)]
        matched, feats = len(allf), allf[offset:offset + limit]
    else:
        raise HTTPException(404, "no such collection")
    b = f"{base(req)}/collections/{cid}/items"
    links = [{"href": f"{b}?limit={limit}&offset={offset}", "rel": "self", "type": GEOJSON}]
    if len(feats) == limit:
        links.append({"href": f"{b}?limit={limit}&offset={offset + limit}", "rel": "next", "type": GEOJSON})
    body = {"type": "FeatureCollection", "features": feats, "numberReturned": len(feats), "links": links}
    if matched is not None:
        body["numberMatched"] = matched
    return JSONResponse(body, media_type=GEOJSON)


def _hits(f, bb) -> bool:
    x0, y0, x1, y1 = bbox_of([f])
    return not (x1 < bb[0] or x0 > bb[2] or y1 < bb[1] or y0 > bb[3])


@router.get("/collections/{cid}/items/{fid}")
def item(cid: str, fid: str):
    if cid == "projects":
        try:
            p = M.projects_db().get(int(fid))
        except ValueError:
            p = None
        if p is None:
            raise HTTPException(404, "no such feature")
        return JSONResponse(M.project_feature(p), media_type=GEOJSON)
    if cid not in REFERENCE:
        raise HTTPException(404, "no such collection")
    for f in reference_features(cid):
        if str(f["id"]) == fid:
            return JSONResponse(f, media_type=GEOJSON)
    raise HTTPException(404, "no such feature")


PROCESS = {
    "id": "heat-receipt", "version": M.VERSION, "title": "Heat Receipt",
    "description": "Expected change in summer land surface temperature on a planned site and around it, residents "
                   "affected and the tree canopy needed to stay heat-neutral, from the Tashkent heat price list.",
    "jobControlOptions": ["sync-execute"], "outputTransmission": ["value"],
    "inputs": {
        "geometry": {"title": "Site", "description": "GeoJSON Polygon or MultiPolygon, WGS84 lon/lat",
                     "schema": {"type": "object", "contentMediaType": "application/geo+json"}},
        "preset": {"title": "Plan preset", "minOccurs": 0,
                   "schema": {"type": "string", "enum": ["housing", "dense", "green_built", "park", "abandon"]}},
        "plan": {"title": "Planned class shares", "minOccurs": 0,
                 "description": "built, trees, irrigated, dry, water; sum 1. Give plan or preset.",
                 "schema": {"type": "object", "properties": {k: {"type": "number", "minimum": 0, "maximum": 1}
                                                              for k in ("built", "trees", "irrigated", "dry", "water")}}},
    },
    "outputs": {"receipt": {"title": "Heat Receipt", "schema": {"type": "object"}}},
}


@router.get("/processes")
def processes(req: Request):
    b = base(req)
    summary = {k: PROCESS[k] for k in ("id", "version", "title", "description", "jobControlOptions", "outputTransmission")}
    summary["links"] = [{"href": f"{b}/processes/heat-receipt", "rel": "self", "type": "application/json"}]
    return {"processes": [summary], "links": [{"href": f"{b}/processes", "rel": "self", "type": "application/json"}]}


@router.get("/processes/{pid}")
def process(req: Request, pid: str):
    if pid != "heat-receipt":
        raise HTTPException(404, "no such process")
    b = base(req)
    return {**PROCESS, "links": [{"href": f"{b}/processes/heat-receipt/execution",
                                  "rel": "http://www.opengis.net/def/rel/ogc/1.0/execute", "type": "application/json"}]}


@router.post("/processes/{pid}/execution")
def execute(pid: str, body: dict):
    if pid != "heat-receipt":
        raise HTTPException(404, "no such process")
    inputs = body.get("inputs") or {}
    try:
        req = M.ReceiptRequest(**{k: inputs.get(k) for k in ("geometry", "preset", "plan") if k in inputs})
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"invalid inputs: {e}")
    return {"receipt": M.compute(req)}
