"""
SmartHatch Candling Decision Logic

Converts candling ML predictions into dashboard
egg-development status and removal flags.

Important:
This module does NOT physically remove an egg.

It only:
- Updates development status
- Updates confidence
- Flags eggs that may require removal/review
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
# VALID CANDLING RESULTS
# =========================================================

VALID_PREDICTIONS = {
    "developing",
    "infertile",
    "possible_nonviable",
    "unclear"
}


# =========================================================
# APPLY CANDLING DECISION
# =========================================================

def apply_candling_decision(
    slot_id,
    prediction,
    confidence,
    minimum_confidence=0.80
):
    """
    Apply one candling ML result to the current egg.

    Rules:

    developing
        -> Developing
        -> removal_flag = 0

    infertile
        -> Infertile
        -> removal_flag = 1

    possible_nonviable
        -> Possible Non-Viable
        -> removal_flag = 1

    unclear
        -> Needs Review
        -> existing removal flag is preserved

    confidence below threshold
        -> Needs Review
        -> existing removal flag is preserved
    """

    slot_id = (
        slot_id
        .strip()
        .upper()
    )


    prediction = (
        str(prediction)
        .strip()
        .lower()
    )


    if prediction not in VALID_PREDICTIONS:

        raise ValueError(
            f"Unsupported candling prediction: "
            f"{prediction}"
        )


    try:

        confidence = float(
            confidence
        )

    except (
        TypeError,
        ValueError
    ):

        raise ValueError(
            "Candling confidence must "
            "be numeric."
        )


    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = (
        sqlite3.Row
    )


    try:

        # =================================================
        # LOAD CURRENT EGG
        # =================================================

        egg = conn.execute("""
            SELECT
                slot_id,
                egg_type,
                development_status,
                removal_flag,
                egg_session_id

            FROM eggs

            WHERE slot_id = ?
        """, (
            slot_id,
        )).fetchone()


        if egg is None:

            raise ValueError(
                f"Slot {slot_id} does not exist."
            )


        if (
            egg["development_status"]
            == "Empty"

            or

            egg["egg_session_id"]
            is None
        ):

            raise ValueError(
                f"Cannot apply candling decision "
                f"to {slot_id}: no active egg."
            )


        session_id = (
            egg["egg_session_id"]
        )


        existing_flag = (
            egg["removal_flag"]
            or 0
        )


        # =================================================
        # LOW CONFIDENCE
        # =================================================

        if confidence < minimum_confidence:

            new_status = (
                "Needs Review"
            )

            new_flag = (
                existing_flag
            )

            decision = (
                "low_confidence_review"
            )


        # =================================================
        # DEVELOPING
        # =================================================

        elif prediction == "developing":

            new_status = (
                "Developing"
            )

            new_flag = 0

            decision = (
                "continue_incubation"
            )


        # =================================================
        # INFERTILE
        # =================================================

        elif prediction == "infertile":

            new_status = (
                "Infertile"
            )

            new_flag = 1

            decision = (
                "flag_for_removal"
            )


        # =================================================
        # POSSIBLE NON-VIABLE
        # =================================================

        elif prediction == "possible_nonviable":

            new_status = (
                "Possible Non-Viable"
            )

            new_flag = 1

            decision = (
                "flag_for_removal"
            )


        # =================================================
        # UNCLEAR
        # =================================================

        else:

            new_status = (
                "Needs Review"
            )

            # Do not automatically clear a previous
            # warning because of an unclear result.

            new_flag = (
                existing_flag
            )

            decision = (
                "manual_review"
            )


        # =================================================
        # UPDATE CURRENT PHYSICAL EGG ONLY
        # =================================================

        cursor = conn.execute("""
            UPDATE eggs

            SET
                development_status = ?,
                confidence = ?,
                removal_flag = ?

            WHERE slot_id = ?

              AND egg_session_id = ?
        """, (

            new_status,
            confidence,
            new_flag,
            slot_id,
            session_id

        ))


        if cursor.rowcount != 1:

            raise RuntimeError(
                "Egg session changed before "
                "candling decision could be saved."
            )


        conn.commit()


    except Exception:

        conn.rollback()

        raise


    finally:

        conn.close()


    return {

        "slot_id":
            slot_id,

        "egg_session_id":
            session_id,

        "prediction":
            prediction,

        "confidence":
            confidence,

        "development_status":
            new_status,

        "removal_flag":
            new_flag,

        "decision":
            decision
    }


# =========================================================
# TERMINAL INFORMATION
# =========================================================

if __name__ == "__main__":

    print(
        "SmartHatch Candling Decision Module"
    )

    print(
        "Ready for candling ML results."
    )