from datetime import date
from types import SimpleNamespace

import pytest

from app import create_app
from app.config import Config
from database.database import db
from database.models import IncubationBatch


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "candling-sequence-test-key"
    ESP32_API_TOKEN = "test-controller-token"
    ESP32_DEVICE_ID = "SMARTHATCH_ESP32_001"
    CONTROLLER_STALE_SECONDS = 20
    CANDLING_LED_ENABLED = False
    CANDLING_LED_GPIO = 17
    CANDLING_LED_ACTIVE_HIGH = True
    CANDLING_LED_WARMUP_SECONDS = 0
    CANDLING_INTERLOCK_LEASE_SECONDS = 90
    CANDLING_INTERLOCK_ACK_TIMEOUT_SECONDS = 0.1


@pytest.fixture
def app():
    application = create_app(TestConfig)
    application.config["CANDLING_LED_ENABLED"] = True
    with application.app_context():
        db.drop_all()
        db.create_all()
        batch = IncubationBatch(
            batch_code="CANDLING-SEQUENCE-TEST",
            start_date=date(2026, 12, 14),
            status="active",
        )
        db.session.add(batch)
        db.session.commit()
        application.config["TEST_BATCH_ID"] = batch.id
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def upload_dir(monkeypatch, tmp_path):
    import app.routes.camera as camera_routes
    monkeypatch.setattr(camera_routes, "UPLOAD_DIRECTORY", tmp_path / "captures")
    return tmp_path / "captures"


def install_successful_hardware_mocks(monkeypatch, events):
    import app.routes.camera as camera_routes

    def request_inhibit(lease_seconds):
        events.append(("request_inhibit", lease_seconds))
        return SimpleNamespace(request_id="a" * 32)

    def wait_ack(request_id, inhibit, device_id, timeout_seconds):
        events.append(("wait_ack", inhibit))
        return True

    def release_inhibit(request_id):
        events.append(("release_inhibit", request_id))
        return True

    def led_on(pin, active_high):
        events.append(("led_on", pin, active_high))

    def led_off():
        events.append(("led_off",))

    def capture_image(**kwargs):
        events.append(("capture",))
        kwargs["destination_path"].write_bytes(b"test-image")
        return {
            "device": "/dev/video0",
            "width": 1920,
            "height": 1080,
            "format": "mjpeg",
            "fps": 5,
            "size_bytes": 10,
        }

    def create_session(batch_id, image_path):
        events.append(("ml",))
        return {"id": 123, "batch_id": batch_id}

    monkeypatch.setattr(camera_routes, "_require_controller_ready_for_candling", lambda: None)
    monkeypatch.setattr(camera_routes, "request_candling_heater_inhibit", request_inhibit)
    monkeypatch.setattr(camera_routes, "_wait_for_candling_interlock_ack", wait_ack)
    monkeypatch.setattr(camera_routes, "release_candling_heater_inhibit", release_inhibit)
    monkeypatch.setattr(camera_routes, "turn_candling_led_on", led_on)
    monkeypatch.setattr(camera_routes, "turn_candling_led_off", led_off)
    monkeypatch.setattr(camera_routes, "capture_image", capture_image)
    monkeypatch.setattr(camera_routes, "create_candling_session", create_session)


def test_capture_sequence_inhibits_heater_turns_led_off_then_runs_ml(
    client,
    app,
    monkeypatch,
    upload_dir,
):
    events = []
    install_successful_hardware_mocks(monkeypatch, events)

    response = client.post(
        "/api/candling/camera/capture",
        json={"batch_id": app.config["TEST_BATCH_ID"]},
    )

    assert response.status_code == 201
    assert response.get_json()["hardware"] == {
        "heater_inhibit_acknowledged": True,
        "heater_inhibit_released": True,
        "candling_led_off": True,
    }

    names = [event[0] for event in events]
    assert names == [
        "request_inhibit",
        "wait_ack",
        "led_on",
        "capture",
        "led_off",
        "release_inhibit",
        "wait_ack",
        "ml",
    ]
    assert events[1] == ("wait_ack", True)
    assert events[6] == ("wait_ack", False)


def test_capture_does_not_activate_led_without_inhibit_ack(
    client,
    app,
    monkeypatch,
    upload_dir,
):
    events = []
    install_successful_hardware_mocks(monkeypatch, events)

    import app.routes.camera as camera_routes

    def active_ack_timeout(request_id, inhibit, device_id, timeout_seconds):
        events.append(("wait_ack", inhibit))
        return not inhibit

    monkeypatch.setattr(
        camera_routes,
        "_wait_for_candling_interlock_ack",
        active_ack_timeout,
    )

    response = client.post(
        "/api/candling/camera/capture",
        json={"batch_id": app.config["TEST_BATCH_ID"]},
    )

    assert response.status_code == 503
    names = [event[0] for event in events]
    assert "led_on" not in names
    assert "capture" not in names
    assert "release_inhibit" in names
    assert "ml" not in names


def test_led_off_failure_keeps_heater_inhibit_requested(
    client,
    app,
    monkeypatch,
    upload_dir,
):
    events = []
    install_successful_hardware_mocks(monkeypatch, events)

    import app.routes.camera as camera_routes
    from app.hardware.candling import CandlingLedError

    def led_off_failure():
        events.append(("led_off_failed",))
        raise CandlingLedError("Simulated LED OFF failure")

    monkeypatch.setattr(camera_routes, "turn_candling_led_off", led_off_failure)

    response = client.post(
        "/api/candling/camera/capture",
        json={"batch_id": app.config["TEST_BATCH_ID"]},
    )

    assert response.status_code == 503
    names = [event[0] for event in events]
    assert "led_on" in names
    assert "capture" in names
    assert "release_inhibit" not in names
    assert "ml" not in names
