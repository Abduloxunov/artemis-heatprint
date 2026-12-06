"""Project register storage for the API: SQLite by default, PostGIS when HP_DATABASE_URL is set.

Both stores expose the same methods and return the same project dicts, so api/main.py does not
care which one runs. PostGIS adds spatial queries (overlap with hotspots and priority areas).
Schema: api/db/schema.sql.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path


class SQLiteStore:
    kind = "sqlite"

    def __init__(self, path: Path):
        self.path = Path(path)

    def _con(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path)
        con.execute("""CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, note TEXT,
            created REAL NOT NULL, geometry TEXT NOT NULL, plan TEXT NOT NULL, receipt TEXT NOT NULL)""")
        return con

    @staticmethod
    def _row(r) -> dict:
        return {"id": r[0], "name": r[1], "note": r[2],
                "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(r[3])),
                "geometry": json.loads(r[4]), "plan": json.loads(r[5]), "receipt": json.loads(r[6])}

    def add(self, name, note, geometry, plan, receipt) -> dict:
        with self._con() as con:
            cur = con.execute("INSERT INTO projects (name, note, created, geometry, plan, receipt) VALUES (?,?,?,?,?,?)",
                              (name, note, time.time(), json.dumps(geometry), json.dumps(plan), json.dumps(receipt)))
            return self._row(con.execute("SELECT * FROM projects WHERE id = ?", (cur.lastrowid,)).fetchone())

    def list(self, limit: int = 50, offset: int = 0, bbox=None) -> list[dict]:
        with self._con() as con:
            rows = con.execute("SELECT * FROM projects ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
        out = [self._row(r) for r in rows]
        if bbox:  # no spatial index in SQLite: filter by the geometry's bounds
            out = [p for p in out if _bbox_hits(p["geometry"], bbox)]
        return out

    def count(self) -> int:
        with self._con() as con:
            return con.execute("SELECT count(*) FROM projects").fetchone()[0]

    def get(self, pid: int) -> dict | None:
        with self._con() as con:
            r = con.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
        return None if r is None else self._row(r)

    def delete(self, pid: int) -> bool:
        with self._con() as con:
            return con.execute("DELETE FROM projects WHERE id = ?", (pid,)).rowcount > 0

    def overlap(self, pid: int):
        return None  # spatial overlap needs PostGIS


class PostgisStore:
    kind = "postgis"
    COLS = "id, name, note, created, ST_AsGeoJSON(geom)::text, plan, receipt"

    def __init__(self, url: str):
        import psycopg  # only needed in PostGIS mode
        self.psycopg = psycopg
        self.url = url
        with self._con() as con:  # fail early with a clear message if the schema is missing
            con.execute("SELECT 1 FROM heatprint.projects LIMIT 1")

    def _con(self):
        return self.psycopg.connect(self.url, autocommit=True)

    @staticmethod
    def _row(r) -> dict:
        return {"id": r[0], "name": r[1], "note": r[2],
                "created": r[3].strftime("%Y-%m-%dT%H:%M:%SZ") if hasattr(r[3], "strftime") else str(r[3]),
                "geometry": json.loads(r[4]), "plan": r[5], "receipt": r[6]}

    def add(self, name, note, geometry, plan, receipt) -> dict:
        with self._con() as con:
            r = con.execute(
                f"""INSERT INTO heatprint.projects (name, note, geom, plan, receipt)
                    VALUES (%s, %s, ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)), %s::jsonb, %s::jsonb)
                    RETURNING {self.COLS}""",
                (name, note, json.dumps(geometry), json.dumps(plan), json.dumps(receipt))).fetchone()
        return self._row(r)

    def list(self, limit: int = 50, offset: int = 0, bbox=None) -> list[dict]:
        q, args = f"SELECT {self.COLS} FROM heatprint.projects", []
        if bbox:
            q += " WHERE geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)"
            args += list(bbox)
        q += " ORDER BY id DESC LIMIT %s OFFSET %s"
        with self._con() as con:
            return [self._row(r) for r in con.execute(q, args + [limit, offset]).fetchall()]

    def count(self) -> int:
        with self._con() as con:
            return con.execute("SELECT count(*) FROM heatprint.projects").fetchone()[0]

    def get(self, pid: int) -> dict | None:
        with self._con() as con:
            r = con.execute(f"SELECT {self.COLS} FROM heatprint.projects WHERE id = %s", (pid,)).fetchone()
        return None if r is None else self._row(r)

    def delete(self, pid: int) -> bool:
        with self._con() as con:
            return con.execute("DELETE FROM heatprint.projects WHERE id = %s", (pid,)).rowcount > 0

    def overlap(self, pid: int):
        with self._con() as con:
            r = con.execute("""SELECT site_ha, in_hotspots_ha, in_priority_ha, districts
                               FROM heatprint.project_overlap WHERE id = %s""", (pid,)).fetchone()
        if r is None:
            return None
        site, hot, pri, dist = r
        return {"site_ha": round(site, 2), "in_hotspots_ha": round(hot, 2), "in_priority_ha": round(pri, 2),
                "in_hotspots_share": round(hot / site, 3) if site else None,
                "in_priority_share": round(pri / site, 3) if site else None, "districts": dist}


def _bbox_hits(geom: dict, bbox) -> bool:
    xs, ys = [], []

    def walk(c):
        if isinstance(c[0], (int, float)):
            xs.append(c[0]); ys.append(c[1])
        else:
            for k in c:
                walk(k)
    walk(geom["coordinates"])
    return not (max(xs) < bbox[0] or min(xs) > bbox[2] or max(ys) < bbox[1] or min(ys) > bbox[3])


def open_store(database_url: str | None, sqlite_path: Path):
    return PostgisStore(database_url) if database_url else SQLiteStore(sqlite_path)
