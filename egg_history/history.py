"""
SmartHatch Egg History

Reads the history of one physical egg session.

The history is separated using egg_session_id so a
replacement egg does not inherit the previous egg's
ML results.
"""

import sqlite3

from pathlib import Path


PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


# =========================================================
# CURRENT SLOT INFORMATION
# =========================================================

def get_slot_info(slot_id):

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
# AVAILABLE EGG SESSIONS
# =========================================================

def get_available_sessions(slot_id):
    """
    Return all known egg sessions for one tray slot.

    Current and previous sessions are detected from
    the ML prediction records.
    """

    slot_id = slot_id.strip().upper()

    slot = get_slot_info(slot_id)


    if slot is None:

        raise ValueError(
            f"Slot {slot_id} does not exist."
        )


    conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row


    rows = conn.execute("""
        SELECT
            egg_session_id,
            MIN(created_at) AS first_recorded,
            MAX(created_at) AS last_recorded,
            COUNT(*) AS prediction_count

        FROM ml_predictions

        WHERE slot_id = ?

          AND egg_session_id IS NOT NULL

        GROUP BY egg_session_id

        ORDER BY first_recorded DESC

    """, (
        slot_id,
    )).fetchall()


    conn.close()


    sessions = []


    known_session_ids = set()


    # -----------------------------------------------------
    # Sessions already represented by ML records
    # -----------------------------------------------------

    for row in rows:

        session = dict(row)

        session_id = session[
            "egg_session_id"
        ]


        known_session_ids.add(
            session_id
        )


        session["is_current"] = (

            session_id
            == slot["egg_session_id"]

        )


        sessions.append(
            session
        )


    # -----------------------------------------------------
    # Current egg may not have ML predictions yet
    # -----------------------------------------------------

    current_session = slot[
        "egg_session_id"
    ]


    if (
        current_session is not None

        and

        current_session not in known_session_ids
    ):

        sessions.insert(
            0,
            {
                "egg_session_id":
                    current_session,

                "first_recorded":
                    slot["date_inserted"],

                "last_recorded":
                    None,

                "prediction_count":
                    0,

                "is_current":
                    True
            }
        )


    return sessions


# =========================================================
# EGG HISTORY
# =========================================================

def get_egg_history(
    slot_id,
    egg_session_id=None
):
    """
    Return chronological history for one physical egg.

    If egg_session_id is omitted, the current egg
    occupying the slot is used.
    """

    slot_id = slot_id.strip().upper()

    slot = get_slot_info(
        slot_id
    )


    if slot is None:

        raise ValueError(
            f"Slot {slot_id} does not exist."
        )


    # -----------------------------------------------------
    # Default to current physical egg
    # -----------------------------------------------------

    if egg_session_id is None:

        egg_session_id = slot[
            "egg_session_id"
        ]


        if egg_session_id is None:

            raise ValueError(
                f"{slot_id} does not contain "
                f"an active egg."
            )


    # -----------------------------------------------------
    # Verify session belongs to this slot
    # -----------------------------------------------------

    conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row


    prediction_exists = conn.execute("""
        SELECT 1

        FROM ml_predictions

        WHERE slot_id = ?

          AND egg_session_id = ?

        LIMIT 1

    """, (
        slot_id,
        egg_session_id
    )).fetchone()


    is_current_session = (

        egg_session_id
        == slot["egg_session_id"]

    )


    if (
        prediction_exists is None

        and

        not is_current_session
    ):

        conn.close()

        raise ValueError(
            "Egg session does not belong "
            f"to slot {slot_id}."
        )


    # -----------------------------------------------------
    # Load ML history
    # -----------------------------------------------------

    rows = conn.execute("""
        SELECT
            id,
            prediction_type,
            prediction,
            confidence,
            model_name,
            image_path,
            created_at

        FROM ml_predictions

        WHERE slot_id = ?

          AND egg_session_id = ?

        ORDER BY
            created_at ASC,
            id ASC

    """, (
        slot_id,
        egg_session_id
    )).fetchall()


    conn.close()


    events = []


    # =====================================================
    # INSERTION EVENT
    # =====================================================

    # Exact insertion time is available for the
    # currently active egg.
    #
    # Historical sessions created before the history
    # feature may not have an exact insertion record,
    # so we do not invent one.

    if (
        is_current_session

        and

        slot["date_inserted"] is not None
    ):

        events.append({
            "event_type":
                "inserted",

            "title":
                "Egg Inserted",

            "description":
                (
                    f"{slot['egg_type']} egg "
                    f"inserted into {slot_id}."
                ),

            "prediction":
                None,

            "confidence":
                None,

            "model_name":
                None,

            "image_path":
                None,

            "created_at":
                slot["date_inserted"]
        })


    # =====================================================
    # ML EVENTS
    # =====================================================

    for row in rows:

        prediction = dict(row)


        prediction_type = (
            prediction[
                "prediction_type"
            ]
        )


        if prediction_type == "egg_type":

            title = (
                "Egg Type Analysis"
            )


        elif prediction_type == "candling":

            title = (
                "Candling Analysis"
            )


        else:

            title = (
                prediction_type
                .replace("_", " ")
                .title()
            )


        prediction_text = (
            str(
                prediction[
                    "prediction"
                ]
            )
            .replace("_", " ")
            .title()
        )


        events.append({
            "event_type":
                prediction_type,

            "title":
                title,

            "description":
                prediction_text,

            "prediction":
                prediction[
                    "prediction"
                ],

            "confidence":
                prediction[
                    "confidence"
                ],

            "model_name":
                prediction[
                    "model_name"
                ],

            "image_path":
                prediction[
                    "image_path"
                ],

            "created_at":
                prediction[
                    "created_at"
                ]
        })


    # -----------------------------------------------------
    # Ensure the final timeline is chronological
    # -----------------------------------------------------

    events.sort(
        key=lambda event: (
            event["created_at"] or ""
        )
    )


    return {

        "slot_id":
            slot_id,

        "egg_type":
            slot["egg_type"],

        "egg_session_id":
            egg_session_id,

        "is_current":
            is_current_session,

        "development_status":
            (
                slot["development_status"]
                if is_current_session
                else "Previous Egg"
            ),

        "event_count":
            len(events),

        "events":
            events
    }


# =========================================================
# TERMINAL TEST
# =========================================================

if __name__ == "__main__":

    slot_id = "C01"


    print(
        "=== SmartHatch Egg History ==="
    )

    print()


    try:

        history = (
            get_egg_history(
                slot_id
            )
        )


        print(
            "Slot:",
            history["slot_id"]
        )

        print(
            "Type:",
            history["egg_type"]
        )

        print(
            "Current Session:",
            history["egg_session_id"]
        )

        print(
            "Events:",
            history["event_count"]
        )

        print()


        for event in history["events"]:

            print(
                event["created_at"],
                "-",
                event["title"],
                "-",
                event["description"]
            )


    except ValueError as exc:

        print(
            "Error:",
            exc
        )