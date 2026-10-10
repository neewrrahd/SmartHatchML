
"""
SmartHatch Storage Recovery Test

Simulates:
1. Critically low disk space
2. Storage recovery
3. Another low-storage condition
4. Automatic logging recovery

All database writes use a temporary SQLite file.
No physical sensor or actual disk filling required.
"""

import io
import sqlite3
import tempfile

from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import sensors.monitor_service as monitor


def make_reading(temperature):

    return {
        "success": True,
        "mode": "hardware",
        "status": "connected",
        "source": "SHT45",
        "temperature_c": temperature,
        "humidity_percent": 60.0,
        "measured_at": (
            datetime.now()
            .astimezone()
            .isoformat(timespec="seconds")
        )
    }


def count_records(db_path):

    with sqlite3.connect(db_path) as conn:
        return conn.execute("""
            SELECT COUNT(*)
            FROM environment_readings
        """).fetchone()[0]


def main():

    print()
    print("=== SmartHatch Storage Recovery Test ===")
    print()

    with tempfile.TemporaryDirectory() as folder:

        test_db = Path(folder) / "storage_recovery.db"

        with sqlite3.connect(test_db) as conn:

            conn.execute("""
                CREATE TABLE environment_readings (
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

        low_storage = {
            "status": "BLOCKED",
            "write_allowed": False,
            "free_space_gb": 0.50
        }

        healthy_storage = {
            "status": "OK",
            "write_allowed": True,
            "free_space_gb": 44.0
        }

        # TEST 1: Storage critically low

        with patch.object(
            monitor,
            "check_storage",
            return_value=low_storage
        ):

            first = monitor.log_one_reading(
                make_reading(37.5),
                db_path=test_db
            )

        first_count = count_records(test_db)

        # TEST 2: Storage available again

        with patch.object(
            monitor,
            "check_storage",
            return_value=healthy_storage
        ):

            second = monitor.log_one_reading(
                make_reading(37.5),
                db_path=test_db
            )

        second_count = count_records(test_db)

        # TEST 3: Storage becomes low again

        with patch.object(
            monitor,
            "check_storage",
            return_value=low_storage
        ):

            third = monitor.log_one_reading(
                make_reading(37.6),
                db_path=test_db
            )

        third_count = count_records(test_db)

        # TEST 4: Storage recovers again

        with patch.object(
            monitor,
            "check_storage",
            return_value=healthy_storage
        ):

            fourth = monitor.log_one_reading(
                make_reading(37.7),
                db_path=test_db
            )

        fourth_count = count_records(test_db)

        with sqlite3.connect(test_db) as conn:

            measurements = [
                row[0]
                for row in conn.execute("""
                    SELECT temperature_c
                    FROM environment_readings
                    ORDER BY id
                """).fetchall()
            ]

        # TEST 5: Verify warning/recovery messages.
        # The monitoring loop is fully mocked here;
        # it cannot access the actual sensor or write
        # to the real database.

        fake_results = [
            {
                "action": "blocked",
                "mode": "hardware",
                "status": "connected",
                "free_space_gb": 0.5
            },
            {
                "action": "saved",
                "mode": "hardware",
                "status": "connected",
                "temperature_c": 37.7,
                "humidity_percent": 60.0
            }
        ]

        output = io.StringIO()

        with patch.object(
            monitor,
            "get_environment_reading",
            return_value=make_reading(37.7)
        ), patch.object(
            monitor,
            "log_one_reading",
            side_effect=fake_results
        ), patch.object(
            monitor.time,
            "sleep",
            return_value=None
        ), redirect_stdout(output):

            monitor.monitor_loop(max_cycles=2)

        loop_output = output.getvalue()

        checks = {
            "First low-storage write blocked":
                first["action"] == "blocked",

            "No record saved while blocked":
                first_count == 0,

            "Logging resumed after recovery":
                second["action"] == "saved"
                and second_count == 1,

            "Second low-storage write blocked":
                third["action"] == "blocked"
                and third_count == 1,

            "Logging resumed a second time":
                fourth["action"] == "saved"
                and fourth_count == 2,

            "Existing measurements preserved":
                measurements == [37.5, 37.7],

            "Storage warning displayed":
                "[STORAGE WARNING]" in loop_output,

            "Recovery message displayed":
                "[STORAGE OK]" in loop_output
        }

        print("=== Verification ===")

        for name, passed in checks.items():
            print(
                f"{name}: "
                f"{'PASS' if passed else 'FAIL'}"
            )

        print()
        print("Final test records:", fourth_count)

        if not all(checks.values()):
            raise RuntimeError(
                "Storage recovery test failed."
            )

        print()
        print("RESULT: PASS")

    print()
    print("Temporary database deleted.")
    print("Real database was NOT modified.")
    print("No actual disk-space changes were made.")


if __name__ == "__main__":
    main()
