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


# ==========================================
# DASHBOARD HEATER CONTROL
# ==========================================

def test_control_endpoint_returns_safe_automatic_default(client):

    response = client.get("/api/controller/control")

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True
    assert data["control"]["mode"] == "automatic"
    assert data["control"]["manual_command"] == "off"
    assert data["control"]["version"] == 1
    assert data["control"]["delivery_status"] == "pending"
    assert data["controller_status"] == "not_connected"


def test_telemetry_response_includes_current_control_command(client):

    response = client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    assert response.status_code == 201

    command = response.get_json()["command"]

    assert command["mode"] == "automatic"
    assert command["manual_command"] == "off"
    assert command["version"] == 1


def test_dashboard_control_rejects_commands_when_controller_is_offline(client):

    response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "on"
        }
    )

    assert response.status_code == 409
    assert response.get_json()["success"] is False


def test_dashboard_can_request_manual_on_when_controller_is_healthy(client):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "on"
        }
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["success"] is True
    assert data["control"]["mode"] == "manual"
    assert data["control"]["manual_command"] == "on"
    assert data["control"]["version"] == 2
    assert data["control"]["delivery_status"] == "pending"


def test_manual_on_is_rejected_when_sensor_is_unhealthy(client):

    payload = valid_payload()
    payload["sensor_status"] = "error"
    payload["temperature_c"] = None
    payload["humidity_percent"] = None
    payload["heater_state"] = "unknown"

    client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "on"
        }
    )

    assert response.status_code == 409
    assert "SHT45" in response.get_json()["message"]


def test_manual_off_is_allowed_when_sensor_is_unhealthy(client):

    payload = valid_payload()
    payload["sensor_status"] = "error"
    payload["temperature_c"] = None
    payload["humidity_percent"] = None
    payload["heater_state"] = "unknown"

    client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "off"
        }
    )

    assert response.status_code == 200
    assert response.get_json()["control"]["manual_command"] == "off"


def test_esp32_telemetry_acknowledges_matching_control_version(client):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    command_response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "on"
        }
    )

    version = command_response.get_json()["control"]["version"]

    payload = valid_payload()
    payload.update({
        "control_version": version,
        "control_mode": "manual",
        "manual_command": "on",
        "target_temperature_c": 37.5,
        "heater_command": "on",
        "heater_state": "unknown",
    })

    telemetry_response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert telemetry_response.status_code == 201

    control_response = client.get("/api/controller/control")
    control = control_response.get_json()["control"]

    assert control["acknowledged"] is True
    assert control["delivery_status"] == "applied"
    assert control["acknowledged_version"] == version
    assert control["acknowledged_device_id"] == payload["device_id"]


def test_stale_control_version_does_not_acknowledge_latest_command(client):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "on"
        }
    )

    payload = valid_payload()
    payload.update({
        "control_version": 1,
        "control_mode": "automatic",
        "manual_command": "off",
        "target_temperature_c": 37.5,
    })

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 201

    control = client.get(
        "/api/controller/control"
    ).get_json()["control"]

    assert control["acknowledged"] is False
    assert control["delivery_status"] == "pending"


@pytest.mark.parametrize(
    "payload",
    [
        {"mode": "invalid", "manual_command": "off"},
        {"mode": "manual", "manual_command": "invalid"},
        {"mode": "manual"},
        [],
        None,
    ]
)
def test_dashboard_control_rejects_invalid_payload(client, payload):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    response = client.post(
        "/api/controller/control",
        json=payload
    )

    assert response.status_code == 400
    assert response.get_json()["success"] is False


def test_switching_to_automatic_clears_manual_on_request(client):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "on"
        }
    )

    response = client.post(
        "/api/controller/control",
        json={
            "mode": "automatic",
            "manual_command": "on"
        }
    )

    assert response.status_code == 200

    control = response.get_json()["control"]

    assert control["mode"] == "automatic"
    assert control["manual_command"] == "off"


def test_dashboard_control_rejects_cross_origin_requests(client):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "off"
        },
        headers={
            "Origin": "https://malicious.example"
        }
    )

    assert response.status_code == 403
    assert response.get_json()["success"] is False


# ==========================================
# INDEPENDENT ESP32 COMMAND POLLING
# ==========================================

def test_esp32_command_poll_requires_authentication(client):
    response = client.get("/api/controller/command")

    assert response.status_code == 401
    assert response.get_json()["success"] is False


def test_esp32_command_poll_returns_current_desired_state(client):
    response = client.get(
        "/api/controller/command",
        headers=auth_headers()
    )

    assert response.status_code == 200

    data = response.get_json()
    command = data["command"]

    assert data["success"] is True
    assert command["mode"] == "automatic"
    assert command["manual_command"] == "off"
    assert command["version"] == 1
    assert command["acknowledged"] is False
    assert response.headers["Cache-Control"].startswith("no-store")


def test_esp32_command_acknowledgement_requires_authentication(client):
    response = client.post(
        "/api/controller/command/ack",
        json={
            "device_id": "smarthatch-esp32-01",
            "control_version": 1,
            "control_mode": "automatic",
            "manual_command": "off",
        }
    )

    assert response.status_code == 401
    assert response.get_json()["success"] is False


def test_esp32_can_acknowledge_latest_command_without_waiting_for_telemetry(client):
    telemetry_response = client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )
    assert telemetry_response.status_code == 201

    dashboard_response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "on",
        }
    )
    assert dashboard_response.status_code == 200

    command = dashboard_response.get_json()["control"]

    acknowledgement_response = client.post(
        "/api/controller/command/ack",
        json={
            "device_id": valid_payload()["device_id"],
            "control_version": command["version"],
            "control_mode": command["mode"],
            "manual_command": command["manual_command"],
            "target_temperature_c": command["target_temperature_c"],
        },
        headers=auth_headers()
    )

    assert acknowledgement_response.status_code == 200

    acknowledgement = acknowledgement_response.get_json()
    assert acknowledgement["success"] is True
    assert acknowledgement["acknowledged"] is True
    assert acknowledgement["control"]["acknowledged"] is True
    assert acknowledgement["control"]["delivery_status"] == "applied"


def test_esp32_cannot_acknowledge_an_outdated_command(client):
    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers()
    )

    current_response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "on",
        }
    )
    assert current_response.status_code == 200

    response = client.post(
        "/api/controller/command/ack",
        json={
            "device_id": valid_payload()["device_id"],
            "control_version": 1,
            "control_mode": "automatic",
            "manual_command": "off",
            "target_temperature_c": 37.5,
        },
        headers=auth_headers()
    )

    assert response.status_code == 409
    assert response.get_json()["acknowledged"] is False

    current_control = client.get("/api/controller/control").get_json()["control"]
    assert current_control["acknowledged"] is False


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {
            "device_id": "bad device id",
            "control_version": 1,
            "control_mode": "automatic",
            "manual_command": "off",
        },
        {
            "device_id": "smarthatch-esp32-01",
            "control_version": True,
            "control_mode": "automatic",
            "manual_command": "off",
        },
        {
            "device_id": "smarthatch-esp32-01",
            "control_version": 1,
            "control_mode": "automatic",
            "manual_command": "on",
        },
    ]
)
def test_esp32_command_acknowledgement_rejects_invalid_payload(client, payload):
    response = client.post(
        "/api/controller/command/ack",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 400
    assert response.get_json()["success"] is False

# ==========================================
# MANUAL THERMOSTAT SETPOINT
# ==========================================

@pytest.mark.parametrize(
    "value",
    [38.1, 29.9, True, "37.5", None, 37.55],
)
def test_invalid_manual_target(client, value):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers(),
    )

    response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "off",
            "target_temperature_c": value,
        },
    )

    assert response.status_code == 400
    assert response.get_json()["success"] is False


def test_setpoint_version_and_acknowledgement(client):

    client.post(
        "/api/controller/telemetry",
        json=valid_payload(),
        headers=auth_headers(),
    )

    def request_target(target):
        response = client.post(
            "/api/controller/control",
            json={
                "mode": "manual",
                "manual_command": "on",
                "target_temperature_c": target,
            },
        )
        assert response.status_code == 200
        return response.get_json()["control"]

    first = request_target(36.5)
    second = request_target(38.0)

    assert second["version"] == first["version"] + 1
    assert request_target(38.0)["version"] == second["version"]

    command = client.get(
        "/api/controller/command",
        headers=auth_headers(),
    ).get_json()["command"]

    assert command["target_temperature_c"] == 38.0

    acknowledgement = {
        "device_id": valid_payload()["device_id"],
        "control_version": second["version"],
        "control_mode": "manual",
        "manual_command": "on",
    }

    missing_target = client.post(
        "/api/controller/command/ack",
        json=acknowledgement,
        headers=auth_headers(),
    )
    assert missing_target.status_code == 400

    acknowledgement["target_temperature_c"] = 36.5
    outdated_target = client.post(
        "/api/controller/command/ack",
        json=acknowledgement,
        headers=auth_headers(),
    )
    assert outdated_target.status_code == 409

    acknowledgement["target_temperature_c"] = 38.0
    accepted = client.post(
        "/api/controller/command/ack",
        json=acknowledgement,
        headers=auth_headers(),
    )

    assert accepted.status_code == 200
    assert client.get(
        "/api/controller/control"
    ).get_json()["control"]["acknowledged"] is True

    automatic = client.post(
        "/api/controller/control",
        json={
            "mode": "automatic",
            "manual_command": "off",
        },
    ).get_json()["control"]

    assert automatic["target_temperature_c"] == 37.5
    assert automatic["manual_target_c"] == 38.0
    assert automatic["acknowledged"] is False


def test_manual_off_can_revoke_when_disconnected(client):

    response = client.post(
        "/api/controller/control",
        json={
            "mode": "manual",
            "manual_command": "off",
        },
    )

    assert response.status_code == 200
    assert response.get_json()["control"]["manual_command"] == "off"


def test_legacy_telemetry_cannot_acknowledge_setpoint(client):

    client.get("/api/controller/control")

    payload = valid_payload()
    payload.update({
        "control_version": 1,
        "control_mode": "automatic",
        "manual_command": "off",
    })

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers(),
    )

    assert response.status_code == 201
    assert response.get_json()["command"]["acknowledged"] is False


def test_existing_sqlite_control_table_migration(tmp_path):

    from sqlalchemy import create_engine
    from database.controller_migration import migrate_controller_setpoint

    engine = create_engine(
        f"sqlite:///{tmp_path / 'legacy_controller.db'}"
    )

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE controller_control_state ("
            "id INTEGER PRIMARY KEY, "
            "mode TEXT, "
            "manual_command TEXT, "
            "version INTEGER, "
            "updated_at TEXT)"
        )
        connection.exec_driver_sql(
            "INSERT INTO controller_control_state "
            "VALUES (1, 'manual', 'on', 9, 'old')"
        )

    migrate_controller_setpoint(engine)
    migrate_controller_setpoint(engine)

    with engine.connect() as connection:
        row = connection.exec_driver_sql(
            "SELECT manual_command, version, manual_target_c, "
            "acknowledged_target_c "
            "FROM controller_control_state"
        ).one()

    assert tuple(row) == ("off", 10, 37.5, None)

    engine.dispose()
