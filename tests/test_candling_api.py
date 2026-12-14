
from datetime import date
from io import BytesIO
import json

import pytest
from PIL import Image

from app import create_app
from app.config import Config

from database.database import db
from database.models import (
    Egg,
    CandlingResult,
    CandlingSession,
    CandlingReview
)


# ==========================================
# TEST CONFIGURATION
# ==========================================

class TestConfig(Config):

    TESTING = True

    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SECRET_KEY = "temporary-test-key"

    CANDLING_CONFIDENCE_THRESHOLD = 0.80


# ==========================================
# FIXTURES
# ==========================================

@pytest.fixture
def app():

    application = create_app(TestConfig)

    with application.app_context():

        db.drop_all()
        db.create_all()

        yield application

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):

    return app.test_client()


@pytest.fixture
def project_root(monkeypatch, tmp_path):

    import app.routes.candling as candling_routes
    import app.services.candling_service as candling_service

    root = tmp_path / "SmartHatchML"

    root.mkdir()

    monkeypatch.setattr(
        candling_routes,
        "PROJECT_ROOT",
        root
    )

    monkeypatch.setattr(
        candling_routes,
        "UPLOAD_DIRECTORY",
        root / "data" / "captures" / "candling_uploads"
    )

    monkeypatch.setattr(
        candling_service,
        "PROJECT_ROOT",
        root
    )

    return root


@pytest.fixture
def mock_pipeline(monkeypatch, project_root):

    import app.services.candling_service as candling_service

    def install(egg_results):

        output_directory = (
            project_root /
            "data" /
            "processed" /
            "test_pipeline"
        )

        crops_directory = output_directory / "crops"

        annotated_directory = output_directory / "annotated"

        crops_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        annotated_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        # Generate test crop images.
        normalized_results = []

        for index, original in enumerate(
            egg_results,
            start=1
        ):

            item = dict(original)

            crop_path = (
                crops_directory /
                f"egg_{index:02d}.jpg"
            )

            Image.new(
                "RGB",
                (200, 200),
                (220, 220, 220)
            ).save(crop_path, format="JPEG")

            item["crop_path"] = str(crop_path)

            normalized_results.append(item)

        # Generate annotated image.
        annotated_path = (
            annotated_directory /
            "test_classified.jpg"
        )

        Image.new(
            "RGB",
            (640, 480),
            (100, 100, 100)
        ).save(annotated_path, format="JPEG")

        # Generate JSON output.
        results_path = output_directory / "results.json"

        results_path.write_text(
            json.dumps({
                "eggs": normalized_results
            }),
            encoding="utf-8"
        )

        pipeline_data = {
            "eggs": normalized_results,

            "output_files": {
                "annotated_image": str(annotated_path),
                "results_json": str(results_path)
            }
        }

        def fake_pipeline(image_path):
            return pipeline_data

        monkeypatch.setattr(
            candling_service,
            "run_pipeline",
            fake_pipeline
        )

        return pipeline_data

    return install


# ==========================================
# HELPER: CREATE TEST BATCH
# ==========================================

def create_test_batch(
    client,
    batch_code="CANDLING-TEST",
    egg_count=30
):

    response = client.post(
        "/api/batches",
        json={
            "batch_code": batch_code,
            "egg_count": egg_count,
            "start_date": date.today().isoformat()
        }
    )

    assert response.status_code == 201

    return response.get_json()["batch"]


# ==========================================
# HELPER: GENERATE TEST IMAGE
# ==========================================

def create_test_image():

    image_buffer = BytesIO()

    Image.new(
        "RGB",
        (640, 480),
        (240, 240, 240)
    ).save(
        image_buffer,
        format="JPEG"
    )

    image_buffer.seek(0)

    return image_buffer


# ==========================================
# HELPER: UPLOAD CANDLING IMAGE
# ==========================================

def upload_candling_image(
    client,
    batch_id,
    filename="candling_test.jpg"
):

    return client.post(
        "/api/candling/sessions",
        data={
            "batch_id": str(batch_id),
            "image": (
                create_test_image(),
                filename
            )
        },
        content_type="multipart/form-data"
    )


# ==========================================
# HELPER: SAMPLE ML DETECTIONS
# ==========================================

def sample_detections():

    return [
        {
            "egg_detection_id": 1,

            "bbox": [100, 100, 300, 300],

            "yolo_confidence": 0.97,

            "class": "Fertile",

            "confidence": 0.94,

            "error": None
        },

        {
            "egg_detection_id": 2,

            "bbox": [350, 100, 550, 300],

            "yolo_confidence": 0.91,

            "class": "Infertile",

            "confidence": 0.65,

            "error": None
        }
    ]


# ==========================================
# HELPER: CREATE CANDLING SESSION
# ==========================================

def create_test_session(
    client,
    batch_id,
    mock_pipeline,
    detections=None
):

    mock_pipeline(
        detections if detections is not None
        else sample_detections()
    )

    response = upload_candling_image(
        client,
        batch_id
    )

    assert response.status_code == 201

    return response.get_json()["session"]


# ==========================================
# TEST 1: CREATE CANDLING SESSION
# ==========================================

def test_create_candling_session(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    assert session["batch"]["id"] == batch["id"]

    assert session["detection_count"] == 2

    assert session["assigned_count"] == 0

    assert session["status"] == "pending_assignment"

    assert len(session["detections"]) == 2

    assert session["detections"][0]["classification"] == "fertile"

    assert session["detections"][1]["classification"] == "infertile"

    assert session["detections"][0]["review_required"] is False

    assert session["detections"][1]["review_required"] is True

    assert session["detections"][0]["assigned_egg"] is None


# ==========================================
# TEST 2: ZERO-DETECTION SESSION
# ==========================================

def test_zero_detections_creates_no_detections_session(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    mock_pipeline([])

    response = upload_candling_image(
        client,
        batch["id"]
    )

    assert response.status_code == 201

    response_data = response.get_json()
    session = response_data["session"]

    assert "no eggs were detected" in response_data["message"].lower()
    assert session["detection_count"] == 0
    assert session["assigned_count"] == 0
    assert session["detections"] == []
    assert session["status"] == "no_detections"

    assert session["source_image_url"].endswith(
        f"/sessions/{session['id']}/images/source"
    )

    assert session["annotated_image_url"].endswith(
        f"/sessions/{session['id']}/images/annotated"
    )


# ==========================================
# TEST 3: NO-DETECTION SESSION CANNOT BE ASSIGNED
# ==========================================

def test_no_detections_session_rejects_egg_assignment(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline,
        detections=[]
    )

    response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": 999,
                    "egg_id": batch["eggs"][0]["id"]
                }
            ]
        }
    )

    assert response.status_code == 400

    data = response.get_json()

    assert data["success"] is False
    assert "no detected eggs" in data["error"].lower()

    session_response = client.get(
        f"/api/candling/sessions/{session['id']}"
    )

    assert session_response.status_code == 200
    assert (
        session_response.get_json()["session"]["status"]
        == "no_detections"
    )


# ==========================================
# TEST 4: REJECT MISSING BATCH ID
# ==========================================

def test_reject_missing_batch_id(client):

    response = client.post(
        "/api/candling/sessions",
        data={
            "image": (
                create_test_image(),
                "candling.jpg"
            )
        },
        content_type="multipart/form-data"
    )

    assert response.status_code == 400

    assert response.get_json()["success"] is False


# ==========================================
# TEST 5: REJECT UNSUPPORTED FILE
# ==========================================

def test_reject_unsupported_image_extension(client):

    batch = create_test_batch(client)

    response = client.post(
        "/api/candling/sessions",
        data={
            "batch_id": str(batch["id"]),
            "image": (
                BytesIO(b"test"),
                "candling.gif"
            )
        },
        content_type="multipart/form-data"
    )

    assert response.status_code == 400


# ==========================================
# TEST 6: REJECT INVALID IMAGE CONTENT
# ==========================================

def test_reject_invalid_image_content(client):

    batch = create_test_batch(client)

    response = client.post(
        "/api/candling/sessions",
        data={
            "batch_id": str(batch["id"]),
            "image": (
                BytesIO(b"this is not an image"),
                "invalid.jpg"
            )
        },
        content_type="multipart/form-data"
    )

    assert response.status_code == 400

    assert response.get_json()["success"] is False


# ==========================================
# TEST 7: RETRIEVE CANDLING SESSION
# ==========================================

def test_get_candling_session(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    response = client.get(
        f"/api/candling/sessions/{session['id']}"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True

    assert data["session"]["id"] == session["id"]

    assert data["session"]["detection_count"] == 2


# ==========================================
# TEST 8: LIST CANDLING SESSIONS
# ==========================================

def test_list_candling_sessions(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    response = client.get(
        f"/api/candling/sessions?batch_id={batch['id']}"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True

    assert data["count"] == 1

    assert len(data["sessions"]) == 1


# ==========================================
# TEST 9: MANUAL EGG ASSOCIATION
# ==========================================

def test_manual_egg_association(
    client,
    app,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    detections = session["detections"]

    eggs_by_position = {
        egg["position"]: egg
        for egg in batch["eggs"]
    }

    # Deliberately map detections to different
    # tray positions to verify manual association.

    response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": detections[0]["id"],
                    "egg_id": eggs_by_position[7]["id"]
                },
                {
                    "detection_id": detections[1]["id"],
                    "egg_id": eggs_by_position[3]["id"]
                }
            ]
        }
    )

    assert response.status_code == 200

    updated = response.get_json()["session"]

    assert updated["status"] == "assigned"

    assert updated["assigned_count"] == 2

    assigned_by_index = {
        item["detection_index"]: item["assigned_egg"]["position"]
        for item in updated["detections"]
    }

    assert assigned_by_index == {
        1: 7,
        2: 3
    }

    with app.app_context():

        results = CandlingResult.query.all()

        assert len(results) == 2

        saved_eggs = {
            result.egg.position: result.classification
            for result in results
        }

        assert saved_eggs[7] == "fertile"

        assert saved_eggs[3] == "infertile"


# ==========================================
# TEST 10: PARTIAL EGG ASSOCIATION
# ==========================================

def test_partial_egg_association(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    first_detection = session["detections"][0]

    first_egg = batch["eggs"][0]

    response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": first_detection["id"],
                    "egg_id": first_egg["id"]
                }
            ]
        }
    )

    assert response.status_code == 200

    updated = response.get_json()["session"]

    assert updated["status"] == "partially_assigned"

    assert updated["assigned_count"] == 1


# ==========================================
# TEST 11: REJECT DUPLICATE EGG ASSIGNMENT
# ==========================================

def test_reject_duplicate_egg_in_assignment_request(
    client,
    app,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    detections = session["detections"]

    same_egg_id = batch["eggs"][0]["id"]

    response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": detections[0]["id"],
                    "egg_id": same_egg_id
                },
                {
                    "detection_id": detections[1]["id"],
                    "egg_id": same_egg_id
                }
            ]
        }
    )

    assert response.status_code == 400

    with app.app_context():

        assert CandlingResult.query.count() == 0


# ==========================================
# TEST 12: REJECT ALREADY ASSIGNED EGG
# ==========================================

def test_reject_egg_already_assigned_in_session(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    detections = session["detections"]

    egg_id = batch["eggs"][0]["id"]

    first_response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": detections[0]["id"],
                    "egg_id": egg_id
                }
            ]
        }
    )

    assert first_response.status_code == 200

    second_response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": detections[1]["id"],
                    "egg_id": egg_id
                }
            ]
        }
    )

    assert second_response.status_code == 400


# ==========================================
# TEST 13: REJECT CROSS-BATCH ASSOCIATION
# ==========================================

def test_reject_egg_from_another_batch(
    client,
    mock_pipeline
):

    first_batch = create_test_batch(
        client,
        "CANDLING-BATCH-01"
    )

    second_batch = create_test_batch(
        client,
        "CANDLING-BATCH-02"
    )

    session = create_test_session(
        client,
        first_batch["id"],
        mock_pipeline
    )

    response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": session["detections"][0]["id"],
                    "egg_id": second_batch["eggs"][0]["id"]
                }
            ]
        }
    )

    assert response.status_code == 400


# ==========================================
# TEST 14: REJECT NON-INCUBATING EGG
# ==========================================

def test_reject_non_incubating_egg(
    client,
    app,
    mock_pipeline
):

    batch = create_test_batch(client)

    egg_id = batch["eggs"][0]["id"]

    with app.app_context():

        egg = db.session.get(Egg, egg_id)

        egg.status = "hatched"

        db.session.commit()

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": session["detections"][0]["id"],
                    "egg_id": egg_id
                }
            ]
        }
    )

    assert response.status_code == 400


# ==========================================
# TEST 15: LOW-CONFIDENCE MANUAL REVIEW
# ==========================================

def test_pending_reviews_only_returns_low_confidence_results(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    detections = session["detections"]

    eggs = batch["eggs"]

    response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": detections[0]["id"],
                    "egg_id": eggs[0]["id"]
                },
                {
                    "detection_id": detections[1]["id"],
                    "egg_id": eggs[1]["id"]
                }
            ]
        }
    )

    assert response.status_code == 200

    review_response = client.get(
        f"/api/candling/reviews?batch_id={batch['id']}"
    )

    assert review_response.status_code == 200

    data = review_response.get_json()

    assert data["success"] is True

    assert data["count"] == 1

    assert data["reviews"][0]["classification"] == "infertile"

    assert data["reviews"][0]["review_required"] is True


# ==========================================
# TEST 16: HUMAN REVIEW PRESERVES ML RESULT
# ==========================================

def test_manual_review_preserves_original_prediction(
    client,
    app,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    detection = session["detections"][1]

    egg = batch["eggs"][0]

    assignment_response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": detection["id"],
                    "egg_id": egg["id"]
                }
            ]
        }
    )

    assert assignment_response.status_code == 200

    result_id = (
        assignment_response.get_json()["session"]
        ["detections"][1]["candling_result_id"]
    )

    review_response = client.patch(
        f"/api/candling/results/{result_id}/review",
        json={
            "reviewed_classification": "fertile",
            "reviewer_notes": "Manual verification for testing."
        }
    )

    assert review_response.status_code == 200

    result_data = review_response.get_json()["result"]

    # Original ML prediction remains unchanged.
    assert result_data["classification"] == "infertile"

    assert result_data["confidence"] == pytest.approx(0.65)

    # Human review is stored separately.
    assert result_data["review"]["reviewed_classification"] == "fertile"

    assert result_data["review"]["reviewer_notes"] == (
        "Manual verification for testing."
    )

    assert result_data["review_required"] is False

    assert result_data["detection"]["id"] == detection["id"]

    assert result_data["detection"]["crop_url"] == (
        f"/api/candling/detections/{detection['id']}/crop"
    )

    with app.app_context():

        saved_result = db.session.get(
            CandlingResult,
            result_id
        )

        assert saved_result.classification == "infertile"

        assert saved_result.review_required is False

        assert saved_result.review.reviewed_classification == "fertile"

        assert CandlingReview.query.count() == 1


# ==========================================
# TEST 17: REJECT INVALID REVIEW CLASSIFICATION
# ==========================================

def test_reject_invalid_review_classification(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    assignment_response = client.post(
        f"/api/candling/sessions/{session['id']}/assign",
        json={
            "assignments": [
                {
                    "detection_id": session["detections"][1]["id"],
                    "egg_id": batch["eggs"][0]["id"]
                }
            ]
        }
    )

    assert assignment_response.status_code == 200

    result_id = (
        assignment_response.get_json()["session"]
        ["detections"][1]["candling_result_id"]
    )

    response = client.patch(
        f"/api/candling/results/{result_id}/review",
        json={
            "reviewed_classification": "uncertain"
        }
    )

    assert response.status_code == 400


# ==========================================
# TEST 18: RETRIEVE CANDLING IMAGES
# ==========================================

def test_retrieve_candling_images(
    client,
    mock_pipeline
):

    batch = create_test_batch(client)

    session = create_test_session(
        client,
        batch["id"],
        mock_pipeline
    )

    # Original image.
    source_response = client.get(
        f"/api/candling/sessions/{session['id']}/images/source"
    )

    assert source_response.status_code == 200

    # Annotated image.
    annotated_response = client.get(
        f"/api/candling/sessions/{session['id']}/images/annotated"
    )

    assert annotated_response.status_code == 200

    # Individual egg crop.
    crop_url = session["detections"][0]["crop_url"]

    crop_response = client.get(crop_url)

    assert crop_response.status_code == 200


# ==========================================
# TEST 19: PIPELINE FAILURE
# ==========================================

def test_pipeline_failure_marks_session_failed(
    client,
    monkeypatch,
    project_root
):

    import app.services.candling_service as candling_service

    batch = create_test_batch(client)

    def failing_pipeline(image_path):

        raise RuntimeError(
            "Simulated ML inference failure."
        )

    monkeypatch.setattr(
        candling_service,
        "run_pipeline",
        failing_pipeline
    )

    response = upload_candling_image(
        client,
        batch["id"]
    )

    assert response.status_code == 500

    sessions_response = client.get(
        f"/api/candling/sessions?batch_id={batch['id']}"
    )

    assert sessions_response.status_code == 200

    sessions = sessions_response.get_json()["sessions"]

    assert len(sessions) == 1

    assert sessions[0]["status"] == "failed"
