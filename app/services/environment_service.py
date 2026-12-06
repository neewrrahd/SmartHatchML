"""Environment reading persistence and sensor status helpers."""

import math
from datetime import timezone
from threading import Lock

from database.database import db
from database.models import EnvironmentReading


_STATUS_LOCK = Lock()
_SENSOR_STATUS = "not_connected"


def set_sht45_status(status):
    """Update the most recently observed SHT45 connection state."""
    if status not in {"connected", "not_connected", "error"}:
        raise ValueError("Unsupported SHT45 status.")

    global _SENSOR_STATUS

    with _STATUS_LOCK:
        _SENSOR_STATUS = status


def get_sht45_status():
    """Return the most recently observed SHT45 connection state."""
    with _STATUS_LOCK:
        return _SENSOR_STATUS


def _normalize_timestamp(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.isoformat()


def serialize_environment_reading(reading):
    if reading is None:
        return None

    return {
        "id": reading.id,
        "recorded_at": _normalize_timestamp(reading.recorded_at),
        "temperature_c": (
            float(reading.temperature_c)
            if reading.temperature_c is not None else None
        ),
        "humidity_percent": (
            float(reading.humidity_percent)
            if reading.humidity_percent is not None else None
        ),
        "sensor_status": reading.sensor_status,
    }


def record_environment_reading(measurement):
    """Validate and persist one real sensor measurement."""
    try:
        temperature = float(measurement["temperature_c"])
        humidity = float(measurement["humidity_percent"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("A valid temperature and humidity are required.") from error

    if not math.isfinite(temperature) or not -40.0 <= temperature <= 125.0:
        raise ValueError("Temperature is outside the SHT45 operating range.")

    if not math.isfinite(humidity) or not 0.0 <= humidity <= 100.0:
        raise ValueError("Relative humidity must be between 0 and 100 percent.")

    reading = EnvironmentReading(
        temperature_c=temperature,
        humidity_percent=humidity,
        sensor_status="ok",
    )

    try:
        db.session.add(reading)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    set_sht45_status("connected")
    return reading


def get_latest_environment_reading():
    return (
        EnvironmentReading.query
        .order_by(
            EnvironmentReading.recorded_at.desc(),
            EnvironmentReading.id.desc()
        )
        .first()
    )


def get_environment_readings(limit=50):
    readings = (
        EnvironmentReading.query
        .order_by(
            EnvironmentReading.recorded_at.desc(),
            EnvironmentReading.id.desc()
        )
        .limit(limit)
        .all()
    )

    readings.reverse()
    return readings
