
"""
SmartHatch SHT45 Database Migration

Applies the environmental readings table
to the real SmartHatch SQLite database.

Creates a database backup before migration.
Preserves existing egg and ML records.
"""

import sqlite3

from pathlib import Path
from datetime import datetime

from .migrate_environment_sht45 import (
    migrate,
    get_record_counts
)


PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)

BACKUP_DIR = (
    PROJECT_DIR
    / "metadata"
    / "backups"
)


def main():

    print()
    print("=== SmartHatch SHT45 Migration ===")
    print()

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DB_PATH}"
        )

    BACKUP_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    backup_path = (
        BACKUP_DIR
        / f"before_sht45_{timestamp}.db"
    )

    if backup_path.exists():
        raise FileExistsError(
            f"Backup already exists: {backup_path}"
        )

    # =====================================
    # BACK UP THE REAL DATABASE
    # =====================================

    print("[1] Creating database backup...")

    with sqlite3.connect(DB_PATH) as source:
        with sqlite3.connect(backup_path) as target:
            source.backup(target)

    print("Backup saved:")
    print(backup_path)

    # =====================================
    # APPLY MIGRATION
    # =====================================

    print()
    print("[2] Applying database migration...")

    with sqlite3.connect(DB_PATH) as conn:

        before = get_record_counts(conn)

        migrate(conn)

        after = get_record_counts(conn)

        table = conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'environment_readings'
        """).fetchone()

        new_table_exists = table is not None

        existing_data_preserved = (
            before == after
        )

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        print()
        print(
            "New readings table:",
            new_table_exists
        )

        print(
            "Existing records preserved:",
            existing_data_preserved
        )

        print(
            "Database integrity:",
            integrity
        )

        print()
        print("Existing record counts:")

        for name, count in after.items():
            print(f"  {name}: {count}")

        if not (
            new_table_exists
            and existing_data_preserved
            and integrity == "ok"
        ):
            raise RuntimeError(
                "Migration verification failed. "
                f"Backup is available at: {backup_path}"
            )

    print()
    print("RESULT: PASS")
    print("Real SmartHatch database updated.")
    print("Existing data preserved.")
    print("Backup retained.")


if __name__ == "__main__":
    main()
