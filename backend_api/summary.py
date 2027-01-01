"""Energy summaries (day / week / month / year) and hourly CSV export.

Energy is derived from the meters' *lifetime kWh counters* (monotonic), not by
integrating kW samples, so it stays accurate whatever the polling interval.

Sign convention (matches the collector in pvs6.py):
    grid_kwh  > 0  -> net import from the grid
    grid_kwh  < 0  -> net export to the grid
    consumption_kwh = production_kwh + grid_kwh

Without a consumption meter, grid and consumption are None.

All times are the server's local time. Each hourly row is stamped with the
*end* of its hour (the hour 13:00-14:00 is stamped 14:00).
"""

import csv
import io
import sqlite3
from calendar import monthrange
from datetime import date, datetime, timedelta

PERIODS = ("day", "week", "month", "year")

# (column, output key) pairs; grid is derived from import - export.
_COUNTERS = (
    "production_lifetime_kwh",
    "grid_imported_lifetime_kwh",
    "grid_exported_lifetime_kwh",
)

# The production counter really does tick down slightly at night (about 0.01 kWh,
# most likely inverter standby draw). Drops up to this size count as negative
# energy; anything larger is treated as a meter reset.
_MAX_DROP_KWH = 1.0


def period_range(period: str, anchor: date) -> tuple[datetime, datetime]:
    """Local [start, end) for the period containing/ending at `anchor`.

    day   -> the calendar day
    week  -> the 7 days ending on `anchor` (rolling)
    month -> the calendar month
    year  -> the calendar year
    """
    if period == "day":
        start = datetime(anchor.year, anchor.month, anchor.day)
        return start, start + timedelta(days=1)
    if period == "week":
        end = datetime(anchor.year, anchor.month, anchor.day) + timedelta(days=1)
        return end - timedelta(days=7), end
    if period == "month":
        start = datetime(anchor.year, anchor.month, 1)
        days = monthrange(anchor.year, anchor.month)[1]
        return start, start + timedelta(days=days)
    if period == "year":
        return datetime(anchor.year, 1, 1), datetime(anchor.year + 1, 1, 1)
    raise ValueError(f"unknown period: {period!r}")


def _no_meter(conn: sqlite3.Connection, start_ts: int, end_ts: int) -> bool:
    """True if [start_ts, end_ts) has readings but none from a consumption meter."""
    in_period = "SELECT 1 FROM readings WHERE timestamp >= ? AND timestamp < ?"
    grid = " AND (grid_imported_lifetime_kwh IS NOT NULL OR grid_exported_lifetime_kwh IS NOT NULL)"
    args = (start_ts, end_ts)
    return (conn.execute(in_period + " LIMIT 1", args).fetchone() is not None
            and conn.execute(in_period + grid + " LIMIT 1", args).fetchone() is None)


def hourly_energy(conn: sqlite3.Connection, start: datetime, end: datetime) -> list[dict]:
    """One row per hour in [start, end), stamped with the end of the hour.

    Hours with no readings have None for all energy fields. Energy that
    accrued during a data gap is credited to the first hour that has a
    reading after the gap, so totals stay correct.
    """
    start_ts = int(start.timestamp())
    end_ts = int(end.timestamp())
    first_hour = start_ts // 3600 * 3600

    rows = conn.execute(
        """
        SELECT timestamp / 3600 * 3600 AS hour_ts,
               MIN(production_lifetime_kwh), MAX(production_lifetime_kwh),
               MIN(grid_imported_lifetime_kwh), MAX(grid_imported_lifetime_kwh),
               MIN(grid_exported_lifetime_kwh), MAX(grid_exported_lifetime_kwh)
        FROM readings
        WHERE timestamp >= ? AND timestamp < ?
        GROUP BY hour_ts
        ORDER BY hour_ts
        """,
        (start_ts, end_ts),
    ).fetchall()
    by_hour = {r[0]: r[1:] for r in rows}

    # MAX within an hour stands for the value at the hour's end (counters only
    # rise, apart from tiny night-time drops). Per counter, remember the last value seen to diff against.
    # Without a meter, skip the grid counters: looking for one would scan every reading.
    no_meter = _no_meter(conn, start_ts, end_ts)
    last = [None if no_meter and c != _COUNTERS[0] else _counter_before(conn, c, start_ts)
            for c in _COUNTERS]

    out = []
    hour_ts = first_hour
    while hour_ts < end_ts:
        hour_end = datetime.fromtimestamp(hour_ts + 3600)
        row = by_hour.get(hour_ts)
        deltas = [None, None, None]
        if row:
            for i in range(3):
                lo, hi = row[2 * i], row[2 * i + 1]
                if hi is None:
                    continue
                prev = last[i] if last[i] is not None else lo
                change = hi - prev
                deltas[i] = change if change >= -_MAX_DROP_KWH else 0.0  # reset
                last[i] = hi
        prod, imp, exp = deltas
        if prod is None and imp is None and exp is None:
            out.append({"end": hour_end, "production_kwh": None,
                        "grid_kwh": None, "consumption_kwh": None})
        elif no_meter:
            out.append({"end": hour_end, "production_kwh": prod,
                        "grid_kwh": None, "consumption_kwh": None})
        else:
            prod, imp, exp = prod or 0.0, imp or 0.0, exp or 0.0
            grid = imp - exp
            out.append({"end": hour_end, "production_kwh": prod,
                        "grid_kwh": grid, "consumption_kwh": prod + grid})
        hour_ts += 3600
    return out


def _round(v):
    return None if v is None else round(v, 3)


def _group(rows: list[dict], key_fn) -> list[dict]:
    """Sum hourly rows into buckets, preserving order."""
    buckets: dict[str, dict] = {}
    for r in rows:
        key, end = key_fn(r["end"])
        b = buckets.setdefault(key, {"label": key, "end": end, "production_kwh": 0.0,
                                     "grid_kwh": 0.0, "consumption_kwh": 0.0})
        b["end"] = end
        for f in ("production_kwh", "grid_kwh", "consumption_kwh"):
            b[f] += r[f] or 0.0
    return list(buckets.values())


def _counter_before(conn: sqlite3.Connection, column: str, ts: int):
    """Counter value as of `ts`: the MAX within the last hour that has readings.

    Using the hour's MAX (as hourly_energy does) ignores a stray low sample.
    """
    row = conn.execute(
        f"SELECT timestamp FROM readings WHERE timestamp < ? AND {column} IS NOT NULL "
        "ORDER BY timestamp DESC LIMIT 1", (ts,)).fetchone()
    if row is None:
        return None
    return conn.execute(
        f"SELECT MAX({column}) FROM readings WHERE timestamp >= ? AND timestamp < ?",
        (row[0] // 3600 * 3600, ts)).fetchone()[0]


def _first_counter(conn: sqlite3.Connection, column: str, start_ts: int, end_ts: int):
    """Lowest value in the first hour with readings (used when there is no baseline)."""
    row = conn.execute(
        f"SELECT timestamp FROM readings WHERE timestamp >= ? AND timestamp < ? "
        f"AND {column} IS NOT NULL ORDER BY timestamp LIMIT 1", (start_ts, end_ts)).fetchone()
    if row is None:
        return None
    return conn.execute(
        f"SELECT MIN({column}) FROM readings WHERE timestamp >= ? AND timestamp < ?",
        (row[0], row[0] // 3600 * 3600 + 3600)).fetchone()[0]


def _monthly_energy(conn: sqlite3.Connection, year: int) -> list[dict] | None:
    """Monthly rows for a year, reading only the counters at month boundaries.

    Much cheaper than scanning a year of readings. Returns None if a counter
    went backwards (meter reset), so the caller can use the hourly method.
    """
    starts = [datetime(year, m, 1) for m in range(1, 13)] + [datetime(year + 1, 1, 1)]
    edges = [int(d.timestamp()) for d in starts]
    deltas = []
    no_meter = _no_meter(conn, edges[0], edges[-1])
    for column in _COUNTERS:
        if no_meter and column != _COUNTERS[0]:
            deltas.append([0.0] * 12)  # summary() blanks these
            continue
        values = [_counter_before(conn, column, ts) for ts in edges]
        out = []
        for i in range(12):
            lo, hi = values[i], values[i + 1]
            if hi is not None and lo is None:
                lo = _first_counter(conn, column, edges[i], edges[i + 1])
            if hi is None:
                out.append(0.0)
            elif hi < lo - _MAX_DROP_KWH:
                return None
            else:
                out.append(hi - lo)
        deltas.append(out)
    rows = []
    for i, (prod, imp, exp) in enumerate(zip(*deltas)):
        grid = imp - exp
        rows.append({"label": starts[i].strftime("%Y-%m"), "end": starts[i + 1],
                     "production_kwh": prod, "grid_kwh": grid, "consumption_kwh": prod + grid})
    return rows


def summary(conn: sqlite3.Connection, period: str, anchor: date) -> dict:
    start, end = period_range(period, anchor)
    monthly = _monthly_energy(conn, anchor.year) if period == "year" else None
    hourly = monthly if monthly is not None else hourly_energy(conn, start, end)

    if period == "day":
        resolution = "hour"
        buckets = [{"label": r["end"].strftime("%H:%M"), "end": r["end"],
                    **{k: r[k] or 0.0 for k in ("production_kwh", "grid_kwh", "consumption_kwh")}}
                   for r in hourly]
    elif period in ("week", "month"):
        resolution = "day"
        # An hour ending exactly at midnight belongs to the day that just ended.
        buckets = _group(hourly, lambda e: (
            (e - timedelta(seconds=1)).strftime("%Y-%m-%d"),
            (e - timedelta(seconds=1)).replace(hour=23, minute=59, second=59)))
    elif monthly is not None:
        resolution = "month"
        buckets = monthly
    else:
        resolution = "month"
        buckets = _group(hourly, lambda e: (
            (e - timedelta(seconds=1)).strftime("%Y-%m"), e))

    totals = {k: _round(sum(r[k] or 0.0 for r in hourly))
              for k in ("production_kwh", "grid_kwh", "consumption_kwh")}
    if _no_meter(conn, int(start.timestamp()), int(end.timestamp())):
        for values in (*buckets, totals):
            values["grid_kwh"] = values["consumption_kwh"] = None
    return {
        "period": period,
        "resolution": resolution,
        "start": start.isoformat(timespec="minutes"),
        "end": end.isoformat(timespec="minutes"),
        "buckets": [{"label": b["label"],
                     "production_kwh": _round(b["production_kwh"]),
                     "grid_kwh": _round(b["grid_kwh"]),
                     "consumption_kwh": _round(b["consumption_kwh"])} for b in buckets],
        "totals": totals,
    }


def hourly_csv(conn: sqlite3.Connection, period: str, anchor: date) -> str:
    start, end = period_range(period, anchor)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["timestamp_end_of_hour", "generation_kwh", "grid_kwh", "home_use_kwh"])
    for r in hourly_energy(conn, start, end):
        w.writerow([r["end"].strftime("%Y-%m-%d %H:%M"),
                    *("" if r[k] is None else f"{r[k]:.3f}"
                      for k in ("production_kwh", "grid_kwh", "consumption_kwh"))])
    return buf.getvalue()
