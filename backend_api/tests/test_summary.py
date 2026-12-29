import sqlite3
from datetime import date, datetime

import pytest

from backend_api import summary


def make_db(rows):
    """rows: (local datetime, prod_lt, imp_lt, exp_lt)"""
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE readings (timestamp INTEGER, production_lifetime_kwh REAL,"
        " grid_imported_lifetime_kwh REAL, grid_exported_lifetime_kwh REAL)"
    )
    conn.executemany(
        "INSERT INTO readings VALUES (?,?,?,?)",
        [(int(t.timestamp()), p, i, e) for t, p, i, e in rows],
    )
    return conn


def test_hourly_end_stamp_and_sign():
    conn = make_db([
        (datetime(2026, 6, 1, 9, 30), 100.0, 50.0, 20.0),   # baseline
        (datetime(2026, 6, 1, 10, 30), 101.5, 50.0, 21.0),  # prod 1.5, export 1.0
        (datetime(2026, 6, 1, 11, 30), 101.5, 50.8, 21.0),  # import 0.8
    ])
    rows = summary.hourly_energy(conn, datetime(2026, 6, 1, 10), datetime(2026, 6, 1, 12))
    assert [r["end"] for r in rows] == [datetime(2026, 6, 1, 11), datetime(2026, 6, 1, 12)]
    assert rows[0]["production_kwh"] == pytest.approx(1.5)
    assert rows[0]["grid_kwh"] == pytest.approx(-1.0)            # exporting -> negative
    assert rows[0]["consumption_kwh"] == pytest.approx(0.5)      # prod + grid
    assert rows[1]["grid_kwh"] == pytest.approx(0.8)             # importing -> positive
    assert rows[1]["consumption_kwh"] == pytest.approx(0.8)


def test_gap_energy_lands_in_next_reading_hour_and_totals_hold():
    conn = make_db([
        (datetime(2026, 6, 1, 9, 30), 100.0, 0.0, 0.0),
        (datetime(2026, 6, 1, 13, 30), 104.0, 0.0, 0.0),
    ])
    rows = summary.hourly_energy(conn, datetime(2026, 6, 1, 10), datetime(2026, 6, 1, 14))
    assert [r["production_kwh"] for r in rows] == [None, None, None, pytest.approx(4.0)]


def test_counter_reset_never_negative():
    conn = make_db([
        (datetime(2026, 6, 1, 9, 30), 100.0, 0.0, 0.0),
        (datetime(2026, 6, 1, 10, 30), 5.0, 0.0, 0.0),
    ])
    rows = summary.hourly_energy(conn, datetime(2026, 6, 1, 10), datetime(2026, 6, 1, 11))
    assert rows[0]["production_kwh"] == 0.0


def test_period_shapes():
    conn = make_db([(datetime(2026, 2, 1), 0.0, 0.0, 0.0), (datetime(2026, 2, 20, 12), 10.0, 0.0, 0.0)])
    d = date(2026, 2, 20)
    assert len(summary.summary(conn, "day", d)["buckets"]) == 24
    assert len(summary.summary(conn, "week", d)["buckets"]) == 7
    assert len(summary.summary(conn, "month", d)["buckets"]) == 28
    y = summary.summary(conn, "year", d)
    assert len(y["buckets"]) == 12
    assert y["totals"]["production_kwh"] == pytest.approx(10.0)


def test_year_shortcut_matches_hourly_totals():
    rows = [(datetime(2026, 1 + i // 28, 1 + i % 28, 9, 30), 100 + i * 2.0, i * 1.5, i * 0.5)
            for i in range(70, 330)]
    rows.append((datetime(2026, 6, 30, 23, 50), 0.0, 0.0, 0.0))  # stray low sample
    rows.append((datetime(2026, 6, 30, 23, 40), 100 + 167 * 2.0, 167 * 1.5, 167 * 0.5))
    conn = make_db(rows)
    fast = summary._monthly_energy(conn, 2026)
    slow = summary._group(
        summary.hourly_energy(conn, datetime(2026, 1, 1), datetime(2027, 1, 1)),
        lambda e: ((e - summary.timedelta(seconds=1)).strftime("%Y-%m"), e))
    assert [b["label"] for b in fast] == [b["label"] for b in slow]
    for f, s in zip(fast, slow):
        for k in ("production_kwh", "grid_kwh", "consumption_kwh"):
            assert f[k] == pytest.approx(s[k])


def test_year_falls_back_to_hourly_after_counter_reset():
    conn = make_db([
        (datetime(2026, 3, 1, 9, 30), 100.0, 0.0, 0.0),
        (datetime(2026, 3, 2, 9, 30), 110.0, 0.0, 0.0),
        (datetime(2026, 4, 2, 9, 30), 1.0, 0.0, 0.0),
        (datetime(2026, 4, 3, 9, 30), 4.0, 0.0, 0.0),
    ])
    assert summary._monthly_energy(conn, 2026) is None
    assert summary.summary(conn, "year", date(2026, 5, 1))["totals"]["production_kwh"] == pytest.approx(13.0)


def test_night_standby_drops_are_counted_and_all_views_agree():
    # Rises by day, then loses 0.01 kWh each night, like the real meter.
    rows, value = [], 1000.0
    start = datetime(2026, 9, 1)
    for h in range(24 * 60):
        t = start + summary.timedelta(hours=h, minutes=30)
        if 9 <= t.hour < 16:
            value += 0.5
        elif t.hour in (21, 23):
            value -= 0.01
        rows.append((t, value, 0.0, 0.0))
        rows.append((t + summary.timedelta(minutes=20), value, 0.0, 0.0))
    conn = make_db(rows)
    expected = value - 1000.0

    def total(period, d):
        return summary.summary(conn, period, d)["totals"]["production_kwh"]

    days = sum(total("day", (start + summary.timedelta(days=i)).date()) for i in range(60))
    months = total("month", date(2026, 9, 1)) + total("month", date(2026, 10, 1))
    csv_rows = summary.hourly_csv(conn, "year", date(2026, 9, 1)).splitlines()[1:]
    csv_total = sum(float(x.split(",")[1] or 0) for x in csv_rows)
    for got in (days, months, total("year", date(2026, 9, 1)), csv_total):
        assert got == pytest.approx(expected, abs=0.01)


def test_csv_header_and_rows():
    conn = make_db([(datetime(2026, 6, 1, 9, 30), 1.0, 0.0, 0.0), (datetime(2026, 6, 1, 10, 30), 2.0, 0.0, 0.0)])
    lines = summary.hourly_csv(conn, "day", date(2026, 6, 1)).splitlines()
    assert lines[0] == "timestamp_end_of_hour,generation_kwh,grid_kwh,home_use_kwh"
    assert len(lines) == 25
    assert lines[11] == "2026-06-01 11:00,1.000,0.000,1.000"
