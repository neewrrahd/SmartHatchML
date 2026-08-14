import sqlite3
from pathlib import Path

PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = PROJECT_DIR / "metadata" / "smarthatch.db"
BACKUP_DIR = PROJECT_DIR / "metadata" / "backups"


def restore_database():
    if not BACKUP_DIR.exists():
        print("ERROR: Backup directory does not exist.")
        return

    backups = sorted(
        BACKUP_DIR.glob("smarthatch_backup_*.db"),
        reverse=True
    )

    if not backups:
        print("ERROR: No database backups found.")
        return

    print("=== Available SmartHatch Backups ===\n")

    for index, backup in enumerate(backups, start=1):
        print(f"{index} - {backup.name}")

    print("\n0 - Cancel")

    try:
        choice = int(input("\nSelect backup to restore: "))

        if choice == 0:
            print("Restore cancelled.")
            return

        if choice < 1 or choice > len(backups):
            print("Invalid selection.")
            return

    except ValueError:
        print("Invalid input.")
        return

    selected_backup = backups[choice - 1]

    print(f"\nSelected backup:")
    print(selected_backup.name)

    confirmation = input(
        "\nThis will replace the current SmartHatch database. "
        "Type RESTORE to continue: "
    )

    if confirmation != "RESTORE":
        print("Restore cancelled.")
        return

    source = sqlite3.connect(selected_backup)
    destination = sqlite3.connect(DB_PATH)

    try:
        with destination:
            source.backup(destination)

        print("\n=== SmartHatch Database Restore ===")
        print(f"Backup: {selected_backup}")
        print(f"Restored to: {DB_PATH}")
        print("Database restored successfully.")

    finally:
        source.close()
        destination.close()


if __name__ == "__main__":
    restore_database()