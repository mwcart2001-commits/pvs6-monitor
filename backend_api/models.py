
from pydantic import BaseModel


class SystemSnapshot(BaseModel):
    timestamp: int | None  # None until the first reading
    production_kw: float
    # None when the home has no consumption meter
    consumption_kw: float | None
    grid_kw: float | None
    lifetime_solar_kwh: float | None
    lifetime_import_kwh: float | None
    lifetime_export_kwh: float | None
    panel_count: int


class PanelSnapshot(BaseModel):
    inverter_serial: str
    module_serial: str | None = None
    model: str | None = None
    state: str | None = None
    state_descr: str | None = None

    ac_power_kw: float | None = None
    dc_power_kw: float | None = None
    lifetime_ac_kwh: float | None = None

    ac_voltage_v: float | None = None
    ac_current_a: float | None = None
    dc_voltage_v: float | None = None
    dc_current_a: float | None = None

    heatsink_temp_c: float | None = None

    timestamp: int

    # Added fields
    physical_label: str | None = None
    health_score: float | None = None
    normalized_output: float | None = None
    combined_score: float | None = None
    status: str | None = None

class DayHistory(BaseModel):
    date: str
    system: list[SystemSnapshot]
    panels: list[list[PanelSnapshot]]
