import json
import math
from pathlib import Path

from flask import current_app

from database.database import db
from database.models import (
    IncubationBatch,
    Egg,
    CandlingResult,
    CandlingSession,
    CandlingDetection,
    CandlingReview
)


# ==========================================
# CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_CONFIDENCE_THRESHOLD = 0.80

MODEL_VERSION = (
    "YOLOv8n-ONNX + MobileNetV2-TFLite"
)


# ==========================================
# PIPELINE INTEGRATION
# ==========================================

def run_pipeline(image_path):
    """
    Run the existing YOLOv8n + MobileNetV2 pipeline.

    The existing inference implementation is reused.
    No model retraining or duplicate inference logic.
    """

    from ml.inference.smarthatch_pipeline import process_image

    return process_image(image_path)


def get_confidence_threshold():
    return float(
        current_app.config.get(
            "CANDLING_CONFIDENCE_THRESHOLD",
            DEFAULT_CONFIDENCE_THRESHOLD
        )
    )


# ==========================================
# DATA VALIDATION HELPERS
# ==========================================

def normalize_classification(value):
    if not isinstance(value, str):
        return None

    value = value.strip().lower()

    if value not in {"fertile", "infertile"}:
        return None

    return value


def normalize_probability(value):
    try:
        probability = float(value)
    except (TypeError, ValueError):
        return None

    if not math.isfinite(probability):
        return None

    if not 0 <= probability <= 1:
        return None

    return probability


def database_path(value):
    if not value:
        return None

    path = Path(value).expanduser().resolve()

    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        raise ValueError(
            "Generated file is outside the project directory."
        )


def resolve_project_path(value):
    if not value:
        return None

    path = Path(value)

    if not path.is_absolute():
        path = PROJECT_ROOT / path

    path = path.resolve()

    if not path.is_relative_to(PROJECT_ROOT):
        raise ValueError("Invalid project file path.")

    return path


def iso_datetime(value):
    if value is None:
        return None

    return value.isoformat()


# ==========================================
# SERIALIZATION
# ==========================================

def serialize_result(result):

    egg = result.egg
    batch = egg.batch
    review = result.review
    detection = result.detection

    return {
        "id": result.id,

        "egg": {
            "id": egg.id,
            "egg_code": egg.egg_code,
            "position": egg.position,
            "status": egg.status
        },

        "batch": {
            "id": batch.id,
            "batch_code": batch.batch_code
        },

        "classification": result.classification,
        "confidence": result.confidence,
        "review_required": result.review_required,

        "detection": (
            {
                "id": detection.id,
                "session_id": detection.session_id,
                "crop_url": (
                    f"/api/candling/detections/{detection.id}/crop"
                    if detection.crop_path else None
                )
            }
            if detection else None
        ),

        "review": (
            {
                "id": review.id,
                "reviewed_classification":
                    review.reviewed_classification,
                "reviewer_notes": review.reviewer_notes,
                "reviewed_at": iso_datetime(review.reviewed_at)
            }
            if review else None
        ),

        "image_path": result.image_path,
        "model_version": result.model_version,
        "captured_at": iso_datetime(result.captured_at)
    }


def serialize_session(session):

    detections = []

    for detection in session.detections:

        assigned_egg = detection.assigned_egg

        detections.append({
            "id": detection.id,
            "detection_index": detection.detection_index,

            "bbox": json.loads(detection.bbox_json),

            "yolo_confidence": detection.yolo_confidence,

            "classification": detection.classification,
            "confidence": detection.confidence,

            "review_required": detection.review_required,

            "crop_path": detection.crop_path,

            "crop_url": (
                f"/api/candling/detections/"
                f"{detection.id}/crop"
                if detection.crop_path else None
            ),

            "error": detection.error,

            "assigned_egg": (
                {
                    "id": assigned_egg.id,
                    "egg_code": assigned_egg.egg_code,
                    "position": assigned_egg.position
                }
                if assigned_egg else None
            ),

            "candling_result_id": detection.candling_result_id
        })

    assigned_count = sum(
        1 for item in detections
        if item["candling_result_id"] is not None
    )

    return {
        "id": session.id,

        "batch": {
            "id": session.batch.id,
            "batch_code": session.batch.batch_code
        },

        "source_image_path": session.source_image_path,

        "source_image_url": (
            f"/api/candling/sessions/{session.id}/images/source"
        ),

        "annotated_image_path": session.annotated_image_path,

        "annotated_image_url": (
            f"/api/candling/sessions/{session.id}/images/annotated"
            if session.annotated_image_path else None
        ),

        "results_json_path": session.results_json_path,

        "detection_count": session.detection_count,
        "assigned_count": assigned_count,

        "status": session.status,

        "created_at": iso_datetime(session.created_at),

        "detections": detections
    }


# ==========================================
# CREATE CANDLING SESSION
# ==========================================

def create_candling_session(batch_id, image_path):

    batch = db.session.get(
        IncubationBatch,
        batch_id
    )

    if batch is None:
        raise LookupError("Incubation batch not found.")

    if batch.status != "active":
        raise ValueError(
            "Candling is only available for active batches."
        )

    image_path = Path(image_path).resolve()

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Source image not found: {image_path}"
        )

    source_path = database_path(image_path)

    session = CandlingSession(
        batch_id=batch.id,
        source_image_path=source_path,
        status="pending_assignment"
    )

    db.session.add(session)
    db.session.commit()

    # ======================================
    # RUN EXISTING ML PIPELINE
    # ======================================

    try:

        pipeline_results = run_pipeline(image_path)

        if not isinstance(pipeline_results, dict):
            raise RuntimeError(
                "ML pipeline returned an invalid result."
            )

        egg_results = pipeline_results.get("eggs")

        if not isinstance(egg_results, list):
            raise RuntimeError(
                "ML pipeline did not return an egg results list."
            )

        output_files = pipeline_results.get(
            "output_files",
            {}
        )

        if not isinstance(output_files, dict):
            raise RuntimeError(
                "ML pipeline returned invalid output file information."
            )

        session = db.session.get(
            CandlingSession,
            session.id
        )

        session.annotated_image_path = database_path(
            output_files.get("annotated_image")
        ) if output_files.get("annotated_image") else None

        session.results_json_path = database_path(
            output_files.get("results_json")
        ) if output_files.get("results_json") else None

        threshold = get_confidence_threshold()

        # ==================================
        # SAVE INDIVIDUAL DETECTIONS
        # ==================================

        for fallback_index, item in enumerate(
            egg_results,
            start=1
        ):

            if not isinstance(item, dict):
                raise RuntimeError(
                    "Invalid egg detection returned by ML pipeline."
                )

            detection_index = int(
                item.get("egg_detection_id", fallback_index)
            )

            bbox = item.get("bbox")

            if (
                not isinstance(bbox, (list, tuple))
                or len(bbox) != 4
            ):
                raise RuntimeError(
                    f"Invalid bounding box for detection "
                    f"{detection_index}."
                )

            bbox_values = [float(value) for value in bbox]

            if not all(math.isfinite(value) for value in bbox_values):
                raise RuntimeError(
                    f"Non-finite bounding box for detection "
                    f"{detection_index}."
                )

            yolo_confidence = normalize_probability(
                item.get("yolo_confidence")
            )

            if yolo_confidence is None:
                raise RuntimeError(
                    f"Invalid YOLO confidence for detection "
                    f"{detection_index}."
                )

            classification = normalize_classification(
                item.get("class")
            )

            confidence = normalize_probability(
                item.get("confidence")
            )

            error = item.get("error")

            if error is not None:
                error = str(error)

            crop_path = item.get("crop_path")

            if crop_path:
                crop_path = database_path(crop_path)

            review_required = (
                bool(error)
                or classification is None
                or confidence is None
                or confidence < threshold
            )

            detection = CandlingDetection(
                session_id=session.id,

                detection_index=detection_index,

                bbox_json=json.dumps(bbox_values),

                yolo_confidence=yolo_confidence,

                classification=classification,

                confidence=confidence,

                review_required=review_required,

                crop_path=crop_path,

                error=error
            )

            db.session.add(detection)

        session.detection_count = len(egg_results)

        session.status = (
            "pending_assignment"
            if egg_results
            else "no_detections"
        )

        db.session.commit()

        return serialize_session(session)

    except Exception:

        db.session.rollback()

        failed_session = db.session.get(
            CandlingSession,
            session.id
        )

        if failed_session is not None:
            failed_session.status = "failed"
            db.session.commit()

        raise


# ==========================================
# RETRIEVE CANDLING SESSIONS
# ==========================================

def get_candling_session(session_id):

    session = db.session.get(
        CandlingSession,
        session_id
    )

    if session is None:
        raise LookupError("Candling session not found.")

    return serialize_session(session)


def get_candling_sessions(batch_id=None):

    query = CandlingSession.query

    if batch_id is not None:
        query = query.filter(
            CandlingSession.batch_id == batch_id
        )

    sessions = query.order_by(
        CandlingSession.created_at.desc()
    ).limit(100).all()

    return [
        serialize_session(session)
        for session in sessions
    ]


# ==========================================
# MANUAL EGG ASSOCIATION
# ==========================================

def assign_detections(session_id, assignments):

    if not isinstance(assignments, list) or not assignments:
        raise ValueError(
            "At least one detection assignment is required."
        )

    session = db.session.get(
        CandlingSession,
        session_id
    )

    if session is None:
        raise LookupError("Candling session not found.")

    if session.status == "failed":
        raise ValueError(
            "Cannot assign eggs to a failed candling session."
        )

    if (
        session.status == "no_detections"
        or session.detection_count == 0
        or not session.detections
    ):
        raise ValueError(
            "This candling session has no detected eggs to assign."
        )

    detections_by_id = {
        detection.id: detection
        for detection in session.detections
    }

    existing_egg_ids = {
        detection.assigned_egg_id
        for detection in session.detections
        if detection.assigned_egg_id is not None
    }

    planned_assignments = []

    used_detection_ids = set()
    used_egg_ids = set()

    # ======================================
    # VALIDATE ALL ASSIGNMENTS FIRST
    # ======================================

    for assignment in assignments:

        if not isinstance(assignment, dict):
            raise ValueError("Invalid assignment format.")

        try:
            detection_id = int(
                assignment["detection_id"]
            )

            egg_id = int(
                assignment["egg_id"]
            )

        except (KeyError, TypeError, ValueError):
            raise ValueError(
                "Each assignment requires detection_id and egg_id."
            )

        if detection_id in used_detection_ids:
            raise ValueError(
                "Duplicate detection ID in assignments."
            )

        if egg_id in used_egg_ids:
            raise ValueError(
                "An egg cannot be assigned to multiple detections."
            )

        used_detection_ids.add(detection_id)
        used_egg_ids.add(egg_id)

        detection = detections_by_id.get(detection_id)

        if detection is None:
            raise ValueError(
                f"Detection {detection_id} does not belong "
                "to this session."
            )

        if detection.candling_result_id is not None:
            raise ValueError(
                f"Detection {detection_id} is already assigned."
            )

        if detection.assigned_egg_id is not None:
            raise ValueError(
                f"Detection {detection_id} already has an egg."
            )

        if egg_id in existing_egg_ids:
            raise ValueError(
                f"Egg {egg_id} is already assigned in this session."
            )

        egg = db.session.get(
            Egg,
            egg_id
        )

        if egg is None:
            raise ValueError(
                f"Egg {egg_id} does not exist."
            )

        if egg.batch_id != session.batch_id:
            raise ValueError(
                f"Egg {egg_id} belongs to another incubation batch."
            )

        if egg.status != "incubating":
            raise ValueError(
                f"Egg {egg_id} is not currently incubating."
            )

        planned_assignments.append(
            (detection, egg)
        )

    # ======================================
    # SAVE VALIDATED ASSIGNMENTS
    # ======================================

    try:

        for detection, egg in planned_assignments:

            result = CandlingResult(
                egg_id=egg.id,

                classification=detection.classification,

                confidence=detection.confidence,

                review_required=(
                    detection.review_required
                    or detection.classification is None
                ),

                image_path=detection.crop_path,

                model_version=MODEL_VERSION
            )

            db.session.add(result)
            db.session.flush()

            detection.assigned_egg_id = egg.id

            detection.candling_result_id = result.id

        db.session.flush()

        assigned_count = sum(
            1 for detection in session.detections
            if detection.candling_result_id is not None
        )

        if (
            session.detection_count > 0
            and assigned_count == session.detection_count
        ):
            session.status = "assigned"

        elif assigned_count > 0:
            session.status = "partially_assigned"

        else:
            session.status = "pending_assignment"

        db.session.commit()

        return serialize_session(session)

    except Exception:
        db.session.rollback()
        raise


# ==========================================
# PENDING MANUAL REVIEWS
# ==========================================

def get_pending_reviews(batch_id=None):

    query = (
        db.session.query(CandlingResult)
        .outerjoin(CandlingReview)
        .filter(
            CandlingResult.review_required.is_(True),
            CandlingReview.id.is_(None)
        )
    )

    if batch_id is not None:
        query = query.join(Egg).filter(
            Egg.batch_id == batch_id
        )

    results = query.order_by(
        CandlingResult.captured_at.desc()
    ).all()

    return [
        serialize_result(result)
        for result in results
    ]


# ==========================================
# SUBMIT HUMAN REVIEW
# ==========================================

def review_candling_result(
    result_id,
    reviewed_classification,
    reviewer_notes=None
):

    classification = normalize_classification(
        reviewed_classification
    )

    if classification is None:
        raise ValueError(
            "Reviewed classification must be fertile or infertile."
        )

    result = db.session.get(
        CandlingResult,
        result_id
    )

    if result is None:
        raise LookupError(
            "Candling result not found."
        )

    if not result.review_required:
        raise ValueError(
            "This candling result does not require review."
        )

    if result.review is not None:
        raise ValueError(
            "This candling result has already been reviewed."
        )

    if reviewer_notes is not None:
        if not isinstance(reviewer_notes, str):
            raise ValueError("Reviewer notes must be text.")

        reviewer_notes = reviewer_notes.strip()

    review = CandlingReview(
        candling_result_id=result.id,

        reviewed_classification=classification,

        reviewer_notes=reviewer_notes or None
    )

    try:

        db.session.add(review)

        # Keep original ML classification unchanged.
        result.review_required = False

        db.session.commit()

        return serialize_result(result)

    except Exception:
        db.session.rollback()
        raise
