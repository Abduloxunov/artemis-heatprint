# HeatPrint API + app on one server. Build from the repo root:
#   docker build -f api/Dockerfile -t heatprint .
#   docker run -d -p 8000:8000 -v heatprint-db:/db --name heatprint heatprint
# HP_API_ENABLED=0 serves the static app only (same as GitHub Pages).
# With PostGIS: use docker-compose.yml at the repo root instead (db + this image).
FROM python:3.12-slim
WORKDIR /srv
COPY api/requirements.txt api/requirements.txt
RUN pip install --no-cache-dir -r api/requirements.txt
COPY src/__init__.py src/receipt.py src/
COPY api/ api/
COPY outputs/app/ outputs/app/
ENV HP_DB=/db/projects.sqlite3 HP_API_ENABLED=1
RUN mkdir -p /db
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
