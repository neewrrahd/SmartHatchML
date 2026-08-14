from flask import Flask, render_template
import sqlite3
from pathlib import Path
from datetime import datetime

app = Flask(__name__)

PROJECT_DIR = Path.home() / "SmartHatchML"
DB_PATH = PROJECT_DIR / "metadata" / "smarthatch.db"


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

    environment = {
        "temperature": None,
        "humidity": None,
        "heater": "Not Connected",
        "fan": "Not Connected"
    }

    return render_template(
        "index.html",
        chicken=chicken,
        duck=duck,
        goose=goose,
        active_eggs=active_eggs,
        flagged_eggs=flagged_eggs,
        environment=environment
    )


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