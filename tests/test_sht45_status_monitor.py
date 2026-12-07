import pytest

import app.services.sht45_status_monitor as status_module

from app import create_app
from app.config import Config

from app.hardware.sensors.sht45 import (
    SHT45CommunicationError,
    SHT45UnavailableError,
)

from app.services.environment_service import (
    get_sht45_status,
    set_sht45_status,
)

from app.services.sht45_status_monitor import SHT45StatusMonitor

from database.database import db
from database.models import EnvironmentReading


@pytest.fixture(autouse=True)
def reset_sensor_status():

    set_sht45_status("not_connected")

    yield

    set_sht45_status("not_connected")


class StartupConfig(Config):

    TESTING = False

    SQLALCHEMY_DATABASE_URI = "sqlite://"

    CANDLING_CAMERA_APPLY_DEFAULTS_ON_STARTUP = False

    SHT45_CHECK_ON_STARTUP = True

    SHT45_STATUS_CHECK_INTERVAL_SECONDS = 15


class ConnectedSensor:

    def __init__(self, **kwargs):
        pass

    def read_measurement(self):

        return {
            "temperature_c": 37.25,
            "humidity_percent": 55.5,
        }


class MissingSensor:

    def __init__(self, **kwargs):
        pass

    def read_measurement(self):

        raise SHT45UnavailableError(
            "Sensor is not connected."
        )


class BrokenSensor:

    def __init__(self, **kwargs):
        pass

    def read_measurement(self):

        raise SHT45CommunicationError(
            "Invalid sensor response."
        )


def test_connected_sensor_is_detected():

    monitor = SHT45StatusMonitor(
        sensor_factory=ConnectedSensor
    )

    assert monitor.check(force=True) == "connected"
    assert get_sht45_status() == "connected"


def test_missing_sensor_is_detected():

    monitor = SHT45StatusMonitor(
        sensor_factory=MissingSensor
    )

    assert monitor.check(force=True) == "not_connected"
    assert get_sht45_status() == "not_connected"


def test_sensor_communication_error_is_reported():

    monitor = SHT45StatusMonitor(
        sensor_factory=BrokenSensor
    )

    assert monitor.check(force=True) == "error"
    assert get_sht45_status() == "error"


def test_status_check_is_cached():

    clock = [0.0]
    calls = []

    class CountingSensor:

        def __init__(self, **kwargs):
            pass

        def read_measurement(self):

            calls.append(True)

            return {
                "temperature_c": 37.0,
                "humidity_percent": 50.0,
            }

    monitor = SHT45StatusMonitor(
        sensor_factory=CountingSensor,
        check_interval_seconds=10,
        monotonic_clock=lambda: clock[0],
    )

    assert monitor.check() == "connected"

    clock[0] = 5

    assert monitor.check() == "connected"
    assert len(calls) == 1

    clock[0] = 11

    assert monitor.check() == "connected"
    assert len(calls) == 2


def test_sensor_recovers_after_reconnection():

    clock = [0.0]
    calls = []

    class RecoveringSensor:

        def __init__(self, **kwargs):
            pass

        def read_measurement(self):

            calls.append(True)

            if len(calls) == 1:

                raise SHT45UnavailableError(
                    "Sensor disconnected."
                )

            return {
                "temperature_c": 37.0,
                "humidity_percent": 50.0,
            }

    monitor = SHT45StatusMonitor(
        sensor_factory=RecoveringSensor,
        check_interval_seconds=10,
        monotonic_clock=lambda: clock[0],
    )

    assert monitor.check(force=True) == "not_connected"

    clock[0] = 11

    assert monitor.check() == "connected"
    assert get_sht45_status() == "connected"


def test_invalid_check_interval_is_rejected():

    with pytest.raises(ValueError):
        SHT45StatusMonitor(check_interval_seconds=0)


def test_invalid_force_argument_is_rejected():

    monitor = SHT45StatusMonitor(
        sensor_factory=ConnectedSensor
    )

    with pytest.raises(ValueError):
        monitor.check(force="yes")


def cleanup_app(application):

    with application.app_context():

        db.session.remove()
        db.drop_all()


def test_application_startup_detects_connected_sensor(monkeypatch):

    monkeypatch.setattr(
        status_module,
        "SHT45Sensor",
        ConnectedSensor
    )

    application = create_app(StartupConfig)

    try:

        assert get_sht45_status() == "connected"

        with application.app_context():
            assert EnvironmentReading.query.count() == 0

        assert "sht45_status_monitor" in application.extensions

    finally:
        cleanup_app(application)


def test_application_startup_detects_missing_sensor(monkeypatch):

    monkeypatch.setattr(
        status_module,
        "SHT45Sensor",
        MissingSensor
    )

    application = create_app(StartupConfig)

    try:
        assert get_sht45_status() == "not_connected"

    finally:
        cleanup_app(application)


def test_application_startup_reports_sensor_error(monkeypatch):

    monkeypatch.setattr(
        status_module,
        "SHT45Sensor",
        BrokenSensor
    )

    application = create_app(StartupConfig)

    try:
        assert get_sht45_status() == "error"

    finally:
        cleanup_app(application)
