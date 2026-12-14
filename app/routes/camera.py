from pathlib import Path
import re
from threading import Lock
from time import monotonic, sleep
from uuid import uuid4

from flask import (
    Blueprint,
    Response,
    current_app,
    jsonify,
    request,
    stream_with_context
)

from database.database import db
from database.models import IncubationBatch

from app.hardware.camera import (
    CameraBusyError,
    CameraCaptureError,
    attach_camera_stream,
    capture_image,
    iter_camera_frames,
    start_camera_stream,
    stop_camera_stream
)

from app.hardware.camera.camera_controls import (
    get_camera_control_capabilities,
    get_camera_controls,
    restore_camera_defaults,
    set_camera_controls
)

from app.services.candling_service import (
    create_candling_session
)

from app.services.controller_service import (
    get_controller_status,
    get_latest_controller_telemetry,
    get_candling_interlock_state,
    serialize_candling_interlock_state,
    request_candling_heater_inhibit,
    release_candling_heater_inhibit,
    CandlingInterlockBusyError,
)

from app.hardware.candling import (
    CandlingLedError,
    turn_candling_led_on,
    turn_candling_led_off,
    get_candling_led_state,
)


# ==========================================
# PROJECT CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

UPLOAD_DIRECTORY = (
    PROJECT_ROOT /
    "data" /
    "captures" /
    "candling_uploads"
)

STREAM_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,128}$")

# Prevent two browser requests from competing for the single camera, LED,
# and ESP32 heater interlock sequence.
_CANDLING_OPERATION_LOCK = Lock()


class CandlingInterlockOperationError(RuntimeError):
    def __init__(self, message, status_code=503):
        super().__init__(message)
        self.status_code = status_code


# ==========================================
# BLUEPRINT
# ==========================================

camera_bp = Blueprint(
    "candling_camera",
    __name__,
    url_prefix="/api/candling/camera"
)


# ==========================================
# RESPONSE HELPERS
# ==========================================

def error_response(message, status_code):
    return jsonify({
        "success": False,
        "error": message
    }), status_code


def valid_stream_id(value):
    return (
        isinstance(value, str)
        and STREAM_ID_PATTERN.fullmatch(value) is not None
    )


def camera_setting(name, default):
    return current_app.config.get(name, default)


def camera_device():
    return camera_setting(
        "CANDLING_CAMERA_DEVICE",
        "/dev/video0"
    )


def camera_control_timeout():
    return int(camera_setting(
        "CANDLING_CAMERA_CONTROL_TIMEOUT",
        10
    ))


# ==========================================
# CAMERA CONTROL API
# ==========================================

# ------------------------------------------
# GET CURRENT CAMERA SETTINGS
# ------------------------------------------

@camera_bp.route(
    "/controls",
    methods=["GET"]
)
def read_candling_camera_controls():

    try:

        controls = get_camera_controls(
            device=camera_device(),
            timeout=camera_control_timeout()
        )

        return jsonify({
            "success": True,
            "message": "Camera settings retrieved successfully.",
            "device": camera_device(),
            "controls": controls
        }), 200

    except CameraBusyError as error:

        return error_response(
            str(error),
            409
        )

    except CameraCaptureError as error:

        current_app.logger.warning(
            "Unable to retrieve camera settings: %s",
            error
        )

        return error_response(
            str(error),
            503
        )

    except Exception:

        current_app.logger.exception(
            "Unexpected camera settings retrieval error."
        )

        return error_response(
            "Unable to retrieve camera settings. "
            "Check the application logs.",
            500
        )


# ------------------------------------------
# GET CAMERA CONTROL CAPABILITIES
# ------------------------------------------

@camera_bp.route(
    "/controls/capabilities",
    methods=["GET"]
)
def read_candling_camera_capabilities():

    try:

        capabilities = get_camera_control_capabilities()

        return jsonify({
            "success": True,
            "message": "Camera capabilities retrieved successfully.",
            "device": camera_device(),
            "capabilities": capabilities
        }), 200

    except Exception:

        current_app.logger.exception(
            "Unable to retrieve camera capabilities."
        )

        return error_response(
            "Unable to retrieve camera capabilities.",
            500
        )


# ------------------------------------------
# APPLY CAMERA SETTINGS
# ------------------------------------------

@camera_bp.route(
    "/controls",
    methods=["POST"]
)
def update_candling_camera_controls():

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):

        return error_response(
            "A valid JSON request body is required.",
            400
        )

    controls = payload.get("controls")

    if not isinstance(controls, dict):

        return error_response(
            "controls must be a valid JSON object.",
            400
        )

    try:

        result = set_camera_controls(
            controls=controls,
            device=camera_device(),
            timeout=camera_control_timeout()
        )

        return jsonify({
            "success": True,
            "message": "Camera settings applied successfully.",
            "device": result["device"],
            "updated": result["updated"],
            "controls": result["controls"]
        }), 200

    except CameraBusyError as error:

        return error_response(
            str(error),
            409
        )

    except ValueError as error:

        return error_response(
            str(error),
            400
        )

    except CameraCaptureError as error:

        current_app.logger.warning(
            "Unable to apply camera settings: %s",
            error
        )

        return error_response(
            str(error),
            503
        )

    except Exception:

        current_app.logger.exception(
            "Unexpected camera settings update error."
        )

        return error_response(
            "Unable to apply camera settings. "
            "Check the application logs.",
            500
        )


# ------------------------------------------
# RESTORE V4L2 DRIVER-REPORTED DEFAULTS
# ------------------------------------------

@camera_bp.route(
    "/controls/defaults",
    methods=["POST"]
)
def restore_candling_camera_defaults():

    payload = request.get_json(silent=True)

    if payload is None:
        payload = {}

    if not isinstance(payload, dict):
        return error_response(
            "A valid JSON request body is required.",
            400
        )

    overrides = payload.get("controls", {})

    if not isinstance(overrides, dict):
        return error_response(
            "controls must be a valid JSON object.",
            400
        )

    try:

        result = restore_camera_defaults(
            overrides=overrides,
            device=camera_device(),
            timeout=camera_control_timeout()
        )

        return jsonify({
            "success": True,
            "message": (
                "Driver-reported camera defaults "
                "were applied and verified successfully."
            ),
            "device": result["device"],
            "updated": result["updated"],
            "controls": result["controls"]
        }), 200

    except CameraBusyError as error:

        return error_response(
            str(error),
            409
        )

    except ValueError as error:

        return error_response(
            str(error),
            400
        )

    except CameraCaptureError as error:

        current_app.logger.warning(
            "Unable to restore camera defaults: %s",
            error
        )

        return error_response(
            str(error),
            503
        )

    except Exception:

        current_app.logger.exception(
            "Unexpected camera defaults restoration error."
        )

        return error_response(
            "Unable to restore camera defaults. "
            "Check the application logs.",
            500
        )


# ==========================================
# MJPEG FRAME FORMATTER
# ==========================================

def format_mjpeg_frame(frame):
    return (
        b"--frame\r\n"
        b"Content-Type: image/jpeg\r\n"
        b"Content-Length: "
        + str(len(frame)).encode("ascii")
        + b"\r\n\r\n"
        + frame
        + b"\r\n"
    )


# ==========================================
# START CAMERA PREVIEW
# ==========================================

@camera_bp.route(
    "/start",
    methods=["POST"]
)
def start_candling_camera():

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):

        return error_response(
            "A valid JSON request body is required.",
            400
        )

    stream_id = payload.get("stream_id")

    if not valid_stream_id(stream_id):

        return error_response(
            "A valid stream_id is required.",
            400
        )

    try:

        start_camera_stream(
            device=camera_setting(
                "CANDLING_CAMERA_DEVICE",
                "/dev/video0"
            ),
            width=int(camera_setting(
                "CANDLING_CAMERA_PREVIEW_WIDTH",
                1280
            )),
            height=int(camera_setting(
                "CANDLING_CAMERA_PREVIEW_HEIGHT",
                720
            )),
            fps=int(camera_setting(
                "CANDLING_CAMERA_PREVIEW_FPS",
                10
            )),
            stream_id=stream_id,
            attach_timeout=int(camera_setting(
                "CANDLING_CAMERA_PREVIEW_ATTACH_TIMEOUT",
                15
            ))
        )

    except CameraBusyError as error:

        return error_response(str(error), 409)

    except (CameraCaptureError, ValueError) as error:

        current_app.logger.warning(
            "Unable to start candling camera: %s",
            error
        )

        return error_response(str(error), 503)

    except Exception:

        current_app.logger.exception(
            "Unexpected error while starting candling camera."
        )

        return error_response(
            "Unable to start the camera preview. "
            "Check the application logs.",
            500
        )

    return jsonify({
        "success": True,
        "message": "Camera preview started.",
        "stream_id": stream_id,
        "stream_url": (
            f"/api/candling/camera/stream"
            f"?stream_id={stream_id}"
        )
    }), 201


# ==========================================
# LIVE CAMERA STREAM
# ==========================================

@camera_bp.route(
    "/stream",
    methods=["GET"]
)
def stream_candling_camera():

    stream_id = request.args.get(
        "stream_id",
        ""
    ).strip()

    if not valid_stream_id(stream_id):

        return error_response(
            "A valid stream_id query parameter is required.",
            400
        )

    try:

        process = attach_camera_stream(stream_id)

        frame_iterator = iter_camera_frames(process)

        first_frame = next(frame_iterator, None)

        if first_frame is None:

            frame_iterator.close()

            stop_camera_stream(stream_id=stream_id)

            return error_response(
                "The camera did not produce a preview frame.",
                503
            )

    except CameraCaptureError as error:

        stop_camera_stream(stream_id=stream_id)

        current_app.logger.warning(
            "Camera preview unavailable: %s",
            error
        )

        return error_response(str(error), 503)

    except Exception:

        stop_camera_stream(stream_id=stream_id)

        current_app.logger.exception(
            "Unexpected camera preview error."
        )

        return error_response(
            "Unable to establish the camera stream. "
            "Check the application logs.",
            500
        )

    def generate():

        try:

            yield format_mjpeg_frame(first_frame)

            for frame in frame_iterator:

                yield format_mjpeg_frame(frame)

        except GeneratorExit:

            raise

        except Exception as error:

            current_app.logger.warning(
                "Camera stream ended: %s",
                error
            )

        finally:

            try:
                frame_iterator.close()
            except Exception:
                pass

            stop_camera_stream(stream_id=stream_id)

            current_app.logger.info(
                "Camera preview session %s released.",
                stream_id
            )

    response = Response(
        stream_with_context(generate()),
        content_type=(
            "multipart/x-mixed-replace; boundary=frame"
        )
    )

    response.headers["Cache-Control"] = (
        "no-store, no-cache, must-revalidate, max-age=0"
    )

    response.headers["Pragma"] = "no-cache"
    response.headers["X-Accel-Buffering"] = "no"

    response.call_on_close(
        lambda: stop_camera_stream(stream_id=stream_id)
    )

    return response


# ==========================================
# STOP CAMERA PREVIEW
# ==========================================

@camera_bp.route(
    "/stop",
    methods=["POST"]
)
def stop_candling_camera():

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):

        return error_response(
            "A valid JSON request body is required.",
            400
        )

    stream_id = payload.get("stream_id")

    if not valid_stream_id(stream_id):

        return error_response(
            "A valid stream_id is required.",
            400
        )

    stopped = stop_camera_stream(
        stream_id=stream_id
    )

    return jsonify({
        "success": True,
        "stopped": stopped,
        "message": (
            "Camera preview stopped and camera released."
            if stopped
            else "Camera preview was already stopped or expired."
        )
    }), 200


# ==========================================
# CAPTURE IMAGE AND RUN CANDLING ANALYSIS
# ==========================================

def _require_controller_ready_for_candling():
    stale_seconds = int(current_app.config.get("CONTROLLER_STALE_SECONDS", 20))
    status = get_controller_status(stale_seconds=stale_seconds)
    telemetry = get_latest_controller_telemetry()
    expected_device_id = current_app.config.get(
        "ESP32_DEVICE_ID",
        "SMARTHATCH_ESP32_001"
    )

    if status.get("controller_status") != "connected" or telemetry is None:
        raise CandlingInterlockOperationError(
            "ESP32 is not connected. Candling was not started.",
            503
        )

    if status.get("sensor_status") != "ok":
        raise CandlingInterlockOperationError(
            "SHT45 readings are not valid. Candling was not started.",
            503
        )

    if telemetry.device_id != expected_device_id:
        raise CandlingInterlockOperationError(
            "The connected controller device ID does not match the configured ESP32.",
            503
        )

    required_firmware = current_app.config.get(
        "CANDLING_REQUIRED_FIRMWARE_VERSION",
        "0.9.1-dev"
    )
    if telemetry.firmware_version != required_firmware:
        raise CandlingInterlockOperationError(
            "Candling requires ESP32 firmware "
            f"{required_firmware} with the v2.1-hardened persistent interlock implementation. "
            f"Connected firmware: {telemetry.firmware_version or 'unknown'}.",
            503
        )


def _wait_for_candling_interlock_ack(
    request_id,
    revision,
    inhibit,
    device_id,
    timeout_seconds
):
    deadline = monotonic() + max(0.1, float(timeout_seconds))

    while monotonic() < deadline:
        db.session.expire_all()

        try:
            state = get_candling_interlock_state()
            serialized = serialize_candling_interlock_state(state)

            request_matches = (
                state.request_id == request_id
                and int(state.revision or 1) == revision
            )

            acknowledgement_matches = (
                serialized is not None
                and serialized.get("revision") == revision
                and serialized.get("inhibit") is inhibit
                and serialized.get("acknowledged") is True
                and serialized.get("acknowledged_device_id") == device_id
            )

        finally:
            # End the SQLite read transaction before sleeping.
            # This allows the ESP32 acknowledgement endpoint to commit.
            db.session.rollback()

        if not request_matches:
            return False

        if acknowledgement_matches:
            return True

        sleep(0.20)

    return False


@camera_bp.route(
    "/capture",
    methods=["POST"]
)
def capture_candling_image():

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response(
            "A valid JSON request body is required.",
            400
        )

    raw_batch_id = payload.get("batch_id")
    if raw_batch_id is None or isinstance(raw_batch_id, bool):
        return error_response("batch_id is required.", 400)

    try:
        batch_id = int(raw_batch_id)
        if batch_id <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return error_response("Invalid batch_id.", 400)

    batch = db.session.get(IncubationBatch, batch_id)
    if batch is None:
        return error_response("Incubation batch not found.", 404)

    if batch.status != "active":
        return error_response(
            "Candling is only available for active batches.",
            400
        )

    if not current_app.config.get("CANDLING_LED_ENABLED", False):
        return error_response(
            "Candling LED hardware is disabled. Verify the MOSFET wiring and "
            "GPIO input polarity before enabling CANDLING_LED_ENABLED.",
            503
        )

    if not _CANDLING_OPERATION_LOCK.acquire(blocking=False):
        return error_response(
            "Another candling operation is already in progress.",
            409
        )

    upload_folder = UPLOAD_DIRECTORY / f"batch_{batch_id}"
    image_path = upload_folder / f"camera_{uuid4().hex}.jpg"
    camera_result = None
    operation_error = None
    interlock_request_id = None
    interlock_revision = None
    led_off_command_confirmed = False
    release_acknowledged = False
    heater_inhibit_was_acknowledged = False

    expected_device_id = current_app.config.get(
        "ESP32_DEVICE_ID",
        "SMARTHATCH_ESP32_001"
    )
    ack_timeout = float(current_app.config.get(
        "CANDLING_INTERLOCK_ACK_TIMEOUT_SECONDS",
        8
    ))
    led_pin = int(current_app.config.get("CANDLING_LED_GPIO", 17))
    led_active_high = bool(current_app.config.get("CANDLING_LED_ACTIVE_HIGH", True))
    warmup_seconds = max(0.0, float(current_app.config.get(
        "CANDLING_LED_WARMUP_SECONDS",
        0.30
    )))
    camera_timeout_seconds = int(current_app.config.get(
        "CANDLING_CAMERA_TIMEOUT",
        30
    ))
    try:
        if operation_error is not None:
            raise CandlingInterlockOperationError(*operation_error)
        _require_controller_ready_for_candling()

        interlock_state = request_candling_heater_inhibit()
        interlock_request_id = interlock_state.request_id
        interlock_revision = interlock_state.revision

        heater_inhibit_was_acknowledged = _wait_for_candling_interlock_ack(
            request_id=interlock_request_id,
            revision=interlock_revision,
            inhibit=True,
            device_id=expected_device_id,
            timeout_seconds=ack_timeout,
        )

        if not heater_inhibit_was_acknowledged:
            raise CandlingInterlockOperationError(
                "ESP32 did not acknowledge heater inhibition. "
                "The candling LED was not activated.",
                503
            )

        turn_candling_led_on(
            pin=led_pin,
            active_high=led_active_high
        )

        if warmup_seconds:
            sleep(warmup_seconds)

        upload_folder.mkdir(
            parents=True,
            exist_ok=True
        )

        camera_result = capture_image(
            destination_path=image_path,
            device=camera_setting(
                "CANDLING_CAMERA_DEVICE",
                "/dev/video0"
            ),
            width=int(camera_setting(
                "CANDLING_CAMERA_WIDTH",
                1920
            )),
            height=int(camera_setting(
                "CANDLING_CAMERA_HEIGHT",
                1080
            )),
            fps=int(camera_setting(
                "CANDLING_CAMERA_FPS",
                5
            )),
            skip_frames=int(camera_setting(
                "CANDLING_CAMERA_SKIP_FRAMES",
                5
            )),
            timeout=int(camera_setting(
                "CANDLING_CAMERA_TIMEOUT",
                30
            ))
        )

    except CandlingInterlockBusyError as error:
        operation_error = (str(error), 409)

    except CandlingInterlockOperationError as error:
        operation_error = (str(error), error.status_code)

    except CameraBusyError as error:
        operation_error = (str(error), 409)

    except CameraCaptureError as error:
        current_app.logger.warning("Candling camera capture failed: %s", error)
        operation_error = (str(error), 503)

    except CandlingLedError as error:
        current_app.logger.exception("Candling LED control failed.")
        operation_error = (str(error), 503)

    except ValueError as error:
        operation_error = (str(error), 400)

    except Exception:
        current_app.logger.exception("Unexpected coordinated candling capture failure.")
        operation_error = (
            "Unable to complete the coordinated candling capture. "
            "Check application logs.",
            500
        )

    finally:
        if interlock_request_id is not None:
            try:
                # Always issue an OFF command after creating an interlock,
                # including when the inhibit acknowledgement timed out before
                # the LED was activated.
                led_off_result = turn_candling_led_off()
                gpio_state = get_candling_led_state()
                if led_off_result is not True or gpio_state is not False:
                    raise RuntimeError(
                        "Candling GPIO OFF command/readback was not confirmed."
                    )
                led_off_command_confirmed = True
            except Exception:
                led_off_command_confirmed = False
                current_app.logger.exception(
                    "CRITICAL: Candling LED GPIO OFF command/readback could not be confirmed. "
                    "The ESP32 heater inhibit remains latched until explicit recovery."
                )

            if led_off_command_confirmed:
                try:
                    release_state = release_candling_heater_inhibit(
                        interlock_request_id,
                        led_off_command_confirmed=True,
                    )
                    if release_state is False:
                        raise RuntimeError(
                            "Candling interlock request changed before release."
                        )

                    release_acknowledged = _wait_for_candling_interlock_ack(
                        request_id=interlock_request_id,
                        revision=release_state.revision,
                        inhibit=False,
                        device_id=expected_device_id,
                        timeout_seconds=ack_timeout,
                    )
                except Exception:
                    current_app.logger.exception(
                        "Unable to release or verify the ESP32 candling heater inhibit."
                    )
                    release_acknowledged = False
            else:
                # Fail closed: do not release a persistent heater inhibit if
                # the candling LED cannot be confirmed OFF. Operator recovery
                # is required after physically verifying the LED output.
                release_acknowledged = False

        _CANDLING_OPERATION_LOCK.release()

    if interlock_request_id is not None and not led_off_command_confirmed:
        image_path.unlink(missing_ok=True)
        return error_response(
            "Candling LED OFF command could not be confirmed. The ESP32 heater "
            "inhibit remains latched. Verify the MOSFET output is physically "
            "OFF, then perform explicit interlock recovery before another capture.",
            503
        )

    if interlock_request_id is not None and not release_acknowledged:
        image_path.unlink(missing_ok=True)
        return error_response(
            "Candling image capture ended and the GPIO OFF command/readback "
            "was confirmed, but "
            "the ESP32 has not acknowledged the interlock release. The heater "
            "remains inhibited until the current release revision is synchronized.",
            503
        )

    if operation_error is not None:
        image_path.unlink(missing_ok=True)
        return error_response(*operation_error)

    if camera_result is None:
        image_path.unlink(missing_ok=True)
        return error_response(
            "Camera capture did not produce an image.",
            503
        )

    # The candling LED is OFF and the ESP32 has acknowledged release before
    # the image enters the computationally heavier YOLO/MobileNet pipeline.
    try:
        session = create_candling_session(
            batch_id,
            image_path
        )

        return jsonify({
            "success": True,
            "message": (
                "Candling image captured, hardware restored, and analysis "
                "completed successfully."
            ),
            "camera": {
                "device": camera_result["device"],
                "width": camera_result["width"],
                "height": camera_result["height"],
                "format": camera_result["format"],
                "fps": camera_result["fps"],
                "size_bytes": camera_result["size_bytes"]
            },
            "hardware": {
                "heater_inhibit_acknowledged": heater_inhibit_was_acknowledged,
                "heater_inhibit_released": release_acknowledged,
                "candling_led_off": led_off_command_confirmed,
            },
            "session": session
        }), 201

    except LookupError as error:
        image_path.unlink(missing_ok=True)
        return error_response(str(error), 404)

    except ValueError as error:
        image_path.unlink(missing_ok=True)
        return error_response(str(error), 400)

    except Exception:
        current_app.logger.exception(
            "Camera candling session processing failed after hardware restoration."
        )
        return error_response(
            "The image was captured and hardware was restored, but candling "
            "processing failed. Check application logs.",
            500
        )
