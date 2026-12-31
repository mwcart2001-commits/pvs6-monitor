import tomllib

import pvs6
import pytest
import site_config
from scripts import make_config


def write(tmp_path, text):
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


SAMPLE = '[pvs6]\nhost = "10.0.0.5"\nserial = "ZT1"\ninterval = 30\n[panels]\n"E1" = "R1C1"\n'


def test_reads_file(tmp_path):
    cfg = site_config.load(write(tmp_path, SAMPLE), env={})
    assert (cfg.host, cfg.serial, cfg.interval) == ("10.0.0.5", "ZT1", 30)
    assert cfg.panels == {"E1": "R1C1"}


def test_missing_file_uses_defaults(tmp_path):
    cfg = site_config.load(tmp_path / "none.toml", env={})
    assert cfg == site_config.SiteConfig()


def test_environment_overrides_file(tmp_path):
    cfg = site_config.load(write(tmp_path, SAMPLE), env={"PVS6_HOST": "10.9.9.9", "PVS6_INTERVAL": "15"})
    assert (cfg.host, cfg.interval, cfg.serial) == ("10.9.9.9", 15, "ZT1")


def test_accepts_byte_order_mark(tmp_path):
    assert site_config.load(write(tmp_path, "\ufeff" + SAMPLE), env={}).host == "10.0.0.5"


@pytest.mark.parametrize("text", ["[pvs6\n", "[pvs6]\ninterval = 0\n", '[pvs6]\ninterval = "x"\n', "panels = 3\n"])
def test_bad_file_is_reported(tmp_path, text):
    with pytest.raises(site_config.ConfigError):
        site_config.load(write(tmp_path, text), env={})


@pytest.mark.parametrize("argv, host", [
    (["collect"], "10.0.0.5"),
    (["--host", "1.1.1.1", "collect"], "1.1.1.1"),
    (["collect", "--host", "2.2.2.2"], "2.2.2.2"),
])
def test_collect_uses_config_unless_overridden(tmp_path, monkeypatch, argv, host):
    for name in ("PVS6_HOST", "PVS6_SERIAL", "PVS6_INTERVAL", "PVS6_DB"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PVS6_CONFIG", str(write(tmp_path, SAMPLE)))
    args = pvs6.build_parser().parse_args(argv)
    assert (args.host, args.serial, args.interval) == (host, "ZT1", 30)


def test_generated_config_round_trips():
    data = tomllib.loads(make_config.render("10.0.0.5", "ZT1", [f"E{i:02}" for i in range(9)]))
    assert data["pvs6"] == {"host": "10.0.0.5", "serial": "ZT1", "interval": 20}
    assert data["panels"]["E00"] == "R1C1"
    assert data["panels"]["E08"] == "R2C1"
