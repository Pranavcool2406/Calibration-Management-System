#!/usr/bin/env python3
"""Create an atomic PostgreSQL custom-format backup for the CMS database."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
BACKUP_DIR = Path(os.getenv("CMS_BACKUP_DIR", "/home/gcadmin/Global-Backup"))
BACKUP_FILE = BACKUP_DIR / "Database-backup.dump"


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
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    db_name = os.getenv("DB_NAME", "GMS")
    db_user = os.getenv("DB_USER", "GMS")
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_password = os.getenv("DB_PASSWORD", "")

    fd, temp_name = tempfile.mkstemp(prefix="Database-backup-", suffix=".dump", dir=BACKUP_DIR)
    os.close(fd)
    temp_file = Path(temp_name)
    try:
        env = os.environ.copy()
        if db_password:
            env["PGPASSWORD"] = db_password
        command = [
            "pg_dump", "--format=custom", "--no-owner", "--no-acl",
            "--file", str(temp_file),
            "--host", db_host, "--port", str(db_port),
            "--username", db_user, db_name,
        ]
        subprocess.run(command, env=env, check=True)
        os.replace(temp_file, BACKUP_FILE)
        print(f"Database backup completed: {BACKUP_FILE}")
        return 0
    finally:
        temp_file.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
