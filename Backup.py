import subprocess
from datetime import datetime

# Config
DB_NAME = "GMS"
DB_USER = "postgres"
DB_HOST = "localhost"
DB_PORT = "5432"
BACKUP_DIR = "./backups"

# Generate filename with timestamp
timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
backup_file = f"{BACKUP_DIR}/GMS_backup_{timestamp}.dump"

# Command
command = [
    "pg_dump",
    "-U", DB_USER,
    "-h", DB_HOST,
    "-p", DB_PORT,
    "-d", DB_NAME,
    "-F", "c",   # custom format
    "-f", backup_file
]

try:
    print("🔄 Starting backup...")
    subprocess.run(command, check=True)
    print(f"✅ Backup completed: {backup_file}")
except subprocess.CalledProcessError as e:
    print("❌ Backup failed:", e)