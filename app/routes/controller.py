"""ESP32 controller telemetry API."""

import logging

from secrets import compare_digest

from flask import (
    Blueprint,
    current_app,
    jsonify,
    request
)

from app.services.controller_service import (
    record_controller_telemetry,
    get_controller_status,
    get_latest_controller_telemetry,
    get_controller_telemetry_history,
    serialize_controller_telemetry
)


logger = logging.getLogger(__name__)

controller_bp = Blueprint(
    "controller",
    __name__
)


# ==========================================================
# AUTHENTICATION
# ==========================================================

def get_authentication_status():

    expected_token = current_app.config.get(
        "ESP32_API_TOKEN",
        ""
    )

    if (
        not isinstance(expected_token, str)
        or not expected_token.strip()
    ):
        return "not_configured"

    authorization = request.headers.get(
        "Authorization",
        ""
    )

    scheme, separator, supplied_token = (
        authorization.partition(" ")
    )

    if (
        not separator
        or scheme.lower() != "bearer"
        or not supplied_token.strip()
    ):
        return "invalid"

    supplied_token = supplied_token.strip()

    return (
        "valid"
        if compare_digest(
            supplied_token.encode("utf-8"),
            expected_token.strip().encode("utf-8")
        )
        else "invalid"
    )


# ==========================================================
# TELEMETRY RECEIVER
# ==========================================================

@controller_bp.route(
    "/api/controller/telemetry",
    methods=["POST"]
)
def receive_telemetry():

    authentication = get_authentication_status()

    if authentication == "not_configured":

        return jsonify({
            "success": False,
            "message": "Controller API authentication is not configured."
        }), 503

    if authentication != "valid":

        return jsonify({
            "success": False,
            "message": "Unauthorized controller request."
        }), 401

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):

        return jsonify({
            "success": False,
            "message": "A valid JSON object is required."
        }), 400

    try:

        telemetry = record_controller_telemetry(
            payload
        )

        return jsonify({

            "success": True,

            "message": "Controller telemetry received successfully.",

            "telemetry": serialize_controller_telemetry(
                telemetry
            )

        }), 201

    except ValueError as error:

        return jsonify({

            "success": False,
            "message": str(error)

        }), 400

    except Exception:

        logger.exception(
            "Unable to save ESP32 controller telemetry."
        )

        return jsonify({

            "success": False,
            "message": "Internal telemetry processing error."

        }), 500


# ==========================================================
# CONTROLLER CONNECTION STATUS
# ==========================================================

@controller_bp.route(
    "/api/controller/status",
    methods=["GET"]
)
def controller_status():

    stale_seconds = current_app.config.get(
        "CONTROLLER_STALE_SECONDS",
        20
    )

    status = get_controller_status(
        stale_seconds=stale_seconds
    )

    return jsonify(status), 200


# ==========================================================
# LATEST CONTROLLER READING
# ==========================================================

@controller_bp.route(
    "/api/controller/latest",
    methods=["GET"]
)
def latest_controller_reading():

    telemetry = get_latest_controller_telemetry()

    return jsonify({

        "success": True,

        "telemetry": serialize_controller_telemetry(
            telemetry
        )

    }), 200

# ==========================================================
# CONTROLLER TELEMETRY HISTORY
# ==========================================================

@controller_bp.route(
    "/api/controller/history",
    methods=["GET"]
)
def controller_telemetry_history():
    """Return recent ESP32 telemetry records for dashboard charts."""
    default_limit = 100
    maximum_limit = 500

    raw_limit = request.args.get("limit", str(default_limit))

    try:
        limit = int(raw_limit)
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "message": "The history limit must be an integer."
        }), 400

    if not 1 <= limit <= maximum_limit:
        return jsonify({
            "success": False,
            "message": (
                f"The history limit must be between 1 and {maximum_limit}."
            )
        }), 400

    readings = get_controller_telemetry_history(limit)

    return jsonify({
        "success": True,
        "count": len(readings),
        "readings": [
            serialize_controller_telemetry(reading)
            for reading in readings
        ]
    }), 200
