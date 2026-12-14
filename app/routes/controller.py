"""ESP32 controller telemetry API."""

import logging
import re

from secrets import compare_digest
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    current_app,
    jsonify,
    request
)

from database.database import db

from app.services.controller_service import (
    DEVICE_ID_PATTERN,
    validate_target_temperature,
    acknowledge_controller_control,
    record_controller_telemetry,
    get_controller_status,
    get_latest_controller_telemetry,
    get_controller_telemetry_history,
    serialize_controller_telemetry,
    get_controller_control_state,
    serialize_controller_control_state,
    update_controller_control_state,
    get_candling_interlock_state,
    serialize_candling_interlock_state,
    acknowledge_candling_interlock,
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


def is_same_origin_dashboard_request():

    origin = request.headers.get("Origin")

    if origin:
        try:
            if urlsplit(origin).netloc != request.host:
                return False
        except ValueError:
            return False

    fetch_site = request.headers.get("Sec-Fetch-Site", "").lower()

    if fetch_site == "cross-site":
        return False

    return True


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
            ),

            # The ESP32 receives the latest desired control state in
            # the same response, avoiding a second HTTP polling request.
            "command": serialize_controller_control_state(
                get_controller_control_state()
            ),
            "candling_interlock": serialize_candling_interlock_state(
                get_candling_interlock_state()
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
# ESP32 COMMAND POLLING
# ==========================================================

@controller_bp.route(
    "/api/controller/command",
    methods=["GET"]
)
def poll_esp32_controller_command():
    """Return the latest desired heater-control state to the ESP32."""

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

    try:
        state = get_controller_control_state()

        response = jsonify({
            "success": True,
            "command": serialize_controller_control_state(state),
            "candling_interlock": serialize_candling_interlock_state(
                get_candling_interlock_state()
            ),
        })

        response.headers["Cache-Control"] = (
            "no-store, no-cache, must-revalidate"
        )
        response.headers["Pragma"] = "no-cache"

        return response, 200

    except Exception:
        db.session.rollback()

        logger.exception(
            "Unable to retrieve ESP32 heater command."
        )

        return jsonify({
            "success": False,
            "message": "Unable to retrieve the current heater command."
        }), 500


# ==========================================================
# ESP32 COMMAND ACKNOWLEDGEMENT
# ==========================================================

@controller_bp.route(
    "/api/controller/command/ack",
    methods=["POST"]
)
def acknowledge_esp32_controller_command():
    """Record acknowledgement of the current ESP32 command."""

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

    device_id = payload.get("device_id")
    control_version = payload.get("control_version")
    control_mode = payload.get("control_mode")
    manual_command = payload.get("manual_command")

    if not isinstance(device_id, str):
        return jsonify({
            "success": False,
            "message": "device_id must be a string."
        }), 400

    device_id = device_id.strip()

    if not DEVICE_ID_PATTERN.fullmatch(device_id):
        return jsonify({
            "success": False,
            "message": "Invalid device_id."
        }), 400

    if (
        isinstance(control_version, bool)
        or not isinstance(control_version, int)
        or control_version < 0
    ):
        return jsonify({
            "success": False,
            "message": (
                "control_version must be a non-negative integer."
            )
        }), 400

    if not isinstance(control_mode, str):
        return jsonify({
            "success": False,
            "message": "control_mode must be a string."
        }), 400

    control_mode = control_mode.strip().lower()

    if control_mode not in {"automatic", "manual"}:
        return jsonify({
            "success": False,
            "message": "control_mode must be automatic or manual."
        }), 400

    if not isinstance(manual_command, str):
        return jsonify({
            "success": False,
            "message": "manual_command must be a string."
        }), 400

    manual_command = manual_command.strip().lower()

    if manual_command not in {"on", "off"}:
        return jsonify({
            "success": False,
            "message": "manual_command must be on or off."
        }), 400

    if control_mode == "automatic" and manual_command != "off":
        return jsonify({
            "success": False,
            "message": (
                "manual_command must be off in automatic mode."
            )
        }), 400

    try:
        target = validate_target_temperature(payload.get("target_temperature_c"))
    except ValueError as error:
        return jsonify({"success": False, "message": str(error)}), 400

    try:
        acknowledged = acknowledge_controller_control(
            device_id=device_id,
            control_version=control_version,
            control_mode=control_mode,
            manual_command=manual_command,
            target_temperature_c=target,
        )

        if not acknowledged:
            db.session.rollback()

            current_state = get_controller_control_state()

            return jsonify({
                "success": False,
                "acknowledged": False,
                "message": (
                    "The command is outdated or no longer matches "
                    "the current desired state."
                ),
                "control": serialize_controller_control_state(
                    current_state
                ),
            }), 409

        db.session.commit()

        state = get_controller_control_state()

        return jsonify({
            "success": True,
            "acknowledged": True,
            "message": "ESP32 command acknowledgement recorded.",
            "control": serialize_controller_control_state(state),
        }), 200

    except Exception:
        db.session.rollback()

        logger.exception(
            "Unable to record ESP32 heater command acknowledgement."
        )

        return jsonify({
            "success": False,
            "message": (
                "Unable to record heater command acknowledgement."
            )
        }), 500


# ==========================================================
# CANDLING HEATER-INTERLOCK ACKNOWLEDGEMENT
# ==========================================================

@controller_bp.route(
    "/api/controller/candling/ack",
    methods=["POST"]
)
def acknowledge_esp32_candling_interlock():
    """Record the ESP32's applied/released candling heater-inhibit state."""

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

    device_id = payload.get("device_id")
    request_id = payload.get("request_id")
    revision = payload.get("revision")
    inhibit = payload.get("inhibit")
    output_off = payload.get("heater_output_command_off")

    if not isinstance(device_id, str) or not DEVICE_ID_PATTERN.fullmatch(device_id.strip()):
        return jsonify({
            "success": False,
            "message": "Invalid device_id."
        }), 400
    device_id = device_id.strip()

    expected_device_id = current_app.config.get(
        "ESP32_DEVICE_ID",
        "SMARTHATCH_ESP32_001"
    )
    if device_id != expected_device_id:
        return jsonify({
            "success": False,
            "message": "Acknowledgement came from an unexpected ESP32 device."
        }), 403

    if not isinstance(request_id, str) or re.fullmatch(r"[a-f0-9]{32}", request_id) is None:
        return jsonify({
            "success": False,
            "message": "request_id must be a 32-character hexadecimal identifier."
        }), 400

    if (
        isinstance(revision, bool)
        or not isinstance(revision, int)
        or revision < 1
    ):
        return jsonify({
            "success": False,
            "message": "revision must be a positive integer."
        }), 400

    if type(inhibit) is not bool:
        return jsonify({
            "success": False,
            "message": "inhibit must be a Boolean."
        }), 400

    if type(output_off) is not bool:
        return jsonify({
            "success": False,
            "message": "heater_output_command_off must be a Boolean."
        }), 400

    try:
        accepted = acknowledge_candling_interlock(
            device_id=device_id,
            request_id=request_id,
            revision=revision,
            inhibit=inhibit,
            heater_output_command_off=output_off,
        )

        if not accepted:
            db.session.rollback()
            return jsonify({
                "success": False,
                "acknowledged": False,
                "message": (
                    "The candling request revision is outdated or the "
                    "heater output has not been confirmed OFF."
                ),
                "candling_interlock": serialize_candling_interlock_state(
                    get_candling_interlock_state()
                ),
            }), 409

        state = get_candling_interlock_state()
        return jsonify({
            "success": True,
            "acknowledged": True,
            "message": "ESP32 candling interlock acknowledgement recorded.",
            "candling_interlock": serialize_candling_interlock_state(state),
        }), 200

    except Exception:
        db.session.rollback()
        logger.exception("Unable to record ESP32 candling interlock acknowledgement.")
        return jsonify({
            "success": False,
            "message": "Unable to record candling interlock acknowledgement."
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


# ==========================================================
# DASHBOARD HEATER CONTROL
# ==========================================================

@controller_bp.route(
    "/api/controller/control",
    methods=["GET"]
)
def controller_control_state():

    state = get_controller_control_state()

    controller_status = get_controller_status(
        stale_seconds=current_app.config.get(
            "CONTROLLER_STALE_SECONDS",
            20
        )
    )

    return jsonify({
        "success": True,
        "control": serialize_controller_control_state(state),
        "controller_status": controller_status["controller_status"],
        "sensor_status": controller_status["sensor_status"],
    }), 200


@controller_bp.route(
    "/api/controller/control",
    methods=["POST"]
)
def update_dashboard_heater_control():

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify({
            "success": False,
            "message": "A valid JSON object is required."
        }), 400

    if not is_same_origin_dashboard_request():
        return jsonify({
            "success": False,
            "message": "Cross-origin heater control requests are not allowed."
        }), 403

    mode = payload.get("mode")
    manual_command = payload.get("manual_command")

    if (
        isinstance(mode, str)
        and mode.strip().lower() == "automatic"
        and manual_command is None
    ):
        manual_command = "off"

    controller_status = get_controller_status(
        stale_seconds=current_app.config.get(
            "CONTROLLER_STALE_SECONDS",
            20
        )
    )

    disabling = (
        isinstance(mode, str) and mode.strip().lower() == "manual"
        and isinstance(manual_command, str) and manual_command.strip().lower() == "off"
    )
    if controller_status["controller_status"] != "connected" and not disabling:
        return jsonify({
            "success": False,
            "message": (
                "The ESP32 controller is not connected. "
                "Reconnect the controller before changing heater controls."
            )
        }), 409

    if (
        isinstance(mode, str)
        and mode.strip().lower() == "manual"
        and isinstance(manual_command, str)
        and manual_command.strip().lower() == "on"
        and controller_status["sensor_status"] != "ok"
    ):
        return jsonify({
            "success": False,
            "message": (
                "Manual ON is unavailable because the SHT45 sensor "
                "is not reporting valid readings."
            )
        }), 409

    try:
        state = update_controller_control_state(
            mode=mode,
            manual_command=manual_command,
            target_temperature_c=(
                validate_target_temperature(payload["target_temperature_c"])
                if "target_temperature_c" in payload else None
            ),
        )

        return jsonify({
            "success": True,
            "message": (
                "Heater control request saved. Waiting for ESP32 acknowledgement."
            ),
            "control": serialize_controller_control_state(state),
        }), 200

    except ValueError as error:
        return jsonify({
            "success": False,
            "message": str(error)
        }), 400
