"""
SmartHatch Egg History

Provides session-aware egg history using the permanent
egg_sessions archive.

Each physical egg receives its own egg_session_id.

This module supports:
- Current egg history
- Previous egg history
- Permanent session archive
- ML prediction timeline
- Insertion events
- Removal / replacement events
"""

import sqlite3

from pathlib import Path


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

def get_slot_info(slot_id):
    """
    Return current information about one tray slot.
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )


    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = (
        sqlite3.Row
    )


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
    Return every known physical egg session for
    one tray slot.

    Sessions come from the permanent egg_sessions
    archive rather than being reconstructed from
    ML predictions.
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )


    slot = get_slot_info(
        slot_id
    )


    if slot is None:

        raise ValueError(
            f"Slot {slot_id} does not exist."
        )


    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = (
        sqlite3.Row
    )


    rows = conn.execute("""
        SELECT
            es.egg_session_id,
            es.slot_id,
            es.egg_type,
            es.inserted_at,
            es.ended_at,
            es.end_reason,
            es.session_status,

            COUNT(mp.id)
                AS prediction_count,

            MIN(mp.created_at)
                AS first_prediction,

            MAX(mp.created_at)
                AS last_prediction

        FROM egg_sessions es

        LEFT JOIN ml_predictions mp

          ON mp.egg_session_id =
             es.egg_session_id

        WHERE es.slot_id = ?

        GROUP BY
            es.egg_session_id,
            es.slot_id,
            es.egg_type,
            es.inserted_at,
            es.ended_at,
            es.end_reason,
            es.session_status

        ORDER BY

            CASE
                WHEN es.session_status = 'active'
                THEN 0
                ELSE 1
            END,

            COALESCE(
                es.inserted_at,
                first_prediction,
                ''
            ) DESC
    """, (
        slot_id,
    )).fetchall()


    conn.close()


    sessions = []


    for number, row in enumerate(
        rows,
        start=1
    ):

        session = dict(row)


        session["is_current"] = (

            session["egg_session_id"]
            == slot["egg_session_id"]

        )


        session["display_number"] = (
            number
        )


        sessions.append(
            session
        )


    return sessions


# =========================================================
# SESSION INFORMATION
# =========================================================

def get_session_info(
    slot_id,
    egg_session_id
):
    """
    Load one permanent egg session and verify
    that it belongs to the requested slot.
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )


    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = (
        sqlite3.Row
    )


    row = conn.execute("""
        SELECT
            egg_session_id,
            slot_id,
            egg_type,
            inserted_at,
            ended_at,
            end_reason,
            session_status

        FROM egg_sessions

        WHERE slot_id = ?

          AND egg_session_id = ?
    """, (
        slot_id,
        egg_session_id
    )).fetchone()


    conn.close()


    if row is None:

        return None


    return dict(row)


# =========================================================
# EGG HISTORY
# =========================================================

def get_egg_history(
    slot_id,
    egg_session_id=None
):
    """
    Return the chronological history of one
    physical egg.

    If egg_session_id is omitted, the currently
    active egg is used.
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )


    slot = get_slot_info(
        slot_id
    )


    if slot is None:

        raise ValueError(
            f"Slot {slot_id} does not exist."
        )


    # =====================================================
    # CHOOSE SESSION
    # =====================================================

    if egg_session_id is None:

        egg_session_id = (
            slot["egg_session_id"]
        )


        if egg_session_id is None:

            raise ValueError(
                f"{slot_id} does not contain "
                f"an active egg."
            )


    # =====================================================
    # LOAD ARCHIVED SESSION
    # =====================================================

    session = get_session_info(
        slot_id,
        egg_session_id
    )


    if session is None:

        raise ValueError(
            "Egg session does not belong "
            f"to slot {slot_id}."
        )


    is_current_session = (

        egg_session_id
        == slot["egg_session_id"]

    )


    # =====================================================
    # LOAD ML PREDICTIONS
    # =====================================================

    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = (
        sqlite3.Row
    )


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

    if session["inserted_at"]:

        events.append({

            "event_type":
                "inserted",

            "title":
                "Egg Inserted",

            "description":
                (
                    f"{session['egg_type']} egg "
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
                session["inserted_at"]
        })


    # =====================================================
    # ML EVENTS
    # =====================================================

    for row in rows:

        prediction = dict(
            row
        )


        prediction_type = (
            prediction[
                "prediction_type"
            ]
        )


        # -------------------------------------------------
        # HUMAN-READABLE EVENT TITLE
        # -------------------------------------------------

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


        # -------------------------------------------------
        # HUMAN-READABLE RESULT
        # -------------------------------------------------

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


    # =====================================================
    # SESSION END EVENT
    # =====================================================

    if session["ended_at"]:

        end_reason = (
            session["end_reason"]
            or "ended"
        )


        if end_reason == "replaced":

            title = (
                "Egg Replaced"
            )

            description = (
                f"The egg in {slot_id} "
                f"was replaced."
            )

            event_type = (
                "replaced"
            )


        elif end_reason == "removed":

            title = (
                "Egg Removed"
            )

            description = (
                f"The egg was removed "
                f"from {slot_id}."
            )

            event_type = (
                "removed"
            )


        else:

            title = (
                "Egg Session Ended"
            )

            description = (
                f"The egg session in "
                f"{slot_id} ended."
            )

            event_type = (
                "ended"
            )


        events.append({

            "event_type":
                event_type,

            "title":
                title,

            "description":
                description,

            "prediction":
                None,

            "confidence":
                None,

            "model_name":
                None,

            "image_path":
                None,

            "created_at":
                session["ended_at"]
        })


    # =====================================================
    # CHRONOLOGICAL SORT
    # =====================================================

    events.sort(
        key=lambda event: (
            event["created_at"]
            or ""
        )
    )


    # =====================================================
    # RETURN HISTORY
    # =====================================================

    return {

        "slot_id":
            slot_id,

        "egg_type":
            session["egg_type"],

        "egg_session_id":
            egg_session_id,

        "is_current":
            is_current_session,

        "session_status":
            session[
                "session_status"
            ],

        "inserted_at":
            session[
                "inserted_at"
            ],

        "ended_at":
            session[
                "ended_at"
            ],

        "end_reason":
            session[
                "end_reason"
            ],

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

        sessions = (
            get_available_sessions(
                slot_id
            )
        )


        print(
            "Available Sessions:",
            len(sessions)
        )

        print()


        for session in sessions:

            print(
                "Session:",
                session[
                    "egg_session_id"
                ]
            )

            print(
                "Current:",
                session[
                    "is_current"
                ]
            )

            print(
                "Status:",
                session[
                    "session_status"
                ]
            )

            print(
                "Predictions:",
                session[
                    "prediction_count"
                ]
            )

            print()


        history = (
            get_egg_history(
                slot_id
            )
        )


        print(
            "=== Current Egg Timeline ==="
        )

        print()

        print(
            "Slot:",
            history["slot_id"]
        )

        print(
            "Type:",
            history["egg_type"]
        )

        print(
            "Session:",
            history[
                "egg_session_id"
            ]
        )

        print(
            "Events:",
            history[
                "event_count"
            ]
        )

        print()


        for event in history[
            "events"
        ]:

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