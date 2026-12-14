import pytest

from app import create_app
from app.config import Config
from database.database import db
from app.services.controller_service import request_candling_heater_inhibit


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "candling-interlock-test-key"
    ESP32_API_TOKEN = "test-controller-token"
    ESP32_DEVICE_ID = "SMARTHATCH_ESP32_001"
    CONTROLLER_STALE_SECONDS = 20
    CANDLING_LED_ENABLED = False
    CANDLING_INTERLOCK_LEASE_SECONDS = 90
    CANDLING_INTERLOCK_ACK_TIMEOUT_SECONDS = 0.1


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


def auth_headers():
    return {"Authorization": "Bearer test-controller-token"}


def post_interlock_ack(client, request_id, inhibit, output_off=True):
    return client.post(
        "/api/controller/candling/ack",
        json={
            "device_id": "SMARTHATCH_ESP32_001",
            "request_id": request_id,
            "inhibit": inhibit,
            "heater_output_command_off": output_off,
        },
        headers=auth_headers(),
    )


def test_command_poll_includes_default_candling_interlock(client):
    response = client.get(
        "/api/controller/command",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["candling_interlock"]["request_id"] is None
    assert data["candling_interlock"]["inhibit"] is False
    assert data["candling_interlock"]["acknowledged"] is False


def test_active_inhibit_requires_output_off_acknowledgement(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit(lease_seconds=90)
        request_id = state.request_id

    rejected = post_interlock_ack(
        client,
        request_id,
        inhibit=True,
        output_off=False,
    )
    assert rejected.status_code == 409

    accepted = post_interlock_ack(
        client,
        request_id,
        inhibit=True,
        output_off=True,
    )
    assert accepted.status_code == 200
    assert accepted.get_json()["candling_interlock"]["acknowledged"] is True


def test_stale_candling_request_acknowledgement_is_rejected(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit(lease_seconds=90)
        request_id = state.request_id

    response = post_interlock_ack(
        client,
        "0" * 32,
        inhibit=True,
        output_off=True,
    )
    assert response.status_code == 409


def test_release_acknowledgement_is_recorded(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit(lease_seconds=90)
        request_id = state.request_id

    active_ack = post_interlock_ack(
        client,
        request_id,
        inhibit=True,
        output_off=True,
    )
    assert active_ack.status_code == 200

    from app.services.controller_service import release_candling_heater_inhibit

    with app.app_context():
        assert release_candling_heater_inhibit(request_id) is True

    release_ack = post_interlock_ack(
        client,
        request_id,
        inhibit=False,
        output_off=False,
    )
    assert release_ack.status_code == 200
    assert release_ack.get_json()["candling_interlock"]["inhibit"] is False
    assert release_ack.get_json()["candling_interlock"]["acknowledged"] is True


def test_candling_ack_requires_authentication(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit(lease_seconds=90)
        request_id = state.request_id

    response = client.post(
        "/api/controller/candling/ack",
        json={
            "device_id": "SMARTHATCH_ESP32_001",
            "request_id": request_id,
            "inhibit": True,
            "heater_output_command_off": True,
        },
    )
    assert response.status_code == 401


def test_candling_ack_rejects_unexpected_device(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit(lease_seconds=90)
        request_id = state.request_id

    response = client.post(
        "/api/controller/candling/ack",
        json={
            "device_id": "OTHER_DEVICE",
            "request_id": request_id,
            "inhibit": True,
            "heater_output_command_off": True,
        },
        headers=auth_headers(),
    )
    assert response.status_code == 403
