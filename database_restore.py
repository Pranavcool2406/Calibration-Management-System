#!/usr/bin/env python3
"""Restore the CMS database from /home/gcadmin/Global-Backup/Database-backup.dump."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
BACKUP_FILE = Path(os.getenv("CMS_BACKUP_FILE", "/home/gcadmin/Global-Backup/Database-backup.dump"))


def load_dotenv_file() -> None:
    env_file = PROJECT_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main() -> int:
    load_dotenv_file()
    if not BACKUP_FILE.exists():
        print(f"Backup file not found: {BACKUP_FILE}", file=sys.stderr)
        return 1

    print(f"This will replace all data in database {os.getenv('DB_NAME', 'GMS')}.")
    if input("Type RESTORE CMS DATABASE to continue: ") != "RESTORE CMS DATABASE":
        print("Cancelled. No database changes were made.")
        return 1

    db_name = os.getenv("DB_NAME", "GMS")
    db_user = os.getenv("DB_USER", "GMS")
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_password = os.getenv("DB_PASSWORD", "")
    env = os.environ.copy()
    if db_password:
        env["PGPASSWORD"] = db_password

    service_name = os.getenv("CMS_SERVICE_NAME", "global-cms")
    subprocess.run(["sudo", "systemctl", "stop", service_name], check=False)
    subprocess.run([
        "sudo", "-u", "postgres", "psql", "-d", "postgres",
        "-v", "ON_ERROR_STOP=1", "-v", f"db_name={db_name}",
        "-c", "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
              "WHERE datname = :'db_name' AND pid <> pg_backend_pid();",
    ], check=True)
    subprocess.run(["sudo", "-u", "postgres", "dropdb", "--if-exists", db_name], check=True)
    subprocess.run(["sudo", "-u", "postgres", "createdb", "--owner", db_user, db_name], check=True)
    subprocess.run([
        "pg_restore", "--clean", "--if-exists", "--no-owner", "--no-acl",
        "--host", db_host, "--port", str(db_port), "--username", db_user,
        "--dbname", db_name, str(BACKUP_FILE),
    ], env=env, check=True)
    subprocess.run(["sudo", "systemctl", "start", service_name], check=False)
    print("Database restoration completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
