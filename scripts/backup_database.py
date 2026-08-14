import sqlite3
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = PROJECT_DIR / "metadata" / "smarthatch.db"
BACKUP_DIR = PROJECT_DIR / "metadata" / "backups"


def backup_database():
    if not DB_PATH.exists():
        print("ERROR: SmartHatch database does not exist.")
        return

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    backup_path = BACKUP_DIR / f"smarthatch_backup_{timestamp}.db"

    source = sqlite3.connect(DB_PATH)
    destination = sqlite3.connect(backup_path)

    try:
        with destination:
            source.backup(destination)

        print("=== SmartHatch Database Backup ===")
        print(f"Source: {DB_PATH}")
        print(f"Backup: {backup_path}")
        print("Database backup completed successfully.")

    finally:
        destination.close()
        source.close()


if __name__ == "__main__":
    backup_database()