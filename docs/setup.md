# Setup

Needs a Raspberry Pi with the current Raspberry Pi OS (64-bit) and network access to the PVS6.

Starting from a blank memory card? Use the [step-by-step guide](setup-guide.md) instead.

1. Find the PVS6 IP address in your router's device list. Firmware older than build 61840 answers only on its LAN1 port, at `172.27.153.1`.
2. Install:

    ```bash
    git clone https://github.com/mwcart2001-commits/pvs6-monitor.git
    cd pvs6-monitor
    bash install.sh
    ```

3. Open the address the installer prints.
4. Put your panels in their real positions: see [configuration](configuration.md).

## What the installer sets up

| Unit | Purpose |
| --- | --- |
| `pvs6-collector.service` | Reads the PVS6 into `pvs6_data.db` |
| `pvs6-api.service` | API on `127.0.0.1:8000` |
| `pvs6-backup.timer` | Database backup at 02:30 into `backups/` |
| `pvs6-onedrive.timer` | Optional: upload to OneDrive at 04:30 |
| `caddy.service` | Web page on port 80, from `/var/www/pvs6` |

The templates are in `deploy/`. A system file that gets replaced is kept as `<file>.bak-<timestamp>`.

## Optional steps

The installer offers both. To add one later, run `bash install.sh` again.

**Failure emails.** You get an email if the backup or the OneDrive upload fails. Gmail needs an [app password](https://myaccount.google.com/apppasswords). Settings are kept only if the test email goes out, in `~/.config/pvs6/alert.env`. Nothing can be sent if the Pi is off or offline.

**OneDrive.** Uploads each backup to the folder `pvs6-monitor-backups`, then deletes copies older than 14 days, always keeping the newest 7. You sign in once through `rclone`, and the installer explains how. To see what would be deleted: `scripts/backup/sync_onedrive.sh --dry-run`.

Try them now:

```bash
sudo systemctl start pvs6-backup pvs6-onedrive
journalctl -u pvs6-backup -u pvs6-onedrive -n 40
```

To turn OneDrive off: `sudo systemctl disable --now pvs6-onedrive.timer && sudo rm /etc/systemd/system/pvs6-onedrive.*`

## Updating

```bash
cd ~/pvs6-monitor
bash update.sh
```

It pulls the latest code, then rebuilds the dashboard, restarts a service or runs the full installer, depending on what changed. The first run may use the full installer. If an update fails, run it again.

`config.toml` and the database are left alone.

## Logs

```bash
journalctl -u pvs6-collector -f
journalctl -u pvs6-api -f
```
