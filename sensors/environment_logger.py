
"""
SmartHatch Environmental Data Logger

Architecture:
    XH-W3001 -> Independent heater control
    SHT45 -> Raspberry Pi environmental monitoring

Functions:
    - Read the SHT45 interface
    - Store readings in SQLite
    - Distinguish real and simulated data
    - Record unavailable sensor status

This module does NOT control the heater.
"""

import argparse
import os
import sqlite3
import tempfile

from datetime import datetime
from pathlib import Path

from sensors.sht45 import (
    get_environment_reading
)


PROJECT_DIR = Path(__file__).resolve().parents[1]

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


# =========================================================
# TIMESTAMP
# =========================================================

def get_timestamp():

    return datetime.now().astimezone().isoformat(
        timespec="seconds"
    )


# =========================================================
# SAVE ONE READING
# =========================================================

def save_environment_reading(
    reading,
    db_path=DB_PATH
):

    mode = reading["mode"]
    status = reading["status"]
    success = reading["success"]

    if mode not in ("hardware", "demo"):
        raise ValueError(
            f"Invalid sensor mode: {mode}"
        )

    if success:

        if mode == "hardware" and status != "connected":
            raise ValueError(
                "Hardware reading must be connected."
            )

        if mode == "demo" and status != "simulated":
            raise ValueError(
                "Demo reading must be simulated."
            )

        temperature = reading["temperature_c"]
        humidity = reading["humidity_percent"]

        if temperature is None or humidity is None:
            raise ValueError(
                "Successful reading is missing measurements."
            )

    else:

        # Never save stale temperature/humidity values
        # as measurements from an unavailable sensor.

        temperature = None
        humidity = None

    recorded_at = get_timestamp()

    with sqlite3.connect(db_path) as conn:

        cursor = conn.execute("""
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

        """, (

            reading["source"],
            mode,
            status,
            temperature,
            humidity,
            reading["measured_at"]
                if success else None,
            recorded_at

        ))

        record_id = cursor.lastrowid

        conn.commit()

    return {
        "id": record_id,
        "mode": mode,
        "status": status,
        "temperature_c": temperature,
        "humidity_percent": humidity,
        "recorded_at": recorded_at
    }


# =========================================================
# READ SENSOR AND LOG
# =========================================================

def capture_and_store(db_path=DB_PATH):

    reading = get_environment_reading()

    saved = save_environment_reading(
        reading,
        db_path=db_path
    )

    return saved


# =========================================================
# TEMPORARY DATABASE SELF-TEST
# =========================================================

def run_self_test():

    print()
    print("=== SmartHatch Environment Logger Test ===")
    print()

    original_mode = os.environ.get(
        "SMARTHATCH_SENSOR_MODE"
    )

    try:

        with tempfile.TemporaryDirectory() as folder:

            test_db = (
                Path(folder)
                / "environment_logger_test.db"
            )

            # Create only the required test table.
            # No connection to the real database.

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

                conn.commit()

            # =====================================
            # TEST 1: DEMO MODE
            # =====================================

            os.environ[
                "SMARTHATCH_SENSOR_MODE"
            ] = "demo"

            demo = capture_and_store(
                db_path=test_db
            )

            print("[1] Demo Reading")
            print(" Mode:", demo["mode"])
            print(" Status:", demo["status"])
            print(" Temperature:", demo["temperature_c"])
            print(" Humidity:", demo["humidity_percent"])
            print()

            # =====================================
            # TEST 2: HARDWARE MODE
            # =====================================

            os.environ[
                "SMARTHATCH_SENSOR_MODE"
            ] = "hardware"

            hardware = capture_and_store(
                db_path=test_db
            )

            print("[2] Hardware Reading")
            print(" Mode:", hardware["mode"])
            print(" Status:", hardware["status"])
            print(" Temperature:", hardware["temperature_c"])
            print(" Humidity:", hardware["humidity_percent"])
            print()

            # =====================================
            # VERIFY DATABASE
            # =====================================

            with sqlite3.connect(test_db) as conn:

                conn.row_factory = sqlite3.Row

                rows = conn.execute("""
                    SELECT *

                    FROM environment_readings

                    ORDER BY id
                """).fetchall()

            demo_ok = (
                demo["mode"] == "demo"
                and demo["status"] == "simulated"
                and demo["temperature_c"] == 37.6
                and demo["humidity_percent"] == 60.0
            )

            hardware_ok = (
                hardware["mode"] == "hardware"
                and hardware["status"] in (
                    "connected",
                    "unavailable"
                )
            )

            if hardware["status"] == "unavailable":

                hardware_ok = (
                    hardware_ok
                    and hardware["temperature_c"] is None
                    and hardware["humidity_percent"] is None
                )

            count_ok = len(rows) == 2

            print("[3] Database Verification")
            print(" Records:", len(rows))
            print(" Demo Valid:", demo_ok)
            print(" Hardware Valid:", hardware_ok)
            print(" Records Valid:", count_ok)
            print()

            if not all((
                demo_ok,
                hardware_ok,
                count_ok
            )):
                raise RuntimeError(
                    "Environmental logger test failed."
                )

            print("RESULT: PASS")
            print()
            print("Temporary database deleted automatically.")
            print(
                "REAL SmartHatch database was NOT modified."
            )

    finally:

        if original_mode is None:

            os.environ.pop(
                "SMARTHATCH_SENSOR_MODE",
                None
            )

        else:

            os.environ[
                "SMARTHATCH_SENSOR_MODE"
            ] = original_mode


# =========================================================
# COMMAND LINE
# =========================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    actions = parser.add_mutually_exclusive_group(
        required=True
    )

    actions.add_argument(
        "--self-test",
        action="store_true",
        help="Test using a temporary database"
    )

    actions.add_argument(
        "--once",
        action="store_true",
        help="Save one reading to the real database"
    )

    args = parser.parse_args()

    if args.self_test:

        run_self_test()

    elif args.once:

        result = capture_and_store()

        print()
        print("=== Environmental Reading Saved ===")
        print(result)
