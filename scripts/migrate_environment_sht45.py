
"""
SmartHatch SHT45 Database Migration Test

Creates the environmental readings table
inside a TEMPORARY copy of the database.

The real SmartHatch database is not modified.
"""

import sqlite3
import tempfile

from contextlib import closing
from pathlib import Path


PROJECT_DIR = Path.home() / "SmartHatchML"

REAL_DB = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


def get_record_counts(conn):
    tables = [
        "eggs",
        "egg_sessions",
        "ml_predictions",
        "environment"
    ]

    counts = {}

    for table in tables:
        counts[table] = conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

    return counts


def migrate(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS
        environment_readings (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            sensor_name TEXT NOT NULL,

            sensor_mode TEXT NOT NULL,

            sensor_status TEXT NOT NULL,

            temperature_c REAL,

            humidity_percent REAL,

            measured_at TEXT,

            recorded_at TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_environment_readings_time

        ON environment_readings (
            recorded_at
        )
    """)

    conn.commit()


def main():
    print()
    print("=== SmartHatch SHT45 Migration Test ===")

    if not REAL_DB.exists():
        raise FileNotFoundError(
            f"Database not found: {REAL_DB}"
        )

    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = (
            Path(temp_dir)
            / "smarthatch_sht45_test.db"
        )

        # Safely copy the SQLite database.
        with closing(sqlite3.connect(REAL_DB)) as source:
            with closing(sqlite3.connect(test_db)) as target:
                source.backup(target)

        with closing(sqlite3.connect(test_db)) as conn:

            before = get_record_counts(conn)

            migrate(conn)

            # Test repeated migration.
            migrate(conn)

            after = get_record_counts(conn)

            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table'"
                )
            }

            new_table_exists = (
                "environment_readings" in tables
            )

            existing_data_preserved = (
                before == after
            )

            print()
            print("New readings table:", new_table_exists)
            print(
                "Existing records preserved:",
                existing_data_preserved
            )

            print()
            print("Existing record counts:")

            for table, count in after.items():
                print(f"  {table}: {count}")

            print()

            if (
                new_table_exists
                and existing_data_preserved
            ):
                print("RESULT: PASS")
            else:
                print("RESULT: FAIL")
                raise RuntimeError(
                    "Migration validation failed."
                )

    print()
    print("Temporary database deleted.")
    print("REAL SmartHatch database was NOT modified.")


if __name__ == "__main__":
    main()
