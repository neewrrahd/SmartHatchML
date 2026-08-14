from flask import Flask, render_template, request
import sqlite3
from pathlib import Path
from datetime import datetime

app = Flask(__name__)

PROJECT_DIR = Path.home() / "SmartHatchML"
DB_PATH = PROJECT_DIR / "metadata" / "smarthatch.db"
ESP32_TIMEOUT_SECONDS = 15

def get_eggs():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    rows = conn.execute("""
        SELECT
            slot_id,
            egg_type,
            date_inserted,
            incubation_day,
            development_status,
            confidence,
            removal_flag
        FROM eggs
        ORDER BY slot_id
    """).fetchall()

    conn.close()

    eggs = []
    current_time = datetime.now()

    for row in rows:
        egg = dict(row)

        if (
            egg["date_inserted"] is not None
            and egg["development_status"] != "Empty"
        ):
            try:
                inserted_time = datetime.fromisoformat(
                    egg["date_inserted"]
                )

                elapsed = current_time - inserted_time
                egg["display_day"] = max(elapsed.days + 1, 1)

            except ValueError:
                egg["display_day"] = egg["incubation_day"]

        else:
            egg["display_day"] = 0

        eggs.append(egg)

    return eggs


def get_environment():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    row = conn.execute("""
        SELECT
            temperature,
            humidity,
            heater_status,
            fan_status,
            last_updated
        FROM environment
        WHERE id = 1
    """).fetchone()

    conn.close()

    if row is None or row["last_updated"] is None:
        return {
            "temperature": None,
            "humidity": None,
            "heater": "Disconnected",
            "fan": "Disconnected",
            "last_updated": None,
            "connected": False
        }

    try:
        last_updated = datetime.fromisoformat(
            row["last_updated"]
        )

        elapsed = datetime.now() - last_updated

        connected = (
            elapsed.total_seconds()
            <= ESP32_TIMEOUT_SECONDS
        )

    except ValueError:
        connected = False

    if not connected:
        return {
            "temperature": None,
            "humidity": None,
            "heater": "Disconnected",
            "fan": "Disconnected",
            "last_updated": row["last_updated"],
            "connected": False
        }

    return {
        "temperature": row["temperature"],
        "humidity": row["humidity"],
        "heater": row["heater_status"],
        "fan": row["fan_status"],
        "last_updated": row["last_updated"],
        "connected": True
    }


@app.route("/")
def dashboard():
    eggs = get_eggs()

    chicken = [
        egg for egg in eggs
        if egg["egg_type"] == "Chicken"
    ]

    duck = [
        egg for egg in eggs
        if egg["egg_type"] == "Duck"
    ]

    goose = [
        egg for egg in eggs
        if egg["egg_type"] == "Goose"
    ]

    active_eggs = sum(
        1 for egg in eggs
        if egg["development_status"] != "Empty"
    )

    flagged_eggs = sum(
        1 for egg in eggs
        if egg["removal_flag"] == 1
    )

    environment = get_environment()

    return render_template(
        "index.html",
        chicken=chicken,
        duck=duck,
        goose=goose,
        active_eggs=active_eggs,
        flagged_eggs=flagged_eggs,
        environment=environment
    )


@app.route("/api/environment", methods=["POST"])
def update_environment():
    data = request.get_json(silent=True)

    if not data:
        return {
            "status": "error",
            "message": "No JSON data received"
        }, 400

    required_fields = [
        "temperature",
        "humidity",
        "heater",
        "fan"
    ]

    missing_fields = [
        field
        for field in required_fields
        if field not in data
    ]

    if missing_fields:
        return {
            "status": "error",
            "message": "Missing fields: " + ", ".join(missing_fields)
        }, 400

    try:
        temperature = float(data["temperature"])
        humidity = float(data["humidity"])

    except (TypeError, ValueError):
        return {
            "status": "error",
            "message": "Temperature and humidity must be numbers"
        }, 400

    heater = str(data["heater"]).upper()
    fan = str(data["fan"]).upper()

    if heater not in ["ON", "OFF"]:
        return {
            "status": "error",
            "message": "Heater must be ON or OFF"
        }, 400

    if fan not in ["ON", "OFF"]:
        return {
            "status": "error",
            "message": "Fan must be ON or OFF"
        }, 400

    timestamp = datetime.now().isoformat(timespec="seconds")

    conn = sqlite3.connect(DB_PATH)

    conn.execute("""
        UPDATE environment
        SET temperature = ?,
            humidity = ?,
            heater_status = ?,
            fan_status = ?,
            last_updated = ?
        WHERE id = 1
    """, (
        temperature,
        humidity,
        heater,
        fan,
        timestamp
    ))

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "temperature": temperature,
        "humidity": humidity,
        "heater": heater,
        "fan": fan,
        "last_updated": timestamp
    }


@app.route("/health")
def health():
    return {
        "status": "online",
        "system": "SmartHatch"
    }


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )