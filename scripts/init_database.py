import sqlite3
from pathlib import Path


DB_PATH = (
    Path.home()
    / "SmartHatchML"
    / "metadata"
    / "smarthatch.db"
)


def initialize_database():

    # Make sure metadata directory exists.
    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()


    # =========================================
    # EGG TRACKING TABLE
    # =========================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS eggs (
            slot_id TEXT PRIMARY KEY,
            egg_type TEXT NOT NULL,
            date_inserted TEXT,
            incubation_day INTEGER DEFAULT 0,
            development_status TEXT DEFAULT 'Empty',
            confidence REAL,
            removal_flag INTEGER DEFAULT 0,
            egg_session_id TEXT
        )
    """)


    # =========================================
    # ML PREDICTION HISTORY
    # =========================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ml_predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slot_id TEXT NOT NULL,
            egg_session_id TEXT,
            prediction_type TEXT NOT NULL,
            prediction TEXT NOT NULL,
            confidence REAL,
            model_name TEXT,
            image_path TEXT,
            created_at TEXT NOT NULL,

            FOREIGN KEY (slot_id)
            REFERENCES eggs(slot_id)
        )
    """)


    # Lookup by slot/type.

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_ml_predictions_slot_type

        ON ml_predictions (
            slot_id,
            prediction_type,
            created_at
        )
    """)


    # Lookup by egg session/type.

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_ml_predictions_session_type

        ON ml_predictions (
            egg_session_id,
            prediction_type,
            created_at
        )
    """)


    # =========================================
    # ENVIRONMENT MONITORING
    # =========================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS environment (
            id INTEGER PRIMARY KEY,
            temperature REAL,
            humidity REAL,
            heater_status TEXT DEFAULT 'Not Connected',
            fan_status TEXT DEFAULT 'Not Connected',
            last_updated TEXT
        )
    """)


    cursor.execute("""
        INSERT OR IGNORE INTO environment (
            id,
            temperature,
            humidity,
            heater_status,
            fan_status,
            last_updated
        )

        VALUES (
            1,
            NULL,
            NULL,
            'Not Connected',
            'Not Connected',
            NULL
        )
    """)


    # =========================================
    # 30 PERMANENT TRAY POSITIONS
    # =========================================

    slots = []


    # Chicken: C01-C10

    for i in range(1, 11):

        slots.append(
            (
                f"C{i:02}",
                "Chicken"
            )
        )


    # Duck: D01-D10

    for i in range(1, 11):

        slots.append(
            (
                f"D{i:02}",
                "Duck"
            )
        )


    # Goose: G01-G10

    for i in range(1, 11):

        slots.append(
            (
                f"G{i:02}",
                "Goose"
            )
        )


    for slot_id, egg_type in slots:

        cursor.execute("""
            INSERT OR IGNORE INTO eggs (
                slot_id,
                egg_type,
                incubation_day,
                development_status,
                removal_flag,
                egg_session_id
            )

            VALUES (
                ?,
                ?,
                0,
                'Empty',
                0,
                NULL
            )
        """, (
            slot_id,
            egg_type
        ))


    conn.commit()


    # =========================================
    # VERIFY
    # =========================================

    total_slots = cursor.execute("""
        SELECT COUNT(*)
        FROM eggs
    """).fetchone()[0]


    conn.close()


    print(
        "=== SmartHatch Database Initialization ==="
    )

    print(
        f"Database: {DB_PATH}"
    )

    print(
        f"Total egg positions: {total_slots}"
    )

    print(
        "Database is ready."
    )

    print(
        "Existing egg records were preserved."
    )


if __name__ == "__main__":

    initialize_database()