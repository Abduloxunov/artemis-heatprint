-- HeatPrint project register on PostGIS. Spec: docs/specs/api.md.
-- Loaded automatically by docker-compose (mounted in /docker-entrypoint-initdb.d) or by hand:
--   psql "$HP_DATABASE_URL" -f api/db/schema.sql
-- Geometry is stored in WGS84 (as the API receives it); areas and overlaps use EPSG:32642 (UTM 42N).

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS heatprint;

-- Saved sites and their Heat Receipts (written by POST /api/v1/projects)
CREATE TABLE IF NOT EXISTS heatprint.projects (
    id          bigserial PRIMARY KEY,
    name        text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    note        text CHECK (note IS NULL OR length(note) <= 2000),
    created     timestamptz NOT NULL DEFAULT now(),
    geom        geometry(MultiPolygon, 4326) NOT NULL,
    geom_utm    geometry(MultiPolygon, 32642) GENERATED ALWAYS AS (ST_Transform(geom, 32642)) STORED,
    plan        jsonb NOT NULL,
    receipt     jsonb NOT NULL,
    -- receipt fields as columns, for SQL, QGIS styling and indexes
    onsite_c            double precision GENERATED ALWAYS AS ((receipt ->> 'onsite_c')::double precision) STORED,
    area_ha             double precision GENERATED ALWAYS AS ((receipt ->> 'area_ha')::double precision) STORED,
    residents_affected  double precision GENERATED ALWAYS AS ((receipt ->> 'residents_affected')::double precision) STORED,
    district            text GENERATED ALWAYS AS (receipt ->> 'district') STORED
);
CREATE INDEX IF NOT EXISTS projects_geom_gix ON heatprint.projects USING gist (geom);
CREATE INDEX IF NOT EXISTS projects_geom_utm_gix ON heatprint.projects USING gist (geom_utm);
CREATE INDEX IF NOT EXISTS projects_created_idx ON heatprint.projects (created DESC);

-- Reference layers from outputs/ (loaded by: python -m api.load_layers)
CREATE TABLE IF NOT EXISTS heatprint.districts (
    code      integer PRIMARY KEY,
    name      text NOT NULL,
    geom      geometry(MultiPolygon, 32642) NOT NULL
);
CREATE TABLE IF NOT EXISTS heatprint.hotspots (
    hotspot_id  integer PRIMARY KEY,
    area_ha     double precision,
    anomaly_c   double precision,
    persistence double precision,
    district    text,
    geom        geometry(MultiPolygon, 32642) NOT NULL
);
CREATE TABLE IF NOT EXISTS heatprint.priority_areas (
    rank        integer PRIMARY KEY,
    area_ha     double precision,
    residents   double precision,
    anomaly_c   double precision,
    district    text,
    geom        geometry(MultiPolygon, 32642) NOT NULL
);
CREATE INDEX IF NOT EXISTS districts_gix ON heatprint.districts USING gist (geom);
CREATE INDEX IF NOT EXISTS hotspots_gix ON heatprint.hotspots USING gist (geom);
CREATE INDEX IF NOT EXISTS priority_gix ON heatprint.priority_areas USING gist (geom);

-- How much of each project lies in persistent hotspots and in cooling-priority areas
CREATE OR REPLACE VIEW heatprint.project_overlap AS
SELECT p.id,
       p.name,
       ST_Area(p.geom_utm) / 1e4 AS site_ha,
       COALESCE((SELECT ST_Area(ST_Intersection(p.geom_utm, ST_Union(h.geom))) / 1e4
                 FROM heatprint.hotspots h WHERE ST_Intersects(h.geom, p.geom_utm)), 0) AS in_hotspots_ha,
       COALESCE((SELECT ST_Area(ST_Intersection(p.geom_utm, ST_Union(a.geom))) / 1e4
                 FROM heatprint.priority_areas a WHERE ST_Intersects(a.geom, p.geom_utm)), 0) AS in_priority_ha,
       (SELECT string_agg(d.name, ', ' ORDER BY ST_Area(ST_Intersection(d.geom, p.geom_utm)) DESC)
        FROM heatprint.districts d WHERE ST_Intersects(d.geom, p.geom_utm)) AS districts
FROM heatprint.projects p;

-- Per-district summary of planned warming (person-degrees is a ranking aid, not a health measure)
CREATE OR REPLACE VIEW heatprint.district_projects AS
SELECT d.code, d.name,
       count(p.id) AS projects,
       COALESCE(sum(p.area_ha), 0) AS planned_ha,
       COALESCE(sum(p.onsite_c * p.area_ha), 0) AS planned_c_ha
FROM heatprint.districts d
LEFT JOIN heatprint.projects p ON ST_Intersects(d.geom, ST_PointOnSurface(p.geom_utm))
GROUP BY d.code, d.name;
