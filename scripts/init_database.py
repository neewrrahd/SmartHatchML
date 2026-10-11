import sqlite3

from pathlib import Path


DB_PATH = (
    Path.home()
    / "SmartHatchML"
    / "metadata"
    / "smarthatch.db"
)


def initialize_database():

    # =====================================================
    # MAKE SURE METADATA DIRECTORY EXISTS
    # =====================================================

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )


    conn = sqlite3.connect(
        DB_PATH
    )

    cursor = conn.cursor()


    # =====================================================
    # EGG TRACKING TABLE
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS eggs (

            slot_id TEXT PRIMARY KEY,

            egg_type TEXT NOT NULL,

            date_inserted TEXT,

            incubation_day INTEGER
                DEFAULT 0,

            development_status TEXT
                DEFAULT 'Empty',

            confidence REAL,

            removal_flag INTEGER
                DEFAULT 0,

            egg_session_id TEXT
        )
    """)


    # =====================================================
    # PERMANENT EGG SESSION ARCHIVE
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS egg_sessions (

            egg_session_id TEXT PRIMARY KEY,

            slot_id TEXT NOT NULL,

            egg_type TEXT NOT NULL,

            inserted_at TEXT,

            ended_at TEXT,

            end_reason TEXT,

            session_status TEXT NOT NULL
                DEFAULT 'active',

            FOREIGN KEY (slot_id)
            REFERENCES eggs(slot_id)
        )
    """)


    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_egg_sessions_slot

        ON egg_sessions (
            slot_id,
            inserted_at
        )
    """)


    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_egg_sessions_status

        ON egg_sessions (
            session_status
        )
    """)


    # =====================================================
    # ML PREDICTION HISTORY
    # =====================================================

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
            REFERENCES eggs(slot_id),

            FOREIGN KEY (egg_session_id)
            REFERENCES egg_sessions(egg_session_id)
        )
    """)


    # =====================================================
    # ML INDEXES
    # =====================================================

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_ml_predictions_slot_type

        ON ml_predictions (
            slot_id,
            prediction_type,
            created_at
        )
    """)


    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_ml_predictions_session_type

        ON ml_predictions (
            egg_session_id,
            prediction_type,
            created_at
        )
    """)


    # =====================================================
    # ENVIRONMENT MONITORING
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS environment (

            id INTEGER PRIMARY KEY,

            temperature REAL,

            humidity REAL,

            heater_status TEXT
                DEFAULT 'Not Connected',

            fan_status TEXT
                DEFAULT 'Not Connected',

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


    # =====================================================
    # SHT45 ENVIRONMENTAL READING HISTORY
    # =====================================================

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS environment_readings (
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

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_environment_readings_time
        ON environment_readings (recorded_at)
    """)


    # =====================================================
    # 30 PERMANENT TRAY POSITIONS
    # =====================================================

    slots = []


    # -----------------------------------------------------
    # CHICKEN C01-C10
    # -----------------------------------------------------

    for i in range(
        1,
        11
    ):

        slots.append(
            (
                f"C{i:02}",
                "Chicken"
            )
        )


    # -----------------------------------------------------
    # DUCK D01-D10
    # -----------------------------------------------------

    for i in range(
        1,
        11
    ):

        slots.append(
            (
                f"D{i:02}",
                "Duck"
            )
        )


    # -----------------------------------------------------
    # GOOSE G01-G10
    # -----------------------------------------------------

    for i in range(
        1,
        11
    ):

        slots.append(
            (
                f"G{i:02}",
                "Goose"
            )
        )


    for (
        slot_id,
        egg_type
    ) in slots:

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


    # =====================================================
    # BACKFILL CURRENT ACTIVE EGG SESSIONS
    # =====================================================

    cursor.execute("""
        INSERT OR IGNORE INTO egg_sessions (

            egg_session_id,
            slot_id,
            egg_type,
            inserted_at,
            ended_at,
            end_reason,
            session_status

        )

        SELECT

            egg_session_id,
            slot_id,
            egg_type,
            date_inserted,
            NULL,
            NULL,
            'active'

        FROM eggs

        WHERE development_status != 'Empty'

          AND egg_session_id IS NOT NULL
    """)


    # =====================================================
    # MAKE CURRENT SESSIONS ACTIVE
    # =====================================================

    cursor.execute("""
        UPDATE egg_sessions

        SET
            ended_at = NULL,
            end_reason = NULL,
            session_status = 'active'

        WHERE egg_session_id IN (

            SELECT egg_session_id

            FROM eggs

            WHERE development_status != 'Empty'

              AND egg_session_id IS NOT NULL
        )
    """)


    # =====================================================
    # BACKFILL OLDER SESSIONS FROM ML HISTORY
    # =====================================================

    cursor.execute("""
        INSERT OR IGNORE INTO egg_sessions (

            egg_session_id,
            slot_id,
            egg_type,
            inserted_at,
            ended_at,
            end_reason,
            session_status

        )

        SELECT DISTINCT

            mp.egg_session_id,
            mp.slot_id,
            e.egg_type,
            NULL,
            NULL,
            NULL,
            'historical'

        FROM ml_predictions mp

        JOIN eggs e

          ON e.slot_id =
             mp.slot_id

        WHERE mp.egg_session_id
              IS NOT NULL
    """)


    # =====================================================
    # SAVE DATABASE
    # =====================================================

    conn.commit()


    # =====================================================
    # VERIFY DATABASE
    # =====================================================

    total_slots = cursor.execute("""
        SELECT COUNT(*)

        FROM eggs
    """).fetchone()[0]


    total_sessions = cursor.execute("""
        SELECT COUNT(*)

        FROM egg_sessions
    """).fetchone()[0]


    active_sessions = cursor.execute("""
        SELECT COUNT(*)

        FROM egg_sessions

        WHERE session_status = 'active'
    """).fetchone()[0]


    total_predictions = cursor.execute("""
        SELECT COUNT(*)

        FROM ml_predictions
    """).fetchone()[0]


    conn.close()


    # =====================================================
    # OUTPUT
    # =====================================================

    print(
        "=== SmartHatch Database Initialization ==="
    )

    print()

    print(
        f"Database: {DB_PATH}"
    )

    print(
        f"Total egg positions: {total_slots}"
    )

    print(
        f"Archived egg sessions: {total_sessions}"
    )

    print(
        f"Active egg sessions: {active_sessions}"
    )

    print(
        f"ML prediction records: {total_predictions}"
    )

    print()

    print(
        "Database is ready."
    )

    print(
        "Existing egg records were preserved."
    )

    print(
        "Existing ML history was preserved."
    )

    print(
        "Egg session archive is ready."
    )


if __name__ == "__main__":

    initialize_database()