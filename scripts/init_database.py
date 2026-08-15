import sqlite3
from pathlib import Path

DB_PATH = Path.home() / "SmartHatchML" / "metadata" / "smarthatch.db"


def initialize_database():
    # Make sure metadata folder exists
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Main egg tracking table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS eggs (
        slot_id TEXT PRIMARY KEY,
        egg_type TEXT NOT NULL,
        date_inserted TEXT,
        incubation_day INTEGER DEFAULT 0,
        development_status TEXT DEFAULT 'Empty',
        confidence REAL,
        removal_flag INTEGER DEFAULT 0
    )
    """)

        # Machine-learning prediction history
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ml_predictions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        slot_id TEXT NOT NULL,
        prediction_type TEXT NOT NULL,
        prediction TEXT NOT NULL,
        confidence REAL,
        model_name TEXT,
        image_path TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (slot_id) REFERENCES eggs(slot_id)
    )
    """)

    # Helps quickly retrieve the latest prediction for each egg slot
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_ml_predictions_slot_type
    ON ml_predictions (
        slot_id,
        prediction_type,
        created_at
    )
    """)

    # Environmental monitoring table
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

    # Create the single environmental status row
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

    # Create 30 permanent tray positions
    slots = []

    for i in range(1, 11):
        slots.append((f"C{i:02}", "Chicken"))

    for i in range(1, 11):
        slots.append((f"D{i:02}", "Duck"))

    for i in range(1, 11):
        slots.append((f"G{i:02}", "Goose"))

    # INSERT OR IGNORE prevents existing egg data from being overwritten
    for slot_id, egg_type in slots:
        cursor.execute("""
            INSERT OR IGNORE INTO eggs (
                slot_id,
                egg_type,
                incubation_day,
                development_status,
                removal_flag
            )
            VALUES (?, ?, 0, 'Empty', 0)
        """, (slot_id, egg_type))

    conn.commit()

    cursor.execute("SELECT COUNT(*) FROM eggs")
    total_slots = cursor.fetchone()[0]

    conn.close()

    print("=== SmartHatch Database Initialization ===")
    print(f"Database: {DB_PATH}")
    print(f"Total egg positions: {total_slots}")
    print("Database is ready.")
    print("Existing egg records were preserved.")


if __name__ == "__main__":
    initialize_database()