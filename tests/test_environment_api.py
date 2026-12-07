from datetime import datetime, timedelta, timezone

import pytest

from app import create_app
from app.config import Config
from app.hardware.sensors.sht45 import SHT45UnavailableError
from app.services.environment_service import (
    record_environment_reading,
    set_sht45_status,
)
from database.database import db


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = "environment-test-key"


@pytest.fixture
def app():
    application = create_app(TestConfig)

    with application.app_context():
        db.drop_all()
        db.create_all()
        set_sht45_status("not_connected")

        yield application

        db.session.remove()
        db.drop_all()
        set_sht45_status("not_connected")


@pytest.fixture
def client(app):
    return app.test_client()


class FakeSensor:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def read_measurement(self):
        return {
            "temperature_c": 37.25,
            "humidity_percent": 55.5,
            "raw_temperature": 30000,
            "raw_humidity": 32000,
        }


def test_sample_environment_saves_real_measurement(client, monkeypatch):
    import app.routes.environment as environment_routes

    monkeypatch.setattr(
        environment_routes,
        "SHT45Sensor",
        FakeSensor
    )

    response = client.post("/api/environment/sample")

    assert response.status_code == 201

    data = response.get_json()
    assert data["success"] is True
    assert data["sensor_status"] == "connected"
    assert data["reading"]["temperature_c"] == 37.25
    assert data["reading"]["humidity_percent"] == 55.5
    assert data["reading"]["sensor_status"] == "ok"

    health = client.get("/api/health").get_json()
    assert health["hardware"]["sht45"] == "connected"


def test_unavailable_sensor_returns_503_without_fake_reading(
    client,
    monkeypatch
):
    import app.routes.environment as environment_routes

    class MissingSensor:
        def __init__(self, **kwargs):
            pass

        def read_measurement(self):
            raise SHT45UnavailableError("Sensor is not connected.")

    monkeypatch.setattr(
        environment_routes,
        "SHT45Sensor",
        MissingSensor
    )

    response = client.post("/api/environment/sample")

    assert response.status_code == 503

    data = response.get_json()
    assert data["success"] is False
    assert data["sensor_status"] == "not_connected"
    assert "not connected" in data["message"].lower()

    latest = client.get("/api/environment/latest").get_json()
    assert latest["reading"] is None

    health = client.get("/api/health").get_json()
    assert health["hardware"]["sht45"] == "not_connected"


def test_latest_returns_null_when_no_readings_exist(client):
    response = client.get("/api/environment/latest")

    assert response.status_code == 200
    assert response.get_json()["success"] is True
    assert response.get_json()["reading"] is None


def test_history_returns_recorded_readings_in_chronological_order(
    client,
    app
):
    with app.app_context():
        first = record_environment_reading({
            "temperature_c": 36.5,
            "humidity_percent": 52.0,
        })
        second = record_environment_reading({
            "temperature_c": 37.0,
            "humidity_percent": 53.0,
        })

        first.recorded_at = datetime.now(timezone.utc) - timedelta(minutes=2)
        second.recorded_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.session.commit()

    response = client.get("/api/environment/history?limit=10")

    assert response.status_code == 200
    data = response.get_json()
    assert data["count"] == 2
    assert [
        item["temperature_c"] for item in data["readings"]
    ] == [36.5, 37.0]


def test_history_limit_is_validated(client):
    assert client.get("/api/environment/history?limit=abc").status_code == 400
    assert client.get("/api/environment/history?limit=0").status_code == 400
    assert client.get("/api/environment/history?limit=501").status_code == 400


def test_history_limit_caps_returned_rows(client, app):
    with app.app_context():
        for index in range(3):
            record_environment_reading({
                "temperature_c": 36.0 + index,
                "humidity_percent": 50.0 + index,
            })

    response = client.get("/api/environment/history?limit=2")

    assert response.status_code == 200
    assert response.get_json()["count"] == 2


def test_health_reports_sensor_status(client):
    set_sht45_status("error")

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.get_json()["hardware"]["sht45"] == "error"


def test_invalid_environment_measurement_is_rejected(app):
    with app.app_context():
        with pytest.raises(ValueError, match="operating range"):
            record_environment_reading({
                "temperature_c": 200,
                "humidity_percent": 50,
            })

        with pytest.raises(ValueError, match="between 0 and 100"):
            record_environment_reading({
                "temperature_c": 37,
                "humidity_percent": 120,
            })



def test_live_endpoint_returns_measurement_and_persists_first_sample(
    client,
    app,
    monkeypatch
):
    import app.routes.environment as environment_routes

    monkeypatch.setattr(
        environment_routes,
        "SHT45Sensor",
        FakeSensor
    )

    response = client.post("/api/environment/live", json={})

    assert response.status_code == 200
    data = response.get_json()
    assert data["success"] is True
    assert data["sensor_status"] == "connected"
    assert data["persisted"] is True
    assert data["reading"]["sampled"] is True
    assert data["reading"]["temperature_c"] == 37.25
    assert data["reading"]["humidity_percent"] == 55.5

    history = client.get("/api/environment/history?limit=10").get_json()
    assert history["count"] == 1


def test_live_endpoint_reuses_recent_sample(
    client,
    app,
    monkeypatch
):
    import app.routes.environment as environment_routes

    class CountingFakeSensor(FakeSensor):
        calls = 0

        def read_measurement(self):
            type(self).calls += 1
            return super().read_measurement()

    monkeypatch.setattr(
        environment_routes,
        "SHT45Sensor",
        CountingFakeSensor
    )

    first = client.post("/api/environment/live", json={})
    second = client.post("/api/environment/live", json={})

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.get_json()["reading"]["sampled"] is True
    assert second.get_json()["reading"]["sampled"] is False
    assert CountingFakeSensor.calls == 1


def test_live_endpoint_reports_disconnected_sensor(
    client,
    monkeypatch
):
    import app.routes.environment as environment_routes

    class MissingSensor:
        def __init__(self, **kwargs):
            pass

        def read_measurement(self):
            raise SHT45UnavailableError("Sensor is not connected.")

    monkeypatch.setattr(
        environment_routes,
        "SHT45Sensor",
        MissingSensor
    )

    response = client.post("/api/environment/live", json={})

    assert response.status_code == 503
    data = response.get_json()
    assert data["success"] is False
    assert data["sensor_status"] == "not_connected"


def test_live_endpoint_rejects_non_boolean_force(client):
    response = client.post(
        "/api/environment/live",
        json={"force": "yes"}
    )

    assert response.status_code == 400
    assert response.get_json()["success"] is False
