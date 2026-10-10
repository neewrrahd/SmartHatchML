
"""
SmartHatch Automatic Monitoring Loop Test

Tests:
- Repeated environmental measurements
- Sensor disconnection
- Duplicate disconnection prevention
- Dashboard status

Uses a temporary SQLite database.
Does NOT modify the real SmartHatch database.
"""

import os
import sqlite3
import tempfile

from pathlib import Path
from unittest.mock import patch

import sensors.monitor_service as monitor

from sensors.environment_status import (
    get_environment_status
)


def main():

    print()
    print("=== SmartHatch Monitoring Loop Test ===")
    print()

    with tempfile.TemporaryDirectory() as folder:

        test_db = (
            Path(folder) / "monitor_loop_test.db"
        )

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

        original_log = monitor.log_one_reading

        def isolated_log(reading):
            return original_log(
                reading,
                db_path=test_db
            )

        unavailable = {
            "success": False,
            "mode": "hardware",
            "status": "unavailable",
            "source": "SHT45",
            "temperature_c": None,
            "humidity_percent": None,
            "measured_at": None
        }

        # Redirect all database writes to the temporary DB.
        # Skip waiting between cycles for faster testing.

        with patch.object(
            monitor,
            "log_one_reading",
            side_effect=isolated_log
        ), patch.object(
            monitor.time,
            "sleep",
            return_value=None
        ):

            # TEST 1: Three simulated measurements

            print("[1] Three demo monitoring cycles")

            with patch.dict(
                os.environ,
                {"SMARTHATCH_SENSOR_MODE": "demo"}
            ):

                monitor.monitor_loop(max_cycles=3)

            # TEST 2: Three disconnected-sensor cycles

            print()
            print("[2] Three unavailable-sensor cycles")

            with patch.object(
                monitor,
                "get_environment_reading",
                return_value=unavailable
            ):

                monitor.monitor_loop(max_cycles=3)

        # Verify the saved readings.

        with sqlite3.connect(test_db) as conn:

            demo_count = conn.execute("""
                SELECT COUNT(*)
                FROM environment_readings
                WHERE sensor_mode = 'demo'
            """).fetchone()[0]

            unavailable_count = conn.execute("""
                SELECT COUNT(*)
                FROM environment_readings
                WHERE sensor_status = 'unavailable'
            """).fetchone()[0]

        dashboard = get_environment_status(
            db_path=test_db
        )

        checks = {
            "Three demo readings saved":
                demo_count == 3,

            "Only one disconnection saved":
                unavailable_count == 1,

            "Dashboard detects disconnection":
                dashboard["sensor_status"]
                == "Sensor Unavailable",

            "No stale values displayed":
                dashboard["temperature"] is None
                and dashboard["humidity"] is None
        }

        print()
        print("=== Verification ===")

        for name, passed in checks.items():

            print(
                f"{name}: "
                f"{'PASS' if passed else 'FAIL'}"
            )

        if not all(checks.values()):
            raise RuntimeError(
                "Monitoring loop test failed."
            )

        print()
        print("RESULT: PASS")

    print()
    print("Temporary database deleted.")
    print("REAL SmartHatch database was NOT modified.")


if __name__ == "__main__":
    main()
