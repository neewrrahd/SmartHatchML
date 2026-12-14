"""ESP32 controller telemetry and heater-control management."""

import math
import re
from uuid import uuid4

from datetime import datetime, timezone

from database.database import db
from database.models import (
    ControllerTelemetry,
    ControllerControlState,
    CandlingInterlockState,
)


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

VALID_CONTROL_MODES = {
    "automatic",
    "manual",
}

VALID_MANUAL_COMMANDS = {
    "on",
    "off",
}

AUTOMATIC_TARGET_C = 37.5
MIN_MANUAL_TARGET_C = 30.0  # Development range; not validated incubation limits.
MAX_MANUAL_TARGET_C = 38.0
SAFETY_CUTOFF_C = 39.0
HYSTERESIS_C = 0.5

# Candling interlock protocol v2 is persistent and latched. It has no
# time-based expiry: only an explicit, matching release after LED-OFF
# confirmation may clear an active heater inhibit.
CANDLING_INTERLOCK_PROTOCOL_VERSION = 2
CANDLING_INTERLOCK_LEGACY_LEASE_MS = 0


class CandlingInterlockBusyError(RuntimeError):
    """Raised when a previous candling inhibit still requires recovery."""


def validate_target_temperature(value):
    target = read_number({"target_temperature_c": value}, "target_temperature_c", required=True)
    if not MIN_MANUAL_TARGET_C <= target <= MAX_MANUAL_TARGET_C:
        raise ValueError("Target temperature must be between 30.0 and 38.0 °C.")
    if abs(target - round(target, 1)) > 1e-7:
        raise ValueError("Target temperature must use 0.1 °C increments.")
    return round(target, 1)


def effective_target(state):
    return AUTOMATIC_TARGET_C if state.mode == "automatic" else state.manual_target_c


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

    # These fields are optional for compatibility with older firmware.
    control_fields = {
        "control_version",
        "control_mode",
        "manual_command",
    }
    control_fields_present = any(
        key in payload for key in control_fields
    )

    control_version = None
    control_mode = None
    manual_command = None

    if control_fields_present:

        if not all(key in payload for key in control_fields):
            raise ValueError(
                "control_version, control_mode, and manual_command "
                "must be provided together."
            )

        control_version = read_optional_integer(
            payload,
            "control_version"
        )

        if control_version is None or control_version < 0:
            raise ValueError(
                "control_version must be a non-negative integer."
            )

        control_mode = payload.get("control_mode")

        if not isinstance(control_mode, str):
            raise ValueError("control_mode must be a string.")

        control_mode = control_mode.strip().lower()

        if control_mode not in VALID_CONTROL_MODES:
            raise ValueError(
                "control_mode must be automatic or manual."
            )

        manual_command = payload.get("manual_command")

        if not isinstance(manual_command, str):
            raise ValueError("manual_command must be a string.")

        manual_command = manual_command.strip().lower()

        if manual_command not in VALID_MANUAL_COMMANDS:
            raise ValueError(
                "manual_command must be on or off."
            )

        if control_mode == "automatic" and manual_command != "off":
            raise ValueError(
                "manual_command must be off in automatic mode."
            )

    control_target_c = None
    if "target_temperature_c" in payload:
        if not control_fields_present:
            raise ValueError("target_temperature_c requires control fields.")
        control_target_c = validate_target_temperature(payload["target_temperature_c"])

    return {
        "control_target_c": control_target_c,
        "device_id": device_id,
        "temperature_c": temperature,
        "humidity_percent": humidity,
        "heater_state": heater_state,
        "heater_command": heater_command,
        "sensor_status": sensor_status,
        "wifi_rssi_dbm": wifi_rssi,
        "uptime_ms": uptime,
        "firmware_version": firmware_version,
        "control_version": control_version,
        "control_mode": control_mode,
        "manual_command": manual_command,
    }


# ==========================================
# HEATER CONTROL STATE
# ==========================================

def get_controller_control_state():

    state = ControllerControlState.query.filter_by(
        id=1
    ).first()

    if state is not None:
        return state

    state = ControllerControlState(
        id=1,
        mode="automatic",
        manual_command="off",
        version=1,
        acknowledged_version=0,
    )

    db.session.add(state)

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        state = ControllerControlState.query.filter_by(
            id=1
        ).first()

        if state is None:
            raise

    return state


def serialize_controller_control_state(state):

    if state is None:
        return None

    acknowledged = (
        state.acknowledged_version == state.version
        and state.acknowledged_mode == state.mode
        and state.acknowledged_manual_command == state.manual_command
        and state.acknowledged_target_c == effective_target(state)
    )

    return {
        "mode": state.mode,
        "manual_command": state.manual_command,
        "manual_target_c": state.manual_target_c,
        "target_temperature_c": effective_target(state),
        "acknowledged_target_c": state.acknowledged_target_c,
        "min_manual_target_c": MIN_MANUAL_TARGET_C,
        "max_manual_target_c": MAX_MANUAL_TARGET_C,
        "safety_cutoff_c": SAFETY_CUTOFF_C,
        "hysteresis_c": HYSTERESIS_C,
        "version": state.version,
        "acknowledged_version": state.acknowledged_version,
        "acknowledged": acknowledged,
        "delivery_status": "applied" if acknowledged else "pending",
        "updated_at": normalize_timestamp(state.updated_at),
        "acknowledged_at": (
            normalize_timestamp(state.acknowledged_at)
            if state.acknowledged_at is not None
            else None
        ),
        "acknowledged_device_id": state.acknowledged_device_id,
    }


def update_controller_control_state(mode, manual_command="off", target_temperature_c=None):

    if not isinstance(mode, str):
        raise ValueError("mode must be a string.")

    mode = mode.strip().lower()

    if mode not in VALID_CONTROL_MODES:
        raise ValueError("mode must be automatic or manual.")

    if not isinstance(manual_command, str):
        raise ValueError("manual_command must be a string.")

    manual_command = manual_command.strip().lower()

    if manual_command not in VALID_MANUAL_COMMANDS:
        raise ValueError("manual_command must be on or off.")

    if mode == "automatic":
        manual_command = "off"

    state = get_controller_control_state()
    manual_target = state.manual_target_c
    if target_temperature_c is not None:
        target = validate_target_temperature(target_temperature_c)
        if mode == "automatic" and target != AUTOMATIC_TARGET_C:
            raise ValueError("Automatic target is fixed at 37.5 °C.")
        if mode == "manual":
            manual_target = target

    if (
        state.manual_target_c != manual_target
        or state.mode != mode
        or state.manual_command != manual_command
    ):
        state.mode = mode
        state.manual_target_c = manual_target
        state.manual_command = manual_command
        state.version += 1
        state.updated_at = datetime.now(timezone.utc)

        # Keep the previous acknowledgement for diagnostics.
        # The serializer will report pending because versions differ.
        db.session.commit()

    return state


def acknowledge_controller_control(
    device_id,
    control_version,
    control_mode,
    manual_command,
    target_temperature_c=None,
):
    """Record acknowledgement only when it matches the latest desired state."""

    state = ControllerControlState.query.filter_by(
        id=1
    ).first()

    if state is None:
        return False

    if (
        control_version != state.version
        or control_mode != state.mode
        or manual_command != state.manual_command
        or target_temperature_c != effective_target(state)
    ):
        return False

    state.acknowledged_version = control_version
    state.acknowledged_mode = control_mode
    state.acknowledged_manual_command = manual_command
    state.acknowledged_target_c = target_temperature_c
    state.acknowledged_device_id = device_id
    state.acknowledged_at = datetime.now(timezone.utc)

    return True


# ==========================================
# CANDLING HEATER INTERLOCK
# ==========================================

def _candling_inhibit_is_active(state, now=None):
    """Return the persistent desired inhibit state.

    ``requested_until`` is retained in the database only for compatibility
    with older installations. Protocol v2 deliberately ignores it.
    """
    return bool(state is not None and state.requested_inhibit)


def _clear_candling_acknowledgement(state):
    state.acknowledged_request_id = None
    state.acknowledged_revision = None
    state.acknowledged_inhibit = None
    state.acknowledged_device_id = None
    state.heater_output_command_off = None
    state.acknowledged_at = None


def get_candling_interlock_state():
    state = CandlingInterlockState.query.filter_by(id=1).first()
    if state is not None:
        # Defensive repair for databases created before protocol v2 migration.
        if not state.request_id:
            state.request_id = uuid4().hex
            state.revision = max(1, int(state.revision or 1))
            # Unknown legacy state is fail-closed until an operator confirms
            # the candling LED is OFF and explicitly recovers the latch.
            state.requested_inhibit = True
            state.requested_until = None
            _clear_candling_acknowledgement(state)
            state.updated_at = datetime.now(timezone.utc)
            db.session.commit()
        return state

    state = CandlingInterlockState(
        id=1,
        request_id=uuid4().hex,
        # A missing database state is not proof that candling hardware is OFF.
        # Start latched and require explicit operator recovery.
        requested_inhibit=True,
        requested_until=None,
        revision=1,
        updated_at=datetime.now(timezone.utc),
    )
    db.session.add(state)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        state = CandlingInterlockState.query.filter_by(id=1).first()
        if state is None:
            raise
    return state


def serialize_candling_interlock_state(state):
    if state is None:
        return None

    active = _candling_inhibit_is_active(state)
    revision = int(state.revision or 1)
    acknowledged = (
        state.request_id is not None
        and state.acknowledged_request_id == state.request_id
        and state.acknowledged_revision == revision
        and state.acknowledged_inhibit is active
        and state.acknowledged_device_id is not None
        # Both inhibit and release acknowledgements must confirm that the
        # ESP32 output command is OFF before the server records authorization.
        and state.heater_output_command_off is True
    )

    return {
        "protocol_version": CANDLING_INTERLOCK_PROTOCOL_VERSION,
        "request_id": state.request_id,
        "revision": revision,
        "inhibit": active,
        # Explicitly zero: protocol v2 does not expire an active inhibit.
        # Legacy firmware rejects this value, preventing silent fallback to
        # its old time-limited behavior.
        "lease_ms": CANDLING_INTERLOCK_LEGACY_LEASE_MS,
        "acknowledged": acknowledged,
        "acknowledged_request_id": state.acknowledged_request_id,
        "acknowledged_revision": state.acknowledged_revision,
        "acknowledged_inhibit": state.acknowledged_inhibit,
        "acknowledged_device_id": state.acknowledged_device_id,
        "heater_output_command_off": state.heater_output_command_off,
        # Kept as a null compatibility field; protocol v2 does not use it.
        "requested_until": None,
        "updated_at": normalize_timestamp(state.updated_at),
        "acknowledged_at": (
            normalize_timestamp(state.acknowledged_at)
            if state.acknowledged_at is not None else None
        ),
    }


def request_candling_heater_inhibit():
    """Create a new persistent heater inhibit for one candling operation."""
    state = get_candling_interlock_state()

    if state.requested_inhibit:
        raise CandlingInterlockBusyError(
            "A previous candling heater inhibit is still active. "
            "Verify the candling LEDs are physically OFF and recover the "
            "existing interlock before starting another capture."
        )

    revision = int(state.revision or 1)
    if revision >= 0xFFFFFFFF:
        raise RuntimeError("Candling interlock revision limit reached.")

    now = datetime.now(timezone.utc)
    state.request_id = uuid4().hex
    state.revision = revision + 1
    state.requested_inhibit = True
    state.requested_until = None
    _clear_candling_acknowledgement(state)
    state.updated_at = now
    db.session.commit()
    return state


def release_candling_heater_inhibit(request_id, *, led_off_command_confirmed=False):
    """Request release only after the caller has confirmed the LED output OFF.

    Returns the updated state (including its new revision), or False when the
    request ID is no longer current. An active latch is never cleared merely
    because a lease or process timeout elapsed.
    """
    state = get_candling_interlock_state()
    if not isinstance(request_id, str) or state.request_id != request_id:
        return False

    if state.requested_inhibit:
        if led_off_command_confirmed is not True:
            raise ValueError(
                "The candling LED must be confirmed OFF before releasing "
                "the heater interlock."
            )

        revision = int(state.revision or 1)
        if revision >= 0xFFFFFFFF:
            raise RuntimeError("Candling interlock revision limit reached.")

        state.requested_inhibit = False
        state.requested_until = None
        state.revision = revision + 1
        _clear_candling_acknowledgement(state)
        state.updated_at = datetime.now(timezone.utc)
        db.session.commit()

    return state


def acknowledge_candling_interlock(
    device_id,
    request_id,
    revision,
    inhibit,
    heater_output_command_off
):
    """Accept only an acknowledgement for the exact current protocol state."""
    state = CandlingInterlockState.query.filter_by(id=1).first()
    if (
        state is None
        or state.request_id != request_id
        or int(state.revision or 1) != revision
    ):
        return False

    expected_inhibit = _candling_inhibit_is_active(state)
    if expected_inhibit is not inhibit:
        return False

    # The output gate is closed while either an inhibit or a release revision
    # is awaiting acknowledgement. Require OFF for both transitions so a
    # malformed/stale client cannot authorize a release while reporting ON.
    if heater_output_command_off is not True:
        return False

    state.acknowledged_request_id = request_id
    state.acknowledged_revision = revision
    state.acknowledged_inhibit = inhibit
    state.acknowledged_device_id = device_id
    state.heater_output_command_off = heater_output_command_off
    state.acknowledged_at = datetime.now(timezone.utc)
    db.session.commit()
    return True


def candling_interlock_acknowledged(request_id, revision, inhibit, device_id):
    state = CandlingInterlockState.query.filter_by(id=1).first()
    if (
        state is None
        or state.request_id != request_id
        or int(state.revision or 1) != revision
    ):
        return False

    serialized = serialize_candling_interlock_state(state)
    return bool(
        serialized
        and serialized["inhibit"] is inhibit
        and serialized["acknowledged"]
        and state.acknowledged_device_id == device_id
    )


# ==========================================
# TELEMETRY PERSISTENCE
# ==========================================

def record_controller_telemetry(payload):

    validated = validate_controller_payload(payload)

    target_temperature_c = validated.pop("control_target_c")
    control_version = validated.pop("control_version")
    control_mode = validated.pop("control_mode")
    manual_command = validated.pop("manual_command")

    telemetry = ControllerTelemetry(**validated)

    try:
        db.session.add(telemetry)

        if control_version is not None:
            acknowledge_controller_control(
                device_id=validated["device_id"],
                control_version=control_version,
                control_mode=control_mode,
                manual_command=manual_command,
                target_temperature_c=target_temperature_c,
            )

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
