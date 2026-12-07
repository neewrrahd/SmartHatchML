"""Near-real-time SHT45 sampling with throttled database persistence.

The monitor is request-driven: it samples while the Environment Monitoring
page is active. It does not start a background thread or access I2C at app
startup. A lock and short cache prevent simultaneous browser requests from
hammering the I2C bus.
"""

from datetime import datetime, timezone
from threading import Lock
from time import monotonic

from app.hardware.sensors.sht45 import SHT45Sensor
from app.services.environment_service import (
    record_environment_reading,
    serialize_environment_reading,
    set_sht45_status,
)


class EnvironmentMonitor:
    """Coordinate live SHT45 reads and periodic database snapshots."""

    def __init__(
        self,
        bus_number=1,
        address=0x44,
        measurement_delay=0.01,
        sample_cache_seconds=0.75,
        persistence_interval_seconds=30.0,
        sensor_factory=SHT45Sensor,
        monotonic_clock=monotonic,
        utcnow_factory=None,
    ):
        if sample_cache_seconds <= 0:
            raise ValueError("Sample cache duration must be greater than zero.")

        if persistence_interval_seconds <= 0:
            raise ValueError("Persistence interval must be greater than zero.")

        self.bus_number = bus_number
        self.address = address
        self.measurement_delay = measurement_delay
        self.sample_cache_seconds = float(sample_cache_seconds)
        self.persistence_interval_seconds = float(
            persistence_interval_seconds
        )
        self.sensor_factory = sensor_factory
        self._monotonic = monotonic_clock
        self._utcnow = utcnow_factory or (
            lambda: datetime.now(timezone.utc)
        )

        self._lock = Lock()
        self._last_reading = None
        self._last_sample_monotonic = None
        self._last_persist_monotonic = None

    def sample(self, force=False):
        """Return a live reading, persisting at the configured interval.

        The first successful reading is persisted immediately. Subsequent
        live readings are returned without database writes until the
        persistence interval has elapsed. ``force`` bypasses only the short
        sample cache; it does not bypass database write throttling.
        """
        if not isinstance(force, bool):
            raise ValueError("force must be a boolean.")

        with self._lock:
            now = self._monotonic()

            if (
                not force
                and self._last_reading is not None
                and self._last_sample_monotonic is not None
                and now - self._last_sample_monotonic
                < self.sample_cache_seconds
            ):
                cached = dict(self._last_reading)
                cached["sampled"] = False
                cached["persisted"] = False
                cached["cache_age_seconds"] = round(
                    max(0.0, now - self._last_sample_monotonic), 3
                )
                return cached

            sensor = self.sensor_factory(
                bus_number=self.bus_number,
                address=self.address,
                measurement_delay=self.measurement_delay,
            )
            measurement = sensor.read_measurement()

            sampled_at = self._utcnow()
            if sampled_at.tzinfo is None:
                sampled_at = sampled_at.replace(tzinfo=timezone.utc)
            sampled_at = sampled_at.astimezone(timezone.utc).isoformat()

            reading = {
                "id": None,
                "sampled_at": sampled_at,
                "recorded_at": sampled_at,
                "temperature_c": float(measurement["temperature_c"]),
                "humidity_percent": float(measurement["humidity_percent"]),
                "sensor_status": "ok",
                "sampled": True,
                "persisted": False,
                "cache_age_seconds": 0.0,
            }

            set_sht45_status("connected")

            should_persist = (
                self._last_persist_monotonic is None
                or now - self._last_persist_monotonic
                >= self.persistence_interval_seconds
            )

            if should_persist:
                database_reading = record_environment_reading(measurement)
                serialized = serialize_environment_reading(database_reading)

                reading["id"] = serialized["id"]
                reading["recorded_at"] = serialized["recorded_at"]
                reading["persisted"] = True
                self._last_persist_monotonic = self._monotonic()

            self._last_reading = dict(reading)
            self._last_sample_monotonic = self._monotonic()

            return dict(reading)

    def get_cached_reading(self):
        """Return the last successful live reading, if one exists."""
        with self._lock:
            return dict(self._last_reading) if self._last_reading else None
