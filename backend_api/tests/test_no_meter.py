"""Homes without a consumption meter: solar works, the rest is None instead of an error."""

from datetime import date, datetime, timedelta

import pvs6
import pytest
from backend_api import main, queries, summary
from fastapi.testclient import TestClient

DAY = datetime(2026, 6, 1)


@pytest.fixture
def api(tmp_path, monkeypatch):
    """Returns make(metered, rows) -> (client, connection) on a fresh collector database."""
    db = str(tmp_path / "t.db")
    monkeypatch.setattr(queries, "DB_PATH", db)
    conn = pvs6.init_db(db)

    def make(metered, hours=range(9, 13)):
        for i, h in enumerate(hours):
            pvs6.store_reading(conn, {
                "timestamp": (DAY + timedelta(hours=h, minutes=30)).timestamp(),
                "production_kw": 2.0,
                "grid_kw": -0.5 if metered else 0.0,
                "consumption_kw": 1.5 if metered else 0.0,
                "production_lifetime_kwh": 100.0 + 2 * i,
                "grid_imported_lifetime_kwh": 50.0 if metered else None,
                "grid_exported_lifetime_kwh": 20.0 + 0.5 * i if metered else None,
            })
        return TestClient(main.app), conn

    yield make
    conn.close()


SUMMARIES = ["daily?date=2026-06-01", "weekly?date=2026-06-01",
             "monthly?date=2026-06-01", "yearly?date=2026"]


@pytest.mark.parametrize("path", SUMMARIES)
@pytest.mark.parametrize("metered", [True, False])
def test_period_totals(api, path, metered):
    client, _ = api(metered)
    r = client.get(f"/api/summary/{path}")
    assert r.status_code == 200
    assert r.json() == {
        "production_kwh": 6.0,
        "consumption_kwh": 4.5 if metered else None,
        "grid_import_kwh": 0.0 if metered else None,
        "grid_export_kwh": 1.5 if metered else None,
        "net_kwh": 1.5 if metered else None,
    }


@pytest.mark.parametrize("metered", [True, False])
def test_current(api, metered):
    client, _ = api(metered)
    r = client.get("/api/current")
    assert r.status_code == 200
    got = r.json()
    assert got["production_kw"] == 2.0
    assert (got["consumption_kw"], got["grid_kw"]) == ((1.5, -0.5) if metered else (None, None))
    system = client.get("/api/system/current").json()
    assert (system["load_kw"], system["net_kw"]) == ((1.5, 0.5) if metered else (None, None))


def test_empty_database(api):
    client, _ = api(True, hours=[])
    r = client.get("/api/current")
    assert r.status_code == 200
    assert r.json()["timestamp"] is None


@pytest.mark.parametrize("metered", [True, False])
def test_day_history(api, metered):
    client, _ = api(metered)
    day = client.get("/api/history/day?date=2026-06-01").json()
    assert day["production"] == [2.0] * 4
    assert day["consumption"] == [1.5 if metered else None] * 4
    assert (day["summary"]["total_consumption_kwh"] is None) is not metered
    hourly = client.get("/api/history/day/hourly?date=2026-06-01").json()
    assert hourly["production_kwh"][10] > 0
    assert (hourly["consumption_kwh"][10] is None) is not metered
    assert (hourly["net_kwh"][10] is None) is not metered


@pytest.mark.parametrize("period", summary.PERIODS)
def test_energy_summary(api, period):
    _, conn = api(False)
    got = summary.summary(conn, period, date(2026, 6, 1))
    assert got["totals"] == {"production_kwh": 6.0, "grid_kwh": None, "consumption_kwh": None}
    assert all(b["grid_kwh"] is None and b["consumption_kwh"] is None for b in got["buckets"])


def test_csv_leaves_unmeasured_columns_empty(api):
    _, conn = api(False)
    assert summary.hourly_csv(conn, "day", date(2026, 6, 1)).splitlines()[11] == "2026-06-01 11:00,2.000,,"


def test_one_reading_without_meter_does_not_blank_a_metered_day(api):
    client, conn = api(True)
    conn.execute("UPDATE readings SET grid_kw = 0, consumption_kw = 0, grid_imported_lifetime_kwh = NULL,"
                 " grid_exported_lifetime_kwh = NULL WHERE id = 2")
    conn.commit()
    hourly = client.get("/api/history/day/hourly?date=2026-06-01").json()
    assert hourly["consumption_kwh"][11] > 0
    totals = summary.summary(conn, "day", date(2026, 6, 1))["totals"]
    assert totals["consumption_kwh"] == pytest.approx(4.5)
