"""ESP32 controller telemetry and status management."""

import math
import re

from datetime import datetime, timezone

from database.database import db
from database.models import ControllerTelemetry


DEVICE_ID_PATTERN = re.compile(
    r"^[A-Za-z0-9._-]{1,64}$"
)

VALID_SENSOR_STATUSES = {
    "ok",
    "error",
    "not_connected",
}

VALID_HEATER_STATES = {
    "on",
    "off",
    "unknown",
}

VALID_HEATER_COMMANDS = {
    "on",
    "off",
    "unknown",
}


# ==========================================
# VALIDATION HELPERS
# ==========================================

def read_number(payload, key, required=False):

    value = payload.get(key)

    if value is None:

        if required:
            raise ValueError(f"{key} is required.")

        return None

    if isinstance(value, bool) or not isinstance(
        value, (int, float)
    ):

        raise ValueError(f"{key} must be a number.")

    value = float(value)

    if not math.isfinite(value):
        raise ValueError(f"{key} must be finite.")

    return value


def read_optional_integer(payload, key):

    value = payload.get(key)

    if value is None:
        return None

    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer.")

    return value


def normalize_timestamp(value):

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.isoformat()


# ==========================================
# TELEMETRY VALIDATION
# ==========================================

def validate_controller_payload(payload):

    device_id = payload.get("device_id")

    if not isinstance(device_id, str):
        raise ValueError("device_id must be a string.")

    device_id = device_id.strip()

    if not DEVICE_ID_PATTERN.fullmatch(device_id):
        raise ValueError("Invalid device_id.")

    heater_state = payload.get("heater_state")

    if not isinstance(heater_state, str):
        raise ValueError("heater_state must be a string.")

    heater_state = heater_state.strip().lower()

    if heater_state not in VALID_HEATER_STATES:
        raise ValueError(
            "heater_state must be on, off, or unknown."
        )

    heater_command = payload.get("heater_command", "unknown")

    if not isinstance(heater_command, str):
        raise ValueError("heater_command must be a string.")

    heater_command = heater_command.strip().lower()

    if heater_command not in VALID_HEATER_COMMANDS:
        raise ValueError(
            "heater_command must be on, off, or unknown."
        )
    sensor_status = payload.get("sensor_status")

    if not isinstance(sensor_status, str):
        raise ValueError("sensor_status must be a string.")

    sensor_status = sensor_status.strip().lower()

    if sensor_status not in VALID_SENSOR_STATUSES:
        raise ValueError("Invalid sensor_status.")

    temperature = read_number(
        payload,
        "temperature_c",
        required=(sensor_status == "ok")
    )

    humidity = read_number(
        payload,
        "humidity_percent",
        required=(sensor_status == "ok")
    )

    if (temperature is None) != (humidity is None):
        raise ValueError(
            "Temperature and humidity must both be "
            "provided or both be null."
        )

    if temperature is not None:
        if not -40.0 <= temperature <= 125.0:
            raise ValueError(
                "Temperature is outside the SHT45 operating range."
            )

    if humidity is not None:
        if not 0.0 <= humidity <= 100.0:
            raise ValueError(
                "Humidity must be between 0 and 100 percent."
            )


    wifi_rssi = read_optional_integer(
        payload,
        "wifi_rssi_dbm"
    )

    if wifi_rssi is not None:
        if not -127 <= wifi_rssi <= 0:
            raise ValueError("Invalid Wi-Fi RSSI value.")

    uptime = read_optional_integer(
        payload,
        "uptime_ms"
    )

    if uptime is not None and uptime < 0:
        raise ValueError("uptime_ms cannot be negative.")

    firmware_version = payload.get("firmware_version")

    if firmware_version is not None:

        if not isinstance(firmware_version, str):
            raise ValueError("firmware_version must be a string.")

        firmware_version = firmware_version.strip()

        if len(firmware_version) > 32:
            raise ValueError("firmware_version is too long.")

    return {
        "device_id": device_id,
        "temperature_c": temperature,
        "humidity_percent": humidity,
        "heater_state": heater_state,
        "heater_command": heater_command,
        "sensor_status": sensor_status,
        "wifi_rssi_dbm": wifi_rssi,
        "uptime_ms": uptime,
        "firmware_version": firmware_version,
    }


# ==========================================
# TELEMETRY PERSISTENCE
# ==========================================

def record_controller_telemetry(payload):

    validated = validate_controller_payload(payload)

    telemetry = ControllerTelemetry(**validated)

    try:
        db.session.add(telemetry)
        db.session.commit()

    except Exception:
        db.session.rollback()
        raise

    return telemetry


# ==========================================
# SERIALIZATION
# ==========================================

def serialize_controller_telemetry(telemetry):

    if telemetry is None:
        return None

    return {
        "id": telemetry.id,
        "device_id": telemetry.device_id,

        "received_at": normalize_timestamp(
            telemetry.received_at
        ),

        "temperature_c": (
            float(telemetry.temperature_c)
            if telemetry.temperature_c is not None
            else None
        ),

        "humidity_percent": (
            float(telemetry.humidity_percent)
            if telemetry.humidity_percent is not None
            else None
        ),

        "heater_state": telemetry.heater_state,
        "heater_command": telemetry.heater_command,
        "sensor_status": telemetry.sensor_status,
        "wifi_rssi_dbm": telemetry.wifi_rssi_dbm,
        "uptime_ms": telemetry.uptime_ms,
        "firmware_version": telemetry.firmware_version,
    }


# ==========================================
# LATEST TELEMETRY
# ==========================================

def get_latest_controller_telemetry():

    return (
        ControllerTelemetry.query
        .order_by(
            ControllerTelemetry.received_at.desc(),
            ControllerTelemetry.id.desc()
        )
        .first()
    )


# ==========================================
# CONTROLLER TELEMETRY HISTORY
# ==========================================

def get_controller_telemetry_history(limit=100):
    """Return recent controller readings in chronological order."""
    readings = (
        ControllerTelemetry.query
        .order_by(
            ControllerTelemetry.received_at.desc(),
            ControllerTelemetry.id.desc()
        )
        .limit(limit)
        .all()
    )

    readings.reverse()
    return readings


# ==========================================
# CONTROLLER CONNECTION STATUS
# ==========================================

def get_controller_status(stale_seconds=20):

    telemetry = get_latest_controller_telemetry()

    if telemetry is None:

        return {
            "success": True,
            "controller_status": "not_connected",
            "sensor_status": "not_connected",
            "last_seen_at": None,
            "age_seconds": None,
            "telemetry": None,
        }

    now = datetime.now(timezone.utc)

    received_at = telemetry.received_at

    if received_at.tzinfo is None:
        received_at = received_at.replace(
            tzinfo=timezone.utc
        )

    age_seconds = max(
        0.0,
        (now - received_at).total_seconds()
    )

    controller_status = (
        "connected"
        if age_seconds <= stale_seconds
        else "stale"
    )

    return {
        "success": True,
        "controller_status": controller_status,
        "sensor_status": telemetry.sensor_status,
        "last_seen_at": normalize_timestamp(
            telemetry.received_at
        ),
        "age_seconds": round(age_seconds, 2),
        "stale_after_seconds": stale_seconds,
        "telemetry": serialize_controller_telemetry(
            telemetry
        ),
    }