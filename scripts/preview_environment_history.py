
"""
SmartHatch Environmental History Graph Preview

Creates a temporary database with synthetic
temperature and humidity measurements.

Purpose:
- Test real-mode and demo-mode graph series
- Test disconnection gaps
- Test the four history ranges
- Verify browser chart rendering

IMPORTANT:
ALL PREVIEW MEASUREMENTS ARE SYNTHETIC.

Does not access or modify the real database.
Does not control the XH-W3001 heater.
"""

import argparse
import math
import sqlite3
import tempfile

from datetime import datetime, timedelta
from pathlib import Path

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    url_for
)

from sensors.environment_history import (
    get_environment_history,
    PERIODS
)


ROOT = Path(__file__).resolve().parents[1]

TEMPLATE_DIR = ROOT / "dashboard" / "templates"


def create_sample_database(db_path):

    now = (
        datetime.now()
        .astimezone()
        .replace(microsecond=0)
    )

    # Three days of sample history.
    # More points in the most recent hour make
    # the 1-hour graph easier to inspect.

    offsets = sorted(
        set(range(0, 72 * 60 + 1, 5))
        | set(range(0, 61))
    )

    outage_offsets = {15, 130, 600, 1250}

    records = []

    for minutes_ago in offsets:

        timestamp = (
            now - timedelta(minutes=minutes_ago)
        ).isoformat(timespec="seconds")

        temperature = round(
            37.5
            + 0.28 * math.sin(minutes_ago / 37),
            2
        )

        humidity = round(
            60.0
            + 3.5 * math.cos(minutes_ago / 54),
            2
        )

        if minutes_ago in outage_offsets:

            records.append((
                "SHT45",
                "hardware",
                "unavailable",
                None,
                None,
                None,
                timestamp
            ))

        else:

            # Synthetic values that imitate the
            # structure of hardware readings.

            records.append((
                "SHT45",
                "hardware",
                "connected",
                temperature,
                humidity,
                timestamp,
                timestamp
            ))

        include_demo = (
            minutes_ago <= 60
            and minutes_ago % 2 == 0
        ) or (
            minutes_ago > 60
            and minutes_ago % 10 == 0
        )

        if include_demo:

            demo_temperature = round(
                38.1
                + 0.35 * math.sin(minutes_ago / 43),
                2
            )

            demo_humidity = round(
                66.0
                + 3.0 * math.cos(minutes_ago / 65),
                2
            )

            records.append((
                "SIMULATED_SHT45",
                "demo",
                "simulated",
                demo_temperature,
                demo_humidity,
                timestamp,
                timestamp
            ))

    with sqlite3.connect(db_path) as conn:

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

    return len(records)


def create_preview_app(db_path):

    app = Flask(
        "SmartHatchHistoryPreview",
        template_folder=str(TEMPLATE_DIR)
    )

    @app.route("/")
    def home():
        return redirect(
            url_for("history_page")
        )

    @app.route("/environment-history")
    def history_page():

        html = render_template(
            "environment_history.html"
        )

        warning = """
        <div role="alert" style="
            margin: 16px auto;
            width: 94%;
            max-width: 1400px;
            padding: 16px;
            background: #fff3d9;
            border: 2px solid #dc8b15;
            border-radius: 10px;
            color: #734300;
            font-weight: bold;
        ">
            SYNTHETIC TEST DATA ONLY —
            ALL measurements on this preview page
            are computer-generated.
            No real SHT45 readings are shown.
        </div>
        """

        if "<main>" not in html:
            raise RuntimeError(
                "History template insertion point missing."
            )

        html = html.replace(
            "<main>",
            warning + "\n<main>",
            1
        )

        # Preview labels are intentionally explicit.
        html = html.replace(
            "Real SHT45 Samples",
            "Synthetic Hardware-Mode Samples"
        )

        html = html.replace(
            "Hardware mode / Real SHT45",
            "Synthetic Hardware-Mode Data"
        )

        return html

    @app.route(
        "/api/environment/history",
        methods=["GET"]
    )
    def preview_history_api():

        period = request.args.get(
            "period",
            "24h"
        )

        if period not in PERIODS:

            return jsonify({
                "error": "Invalid history period",
                "allowed_periods": list(PERIODS)
            }), 400

        result = get_environment_history(
            period=period,
            db_path=db_path
        )

        return jsonify(result)

    return app


def count_records(db_path):

    with sqlite3.connect(db_path) as conn:

        return conn.execute("""
            SELECT COUNT(*)
            FROM environment_readings
        """).fetchone()[0]


def run_self_test(app, db_path):

    client = app.test_client()

    before = count_records(db_path)

    page = client.get("/environment-history")

    responses = {
        period: client.get(
            "/api/environment/history",
            query_string={"period": period}
        )
        for period in PERIODS
    }

    invalid = client.get(
        "/api/environment/history?period=invalid"
    )

    after = count_records(db_path)

    one_hour = responses["1h"].get_json()

    summary = one_hour.get("summary", {})

    checks = {
        "Preview page HTTP 200":
            page.status_code == 200,

        "Synthetic-data warning visible":
            b"SYNTHETIC TEST DATA ONLY" in page.data,

        "Temperature chart present":
            b'temperature-chart' in page.data,

        "Humidity chart present":
            b'humidity-chart' in page.data,

        "All four history periods work":
            all(
                response.status_code == 200
                for response in responses.values()
            ),

        "Synthetic hardware-mode samples available":
            summary.get("real_samples", 0) > 0,

        "Demo-mode samples available":
            summary.get("demo_samples", 0) > 0,

        "Disconnection events available":
            summary.get("disconnection_events", 0) > 0,

        "Invalid period rejected":
            invalid.status_code == 400,

        "Preview records preserved":
            before == after
    }

    print()
    print("=== SmartHatch Graph Preview Test ===")
    print()

    for name, passed in checks.items():
        print(
            f"{name}: "
            f"{'PASS' if passed else 'FAIL'}"
        )

    print()
    print("Temporary test records:", after)

    if not all(checks.values()):
        raise RuntimeError(
            "Graph preview test failed."
        )

    print()
    print("RESULT: PASS")
    print("Real database was NOT modified.")


def main():

    parser = argparse.ArgumentParser()

    group = parser.add_mutually_exclusive_group(
        required=True
    )

    group.add_argument(
        "--self-test",
        action="store_true"
    )

    group.add_argument(
        "--serve",
        action="store_true"
    )

    args = parser.parse_args()

    # A temporary directory is used for BOTH modes.
    # It is removed when the program finishes.

    with tempfile.TemporaryDirectory(
        prefix="smarthatch_graph_preview_"
    ) as folder:

        db_path = Path(folder) / "synthetic_history.db"

        count = create_sample_database(
            db_path
        )

        app = create_preview_app(
            db_path
        )

        if args.self_test:

            run_self_test(
                app,
                db_path
            )

        else:

            print()
            print("=== SmartHatch Graph Preview ===")
            print("SYNTHETIC DATA ONLY")
            print("Temporary records:", count)
            print()
            print("Port: 5004")
            print("Press Ctrl+C to stop.")
            print()

            app.run(
                host="0.0.0.0",
                port=5004,
                debug=False,
                use_reloader=False
            )


if __name__ == "__main__":
    main()
