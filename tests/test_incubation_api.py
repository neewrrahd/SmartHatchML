
from datetime import date, timedelta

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
# TEST 1: CREATE 30-EGG BATCH
# ==========================================

def test_create_30_egg_batch(client):

    response = client.post(
        "/api/batches",
        json={
            "batch_code": "TEST-30",
            "egg_count": 30,
            "start_date": date.today().isoformat()
        }
    )

    assert response.status_code == 201

    batch = response.get_json()["batch"]

    assert batch["egg_count"] == 30

    assert len(batch["eggs"]) == 30

    assert batch["incubation_day"] == 1

    assert [
        egg["position"]
        for egg in batch["eggs"]
    ] == list(range(1, 31))


# ==========================================
# TEST 2: RETRIEVE ALL BATCHES
# ==========================================

def test_get_all_batches(client):

    client.post(
        "/api/batches",
        json={
            "batch_code": "TEST-01",
            "egg_count": 10,
            "start_date": date.today().isoformat()
        }
    )

    response = client.get("/api/batches")

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True

    assert data["count"] == 1

    assert len(data["batches"]) == 1


# ==========================================
# TEST 3: RETRIEVE INDIVIDUAL BATCH
# ==========================================

def test_get_individual_batch(client):

    response = client.post(
        "/api/batches",
        json={
            "batch_code": "TEST-02",
            "egg_count": 15,
            "start_date": date.today().isoformat()
        }
    )

    batch_id = response.get_json()["batch"]["id"]

    response = client.get(
        f"/api/batches/{batch_id}"
    )

    assert response.status_code == 200

    batch = response.get_json()["batch"]

    assert batch["id"] == batch_id

    assert batch["egg_count"] == 15

    assert len(batch["eggs"]) == 15


# ==========================================
# TEST 4: REJECT MORE THAN 30 EGGS
# ==========================================

def test_reject_more_than_30_eggs(client):

    response = client.post(
        "/api/batches",
        json={
            "batch_code": "TEST-31",
            "egg_count": 31,
            "start_date": date.today().isoformat()
        }
    )

    assert response.status_code == 400


# ==========================================
# TEST 5: REJECT DUPLICATE BATCH CODE
# ==========================================

def test_reject_duplicate_batch_code(client):

    payload = {
        "batch_code": "DUPLICATE-01",
        "egg_count": 10,
        "start_date": date.today().isoformat()
    }

    first = client.post(
        "/api/batches",
        json=payload
    )

    second = client.post(
        "/api/batches",
        json=payload
    )

    assert first.status_code == 201

    assert second.status_code == 400


# ==========================================
# TEST 6: PREVIOUSLY INCUBATED BATCH
# ==========================================

def test_previously_incubated_batch(client):

    today = date.today()

    response = client.post(
        "/api/batches",
        json={
            "batch_code": "PAST-INCUBATION",
            "egg_count": 2,
            "completed_days": 6
        }
    )

    assert response.status_code == 201

    batch = response.get_json()["batch"]

    assert batch["incubation_day"] == 7

    assert batch["start_date"] == (
        today - timedelta(days=6)
    ).isoformat()


# ==========================================
# TEST 7: INVALID START DATE
# ==========================================

def test_reject_invalid_start_date(client):

    response = client.post(
        "/api/batches",
        json={
            "batch_code": "INVALID-DATE",
            "egg_count": 5,
            "start_date": "not-a-valid-date"
        }
    )

    assert response.status_code == 400


# ==========================================
# TEST 8: NONEXISTENT BATCH
# ==========================================

def test_get_nonexistent_batch(client):

    response = client.get("/api/batches/99999")

    assert response.status_code == 404
