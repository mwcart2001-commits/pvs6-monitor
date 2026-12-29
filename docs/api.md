# 🔌 API Reference

The backend exposes a FastAPI application with structured endpoints.

---

## Base URL
http://<device-ip>:8000/api

Code

---

## Endpoints

### **GET /current**
Returns current system metrics.

### **GET /history**
Returns historical data with optional date filters.

### **POST /ingest**
Collector pushes panel data here.

### **GET /health**
Lightweight health check for systemd.

### **GET /backup/status**
Returns last backup time and status.

---

## Response Formats
All responses use JSON with:

- `timestamp`
- `panel_id`
- `power`
- `voltage`
- `current`
- `status`

---

## Authentication (Optional)
Token‑based authentication can be enabled via configuration.
---

## Energy summary

Energy is computed from the meters' lifetime kWh counters, bucketed in server local time.

**Sign convention:** `grid_kwh` > 0 is net import, < 0 is net export. `consumption_kwh = production_kwh + grid_kwh`.

### `GET /api/summary?period=day|week|month|year&date=YYYY-MM-DD`

| period | range | buckets |
|--------|-------|---------|
| `day` | that calendar day | 24 hours |
| `week` | the 7 days ending on `date` | 7 days |
| `month` | that calendar month | one per day |
| `year` | that calendar year | 12 months |

`date` defaults to today. Returns `buckets` (`label`, `production_kwh`, `grid_kwh`, `consumption_kwh`) and `totals`.

### `GET /api/summary/export?period=...&date=...`

Downloads a CSV with one row per hour: `timestamp_end_of_hour, generation_kwh, grid_kwh, home_use_kwh`.
The 13:00–14:00 hour is stamped `14:00`. Hours with no readings are blank; energy that accrued during a data gap is credited to the first hour with a reading afterwards.
