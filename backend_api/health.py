import sqlite3
from datetime import datetime

import site_config
from fastapi import APIRouter

router = APIRouter()

_config = site_config.load()
DB_PATH = _config.db  # same file as the collector
MAX_AGE_SECONDS = _config.interval * 2

@router.get("/api/health")
def health_check():
    status = {
        "api": "ok",
        "database": "unknown",
        "collector": "unknown",
        "last_reading_timestamp": None,
        "age_seconds": None,
    }

    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT timestamp FROM readings ORDER BY timestamp DESC LIMIT 1")
        row = cur.fetchone()
        conn.close()

        status["database"] = "ok"

        if row:
            ts = row[0]
            status["last_reading_timestamp"] = ts
            age = datetime.now() - datetime.fromtimestamp(ts)
            status["age_seconds"] = age.total_seconds()

            # Collector freshness check (allow one missed reading)
            if age.total_seconds() < MAX_AGE_SECONDS:
                status["collector"] = "ok"
            else:
                status["collector"] = "stale"
        else:
            status["collector"] = "no_data"

    except Exception as e:  # noqa: BLE001
        status["database"] = f"error: {e}"

    return status
