"""Command-line interface for Event Check-In."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import click

from app.config import get_settings


def _green(s): return f"\033[32m{s}\033[0m"
def _red(s):   return f"\033[31m{s}\033[0m"
def _yellow(s): return f"\033[33m{s}\033[0m"
def _bold(s):  return f"\033[1m{s}\033[0m"


@click.group()
def cli():
    """Event Check-In System — CLI"""


@cli.command()
@click.option("--host", default=None, help="Override APP_HOST")
@click.option("--port", default=None, type=int, help="Override APP_PORT")
@click.option("--reload", is_flag=True, default=False, help="Enable auto-reload (dev)")
def start(host, port, reload):
    """Start the Event Check-In server."""
    import uvicorn
    from app.database import init_db

    settings = get_settings()
    h = host or settings.app_host
    p = port or settings.app_port

    init_db()

    # Determine local network IP
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        local_ip = "127.0.0.1"

    print()
    print(_bold(f"  {settings.app_name}"))
    print()
    print(f"  Local:   http://127.0.0.1:{p}")
    print(f"  Network: http://{local_ip}:{p}")
    print(f"  Check-in: http://{local_ip}:{p}/checkin")
    print(f"  Admin:    http://{local_ip}:{p}/admin")
    print()

    uvicorn.run(
        "app.main:app",
        host=h,
        port=p,
        reload=reload,
        log_level="info" if not settings.debug else "debug",
    )


@cli.command()
def setup():
    """Run interactive first-time setup."""
    print(_bold("\n  Event Check-In — First Time Setup\n"))

    env_path = Path(".env")
    if env_path.exists():
        overwrite = click.confirm(".env already exists. Overwrite?", default=False)
        if not overwrite:
            print("Setup cancelled.")
            return

    host = click.prompt("Server host", default="0.0.0.0")
    port = click.prompt("Server port", default=8000, type=int)
    country = click.prompt("Default country code (phone normalization)", default="91")
    admin_pwd = click.prompt("Admin password", hide_input=True, confirmation_prompt=True)
    id_prefix = click.prompt("ID card prefix", default="A-")
    tag_prefix = click.prompt("Tag prefix", default="T-")

    import secrets
    secret_key = secrets.token_hex(32)

    env_content = f"""APP_HOST={host}
APP_PORT={port}
DEFAULT_COUNTRY_CODE={country}
ADMIN_PASSWORD={admin_pwd}
SECRET_KEY={secret_key}
ID_CARD_PREFIX={id_prefix}
TAG_PREFIX={tag_prefix}
DATABASE_PATH=data/event.db
SYNC_INTERVAL_MINUTES=0
GOOGLE_SERVICE_ACCOUNT_FILE=secrets/google-service-account.json
GOOGLE_SHEET_ID=
GOOGLE_SHEET_NAME=
SUCCESS_SOUND=true
ERROR_SOUND=true
RESULT_DISPLAY_MS=4000
"""
    env_path.write_text(env_content)
    print(_green("\n  .env created."))

    # Create required directories
    for d in ["data", "logs", "backups", "secrets"]:
        Path(d).mkdir(exist_ok=True)

    # Init DB
    from app.database import init_db
    init_db()
    print(_green("  Database initialized."))
    print()
    print("  Run:  event-checkin start")
    print()


@cli.command(name="import")
@click.option("--url", required=True, help="Google Sheet URL or CSV URL")
@click.option("--method", default="csv", type=click.Choice(["csv", "api"]), help="Import method")
@click.option("--sheet", default=None, help="Sheet tab name")
def import_cmd(url, method, sheet):
    """Import registrations from Google Sheets."""
    from app.database import init_db
    from app.services.importer import preview_import, run_import, suggest_column_mapping

    init_db()

    print(f"Fetching preview from: {url}")
    try:
        preview = preview_import(url, method, sheet, max_rows=5)
    except RuntimeError as exc:
        print(_red(f"Error: {exc}"))
        sys.exit(1)

    print(f"  Columns found: {', '.join(preview['headers'])}")
    print(f"  Total rows: {preview['total_rows']}")
    print()
    print("Suggested mapping:")
    for field, col in preview["suggested_mapping"].items():
        print(f"  {field:25s} → {col}")

    print()
    if not click.confirm("Proceed with this mapping?", default=True):
        print("Import cancelled.")
        return

    print("Importing…")
    result = run_import(url, method, preview["suggested_mapping"], sheet)
    print()
    print(f"  Rows read:     {result['records_read']}")
    print(f"  New attendees: {result['records_created']}")
    print(f"  Updated:       {result['records_updated']}")
    print(f"  Failed:        {result['records_failed']}")
    print(f"  Status:        {_green(result['status'])}")


@cli.command()
def sync():
    """Trigger a manual Google Sheet sync."""
    from app.database import init_db, get_db
    from app.services.importer import run_import
    from app.services.google_sheets import extract_sheet_id

    init_db()

    with get_db() as conn:
        row = conn.execute(
            "SELECT source FROM imports WHERE status='SUCCESS' ORDER BY imported_at DESC LIMIT 1"
        ).fetchone()
        if not row:
            print(_red("No previous successful import found. Use 'event-checkin import' first."))
            sys.exit(1)
        source = row["source"]
        sheet_id = extract_sheet_id(source)
        mapping_row = None
        if sheet_id:
            mapping_row = conn.execute(
                "SELECT mapping FROM column_mappings WHERE sheet_id=? ORDER BY id DESC LIMIT 1",
                (sheet_id,),
            ).fetchone()

    if not mapping_row:
        print(_yellow("No saved column mapping. Re-run import with full options."))
        sys.exit(1)

    mapping = json.loads(mapping_row["mapping"])
    print(f"Syncing: {source}")
    result = run_import(source, "csv", mapping)
    print(f"  Created: {result['records_created']}  Updated: {result['records_updated']}  Failed: {result['records_failed']}")


@cli.command()
def stats():
    """Print current event statistics."""
    from app.database import init_db, get_db

    init_db()
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM attendees").fetchone()[0]
        checked = conn.execute("SELECT COUNT(*) FROM attendees WHERE checked_in=1").fetchone()[0]
        last_import = conn.execute(
            "SELECT imported_at FROM imports WHERE status='SUCCESS' ORDER BY imported_at DESC LIMIT 1"
        ).fetchone()

    print()
    print(_bold("  Event Check-In Statistics"))
    print(f"  Total Registered : {total:,}")
    print(f"  Checked In       : {checked:,}")
    print(f"  Remaining        : {total - checked:,}")
    if total:
        print(f"  Check-In Rate    : {checked/total*100:.1f}%")
    if last_import:
        print(f"  Last Import      : {last_import[0]}")
    print()


@cli.command()
def backup():
    """Backup the database to the backups/ directory."""
    from app.database import init_db, get_connection

    init_db()
    backup_dir = Path("backups")
    backup_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    dest = backup_dir / f"event-{ts}.db"

    src = get_connection()
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
    finally:
        dst.close()

    print(_green(f"  Backup saved: {dest}  ({dest.stat().st_size:,} bytes)"))


@cli.command()
@click.option("--type", "export_type", default="attendees",
              type=click.Choice(["attendees", "checkins", "id-assignments"]),
              help="What to export")
@click.option("--output", default=None, help="Output filename (default: auto)")
def export(export_type, output):
    """Export data to CSV."""
    import csv
    from app.database import init_db, get_db

    init_db()

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    fname = output or f"{export_type}-{ts}.csv"

    with get_db() as conn:
        if export_type == "attendees":
            rows = conn.execute("SELECT * FROM attendees ORDER BY id").fetchall()
        elif export_type == "checkins":
            rows = conn.execute(
                """SELECT c.*, a.name, a.registration_id
                   FROM checkins c LEFT JOIN attendees a ON a.id=c.attendee_id
                   ORDER BY c.id"""
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT id, registration_id, name, id_card_number, tag_number
                   FROM attendees WHERE id_card_number IS NOT NULL OR tag_number IS NOT NULL"""
            ).fetchall()

    if not rows:
        print("No data to export.")
        return

    with open(fname, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows([dict(r) for r in rows])

    print(_green(f"  Exported {len(rows)} rows to {fname}"))


@cli.command()
def reset():
    """Reset ALL check-ins. Dangerous — use only for testing."""
    if not click.confirm("This will reset ALL check-ins. Are you sure?", default=False):
        print("Cancelled.")
        return
    from app.database import init_db, get_db

    init_db()
    with get_db() as conn:
        conn.execute("UPDATE attendees SET checked_in=0, checked_in_at=NULL")
        conn.commit()
    print(_green("  All check-ins reset."))


@cli.command()
def doctor():
    """Check system health and configuration."""
    settings = get_settings()
    print(_bold("\n  Event Check-In Doctor\n"))
    ok = True

    def chk(label, passed, hint=""):
        nonlocal ok
        icon = _green("✓") if passed else _red("✗")
        print(f"  {icon} {label}")
        if not passed:
            ok = False
            if hint:
                print(f"      {_yellow(hint)}")

    # Python version
    v = sys.version_info
    chk(f"Python {v.major}.{v.minor}.{v.micro}", v >= (3, 11),
        "Python 3.11+ required")

    # SQLite version
    sqlite_ver = sqlite3.sqlite_version_info
    chk(f"SQLite {sqlite3.sqlite_version}", sqlite_ver >= (3, 35, 0),
        "SQLite 3.35+ recommended for WAL2")

    # Database
    db_path = Path(settings.database_path)
    db_ok = db_path.exists()
    chk(f"Database ({settings.database_path})", db_ok,
        "Run 'event-checkin setup' or 'event-checkin start' to create")

    # Directories
    for d in ["data", "logs", "backups"]:
        chk(f"Directory: {d}/", Path(d).exists(), f"mkdir {d}")

    # .env
    chk(".env file", Path(".env").exists(), "Run 'event-checkin setup'")

    # Google credentials
    cred_path = Path(settings.google_service_account_file)
    cred_ok = cred_path.exists()
    chk(f"Google credentials ({settings.google_service_account_file})",
        cred_ok, "Optional — only needed for private sheets")

    # Port availability
    try:
        s = socket.socket()
        s.bind(("127.0.0.1", settings.app_port))
        s.close()
        port_ok = True
    except OSError:
        port_ok = False
    chk(f"Port {settings.app_port} available", port_ok,
        f"Port {settings.app_port} is in use. Change APP_PORT in .env")

    # Admin password
    chk("Admin password configured", settings.admin_password != "change-me",
        "Set ADMIN_PASSWORD in .env")

    # Secret key
    chk("Secret key configured", settings.secret_key != "CHANGE-THIS-SECRET-KEY-IN-PRODUCTION",
        "Set SECRET_KEY in .env (use: python -c \"import secrets; print(secrets.token_hex(32))\")")

    print()
    if ok:
        print(_green("  System is ready."))
    else:
        print(_yellow("  Some checks failed. Review warnings above."))
    print()


def main():
    cli()


if __name__ == "__main__":
    main()
