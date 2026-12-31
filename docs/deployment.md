# 📦 **Deployment Guide**

The PVS6 Monitoring System is designed to run on a lightweight Linux device (typically a Raspberry Pi) with high reliability and minimal maintenance. This guide walks through installing, configuring, and running the system in production.

---

Install and update steps are in [setup](setup.md).

---

## 🧪 Verification

### Check service status

```bash
systemctl status pvs6-collector
systemctl status pvs6-api
```

### View logs (live)

```bash
journalctl -u pvs6-collector -f
journalctl -u pvs6-api -f
```

### Test API

Open:

```
http://<device-ip>/api/health
```

### Test Dashboard

If served by backend or Caddy:

```
http://<device-ip>/
```

---

## 🔐 Backup Pipeline

Backups run nightly via `pvs6-backup.timer`.

### Trigger a manual backup

```bash
sudo systemctl start pvs6-backup.service
```

### Check backup directory

```bash
ls ~/pvs6-monitor/backups/
```

### Validate checksum

```bash
sha256sum <backup-file>.sqlite.gz
```

---

## 🎯 Deployment Goals

- Zero‑touch operation  
- Automatic restart + recovery via systemd  
- Nightly backups with retention  
- Local‑first, no cloud dependencies  
- Reliable even during network or inverter outages  

---

## 📈 Future Enhancements

- Optional Docker deployment  
- Remote monitoring endpoint  
- Multi‑site support  

---

Just tell me what direction you want to expand next.
