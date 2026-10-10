
"""
SmartHatch Environmental History

Retrieves historical SHT45 temperature and humidity
measurements for dashboard graphs.

Features:
- 1 hour, 24 hours, 7 days, and 30 days
- Time-bucket averages to reduce graph data
- Real and simulated measurements kept separate
- Sensor disconnection events included
- SQLite opened in read-only mode
- Temporary-database self-test

This module does NOT control the heater.
"""

import argparse
import json
import sqlite3
import tempfile

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


PERIODS = {
    "1h": {
        "hours": 1,
        "bucket_seconds": 60
    },
    "24h": {
        "hours": 24,
        "bucket_seconds": 900
    },
    "7d": {
        "hours": 168,
        "bucket_seconds": 3600
    },
    "30d": {
        "hours": 720,
        "bucket_seconds": 14400
    }
}


def get_environment_history(
    period="24h",
    db_path=DB_PATH,
    now=None
):
    """
    Return summarized environmental history.

    All database connections use SQLite read-only mode.
    """

    if period not in PERIODS:
        raise ValueError(
            f"Unsupported history period: {period}"
        )

    now = (
        now
        if now is not None
        else datetime.now().astimezone()
    )

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError(
            "History timestamps must include a timezone."
        )

    settings = PERIODS[period]

    start = now - timedelta(
        hours=settings["hours"]
    )

    bucket_seconds = settings["bucket_seconds"]

    result = {
        "status": "ok",
        "period": period,
        "bucket_seconds": bucket_seconds,
        "start_at": start.isoformat(
            timespec="seconds"
        ),
        "end_at": now.isoformat(
            timespec="seconds"
        ),
        "points": [],
        "summary": {
            "real_samples": 0,
            "demo_samples": 0,
            "disconnection_events": 0,
            "total_records": 0
        }
    }

    path = Path(db_path)

    if not path.is_file():
        result["status"] = "database_unavailable"
        return result

    try:

        # Opening with mode=ro prevents any database writes
        # or accidental creation of a new database.

        uri = path.resolve().as_uri() + "?mode=ro"

        with closing(
            sqlite3.connect(uri, uri=True)
        ) as conn:

            conn.row_factory = sqlite3.Row

            rows = conn.execute("""
                SELECT

                    (
                        CAST(
                            strftime('%s', recorded_at)
                            AS INTEGER
                        ) / ?
                    ) * ? AS bucket_epoch,

                    sensor_mode,
                    sensor_status,

                    COUNT(*) AS sample_count,

                    AVG(
                        CASE
                            WHEN (
                                (
                                    sensor_mode = 'hardware'
                                    AND sensor_status = 'connected'
                                )
                                OR
                                (
                                    sensor_mode = 'demo'
                                    AND sensor_status = 'simulated'
                                )
                            )
                            AND temperature_c BETWEEN -40 AND 125
                            AND humidity_percent BETWEEN 0 AND 100
                            THEN temperature_c
                        END
                    ) AS avg_temperature,

                    AVG(
                        CASE
                            WHEN (
                                (
                                    sensor_mode = 'hardware'
                                    AND sensor_status = 'connected'
                                )
                                OR
                                (
                                    sensor_mode = 'demo'
                                    AND sensor_status = 'simulated'
                                )
                            )
                            AND temperature_c BETWEEN -40 AND 125
                            AND humidity_percent BETWEEN 0 AND 100
                            THEN humidity_percent
                        END
                    ) AS avg_humidity

                FROM environment_readings

                WHERE
                    recorded_at >= ?
                    AND recorded_at <= ?

                GROUP BY
                    bucket_epoch,
                    sensor_mode,
                    sensor_status

                ORDER BY
                    bucket_epoch ASC,
                    sensor_mode ASC,
                    sensor_status ASC
            """, (
                bucket_seconds,
                bucket_seconds,
                result["start_at"],
                result["end_at"]
            )).fetchall()

    except sqlite3.Error:
        result["status"] = "readings_unavailable"
        return result

    for row in rows:

        if row["bucket_epoch"] is None:
            continue

        mode = row["sensor_mode"]
        status = row["sensor_status"]

        timestamp = datetime.fromtimestamp(
            row["bucket_epoch"],
            tz=now.tzinfo
        ).isoformat(timespec="seconds")

        temperature = row["avg_temperature"]
        humidity = row["avg_humidity"]

        sample_count = row["sample_count"]

        if mode == "hardware" and status == "connected":
            label = "REAL SHT45"
            result["summary"]["real_samples"] += sample_count

        elif mode == "demo" and status == "simulated":
            label = "SIMULATED"
            result["summary"]["demo_samples"] += sample_count

        elif status == "unavailable":
            label = "SENSOR UNAVAILABLE"
            result["summary"]["disconnection_events"] += (
                sample_count
            )

        else:
            label = "OTHER STATUS"

        result["points"].append({
            "timestamp": timestamp,
            "mode": mode,
            "sensor_status": status,
            "label": label,
            "temperature_c": (
                round(temperature, 2)
                if temperature is not None
                else None
            ),
            "humidity_percent": (
                round(humidity, 2)
                if humidity is not None
                else None
            ),
            "sample_count": sample_count
        })

        result["summary"]["total_records"] += sample_count

    return result


def run_self_test():

    print()
    print("=== SmartHatch Environment History Test ===")
    print()

    with tempfile.TemporaryDirectory() as folder:

        test_db = Path(folder) / "history_test.db"

        # Fixed time makes this test repeatable.

        tz = timezone(timedelta(hours=8))

        now = datetime(
            2026, 10, 10, 15, 0, 0,
            tzinfo=tz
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

            def insert(
                minutes_ago,
                mode,
                status,
                temperature,
                humidity
            ):

                timestamp = (
                    now - timedelta(minutes=minutes_ago)
                ).isoformat(timespec="seconds")

                conn.execute("""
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
                    "SHT45" if mode == "hardware"
                    else "SIMULATED_SHT45",
                    mode,
                    status,
                    temperature,
                    humidity,
                    timestamp if temperature is not None
                    else None,
                    timestamp
                ))

            # Two real readings in the same minute.

            insert(20.5, "hardware", "connected", 37.4, 58)
            insert(20.4, "hardware", "connected", 37.6, 62)

            # Demo data must be separate from real data.

            insert(10, "demo", "simulated", 39.0, 70)

            # Unavailable status must not have fake measurements.

            insert(5, "hardware", "unavailable", None, None)

            # Reading outside the 1-hour window.

            insert(120, "hardware", "connected", 37.2, 61)

            conn.commit()

        one_hour = get_environment_history(
            "1h", test_db, now
        )

        one_day = get_environment_history(
            "24h", test_db, now
        )

        seven_days = get_environment_history(
            "7d", test_db, now
        )

        thirty_days = get_environment_history(
            "30d", test_db, now
        )

        real_points = [
            point
            for point in one_hour["points"]
            if point["label"] == "REAL SHT45"
        ]

        demo_points = [
            point
            for point in one_hour["points"]
            if point["label"] == "SIMULATED"
        ]

        missing_points = [
            point
            for point in one_hour["points"]
            if point["sensor_status"] == "unavailable"
        ]

        missing_db = get_environment_history(
            "1h",
            Path(folder) / "missing.db",
            now
        )

        try:
            get_environment_history(
                "invalid",
                test_db,
                now
            )
        except ValueError:
            invalid_period_rejected = True
        else:
            invalid_period_rejected = False

        checks = {
            "One-hour filter works":
                one_hour["summary"]["total_records"] == 4,

            "Real readings grouped correctly":
                len(real_points) == 1
                and real_points[0]["sample_count"] == 2
                and real_points[0]["temperature_c"] == 37.5
                and real_points[0]["humidity_percent"] == 60.0,

            "Demo data separated":
                len(demo_points) == 1
                and demo_points[0]["temperature_c"] == 39.0,

            "Disconnection preserved":
                len(missing_points) == 1
                and missing_points[0]["temperature_c"] is None
                and missing_points[0]["humidity_percent"] is None,

            "24-hour filter works":
                one_day["summary"]["total_records"] == 5,

            "7-day filter works":
                seven_days["summary"]["total_records"] == 5,

            "30-day filter works":
                thirty_days["summary"]["total_records"] == 5,

            "Missing database handled":
                missing_db["status"] == "database_unavailable",

            "Invalid period rejected":
                invalid_period_rejected
        }

        for name, passed in checks.items():
            print(
                f"{name}: "
                f"{'PASS' if passed else 'FAIL'}"
            )

        print()
        print("1-hour chart points:", len(one_hour["points"]))
        print("1-hour real samples:", one_hour["summary"]["real_samples"])
        print("1-hour demo samples:", one_hour["summary"]["demo_samples"])

        if not all(checks.values()):
            raise RuntimeError(
                "Environment history test failed."
            )

        print()
        print("RESULT: PASS")

    print()
    print("Temporary database deleted.")
    print("REAL SmartHatch database was NOT modified.")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--self-test",
        action="store_true"
    )

    args = parser.parse_args()

    if args.self_test:
        run_self_test()
    else:
        print(json.dumps(
            get_environment_history(),
            indent=4
        ))
        