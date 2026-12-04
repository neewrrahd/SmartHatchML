from datetime import date

import pytest

from app import create_app
from app.config import Config
from database.database import db


# ==========================================
# TEST CONFIGURATION
# ==========================================

class TestConfig(Config):

    TESTING = True

    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SECRET_KEY = "temporary-test-key"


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


# ==========================================
# HELPER: CREATE TEST EGG
# ==========================================

def create_test_egg(client):

    response = client.post(
        "/api/batches",
        json={
            "batch_code": "STATUS-TEST",
            "egg_count": 5,
            "start_date": date.today().isoformat()
        }
    )

    assert response.status_code == 201

    batch = response.get_json()["batch"]

    return batch["eggs"][0], batch["id"]


# ==========================================
# TEST 1: UPDATE EGG STATUS
# ==========================================

@pytest.mark.parametrize(
    "new_status",
    [
        "incubating",
        "hatched",
        "removed",
        "archived"
    ]
)
def test_update_egg_status(client, new_status):

    egg, batch_id = create_test_egg(client)

    response = client.patch(
        f"/api/eggs/{egg['id']}/status",
        json={
            "status": new_status
        }
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True

    assert data["egg"]["id"] == egg["id"]

    assert data["egg"]["egg_code"] == egg["egg_code"]

    assert data["egg"]["status"] == new_status

    assert data["egg"]["batch_id"] == batch_id


# ==========================================
# TEST 2: STATUS PERSISTENCE
# ==========================================

def test_egg_status_persists_after_update(client):

    egg, batch_id = create_test_egg(client)

    update_response = client.patch(
        f"/api/eggs/{egg['id']}/status",
        json={
            "status": "hatched"
        }
    )

    assert update_response.status_code == 200

    batch_response = client.get(
        f"/api/batches/{batch_id}"
    )

    assert batch_response.status_code == 200

    updated_batch = batch_response.get_json()["batch"]

    updated_egg = next(
        item for item in updated_batch["eggs"]
        if item["id"] == egg["id"]
    )

    assert updated_egg["status"] == "hatched"

    assert updated_batch["hatched_count"] == 1

    assert updated_batch["incubating_count"] == 4


# ==========================================
# TEST 3: REJECT INVALID STATUS
# ==========================================

def test_reject_invalid_egg_status(client):

    egg, _ = create_test_egg(client)

    response = client.patch(
        f"/api/eggs/{egg['id']}/status",
        json={
            "status": "fertile"
        }
    )

    assert response.status_code == 400

    assert response.get_json()["success"] is False


# ==========================================
# TEST 4: REJECT NON-TEXT STATUS
# ==========================================

def test_reject_non_text_egg_status(client):

    egg, _ = create_test_egg(client)

    response = client.patch(
        f"/api/eggs/{egg['id']}/status",
        json={
            "status": 123
        }
    )

    assert response.status_code == 400


# ==========================================
# TEST 5: REJECT MISSING JSON BODY
# ==========================================

def test_reject_missing_json_body(client):

    response = client.patch(
        "/api/eggs/1/status",
        data="invalid request",
        content_type="text/plain"
    )

    assert response.status_code == 400


# ==========================================
# TEST 6: REJECT NONEXISTENT EGG
# ==========================================

def test_update_nonexistent_egg(client):

    response = client.patch(
        "/api/eggs/99999/status",
        json={
            "status": "hatched"
        }
    )

    assert response.status_code == 404

    assert response.get_json()["success"] is False
