import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path.home() / "SmartHatchML" / "metadata" / "smarthatch.db"


def insert_egg(slot_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        "SELECT egg_type, development_status FROM eggs WHERE slot_id = ?",
        (slot_id,)
    )

    result = cursor.fetchone()

    if result is None:
        print(f"Slot {slot_id} does not exist.")
        conn.close()
        return

    egg_type, status = result

    if status != "Empty":
        print(f"{slot_id} already contains an egg.")
        print("Remove or replace it first.")
        conn.close()
        return

    date_inserted = datetime.now().isoformat(timespec="seconds")

    cursor.execute("""
        UPDATE eggs
        SET date_inserted = ?,
            incubation_day = 1,
            development_status = 'Incubating',
            confidence = NULL,
            removal_flag = 0
        WHERE slot_id = ?
    """, (date_inserted, slot_id))

    conn.commit()
    conn.close()

    print(f"{egg_type} egg inserted into {slot_id}.")
    print("Incubation started at Day 1.")


def remove_egg(slot_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE eggs
        SET date_inserted = NULL,
            incubation_day = 0,
            development_status = 'Empty',
            confidence = NULL,
            removal_flag = 0
        WHERE slot_id = ?
    """, (slot_id,))

    conn.commit()
    conn.close()

    print(f"{slot_id} is now empty.")


print("=== SmartHatch Egg Manager ===")
print("1 - Insert egg")
print("2 - Remove egg")

choice = input("Choose an option: ").strip()
slot = input("Enter slot ID (example: C01, D03, G10): ").strip().upper()

if choice == "1":
    insert_egg(slot)

elif choice == "2":
    remove_egg(slot)

else:
    print("Invalid option.")