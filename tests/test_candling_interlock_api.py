import pytest

from app import create_app
from app.config import Config
from database.database import db
from database.models import CandlingInterlockState
from app.services.controller_service import request_candling_heater_inhibit


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "candling-interlock-test-key"
    ESP32_API_TOKEN = "test-controller-token"
    ESP32_DEVICE_ID = "SMARTHATCH_ESP32_001"
    CONTROLLER_STALE_SECONDS = 20
    CANDLING_LED_ENABLED = False
    CANDLING_INTERLOCK_ACK_TIMEOUT_SECONDS = 0.1
    CANDLING_REQUIRED_FIRMWARE_VERSION = "0.9.1-dev"


@pytest.fixture
def app():
    application = create_app(TestConfig)
    with application.app_context():
        db.drop_all()
        db.create_all()
        db.session.add(CandlingInterlockState(
            id=1,
            request_id="f" * 32,
            revision=1,
            requested_inhibit=False,
        ))
        db.session.commit()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def auth_headers():
    return {"Authorization": "Bearer test-controller-token"}


def post_interlock_ack(client, request_id, revision, inhibit, output_off=True):
    return client.post(
        "/api/controller/candling/ack",
        json={
            "device_id": "SMARTHATCH_ESP32_001",
            "request_id": request_id,
            "revision": revision,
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
    interlock = data["candling_interlock"]
    assert interlock["protocol_version"] == 2
    assert len(interlock["request_id"]) == 32
    assert interlock["revision"] == 1
    assert interlock["inhibit"] is False
    assert interlock["lease_ms"] == 0
    assert interlock["acknowledged"] is False


def test_active_inhibit_requires_output_off_acknowledgement(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit()
        request_id = state.request_id
        active_revision = state.revision

    rejected = post_interlock_ack(
        client,
        request_id,
        active_revision,
        inhibit=True,
        output_off=False,
    )
    assert rejected.status_code == 409

    accepted = post_interlock_ack(
        client,
        request_id,
        active_revision,
        inhibit=True,
        output_off=True,
    )
    assert accepted.status_code == 200
    assert accepted.get_json()["candling_interlock"]["acknowledged"] is True


def test_stale_candling_request_acknowledgement_is_rejected(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit()
        request_id = state.request_id
        active_revision = state.revision

    response = post_interlock_ack(
        client,
        "0" * 32,
        active_revision,
        inhibit=True,
        output_off=True,
    )
    assert response.status_code == 409


def test_release_acknowledgement_is_recorded(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit()
        request_id = state.request_id
        active_revision = state.revision

    active_ack = post_interlock_ack(
        client,
        request_id,
        active_revision,
        inhibit=True,
        output_off=True,
    )
    assert active_ack.status_code == 200

    from app.services.controller_service import release_candling_heater_inhibit

    with app.app_context():
        release_state = release_candling_heater_inhibit(
            request_id,
            led_off_command_confirmed=True,
        )
        assert release_state is not False
        release_revision = release_state.revision
        assert release_revision == active_revision + 1

    release_ack_without_output_off = post_interlock_ack(
        client,
        request_id,
        release_revision,
        inhibit=False,
        output_off=False,
    )
    assert release_ack_without_output_off.status_code == 409
    assert release_ack_without_output_off.get_json()["acknowledged"] is False

    release_ack = post_interlock_ack(
        client,
        request_id,
        release_revision,
        inhibit=False,
        output_off=True,
    )
    assert release_ack.status_code == 200
    assert release_ack.get_json()["candling_interlock"]["inhibit"] is False
    assert release_ack.get_json()["candling_interlock"]["acknowledged"] is True


def test_candling_ack_requires_authentication(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit()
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
        state = request_candling_heater_inhibit()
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



def test_active_inhibit_is_latched_even_after_legacy_expiry_timestamp(client, app):
    from datetime import datetime, timedelta, timezone
    from database.models import CandlingInterlockState
    from app.services.controller_service import serialize_candling_interlock_state

    with app.app_context():
        state = CandlingInterlockState.query.filter_by(id=1).one()
        state.request_id = "a" * 32
        state.revision = 7
        state.requested_inhibit = True
        state.requested_until = (
            datetime.now(timezone.utc) - timedelta(hours=1)
        )
        db.session.commit()

        serialized = serialize_candling_interlock_state(state)

        assert serialized["inhibit"] is True
        assert serialized["revision"] == 7


def test_release_requires_explicit_led_off_confirmation(app):
    from app.services.controller_service import (
        release_candling_heater_inhibit,
    )

    with app.app_context():
        state = request_candling_heater_inhibit()

        with pytest.raises(ValueError, match="confirmed OFF"):
            release_candling_heater_inhibit(state.request_id)

        db.session.refresh(state)
        assert state.requested_inhibit is True


def test_new_capture_request_is_rejected_while_interlock_is_latched(app):
    from app.services.controller_service import (
        CandlingInterlockBusyError,
        request_candling_heater_inhibit,
    )

    with app.app_context():
        request_candling_heater_inhibit()

        with pytest.raises(CandlingInterlockBusyError):
            request_candling_heater_inhibit()


def test_stale_revision_acknowledgement_is_rejected(client, app):
    with app.app_context():
        state = request_candling_heater_inhibit()
        request_id = state.request_id
        current_revision = state.revision

    response = post_interlock_ack(
        client,
        request_id,
        current_revision - 1,
        inhibit=True,
        output_off=True,
    )
    assert response.status_code == 409



def test_missing_interlock_state_defaults_to_fail_closed(client, app):
    from database.models import CandlingInterlockState

    with app.app_context():
        CandlingInterlockState.query.filter_by(id=1).delete()
        db.session.commit()

    response = client.get(
        "/api/controller/command",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    interlock = response.get_json()["candling_interlock"]
    assert interlock["protocol_version"] == 2
    assert len(interlock["request_id"]) == 32
    assert interlock["inhibit"] is True
    assert interlock["acknowledged"] is False

def test_release_state_is_not_serialized_as_acknowledged_without_output_off(app):
    from app.services.controller_service import serialize_candling_interlock_state

    with app.app_context():
        state = CandlingInterlockState.query.filter_by(id=1).one()
        state.request_id = "f" * 32
        state.revision = 4
        state.requested_inhibit = False
        state.acknowledged_request_id = state.request_id
        state.acknowledged_revision = state.revision
        state.acknowledged_inhibit = False
        state.acknowledged_device_id = "SMARTHATCH_ESP32_001"
        state.heater_output_command_off = False
        db.session.commit()

        serialized = serialize_candling_interlock_state(state)

        assert serialized["acknowledged"] is False
