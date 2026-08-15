"""
SmartHatch ML Prediction Database Storage

Stores machine-learning prediction history
inside the SmartHatch SQLite database.

Each prediction is linked to the current
egg session so replacement eggs do not
inherit previous ML results.
"""

import sqlite3

from pathlib import Path
from datetime import datetime


PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


def get_current_egg_session(slot_id):
    """
    Return the active egg session ID for a slot.

    Returns None when:
        - slot does not exist
        - slot is empty
        - no session has been assigned
    """

    conn = sqlite3.connect(DB_PATH)

    row = conn.execute(
        """
        SELECT
            egg_session_id,
            development_status
        FROM eggs
        WHERE slot_id = ?
        """,
        (slot_id,)
    ).fetchone()

    conn.close()

    if row is None:
        return None

    egg_session_id, status = row

    if status == "Empty":
        return None

    return egg_session_id


def save_ml_prediction(
    slot_id,
    prediction_type,
    prediction,
    confidence,
    model_name,
    image_path,
    created_at=None
):
    """
    Save one ML prediction to SQLite.

    The prediction is automatically linked
    to the egg currently occupying the slot.
    """

    if created_at is None:

        created_at = datetime.now().isoformat(
            timespec="seconds"
        )


    # -----------------------------------------
    # GET CURRENT EGG SESSION
    # -----------------------------------------

    egg_session_id = get_current_egg_session(
        slot_id
    )


    if egg_session_id is None:

        raise ValueError(
            f"Cannot save ML prediction for "
            f"{slot_id}: no active egg session."
        )


    # -----------------------------------------
    # SAVE PREDICTION
    # -----------------------------------------

    conn = sqlite3.connect(DB_PATH)


    cursor = conn.execute(
        """
        INSERT INTO ml_predictions (
            slot_id,
            egg_session_id,
            prediction_type,
            prediction,
            confidence,
            model_name,
            image_path,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slot_id,
            egg_session_id,
            prediction_type,
            prediction,
            confidence,
            model_name,
            str(image_path),
            created_at
        )
    )


    prediction_id = cursor.lastrowid


    conn.commit()
    conn.close()


    return prediction_id