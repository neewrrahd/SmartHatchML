from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
)

from werkzeug.utils import secure_filename

import sqlite3
import sys

from pathlib import Path
from datetime import datetime
from uuid import uuid4


app = Flask(__name__)


# =========================================================
# PROJECT PATHS
# =========================================================

PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)

ESP32_TIMEOUT_SECONDS = 15


UPLOAD_DIR = (
    PROJECT_DIR
    / "captures"
    / "uploads"
)

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True
)


if str(PROJECT_DIR) not in sys.path:

    sys.path.insert(
        0,
        str(PROJECT_DIR)
    )


# =========================================================
# SMARTHATCH MODULES
# =========================================================

from ml.inference import (
    predict_egg_type,
    get_model_status
)

from ml.prediction_store import (
    save_ml_prediction,
    get_current_egg_session
)

from candling.sequence import (
    run_candling_sequence
)

from incubation.schedule import (
    get_incubation_schedule
)

from incubation.reminders import (
    get_smart_reminders
)

from egg_management.manager import (
    insert_egg,
    remove_egg,
    replace_egg
)

from egg_history.history import (
    get_egg_history,
    get_available_sessions
)


# =========================================================
# EGG DATA
# =========================================================

def get_eggs():

    conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row


    rows = conn.execute("""
        SELECT
            e.slot_id,
            e.egg_type,
            e.date_inserted,
            e.incubation_day,
            e.development_status,
            e.confidence,
            e.removal_flag,
            e.egg_session_id,


            /* =====================================
               LATEST EGG-TYPE ML RESULT
               FOR CURRENT EGG SESSION
            ===================================== */

            (
                SELECT mp.prediction

                FROM ml_predictions mp

                WHERE mp.slot_id = e.slot_id

                  AND mp.egg_session_id =
                      e.egg_session_id

                  AND mp.prediction_type =
                      'egg_type'

                ORDER BY mp.id DESC

                LIMIT 1

            ) AS ml_egg_type,


            (
                SELECT mp.confidence

                FROM ml_predictions mp

                WHERE mp.slot_id = e.slot_id

                  AND mp.egg_session_id =
                      e.egg_session_id

                  AND mp.prediction_type =
                      'egg_type'

                ORDER BY mp.id DESC

                LIMIT 1

            ) AS ml_egg_confidence,


            (
                SELECT mp.model_name

                FROM ml_predictions mp

                WHERE mp.slot_id = e.slot_id

                  AND mp.egg_session_id =
                      e.egg_session_id

                  AND mp.prediction_type =
                      'egg_type'

                ORDER BY mp.id DESC

                LIMIT 1

            ) AS ml_egg_model,


            (
                SELECT mp.created_at

                FROM ml_predictions mp

                WHERE mp.slot_id = e.slot_id

                  AND mp.egg_session_id =
                      e.egg_session_id

                  AND mp.prediction_type =
                      'egg_type'

                ORDER BY mp.id DESC

                LIMIT 1

            ) AS ml_egg_updated,


            /* =====================================
               LATEST CANDLING ML RESULT
               FOR CURRENT EGG SESSION
            ===================================== */

            (
                SELECT mp.prediction

                FROM ml_predictions mp

                WHERE mp.slot_id = e.slot_id

                  AND mp.egg_session_id =
                      e.egg_session_id

                  AND mp.prediction_type =
                      'candling'

                ORDER BY mp.id DESC

                LIMIT 1

            ) AS ml_candling_status,


            (
                SELECT mp.confidence

                FROM ml_predictions mp

                WHERE mp.slot_id = e.slot_id

                  AND mp.egg_session_id =
                      e.egg_session_id

                  AND mp.prediction_type =
                      'candling'

                ORDER BY mp.id DESC

                LIMIT 1

            ) AS ml_candling_confidence,


            (
                SELECT mp.model_name

                FROM ml_predictions mp

                WHERE mp.slot_id = e.slot_id

                  AND mp.egg_session_id =
                      e.egg_session_id

                  AND mp.prediction_type =
                      'candling'

                ORDER BY mp.id DESC

                LIMIT 1

            ) AS ml_candling_model,


            (
                SELECT mp.created_at

                FROM ml_predictions mp

                WHERE mp.slot_id = e.slot_id

                  AND mp.egg_session_id =
                      e.egg_session_id

                  AND mp.prediction_type =
                      'candling'

                ORDER BY mp.id DESC

                LIMIT 1

            ) AS ml_candling_updated


        FROM eggs e

        ORDER BY e.slot_id

    """).fetchall()


    conn.close()


    eggs = []

    current_time = datetime.now()


    for row in rows:

        egg = dict(row)


        # =================================================
        # OCCUPIED SLOT
        # =================================================

        if (
            egg["date_inserted"] is not None

            and

            egg["development_status"] != "Empty"
        ):

            try:

                inserted_time = (
                    datetime.fromisoformat(
                        egg["date_inserted"]
                    )
                )


                elapsed = (
                    current_time
                    - inserted_time
                )


                egg["display_day"] = max(
                    elapsed.days + 1,
                    1
                )


            except ValueError:

                egg["display_day"] = (
                    egg["incubation_day"]
                )


            # =============================================
            # INCUBATION SCHEDULE
            # =============================================

            egg["schedule"] = (
                get_incubation_schedule(
                    egg_type=
                        egg["egg_type"],

                    date_inserted=
                        egg["date_inserted"],

                    current_day=
                        egg["display_day"]
                )
            )


        # =================================================
        # EMPTY SLOT
        # =================================================

        else:

            egg["display_day"] = 0

            egg["schedule"] = None


            # Hide previous ML results
            # while slot is empty.

            egg["ml_egg_type"] = None

            egg["ml_egg_confidence"] = None

            egg["ml_egg_model"] = None

            egg["ml_egg_updated"] = None


            egg["ml_candling_status"] = None

            egg["ml_candling_confidence"] = None

            egg["ml_candling_model"] = None

            egg["ml_candling_updated"] = None


        eggs.append(
            egg
        )


    return eggs


# =========================================================
# ENVIRONMENT DATA
# =========================================================

def get_environment():

    conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row


    row = conn.execute("""
        SELECT
            temperature,
            humidity,
            heater_status,
            fan_status,
            last_updated

        FROM environment

        WHERE id = 1

    """).fetchone()


    conn.close()


    if (
        row is None
        or row["last_updated"] is None
    ):

        return {

            "temperature":
                None,

            "humidity":
                None,

            "heater":
                "Disconnected",

            "fan":
                "Disconnected",

            "last_updated":
                None,

            "connected":
                False
        }


    try:

        last_updated = (
            datetime.fromisoformat(
                row["last_updated"]
            )
        )


        elapsed = (
            datetime.now()
            - last_updated
        )


        connected = (

            elapsed.total_seconds()

            <= ESP32_TIMEOUT_SECONDS

        )


    except ValueError:

        connected = False


    if not connected:

        return {

            "temperature":
                None,

            "humidity":
                None,

            "heater":
                "Disconnected",

            "fan":
                "Disconnected",

            "last_updated":
                row["last_updated"],

            "connected":
                False
        }


    return {

        "temperature":
            row["temperature"],

        "humidity":
            row["humidity"],

        "heater":
            row["heater_status"],

        "fan":
            row["fan_status"],

        "last_updated":
            row["last_updated"],

        "connected":
            True
    }


# =========================================================
# MAIN DASHBOARD
# =========================================================

@app.route("/")
def dashboard():

    eggs = get_eggs()


    chicken = [

        egg for egg in eggs

        if egg["egg_type"] == "Chicken"

    ]


    duck = [

        egg for egg in eggs

        if egg["egg_type"] == "Duck"

    ]


    goose = [

        egg for egg in eggs

        if egg["egg_type"] == "Goose"

    ]


    active_eggs = sum(

        1

        for egg in eggs

        if egg["development_status"] != "Empty"

    )


    flagged_eggs = sum(

        1

        for egg in eggs

        if egg["removal_flag"] == 1

    )


    environment = (
        get_environment()
    )


    model_status = (
        get_model_status()
    )


    # =====================================================
    # SMART REMINDERS
    # =====================================================

    smart_reminders = (
        get_smart_reminders()
    )


    return render_template(

        "index.html",

        chicken=
            chicken,

        duck=
            duck,

        goose=
            goose,

        active_eggs=
            active_eggs,

        flagged_eggs=
            flagged_eggs,

        environment=
            environment,

        model_status=
            model_status,

        smart_reminders=
            smart_reminders,

        reminder_count=
            len(smart_reminders)
    )


# =========================================================
# EGG HISTORY
# =========================================================

@app.route(
    "/egg/<slot_id>/history"
)
def egg_history_web(slot_id):

    try:

        # ---------------------------------------------
        # LOAD ALL PHYSICAL EGG SESSIONS
        # ---------------------------------------------

        sessions = get_available_sessions(
            slot_id
        )


        # ---------------------------------------------
        # OPTIONAL SESSION FROM URL
        #
        # Example:
        # /egg/C01/history?session=<session-id>
        # ---------------------------------------------

        selected_session = (
            request.args.get(
                "session"
            )
        )


        # ---------------------------------------------
        # DEFAULT SESSION
        # ---------------------------------------------

        if selected_session is None:

            # Prefer currently active egg.

            for session in sessions:

                if session["is_current"]:

                    selected_session = (
                        session[
                            "egg_session_id"
                        ]
                    )

                    break


            # If slot is currently empty but has
            # previous sessions, open newest archive.

            if (
                selected_session is None
                and sessions
            ):

                selected_session = (
                    sessions[0][
                        "egg_session_id"
                    ]
                )


        # ---------------------------------------------
        # LOAD SELECTED TIMELINE
        # ---------------------------------------------

        history = get_egg_history(
            slot_id,
            egg_session_id=
                selected_session
        )


    except ValueError as exc:

        return {
            "status": "error",
            "message": str(exc)
        }, 404


    return render_template(
        "egg_history.html",
        history=history,
        sessions=sessions
    )


# =========================================================
# EGG INSERT
# =========================================================

@app.route(
    "/egg/<slot_id>/insert",
    methods=["POST"]
)
def insert_egg_web(slot_id):

    try:

        insert_egg(
            slot_id
        )


    except ValueError as exc:

        print(

            f"[EGG MANAGER] "
            f"Insert failed: {exc}"

        )


    return redirect(
        url_for(
            "dashboard"
        )
    )


# =========================================================
# EGG REMOVE
# =========================================================

@app.route(
    "/egg/<slot_id>/remove",
    methods=["POST"]
)
def remove_egg_web(slot_id):

    try:

        remove_egg(
            slot_id
        )


    except ValueError as exc:

        print(

            f"[EGG MANAGER] "
            f"Remove failed: {exc}"

        )


    return redirect(
        url_for(
            "dashboard"
        )
    )


# =========================================================
# EGG REPLACE
# =========================================================

@app.route(
    "/egg/<slot_id>/replace",
    methods=["POST"]
)
def replace_egg_web(slot_id):

    try:

        replace_egg(
            slot_id
        )


    except ValueError as exc:

        print(

            f"[EGG MANAGER] "
            f"Replace failed: {exc}"

        )


    return redirect(
        url_for(
            "dashboard"
        )
    )


# =========================================================
# ESP32 ENVIRONMENT API
# =========================================================

@app.route(
    "/api/environment",
    methods=["POST"]
)
def update_environment():

    data = request.get_json(
        silent=True
    )


    if not data:

        return {

            "status":
                "error",

            "message":
                "No JSON data received"

        }, 400


    required_fields = [

        "temperature",
        "humidity",
        "heater",
        "fan"

    ]


    missing_fields = [

        field

        for field in required_fields

        if field not in data

    ]


    if missing_fields:

        return {

            "status":
                "error",

            "message":
                "Missing fields: "
                + ", ".join(
                    missing_fields
                )

        }, 400


    try:

        temperature = float(
            data["temperature"]
        )

        humidity = float(
            data["humidity"]
        )


    except (
        TypeError,
        ValueError
    ):

        return {

            "status":
                "error",

            "message":
                "Temperature and humidity "
                "must be numbers"

        }, 400


    heater = str(
        data["heater"]
    ).upper()


    fan = str(
        data["fan"]
    ).upper()


    if heater not in [
        "ON",
        "OFF"
    ]:

        return {

            "status":
                "error",

            "message":
                "Heater must be ON or OFF"

        }, 400


    if fan not in [
        "ON",
        "OFF"
    ]:

        return {

            "status":
                "error",

            "message":
                "Fan must be ON or OFF"

        }, 400


    timestamp = (
        datetime.now().isoformat(
            timespec="seconds"
        )
    )


    conn = sqlite3.connect(
        DB_PATH
    )


    conn.execute("""
        UPDATE environment

        SET
            temperature = ?,
            humidity = ?,
            heater_status = ?,
            fan_status = ?,
            last_updated = ?

        WHERE id = 1
    """, (
        temperature,
        humidity,
        heater,
        fan,
        timestamp
    ))


    conn.commit()

    conn.close()


    return {

        "status":
            "success",

        "temperature":
            temperature,

        "humidity":
            humidity,

        "heater":
            heater,

        "fan":
            fan,

        "last_updated":
            timestamp
    }


# =========================================================
# MANUAL EGG-TYPE ML TEST
# =========================================================

@app.route(
    "/ml-test",
    methods=[
        "GET",
        "POST"
    ]
)
def ml_test():

    result = None

    error = None


    # Only occupied slots can be analyzed.

    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = (
        sqlite3.Row
    )


    slots = conn.execute("""
        SELECT
            slot_id,
            egg_type

        FROM eggs

        WHERE development_status != 'Empty'

          AND egg_session_id IS NOT NULL

        ORDER BY slot_id

    """).fetchall()


    conn.close()


    if request.method == "POST":

        slot_id = (

            request.form.get(
                "slot_id"
            )

            or ""

        ).strip().upper()


        # =============================================
        # VALIDATE SLOT
        # =============================================

        if not slot_id:

            error = (
                "Please select an egg slot."
            )


        elif (
            get_current_egg_session(
                slot_id
            )
            is None
        ):

            error = (

                f"{slot_id} does not "
                f"contain an active egg."

            )


        # =============================================
        # VALIDATE IMAGE
        # =============================================

        elif (
            "egg_image"
            not in request.files
        ):

            error = (
                "No image was uploaded."
            )


        else:

            uploaded_file = (
                request.files[
                    "egg_image"
                ]
            )


            if (
                uploaded_file.filename
                == ""
            ):

                error = (
                    "No image was selected."
                )


            else:

                safe_name = (
                    secure_filename(
                        uploaded_file.filename
                    )
                )


                extension = (
                    Path(
                        safe_name
                    ).suffix.lower()
                )


                allowed_extensions = {

                    ".jpg",
                    ".jpeg",
                    ".png",
                    ".webp"

                }


                if (
                    extension
                    not in allowed_extensions
                ):

                    error = (
                        "Unsupported image format."
                    )


                else:

                    unique_name = (

                        datetime.now().strftime(
                            "%Y%m%d_%H%M%S"
                        )

                        + "_"

                        + uuid4().hex[:8]

                        + extension
                    )


                    image_path = (

                        UPLOAD_DIR

                        / unique_name

                    )


                    try:

                        # =================================
                        # SAVE IMAGE
                        # =================================

                        uploaded_file.save(
                            image_path
                        )


                        # =================================
                        # RUN ML
                        # =================================

                        result = (
                            predict_egg_type(
                                image_path
                            )
                        )


                        # =================================
                        # SAVE SESSION-AWARE RESULT
                        # =================================

                        prediction_id = (
                            save_ml_prediction(

                                slot_id=
                                    slot_id,

                                prediction_type=
                                    "egg_type",

                                prediction=
                                    result[
                                        "prediction"
                                    ],

                                confidence=
                                    result[
                                        "confidence"
                                    ],

                                model_name=
                                    result[
                                        "model"
                                    ],

                                image_path=
                                    image_path
                            )
                        )


                        result["slot_id"] = (
                            slot_id
                        )


                        result[
                            "prediction_id"
                        ] = prediction_id


                    except Exception as exc:

                        error = str(exc)


    return render_template(

        "ml_test.html",

        result=
            result,

        error=
            error,

        slots=
            slots
    )


# =========================================================
# CANDLING CONTROL
# =========================================================

@app.route(
    "/candling",
    methods=[
        "GET",
        "POST"
    ]
)
def candling_control():

    result = None

    error = None


    if request.method == "POST":

        try:

            result = (
                run_candling_sequence()
            )


        except Exception as exc:

            error = str(exc)


    return render_template(

        "candling.html",

        result=
            result,

        error=
            error
    )


# =========================================================
# HEALTH CHECK
# =========================================================

@app.route("/health")
def health():

    return {

        "status":
            "online",

        "system":
            "SmartHatch"
    }


# =========================================================
# START FLASK
# =========================================================

if __name__ == "__main__":

    app.run(

        host="0.0.0.0",

        port=5000,

        debug=False
    )