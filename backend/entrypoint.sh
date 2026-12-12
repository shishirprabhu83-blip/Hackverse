#!/bin/sh
set -e

echo "Waiting for PostgreSQL to become ready..."
python3 - <<'PY'
import os
import socket
import time
from urllib.parse import urlparse

db_url = os.environ.get("DATABASE_URL", "")
parsed = urlparse(db_url.replace("postgresql+psycopg://", "postgresql://"))
host = parsed.hostname or "db"
port = parsed.port or 5432

for attempt in range(30):
    try:
        with socket.create_connection((host, port), timeout=2):
            print(f"PostgreSQL reachable at {host}:{port}")
            break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit(f"Timed out waiting for PostgreSQL at {host}:{port}")
PY

echo "Running Alembic database migrations..."
alembic upgrade head

echo "Starting FastAPI server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
