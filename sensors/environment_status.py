
"""
SmartHatch Environmental Dashboard Reader

Reads the latest saved environmental measurement.

Features:
- Real SHT45 measurement display
- Clearly labeled demonstration mode
- Missing sensor detection
- Stale data detection
- Independent XH-W3001 heater status

This module does NOT operate the heater
and does NOT modify the database.
"""

import json
import math
import sqlite3

from datetime import datetime
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)

CONFIG_PATH = (
    PROJECT_DIR
    / "config"
    / "environment.json"
)


def get_stale_limit():

    try:
        with open(CONFIG_PATH, "r") as file:
            config = json.load(file)

        return max(
            1,
            int(config.get("stale_after_seconds", 20))
        )

    except (OSError, ValueError, TypeError):
        return 20


def empty_environment(
    status="No Readings",
    last_updated=None
):

    return {
        "temperature": None,
        "humidity": None,
        "heater": "Independent - Not Monitored",
        "fan": "Not Monitored",
        "connected": False,
        "sensor_status": status,
        "sensor_mode": "hardware",
        "sensor_source": "SHT45",
        "is_demo": False,
        "last_updated": last_updated,
        "data_label": "NO LIVE DATA"
    }


def get_environment_status(
    db_path=None,
    stale_after_seconds=None
):

    path = Path(db_path) if db_path else DB_PATH

    if not path.is_file():
        return empty_environment(
            "Database Unavailable"
        )

    try:

        with sqlite3.connect(path) as conn:

            conn.row_factory = sqlite3.Row

            row = conn.execute("""
                SELECT
                    sensor_name,
                    sensor_mode,
                    sensor_status,
                    temperature_c,
                    humidity_percent,
                    measured_at,
                    recorded_at

                FROM environment_readings

                ORDER BY id DESC

                LIMIT 1
            """).fetchone()

    except sqlite3.Error:

        return empty_environment(
            "Readings Unavailable"
        )

    if row is None:
        return empty_environment(
            "Awaiting SHT45"
        )

    updated = row["recorded_at"]

    try:

        timestamp = datetime.fromisoformat(
            updated
        )

        if timestamp.tzinfo is None:
            raise ValueError(
                "Timestamp lacks timezone"
            )

        age_seconds = (
            datetime.now().astimezone()
            - timestamp
        ).total_seconds()

    except (TypeError, ValueError):

        return empty_environment(
            "Invalid Timestamp",
            updated
        )

    limit = (
        stale_after_seconds
        if stale_after_seconds is not None
        else get_stale_limit()
    )

    if age_seconds < -5 or age_seconds > limit:

        return empty_environment(
            "Stale Data",
            updated
        )

    mode = row["sensor_mode"]
    status = row["sensor_status"]

    if (
        mode not in ("demo", "hardware")
        or
        (
            mode == "demo"
            and status != "simulated"
        )
        or
        (
            mode == "hardware"
            and status != "connected"
        )
    ):

        return empty_environment(
            "Sensor Unavailable",
            updated
        )

    temperature = row["temperature_c"]
    humidity = row["humidity_percent"]

    if temperature is None or humidity is None:
        return empty_environment(
            "Missing Measurements",
            updated
        )

    if not (
        math.isfinite(temperature)
        and math.isfinite(humidity)
        and 0 <= humidity <= 100
    ):

        return empty_environment(
            "Invalid Measurements",
            updated
        )

    is_demo = mode == "demo"

    return {
        "temperature": temperature,
        "humidity": humidity,
        "heater": "Independent - Not Monitored",
        "fan": "Not Monitored",
        "connected": not is_demo,
        "sensor_status": (
            "Simulated" if is_demo else "Connected"
        ),
        "sensor_mode": mode,
        "sensor_source": row["sensor_name"],
        "is_demo": is_demo,
        "last_updated": updated,
        "data_label": (
            "SIMULATED DATA - NOT REAL"
            if is_demo
            else "LIVE SHT45"
        )
    }


if __name__ == "__main__":

    result = get_environment_status()

    print()
    print("=== SmartHatch Environment Status ===")
    print()

    print(
        json.dumps(
            result,
            indent=4
        )
    )
