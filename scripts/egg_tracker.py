import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path.home() / "SmartHatchML" / "metadata" / "smarthatch.db"

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

cursor.execute("""
SELECT
    slot_id,
    egg_type,
    date_inserted,
    development_status
FROM eggs
ORDER BY slot_id
""")

rows = cursor.fetchall()

print("=== SmartHatch Egg Tracking System ===\n")

for slot_id, egg_type, date_inserted, status in rows:

    # Empty slots stay at Day 0
    if date_inserted is None or status == "Empty":
        incubation_day = 0

    else:
        inserted_time = datetime.fromisoformat(date_inserted)
        current_time = datetime.now()

        elapsed = current_time - inserted_time

        # Egg begins at Day 1 immediately after insertion
        incubation_day = elapsed.days + 1

        # Keep database value synchronized
        cursor.execute("""
            UPDATE eggs
            SET incubation_day = ?
            WHERE slot_id = ?
        """, (incubation_day, slot_id))

    print(
        f"{slot_id} | "
        f"{egg_type:7} | "
        f"Day {incubation_day:2} | "
        f"{status}"
    )

conn.commit()

print("\nTotal egg positions:", len(rows))
print("Last update:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

conn.close()