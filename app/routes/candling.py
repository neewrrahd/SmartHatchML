from pathlib import Path
from uuid import uuid4

from flask import (
    Blueprint,
    jsonify,
    request,
    current_app,
    send_file
)

from PIL import Image

from database.database import db
from database.models import (
    CandlingSession,
    CandlingDetection
)

from app.services.candling_service import (
    create_candling_session,
    get_candling_session,
    get_candling_sessions,
    assign_detections,
    get_pending_reviews,
    review_candling_result
)


# ==========================================
# CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

UPLOAD_DIRECTORY = (
    PROJECT_ROOT /
    "data" /
    "captures" /
    "candling_uploads"
)

ALLOWED_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png"
}

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


# ==========================================
# BLUEPRINT
# ==========================================

candling_bp = Blueprint(
    "candling",
    __name__,
    url_prefix="/api/candling"
)


# ==========================================
# RESPONSE HELPERS
# ==========================================

def error_response(message, status_code):

    return jsonify({
        "success": False,
        "error": message
    }), status_code


def resolve_image_path(relative_path):

    if not relative_path:
        return None

    path = Path(relative_path)

    if not path.is_absolute():
        path = PROJECT_ROOT / path

    path = path.resolve()

    if not path.is_relative_to(PROJECT_ROOT):
        return None

    if not path.is_file():
        return None

    return path


# ==========================================
# CREATE CANDLING SESSION
# ==========================================

@candling_bp.route(
    "/sessions",
    methods=["POST"]
)
def create_session():

    if (
        request.content_length is not None
        and request.content_length > MAX_UPLOAD_BYTES
    ):
        return error_response(
            "Image upload exceeds the 20 MB limit.",
            413
        )

    batch_id = request.form.get("batch_id")

    if not batch_id:
        return error_response(
            "batch_id is required.",
            400
        )

    try:
        batch_id = int(batch_id)

        if batch_id <= 0:
            raise ValueError

    except (TypeError, ValueError):
        return error_response(
            "Invalid batch_id.",
            400
        )

    image_file = request.files.get("image")

    if image_file is None or not image_file.filename:
        return error_response(
            "An image file is required.",
            400
        )

    extension = Path(
        image_file.filename
    ).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        return error_response(
            "Only JPG, JPEG and PNG images are accepted.",
            400
        )

    # ======================================
    # SAVE UPLOADED IMAGE
    # ======================================

    upload_folder = (
        UPLOAD_DIRECTORY /
        f"batch_{batch_id}"
    )

    upload_folder.mkdir(
        parents=True,
        exist_ok=True
    )

    filename = f"{uuid4().hex}{extension}"

    image_path = upload_folder / filename

    try:

        image_file.save(image_path)

        # Verify actual image contents.
        with Image.open(image_path) as image:
            image.verify()

    except Exception:

        image_path.unlink(missing_ok=True)

        return error_response(
            "Uploaded file is not a valid image.",
            400
        )

    # ======================================
    # RUN CANDLING SERVICE
    # ======================================

    try:

        session = create_candling_session(
            batch_id,
            image_path
        )

        message = (
            "Image processed successfully, but no eggs were detected. "
            "Check the image framing and tray visibility before trying again."
            if session.get("status") == "no_detections"
            else "Candling session created successfully."
        )

        return jsonify({
            "success": True,
            "message": message,
            "session": session
        }), 201

    except LookupError as error:

        image_path.unlink(missing_ok=True)

        return error_response(
            str(error),
            404
        )

    except ValueError as error:

        image_path.unlink(missing_ok=True)

        return error_response(
            str(error),
            400
        )

    except Exception:

        current_app.logger.exception(
            "Candling session processing failed."
        )

        return error_response(
            "Candling processing failed. Check the application logs.",
            500
        )


# ==========================================
# LIST CANDLING SESSIONS
# ==========================================

@candling_bp.route(
    "/sessions",
    methods=["GET"]
)
def list_sessions():

    batch_id = request.args.get("batch_id")

    if batch_id is not None:

        try:
            batch_id = int(batch_id)

            if batch_id <= 0:
                raise ValueError

        except (TypeError, ValueError):
            return error_response(
                "Invalid batch_id.",
                400
            )

    sessions = get_candling_sessions(
        batch_id=batch_id
    )

    return jsonify({
        "success": True,
        "count": len(sessions),
        "sessions": sessions
    }), 200


# ==========================================
# GET INDIVIDUAL SESSION
# ==========================================

@candling_bp.route(
    "/sessions/<int:session_id>",
    methods=["GET"]
)
def get_session(session_id):

    try:

        session = get_candling_session(
            session_id
        )

        return jsonify({
            "success": True,
            "session": session
        }), 200

    except LookupError as error:

        return error_response(
            str(error),
            404
        )


# ==========================================
# MANUAL EGG ASSOCIATION
# ==========================================

@candling_bp.route(
    "/sessions/<int:session_id>/assign",
    methods=["POST"]
)
def assign_eggs(session_id):

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return error_response(
            "A valid JSON request body is required.",
            400
        )

    assignments = payload.get("assignments")

    if not isinstance(assignments, list):
        return error_response(
            "assignments must be a list.",
            400
        )

    try:

        session = assign_detections(
            session_id,
            assignments
        )

        return jsonify({
            "success": True,
            "message": "Egg assignments saved successfully.",
            "session": session
        }), 200

    except LookupError as error:

        return error_response(
            str(error),
            404
        )

    except ValueError as error:

        return error_response(
            str(error),
            400
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Candling egg assignment failed."
        )

        return error_response(
            "Unable to save egg assignments.",
            500
        )


# ==========================================
# GET PENDING MANUAL REVIEWS
# ==========================================

@candling_bp.route(
    "/reviews",
    methods=["GET"]
)
def list_reviews():

    batch_id = request.args.get("batch_id")

    if batch_id is not None:

        try:
            batch_id = int(batch_id)

            if batch_id <= 0:
                raise ValueError

        except (TypeError, ValueError):
            return error_response(
                "Invalid batch_id.",
                400
            )

    reviews = get_pending_reviews(
        batch_id=batch_id
    )

    return jsonify({
        "success": True,
        "count": len(reviews),
        "reviews": reviews
    }), 200


# ==========================================
# SUBMIT MANUAL REVIEW
# ==========================================

@candling_bp.route(
    "/results/<int:result_id>/review",
    methods=["PATCH"]
)
def submit_review(result_id):

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return error_response(
            "A valid JSON request body is required.",
            400
        )

    classification = payload.get(
        "reviewed_classification"
    )

    reviewer_notes = payload.get(
        "reviewer_notes"
    )

    try:

        result = review_candling_result(
            result_id,
            classification,
            reviewer_notes
        )

        return jsonify({
            "success": True,
            "message": "Manual review saved successfully.",
            "result": result
        }), 200

    except LookupError as error:

        return error_response(
            str(error),
            404
        )

    except ValueError as error:

        return error_response(
            str(error),
            400
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Candling manual review failed."
        )

        return error_response(
            "Unable to save manual review.",
            500
        )


# ==========================================
# RETRIEVE SESSION IMAGES
# ==========================================

@candling_bp.route(
    "/sessions/<int:session_id>/images/<kind>",
    methods=["GET"]
)
def get_session_image(session_id, kind):

    session = db.session.get(
        CandlingSession,
        session_id
    )

    if session is None:
        return error_response(
            "Candling session not found.",
            404
        )

    if kind == "source":
        relative_path = session.source_image_path

    elif kind == "annotated":
        relative_path = session.annotated_image_path

    else:
        return error_response(
            "Invalid image type.",
            400
        )

    image_path = resolve_image_path(
        relative_path
    )

    if image_path is None:
        return error_response(
            "Image file not found.",
            404
        )

    return send_file(
        image_path,
        conditional=True
    )


# ==========================================
# RETRIEVE INDIVIDUAL EGG CROP
# ==========================================

@candling_bp.route(
    "/detections/<int:detection_id>/crop",
    methods=["GET"]
)
def get_detection_crop(detection_id):

    detection = db.session.get(
        CandlingDetection,
        detection_id
    )

    if detection is None:
        return error_response(
            "Egg detection not found.",
            404
        )

    image_path = resolve_image_path(
        detection.crop_path
    )

    if image_path is None:
        return error_response(
            "Egg crop image not found.",
            404
        )

    return send_file(
        image_path,
        conditional=True
    )
