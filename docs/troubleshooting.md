# 🛠️ Troubleshooting

Common issues and how to resolve them.

---

## Collector Not Running
Check:
sudo systemctl status collector.service

Code

---

## No Data in Dashboard
Verify:
- Collector logs  
- Backend `/health` endpoint  
- Database file exists  

---

## Backup Failures
Check:
- Backup logs  
- Disk space  
- Permissions  

### Failure emails
`scripts/backup/alert_on_failure.sh "<job name>" <command>` runs a job and emails you if it fails.
Settings are in `~/.config/pvs6/alert.env` on the Pi (format is in the script header; never commit it).
It cannot report a job that never started, for example when the Pi is off.

- Send a test email: `scripts/backup/alert_on_failure.sh --test`  
- See emails that could not be sent: `journalctl -t pvs6-backup`  

---

## Dashboard Not Loading
Restart backend:
sudo systemctl restart backend.service

Code

---

## API Errors
Inspect logs:
journalctl -u backend.service