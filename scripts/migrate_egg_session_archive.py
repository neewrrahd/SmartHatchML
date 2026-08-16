"""
SmartHatch Egg Session Archive Migration

Creates a permanent egg_sessions table.

Purpose:
- Preserve every physical egg session
- Keep previous eggs even if they had no ML predictions
- Record exact replacement/removal time for future sessions
- Support the Egg History Session Archive
"""

import sqlite3

from pathlib import Path


DB_PATH = (
    Path.home()
    / "SmartHatchML"
    / "metadata"
    / "smarthatch.db"
)


def migrate():

    conn = sqlite3.connect(DB_PATH)

    cursor = conn.cursor()


    # =====================================================
    # CREATE SESSION ARCHIVE TABLE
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


    # =====================================================
    # INDEXES
    # =====================================================

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_egg_sessions_slot

        ON egg_sessions (
            slot_id,
            inserted_at
        )
    """)


    # =====================================================
    # BACKFILL CURRENT ACTIVE EGGS
    # =====================================================

    current_rows = cursor.execute("""
        SELECT
            slot_id,
            egg_type,
            egg_session_id,
            date_inserted

        FROM eggs

        WHERE development_status != 'Empty'

          AND egg_session_id IS NOT NULL
    """).fetchall()


    current_count = 0


    for (
        slot_id,
        egg_type,
        egg_session_id,
        date_inserted
    ) in current_rows:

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

            VALUES (
                ?,
                ?,
                ?,
                ?,
                NULL,
                NULL,
                'active'
            )
        """, (

            egg_session_id,
            slot_id,
            egg_type,
            date_inserted

        ))


        # Make sure an existing migrated record
        # representing the current egg is marked active.

        cursor.execute("""
            UPDATE egg_sessions

            SET
                inserted_at =
                    COALESCE(inserted_at, ?),

                ended_at = NULL,

                end_reason = NULL,

                session_status = 'active'

            WHERE egg_session_id = ?
        """, (

            date_inserted,
            egg_session_id

        ))


        current_count += 1


    # =====================================================
    # BACKFILL HISTORICAL SESSIONS FOUND IN ML HISTORY
    # =====================================================

    historical_rows = cursor.execute("""
        SELECT DISTINCT

            mp.egg_session_id,
            mp.slot_id,
            e.egg_type

        FROM ml_predictions mp

        JOIN eggs e
          ON e.slot_id = mp.slot_id

        WHERE mp.egg_session_id IS NOT NULL
    """).fetchall()


    historical_added = 0


    for (
        egg_session_id,
        slot_id,
        egg_type
    ) in historical_rows:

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

            VALUES (
                ?,
                ?,
                ?,
                NULL,
                NULL,
                NULL,
                'historical'
            )
        """, (

            egg_session_id,
            slot_id,
            egg_type

        ))


        if cursor.rowcount > 0:

            historical_added += 1


    conn.commit()


    # =====================================================
    # VERIFY
    # =====================================================

    total_sessions = cursor.execute("""
        SELECT COUNT(*)
        FROM egg_sessions
    """).fetchone()[0]


    active_sessions = cursor.execute("""
        SELECT COUNT(*)

        FROM egg_sessions

        WHERE session_status = 'active'
    """).fetchone()[0]


    conn.close()


    print(
        "=== SmartHatch Egg Session Archive Migration ==="
    )

    print()

    print(
        f"Database: {DB_PATH}"
    )

    print(
        f"Current active eggs processed: {current_count}"
    )

    print(
        f"Historical sessions added: {historical_added}"
    )

    print(
        f"Total archived sessions: {total_sessions}"
    )

    print(
        f"Active sessions: {active_sessions}"
    )

    print()

    print(
        "Migration complete."
    )


if __name__ == "__main__":

    migrate()