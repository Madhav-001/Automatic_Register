# 🎫 Event Check-In System

A fast, offline-capable event registration check-in system built for Raspberry Pi. Handles 3,000–10,000+ attendees with sub-millisecond local lookups. Import registrations from Google Sheets once, then verify attendees instantly at the entrance — with or without internet.

![Check-In Screen](docs/screenshots/checkin-placeholder.png)

---

## Features

- **Instant verification** — phone or email lookup in < 1 ms on local SQLite
- **Offline-first** — works without internet after initial import
- **Google Sheets import** — CSV export (public) or Sheets API (private)
- **Flexible column mapping** — works with any sheet layout
- **ID card & tag assignment** — manual or auto-sequential
- **Duplicate detection** — ALREADY CHECKED IN state with timestamp
- **Audit log** — every check-in attempt recorded
- **Admin dashboard** — real-time stats, attendee management, export
- **Multi-station** — other devices connect via browser over LAN
- **Raspberry Pi kiosk mode** — auto-starts Chromium on boot
- **CLI tools** — `event-checkin start|setup|import|sync|stats|backup|export|doctor`
- **systemd service** — auto-start on boot

---

## Architecture

```
Google Sheets
     │
     │  import / sync (manual or scheduled)
     ▼
  SQLite (WAL mode)
     │
     │  indexed exact lookup  (<1 ms)
     ▼
FastAPI (Python)
     │
     ▼
Vanilla JS Frontend
  /checkin   ← staff entrance screen
  /admin     ← dashboard + management
  /setup     ← import wizard
```

Internet is **only** required for Google Sheets synchronisation. All check-in operations run entirely from the local database.

---

## Installation

### Quick start (Raspberry Pi / Linux / macOS)

```bash
git clone https://github.com/YOUR_USERNAME/event-checkin.git
cd event-checkin
./install.sh
source .venv/bin/activate
event-checkin setup      # interactive first-time setup
event-checkin start
```

Open `http://raspberrypi.local:8000` in a browser.

### Windows

```powershell
git clone https://github.com/YOUR_USERNAME/event-checkin.git
cd event-checkin
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
event-checkin setup
event-checkin start
```

### Requirements

- Python 3.11+
- No external database (SQLite is built in)
- No Docker, Redis, or other services required

---

## Raspberry Pi Setup

### 1. Fresh install

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Python 3.11+ (Raspberry Pi OS Bookworm ships with 3.11)
sudo apt install python3 python3-pip python3-venv git -y

# Clone and install
git clone https://github.com/YOUR_USERNAME/event-checkin.git
cd event-checkin
./install.sh
source .venv/bin/activate
event-checkin setup
event-checkin start
```

### 2. Access from other devices

The server listens on `0.0.0.0` so any device on the same WiFi/LAN can connect:

```
http://192.168.x.x:8000/checkin
```

The startup message shows the exact URL:

```
  Event Check-In System

  Local:    http://127.0.0.1:8000
  Network:  http://192.168.1.25:8000
  Check-in: http://192.168.1.25:8000/checkin
  Admin:    http://192.168.1.25:8000/admin
```

### 3. Auto-start with systemd

```bash
# Copy the service file
sudo cp event-checkin.service /etc/systemd/system/

# Edit to match your username/path if not 'pi'
sudo nano /etc/systemd/system/event-checkin.service

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable event-checkin
sudo systemctl start event-checkin

# Check status
sudo systemctl status event-checkin
```

### 4. Kiosk mode (auto-launch Chromium on boot)

Create `/home/pi/.config/autostart/kiosk.desktop`:

```ini
[Desktop Entry]
Type=Application
Name=Event Check-In Kiosk
Exec=chromium-browser --kiosk --noerrdialogs --disable-infobars http://localhost:8000/checkin
```

Or add to `/etc/xdg/lxsession/LXDE-pi/autostart`:

```
@chromium-browser --kiosk http://localhost:8000/checkin
```

The check-in page autofocuses the input field on load and after each verification, so staff never need to click.

---

## Google Sheets Setup

### Method A — Public Sheet (CSV export, easiest)

1. Open your Google Sheet.
2. Go to **File → Share → Publish to web**.
3. Select **Entire document** → **Comma-separated values (.csv)**.
4. Click **Publish** and copy the URL.
5. Paste the URL into the Import page (`/setup`).

Or simply paste the regular sheet URL — the system will attempt to convert it to a CSV export URL automatically.

### Method B — Private Sheet (Google Sheets API)

Use this when you cannot make the sheet public.

**Step 1: Create a Google Cloud project**

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project (e.g. "Event Check-In")
3. Go to **APIs & Services → Library**
4. Search for "Google Sheets API" and **Enable** it

**Step 2: Create a service account**

1. Go to **APIs & Services → Credentials**
2. Click **Create Credentials → Service Account**
3. Give it a name (e.g. "event-checkin")
4. Click **Done**
5. Click the service account → **Keys** tab → **Add Key → Create new key → JSON**
6. Download the JSON file

**Step 3: Save credentials**

```bash
mkdir -p secrets
cp ~/Downloads/your-service-account.json secrets/google-service-account.json
```

> ⚠️ Never commit `secrets/` to Git. It is in `.gitignore`.

**Step 4: Share your sheet**

1. Open your Google Sheet
2. Click **Share**
3. Add the service account email (found in the JSON file as `client_email`)
4. Give it **Viewer** access
5. Click **Done**

**Step 5: Configure**

```env
GOOGLE_SERVICE_ACCOUNT_FILE=secrets/google-service-account.json
```

Select **Google Sheets API** as the import method on the `/setup` page.

---

## Import Instructions

1. Open `http://your-server:8000/setup`
2. Log in with your admin password
3. Paste your Google Sheet URL
4. Choose **CSV Export** or **API** method
5. Click **Fetch & Preview**
6. Map your sheet columns to the system fields (auto-suggested)
7. Optionally click **Validate** to check for duplicate phones/emails
8. Click **Start Import**

The import is **idempotent** — reimporting the same sheet updates existing records rather than creating duplicates. Uniqueness is checked in this order: `registration_id → email → phone`.

Import summary example:
```
Rows read:       3000
New attendees:   2750
Updated:          240
Skipped:           0
Failed:           10
```

---

## Running the Server

```bash
# Start with defaults from .env
event-checkin start

# Override host/port
event-checkin start --host 0.0.0.0 --port 8080

# Development mode (auto-reload)
event-checkin start --reload
```

---

## CLI Reference

```bash
event-checkin start       # Start the web server
event-checkin setup       # Interactive first-time setup wizard
event-checkin import      # Import from Google Sheets (CLI)
event-checkin sync        # Re-sync from last import source
event-checkin stats       # Print attendance statistics
event-checkin backup      # Backup database to backups/
event-checkin export      # Export data to CSV
event-checkin reset       # Reset all check-ins (DANGER)
event-checkin doctor      # Check system health
```

### Export examples

```bash
event-checkin export --type attendees
event-checkin export --type checkins
event-checkin export --type id-assignments
event-checkin export --type checkins --output /tmp/checkins.csv
```

---

## Multiple Check-In Stations

The Raspberry Pi runs the server. Other devices connect via browser:

```
Laptop 1  ─┐
Laptop 2  ─┤
Tablet 1  ─┼──► Raspberry Pi (FastAPI + SQLite)
Phone 1   ─┘
```

All devices open `/checkin` in their browser. Check-ins are recorded centrally on the Pi. SQLite in WAL mode handles concurrent reads well; write contention is minimal because individual check-in transactions are very short.

---

## Backup

```bash
# Create a timestamped backup
event-checkin backup
# → backups/event-2026-08-13-120000.db

# Or via admin API
curl -X POST http://localhost:8000/api/admin/backup \
  -H "Cookie: admin_session=<token>"
```

Backups use the SQLite Online Backup API — safe to run while the server is active.

---

## Export

```bash
# Export attendees to CSV
event-checkin export --type attendees

# Export check-in audit log
event-checkin export --type checkins

# Export ID card assignments
event-checkin export --type id-assignments
```

---

## Troubleshooting

### "Unable to reach the URL"
- Check your internet connection on the Raspberry Pi.
- Verify the sheet is published (Method A) or the service account has access (Method B).

### "Access denied (403)"
- The sheet is private. Either publish it or use the Sheets API method with a service account.

### "Database is locked"
- Increase `busy_timeout` in the database configuration (currently 10 seconds).
- Ensure only one instance of the server is running.

### Port already in use
```bash
event-checkin doctor    # checks port availability
# Change port in .env: APP_PORT=8001
```

### Check-in page doesn't autofocus
- This is a browser security feature. Click once on the page — after that, Enter/autofocus works.
- In kiosk mode this is handled automatically.

### After Raspberry Pi reboot, data is gone
- Ensure `DATABASE_PATH` in `.env` points to a persistent location (not `/tmp`).
- Default is `data/event.db` relative to the project directory — this persists across reboots.

---

## Security & Privacy

### Data stored
- Attendee names, phone numbers, emails, organisations, designations
- Check-in timestamps and device identifiers
- Import history (source URLs, record counts)

### Where it's stored
- Local SQLite file: `data/event.db`
- Nowhere else — no cloud, no analytics, no telemetry

### How to delete
```bash
# Delete all data
rm data/event.db

# Or reset only check-ins via CLI
event-checkin reset
```

### Securing the Raspberry Pi
```bash
# Change default password
passwd

# Enable firewall (allow only your app port)
sudo apt install ufw
sudo ufw allow 8000
sudo ufw enable

# Keep system updated
sudo apt update && sudo apt upgrade
```

### Removing Google credentials
```bash
rm secrets/google-service-account.json
```

After removing, imports will fail until credentials are restored. Existing local data is unaffected.

### Logs
Logs are written to `logs/app.log`. Phone numbers and emails are masked:
```
Check-in success attendee_id=123
Check-in failed identifier_hash=****3210
```

---

## Development Setup

```bash
git clone https://github.com/YOUR_USERNAME/event-checkin.git
cd event-checkin
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
# Edit .env with test values
event-checkin start --reload
```

---

## Testing

```bash
# Run all tests
pytest

# Run with output (includes performance benchmark)
pytest -v -s

# Run a specific test file
pytest tests/test_normalization.py

# Run performance test only
pytest tests/test_import.py::TestPerformance -v -s
```

### Test results (on a standard laptop)
```
73 passed in 2.06s
Avg phone lookup: 0.01 ms over 10k records
Avg email lookup: 0.01 ms over 10k records
```

---

## Known Limitations

- **Single-server**: SQLite is not suitable for distributed multi-server deployments. For events with multiple write-heavy stations, consider a short-lived `busy_timeout` and ensure check-in intervals are spread. For 3,000–10,000 attendees at a single entrance, this is not an issue.
- **No QR scanning in v1**: The backend is structured for easy addition (lookup by `registration_id`). QR scanning requires a camera integration in the frontend.
- **OAuth not implemented**: Google OAuth is optional and not in v1. Use CSV export (public sheets) or service account (private sheets).
- **No HTTPS**: For a local LAN deployment this is acceptable. For internet-facing deployments, add a reverse proxy (nginx + Let's Encrypt).

---

## Recommended Next Improvements

1. QR code scanning via browser camera API
2. HTTPS/TLS support via reverse proxy configuration
3. Per-device operator names and station IDs
4. Email/SMS confirmation on check-in
5. Google OAuth for sheet access
6. Scheduled background sync with configurable interval
7. Bulk ID card assignment interface
8. Print badge labels from the admin UI
9. Webhook notifications on check-in

---

## License

MIT — see [LICENSE](LICENSE)

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md)

## Code of Conduct

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

## Security

See [SECURITY.md](SECURITY.md)
