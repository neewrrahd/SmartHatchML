"""
SmartHatch Egg Management

Handles:
- Egg insertion
- Egg removal
- Egg replacement
- Egg session creation
- Permanent egg session archive

Every physical egg receives a unique egg_session_id.

The egg_sessions table permanently preserves:
- When the egg was inserted
- When the egg session ended
- Why the session ended
- Whether the session is currently active

ML history remains linked to the corresponding
egg_session_id.
"""

import sqlite3

from datetime import datetime
from pathlib import Path
from uuid import uuid4


PROJECT_DIR = (
    Path.home()
    / "SmartHatchML"
)

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


# =========================================================
# SLOT INFORMATION
# =========================================================

def get_slot(slot_id):
    """
    Return information about one tray slot.
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )

    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = sqlite3.Row


    row = conn.execute("""
        SELECT
            slot_id,
            egg_type,
            date_inserted,
            incubation_day,
            development_status,
            confidence,
            removal_flag,
            egg_session_id

        FROM eggs

        WHERE slot_id = ?
    """, (
        slot_id,
    )).fetchone()


    conn.close()


    if row is None:
        return None


    return dict(row)


# =========================================================
# ENSURE LEGACY SESSION EXISTS IN ARCHIVE
# =========================================================

def ensure_session_archive(
    conn,
    slot
):
    """
    Make sure the current egg session exists in
    egg_sessions.

    This provides protection for eggs that existed
    before the permanent session archive was added.
    """

    session_id = (
        slot["egg_session_id"]
    )


    if session_id is None:
        return


    conn.execute("""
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

        session_id,
        slot["slot_id"],
        slot["egg_type"],
        slot["date_inserted"]

    ))


# =========================================================
# INSERT EGG
# =========================================================

def insert_egg(slot_id):
    """
    Insert a new egg into an empty tray slot.

    Creates:
    - New egg_session_id
    - New active egg_sessions record
    - Day 1 incubation state
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )


    slot = get_slot(
        slot_id
    )


    if slot is None:

        raise ValueError(
            f"Slot {slot_id} does not exist."
        )


    if (
        slot["development_status"]
        != "Empty"
    ):

        raise ValueError(
            f"{slot_id} already contains an egg."
        )


    session_id = (
        uuid4().hex
    )


    inserted_at = (
        datetime.now()
        .isoformat(
            timespec="seconds"
        )
    )


    conn = sqlite3.connect(
        DB_PATH
    )


    try:

        # =============================================
        # CREATE PERMANENT SESSION RECORD
        # =============================================

        conn.execute("""
            INSERT INTO egg_sessions (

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

            session_id,
            slot_id,
            slot["egg_type"],
            inserted_at

        ))


        # =============================================
        # OCCUPY SLOT
        # =============================================

        conn.execute("""
            UPDATE eggs

            SET
                date_inserted = ?,
                incubation_day = 1,
                development_status = 'Incubating',
                confidence = NULL,
                removal_flag = 0,
                egg_session_id = ?

            WHERE slot_id = ?
        """, (

            inserted_at,
            session_id,
            slot_id

        ))


        conn.commit()


    except Exception:

        conn.rollback()

        raise


    finally:

        conn.close()


    return {

        "success":
            True,

        "action":
            "insert",

        "slot_id":
            slot_id,

        "egg_type":
            slot["egg_type"],

        "egg_session_id":
            session_id,

        "date_inserted":
            inserted_at
    }


# =========================================================
# REMOVE EGG
# =========================================================

def remove_egg(slot_id):
    """
    Remove the current egg from a tray slot.

    The egg session is permanently preserved and
    marked as ended with reason 'removed'.

    ML predictions are NOT deleted.
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )


    slot = get_slot(
        slot_id
    )


    if slot is None:

        raise ValueError(
            f"Slot {slot_id} does not exist."
        )


    if (
        slot["development_status"]
        == "Empty"
    ):

        raise ValueError(
            f"{slot_id} is already empty."
        )


    old_session_id = (
        slot["egg_session_id"]
    )


    ended_at = (
        datetime.now()
        .isoformat(
            timespec="seconds"
        )
    )


    conn = sqlite3.connect(
        DB_PATH
    )


    try:

        # =============================================
        # PROTECT LEGACY SESSION
        # =============================================

        ensure_session_archive(
            conn,
            slot
        )


        # =============================================
        # CLOSE CURRENT SESSION
        # =============================================

        if old_session_id is not None:

            conn.execute("""
                UPDATE egg_sessions

                SET
                    ended_at = ?,
                    end_reason = 'removed',
                    session_status = 'ended'

                WHERE egg_session_id = ?
            """, (

                ended_at,
                old_session_id

            ))


        # =============================================
        # EMPTY SLOT
        # =============================================

        conn.execute("""
            UPDATE eggs

            SET
                date_inserted = NULL,
                incubation_day = 0,
                development_status = 'Empty',
                confidence = NULL,
                removal_flag = 0,
                egg_session_id = NULL

            WHERE slot_id = ?
        """, (

            slot_id,

        ))


        conn.commit()


    except Exception:

        conn.rollback()

        raise


    finally:

        conn.close()


    return {

        "success":
            True,

        "action":
            "remove",

        "slot_id":
            slot_id,

        "egg_type":
            slot["egg_type"],

        "previous_session_id":
            old_session_id,

        "ended_at":
            ended_at
    }


# =========================================================
# REPLACE EGG
# =========================================================

def replace_egg(slot_id):
    """
    Replace the egg currently occupying a tray slot.

    Old egg:
    - Session remains permanently stored
    - Session status becomes ended
    - End reason becomes replaced

    New egg:
    - Receives a new egg_session_id
    - Gets a new insertion time
    - Starts at Day 1
    - Starts with Incubating status
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )


    slot = get_slot(
        slot_id
    )


    if slot is None:

        raise ValueError(
            f"Slot {slot_id} does not exist."
        )


    if (
        slot["development_status"]
        == "Empty"
    ):

        raise ValueError(
            f"{slot_id} is empty. "
            f"Use Insert Egg instead."
        )


    old_session_id = (
        slot["egg_session_id"]
    )


    new_session_id = (
        uuid4().hex
    )


    replacement_time = (
        datetime.now()
        .isoformat(
            timespec="seconds"
        )
    )


    conn = sqlite3.connect(
        DB_PATH
    )


    try:

        # =============================================
        # PROTECT LEGACY SESSION
        # =============================================

        ensure_session_archive(
            conn,
            slot
        )


        # =============================================
        # CLOSE OLD SESSION
        # =============================================

        if old_session_id is not None:

            conn.execute("""
                UPDATE egg_sessions

                SET
                    ended_at = ?,
                    end_reason = 'replaced',
                    session_status = 'ended'

                WHERE egg_session_id = ?
            """, (

                replacement_time,
                old_session_id

            ))


        # =============================================
        # CREATE NEW SESSION
        # =============================================

        conn.execute("""
            INSERT INTO egg_sessions (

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

            new_session_id,
            slot_id,
            slot["egg_type"],
            replacement_time

        ))


        # =============================================
        # UPDATE SLOT TO NEW EGG
        # =============================================

        conn.execute("""
            UPDATE eggs

            SET
                date_inserted = ?,
                incubation_day = 1,
                development_status = 'Incubating',
                confidence = NULL,
                removal_flag = 0,
                egg_session_id = ?

            WHERE slot_id = ?
        """, (

            replacement_time,
            new_session_id,
            slot_id

        ))


        conn.commit()


    except Exception:

        conn.rollback()

        raise


    finally:

        conn.close()


    return {

        "success":
            True,

        "action":
            "replace",

        "slot_id":
            slot_id,

        "egg_type":
            slot["egg_type"],

        "previous_session_id":
            old_session_id,

        "egg_session_id":
            new_session_id,

        "date_inserted":
            replacement_time
    }