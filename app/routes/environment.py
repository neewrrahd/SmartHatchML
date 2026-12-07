from flask import Blueprint, current_app, jsonify, request

from app.hardware.sensors.sht45 import (
    SHT45Sensor,
    SHT45Error,
    SHT45UnavailableError,
)
from app.services.environment_service import (
    get_environment_readings,
    get_latest_environment_reading,
    get_sht45_status,
    record_environment_reading,
    serialize_environment_reading,
    set_sht45_status,
)
from database.database import db


environment_bp = Blueprint(
    "environment",
    __name__,
    url_prefix="/api/environment"
)


def _get_environment_monitor():
    """Create one monitor per Flask app without touching hardware at startup."""
    monitor = current_app.extensions.get("environment_monitor")

    if monitor is None:
        from app.services.environment_monitor import EnvironmentMonitor

        monitor = EnvironmentMonitor(
            bus_number=current_app.config["SHT45_I2C_BUS"],
            address=current_app.config["SHT45_I2C_ADDRESS"],
            measurement_delay=current_app.config[
                "SHT45_MEASUREMENT_DELAY_SECONDS"
            ],
            sample_cache_seconds=current_app.config[
                "ENVIRONMENT_SAMPLE_CACHE_SECONDS"
            ],
            persistence_interval_seconds=current_app.config[
                "ENVIRONMENT_DATABASE_RECORD_INTERVAL_SECONDS"
            ],
            sensor_factory=SHT45Sensor,
        )
        current_app.extensions["environment_monitor"] = monitor

    return monitor


@environment_bp.route("/live", methods=["POST"])
def live_environment_reading():
    """Read the physical sensor for live display with throttled persistence."""
    payload = request.get_json(silent=True)

    if payload is None:
        payload = {}

    if not isinstance(payload, dict):
        return jsonify({
            "success": False,
            "message": "A JSON object is required.",
        }), 400

    force = payload.get("force", False)

    if not isinstance(force, bool):
        return jsonify({
            "success": False,
            "message": "force must be a boolean.",
        }), 400

    monitor = _get_environment_monitor()

    try:
        reading = monitor.sample(force=force)

        return jsonify({
            "success": True,
            "message": (
                "Environment reading recorded successfully."
                if reading["persisted"]
                else "Live environment reading updated."
            ),
            "sensor_status": "connected",
            "persisted": reading["persisted"],
            "reading": reading,
        }), 200

    except SHT45UnavailableError as error:
        db.session.rollback()
        set_sht45_status("not_connected")

        return jsonify({
            "success": False,
            "sensor_status": "not_connected",
            "message": str(error),
            "last_reading": monitor.get_cached_reading(),
        }), 503

    except SHT45Error as error:
        db.session.rollback()
        set_sht45_status("error")
        current_app.logger.warning("SHT45 live reading failed: %s", error)

        return jsonify({
            "success": False,
            "sensor_status": "error",
            "message": str(error),
            "last_reading": monitor.get_cached_reading(),
        }), 503

    except ValueError as error:
        db.session.rollback()
        set_sht45_status("error")

        return jsonify({
            "success": False,
            "sensor_status": "error",
            "message": str(error),
            "last_reading": monitor.get_cached_reading(),
        }), 422

    except Exception:
        db.session.rollback()
        set_sht45_status("error")
        current_app.logger.exception(
            "Unexpected error during live environment monitoring."
        )

        return jsonify({
            "success": False,
            "sensor_status": "error",
            "message": "Unable to update the live environment reading.",
            "last_reading": monitor.get_cached_reading(),
        }), 500


@environment_bp.route("/sample", methods=["POST"])
def sample_environment():
    """Take one real SHT45 reading and persist it."""
    sensor = SHT45Sensor(
        bus_number=current_app.config["SHT45_I2C_BUS"],
        address=current_app.config["SHT45_I2C_ADDRESS"],
        measurement_delay=current_app.config[
            "SHT45_MEASUREMENT_DELAY_SECONDS"
        ],
    )

    try:
        measurement = sensor.read_measurement()
        reading = record_environment_reading(measurement)

        return jsonify({
            "success": True,
            "message": "Environment reading recorded successfully.",
            "sensor_status": "connected",
            "reading": serialize_environment_reading(reading),
        }), 201

    except SHT45UnavailableError as error:
        db.session.rollback()
        set_sht45_status("not_connected")

        return jsonify({
            "success": False,
            "sensor_status": "not_connected",
            "message": str(error),
        }), 503

    except SHT45Error as error:
        db.session.rollback()
        set_sht45_status("error")
        current_app.logger.warning("SHT45 reading failed: %s", error)

        return jsonify({
            "success": False,
            "sensor_status": "error",
            "message": str(error),
        }), 503

    except ValueError as error:
        db.session.rollback()
        set_sht45_status("error")

        return jsonify({
            "success": False,
            "sensor_status": "error",
            "message": str(error),
        }), 422

    except Exception:
        db.session.rollback()
        set_sht45_status("error")
        current_app.logger.exception(
            "Unexpected error while recording environment reading."
        )

        return jsonify({
            "success": False,
            "sensor_status": "error",
            "message": "Unable to record the environment reading.",
        }), 500


@environment_bp.route("/latest", methods=["GET"])
def latest_environment_reading():
    reading = get_latest_environment_reading()

    return jsonify({
        "success": True,
        "sensor_status": get_sht45_status(),
        "reading": serialize_environment_reading(reading),
    }), 200


@environment_bp.route("/history", methods=["GET"])
def environment_history():
    default_limit = int(
        current_app.config["ENVIRONMENT_HISTORY_DEFAULT_LIMIT"]
    )
    maximum_limit = int(
        current_app.config["ENVIRONMENT_HISTORY_MAX_LIMIT"]
    )

    raw_limit = request.args.get("limit", str(default_limit))

    try:
        limit = int(raw_limit)
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "message": "The history limit must be an integer.",
        }), 400

    if not 1 <= limit <= maximum_limit:
        return jsonify({
            "success": False,
            "message": f"The history limit must be between 1 and {maximum_limit}.",
        }), 400

    readings = get_environment_readings(limit)

    return jsonify({
        "success": True,
        "sensor_status": get_sht45_status(),
        "count": len(readings),
        "readings": [
            serialize_environment_reading(reading)
            for reading in readings
        ],
    }), 200
