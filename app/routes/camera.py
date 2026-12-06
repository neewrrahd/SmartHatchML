from pathlib import Path
import re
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

        return error_response(
            "batch_id is required.",
            400
        )

    try:

        batch_id = int(raw_batch_id)

        if batch_id <= 0:
            raise ValueError

    except (TypeError, ValueError):

        return error_response(
            "Invalid batch_id.",
            400
        )

    # ======================================
    # VALIDATE INCUBATION BATCH
    # ======================================

    batch = db.session.get(
        IncubationBatch,
        batch_id
    )

    if batch is None:

        return error_response(
            "Incubation batch not found.",
            404
        )

    if batch.status != "active":

        return error_response(
            "Candling is only available for active batches.",
            400
        )

    # ======================================
    # PREPARE IMAGE DESTINATION
    # ======================================

    upload_folder = (
        UPLOAD_DIRECTORY /
        f"batch_{batch_id}"
    )

    upload_folder.mkdir(
        parents=True,
        exist_ok=True
    )

    image_path = upload_folder / f"camera_{uuid4().hex}.jpg"

    # ======================================
    # CAPTURE CAMERA IMAGE
    # ======================================

    try:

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

    except CameraBusyError as error:

        image_path.unlink(missing_ok=True)

        return error_response(str(error), 409)

    except CameraCaptureError as error:

        current_app.logger.warning(
            "Candling camera capture failed: %s",
            error
        )

        image_path.unlink(missing_ok=True)

        return error_response(str(error), 503)

    except Exception:

        current_app.logger.exception(
            "Unexpected camera capture error."
        )

        image_path.unlink(missing_ok=True)

        return error_response(
            "Unable to capture candling image. "
            "Check the application logs.",
            500
        )

    # ======================================
    # CREATE CANDLING SESSION
    # ======================================

    try:

        session = create_candling_session(
            batch_id,
            image_path
        )

        return jsonify({
            "success": True,
            "message": (
                "Camera capture and candling "
                "analysis completed successfully."
            ),
            "camera": {
                "device": camera_result["device"],
                "width": camera_result["width"],
                "height": camera_result["height"],
                "format": camera_result["format"],
                "fps": camera_result["fps"],
                "size_bytes": camera_result["size_bytes"]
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
            "Camera candling session processing failed."
        )

        return error_response(
            "Camera image was captured, but candling "
            "processing failed. Check application logs.",
            500
        )