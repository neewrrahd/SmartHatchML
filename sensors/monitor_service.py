
"""
SmartHatch Automatic Environmental Monitoring Service

Architecture:
    XH-W3001 -> Independent heater controller
    SHT45 -> Raspberry Pi temperature/humidity monitoring

Features:
- Periodic environmental readings
- SQLite logging
- Hardware and demo modes
- Sensor disconnection detection
- Avoids duplicate unavailable-sensor records
- Safe temporary-database self-test

This module NEVER controls the heater.
"""

import argparse
import math
import sqlite3
import tempfile
import time

from datetime import datetime
from pathlib import Path

from sensors.sht45 import (
    get_environment_reading,
    load_config
)

from sensors.environment_logger import (
    save_environment_reading
)

from sensors.environment_status import (
    get_environment_status
)

from sensors.storage_guard import (
    check_storage
)


PROJECT_DIR = Path(__file__).resolve().parents[1]

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


def log_one_reading(reading, db_path=DB_PATH):
    """
    Save successful measurements.

    For unavailable sensors, save the change
    in status once. Skip identical consecutive
    unavailable states.
    """

    mode = reading["mode"]
    status = reading["status"]
    success = reading["success"]

    if success:

        temperature = float(
            reading["temperature_c"]
        )

        humidity = float(
            reading["humidity_percent"]
        )

        if not (
            math.isfinite(temperature)
            and math.isfinite(humidity)
            and 0 <= humidity <= 100
        ):
            raise ValueError(
                "Invalid environmental measurement."
            )

    else:

        with sqlite3.connect(db_path) as conn:

            previous = conn.execute("""
                SELECT
                    sensor_mode,
                    sensor_status

                FROM environment_readings

                ORDER BY id DESC
                LIMIT 1
            """).fetchone()

        if previous == (mode, status):

            return {
                "action": "skipped",
                "mode": mode,
                "status": status,
                "reason": "Duplicate unavailable state"
            }

    # Prevent SQLite writes when storage is critically low.
    storage = check_storage(db_path)

    if not storage["write_allowed"]:
        return {
            "action": "blocked",
            "mode": mode,
            "status": status,
            "reason": "Low disk space",
            "free_space_gb": storage["free_space_gb"]
        }

    saved = save_environment_reading(
        reading,
        db_path=db_path
    )

    return {
        "action": "saved",
        **saved
    }


def monitor_loop(max_cycles=None):
    """
    Collect sensor readings periodically.

    Does not start automatically at boot yet.
    """

    config = load_config()

    interval = float(
        config.get("read_interval_seconds", 5)
    )

    if not math.isfinite(interval) or interval < 1:
        raise ValueError(
            "Read interval must be at least 1 second."
        )

    print()
    print("=== SmartHatch Environment Monitor ===")
    print("Heater: XH-W3001 (Independent)")
    print(f"Reading interval: {interval} seconds")
    print("Press Ctrl+C to stop.")
    print()

    cycles = 0
    storage_blocked = False

    try:

        while (
            max_cycles is None
            or cycles < max_cycles
        ):

            reading = get_environment_reading()

            result = log_one_reading(
                reading
            )

            if result["action"] == "blocked":

                if not storage_blocked:
                    print(
                        "[STORAGE WARNING] Environmental logging "
                        "paused: less than 1 GiB available.",
                        flush=True
                    )

                storage_blocked = True

            elif result["action"] == "saved":

                if storage_blocked:
                    print(
                        "[STORAGE OK] Environmental logging resumed.",
                        flush=True
                    )

                    storage_blocked = False

                print(
                    f"[{datetime.now().strftime('%H:%M:%S')}] "
                    f"{result['mode']} / "
                    f"{result['status']} | "
                    f"T={result['temperature_c']} | "
                    f"RH={result['humidity_percent']}"
                )

            cycles += 1

            if (
                max_cycles is None
                or cycles < max_cycles
            ):
                time.sleep(interval)

    except KeyboardInterrupt:
        print()
        print("Monitoring stopped safely.")


def run_self_test():
    """
    Test using simulated inputs and a temporary DB.

    No sensor access.
    No real database modifications.
    """

    print()
    print("=== SmartHatch Monitor Service Test ===")
    print()

    with tempfile.TemporaryDirectory() as folder:

        test_db = (
            Path(folder)
            / "monitor_test.db"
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

        unavailable = {
            "success": False,
            "mode": "hardware",
            "status": "unavailable",
            "source": "SHT45",
            "temperature_c": None,
            "humidity_percent": None,
            "measured_at": None
        }

        timestamp = (
            datetime.now()
            .astimezone()
            .isoformat(timespec="seconds")
        )

        demo = {
            "success": True,
            "mode": "demo",
            "status": "simulated",
            "source": "SIMULATED_SHT45",
            "temperature_c": 37.6,
            "humidity_percent": 60.0,
            "measured_at": timestamp
        }

        connected = {
            "success": True,
            "mode": "hardware",
            "status": "connected",
            "source": "SHT45",
            "temperature_c": 37.5,
            "humidity_percent": 59.0,
            "measured_at": timestamp
        }

        first = log_one_reading(
            unavailable, test_db
        )

        duplicate = log_one_reading(
            unavailable, test_db
        )

        simulated = log_one_reading(
            demo, test_db
        )

        live = log_one_reading(
            connected, test_db
        )

        disconnected = log_one_reading(
            unavailable, test_db
        )

        with sqlite3.connect(test_db) as conn:

            count = conn.execute("""
                SELECT COUNT(*)
                FROM environment_readings
            """).fetchone()[0]

        dashboard = get_environment_status(
            db_path=test_db
        )

        checks = {
            "First unavailable state saved":
                first["action"] == "saved",

            "Duplicate unavailable skipped":
                duplicate["action"] == "skipped",

            "Demo reading saved":
                simulated["action"] == "saved",

            "Hardware reading saved":
                live["action"] == "saved",

            "Disconnection recorded":
                disconnected["action"] == "saved",

            "Correct record count":
                count == 4,

            "Dashboard detects unavailable sensor":
                dashboard["sensor_status"]
                == "Sensor Unavailable"
        }

        for name, passed in checks.items():

            print(
                f"{name}: "
                f"{'PASS' if passed else 'FAIL'}"
            )

        print()
        print("Database records:", count)

        if not all(checks.values()):
            raise RuntimeError(
                "Monitoring service test failed."
            )

        print()
        print("RESULT: PASS")
        print("Temporary database deleted automatically.")
        print("REAL SmartHatch database was NOT modified.")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    actions = parser.add_mutually_exclusive_group(
        required=True
    )

    actions.add_argument(
        "--self-test",
        action="store_true",
        help="Test without changing the real database"
    )

    actions.add_argument(
        "--run",
        action="store_true",
        help="Start periodic monitoring"
    )

    parser.add_argument(
        "--cycles",
        type=int,
        default=None,
        help="Optional number of monitoring cycles"
    )

    args = parser.parse_args()

    if args.self_test:

        run_self_test()

    else:

        if (
            args.cycles is not None
            and args.cycles < 1
        ):
            parser.error(
                "--cycles must be at least 1"
            )

        monitor_loop(
            max_cycles=args.cycles
        )
