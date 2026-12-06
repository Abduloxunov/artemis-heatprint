"""Load the reference layers into PostGIS: districts, persistent hotspots, cooling-priority areas.

    HP_DATABASE_URL=postgresql://user:pass@host:5432/heatprint python -m api.load_layers

Reads the committed app data (outputs/app/data/vectors.js: WGS84 GeoJSON from outputs/*.gpkg and the
district file, simplified by 10–20 m), so it runs inside the API image with no GIS stack. Run after
api/db/schema.sql (docker-compose does both). Replaces the three tables' rows; projects are never touched.
Stored in EPSG:32642.
"""
from __future__ import annotations

import json
import os
import sys

import psycopg

from api.main import read_js

GEOM = "ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 32642))"


def main() -> None:
    url = os.environ.get("HP_DATABASE_URL")
    if not url:
        sys.exit("set HP_DATABASE_URL, e.g. postgresql://heatprint:heatprint@localhost:5432/heatprint")
    V = read_js("vectors")
    dist = [(int(f["properties"].get("code") or k + 1), f["properties"]["district"], json.dumps(f["geometry"]))
            for k, f in enumerate(V["districts"]["features"])]
    hot = [(int(p["hotspot_id"]), p["area_ha"], p["anomaly_c"], p["persistence"], p["district"], json.dumps(f["geometry"]))
           for f in V["hotspots"]["features"] for p in [f["properties"]]]
    pri = [(int(p["rank"]), p["area_ha"], p["residents"], p["anomaly_c"], p["district"], json.dumps(f["geometry"]))
           for f in V["priority"]["features"] for p in [f["properties"]]]
    with psycopg.connect(url) as con, con.cursor() as cur:
        cur.execute("TRUNCATE heatprint.districts, heatprint.hotspots, heatprint.priority_areas")
        cur.executemany(f"INSERT INTO heatprint.districts (code, name, geom) VALUES (%s, %s, {GEOM})", dist)
        cur.executemany(f"""INSERT INTO heatprint.hotspots (hotspot_id, area_ha, anomaly_c, persistence, district, geom)
                            VALUES (%s, %s, %s, %s, %s, {GEOM})""", hot)
        cur.executemany(f"""INSERT INTO heatprint.priority_areas (rank, area_ha, residents, anomaly_c, district, geom)
                            VALUES (%s, %s, %s, %s, %s, {GEOM})""", pri)
    print(f"loaded {len(dist)} districts, {len(hot)} hotspots, {len(pri)} priority areas")


if __name__ == "__main__":
    main()
