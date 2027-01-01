# Set up a SunPower PVS6 monitor on a Raspberry Pi

A step-by-step guide that starts from a blank memory card. If you already have a Pi running, [setup](setup.md) is the short version.

A Raspberry Pi reads your PVS6 every 20 seconds, stores the readings at home, and shows them on a web page you can open from any device on your network. Nothing goes to the cloud unless you choose the optional OneDrive backup.

| Part | What it does | Name on the Pi |
| --- | --- | --- |
| Collector | Reads the PVS6 and saves to a database file | `pvs6-collector` |
| API | Reads the database for the web page | `pvs6-api` |
| Dashboard | Shows live power, daily energy and each panel | `caddy` |
| Backup | Copies the database every night | `pvs6-backup` |

You will copy and paste commands into a terminal. Replace anything in CAPITALS with your own value.

## What you need

- Raspberry Pi 4 or 5 with 2 GB of memory or more, and its power supply
- 128 GB microSD card or SSD. The database grows by about 16 MB a day with 15 panels, or roughly 6 GB a year, and backups need room too.
- A computer to prepare the card
- Access to your router's list of connected devices
- Your PVS6 serial number. It is on the unit's label, and step 2 shows another way to find it.

## Step 1: Prepare the Raspberry Pi

1. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on your computer and choose **Raspberry Pi OS Lite (64-bit)**, the version based on Debian 13 (trixie).
2. In the Imager settings, set:
    - Hostname: `pvs6-pi`
    - Username: `pi`. The commands below assume this name.
    - A strong password
    - Your Wi-Fi network and your time zone. Daily totals depend on the time zone.
    - SSH: on
3. Put the card in the Pi, power it on and wait a few minutes.
4. On your computer, open a terminal (PowerShell on Windows) and connect:

    ```bash
    ssh pi@pvs6-pi.local
    ```

5. Update the Pi and install Git, which downloads the app:

    ```bash
    sudo apt update && sudo apt full-upgrade -y
    sudo apt install -y git
    ```

In your router, reserve a fixed IP address for the Pi so its address never changes.

## Step 2: Find your PVS6

Firmware build 61840 or later answers on your home network. Older builds answer only on the PVS6's own connection.

### Try your home network first

1. In your router's device list, find the PVS6 and note its IP address. Reserve that address too.
2. From the Pi, ask it for its details:

    ```bash
    curl http://PVS6_IP/cgi-bin/dl_cgi/supervisor/info
    ```

If you get a reply, look for `SERIAL` and `SWVER`. The number at the end of `SWVER` is the firmware build. Write down the IP address and serial number, then go to step 3.

### If it does not answer

The Pi has to connect to the PVS6 port labelled **LAN1 (Installer)**, not the WAN port. Newer units without that port need a [USB 2.0 Ethernet adapter](https://sungazer.readthedocs.io/en/stable/overview/connecting.html).

> ⚠️ The PVS6 is wired to mains power. If you have to open its cover to reach the port, have an electrician do it.

1. Keep the Pi on your home Wi-Fi, and run an Ethernet cable from the Pi to LAN1.
2. Find the name of the wired connection:

    ```bash
    nmcli connection show
    ```

3. Stop that cable from taking over the Pi's internet connection:

    ```bash
    sudo nmcli connection modify "WIRED_NAME" ipv4.never-default yes ipv4.ignore-auto-dns yes ipv6.method disabled
    sudo nmcli connection up "WIRED_NAME"
    ```

4. Repeat the `curl` command with `172.27.153.1`. Use that address as PVS6_IP from here on.

## Step 3: Install the app

The installer sets up everything and starts it. Run these on the Pi:

```bash
cd ~
git clone https://github.com/mwcart2001-commits/pvs6-monitor.git
cd pvs6-monitor
bash install.sh
```

It asks a few questions along the way:

| Question | What to answer |
| --- | --- |
| PVS6 IP address | The address from step 2 |
| PVS6 serial number | Asked only if the installer can't read it. Use the one from step 2 or the unit's label. |
| Set up failure emails? | Optional. `y` sends you an email when a backup fails. |
| Upload a copy of each backup to your OneDrive? | Optional. `y` keeps a second copy of your data away from the Pi. |

Building the dashboard can take several minutes. When the installer finishes, it prints "Done" and the address of your page.

### If you choose failure emails

Gmail needs an [app password](https://myaccount.google.com/apppasswords), not your normal password. Google offers these only if 2-Step Verification is on. The installer sends a test email and saves the settings only if it goes out.

### If you choose OneDrive

Use your own Microsoft account. The installer prints a command to run in a second terminal on your computer, then the answers for each sign-in question. Keep both windows open until it finishes.

You can skip either option now and add it later by running `bash install.sh` again.

## Step 4: Put your panels in position

The PVS6 doesn't know where each panel is on the roof, so the installer numbers them in serial-number order, 8 to a row. Everything works without this step, but the panel page won't match your roof.

1. Open the settings file:

    ```bash
    nano ~/pvs6-monitor/config.toml
    ```

2. Under `[panels]`, change the position next to each serial number. `R1C2` means row 1, column 2, and you can use as many rows as you need:

    ```toml
    [panels]
    "YOUR_INVERTER_SERIAL_1" = "R1C1"
    "YOUR_INVERTER_SERIAL_2" = "R1C2"
    "YOUR_INVERTER_SERIAL_3" = "R2C1"
    ```

3. Save with Ctrl+O and Enter, then exit with Ctrl+X.
4. Apply the change:

    ```bash
    sudo systemctl restart pvs6-collector pvs6-api
    ```

If you don't know which serial number is where, ask the company that installed your panels for the layout map.

## Step 5: Check that it works

- [ ] `curl http://localhost/api/health` shows `"collector":"ok"` after a minute
- [ ] `http://pvs6-pi.local/` shows live power that matches your SunPower or SunStrong app
- [ ] The **Panel Status** button on that page shows all your panels
- [ ] `sudo systemctl start pvs6-backup` followed by `ls -lh ~/pvs6-monitor/backups` shows a new file
- [ ] After `sudo reboot`, the page comes back without help

Charts start empty and fill in from the day you install. Earlier history is not imported.

## If something goes wrong

Start with the logs: `journalctl -u pvs6-collector -n 50` for readings, or `journalctl -u pvs6-api -n 50` for the page's data.

| What you see | Likely cause | What to do |
| --- | --- | --- |
| The installer stops with "could not read the PVS6" | Wrong IP address or serial number | Repeat step 2, then run `bash install.sh` again |
| The installer stops for another reason | Often a dropped internet connection | Run `bash install.sh` again. It is safe to repeat. |
| "NOT SET UP" for emails or OneDrive | The test email or sign-in failed | The rest still works. Run `bash install.sh` again to retry. |
| "Authentication failed" in the log | Wrong serial number | Correct `serial` in `config.toml`, then `sudo systemctl restart pvs6-collector` |
| "Failed to reach PVS6" in the log | Its IP address changed | Check your router, correct `host` in `config.toml`, then `sudo systemctl restart pvs6-collector` |
| Home use and grid show "Not measured" | The PVS6 reports no consumption meter | Solar and panel readings still work. `venv/bin/python pvs6.py devices` in the app folder lists what the PVS6 reports. |
| `pvs6-pi.local` does not open | Your device can't look up that name | Use the Pi's IP address |
| Page loads, but has no data | API is not running | `sudo systemctl status pvs6-api` |

## Looking after it

- **Security:** the page has no password. Do not forward a router port to it. For access away from home, use a private VPN such as [Tailscale](https://tailscale.com/).
- **Backups:** they run every night at 2:30 and sit on the same card as the database. If you didn't set up OneDrive, copy one to another computer now and then.
- **Disk space:** check with `df -h /` every few months. Old readings are never deleted.
- **Pi updates:** run `sudo apt update && sudo apt full-upgrade -y` monthly.
- **App updates:** run `cd ~/pvs6-monitor && git pull && bash install.sh`. Your settings and history are kept.

## Sources

- [Connecting to a PVS6](https://sungazer.readthedocs.io/en/stable/overview/connecting.html), sungazer project
- [PVS6 local login example](https://gist.github.com/harrisonpage/f8f9f14f66c8f380cf791aab665af848), Harrison Page
- [Raspberry Pi OS versions](https://www.raspberrypi.com/software/operating-systems/)
- Debian packages for [Node.js](https://packages.debian.org/trixie/nodejs) and [Caddy](https://packages.debian.org/trixie/caddy)
