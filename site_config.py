"""House-specific settings, read from config.toml next to this file.

Copy config.example.toml to config.toml, or let install.sh create it.
config.toml is ignored by git. Environment variables override the file:
PVS6_HOST, PVS6_SERIAL, PVS6_INTERVAL, PVS6_DB, and PVS6_CONFIG (path to the file).
"""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_HOST = "172.27.153.1"
DEFAULT_INTERVAL = 20  # seconds
DEFAULT_DB = str(ROOT / "pvs6_data.db")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class SiteConfig:
    host: str = DEFAULT_HOST
    serial: str | None = None
    interval: int = DEFAULT_INTERVAL
    db: str = DEFAULT_DB
    panels: dict[str, str] = field(default_factory=dict)


def load(path=None, env=None) -> SiteConfig:
    """Read settings. A missing file is fine: defaults apply and panels are unlabelled."""
    env = os.environ if env is None else env
    path = Path(path or env.get("PVS6_CONFIG") or ROOT / "config.toml")

    try:
        # utf-8-sig: Windows editors may add a byte-order mark, which tomllib rejects
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as e:
        raise ConfigError(f"Could not read {path}: {e}") from e

    pvs6 = data.get("pvs6", {})
    panels = data.get("panels", {})
    if not isinstance(pvs6, dict) or not isinstance(panels, dict):
        raise ConfigError(f"{path}: [pvs6] and [panels] must be sections")

    raw_interval = env.get("PVS6_INTERVAL") or pvs6.get("interval", DEFAULT_INTERVAL)
    try:
        interval = int(raw_interval)
    except (TypeError, ValueError):
        interval = 0
    if interval < 1:
        raise ConfigError(f"interval must be a whole number of seconds, got {raw_interval!r}")

    return SiteConfig(
        host=str(env.get("PVS6_HOST") or pvs6.get("host") or DEFAULT_HOST),
        serial=str(env.get("PVS6_SERIAL") or pvs6.get("serial") or "") or None,
        interval=interval,
        db=env.get("PVS6_DB") or DEFAULT_DB,
        panels={str(k): str(v) for k, v in panels.items()},
    )
