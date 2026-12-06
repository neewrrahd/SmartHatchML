from pathlib import Path
from datetime import date
from uuid import uuid4
import tempfile
import sys
import math

# ==========================================
# PROJECT PATH
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ==========================================
# APPLICATION IMPORTS
# ==========================================

from app import create_app
from app.config import Config

from database.database import db

from database.models import (
    IncubationBatch,
    Egg,
    CandlingSession,
    CandlingDetection,
    CandlingResult,
    CandlingReview
)


# ==========================================
# CONFIGURATION
# ==========================================

class IntegrationConfig(Config):

    TESTING = True

    SQLALCHEMY_DATABASE_URI = "sqlite://"

    CANDLING_CONFIDENCE_THRESHOLD = 0.80


# ==========================================
# FIND TEST IMAGE
# ==========================================

candidates = [
    PROJECT_ROOT / "data/captures/candling1_1080p.jpg",
    PROJECT_ROOT / "data/captures/candling_1080p.jpg",
    PROJECT_ROOT / "data/captures/camera_1080p.jpg"
]

source_image = next(
    (path for path in candidates if path.is_file()),
    None
)

if source_image is None:
    raise FileNotFoundError(
        "No existing test image found."
    )

print("\n========== SOURCE IMAGE ==========")
print("Image:", source_image)
print("Size:", source_image.stat().st_size, "bytes")


# ==========================================
# CREATE TEMPORARY APPLICATION
# ==========================================

app = create_app(IntegrationConfig)

import app.routes.candling as candling_routes

captures_directory = (
    PROJECT_ROOT / "data" / "captures"
)

captures_directory.mkdir(
    parents=True,
    exist_ok=True
)


def require_status(response, expected, description):

    print(
        description,
        "HTTP:",
        response.status_code
    )

    if response.status_code != expected:

        print("Response:", response.get_json(silent=True))

        raise RuntimeError(
            f"{description} failed. "
            f"Expected HTTP {expected}, "
            f"received {response.status_code}."
        )

    return response.get_json(silent=True)


# ==========================================
# MAIN INTEGRATION TEST
# ==========================================

try:

    with tempfile.TemporaryDirectory(
        prefix="candling_integration_",
        dir=str(captures_directory)
    ) as upload_directory:

        # Use temporary upload directory.
        candling_routes.UPLOAD_DIRECTORY = Path(
            upload_directory
        )

        # ======================================
        # CREATE TEMPORARY BATCH
        # ======================================

        print("\n========== TEMPORARY DATABASE ==========")

        with app.app_context():

            batch = IncubationBatch(
                batch_code=f"INTEGRATION-{uuid4().hex[:10]}",
                start_date=date.today(),
                status="active",
                notes="Temporary real ML integration test."
            )

            db.session.add(batch)
            db.session.flush()

            batch_id = batch.id

            for position in range(1, 31):

                db.session.add(
                    Egg(
                        batch_id=batch_id,
                        position=position,
                        egg_code=f"INTEGRATION-E{position:02d}",
                        status="incubating"
                    )
                )

            db.session.flush()

            target_egg = Egg.query.filter_by(
                batch_id=batch_id,
                position=7
            ).one()

            target_egg_id = target_egg.id

            db.session.commit()

            print("[PASS] Temporary 30-egg batch created.")
            print("Batch ID:", batch_id)
            print("Target tray position: 7")
            print("Target egg ID:", target_egg_id)

        client = app.test_client()

        # ======================================
        # RUN REAL ML INTEGRATION
        # ======================================

        print("\n========== RUNNING REAL ML INTEGRATION ==========")

        with source_image.open("rb") as image_file:

            response = client.post(
                "/api/candling/sessions",
                data={
                    "batch_id": str(batch_id),
                    "image": (
                        image_file,
                        source_image.name
                    )
                },
                content_type="multipart/form-data"
            )

        payload = require_status(
            response,
            201,
            "Candling session creation"
        )

        session = payload["session"]

        session_id = session["id"]

        detections = session["detections"]

        if not detections:
            raise RuntimeError(
                "YOLO did not detect any eggs."
            )

        print("\n========== SESSION RESULTS ==========")

        print("Session ID:", session_id)
        print("Batch:", session["batch"]["batch_code"])
        print("Status:", session["status"])
        print("Detected eggs:", session["detection_count"])
        print("Assigned eggs:", session["assigned_count"])

        for detection in detections:

            print(
                f"Detection {detection['detection_index']}: "
                f"{detection['classification']} | "
                f"Confidence: {detection['confidence']} | "
                f"Review: {detection['review_required']}"
            )

        # ======================================
        # VERIFY IMAGE RETRIEVAL
        # ======================================

        print("\n========== IMAGE RETRIEVAL ==========")

        for key in [
            "source_image_url",
            "annotated_image_url"
        ]:

            image_url = session.get(key)

            if not image_url:
                raise RuntimeError(
                    f"Missing image URL: {key}"
                )

            image_response = client.get(image_url)

            require_status(
                image_response,
                200,
                key
            )

        # ======================================
        # SELECT A LOW-CONFIDENCE DETECTION
        # ======================================

        print("\n========== SELECTING DETECTION ==========")

        reviewable = next(
            (
                item for item in detections
                if item["review_required"]
                and item["classification"] in {
                    "fertile",
                    "infertile"
                }
                and item["confidence"] is not None
            ),
            None
        )

        if reviewable is None:

            raise RuntimeError(
                "No valid low-confidence classification "
                "was detected. Check the source image and "
                "the configured confidence threshold."
            )

        detection_id = reviewable["id"]

        original_classification = (
            reviewable["classification"]
        )

        original_confidence = float(
            reviewable["confidence"]
        )

        print("Detection ID:", detection_id)
        print("Original classification:", original_classification)
        print(
            "Original confidence:",
            f"{original_confidence * 100:.2f}%"
        )

        # ======================================
        # MANUAL EGG ASSOCIATION
        # ======================================

        print("\n========== MANUAL EGG ASSOCIATION ==========")

        assignment_response = client.post(
            f"/api/candling/sessions/{session_id}/assign",
            json={
                "assignments": [
                    {
                        "detection_id": detection_id,
                        "egg_id": target_egg_id
                    }
                ]
            }
        )

        assignment_payload = require_status(
            assignment_response,
            200,
            "Manual egg association"
        )

        updated_session = assignment_payload["session"]

        assigned_detection = next(
            (
                item for item in updated_session["detections"]
                if item["id"] == detection_id
            ),
            None
        )

        if assigned_detection is None:
            raise RuntimeError(
                "Assigned detection not found in session."
            )

        assigned_egg = assigned_detection["assigned_egg"]

        if assigned_egg is None:
            raise RuntimeError(
                "Detection was not associated with an egg."
            )

        if assigned_egg["id"] != target_egg_id:
            raise AssertionError(
                "Incorrect egg association."
            )

        if assigned_egg["position"] != 7:
            raise AssertionError(
                "Incorrect tray position."
            )

        result_id = assigned_detection["candling_result_id"]

        if result_id is None:
            raise RuntimeError(
                "CandlingResult was not created."
            )

        print("[PASS] Detection assigned successfully.")
        print("Detection ID:", detection_id)
        print("Assigned Egg ID:", assigned_egg["id"])
        print("Tray Position:", assigned_egg["position"])
        print("CandlingResult ID:", result_id)
        print("Session status:", updated_session["status"])

        # ======================================
        # VERIFY PENDING REVIEW QUEUE
        # ======================================

        print("\n========== PENDING MANUAL REVIEW ==========")

        review_response = client.get(
            f"/api/candling/reviews?batch_id={batch_id}"
        )

        review_payload = require_status(
            review_response,
            200,
            "Pending review retrieval"
        )

        pending_reviews = review_payload["reviews"]

        matching_review = next(
            (
                item for item in pending_reviews
                if item["id"] == result_id
            ),
            None
        )

        if matching_review is None:
            raise AssertionError(
                "Low-confidence result was not found "
                "in the manual review queue."
            )

        if matching_review["classification"] != original_classification:
            raise AssertionError(
                "Original classification changed before review."
            )

        if not matching_review["review_required"]:
            raise AssertionError(
                "Review-required flag was not preserved."
            )

        print("[PASS] Result appears in pending review queue.")
        print("Review queue count:", review_payload["count"])
        print("Classification:", matching_review["classification"])
        print(
            "Confidence:",
            f"{matching_review['confidence'] * 100:.2f}%"
        )

        # ======================================
        # SUBMIT TEST-ONLY HUMAN REVIEW
        # ======================================

        print("\n========== SUBMITTING HUMAN REVIEW ==========")

        # Deliberately use the opposite class to verify
        # that the original ML result is not overwritten.
        reviewed_classification = (
            "infertile"
            if original_classification == "fertile"
            else "fertile"
        )

        reviewer_notes = (
            "Automated integration test only. "
            "This is not an actual egg assessment."
        )

        manual_review_response = client.patch(
            f"/api/candling/results/{result_id}/review",
            json={
                "reviewed_classification": reviewed_classification,
                "reviewer_notes": reviewer_notes
            }
        )

        manual_review_payload = require_status(
            manual_review_response,
            200,
            "Human review submission"
        )

        reviewed_result = manual_review_payload["result"]

        # ======================================
        # VERIFY ORIGINAL ML PREDICTION
        # ======================================

        print("\n========== ORIGINAL PREDICTION VERIFICATION ==========")

        if reviewed_result["classification"] != original_classification:
            raise AssertionError(
                "Original ML classification was overwritten."
            )

        if not math.isclose(
            float(reviewed_result["confidence"]),
            original_confidence,
            rel_tol=1e-7,
            abs_tol=1e-7
        ):
            raise AssertionError(
                "Original ML confidence was modified."
            )

        if reviewed_result["review_required"]:
            raise AssertionError(
                "Review-required flag was not cleared."
            )

        saved_review = reviewed_result["review"]

        if saved_review is None:
            raise AssertionError(
                "Human review record was not returned."
            )

        if (
            saved_review["reviewed_classification"]
            != reviewed_classification
        ):
            raise AssertionError(
                "Incorrect human review classification."
            )

        print("[PASS] Original ML classification preserved.")
        print("[PASS] Original ML confidence preserved.")
        print("[PASS] Review-required flag cleared.")
        print("[PASS] Human classification saved separately.")

        print("\nOriginal ML prediction:", original_classification)
        print("Original ML confidence:", f"{original_confidence * 100:.2f}%")
        print("Human review:", reviewed_classification)

        # ======================================
        # VERIFY REVIEW QUEUE REMOVAL
        # ======================================

        print("\n========== VERIFYING REVIEW QUEUE ==========")

        final_review_response = client.get(
            f"/api/candling/reviews?batch_id={batch_id}"
        )

        final_review_payload = require_status(
            final_review_response,
            200,
            "Final review queue retrieval"
        )

        remaining_ids = [
            item["id"]
            for item in final_review_payload["reviews"]
        ]

        if result_id in remaining_ids:
            raise AssertionError(
                "Reviewed result is still in the pending queue."
            )

        print("[PASS] Reviewed result removed from pending queue.")
        print(
            "Remaining pending reviews:",
            final_review_payload["count"]
        )

        # ======================================
        # DATABASE PERSISTENCE VERIFICATION
        # ======================================

        print("\n========== DATABASE PERSISTENCE ==========")

        with app.app_context():

            # Remove the current scoped session and
            # retrieve the records again from the database.
            db.session.remove()

            saved_session = db.session.get(
                CandlingSession,
                session_id
            )

            saved_detection = db.session.get(
                CandlingDetection,
                detection_id
            )

            saved_result = db.session.get(
                CandlingResult,
                result_id
            )

            saved_review_record = CandlingReview.query.filter_by(
                candling_result_id=result_id
            ).first()

            saved_egg = db.session.get(
                Egg,
                target_egg_id
            )

            assert saved_session is not None
            assert saved_detection is not None
            assert saved_result is not None
            assert saved_review_record is not None
            assert saved_egg is not None

            assert saved_detection.assigned_egg_id == target_egg_id

            assert saved_detection.candling_result_id == result_id

            assert saved_result.egg_id == target_egg_id

            assert saved_egg.position == 7

            assert (
                saved_result.classification
                == original_classification
            )

            assert math.isclose(
                float(saved_result.confidence),
                original_confidence,
                rel_tol=1e-7,
                abs_tol=1e-7
            )

            assert saved_result.review_required is False

            assert (
                saved_review_record.reviewed_classification
                == reviewed_classification
            )

            print("[PASS] Candling session persisted.")
            print("[PASS] Detection association persisted.")
            print("[PASS] Egg position persisted.")
            print("[PASS] Original ML result persisted.")
            print("[PASS] Human review persisted.")
            print("[PASS] Review status persisted.")

        # ======================================
        # FINAL SUMMARY
        # ======================================

        print("\n==========================================")
        print("REAL CANDLING WORKFLOW TEST COMPLETED")
        print("==========================================")

        print("[PASS] Real YOLOv8n inference")
        print("[PASS] Real MobileNetV2 inference")
        print("[PASS] Candling API integration")
        print("[PASS] Manual egg association")
        print("[PASS] CandlingResult creation")
        print("[PASS] Pending review retrieval")
        print("[PASS] Human review submission")
        print("[PASS] Original ML prediction preserved")
        print("[PASS] Review queue removal")
        print("[PASS] Database persistence")

        print("\nAssigned tray position: 7")
        print("Original prediction:", original_classification)
        print("Human review:", reviewed_classification)

        print("\n[PASS] COMPLETE CANDLING WORKFLOW VERIFIED.")

        print("==========================================")

finally:

    with app.app_context():
        db.session.remove()
