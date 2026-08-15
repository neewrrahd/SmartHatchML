"""
SmartHatch Egg Management

Handles:
- Egg insertion
- Egg removal
- Egg replacement
- Egg session creation

Every newly inserted or replacement egg receives
a unique egg_session_id so its ML history remains
separate from previous eggs in the same tray slot.
"""

import sqlite3

from datetime import datetime
from pathlib import Path
from uuid import uuid4


PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


def get_slot(slot_id):
    """
    Return information about one tray slot.
    """

    slot_id = slot_id.strip().upper()

    conn = sqlite3.connect(DB_PATH)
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
    """, (slot_id,)).fetchone()

    conn.close()

    if row is None:
        return None

    return dict(row)


def insert_egg(slot_id):
    """
    Insert a new egg into an empty tray slot.

    A brand-new egg session is generated.
    """

    slot_id = slot_id.strip().upper()

    slot = get_slot(slot_id)

    if slot is None:
        raise ValueError(
            f"Slot {slot_id} does not exist."
        )

    if slot["development_status"] != "Empty":
        raise ValueError(
            f"{slot_id} already contains an egg."
        )

    session_id = uuid4().hex

    inserted_at = datetime.now().isoformat(
        timespec="seconds"
    )

    conn = sqlite3.connect(DB_PATH)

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
    conn.close()

    return {
        "success": True,
        "action": "insert",
        "slot_id": slot_id,
        "egg_type": slot["egg_type"],
        "egg_session_id": session_id,
        "date_inserted": inserted_at
    }


def remove_egg(slot_id):
    """
    Remove the current egg from a tray slot.

    Historical ML predictions are preserved.
    The tray slot itself becomes empty and loses
    its active egg_session_id.
    """

    slot_id = slot_id.strip().upper()

    slot = get_slot(slot_id)

    if slot is None:
        raise ValueError(
            f"Slot {slot_id} does not exist."
        )

    if slot["development_status"] == "Empty":
        raise ValueError(
            f"{slot_id} is already empty."
        )

    old_session_id = slot["egg_session_id"]

    conn = sqlite3.connect(DB_PATH)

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
    conn.close()

    return {
        "success": True,
        "action": "remove",
        "slot_id": slot_id,
        "egg_type": slot["egg_type"],
        "previous_session_id": old_session_id
    }


def replace_egg(slot_id):
    """
    Replace the egg currently occupying a slot.

    The old ML history remains linked to the old
    session.

    The replacement egg receives:
    - New session ID
    - New insertion time
    - Day 1
    - Incubating status
    """

    slot_id = slot_id.strip().upper()

    slot = get_slot(slot_id)

    if slot is None:
        raise ValueError(
            f"Slot {slot_id} does not exist."
        )

    if slot["development_status"] == "Empty":
        raise ValueError(
            f"{slot_id} is empty. "
            f"Use Insert Egg instead."
        )

    old_session_id = slot["egg_session_id"]

    new_session_id = uuid4().hex

    inserted_at = datetime.now().isoformat(
        timespec="seconds"
    )

    conn = sqlite3.connect(DB_PATH)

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
        new_session_id,
        slot_id
    ))

    conn.commit()
    conn.close()

    return {
        "success": True,
        "action": "replace",
        "slot_id": slot_id,
        "egg_type": slot["egg_type"],
        "previous_session_id": old_session_id,
        "egg_session_id": new_session_id,
        "date_inserted": inserted_at
    }