import sqlite3
from datetime import datetime, timedelta

import site_config

from .models import SystemSnapshot

_config = site_config.load()
DB_PATH = _config.db
SAMPLE_HOURS = _config.interval / 3600  # time each reading stands for

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def measured_power(consumption_kw, grid_kw, imported_kwh, exported_kwh):
    """(consumption_kw, grid_kw), or (None, None) if the consumption meter was missing.

    The collector stores 0 kW for a missing meter, but leaves its lifetime counters NULL.
    """
    if imported_kwh is None and exported_kwh is None and not grid_kw:
        return None, None
    return consumption_kw, grid_kw


def get_latest_system():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    row = cur.execute("""
        SELECT timestamp,
               production_kw,
               consumption_kw,
               grid_kw,
               production_lifetime_kwh,
               grid_imported_lifetime_kwh,
               grid_exported_lifetime_kwh
        FROM readings
        ORDER BY timestamp DESC
        LIMIT 1
    """).fetchone()

    conn.close()

    if row is None:
        return SystemSnapshot(
            timestamp=None,
            production_kw=0,
            consumption_kw=0,
            grid_kw=0,
            lifetime_solar_kwh=0,
            lifetime_import_kwh=0,
            lifetime_export_kwh=0,
            panel_count=0
        )

    consumption_kw, grid_kw = measured_power(row[2], row[3], row[5], row[6])
    return SystemSnapshot(
        timestamp=row[0],
        production_kw=row[1],
        consumption_kw=consumption_kw,
        grid_kw=grid_kw,
        lifetime_solar_kwh=row[4],
        lifetime_import_kwh=row[5],
        lifetime_export_kwh=row[6],
        panel_count=_get_latest_panel_count()
    )


def _get_latest_panel_count():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    row = cur.execute("""
        SELECT COUNT(*)
        FROM panel_readings
        WHERE timestamp = (SELECT MAX(timestamp) FROM panel_readings)
    """).fetchone()

    conn.close()
    return row[0] if row and row[0] is not None else 0

def get_latest_panels():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
        SELECT
            inverter_serial,
            module_serial,
            model,
            state,
            state_descr,
            ac_power_kw,
            dc_power_kw,
            lifetime_ac_kwh,
            ac_voltage_v,
            ac_current_a,
            dc_voltage_v,
            dc_current_a,
            heatsink_temp_c,
            timestamp
        FROM panel_readings
        WHERE timestamp = (SELECT MAX(timestamp) FROM panel_readings)
        ORDER BY inverter_serial
    """)

    rows = cur.fetchall()
    conn.close()
    return rows


def get_day_history(date_str: str):
    day_start = datetime.fromisoformat(date_str)
    day_end = day_start + timedelta(days=1)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        SELECT timestamp, production_kw, consumption_kw, grid_kw,
               grid_imported_lifetime_kwh, grid_exported_lifetime_kwh
        FROM readings
        WHERE timestamp >= ? AND timestamp < ?
        ORDER BY timestamp ASC
    """, (day_start.timestamp(), day_end.timestamp()))

    rows = cur.fetchall()
    conn.close()

    timestamps = []
    production = []
    consumption = []
    grid = []

    for ts, prod, cons, grd, imp, exp in rows:
        cons, grd = measured_power(cons, grd, imp, exp)
        timestamps.append(ts)
        production.append(prod)
        consumption.append(cons)
        grid.append(grd)

    # --- Energy calculations ---
    interval_hours = SAMPLE_HOURS

    total_production_kwh = sum(p * interval_hours for p in production)
    # Without a consumption meter there is nothing to total
    metered = [(c, g) for c, g in zip(consumption, grid) if c is not None and g is not None]
    no_meter = bool(rows) and not metered
    total_consumption_kwh = sum(c * interval_hours for c, _ in metered)
    total_grid_kwh = sum(g * interval_hours for _, g in metered)

    peak_production_kw = max(production) if production else 0
    peak_consumption_kw = max((c for c, _ in metered), default=0)

    return {
        "timestamps": timestamps,
        "production": production,
        "consumption": consumption,
        "grid": grid,
        "summary": {
            "total_production_kwh": round(total_production_kwh, 3),
            "total_consumption_kwh": None if no_meter else round(total_consumption_kwh, 3),
            "total_grid_kwh": None if no_meter else round(total_grid_kwh, 3),
            "peak_production_kw": round(peak_production_kw, 3),
            "peak_consumption_kw": None if no_meter else round(peak_consumption_kw, 3),
        }
    }

def get_hourly_history(date_str: str):
    day_start = datetime.fromisoformat(date_str)
    day_end = day_start + timedelta(days=1)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        SELECT timestamp, production_kw, consumption_kw, grid_kw,
               grid_imported_lifetime_kwh, grid_exported_lifetime_kwh
        FROM readings
        WHERE timestamp >= ? AND timestamp < ?
        ORDER BY timestamp ASC
    """, (day_start.timestamp(), day_end.timestamp()))

    rows = cur.fetchall()
    conn.close()

    # 24 buckets
    hourly_prod = [0] * 24
    hourly_cons = [0] * 24
    hourly_net  = [0] * 24

    interval_hours = SAMPLE_HOURS
    metered = not rows  # an empty day shows zeros

    for ts, prod, cons, grid, imp, exp in rows:
        hour = datetime.fromtimestamp(ts).hour
        cons, grid = measured_power(cons, grid, imp, exp)

        hourly_prod[hour] += prod * interval_hours
        if cons is None:
            continue
        metered = True
        hourly_cons[hour] += cons * interval_hours
        hourly_net[hour]  += (prod - cons) * interval_hours

    return {
        "hours": [f"{h:02d}" for h in range(24)],
        "production_kwh": [round(v, 3) for v in hourly_prod],
        "consumption_kwh": [round(v, 3) if metered else None for v in hourly_cons],
        "net_kwh": [round(v, 3) if metered else None for v in hourly_net]
    }
