from datetime import datetime, timedelta, timezone

import pytest

from app import create_app
from app.config import Config
from database.database import db
from database.models import ControllerTelemetry


class TestConfig(Config):

    TESTING = True

    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"

    SECRET_KEY = "controller-test-key"

    ESP32_API_TOKEN = "test-controller-token"

    CONTROLLER_STALE_SECONDS = 20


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

    return {
        "Authorization": "Bearer test-controller-token"
    }


def valid_payload():

    return {

        "device_id": "smarthatch-esp32-01",

        "temperature_c": 37.6,

        "humidity_percent": 60.0,

        "heater_state": "on",
        "heater_command": "on",

        "sensor_status": "ok",

        "wifi_rssi_dbm": -55,

        "uptime_ms": 123456,

        "firmware_version": "0.1.0"

    }


def test_valid_telemetry_is_saved(client, app):

    response = client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    assert response.status_code == 201

    data = response.get_json()

    assert data["success"] is True

    assert data["telemetry"]["device_id"] == (
        "smarthatch-esp32-01"
    )

    assert data["telemetry"]["temperature_c"] == 37.6

    assert data["telemetry"]["humidity_percent"] == 60.0

    assert data["telemetry"]["heater_state"] == "on"
    assert data["telemetry"]["heater_command"] == "on"

    with app.app_context():

        assert ControllerTelemetry.query.count() == 1


def test_missing_authentication_is_rejected(client):

    response = client.post(
        "/api/controller/telemetry",
        json=valid_payload()
    )

    assert response.status_code == 401


def test_invalid_token_is_rejected(client):

    response = client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers={
            "Authorization": "Bearer incorrect-token"
        }
    )

    assert response.status_code == 401


def test_unconfigured_token_rejects_telemetry(client):

    client.application.config["ESP32_API_TOKEN"] = ""

    response = client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    assert response.status_code == 503


def test_non_object_json_is_rejected(client):

    response = client.post(
        "/api/controller/telemetry",
        json=["invalid"],
        headers=auth_headers()
    )

    assert response.status_code == 400


def test_missing_device_id_is_rejected(client):

    payload = valid_payload()

    payload.pop("device_id")

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 400


def test_invalid_temperature_is_rejected(client):

    payload = valid_payload()

    payload["temperature_c"] = 200

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 400


def test_unknown_heater_state_is_accepted(client):

    payload = valid_payload()

    payload["heater_state"] = "unknown"

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 201

    assert (
        response.get_json()["telemetry"]["heater_state"]
        == "unknown"
    )


@pytest.mark.parametrize(
    "command",
    ["on", "off", "unknown"]
)
def test_heater_command_is_saved(client, command):

    payload = valid_payload()
    payload["heater_command"] = command
    payload["heater_state"] = "unknown"

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 201

    data = response.get_json()
    assert data["telemetry"]["heater_command"] == command
    assert data["telemetry"]["heater_state"] == "unknown"


def test_legacy_payload_without_heater_command_defaults_to_unknown(client):

    payload = valid_payload()
    payload.pop("heater_command")

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 201
    assert response.get_json()["telemetry"]["heater_command"] == "unknown"


@pytest.mark.parametrize(
    "command",
    ["invalid", "", None, 1, True, []]
)
def test_invalid_heater_command_is_rejected(client, command):

    payload = valid_payload()
    payload["heater_command"] = command

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 400
    assert response.get_json()["success"] is False

def test_sensor_error_accepts_unknown_heater_state(client):

    payload = valid_payload()

    payload["sensor_status"] = "error"
    payload["temperature_c"] = None
    payload["humidity_percent"] = None
    payload["heater_state"] = "unknown"

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 201

    assert (
        response.get_json()["telemetry"]["heater_state"]
        == "unknown"
    )


def test_disconnected_sensor_can_report_heater_off(client):

    payload = valid_payload()

    payload["sensor_status"] = "not_connected"
    payload["temperature_c"] = None
    payload["humidity_percent"] = None
    payload["heater_state"] = "off"

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 201


def test_latest_returns_null_without_telemetry(client):

    response = client.get(
        "/api/controller/latest"
    )

    assert response.status_code == 200

    assert response.get_json()["telemetry"] is None


def test_status_reports_not_connected_without_telemetry(client):

    response = client.get(
        "/api/controller/status"
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["controller_status"] == "not_connected"


def test_status_reports_connected_controller(client):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    response = client.get(
        "/api/controller/status"
    )

    data = response.get_json()

    assert response.status_code == 200

    assert data["controller_status"] == "connected"

    assert data["sensor_status"] == "ok"


def test_status_reports_stale_controller(client, app):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    with app.app_context():

        telemetry = ControllerTelemetry.query.first()

        telemetry.received_at = (
            datetime.now(timezone.utc)
            - timedelta(seconds=60)
        )

        db.session.commit()

    response = client.get(
        "/api/controller/status"
    )

    assert response.status_code == 200

    assert response.get_json()["controller_status"] == "stale"


def test_latest_returns_saved_telemetry(client):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    response = client.get(
        "/api/controller/latest"
    )

    data = response.get_json()

    assert response.status_code == 200

    assert data["telemetry"]["temperature_c"] == 37.6

    assert data["telemetry"]["heater_state"] == "on"
    assert data["telemetry"]["heater_command"] == "on"


def test_controller_history_returns_records_in_chronological_order(
    client,
    app
):
    first_response = client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    second_response = client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    with app.app_context():
        records = (
            ControllerTelemetry.query
            .order_by(ControllerTelemetry.id.asc())
            .all()
        )

        now = datetime.now(timezone.utc)
        records[0].received_at = now - timedelta(minutes=2)
        records[1].received_at = now - timedelta(minutes=1)
        db.session.commit()

    response = client.get("/api/controller/history?limit=2")

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True
    assert data["count"] == 2
    assert [item["id"] for item in data["readings"]] == [1, 2]
    assert data["readings"][0]["temperature_c"] == 37.6
    assert data["readings"][1]["humidity_percent"] == 60.0


def test_controller_history_returns_empty_list_when_no_records_exist(client):
    response = client.get("/api/controller/history")

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True
    assert data["count"] == 0
    assert data["readings"] == []


@pytest.mark.parametrize(
    "limit",
    ["abc", "0", "-1", "501"]
)
def test_controller_history_rejects_invalid_limit(client, limit):
    response = client.get(
        f"/api/controller/history?limit={limit}"
    )

    assert response.status_code == 400
    assert response.get_json()["success"] is False
