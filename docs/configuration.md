# Configuration

Everything specific to one house is in `config.toml`, in the app folder. `install.sh` creates it. Git ignores it. `config.example.toml` shows the format.

| Setting | Meaning |
| --- | --- |
| `[pvs6] host` | PVS6 IP address |
| `[pvs6] serial` | PVS6 serial number, used to log in |
| `[pvs6] interval` | Seconds between readings (default 20). Changing it later skews daily charts of older days. |
| `[panels]` | Inverter serial = position. `R1C2` is row 1, column 2. |

The PVS6 does not know where panels are on the roof, so the installer numbers them in serial order. A panel missing from the list still appears, in a last row, under the end of its serial number.

After a change:

```bash
sudo systemctl restart pvs6-collector pvs6-api
```

The environment variables `PVS6_HOST`, `PVS6_SERIAL`, `PVS6_INTERVAL` and `PVS6_DB` override the file. Command-line options override both.
