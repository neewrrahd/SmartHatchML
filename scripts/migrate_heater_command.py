#!/usr/bin/env python3
"""Safely add heater_command to the SmartHatchML SQLite telemetry table."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = PROJECT_ROOT / "instance" / "smarthatchml.db"

ALTER_SQL = """
ALTER TABLE controller_telemetry
ADD COLUMN heater_command VARCHAR(10) NULL
CHECK (
    heater_command IS NULL OR
    heater_command IN ('on', 'off', 'unknown')
)
"""


def create_backup(database_path: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = database_path.with_name(
        f"{database_path.stem}.before_heater_command_{timestamp}{database_path.suffix}"
    )

    source = sqlite3.connect(str(database_path))
    destination = sqlite3.connect(str(backup_path))

    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()

    return backup_path


def get_columns(connection):
    rows = connection.execute(
        "PRAGMA table_info(controller_telemetry)"
    ).fetchall()
    return {row[1] for row in rows}


def main():
    parser = argparse.ArgumentParser(
        description="Add the nullable heater_command column to SmartHatchML SQLite."
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DATABASE),
        help="SQLite database path (defaults to instance/smarthatchml.db).",
    )
    args = parser.parse_args()

    database_path = Path(args.db).expanduser().resolve()

    if not database_path.is_file():
        raise SystemExit(f"Database file not found: {database_path}")

    with sqlite3.connect(str(database_path)) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        if "controller_telemetry" not in tables:
            raise SystemExit(
                "Table controller_telemetry was not found. No changes made."
            )

        columns = get_columns(connection)

    if "heater_command" in columns:
        with sqlite3.connect(str(database_path)) as connection:
            schema_row = connection.execute(
                "SELECT sql FROM sqlite_master "
                "WHERE type='table' AND name='controller_telemetry'"
            ).fetchone()

            schema_sql = schema_row[0] if schema_row else ""

            if "check" not in schema_sql.lower() or "heater_command" not in schema_sql:
                raise SystemExit(
                    "heater_command already exists, but its CHECK constraint "
                    "could not be verified. No changes made."
                )

            result = connection.execute("PRAGMA integrity_check").fetchone()[0]

        if result != "ok":
            raise SystemExit(f"SQLite integrity check failed: {result}")

        print("Migration already applied; no schema changes needed.")
        print(f"Database: {database_path}")
        print("SQLite integrity check: ok")
        return

    backup_path = create_backup(database_path)
    print(f"Database backup created: {backup_path}")

    connection = sqlite3.connect(str(database_path))

    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(ALTER_SQL)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    with sqlite3.connect(str(database_path)) as connection:
        columns = get_columns(connection)
        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        schema_row = connection.execute(
            "SELECT sql FROM sqlite_master "
            "WHERE type='table' AND name='controller_telemetry'"
        ).fetchone()

    if "heater_command" not in columns:
        raise SystemExit("Migration verification failed: heater_command is missing.")

    if not schema_row or "heater_command" not in schema_row[0]:
        raise SystemExit("Migration verification failed: column constraint is missing.")

    if integrity != "ok":
        raise SystemExit(f"SQLite integrity check failed: {integrity}")

    print("Migration completed successfully.")
    print(f"Database: {database_path}")
    print("Added: heater_command VARCHAR(10) NULL")
    print("Allowed values: on, off, unknown; NULL for historical records")
    print("SQLite integrity check: ok")


if __name__ == "__main__":
    main()