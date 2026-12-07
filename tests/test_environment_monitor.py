from datetime import datetime, timedelta, timezone

import pytest

from app import create_app
from app.config import Config
from app.hardware.sensors.sht45 import SHT45UnavailableError
from app.services.environment_monitor import EnvironmentMonitor
from database.database import db
from database.models import EnvironmentReading


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = "environment-monitor-test-key"


class FakeClock:
    def __init__(self):
        self.value = 100.0
        self.wall_time = datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc)

    def monotonic(self):
        return self.value

    def utcnow(self):
        return self.wall_time

    def advance(self, seconds):
        self.value += seconds
        self.wall_time += timedelta(seconds=seconds)


class FakeSensor:
    calls = 0

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def read_measurement(self):
        type(self).calls += 1
        return {
            "temperature_c": 30.5 + type(self).calls / 100,
            "humidity_percent": 60.0 + type(self).calls / 100,
            "raw_temperature": 30000,
            "raw_humidity": 32000,
        }


@pytest.fixture
def app():
    application = create_app(TestConfig)

    with application.app_context():
        db.drop_all()
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


def make_monitor(clock):
    FakeSensor.calls = 0
    return EnvironmentMonitor(
        bus_number=1,
        address=0x44,
        measurement_delay=0.01,
        sample_cache_seconds=1.0,
        persistence_interval_seconds=30.0,
        sensor_factory=FakeSensor,
        monotonic_clock=clock.monotonic,
        utcnow_factory=clock.utcnow,
    )


def test_first_live_sample_is_read_and_persisted(app):
    clock = FakeClock()

    with app.app_context():
        monitor = make_monitor(clock)
        result = monitor.sample()

        assert result["sampled"] is True
        assert result["persisted"] is True
        assert result["id"] is not None
        assert result["temperature_c"] == pytest.approx(30.51)
        assert result["humidity_percent"] == pytest.approx(60.01)
        assert EnvironmentReading.query.count() == 1
        assert FakeSensor.calls == 1


def test_recent_live_sample_is_reused_without_an_extra_i2c_read(app):
    clock = FakeClock()

    with app.app_context():
        monitor = make_monitor(clock)

        first = monitor.sample()
        clock.advance(0.4)
        second = monitor.sample()

        assert first["sampled"] is True
        assert second["sampled"] is False
        assert second["persisted"] is False
        assert second["temperature_c"] == first["temperature_c"]
        assert FakeSensor.calls == 1
        assert EnvironmentReading.query.count() == 1


def test_new_samples_do_not_write_database_until_interval_elapses(app):
    clock = FakeClock()

    with app.app_context():
        monitor = make_monitor(clock)

        first = monitor.sample()
        clock.advance(2.0)
        second = monitor.sample()

        assert first["persisted"] is True
        assert second["sampled"] is True
        assert second["persisted"] is False
        assert FakeSensor.calls == 2
        assert EnvironmentReading.query.count() == 1

        clock.advance(30.0)
        third = monitor.sample()

        assert third["sampled"] is True
        assert third["persisted"] is True
        assert FakeSensor.calls == 3
        assert EnvironmentReading.query.count() == 2


def test_force_bypasses_sample_cache_but_respects_database_interval(app):
    clock = FakeClock()

    with app.app_context():
        monitor = make_monitor(clock)

        first = monitor.sample()
        second = monitor.sample(force=True)

        assert first["persisted"] is True
        assert second["sampled"] is True
        assert second["persisted"] is False
        assert FakeSensor.calls == 2
        assert EnvironmentReading.query.count() == 1


def test_invalid_force_value_is_rejected(app):
    clock = FakeClock()

    with app.app_context():
        monitor = make_monitor(clock)

        with pytest.raises(ValueError, match="boolean"):
            monitor.sample(force="yes")


def test_sensor_error_does_not_replace_last_successful_reading(app):
    clock = FakeClock()

    class IntermittentSensor:
        calls = 0

        def __init__(self, **kwargs):
            pass

        def read_measurement(self):
            type(self).calls += 1
            if type(self).calls > 1:
                raise SHT45UnavailableError("Sensor disconnected.")
            return {
                "temperature_c": 30.5,
                "humidity_percent": 60.0,
                "raw_temperature": 30000,
                "raw_humidity": 32000,
            }

    with app.app_context():
        monitor = EnvironmentMonitor(
            sensor_factory=IntermittentSensor,
            sample_cache_seconds=1.0,
            persistence_interval_seconds=30.0,
            monotonic_clock=clock.monotonic,
            utcnow_factory=clock.utcnow,
        )

        first = monitor.sample()
        clock.advance(2.0)

        with pytest.raises(SHT45UnavailableError):
            monitor.sample()

        cached = monitor.get_cached_reading()
        assert cached["temperature_c"] == first["temperature_c"]
        assert cached["humidity_percent"] == first["humidity_percent"]
