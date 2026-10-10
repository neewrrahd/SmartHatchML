import sqlite3

from pathlib import Path
from uuid import uuid4


DB_PATH = (
    Path.home()
    / "SmartHatchML"
    / "metadata"
    / "smarthatch.db"
)


def column_exists(cursor, table_name, column_name):

    columns = cursor.execute(
        f"PRAGMA table_info({table_name})"
    ).fetchall()

    return any(
        column[1] == column_name
        for column in columns
    )


def migrate():

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print("=== SmartHatch Egg Session Migration ===")


    # -----------------------------------------
    # Add session ID to eggs table
    # -----------------------------------------

    if not column_exists(
        cursor,
        "eggs",
        "egg_session_id"
    ):

        cursor.execute("""
            ALTER TABLE eggs
            ADD COLUMN egg_session_id TEXT
        """)

        print(
            "Added egg_session_id to eggs table."
        )

    else:

        print(
            "eggs.egg_session_id already exists."
        )


    # -----------------------------------------
    # Add session ID to ML prediction history
    # -----------------------------------------

    if not column_exists(
        cursor,
        "ml_predictions",
        "egg_session_id"
    ):

        cursor.execute("""
            ALTER TABLE ml_predictions
            ADD COLUMN egg_session_id TEXT
        """)

        print(
            "Added egg_session_id "
            "to ml_predictions table."
        )

    else:

        print(
            "ml_predictions.egg_session_id "
            "already exists."
        )


    # -----------------------------------------
    # Assign sessions to eggs currently inside
    # the incubator
    # -----------------------------------------

    occupied = cursor.execute("""
        SELECT
            slot_id,
            egg_session_id
        FROM eggs
        WHERE development_status != 'Empty'
    """).fetchall()


    sessions_created = 0


    for slot_id, session_id in occupied:

        if session_id is None:

            new_session_id = uuid4().hex

            cursor.execute("""
                UPDATE eggs
                SET egg_session_id = ?
                WHERE slot_id = ?
            """, (
                new_session_id,
                slot_id
            ))

            # Current development database:
            # associate existing prediction history
            # for this occupied egg with its session.
            cursor.execute("""
                UPDATE ml_predictions
                SET egg_session_id = ?
                WHERE slot_id = ?
                  AND egg_session_id IS NULL
            """, (
                new_session_id,
                slot_id
            ))

            sessions_created += 1

            print(
                f"{slot_id}: "
                f"created session "
                f"{new_session_id}"
            )


    # -----------------------------------------
    # Add lookup index
    # -----------------------------------------

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_ml_predictions_session_type

        ON ml_predictions (
            egg_session_id,
            prediction_type,
            created_at
        )
    """)


    conn.commit()
    conn.close()


    print()
    print(
        f"New sessions created: "
        f"{sessions_created}"
    )

    print(
        "Egg session migration complete."
    )


if __name__ == "__main__":

    migrate()