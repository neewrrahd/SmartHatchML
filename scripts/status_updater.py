import sqlite3
from pathlib import Path

DB_PATH = Path.home() / "SmartHatchML" / "metadata" / "smarthatch.db"

VALID_STATUSES = {
    "Developing": 0,
    "Infertile": 1,
    "Possible Dead Embryo": 1,
    "Unclear": 0
}


def update_status(slot_id, status, confidence):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT egg_type, development_status
        FROM eggs
        WHERE slot_id = ?
    """, (slot_id,))

    egg = cursor.fetchone()

    if egg is None:
        print(f"Slot {slot_id} does not exist.")
        conn.close()
        return

    egg_type, current_status = egg

    if current_status == "Empty":
        print(f"{slot_id} is empty. No egg to classify.")
        conn.close()
        return

    if status not in VALID_STATUSES:
        print("Invalid development status.")
        conn.close()
        return

    removal_flag = VALID_STATUSES[status]

    cursor.execute("""
        UPDATE eggs
        SET development_status = ?,
            confidence = ?,
            removal_flag = ?
        WHERE slot_id = ?
    """, (
        status,
        confidence,
        removal_flag,
        slot_id
    ))

    conn.commit()
    conn.close()

    print("\n=== SmartHatch Development Update ===")
    print(f"Slot: {slot_id}")
    print(f"Egg Type: {egg_type}")
    print(f"Status: {status}")
    print(f"Confidence: {confidence:.2f}%")

    if removal_flag:
        print("ALERT: Egg flagged for inspection/removal.")
    else:
        print("Egg may continue incubation.")


print("=== SmartHatch ML Status Simulator ===")

slot = input("Enter slot ID: ").strip().upper()

print("\nDevelopment Status")
print("1 - Developing")
print("2 - Infertile")
print("3 - Possible Dead Embryo")
print("4 - Unclear")

choice = input("Select result: ").strip()

status_choices = {
    "1": "Developing",
    "2": "Infertile",
    "3": "Possible Dead Embryo",
    "4": "Unclear"
}

if choice not in status_choices:
    print("Invalid selection.")
else:
    try:
        confidence = float(input("Enter confidence percentage: "))

        if not 0 <= confidence <= 100:
            print("Confidence must be between 0 and 100.")
        else:
            update_status(
                slot,
                status_choices[choice],
                confidence
            )

    except ValueError:
        print("Invalid confidence value.")