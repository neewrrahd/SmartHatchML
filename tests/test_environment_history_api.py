
"""
SmartHatch Environmental History API Test

Tests the Flask environmental history endpoint
using a temporary SQLite database.

No physical SHT45 sensor required.
No real SmartHatch database modifications.
"""

import sqlite3
import tempfile

from datetime import datetime, timedelta
from importlib import import_module
from pathlib import Path
from unittest.mock import patch


def main():

    print()
    print("=== SmartHatch History API Test ===")
    print()

    dashboard = import_module("dashboard.app")

    now = datetime.now().astimezone()

    timestamp = (
        now - timedelta(minutes=5)
    ).isoformat(timespec="seconds")

    with tempfile.TemporaryDirectory() as folder:

        test_db = Path(folder) / "history_api_test.db"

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

            records = [
                (
                    "SHT45",
                    "hardware",
                    "connected",
                    37.5,
                    60.0,
                    timestamp,
                    timestamp
                ),
                (
                    "SIMULATED_SHT45",
                    "demo",
                    "simulated",
                    38.0,
                    65.0,
                    timestamp,
                    timestamp
                ),
                (
                    "SHT45",
                    "hardware",
                    "unavailable",
                    None,
                    None,
                    None,
                    timestamp
                )
            ]

            conn.executemany("""
                INSERT INTO environment_readings (
                    sensor_name,
                    sensor_mode,
                    sensor_status,
                    temperature_c,
                    humidity_percent,
                    measured_at,
                    recorded_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, records)

            conn.commit()

        # Redirect the Flask history API to the test DB.
        # Existing egg management is never called.

        with patch.object(
            dashboard,
            "DB_PATH",
            test_db
        ):

            client = dashboard.app.test_client()

            periods = ["1h", "24h", "7d", "30d"]

            responses = {
                period: client.get(
                    "/api/environment/history",
                    query_string={"period": period}
                )
                for period in periods
            }

            invalid = client.get(
                "/api/environment/history",
                query_string={"period": "invalid"}
            )

        valid_status = all(
            response.status_code == 200
            for response in responses.values()
        )

        valid_counts = (
            valid_status
            and all(
                response.get_json()["summary"]["total_records"]
                == 3
                for response in responses.values()
            )
        )

        data = (
            responses["24h"].get_json()
            if responses["24h"].status_code == 200
            else {}
        )

        summary = data.get("summary", {})
        points = data.get("points", [])

        with sqlite3.connect(test_db) as conn:

            count_after = conn.execute("""
                SELECT COUNT(*)
                FROM environment_readings
            """).fetchone()[0]

        checks = {
            "All four periods return HTTP 200":
                valid_status,

            "All periods retrieve test records":
                valid_counts,

            "Real readings counted correctly":
                summary.get("real_samples") == 1,

            "Demo readings counted separately":
                summary.get("demo_samples") == 1,

            "Sensor disconnection counted":
                summary.get("disconnection_events") == 1,

            "Three separate history points":
                len(points) == 3,

            "Invalid period rejected (HTTP 400)":
                invalid.status_code == 400,

            "Test records preserved":
                count_after == 3
        }

        for name, passed in checks.items():

            print(
                f"{name}: "
                f"{'PASS' if passed else 'FAIL'}"
            )

        print()
        print("History points:", len(points))
        print("Test database records:", count_after)

        if not all(checks.values()):
            raise RuntimeError(
                "Environmental history API test failed."
            )

        print()
        print("RESULT: PASS")

    print()
    print("Temporary database deleted.")
    print("REAL SmartHatch database was NOT modified.")


if __name__ == "__main__":
    main()
